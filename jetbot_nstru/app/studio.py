"""Panels reserved for Studio. Notebook and competition entrypoints stay independent."""
import secrets
import threading
import time

from .camera import CameraPanel
from .page import replace_required
from .core import App, build_page, PAGE_HIDE
from .manual import ManualPanel
from .race_support import readiness
from .maintenance import MaintenancePanel
from .pid import PidPanel, update_settings
from .classroom import Classroom
from .teacher import Teacher
from .race import KeyPresses, LinePanel, RacePanel as BaseRacePanel, TrimPanel


VERSION = "0.5.0-beta.18"


class Tuning(PidPanel):
    title = "ตามเส้น"

    def __init__(self, ctx):
        super().__init__(ctx)
        self.driver.maximum = 1.
        ctx.pid = update_settings(ctx.pid, {"max_speed": ctx.params.get("max_speed", .35)}, 1.)
        self.driver.settings = dict(ctx.pid)

    controls = """
<div class="presets"><button id="slow">มือใหม่</button><button id="medium">สมดุล</button>
<button id="fast">เร็ว</button></div>
""" + replace_required(PidPanel.controls,
    ('max="0.8"', 'max="1"'),
    ("ความเร็วทางตรง", "เพดานกำลัง · 0.35 = 35%"),
    ("จูน PID (Module 4)", "วิ่งตามเส้น"),
    ("Kp: เลี้ยวแรงตาม error", "ความไวในการเลี้ยว · Kp"),
    ("Kd: ลดการส่าย", "ลดอาการส่าย · Kd")) + """
<h3>โรงรถ · บันทึกชุดการขับไว้ในเครื่องนี้</h3>
<div class="row2"><button id="keep">จำค่าชุดนี้</button><button id="undo">ย้อนค่า</button></div>
<p id="garage_status" role="status" class="hint" hidden></p>
<div id="garage" class="presets"></div>
"""
    script = PidPanel.script + """
const garageKey="garage-"+studioId;
let prior=null;
function settings(){
  return Object.fromEntries(["kp","kd","min_speed","max_speed"].map(k=>[k,Number($("pid_"+k).value)]));
}
async function load(v){
  if(active!=="pid" || $("pid_start").disabled){say("หยุดรถก่อนเปลี่ยนชุด","bad");return;}
  const before=settings();
  if(await act("set",v))prior=before;
}
$("slow").onclick=()=>load({max_speed:.22,min_speed:.12,kp:.23,kd:.025});
$("medium").onclick=()=>load({max_speed:.31,min_speed:.16,kp:.29,kd:.035});
$("fast").onclick=()=>load({max_speed:.40,min_speed:.18,kp:.33,kd:.04});
$("undo").onclick=()=>prior?load(prior):say("ยังไม่มีค่าก่อนหน้า");
function garageNotice(text){
  $("garage_status").hidden=false;
  feedback($("garage_status"),text,true);
}
function validPreset(v){
  const keys=["kp","kd","min_speed","max_speed"];
  return v && Object.keys(v).length===keys.length && keys.every(k=>{
    const el=$("pid_"+k);
    return Number.isFinite(v[k]) && v[k]>=Number(el.min) && v[k]<=Number(el.max);
  });
}
function readGarage(){
  try{
    const raw=localStorage.getItem(garageKey);
    if(raw===null)return [];
    let sets;
    try{sets=JSON.parse(raw);}catch{}
    if(Array.isArray(sets)&&sets.length<=3&&sets.every(validPreset))return sets;
    let backup=garageKey+".backup";
    for(let n=1; ; n++){
      const old=localStorage.getItem(backup);
      if(old===raw)break;
      if(old===null){localStorage.setItem(backup,raw);break;}
      backup=garageKey+".backup."+n;
    }
    garageNotice("เปิดชุดโรงรถเดิมไม่ได้ สำรองไว้ที่ "+backup+" ค่าบนรถยังเหมือนเดิม");
  }catch{
    $("keep").disabled=true;
    garageNotice("อ่านหรือสำรองโรงรถไม่ได้ จึงระงับการบันทึกเพื่อเก็บข้อมูลเดิม");
  }
  return [];
}
function garage(sets){
  $("garage").replaceChildren();
  sets.forEach((v,i)=>{
    const b=document.createElement("button");
    b.textContent="ชุด "+(i+1)+" · "+Math.round(v.max_speed*100)+"%";
    b.dataset.tip=studioTips.garage;
    b.onclick=()=>load(v);
    $("garage").append(b);
  });
}
$("keep").onclick=()=>{
  const sets=readGarage();
  if($("keep").disabled)return;
  const next=[...sets,settings()].slice(-3);
  try{localStorage.setItem(garageKey,JSON.stringify(next));}
  catch{garageNotice("บันทึกชุดไม่ได้ ตรวจพื้นที่ว่างบนเครื่อง");return;}
  garage(next);say("เก็บไว้ในโรงรถแล้ว · จำ 3 ชุดล่าสุด","ok");
};
garage(readGarage());
"""


