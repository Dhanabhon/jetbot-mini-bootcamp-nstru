"""CPU/GPU integration with bundled weights, synthetic signs and a KEY1 stub."""
import threading
import time
from unittest.mock import Mock

import cv2
import pytest

from jetbot_nstru import fsm, sign_learning as ml
from jetbot_nstru.app.core import Context
from jetbot_nstru.app.ai_encoder import Encoder
from jetbot_nstru.app.studio import RacePanel, Teacher, Tuning, Workshop
from studio_demo import Course
from test_app import line_frame
from test_race import FakeKey, press


@pytest.fixture(scope="module")
def trained_head(tmp_path_factory):
    folder = tmp_path_factory.mktemp("resnet")
    for label in ml.NAMES:
        (folder/label).mkdir()
        for i in range(40):
            course = Course("full")
            course.index = course.route.index(label)
            course.distance = .09 + ((i*13) % 40)*.011
            assert cv2.imwrite(str(folder/label/("%02d.jpg" % i)), course.frame(.23*i))
    features = Encoder()
    result = ml.fit(folder, features, 30, 1.5, True, threading.Event(), lambda _: None)
    print("Synthetic validation", result["accuracy"], "n =", result["validation"])
    try:
        yield features, result
    finally:
        features.release()


@pytest.mark.parametrize("fps", [5, 10, 20])
def test_resnet_race(tmp_path, trained_head, fps):
    ctx = Context(dict(max_speed=.35), robot=Mock(), battery=lambda: 12.)
    key = FakeKey()
    race = RacePanel(ctx, key=key, log_path=str(tmp_path/"race.csv"))
    teacher = Teacher(ctx, tmp_path, False)
    app = Workshop([race, Tuning(ctx), teacher], ctx)
    teacher.features, teacher.models[1] = trained_head
    teacher.handle("/preview", dict(slot=1))
    deadline = time.monotonic()+15
    while not teacher.scores and time.monotonic()<deadline:
        teacher.step(Course("full").frame(0.), ctx.clock(), 20)
        time.sleep(.01)
    assert len(teacher.scores) == 6, teacher.state()
    teacher.handle("/deploy", dict(mode="ai"))
    app.step(line_frame(), 0., 20)
    app.handle("/mission/start", {})
    press(race, key, .1)
    assert race.scored
    course = Course("full")
    for i in range(50*fps):
        now = .25+i/fps
        _, motors = race.step(course.frame(now), now, fps)
        course.advance(motors, 1/fps)
        if not race.running:
            break
    assert race.run_state.mode == fsm.DONE and motors is None, race.events[-5:]
    assert race.junctions == ["ตรงไป", "LEFT", "ตรงไป", "RIGHT", "STOP", "PARKING"]
    assert race.replacements == 0
