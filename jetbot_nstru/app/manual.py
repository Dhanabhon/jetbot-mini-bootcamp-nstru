"""Hold-to-drive panel. Only fresh, ordered commands from the current press may drive."""
import secrets

from .core import Panel

LEASE = .25
DIRECTIONS = {"w": (1, 1), "s": (-1, -1), "a": (-1, 1), "d": (1, -1)}


class ManualPanel(Panel):
    name = "manual"
    title = "ทดลองขับ"
    controls = """
<style>
:root{--pad:#203751;--held:var(--accent);--held-ink:var(--button-ink)}
#pad{display:grid;grid-template-columns:repeat(3,1fr);gap:8px}
#pad button{touch-action:none;user-select:none;font-size:18px;padding:16px 0}
#pad button[data-key]{color:var(--text);background:var(--pad)}
#pad button.held[data-key]{background:var(--held);color:var(--held-ink)}
</style>
<h2>กดค้างเพื่อขับ · ปล่อยเพื่อหยุด</h2>
<label>กำลังมอเตอร์ <b id="manual_v">35%</b><input id="manual_speed" type="range" min="10" max="100" value="35"></label>
<div id="pad">
<span></span><button data-key="w">↑ W</button><span></span>
<button data-key="a">← A</button><button id="brake" class="halt">หยุด</button><button data-key="d">D →</button>
<span></span><button data-key="s">↓ S</button><span></span>
</div>
<p class="hint">ใช้ปุ่มลูกศรหรือ W A S D ทีละปุ่ม · กด Space เพื่อหยุด</p>
<button class="blue" id="manual_beep">ส่งเสียงเรียกรถ</button>
"""
    script = """
let press = null;
const keys={KeyW:"w",KeyA:"a",KeyS:"s",KeyD:"d",ArrowUp:"w",ArrowLeft:"a",ArrowDown:"s",ArrowRight:"d"};
const speed=$("manual_speed");
speed.oninput=()=>{$("manual_v").textContent=speed.value+"%";};
panels.manual={show:()=>{},offline:stop};
function stop(){
  const p=press;
  press=null;
  if(!p)return;
  clearTimeout(p.timer);
  p.el.classList.remove("held");
  if(p.ticket)post("/manual/stop",{ticket:p.ticket}).catch(()=>{});
}
async function hold(key,source){
  if(offline || active!=="manual" || press || document.hidden)return;
  const p={el:document.querySelector('#pad [data-key="'+key+'"]'),source,seq:0};
  press=p;
  p.el.classList.add("held");
  try {
    const {ticket}=await post("/manual/arm");
    p.ticket=ticket;
    if(press!==p){await post("/manual/stop",{ticket});return;}
    async function pulse(){
      if(press!==p)return;
      if(active!=="manual" || document.hidden || !document.hasFocus()){stop();return;}
      try {
        await post("/manual/drive",{ticket,key,speed:Number(speed.value),seq:++p.seq});
        if(press===p)p.timer=setTimeout(pulse,65);
      } catch(e){if(press===p){stop();say(e.message,"bad");}}
    }
    pulse();
  }catch(e){if(press===p){stop();say(e.message,"bad");}}
}
for(const el of document.querySelectorAll("#pad [data-key]")){
  el.onpointerdown=e=>{
    if(e.button!==0)return;
    e.preventDefault();el.setPointerCapture(e.pointerId);
    hold(el.dataset.key,e.pointerId);
  };
  el.onpointerup=el.onlostpointercapture=el.onpointercancel=e=>{if(press?.source===e.pointerId)stop();};
}
window.addEventListener("keydown",e=>{
  if(active!=="manual")return;
  if(e.code==="Space"){if(press)e.preventDefault();stop();return;}
  if(!keys[e.code] || e.metaKey || e.ctrlKey || e.altKey)return;
  e.preventDefault();
  if(!e.repeat)hold(keys[e.code],e.code);
},true);
window.addEventListener("keyup",e=>{if(press?.source===e.code)stop();});
window.addEventListener("blur",stop);
window.addEventListener("pagehide",stop);
document.addEventListener("visibilitychange",stop);
document.querySelector("nav")?.addEventListener("click",stop,true);
$("brake").onclick=()=>{stop();post("/halt").then(activate);};
$("manual_beep").onclick=()=>post("/manual/beep").then(r=>say(r.message,r.level)).catch(e=>say(e.message,"bad"));
"""

    def __init__(self, ctx):
        super().__init__(ctx)
        self._clear()

    def _clear(self):
        self.ticket = self.motors = None
        self.deadline = self.seq = 0

    def handle(self, action, data):
        with self._lock:
            now = self.ctx.clock()
            if now >= self.deadline:
                self._clear()
            if action == "/beep":
                return self.ctx.call_robot()
            if action == "/arm":
                if self.ticket:
                    raise ValueError("มีปุ่มที่กดค้างอยู่")
                self.ticket = secrets.token_hex(16)
                self.deadline = now + LEASE
                return {"ticket": self.ticket}
            if not self.ticket or data.get("ticket") != self.ticket:
                raise ValueError("หมดเวลาควบคุม ปล่อยปุ่มแล้วกดใหม่")
            if action == "/stop":
                self._clear()
                return {}
            key, speed, seq = data.get("key"), data.get("speed"), data.get("seq")
            if (action != "/drive" or type(key) is not str or key not in DIRECTIONS or
                    type(speed) is not int or not 10 <= speed <= 100 or type(seq) is not int or seq <= self.seq):
                self._clear()
                raise ValueError("คำสั่งขับไม่ถูกต้อง")
            self.seq = seq
            self.motors = tuple(mult * speed / 100. for mult in DIRECTIONS[key])
            self.deadline = now + LEASE
            return {}

    def state(self):
        with self._lock:
            return {"moving": self.motors is not None and self.ctx.clock() < self.deadline}

    def halt(self, message):
        with self._lock:
            self._clear()

    def step(self, frame, now, fps):
        with self._lock:
            if self.ctx.clock() >= self.deadline:
                self._clear()
            return frame, self.motors
