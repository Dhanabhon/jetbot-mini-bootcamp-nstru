#![cfg_attr(not(debug_assertions), windows_subsystem = "windows")]
mod instructor;
use serde::{Deserialize, Serialize};
use std::{collections::BTreeSet, time::Duration};
use tauri::{Manager, WebviewUrl, WebviewWindowBuilder};

const BASE: &str = "http://10.42.0.1:8080";
const SCAN_ERROR: &str = "เปิด Wi-Fi และตรวจสิทธิ์ตำแหน่งที่ตั้ง หรือเชื่อมต่อเองในระบบ";

#[cfg(target_os = "macos")]
fn networks() -> Result<String, String> {
    extern "C" {
        fn studio_scan() -> *mut std::ffi::c_char;
        fn studio_free(ptr: *mut std::ffi::c_char);
    }
    unsafe {
        let ptr = studio_scan();
        if ptr.is_null() {
            return Err(SCAN_ERROR.into());
        }
        let text = std::ffi::CStr::from_ptr(ptr).to_string_lossy().into_owned();
        studio_free(ptr);
        Ok(text)
    }
}

#[cfg(target_os = "windows")]
fn networks() -> Result<String, String> {
    use std::os::windows::process::CommandExt;
    let output = std::process::Command::new("netsh.exe")
        .args(["wlan", "show", "networks", "mode=ssid"])
        .creation_flags(0x08000000)
        .output()
        .map_err(|_| SCAN_ERROR)?;
    if !output.status.success() {
        return Err(SCAN_ERROR.into());
    }
    Ok(String::from_utf8_lossy(&output.stdout)
        .lines()
        .filter_map(|line| line.split_once(':').map(|(_, v)| v.trim()))
        .collect::<Vec<_>>()
        .join("\n"))
}

fn setup_name(name: &str) -> bool {
    name.strip_prefix("JETBOT-SETUP-")
        .is_some_and(|suffix| suffix.len() == 4 && suffix.bytes().all(|b| b.is_ascii_hexdigit()))
}

fn valid_name(name: &str) -> bool {
    name.strip_prefix("JETBOT-")
        .is_some_and(|n| n.len() == 2 && n != "00" && n.bytes().all(|b| b.is_ascii_digit()))
}

#[tauri::command]
async fn scan() -> Result<BTreeSet<String>, String> {
    tauri::async_runtime::spawn_blocking(|| {
        Ok(networks()?
            .lines()
            .filter(|s| valid_name(s) || setup_name(s))
            .map(String::from)
            .collect())
    })
    .await
    .map_err(|e| e.to_string())?
}

#[derive(Serialize, Deserialize)]
#[serde(rename_all = "camelCase")]
struct Robot {
    api_version: u8,
    device_id: String,
    ssid: String,
    status: String,
    #[serde(default)]
    nickname: String,
}

fn read_robot(base: &str, expected: &str) -> Result<Robot, String> {
    let config = ureq::Agent::config_builder()
        .proxy(None)
        .max_redirects(0)
        .timeout_global(Some(Duration::from_secs(3)))
        .build();
    let mut response = ureq::Agent::new_with_config(config)
        .get(format!("{base}/api/v1/info"))
        .call()
        .map_err(|_| "ติดต่อ Studio ไม่ได้ ตรวจ Wi-Fi และบริการบนรถ")?;
    let data = response
        .body_mut()
        .with_config()
        .limit(2048)
        .read_to_vec()
        .map_err(|e| e.to_string())?;
    let robot: Robot = serde_json::from_slice(&data).map_err(|_| "ข้อมูลจากรถไม่ถูกต้อง")?;
    let demo = base == "http://127.0.0.1:18080";
    let correct_target = if demo {
        robot.ssid == "JETBOT-DEMO" && robot.device_id == "demo-local"
    } else {
        valid_name(&robot.ssid) || setup_name(&robot.ssid)
    };
    if robot.api_version != 1 || !correct_target || robot.device_id.is_empty() {
        return Err("รุ่นบริการหรือข้อมูลรถไม่ถูกต้อง".into());
    }
    if !expected.is_empty() && expected != robot.ssid {
        return Err("หมายเลขรถไม่ตรงกับที่เลือก กรุณาตรวจ Wi-Fi".into());
    }
    if !matches!(robot.status.as_str(), "ready" | "setup" | "confirm") {
        return Err("กล้องยังไม่ส่งภาพ กรุณาตรวจรถแล้วลองใหม่".into());
    }
    Ok(robot)
}

#[tauri::command]
async fn inspect(expected: String) -> Result<Robot, String> {
    tauri::async_runtime::spawn_blocking(move || read_robot(BASE, &expected))
        .await
        .map_err(|e| e.to_string())?
}

const DEMO: &str = "http://127.0.0.1:18080";

