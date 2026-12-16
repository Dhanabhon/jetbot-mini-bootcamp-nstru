"""Thai lighting guide and optional instructor controls."""
CONTROLS = """
<style>
section[data-panel=camera]{gap:13px;line-height:1.5}
#cam_reading{border-left:4px solid currentColor;padding-left:12px;color:var(--warning)}
#cam_reading[data-level=ok],#cam_checks [data-level=ok],#cam_note{color:var(--ok)}
#cam_reading[data-level=bad]{color:var(--bad-text)}
#cam_title{font-size:21px}
#cam_advice{color:var(--text);font-size:15px}
#cam_scale{position:relative;background:linear-gradient(90deg,var(--bad-text),var(--warning) 46%,var(--ok) 51% 90%,var(--bad-text) 98%);height:6px;border-radius:6px;margin:7px 4px}
#cam_marker{position:absolute;top:-5px;width:5px;height:16px;transform:translateX(-50%);background:var(--text);box-shadow:0 0 0 2px var(--bg);border-radius:2px}
.cam_pair,#cam_checks div{display:flex;justify-content:space-between;align-items:center;gap:6px}
#cam_checks{font-size:14px;display:grid;grid-template-columns:1fr;gap:5px}
#cam_checks b{color:var(--muted);font-weight:500}
#cam_checks [data-level=warn],#cam_warning{color:var(--warning)}
#cam_note:empty,#cam_warning:empty,#cam_lockrow[hidden],#cam_extras [hidden]{display:none}
#cam_extras{border-top:1px solid var(--line);padding-top:10px;font-size:14px}
#cam_extras summary{cursor:pointer;color:var(--muted)}
#cam_extras label{margin:10px 0;grid-template-columns:1fr 100px;align-items:center}
#cam_extras input{box-sizing:border-box;width:100%;background:var(--bg);color:var(--text);padding:7px;border-radius:6px;border:1px solid var(--outline)}
#cam_extras input[type=password]{grid-column:1/-1}
</style>
<h2>ตรวจแสงที่สนามก่อนถ่ายป้าย</h2>
<div id="cam_reading" role="status"><strong id="cam_title">กำลังตรวจแสง</strong><div id="cam_advice">วางรถให้นิ่งบนสนาม</div></div>
<div><div id="cam_scale"><i id="cam_marker" hidden></i></div>
<div class="cam_pair hint"><span>มืด</span><span>แสงในภาพ</span><span>สว่าง</span></div></div>
<label><span class="cam_pair">ปรับความสว่าง <b id="cam_value">0.0 EV</b></span>
<input id="cam_ev" type="range" min="-15" max="15" step="1" value="0"></label>
<div class="row2"><button id="cam_auto">ปรับอัตโนมัติ</button><button id="cam_save" class="go" disabled>บันทึกค่ากล้อง</button></div>
<label class="cam_pair" id="cam_lockrow" hidden><span>ล็อกแสงและสีของกล้อง</span><input type="checkbox" id="cam_lock"></label>
<div class="cam_pair"><span id="cam_mode" class="hint"></span><button id="cam_reset">คืนค่าเริ่มต้น</button></div>
<div id="cam_note" role="status"></div><div id="cam_warning"></div>
<h3>กล้องเห็นอะไรบ้าง</h3>
<div id="cam_checks"></div>
<p class="hint">ลองวางป้ายทีละใบในภาพ ถ้าไม่มีป้ายหรือจุดเขียวก็ตรวจแสงได้</p>
<details id="cam_extras"><summary>รายละเอียดภาพและการตั้งค่าวิทยากร</summary>
<p id="cam_stats"></p>
<label>ความต่างของแสง (%)<input id="cam_contrast" type="number" min="75" max="125"></label>
<label>ความสดของสี (%)<input id="cam_saturation" type="number" min="70" max="130"></label>
<label hidden>กำลังขยาย (0 อัตโนมัติ)<input id="cam_gain" type="number" min="0" max="8"></label>
<label hidden>เวลารับแสง (ms · 0 อัตโนมัติ)<input id="cam_ms" type="number" min="0" max="30"></label>
<label hidden>โหมดสมดุลสีขาว (0 ค่าเดิม)<input id="cam_wb" type="number" min="0" max="9"></label>
<label>รหัสวิทยากร<input autocomplete="off" type="password" id="cam_password" maxlength="128"></label>
<button id="cam_apply">ทดลองค่าและปลดล็อกแสง</button>
</details>
"""

