"""Beta 9 camera sequences for sign reuse, green braking and junction timing."""
import pytest

from jetbot_nstru import fsm
from jetbot_nstru.app.race_support import PassedSign, readiness
from jetbot_nstru.signs import Detection
from studio_demo import Course, draw_sign
from test_app import line_frame
from test_race_beta6 import start
from test_race_beta7 import approach
from test_race_beta8 import sign_frame


@pytest.mark.parametrize("gap", [0, 1, 2, 3])
def test_stop_dropout_and_second_stop(tmp_path, gap):
    panel, _ = start(tmp_path)
    now = .25
    for _ in range(6):
        panel.step(sign_frame("stop"), now, 20)
        now += .05
    course = Course("full")
    for i in range(120):
        course.distance = .50+.015*min(i, 5)
        frame = course.frame(now)
        draw_sign(frame, "stop", 0.)
        panel.step(frame, now, 20)
        now += .05
        if panel.run_state.locked:
            break
    assert panel.junctions == ["STOP"]
    for i in range(15):
        panel.step(line_frame() if 2 <= i < 2+gap else sign_frame("stop"), now, 20)
        now += .05
    approach(panel, now)
    if gap < 3:
        assert panel.junctions == ["STOP", "ตรงไป"]
    else:
        assert panel.run_state.mode == fsm.STOP_WAIT


@pytest.mark.parametrize("box,repeated", [
    ((52, 30, 64, 64), True), ((40, 30, 25, 25), True),
    ((210, 30, 64, 64), True), ((210, 30, 25, 25), False)])
def test_geometry_after_brief_gap(box, repeated):
    passed = PassedSign()
    passed.consume("STOP", Detection("STOP", 1., (40, 30, 64, 64)))
    passed.repeated(None)
    assert passed.repeated(Detection("STOP", 1., box)) is repeated


@pytest.mark.parametrize("label", ["left", "right"])
def test_sign_waits_for_confirmed_green_then_crosses_before_pivot(tmp_path, label):
    panel, _ = start(tmp_path)
    for i in range(4):
        panel.step(sign_frame(label), .25+i*.05, 20)
    assert panel.run_state.pending == label.upper()
    cross = line_frame()
    cross[180:199] = 24
    distant = cross.copy()
    distant[146:181, 99:132] = (0, 210, 0)
    for i, frame in enumerate([line_frame()]*20+[cross]*3+[distant]*5):
        _, motors = panel.step(frame, .45+i*.05, 20)
        assert panel.run_state.mode == fsm.FOLLOW
        assert panel.run_state.pending == label.upper() and not panel.junctions
        assert motors and min(motors) > 0
    assert panel.marker.count >= panel.cfg.green_confirm
    near = cross.copy()
    near[177:222, 99:132] = (0, 210, 0)
    assert panel.step(near, 1.85, 20)[1] is None
    assert panel.run_state.mode == fsm.THINK
    assert min(panel.step(near, 2.36, 20)[1]) > 0
    assert panel.run_state.mode == fsm.CROSS
    assert panel.step(line_frame(), 2.72, 20)[1][0] * (1 if label == "right" else -1) > 0
    assert panel.run_state.mode == "TURN_"+label.upper()


def test_slow_camera_warns_and_completes_five_vote_course(tmp_path):
    panel, _ = start(tmp_path)
    panel.cfg = panel.cfg._replace(green_confirm=5)
    panel.settings["green_confirm"] = 5
    course = Course("full")
    for i in range(220):
        now = .25+i*.2
        _, motors = panel.step(course.frame(now), now, 5)
        if i == 0:
            assert any(name == "จุดเขียว" and level == "warn" for name, _, level in readiness(panel))
        if panel.marker.waiting is not None:
            assert motors is None
        course.advance(motors, .2)
        if not panel.running:
            break
    assert any(event == "WAIT GREEN" for _, event, _ in panel.events)
    assert panel.run_state.mode == fsm.DONE
    assert panel.junctions == ["ตรงไป", "LEFT", "ตรงไป", "RIGHT", "STOP", "PARKING"]


def test_missing_green_after_braking_cannot_restart_motion(tmp_path):
    panel, _ = start(tmp_path)
    near = line_frame()
    near[182:200] = 24
    near[177:222, 99:132] = (0, 210, 0)
    for i in range(11):
        assert panel.step(near if i < 2 else line_frame(), .25+i*.2, 5)[1] is None
    assert panel.paused and "จุดเขียว" in panel.state()["failure"] and not panel.junctions