class RacePanel(BaseRacePanel):
    """On a real Studio robot the page can arm a run, but only KEY1 can start it."""
    armed = False
    requires_key = True
    studio = True
    practices = BaseRacePanel.practices + ("calibrate", "route")
    key_fault = False
    controls = replace_required(BaseRacePanel.controls,
        ('id="mission_start">Start', 'id="mission_start">เตรียมแข่ง'))
    controls = replace_required(controls,
        ("</select>", '<option value="calibrate">สอบเทียบมอเตอร์</option><option value="route">เส้นทางวิทยากร</option></select>', 1))
    script = BaseRacePanel.script + """
const showRace = panels.mission.show;
panels.mission.show = s => {
  showRace(s);
  $("mission_start").textContent = s.armed ? "รอกด KEY1 บนรถ" : "เตรียมแข่ง";
  $("mission_start").disabled = !s.can_arm || driveBusy;
  $("mission_stop").disabled = !(s.armed || s.running || s.paused);
  $("mission_stop").textContent = s.armed ? "ยกเลิก (Space)" : "Stop (Space)";
};
"""

    def _key_down(self):
        try:
            down = self.key.pressed()
        except Exception:
            self.key_fault = True
            return None
        self.key_fault = down is None
        return None if self.key_fault else bool(down)

    def handle(self, action, data):
        if action == "/start":
            down = self._key_down() if self.key is not None else None
            with self._lock:
                blockers = [name for name, _, status in readiness(self) if status == "bad"]
                if blockers:
                    raise ValueError("ยังไม่พร้อม ตรวจ " + ", ".join(blockers))
                if not self._can_arm() or down is not False:
                    raise ValueError("ตรวจปุ่ม KEY1 และปล่อยปุ่มก่อนเตรียมแข่ง")
                self.presses = KeyPresses()
                self.armed = True
                self.message = self.level = ""
                self.ctx.show("READY")
                return self._snapshot()
        if action == "/stop":
            self.armed = False
        return super().handle(action, data)

    def halt(self, message):
        self.driving.route_until = 0
        self.armed = False
        super().halt(message)

    def _toggle(self, now):
        if not (self.armed or self.running or self.paused):
            return
        self.armed = False
        if not self.running and any(status == "bad" for _, _, status in readiness(self)):
            self.message, self.level = "ตรวจความพร้อมอีกครั้งก่อนเริ่ม", "bad"
            return
        if not self.running and self.classroom:
            teacher = self.classroom.app.teacher
            if getattr(teacher, "runtime", None) and teacher.mode != "classic":
                teacher.runtime.event("race_ai", teacher.active)
        super()._toggle(now)

    def _clear(self):
        self.armed = False
        super()._clear()
        self.message = ""

    def _can_arm(self):
        return (self.key is not None and not self.running and not self.paused and
                not self.armed and not (self.result and self.result["finished"]))

    def _snapshot(self):
        state = super()._snapshot()
        finished = self.result is not None and self.result["finished"]
        idle = not (self.running or self.paused or finished)
        state.update(armed=self.armed, can_arm=self._can_arm() and not any(c[2] == "bad" for c in state["checks"]))
        if self.key is None:
            state["key"] = "ไม่พบปุ่ม KEY1 จึงเริ่มแข่งไม่ได้"
        elif idle:
            state["key"] = "วางรถที่จุดเริ่ม แล้วกดปล่อย KEY1 บนรถ" if self.armed else "กดเตรียมแข่งก่อน แล้วจึงกด KEY1 บนรถ"
        return state


