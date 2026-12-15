"""Shared race instruments for the robot panel and packaged desktop simulator."""

CHECKS = """
<style>
:root{--race-warning:#ffd683}
#race_checks,#race_review{margin:12px 0;border-block:1px solid var(--line);padding:10px 0}
#race_checks summary,#race_review summary{cursor:pointer;font-weight:600}
#race_checks summary:focus-visible,#race_review summary:focus-visible,#race_review button:focus-visible{
  outline:2px solid var(--accent);outline-offset:3px}
#race_checks [data-level=ok]{color:var(--accent)}
#race_checks [data-level=warn]{color:var(--race-warning)}
#race_checks [data-level=bad]{color:var(--text);background:var(--bad);padding:1px 6px;border-radius:4px}
#race_checklist{display:grid;grid-template-columns:auto minmax(0,1fr);gap:5px 10px;margin-top:10px}
#race_checklist b{justify-self:end;text-align:right}
#race_photos{display:grid;grid-template-columns:minmax(0,1fr);gap:4px;max-height:13em;overflow:auto}
#race_photos button{text-align:left;padding:8px 10px;font-size:inherit}
#race_photos button[aria-pressed=true]{box-shadow:inset 4px 0 var(--accent);background:var(--bg);color:var(--accent)}
#race_tips{padding-inline-start:22px;color:var(--race-warning)}
#race_image{display:block;max-width:320px;margin:10px auto;image-rendering:auto}
#race_image[hidden]{display:none}
</style>
<details id="race_checks">
  <summary><span id="race_summary" aria-live="polite">ตรวจความพร้อมก่อนแข่ง</span></summary>
  <div id="race_checklist"></div>
  <p class="hint">ตรวจการเชื่อมต่อโดยไม่หมุนล้อ ตรวจการหมุนจริงในหน้าทดลองขับ</p>
</details>
"""

REVIEW = """
<ul id="race_tips" hidden></ul>
<details id="race_review" hidden>
  <summary>ดูภาพย้อนหลังรอบล่าสุด</summary>
  <p class="hint">เลือกเหตุการณ์เพื่อดูภาพ เก็บสูงสุด 24 ภาพในหน่วยความจำ ล้างเมื่อเริ่มรอบใหม่</p>
  <img id="race_image" hidden alt="ภาพจากกล้องเมื่อเกิดเหตุการณ์ที่เลือก">
  <p id="race_caption" class="hint" aria-live="polite"></p>
  <div id="race_photos"></div>
</details>
"""

SCRIPT = """
let lastReview="", selectedShot=0;
function raceChecks(s) {
  const checks=s.checks||[], box=$("race_checks"), title=$("race_summary");
  box.hidden=!checks.length;
  if(!checks.length)return;
  const bad=checks.filter(r=>r[2]==="bad"), warn=checks.filter(r=>r[2]==="warn");
  const level=bad.length?"bad":warn.length?"warn":"ok";
  if(title.dataset.level!==level){
    title.dataset.level=level;
    box.open=level==="bad";
  }
  const summary=bad.length?"ยังไม่พร้อม ตรวจ "+bad.map(r=>r[0]).join(", "):
    warn.length?"ควรตรวจ "+warn.map(r=>r[0]).join(", "):"ตรวจความพร้อมแล้ว";
  if(title.textContent!==summary)title.textContent=summary;
  const list=$("race_checklist");
  if(list.children.length!==checks.length*2){
    list.replaceChildren();
    for(const row of checks)list.append(document.createElement("span"),document.createElement("b"));
  }
  checks.forEach(([key,value,status],i)=>{
    list.children[i*2].textContent=key;
    const v=list.children[i*2+1];v.dataset.level=status;
    v.textContent=({ok:"✓ ",warn:"! ",bad:"× "})[status]+value;
  });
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
