"""Race day panel: KEY1 starts the robot's clock, pauses it for a re-placement and clears it; tuning stays in the browser."""
import csv
import importlib.util
import os

from jetbot_nstru.app.core import HEARTBEAT_TIMEOUT, App, build_page
from jetbot_nstru.app.pid import PidPanel
from jetbot_nstru.app.race import KEY_HOLD, RACE_PANELS, KeyPresses, RacePanel

from test_app import BLANK, ROOT, line_frame, make_ctx


class FakeKey:
    def __init__(self):
        self.down = False

    def pressed(self):
        return self.down


def press(panel, key, now, frame=None):
    """Hold KEY1 for three frames, then let go, like a real press at 30 FPS."""
    frame = line_frame() if frame is None else frame
    key.down = True
    for i in range(3):
        panel.step(frame, now + i * 0.03, 30.0)
    key.down = False
    return panel.step(frame, now + 0.1, 30.0)


def hold(panel, key, now, frame=None):
    """Keep KEY1 down a little longer than KEY_HOLD, then let go."""
    frame = line_frame() if frame is None else frame
    key.down = True
    steps = int(KEY_HOLD / 0.1) + 2
    for i in range(steps):
        panel.step(frame, now + i * 0.1, 30.0)
    key.down = False
    return panel.step(frame, now + steps * 0.1, 30.0)


def make_race(tmp_path, key=None):
    ctx, clock = make_ctx({"reference_voltage": 12.0})
    beeps = []
    ctx._beep = lambda: beeps.append(clock.now) or True
    key = FakeKey() if key is None else key
    return RacePanel(ctx, key=key, log_path=str(tmp_path / "race_log.csv")), ctx, clock, key, beeps


def test_key_presses_fire_on_release_ignore_bounce_and_report_a_hold_once():
    presses = KeyPresses(debounce=0.5, hold=2.0)
    levels = [(False, 0.0), (True, 0.1), (True, 0.13), (False, 0.2), (True, 0.25), (False, 0.3), (True, 0.7), (False, 0.8)]
    assert [presses.update(down, now) for down, now in levels] == [None, None, None, "press", None, None, None, "press"]
    levels = [(True, 5.0), (True, 6.0), (True, 7.1), (True, 8.0), (False, 9.0)]
    assert [presses.update(down, now) for down, now in levels] == [None, None, "hold", None, None]  # no press after a hold


def test_key1_starts_the_clock_then_pauses_the_robot_while_the_clock_runs_on(tmp_path):
    panel, ctx, clock, key, beeps = make_race(tmp_path)
    assert panel.step(line_frame(), clock.now, 30.0)[1] is None  # waits for KEY1
    assert "กด KEY1" in panel.state()["key"]
    press(panel, key, clock.now)
    state = panel.state()
    assert state["running"] is True and ctx.oled_text == "GO" and len(beeps) == 1
    assert panel.step(line_frame(), clock.now + 2.0, 30.0)[1] is not None
    assert panel.state()["elapsed"] >= 1.8  # timed from the press
    assert press(panel, key, clock.now + 3.0)[1] is None
    state = panel.state()
    assert state["running"] is False and state["paused"] is True and state["replacements"] == 1
    assert ctx.oled_text == "PAUSE 1" and len(beeps) == 2
    assert panel.step(line_frame(), clock.now + 6.0, 30.0)[1] is None  # still stopped
    assert panel.state()["elapsed"] >= 5.8  # but the clock kept going
    assert not os.path.exists(str(tmp_path / "race_log.csv"))  # the run is not over


def test_key1_resumes_on_the_same_clock_and_forgets_the_sign_read_before(tmp_path):
    panel, ctx, clock, key, _ = make_race(tmp_path)
    press(panel, key, clock.now)
    panel.run_state = panel.run_state._replace(pending="LEFT")
    press(panel, key, clock.now + 2.0)
    assert press(panel, key, clock.now + 5.0)[1] is not None
    state = panel.state()
    assert state["running"] is True and state["paused"] is False and state["pending"] is None
    assert state["elapsed"] >= 4.9 and state["replacements"] == 1 and ctx.oled_text == "GO"


