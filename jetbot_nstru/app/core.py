"""Browser app for the JetBot: one camera loop, one web page, one panel (tab) per bootcamp module.

The loop reads a frame, hands it to the panel on screen, sends the panel's picture to the page and its
(left, right) motor command to the robot. The loop stops the motors when the page
stops pinging, when another tab is chosen, when Space is pressed and when the program ends.

Add your own panel: subclass Panel, give it a name, title, controls (HTML) and script (JS that sets
panels.<name>), then add it to PANEL_TYPES in jetbot_nstru/app/__init__.py.

Python 3.6 compatible (JetPack 4 on Jetson Nano).
"""
import argparse
import secrets
import signal
import sys
import threading
import time
from collections import OrderedDict

from ..line import LineConfig
from ..params import PARAMS_PATH, load_params, save_params
from ..pid import MotorTrim
from ..viz import MjpegServer
from .live import live_routes
from . import reconnect
from .page import replace_required

HEARTBEAT_TIMEOUT = 1.5  # s without a confirmed round trip before page-controlled motors stop
BATTERY_EVERY = 2.0  # s between battery reads; I2C is slow and the value changes slowly
PID_DEFAULTS = {"kp": 0.6, "kd": 0.05, "max_speed": 0.45, "min_speed": 0.25}  # same as the Module 4 notebook
CAMERA_HINT = ("กล้องอาจถูก notebook อื่นใช้อยู่: ใน Jupyter Lab เลือก Kernel > Shut Down All Kernels "
               "แล้วสั่ง sudo systemctl restart nvargus-daemon ก่อนรันใหม่")


class Context:
    """Hardware and the settings panels share, so a value tuned on one tab is used by the next without saving."""

    def __init__(self, params, robot=None, oled=None, save=save_params, battery=None, beep=None,
                 clock=time.monotonic):
        self.params = dict(params)
        self.robot = robot
        self.oled = oled
        self.save = save
        self.clock = clock
        self.trim = MotorTrim(params.get("left_gain", 1.0), params.get("right_gain", 1.0))
        self.line = LineConfig()._replace(**{k: params[k] for k in ("roi_top", "black_v_max") if k in params})
        self.pid = dict(PID_DEFAULTS, **{k: params[k] for k in PID_DEFAULTS if k in params})
        self.battery_error = ""
        self.oled_text = ""  # last text sent to the OLED, shown on the /live page even without a screen
        self._read_battery = battery
        self._beep = beep
        self._battery = (None, float("-inf"))
        self._lock = threading.Lock()

    def battery(self, now=None):
        """Battery volts, read at most every BATTERY_EVERY s. None when it can't be read."""
        now = self.clock() if now is None else now
        with self._lock:
            volts, read_at = self._battery
            if self._read_battery is None or now - read_at < BATTERY_EVERY:
                return volts
            try:
                volts, self.battery_error = round(self._read_battery(), 2), ""
            except Exception as exc:  # a missing battery reading must never stop the robot app
                volts, self.battery_error = None, str(exc)
            self._battery = (volts, now)
            return volts

    def show(self, text, big=True):
        """Write to the OLED if there is one. The status service may overwrite it, see run()'s hint."""
        self.oled_text = text
        if self.oled is None:
            return False
        try:
            self.oled.show(text, big=big)
            return True
        except (OSError, IOError) as exc:
            print("เขียนจอ OLED ไม่ได้: {}".format(exc))
            return False

    def call_robot(self):
        if not self._beep:
            return {"message": "สนามจำลองไม่มี Buzzer บนรถ"}
        if not self._beep(duration=.4):
            return {"message": getattr(self._beep, "error", "ติดต่อ Buzzer ไม่ได้ ตรวจบอร์ด I2C"), "level": "bad"}
        return {"message": "ส่งคำสั่งเสียงไปที่รถแล้ว", "level": "ok"}

    def beep(self):
        return bool(self._beep and self._beep())


