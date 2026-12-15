"""Regression tests through the Studio controller, simulated camera and physical-key stub."""
from unittest.mock import Mock

import numpy as np
import pytest

from jetbot_nstru import fsm
from jetbot_nstru.app.core import Context
from jetbot_nstru.app.studio import RacePanel, Workshop
from studio_demo import Course
from test_app import BLANK, line_frame
from test_race import FakeKey, press


def start(tmp_path, task="full", pivot=26, turn=.35):
    key = FakeKey()
    ctx = Context(dict(max_speed=.35, motor_calibration={"pivot": pivot}),
                  robot=Mock(), battery=lambda: 12.)
    panel = RacePanel(ctx, key=key, log_path=str(tmp_path/"runs.csv"))
    app = Workshop([panel], ctx)
    app.handle("/mission/set", dict(practice=task, turn_speed=turn))
    app.step(line_frame(), 0., 20)
    app.handle("/mission/start", {})
    press(panel, key, .1)
    return panel, key


def lose_and_recover(panel):
    frames = [np.roll(line_frame(), 45, axis=1)] + [BLANK]*7 + [line_frame()]*4
    for i, frame in enumerate(frames):
        panel.step(frame, .25 + .05*i, 20)
    assert [event for _, event, _ in panel.events][1:4] == ["SEARCH", "ALIGN", "FOLLOW"]


def test_green_immediately_after_recovery_is_not_suppressed(tmp_path):
    panel, _ = start(tmp_path)
    lose_and_recover(panel)
    course = Course("full")
    for i in range(6):
        course.distance = .50 + .015*i
        _, motors = panel.step(course.frame(.85+i*.05), .85+i*.05, 20)
    assert panel.run_state.mode == fsm.THINK and motors is None


@pytest.mark.parametrize("task", ["left", "right"])
def test_recovery_is_not_a_practice_turn(tmp_path, task):
    panel, _ = start(tmp_path, task)
    lose_and_recover(panel)
    assert panel.running and not panel.junctions
    course = Course(task)
    for i in range(200):
        now = .85 + i*.05
        _, motors = panel.step(course.frame(now), now, 20)
        course.advance(motors, .05)
        if not panel.running:
            break
    assert panel.junctions == [task.upper()]
    assert [event for _, event, _ in panel.events][-4:] == ["TURN_"+task.upper(), "ALIGN", "FOLLOW", "FINISH"]
    assert panel.run_state.locked and motors is None


def test_resume_during_confirmed_parking_crossing(tmp_path):
    panel, key = start(tmp_path)
    course = Course("full")
    for i in range(700):
        now = .25 + i*.05
        _, motors = panel.step(course.frame(now), now, 20)
        course.advance(motors, .05)
        if panel.run_state.mode == fsm.CROSS and panel.run_state.after_cross == "PARKING":
            break
    assert panel.run_state.after_cross == "PARKING"
    press(panel, key, now+.01)
    assert panel.paused and panel.run_state.mode == fsm.CROSS
    press(panel, key, now+1.)
    assert panel.run_state.mode == fsm.PARK_APPROACH
    lane = Course("park")
    for i in range(90):
        t = now+1.15+i*.05
        _, motors = panel.step(lane.frame(t), t, 20)
        lane.advance(motors, .05)
        if not panel.running:
            break
    assert panel.run_state.mode == fsm.DONE and motors is None
    assert panel.replacements == 1 and panel.junctions.count("PARKING") == 1


@pytest.mark.parametrize("direction", [-1, 1])
def test_alignment_respects_calibrated_pivot_and_still_times_out(tmp_path, direction):
    panel, _ = start(tmp_path)
    side = np.roll(line_frame(), direction*40, axis=1)
    for i, frame in enumerate([side]+[BLANK]*7+[side]*2):
        _, motors = panel.step(frame, .25+i*.05, 20)
    assert panel.run_state.mode == fsm.ALIGN
    assert motors == (direction*.26, -direction*.26)
    assert panel.step(side, 2.2, 20)[1] is None and panel.paused


def test_no_pivot_above_turn_limit(tmp_path):
    panel, _ = start(tmp_path, turn=.20)
    panel.run_state = fsm.MissionState(mode=fsm.ALIGN, after_cross="LEFT", entered_at=.3)
    _, motors = panel.step(np.roll(line_frame(), 40, axis=1), .4, 20)
    assert motors is None and panel.paused


def test_pause_before_parking_commit_does_not_arm_parking(tmp_path):
    panel, _ = start(tmp_path)
    panel.run_state = fsm.MissionState(mode=fsm.THINK, pending="PARKING")
    panel._pause("test")
    panel._resume(1.)
    assert not panel.parking and panel.run_state.mode == fsm.FOLLOW


def test_turn_alignment_uses_calibration_but_never_completes_opposite_task(tmp_path):
    panel, _ = start(tmp_path, "left")
    panel.run_state = fsm.MissionState(mode=fsm.TURN_RIGHT, departed=True, entered_at=.2)
    panel.step(line_frame(), .7, 20)
    assert panel.run_state.mode == fsm.ALIGN
    assert panel.step(np.roll(line_frame(), 40, axis=1), .75, 20)[1] == (.26, -.26)
    for i in range(3):
        panel.step(line_frame(), .8+i*.05, 20)
    assert panel.run_state.mode == fsm.FOLLOW and panel.running
