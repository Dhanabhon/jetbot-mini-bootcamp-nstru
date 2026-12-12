import { useState, useEffect, useRef } from "react";
import { createRoot } from "react-dom/client";
import { invoke } from "@tauri-apps/api/core";
import {
  Bot,
  Radar,
  Wifi,
  Radio,
  MonitorPlay,
  ArrowRight,
  CircleCheck,
  LoaderCircle,
} from "lucide-react";
import { getCurrentWindow } from "@tauri-apps/api/window";
import { Minus, Square, X, Trophy } from "lucide-react";
import { Scores } from "./Scores";
import "./style.css";

type Robot = {
  deviceId: string;
  ssid: string;
  status?: string;
  nickname?: string;
};
const savedKey = "studio.team";
type Profile = Robot & { nickname: string; auto: boolean; color: string };
async function toggleFullscreen() {
  const current = getCurrentWindow();
  await current.setFullscreen(!(await current.isFullscreen()));
}

function Studio() {
  const dialog = useRef<HTMLDialogElement>(null);
  const [exitError, setExitError] = useState(false);
  function askExit() {
    if (dialog.current?.open) return;
    setExitError(false);
    dialog.current?.showModal();
  }
  useEffect(() => {
    window.addEventListener("studio-request-exit", askExit);
    return () => window.removeEventListener("studio-request-exit", askExit);
  }, []);
  const [profile, setProfile] = useState<Profile | null>(() =>
    JSON.parse(localStorage.getItem(savedKey) || "null"),
  );
  const [nickname, setNickname] = useState(profile?.nickname || "");
  const [color, setColor] = useState(profile?.color || "var(--team-1)");
  const [score, setScore] = useState(false);
  const [forget, setForget] = useState(false);
  const [auto, setAuto] = useState(profile?.auto ?? false);
  function save() {
    if (!robot) return;
    const record = { ...robot, nickname: nickname.trim(), auto, color };
    localStorage.setItem(savedKey, JSON.stringify(record));
    setProfile(record);
    say("จำรถบนเครื่องนี้แล้ว");
  }
  function reconnect() {
    if (!profile) return;
    select(profile.ssid);
    return perform(async () => {
      const r = await invoke<Robot>("reconnect", {
        expected: profile.ssid,
        id: profile.deviceId,
      });
      if (r.deviceId !== profile.deviceId || r.ssid !== profile.ssid)
        throw Error("รถไม่ตรงกับที่บันทึก");
      setRobot(r);
    });
  }
  useEffect(() => {
    if (profile?.auto) reconnect();
  }, []);

  const [names, setNames] = useState<string[]>([]);
  const [selected, select] = useState(profile?.ssid || "");
  const [robot, setRobot] = useState<Robot>();
  const [progress, setProgress] = useState("กำลังตรวจการเชื่อมต่อ");
  const [busy, setBusy] = useState(false);
  const [message, say] = useState("");
  async function perform(
    task: () => Promise<void>,
    label = "กำลังเตรียมการเชื่อมต่อ",
  ) {
    setProgress(label);
    setBusy(true);
    say("");
    try {
      await task();
    } catch (e) {
      setRobot(undefined);
      say(String(e));
    } finally {
      setBusy(false);
    }
  }
  function scan() {
    setNames([]);
    select("");
    setRobot(undefined);
    return perform(async () => {
      const results = await invoke<string[]>("scan");
      setNames(results);
      if (!results.length)
        say("ไม่พบชื่อรถ ลองเปิด Wi-Fi ตรวจสิทธิ์ตำแหน่งที่ตั้ง หรือต่อ Wi-Fi ของรถเอง");
    });
  }
  function inspect() {
    return perform(async () => {
      const found = await invoke<Robot>("inspect", { expected: selected });
      if (
        profile &&
        (profile.ssid !== found.ssid || profile.deviceId !== found.deviceId)
      )
        throw Error("รถไม่ตรงกับที่จำไว้ หยุดการเชื่อมต่อ");
      if (!profile) setNickname(found.nickname || "");
      select(found.ssid);
      setRobot(found);
    });
  }
  function launch(live: boolean) {
    return perform(async () => {
      await invoke("launch", { expected: selected, id: robot?.deviceId, live });
    });
  }
  return (
    <>
      <header
        data-tauri-drag-region
        onDoubleClick={(e) => {
          if (e.target === e.currentTarget) toggleFullscreen();
        }}
      >
        <Bot size={29} />
        <strong>JetBot Studio</strong>
        <span>NSTRU Mini Bootcamp</span>
        <div className="window">
          <button title="ย่อ" onClick={() => getCurrentWindow().minimize()}>
            <Minus />
          </button>
          <button
            title="สลับโหมดเต็มจอ"
            onClick={() => toggleFullscreen()}
          >
            <Square />
          </button>
          <button title="ปิด" onClick={askExit}>
            <X />
          </button>
        </div>
      </header>
      {score ? (
        <Scores back={() => setScore(false)} />
      ) : (
        <main>
          <section>
            {profile ? (
              <>
                <h1 style={{ color: profile.color }}>
                  {profile.nickname || profile.ssid}
                </h1>
                <p>
                  {profile.ssid} / ID {profile.deviceId.slice(0, 8)}
                </p>
                <button disabled={busy} onClick={reconnect}>
                  <Wifi /> เชื่อมต่อรถประจำทีม
                </button>
                <button
                  className="alt"
                  disabled={busy}
                  onClick={() => setForget(true)}
                >
                  เปลี่ยนรถ
                </button>
                {forget && (
                  <div className="confirm">
                    ลืมรถที่จำไว้บนเครื่องนี้? สิทธิ์ควบคุมบนรถยังอยู่
                    <div className="tools">
                      <button onClick={() => setForget(false)}>ยกเลิก</button>
                      <button
                        className="danger"
                        onClick={() => {
                          localStorage.removeItem(savedKey);
                          setProfile(null);
                          select("");
                          setRobot(undefined);
                          setNames([]);
                          setNickname("");
                          setAuto(false);
                          setForget(false);
                          say("");
                        }}
                      >
                        ลืมรถ
                      </button>
                    </div>
                  </div>
                )}
              </>
            ) : (
              <>
                <h1>ค้นหาหุ่นยนต์</h1>
                <p>เปิดรถแล้วหาชื่อ Wi-Fi ที่ตรงกับเลขบนจอรถ</p>
                <button
                  className={selected ? "alt" : ""}
                  disabled={busy}
                  onClick={scan}
                >
                  <Radar /> ค้นหา JetBot
                </button>
              </>
            )}
            <button
              className="alt"
              onClick={() => perform(() => invoke<void>("demo"))}
              disabled={busy}
            >
              <MonitorPlay /> เปิดสนามจำลอง
            </button>
            <button
              className="alt"
              disabled={busy}
              onClick={() => setScore(true)}
            >
              <Trophy /> บันทึกคะแนน 8 ทีม
            </button>
            <div className="list">
              {!profile &&
                names.map((name) => (
                  <button
                    key={name}
                    className={selected === name ? "row chosen" : "row"}
                    disabled={busy}
                    onClick={() => {
                      select(name);
                      setRobot(undefined);
                      say("");
                    }}
                  >
                    <Wifi />
                    {name}
                    {selected === name ? <CircleCheck /> : <ArrowRight />}
                  </button>
                ))}
            </div>
          </section>
          <section className="panel">
            <div className={robot ? "compact" : "radar"}>
              <Bot size={65} strokeWidth={1.6} />
            </div>
            <h2>{selected || "ตรวจรถที่เชื่อมต่ออยู่"}</h2>
            {robot &&
            (robot.status === "setup" || robot.status === "confirm") ? (
              <>
                <p>ตรวจเลขประจำเครื่อง {robot.deviceId.slice(0, 8)} บนรถ</p>
                <button disabled={busy} onClick={()=>launch(false)}>
                  {robot.status === "setup" ? "ตั้งชื่อรถใหม่" : "ยืนยันเครือข่ายใหม่"}
                </button>
                <button
                  className="alt"
                  disabled={busy}
                  onClick={()=>{select("");setRobot(undefined);setNames([])}}
                >
                  ตรวจการเชื่อมต่อใหม่
                </button>
              </>
            ) : robot ? (
              <>
                <p>ได้รับภาพจากกล้องแล้ว / ID {robot.deviceId.slice(0, 8)}</p>
                <button disabled={busy} onClick={() => launch(false)}>
                  เปิดหน้าควบคุม <ArrowRight />
                </button>
                <button
                  disabled={busy}
                  className="alt"
                  onClick={() => launch(true)}
                >
                  <MonitorPlay /> เปิดจอผู้ชม
                </button>
                <label>
                  ชื่อเล่นรถบนเครื่องนี้
                  <input
                    placeholder="เช่น สายฟ้า"
                    value={nickname}
                    maxLength={24}
                    onChange={(e) => setNickname(e.target.value)}
                  />
                </label>
                <div className="colors">
                  {[
                    "var(--team-1)",
                    "var(--team-2)",
                    "var(--team-3)",
                    "var(--team-4)",
                    "var(--team-5)",
                    "var(--team-6)",
                    "var(--team-7)",
                    "var(--team-8)",
                  ].map((c, i) => (
                    <button
                      key={c}
                      aria-label={"สี " + (i + 1)}
                      aria-pressed={color === c}
                      style={{ background: c }}
                      onClick={() => setColor(c)}
                    />
                  ))}
                </div>
                <button
                  aria-pressed={auto}
                  className="alt"
                  onClick={() => setAuto(!auto)}
                >
                  {auto ? "✓" : "○"} ต่อ Wi-Fi รถเมื่อเปิดแอป
                </button>
                <button className="alt" disabled={busy} onClick={save}>
                  จำรถและบันทึก
                </button>
              </>
            ) : (
              <>
                <p>
                  ต่อ Wi-Fi {selected || "ของรถ"} บนเครื่องนี้
                  <br />
                  แล้วตรวจว่าได้รถถูกคัน
                </p>
                <button
                  className={selected ? "" : "alt"}
                  disabled={busy}
                  onClick={inspect}
                >
                  <Radio />
                  ตรวจการเชื่อมต่อ
                </button>
              </>
            )}
            <div role="status">
              {busy ? (
                <>
                  <LoaderCircle className="spin" /> {progress}
                </>
              ) : (
                message
              )}
            </div>
          </section>
        </main>
      )}
      <dialog className="exit" ref={dialog} aria-labelledby="exit-title" aria-describedby="exit-description">
        <h2 id="exit-title">ออกจาก JetBot Studio?</h2>
        <p id="exit-description">หน้าควบคุมและจอผู้ชมจะปิดด้วย ถ้าเริ่มแข่งด้วย KEY1 รถจะยังวิ่งต่อ</p>
        {exitError && <p role="alert">ปิดแอปไม่ได้ กรุณาลองอีกครั้ง</p>}
        <div className="tools">
          <button className="alt" onClick={() => dialog.current?.close()}>ยกเลิก</button>
          <button className="danger" onClick={() => invoke("confirm_exit").catch(() => setExitError(true))}>ออกจากแอป</button>
        </div>
      </dialog>
      <footer>JetBot Studio 0.2 สำหรับการทดลองในห้องอบรม</footer>
    </>
  );
}
createRoot(document.getElementById("root")!).render(<Studio />);
