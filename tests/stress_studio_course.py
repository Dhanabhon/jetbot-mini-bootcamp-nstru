"""Extended camera matrix. Run explicitly with python -m pytest -q tests/stress_studio_course.py."""
from random import Random
from unittest.mock import Mock

import cv2
import pytest

from jetbot_nstru import fsm
from jetbot_nstru.app.core import Context
from jetbot_nstru.app.studio import RacePanel, Workshop
from studio_demo import Course
from test_app import line_frame
from test_race import FakeKey, press


def complete_course(tmp_path, roi, speed, rate=None, seed=None):
    rng = Random(seed)
    key = FakeKey()
    ctx = Context(dict(roi_top=roi, max_speed=speed, min_speed=min(.2, speed),
                       motor_calibration={"pivot": 22}), robot=Mock(), battery=lambda: 12.)
    panel = RacePanel(ctx, key=key, log_path=str(tmp_path/"runs.csv"))
    app = Workshop([panel], ctx)
    settings = {}
    if seed is not None:
        settings = dict(green_confirm=rng.randint(2, 5), approach_speed=rng.choice([.18, .2, .28, .35]),
                        turn_speed=rng.choice([.23, .35, .52]), green_trigger=rng.choice([.6, .75, .85, .95, .98]))
    app.handle("/mission/set", dict(practice="full", **settings))
    app.step(line_frame(), 0., 20)
    app.handle("/mission/start", {})
    press(panel, key, .1)
    course = Course("full")
    now = .25
    while now < 55. and panel.running:
        fps = rate or rng.choice([5, 6, 8, 10, 15, 20, 24])
        frame = course.frame(now)
        if seed is not None:
            frame = cv2.convertScaleAbs(frame, alpha=rng.uniform(.85, 1.05), beta=rng.randrange(-5, 6))
            if rng.random() < .1:
                frame = cv2.GaussianBlur(frame, (5, 5), 1)
        previous = panel.run_state.mode
        _, motors = panel.step(frame, now, fps)
        if panel.run_state.mode == fsm.THINK:
            assert motors is None
            if previous != fsm.THINK:
                assert panel.monitor["cross"] and panel.monitor["green_frames"] >= panel.cfg.green_confirm
        if motors:
            assert max(map(abs, motors)) <= speed + 1e-6
        course.advance(motors, 1/fps)
        now += 1/fps
    assert panel.run_state.mode == fsm.DONE and motors is None, (settings, panel.events[-5:])
    assert panel.junctions == ["ตรงไป", "LEFT", "ตรงไป", "RIGHT", "STOP", "PARKING"]
    assert panel.replacements == 0


@pytest.mark.parametrize("roi", [.35, .45, .55, .65, .70, .75, .80, .85, .90])
@pytest.mark.parametrize("speed", [.25, .35, .55, 1.])
@pytest.mark.parametrize("rate", [5, 10, 20])
def test_steering_crop_and_power(tmp_path, roi, speed, rate):
    complete_course(tmp_path, roi, speed, rate=rate)


@pytest.mark.parametrize("seed", range(1000, 1100))
def test_jitter_blur_exposure_and_tuning(tmp_path, seed):
    complete_course(tmp_path, .55, .35, seed=seed)