class Workshop(App):
    """Serialize control transitions with the frame loop, including physical KEY1 events."""
    studio = True

    def __init__(self, panels, ctx, clock=time.monotonic):
        super().__init__(panels, ctx, clock)
        self.gate = threading.RLock()
        self.teacher = self.panels.get("signs")
        race = self.panels.get("mission")
        self.lesson = Classroom(self, race) if isinstance(race, BaseRacePanel) else None
        if self.lesson:
            race.classroom = self.lesson
        if isinstance(self.teacher, Teacher):
            self.teacher.race = self.panels["mission"]
            self.teacher.race.detector = self.teacher.detect

    def racing(self):
        race = self.panels["mission"]
        return race.key_run and (race.running or race.paused)

    def handle(self, path, data):
        with self.gate:
            if (getattr(self.teacher, "runtime", None) and self.teacher.runtime.busy()
                    and path in ("/manual/arm", "/manual/drive", "/pid/start", "/trim/run",
                                 "/mission/start", "/maintenance/request")):
                raise ValueError("รอ AI ประมวลผลเสร็จก่อนเริ่ม")
            if isinstance(self.teacher, Teacher) and self.teacher.training and path not in (
                    "/ping", "/halt", "/signs/stop_train"):
                raise ValueError("รถหยุดระหว่างฝึก AI กดหยุดฝึกก่อนเปลี่ยนหน้า")
            maintenance = self.panels.get("maintenance")
            if maintenance and maintenance.busy and path not in ("/ping", "/halt"):
                raise ValueError("กำลังเริ่มระบบใหม่")
            if self.racing() and path not in ("/ping", "/halt", "/mission/stop"):
                raise ValueError("กำลังแข่ง ปรับค่าได้หลังจบรอบ")
            if path in ("/halt", "/mission/stop") and self.panels["mission"].paused:
                race = self.panels["mission"]
                with race._lock:
                    race._finish("หยุดขณะพัก", False)
            if path in ("/manual/arm", "/pid/start", "/trim/run", "/mission/start"):
                camera = self.panels.get("camera")
                if camera and camera.restore_at is not None:
                    raise ValueError("รอกล้องปรับแสงก่อนเริ่ม")
            if self.lesson:
                reply = self.lesson.guard(path, data)
                if reply is not None:
                    return reply
            reply = super().handle(path, data)
            if self.lesson and self.lesson.token and not self.lesson.busy() and (
                    path == "/halt" or self.active != "mission"):
                self.lesson.lock()
            return reply

    def step(self, frame, now, fps):
        with self.gate:
            if self.lesson:
                self.lesson.expire()
            if "camera" in self.panels:
                frame = self.panels["camera"].process(frame, now, self.active)
            return super().step(frame, now, fps)


