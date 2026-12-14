use russh::{
    client,
    keys::{HashAlg, PublicKeyOrCertificate},
    ChannelMsg,
};
use std::{
    sync::{
        atomic::{AtomicU64, Ordering},
        Arc, Mutex,
    },
    time::{Duration, Instant},
};
use tauri::{State, WebviewWindow};
use tokio::{sync::Mutex as AsyncMutex, time::timeout};

const TARGET: &str = "10.42.0.1:22";
const LOST: &str = "ขาดการเชื่อมต่อ SSH กรุณาเชื่อมต่อใหม่";
const IDLE: Duration = Duration::from_secs(300);
type Result<T> = std::result::Result<T, String>;
type Connection = client::Handle<Host>;
struct Host {
    key: String,
    seen: Arc<Mutex<String>>,
}
impl client::Handler for Host {
    type Error = russh::Error;
    async fn check_server_key(
        &mut self,
        key: &PublicKeyOrCertificate,
    ) -> std::result::Result<bool, Self::Error> {
        let PublicKeyOrCertificate::PublicKey { key, .. } = key else {
            return Ok(false);
        };
        let fingerprint = key.fingerprint(HashAlg::Sha256).to_string();
        *self.seen.lock().unwrap() = fingerprint.clone();
        Ok(self.key == fingerprint)
    }
}
struct Session {
    id: u64,
    ssh: Connection,
    last: Mutex<Instant>,
    reader: AsyncMutex<russh::ChannelReadHalf>,
    writer: russh::ChannelWriteHalf<client::Msg>,
}
#[derive(Default)]
pub struct Instructor(Mutex<Option<Arc<Session>>>);
impl Instructor {
    fn get(&self, id: u64, touch: bool) -> Result<Arc<Session>> {
        let state = self.0.lock().unwrap();
        let s = state
            .as_ref()
            .filter(|s| s.id == id && !s.ssh.is_closed())
            .ok_or(LOST)?;
        let mut last = s.last.lock().unwrap();
        if last.elapsed() >= IDLE {
            return Err(LOST.into());
        }
        if touch {
            *last = Instant::now()
        }
        Ok(s.clone())
    }
}
fn local(window: &WebviewWindow) -> Result<()> {
    if window.label() != "main" {
        return Err("เฉพาะหน้าหลักของ Desktop".into());
    }
    Ok(())
}
async fn connect(addr: &str, key: String, seen: Arc<Mutex<String>>) -> Result<Connection> {
    let config = client::Config {
        preferred: russh::Preferred {
            key: std::borrow::Cow::Borrowed(&[russh::keys::Algorithm::Ed25519]),
            ..Default::default()
        },
        keepalive_interval: Some(Duration::from_secs(10)),
        keepalive_max: 3,
        ..Default::default()
    };
    timeout(
        Duration::from_secs(8),
        client::connect(Arc::new(config), addr, Host { key, seen }),
    )
    .await
    .map_err(|_| "หมดเวลารอ SSH")?
    .map_err(|_| "ติดต่อ SSH ไม่ได้ ตรวจ Wi-Fi ของรถและบริการ ssh บนรถ".into())
}
// First contact rejects the handshake before authentication. Login repeats key exchange.
async fn probe(addr: &str) -> Result<String> {
    let seen = Arc::default();
    let result = connect(addr, String::new(), Arc::clone(&seen)).await;
    let value = seen.lock().unwrap().clone();
    if value.is_empty() {
        Err(result.err().unwrap_or_else(|| LOST.into()))
    } else {
        Ok(value)
    }
}
#[tauri::command]
pub async fn ssh_probe(window: WebviewWindow) -> Result<String> {
    local(&window)?;
    probe(TARGET).await
}
async fn execute(ssh: &Connection, cmd: &str) -> Result<(String, u32)> {
    let mut ch = ssh.channel_open_session().await.map_err(|_| LOST)?;
    ch.exec(true, cmd).await.map_err(|_| LOST)?;
    let mut out = Vec::new();
    let mut code = None;
    while let Some(msg) = ch.wait().await {
        match msg {
            ChannelMsg::Data { data } | ChannelMsg::ExtendedData { data, .. } => {
                if out.len() + data.len() > 262144 {
                    let _ = ch.close().await;
                    return Err("ข้อมูลเกิน 256 KiB".into());
                }
                out.extend_from_slice(&data);
            }
            ChannelMsg::ExitStatus { exit_status } => code = Some(exit_status),
            ChannelMsg::Close => break,
            ChannelMsg::Failure => return Err("รถไม่อนุญาตให้ใช้คำสั่งนี้".into()),
            _ => {}
        }
    }
    Ok((
        String::from_utf8_lossy(&out).into_owned(),
        code.ok_or(LOST)?,
    ))
}
async fn login(addr: &str, team: String, key: String, password: String) -> Result<Session> {
    if !super::valid_name(&team) || key.is_empty() || password.is_empty() {
        return Err("กรอกข้อมูลให้ครบ".into());
    }
    let seen = Arc::default();
    let mut ssh = connect(addr, key, Arc::clone(&seen)).await.map_err(|e| {
        if seen.lock().unwrap().is_empty() {
            e
        } else {
            "กุญแจรถเปลี่ยนก่อนเข้าสู่ระบบ ไม่ได้ส่งรหัสผ่าน".to_string()
        }
    })?;
    if !ssh
        .authenticate_password("jetson", password)
        .await
        .map_err(|_| LOST)?
        .success()
    {
        return Err("ยืนยันตัวตนไม่ได้ ตรวจรหัส Linux ของ jetson และสิทธิ์ SSH".into());
    }
    let (name, status) = execute(&ssh, "hostname -s").await?;
    if status != 0 || !name.trim().eq_ignore_ascii_case(&team) {
        return Err("ชื่อเครื่องบนรถไม่ตรงกับทีมที่เลือก".into());
    }
    let ch = ssh.channel_open_session().await.map_err(|_| LOST)?;
    ch.request_pty(true, "xterm-256color", 80, 24, 0, 0, &[])
        .await
        .map_err(|_| LOST)?;
    ch.request_shell(true).await.map_err(|_| LOST)?;
    let (reader, writer) = ch.split();
    static NEXT: AtomicU64 = AtomicU64::new(1);
    Ok(Session {
        id: NEXT.fetch_add(1, Ordering::Relaxed),
        ssh,
        last: Mutex::new(Instant::now()),
        reader: AsyncMutex::new(reader),
        writer,
    })
}
#[tauri::command]
pub async fn ssh_login(
    window: WebviewWindow,
    state: State<'_, Instructor>,
    team: String,
    key: String,
    password: String,
) -> Result<u64> {
    local(&window)?;
    let s = Arc::new(
        timeout(Duration::from_secs(20), login(TARGET, team, key, password))
            .await
            .map_err(|_| "หมดเวลารอรถ")??,
    );
    let id = s.id;
    let old = state.0.lock().unwrap().replace(s.clone());
    if let Some(old) = old {
        close(&old).await
    }
    tauri::async_runtime::spawn(async move {
        while !s.ssh.is_closed() {
            tokio::time::sleep(Duration::from_secs(2)).await;
            if s.last.lock().unwrap().elapsed() >= IDLE {
                close(&s).await;
                break;
            }
        }
    });
    Ok(id)
}
async fn close(s: &Session) {
    let _ = s
        .ssh
        .disconnect(russh::Disconnect::ByApplication, "", "")
        .await;
}
#[tauri::command]
pub async fn ssh_close(window: WebviewWindow, state: State<'_, Instructor>, id: u64) -> Result<()> {
    local(&window)?;
    let old = state.0.lock().unwrap().take_if(|s| s.id == id);
    if let Some(s) = old {
        close(&s).await
    }
    Ok(())
}
#[tauri::command]
pub async fn ssh_read(
    window: WebviewWindow,
    state: State<'_, Instructor>,
    id: u64,
) -> Result<Vec<u8>> {
    local(&window)?;
    let s = state.get(id, false)?;
    let mut reader = s.reader.lock().await;
    match timeout(Duration::from_millis(500), reader.wait()).await {
        Ok(Some(ChannelMsg::Data { data } | ChannelMsg::ExtendedData { data, .. })) => {
            Ok(data.to_vec())
        }
        Ok(None | Some(ChannelMsg::Close | ChannelMsg::Eof | ChannelMsg::Failure)) => {
            Err(LOST.into())
        }
        _ => Ok(vec![]),
    }
}
#[tauri::command]
pub async fn ssh_write(
    window: WebviewWindow,
    state: State<'_, Instructor>,
    id: u64,
    data: String,
    size: Option<(u32, u32)>,
) -> Result<()> {
    local(&window)?;
    let s = state.get(id, size.is_none())?;
    if let Some((w, h)) = size {
        s.writer.window_change(w, h, 0, 0).await.map_err(|_| LOST)?
    } else {
        s.writer.data_bytes(data).await.map_err(|_| LOST)?
    }
    Ok(())
}
#[tauri::command]
pub async fn ssh_run(
    window: WebviewWindow,
    state: State<'_, Instructor>,
    id: u64,
    cmd: String,
    automatic: bool,
) -> Result<(String, u32)> {
    local(&window)?;
    let s = state.get(id, !automatic)?;
    timeout(Duration::from_secs(45), execute(&s.ssh, &cmd))
        .await
        .map_err(|_| "หมดเวลารอผลตรวจ")?
}

