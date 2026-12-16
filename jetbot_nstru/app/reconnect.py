"""Shared connection-loss screen. The viewer never sends control heartbeats."""
MODAL = """
<style>
#linkDialog{--link-ink:#edf5fc;--link-dim:#bfd2e5;--link-accent:#69ebd1;--link-bg:#13273d;--link-edge:#47617b;
  --link-warn:#ffda91;--link-shade:rgb(2 10 20 / 82%);box-sizing:border-box;width:min(420px,92vw);
  color:var(--link-ink);background:var(--link-bg);border:1px solid var(--link-edge);border-radius:16px;
  font:16px/1.55 system-ui,sans-serif;padding:24px;margin:auto;text-align:left}
#linkDialog::backdrop{background:var(--link-shade)}
#linkDialog h2{color:inherit;font-size:22px;line-height:1.4;margin:0}
#linkDialog p{color:var(--link-dim);margin:10px 0}
#linkDialog .linkCaution{color:var(--link-warn);font-weight:600}
#linkDialog progress{display:block;width:100%;height:10px;accent-color:var(--link-accent)}
#linkDialog [hidden]{display:none}
#linkDialog button{width:100%;padding:10px;margin-top:10px;font:inherit;font-weight:600;
  background:transparent;border:1px solid var(--link-edge);color:var(--link-ink);border-radius:8px;cursor:pointer}
#linkDialog button:focus-visible{outline:2px solid var(--link-accent);outline-offset:2px}
#linkSeconds{font-variant-numeric:tabular-nums;color:var(--link-accent)}
</style>
<dialog id="linkDialog" aria-labelledby="linkTitle" aria-describedby="linkInfo linkSafety">
<h2 id="linkTitle" tabindex="-1" autofocus>ขาดการเชื่อมต่อกับรถ</h2>
<p id="linkInfo">กำลังเชื่อมต่อใหม่อัตโนมัติ ตรวจว่า Wi-Fi ยังเชื่อมกับรถคันเดิม</p>
<progress id="linkWait" max="30" value="30" aria-label="เวลาที่เหลือก่อนกลับหน้าหลัก"></progress>
<p id="linkCountdown">กลับหน้าหลักใน <b id="linkSeconds">30</b> วินาที</p>
<p class="linkCaution" id="linkSafety">รถที่เริ่มแข่งด้วย KEY1 อาจยังวิ่งอยู่ ใช้ KEY1 บนรถเพื่อพัก และรอให้ล้อหยุดก่อนจับรถ</p>
<button id="linkHome">กลับหน้าหลักตอนนี้</button>
</dialog>
"""

SCRIPT = """
const linkLoss=(()=>{
  const el=id=>document.getElementById(id), dialog=el("linkDialog");
  let ended=false, timer=null, deadline=0, epoch=0;
  function home(){
    if(ended)return;
    ended=true;
    clearInterval(timer);
    for(const img of document.querySelectorAll('img[src^="/stream"]')) img.removeAttribute("src");
    if(window.studioReturnHome){window.studioReturnHome();return;}
    // A regular browser cannot load the robot's landing page while its Wi-Fi is down.
    document.querySelectorAll("body > :not(#linkDialog)").forEach(node=>node.hidden=true);
    el("linkTitle").textContent="เชื่อมต่อรถอีกครั้ง";
    el("linkInfo").textContent="หยุดการเชื่อมต่ออัตโนมัติแล้ว ต่อ Wi-Fi รถประจำทีม แล้วกดเชื่อมต่อใหม่";
    el("linkWait").hidden=el("linkCountdown").hidden=true;
    el("linkHome").textContent="เชื่อมต่อใหม่";
    el("linkHome").onclick=()=>location.reload();
    el("linkTitle").focus();
  }
  function tick(){
    const left=deadline-performance.now();
    if(left<=0){home();return;}
    el("linkSeconds").textContent=Math.ceil(left/1000);
    el("linkWait").value=left/1000;
  }
  dialog.oncancel=e=>e.preventDefault();
  el("linkHome").onclick=home;
  return {
    get ended(){return ended;},
    get epoch(){return epoch;},
    open(last){
      if(ended||dialog.open)return;
      epoch++;deadline=last+30000;
      dialog.showModal();el("linkTitle").focus();
      timer=setInterval(tick,250);tick();
    },
    close(){
      if(ended)return;
      clearInterval(timer);
      if(dialog.open)dialog.close();
    },
    expired(last){
      if(!ended&&performance.now()-last>=30000){this.open(last);home();}
      return ended;
    }
  };
})();
"""