class Controller:
    """One paired operator and one active control page. Spectators use read-only /live."""
    def __init__(self, app, discovery):
        self.app, self.discovery = app, discovery
        self.key = app.panels["mission"].key
        if "maintenance" in app.panels:
            panel = app.panels["maintenance"]
            panel.key, panel.discovery = self.key, discovery
        self.presses = KeyPresses()
        self.pending = None
        self.client = None
        self.expires = 0
        self.request_until = 0
        self.transfer = None
        self.moving = False

    def _idle(self, now):
        panels = self.app.panels
        race = panels["mission"]
        maintenance = panels.get("maintenance")
        return not (self.moving or race.armed or race.running or race.paused or
                    panels["manual"].ticket or
                    ("trim" in panels and panels["trim"].timed.running(now)) or
                    ("pid" in panels and panels["pid"].driver.running) or
                    (maintenance and (maintenance.pending or maintenance.busy)) or
                    getattr(self.app.teacher, "training", False))

    def _cancel_transfer(self):
        self.transfer = None
        self.app.ctx.show(self.discovery.info["ssid"], big=False)

    def _transfer(self, token, client, action, now):
        if self.transfer and now >= self.transfer_deadline:
            self._cancel_transfer()
        if action == "request":
            if self.transfer:
                raise ValueError("มีคำขออยู่แล้ว รอให้คำขอเดิมจบก่อน")
            if not self._idle(now):
                raise ValueError("หยุดรถและจบงานที่กำลังทำก่อนเปลี่ยนเครื่อง")
            if not self.key or self.key.pressed():
                raise ValueError("ตรวจสอบและปล่อย KEY1 ก่อนส่งคำขอ")
            self.code = str(1000 + secrets.randbelow(9000))
            if not self.app.ctx.show("CHANGE " + self.code + "\nHOLD KEY1 3s", big=False):
                raise ValueError("ตรวจจอ OLED ก่อนเปลี่ยนเครื่อง")
            self.transfer = (token, client)
            self.request_until = now + 45
            self.hold_since = None
            self.last_sample = now
        elif self.transfer != (token, client):
            raise ValueError("คำขอสิ้นสุดแล้ว กรุณาขอเปลี่ยนเครื่องอีกครั้ง")
        elif action == "cancel":
            self._cancel_transfer()
            return {}
        elif action != "poll":
            raise ValueError("คำขอไม่ถูกต้อง")
        self.transfer_deadline = min(self.request_until, now + 3)
        held = 0 if self.hold_since is None else now - self.hold_since
        return dict(code=self.code, seconds=int(self.request_until - now + .99),
                    held=min(3, int(held)))

    def _confirm_transfer(self, now):
        if now >= self.transfer_deadline or not self._idle(now):
            self._cancel_transfer()
            return
        if now - self.last_sample > .5:
            self.hold_since = None
        self.last_sample = now
        if not self.key.pressed():
            self.hold_since = None
        elif self.hold_since is None:
            self.hold_since = now
        elif now - self.hold_since >= 3:
            self.app.handle("/halt", {})
            self.app.handle("/select", {"panel": "manual"})
            try:
                self.discovery.replace_owner(self.transfer[0])
            except OSError:
                self._cancel_transfer()
                return
            self.client, self.expires = self.transfer[1], now + 1.6
            self.transfer = None
            self.app.ctx.show("PAIRED")

    def post(self, path, data):
        with self.app.gate:
            if data.pop("_id", None) != self.discovery.info["deviceId"]:
                raise ValueError("หมายเลขรถเปลี่ยน กรุณาเชื่อมต่อใหม่")
            token = data.pop("_token", "")
            client = data.pop("_client", "")
            if not all(isinstance(v, str) and len(v) == 32 and all(c in "0123456789abcdef" for c in v)
                       for v in (token, client)):
                raise ValueError("ข้อมูลการจับคู่ไม่ครบ")
            now = self.app._clock()
            if not self.discovery.authorized(token):
                if self.discovery.paired:
                    if path == "/transfer":
                        return self._transfer(token, client, data.get("action"), now)
                    if path in ("/pair", "/ping"):
                        return {"otherOwner": True}
                    raise ValueError("รถจับคู่กับเครื่องอื่นแล้ว เปิดจอผู้ชมได้")
                if not self.key or not self.app.ctx.oled:
                    raise ValueError("ตรวจปุ่ม KEY1 และจอ OLED ก่อนจับคู่")
                if path == "/pair" and (self.pending is None or now >= self.request_until):
                    self.pending = token
                    self.request_until = now + 45
                    self.code = str(1000 + secrets.randbelow(9000))
                    self.presses = KeyPresses()
                    self.app.ctx.show("PAIR " + self.code + "\nKEY1", big=False)
                    self.app.ctx.beep()
                if self.pending == token and now < self.request_until:
                    return {"pairCode": self.code}
                raise ValueError("กดจับคู่แล้วตรวจเลขบนจอรถ")
            if self.client != client and now < self.expires and path != "/halt":
                if path in ("/ping", "/pair"):
                    return {"controlBusy": True}
                raise ValueError("มีหน้าควบคุมเปิดอยู่แล้ว")
            if path in ("/pair", "/transfer"):
                return {"paired": True}
            if self.transfer and path != "/ping":
                self._cancel_transfer()
            if path == "/identify":
                if self.app.racing() or self.app.active == "maintenance":
                    raise ValueError("ออกจากหน้าแข่งหรือดูแลรถก่อนเรียกรถ")
                reply = self.app.ctx.call_robot()
                reply["identified"] = self.app.ctx.show(self.discovery.info["ssid"], big=False)
                return reply
            if path == "/release":
                if client == self.client:
                    self.expires = 0
                    if not self.app.racing():
                        self.app.handle("/halt", {})
                return {}
            if path != "/halt":
                self.expires = now + 1.6
                self.client = client
            return self.app.handle(path, data)

    def step(self, frame, now, fps):
        with self.app.gate:
            if not self.discovery.paired:
                if "camera" in self.app.panels:
                    self.app.panels["camera"].restore(now)
                if self.pending:
                    if now >= self.request_until:
                        self.pending = None
                        self.app.ctx.show(self.discovery.info["ssid"], big=False)
                    elif self.presses.update(self.key.pressed(), now) == "press":
                        self.discovery.approve(self.pending)
                        self.pending = None
                        self.app.ctx.show("PAIRED")
                return frame, None
            if self.transfer:
                self._confirm_transfer(self.app._clock())
                return frame, None
            picture, motors = self.app.step(frame, now, fps)
            self.moving = motors is not None
            return picture, motors