#[tauri::command]
pub fn ssh_export(
    window: WebviewWindow,
    state: State<'_, Instructor>,
    id: u64,
    text: String,
) -> Result<String> {
    use std::io::Write;
    use tauri::Manager;
    local(&window)?;
    state.get(id, true)?;
    if text.len() > 1024 * 1024 {
        return Err("ไฟล์ใหญ่เกิน 1 MiB".into());
    }
    let stamp = std::time::SystemTime::now()
        .duration_since(std::time::UNIX_EPOCH)
        .unwrap_or_default()
        .as_millis();
    let path = window
        .path()
        .download_dir()
        .map_err(|e| e.to_string())?
        .join(format!("JetBot-check-{stamp}.txt"));
    let mut opts = std::fs::OpenOptions::new();
    #[cfg(unix)]
    {
        use std::os::unix::fs::OpenOptionsExt;
        opts.mode(0o600);
    }
    let mut file = opts
        .write(true)
        .create_new(true)
        .open(&path)
        .map_err(|e| e.to_string())?;
    file.write_all(text.as_bytes()).map_err(|e| e.to_string())?;
    Ok(path.display().to_string())
}

#[cfg(test)]
mod tests {
    use super::*;
    #[tokio::test]
    async fn key_must_match_before_login() {
        let key = russh::keys::PrivateKey::random(
            &mut russh::keys::key::safe_rng(),
            russh::keys::Algorithm::Ed25519,
        )
        .unwrap();
        let public = PublicKeyOrCertificate::PublicKey {
            key: key.public_key().clone(),
            hash_alg: None,
        };
        let mut host = Host {
            key: String::new(),
            seen: Arc::default(),
        };
        use client::Handler;
        assert!(!host.check_server_key(&public).await.unwrap());
        host.key = host.seen.lock().unwrap().clone();
        assert!(host.key.starts_with("SHA256:"));
        assert!(host.check_server_key(&public).await.unwrap());
        host.key.push('a');
        assert!(!host.check_server_key(&public).await.unwrap());
    }
    #[tokio::test]
    #[ignore = "requires loopback SSH fixture"]
    async fn loopback() {
        let addr = "127.0.0.1:29876";
        let key = probe(addr).await.unwrap();
        assert!(
            login(addr, "JETBOT-05".into(), "wrong".into(), "fixture".into())
                .await
                .is_err()
        );
        assert!(
            login(addr, "JETBOT-01".into(), key.clone(), "fixture".into())
                .await
                .is_err()
        );
        let s = login(addr, "JETBOT-05".into(), key, "fixture".into())
            .await
            .unwrap();
        assert_eq!(
            execute(&s.ssh, "fixture-check").await.unwrap(),
            ("ok".into(), 0)
        );
        s.writer.data_bytes("hello\n").await.unwrap();
        let mut read = s.reader.lock().await;
        timeout(Duration::from_secs(3), async {
            loop {
                match read.wait().await.unwrap() {
                    ChannelMsg::Data { data } if data.windows(5).any(|w| w == b"hello") => break,
                    _ => {}
                }
            }
        })
        .await
        .unwrap();
        let state = Instructor::default();
        let id = s.id;
        drop(read);
        *s.last.lock().unwrap() = Instant::now() - IDLE;
        *state.0.lock().unwrap() = Some(Arc::new(s));
        assert!(state.get(id, true).is_err());
    }
}