class TimedDrive:
    """Fixed wheel speeds until a deadline. The camera loop asks for the motors every frame."""

    def __init__(self):
        self.motors = None
        self.until = float("-inf")

    def start(self, motors, seconds, now):
        self.motors, self.until = motors, now + seconds

    def stop(self):
        self.until = float("-inf")

    def running(self, now):
        return now < self.until

    def command(self, now):
        return self.motors if now < self.until else None


class Panel:
    """One tab of the app. The server thread calls handle() and state(); the camera loop calls step()."""

    name = ""
    title = ""
    controls = ""  # HTML inside the panel's <section>; prefix ids with the panel name
    script = ""  # JS run once on load: set panels.<name> = {show(state) {...}}; act("start") posts to this panel

    def __init__(self, ctx):
        self.ctx = ctx
        self._lock = threading.Lock()

    def state(self):
        """What the page shows. Polled about 3 times a second."""
        return {}

    def handle(self, action, data):
        """A button or slider on the page, e.g. action "/set". Return the new state, None for unknown (404),
        or raise ValueError/TypeError for bad input (400)."""
        return None

    def step(self, frame, now, fps):
        """One camera frame: return (picture for the page, (left, right) motors or None to stop)."""
        return frame, None

    def halt(self, message):
        """Stop whatever drives the motors and say why. Called from either thread; must be cheap."""

    def page_optional(self):
        """True while the panel may drive with no control page open (only a run started from a button on the
        robot, which the same button stops). Everything else stops when the page goes quiet."""
        return False


class App:
    """Routes the page's requests to panels and runs the active panel each frame, with the safety stops."""

    def __init__(self, panels, ctx=None, clock=time.monotonic):
        if not panels:
            raise ValueError("need at least one panel")
        self.panels = OrderedDict((panel.name, panel) for panel in panels)
        self.active = panels[0].name
        self.ctx = ctx
        self._clock = clock
        self._last_seen = clock()
        self._challenge = None
        self._issued = 0.
        self._lock = threading.Lock()

    def _heartbeat(self, ack, now):
        # Only a fresh echo proves that a reply made it back to the operator.
        # Keep an unanswered challenge for a retry, but never renew it on receipt.
        expired = now - self._issued > HEARTBEAT_TIMEOUT
        confirmed = self._challenge is not None and not expired and ack == self._challenge
        if confirmed:
            self._last_seen = now
        if confirmed or expired or self._challenge is None:
            self._issued = now
            self._challenge = secrets.token_hex(16)
        return self._challenge, confirmed

    def handle(self, path, data):
        """on_post hook for MjpegServer: /ping, /select, /halt, or /<panel>/<action>."""
        with self._lock:
            active = self.active
            now = self._clock()
            stale = now - self._last_seen > HEARTBEAT_TIMEOUT
            if path == "/ping":
                challenge, confirmed = self._heartbeat(data.get("_ack"), now)
        if path == "/ping":
            # A delayed loop must not skip the stop when the first reply comes back.
            panel = self.panels[active]
            if stale and not panel.page_optional():
                panel.halt("หยุดเพราะหน้าเว็บขาดการเชื่อมต่อ")
            return dict(self._reply(active), challenge=challenge, confirmed=confirmed)
        if stale and path in ("/manual/arm", "/manual/drive", "/pid/start", "/trim/run",
                              "/mission/start", "/check/drive", "/maintenance/request"):
            raise ValueError("รอการเชื่อมต่อกลับมาก่อนเริ่มใหม่")
        if path == "/select":
            name = data.get("panel")
            if name not in self.panels:
                raise ValueError("panel must be one of {}".format(list(self.panels)))
            with self._lock:
                if name != self.active:
                    self.panels[self.active].halt("หยุดเพราะเปลี่ยนหน้า")
                self.active = name
            return self._reply(name)
        if path == "/halt":
            for panel in self.panels.values():
                panel.halt("หยุดแล้ว")
            return self._reply(active)
        parts = path.split("/")
        if len(parts) != 3 or parts[1] not in self.panels:
            return None
        if parts[1] != active:  # a panel off screen must never start driving
            raise ValueError("เลือกหน้า {} ก่อน".format(parts[1]))
        return self.panels[parts[1]].handle("/" + parts[2], data)

    def step(self, frame, now, fps):
        """One loop turn: (picture, motors). Motors are None once the page has gone quiet."""
        with self._lock:
            panel = self.panels[self.active]
            quiet = now - self._last_seen > HEARTBEAT_TIMEOUT
        quiet = quiet and not panel.page_optional()
        if quiet:
            panel.halt("หยุดเพราะหน้าเว็บขาดการเชื่อมต่อ")
        picture, motors = panel.step(frame, now, fps)
        return picture, None if quiet else motors

    def live(self):
        """Read-only snapshot for the /live page. Never counts as the control page's heartbeat, so a projector
        left open cannot keep the robot driving after the control page is gone."""
        with self._lock:
            active = self.active
            connected = self._clock() - self._last_seen <= HEARTBEAT_TIMEOUT
        mission = self.panels.get("mission")
        ctx = self.ctx
        state = mission.state() if mission is not None else None
        if state:
            state.pop("presets", None)
        return {"active": self.panels[active].title, "connected": connected,
                "battery": ctx.battery() if ctx is not None else None, "oled": ctx.oled_text if ctx is not None else "",
                "mission": state}

    def _reply(self, name):
        battery = self.ctx.battery() if self.ctx is not None else None
        return {"active": name, "state": self.panels[name].state(), "battery": battery}


