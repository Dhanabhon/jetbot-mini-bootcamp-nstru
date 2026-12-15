"""Thai sign workshop controls shared by Studio and its offline simulator."""
CONTROLS = """
<style>
:root{--ai-ink:#102433;--ai-loss:#ffd084;--ai-dim:rgb(3 10 20 / 78%)}
#ai_demo[hidden]{display:none}
#ai_models{display:grid;gap:8px}
.ai_page select:focus-visible,#ai_scene:focus-visible{outline:2px solid var(--accent);outline-offset:2px}
#ai_steps{display:flex;flex-wrap:wrap;gap:4px}
#ai_steps button{background:var(--bg);color:var(--muted);flex:auto;padding:8px}
#ai_steps button[aria-pressed=true],#ai_classes button[aria-pressed=true]{color:var(--ai-ink);background:var(--accent)}
#ai_classes button{padding:8px;background:var(--line);color:var(--text)}
#ai_classes span{display:block;font-size:14px;font-weight:400}
.ai_page:not([hidden]){display:grid;gap:12px}
.ai_page select,#ai_scene{color:var(--text);background:var(--bg);border:1px solid var(--outline);padding:8px;font:inherit;border-radius:8px;width:100%}
#ai_gallery{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:8px}
#ai_gallery button{padding:4px;font-size:14px}
#ai_gallery img{display:block;border-radius:6px}
#ai_graph{width:100%;height:96px;background:var(--bg);border-radius:8px}
#ai_accuracy{stroke:var(--ok)}#ai_loss{stroke:var(--ai-loss)}
#ai_scores{display:grid;gap:4px}
#ai_scores label{grid-template-columns:80px minmax(0,1fr) 52px;align-items:center;font-variant-numeric:tabular-nums}
#ai_scores b{text-align:right}
.ai_page progress{width:100%;accent-color:var(--accent)}
#ai_dialog{color:var(--text);background:var(--panel);border:1px solid var(--line);border-radius:16px;width:min(350px,76vw);padding:20px}
#ai_dialog::backdrop{background:var(--ai-dim)}
#ai_summary,#ai_read{color:var(--accent);font-weight:600;margin:0}
#ai_tip{margin:0}
</style>
<h2>สอน AI อ่านป้าย</h2>
<div id="ai_steps" role="group" aria-label="ขั้นตอนสอน AI">
<button>เก็บภาพ</button><button>ฝึก</button><button>ทดสอบ</button><button>ใช้กับรถ</button>
</div>
<label id="ai_demo" hidden>ป้ายในสนามจำลอง<select id="ai_scene"></select></label>
<p id="ai_summary"></p>
<div class="ai_page" id="ai_collect">
<p id="ai_tip">เลือกคำตอบที่ถูก แล้วถ่ายหลายมุมและหลายระยะ</p>
<div class="row2" id="ai_classes"></div>
<progress id="ai_total" max="180" aria-label="จำนวนภาพครบเป้าหมาย"></progress>
<div class="row2"><button id="ai_snap" class="go">ถ่ายภาพ</button><button id="ai_burst">ถ่าย 5 ภาพ</button></div>
<p class="hint" id="ai_count"></p>
<div id="ai_gallery"></div>
<div class="row2"><button id="ai_prev">ก่อนหน้า</button><button id="ai_next">ถัดไป</button></div>
<details><summary>ปรับการอ่านป้ายแบบ Classic</summary>
<label><span>เกณฑ์แยกซ้ายขวา <b id="ai_balanceText"></b></span><input id="ai_balance" type="range" min="5" max="50" value="15"></label>
<label><span>เกณฑ์แยกป้ายจอด <b id="ai_extentText"></b></span><input id="ai_extent" type="range" min="75" max="99" value="90"></label>
<select id="ai_mask" aria-label="แสดงสี">
<option value="none">ปิดภาพแยกสี</option><option value="blue">สีน้ำเงิน</option><option value="red">สีแดง</option><option value="white">สีขาว</option></select></details>
</div>
<div class="ai_page" hidden>
<label>บันทึกในช่อง<select id="ai_slot"><option>1</option><option>2</option><option>3</option></select></label>
<label><span>รอบฝึก <b id="ai_rounds">10</b></span><input id="ai_epochs" type="range" min="1" max="30" value="10"></label>
<label>อัตราเรียนรู้<select id="ai_rate"><option value=".1">ช้า (0.1)</option><option value=".5" selected>ปกติ (0.5)</option><option value="1.5">เร็ว (1.5)</option></select></label>
<label class="row"><input type="checkbox" checked id="ai_augment"> จำลองแสงที่ต่างกัน</label>
<p class="hint" id="ai_engine"></p>
<div class="row2"><button class="go" id="ai_train">เริ่มฝึก AI</button><button class="halt" id="ai_stop">หยุดฝึก</button></div>
<p id="ai_progress" role="status"></p>
<svg id="ai_graph" viewBox="0 0 300 96" role="img" aria-label="ความแม่นยำและค่าความผิดพลาดแต่ละรอบ">
<polyline id="ai_accuracy" fill="none" stroke-width="3"/><polyline id="ai_loss" fill="none" stroke-width="3"/></svg>
<p class="hint">เขียวแสดงความแม่นยำบนภาพที่กันไว้ เหลืองแสดง Loss ของภาพฝึก ยิ่งต่ำยิ่งดี กราฟทั้งสองใช้สเกลแยกกัน</p>
</div>
<div class="ai_page" hidden>
<h3>เลือกโมเดลที่บันทึกไว้</h3><div id="ai_models"></div>
<p id="ai_read" role="status"></p>
<div id="ai_scores"></div>
<label><span>ความมั่นใจขั้นต่ำ <b id="ai_pct">70%</b></span><input id="ai_threshold" type="range" min="30" max="99" value="70"></label>
<button id="ai_correct">ทายผิด เก็บภาพเพิ่ม</button>
</div>
<div class="ai_page" hidden>
<p id="ai_current"></p>
<label>วิธีอ่านป้าย<select id="ai_mode"><option value="classic">Classic (สีและรูปทรง)</option><option value="ai">AI (โมเดลที่ทดสอบ)</option><option value="hybrid">Hybrid (ทั้งคู่ต้องอ่านตรงกัน)</option></select></label>
<label><span>ยืนยันเมื่ออ่านตรงกัน <b id="ai_voteText">4 จาก 7 ภาพ</b></span><input id="ai_votes" type="range" min="1" max="7" value="4"></label>
<p class="hint">ลองแบบดูอย่างเดียวในแท็บแข่งก่อนลงสนาม เปิดระบบใหม่จะกลับไปใช้ Classic โมเดลที่บันทึกยังอยู่บนรถ</p>
<button class="go" id="ai_apply">ใช้กับรถ</button>
</div>
<dialog id="ai_dialog" aria-labelledby="ai_question"><h2 id="ai_question"></h2>
<div class="row2"><button id="ai_cancel" autofocus>ยกเลิก</button><button class="halt" id="ai_yes">ยืนยัน</button></div></dialog>
"""

