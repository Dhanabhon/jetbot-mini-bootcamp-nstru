"""Camera-to-wheel checks for the two cues at a Studio junction."""
import pytest

from jetbot_nstru import fsm
from jetbot_nstru.line import detect_line, through_cross
from studio_demo import Course
from test_app import BLANK, line_frame
from test_race_beta6 import start
from test_race_beta8 import sign_frame


def road(green=True, cross=True):
    frame = line_frame()
    if cross:
        frame[177:197] = 24
    if green:
        frame[165:218, 99:132] = (0, 210, 0)
    return frame


def read(panel, label="left"):
    for i in range(4):
        panel.step(sign_frame(label), .25+i*.05, 20)
    assert panel.run_state.pending == label.upper()


@pytest.mark.parametrize("label", ["left", "right", "parking", "stop"])
@pytest.mark.parametrize("green,cross", [(True, False), (False, True), (False, False)])
def test_one_cue_never_commits_a_junction(tmp_path, label, green, cross):
    panel, _ = start(tmp_path)
    read(panel, label)
    for i in range(40):
        _, motors = panel.step(road(green, cross), .45+i*.05, 20)
        assert motors is None or min(motors) >= 0
    assert not panel.junctions
    assert not any(event in (fsm.THINK, fsm.STOP_WAIT, fsm.CROSS) for _, event, _ in panel.events)
    if green:
        assert panel.paused and "เส้นตัด" in panel.state()["failure"]


@pytest.mark.parametrize("fps", [5, 10, 20, 30])
def test_single_flash_slows_but_does_not_latch_or_consume_sign(tmp_path, fps):
    panel, _ = start(tmp_path)
    read(panel)
    _, motors = panel.step(road(cross=False), .45, fps)
    assert 0 < max(motors) <= panel.cfg.approach_speed
    for i in range(1, 2*fps):
        assert panel.step(line_frame(), .45+i/fps, fps)[1] is not None
    assert panel.running and panel.run_state.pending == "LEFT" and not panel.junctions
    for i in range(3):
        panel.step(road(), 2.45+i/fps, fps)
    assert panel.run_state.mode == fsm.THINK


@pytest.mark.parametrize("first", ["cross", "green"])
def test_two_cues_in_separate_frames(tmp_path, first):
    panel, _ = start(tmp_path)
    read(panel, "right")
    images = [road(cross=False)]*3
    images.insert(0 if first == "cross" else 3, road(green=False))
    for i, frame in enumerate(images):
        _, motors = panel.step(frame, .45+i*.05, 20)
        assert not panel.junctions
    assert panel.run_state.mode == fsm.THINK and motors is None
    panel.step(road(), .85, 20)
    panel.step(road(), 1.11, 20)
    assert panel.junctions == ["RIGHT"]


@pytest.mark.parametrize("first", ["cross", "green"])
def test_stale_cues_cannot_be_combined(tmp_path, first):
    panel, _ = start(tmp_path)
    read(panel)
    a, b = road(green=False), road(cross=False)
    if first == "green":
        a, b = b, a
    for i, frame in enumerate([a]*3+[line_frame()]*11+[b]*4):
        panel.step(frame, .45+.05*i, 20)
    assert panel.run_state.mode == fsm.FOLLOW and not panel.junctions


@pytest.mark.parametrize("kind", ["tee", "bar", "solid", "broken"])
def test_reject_false_crosses(tmp_path, kind):
    panel, _ = start(tmp_path)
    read(panel)
    frame = road()
    if kind in ("tee", "bar"):
        frame[:177, 140:180] = 225
    if kind == "bar":
        frame[197:, 140:180] = 225
    if kind == "solid":
        frame[135:232, 135:] = 24
    if kind == "broken":
        frame[197:214, 140:180] = 225
    assert not through_cross(detect_line(frame))
    for i in range(40):
        panel.step(frame, .45+i*.05, 20)
    assert not panel.junctions and panel.paused


@pytest.mark.parametrize("lost_count", [1, 2, 3])
@pytest.mark.parametrize("fps", [5, 20])
def test_think_waits_stationary_for_two_clear_frames(tmp_path, lost_count, fps):
    panel, _ = start(tmp_path)
    read(panel, "right")
    for i in range(3):
        panel.step(road(), .45+i*.05, 20)
    assert panel.run_state.mode == fsm.THINK
    now = .55
    for i in range(lost_count):
        now += 1/fps
        assert panel.step(BLANK, now, fps)[1] is None
        assert panel.running and panel.run_state.pending == "RIGHT"
    now += 1/fps
    assert panel.step(road(), now, fps)[1] is None
    assert not panel.junctions
    for _ in range(12):
        now += 1/fps
        panel.step(road(), now, fps)
        if panel.junctions:
            break
    assert panel.junctions == ["RIGHT"]


@pytest.mark.parametrize("flicker", [True, False])
def test_no_endless_or_blind_think(tmp_path, flicker):
    panel, _ = start(tmp_path)
    read(panel)
    for i in range(3):
        panel.step(road(), .45+i*.05, 20)
    for i in range(32):
        frame = road() if flicker and i % 2 else BLANK
        assert panel.step(frame, .60+i*.05, 20)[1] is None
    assert panel.paused and not panel.junctions


@pytest.mark.parametrize("roi", [.3, .35, .45, .55, .7, .8, .9])
@pytest.mark.parametrize("fps", [5, 20])
def test_steering_crop_does_not_hide_junctions_or_parking(tmp_path, roi, fps):
    panel, _ = start(tmp_path)
    panel.ctx.line = panel.ctx.line._replace(roi_top=roi)
    panel.cfg = panel.cfg._replace(green_confirm=5, green_trigger=.60)
    course = Course("full")
    for i in range(45*fps):
        now = .25+i/fps
        _, motors = panel.step(course.frame(now), now, fps)
        course.advance(motors, 1/fps)
        if not panel.running:
            break
    assert panel.run_state.mode == fsm.DONE and motors is None
    assert panel.junctions == ["ตรงไป", "LEFT", "ตรงไป", "RIGHT", "STOP", "PARKING"]


def test_dark_patch_after_lost_road_does_not_count_as_recovery(tmp_path):
    panel, _ = start(tmp_path)
    read(panel)
    for i in range(3):
        panel.step(road(), .45+i*.05, 20)
    panel.step(BLANK, .6, 20)
    dark = BLANK.copy()
    dark[140:230] = 24
    for i in range(20):
        assert panel.step(dark, .65+i*.05, 20)[1] is None
    assert panel.paused and not panel.junctions


def test_no_conflicting_sign_during_think_recovery(tmp_path):
    panel, _ = start(tmp_path)
    read(panel)
    for i in range(3):
        panel.step(road(), .45+i*.05, 20)
    panel.step(BLANK, .6, 20)
    for i in range(6):
        assert panel.step(sign_frame("right"), .65+i*.05, 20)[1] is None
    assert panel.paused and "ขัดกัน" in panel.state()["failure"] and not panel.junctions