def drive(robot, motors, moving):
    """Send this frame's motor command. Returns whether the robot is now moving."""
    if motors is not None:
        robot.set_motors(*motors)
        return True
    if moving:
        robot.stop()
    return False


PAGE_HEAD = """<!doctype html><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>TITLE</title>
<style>
  /* Hallmark · checked: 2026-12-14 · genre: modern-minimal · shape: app screen · built: the project */
  /* Keep camera and controls visible together. */
  :root { --button-ink:#082838; --on-color:#f2f8ff; --bg:#0b1728; --panel:#15263c; --line:#36516b;
          --text:#f2f8ff; --muted:#b9cce0; --accent:#62eac7; --ok:var(--accent); --bad:#b72f48;
          --bad-text:#ff8690; --warning:#ffcd88; --outline:#587089; --track:#36516b; --disabled:#324156; }
  body { margin:0; background:var(--bg); color:var(--text); font:15px/1.4 system-ui, sans-serif; }
  header { max-width:960px; margin:0 auto; padding:12px 16px 0; display:flex; flex-wrap:wrap; gap:8px 16px; align-items:center; }
  header h1 { font-size:17px; margin:0; flex:1 1 auto; }
  #batt { color:var(--muted); font-variant-numeric:tabular-nums; }
  a.live { color:var(--muted); font-size:13px; } a.live:hover, a.live:focus-visible { color:var(--text); }
  nav { width:100%; display:flex; gap:4px; overflow-x:auto; border-bottom:1px solid var(--line); }
  nav button { background:none; color:var(--muted); border-radius:6px 6px 0 0; padding:8px 12px; white-space:nowrap; }
  nav button[aria-selected=true] { color:var(--text); background:var(--panel); box-shadow:inset 0 -2px var(--accent); }
  main { max-width:960px; margin:0 auto; padding:16px; display:grid; gap:16px; grid-template-columns:minmax(0,3fr) minmax(240px,2fr); }
  @media (max-width:700px) { main { grid-template-columns:1fr; } }
  img { width:100%; height:auto; image-rendering:pixelated; border-radius:6px; background:var(--bg); }
  .side { min-width:0; display:grid; grid-template-columns:minmax(0,1fr); gap:12px; align-content:start; }
  section { grid-template-columns:minmax(0,1fr); background:var(--panel); color:var(--text); border-radius:6px; padding:16px; display:grid; gap:16px; align-content:start; }
  section[hidden] { display:none; }
  h1,h2 { text-wrap:balance; } h2 { font-size:15px; margin:0; } h3 { font-size:14px; margin:0; color:var(--muted); font-weight:600; }
  label { display:grid; gap:4px; color:var(--muted); }
  label b { color:var(--text); font-variant-numeric:tabular-nums; }
  label.row { display:flex; gap:8px; align-items:center; }
  input::placeholder { color:var(--muted); opacity:1; }
  input[type=range] { width:100%; accent-color:var(--accent); }
  input[type=number], input[type=text] { font:inherit; padding:8px; border-radius:6px; border:1px solid var(--line);
                                         background:var(--bg); color:var(--text); min-width:0; }
  .row2 { display:grid; grid-template-columns:1fr 1fr; gap:8px; }
  button { font:inherit; padding:12px; border:1px solid var(--outline); border-radius:6px; font-weight:600; cursor:pointer; color:var(--text); background:transparent; }
  button:focus-visible, input:focus-visible { outline:2px solid var(--text); outline-offset:2px; }
  button:active { transform:translateY(1px); } button:disabled { opacity:1; background:var(--disabled);color:var(--text);cursor:not-allowed; }
  .go { background:var(--ok); color:var(--button-ink); border-color:transparent; }
  .halt { background:var(--bad); color:var(--on-color); border-color:transparent; }
  .station { min-width:0; position:sticky; top:0; align-self:start; background:var(--bg); padding-block:6px; z-index:2; }
  #msg:empty { display:none; }
  .station img { display:block; max-height:54vh; object-fit:contain; }
  #connection { overflow-wrap:anywhere; color:var(--warning); padding:8px; border:2px solid; background:var(--panel); font-weight:600; }
  @media(max-width:760px) {
    .station img { max-height:28vh; }
    html { scroll-padding-top:calc(28vh + 160px); }
    .station:not(:has(#race_bar:not([hidden]))) { position:static; }
    .station:has(#race_bar:not([hidden])) + .side { padding-bottom:16px; }
  }
  .big { font-size:28px; font-weight:700; font-variant-numeric:tabular-nums; margin:0; }
  .hint { margin:0; color:var(--muted); font-size:13px; } .hint b { color:var(--text); }
  table { border-collapse:collapse; font-variant-numeric:tabular-nums; font-size:13px; }
  td { padding:2px 8px 2px 0; color:var(--muted); } td b { color:var(--text); }
  #msg { overflow-wrap:anywhere; margin:0; color:var(--muted); }
  #msg.ok { color:var(--ok); } #msg.bad, .bad { color:var(--bad-text); }
</style>
"""

