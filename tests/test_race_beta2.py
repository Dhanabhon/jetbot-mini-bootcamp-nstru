"""Regression cases for the classroom course and camera decisions."""
from unittest.mock import Mock

import pytest

from jetbot_nstru import fsm
from jetbot_nstru.app.core import Context
from jetbot_nstru.app.studio import RacePanel, Workshop
from jetbot_nstru.line import detect_line, lane_heading
from studio_demo import Course, DemoRace, draw_sign
from test_app import line_frame
from test_race import FakeKey
from test_race_course import make_panel, LANE

PRESETS = [(.22, .12, .23, .025), (.31, .16, .29, .035),
           (.4, .18, .33, .04), (.45, .25, .6, .05)]


@pytest.mark.parametrize("task", ["nstru", "full"])
@pytest.mark.parametrize("fps", [5, 8, 10, 15, 20, 30])
@pytest.mark.parametrize("preset", PRESETS)
@pytest.mark.parametrize("classroom", [False, True])
def test_demo_route(tmp_path, task, fps, preset, classroom):
    maximum, minimum, kp, kd = preset
    ctx = Context(dict(max_speed=maximum, min_speed=minimum, kp=kp, kd=kd), battery=lambda: 12.)
    panel = DemoRace(ctx, key=False, log_path=str(tmp_path/"runs.csv"))
    if classroom:
        Workshop([panel], ctx)
    panel.handle("/set", {"practice": task})
    course = Course(task)
    panel.handle("/start", {})
    for i in range(40*fps):
        t = .15+i/fps
        _, motors = panel.step(course.frame(t), t, fps)
        if motors:
            assert max(map(abs, motors)) <= maximum + 1e-6
        course.advance(motors, 1/fps)
        if not panel.running:
            break
    assert panel.run_state.mode == fsm.DONE and motors is None
    assert [text for _, event, text in panel.events if event == "GO"] == [
        "ตรงไป", "LEFT", "ตรงไป", "RIGHT", "ตรงไป", "PARKING"]
    assert any(event == "STOP_WAIT" for _, event, _ in panel.events) == (task == "full")
    assert (tmp_path/"runs.csv").exists() == (task == "full" and not classroom)


def test_missing_p_never_moves_over_terminal_bar(tmp_path):
    panel, _ = make_panel(tmp_path, "full")
    tee = line_frame()
    tee[:174] = 225
    tee[174:195] = 18
    for i in range(3):
        assert panel.step(tee, .3+i*.05, 20)[1] is None
    assert panel.paused and not panel.state()["bonus"]["parked"]
    assert "CHECK P" in [detail for _, _, detail in panel.events]
    panel.handle("/stop", {})


def test_green_must_persist_and_not_be_at_edge(tmp_path):
    panel, _ = make_panel(tmp_path, "full")
    sign = line_frame()
    draw_sign(sign, "left", 0)
    for i in range(4):
        _, motors = panel.step(sign, .3+i*.05, 20)
        assert max(motors) <= .23
    assert panel.run_state.pending == "LEFT"
    green = line_frame()
    green[190:226, 2:24] = (0, 210, 0)
    for i in range(6):
        panel.step(green, .5+i*.05, 20)
    assert panel.run_state.mode == fsm.FOLLOW
    green = line_frame()
    green[182:200] = 24  # A green patch alone no longer authorises a junction.
    green[175:221, 100:133] = (0, 210, 0)
    panel.step(green, .85, 20)
    panel.step(line_frame(), .9, 20)
    for i in range(2):
        panel.step(green, 1+i*.05, 20)
        assert panel.run_state.mode == fsm.FOLLOW
    panel.step(green, 1.10, 20)
    assert panel.run_state.mode == fsm.THINK
    assert panel.step(green, 1.45, 20)[1] is None
    panel.step(green, 1.7, 20)
    assert panel.run_state.mode == fsm.CROSS and panel.run_state.after_cross == "LEFT"


def test_turn_ignores_broken_or_angled_lanes():
    frame = line_frame()
    assert lane_heading(detect_line(frame)) == 0
    frame[170:204] = 225
    assert lane_heading(detect_line(frame)) is None
    state = fsm.MissionState(mode=fsm.TURN_LEFT, departed=True)
    for i in range(6):
        state, _ = fsm.step(state, LANE._replace(heading=.16), .5+.05*i)
    assert state.mode == fsm.TURN_LEFT and not state.count


def test_readiness_blocks_stale_image_bad_model_motor_and_key(tmp_path):
    now = [1.]
    ctx = Context({}, battery=lambda:10.8, clock=lambda:now[0])
    panel = RacePanel(ctx, key=FakeKey(), log_path=str(tmp_path/"race.csv"))
    with pytest.raises(ValueError, match="กล้อง"):
        panel.handle("/start", {})
    panel.step(line_frame(), 1, 7)
    assert not panel.state()["can_arm"]
    ctx.robot = Mock()
    assert panel.state()["can_arm"]
    assert sum(level == "warn" for _, _, level in panel.state()["checks"]) >= 2
    now[0] += 2
    assert not panel.state()["can_arm"]
    panel.detector = Mock(side_effect=RuntimeError("model missing"))
    assert panel.step(line_frame(), 3, 20)[1] is None
    assert not panel.state()["can_arm"]
    panel.key = Mock()
    panel.key.pressed.side_effect = OSError()
    assert panel.step(line_frame(), 3.05, 20)[1] is None
    assert panel.key_fault


def test_review_is_bounded_and_requires_stopped_run(tmp_path):
    panel, _ = make_panel(tmp_path, "full")
    for i in range(32):
        panel.review.inspect(line_frame(), panel, [(0., "READ", "LEFT")], LANE, panel.run_state)
    assert len(panel.review.photos) == 24
    assert not panel.state()["photos"]
    with pytest.raises(ValueError):
        panel.handle("/photo", {"number":32})
    panel.handle("/stop", {})
    assert "jpeg" not in str(panel.state())
    with pytest.raises(ValueError):
        panel.handle("/photo", {"number":1})
    assert panel.handle("/photo", {"number":32})["jpeg"].startswith("/9j/")
    panel._clear()
    assert not panel.state()["photos"]
