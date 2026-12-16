"""Studio maintenance is available only on the paired robot, never in the simulator."""
import shutil
import subprocess
import threading
from pathlib import Path

from .core import Panel
from .race import KeyPresses

UNITS = ("jetbot-studio", "nvargus-daemon", "nstru_status", "jetbot-setup")
COMMANDS = {
    "studio": ("restart", "jetbot-studio.service"),
    "camera": ("restart", "nvargus-daemon.service", "jetbot-studio.service"),
    "reboot": ("reboot",),
}


def services():
    output = subprocess.check_output(
        ["/bin/systemctl", "show", "-p", "Id,LoadState,ActiveState"] +
        [name + ".service" for name in UNITS], timeout=3, universal_newlines=True)
    states = {}
    for group in output.strip().split("\n\n"):
        fields = dict(line.split("=", 1) for line in group.splitlines() if "=" in line)
        name = fields.get("Id", "").split(".")[0]
        if name in UNITS:
            states[name] = ("missing" if fields.get("LoadState") == "not-found"
                            else fields.get("ActiveState", "unknown"))
    return states


def execute(action):
    subprocess.run(["sudo", "-n", "/bin/systemctl", "--no-block", *COMMANDS[action]],
                   check=True, timeout=5)


class MaintenancePanel(Panel):
    name = "maintenance"
    title = "ดูแลรถ"

    def __init__(self, ctx):
        super().__init__(ctx)
        self.key = self.discovery = None
        self.pending = None
        self.busy = False
        self.until = self.refresh_at = self.last_frame = float("-inf")
        self.message = ""
        self.units = {}
        self.checked = False
        self.fps = 0

    def _refresh(self):
        try:
            self.units = services()
        except (OSError, subprocess.SubprocessError):
            self.units = {}
        self.checked = True

    def state(self):
        now = self.ctx.clock()
        health = getattr(self.ctx, "ai_health", None)
        if now >= self.refresh_at:
            self.refresh_at = now + 5
            threading.Thread(target=self._refresh, daemon=True).start()
        return dict(robot=self.discovery.info["ssid"], units=self.units, checked=self.checked,
                    camera=round(self.fps, 1) if now - self.last_frame < 2 else None,
                    driver=self.ctx.robot is not None, oled=self.ctx.oled is not None,
                    key=self.key is not None, battery=self.ctx.battery(),
                    free=round(shutil.disk_usage(Path.home()).free / 2**30, 1),
                    pending=self.pending, seconds=max(0, int(self.until - now + .99)) if self.pending else 0,
                    busy=self.busy, message=self.message, aiHealth=health.snapshot() if health else None)

    def handle(self, action, data):
        if action == "/cancel":
            self.halt("ยกเลิกแล้ว")
            return self.state()
        if action == "/beep":
            if self.busy or self.pending or self.ctx.clock() - self.last_frame >= 2:
                raise ValueError("รอให้รถหยุดและระบบพร้อมก่อนทดสอบเสียง")
            return self.ctx.call_robot()
        target = data.get("target")
        if action != "/request" or not isinstance(target, str) or target not in COMMANDS:
            raise ValueError("คำสั่งดูแลรถไม่ถูกต้อง")
        if self.busy or self.pending or self.ctx.clock() - self.last_frame >= 2:
            raise ValueError("รอให้รถหยุดและระบบพร้อมก่อน")
        if self.key is None or self.ctx.oled is None or self.key.pressed():
            raise ValueError("ตรวจจอ OLED และปล่อยปุ่ม KEY1 ก่อน")
        self.presses = KeyPresses()
        self.pending = target
        self.until = self.ctx.clock() + 20
        self.message = ""
        self.ctx.show(target.upper() + "\nKEY1?", big=False)
        return self.state()

    def halt(self, message):
        self.last_frame = float("-inf")
        if self.pending:
            self.pending = None
            self.message = message
            self.ctx.show(self.discovery.info["ssid"], big=False)

    def step(self, frame, now, fps):
        self.last_frame, self.fps = now, fps
        if self.pending:
            if now >= self.until:
                self.halt("หมดเวลายืนยัน ยังไม่ได้สั่งงาน")
            elif self.presses.update(self.key.pressed(), now) == "press":
                action, self.pending = self.pending, None
                self.busy = True
                self.message = "กำลังเริ่มระบบใหม่ รอให้รถเชื่อมต่ออีกครั้ง"
                self.ctx.show(action.upper(), big=False)
                threading.Thread(target=self._execute, args=(action,), daemon=True).start()
        return frame, None

    def _execute(self, action):
        try:
            execute(action)
        except (OSError, subprocess.SubprocessError):
            self.message = "สั่งงานไม่สำเร็จ ให้ผู้ดูแลตรวจสิทธิ์และบริการบนรถ"
            self.ctx.show("FAILED")
            self.busy = False

    controls = """
<style>
/* Hallmark · checked: 2026-12-14 · genre: modern-minimal · shape: app screen · built: the project */
/* Status stays beside the camera. Disruptive actions require the board button. */
:root{--maint-shade:rgb(3 10 20 / 78%);--maint-alert:var(--bad-text);--maint-ok:#67e698;--maint-wait:var(--warning)}
#maint_status{display:grid;grid-template-columns:1fr auto;gap:8px 12px;margin:0;font-size:15px}
#maint_status dt{color:var(--muted)}
#maint_status dd{margin:0;text-align:right;font-variant-numeric:tabular-nums}
#maint_status dd,#maint_health{display:flex;align-items:center;gap:8px;justify-content:flex-end}
#maint_health{justify-content:flex-start;font-size:18px;font-weight:650;margin:0}
#maint_sound_status,#maint_status dd,#maint_health{color:var(--maint-wait)}
#maint_sound_status[data-state=ok],#maint_status dd[data-state=ok],#maint_health[data-state=ok]{color:var(--maint-ok)}
#maint_sound_status[data-state=bad],#maint_status dd[data-state=bad],#maint_health[data-state=bad]{color:var(--maint-alert)}
#maint_sound_status:before,#maint_status dd:before,#maint_health:before{content:attr(data-icon);display:grid;place-items:center;border:2px solid currentColor;border-radius:50%;width:1.12em;height:1.12em;font-size:.86em;font-weight:800;flex:none;line-height:1}
#maint_health:before{font-size:1.2em}
#maint_status dt{align-self:center}
#maint_status dt:focus-visible{outline:2px solid var(--text);outline-offset:2px}
#maint_status dt:nth-of-type(6),#maint_status dd:nth-of-type(6){padding-top:12px;border-top:1px solid var(--line)}
#maint_dialog{color:var(--text);background:var(--panel);border:1px solid var(--line);border-radius:18px;padding:20px;width:min(380px,78vw)}
#maint_dialog::backdrop{background:var(--maint-shade)}
#maint_dialog h2,#maint_name{font-size:19px}
#maint_dialog p{line-height:1.6}
section[data-panel=maintenance] .row2{grid-template-columns:repeat(auto-fit,minmax(min(100%,185px),1fr))}
#maint_reboot:enabled{background:transparent;border:1px solid var(--maint-alert);color:var(--maint-alert)}
#maint_action{color:var(--accent);margin:0}
#maint_sound{display:flex;align-items:center;justify-content:space-between;gap:8px;flex-wrap:wrap;border-top:1px solid var(--line);padding-top:12px}
#maint_sound_status{display:flex;align-items:center;gap:8px;margin:0;font-size:15px}
#maint_answer:not([hidden]){display:flex;gap:8px}
#maint_sound [hidden]{display:none}
#maint_sound button{padding:8px 12px}
#maint_ai{border-top:1px solid var(--line);padding-block:12px;font-size:15px}
#maint_ai summary{cursor:pointer;color:var(--accent)}
#maint_ai summary:focus-visible{outline:2px solid var(--accent)}
#maint_ai_values{display:flex;gap:8px 18px;flex-wrap:wrap;font-variant-numeric:tabular-nums}
#maint_ai_issue{color:var(--maint-alert)}
#maint_ai_log{white-space:pre-wrap;overflow-wrap:anywhere;font:inherit;font-size:14px}
</style>
<h2 id="maint_name">ตรวจระบบรถ</h2>
<p role="status" id="maint_health" data-icon="…">กำลังตรวจระบบ</p>
<dl id="maint_status"></dl>
<div id="maint_ai" hidden>
<strong>ระบบ AI บน Jetson</strong>
<p id="maint_ai_values"><span id="maint_input"></span><span id="maint_ram"></span><span id="maint_temp"></span></p>
<p id="maint_ai_issue" role="status" hidden></p>
<details><summary>เหตุการณ์ AI ล่าสุด</summary><div id="maint_ai_log"></div></details>
</div>
<div id="maint_sound">
<p id="maint_sound_status" data-icon="?" role="status">Buzzer ยังไม่ทดสอบ</p>
<button id="maint_beep">ทดสอบเสียง</button>
<div id="maint_answer" hidden><button id="maint_heard">ได้ยิน</button>
<button id="maint_silent">ไม่ได้ยิน</button></div></div>
<div class="row2">
<button disabled data-maint="studio">รีสตาร์ต Studio</button>
<button disabled data-maint="camera">รีสตาร์ตกล้องและ Studio</button>
</div>
<button id="maint_reboot" data-maint="reboot" disabled>รีบูตรถ</button>
<p role="status" id="maint_action"></p>
<dialog id="maint_dialog" aria-labelledby="maint_title" aria-describedby="maint_detail">
<h2 id="maint_title"></h2><p id="maint_detail"></p>
<div class="row2"><button id="maint_cancel" autofocus>ยกเลิก</button>
<button id="maint_ok" class="go">ขอยืนยันที่รถ</button></div>
</dialog>
"""
    script = """
const dlg=$("maint_dialog"), ok=$("maint_ok"), cancel=$("maint_cancel"), detail=$("maint_detail");
const buttons=[...document.querySelectorAll("[data-maint]")];
const names=["กล้อง","แบตเตอรี่","ไดรเวอร์มอเตอร์","จอ OLED และ KEY1","พื้นที่ว่าง",
             "JetBot Studio","บริการกล้อง","ระบบจอเดิม","ตั้งค่าครั้งแรก"];
const help=["ตรวจว่าภาพจากกล้องยังเข้ามาและแสดงจำนวนภาพต่อวินาที","ถ้าต่ำกว่า 11.1 V ให้เรียกวิทยากรตรวจแบตเตอรี่",
 "ตรวจว่าเปิดไดรเวอร์ได้ ยังไม่ได้ทดสอบการหมุนของล้อ","ตรวจว่าพบอุปกรณ์จอและปุ่มบนบอร์ด",
 "ควรเหลืออย่างน้อย 2 GiB สำหรับเก็บภาพและโมเดล","บริการที่รับคำสั่งจากเครื่องควบคุม",
 "ระบบที่ส่งภาพจากกล้องให้ Studio","ปิดไว้เพื่อให้ Studio ใช้จอ OLED ได้","ปิดไว้เมื่อตั้งชื่อรถเสร็จแล้ว"];
const cells=names.map((name,i)=>{
  const label=document.createElement("dt"), cell=document.createElement("dd");
  label.dataset.tip=help[i];label.tabIndex=0;label.textContent=name; $("maint_status").append(label,cell); return cell;
});
const labels={active:"ทำงาน",inactive:"ปิด",failed:"ขัดข้อง",missing:"ไม่ได้ติดตั้ง",
              activating:"กำลังเริ่ม",deactivating:"กำลังหยุด"};
let robot="",target="",waiting=false,sending=false;
function mark(el,value,state){
  el.dataset.state=state;
  el.dataset.icon={ok:"✓",bad:"!",wait:"…",unknown:"?"}[state];
  if(el.textContent!==value)el.textContent=value;
  el.setAttribute("aria-label",({ok:"ปกติ",bad:"ควรตรวจสอบ",wait:"กำลังตรวจ",unknown:"ยังไม่ทราบ"})[state]+" "+value);
}
const sound=$("maint_sound_status"), soundTest=$("maint_beep"), answer=$("maint_answer");
let testing=false;
soundTest.onclick=async()=>{
  if(testing)return;
  testing=true;soundTest.disabled=true;
  mark(sound,"กำลังทดสอบ Buzzer","wait");
  try{
    const result=await post("/maintenance/beep");
    if(result.level!=="ok")throw new Error(result.message);
    mark(sound,"ได้ยินเสียงจากรถไหม","wait");
    soundTest.hidden=true;answer.hidden=false;$("maint_heard").focus();
  }catch(e){mark(sound,e.message,"bad");}
  finally{testing=false;}
};
function recordSound(heard){
  mark(sound,heard?"Buzzer ได้ยินเสียง":"ไม่ได้ยินเสียง ให้แจ้งวิทยากรตรวจ Buzzer",heard?"ok":"bad");
  answer.hidden=true;soundTest.hidden=false;soundTest.textContent="ทดสอบอีกครั้ง";soundTest.focus();
}
$("maint_heard").onclick=()=>recordSound(true);
$("maint_silent").onclick=()=>recordSound(false);
let firstFrame=0;
const aiEvents={service_start:"เปิดบริการ",prepare:"เริ่มเตรียม AI",preview_ready:"ทดสอบภาพสดผ่าน",
  preview_failed:"ทดสอบ AI ไม่ผ่าน",training:"เริ่มฝึก",training_complete:"ฝึกสำเร็จ",
  training_error:"ฝึกไม่สำเร็จ",training_cancelled:"หยุดฝึก",blocked:"ระงับการเปิด AI",
  training_blocked:"ระงับการฝึก",race_ai:"เริ่มภารกิจ AI",resource_limit:"ทรัพยากรไม่พร้อม",
  released:"คืน RAM แล้ว",release_failed:"คืน RAM ไม่สำเร็จ",
  resources_ok:"ทรัพยากรกลับสู่เกณฑ์",race_error:"อ่านภาพ AI ไม่สำเร็จ"};
function showAiHealth(h){
  $("maint_ai").hidden=!h;
  if(!h)return;
  const v=h.values||{}, volts=mv=>mv==null?"อ่านไม่ได้":(mv/1000).toFixed(3)+" V";
  $("maint_input").textContent="ไฟเข้า Jetson "+volts(v.inputMv);
  $("maint_ram").textContent="RAM ว่าง "+(v.freeMiB==null?"อ่านไม่ได้":v.freeMiB+" MiB")+" · เกณฑ์ "+h.minimum+" MiB";
  $("maint_temp").textContent="CPU/GPU สูงสุด "+(v.tempC==null?"อ่านไม่ได้":v.tempC+" °C");
  const issue=[h.issue,h.logOK?"":"บันทึกเหตุการณ์ไม่ได้ ตรวจพื้นที่บนรถ"].filter(Boolean).join(" ");
  $("maint_ai_issue").hidden=!issue;
  $("maint_ai_issue").textContent=issue;
  const log=h.events.slice().reverse().map(e=>e.time+"  "+(aiEvents[e.event]||e.event)+
    (e.slot?" ช่อง "+e.slot:"")+"  "+volts(e.sensors?.inputMv)).join("\\n");
  if($("maint_ai_log").textContent!==log)$("maint_ai_log").textContent=log;
}
panels.maintenance={show(s){
  showAiHealth(s.aiHealth);
  robot=s.robot;
  $("maint_name").textContent="ตรวจระบบ "+robot;
  if(!firstFrame)firstFrame=Date.now();
  const camera=s.camera>0;
  mark(cells[0],camera?s.camera+" FPS":"รอภาพ",camera?"ok":Date.now()-firstFrame<2000?"wait":"bad");
  mark(cells[1],s.battery==null?"อ่านไม่ได้":s.battery.toFixed(2)+" V",s.battery==null?"unknown":s.battery<11.1?"bad":"ok");
  mark(cells[2],s.driver?"พร้อม":"ไม่พบ",s.driver?"ok":"bad");
  mark(cells[3],s.oled&&s.key?"พบทั้งคู่":!s.oled&&!s.key?"ไม่พบทั้งคู่":s.oled?"ไม่พบปุ่ม":"ไม่พบจอ",s.oled&&s.key?"ok":"bad");
  mark(cells[4],s.free+" GiB",s.free<2?"bad":"ok");
  ["jetbot-studio","nvargus-daemon","nstru_status","jetbot-setup"].forEach((unit,i)=>{
    const state=s.units[unit];
    const normal=i<2?state==="active":["inactive","missing"].includes(state);
    const status=normal?"ok":!state||state==="unknown"?(s.checked?"unknown":"wait"):
      ["activating","deactivating"].includes(state)?"wait":"bad";
    mark(cells[5+i],normal&&state==="inactive"?"ปิดตามปกติ":labels[state]||(s.checked?"ไม่ทราบ":"กำลังตรวจ"),status);
  });
  const problem=cells.findIndex(c=>c.dataset.state==="bad");
  const unknown=cells.findIndex(c=>c.dataset.state==="unknown");
  const health=$("maint_health");
  if(s.busy)mark(health,"กำลังเริ่มระบบใหม่","wait");
  else if(s.aiHealth?.issue)mark(health,"ตรวจระบบ AI บน Jetson","bad");
  else if(s.aiHealth&&(!s.aiHealth.logOK||s.aiHealth.values?.inputMv==null||s.aiHealth.values?.tempC==null))
    mark(health,"ข้อมูลระบบ AI ไม่ครบ","unknown");
  else if(problem>=0)mark(health,"ควรตรวจสอบ"+names[problem],"bad");
  else if(sound.dataset.state==="bad")mark(health,"ควรตรวจสอบ Buzzer","bad");
  else if(unknown>=0)mark(health,"ยังตรวจ"+names[unknown]+"ไม่ได้","unknown");
  else if(cells.some(c=>c.dataset.state==="wait"))mark(health,"กำลังตรวจระบบ","wait");
  else mark(health,"ระบบที่ตรวจอัตโนมัติปกติ","ok");
  soundTest.disabled=!!(testing||s.busy||s.pending||!camera);
  for(const b of buttons)b.disabled=!!(s.busy||s.pending||!s.key||!s.oled||s.camera==null);
  $("maint_action").textContent=s.pending?"กดปล่อย KEY1 บนรถเพื่อยืนยันภายใน "+s.seconds+" วินาที":s.message;
  if(s.pending){
    waiting=true;ok.hidden=true;
    feedback(detail, $("maint_action").textContent);
  }else if(waiting&&!sending){dlg.close();waiting=false;}
}};
panels.maintenance.offline=()=>{
  mark($("maint_health"),"ขาดการเชื่อมต่อกับรถ","bad");
  for(const cell of cells)mark(cell,"ไม่มีข้อมูล","unknown");
  for(const b of buttons)b.disabled=true;
  soundTest.disabled=true;
};
for(const b of buttons)b.onclick=()=>{
  target=b.dataset.maint;
  $("maint_title").textContent=b.textContent+" "+robot+"?";
  feedback(detail, "การเชื่อมต่อจะขาดชั่วคราว ค่าที่ยังไม่ได้บันทึกจะหาย กรุณาตรวจหมายเลขรถก่อนยืนยัน");
  ok.hidden=false;dlg.showModal();cancel.focus();
};
ok.onclick=async()=>{
  if(sending)return;
  sending=true;ok.disabled=true;cancel.disabled=true;
  try{const s=await post("/maintenance/request",{target});panels.maintenance.show(s);cancel.focus();}
  catch(e){waiting=true;feedback(detail, e.message, true);}
  finally{sending=false;ok.disabled=false;cancel.disabled=false;cancel.focus();}
};
async function dismiss(){
  if(sending)return;
  if(!waiting){dlg.close();return;}
  try{await post("/maintenance/cancel");waiting=false;dlg.close();}
  catch(e){feedback(detail, "ยืนยันการยกเลิกไม่ได้ อย่ากด KEY1 รอให้คำขอหมดเวลา", true);}
}
new MutationObserver(()=>{
  if(dlg.open && dlg.closest("section").hidden)dlg.close();
}).observe(dlg.closest("section"),{attributes:true,attributeFilter:["hidden"]});
cancel.onclick=dismiss;
dlg.oncancel=e=>{e.preventDefault();dismiss();};
"""
