"""The /live page: a read-only screen for a projector, laid out like the mission demo clip.

Camera picture, a copy of what the code sent to the OLED, the Net Time estimate and what the FSM is doing,
updated four times a second. It only GETs /live/state, which never counts as the control page's heartbeat:
the robot still stops when the control page closes, however many /live screens are open.

Python 3.6 compatible.
"""
import html
import json
import socket

from .page import replace_required
from ..battery import battery_labels
from . import reconnect

LIVE_PAGE = """<!doctype html><html lang="th"><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>TITLE · Live</title>
<style>
  :root { --bg:#ecf1ea; --card:#fbfcf9; --edge:#d9e2d6; --ink:#16261d; --muted:#5d6e63; --accent:#17633e;
          --accent-soft:#dcebe0; --warn:#963426; --oled:#0d1618; --oled-ink:#9be6f2; --oled-dim:#7fa3aa;
          --font:"Sarabun","Noto Sans Thai","IBM Plex Sans Thai","Leelawadee UI","Thonburi",system-ui,sans-serif;
          --mono:"JetBrains Mono","SFMono-Regular",Menlo,Consolas,monospace; }
  * { box-sizing:border-box; }
  body { margin:0; min-height:100vh; background:var(--bg); color:var(--ink); font:16px/1.45 var(--font); }
  .wrap { max-width:1500px; margin:0 auto; padding:clamp(16px,2.4vw,36px); display:grid;
          gap:clamp(12px,1.5vw,22px); grid-template-columns:minmax(0,1.45fr) minmax(300px,1fr);
          grid-template-areas:"head head" "cam oled" "cam net" "bar bar"; }
  @media (min-width:901px) {  /* a projector shows everything on one screen: the camera shrinks to fit */
    .wrap { height:100vh; grid-template-rows:auto auto minmax(0,1fr) auto; }
    .cam { grid-template-rows:auto minmax(0,1fr); }
    .cam img { height:100%; aspect-ratio:auto; }
    .oled, .net { overflow:auto; } }
  @media (min-width:901px) and (max-height:959px) { ol.events { display:none; } }  /* 1080p shows them */
  @media (min-width:901px) and (max-height:780px) {  /* 720p projectors */
    .wrap { gap:10px; padding:12px 20px; } h1 { font-size:24px; margin:4px 0 0; } .card { padding:12px; gap:8px; }
    .bezel { padding:8px 14px; } .bezel strong { font-size:28px; margin:2px 0; }
    .rows dt, .rows dd { padding:4px 10px; } .rows .total { padding:6px 10px; margin-top:4px; } }
  @media (max-width:900px) { .wrap { grid-template-columns:minmax(0,1fr); grid-template-areas:"head" "cam" "oled" "net" "bar"; } }
  header { grid-area:head; }
  .pill { display:inline-flex; align-items:center; gap:8px; padding:4px 12px; border-radius:999px;
          background:var(--accent-soft); color:var(--accent); font-size:14px; font-weight:700; letter-spacing:.08em; }
  .pill i { width:8px; height:8px; border-radius:50%; background:var(--accent); animation:pulse 1.6s ease-in-out infinite; }
  body.offline .pill { background:#f4dcd6; color:var(--warn); } body.offline .pill i { background:var(--warn); animation:none; }
  @keyframes pulse { 50% { opacity:.25; } }
  @media (prefers-reduced-motion:reduce) { .pill i { animation:none; } }
  h1 { margin:8px 0 2px; font-size:clamp(26px,2.8vw,42px); line-height:1.15; letter-spacing:-.01em; }
  .sub { margin:0; color:var(--muted); }
  .card { background:var(--card); border:1px solid var(--edge); border-radius:16px; padding:clamp(14px,1.4vw,22px);
          display:grid; gap:12px; align-content:start; min-width:0; }
  .card h2 { margin:0; font-size:15px; display:flex; justify-content:space-between; gap:12px; align-items:baseline; }
  .card h2 small { color:var(--muted); font-weight:400; font-size:14px; text-align:right; }
  .cam { grid-area:cam; }
  .cam img { width:100%; aspect-ratio:4/3; object-fit:contain; border-radius:10px; background:#cfd7cc; display:block; }
  .oled { grid-area:oled; }
  .bezel { background:var(--oled); border-radius:14px; padding:14px 18px; font-family:var(--mono); color:var(--oled-ink);
           box-shadow:inset 0 0 0 3px #22333a, 0 8px 18px -10px rgba(13,22,24,.6); }
  #oled_battery { float:right;text-align:right;white-space:pre-line;font-size:16px;line-height:1.5;margin-left:8px }
  .bezel .tag, .bezel .clock { color:var(--oled-dim); font-size:14px; letter-spacing:.06em; }
  .bezel strong { display:block; margin:6px 0; font-size:clamp(28px,3vw,46px); font-weight:700; line-height:1.1;
                  overflow-wrap:anywhere; text-shadow:0 0 12px rgba(155,230,242,.35); }
  ol.events { margin:0; padding:0; list-style:none; font:14px/1.6 var(--mono); color:var(--muted); }
  ol.events li:last-child { color:var(--ink); font-weight:700; }
  .net { grid-area:net; }
  .rows { display:grid; grid-template-columns:1fr auto; margin:0; font-variant-numeric:tabular-nums; }
  .rows dt, .rows dd { margin:0; padding:6px 10px; border-bottom:1px solid var(--edge); transition:background-color .3s; }
  .rows dd { text-align:right; font-weight:600; }
  .rows .pen { color:var(--muted); font-size:14px; }
  .rows .hit { background:var(--accent-soft); }
  .rows .total { border:0; margin-top:6px; padding:10px; background:var(--accent-soft); font-size:clamp(18px,1.6vw,24px); font-weight:700; }
  .rows dt.total { border-radius:10px 0 0 10px; } .rows dd.total { border-radius:0 10px 10px 0; color:var(--accent); }
  .bar { grid-area:bar; display:flex; flex-wrap:wrap; gap:12px 20px; align-items:center; justify-content:space-between; }
  #status { margin:0; font-size:clamp(18px,1.7vw,26px); font-weight:700; }
  body.offline #status { color:var(--warn); }
  .chips { display:flex; flex-wrap:wrap; gap:8px; }
  .chips span { border:1px solid var(--edge); border-radius:999px; padding:5px 12px; font-size:14px; background:#fff;
                font-variant-numeric:tabular-nums; }
  .chips .off { color:var(--warn); border-color:#e7b9af; }
</style>
<div class="wrap">
  <header>
    <span class="pill"><i></i>LIVE</span>
    <h1>TITLE</h1>
    <p class="sub">JetBot Mini · ROBOT · <span id="tab"></span></p>
  </header>
  <section class="card cam" aria-labelledby="cam_h">
    <h2 id="cam_h">มุมกล้องของหุ่นยนต์ <small>IMX219 · ภาพจริง · สิ่งที่โค้ดเห็น</small></h2>
    <img id="cam" src="/stream" alt="ภาพสดจากกล้องหุ่นยนต์ พร้อมกรอบเส้นและป้ายที่โค้ดตรวจเจอ">
  </section>
  <section class="card oled" aria-labelledby="oled_h">
    <h2 id="oled_h">จอ OLED บนหุ่นยนต์</h2>
    <div class="bezel" role="img" aria-live="polite" aria-label="ข้อความบนจอ OLED">
      <span id="oled_battery"></span><div class="tag">JETBOT MINI</div><strong id="oled">—</strong><div class="clock" id="oled_t">t = 0.0 s</div>
    </div>
    <ol class="events" id="events" aria-label="เหตุการณ์ล่าสุดของ FSM"></ol>
  </section>
  <section class="card net" aria-labelledby="net_h">
    <h2 id="net_h">Net Time = เวลาวิ่ง + Penalty − Bonus <small>ประมาณจากสิ่งที่โค้ดทำ<br>กรรมการเป็นผู้ตัดสิน</small></h2>
    <dl class="rows">
      <dt>เวลาวิ่ง</dt><dd id="r_time">0.0 วิ</dd>
      <dt id="l_signs">อ่านป้ายถูก + แสดงบน OLED</dt><dd id="r_signs">0</dd>
      <dt id="l_stop">หยุดที่ STOP ครบ 3 วิ</dt><dd id="r_stop">0</dd>
      <dt id="l_park">จอดสนิทที่ PARKING</dt><dd id="r_park">0</dd>
      <dt class="pen">Penalty: เลี้ยวผิด +10 · หลุดเส้น +5 · ชนเสา +3</dt><dd class="pen">กรรมการนับ</dd>
      <dt class="total">Net Time</dt><dd class="total" id="r_net">0.0 วิ</dd>
    </dl>
  </section>
  <section class="card bar" aria-label="สถานะ">
    <p id="status" aria-live="polite">กำลังเชื่อมต่อหุ่นยนต์…</p>
    <div id="c_progress"></div>
    <div class="chips"><span id="c_mode">—</span><span id="c_conn">—</span><span id="c_batt">แบต —</span><span id="c_limit">≤ 90 วิ / รอบ</span></div>
  </section>
</div>
<script>
const $ = id => document.getElementById(id);
const SIGN = {LEFT: "เลี้ยวซ้าย", RIGHT: "เลี้ยวขวา", STRAIGHT: "ตรงไป", STOP: "หยุด", PARKING: "จอด"};
const STEP = {
  FOLLOW:"ตามเส้น", SEARCH:"ค้นหาเส้น", ALIGN:"จัดแนวรถ", THINK:"หยุดตัดสินใจ",
  PARK_OFFSET:"ขยับเข้าจอด", FAILED:"หยุดตรวจเส้นทาง", FINISH:"จบภารกิจ", GO:"ออกตัว",
  START:"เริ่ม", STALL:"ล้อติด", SIGN:"ป้าย", SKIP:"ข้าม", EXPIRED:"หมดอายุ", READ:"อ่านป้าย",
  ROUTE:"เส้นทาง", LOST:"หลุดเส้น", WAIT:"รอ", GREEN:"จุดเขียว", PAUSE:"พัก", RESUME:"วิ่งต่อ",
  CROSS: "ถึงสี่เหลี่ยมเขียว → วิ่งข้ามจุดตัด", TURN_LEFT: "เลี้ยวซ้ายที่จุดตัด", TURN_RIGHT: "เลี้ยวขวาที่จุดตัด",
  STOP_WAIT: "หยุดนิ่ง 3 วินาทีที่ป้าย STOP", PARK_APPROACH: "เข้าจอดที่ PARKING", DONE: "จอดแล้ว จบภารกิจ",
};
let unscored = false;
let base = 0, baseAt = 0, shown = 0, running = false, bonus = 0, offline = false;
let last = {signs: 0, stops: 0, parked: false};

function localized(text) {
  return text.replace(/\\b[A-Z_]+\\b/g, key => STEP[key] || SIGN[key] || key);
}
function describe(m) {
  if (!m) return "โปรแกรมนี้ไม่มีแท็บภารกิจ เปิด jetbot_app.py หรือ 07_race_runner.py";
  if (!m.running) return localized(m.message || "") || "รอ Start ที่แท็บ 6–7 ภารกิจ";
  if (m.mode === "FOLLOW")
    return m.pending ? "อ่านป้าย" + (SIGN[m.pending] || m.pending) + "ล่วงหน้า → รอสี่เหลี่ยมเขียวแล้วทำตามป้าย"
                     : "เดินตามเส้นดำ มองหาป้ายข้างหน้า";
  return STEP[m.mode] || m.mode;
}
function seconds(t) { return t.toFixed(1) + " วิ"; }
function flash(id, on) { $(id).classList.toggle("hit", on); $(id.replace("l_", "r_")).classList.toggle("hit", on); }

function render(s) {
  $("tab").textContent = "แท็บที่เปิด: " + s.active;
  $("oled_battery").textContent=(s.batteryLabels||["--.--V","--%"]).join("\\n");
  $("oled").textContent = localized(s.oled || "") || "—";
  $("c_batt").textContent = s.battery == null ? "แบต —" : "แบต " + s.battery.toFixed(2) + " V";
  const keyRun = !s.connected && s.mission && s.mission.running;  // only a KEY1 run drives with no control page
  $("c_conn").textContent = s.connected ? "หน้าควบคุมเปิดอยู่" : keyRun ? "วิ่งด้วยปุ่ม KEY1" : "หน้าควบคุมปิด รถไม่วิ่ง";
  $("c_conn").className = s.connected || keyRun ? "" : "off";
  const m = s.mission;
  $("status").textContent = describe(m);
  if (!m) { $("c_mode").textContent = "ไม่มีภารกิจ"; return; }
  $("c_mode").textContent = (m.watch_only ? "ดูอย่างเดียว (มอเตอร์ไม่หมุน)" : "วิ่งจริง") + " · " + (STEP[m.mode] || m.mode);
  $("c_limit").hidden=!!m.classroom;
  const names={LEFT:"ซ้าย",RIGHT:"ขวา",PARKING:"เข้าจอด",STOP:"หยุดแล้วตรง"};
  $("c_progress").textContent=m.classroom?
    "คำสั่งที่แยก "+(m.junctions.map((x,i)=>(i+1)+" "+(names[x]||SIGN[x]||x)).join(" / ")||"รอแยกแรก")+
    "   วางใหม่ "+m.replacements+" ครั้ง"+(m.mode==="DONE"?"   จอดแล้ว":""):"";
  if (m.running && !running) shown = 0;  // a new run
  running = m.running;
  base = m.running || !m.result ? m.elapsed : m.result.elapsed;
  baseAt = performance.now();
  unscored = m.classroom && !m.scored;
  const b = unscored ? {signs:0,stops:0,parked:false} : m.bonus;
  for (const id of ["l_signs","r_signs","l_stop","r_stop"]) $(id).hidden=!!m.classroom;
  if(m.classroom && unscored)$("c_mode").textContent+=" · ไม่นับคะแนน";
  bonus = (m.classroom ? 0 : 2 * b.signs + 2 * b.stops) + (b.parked ? 3 : 0);
  $("r_signs").textContent = b.signs ? "−2 × " + b.signs : "0";
  $("r_stop").textContent = b.stops ? "−" + 2 * b.stops : "0";
  $("r_park").textContent = b.parked ? "−3" : "0";
  flash("l_signs", b.signs > last.signs); flash("l_stop", b.stops > last.stops); flash("l_park", b.parked && !last.parked);
  last = b;
  $("events").replaceChildren(...m.events.slice(-5).map(e => {
    const li = document.createElement("li"); li.textContent = localized(e); return li;
  }));
}

function tick() {  // the timer runs smoothly between polls
  const t = running ? Math.max(shown, base + (performance.now() - baseAt) / 1000) : base;
  shown = t;
  $("r_time").textContent = seconds(t);
  $("r_net").textContent = unscored ? "—" : seconds(t - bonus);
  $("oled_t").textContent = "t = " + t.toFixed(1) + " s";
  requestAnimationFrame(tick);
}

let lastLive = performance.now();
let liveId = new URLSearchParams(location.hash.slice(1)).get("id") || START_DEVICE;
async function poll() {
  if(linkLoss.expired(lastLive))return;
  const request=new AbortController();
  const timeout=setTimeout(()=>request.abort(),900);
  try {
    const res = await fetch("/live/state", {cache: "no-store", signal:request.signal});
    if (!res.ok) throw new Error(res.status);
    const data=await res.json();
    if(linkLoss.expired(lastLive))return;
    if(request.signal.aborted || (liveId && data.deviceId!==liveId))throw Error("vehicle");
    if(data.deviceId)liveId=data.deviceId;
    render(data);
    lastLive=performance.now();
    linkLoss.close();
    if (offline) { offline = false; $("cam").src = "/stream?t=" + Date.now(); }  // reopen: the old stream ended
  } catch (e) {
    if(performance.now()-lastLive>=1500){offline=true;linkLoss.open(lastLive);}
    running = false;
    $("status").textContent = "ขาดการเชื่อมต่อกับหุ่นยนต์ ตรวจ Wi-Fi หรือรันโปรแกรมใหม่";
  } finally {clearTimeout(timeout);}
  document.body.classList.toggle("offline", offline);
  setTimeout(poll, 250);
}
poll();
requestAnimationFrame(tick);
</script>
</html>
"""


