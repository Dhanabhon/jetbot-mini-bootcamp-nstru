"""Camera-to-motor regression tests. No hardware or network required."""
from unittest.mock import Mock

import numpy as np
import pytest

from jetbot_nstru import fsm
from jetbot_nstru.app.core import Context
from jetbot_nstru.app.studio import RacePanel
from jetbot_nstru.app.teacher import Teacher, ml
from jetbot_nstru.line import detect_line, track_shape
from jetbot_nstru.signs import SignConfig
from studio_demo import Course, draw_sign
from test_race import FakeKey, press
from test_app import BLANK, line_frame

LANE = fsm.Observation(True, 0, .09, None, None)
MARKER = LANE._replace(green_bottom=.95)
TEE = LANE._replace(shape="T", width_ratio=.97)


def test_expired_sign_and_same_frame_confirmation():
    state, _ = fsm.step(fsm.MissionState(), LANE._replace(sign="LEFT"), 0)
    stale, _ = fsm.step(state, MARKER, 3)
    assert stale.after_cross is None
    fresh, _ = fsm.step(state, MARKER._replace(sign="RIGHT"), 3)
    assert fresh.after_cross == "RIGHT"
    blank, cmd = fsm.step(state, MARKER._replace(line_found=False), .2)
    assert blank.mode == fsm.FOLLOW and cmd.kind == "stop"


def test_marker_does_not_repeat_even_after_cooldown():
    state, _ = fsm.step(fsm.MissionState(), MARKER, 0)
    state, _ = fsm.step(state, MARKER, .4)
    state, _ = fsm.step(state, MARKER, 3)
    assert state.locked and state.mode == fsm.FOLLOW
    for i in range(2):
        state, _ = fsm.step(state, LANE, 4+i)
    assert not state.locked


def test_parking_requires_real_stem_and_repeated_tee():
    frame = line_frame()
    frame[174:195] = 18
    assert track_shape(detect_line(frame)) == "cross"
    frame[:174] = 225
    assert track_shape(detect_line(frame)) == "T"
    frame[195:] = 225
    assert track_shape(detect_line(frame)) != "T"
    cfg = fsm.MissionConfig(park_offset=.15)
    state = fsm.MissionState(mode=fsm.PARK_APPROACH)
    for i, obs in enumerate([LANE, TEE, TEE, LANE, TEE, TEE, TEE]):
        state, cmd = fsm.step(state, obs, .1*i, cfg)
        if i < 6:
            assert state.mode == fsm.PARK_APPROACH
    assert state.mode == fsm.PARK_OFFSET
    lost, cmd = fsm.step(state, TEE._replace(line_found=False), .65, cfg)
    assert lost.mode == fsm.FAILED and cmd.kind == "stop"
    done, cmd = fsm.step(state, TEE, .8, cfg)
    assert done.mode == fsm.DONE and cmd.kind == "stop"


def make_panel(tmp_path, task):
    key = FakeKey()
    panel = RacePanel(Context({}, robot=Mock(), battery=lambda: 12.), key=key, log_path=str(tmp_path/"race_log.csv"))
    panel.handle("/set", {"practice": task})
    panel.step(line_frame(), 0, 20)
    assert panel.handle("/start", {})["armed"]
    assert panel.step(line_frame(), 0, 20)[1] is None
    press(panel, key, .1)
    return panel, key


@pytest.mark.parametrize("task", ["full", "cross", "left", "right", "sign", "park", "line"])
def test_generated_camera_to_key1_and_logs(tmp_path, task):
    panel, key = make_panel(tmp_path, task)
    course = Course(task)
    for i in range(500):
        now = .25 + .05*i
        _, motors = panel.step(course.frame(now), now, 20)
        if task == "sign":
            assert motors is None
        course.advance(motors, .05)
        if not panel.running:
            break
    assert motors is None and not panel.paused
    assert panel.events[-1][1] == "FINISH"
    if task != "full":
        assert panel.result is None and not list(tmp_path.glob("*.csv"))
        press(panel, key, 30)
        assert not panel.running
        return
    assert panel.result["finished"]
    assert [text for _, mode, text in panel.events if mode == "GO"] == [
        "ตรงไป", "LEFT", "ตรงไป", "RIGHT", "ตรงไป", "PARKING"]
    assert "STOP_WAIT" in (tmp_path/"race_events.csv").read_text()
    assert len((tmp_path/"race_log.csv").read_text().splitlines()) == 2


def test_turn_timeout_pauses_and_resume_discards_command(tmp_path):
    panel, key = make_panel(tmp_path, "full")
    panel.run_state = fsm.MissionState(mode=fsm.TURN_RIGHT, pending="RIGHT", entered_at=.2)
    assert panel.step(line_frame(), 2.4, 20)[1] is None
    assert panel.paused
    press(panel, key, 3)
    assert panel.running and not panel.run_state.pending


def test_black_field_cannot_drive_forever(tmp_path):
    panel, _ = make_panel(tmp_path, "full")
    frame = np.zeros_like(BLANK)
    panel.step(frame, .4, 20)
    assert panel.step(frame, 1.5, 20)[1] is None and panel.paused


def test_ai_filter_and_hybrid_disagreement(tmp_path):
    teacher = Teacher(Context({}), str(tmp_path), demo=True)
    scores = np.zeros(len(ml.NAMES))
    scores[ml.NAMES.index("left")] = .95
    teacher.predict = lambda frame, slot: scores
    teacher.mode = "ai"
    cfg = SignConfig()
    assert teacher.detect(BLANK, cfg) is None and teacher.reading[2]
    frame = line_frame()
    draw_sign(frame, "right", 0.)
    assert teacher.detect(frame, cfg).label == "LEFT"
    teacher.mode = "hybrid"
    assert teacher.detect(frame, cfg) is None and teacher.reading[2]
    draw_sign(frame, "left", 0.)
    assert teacher.detect(frame, cfg).label == "LEFT"
    teacher.applied_threshold = .99
    assert teacher.detect(frame, cfg) is None and teacher.reading[2]


def test_stop_wait_cannot_restart_on_blank_floor():
    state = fsm.MissionState(mode=fsm.STOP_WAIT)
    state, command = fsm.step(state, LANE._replace(line_found=False), 4)
    assert state.mode == fsm.FAILED and command.kind == "stop"
