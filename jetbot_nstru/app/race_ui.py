"""Shared race instruments for the robot panel and packaged desktop simulator."""

CHECKS = """
<style>
/* Hallmark: NSTRU race instruments, existing Studio theme */
/* Compact comparison stays below the start controls. */
:root{--race-warning:var(--warning);--roi-steering:#4dea88;--roi-junction:#ffb141}
#race_readout{display:flex;align-items:center;justify-content:space-between;gap:6px 12px;flex-wrap:wrap}
#race_roi{margin-block:9px;font-size:15px;line-height:1.45;font-variant-numeric:tabular-nums}
#roi_key{display:flex;gap:6px 18px;flex-wrap:wrap;font-size:14px}
#roi_key span::before{content:"";display:inline-block;width:24px;border-top:3px solid;vertical-align:middle;margin-right:6px}
#roi_key #roi_junction::before{border-top-style:dashed}
#roi_steering{color:var(--roi-steering)}
#roi_junction{color:var(--roi-junction)}
#roi_junction[data-reference=true]{color:var(--muted)}
#roi_status{display:block;margin-top:2px;text-align:right}
@media(max-width:760px){
  #race_roi{font-size:14px;margin-block:6px}
  #roi_key{gap:4px 10px}
  #roi_key span::before{width:17px;margin-right:4px}
  #race_readout #mission_time{font-size:22px}
}
@media(max-width:370px){
  #race_readout{gap:0}
  #roi_status{text-align:left}
}
#race_checks,#race_review{margin:12px 0;border-block:1px solid var(--line);padding:12px 0}
#race_checks summary,#race_review summary{cursor:pointer;font-weight:600}
#race_checks summary:focus-visible,#race_review summary:focus-visible,#race_review button:focus-visible{
  outline:2px solid var(--accent);outline-offset:3px}
#race_checks [data-level=ok]{color:var(--accent)}
[data-level=warn]{color:var(--race-warning)}
[data-level=bad]{color:var(--text);background:var(--bad);padding:0 8px;border-radius:4px}
#race_checklist,#race_issues:not(:empty){display:grid;grid-template-columns:auto minmax(0,1fr);gap:4px 12px;margin-top:12px}
#race_checklist b,#race_issues b{justify-self:end;text-align:right}
#race_photos{display:grid;grid-template-columns:minmax(0,1fr);gap:4px;max-height:13em;overflow:auto}
#race_photos button{text-align:left;padding:8px 12px;font-size:inherit}
#race_photos button[aria-pressed=true]{box-shadow:inset 4px 0 var(--accent);background:var(--bg);color:var(--accent)}
#race_tips{padding-inline-start:22px;color:var(--race-warning)}
#race_image{display:block;max-width:320px;margin:12px auto;image-rendering:auto}
#race_image[hidden],#race_sets[hidden],#race_sets [hidden],#race_path[hidden]{display:none}
#race_sets{margin-block:12px;border-bottom:1px solid var(--line);padding-bottom:12px}
#race_sets summary{padding-block:12px;cursor:pointer;font-weight:600}
#race_sets input,#race_sets select{min-height:44px;font:inherit;background:var(--bg);color:var(--text);border:1px solid var(--outline,var(--muted));padding:8px;border-radius:8px;min-width:0;width:100%;box-sizing:border-box}
#race_sets :focus-visible{outline:2px solid var(--accent);outline-offset:3px}
#race_sets table{width:100%;border-collapse:collapse;font-size:.9em;table-layout:fixed;font-variant-numeric:tabular-nums}
#race_sets th,#race_sets td{padding:8px 4px;overflow-wrap:anywhere;text-align:start;border-bottom:1px solid var(--line)}
#race_sets th:first-child{width:32%}
#race_sets tr[data-selected=true],#race_path strong{color:var(--accent)}
#race_sets button{font-size:inherit;min-height:44px;padding:8px 12px}
#race_sets button:active{box-shadow:inset 0 0 0 2px var(--accent)}
#race_sets p,#race_path p{margin:8px 0}
#race_path{padding-block:12px;overflow-wrap:anywhere}
#race_diff{font-size:.9em;line-height:1.65}
</style>
<div id="race_issues"></div>
<details id="race_checks">
  <summary><span id="race_summary" aria-live="polite">ตรวจความพร้อมก่อนแข่ง</span></summary>
  <div id="race_checklist"></div>
  <p class="hint">ตรวจการเชื่อมต่อโดยไม่หมุนล้อ ตรวจการหมุนจริงในหน้าทดลองขับ</p>
</details>
"""

