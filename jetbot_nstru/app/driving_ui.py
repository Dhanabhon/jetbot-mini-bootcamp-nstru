"""Driving profile, calibration and route controls shared by Studio and the simulator."""
CONTROLS = """
<style>
#drive_setup select,#drive_setup input[type=password]{box-sizing:border-box;background:var(--bg);color:var(--text);
 border:1px solid var(--line);border-radius:8px;padding:8px;font:inherit;max-width:100%}
#drive_setup :focus-visible{outline:2px solid var(--accent);outline-offset:3px}
#drive_setup [hidden]{display:none}
#drive_setup summary{cursor:pointer;font-weight:600}
#drive_setup button{font-size:inherit}
#drive_setup label,#drive_setup p{margin:7px 0}
#drive_setup strong{color:var(--accent)}
#drive_route,#drive_wizard,#drive_park{border-inline-start:3px solid var(--accent);padding-inline-start:12px;margin:12px 0}
#drive_steps{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:6px}
#drive_steps label{display:flex;align-items:center;gap:5px;margin:0}
#drive_steps select{flex:1;min-width:0}
#drive_profile{width:100%}
#drive_team{border-inline-start:3px solid var(--accent);padding:4px 12px;margin:10px 0}
#drive_tools summary{color:var(--muted);padding:8px 0}
#drive_tools button{margin:4px 0}
#drive_tools input{width:100%}
#drive_status{font-weight:600}
</style>
<div id="drive_setup">
<div id="drive_team" hidden>
<strong>NSTRU · มาตรฐานเดียวกันทุกทีม</strong>
<p id="drive_status"></p>
<p class="hint">หยุด 0.5 วินาทีที่แยก · จัดแนวหลังเลี้ยว · ค้นหาเส้นสูงสุด 0.5 วินาที</p>
</div>
<div id="drive_modes" hidden>
<label>รูปแบบการขับ<select id="drive_profile">
<option value="demo">Demo • สาธิตแบบค่อยเป็นค่อยไป</option>
<option value="standard">Standard • ฝึกจูน</option>
<option value="competition">Competition • ทำเวลา</option></select></label>
<p id="drive_info" class="hint"></p>
<label class="row" id="drive_find"><input id="drive_search" type="checkbox"> ค้นหาเส้นเมื่อหลุดเล็กน้อย (หมุนได้ถึง 0.5 วินาที)</label>
<label class="row" id="drive_think"><input id="drive_wait" type="checkbox"> หยุดคิดครึ่งวินาทีที่แยก</label>
</div>
<p id="drive_score" hidden></p>
<details id="drive_tools" hidden>
<summary>คืนค่าจูน / โหมดวิทยากร</summary>
<div id="drive_student">
<button id="drive_reset">คืนค่าจูนเริ่มต้น NSTRU</button>
<div id="drive_check" hidden>
<p>คืนค่า PID กำลัง 35% ล้อ เส้น ภารกิจ และการอ่านป้ายบนรถคันนี้ ต้องสอบเทียบล้อและเลือกโมเดลใหม่ รูปและโมเดลยังอยู่</p>
<div class="row2"><button id="drive_cancel">ยกเลิก</button><button id="drive_defaults">ยืนยันคืนค่า</button></div>
</div>
<label>รหัสวิทยากร<input id="drive_pass" type="password" maxlength="128" autocomplete="off"></label>
<button id="drive_enter">เปิดโหมดวิทยากร</button>
</div>
</details>
<div id="drive_staff" hidden>
<strong>วิทยากร · ไม่นับคะแนน</strong>
<p class="hint">เปิดให้ตั้งค่า 5 นาที เมื่อหมดเวลาระหว่างวิ่งให้จบรอบก่อนกลับ NSTRU</p>
<button id="drive_exit">กลับโหมด NSTRU</button>
</div>
<p id="drive_feedback" role="status"></p>
<div id="drive_route" hidden>
<strong>เส้นทางวิทยากร ใช้คำสั่งตามลำดับแทนป้าย ไม่นับคะแนน</strong>
<p class="hint">นับทุกจุดเขียว รวมแยกตรง จบด้วย P เสมอ</p>
<div id="drive_steps"></div>
<div class="row2"><button id="drive_add">เพิ่มแยก</button><button id="drive_remove">ลดแยก</button></div>
<label id="drive_unlock">รหัสจากเครื่องมือวิทยากร <input type="password" id="drive_code" inputmode="numeric" autocomplete="off" maxlength="6" size="8"></label>
<button id="drive_send">ยืนยันเส้นทางหนึ่งรอบ</button>
<p id="drive_progress" aria-live="polite"></p>
</div>
<div id="drive_wizard" hidden>
<strong>สอบเทียบแรงล้อทีละขั้น</strong>
<p class="hint">ทดสอบซ้ายและขวาโดยยกล้อลอย วางรถบนพื้นที่โล่งเมื่อทดสอบออกตัวและหมุน ให้ครูอยู่ข้างรถ เริ่มจากกำลังต่ำสุดที่ทดสอบได้</p>
<label>ขั้นที่ทดสอบ <select id="drive_stage"><option value="left">1 ล้อซ้าย</option><option value="right">2 ล้อขวา</option><option value="launch">3 ออกตัว</option><option value="pivot">4 หมุนตัว</option></select></label>
<label>กำลัง <b id="drive_value"></b><input type="range" id="drive_power" min="10" max="35" step="1"></label>
<p class="hint" id="drive_instruct"></p>
<button id="drive_confirm">ล้อหมุนตามที่เลือก บันทึกค่านี้</button>
<p id="drive_values"></p>
</div>
<div id="drive_park" hidden>
<strong>สอบเทียบการจอด</strong>
<p class="hint">เริ่มตรงเส้นหลังแยก P ให้เห็นทางก่อนถึง T ทดลองที่ 0 วินาที ถ้าล้อหน้าหยุดก่อนเส้น ให้เพิ่มครั้งละ 0.05 วินาที ถ้าเลยให้ลดลง แล้วกดบันทึกด้านล่าง</p>
<label>ขยับหลังพบ T <b id="drive_offset_text"></b><input id="drive_offset" type="range" min="0" max="0.35" step="0.05"></label>
</div>
<p id="drive_message" aria-live="polite"></p>
</div>
"""