fn show_panel(
    app: tauri::AppHandle,
    base: &'static str,
    id: &str,
    live: bool,
) -> Result<(), String> {
    let label = match (base == DEMO, live) {
        (true, false) => "practice",
        (true, true) => "practice-live",
        (false, true) => "spectator",
        _ => "control",
    };
    if let Some(old) = app.get_webview_window(label) {
        if old
            .url()
            .ok()
            .and_then(|url| url.fragment().map(str::to_owned))
            == Some(format!("id={id}"))
        {
            return old.set_focus().map_err(|e| e.to_string());
        }
        return Err("ปิดหน้ารถคันเดิมก่อนเปลี่ยนรถ".into());
    }
    if !id.bytes().all(|c| c.is_ascii_alphanumeric() || c == b'-') {
        return Err("รหัสรถไม่ถูกต้อง".into());
    }
    let path = if live { "/live" } else { "/" };
    let url = format!("{base}{path}#id={id}").parse().map_err(|_| "URL")?;
    let handle = app.clone();
    let device = id.to_owned();
    let panel = WebviewWindowBuilder::new(&app, label, WebviewUrl::External(url))
        .title("JetBot Studio")
        .decorations(false)
        .visible(false)
        .inner_size(1100., 770.)
        .min_inner_size(740., 560.)
        .center()
        .initialization_script(include_str!("chrome.js").replace(
            "__DESKTOP_VERSION__",
            &app.package_info().version.to_string(),
        ))
        .on_navigation(move |u| {
            if u.origin().ascii_serialization() != base {
                return false;
            }
            if u.path() == path {
                return true;
            }
            let action = u.path().to_owned();
            let h = handle.clone();
            let d = device.clone();
            tauri::async_runtime::spawn(async move {
                if let Some(window) = h.get_webview_window(label) {
                    match action.as_str() {
                        "/_timeout" => {
                            let _ = window.close();
                            if let Some(main) = h.get_webview_window("main") {
                                let _ = main
                                    .eval("window.dispatchEvent(new Event('studio-link-timeout'))");
                                let _ = main.unminimize();
                                let _ = main.show();
                                let _ = main.set_focus();
                            }
                        }
                        "/_close" => {
                            let _ = window.close();
                        }
                        "/_grow" => {
                            if let Ok(fullscreen) = window.is_fullscreen() {
                                let _ = window.set_fullscreen(!fullscreen);
                            }
                        }
                        "/_drag" => {
                            let _ = window.start_dragging();
                        }
                        "/live" if !live => {
                            let _ = show_panel(h, base, &d, true);
                        }
                        _ => (),
                    }
                }
            });
            false
        })
        .build()
        .map_err(|e| e.to_string())?;
    show_fullscreen(&panel).map_err(|e| e.to_string())
}

// Create at the windowed size first so macOS remembers the restore frame.
fn show_fullscreen(window: &tauri::WebviewWindow) -> tauri::Result<()> {
    window.set_fullscreen(true)?;
    window.show()
}

#[tauri::command]
async fn launch(
    app: tauri::AppHandle,
    expected: String,
    id: String,
    live: bool,
) -> Result<(), String> {
    let robot = inspect(expected).await?;
    if robot.device_id != id {
        return Err("รถเปลี่ยนไป โปรดตรวจอีกครั้ง".into());
    }
    show_panel(app, BASE, &id, live)
}

#[tauri::command]
async fn reconnect(app: tauri::AppHandle, expected: String, id: String) -> Result<Robot, String> {
    if !valid_name(&expected) {
        return Err("ชื่อเครือข่ายไม่ถูกต้อง".into());
    }
    if app.get_webview_window("control").is_some() || app.get_webview_window("spectator").is_some()
    {
        return Err("ปิดหน้ารถเดิมก่อนเปลี่ยน Wi-Fi".into());
    }
    tauri::async_runtime::spawn_blocking(move || {
        let check = |robot: Robot| {
            if robot.device_id == id && robot.ssid == expected {
                Ok(robot)
            } else {
                Err("รถไม่ตรงกับที่จำไว้ ตรวจหมายเลขอีกครั้ง".to_string())
            }
        };
        if let Ok(robot) = read_robot(BASE, "") {
            return check(robot);
        }
        join_saved(&expected)?;
        for _ in 0..6 {
            std::thread::sleep(Duration::from_millis(600));
            if let Ok(robot) = read_robot(BASE, "") {
                return check(robot);
            }
        }
        Err("ยังต่อรถไม่ได้ ตรวจว่าเปิดรถและเคยบันทึก Wi-Fi แล้ว".into())
    })
    .await
    .map_err(|e| e.to_string())?
}

