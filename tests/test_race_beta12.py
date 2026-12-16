"""Beta 12 regressions at the camera-to-motor boundary."""
import math

import cv2
import pytest

from jetbot_nstru import fsm
from test_app import BLANK, line_frame
from test_race_beta10 import read, road, start


@pytest.mark.parametrize("label", ["left", "right", "parking", "stop"])
@pytest.mark.parametrize("kind", ["dark", "bar", "blank", "tee"])
def test_no_blind_departure(tmp_path, label, kind):
    panel, _ = start(tmp_path)
    read(panel, label)
    for i in range(3):
        panel.step(road(), .45+i*.05, 20)
    assert panel.run_state.mode == fsm.THINK
    image = BLANK.copy()
    if kind == "dark":
        image[:] = 0
    elif kind == "bar":
        image[175:195] = 24
    elif kind == "tee":
        image = road()
        image[:180] = 226
    for i in range(1, 102):
        frame = road() if label == "stop" and i <= 15 else image
        assert panel.step(frame, .55+i*.05, 20)[1] is None
        if panel.paused:
            break
    assert panel.paused and not panel.junctions


@pytest.mark.parametrize("fps", [5, 10, 20])
@pytest.mark.parametrize("side", [-1, 1])
@pytest.mark.parametrize("dy", [0, 12])
def test_oblique_marker_leads_centre(tmp_path, fps, side, dy):
    panel, _ = start(tmp_path)
    read(panel, "right")
    x = 160 + 20*side
    slope = math.tan(math.radians(15*side))
    y = 68.
    for i in range(fps*5):
        frame = BLANK.copy()
        frame[:, x-10:x+11] = 24
        cv2.line(frame, (0, round(y-x*slope)), (319, round(y+(319-x)*slope)), (24,)*3, 18)
        gx, gy = x+55*side, round(y+55*side*slope+dy)
        cv2.rectangle(frame, (gx-16, gy-25), (gx+16, gy+25), (0, 210, 0), -1)
        previous = panel.run_state.mode
        _, motors = panel.step(frame, .45+i/fps, fps)
        if panel.junctions or panel.paused:
            break
        if previous == fsm.FOLLOW and panel.run_state.mode == fsm.THINK:
            assert panel.monitor["cross"]
        if motors:
            y += max(0, sum(motors))/2/fps*660
    assert panel.junctions == ["RIGHT"]


@pytest.mark.parametrize("fps", [5, 10, 20])
def test_align_recovers_without_moving_blind(tmp_path, fps):
    from studio_demo import Course
    panel, _ = start(tmp_path)
    course = Course("full")
    dropped = False
    for i in range(50*fps):
        now = .25+i/fps
        drop = not dropped and panel.run_state.mode == fsm.ALIGN
        _, motors = panel.step(BLANK if drop else course.frame(now), now, fps)
        if drop:
            assert motors is None
            dropped = True
        course.advance(motors, 1/fps)
        if not panel.running:
            break
    assert dropped and panel.run_state.mode == fsm.DONE and motors is None
    assert panel.junctions == ["ตรงไป", "LEFT", "ตรงไป", "RIGHT", "STOP", "PARKING"]


@pytest.mark.parametrize("side", ["LEFT", "RIGHT"])
def test_failed_alignment_resumes_on_exit(tmp_path, side):
    panel, _ = start(tmp_path)
    panel.junctions.append(side)
    panel.run_state = fsm.MissionState(mode=fsm.ALIGN, after_cross=side, entered_at=.25)
    for i in range(32):
        assert panel.step(BLANK, .25+i*.05, 20)[1] is None
        if panel.paused:
            break
    assert panel.paused and "ทางออก" in panel.message
    panel._resume(2.)
    assert panel.run_state.locked
    for i in range(6):
        panel.step(road(), 2.+i*.05, 20)
    assert panel.junctions == [side] and panel.run_state.mode == fsm.FOLLOW


def test_rate_limit_uses_history_even_if_hud_stays_fast(tmp_path):
    panel, _ = start(tmp_path)
    panel.cfg = panel.cfg._replace(approach_speed=.35)
    panel.step(line_frame(), .25, 20)
    panel.step(line_frame(), .45, 20)
    _, motors = panel.step(road(cross=False), .50, 20)
    assert panel.monitor["fps"] == 20 and 0 < max(motors) <= .20 + 1e-6


def test_stop_recovers_after_two_good_images(tmp_path):
    panel, _ = start(tmp_path)
    panel.run_state = fsm.MissionState(mode=fsm.STOP_WAIT, entered_at=.25)
    now = .25 + panel.cfg.stop_time
    assert panel.step(BLANK, now, 20)[1] is None
    assert panel.step(road(), now+.05, 20)[1] is None
    assert min(panel.step(road(), now+.1, 20)[1]) > 0
    assert panel.junctions == ["STOP"]


def test_latency_does_not_extend_previous_motion_or_parking_offset():
    from studio_demo import DriveTimeline, Course
    course = Course("full")
    drive = DriveTimeline()
    drive.apply(course, (.25, .25), 1., 1.05)
    drive.advance(course, 1.10)
    drive.apply(course, None, 1.10, 1.15)
    assert course.distance == pytest.approx(.025)
    drive.apply(course, (.25, .25), 2., 2.01, 2.05)
    drive.advance(course, 2.4)
    assert course.distance == pytest.approx(.035)
    drive.apply(course, (.25, .25), 3., 3.31)
    drive.advance(course, 3.5)
    assert course.distance == pytest.approx(.035)