PAGE_HIDE = """window.addEventListener("pagehide", () =>  // keepalive lets the request finish after the tab closes
  fetch("/halt", {method: "POST", keepalive: true, headers: {"Content-Type": "application/json"}, body: "{}"}));
"""

PAGE_SCRIPT = """
const panels = {};
let active = "FIRST", lastMessage = "", offline = false;
const $ = id => document.getElementById(id);
function feedback(node, text, bad=false) {
  node.classList.toggle("bad", bad);
  node.textContent = text;
}
function say(text, cls) { const m = $("msg"); m.textContent = text; m.className = cls || ""; }
let moving = false, revision = 0, startPending = null;
async function post(path, body, signal) {
  if(linkLoss.ended || (offline && !["/ping","/halt","/manual/stop"].includes(path)))
    throw new Error("รอเชื่อมต่อรถอีกครั้ง");
  const epoch = linkLoss.epoch;
  const res = await fetch(path, {signal, method: "POST", headers: {"Content-Type": "application/json"}, body: JSON.stringify(body || {})});
  const data = await res.json().catch(error => {
    if (res.ok || signal?.aborted || !(error instanceof SyntaxError)) throw error;
    return null;
  });
  if (linkLoss.ended || (path !== "/ping" && (epoch !== linkLoss.epoch || (offline && path !== "/halt"))))
    throw new Error("ขาดการเชื่อมต่อ");
  if (!res.ok) throw new Error(data?.error || res.status);
  return data;
}
function show(s) {
  revision++;
  moving = !!(s.running || s.armed || s.paused || s.driving === true || s.moving);
  const p = panels[active];
  if (p && p.show) p.show(s);
  if (s.message === undefined) return;
  if (s.message && s.message !== lastMessage)
    say(s.message, s.level || (s.saved === true ? "ok" : s.saved === false ? "bad" : ""));
  lastMessage = s.message;
}
function act(action, body) {
  const panel = panels[active];
  if (panel && panel.body) body = panel.body(body);
  const target = active;
  const start = ["start","run","drive"].includes(action) ? {} : null;
  if (start) { startPending = start; revision++; }
  return post("/" + target + "/" + action, body).then(s => {
    if (target === active && (!start || startPending === start)) show(s);
    if (action === "stop" || (start && startPending === start)) startPending = null;
    return s;
  }).catch(e => {
    // The robot may have started even if the response was lost.
    if (start && startPending === start) { start.failed = true; revision++; }
    say("ส่งไม่สำเร็จ: " + e.message, "bad");
  });
}
function range(name, key) {  // wire <input id="name_key"> and its value label <b id="name_key_v">
  const el = $(name + "_" + key);
  el.addEventListener("input", () => { $(name + "_" + key + "_v").textContent = el.value; act("set", {[key]: Number(el.value)}); });
}
function setRange(name, key, value) {
  const el = $(name + "_" + key);
  if (document.activeElement !== el) el.value = value;
  $(name + "_" + key + "_v").textContent = value;
}
function activate(r) {
  if (r.active !== active) { lastMessage = ""; say(""); }
  active = r.active;
  if ($("race_bar")) $("race_bar").hidden = active !== "mission";
  const section = document.querySelector('section[data-panel="' + active + '"]');
  const anchor = active === "mission" ? $("race_bar") :
    section.querySelector("#pad, .row2:has(.go), #ai_toolbar, #maint_health") || section.querySelector("h2");
  if (anchor && anchor.nextElementSibling !== $("connection")) anchor.after($("connection"), $("msg"));
  for (const s of document.querySelectorAll("section[data-panel]")) s.hidden = s.dataset.panel !== active;
  for (const t of document.querySelectorAll("nav button")) t.setAttribute("aria-selected", t.dataset.panel === active);
  $("batt").textContent = r.battery == null ? "" : "แบต " + r.battery.toFixed(2) + " V";
  show(r.state);
}
for (const t of document.querySelectorAll("nav button"))
  t.addEventListener("click", () => post("/select", {panel: t.dataset.panel}).then(activate).catch(e => say(e.message, "bad")));
let stoppedBySpace = false;
document.addEventListener("keydown", e => {
  if (e.code !== "Space" || $("pairing")?.hidden === false) return;
  const {tagName, type} = e.target;
  if (!(moving || startPending || offline) && !(e.repeat && stoppedBySpace) && (tagName === "TEXTAREA" || tagName === "SELECT" ||
      (tagName === "INPUT" && type !== "range" && type !== "number"))) return;
  e.preventDefault();
  if (e.repeat && stoppedBySpace) return;
  stoppedBySpace = true;
  revision++;
  startPending = {failed: true};
  post("/halt").then(r => { startPending = null; activate(r); }).catch(e => say("ส่งคำสั่งหยุดไม่สำเร็จ " + e.message, "bad"));
});
document.addEventListener("keyup", e => {
  if (e.code === "Space" && stoppedBySpace) { e.preventDefault(); stoppedBySpace = false; }
});
window.addEventListener("blur", () => { stoppedBySpace = false; });
// One request at a time. Even after a timeout the next tick is within 1.1 s.
let pendingPing = null, lastPing = performance.now(), ack = null;
""" + PAGE_HIDE + """function ping() {
  if (linkLoss.expired(lastPing)) return;
  if (!offline && performance.now() - lastPing >= 1500) {
    offline = true;
    startPending=null;
    panels.manual?.offline?.();
    panels.camera?.offline?.();
    linkLoss.open(lastPing);
    $("connection").hidden = false;
    panels.maintenance?.offline();
  }
  if (pendingPing) return;
  const request = pendingPing = new AbortController();
  const before = revision;
  const timer = setTimeout(() => {
    request.abort();
    pendingPing = null;
  }, 800);
  let retry = false;
  post("/ping", {_ack: ack}, request.signal).then(r => {
    if (request.signal.aborted || linkLoss.expired(lastPing)) return;
    if (!r.state || !r.active) return;
    retry = !r.confirmed && !!r.challenge && ack !== r.challenge;
    ack = r.challenge;
    if (!r.confirmed) return;
    lastPing = performance.now();
    if (offline) {
      offline = false;
      linkLoss.close();
      $("connection").hidden = true;
      document.querySelector("main img").src = "/stream?t="+Date.now();
    }
    if (before === revision) {
      if (startPending?.failed || r.state.running || r.state.armed) startPending = null;
      activate(r);
    }
  }).catch(() => { /* Show the banner only after the heartbeat grace period. */ })
    .finally(() => {
      clearTimeout(timer);
      if (pendingPing !== request) return;
      pendingPing = null;
      if (retry) ping();
    });
}
setInterval(ping, 300);
"""


