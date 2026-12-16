import { useEffect, useRef, useState } from "react";
import { invoke } from "@tauri-apps/api/core";
import { Terminal } from "@xterm/xterm";
import { FitAddon } from "@xterm/addon-fit";
import {
  ArrowLeft,
  KeyRound,
  Download,
  Copy,
  ShieldCheck,
  TerminalSquare,
  ClipboardCheck,
  ScrollText,
  Unplug,
  CircleCheck,
  TriangleAlert,
  Play,
} from "lucide-react";
import "@xterm/xterm/css/xterm.css";
import "./instructor.css";

const teams = Array.from({ length: 8 }, (_, i) => "JETBOT-0" + (i + 1));
const checks: Record<string, string> = {
  Python: "python3 --version",
  "PyTorch / torchvision / CUDA":
    'python3 -c "import torch, torchvision; print(torch.__version__); print(torchvision.__version__); print(torch.cuda.is_available()); raise SystemExit(0 if torch.cuda.is_available() else 1)"',
  ResNet18:
    "{ cd ~/jetbot-studio-1.0 2>/dev/null || cd ~/jetbot-studio-0.5 2>/dev/null || cd ~/jetbot-studio-0.3; } && echo 'f37072fd47e89c5e827621c5baffa7500819f7896bbacec160b1a16c560e07ec  models/resnet18-f37072fd.pth' | sha256sum -c -",
  Studio: "systemctl is-active jetbot-studio.service",
  "กล้อง / ภาพล่าสุด":
    "curl -fsS --max-time 4 http://127.0.0.1:8080/api/v1/info | python3 -c \"import sys,json; s=json.load(sys.stdin)['status']; print(s); sys.exit(s!='ready')\"",
  บริการกล้อง: "systemctl is-active nvargus-daemon.service",
  ไดรเวอร์มอเตอร์:
    "python3 -c \"import importlib.util as u; m=u.find_spec('jetbotmini') or u.find_spec('jetbot'); print(m.name if m else 'missing'); exit(not m)\"",
  "I²C": "ls /dev/i2c-*",
  SSH: "systemctl is-active ssh.service",
  Hotspot:
    "nmcli -t -f NAME,DEVICE con show --active | grep -E '^(nstru-hotspot|nstru-studio-ap):'",
  "IP ของรถ": "ip -4 -brief addr show wlan0",
  "CPU / Load": "uptime",
  "อุณหภูมิ (°C)":
    "awk '{print FILENAME, $1/1000}' /sys/class/thermal/thermal_zone*/temp",
  RAM: "free -h",
  พื้นที่จัดเก็บ: "df -h /",
};
const services = [
  "jetbot-studio",
  "nvargus-daemon",
  "nstru_status",
  "jetbot-setup",
  "ssh",
];
type Result = { text: string; ok: boolean };
function scrub(text: string) {
  return text
    .replace(
      /-----BEGIN [^-]*PRIVATE KEY-----[\s\S]*?(?:-----END [^-]*PRIVATE KEY-----|$)/gi,
      "[ปิดข้อมูล]",
    )
    .split("\n")
    .map((line) =>
      /password|passwd|psk|secret|token|authorization|cookie|credential|private.key|bearer|api.key|รหัสผ่าน|:\/\/[^/ ]+@/i.test(
        line,
      )
        ? "[ซ่อนบรรทัดที่อาจมีรหัส]"
        : line,
    )
    .join("\n");
}
export default function Instructor({
  initial,
  back,
}: {
  initial: string;
  back: () => void;
}) {
  const [team, setTeam] = useState(
    teams.includes(initial) ? initial : teams[0],
  );
  const [key, setKey] = useState("");
  const [trusted, trust] = useState(false);
  const [id, setId] = useState(0);
  const [busy, wait] = useState(false);
  const [error, say] = useState("");
  const pin = "studio.ssh." + team;
  const saved = localStorage.getItem(pin);
  const mismatch = !!key && !!saved && saved !== key;
  function reset() {
    setKey("");
    trust(false);
    say("");
  }
  async function submit(e: React.FormEvent<HTMLFormElement>) {
    e.preventDefault();
    if (busy) return;
    const form = e.currentTarget;
    wait(true);
    say("");
    try {
      if (!key) {
        const found = await invoke<string>("ssh_probe");
        setKey(found);
        trust(saved === found);
        return;
      }
      if (!trusted || mismatch) return;
      const input = form.elements.namedItem("password") as HTMLInputElement;
      const password = input.value;
      input.value = "";
      const session = await invoke<number>("ssh_login", {
        team,
        key,
        password,
      });
      setId(session);
      localStorage.setItem(pin, key);
    } catch (err) {
      say(String(err));
    } finally {
      wait(false);
    }
  }
  function leave(message = "") {
    if (id) void invoke("ssh_close", { id }).catch(() => {});
    setId(0);
    reset();
    say(message);
  }
  if (id) return <Workspace id={id} team={team} leave={leave} />;
  return (
    <main className="instructor">
      <div className="bar">
        <button className="alt" disabled={busy} onClick={back}>
          <ArrowLeft />
          หน้าหลัก
        </button>
        <h2>เครื่องมือวิทยากร</h2>
      </div>
      <form onSubmit={submit}>
        <h1>เชื่อมต่อ SSH</h1>
        <p>หยุดรถก่อนตรวจ แล้วต่อ Wi-Fi ของรถคันที่ต้องการในระบบ</p>
        <div className="teams">
          {teams.map((t) => (
            <button
              key={t}
              type="button"
              className="alt"
              aria-pressed={team === t}
              disabled={busy}
              onClick={() => {
                reset();
                setTeam(t);
              }}
            >
              {t}
            </button>
          ))}
        </div>
        <p>jetson@10.42.0.1 / พอร์ต 22</p>
        {key && (
          <>
            <strong>ลายนิ้วมือ SSH ของเครื่องที่ตอบกลับ</strong>
            <code>{key}</code>
            {mismatch ? (
              <>
                <p role="alert">
                  กุญแจเปลี่ยนไป หยุดการเชื่อมต่อ ตรวจ Wi-Fi และเลขรถก่อน หากลงระบบใหม่
                  ให้ตรวจลายนิ้วมือที่รถก่อนลืมกุญแจเดิม
                </p>
                <button
                  type="button"
                  className="alt"
                  onClick={() => {
                    localStorage.removeItem(pin);
                    reset();
                  }}
                >
                  ลืมกุญแจเดิมและเริ่มตรวจใหม่
                </button>
              </>
            ) : (
              <>
                {!saved ? (
                  <>
                    <p>เทียบกับค่า SHA256 ใน LXTerminal บน {team} โดยใช้คำสั่ง</p>
                    <code>
                      ssh-keygen -lf /etc/ssh/ssh_host_ed25519_key.pub
                    </code>
                    <button
                      className="alt"
                      type="button"
                      aria-pressed={trusted}
                      onClick={() => trust(!trusted)}
                    >
                      <ShieldCheck />
                      {trusted ? "ยืนยันแล้ว" : "เลขรถและลายนิ้วมือตรงกัน"}
                    </button>
                  </>
                ) : (
                  <p>ตรงกับกุญแจที่บันทึกไว้สำหรับ {team}</p>
                )}
                {trusted && (
                  <label>
                    รหัส Linux ของ jetson
                    <input
                      name="password"
                      type="password"
                      autoComplete="off"
                      required
                      disabled={busy}
                    />
                  </label>
                )}
              </>
            )}
          </>
        )}
        {error && <p role="alert">{error}</p>}
        <div className="bar">
          {!mismatch && (
            <button disabled={busy || (!!key && !trusted)}>
              <KeyRound />
              {busy ? "กำลังตรวจสอบ…" : key ? "เข้าสู่ระบบ" : "ตรวจสอบกุญแจ SSH"}
            </button>
          )}
          {key && (
            <button
              type="button"
              className="alt"
              disabled={busy}
              onClick={reset}
            >
              ตรวจใหม่
            </button>
          )}
        </div>
        <small>ไม่บันทึกรหัสผ่าน ตัดการเชื่อมต่อเมื่อไม่มีการส่งคำสั่ง 5 นาที</small>
      </form>
    </main>
  );
}

