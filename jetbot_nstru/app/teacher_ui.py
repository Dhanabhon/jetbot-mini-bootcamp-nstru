"""Thai sign workshop controls shared by Studio and its offline simulator."""
CONTROLS = """
<style>
:root{--ai-loss:var(--warning);--ai-dim:rgb(3 10 20 / 78%)}
#ai_demo[hidden]{display:none}
#ai_models{display:grid;gap:8px}
#ai_memory:not([hidden]){display:flex;flex-wrap:wrap;align-items:center;gap:8px;justify-content:space-between}
#ai_ram{font-size:15px;font-variant-numeric:tabular-nums;color:var(--muted);flex:1 1 190px}
#ai_ram[data-low=true]{color:var(--warning)}
#ai_release{font-size:15px;padding:8px 12px}
#ai_prepare{padding:10px 12px;border-left:3px solid var(--accent);background:var(--bg)}
#ai_prepare[data-state=error]{color:var(--bad-text);border-color:currentColor}
#ai_prepare progress{display:block;width:100%;height:8px;margin-top:8px;accent-color:var(--accent)}
#ai_prepare progress[hidden]{display:none}
.ai_page select:focus-visible,#ai_scene:focus-visible{outline:2px solid var(--accent);outline-offset:2px}
#ai_steps{display:flex;flex-wrap:wrap;gap:4px}
#ai_steps button{background:var(--bg);color:var(--muted);flex:auto;padding:8px}
#ai_steps button[aria-pressed=true]{color:var(--accent);background:var(--bg);border-color:var(--accent)}
#ai_classes button{padding:8px}
#ai_classes span{display:block;font-size:14px;font-weight:400}
.ai_page:not([hidden]){display:grid;gap:12px}
.ai_page select,#ai_scene{color:var(--text);background:var(--bg);border:1px solid var(--outline);padding:8px;font:inherit;border-radius:8px;width:100%}
#ai_gallery{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:8px}
#ai_toolbar{display:flex;align-items:center;justify-content:space-between;gap:8px;flex-wrap:wrap}
#ai_toolbar h2{margin:0}
#ai_album_title{font-size:21px}
#ai_library{padding:8px 14px;background:var(--bg);color:var(--accent);border:1px solid var(--accent)}
#ai_album{box-sizing:border-box;width:min(900px,95vw);max-height:92vh;color:var(--text);background:var(--panel);border:1px solid var(--outline);border-radius:16px;padding:20px;overflow:auto}
#ai_album::backdrop{background:var(--ai-dim)}
#ai_filter{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:6px}
#ai_album #ai_filter button{padding:6px}
#ai_classes button,#ai_album #ai_filter button{background:transparent;border:1px solid var(--outline);color:var(--text)}
#ai_classes button[aria-pressed=true],#ai_album #ai_filter button[aria-pressed=true]{background:var(--pad, #203751);color:var(--accent);border-color:var(--accent)}
#ai_filter span{display:block;font-size:14px;font-weight:400}
#ai_album button{font:inherit;font-size:16px;min-height:40px;padding:8px 12px}
#ai_album button:focus-visible,#ai_library:focus-visible{outline:2px solid var(--accent);outline-offset:2px}
#ai_album_top,#ai_album footer,#ai_page_nav{display:flex;align-items:center;justify-content:space-between;gap:10px;flex-wrap:wrap}
#ai_album h2,#ai_album p{margin:0}
#ai_album_body{display:grid;grid-template-columns:minmax(0,1fr) minmax(0,1.25fr);gap:20px;margin:16px 0;align-items:start}
#ai_album_body>div{display:grid;gap:12px;min-width:0}
#ai_album #ai_gallery button{padding:3px;background:var(--bg);color:var(--text);font-size:14px;border:2px solid transparent;min-width:0}
#ai_album #ai_gallery button[aria-pressed=true]{border-color:var(--accent);color:var(--accent)}
#ai_gallery img,#ai_original{width:100%;aspect-ratio:4/3;object-fit:contain;background:var(--bg)}
#ai_original{border-radius:10px}
#ai_original[hidden],#ai_album_body[hidden],#ai_page_nav[hidden]{display:none}
#ai_album footer{border-top:1px solid var(--line);padding-top:14px}
#ai_album footer p{flex:1;min-width:150px}
@media(max-width:680px){#ai_album_body{grid-template-columns:minmax(0,1fr)}#ai_album{padding:14px}}
#ai_gallery img{display:block;border-radius:6px}
#ai_graph{width:100%;height:96px;background:var(--bg);border-radius:8px}
#ai_accuracy{stroke:var(--ok)}#ai_loss{stroke:var(--ai-loss)}
#ai_scores{display:grid;gap:4px}
#ai_scores label{grid-template-columns:80px minmax(0,1fr) 52px;align-items:center;font-variant-numeric:tabular-nums}
#ai_scores b{text-align:right}
.ai_page progress{width:100%;accent-color:var(--accent)}
#ai_dialog{color:var(--text);background:var(--panel);border:1px solid var(--line);border-radius:16px;width:min(350px,76vw);padding:20px}
#ai_reminder{display:block;width:150px;margin:12px auto}
#ai_reminder[hidden]{display:none}
#ai_dialog::backdrop{background:var(--ai-dim)}
#ai_summary,#ai_read{color:var(--accent);font-weight:600;margin:0}
#ai_tip{margin:0}
#ai_preview:not([hidden]){display:flex;gap:12px;align-items:center}
#ai_input{width:76px;max-width:30%;border:1px solid var(--outline);border-radius:6px}
#ai_quality,#ai_delivery,#ai_progress{margin:0;overflow-wrap:anywhere}
#ai_delivery:empty{display:none}
#ai_delivery:not(:empty){padding:10px 12px;background:var(--bg);border-inline-start:4px solid currentColor}
#ai_delivery[data-state=ok],#ai_progress[data-state=complete]{color:var(--ok)}
#ai_delivery[data-state=error],#ai_progress[data-state=error]{color:var(--bad-text)}
#ai_quality[data-warn=true],#ai_progress[data-state=cancelled]{color:var(--warning)}
#ai_training{display:grid;gap:6px;scroll-margin-block:90px;font-variant-numeric:tabular-nums}
#ai_training:has(#ai_meter:not([hidden])){background:var(--bg);border-radius:8px;padding:12px}
#ai_meter{height:16px}
#ai_meter[hidden],#ai_detail:empty,#ai_current[hidden]{display:none}
#ai_current{margin:0}
#ai_delivery{scroll-margin-block:90px}
#ai_result{min-width:0}
#ai_result>div{overflow-x:auto}
#ai_result table{width:100%;font-size:14px;border-collapse:collapse;font-variant-numeric:tabular-nums}
#ai_result th,#ai_result td{text-align:center;padding:5px 3px;border-bottom:1px solid var(--line);white-space:nowrap}
#ai_result th:first-child{text-align:left}
#ai_result td[data-match=true]{color:var(--ok);font-weight:bold;background:var(--bg)}
#ai_result td[data-match=false]{color:var(--warning);font-weight:bold}
#ai_result summary{cursor:pointer;color:var(--accent);padding:8px 0}
</style>
<div id="ai_toolbar"><h2>สอน AI อ่านป้าย</h2><button id="ai_library">คลังภาพ</button></div>
<div id="ai_steps" role="group" aria-label="ขั้นตอนสอน AI">
<button>เก็บภาพ</button><button>ฝึก</button><button>ทดสอบ</button><button>ใช้กับรถ</button>
</div>
<div id="ai_memory" hidden><span id="ai_ram"></span>
<button id="ai_release" disabled>คืน RAM ของ AI</button></div>
<div id="ai_prepare" hidden><strong id="ai_stage" role="status"></strong>
<progress id="ai_stage_meter" max="4" value="0" aria-labelledby="ai_stage"></progress></div>
<label id="ai_demo" hidden>ป้ายในสนามจำลอง<select id="ai_scene"></select></label>
<p id="ai_summary"></p>
<div id="ai_preview" hidden><img id="ai_input" alt="ภาพที่ป้อนเข้าโมเดล">
<div><strong id="ai_method"></strong><p id="ai_quality"></p></div></div>
<div class="ai_page" id="ai_collect">
<p id="ai_tip">เลือกคำตอบที่ถูก แล้วถ่ายหลายมุมและหลายระยะ</p>
<div class="row2" id="ai_classes"></div>
<progress id="ai_total" max="180" aria-label="จำนวนภาพครบเป้าหมาย"></progress>
<div class="row2"><button id="ai_snap" class="go">ถ่ายภาพ</button><button id="ai_burst">ถ่าย 5 ภาพ</button></div>
<p class="hint" id="ai_count"></p>
<details><summary>ปรับการอ่านป้ายแบบ Classic</summary>
<label><span>เกณฑ์แยกซ้ายขวา <b id="ai_balanceText"></b></span><input id="ai_balance" type="range" min="5" max="50" value="15"></label>
<label><span>เกณฑ์แยกป้ายจอด <b id="ai_extentText"></b></span><input id="ai_extent" type="range" min="75" max="99" value="86"></label>
<select id="ai_mask" aria-label="แสดงสี">
<option value="none">ปิดภาพแยกสี</option><option value="blue">สีน้ำเงิน</option><option value="red">สีแดง</option><option value="white">สีขาว</option></select></details>
</div>
<div class="ai_page" hidden>
<div id="ai_training"><p id="ai_progress" role="status"></p>
<progress id="ai_meter" max="100" value="0" aria-label="ความคืบหน้าของขั้นตอนฝึก"></progress>
<p id="ai_detail" class="hint"></p>
</div>
<label>บันทึกในช่อง<select id="ai_slot"><option>1</option><option>2</option><option>3</option></select></label>
<label><span>รอบฝึก <b id="ai_rounds">30</b></span><input id="ai_epochs" type="range" min="1" max="30" value="30"></label>
<label>อัตราเรียนรู้<select id="ai_rate"><option value=".1">ช้า (0.1)</option><option value=".5" selected>ปกติ (0.5)</option><option value="1.5">เร็ว (1.5)</option></select></label>
<label class="row"><input type="checkbox" checked id="ai_augment"> จำลองแสง มุมเอียง และระยะ</label>
<p class="hint" id="ai_engine"></p>
<div class="row2"><button class="go" id="ai_train">เริ่มฝึก AI</button><button class="halt" id="ai_stop">หยุดฝึก</button></div>
<svg id="ai_graph" viewBox="0 0 300 96" role="img" aria-label="ความแม่นยำและค่าความผิดพลาดแต่ละรอบ">
<polyline id="ai_accuracy" fill="none" stroke-width="3"/><polyline id="ai_loss" fill="none" stroke-width="3"/></svg>
<p class="hint">เขียวแสดงความแม่นยำบนภาพที่กันไว้ เหลืองแสดง Loss ของภาพฝึก ยิ่งต่ำยิ่งดี กราฟทั้งสองใช้สเกลแยกกัน</p>
</div>
<div class="ai_page" hidden>
<h3>เลือกโมเดลที่บันทึกไว้</h3><div id="ai_models"></div>
<p id="ai_read" role="status"></p>
<div id="ai_scores"></div>
<details id="ai_result" hidden><summary>ดูว่าป้ายไหนอ่านสลับกัน</summary>
<p class="hint" id="ai_explain"></p><div><table aria-label="แถวคือป้ายจริง คอลัมน์คือคำตอบของ AI" id="ai_matrix"></table></div></details>
<label><span>ความมั่นใจขั้นต่ำ <b id="ai_pct">70%</b></span><input id="ai_threshold" type="range" min="30" max="99" value="70"></label>
<button id="ai_correct">ทายผิด เก็บภาพเพิ่ม</button>
</div>
<div class="ai_page" hidden>
<p role="status" id="ai_delivery"></p>
<p id="ai_current"></p>
<label>วิธีอ่านป้าย<select id="ai_mode"><option value="classic">Classic (สีและรูปทรง)</option><option value="ai">AI (โมเดลที่ทดสอบ)</option><option value="hybrid">Hybrid (ทั้งคู่ต้องอ่านตรงกัน)</option></select></label>
<label><span>ยืนยันเมื่ออ่านตรงกัน <b id="ai_voteText">4 จาก 7 ภาพ</b></span><input id="ai_votes" type="range" min="1" max="7" value="4"></label>
<p class="hint">ลองแบบดูอย่างเดียวในแท็บแข่งก่อนลงสนาม เปิดระบบใหม่จะกลับไปใช้ Classic โมเดลที่บันทึกยังอยู่บนรถ</p>
<button class="go" id="ai_apply">ใช้กับรถ</button>
</div>
<dialog id="ai_album" aria-labelledby="ai_album_title">
<div id="ai_album_top"><h2 id="ai_album_title">คลังภาพฝึก AI</h2><button id="ai_close">ปิดคลังภาพ</button></div>
<div id="ai_album_body">
<div>
<div id="ai_filter" role="group" aria-label="หมวดภาพ"></div>
<div id="ai_gallery"></div>
<div id="ai_page_nav"><button id="ai_prev">ก่อนหน้า</button><span id="ai_page_no"></span><button id="ai_next">ถัดไป</button></div>
</div>
<div>
<p id="ai_caption" role="status"></p>
<img id="ai_original" alt="" hidden>
<p class="hint" id="ai_feedback" role="status"></p>
</div>
</div>
<footer><p class="hint">การลบมีผลในการฝึกครั้งถัดไป โมเดลที่บันทึกไว้ยังเหมือนเดิม</p><button class="halt" id="ai_remove" disabled>ลบภาพนี้</button></footer>
</dialog>
<dialog id="ai_dialog" aria-labelledby="ai_question"><h2 id="ai_question"></h2>
<img id="ai_reminder" hidden alt="ภาพที่จะลบ">
<div class="row2"><button id="ai_cancel" autofocus>ยกเลิก</button><button class="halt" id="ai_yes">ยืนยัน</button></div></dialog>
"""