PANELS = [ManualPanel, TrimPanel, CameraPanel, LinePanel, Tuning, Teacher, RacePanel, MaintenancePanel]


STYLE = """
<style>
header,main{max-width:1240px;padding:20px 4vw}
header{align-items:center}
h1{color:var(--text)}
main{padding-top:0;grid-template-columns:minmax(0,1.4fr) minmax(340px,1fr);gap:24px}
img,section{border-radius:18px;border:1px solid var(--line);box-sizing:border-box}
section{padding:20px}
html,body{overflow-x:clip}
body{font-size:16px}
h1,h2{overflow-wrap:break-word;min-width:0}
nav button{min-height:44px}
button:focus-visible,input:focus-visible,a:focus-visible{outline:3px solid var(--text);outline-offset:3px}
#pad button[data-key]{font-size:16px}
@media(hover:hover){button:enabled:hover{filter:brightness(1.12)}}
@media(prefers-reduced-motion:reduce){button:active{transform:none}}

nav{gap:8px;padding:8px 0;flex-wrap:wrap}
nav button,button{border-radius:10px;padding:12px 16px}
nav button{border-radius:10px}
input{appearance:none}
input[type=range]{height:8px;background:var(--track);border-radius:8px;margin:12px 0}
input[type=range]::-webkit-slider-thumb{appearance:none;background:var(--accent);width:20px;height:20px;border-radius:50%}
input[type=checkbox]{height:18px;width:18px;border:1px solid var(--outline);border-radius:5px}
input[type=checkbox]:checked{background:var(--accent);box-shadow:inset 0 0 0 3px var(--panel)}
.presets{display:flex;gap:8px}.presets button{flex:1;padding:8px}
#pairing{max-width:480px;margin:10vh auto;padding:28px;border:1px solid var(--line);background:var(--panel);border-radius:20px}
#pairing:not([hidden])~main,#pairing:not([hidden])~header nav{display:none}
#pairing p{white-space:pre-line;line-height:1.65}
#pairing:not([hidden])~header{display:none}
#pairActions{display:flex;align-items:center;gap:16px;flex-wrap:wrap}
#pairActions a{color:var(--accent);padding:12px}
#matchCode{font-size:36px;font-variant-numeric:tabular-nums;color:var(--accent)}
#matchCode:not([hidden]){display:block;margin:12px 0}
#pairing [hidden]{display:none}
#pairing{box-sizing:border-box;width:calc(100% - 32px)}
@media(max-width:760px){main{grid-template-columns:minmax(0,1fr)}}
</style>
"""

