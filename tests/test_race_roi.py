"""Studio race overlays must explain the existing control decision, not change it."""
from unittest.mock import patch

import cv2
import numpy as np
import pytest

from jetbot_nstru import viz
from jetbot_nstru.app import mission
from jetbot_nstru.line import detect_line
from test_race_beta6 import start


def sloped_lane():
    frame = np.full((240, 320, 3), 220, np.uint8)
    cv2.line(frame, (221, 100), (156, 239), (24, 24, 24), 18)
    return frame


@pytest.mark.parametrize("marker,source", [(False, "steering"), (True, "junction")])
def test_selected_centroid_and_label_follow_actual_pid_input(tmp_path, marker, source):
    panel, _ = start(tmp_path)
    panel.ctx.line = panel.ctx.line._replace(roi_top=.80)
    frame = sloped_lane()
    if marker:
        frame[140:170, 108:138] = (0, 200, 0)
    original = frame.copy()
    tuned = detect_line(frame, panel.ctx.line)
    standard = detect_line(frame, panel.ctx.line._replace(roi_top=.55))
    assert tuned.cx != standard.cx
    expected = standard if marker else tuned
    with patch.object(panel.pid, "update", wraps=panel.pid.update) as update, \
            patch.object(mission, "draw_overlay", wraps=viz.draw_overlay) as draw, \
            patch.object(viz, "_label", wraps=viz._label) as label:
        image, _ = panel.step(frame, .25, 20)
    assert update.call_args[0][0] == expected.error
    state = draw.call_args[0][1]
    assert (state.cx, state.cy, state.line_roi) == (expected.cx, expected.cy, expected.roi_box)
    assert any(call[0][1] == "err {:+d}".format(expected.cx-160) for call in label.call_args_list)
    assert panel.state()["monitor"]["roi"] == dict(steering=.8, junction=.55, source=source,
                                                  found=True, pid=True, line_only=False)
    assert panel.ctx.line.roi_top == .8
    assert np.array_equal(frame, original)
    assert tuple(image[expected.cy, expected.cx]) == viz.CENTROID_COLOR
    assert tuple(image[192, 108]) == viz.STEERING_COLOR
    assert tuple(image[132, 108]) == viz.JUNCTION_COLOR
    assert tuple(image[132, 121]) == tuple(frame[132, 121])


def test_lost_tuned_crop_never_shows_the_other_centroid(tmp_path):
    panel, _ = start(tmp_path)
    panel.ctx.line = panel.ctx.line._replace(roi_top=.8)
    frame = sloped_lane()
    panel.step(frame, .25, 20)
    assert panel.monitor["roi"]["pid"]
    frame[192:] = 220
    assert detect_line(frame).found
    with patch.object(viz, "_label", wraps=viz._label) as label:
        _, motors = panel.step(frame, .30, 20)
    texts = [call[0][1] for call in label.call_args_list]
    assert "LINE LOST" in texts and not any(text.startswith("err ") for text in texts)
    assert motors is None
    roi = panel.monitor["roi"]
    assert roi["source"] == "steering" and not roi["found"] and not roi["pid"]


def test_equal_boxes_keep_both_colours_and_one_detection(tmp_path):
    panel, _ = start(tmp_path)
    with patch.object(mission, "detect_line", wraps=detect_line) as detect:
        image, _ = panel.step(sloped_lane(), .25, 20)
    assert detect.call_count == 1
    assert panel.monitor["roi"]["source"] == "shared"
    assert tuple(image[132, 108]) == viz.JUNCTION_COLOR
    assert tuple(image[132, 121]) == viz.STEERING_COLOR


def test_line_only_practice_has_no_standard_detection(tmp_path):
    panel, _ = start(tmp_path, task="line")
    panel.ctx.line = panel.ctx.line._replace(roi_top=.35)
    with patch.object(mission, "detect_line", wraps=detect_line) as detect:
        image, _ = panel.step(sloped_lane(), .25, 20)
    assert detect.call_count == 1 and detect.call_args[0][1].roi_top == .35
    assert panel.monitor["roi"]["line_only"]
    assert panel.monitor["roi"]["source"] == "steering"
    assert tuple(image[84, 108]) == viz.STEERING_COLOR


def test_failed_vision_clears_previous_frame_indicator(tmp_path):
    panel, _ = start(tmp_path)
    frame = sloped_lane()
    panel.step(frame, .25, 20)
    previous = panel.state()["monitor"]
    assert previous["roi"]["pid"]
    with patch.object(mission, "observe", side_effect=RuntimeError):
        picture, motors = panel.step(frame, .30, 20)
    assert picture is frame and motors is None
    assert "roi" not in panel.state()["monitor"]
    assert "roi" in previous