def build_page(title, panels):
    """The whole web page: tabs (only when there is more than one panel), camera picture and each panel's controls."""
    tabs = ""
    if len(panels) > 1:
        tabs = '<nav role="tablist" aria-label="หน้า">{}</nav>'.format("".join(
            '<button role="tab" data-panel="{0}" aria-selected="{1}">{2}</button>'.format(
                p.name, "true" if i == 0 else "false", p.title) for i, p in enumerate(panels)))
    sections = "".join('<section data-panel="{}"{}>{}</section>'.format(p.name, "" if i == 0 else " hidden", p.controls)
                       for i, p in enumerate(panels))
    body = ('<header><h1>{title}</h1><a class="live" href="/live" target="_blank" rel="noopener">จอแสดงผล ↗</a>'
            '<span id="batt"></span>{tabs}</header>'
            '<main><div class="station"><img src="/stream" alt="ภาพจากกล้องของหุ่นยนต์ พร้อมสิ่งที่โค้ดเห็น">'
            '<div id="connection" role="alert" hidden>ขาดการเชื่อมต่อ ตรวจว่ารถหยุดแล้วก่อนเข้าใกล้ '
            'หากเริ่มแข่งด้วย KEY1 รถอาจยังวิ่งอยู่ ให้หยุดที่ตัวรถ</div>'
            '<p id="msg" aria-live="polite"></p></div><div class="side">{sections}</div></main>').format(
        title=title, tabs=tabs, sections=sections)
    script = replace_required(PAGE_SCRIPT, ('"FIRST"', '"{}"'.format(panels[0].name)))
    script += "".join("{{\n{}\n}}\n".format(p.script) for p in panels) + "ping();\n"
    return (replace_required(PAGE_HEAD, ("TITLE", title)) + body + reconnect.MODAL + "<script>" + reconnect.SCRIPT + script + "</script>\n").encode("utf-8")