AUTH = """
const rnd=()=>Array.from(crypto.getRandomValues(new Uint8Array(16)),b=>b.toString(16).padStart(2,"0")).join("");
const storageKey="controller-"+studioId;
const session={_id:studioId,_client:rnd(),_token:localStorage.getItem(storageKey)||rnd()};
localStorage.setItem(storageKey,session._token);
const expected=new URLSearchParams(location.hash.slice(1)).get("id");
let allowed=false, waiting=false, changing=false, changeTimer;
function connected(){
  lastPing=performance.now();allowed=true;changing=false;waiting=false;
  $("pairing").hidden=true;$("identify").hidden=false;
  $("pairButton").disabled=false;ping();
}
function resetLink(){offline=false;ack=null;linkLoss.close();$("connection").hidden=true;}
function controlBusy(){
  resetLink();
  allowed=false;waiting=false;changing=false;clearTimeout(changeTimer);
  document.querySelectorAll("dialog[open]").forEach(d=>d.close());
  $("connection").hidden=true;
  $("pairing").hidden=false;$("identify").hidden=true;
  $("pairTitle").textContent="มีหน้าควบคุมเปิดอยู่แล้ว";
  feedback($("pairInfo"),"กลับไปใช้หน้าต่างเดิม หรือเปิดจอผู้ชม หากปิดหน้าต่างเดิมแล้วให้ลองอีกครั้ง");
  $("pairButton").hidden=false;$("pairButton").disabled=false;$("pairButton").textContent="ลองอีกครั้ง";
  $("transferButton").hidden=true;$("transferCancel").hidden=true;$("matchCode").hidden=true;
}
function otherOwner(message){
  resetLink();
  allowed=false;waiting=false;changing=false;clearTimeout(changeTimer);
  document.querySelectorAll("dialog[open]").forEach(d=>d.close());
  $("pairing").hidden=false;$("identify").hidden=true;
  $("pairTitle").textContent="เปลี่ยนเครื่องควบคุม";
  feedback($("pairInfo"), message||"รถจับคู่กับเครื่องอื่นแล้ว ดูกล้องได้ทันที หรือขอควบคุมเมื่อรถหยุดนิ่ง");
  $("pairButton").hidden=true;$("transferButton").hidden=false;
  $("transferCancel").hidden=true;$("matchCode").hidden=true;
}
async function transfer(action){
  try{
    const r=await post("/transfer",{action});
    if(!changing)return;
    if(r.paired){connected();return;}
    $("matchCode").hidden=false;$("matchCode").textContent=r.code;
    feedback($("pairInfo"), "เทียบเลขกับจอรถ ถ้าตรงกันให้กด KEY1 ค้าง 3 วินาที เครื่องเดิมจะหมดสิทธิ์ควบคุม"+(r.held?" (กดแล้ว "+r.held+"/3 วินาที)":"")+" เหลือ "+r.seconds+" วินาที");
    changeTimer=setTimeout(()=>transfer("poll"),450);
  }catch(e){if(changing)otherOwner(e.message);}
}
$("transferButton").onclick=()=>{
  changing=true;$("transferButton").hidden=true;$("transferCancel").hidden=false;
  feedback($("pairInfo"), "กำลังขอรหัสจากรถ…");transfer("request");
};
$("transferCancel").onclick=async()=>{
  changing=false;clearTimeout(changeTimer);
  try{
    const r=await post("/transfer",{action:"cancel"});
    if(r.paired){connected();return;}
    otherOwner("ยกเลิกแล้ว เครื่องเดิมยังควบคุมรถได้");
  }catch(e){otherOwner(e.message);}
};
async function verify(){
  if(expected && expected!==studioId){
    feedback($("pairInfo"), "หมายเลขรถไม่ตรง กรุณาปิดแล้วเชื่อมต่อใหม่", true);
    $("pairButton").disabled=true;return;
  }
  try{
    const result=await post("/pair");
    if(result.controlBusy){controlBusy();return;}
    if(result.otherOwner){otherOwner();return;}
    if(result.paired){connected();return;}
    feedback($("pairInfo"), "เทียบเลข "+result.pairCode+" บนจอรถ แล้วกด KEY1 หนึ่งครั้งภายใน 45 วินาที");
    if(!waiting)waiting=Date.now();
    if(Date.now()-waiting<43500){setTimeout(verify,700);return;}
    feedback($("pairInfo"), "หมดเวลาแล้ว กดจับคู่ใหม่อีกครั้ง", true);
  }catch(e){feedback($("pairInfo"), e.message, true);}
  waiting=false;$("pairButton").disabled=false;
}
$("pairButton").onclick=()=>{$("pairButton").disabled=true;verify();};
$("identify").onclick=()=>post("/identify").then(r=>say(r.message,r.level)).catch(e=>say(e.message,"bad"));
window.addEventListener("pagehide",()=>{
  if(changing)fetch("/transfer",{method:"POST",keepalive:true,headers:{"Content-Type":"application/json"},body:JSON.stringify({...session,action:"cancel"})});
  if(allowed)fetch("/release",{method:"POST",keepalive:true,headers:{"Content-Type":"application/json"},body:JSON.stringify(session)});
});
"""


