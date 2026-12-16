"""Unprivileged first-boot UI. No camera or driving endpoints."""
import json
import os
import sys
import time
from pathlib import Path
from threading import Lock

from jetbot_nstru.app.race import KeyPresses
from jetbot_nstru.hardware import Key1, Oled, beep, open_robot, read_battery_voltage
from jetbot_nstru.viz import MjpegServer

PAGE = """<!doctype html><meta charset="utf-8"><title>ตั้งรถใหม่</title>
<style>
body{margin:auto;padding:8vh 5vw;background:#0b1829;color:#edf5fe;font:18px system-ui;max-width:600px}
button,input{font:inherit;border:0;border-radius:12px;padding:12px;color:#fff;background:#223a54;appearance:none}
button{cursor:pointer}button.active,#send{color:#092334;background:#60eac5}button:disabled{opacity:.55}
#nums{display:flex;gap:8px;margin:18px 0}input{display:block;width:90%;margin:12px 0 24px}
small{color:#60eac5}p{color:#bdcde3;line-height:1.7}</style>
<small>JETBOT STUDIO / SETUP</small><h1 id="title"></h1>
<div id="fields"><div id="nums"></div>ชื่อเล่นรถ<input id="alias" maxlength="24" placeholder="เช่น สายฟ้า"></div>
<p id="info"></p><button id="send">ถัดไป</button>
<script>
const id="DEVICE",confirming=CONFIRM, $=s=>document.getElementById(s);
let number=NUMBER;
$("title").textContent=confirming?"ยืนยัน JETBOT-"+String(number).padStart(2,"0"):"เลือกหมายเลขรถ";
$("fields").hidden=confirming;
$("info").textContent=confirming?"ตรวจเลขบน OLED แล้วกดยืนยันภายใน 90 วินาที":"เลือกเลขตามสติกเกอร์ที่ยังไม่มีทีมอื่นใช้";
$("send").textContent=confirming?"ยืนยันรถคันนี้":"ตั้งชื่อและเปลี่ยน Wi-Fi";
const expected=new URLSearchParams(location.hash.slice(1)).get("id");
if(expected&&expected!==id){$("send").disabled=true;$("info").textContent="รหัสเครื่องไม่ตรง ปิดหน้านี้แล้วตรวจรถอีกครั้ง";}
for(let i=1;i<=8;i++){
 const b=document.createElement("button");b.textContent="0"+i;
 b.onclick=()=>{document.querySelectorAll("#nums button").forEach(x=>x.className="");b.className="active";number=i;};
 $("nums").append(b);
}
$("send").onclick=async()=>{
 if(!number)return;
 $("send").disabled=true;
 try{
 const resp=await fetch("/setup",{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify({id,number,alias:$("alias").value})});
 if(!resp.ok)throw Error();
 $("info").textContent=confirming?"กด KEY1 เพื่อบันทึก แล้วปิดหน้าต่างนี้และตรวจการเชื่อมต่อใหม่":
 "กด KEY1 บนรถ แล้วปิดหน้าต่างนี้ ต่อ Wi-Fi JETBOT-0"+number+" ด้วยรหัสเดิม จากนั้นกดตรวจการเชื่อมต่อและเปิดหน้ายืนยันภายใน 90 วินาที";
 }catch(e){$("info").textContent="บันทึกไม่ได้ ลองตรวจการเชื่อมต่อ";$("send").disabled=false;}
};
</script>"""


class Setup:
    def __init__(self, device, number):
        self.device, self.number, self.pending = device, number, None
        self.ssid = "JETBOT-%02d" % number if number else "JETBOT-SETUP-" + device[:4].upper()
        self.lock = Lock()

    def get(self, path):
        if path == "/api/v1/info":
            return "application/json", json.dumps(dict(apiVersion=1, deviceId=self.device,
                ssid=self.ssid, status="confirm" if self.number else "setup")).encode()

    def post(self, path, data):
        if path != "/setup":
            return None
        n, alias = data.get("number"), data.get("alias")
        if (data.get("id") != self.device or type(n) is not int or n not in range(1, 9) or
                self.number not in (0, n) or not isinstance(alias, str) or len(alias) > 24):
            raise ValueError("Invalid selection")
        with self.lock:
            if self.pending:
                raise ValueError("Already pending")
            self.pending = (n, alias.strip())
        return {"ok": True}


def main(mode, device, number):
    folder = Path.home() / ".jetbot-nstru"
    folder.mkdir(exist_ok=True)
    temp = folder / "studio.pending"
    if mode == "commit":
        data = json.loads(temp.read_text())
        if data["id"] != device or data["number"] != number:
            return 2
        (folder / "studio.id").write_text(device)
        (folder / "studio.name").write_text(data["alias"])
        staging = folder / "number.tmp"
        staging.write_text(str(number))
        os.replace(str(staging), str(folder / "robot.conf"))
        temp.unlink()
        return 0
    password = sys.stdin.read()
    open_robot().stop()
    oled, key, presses = Oled(), Key1(), KeyPresses()
    oled.monitor(read_battery_voltage)
    setup = Setup(device, number)
    page = PAGE.replace("DEVICE", device).replace("NUMBER", str(number)).replace(
        "CONFIRM", "true" if number else "false").encode()
    oled.show(setup.ssid + "\n" + password + "\n" + ("CONFIRM" if number else "SETUP"), big=False)
    with MjpegServer(page=page, on_get=setup.get, on_post=setup.post):
        until = time.monotonic() + 90 if number else float("inf")
        prompted = False
        while time.monotonic() < until:
            if setup.pending:
                n, alias = setup.pending
                if not prompted:
                    oled.show("JETBOT-%02d\nKEY1 TO CONFIRM\n%s" % (n, password), big=False)
                    beep()
                    prompted = True
                    until = min(until, time.monotonic() + 45)
                if presses.update(key.pressed(), time.monotonic()) == "press":
                    if number:
                        return 0
                    temp.write_text(json.dumps(dict(number=n, alias=alias, id=device)))
                    return 100 + n
            time.sleep(.04)
    return 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1], sys.argv[2], int(sys.argv[3])))
