// Shared by the launcher and the robot's embedded control page.
(() => {
  const tip = document.createElement("div");
  tip.id = "studio-help";
  tip.setAttribute("role", "tooltip");
  tip.hidden = true;
  tip.style.cssText = "position:fixed;z-index:9999;max-width:min(290px,calc(100vw - 40px));box-sizing:border-box;padding:9px 13px;border-radius:9px;line-height:1.5;font-size:14px;color:var(--bg,var(--paper));background:var(--text,var(--ink));pointer-events:none;overflow-wrap:anywhere";
  let anchor, timer;
  function hide() {
    clearTimeout(timer);
    tip.hidden = true;
    anchor?.removeAttribute("aria-describedby");
    anchor = null;
  }
  function show(event) {
    const el = event.target.closest?.("[data-tip]");
    if (el === anchor || event.pointerType === "touch") return;
    hide();
    if (!el) return;
    anchor = el;
    timer = setTimeout(() => {
      if (!el.isConnected || !el.getClientRects().length) return hide();
      (el.closest("dialog") || document.body).append(tip);
      tip.textContent = el.dataset.tip;
      tip.hidden = false;
      el.setAttribute("aria-describedby", tip.id);
      const r = el.getBoundingClientRect();
      const x = r.left + (r.width - tip.offsetWidth) / 2;
      tip.style.left = Math.max(8, Math.min(x, innerWidth - tip.offsetWidth - 8)) + "px";
      tip.style.top = (r.top > tip.offsetHeight + 16 ? r.top - tip.offsetHeight - 8 : r.bottom + 8) + "px";
    }, event.type === "focusin" ? 0 : 380);
  }
  document.addEventListener("pointerover", show);
  document.addEventListener("focusin", show);
  document.addEventListener("pointerout", e => {
    if (anchor && !anchor.contains(e.relatedTarget)) hide();
  });
  for (const name of ["focusout", "pointerdown", "scroll", "close"])
    document.addEventListener(name, hide, true);
  window.addEventListener("blur", hide);
  window.addEventListener("resize", hide);
  document.addEventListener("keydown", e => { if (e.key === "Escape") hide(); });
})();
