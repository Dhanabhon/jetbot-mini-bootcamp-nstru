"""Regression scenarios for Beta 7 using the same camera and key stubs as Beta 6."""
from unittest.mock import Mock

import numpy as np
import pytest

from jetbot_nstru import fsm
from jetbot_nstru.app.core import Context
from jetbot_nstru.app.motor_guard import MotorGuard
from jetbot_nstru.app.race_support import readiness
from jetbot_nstru.app.studio import RacePanel, Teacher, Tuning, Workshop
from jetbot_nstru.app.teacher import ml
from studio_demo import Course, draw_sign
from test_app import BLANK, line_frame
from test_race import FakeKey, press
from test_race_beta6 import start


def approach(panel, now, frames=18):
    course = Course("full")
    for i in range(frames):
        course.distance = .50 + .015*min(i, 5)
        panel.step(course.frame(now), now, 20)
        now += .05
    return now


@pytest.mark.parametrize("sign", ["left", "right", "stop", "parking"])
def test_confirmation_on_lost_frame_survives_search_and_alignment(tmp_path, sign):
    panel, _ = start(tmp_path)
    for i in range(4):
        frame = BLANK.copy() if i == 3 else np.roll(line_frame(), 45, axis=1)
        draw_sign(frame, sign, 0.)
        panel.step(frame, .25+.05*i, 20)
    state = panel.state()
    assert state["mode"] == fsm.SEARCH and state["pending"] == sign.upper()
    assert state["monitor"]["ttl"] == 7.
    for i in range(6):
        panel.step(line_frame(), .45+.05*i, 20)
    assert panel.run_state.mode == fsm.FOLLOW and panel.run_state.pending == sign.upper()
    approach(panel, .75)
    if sign == "stop":
        assert panel.run_state.mode == fsm.STOP_WAIT
    else:
        assert panel.junctions == [sign.upper()]


@pytest.mark.parametrize("mode", [fsm.SEARCH, fsm.ALIGN])
def test_recovery_never_uses_expired_or_conflicting_sign(mode):
    state = fsm.MissionState(mode=mode, pending="LEFT", pending_until=.4)
    lane = fsm.Observation(True, 0., .1, None, None)
    for now, sign, reason in [(.4, None, "SIGN TIME"), (.2, "RIGHT", "SIGN CONFLICT")]:
        end, cmd = fsm.step(state, lane._replace(sign=sign), now)
        assert end.mode == fsm.FAILED and cmd.kind == "stop" and cmd.display == reason


@pytest.mark.parametrize("clear", [2, 3, 6])
def test_close_markers_and_ambiguous_gap(tmp_path, clear):
    panel, key = start(tmp_path)
    now = approach(panel, .25, 23)
    assert panel.run_state.locked
    for _ in range(clear):
        panel.step(line_frame(), now, 20)
        now += .05
    now = approach(panel, now)
    if clear == 2:
        assert panel.paused and "แยก" in panel.state()["failure"]
        assert panel.state()["monitor"]["wheels"] == [0, 0]
        press(panel, key, now)
        assert panel.running and not panel.state()["failure"]
    else:
        assert len(panel.junctions) == 2


def test_rejected_ai_guess_without_box_does_not_throttle(tmp_path):
    ctx = Context(dict(max_speed=.35, motor_calibration=dict(left=26, right=26, launch=26)),
                  robot=Mock(), battery=lambda: 12.)
    key = FakeKey()
    panel = RacePanel(ctx, key=key, log_path=str(tmp_path/"runs.csv"))
    teacher = Teacher(ctx, tmp_path, True)
    app = Workshop([panel, Tuning(ctx), teacher], ctx)
    teacher.models[1] = {}
    teacher.mode, teacher.active = "ai", 1
    panel.detector = teacher.detect
    teacher.predict = lambda frame, slot: np.array([.25 if name.lower() == "left"
                                                   else .75/(len(ml.NAMES)-1) for name in ml.NAMES])
    app.step(line_frame(), 0, 20)
    app.handle("/mission/start", {})
    press(panel, key, .1)
    _, motors = panel.step(line_frame(), .25, 20)
    assert panel.monitor["reason"] and not panel.monitor["candidate"]
    assert min(motors) > .33
    frame = line_frame()
    draw_sign(frame, "left", 0.)
    _, motors = panel.step(frame, .30, 20)
    assert panel.monitor["candidate"] and max(motors) <= panel.cfg.sign_speed


def test_all_power_stages_checked_without_changing_tuning(tmp_path):
    panel, _ = start(tmp_path)
    panel.driving.values.update(left=20, right=20, launch=26, pivot=30)
    panel.settings.update(cross_speed=.25, turn_speed=.28)
    saved = panel.settings.copy()
    warnings = {name for name, _, level in readiness(panel) if level == "warn"}
    assert {"อ่านป้าย", "เข้าจุดเขียว", "ข้ามแยก", "เข้าจอด", "จัดแนว"} <= warnings
    assert saved == panel.settings


def test_parking_stops_between_frames_without_tripping_guard(tmp_path):
    panel, _ = start(tmp_path, "park")
    panel.cfg = panel.cfg._replace(park_offset=.05)
    course = Course("park")
    robot = Mock()
    guard = MotorGuard(robot, clock=lambda: now)
    for i in range(50):
        now = .25+i*.2
        _, motors = panel.step(course.frame(now), now, 5)
        if panel.run_state.mode == fsm.PARK_OFFSET:
            break
        course.advance(motors, .2)
    assert motors and panel.motor_stop_at == pytest.approx(now+.05)
    guard.apply(motors, now+.3, panel.motor_stop_at)
    now += .051
    guard.check()
    robot.stop.assert_called_once()
    assert not guard.tripped
    guard.apply(motors, now+.3, panel.motor_stop_at)
    assert robot.set_motors.call_count == 1
    now += .149
    panel.step(course.frame(now), now, 5)
    assert panel.run_state.mode == fsm.DONE and panel.motor_stop_at is None


def test_long_parking_pulse_cannot_extend_camera_watchdog():
    now = 0.
    guard = MotorGuard(Mock(), clock=lambda: now)
    guard.apply((.15, .15), .30, .35)
    now = .31
    guard.check()
    assert guard.tripped
    guard.robot.stop.assert_called_once()


def test_conflicting_camera_votes_while_searching_stop_the_car(tmp_path):
    panel, _ = start(tmp_path)
    for i in range(8):
        frame = np.roll(line_frame(), 45, axis=1) if i < 3 else BLANK.copy()
        draw_sign(frame, "left" if i < 4 else "right", 0.)
        _, motors = panel.step(frame, .25+.05*i, 20)
    assert panel.paused and motors is None
    assert "ขัดกัน" in panel.state()["failure"]
