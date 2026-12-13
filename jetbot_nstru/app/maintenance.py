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
        self.fps = 0

    def _refresh(self):
        try:
            self.units = services()
        except (OSError, subprocess.SubprocessError):
            self.units = {}

    def state(self):
        now = self.ctx.clock()
        if now >= self.refresh_at:
            self.refresh_at = now + 5
            threading.Thread(target=self._refresh, daemon=True).start()
        return dict(robot=self.discovery.info["ssid"], units=self.units,
                    camera=round(self.fps, 1) if now - self.last_frame < 2 else None,
                    driver=self.ctx.robot is not None, oled=self.ctx.oled is not None,
                    key=self.key is not None, battery=self.ctx.battery(),
                    free=round(shutil.disk_usage(Path.home()).free / 2**30, 1),
                    pending=self.pending, seconds=max(0, int(self.until - now + .99)) if self.pending else 0,
                    busy=self.busy, message=self.message)

    def handle(self, action, data):
        if action == "/cancel":
            self.halt("ยกเลิกแล้ว")
            return self.state()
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
:root{--maint-shade:rgb(3 10 20 / 78%);--maint-alert:#ffabb1}
#maint_status{display:grid;grid-template-columns:1fr auto;gap:8px 12px;margin:0;font-size:15px}
#maint_status dt{color:var(--muted)}
#maint_status dd{margin:0;text-align:right;font-variant-numeric:tabular-nums}
#maint_status dd[data-warn=true]{color:var(--maint-alert)}
#maint_status dt:nth-of-type(6),#maint_status dd:nth-of-type(6){padding-top:12px;border-top:1px solid var(--line)}
#maint_dialog{color:var(--text);background:var(--panel);border:1px solid var(--line);border-radius:18px;padding:20px;width:min(380px,78vw)}
#maint_dialog::backdrop{background:var(--maint-shade)}
#maint_dialog h2,#maint_name{font-size:19px}
#maint_dialog p{line-height:1.6}
section[data-panel=maintenance] .row2{grid-template-columns:repeat(auto-fit,minmax(min(100%,185px),1fr))}
#maint_reboot:enabled{background:transparent;border:1px solid var(--maint-alert);color:var(--maint-alert)}
#maint_action{color:var(--accent);margin:0}
</style>
<h2 id="maint_name">ตรวจระบบรถ</h2>
<dl id="maint_status"></dl>
<p class="hint">ระบบจอเดิมและตัวตั้งค่าครั้งแรกควรปิดอยู่เมื่อใช้ Studio</p>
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
const cells=names.map(name=>{
  const label=document.createElement("dt"), cell=document.createElement("dd");
  label.textContent=name; $("maint_status").append(label,cell); return cell;
});
const labels={active:"ทำงาน",inactive:"ปิด",failed:"ขัดข้อง",missing:"ไม่ได้ติดตั้ง",
              activating:"กำลังเริ่ม",deactivating:"กำลังหยุด"};
let robot="",target="",waiting=false,sending=false;
function row(i,value,warn=false){cells[i].textContent=value;cells[i].dataset.warn=String(warn);}
panels.maintenance={show(s){
  robot=s.robot;
  $("maint_name").textContent="ตรวจระบบ "+robot;
  row(0,s.camera==null?"รอภาพ":s.camera+" FPS",s.camera==null);
  row(1,s.battery==null?"อ่านไม่ได้":s.battery.toFixed(2)+" V",s.battery==null);
  row(2,s.driver?"เปิดแล้ว":"ไม่พบ",!s.driver);
  row(3,(s.oled?"พบจอ":"ไม่พบจอ")+" / "+(s.key?"พบปุ่ม":"ไม่พบปุ่ม"),!s.oled||!s.key);
  row(4,s.free+" GiB");
  ["jetbot-studio","nvargus-daemon","nstru_status","jetbot-setup"].forEach((unit,i)=>{
    const state=s.units[unit];
    row(5+i,labels[state]||"ยังไม่มีข้อมูล",state==="failed"||(i<2&&state&&state!=="active"));
  });
  for(const b of buttons)b.disabled=!!(s.busy||s.pending||!s.key||!s.oled||s.camera==null);
  $("maint_action").textContent=s.pending?"กดปล่อย KEY1 บนรถเพื่อยืนยันภายใน "+s.seconds+" วินาที":s.message;
  if(s.pending){
    waiting=true;ok.hidden=true;
    detail.textContent=$("maint_action").textContent;
  }else if(waiting&&!sending){dlg.close();waiting=false;}
}};
for(const b of buttons)b.onclick=()=>{
  target=b.dataset.maint;
  $("maint_title").textContent=b.textContent+" "+robot+"?";
  detail.textContent="การเชื่อมต่อจะขาดชั่วคราว ค่าที่ยังไม่ได้บันทึกจะหาย กรุณาตรวจหมายเลขรถก่อนยืนยัน";
  ok.hidden=false;dlg.showModal();cancel.focus();
};
ok.onclick=async()=>{
  if(sending)return;
  sending=true;ok.disabled=true;cancel.disabled=true;
  try{const s=await post("/maintenance/request",{target});panels.maintenance.show(s);cancel.focus();}
  catch(e){waiting=true;detail.textContent=e.message;}
  finally{sending=false;ok.disabled=false;cancel.disabled=false;cancel.focus();}
};
async function dismiss(){
  if(sending)return;
  if(!waiting){dlg.close();return;}
  try{await post("/maintenance/cancel");waiting=false;dlg.close();}
  catch(e){detail.textContent="ยืนยันการยกเลิกไม่ได้ อย่ากด KEY1 รอให้คำขอหมดเวลา";}
}
new MutationObserver(()=>{
  if(dlg.open && dlg.closest("section").hidden)dlg.close();
}).observe(dlg.closest("section"),{attributes:true,attributeFilter:["hidden"]});
cancel.onclick=dismiss;
dlg.oncancel=e=>{e.preventDefault();dismiss();};
"""