SCRIPT = """
const fields={contrast:null,saturation:null,gain:"gainrange",ms:"exposuretimerange",wb:"wbmode"};
const rows={track:"เส้นดำ",green:"จุดเขียว",blue:"ป้ายสีน้ำเงิน",red:"ป้ายสีแดง",arrow:"ลูกศรสีขาว"};
for(const [key,label] of Object.entries(rows)){
  const row=document.createElement("div"),value=document.createElement("b");
  row.textContent=label;value.id="cam_"+key;row.append(value);$("cam_checks").append(row);
}
const ev=$("cam_ev"), lock=$("cam_lock"), advanced=$("cam_extras");
let sending=false, queued=null, edited=false, latest=null;
function displayEV(){const v=Number(ev.value)/10;$("cam_value").textContent=(v>0?"+":"")+v.toFixed(1)+" EV";}
function enable(){
  $("cam_save").disabled=sending||!latest||latest.adjusting||latest.status[0]!=="ok";
  for(const key of ["auto","apply","reset","lock"])$("cam_"+key).disabled=sending||!!latest?.adjusting;
  ev.disabled=!!latest?.adjusting;
}
async function send(action,data={}){
  if(sending){if(action==="adjust")queued=data;return;}
  sending=true;enable();
  try{
    const s=await post("/camera/"+action,data);
    if(active==="camera"){
      edited=false;
      if(action==="advanced")advanced.open=false;
      if(!queued){sending=false;say("");show(s);}
    }
  }catch(e){say(e.message,"bad");queued=null;}
  finally{
    sending=false;
    const next=queued;queued=null;
    if(next&&active==="camera"&&!offline)send("adjust",next);
    else enable();
  }
}
ev.oninput=()=>{displayEV();send("adjust",{ev:Number(ev.value)});};
lock.onchange=()=>send("adjust",{ev:Number(ev.value),lock:lock.checked});
for(const key of ["auto","save","reset"])$("cam_"+key).onclick=()=>send(key);
advanced.oninput=()=>{edited=true;};
advanced.ontoggle=()=>{if(!advanced.open){$("cam_password").value="";edited=false;}};
$("cam_apply").onclick=()=>{
  const data={password:$("cam_password").value};$("cam_password").value="";
  for(const k of Object.keys(fields)){
    const input=$("cam_"+k);
    if(!input.parentElement.hidden)data[k]=input.valueAsNumber;
  }
  send("advanced",data);
};
panels.camera={offline(){
  queued=null;
  $("cam_password").value="";
  advanced.open=false;
},show(s){
  latest=s;enable();
  if(sending)return;
  const [level,title,hint]=s.status;
  $("cam_reading").dataset.level=level;
  $("cam_title").textContent=title;$("cam_advice").textContent=hint;
  ev.value=s.values.ev;displayEV();lock.checked=s.values.lock&&!s.adjusting;
  const supported=s.props.includes("aelock")&&s.props.includes("awblock");
  $("cam_lockrow").hidden=!supported;
  $("cam_mode").textContent=supported?(lock.checked?"ล็อกแสงและสีแล้ว":"ปลดล็อกแสงและสี"):"ปรับภาพด้วยซอฟต์แวร์ · ล็อกกล้องไม่ได้";
  $("cam_note").textContent=s.note;
  $("cam_note").style.color=s.note==="บันทึกค่ากล้องแล้ว"?"var(--ok)":"var(--muted)";
  $("cam_warning").textContent=s.warning;
  for(const [key,prop] of Object.entries(fields)){
    const input=$("cam_"+key);input.parentElement.hidden=!!prop&&!s.props.includes(prop);
    if(!edited)input.value=s.values[key];
  }
  const m=s.metrics;
  $("cam_marker").hidden=m.light==null;
  if(m.light!=null){
    $("cam_marker").style.left=(m.light*100/255)+"%";
    $("cam_stats").textContent="แสง "+m.light+"/255 · ความต่าง "+m.contrast+" · สว่างล้น "+Math.round(100*m.glare)+"% · มืดสนิท "+Math.round(100*m.dark)+"% · ความคม "+m.sharp;
  }
  for(const k of Object.keys(rows)){
    const value=s.checks[k], node=$("cam_"+k);
    node.dataset.level=value==null?"":value?"ok":"warn";
    node.textContent=value==null?"○ ยังไม่ได้ตรวจ":value?"✓ เห็นชัด":k==="track"?"! ลองปรับเส้น":k==="arrow"?"! ยังไม่ชัด":"! ขยับใกล้อีกนิด";
  }
}};
"""
