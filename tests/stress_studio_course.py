"""Extended camera matrix. Run explicitly with python -m pytest -q tests/stress_studio_course.py."""
import math
from random import Random
from unittest.mock import Mock

import cv2
import pytest

from jetbot_nstru import fsm
from jetbot_nstru.app.core import Context
from jetbot_nstru.app.studio import RacePanel, Workshop
from studio_demo import CameraRate, Course, DriveTimeline
from test_app import line_frame
from test_race import FakeKey, press


def complete_course(tmp_path, roi, speed, rate=None, seed=None, course=None, latency=0.):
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
    course = course or Course("full")
    now = .25
    clock = CameraRate(now-.05, 20.)
    drive = DriveTimeline()
    while now < 55. and panel.running:
        fps = rate or rng.choice([5, 6, 8, 10, 15, 20, 24])
        drive.advance(course, now)
        frame = course.frame(now)
        if seed is not None:
            frame = cv2.convertScaleAbs(frame, alpha=rng.uniform(.85, 1.05), beta=rng.randrange(-5, 6))
            if rng.random() < .1:
                frame = cv2.GaussianBlur(frame, (5, 5), 1)
        previous = panel.run_state.mode
        _, motors = panel.step(frame, now, clock.sample(now))
        if panel.run_state.mode == fsm.THINK:
            assert motors is None
            if previous != fsm.THINK:
                assert panel.monitor["cross"] and panel.monitor["green_frames"] >= panel.cfg.green_confirm
        if motors:
            assert max(map(abs, motors)) <= speed + 1e-6
        drive.apply(course, motors, now, now+latency, panel.motor_stop_at)
        now += max(1/fps, latency)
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


class AngledCourse(Course):
    """Change the geometry of every bar including the terminal T."""

    def __init__(self, angle, thickness):
        super().__init__("full")
        self.rise = round(math.tan(math.radians(angle))*160)
        self.thickness = thickness

    def _bar(self, frame, y):
        cv2.line(frame, (0, y-self.rise), (319, y+self.rise), (24,)*3, self.thickness)


@pytest.mark.parametrize("angle", [-15, -12, -8, -4, 0, 4, 8, 12, 15])
@pytest.mark.parametrize("thickness", [12, 18, 24])
@pytest.mark.parametrize("fps", [5, 10, 20])
def test_angled_course(tmp_path, angle, thickness, fps):
    complete_course(tmp_path, .55, .35, rate=fps, course=AngledCourse(angle, thickness))


@pytest.mark.parametrize("seed", range(1000, 1120))
def test_angled_course_with_jitter(tmp_path, seed):
    angle = [15, -15, 12, -12, 8, -8, 4, -4][seed % 8]
    thickness = [12, 18, 24][seed % 3]
    roi = [.35, .55, .7, .9][seed//4 % 4]
    complete_course(tmp_path, roi, .35, seed=seed, course=AngledCourse(angle, thickness))


@pytest.mark.parametrize("seed", range(2000, 2300))
def test_independent_power_crop_and_angle(tmp_path, seed):
    rng = Random(seed)
    angle = rng.choice([-15, -13, -10, -6, -3, 3, 6, 10, 13, 15])
    thickness = rng.choice([12, 16, 20, 24])
    roi = rng.choice([.35, .5, .55, .65, .75, .8, .85, .9])
    speed = rng.choice([.25, .35, .55, 1.])
    complete_course(tmp_path, roi, speed, seed=seed, course=AngledCourse(angle, thickness))


@pytest.mark.parametrize("fps", [5, 10, 20])
@pytest.mark.parametrize("latency", [.01, .035, .065])
@pytest.mark.parametrize("angle", [-15, 0, 15])
def test_processing_delay(tmp_path, fps, latency, angle):
    complete_course(tmp_path, .55, .35, rate=fps, latency=latency, course=AngledCourse(angle, 18))


@pytest.mark.parametrize("seed", range(3000, 3300))
def test_delay_with_jitter_and_tuning(tmp_path, seed):
    rng = Random(seed)
    angle = rng.randint(-15, 15)
    thickness = rng.choice([12, 16, 20, 24])
    roi = rng.choice([.35, .5, .55, .65, .75, .8, .85, .9])
    speed = rng.choice([.25, .35, .55, 1.])
    latency = rng.choice([.01, .02, .035])
    complete_course(tmp_path, roi, speed, seed=seed, course=AngledCourse(angle, thickness), latency=latency)
