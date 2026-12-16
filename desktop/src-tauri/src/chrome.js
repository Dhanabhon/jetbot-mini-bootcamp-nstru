window.studioReturnHome = () => location.assign("/_timeout");
window.addEventListener("DOMContentLoaded", () => {
  const bar = document.createElement("div");
  bar.style.cssText =
    "display:flex;gap:10px;align-items:center;background:#091425;color:#8aeed8;padding:9px 20px;position:sticky;top:0;z-index:999;font:600 14px system-ui;user-select:none";
  bar.innerHTML =
    '<span style="flex:1;padding:6px;cursor:move">JetBot Studio　v__DESKTOP_VERSION__</span><button aria-label="สลับโหมดเต็มจอ">⛶</button><button>ปิดหน้านี้ ×</button>';
  bar.querySelector("span").onmousedown = () => location.assign("/_drag");
  const buttons = bar.querySelectorAll("button");
  for (const b of buttons)
    b.style.cssText =
      "background:#203653;color:white;padding:6px 14px;font:inherit;border:none;border-radius:8px;cursor:pointer";
  buttons[0].onclick = () => location.assign("/_grow");
  buttons[1].onclick = () => location.assign("/_close");
  document.body.prepend(bar);
  const link = document.querySelector("a.live");
  if (link) link.removeAttribute("target");
});
