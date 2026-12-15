"""KEY1, consecutive signs and end-of-parking camera regressions."""
import pytest

from jetbot_nstru import fsm
from studio_demo import Course, draw_sign
from test_app import BLANK, line_frame
from test_race import press
from test_race_beta6 import start
from test_race_beta7 import approach


def sign_frame(label):
    frame = line_frame()
    draw_sign(frame, label, 0.)
    return frame


@pytest.mark.parametrize("held_frames", [1, 4, 45])
def test_fault_discards_press_until_a_fresh_down_edge(tmp_path, held_frames):
    panel, key = start(tmp_path)
    now = approach(panel, .25, 23)
    for _ in range(2):
        panel.step(line_frame(), now, 20)
        now += .05
    course = Course("full")
    course.distance = .50
    key.down = True
    for _ in range(held_frames):
        assert panel.step(course.frame(now), now, 20)[1] is None
        now += .05
    key.down = False
    assert panel.step(line_frame(), now, 20)[1] is None
    assert panel.paused and panel.replacements == 1
    assert all(event != "RESUME" for _, event, _ in panel.events)
    press(panel, key, now+1)
    assert panel.running and not panel.paused


@pytest.mark.parametrize("label", ["left", "right", "stop", "parking"])
@pytest.mark.parametrize("frames", [4, 6])
def test_visible_sign_immediately_after_cross(tmp_path, label, frames):
    panel, _ = start(tmp_path)
    now = approach(panel, .25, 23)
    assert panel.run_state.locked
    for i in range(frames):
        panel.step(sign_frame(label), now, 20)
        now += .05
    assert panel.run_state.pending == label.upper()
    approach(panel, now)
    if label == "stop":
        assert panel.run_state.mode == fsm.STOP_WAIT
    else:
        assert panel.junctions[-1] == label.upper()


def test_same_sign_in_view_cannot_be_reused(tmp_path):
    panel, _ = start(tmp_path)
    panel.run_state = fsm.MissionState(mode=fsm.CROSS, entered_at=.2, pending="STOP")
    panel.passed_sign.consume("STOP", None)
    for i in range(20):
        panel.step(sign_frame("stop"), .25+i*.05, 20)
    assert panel.run_state.mode == fsm.FOLLOW and not panel.run_state.pending
    for i in range(3):
        panel.step(line_frame(), 1.25+i*.05, 20)
    for i in range(4):
        panel.step(sign_frame("stop"), 1.40+i*.05, 20)
    assert panel.run_state.pending == "STOP"


def test_resume_on_same_green_and_next_distinct_marker(tmp_path):
    panel, key = start(tmp_path)
    now = approach(panel, .25, 23)
    course = Course("full")
    course.distance = .58
    frame = course.frame(now)
    press(panel, key, now, frame)
    press(panel, key, now+1., frame)
    for i in range(15):
        panel.step(frame, now+1.15+i*.05, 20)
    assert panel.running and len(panel.junctions) == 1 and panel.run_state.locked
    for i in range(6):
        panel.step(line_frame(), now+1.9+i*.05, 20)
    approach(panel, now+2.2)
    assert len(panel.junctions) == 2


@pytest.mark.parametrize("reread", [True, False])
def test_paused_sign_expiry_warns_and_requires_confirmation(tmp_path, reread):
    panel, key = start(tmp_path)
    for i in range(4):
        panel.step(sign_frame("stop"), .25+i*.05, 20)
    press(panel, key, .8)
    panel.step(line_frame(), 8., 20)
    assert "STOP" in panel.state()["key"] and "หมดอายุ" in panel.state()["key"]
    press(panel, key, 9.)
    if reread:
        for i in range(4):
            panel.step(sign_frame("stop"), 9.15+i*.05, 20)
    approach(panel, 9.4)
    assert not panel.junctions
    if reread:
        assert panel.run_state.mode == fsm.STOP_WAIT
    else:
        assert panel.paused and "STOP" in panel.state()["failure"]


@pytest.mark.parametrize("dt,expected", [(.04, fsm.FAILED), (.05, fsm.DONE), (.20, fsm.DONE)])
def test_line_loss_relative_to_parking_deadline(tmp_path, dt, expected):
    panel, _ = start(tmp_path, "park")
    panel.cfg = panel.cfg._replace(park_offset=.05)
    course = Course("park")
    for i in range(50):
        now = .25+i*.20
        _, motors = panel.step(course.frame(now), now, 5)
        if panel.run_state.mode == fsm.PARK_OFFSET:
            break
        course.advance(motors, .20)
    assert panel.motor_stop_at == now+.05
    assert panel.step(BLANK, now+dt, 5)[1] is None
    assert panel.run_state.mode == expected