SCRIPT = """
const words={left:"ซ้าย",right:"ขวา",straight:"ตรง",stop:"หยุด",parking:"จอด",none:"ไม่มีป้าย"};
const names=Object.keys(words), steps=[...$("ai_steps").children];
const pages=[...document.querySelectorAll(".ai_page")];
let label="left", page=0, serial=0, current=null, choices="", tab=0, busy=false;
const cmd=async (path,data={})=>{
  try{const s=await post("/signs/"+path,data);if(active==="signs"){
      panels.signs.show(s);
      if(path==="train")$("ai_training").scrollIntoView({block:"nearest"});
    }
    return true;}
  catch(e){say(e.message,"bad");return false;}
};
function ask(text, action){
  const dlg=$("ai_dialog");
  $("ai_question").textContent=text;
  $("ai_reminder").hidden=!album.open||original.hidden;
  if(!$("ai_reminder").hidden)$("ai_reminder").src=original.src;
  dlg.onclose=()=>$("ai_reminder").removeAttribute("src");
  $("ai_yes").textContent=album.open?"ยืนยันลบ":"ยืนยัน";
  $("ai_cancel").onclick=()=>dlg.close();
  $("ai_yes").onclick=()=>{dlg.close();action();};
  dlg.showModal();
}
function select(i){
  tab=i;
  $("ai_preview").hidden=(tab!==0&&tab!==2)||!current?.inputPreview;
  if(current){showPreparation(current);showInput(current);$("ai_demo").hidden=!current.demo||tab===1||tab===3;}
  if(tab!==3&&!sending)delivery("","");
  steps.forEach((b,n)=>b.setAttribute("aria-pressed",n===i));
  pages.forEach((p,n)=>p.hidden=n!==i);
  if(album.open)album.close();
}
steps.forEach((b,i)=>b.onclick=()=>select(i));
const album=$("ai_album"), original=$("ai_original"), remove=$("ai_remove");
let category="", selected=null, previewId=0, deleting=false;
function clearImage(){
  previewId++;selected=null;remove.disabled=true;
  original.hidden=true;original.removeAttribute("src");
}
async function inspect(item,index,total){
  clearImage();
  const id=previewId;
  selected=item;
  [...$("ai_gallery").children].forEach((b,i)=>b.setAttribute("aria-pressed",i===index));
  feedback($("ai_caption"), words[category]+" ภาพที่ "+(page*6+index+1)+" จาก "+total);
  feedback($("ai_feedback"), "กำลังเปิดภาพ…");
  try{
    if(!item.src)throw new Error("ภาพนี้เปิดไม่ได้ ลบออกแล้วถ่ายใหม่ได้");
    const data=await post("/signs/photo",{label:category,id:item.id});
    if(id!==previewId||!album.open)return;
    original.src="data:image/jpeg;base64,"+data.src;
    await original.decode();
    if(id!==previewId||!album.open)return;
    original.alt=$("ai_caption").textContent;
    original.hidden=false;
    feedback($("ai_feedback"), "ตรวจว่าป้ายชัดและตรงกับหมวดที่เลือก");
  }catch(e){
    if(id===previewId)feedback($("ai_feedback"), e.message, true);
  }finally{
    if(id===previewId)remove.disabled=deleting||(original.hidden&&!!item.src);
  }
}
async function gallery(index=0){
  const id=++serial;
  clearImage();
  $("ai_gallery").replaceChildren();
  $("ai_page_nav").hidden=true;
  feedback($("ai_caption"), "กำลังเปิดคลังภาพ…");
  feedback($("ai_feedback"), "");
  try{
    const data=await post("/signs/gallery",{label:category,page});
    if(id!==serial||!album.open)return;
    page=data.page;
    current.counts[category]=data.total;
    filters();
    if(!data.total){
      feedback($("ai_caption"), "ยังไม่มีภาพในหมวด"+words[category]);
      feedback($("ai_feedback"), "ปิดคลังแล้วเลือก “เก็บภาพ” เพื่อถ่ายเพิ่ม");
      return;
    }
    data.photos.forEach((item,i)=>{
      const b=document.createElement("button");
      if(item.src){
        const img=document.createElement("img");
        img.src="data:image/jpeg;base64,"+item.src;img.alt="";b.append(img);
      }else b.append("เปิดไม่ได้ ");
      b.append("ภาพ "+(page*6+i+1));
      b.dataset.tip=studioTips.ai_gallery;
      b.onclick=()=>inspect(item,i,data.total);
      $("ai_gallery").append(b);
    });
    $("ai_page_nav").hidden=data.total<=6;
    $("ai_page_no").textContent="หน้า "+(page+1)+" / "+Math.ceil(data.total/6);
    $("ai_prev").disabled=page===0;$("ai_next").disabled=(page+1)*6>=data.total;
    const n=Math.min(index,data.photos.length-1);
    await inspect(data.photos[n],n,data.total);
  }catch(e){if(id===serial)feedback($("ai_caption"), e.message, true);}
}
const categories=names.map(name=>{
  const b=document.createElement("button");
  b.dataset.name=name;
  b.append(words[name],document.createElement("span"));
  b.onclick=()=>{category=name;page=0;filters();gallery();};
  $("ai_filter").append(b);
  return b;
});
function filters(){
  for(const b of categories){
    const n=b.dataset.name;
    b.dataset.tip=studioTips.ai_filter;
    b.setAttribute("aria-pressed",n===category);
    b.lastChild.textContent=current.counts[n]+" ภาพ";
  }
}
$("ai_library").onclick=()=>{
  if(!current||current.training||busy||deleting)return;
  category=label;page=0;filters();album.showModal();gallery();
};
$("ai_close").onclick=()=>album.close();
album.onclose=()=>{serial++;clearImage();$("ai_gallery").replaceChildren();};
$("ai_prev").onclick=()=>{page--;gallery();};
$("ai_next").onclick=()=>{page++;gallery();};
remove.onclick=()=>{
  if(!selected||deleting)return;
  const photo=selected, name=category;
  const index=[...$("ai_gallery").children].findIndex(b=>b.getAttribute("aria-pressed")==="true");
  ask("ลบภาพที่ "+(page*6+index+1)+" ในหมวด"+words[name]+" หรือไม่? ลบแล้วกู้คืนไม่ได้",async()=>{
    if(deleting||photo!==selected||!album.open)return;
    deleting=true;remove.disabled=true;
    $("ai_album_body").inert=true;
    try{
      const state=await post("/signs/delete",{label:name,id:photo.id});
      if(active==="signs")panels.signs.show(state);
      if(album.open){
        filters();
        if(photo===selected)await gallery(index);
      }
    }catch(e){if(album.open&&photo===selected)feedback($("ai_feedback"), e.message, true);}
    finally{
      deleting=false;
      $("ai_album_body").inert=false;
      remove.disabled=!selected||(original.hidden&&!!selected.src);
      if(album.open)$("ai_close").focus();
    }
  });
};
const scoreRows=names.map(name=>{
  $("ai_scene").add(new Option(words[name],name));
  const b=document.createElement("button");
  b.append(words[name],document.createElement("span"));
  b.dataset.tip=studioTips.ai_classes;b.onclick=()=>{label=name;panels.signs.show(current);};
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
  }finally{busy=false;if(active==="signs")panels.signs.show(current);}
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
$("ai_votes").onchange=e=>{delivery("","");cmd("set",{votes:Number(e.target.value)});};
$("ai_correct").onclick=()=>select(0);
let sending=false,currentApplied="",choosing=false;
$("ai_release").onclick=()=>ask("คืน RAM และกลับไปใช้ Classic? รูป โมเดล และค่าจูนยังอยู่ ต้องเลือกโมเดลใหม่ก่อนแข่ง AI",async()=>{
  if(await cmd("release",{confirm:true})){
    $("ai_mode").value="classic";delivery("","");
    if(current)showPreparation(current);
  }
});
function showPreparation(s){
  const stage=s.aiStage||0, waiting=choosing||s.releasing||(stage>0&&stage<4);
  const train=tab===1||s.training;
  const limit=train?s.trainMinimum:s.aiMinimum;
  const classic=tab===3&&$("ai_mode").value==="classic";
  const issue=s.releasing||classic?"":(train?s.trainIssue:s.aiIssue||s.aiError);
  $("ai_memory").hidden=s.demo||!limit;
  $("ai_ram").textContent=s.releasing?"กำลังคืน RAM…":"RAM ว่าง "+(s.ram==null?"–":s.ram)+
    " MiB · "+(s.cold?"เปิด AI":train?"ฝึก":"อ่านป้าย")+" ≥ "+limit+" MiB";
  $("ai_ram").dataset.low=String(s.ram!=null&&s.ram<limit);
  $("ai_release").disabled=!s.canRelease||sending||choosing||busy;
  const text=issue||(classic&&!s.releasing?"":s.releasing?"กำลังปิด AI และคืน RAM":choosing?"กำลังเลือกโมเดล":[
    "", "ตรวจระบบผ่านแล้ว รอภาพจากกล้อง", "กำลังเตรียม AI ครั้งแรกอาจใช้เวลาสักครู่",
    "กำลังตรวจผลจากภาพสด", "พร้อมทดสอบ AI ช่อง "+s.preview
  ][stage]);
  $("ai_prepare").hidden=!text||s.training;
  $("ai_prepare").dataset.state=issue?"error":"ready";
  if($("ai_stage").textContent!==text)$("ai_stage").textContent=text;
  $("ai_stage_meter").hidden=!!issue||!waiting||s.releasing;
  $("ai_stage_meter").value=choosing?0:stage;
  $("ai_apply").disabled=sending||waiting||s.training||($("ai_mode").value!=="classic"&&
    (!!issue||!s.scores.length));
  for(const b of $("ai_models").children)b.disabled=waiting||s.training||!!s.aiIssue;
  return waiting;
}
async function chooseModel(slot){
  if(choosing||!current)return;
  choosing=true;showPreparation(current);
  try{await cmd("preview",{slot});}
  finally{choosing=false;showPreparation(current);}
}
function delivery(state,text){
  $("ai_delivery").dataset.state=state;
  $("ai_delivery").textContent=text;
  $("ai_current").hidden=state==="ok";
  if(tab===3&&text&&active==="signs")$("ai_delivery").scrollIntoView({block:"nearest"});
}
$("ai_mode").onchange=()=>{delivery("","");if(current)showPreparation(current);};
$("ai_apply").onclick=async()=>{
  if(sending||!current)return;
  const mode=$("ai_mode").value, slot=mode==="classic"?null:current.preview;
  const votes=Number($("ai_votes").value),threshold=Number($("ai_threshold").value);
  const controller=new AbortController(),timer=setTimeout(()=>controller.abort(),5000);
  sending=true;
  $("ai_apply").disabled=$("ai_mode").disabled=$("ai_votes").disabled=true;
  for(const b of steps)b.disabled=true;
  $("ai_apply").textContent="กำลังส่ง…";
  delivery("pending",current.demo?"กำลังตั้งค่าในสนามจำลอง…":"กำลังรอรถยืนยัน…");
  try{
    const s=await post("/signs/deploy",{mode,slot,votes,threshold},controller.signal);
    if(!s?.applied||s.mode!==mode||s.activeSlot!==slot||s.appliedVotes!==votes||s.appliedThreshold!==threshold)
      throw new Error("ข้อมูลตอบกลับไม่ตรงกับที่เลือก");
    if(active!=="signs")return;
    panels.signs.show(s);
    currentApplied=JSON.stringify([s.mode,s.activeSlot,s.appliedThreshold,s.appliedVotes]);
    delivery("ok",(s.demo?"✓ ตั้งค่าในสนามจำลองสำเร็จ":"✓ รถยืนยันแล้ว ส่งค่าสำเร็จ")+" · "+
      s.mode.toUpperCase()+(slot?" ช่อง "+slot+" · "+s.appliedThreshold+"%":"")+" · ยืนยัน "+s.appliedVotes+" ภาพ");
  }catch(e){
    delivery("error","ยังไม่ยืนยันการตั้งค่า · "+(controller.signal.aborted?"หมดเวลารอ":e.message)+" ตรวจค่าที่ใช้อยู่ก่อนลองอีกครั้ง");
  }finally{
    clearTimeout(timer);sending=false;
    $("ai_apply").disabled=$("ai_mode").disabled=$("ai_votes").disabled=false;
    for(const b of steps)b.disabled=false;
    $("ai_apply").textContent="ใช้กับรถ";
    if(current)showPreparation(current);
  }
};
function methodName(method){return method==="sign-v2"?"ตัดเฉพาะป้าย":"ภาพเต็ม (รุ่นเดิม)";}
function showInput(s){
  const p=s.inputPreview;
  $("ai_preview").hidden=!p||(tab!==0&&tab!==2);
  if(!p||$("ai_preview").hidden)return;
  if(p.src)$("ai_input").src="data:image/jpeg;base64,"+p.src;
  $("ai_input").hidden=!p.src;
  $("ai_method").textContent=(s.demo?"ภาพจำลอง":"ภาพเข้า AI")+" · "+(!p.found&&p.method==="sign-v2"?"ภาพเต็มเมื่อไม่พบป้าย":methodName(p.method));
  const warn=[];
  if(p.lighting)warn.push(p.lighting);
  if(p.quality)warn.push(p.quality);
  else if(p.dark)warn.push("ภาพมืด ลองเพิ่มแสง");
  if(tab===0&&label==="none"){
    if(p.found)warn.push("ยังเห็นกรอบป้าย ลองนำป้ายออก");
  }else if(!p.found)warn.push("ไม่พบกรอบป้าย ขยับป้ายเข้ากลางภาพ");
  else if(p.small)warn.push("ป้ายเล็ก ลองขยับใกล้กล้อง");
  $("ai_quality").dataset.warn=String(warn.length>0);
  $("ai_quality").textContent=warn.join(" · ")||(p.found?"พบกรอบป้ายแล้ว":"พร้อมเก็บภาพไม่มีป้าย");
}
function showMatrix(model){
  $("ai_result").hidden=!model;
  const table=$("ai_matrix");table.replaceChildren();
  if(!model)return;
  $("ai_explain").textContent=model.matrix?
    "อ่านทีละแถวจากป้ายจริงไปยังคำตอบที่ AI เลือกก่อนกรองความมั่นใจ ตัวเลขสีเหลืองคือจำนวนที่อ่านสลับกัน"+
    (model.fallback?" · บางกลุ่มไม่มีเวลาถ่ายแยกกัน จึงใช้ลำดับชื่อไฟล์":""):
    "โมเดลเดิมไม่มีตารางนี้ ฝึกใหม่ในช่องว่างเพื่อดูผล";
  if(!model.matrix)return;
  const labels=names.map(n=>words[n]);
  const header=table.createTHead().insertRow();
  for(const title of ["จริง ↓",...labels]){
    const th=document.createElement("th");th.scope="col";th.textContent=title;header.append(th);
  }
  const body=table.createTBody();
  model.matrix.forEach((values,i)=>{
    const row=body.insertRow(),th=document.createElement("th");
    th.scope="row";th.textContent=labels[i];row.append(th);
    values.forEach((value,j)=>{
      const td=row.insertCell();td.textContent=value||"·";
      if(value)td.dataset.match=String(i===j);
    });
  });
}
function trainingProgress(s,ready){
  const p=s.progress,status=s.trainStatus,done=status==="complete";
  const reading=status==="reading",amount=reading?(p.images||0):(p.epoch||0),total=reading?p.total:p.epochs;
  const pct=done?100:Math.round(100*amount/(total||1));
  const left=reading?p.readLeft:p.left;
  const eta=left>0?" · เหลือประมาณ "+left+" วินาที":"";
  const title=$("ai_progress");
  title.dataset.state=status;
  $("ai_meter").hidden=!s.training&&!done;
  $("ai_meter").value=pct;
  title.textContent=done?"✓ ฝึกและบันทึกแล้ว · "+p.epoch+"/"+p.epochs+" รอบ · 100%":
    status==="cancelled"?"หยุดฝึกแล้ว เก็บโมเดลเดิมไว้":status==="error"?s.message:
    status==="saving"?"กำลังบันทึกโมเดล…":
    s.training?(reading?"1/2 อ่านภาพ ":"2/2 ฝึกรอบ ")+amount+"/"+(total||"…")+" · "+pct+"%"+eta:
    ready?"พร้อมฝึกแล้ว":"เก็บภาพให้ครบทั้ง 6 กลุ่มก่อนฝึก";
  $("ai_detail").textContent=done?"ช่อง "+p.slot+" · คะแนนรอบที่เก็บ "+Math.round(p.best*100)+"% · เปิดทดสอบเพื่อดูผลแยกป้าย":
    s.training&&p.epoch?"รอบนี้อ่านถูก "+Math.round(p.accuracy*100)+"% · Loss "+p.loss.toFixed(3):"";
}
function adjust(id,n){
  if(document.activeElement!==$(id))$(id).value=n;
}
panels.signs={show(s){
  if(!current){select(s.training?1:0);$("ai_scene").value=s.scene;$("ai_mode").value=s.mode;}
  current=s;
  showInput(s);
  $("ai_demo").hidden=!s.demo||tab===1||tab===3;
  $("ai_summary").textContent=s.training?"กำลังฝึก รถจะหยุดอยู่กับที่":(s.classic&&s.classic!=="none"?"Classic อ่านได้ "+words[s.classic]:"Classic ยังไม่พบป้าย")+" / "+(s.preview?"ทดสอบช่อง "+s.preview:"เลือกโมเดลเพื่อทดสอบ AI");
  const counts=names.map(name=>s.counts[name]);
  const goal=s.demo?5:30;
  scoreRows.forEach(({bar,n,b},i)=>{
    b.lastChild.textContent=counts[i]+" / "+goal;b.setAttribute("aria-pressed",names[i]===label);
    const v=s.scores[i]||0;bar.value=v;n.textContent=Math.round(v*100)+"%";
  });
  $("ai_total").max=goal*6;$("ai_total").value=counts.reduce((a,n)=>a+Math.min(goal,n),0);
  $("ai_library").textContent="คลังภาพ ("+counts.reduce((a,n)=>a+n,0)+" ภาพ)";
  $("ai_snap").textContent="ถ่ายภาพ "+words[label];
  $("ai_count").textContent="อย่างน้อยกลุ่มละ "+s.minimum+" ภาพ รวมตอนนี้ "+counts.reduce((a,n)=>a+n,0)+" ภาพ";
  $("ai_engine").textContent=(s.demo?"จำลองด้วยภาพย่อ เก็บชั่วคราว":"ResNet18 บนรถ")+" · กันภาพช่วงท้ายของแต่ละกลุ่มไว้ตรวจผลประมาณ 20%";
  for(const b of steps)b.disabled=sending||(s.training&&b!==steps[1]);
  for(const id of ["ai_snap","ai_burst","ai_library","ai_epochs","ai_rate","ai_slot","ai_augment","ai_scene"])$(id).disabled=s.training||busy;
  $("ai_train").disabled=s.training||busy||choosing||s.releasing||!!s.trainIssue||(s.aiStage>0&&s.aiStage<4)||Math.min(...counts)<s.minimum;
  $("ai_stop").disabled=!s.training;
  const p=s.progress;
  trainingProgress(s,Math.min(...counts)>=s.minimum);
  const scale=Math.max(1,...s.history.map(r=>r.loss));
  for(const k of ["loss","accuracy"])$("ai_"+k).setAttribute("points",s.history.map((r,i)=>(4+292*i/Math.max(1,p.epochs-1))+","+(92-88*r[k]/(k==="loss"?scale:1))).join(" "));
  const key=JSON.stringify([s.models,s.preview]);
  if(key!==choices){
    showMatrix(s.models[s.preview]);
    choices=key;$("ai_models").replaceChildren();
    for(const [i,m] of Object.entries(s.models)){
      const b=document.createElement("button");b.textContent=(s.preview===Number(i)?"เลือกแล้ว ":"")+"ช่อง "+i+" · "+m.count+" ภาพ · "+methodName(m.method)+" · แม่นยำ "+Math.round(m.accuracy*100)+"% จาก "+m.validation+" ภาพ";
      b.dataset.tip=studioTips.ai_models;b.onclick=()=>chooseModel(Number(i));$("ai_models").append(b);
    }
  }
  const waiting=showPreparation(s);
  const top=Math.max(...s.scores);
  $("ai_read").hidden=!!(waiting||s.aiError||s.aiIssue);
  $("ai_read").textContent=!s.scores.length?"ฝึกหรือเลือกโมเดลก่อน":!s.inputPreview?.found?"ยังไม่พบกรอบป้าย":top*100<s.threshold?"ยังไม่แน่ใจ":"AI อ่านได้ "+words[names[s.scores.indexOf(top)]];
  for(const name of ["balance","extent"]){
    adjust("ai_"+name,s[name]);$("ai_"+name+"Text").textContent=(s[name]/100).toFixed(2);
  }
  adjust("ai_threshold",s.threshold);adjust("ai_votes",s.votes);
  $("ai_pct").textContent=s.threshold+"%";$("ai_voteText").textContent=s.votes+" จาก "+(2*s.votes-1)+" ภาพ";
  if(!sending&&$("ai_delivery").dataset.state==="ok"&&currentApplied!==JSON.stringify([s.mode,s.activeSlot,s.appliedThreshold,s.appliedVotes]))delivery("","");
  $("ai_current").textContent="ใช้อยู่ "+s.mode.toUpperCase()+(s.activeSlot?" ช่อง "+s.activeSlot+" ขั้นต่ำ "+s.appliedThreshold+"%":"")+" ยืนยัน "+s.appliedVotes+" ภาพ";
}};
select(0);
"""