def build_live_page(title, robot_name, device_id=None):
    """The /live page as bytes, with the program title and robot name filled in."""
    return replace_required(LIVE_PAGE, ("TITLE", html.escape(title)), ("ROBOT", html.escape(robot_name)),
                            ("START_DEVICE", json.dumps(device_id).replace("<", "\\u003c")),
                            ("<script>", reconnect.MODAL + "<script>" + reconnect.SCRIPT)).encode("utf-8")


def live_routes(app, title, robot_name=None):
    """on_get hook for MjpegServer: /live is the page, /live/state the read-only JSON it polls."""
    page = build_live_page(title, robot_name or socket.gethostname(), getattr(app, "device_id", None))

    if getattr(app, "studio", False):
        text = replace_required(page.decode(), ("≤ 90 วิ / รอบ", "ไม่จำกัดเวลารอบ"))
        text = replace_required(text, ("รอ Start ที่แท็บ 6–7 ภารกิจ", "รอเริ่มภารกิจ"))
        text = replace_required(text, ("(m.classroom ? 0 : 2 * b.signs + 2 * b.stops) + ", ""))
        text = replace_required(text, ('b.signs ? "−2 × " + b.signs : "0"', "String(b.signs)"))
        text = replace_required(text, ('b.stops ? "−" + 2 * b.stops : "0"', "String(b.stops)"))
        if robot_name == "DEMO":
            text = replace_required(text, ("IMX219 · ภาพจริง · สิ่งที่โค้ดเห็น", "ภาพสนามจำลอง"))
            text = replace_required(text, ("วิ่งจริง", "จำลอง"), ("มุมกล้องของหุ่นยนต์", "กล้องจำลอง"))
        page = text.encode()

    def on_get(path):
        if path == "/live":
            return "text/html; charset=utf-8", page
        if path == "/live/state":
            state = app.live()
            state["batteryLabels"] = battery_labels(state.get("battery"))
            if getattr(app, "device_id", None):
                state["deviceId"] = app.device_id
            return "application/json", json.dumps(state).encode("utf-8")
        return None

    return on_get
