import "./tooltip.js";
import { useState, useEffect, useRef, lazy, Suspense } from "react";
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

import { LockKeyhole, Minus, Square, X, Trophy } from "lucide-react";
import { version } from "../src-tauri/tauri.conf.json";
import { readStored } from "./storage";
import { Scores } from "./Scores";
import "./style.css";

const Instructor = lazy(() => import("./Instructor"));

type Robot = {
  deviceId: string;
  ssid: string;
  status?: string;
  nickname?: string;
};
const savedKey = "studio.team";
type Profile = Robot & { nickname: string; auto: boolean; color?: string };
function isProfile(value: unknown): value is Profile {
  const p = value as Profile;
  return !!p && typeof p.deviceId === "string" && !!p.deviceId &&
    typeof p.ssid === "string" && !!p.ssid && typeof p.nickname === "string" &&
    typeof p.auto === "boolean" &&
    (p.color === undefined || (typeof p.color === "string" && /^var\(--team-[1-8]\)$/.test(p.color)));
}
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
  const [stored] = useState(() => readStored<Profile | null>(savedKey, isProfile, null));
  const [profile, setProfile] = useState(stored.value);
  const [nickname, setNickname] = useState(profile?.nickname || "");
  const [color, setColor] = useState(profile?.color || "var(--team-1)");
  const [instructor, openInstructor] = useState(false);
  const [score, setScore] = useState(false);
  const [forget, setForget] = useState(false);
  const [auto, setAuto] = useState(profile?.auto ?? false);
  function save() {
    if (!robot || stored.blocked) return;
    const record = { ...robot, nickname: nickname.trim(), auto, color };
    try {
      localStorage.setItem(savedKey, JSON.stringify(record));
    } catch {
      setFailed(true);
      say("บันทึกข้อมูลรถไม่ได้ ตรวจพื้นที่ว่าง");
      return;
    }
    setProfile(record);
    setFailed(false);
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
  const [failed, setFailed] = useState(false);
  useEffect(() => {
    function disconnected() {
      setRobot(undefined);
      setNames([]);
      select("");
      setForget(false);
      setScore(false);
      openInstructor(false);
      setFailed(true);
      say("ขาดการเชื่อมต่อกับรถ ตรวจ Wi-Fi แล้วเชื่อมต่ออีกครั้ง");
    }
    window.addEventListener("studio-link-timeout", disconnected);
    return () => window.removeEventListener("studio-link-timeout", disconnected);
  }, []);
  async function perform(
    task: () => Promise<void>,
    label = "กำลังเตรียมการเชื่อมต่อ",
    opening = false,
  ) {
    setProgress(label);
    setBusy(true);
    setFailed(false);
    say("");
    try {
      await task();
    } catch (e) {
      if (!opening) setRobot(undefined);
      setFailed(true);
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
    }, "กำลังเปิดหน้าต่าง", true);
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
        <div className="studio-name">
          <strong>JetBot Studio</strong>
          <small data-tip="เวอร์ชันของแอป Desktop">v{version}</small>
        </div>
        <span>NSTRU Mini Bootcamp</span>
        <div className="window">
          <button aria-label="ย่อ" data-tip="ย่อหน้าต่าง" onClick={() => getCurrentWindow().minimize()}>
            <Minus />
          </button>
          <button
            aria-label="สลับโหมดเต็มจอ" data-tip="สลับระหว่างหน้าต่างและเต็มจอ"
            onClick={() => toggleFullscreen()}
          >
            <Square />
          </button>
          <button aria-label="ปิด" data-tip="ปิดหน้าต่าง" onClick={askExit}>
            <X />
          </button>
        </div>
      </header>
      {instructor ? (
        <Suspense fallback={<div role="status">กำลังเปิดเครื่องมือ…</div>}>
          <Instructor initial={selected} back={() => openInstructor(false)} />
        </Suspense>
      ) : score ? (
        <Scores back={() => setScore(false)} />
      ) : (
        <main>
          <section>
            {profile ? (
              <>
                <h1 style={{ borderInlineStart: "6px solid " + (profile.color ?? "var(--team-1)"), paddingInlineStart: 12 }}>
                  {profile.nickname || profile.ssid}
                </h1>
                <p>
                  {profile.ssid} / ID {profile.deviceId.slice(0, 8)}
                </p>
                <button className={robot ? "alt" : ""} data-tip="เชื่อมต่อ Wi-Fi ของรถที่บันทึกไว้ แล้วตรวจรหัสเครื่อง" disabled={busy} onClick={reconnect}>
                  <Wifi /> เชื่อมต่อรถประจำทีม
                </button>
                <button data-tip="เลือกทีมใหม่โดยไม่เปลี่ยนเจ้าของรถ"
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
                      <button className="alt" data-tip="กลับไปใช้รถประจำทีมเดิม" onClick={() => setForget(false)}>ยกเลิก</button>
                      <button data-tip="ลบข้อมูลรถบนคอมเครื่องนี้เท่านั้น"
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
                <button data-tip="ค้นหา Wi-Fi ของ JetBot ในห้อง"
                  className={selected ? "alt" : ""}
                  disabled={busy}
                  onClick={scan}
                >
                  <Radar /> ค้นหา JetBot
                </button>
              </>
            )}
            <button data-tip="ฝึกขับและสอน AI บนคอมโดยไม่ต้องเปิดรถ"
              className="alt"
              onClick={() => perform(() => invoke<void>("demo"), "กำลังเปิดสนามจำลอง", true)}
              disabled={busy}
            >
              <MonitorPlay /> เปิดสนามจำลอง
            </button>
            <button data-tip="กรอกผลสองรอบและจัดอันดับทีม"
              className="alt"
              disabled={busy}
              onClick={() => setScore(true)}
            >
              <Trophy /> บันทึกคะแนน 8 ทีม
            </button>
            <button className="alt" disabled={busy} data-tip="ตรวจระบบและเปิด Terminal ด้วย SSH ของวิทยากร" onClick={() => openInstructor(true)}>
              <LockKeyhole /> เครื่องมือวิทยากร
            </button>
            <div className="list">
              {!profile &&
                names.map((name) => (
                  <button data-tip="เลือกชื่อที่ตรงกับจอรถแล้วตรวจการเชื่อมต่อ"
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
                <button data-tip="เปิดหน้าตั้งค่าบนรถและยืนยันด้วย KEY1" disabled={busy} onClick={()=>launch(false)}>
                  {robot.status === "setup" ? "ตั้งชื่อรถใหม่" : "ยืนยันเครือข่ายใหม่"}
                </button>
                <button data-tip="กลับไปเลือก Wi-Fi หลังตั้งชื่อรถ"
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
                <button data-tip="ขับรถ ปรับจูน หรือขอเปลี่ยนเครื่องควบคุม" disabled={busy} onClick={() => launch(false)}>
                  เปิดหน้าควบคุม <ArrowRight />
                </button>
                <button data-tip="ดูภาพกล้องและสถานะโดยไม่สั่งรถ"
                  disabled={busy}
                  className="alt"
                  onClick={() => launch(true)}
                >
                  <MonitorPlay /> เปิดจอผู้ชม
                </button>
                <details className="settings">
                  <summary>ตั้งค่ารถคันนี้</summary>
                  <label>
                    ชื่อเล่นรถบนเครื่องนี้
                    <input data-tip="ตั้งชื่อที่จำง่ายบนคอมเครื่องนี้"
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
                      <button data-tip="เลือกสีประจำทีมบนคอมเครื่องนี้"
                        key={c}
                        aria-label={"สี " + (i + 1)}
                        aria-pressed={color === c}
                        style={{ background: c, color: "var(--paper)" }}
                        onClick={() => setColor(c)}
                      >{i + 1}</button>
                    ))}
                  </div>
                  <button data-tip="ให้แอปเชื่อม Wi-Fi ของทีมอัตโนมัติเมื่อเปิด"
                    aria-pressed={auto}
                    className="alt"
                    onClick={() => setAuto(!auto)}
                  >
                    {auto ? "✓" : "○"} ต่อ Wi-Fi รถเมื่อเปิดแอป
                  </button>
                  <button data-tip="บันทึกชื่อ สี และการเชื่อมต่อของรถบนเครื่องนี้" className="alt" disabled={busy || stored.blocked} onClick={save}>
                    จำรถและบันทึก
                  </button>
                </details>
              </>
            ) : (
              <>
                <p>
                  ต่อ Wi-Fi {selected || "ของรถ"} บนเครื่องนี้
                  <br />
                  แล้วตรวจว่าได้รถถูกคัน
                </p>
                <button data-tip="ตรวจว่าต่อรถถูกคันและกล้องพร้อม"
                  className={selected && !profile ? "" : "alt"}
                  disabled={busy}
                  onClick={inspect}
                >
                  <Radio />
                  ตรวจการเชื่อมต่อ
                </button>
              </>
            )}
            {stored.warning && <p role="alert">{stored.warning}</p>}
            <div role="status" className={failed ? "bad" : ""}>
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
          <button data-tip="กลับไปใช้แอปต่อ" className="alt" onClick={() => dialog.current?.close()}>ยกเลิก</button>
          <button data-tip="ปิดโปรแกรมและหน้าต่างของ Studio" className="danger" onClick={() => invoke("confirm_exit").catch(() => setExitError(true))}>ออกจากแอป</button>
        </div>
      </dialog>
      <footer>JetBot Studio สำหรับการทดลองในห้องอบรม</footer>
    </>
  );
}
createRoot(document.getElementById("root")!).render(<Studio />);
