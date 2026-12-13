"""Panels reserved for Studio. Notebook and competition entrypoints stay independent."""
import secrets
import threading
import time

from .core import App, build_page
from .manual import ManualPanel
from .maintenance import MaintenancePanel
from .pid import PidPanel
from .teacher import Teacher
from .race import KeyPresses, LinePanel, RacePanel as BaseRacePanel, TrimPanel


class Tuning(PidPanel):
    title = "ตามเส้น"
    controls = """
<div class="presets"><button id="slow">มือใหม่</button><button id="medium">สมดุล</button>
<button id="fast">เร็ว</button></div>
""" + PidPanel.controls.replace("จูน PID (Module 4)", "วิ่งตามเส้น").replace(
        "Kp: เลี้ยวแรงตาม error", "ความไวในการเลี้ยว · Kp").replace("Kd: ลดการส่าย", "ลดอาการส่าย · Kd") + """
<h3>โรงรถ · บันทึกชุดการขับไว้ในเครื่องนี้</h3>
<div class="row2"><button id="keep">จำค่าชุดนี้</button><button id="undo">ย้อนค่า</button></div>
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
function garage(){
  const sets=JSON.parse(localStorage.getItem(garageKey)||"[]");
  $("garage").replaceChildren();
  sets.forEach((v,i)=>{
    const b=document.createElement("button");
    b.textContent="ชุด "+(i+1)+" · "+Math.round(v.max_speed*100)+"%";
    b.onclick=()=>load(v);
    $("garage").append(b);
  });
  return sets;
}
$("keep").onclick=()=>{
  localStorage.setItem(garageKey,JSON.stringify([...garage(),settings()].slice(-3)));
  garage();say("เก็บไว้ในโรงรถแล้ว · จำ 3 ชุดล่าสุด","ok");
};
garage();
"""


class RacePanel(BaseRacePanel):
    """On a real Studio robot the page can arm a run, but only KEY1 can start it."""
    armed = False
    controls = BaseRacePanel.controls.replace(
        'id="mission_start">Start', 'id="mission_start">เตรียมแข่ง')
    script = BaseRacePanel.script + """
const showRace = panels.mission.show;
panels.mission.show = s => {
  showRace(s);
  $("mission_start").textContent = s.armed ? "รอกด KEY1 บนรถ" : "เตรียมแข่ง";
  $("mission_start").disabled = !s.can_arm;
  $("mission_stop").disabled = !(s.armed || s.running || s.paused);
  $("mission_stop").textContent = s.armed ? "ยกเลิก (Space)" : "Stop (Space)";
};
"""

    def handle(self, action, data):
        if action == "/start":
            with self._lock:
                if not self._can_arm() or self.key.pressed():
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
        self.armed = False
        super().halt(message)

    def _toggle(self, now):
        if not (self.armed or self.running or self.paused):
            return
        self.armed = False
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
        state.update(armed=self.armed, can_arm=self._can_arm())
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
        if isinstance(self.teacher, Teacher):
            self.teacher.race = self.panels["mission"]

    def racing(self):
        race = self.panels["mission"]
        return race.key_run and (race.running or race.paused)

    def handle(self, path, data):
        with self.gate:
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
            return super().handle(path, data)

    def step(self, frame, now, fps):
        with self.gate:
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
            if path == "/pair":
                return {"paired": True}
            if self.client != client and now < self.expires and path != "/halt":
                raise ValueError("มีหน้าควบคุมเปิดอยู่แล้ว")
            if path == "/identify":
                if self.app.racing() or self.app.active == "maintenance":
                    raise ValueError("ออกจากหน้าแข่งหรือดูแลรถก่อนเรียกรถ")
                self.app.ctx.beep()
                self.app.ctx.show(self.discovery.info["ssid"], big=False)
                return {"identified": True}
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
                if self.pending:
                    if now >= self.request_until:
                        self.pending = None
                        self.app.ctx.show(self.discovery.info["ssid"], big=False)
                    elif self.presses.update(self.key.pressed(), now) == "press":
                        self.discovery.approve(self.pending)
                        self.pending = None
                        self.app.ctx.show("PAIRED")
                return frame, None
            return self.app.step(frame, now, fps)


PANELS = [ManualPanel, TrimPanel, LinePanel, Tuning, Teacher, RacePanel, MaintenancePanel]


