"""Modules 6–7 panel: run the whole mission (line + signs + FSM), log every run and estimate the bonus.

"Watch only" runs the FSM without the motors: carry the robot along the track by hand and see what it would do.
"""
from collections import deque
import csv
import math
import json
import os
import time

from .. import fsm
from ..fsm import DONE, FOLLOW, PARK_APPROACH, STOP_WAIT, MissionConfig, MissionState, Observation
from ..line import detect_line, track_shape, lane_heading, visible_stem, roi_box
from . import race_ui, driving_ui
from .driving import Driving, PROFILES
from .race_support import Marker, PassedSign, RunReview, readiness
from ..params import REPO_ROOT
from ..pid import PID, battery_scale, mix_motors, speed_for_error
from ..signs import SignConfig, SignVoter, detect_sign
from ..viz import VizState, draw_overlay
from .core import Panel

LOG_PATH = os.path.join(REPO_ROOT, "race_log.csv")  # git ignores it
LOG_COLUMNS = ("time", "elapsed", "finished", "voltage", "bonus", "kp", "kd", "max_speed")  # same as Module 7
TIME_LIMIT = 90.0  # rules: 90 s per run
LOST_LINE_STOP = 2.0  # s with no line while following before the run is stopped
LIMITS = {"cross_time": (0.1, 1.0), "turn_speed": (0.2, 0.6), "cooldown": (0.3, 3.0)}
SIGN_NAMES = ("LEFT", "RIGHT", "STRAIGHT", "STOP", "PARKING")
SHOWN_EVENTS = 12
ADVANCED = {
    "green_confirm": ("ยืนยันจุดเขียว (ภาพ)", 2, 5, 1),
    "green_area": ("พื้นที่สีเขียวขั้นต่ำ (พิกเซล)", 150, 1600, 50),
    "green_margin": ("เว้นขอบภาพซ้ายและขวา (สัดส่วน)", .05, .30, .01),
    "sign_speed": ("ความเร็วเมื่อเห็นป้าย", .10, .35, .01),
    "approach_speed": ("ความเร็วก่อนถึงจุดเขียว", .10, .35, .01),
    "cross_speed": ("ความเร็วข้ามแยก", .12, .5, .01),
    "green_trigger": ("ตำแหน่งขอบล่างจุดเขียวในภาพ", .60, .98, .01),
    "min_turn_time": ("เวลาหมุนขั้นต่ำ (วินาที)", .1, .9, .05),
    "max_turn_time": ("หยุดถ้าหาเส้นไม่ได้ใน (วินาที)", 1, 3, .1),
    "turn_confirm": ("ยืนยันเส้นใหม่ (ภาพ)", 2, 6, 1),
    "sign_timeout": ("จำป้ายล่าสุด (วินาที)", .3, 6, .1),
    "park_speed": ("ความเร็วเข้าจอด", .1, .35, .01),
    "park_offset": ("ขยับต่อหลังยืนยัน T (วินาที)", 0, .35, .05),
    "park_confirm": ("ยืนยันเส้น T (ภาพ)", 2, 6, 1),
}
LIMITS.update({k: v[1:3] for k, v in ADVANCED.items()})
PRACTICE = ("full", "line", "cross", "left", "right", "sign", "park")
JUNCTION_TOP = .55


def observe(frame, line_cfg, voter, sign_cfg=SignConfig(), detector=detect_sign):
    """Everything the FSM needs from one frame, plus the raw results for drawing."""
    line_result = detect_line(frame, line_cfg)
    sign = detector(frame, sign_cfg)
    confirmed = voter.update(sign.label if sign else None)
    if not sign or confirmed != sign.label:
        confirmed = None
    green_bottom = None
    if line_result.green_box is not None:
        _, y, _, h = line_result.green_box
        green_bottom = (y + h) / float(frame.shape[0])
    observation = Observation(line_result.found, line_result.error, line_result.width_ratio, green_bottom, confirmed, track_shape(line_result), lane_heading(line_result))
    return observation, line_result, sign


def motors_for(command, steer, speed, trim):
    """(left, right) for an FSM command, or None to stop."""
    if command.kind == "follow":
        return mix_motors(speed, steer, trim)
    if command.kind == "drive":
        return command.left * trim.left_gain, command.right * trim.right_gain
    return None


def compensate(speed, voltage, reference_voltage):
    """Scale a speed so a sagging battery drives like it did when tuned. No reading, no change."""
    if voltage is None:
        return speed
    return speed * battery_scale(voltage, reference_voltage)


def bonus_parts(events):
    """What the run did that earns a bonus: signs shown on the OLED, STOP waits, and whether it parked."""
    signs = stops = 0
    parked = False
    previous_mode = None
    for _, mode, display in events:
        signs += display in SIGN_NAMES
        parked = parked or display == "PARKED"
        stops += mode == STOP_WAIT and previous_mode != STOP_WAIT
        previous_mode = mode
    return {"signs": signs, "stops": stops, "parked": parked}


def estimate_bonus(events):
    """Seconds of bonus the run probably earned: sign shown 2 s each, STOP_WAIT 2 s, PARKED 3 s."""
    parts = bonus_parts(events)
    return 2.0 * parts["signs"] + 2.0 * parts["stops"] + 3.0 * parts["parked"]


def append_log(path, row):
    """Add one run to the CSV log, writing the header when the file is new."""
    new_file = not os.path.exists(path)
    with open(path, "a", newline="") as handle:
        writer = csv.writer(handle)
        if new_file:
            writer.writerow(LOG_COLUMNS)
        writer.writerow([row[column] for column in LOG_COLUMNS])


def _clamp(key, value):
    low, high = LIMITS[key]
    if isinstance(value, bool) or not math.isfinite(float(value)):
        raise ValueError("invalid race setting")
    v = round(min(high, max(low, float(value))), 3)
    return int(v) if key.endswith("_confirm") or key == "green_area" else v


