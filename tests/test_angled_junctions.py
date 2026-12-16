"""Simulated camera checks for oblique intersections and parking."""
import math

import cv2
import pytest

from test_race_beta10 import read, road, start


@pytest.mark.parametrize("angle", [0, 1, 2, 3, 4, 5, 6, 8, 10, 12, 15, -1, -2, -3, -4, -5, -6, -8, -10, -12, -15])
@pytest.mark.parametrize("fps", [5, 10, 20])
def test_oblique_approach(tmp_path, angle, fps):
    panel, _ = start(tmp_path)
    read(panel)
    distance = .38
    rise = round(math.tan(math.radians(angle))*160)
    for i in range(fps*5):
        y = int(180 + (distance-.55)*660)
        frame = road(False, False)
        cv2.line(frame, (0, y-rise), (319, y+rise), (24,)*3, 18)
        cv2.rectangle(frame, (99, y-25), (131, y+25), (0, 210, 0), -1)
        _, motors = panel.step(frame, .45+i/fps, fps)
        if panel.junctions or panel.paused:
            break
        if motors:
            distance += max(0, sum(motors))/2/fps
    assert panel.junctions == ["LEFT"]


@pytest.mark.parametrize("angle", [-15, -10, -6, -4, 0, 4, 6, 10, 15])
@pytest.mark.parametrize("kind", ["tee", "bar", "lane", "no_green"])
def test_no_false_junction(tmp_path, angle, kind):
    panel, _ = start(tmp_path)
    read(panel)
    frame = road(False, False)
    if kind == "tee":
        frame[:187] = 225
    if kind == "bar":
        frame[:] = 225
    rise = round(math.tan(math.radians(angle))*160)
    if kind != "lane":
        cv2.line(frame, (0, 187-rise), (319, 187+rise), (24,)*3, 18)
    if kind != "no_green":
        cv2.rectangle(frame, (99, 162), (131, 212), (0, 210, 0), -1)
    for i in range(40):
        panel.step(frame, .45+i*.05, 20)
    assert not panel.junctions


@pytest.mark.parametrize("angle", [-15, -5, 0, 5, 15])
@pytest.mark.parametrize("tee", [True, False])
def test_rounded_terminal_stem_is_not_an_exit(angle, tee):
    from jetbot_nstru.line import detect_line, through_cross, track_shape

    slope = math.tan(math.radians(angle))
    rise = round(160*slope)
    for y in range(145, 215, 3):
        frame = road(False, False)
        frame[:] = 226
        top = y if tee else 0
        cv2.line(frame, (160-round((239-top)*slope), top), (160, 239), (24,)*3, 21)
        cv2.line(frame, (0, y-rise), (319, y+rise), (24,)*3, 18)
        line = detect_line(frame)
        if tee:
            assert not through_cross(line)
        else:
            assert track_shape(line) != "T"
        if 178 <= y <= 194:
            assert track_shape(line) == ("T" if tee else "cross")
            assert through_cross(line) != tee