function Workspace({
  id,
  team,
  leave,
}: {
  id: number;
  team: string;
  leave: (message?: string) => void;
}) {
  const [tab, select] = useState(0);
  const [results, setResults] = useState<Record<string, Result>>({});
  const [running, run] = useState("");
  const detailBox = useRef<HTMLDivElement>(null);
  const [detail, show] = useState("");
  const [service, choose] = useState(services[0]);
  const [paused, pause] = useState(false);
  const [filter, filterBy] = useState("");
  const [warnings, onlyWarnings] = useState(false);
  const logs = useRef<HTMLPreElement>(null);
  const [log, update] = useState("");
  const [notice, say] = useState("");
  const box = useRef<HTMLDivElement>(null);
  const terminal = useRef<Terminal | null>(null);
  const alive = useRef(true);
  const visible = log
    .split("\n")
    .filter(
      (line) =>
        line.toLowerCase().includes(filter.toLowerCase()) &&
        (!warnings ||
          /warn|error|fail|critical|exception|traceback/i.test(line)),
    )
    .join("\n");
  useEffect(() => {
    if (!paused && logs.current)
      logs.current.scrollTop = logs.current.scrollHeight;
  }, [visible, paused]);
  const runCommand = (cmd: string, automatic = false) =>
    invoke<[string, number]>("ssh_run", { id, cmd, automatic });
  useEffect(() => {
    const node = box.current!;
    const term = new Terminal({
      fontSize: 15,
      scrollback: 1500,
      theme: {
        background: getComputedStyle(node).getPropertyValue("--paper").trim(),
      },
      allowProposedApi: false,
    });
    const fit = new FitAddon();
    term.loadAddon(fit);
    term.open(node);
    terminal.current = term;
    let pending = Promise.resolve();
    function send(data: string, size?: number[]) {
      pending = pending
        .then(async () => {
          if (alive.current) await invoke("ssh_write", { id, data, size });
        })
        .catch((e) => {
          if (alive.current) leave(String(e));
        });
    }
    term.onData((data) => send(data));
    term.onResize(({ cols, rows }) => send("", [cols, rows]));
    const observer = new ResizeObserver(() => {
      if (node.clientWidth) fit.fit();
    });
    observer.observe(node);
    async function read() {
      try {
        while (alive.current) {
          const bytes = await invoke<number[]>("ssh_read", { id });
          if (alive.current && bytes.length)
            await new Promise<void>((done) =>
              term.write(new Uint8Array(bytes), done),
            );
        }
      } catch (e) {
        if (alive.current) leave(String(e));
      }
    }
    void read();
    return () => {
      alive.current = false;
      observer.disconnect();
      term.dispose();
    };
  }, [id]);
  useEffect(() => {
    if (tab === 1) terminal.current?.focus();
  }, [tab]);
  const logCommand =
    "journalctl -b -n 100 --no-pager -u " + service + ".service";
  useEffect(() => {
    if (tab !== 2 || paused) return;
    let stop = false,
      timer: number;
    async function poll() {
      try {
        const [text, code] = await runCommand(logCommand, true);
        if (!stop) update(scrub(text) || "ไม่มีข้อมูล (" + code + ")");
      } catch (e) {
        if (!stop) update(String(e));
      }
      if (!stop) timer = window.setTimeout(poll, 3000);
    }
    void poll();
    return () => {
      stop = true;
      clearTimeout(timer);
    };
  }, [id, tab, paused, service]);
  async function check(names: string[]) {
    say("");
    if (names.length > 1) {
      setResults({});
      show("");
    } else show(names[0]);
    for (const name of names) {
      if (!alive.current) return;
      run(name);
      try {
        const [text, code] = await runCommand(checks[name]);
        setResults((prev) => ({
          ...prev,
          [name]: { text: scrub(text.trim()) || "ไม่พบข้อมูล", ok: code === 0 },
        }));
      } catch (e) {
        setResults((prev) => ({
          ...prev,
          [name]: { text: String(e), ok: false },
        }));
      }
    }
    run("");
  }
  async function unlockRoute() {
    run("route");
    try {
      const [output, code] = await runCommand(
        "{ cd ~/jetbot-studio-1.0 2>/dev/null || cd ~/jetbot-studio-0.5; } && python3 jetbot_nstru/app/route_code.py",
      );
      say(code === 0 && /^[0-9]{6}$/.test(output.trim())
        ? "รหัสเส้นทาง " + output.trim() + " ใช้ครั้งเดียวภายใน 5 นาทีที่หน้าแข่ง"
        : "ออกรหัสไม่ได้ ตรวจว่าอัปเดตรถเป็น 1.0.1 แล้ว");
    } catch (e) {
      say(String(e));
    } finally {
      run("");
    }
  }
  async function copy(text: string) {
    try {
      await navigator.clipboard.writeText(text);
      say("คัดลอกแล้ว");
    } catch {
      say("เลือกข้อความแล้วกด Ctrl+C หรือ ⌘C");
    }
  }
  async function save() {
    const body =
      tab === 2
        ? service + "\n" + visible
        : Object.entries(results)
            .map(
              ([name, r]) =>
                name +
                " — " +
                (r.ok ? "คำสั่งสำเร็จ" : "ตรวจเพิ่มเติม") +
                "\n" +
                r.text,
            )
            .join("\n\n");
    try {
      say(
        "บันทึกที่ " +
          (await invoke<string>("ssh_export", {
            id,
            text: team + " / " + new Date().toISOString() + "\n" + body + "\n",
          })),
      );
    } catch (e) {
      say(String(e));
    }
  }
  useEffect(() => {
    if (detail) detailBox.current?.scrollIntoView({ block: "nearest" });
  }, [detail, results]);
  const report = detail
    ? checks[detail] +
      "\n\n" +
      (running === detail ? "กำลังตรวจ…" : results[detail]?.text || "")
    : "";
  return (
    <main className="instructor">
      <div className="bar">
        <h2>{team}</h2>
        <small>SSH / jetson</small>
        <button className="alt end" onClick={() => leave()}>
          <Unplug />
          ตัดการเชื่อมต่อ
        </button>
      </div>
      <nav className="bar">
        {["ตรวจระบบ", "Terminal", "บันทึกบริการ"].map((t, i) => {
          const Icon = [ClipboardCheck, TerminalSquare, ScrollText][i];
          return (
            <button
              className="alt"
              key={t}
              aria-pressed={tab === i}
              onClick={() => {
                select(i);
                say("");
              }}
            >
              <Icon />
              {t}
            </button>
          );
        })}
      </nav>
      {tab === 0 && (
        <>
          <div className="bar">
            <button
              disabled={!!running}
              onClick={() => check(Object.keys(checks))}
            >
              <Play />
              ตรวจทั้งหมด
            </button>
            <button
              className="alt"
              data-tip="บันทึกเฉพาะรายการที่ตรวจแล้วใน Downloads"
              disabled={!!running || !Object.keys(results).length}
              onClick={save}
            >
              <Download />
              บันทึกรายงาน
            </button>
            <button className="alt" disabled={!!running} onClick={unlockRoute}
              data-tip="ออกรหัสสำหรับการสาธิตหนึ่งรอบด้วยเส้นทางที่กำหนดไว้">
              <KeyRound />
              รหัสเส้นทาง
            </button>
          </div>
          <small>
            เลือกชื่อเพื่อตรวจทีละรายการ กดผลเพื่อดูคำสั่งและรายละเอียด สีเขียวหมายถึงคำสั่งสำเร็จ
            ตรวจมอเตอร์และเสียงจริงที่หน้า “ดูแลรถ”
          </small>
          {detail && (
            <div ref={detailBox} className="output">
              <div className="bar">
                <strong>{detail}</strong>
                <button className="alt end" onClick={() => copy(report)}>
                  <Copy />
                  คัดลอก
                </button>
                <button className="alt" onClick={() => show("")}>
                  ปิดผล
                </button>
              </div>
              <pre>{report}</pre>
            </div>
          )}
          <div className="checks">
            {Object.keys(checks).map((name) => {
              const r = results[name];
              return (
                <div key={name}>
                  <button
                    className="alt"
                    disabled={!!running}
                    data-tip={"ตรวจ " + name + " อีกครั้งและดูคำสั่ง"}
                    onClick={() => check([name])}
                  >
                    {name}
                  </button>
                  {running === name ? (
                    <small>กำลังตรวจ…</small>
                  ) : r ? (
                    <button
                      data-tip="ดูคำสั่งและผลตรวจ"
                      className={r.ok ? "pass" : "review"}
                      onClick={() => show(name)}
                    >
                      {r.ok ? <CircleCheck /> : <TriangleAlert />}
                      {r.ok
                        ? r.text.length <= 25
                          ? r.text.replaceAll("\n", " / ")
                          : "สำเร็จ"
                        : "ตรวจเพิ่ม"}
                    </button>
                  ) : (
                    <small>ยังไม่ตรวจ</small>
                  )}
                </div>
              );
            })}
          </div>
        </>
      )}
      <div hidden={tab !== 1}>
        <div className="bar">
          <small>คำสั่งทำงานบนรถจริง ระวังคำสั่งที่เปลี่ยนระบบ</small>
          <button className="alt end" onClick={() => terminal.current?.clear()}>
            ล้างจอ
          </button>
          <button
            className="alt"
            onClick={() => {
              const text = terminal.current?.getSelection();
              if (text) copy(text);
              else say("ลากเลือกข้อความใน Terminal ก่อน");
            }}
          >
            คัดลอกที่เลือก
          </button>
        </div>
        <div className="shell" ref={box} />
      </div>
      {tab === 2 && (
        <>
          <div className="bar">
            {services.map((s) => (
              <button
                className="alt"
                aria-pressed={service === s}
                key={s}
                onClick={() => {
                  choose(s);
                  pause(false);
                  update("");
                }}
              >
                {s}
              </button>
            ))}
          </div>
          <div className="bar">
            <input
              type="search"
              placeholder="ค้นหาใน 100 รายการล่าสุด"
              aria-label="ค้นหา Log"
              value={filter}
              onChange={(e) => filterBy(e.target.value)}
            />
            <button
              className="alt"
              aria-pressed={warnings}
              onClick={() => onlyWarnings(!warnings)}
            >
              คำเตือน / Error
            </button>
            <button className="alt" onClick={() => pause(!paused)}>
              {paused ? "อ่านต่อ" : "พัก"}
            </button>
            <button className="alt" disabled={!visible} onClick={save}>
              <Download />
              บันทึก .txt
            </button>
          </div>
          <small>อ่านทุก 3 วินาที กรองจากข้อความ ตรวจข้อมูลส่วนตัวก่อนแชร์</small>
          <pre ref={logs} className="logs">
            {visible || (log ? "ไม่มีรายการตรงกับตัวกรอง" : "กำลังอ่าน…")}
          </pre>
        </>
      )}
      {notice && <div role="status">{notice}</div>}
    </main>
  );
}