fn join_saved(ssid: &str) -> Result<(), String> {
    #[cfg(target_os = "macos")]
    let result = {
        extern "C" {
            fn studio_join(name: *const std::ffi::c_char) -> bool;
        }
        let name = std::ffi::CString::new(ssid).map_err(|_| "SSID")?;
        unsafe { studio_join(name.as_ptr()) }
    };
    #[cfg(target_os = "windows")]
    let result = {
        use std::os::windows::process::CommandExt;
        std::process::Command::new("netsh.exe")
            .args([
                "wlan",
                "connect",
                &format!("name={ssid}"),
                &format!("ssid={ssid}"),
            ])
            .creation_flags(0x08000000)
            .output()
            .map(|out| out.status.success())
            .unwrap_or(false)
    };
    if result {
        Ok(())
    } else {
        Err("ต่อ Wi-Fi ที่บันทึกไว้ไม่ได้ ลองเลือกเครือข่ายรถด้วยตนเอง".into())
    }
}

#[derive(Default)]
struct DemoProcess(std::sync::Mutex<Option<std::process::Child>>);

#[tauri::command]
async fn demo(app: tauri::AppHandle) -> Result<(), String> {
    let h = app.clone();
    tauri::async_runtime::spawn_blocking(move || {
        let process = h.state::<DemoProcess>();
        let mut child = process.0.lock().map_err(|_| "demo")?;
        if read_robot(DEMO, "JETBOT-DEMO").is_err() {
            if child
                .as_mut()
                .is_none_or(|p| p.try_wait().ok().flatten().is_some())
            {
                let exe = if cfg!(windows) {
                    "studio-demo.exe"
                } else {
                    "studio-demo"
                };
                let path = h
                    .path()
                    .resource_dir()
                    .map_err(|e| e.to_string())?
                    .join("sidecars")
                    .join(exe);
                #[cfg(windows)]
                let mut command = if path.exists() {
                    std::process::Command::new(path)
                } else {
                    let runtime = h
                        .path()
                        .resource_dir()
                        .map_err(|e| e.to_string())?
                        .join("demo-runtime");
                    let mut cmd = std::process::Command::new(runtime.join("python.exe"));
                    cmd.arg(runtime.join("studio_demo.py"));
                    cmd
                };
                #[cfg(not(windows))]
                let mut command = std::process::Command::new(path);
                #[cfg(windows)]
                {
                    use std::os::windows::process::CommandExt;
                    command.creation_flags(0x08000000);
                }
                *child = Some(
                    command
                        .arg("--child")
                        .stdin(std::process::Stdio::piped())
                        .spawn()
                        .map_err(|_| "ไม่พบสนามจำลองในแอป เปิด studio_demo.py แล้วกดอีกครั้ง")?,
                );
            }
            for _ in 0..160 {
                std::thread::sleep(Duration::from_millis(200));
                if read_robot(DEMO, "JETBOT-DEMO").is_ok() {
                    return Ok(());
                }
            }
            return Err("สนามจำลองยังไม่พร้อม ตรวจพอร์ต 18080".to_string());
        }
        Ok(())
    })
    .await
    .map_err(|e| e.to_string())??;
    show_panel(app, DEMO, "demo-local", false)
}

fn write_csv(file: &mut impl std::io::Write, csv: &str) -> std::io::Result<()> {
    file.write_all("\u{feff}".as_bytes())?;
    file.write_all(csv.as_bytes())
}

#[tauri::command]
fn export_csv(app: tauri::AppHandle, csv: String) -> Result<String, String> {
    if csv.len() > 4096
        || !csv.starts_with("team,round,oled,wrong,lost,hit,park,dnf,signs,net")
        || csv.lines().skip(1).any(|row| {
            row.split(',')
                .any(|field| !matches!(field, "DNF" | "—" | "") && field.parse::<f64>().is_err())
        })
    {
        return Err("ข้อมูลคะแนนไม่ถูกต้อง".into());
    }
    let stamp = std::time::SystemTime::now()
        .duration_since(std::time::UNIX_EPOCH)
        .unwrap_or_default()
        .as_millis();
    let path = app
        .path()
        .download_dir()
        .map_err(|e| e.to_string())?
        .join(format!("JetBot-{stamp}.csv"));
    let mut file = std::fs::OpenOptions::new()
        .create_new(true)
        .write(true)
        .open(&path)
        .map_err(|e| e.to_string())?;
    write_csv(&mut file, &csv).map_err(|e| e.to_string())?;
    Ok(path.display().to_string())
}

use std::sync::atomic::{AtomicBool, Ordering};

static EXIT_CONFIRMED: AtomicBool = AtomicBool::new(false);

fn request_confirmation(app: &tauri::AppHandle) {
    if let Some(main) = app.get_webview_window("main") {
        let _ = main.unminimize();
        let _ = main.show();
        let _ = main.set_focus();
        let _ = main.eval("window.dispatchEvent(new Event('studio-request-exit'))");
    }
}