STYLE = """
<style>
:root{--bg:#0a1627;--panel:#15273f;--text:#f3f7ff;--muted:#b7c9dd;--line:#304660;--accent:#60eac5;--ok:#60eac5;--bad:#c13246;--control:#c1d3ec;--track:#38516d;--outline:#829ab5}
header,main{max-width:1240px;padding:20px 4vw}
header{align-items:center}
h1{color:var(--accent)}
main{padding-top:0;grid-template-columns:minmax(0,1.4fr) minmax(340px,1fr);gap:24px}
img,section{border-radius:18px;border:1px solid var(--line);box-sizing:border-box}
section{padding:20px}
html,body{overflow-x:clip}
body{font-size:16px}
h1,h2{overflow-wrap:break-word;min-width:0}
nav button{min-height:44px}
button:focus-visible,input:focus-visible,a:focus-visible{outline:3px solid var(--text);outline-offset:3px}
button:disabled{background:var(--line);color:var(--muted);cursor:not-allowed}
#pad button[data-key]{font-size:16px}
@media(hover:hover){button:enabled:hover{filter:brightness(1.12)}}
@media(prefers-reduced-motion:reduce){button:active{transform:none}}

nav{gap:8px;padding:8px 0;flex-wrap:wrap}
nav button,button{border-radius:10px;padding:12px 16px}
nav button{border-radius:10px}
button{background:var(--control)}
input{appearance:none}
input[type=range]{height:8px;background:var(--track);border-radius:8px;margin:12px 0}
input[type=range]::-webkit-slider-thumb{appearance:none;background:var(--accent);width:20px;height:20px;border-radius:50%}
input[type=checkbox]{height:18px;width:18px;border:1px solid var(--outline);border-radius:5px}
input[type=checkbox]:checked{background:var(--accent);box-shadow:inset 0 0 0 3px var(--panel)}
.presets{display:flex;gap:8px}.presets button{flex:1;padding:8px}
#pairing{max-width:480px;margin:10vh auto;padding:28px;border:1px solid var(--line);background:var(--panel);border-radius:20px}
#pairing:not([hidden])~main,#pairing:not([hidden])~header nav{display:none}
#pairing p{white-space:pre-line}
@media(max-width:760px){main{grid-template-columns:1fr}}
</style>
"""

AUTH = """
const rnd=()=>Array.from(crypto.getRandomValues(new Uint8Array(16)),b=>b.toString(16).padStart(2,"0")).join("");
const storageKey="controller-"+studioId;
const session={_id:studioId,_client:rnd(),_token:localStorage.getItem(storageKey)||rnd()};
localStorage.setItem(storageKey,session._token);
const expected=new URLSearchParams(location.hash.slice(1)).get("id");
let allowed=false, waiting=false;
async function verify(){
  if(expected && expected!==studioId){
    $("pairInfo").textContent="หมายเลขรถไม่ตรง กรุณาปิดแล้วเชื่อมต่อใหม่";
    $("pairButton").disabled=true;return;
  }
  try{
    const result=await post("/pair");
    if(result.paired){
      allowed=true;$("pairing").hidden=true;$("identify").hidden=false;ping();return;
    }
    $("pairInfo").textContent="เทียบเลข "+result.pairCode+" บนจอรถ แล้วกด KEY1 หนึ่งครั้งภายใน 45 วินาที";
    if(!waiting)waiting=Date.now();
    if(Date.now()-waiting<43500){setTimeout(verify,700);return;}
    $("pairInfo").textContent="หมดเวลาแล้ว กดจับคู่ใหม่อีกครั้ง";
  }catch(e){$("pairInfo").textContent=e.message;}
  waiting=false;$("pairButton").disabled=false;
}
$("pairButton").onclick=()=>{$("pairButton").disabled=true;verify();};
$("identify").onclick=()=>post("/identify").catch(e=>say(e.message,"bad"));
window.addEventListener("pagehide",()=>{
  if(allowed)fetch("/release",{method:"POST",keepalive:true,headers:{"Content-Type":"application/json"},body:JSON.stringify(session)});
});
"""


def studio_page(title, panels, device_id, demo=False):
    import json
    page = build_page(title, panels).decode()
    page = page.replace("<header>", STYLE + "<header>")
    page = page.replace("บันทึกลง my_params.json", "บันทึกชั่วคราว" if demo else "บันทึกลงรถ")
    page = page.replace("max_speed: ", "").replace("min_speed: ", "")
    page = page.replace("roi_top: ", "").replace("black_v_max: ", "")
    page = page.replace("2 Trim", "ตั้งล้อ").replace("3 เส้นดำ", "มองเส้น").replace("5 ป้าย", "อ่านป้าย")
    prefix = "const studioId=" + json.dumps(device_id) + ";\n"
    if demo:
        page = page.replace("<header>", """<header><button onclick="post('/reset-track')">วางรถใหม่</button>""")
    if not demo:
        page = page.replace('if (offline) { offline = false;', 'if (offline) { document.querySelector("main img").src="/stream"; offline = false;')
        gate = """<div id="pairing"><h1>เชื่อมต่อรถประจำทีม</h1>
        <p id="pairInfo">กดจับคู่ แล้วตรวจเลขบน OLED ของรถ</p>
        <button id="pairButton" class="go">จับคู่ด้วย KEY1</button></div>"""
        page = page.replace("<header>", gate + "<header><button hidden id='identify'>เรียกรถ</button>")
        page = page.replace("JSON.stringify(body || {})", "JSON.stringify({...body,...session})")
        start = page.index('window.addEventListener("pagehide"')
        page = page[:start] + page[page.index("function ping()", start):]
        page = page.replace('function ping() {', 'function ping() { if(!allowed)return;')
        page = page.replace('setInterval(ping, 300);', AUTH + """
        setInterval(ping, 300);
        if (hadToken) verify();
        """)
        prefix += "const hadToken=!!localStorage.getItem('controller-'+studioId);\n"
    page = page.replace("DEMO · ", "ทดลอง ").replace(" · บันทึกชั่วคราว", " (บันทึกชั่วคราว)")
    page = page.replace("↑ W", "W เดินหน้า").replace("← A", "A ซ้าย").replace("D →", "D ขวา").replace("↓ S", "S ถอย")
    page = page.replace("จอแสดงผล ↗", "จอผู้ชม")
    return page.replace("<script>", "<script>" + prefix, 1).encode()