REVIEW = """
<details id="race_sets" hidden>
<summary>ชุดค่าจูนทั้งคัน</summary>
<p class="hint">เก็บได้ 3 ชุด รวมวิธีอ่านป้ายที่ใช้อยู่ ผลรอบเต็มสนามล่าสุดตั้งแต่เปิดบริการ ตัวเลขในวงเล็บคือจำนวนครั้งที่วางใหม่</p>
<table><thead><tr><th>ชุด</th><th>กำลัง</th><th>ป้าย</th><th>เวลา</th></tr></thead><tbody id="race_rows"></tbody></table>
<div class="row2"><label>ช่อง<select id="race_slot"><option>1</option><option>2</option><option>3</option></select></label>
<label>ชื่อชุด<input id="race_name" maxlength="32" placeholder="เช่น โค้งช้า"></label></div>
<p id="race_diff"></p>
<div class="row2"><button id="race_store">เก็บค่าปัจจุบัน</button><button id="race_load">เรียกใช้ชุด</button></div>
<div id="race_confirm" hidden><p id="race_ask"></p>
<div class="row2"><button id="race_cancel">ยกเลิก</button><button id="race_yes">ยืนยัน</button></div></div>
<p role="status" id="race_note"></p>
</details>
<ul id="race_tips" hidden></ul>
<details id="race_review" hidden>
  <summary>ดูภาพย้อนหลังรอบล่าสุด</summary>
  <p class="hint">เลือกเหตุการณ์เพื่อดูภาพ เก็บสูงสุด 24 ภาพในหน่วยความจำ ล้างเมื่อเริ่มรอบใหม่</p>
  <img id="race_image" data-slot="review-frame" hidden alt="ภาพจากกล้องเมื่อเกิดเหตุการณ์ที่เลือก">
  <p id="race_caption" class="hint" aria-live="polite"></p>
  <div id="race_photos"></div>
</details>
"""

