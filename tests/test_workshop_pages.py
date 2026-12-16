"""Render both full workshop pages without hardware or a running web server."""
import json
from pathlib import Path
from unittest.mock import Mock

import pytest
from jetbot_nstru.app import Context
from jetbot_nstru.app import studio, live
from studio_demo import DemoRace


@pytest.mark.parametrize("demo", [False, True])
def test_workshop_templates(tmp_path, demo):
    ctx = Context({}, robot=Mock())
    panels = [studio.ManualPanel(ctx), studio.TrimPanel(ctx), studio.LinePanel(ctx),
              studio.Tuning(ctx), studio.Teacher(ctx, tmp_path, demo=demo),
              DemoRace(ctx, key=False) if demo else studio.RacePanel(ctx, key=Mock())]
    if not demo:
        panels.append(studio.MaintenancePanel(ctx))
    title = "ทดลอง สนามจำลอง (บันทึกชั่วคราว)" if demo else "JETBOT-05"
    page = studio.studio_page(title, panels, "test", demo).decode()
    assert page.count('id="mission_stop"') == 1
    assert ('const session=' in page) is not demo
    assert ('if(!allowed)return;' in page) is not demo
    assert 'AbortController' in page and 'role="alert"' in page
    for key in ("cross_time", "turn_speed", "cooldown"):
        assert " · " + key in page and 'id="mission_' + key + '"' in page
    app = studio.Workshop(panels, ctx)
    spectator = live.live_routes(app, title, "DEMO" if demo else title)("/live")[1].decode()
    assert ("กล้องจำลอง" in spectator) is demo
    assert "/ping" not in spectator and "POST" not in spectator
    if not demo:
        assert "Robot " + studio.VERSION.replace("-beta.", " Beta ") in page


def test_required_markers_fail_loudly(monkeypatch):
    monkeypatch.setattr(live, "LIVE_PAGE", "ROBOT")
    with pytest.raises(ValueError, match="TITLE"):
        live.build_live_page("Studio", "05")


def test_robot_version_matches_desktop():
    package = Path(__file__).resolve().parents[1] / "desktop/package.json"
    assert studio.VERSION == json.loads(package.read_text())["version"]


def test_ci_is_read_only_and_runs_checks():
    workflow = (Path(__file__).resolve().parents[1] / ".github/workflows/test.yml").read_text()
    for marker in ("main", "pull_request:", "contents: read", "pytest", "tsc --noEmit", "playwright test"):
        assert marker in workflow
    assert "secrets." not in workflow and "release" not in workflow


def test_theme_contrast_and_status_colors():
    import re
    from jetbot_nstru.app.core import PAGE_HEAD
    from jetbot_nstru.app import race_ui

    def colors(css):
        return dict(re.findall(r"--([\w-]+):\s*#([\da-fA-F]{6})", css))

    def luminance(hex_color):
        rgb = [int(hex_color[i:i+2], 16)/255 for i in (0, 2, 4)]
        linear = [v/12.92 if v <= .04045 else ((v+.055)/1.055)**2.4 for v in rgb]
        return sum(a*b for a, b in zip(linear, (.2126, .7152, .0722)))

    def check(fg, bg):
        dark, light = sorted((luminance(fg), luminance(bg)))
        assert (light+.05)/(dark+.05) >= 4.5, (fg, bg)

    desktop = (Path(__file__).resolve().parents[1] / "desktop/src/style.css").read_text()
    pc, robot, projector = map(colors, (desktop, PAGE_HEAD + studio.STYLE, live.LIVE_PAGE))
    for a, b in zip("paper surface ink secondary strong danger accent warning disabled bad-text".split(),
                    "bg panel text muted button-ink bad accent warning disabled bad-text".split()):
        assert pc[a] == robot[b]
    assert [robot[k] for k in ("bad-text", "bad", "warning", "accent")] == [
        "ff8690", "b72f48", "ffcd88", "62eac7"]
    assert pc["team-1"] == "a5e06a"
    for n in range(1, 9):
        check(pc["paper"], pc["team-" + str(n)])
    for fg in ("ink", "secondary", "faint", "accent", "warning", "bad-text"):
        for bg in ("paper", "surface", "hover"):
            check(pc[fg], pc[bg])
    for bg in ("disabled", "danger", "rule"):
        check(pc["ink"], pc[bg])
    check(pc["strong"], pc["accent"])
    assert "opacity:" not in race_ui.CHECKS and "opacity: 0." not in desktop
    assert (projector["accent"], projector["oled-dim"]) == ("17633e", "7fa3aa")
    for fg, bg in (("muted", "bg"), ("muted", "card"), ("accent", "accent-soft"),
                   ("oled-dim", "oled"), ("oled-ink", "oled"), ("warn", "bg")):
        check(projector[fg], projector[bg])
    check(projector["warn"], "f4dcd6")


def test_error_feedback_is_distinct_from_normal_hints():
    from jetbot_nstru.app import core
    assert "function feedback(" in core.PAGE_SCRIPT
    assert ".bad { color:var(--bad-text)" in core.PAGE_HEAD
    for script in (studio.AUTH, studio.Teacher.script, studio.MaintenancePanel.script, studio.RacePanel.script):
        assert ".textContent=e.message" not in script


def test_post_rejects_bad_json_and_preserves_body_abort():
    import shutil
    import subprocess
    from jetbot_nstru.app.core import PAGE_SCRIPT

    if not shutil.which("node"):
        pytest.skip("Node is required to exercise the browser script")
    post = PAGE_SCRIPT[PAGE_SCRIPT.index("async function post("):PAGE_SCRIPT.index("function show(")]
    subprocess.run(["node", "-e", post + """
const linkLoss = {ended:false}, offline = false;
const assert = require("assert").strict;
(async () => {
  let status = 503, error = new SyntaxError("invalid JSON");
  globalThis.fetch = async () => ({status, ok: status === 200, json: async () => { throw error; }});
  const request = () => post("/ping");
  await assert.rejects(request, {message:"503"});
  status = 200;
  await assert.rejects(request, SyntaxError);
  status = 503;
  error = Object.assign(new Error("stopped"), {name:"AbortError"});
  await assert.rejects(request, e => e === error);
})().catch(e => { console.error(e); process.exitCode = 1; });
"""], check=True)