def test_a_parked_run_shows_its_time_and_only_a_hold_clears_it(tmp_path):
    panel, ctx, clock, key, _ = make_race(tmp_path)
    press(panel, key, clock.now)
    panel.step(line_frame(), clock.now + 12.0, 30.0)
    with panel._lock:  # what the FSM does on DONE
        panel.events.append((11.9, "DONE", "PARKED"))
        panel._finish("จบภารกิจ", finished=True)
    panel.step(line_frame(), clock.now + 12.1, 30.0)
    assert ctx.oled_text == "11.9 s" and panel.state()["result"]["bonus"] == 3.0
    press(panel, key, clock.now + 20.0)  # a stray press must not wipe the time
    assert panel.state()["running"] is False and ctx.oled_text == "11.9 s" and "กดค้าง" in panel.state()["key"]
    hold(panel, key, clock.now + 30.0)
    state = panel.state()
    assert state["running"] is False and state["result"] is None and state["elapsed"] == 0.0 and ctx.oled_text == "READY"
    press(panel, key, clock.now + 40.0)
    assert panel.state()["running"] is True


def test_a_hold_during_a_run_logs_it_as_not_finished_and_clears_the_clock(tmp_path):
    panel, ctx, clock, key, _ = make_race(tmp_path)
    press(panel, key, clock.now)
    hold(panel, key, clock.now + 3.0)
    state = panel.state()
    assert state["running"] is False and state["paused"] is False and state["elapsed"] == 0.0
    with open(str(tmp_path / "race_log.csv")) as handle:
        rows = list(csv.DictReader(handle))
    assert len(rows) == 1 and rows[0]["finished"] == "False"


def test_a_key1_run_has_no_time_limit(tmp_path):
    panel, ctx, clock, key, _ = make_race(tmp_path)
    press(panel, key, clock.now)
    assert panel.step(line_frame(), clock.now + 200.0, 30.0)[1] is not None


def test_a_key1_run_keeps_going_without_the_browser(tmp_path):
    panel, ctx, clock, key, _ = make_race(tmp_path)
    app = App([panel, PidPanel(ctx)], ctx, clock=clock)
    clock.now += HEARTBEAT_TIMEOUT + 5  # nobody has the page open
    press(app, key, clock.now)
    clock.now += 1.0
    assert app.step(line_frame(), clock.now, 30.0)[1] is not None
    press(app, key, clock.now + 0.5)
    assert app.step(line_frame(), clock.now + 1.0, 30.0)[1] is None


def test_a_run_started_from_the_page_still_stops_when_the_page_goes_quiet(tmp_path):
    panel, ctx, clock, key, _ = make_race(tmp_path)
    app = App([panel, PidPanel(ctx)], ctx, clock=clock)
    app.handle("/mission/start", {})
    assert app.step(line_frame(), clock.now, 30.0)[1] is not None
    clock.now += HEARTBEAT_TIMEOUT + 0.1
    assert app.step(line_frame(), clock.now, 30.0)[1] is None
    assert panel.state()["running"] is False


def test_the_other_safety_stops_still_end_a_key1_run(tmp_path):
    panel, ctx, clock, key, _ = make_race(tmp_path)
    press(panel, key, clock.now)
    panel.halt("หยุดแล้ว")  # Space or Stop on the page
    assert panel.state()["running"] is False
    press(panel, key, clock.now + 1.0, frame=BLANK)  # starts again, but there is no line
    assert panel.step(BLANK, clock.now + 4.0, 30.0)[1] is None
    state = panel.state()
    assert "ไม่เห็นเส้น" in state["message"] and state["paused"] is True  # waits to be re-placed, clock running


def test_without_a_key_the_page_start_button_still_works(tmp_path):
    ctx, clock = make_ctx()
    panel = RacePanel(ctx, key=False, log_path=str(tmp_path / "log.csv"))
    assert "ไม่พบปุ่ม KEY1" in panel.state()["key"]
    assert panel.handle("/start", {})["running"] is True


def test_race_page_and_script(tmp_path):
    ctx, _ = make_ctx()
    panels = [cls(ctx, key=False) if cls is RacePanel else cls(ctx) for cls in RACE_PANELS]
    page = build_page("วันแข่ง", panels).decode("utf-8")
    assert panels[0].name == "mission" and 'id="mission_key"' in page  # first tab, so KEY1 works with no page open
    spec = importlib.util.spec_from_file_location("jetbot_race", os.path.join(ROOT, "jetbot_race.py"))
    spec.loader.exec_module(importlib.util.module_from_spec(spec))  # imports cleanly without a robot