SCRIPT = """
const words={left:"ซ้าย",right:"ขวา",straight:"ตรง",stop:"หยุด",parking:"จอด",none:"ไม่มีป้าย"};
const names=Object.keys(words), steps=[...$("ai_steps").children];
const pages=[...document.querySelectorAll(".ai_page")];
let label="left", page=0, serial=0, current=null, choices="", tab=0, busy=false;
const cmd=async (path,data={})=>{
  try{const s=await post("/signs/"+path,data);if(active==="signs")panels.signs.show(s);return true;}
  catch(e){say(e.message,"bad");return false;}
};
function ask(text, action){
  const dlg=$("ai_dialog");
  $("ai_question").textContent=text;
  $("ai_cancel").onclick=()=>dlg.close();
  $("ai_yes").onclick=()=>{dlg.close();action();};
  dlg.showModal();
}
function select(i){
  tab=i;
  steps.forEach((b,n)=>b.setAttribute("aria-pressed",n===i));
  pages.forEach((p,n)=>p.hidden=n!==i);
  if(!i&&active==="signs")gallery();
}
steps.forEach((b,i)=>b.onclick=()=>select(i));
async function gallery(){
  const id=++serial;
  if(current?.training)return;
  try{
    $("ai_gallery").replaceChildren();
    const data=await post("/signs/gallery",{label,page});
    if(id!==serial||active!=="signs")return;
    for(const item of data.photos){
      const b=document.createElement("button"), img=document.createElement("img");
      img.src="data:image/jpeg;base64,"+item.src;img.alt=words[label];
      b.dataset.tip=studioTips.ai_gallery;b.append(img,"ลบภาพ");b.onclick=()=>ask("ลบภาพ"+words[label]+"นี้หรือไม่?",async()=>{
        if(await cmd("delete",{label,id:item.id})){page=0;gallery();}
      });
      $("ai_gallery").append(b);
    }
    $("ai_prev").disabled=page===0;$("ai_next").disabled=(page+1)*6>=data.total;
  }catch(e){say(e.message,"bad");}
}
$("ai_prev").onclick=()=>{page--;gallery();};
$("ai_next").onclick=()=>{page++;gallery();};
const scoreRows=names.map(name=>{
  $("ai_scene").add(new Option(words[name],name));
  const b=document.createElement("button");
  b.append(words[name],document.createElement("span"));
  b.dataset.tip=studioTips.ai_classes;b.onclick=()=>{label=name;page=0;panels.signs.show(current);gallery();};
  $("ai_classes").append(b);
  const row=document.createElement("label"),bar=document.createElement("progress"),n=document.createElement("b");
  row.append(words[name],bar,n);$("ai_scores").append(row);return {bar,n,b};
});
$("ai_scene").value="none";
$("ai_scene").onchange=e=>cmd("scene",{label:e.target.value});
for(const name of ["balance","extent"])$("ai_"+name).onchange=e=>cmd("set",{[name]:Number(e.target.value)});
$("ai_mask").onchange=e=>cmd("set",{mask:e.target.value});
async function snap(count){
  if(busy||!current||current.training)return;
  busy=true;const name=label;
  try{
    for(let i=0;i<count&&active==="signs"&&tab===0&&name===label;i++){
      if(!await cmd("snap",{label:name}))break;
      if(i+1<count)await new Promise(resolve=>setTimeout(resolve,550));
    }
  }finally{busy=false;page=0;if(active==="signs")gallery();}
}
$("ai_snap").onclick=()=>snap(1);$("ai_burst").onclick=()=>snap(5);
$("ai_epochs").oninput=e=>$("ai_rounds").textContent=e.target.value;
$("ai_train").onclick=()=>{
  const slot=Number($("ai_slot").value);
  const replace=!!current.models[slot];
  const train=()=>cmd("train",{slot,replace,epochs:Number($("ai_epochs").value),
    rate:Number($("ai_rate").value),augment:$("ai_augment").checked});
  if(replace)ask("เขียนทับโมเดลช่อง "+slot+" หรือไม่?",train);else train();
};
$("ai_stop").onclick=()=>cmd("stop_train");
$("ai_threshold").onchange=e=>cmd("set",{threshold:Number(e.target.value)});
$("ai_votes").onchange=e=>cmd("set",{votes:Number(e.target.value)});
$("ai_correct").onclick=()=>select(0);
$("ai_apply").onclick=()=>cmd("deploy",{mode:$("ai_mode").value});
function adjust(id,n){
  if(document.activeElement!==$(id))$(id).value=n;
}
panels.signs={show(s){
  if(!current){select(s.training?1:0);$("ai_scene").value=s.scene;$("ai_mode").value=s.mode;}
  current=s;
  $("ai_demo").hidden=!s.demo;
  $("ai_summary").textContent=s.training?"กำลังฝึก รถจะหยุดอยู่กับที่":(s.classic&&s.classic!=="none"?"Classic อ่านได้ "+words[s.classic]:"Classic ยังไม่พบป้าย")+" / "+(s.preview?"ทดสอบช่อง "+s.preview:"เลือกโมเดลเพื่อทดสอบ AI");
  const counts=names.map(name=>s.counts[name]);
  const goal=s.demo?5:30;
  scoreRows.forEach(({bar,n,b},i)=>{
    b.lastChild.textContent=counts[i]+" / "+goal;b.setAttribute("aria-pressed",names[i]===label);
    const v=s.scores[i]||0;bar.value=v;n.textContent=Math.round(v*100)+"%";
  });
  $("ai_total").max=goal*6;$("ai_total").value=counts.reduce((a,n)=>a+Math.min(goal,n),0);
  $("ai_snap").textContent="ถ่ายภาพ "+words[label];
  $("ai_count").textContent="อย่างน้อยกลุ่มละ "+s.minimum+" ภาพ รวมตอนนี้ "+counts.reduce((a,n)=>a+n,0)+" ภาพ";
  $("ai_engine").textContent=(s.demo?"จำลองด้วยภาพย่อ เก็บชั่วคราว":"ResNet18 บนรถ")+" · กันภาพแต่ละกลุ่มไว้ตรวจผลประมาณ 20%";
  for(const b of steps)b.disabled=s.training&&b!==steps[1];
  for(const id of ["ai_snap","ai_burst","ai_epochs","ai_rate","ai_slot","ai_augment","ai_scene"])$(id).disabled=s.training||busy;
  $("ai_train").disabled=s.training||busy||Math.min(...counts)<s.minimum;
  $("ai_stop").disabled=!s.training;
  const p=s.progress;
  $("ai_progress").textContent=p.epoch?"รอบ "+p.epoch+"/"+p.epochs+"  แม่นยำ "+Math.round(p.accuracy*100)+"%  Loss "+p.loss.toFixed(3)+(s.training?" เหลือประมาณ "+p.left+" วินาที":""):p.total?"อ่านภาพ "+p.images+"/"+p.total:Math.min(...counts)>=s.minimum?"พร้อมฝึกแล้ว":"เก็บภาพให้ครบทั้ง 6 กลุ่มก่อนฝึก";
  const scale=Math.max(1,...s.history.map(r=>r.loss));
  for(const k of ["loss","accuracy"])$("ai_"+k).setAttribute("points",s.history.map((r,i)=>(4+292*i/Math.max(1,p.epochs-1))+","+(92-88*r[k]/(k==="loss"?scale:1))).join(" "));
  const key=JSON.stringify([s.models,s.preview]);
  if(key!==choices){
    choices=key;$("ai_models").replaceChildren();
    for(const [i,m] of Object.entries(s.models)){
      const b=document.createElement("button");b.textContent=(s.preview===Number(i)?"เลือกแล้ว ":"")+"ช่อง "+i+" · "+m.count+" ภาพ · แม่นยำ "+Math.round(m.accuracy*100)+"% จาก "+m.validation+" ภาพ";
      b.dataset.tip=studioTips.ai_models;b.onclick=()=>cmd("preview",{slot:Number(i)});$("ai_models").append(b);
    }
  }
  const top=Math.max(...s.scores);
  $("ai_read").textContent=!s.scores.length?"ฝึกหรือเลือกโมเดลก่อน":top*100<s.threshold?"ยังไม่แน่ใจ":"AI อ่านได้ "+words[names[s.scores.indexOf(top)]];
  for(const name of ["balance","extent"]){
    adjust("ai_"+name,s[name]);$("ai_"+name+"Text").textContent=(s[name]/100).toFixed(2);
  }
  adjust("ai_threshold",s.threshold);adjust("ai_votes",s.votes);
  $("ai_pct").textContent=s.threshold+"%";$("ai_voteText").textContent=s.votes+" จาก "+(2*s.votes-1)+" ภาพ";
  $("ai_current").textContent="ใช้อยู่ "+s.mode.toUpperCase()+(s.activeSlot?" ช่อง "+s.activeSlot+" ขั้นต่ำ "+s.appliedThreshold+"%":"")+" ยืนยัน "+s.appliedVotes+" ภาพ";
}};
select(0);
"""