def studio_page(title, panels, device_id, demo=False):
    import json
    from pathlib import Path
    from .hints import hints
    page = build_page(title, panels).decode()
    page = replace_required(page, ("<header>", STYLE + "<header>"))
    names = {p.name for p in panels}
    if names & {"pid", "line"}:
        page = replace_required(page, ("บันทึกลง my_params.json", "บันทึกชั่วคราว" if demo else "บันทึกลงรถ"))
    if "pid" in names:
        page = replace_required(page, ("max_speed: ", ""), ("min_speed: ", ""))
    if "line" in names:
        page = replace_required(page, ("roi_top: ", ""), ("black_v_max: ", ""), ("3 เส้นดำ", "มองเส้น"))
    if "trim" in names:
        page = replace_required(page, ("2 Trim", "ตั้งล้อ"))
    prefix = "const studioId=" + json.dumps(device_id) + ";\n"
    if demo:
        page = replace_required(page,
            ("<header>", """<header><button id="resetTrack" onclick="post('/reset-track')">วางรถใหม่</button>"""))
    else:
        page = replace_required(page,
            ('if (!r.state || !r.active) return;', 'if(r.controlBusy){controlBusy();return;}if(r.otherOwner){otherOwner("สิทธิ์ควบคุมย้ายไปเครื่องอื่นแล้ว คุณยังดูภาพจากรถได้");return;}'
                            'if (!r.state || !r.active) return;'))
        gate = """<div id="pairing"><h1 id="pairTitle">เชื่อมต่อรถประจำทีม</h1>
        <strong id="matchCode" hidden></strong><p id="pairInfo" role="status">กดจับคู่ แล้วตรวจเลขบน OLED ของรถ</p>
        <div id="pairActions"><button id="pairButton" class="go">จับคู่ด้วย KEY1</button>
        <button hidden id="transferButton" class="go">ขอเปลี่ยนเครื่องควบคุม</button>
        <button hidden id="transferCancel">ยกเลิกคำขอ</button>
        <a class="live" href="/live" target="_blank" rel="noopener">เปิดจอผู้ชม</a></div></div>"""
        page = replace_required(page, ("<header>", gate + "<header><button hidden id='identify'>เรียกรถ</button>"))
        page = replace_required(page, ("JSON.stringify(body || {})", "JSON.stringify({...body,...session})"))
        page = replace_required(page, (PAGE_HIDE, ""))
        page = replace_required(page, ('function ping() {', 'function ping() { if(!allowed)return;'))
        page = replace_required(page,
            ('setInterval(ping, 300);', AUTH + """
        setInterval(ping, 300);
        if (hadToken) verify();
        """))
        prefix += "const hadToken=!!localStorage.getItem('controller-'+studioId);\n"
    page = replace_required(page,
        ("function activate(r) {", """function activate(r) {
      if(r.active!=="camera" && $("cam_password")){ $("cam_password").value="";$("cam_extras").open=false; }
      if(r.active!=="mission" && $("drive_pass")){
        $("drive_pass").value="";$("drive_tools").open=false;$("drive_check").hidden=true;
      }"""))
    if "manual" in names:
        page = replace_required(page, ("↑ W", "W เดินหน้า"), ("← A", "A ซ้าย"), ("D →", "D ขวา"), ("↓ S", "S ถอย"))
    page = replace_required(page, ("จอแสดงผล ↗", "จอผู้ชม"))
    page = replace_required(page, ("แท็บ 2–4", "หน้าตั้งล้อ มองเส้น และตามเส้น"))
    page = replace_required(page,
        ("วันแข่ง: KEY1 เริ่มจับเวลา · กดอีกครั้งหยุดรถเพื่อวางใหม่ (เวลาเดินต่อ) · กดค้าง 2 วินาทีล้างเวลา", "สนามจำลอง · กด Start เพื่อเริ่ม ล้างตัวเลือกดูอย่างเดียวเพื่อให้รถจำลองเคลื่อนที่" if demo else
                        "กด KEY1 เพื่อเริ่มหรือพัก เวลายังเดินต่อเมื่อพัก กดค้าง 2 วินาทีเพื่อล้างเวลา"))
    if not demo:
        page = replace_required(page,
            ('<p id="mission_task"', '<small>Robot {}</small><p id="mission_task"'.format(VERSION.replace("-beta.", " Beta "))))
    tooltip = (Path(__file__).resolve().parents[2] / "desktop/src/tooltip.js").read_text(encoding="utf-8")
    return replace_required(page, ("<script>", "<script>" + prefix + hints(demo) + tooltip, 1)).encode()