#[tauri::command]
fn confirm_exit(window: tauri::WebviewWindow) -> Result<(), String> {
    if window.label() != "main" {
        return Err("Only the main window can confirm exit".into());
    }
    EXIT_CONFIRMED.store(true, Ordering::SeqCst);
    if let Err(err) = window.close() {
        EXIT_CONFIRMED.store(false, Ordering::SeqCst);
        return Err(err.to_string());
    }
    Ok(())
}

#[cfg(target_os = "macos")]
fn install_quit_handler(app: &tauri::AppHandle) {
    static APP: std::sync::OnceLock<tauri::AppHandle> = std::sync::OnceLock::new();
    extern "C" fn should_exit() -> bool {
        if EXIT_CONFIRMED.load(Ordering::SeqCst) {
            return true;
        }
        if let Some(handle) = APP.get() {
            let app = handle.clone();
            tauri::async_runtime::spawn(async move {
                request_confirmation(&app);
            });
            return false;
        }
        true
    }
    extern "C" {
        fn studio_install_exit(callback: extern "C" fn() -> bool) -> bool;
    }
    let _ = APP.set(app.clone());
    // Setup runs on the AppKit thread. Both callback and delegate live for the application lifetime.
    if !unsafe { studio_install_exit(should_exit) } {
        eprintln!("AppKit quit handler unavailable");
    }
}

fn main() {
    tauri::Builder::default()
        .manage(instructor::Instructor::default())
        .manage(DemoProcess::default())
        .setup(|_app| {
            #[cfg(target_os = "macos")]
            install_quit_handler(_app.handle());
            if let Some(main) = _app.get_webview_window("main") {
                show_fullscreen(&main)?;
            }
            Ok(())
        })
        .invoke_handler(tauri::generate_handler![
            instructor::ssh_export,
            instructor::ssh_probe,
            instructor::ssh_login,
            instructor::ssh_read,
            instructor::ssh_write,
            instructor::ssh_run,
            instructor::ssh_close,
            confirm_exit,
            export_csv,
            scan,
            inspect,
            launch,
            demo,
            reconnect
        ])
        .on_window_event(|window, event| {
            if window.label() != "main" {
                return;
            }
            if let tauri::WindowEvent::CloseRequested { api, .. } = event {
                if !EXIT_CONFIRMED.load(Ordering::SeqCst) {
                    api.prevent_close();
                    request_confirmation(window.app_handle());
                }
            }
            if matches!(event, tauri::WindowEvent::Destroyed) {
                EXIT_CONFIRMED.store(true, Ordering::SeqCst);
                for (_, w) in window.app_handle().webview_windows() {
                    let _ = w.close();
                }
            }
        })
        .build(tauri::generate_context!())
        .expect("JetBot Studio")
        .run(|app, event| {
            if let tauri::RunEvent::ExitRequested { api, .. } = event {
                if !EXIT_CONFIRMED.load(Ordering::SeqCst)
                    && app.get_webview_window("main").is_some()
                {
                    api.prevent_exit();
                    request_confirmation(app);
                }
            }
        });
}

#[cfg(test)]
mod tests {
    use super::*;
    use std::{
        io::{Read, Write},
        net::TcpListener,
    };

    fn mock(status: &str, expected: &str) -> Result<Robot, String> {
        let server = TcpListener::bind("127.0.0.1:0").unwrap();
        let base = format!("http://{}", server.local_addr().unwrap());
        let json=serde_json::json!({"apiVersion":1,"deviceId":"robot-id","ssid":"JETBOT-01","status":status}).to_string();
        let worker = std::thread::spawn(move || {
            let (mut stream, _) = server.accept().unwrap();
            let mut buf = [0; 2048];
            let n = stream.read(&mut buf).unwrap();
            assert!(buf[..n].starts_with(b"GET /api/v1/info "));
            write!(
                stream,
                "HTTP/1.1 200 OK\r\nContent-Length: {}\r\nConnection: close\r\n\r\n{}",
                json.len(),
                json
            )
            .unwrap();
        });
        let result = read_robot(&base, expected);
        worker.join().unwrap();
        result
    }
    #[test]
    fn excel_csv_has_one_utf8_bom() {
        let mut bytes = Vec::new();
        write_csv(&mut bytes, "team,round\r\n1,—").unwrap();
        assert_eq!(bytes, "\u{feff}team,round\r\n1,—".as_bytes());
    }

    #[test]
    fn discovery_checks_target_and_camera() {
        assert!(mock("ready", "JETBOT-01").is_ok());
        assert!(mock("stale", "JETBOT-01").is_err());
        assert!(mock("ready", "JETBOT-02").is_err());
        for name in ["JETBOT-00", "wrong", "JETBOT-3", "JETBOT-03-copy"] {
            assert!(!valid_name(name))
        }
    }
}