class MissionPanel(Panel):
    classroom = None
    rehearsal = False
    practices = PRACTICE
    simulator = False
    studio = False
    name = "mission"
    title = "6–7 ภารกิจ"
    time_limit = TIME_LIMIT  # None: no limit (the race panel)
    bonus_rule = staticmethod(estimate_bonus)
    controls = """
<h2>วิ่งภารกิจเต็ม (Module 6–7)</h2>
<style>
#mission_practice{width:100%;background:var(--bg);color:var(--text);border:1px solid var(--line);border-radius:8px;padding:8px;font:inherit}
#mission_practice:focus-visible,#mission_extra summary:focus-visible{outline:2px solid var(--accent)}
#mission_extra summary{cursor:pointer;color:var(--accent)}
#mission_extra label{margin-top:12px}
#mission_events{white-space:pre-wrap;overflow-wrap:anywhere;overflow:auto;max-height:16em;font-variant-numeric:tabular-nums}
#mission_monitor{line-height:1.6;font-variant-numeric:tabular-nums}
#mission_monitor td:last-child{text-align:right}
#mission_pending,#mission_mode{color:var(--accent)}
#mission_issue{border-left:4px solid var(--race-warning);padding:8px 12px;line-height:1.55}
#mission_why{margin:0;color:var(--text)}
</style>
<label>เลือกภารกิจ<select id="mission_practice">
<option value="full">แข่งเต็มสนาม</option><option value="line">ฝึกตามเส้น 4 วินาที</option>
<option value="cross">ฝึกข้ามแยก</option><option value="left">ฝึกเลี้ยวซ้าย</option>
<option value="right">ฝึกเลี้ยวขวา</option><option value="sign">ฝึกอ่านป้าย อยู่กับที่</option>
<option value="park">ฝึกจอดที่เส้น T</option></select></label>
<p id="mission_task" class="hint"></p>
""" + driving_ui.CONTROLS + """
""" + race_ui.CHECKS + """
<div id="race_bar" hidden>
<div id="race_readout">
<p class="big" id="mission_time" aria-label="เวลาที่วิ่ง">0.0 s</p>
<div id="race_roi" hidden>
  <div id="roi_key">
    <span id="roi_steering">ตามเส้น <b></b></span>
    <span id="roi_junction">ตรวจแยก <b></b></span>
  </div>
  <strong id="roi_status" role="status"></strong>
</div>
</div>
<div class="row2"><button class="go" id="mission_start">Start</button><button class="halt" id="mission_stop">Stop (Space)</button></div>
</div>
<div id="mission_issue" role="status" hidden></div>
<div id="race_path" hidden><strong id="race_count"></strong><p id="race_actions"></p></div>
<table id="mission_monitor">
  <tr><td>สถานะ</td><td><b id="mission_mode">-</b></td></tr>
  <tr><td>วิธีอ่าน</td><td id="mission_reader"></td></tr>
  <tr><td>ภาพล่าสุด</td><td id="mission_sign"></td></tr>
  <tr><td>ยืนยัน</td><td id="mission_votes"></td></tr>
  <tr><td>คำสั่งที่จำไว้</td><td><b id="mission_pending">-</b></td></tr>
  <tr><td>เส้น / จุดเขียว</td><td id="mission_shape"></td></tr>
  <tr><td>ล้อซ้าย · ขวา / FPS</td><td id="mission_power"></td></tr>
</table>
<p id="mission_why" class="hint"></p>
""" + race_ui.REVIEW + """
<label class="row"><input type="checkbox" id="mission_watch_only"> ดูอย่างเดียว ไม่สั่งมอเตอร์</label>
<label class="row"><input type="checkbox" id="mission_compensate"> ชดเชยแบตเตอรี่ (เทียบกับแรงดันตอนบันทึก)</label>
<label><span>วิ่งตรงเข้าจุดตัดก่อนเลี้ยว (วินาที) · cross_time <b id="mission_cross_time_v"></b></span>
  <input id="mission_cross_time" type="range" min="0.1" max="1" step="0.05"></label>
<label><span>ความเร็วตอนหมุนตัว · turn_speed <b id="mission_turn_speed_v"></b></span>
  <input id="mission_turn_speed" type="range" min="0.2" max="0.6" step="0.01"></label>
<label><span>กันอ่านแยกเดิมซ้ำ (วินาที) · cooldown <b id="mission_cooldown_v"></b></span>
  <input id="mission_cooldown" type="range" min="0.3" max="3" step="0.1"></label>
<details id="mission_extra"><summary>ปรับขั้นสูง</summary>""" + "".join(
        '<label><span>{} <b id="mission_{}_v"></b></span>'
        '<input type="range" id="mission_{}" min="{}" max="{}" step="{}" data-tip="{}"></label>'.format(
            label, key, key, low, high, step, label) for key, (label, low, high, step) in ADVANCED.items()
    ) + """</details>
<h3>เหตุการณ์รอบนี้</h3>
<pre class="hint" id="mission_events">ยังไม่มี</pre>
<p class="hint">trim, เส้น และ PID ใช้ค่าจากแท็บ 2–4 (หรือ my_params.json) · บันทึกรอบเต็มที่สั่งมอเตอร์ใน race_log.csv และ race_events.csv</p>
<button class="save" id="mission_save">บันทึก (แรงดันแบตตอนนี้เป็นค่าอ้างอิง)</button>
"""
    script = driving_ui.SCRIPT + race_ui.SCRIPT + "const raceRanges=" + json.dumps(list(LIMITS)) + """;
$("connection").before($("race_bar"));
$("race_bar").hidden = active !== "mission";
const raceLabels={THINK:"หยุดตัดสินใจ",SEARCH:"ค้นหาเส้น",ALIGN:"จัดแนวรถ",LEFT:"ซ้าย", RIGHT:"ขวา", STOP:"หยุด", PARKING:"จอด", STRAIGHT:"ตรง", FOLLOW:"ตามเส้น", CROSS:"ข้ามแยก", TURN_LEFT:"หมุนซ้าย", TURN_RIGHT:"หมุนขวา", PARK_APPROACH:"หาเส้น T", PARK_OFFSET:"ขยับเข้าจอด", DONE:"จอดแล้ว", FAILED:"หยุดตรวจเส้นทาง", STOP_WAIT:"หยุดรอ"};
const raceTasks={route:"เส้นทางกำหนดโดยวิทยากร",calibrate:"ทดสอบล้อทีละขั้น",nstru:"สนามซ้อม NSTRU มีป้ายซ้าย ขวา และ P จุดเขียวที่ไม่มีป้ายให้ตรงไป",full:"อ่านป้ายก่อนถึงจุดเขียว ถ้าไม่มีป้ายให้ตรงไป",line:"วางบนทางตรงที่มีระยะเหลือพอ",cross:"เริ่มก่อนจุดเขียว หยุดเมื่อข้ามแยก",left:"เริ่มก่อนจุดเขียว ฝึกซ้ายโดยไม่ต้องมีป้าย",right:"เริ่มก่อนจุดเขียว ฝึกขวาโดยไม่ต้องมีป้าย",sign:"ยกป้ายให้กล้องดู มอเตอร์จะไม่หมุน",park:"วางรถบนเส้นหลังจุดเขียวสุดท้าย หันหน้าเข้าเส้น T"};
$("mission_practice").onchange=e=>act("set",{practice:e.target.value});
panels.mission = {body:missionBody,show(s) {
  raceChecks(s);raceReview(s);
  for (const k of raceRanges) setRange("mission", k, s[k]);
  $("mission_start").disabled = s.running; $("mission_stop").disabled = !s.running;
  $("mission_time").textContent = s.elapsed.toFixed(1) + " s";
  const m=s.monitor||{}, locked=s.running||s.paused||s.armed;
  raceRoi(s,m.roi);
  drivingShow(s,locked);
  const task=$("mission_practice");
  if(s.classroom){
    if(!task.querySelector('[value="rehearsal"]')){
      task.add(new Option("ซ้อมเต็มสนาม","rehearsal"),1);
      for(const option of task.options){
        if(option.value!=="full")option.textContent+=" (ไม่นับคะแนน)";
      }
    }
    const full=task.querySelector('[value="full"]');
    const score=s.watch_only?"ไม่นับคะแนน":s.simulator?"นับคะแนนจำลอง":"นับคะแนน";
    const label=s.driving.profile==="nstru"?"แข่ง NSTRU (AI) · "+score:"สาธิตเต็มสนาม (ไม่นับคะแนน)";
    if(full.textContent!==label)full.textContent=label;
  }
  task.value=s.rehearsal?"rehearsal":s.practice;
  $("mission_task").textContent=raceTasks[s.practice]+(s.classroom||s.practice==="full"?"":" (ไม่นับคะแนน)");
  $("mission_mode").textContent=s.paused?"พักรอวางรถ":s.armed?"รอกด KEY1":!s.running&&!s.result?(s.checks.some(c=>c[2]==="bad")?"รอตรวจระบบ":"พร้อม"):raceLabels[s.mode]||s.mode;
  if(s.running && m.waiting_green) $("mission_mode").textContent="หยุดรอจุดเขียวและเส้นตัด";
  if(s.running && m.waiting_road) $("mission_mode").textContent="หยุดรอภาพเส้นกลับมา";
  $("mission_reader").textContent=s.practice==="route"?"เส้นทางวิทยากร":s.practice==="calibrate"?"ปิดระหว่างทดสอบ":(m.reader||"classic").toUpperCase()+(m.slot?" ช่อง "+m.slot:"");
  $("mission_sign").textContent=m.sign?(raceLabels[m.sign]||m.sign)+" "+m.confidence+"%":"ไม่มีป้าย";
  $("mission_votes").textContent=(m.votes||0)+" / "+(m.window||7)+" ภาพ (ต้องการ "+(m.need||4)+")";
  const waiting=["FOLLOW","SEARCH","ALIGN"].includes(s.mode);
  const remembered=s.running && s.pending && (waiting || s.mode==="THINK") && !s.turning;
  $("mission_pending").textContent=remembered
    ? s.pending+" · "+(raceLabels[s.pending]||s.pending)+(waiting?" · เหลือ "+m.ttl+" วินาที":" · ถึงจุดเขียว")
    : s.running && s.mode==="THINK"?"ตรงไป · ไม่มีคำสั่ง":"—";
  $("mission_issue").hidden=!s.failure;
  $("mission_issue").textContent=s.failure?"สาเหตุที่หยุด · "+s.failure:"";
  const shapes={lost:"เส้นหาย",cross:"เส้นตัด",wide:"เส้นกว้าง",lane:"เส้นตรง",curve:"โค้ง",T:"เส้น T"};
  $("mission_shape").textContent=(shapes[m.shape]||"—")+" / "+(m.green==null?"ไม่พบ":Math.round(100*m.green)+"%"+(m.green_frames?" ("+m.green_frames+" ภาพ)":""));
  const wheels=s.running&&m.wheels?m.wheels:[0,0];
  $("mission_power").textContent=wheels.join("% · ")+"% / "+(m.fps||0);
  $("mission_why").textContent=m.reason||(s.result?.finished?"กรรมการตรวจตำแหน่งล้อก่อนให้โบนัสจอด":"");
  for(const el of document.querySelectorAll('[id^="mission_"] input, input[id^="mission_"], #mission_save, #mission_practice'))el.disabled=!!locked;
  if(["demo","nstru"].includes(s.driving.profile)){
    $("mission_sign_timeout").disabled=true;
    $("mission_sign_timeout_v").textContent="7 วินาที";
    $("mission_sign_timeout").max=7;
    $("mission_sign_timeout").value=7;
  }else $("mission_sign_timeout").max=6;
  $("mission_watch_only").checked = s.watch_only; $("mission_watch_only").disabled = !!locked;
  $("mission_compensate").checked = s.compensate;
  $("mission_events").textContent = s.events.length ? s.events.join("\\n") : "ยังไม่มี";
}};
for (const k of raceRanges) range("mission", k);
for (const k of ["watch_only", "compensate"]) $("mission_" + k).addEventListener("change", e => act("set", {[k]: e.target.checked}));
$("mission_start").addEventListener("click", () => { say(""); act("start"); });
$("mission_stop").addEventListener("click", () => act("stop"));
$("mission_save").addEventListener("click", () => act("save"));
"""

    def __init__(self, ctx, watch_only=False, log_path=LOG_PATH):
        super().__init__(ctx)
        defaults = MissionConfig()
        self.settings = {k: _clamp(k, ctx.params.get(k, getattr(defaults, k))) for k in LIMITS}
        self.watch_only = watch_only
        self.compensate = True
        self.log_path = log_path
        self.practice = "full"
        self.driving = Driving(ctx, self.studio)
        self.monitor = {}
        self.camera_at = None
        self.vision_error = False
        self.detector = detect_sign
        self.voter = SignVoter(window=7, min_votes=4)
        self.running = False
        self.message, self.level = "", ""
        self.result = None  # summary of the last finished run
        self._new_run()

    # ---- server thread -------------------------------------------------------------------------------------

    def state(self):
        with self._lock:
            return self._snapshot()

    def handle(self, action, data):
        with self._lock:
            if action in ("/program", "/trial", "/confirm_motor"):
                if self.running or getattr(self, "armed", False) or getattr(self, "paused", False):
                    raise ValueError("หยุดรถก่อนปรับค่า")
                if action == "/program" and self.practice == "route":
                    self.driving.program(data, self.simulator)
                    self.message = "บันทึกเส้นทางสาธิตหนึ่งรอบแล้ว"
                elif action == "/trial" and self.practice == "calibrate":
                    self.driving.trial_settings(data.get("stage"), data.get("power"))
                    self.message = "ตรวจล้อและกำลังก่อนกดเริ่ม"
                elif action == "/confirm_motor" and self.practice == "calibrate":
                    self.driving.confirm()
                    self.message = "เก็บค่าที่ทดสอบแล้ว"
                else:
                    raise ValueError("เลือกแบบฝึกให้ตรงกับคำสั่ง")
                return self._snapshot()
            if action == "/photo":
                if self.running or getattr(self, "armed", False) or getattr(self, "paused", False):
                    raise ValueError("จบรอบก่อนดูภาพ")
                return self.review.photo(data.get("number"))
            if action == "/set":
                self._set(data)
            elif action == "/start":
                self._start()
            elif action == "/stop":
                if self.running:
                    self._finish("หยุดแล้ว", finished=False)
            elif action == "/save":
                return self._save()
            else:
                return None
            return self._snapshot()

    def halt(self, message):
        with self._lock:
            if self.running:
                self._finish(message, finished=False)

    # ---- camera loop ---------------------------------------------------------------------------------------

    def step(self, frame, now, fps):
        if self.running and self._last is not None and now - self._last > .30:
            self.voter.reset()
            self.marker.clear_evidence()
        try:
            line_cfg = self.ctx.line._replace(min_green_area=self.settings["green_area"])
            bypass = self.practice in ("route", "calibrate")
            detector = (lambda *_: None) if bypass else self.detector
            # The steering crop is tunable and may contain a sign or just the
            # bottom few rows. Use the standard road view for junctions and T.
            road_cfg = line_cfg._replace(roi_top=JUNCTION_TOP) if self.studio and self.practice != "line" else line_cfg
            observation, line_result, sign = observe(frame, road_cfg, self.voter, detector=detector)
            # Retain the exact detection used for the error. The FSM still
            # receives the original road geometry for junctions and parking.
            selected = line_result
            # A short crop can see just one arm beside a green marker.
            if (road_cfg != line_cfg and line_result.green_box is None
                    and self.run_state.mode in (FOLLOW, PARK_APPROACH)
                    and observation.shape in ("lane", "curve")):
                steering = detect_line(frame, line_cfg)
                # A transverse bar at the far edge of a large crop can drag
                # the centroid sideways before the junction reaches the car.
                if (track_shape(steering) in ("lane", "curve", "lost")
                        and (not steering.found or abs(steering.error - observation.error) <= .35)):
                    selected = steering
                    observation = observation._replace(line_found=steering.found, error=steering.error,
                                                       shape=observation.shape if steering.found else "lost")
            self.vision_error = False
            self.camera_at = self.ctx.clock()
        except Exception:
            if not self.vision_error and getattr(self.ctx, "ai_health", None):
                self.ctx.ai_health.event("race_error")
            self.vision_error = True
            self.camera_at = None
            with self._lock:
                self.monitor = {k: v for k, v in self.monitor.items() if k != "roi"}
            self.halt("อ่านป้าย AI ไม่ได้ หยุดรถแล้ว")
            self.level = "bad"
            self.message = "อ่านป้าย AI ไม่ได้ กลับไปทดสอบโมเดลหรือเลือก Classic"
            return frame, None
        command, motors = None, None
        teacher = getattr(detector, "__self__", None)
        raw = getattr(teacher, "reading", None)
        label, score, reason = raw or ((sign.label, sign.confidence, "") if sign else ("", 0, ""))
        with self._lock:
            votes, window = self.voter.tally()
            self.monitor = dict(reader=self.practice if bypass else getattr(teacher, "mode", "classic"), slot=getattr(teacher, "active", None),
                                sign=label, candidate=getattr(teacher, "candidate", False), confidence=round(score*100), reason=reason,
                                votes=votes, need=self.voter.min_votes, window=window,
                                shape=observation.shape, green=observation.green_bottom, fps=round(fps, 1))
            if self.studio:
                if self.practice == "line" or selected is not line_result:
                    source = "steering"
                elif road_cfg == line_cfg:
                    source = "shared"
                else:
                    source = "junction"
                self.monitor["roi"] = dict(steering=line_cfg.roi_top, junction=JUNCTION_TOP,
                                           source=source, found=selected.found, pid=False,
                                           line_only=self.practice == "line")
            reviewing = self.running
            previous, before = self.run_state, len(self.events)
            if reviewing:
                command, motors = self._advance(observation, line_result, now, sign)
                if (self.studio and self.practice != "calibrate" and
                        self.driving.motion.stalled(frame, now, motors, self.run_state.mode)):
                    self._event("STALL", "ตรวจล้อและพื้นสนาม")
                    self._fault("ภาพพื้นไม่เปลี่ยน รถอาจติดขัด ตรวจล้อก่อนเริ่มต่อ")
                    motors = None
                    command = fsm.Command("stop")
            self.monitor.update(waiting_green=self.marker.waiting is not None,
                                waiting_road=self.run_state.road_lost_at is not None, wheels=[round(v*100) for v in (motors or (0, 0))],
                                ttl=round(max(0, self.run_state.pending_until-now), 1) if self.run_state.pending else 0)
            if reviewing:
                self.review.inspect(frame, self, self.events[before:], observation, previous)
            running, mode, pending, elapsed = self.running, self.run_state.mode, self.run_state.pending, self.elapsed
        if command is not None and command.display is not None:
            self.ctx.show(command.display)
        if command is not None and command.beep:
            self.ctx.beep()
        left, right = motors or (0.0, 0.0)
        status = "{} {} {:.1f}s".format(mode, pending or "", elapsed) if running else "READY " + mode
        steering_box = junction_box = None
        if self.studio:
            steering_box = roi_box(frame.shape, line_cfg)
            junction_box = (line_result.roi_box if self.practice != "line" else
                            roi_box(frame.shape, line_cfg._replace(roi_top=JUNCTION_TOP)))
        picture = draw_overlay(frame, VizState(fsm_state=status, line_roi=selected.roi_box, cx=selected.cx,
                                               steering_roi=steering_box, junction_roi=junction_box,
                                               cy=selected.cy, sign=sign, steer=self.steer, motor_left=left,
                                               motor_right=right, fps=fps))
        return picture, motors

    @property
    def motor_stop_at(self):
        if self.running and self.run_state.mode == fsm.PARK_OFFSET:
            return self.run_state.entered_at + self.cfg.park_offset
        return None

    def _advance(self, observation, line_result, now, detection):
        """One FSM step under the lock. Returns (command, motors); motors are None when watching only."""
        if self.started is None:
            self.started = self._last = now
        dt, self._last = max(now - self._last, 1e-3), now
        self.intervals.append(dt)
        self.elapsed = now - self.started
        previous = self.run_state
        task = self.practice
        if task == "calibrate":
            if self.elapsed >= .35 or self.watch_only:
                if not self.watch_only:
                    self.driving.trial = (self.driving.stage, self.driving.power)
                self._finish("ตรวจว่าล้อหมุนจริงก่อนยืนยัน" if not self.watch_only else "ดูอย่างเดียว ไม่ได้ทดสอบล้อ", True)
                return fsm.Command("stop"), None
            return fsm.Command("drive"), self.driving.pulse()
        if task not in ("full", "nstru", "route") and self.elapsed >= (4 if task == "line" else 12):
            self._finish("จบการฝึกตามเวลา" if task == "line" else "หมดเวลาฝึก", task == "line")
            return fsm.Command("stop"), None
        if task == "sign":
            if observation.sign:
                self._event("SIGN", observation.sign)
                self._finish("ยืนยันป้าย " + observation.sign, True)
            return fsm.Command("stop"), None
        # A black frame and a bare transverse bar are contours too. Check
        # the road on every departure, including after the mandatory stop.
        if (previous.mode in (fsm.THINK, STOP_WAIT)
                or (previous.mode in (FOLLOW, PARK_APPROACH) and observation.shape in ("wide", "cross"))):
            if not visible_stem(line_result):
                observation = observation._replace(line_found=False)
        ready = self.marker.update(line_result, observation, self.cfg, now)
        # Keep the observed position in the monitor. A confirmed green can
        # briefly leave the image while stationary before the cross is visible.
        observation = observation._replace(marker_ready=ready, green_bottom=(
            self.marker.confirmed_bottom if ready and observation.green_bottom is None else observation.green_bottom))
        self.monitor.update(green_frames=self.marker.count, cross=self.marker.cross)
        if task in ("left", "right", "cross", "line"):
            observation = observation._replace(sign=None)
            if task == "line":
                observation = observation._replace(green_bottom=None)
            elif previous.mode == FOLLOW and ready:
                observation = observation._replace(sign=task.upper() if task != "cross" else None)
        if (task == "route" and previous.mode == FOLLOW and not previous.locked and ready
                and observation.green_bottom >= self.cfg.green_trigger):
            action = self.driving.route[self.driving.index]
            observation = observation._replace(sign=action)
        # Do not vote again for the same physical sign still in view.
        if self.passed_sign.repeated(detection):
            self.voter.reset()
            observation = observation._replace(sign=None)
        # On an early trigger the black bar can still be outside the ROI.
        # Approach slowly until it is visible or the green reaches the near
        # zone. A lone green flash on a clear lane only slows this frame.
        creeping = False
        if (previous.mode == FOLLOW and not previous.locked and task != "line"
                and self.marker.count
                and observation.green_bottom >= self.cfg.green_trigger
                and (self.marker.cross or (self.marker.count >= 2 and observation.green_bottom >= .85))
                and not ready and self.marker.waiting is None):
            # A marker on the nearer arm may lead the actual crossing.
            # Never creep again after braking or use this as proof of a cross.
            if not self.marker.cross and visible_stem(line_result, approaching=True):
                if self.marker.creep_since is None:
                    self.marker.creep_since = now
                creeping = now - self.marker.creep_since < .45
            if not creeping:
                self.marker.waiting = now
                self._event("WAIT GREEN", "รอยืนยันจุดเขียวและเส้นตัด")
        if (self.marker.creep_since is not None and not creeping and not ready
                and self.marker.waiting is None):
            self.marker.waiting = now
        if self.marker.waiting is not None:
            if now - self.marker.waiting >= 1.6 or not observation.line_found:
                self._fault("ยืนยันจุดเขียวกับเส้นตัดไม่ได้ ตรวจตำแหน่งจุดเขียว เส้นดำ และกรอบมองเส้น")
                return fsm.Command("stop"), None
        if self.expired_sign and previous.mode == FOLLOW:
            if observation.sign == self.expired_sign:
                self.expired_sign = None
                self.message = "ยืนยันป้ายใหม่แล้ว"
            elif observation.sign or (ready and observation.green_bottom >= self.cfg.green_trigger):
                self._fault("ยังไม่ได้ยืนยันป้าย {} วางรถก่อนป้ายเพื่ออ่านใหม่".format(self.expired_sign))
                return fsm.Command("stop"), None
        detail = self.monitor.get("reason", "")
        if detail and detail != self.last_reason:
            self._event("SKIP", "{} {}% {}".format(self.monitor["sign"], self.monitor["confidence"], detail))
        self.last_reason = detail
        self.run_state, command = fsm.step(previous, observation, now, self.cfg)
        mode = self.run_state.mode
        if mode == FOLLOW and self.marker.waiting is not None:
            command = command._replace(kind="stop", left=0., right=0.)
        if mode in (PARK_APPROACH, fsm.PARK_OFFSET):
            self.parking = True
        if mode == fsm.SEARCH and command.kind == "drive":
            power = self.driving.search_power(self.cfg.turn_speed)
            # Keep the angular impulse bounded when a car needs a stronger pulse.
            duration = min(.5, .09 / power) if power else 0.
            if now - self.run_state.entered_at >= .25 + duration:
                self.run_state = self.run_state._replace(mode=fsm.FAILED)
                mode, command = fsm.FAILED, fsm.Command("stop", display="SEARCH LOST")
            else:
                p = self.run_state.side * power
                command = fsm.Command("drive", p, -p)
        if previous.mode == FOLLOW and previous.pending and not self.run_state.pending and mode == FOLLOW:
            self._event("EXPIRED", previous.pending + " หมดอายุ")
        if task == "route" and mode == fsm.THINK and previous.mode != mode:
            self._event("ROUTE", str(self.driving.index+1) + " " + (self.run_state.pending or "STRAIGHT"))
        if task != "route" and command.display in SIGN_NAMES and previous.pending != command.display and observation.sign:
            self._event("READ", "{} {}%".format(command.display, self.monitor.get("confidence", 0)))
        if mode != previous.mode or command.display is not None:
            self._event(mode, command.display)
            if mode == fsm.CROSS:
                self.passed_sign.consume(self.run_state.pending, detection)
                action = "STOP" if previous.mode == STOP_WAIT else self.run_state.after_cross or "ตรงไป"
                self.junctions.append(action)
                self._event("GO", self.run_state.after_cross or "ตรงไป")
                if task == "route":
                    self.driving.index += 1
        # Start a fresh vote on entry to recovery so a conflicting sign can stop the car.
        recovering = (fsm.SEARCH, fsm.ALIGN)
        checking = (previous.mode in recovering and mode in recovering and
                    self.run_state.pending and not self.run_state.turn_direction)
        blocked = self.run_state.locked and not (self.cfg.demo and self.run_state.count > 0)
        if not checking and (blocked or mode not in (FOLLOW, fsm.THINK)
                             or previous.mode not in (FOLLOW, fsm.THINK)):
            self.voter.reset()
        if mode != FOLLOW or self.run_state.locked:
            self.marker = Marker()
        if command.kind != "follow":
            self.pid.reset()
            self.steer = 0.
        elif observation.line_found:
            self.steer = self.pid.update(observation.error, dt)
            if self.studio:
                self.monitor["roi"]["pid"] = True
        speed = speed_for_error(observation.error, *self.speeds)
        limit = self.driving.ceiling
        if command.kind == "drive":
            limit = min(limit, max(abs(command.left), abs(command.right)))
        if mode == FOLLOW:
            # At low camera rates an unsigned junction can pass between
            # frames. Bound travel per frame, even before seeing green.
            # HUD smoothing hides slow frames. Remember recent worst-case
            # spacing and budget travel for the next image conservatively.
            fps = min(self.monitor["fps"], 1. / max(self.intervals))
            if creeping:
                limit = min(limit, .18)
            if self.driving.profile == "nstru" and task != "line" and fps > 0:
                floor = max(self.driving.values.get(k, 0) for k in ("launch", "left", "right")) / 100.
                step = .04 if self.marker.count else .08
                limit = min(limit, max(floor, step * fps))
            # Begin slowing on the first candidate, before majority voting.
            if ((self.monitor["sign"] and not detail) or self.monitor["candidate"]
                    or self.run_state.pending):
                limit = min(limit, self.cfg.sign_speed)
            if self.marker.count or self.run_state.locked:
                limit = min(limit, self.cfg.approach_speed)
                if (self.marker.count and not ready and fps > 0
                        and self.cfg.green_confirm / fps >= .6):
                    floor = max(self.driving.values.get(k, 0) for k in ("launch", "left", "right")) / 100.
                    limit = min(limit, max(floor, .75*self.cfg.approach_speed))
            if observation.shape == "curve" or abs(observation.heading or 0) > .08:
                speed = min(speed, self.speeds[0]*.70)
        if mode in (PARK_APPROACH, fsm.PARK_OFFSET):
            if mode == PARK_APPROACH and command.kind == "follow" and observation.heading is not None:
                self.steer += .25*observation.heading
            limit = min(limit, self.cfg.park_speed, self.settings["park_speed"])
            speed = limit
            self.steer = min(speed, max(-speed, self.steer))
        motors = motors_for(command, self.steer, speed, self.ctx.trim)
        motors = self.driving.apply(motors, limit, now)
        if mode in (FOLLOW, PARK_APPROACH) and not observation.line_found:
            if self.lost_since is None:
                self.lost_since = now
                self._event("LOST", "ไม่เห็นเส้น หยุดล้อ")
        else:
            self.lost_since = None
        if (mode in (FOLLOW, PARK_APPROACH) and self.marker.waiting is None
                and observation.shape in ("wide", "cross")):
            if self.wide_since is None:
                self.wide_since = now
        else:
            self.wide_since = None
        if self.wide_since is not None and now - self.wide_since >= 1.0:
            self._fault("เห็นแต่เส้นกว้างนานเกินไป ตรวจกรอบภาพและสีเส้น")
        elif mode == fsm.FAILED:
            self._fault({"CHECK GAP": "จุดเขียวอยู่ใกล้กันเกินไป อาจข้ามแยก ลองลดความเร็วก่อนจุดเขียว",
                         "PARK ANGLE": "รถยังไม่ตรงก่อนถึง T ตรวจแนวทางเข้าจอด",
                         "SIGN CONFLICT": "พบป้ายขัดกัน ตรวจป้ายที่แยกนี้",
                         "SIGN TIME": "ป้ายหมดอายุ ตรวจระยะจากป้ายถึงจุดเขียว",
                         "SEARCH LOST": "ค้นหาเส้นไม่สำเร็จ วางรถใหม่",
                         "ALIGN POWER": "กำลังหมุนที่สอบเทียบสูงกว่าค่าที่อนุญาต ตรวจค่าเลี้ยวและเพดานกำลัง",
                         "ALIGN LOST": "จัดแนวไม่สำเร็จ ตรวจมุมล้อและเส้นทาง",
                         "CHECK ROAD": "ไม่เห็นทางขณะหยุดตัดสินใจ",
                         "CHECK P": "พบเส้น T แต่ยังไม่ยืนยันการเข้าจอด ตรวจป้าย P และจุดเขียว",
                         "TURN LOST": "หมุนแล้วไม่พบเส้นใหม่ ตรวจความเร็วหมุนและเวลาข้ามแยก", "LOST STOP": "ไม่เห็นเส้นหลังหยุดรอ"}.get(
                command.display, "ตรวจเส้นทางเข้าจอดและเส้น T"))
        elif mode == DONE:
            self._finish("จบภารกิจ", finished=True)
        elif mode == FOLLOW and ((task == "cross" and previous.mode == fsm.CROSS)
                                 or (task in ("left", "right") and previous.turn_direction == task.upper())):
            self._finish("จบการฝึก", finished=True)
        elif self.time_limit is not None and self.elapsed >= self.time_limit:
            self._finish("หมดเวลา", finished=False)
        elif self.lost_since is not None and now-self.lost_since > LOST_LINE_STOP:
            self.review.failure = "ไม่เห็นเส้นนานเกินกำหนด ลองลดความเร็วและตรวจกรอบมองเส้น"
            self._lost_line()
        return command, None if (self.watch_only or not self.running) else motors

    def _event(self, mode, text):
        self.events.append((round(self.elapsed, 2), mode, text))

    def _fault(self, message):
        self.review.failure = message
        self._finish(message, False)

    # ---- helpers (call with the lock held) -----------------------------------------------------------------

    def _lost_line(self):
        self._finish("หยุดเพราะไม่เห็นเส้นนานเกิน {:.0f} วินาที".format(LOST_LINE_STOP), finished=False)

    def _new_run(self):
        self.run_state = MissionState()
        self.intervals = deque(maxlen=12)
        self.events = []
        self.scored = False
        self.parking = False
        self.expired_sign = None
        self.passed_sign = PassedSign()
        self.junctions = []
        self.driving.reset()
        self.review = RunReview()
        self.marker = Marker()
        self.last_reason = ""
        self.started = self._last = self.lost_since = self.wide_since = None
        self.elapsed, self.steer, self.voltage = 0.0, 0.0, None
        self.pid, self.cfg, self.speeds = None, None, None

    def needs_ai(self):
        return bool(self.classroom and self.classroom.app.teacher and self.practice == "full"
                    and not self.rehearsal and not self.watch_only and self.driving.profile == "nstru"
                    and not self._eligible())

    def _eligible(self):
        if not self.classroom:
            return True
        teacher = self.classroom.app.teacher
        return bool(not self.rehearsal and self.practice == "full" and self.driving.profile == "nstru" and
                    not self.watch_only and teacher and teacher.mode == "ai" and
                    teacher.active in teacher.models and self.detector == teacher.detect)

    def _start(self):
        if self.running:
            return
        if self.needs_ai():
            raise ValueError("ไปหน้าสอน AI ทดสอบและเลือก AI หรือเลือกซ้อมเต็มสนาม")
        if self.practice == "route":
            if self.ctx.clock() >= self.driving.route_until:
                raise ValueError("กรุณายืนยันเส้นทางสาธิตก่อนเริ่ม")
            self.driving.route_until = 0
        if self.practice == "calibrate" and self.driving.power/100. > self.ctx.pid["max_speed"]:
            raise ValueError("กำลังทดสอบเกินเพดาน PID")
        self._new_run()
        self.result = None
        if self.practice == "park":
            self.run_state = MissionState(mode=PARK_APPROACH)
        self.scored = self._eligible()
        self._event("START", self.practice + " / " + self.driving.profile)
        reference = self.ctx.params.get("reference_voltage", 12.0)
        self.voltage = self.ctx.battery() if self.compensate else None
        pid = self.ctx.pid
        self.speeds = (compensate(pid["max_speed"], self.voltage, reference),
                       compensate(pid["min_speed"], self.voltage, reference))
        base = MissionConfig(**self.settings)
        self.cfg = base._replace(park_speed=compensate(base.park_speed, self.voltage, reference),
                                 cross_speed=compensate(base.cross_speed, self.voltage, reference),
                                 turn_speed=compensate(base.turn_speed, self.voltage, reference))
        self.cfg = self.driving.configure(self.cfg)
        if self.classroom and self.scored:
            teacher = self.classroom.app.teacher
            tuning = dict(profile=self.driving.profile, reader=teacher.mode, slot=teacher.active,
                          signs=teacher.applied_config._asdict(), settings=self.settings,
                          threshold=teacher.applied_threshold, votes=teacher.applied_votes,
                          pid=pid, trim=self.ctx.trim._asdict(), line=self.ctx.line._asdict(),
                          calibration=self.driving.values, mission=self.cfg._asdict(),
                          compensate=self.compensate, reference=reference, speeds=self.speeds)
            self._event("TUNING", json.dumps(tuning, sort_keys=True))
        self.pid = PID(kp=pid["kp"], kd=pid["kd"])
        self.voter.reset()
        self.running = True
        self.message = "ดูอย่างเดียว: ถือรถเดินตามสนาม" if self.watch_only else ""
        self.level = ""
        self.ctx.show("GO")

    def _finish(self, message, finished):
        self.running = False
        if finished:
            self.review.failure = ""
        elif not self.review.failure:
            self.review.failure = message
        if (self.classroom and self.classroom.sets and self.practice == "full" and
                self.driving.profile == "nstru" and not self.watch_only and self.started is not None):
            self.classroom.sets.record(self.elapsed, finished, getattr(self, "replacements", 0), self.scored)
        self._event("FINISH" if finished else "STOP", message)
        if self.practice != "full" or (self.classroom and not getattr(self, "scored", False)):
            if self.practice == "full":
                message += " · ซ้อม {:.1f} วินาที ไม่นับคะแนน".format(self.elapsed)
            self.message, self.level = message, "ok" if finished else "bad"
            self.result = None
            self.ctx.show("PRACTICE")
            return
        bonus = self.bonus_rule(self.events)
        self.result = {"elapsed": round(self.elapsed, 2), "finished": finished, "bonus": bonus,
                       "net": round(self.elapsed - bonus, 2), "voltage": self.voltage}
        self.message = "{} ใน {:.2f} วินาที โบนัสประมาณ {:.0f} วินาที Net Time ประมาณ {:.2f} (ยังไม่รวม penalty)".format(
            message, self.elapsed, bonus, self.elapsed - bonus)
        self.level = "ok" if finished else "bad"
        if self.watch_only or self.started is None:
            return
        pid = self.ctx.pid
        row = dict(time=time.strftime("%H:%M:%S"), elapsed=round(self.elapsed, 2), finished=finished,
                   voltage=self.voltage, bonus=bonus, kp=pid["kp"], kd=pid["kd"], max_speed=pid["max_speed"])
        try:
            append_log(self.log_path, row)
            path = os.path.join(os.path.dirname(self.log_path), "race_events.csv")
            with open(path, "a", encoding="utf-8", newline="") as handle:
                writer = csv.writer(handle)
                if handle.tell() == 0:
                    writer.writerow(("finished_at", "elapsed", "event", "detail"))
                stamp = time.strftime("%Y-%m-%d ") + row["time"]
                writer.writerows((stamp, t, mode, text) for t, mode, text in self.events)
        except OSError as exc:  # e.g. the SD card went read-only; the run result still shows on the page
            self.message += " · บันทึก log ไม่ได้: {}".format(exc)

    def _set(self, data):
        if self.running or getattr(self, "armed", False) or getattr(self, "paused", False):
            raise ValueError("หยุดรถหรือยกเลิกการเตรียมก่อนปรับค่า")
        for key, value in data.items():
            if key == "practice":
                rehearsal = bool(self.classroom and value == "rehearsal")
                if rehearsal:
                    value = "full"
                if value not in self.practices:
                    raise ValueError("ไม่พบแบบฝึก")
                self.driving.route_until = 0
                self.driving.trial = None
                self.practice = value
                self.rehearsal = rehearsal
                if value in ("route", "calibrate") and self.driving.profile != "nstru":
                    self.driving.profile = "demo"
                    self.driving.search = False
            elif key == "profile":
                if value not in PROFILES or self.practice in ("route", "calibrate"):
                    raise ValueError("เลือกรูปแบบการขับให้ตรงภารกิจ")
                self.driving.profile = value
                self.driving.search = False
            elif key in ("search", "wait"):
                if (type(value) is not bool or self.practice in ("route", "calibrate") or
                        self.driving.profile != ("demo" if key == "search" else "standard")):
                    raise ValueError("ตัวเลือกไม่ตรงโหมดขับ")
                setattr(self.driving, key, value)
            elif key in ("watch_only", "compensate"):
                if not isinstance(value, bool):
                    raise TypeError("{} must be true or false".format(key))
                setattr(self, key, value)
            elif key in LIMITS:
                self.settings = dict(self.settings, **{key: _clamp(key, value)})  # used from the next Start
            else:
                raise ValueError("unknown setting: {}".format(key))

    def _save(self):
        volts = self.ctx.battery()
        reference = volts if volts is not None else self.ctx.params.get("reference_voltage", 12.0)
        try:
            self.ctx.save(reference_voltage=reference, **self.settings)
        except OSError as exc:  # e.g. the SD card went read-only
            self.message, self.level = "บันทึกไม่สำเร็จ: {}".format(exc), "bad"
            return dict(self._snapshot(), saved=False)
        self.ctx.params["reference_voltage"] = reference
        self.message = "บันทึกแล้ว {} reference_voltage={}".format(
            "  ".join("{}={}".format(k, v) for k, v in sorted(self.settings.items())), reference)
        self.level = "ok"
        return dict(self._snapshot(), saved=True)

    def _snapshot(self):
        events = ["{:5.1f}s  {:14s} {}".format(t, mode, display or "") for t, mode, display in (self.events[-SHOWN_EVENTS:] if self.running else self.events[-200:]) if mode != "TUNING"]
        idle = not (self.running or getattr(self, "paused", False) or getattr(self, "armed", False))
        photos = [(n, meta["title"]) for n, meta, _ in self.review.photos] if idle else []
        sets = self.classroom.sets if self.classroom else None
        return dict(self.settings, presets=sets.summary() if sets and idle else [], classroom=bool(self.classroom), eligible=self._eligible(),
                    scored=self.scored, rehearsal=self.rehearsal, junctions=self.junctions[:], driving=self.driving.snapshot(), simulator=self.simulator,
                    checks=readiness(self) if idle else [], photos=photos,
                    turning=bool(self.run_state.turn_direction),
                    failure=self.review.failure if not self.running and not getattr(self, "armed", False) else "",
                    tips=self.review.tips if idle else [], monitor=self.monitor, practice=self.practice, running=self.running, watch_only=self.watch_only, compensate=self.compensate,
                    mode=self.run_state.mode, pending=self.run_state.pending, elapsed=round(self.elapsed, 1),
                    events=events, result=self.result, message=self.message, level=self.level,
                    bonus=bonus_parts(self.events))