def _exit_on_signal(signum, frame):
    raise SystemExit(0)  # unwinds through run's finally, so robot.stop() runs


def _open_oled():
    from ..hardware import Oled
    try:
        return Oled()
    except Exception as exc:  # no OLED library or no screen: the app still runs
        print("ไม่ใช้จอ OLED ({})".format(exc))
        return None


class CameraRate:
    """HUD rate based only on completed intervals, shared with the simulator."""

    def __init__(self, now, fps=None):
        self.last, self.fps = now, fps

    def sample(self, now):
        instant = 1. / max(now - self.last, .001)
        self.fps = instant if self.fps is None else .9*self.fps + .1*instant
        self.last = now
        return self.fps


def run(panel_types, title, argv=None, options=None, discovery=None):
    """Open the hardware, serve the page and run the camera loop until Ctrl+C."""
    # Closing the Jupyter Terminal tab sends SIGHUP; without this the motors keep their last command.
    for sig in (signal.SIGTERM, signal.SIGHUP):
        signal.signal(sig, _exit_on_signal)
    parser = argparse.ArgumentParser(description=title)
    parser.add_argument("--port", type=int, default=8080)
    args = parser.parse_args(argv)

    from ..hardware import CsiCamera, beep, open_robot, read_battery_voltage  # here so tests run without a robot

    try:
        robot = open_robot()
        robot.stop()
    except Exception as exc:
        sys.exit("เปิดมอเตอร์ไม่ได้: {}".format(exc))
    ctx = Context(load_params(), robot=robot, oled=_open_oled(), battery=read_battery_voltage, beep=beep)
    if discovery is not None:
        from pathlib import Path
        from .ai_health import AIHealth
        ctx.ai_health = AIHealth(Path.home()/".jetbot-nstru")
        ctx.ai_health.start()
    if ctx.oled is not None:
        ctx.oled.monitor(ctx.battery, BATTERY_EVERY)
    options = options or {}
    panels = [cls(ctx, **options.get(cls.name, {})) for cls in panel_types]
    if discovery is None:
        app = App(panels, ctx)
        page = build_page(title, panels)
        handle, step = app.handle, app.step
    else:
        from .studio import Workshop, Controller, studio_page
        from .motor_guard import MotorGuard
        app = Workshop(panels, ctx)
        app.device_id = discovery.info["deviceId"]
        controller = Controller(app, discovery)
        handle, step = controller.post, controller.step
        guard = MotorGuard(robot)
        page = studio_page(title, panels, discovery.info["deviceId"])
    live = live_routes(app, title)

    def get(path):
        if discovery is not None:
            reply = discovery.get(path)
            if reply is not None:
                return reply
        return live(path)

    try:
        server = MjpegServer(port=args.port, page=page, on_post=handle,
                             on_get=get)
    except OSError as exc:
        sys.exit("เปิด port {} ไม่ได้ ({}) ปิด kernel ของ notebook ทุกตัว หรือใช้ --port 8081".format(args.port, exc))
    try:
        if discovery is not None and "camera" in app.panels:
            from ..studio_camera import open_studio_camera
            camera = open_studio_camera()
            app.panels["camera"].attach(camera)
        else:
            camera = CsiCamera(width=320, height=240, lock_exposure=True)
    except RuntimeError as exc:
        server.stop()
        sys.exit("{}\n{}".format(exc, CAMERA_HINT))

    print("เปิด http://10.42.0.1:{} ใน Chrome  (กด Ctrl+C เพื่อจบโปรแกรม)".format(server.port))
    print("จอแสดงผลสำหรับโปรเจกเตอร์ (ดูอย่างเดียว): http://10.42.0.1:{}/live".format(server.port))
    print("ค่าที่โหลดจาก {}: {}".format(PARAMS_PATH, ctx.params or "(ยังไม่มี ใช้ค่าเริ่มต้น)"))
    if ctx.oled is not None:
        print("ถ้าจอ OLED ถูกเขียนทับ สั่ง sudo systemctl stop nstru_status jetbotmini_stats ก่อน")
    moving, rate = False, CameraRate(time.monotonic())
    with server, camera:
        try:
            if discovery is not None:
                guard.thread.start()
            while True:
                frame = camera.read()
                now = time.monotonic()
                fps = rate.sample(now)
                if discovery is None:
                    picture, motors = step(frame, now, fps)
                    moving = drive(robot, motors, moving)
                else:
                    with app.gate:
                        picture, motors = step(frame, now, fps)
                        panel = app.panels[app.active]
                        guard.apply(motors, now + .30, getattr(panel, "motor_stop_at", None))
                server.push(picture)
                if discovery is not None:
                    if discovery.last_frame is None:
                        ctx.show(discovery.info["ssid"] + "\nREADY", big=False)
                    discovery.frame_processed()
        except KeyboardInterrupt:
            print("\nจบโปรแกรม ค่าที่บันทึกล่าสุดอยู่ใน {}".format(PARAMS_PATH))
        except RuntimeError as exc:  # camera gives no frame while another process holds it
            sys.exit("{}\n{}".format(exc, CAMERA_HINT))
        finally:
            if discovery is None:
                robot.stop()
            else:
                guard.close()