SCRIPT = """
let lessonKey="";
function missionBody(body){return lessonKey?{...body,_lesson:lessonKey}:body;}
$("drive_reset").onclick=()=>$("drive_check").hidden=false;
$("drive_cancel").onclick=()=>$("drive_check").hidden=true;
$("drive_defaults").onclick=async()=>{
  $("drive_check").hidden=true;
  if(await act("defaults",{confirm:true}))feedback($("drive_feedback"), "คืนค่าแล้ว เลือกโมเดลใหม่ก่อนแข่ง");
};
$("drive_enter").onclick=async()=>{
  const password=$("drive_pass").value;
  $("drive_pass").value="";
  feedback($("drive_feedback"), "");
  try{
    const s=await post("/mission/unlock",{password});
    lessonKey=s.lesson;
    if(active==="mission")show(s);
    $("drive_tools").open=false;
  }catch(e){feedback($("drive_feedback"), e.message, true);}
};
$("drive_pass").onkeydown=e=>{if(e.key==="Enter"){e.preventDefault();$("drive_enter").click();}};
$("drive_exit").onclick=async()=>{
  if(await act("lock")){lessonKey="";feedback($("drive_feedback"), "");}
};
const driveNames={LEFT:"ซ้าย",RIGHT:"ขวา",STRAIGHT:"ตรง",PARKING:"P จอด"};
let routeDraft=null, driveBusy=false;
function buildRoute(){
  const list=$("drive_steps");
  list.replaceChildren();
  routeDraft.forEach((a,i)=>{
    const label=document.createElement("label"), el=document.createElement("select");
    label.textContent=String(i+1);
    for(const k of Object.keys(driveNames))if((a==="PARKING")===(k==="PARKING"))el.add(new Option(driveNames[k],k));
    el.value=a;el.disabled=a==="PARKING";el.onchange=()=>{routeDraft[i]=el.value;};
    label.append(el);list.append(label);
  });
}
$("drive_add").onclick=()=>{if(routeDraft.length<16){routeDraft.splice(-1,0,"STRAIGHT");buildRoute();}};
$("drive_remove").onclick=()=>{if(routeDraft.length>1){routeDraft.splice(-2,1);buildRoute();}};
$("drive_send").onclick=async()=>{
  const code=$("drive_code").value;$("drive_code").value="";
  await act("program",{route:routeDraft,code});
};
$("drive_profile").onchange=e=>act("set",{profile:e.target.value});
for(const key of ["wait","search"])$("drive_"+key).onchange=e=>act("set",{[key]:e.target.checked});
$("drive_power").oninput=e=>$("drive_value").textContent=e.target.value+"%";
for(const key of ["stage","power"])$("drive_"+key).onchange=async()=>{
  driveBusy=true;$("mission_start").disabled=true;$("drive_confirm").disabled=true;
  try{await act("trial",{stage:$("drive_stage").value,power:Number($("drive_power").value)});}
  finally{driveBusy=false;}
};
$("drive_confirm").onclick=()=>act("confirm_motor");
$("drive_offset").oninput=e=>act("set",{park_offset:Number(e.target.value)});
function drivingShow(s,locked){
  const d=s.driving, route=s.practice==="route", wizard=s.practice==="calibrate", demo=d.profile==="demo";
  const team=d.profile==="nstru", staff=s.classroom&&!team;
  if(team)lessonKey="";
  if(locked||!team){
    $("drive_pass").value="";
    $("drive_check").hidden=true;
    $("drive_tools").open=false;
  }
  $("drive_team").hidden=!team;
  $("drive_tools").hidden=!team||!!locked;
  $("drive_staff").hidden=!staff;
  $("drive_modes").hidden=team||(staff&&!lessonKey);
  $("drive_score").hidden=!s.classroom;
  const scored=s.running||s.paused?s.scored:s.eligible;
  let score="รอบซ้อม · ไม่นับคะแนน";
  if(s.watch_only)score="ดูอย่างเดียว · ไม่นับคะแนน";
  else if(s.rehearsal)score="ซ้อมเต็มสนาม · ไม่นับคะแนน";
  else if(scored)score=s.simulator?"จำลองรอบแข่งขัน · AI · นับคะแนนจำลองเท่านั้น":"รอบแข่งขัน · AI · นับคะแนน";
  else if(team&&s.practice==="full")score="ยังไม่พร้อมแข่ง เลือก AI ในหน้าสอน AI หรือเลือกซ้อมเต็มสนาม";
  $("drive_score").textContent=score;
  $("drive_status").textContent="เพดานกำลัง "+d.ceiling+"% · ปรับได้ที่ตามเส้น";
  const routeOption=$("mission_practice").querySelector('option[value="route"]');
  if(routeOption)routeOption.disabled=routeOption.hidden=team||!lessonKey;
  $("drive_profile").value=d.profile;
  $("drive_info").textContent=(demo?"หยุดคิด 0.5 วินาที จัดแนวหลังเลี้ยว":d.profile==="standard"?"เลือกหยุดคิดได้":"ผ่านแยกโดยไม่หยุดคิด")+" กำลังสูงสุด "+d.ceiling+"%";
  $("drive_find").hidden=!demo||route||wizard;
  $("drive_think").hidden=d.profile!=="standard";
  $("drive_search").checked=d.search;$("drive_wait").checked=d.wait;
  $("drive_route").hidden=!route;$("drive_unlock").hidden=s.simulator;
  $("drive_wizard").hidden=!wizard;$("drive_park").hidden=s.practice!=="park";
  $("drive_message").textContent=d.motion||"";
  for(const el of $("drive_setup").querySelectorAll("input,button,select"))el.disabled=!!locked;
  $("drive_profile").disabled=!!locked||route||wizard;
  if(route){
    if(!routeDraft || ((d.unlocked||locked) && routeDraft.join()!==d.route.join())){
      routeDraft=[...d.route];buildRoute();
    }
    const freeze=locked||d.unlocked;
    for(const el of $("drive_route").querySelectorAll("select,input,button"))el.disabled=!!freeze||el.value==="PARKING";
    $("drive_progress").textContent=s.running?"ผ่านแล้ว "+d.index+" / "+d.route.length+" แยก":d.unlocked||s.armed?"ยืนยันแล้ว พร้อมเริ่มหนึ่งรอบ":"ยืนยันเส้นทางก่อนเริ่ม";
  }else{routeDraft=null;$("drive_code").value="";}
  if(wizard){
    if(!driveBusy && document.activeElement!==$("drive_power")){
      $("drive_stage").value=d.stage;$("drive_power").value=d.power;$("drive_value").textContent=d.power+"%";
    }
    $("drive_confirm").disabled=!!locked||!d.trial||driveBusy;
    $("drive_instruct").textContent=(s.simulator?"ฝึกขั้นตอนจำลอง กด Start":"กดเตรียม แล้วกดปล่อย KEY1 บนรถ")+" ทดสอบ 0.35 วินาที ถ้าล้อไม่ขยับเพิ่มครั้งละ 1%";
    $("drive_values").textContent=["left","right","launch","pivot"].map((k,i)=>["ซ้าย","ขวา","ออกตัว","หมุน"][i]+" "+(d.values[k]?d.values[k]+"%":"–")).join(" / ");
  }
  if(document.activeElement!==$("drive_offset"))$("drive_offset").value=s.park_offset;
  $("drive_offset_text").textContent=s.park_offset.toFixed(2)+" วินาที";
  if(s.simulator && (driveBusy||s.checks.some(c=>c[2]==="bad")))$("mission_start").disabled=true;
}
"""