SCRIPT = """
function raceRoi(s,roi){
  const bar=$("race_roi");
  bar.hidden=!roi;
  if(!roi)return;
  $("roi_steering").querySelector("b").textContent=roi.steering.toFixed(2);
  $("roi_junction").querySelector("b").textContent=roi.junction.toFixed(2);
  $("roi_junction").dataset.reference=String(roi.line_only);
  const frame={steering:"กรอบตามเส้น",junction:"กรอบตรวจแยก",shared:"กรอบร่วม"}[roi.source];
  const status=$("roi_status");
  let text;
  if(roi.line_only)text=roi.found?"ใช้เฉพาะกรอบตามเส้น":"กรอบตามเส้นยังไม่พบเส้น";
  else if(!roi.found)text=frame+"ยังไม่พบเส้น";
  else if(s.running && roi.pid)text=(s.watch_only?"จำลองการเลี้ยวด้วย":"กำลังใช้")+frame;
  else text="ดูแนวเส้นจาก"+frame;
  if(roi.source==="shared")text+=" (สองกรอบซ้อนกัน)";
  if(status.textContent!==text)status.textContent=text;
}

let lastReview="", selectedShot=0, savedSets=[], lastSets="", requestSet=null;
const slotNo=()=>Number($("race_slot").value);
function cancelSet(){requestSet=null;$("race_confirm").hidden=true;}
function inspectSet(){
  const item=savedSets[slotNo()-1], v=item?.tune;
  $("race_load").disabled=!item;
  $("race_diff").textContent=v?
    "Kp "+v.pid.kp+" / Kd "+v.pid.kd+"  ล้อ "+v.trim.left_gain+" / "+v.trim.right_gain+
    "  เลี้ยว "+Math.round(100*v.settings.turn_speed)+"%  จอด "+Math.round(100*v.settings.park_speed)+
    "%  ยืนยันป้าย "+v.votes+" ภาพ  เกณฑ์ "+Math.round(v.confidence*100)+"%":"ช่องว่าง ตั้งชื่อแล้วเก็บค่าปัจจุบัน";
}
$("race_slot").onchange=()=>{
  cancelSet();feedback($("race_note"), "");
  $("race_name").value=savedSets[slotNo()-1]?.name||"";inspectSet();
};
$("race_name").oninput=cancelSet;
function askSet(action){
  const slot=slotNo(), name=$("race_name").value.trim(), item=savedSets[slot-1];
  if(action==="save"&&!name){feedback($("race_note"), "ตั้งชื่อชุดก่อนบันทึก", true);return;}
  requestSet={slot,action,name,replace:!!item,confirm:true};
  feedback($("race_note"), "");
  $("race_ask").textContent=action==="save"?
    "เก็บ "+name+" ในช่อง "+slot+(item?" ทับชุด "+item.name+" หรือไม่":" หรือไม่"):
    "แทนค่าที่กำลังจูนด้วย "+item.name+" รวมล้อและวิธีอ่านป้ายหรือไม่";
  $("race_confirm").hidden=false;
}
$("race_store").onclick=()=>askSet("save");
$("race_load").onclick=()=>askSet("load");
$("race_cancel").onclick=cancelSet;
$("race_yes").onclick=async()=>{
  const req=requestSet;cancelSet();
  if(!req||active!=="mission")return;
  try{
    const state=await post("/mission/preset",req);
    if(active==="mission")show(state);
    feedback($("race_note"), req.action==="save"?"เก็บชุดแล้ว":"เรียกใช้แล้ว ตรวจภาพกล้องและเพดานกำลังก่อนเริ่ม");
    $("race_name").value=state.presets[req.slot-1].name;
  }catch(e){feedback($("race_note"), e.message, true);}
};
function raceSets(s){
  $("race_sets").hidden=!s.presets?.length||s.driving.profile!=="nstru";
  if($("race_sets").hidden){cancelSet();return;}
  const key=JSON.stringify(s.presets);
  if(lastSets===key)return;
  lastSets=key;savedSets=s.presets;cancelSet();
  $("race_rows").replaceChildren(...savedSets.map((item,i)=>{
    const tr=document.createElement("tr"), v=item?.tune, run=item?.last;
    tr.dataset.selected=String(!!item?.selected);
    for(const text of [(i+1)+" "+(item?.name||"ว่าง")+(item?.selected?" ✓":""),
        v?Math.round(v.pid.max_speed*100)+"%":"—",v?v.reader.toUpperCase()+(v.slot||""):"—",
        run?(run.scored?"แข่ง ":"ซ้อม ")+(run.finished?run.time+" วิ":"ไม่จบ")+" ("+run.stops+")":"—"]){
      const td=document.createElement("td");td.textContent=text;tr.append(td);
    }
    return tr;
  }));
  inspectSet();
}
function racePath(s){
  $("race_path").hidden=!s.classroom||(!s.running&&!s.paused&&!s.junctions.length);
  const labels={LEFT:"ซ้าย",RIGHT:"ขวา",PARKING:"เข้าจอด",STOP:"หยุดแล้วตรง"};
  $("race_count").textContent="คำสั่งที่แยก "+s.junctions.length+" จุด   วางใหม่ "+(s.replacements||0)+" ครั้ง";
  $("race_actions").textContent=s.junctions.map((x,i)=>(i+1)+" "+(labels[x]||x)).join(" / ")+(s.mode==="DONE"?"   จอดแล้ว":"");
}
function raceChecks(s) {
  raceSets(s);racePath(s);
  const checks=s.checks||[], box=$("race_checks"), title=$("race_summary");
  box.hidden=!checks.length;
  if(!checks.length){$("race_issues").replaceChildren();return;}
  const bad=checks.filter(r=>r[2]==="bad"), warn=checks.filter(r=>r[2]==="warn");
  const level=bad.length?"bad":warn.length?"warn":"ok";
  if(title.dataset.level!==level){
    title.dataset.level=level;
    box.open=false;
  }
  const summary=bad.length?"ยังไม่พร้อม ตรวจ "+bad.map(r=>r[0]).join(", "):
    warn.length?"ควรตรวจ "+warn.map(r=>r[0]).join(", "):"ตรวจความพร้อมแล้ว";
  if(title.textContent!==summary)title.textContent=summary;
  for(const [list,rows] of [[$("race_issues"),bad.concat(warn)],[$("race_checklist"),checks.filter(c=>c[2]==="ok")]]){
    if(list.children.length!==rows.length*2){
      list.replaceChildren();
      for(const row of rows)list.append(document.createElement("span"),document.createElement("b"));
    }
    rows.forEach(([key,value,status],i)=>{
      list.children[i*2].textContent=key;
      const v=list.children[i*2+1];v.dataset.level=status;
      v.textContent=({ok:"✓ ",warn:"! ",bad:"× "})[status]+value;
    });
  }
}
function raceReview(s){
  const key=JSON.stringify([s.photos,s.tips]);
  if(lastReview===key)return;
  lastReview=key;
  selectedShot++;
  $("race_image").hidden=true;
  $("race_image").removeAttribute("src");
  $("race_caption").textContent="";
  $("race_review").hidden=!s.photos.length;
  $("race_tips").hidden=!s.tips.length;
  $("race_tips").replaceChildren(...s.tips.map(text=>{
    const li=document.createElement("li");li.textContent=text;return li;
  }));
  const list=$("race_photos");
  list.replaceChildren();
  for(const [number,title] of s.photos){
    const b=document.createElement("button");
    b.textContent=title;b.type="button";
    b.onclick=async()=>{
      const request=++selectedShot;
      try{
        const p=await post("/mission/photo",{number});
        if(request!==selectedShot||active!=="mission")return;
        for(const button of list.children)button.setAttribute("aria-pressed",String(button===b));
        $("race_image").src="data:image/jpeg;base64,"+p.jpeg;
        $("race_image").hidden=false;
        const sign=raceLabels[p.sign]||"ไม่มีป้าย";
        const green=p.green==null?"ไม่พบ":Math.round(p.green*100)+"%";
        $("race_caption").textContent=[p.title,raceLabels[p.mode]||p.mode,p.reader.toUpperCase()+" "+sign+
          (p.confidence==null?"":" "+p.confidence+"%"),"จุดเขียว "+green,"ล้อ "+p.wheels.join("% / ")+"%",p.fps+" FPS"].join(" • ");
      }catch(e){if(request===selectedShot)say(e.message,"bad");}
    };
    list.append(b);
  }
}
"""
