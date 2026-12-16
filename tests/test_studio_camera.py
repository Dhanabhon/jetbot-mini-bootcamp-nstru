import sys
import threading
from types import SimpleNamespace
from unittest.mock import Mock

import cv2
import numpy as np
import pytest

from jetbot_nstru.app.camera import CameraPanel, guidance, measure, photo_warning, scene
from jetbot_nstru.app.core import Context
from jetbot_nstru.battery import battery_labels
from jetbot_nstru.hardware import Oled
from jetbot_nstru.studio_camera import configure, LiveCamera
from studio_demo import Track, draw_sign


def field():
    frame = Track().frame()
    draw_sign(frame, "left", 0.)
    cv2.rectangle(frame, (204, 166), (248, 196), (30, 160, 20), -1)
    return frame


def test_calibrate_once_then_share_and_reload():
    clock = [0.]
    save, beep = Mock(), Mock()
    ctx = Context({}, save=save, beep=beep, clock=lambda: clock[0])
    panel = CameraPanel(ctx)
    frame = field()
    assert panel.process(frame, 0., "signs") is frame
    panel.handle("/auto", {})
    with pytest.raises(ValueError):
        panel.handle("/save", {})
    for tick in range(17):
        clock[0] = tick*.25
        result = panel.process(frame, clock[0], "camera")
        if tick < 10:
            assert panel.status[0] != "ok"
    assert panel.status[0] == "ok"
    assert panel.checks == dict(track=True, green=True, blue=True, red=None, arrow=True)
    beep.assert_called_once()
    panel.handle("/save", {})
    save.assert_called_once_with(camera=ctx.params["camera"])
    restored = CameraPanel(Context(ctx.params))
    for tab in ("signs", "line", "pid", "mission"):
        assert np.array_equal(restored.process(frame, 0., tab), result)
    assert restored.warning({"light": 55})
    assert not restored.warning()
    restored.process(frame//3, 1., "mission")
    assert restored.warning()
    restored.handle("/reset", {})
    assert restored.process(frame, 2., "camera") is frame


def test_no_false_ready_when_missing_blurry_clipped_or_interrupted():
    ctx = Context({}, clock=lambda: 0.)
    panel = CameraPanel(ctx)
    dark = np.zeros_like(field())
    assert set(scene(dark, ctx.line).values()) <= {False, None}
    assert guidance(measure(dark))[0] == guidance(measure(255-dark))[0] == "bad"
    assert "สะท้อน" in photo_warning(255-dark, None)
    assert "มืด" in photo_warning(dark, None)
    assert "เบลอ" in photo_warning(cv2.GaussianBlur(field(), (41, 41), 10), None)
    for now in (0., .25, .5, 2., 2.25):
        panel.process(field(), now, "camera")
        assert panel.status[0] != "ok"
    panel.handle("/auto", {})
    panel.halt("lost")
    assert panel.auto_at is None
    for invalid in (True, -16, 16, None, 0.25, "1"):
        with pytest.raises(ValueError):
            panel.handle("/adjust", dict(ev=invalid))
    with pytest.raises(ValueError):
        panel.handle("/advanced", dict(password="", gain=3))
    with pytest.raises(ValueError):
        panel.handle("/adjust", dict(ev=0, lock=True))


def test_camera_restores_after_warmup_and_reverts_unconfirmed_lock():
    props = dict(aelock=False, awblock=False)
    sensor = SimpleNamespace(get_property=props.get, set_property=props.__setitem__)
    device = SimpleNamespace(sensor=sensor, defaults=props.copy())
    panel = CameraPanel(Context(dict(camera=dict(lock=True)), clock=lambda: 0.))
    panel.attach(device)
    panel.process(field(), 1., "manual")
    assert not any(props.values())
    panel.process(field(), 2.1, "manual")
    assert all(props.values())
    panel.handle("/reset", {})
    sensor.set_property = lambda k, v: props.update(aelock=v) if k == "aelock" else None
    with pytest.raises(ValueError):
        configure(device, dict(panel.values, lock=True))
    assert not any(props.values())
    panel.attach(SimpleNamespace())
    broken = CameraPanel(Context(dict(camera=dict(lock=True)), clock=lambda: 0.))
    broken.attach(SimpleNamespace())
    broken.process(field(), 3., "manual")
    assert not broken.values["lock"]


def test_gst_releases_camera_on_missing_frame():
    gst = Mock()
    gst.SECOND = 1000000000
    pipeline = gst.parse_launch.return_value
    pipeline.get_by_name.return_value.emit.return_value = None
    with pytest.raises(RuntimeError):
        LiveCamera(gst)
    pipeline.set_state.assert_called_with(gst.State.NULL)


@pytest.mark.parametrize("volts, expected", [
    (12.6, ("12.60V", "100%")), (13., ("13.00V", "100%")), (11.55, ("11.55V", "50%")),
    (10., ("10.00V", "0%")), (None, ("--.--V", "--%")), (0., ("--.--V", "--%")),
    (float("nan"), ("--.--V", "--%")), (99, ("--.--V", "--%"))])
def test_battery_labels(volts, expected):
    assert battery_labels(volts) == expected


def test_oled_preserves_battery_and_refreshes_even_on_static_finish(monkeypatch):
    pytest.importorskip("PIL")
    lib = Mock()
    display = lib.SSD1306_128_32.return_value
    display.width, display.height = 128, 32
    monkeypatch.setitem(sys.modules, "Adafruit_SSD1306", lib)
    oled = Oled()
    oled.update_battery(12.6)

    def crop(left, right):
        return oled._image.crop((left, 0, right, 32)).tobytes()

    batt = crop(89, 128)
    assert any(batt)
    for event in ("JETBOT-05\nREADY", "PAIR 1234\nKEY1", "CHANGE 1234\nHOLD KEY1 3s",
                  "READY", "READ STRAIGHT", "PAUSE 2", "FAILED", "1234.5 s"):
        oled.show(event)
        assert crop(89, 128) == batt and any(crop(0, 86))
    elapsed = crop(0, 86)
    sampled = threading.Event()

    def read():
        sampled.set()
        return 11.55

    changed = threading.Event()
    display.display.side_effect = lambda: changed.set() if sampled.is_set() else None
    stop = oled.monitor(read)
    try:
        assert changed.wait(2)
        with oled._lock:
            assert oled._labels == ("11.55V", "50%")
            assert crop(89, 128) != batt and crop(0, 86) == elapsed
    finally:
        stop.set()
    oled.clear()
    assert not any(crop(0, 86)) and any(crop(89, 128))


def test_bright_corner_does_not_replace_an_intact_direction_card():
    from jetbot_nstru.signs import STUDIO_CONFIG, detect_sign
    frame = Track().frame()
    draw_sign(frame, "right", 0.)
    # A red background is clipped at both the left and bottom of the search region.
    cv2.rectangle(frame, (0, 97), (105, 230), (10, 10, 40), -1)
    cam = CameraPanel(Context({}))
    cam.handle("/adjust", {"ev": 5})
    bright = cam.process(frame, 0., "signs")
    assert detect_sign(bright, STUDIO_CONFIG).label == "RIGHT"
    bright[:, 110:] = 255
    assert detect_sign(bright, STUDIO_CONFIG).label == "STOP"


def test_flicker_cannot_trigger_ready_and_write_failure_is_not_saved():
    save = Mock(side_effect=OSError("full"))
    ctx = Context({}, clock=lambda: 6., save=save, beep=Mock())
    panel = CameraPanel(ctx)
    for i in range(12):
        frame = field()
        if i % 2:
            frame = cv2.convertScaleAbs(frame, alpha=.75)
        panel.process(frame, i*.25, "camera")
        assert panel.status[0] != "ok"
    ctx._beep.assert_not_called()
    for i in range(12, 25):
        panel.process(field(), i*.25, "camera")
    ctx._beep.assert_called_once()
    with pytest.raises(ValueError, match="บันทึกค่ากล้องไม่ได้"):
        panel.handle("/save", {})
    assert not ctx.params and not panel.reference


def test_opencv_fallback_with_auto_exposure(monkeypatch):
    from jetbot_nstru import studio_camera
    monkeypatch.setitem(sys.modules, "gi", None)
    fallback = Mock()
    monkeypatch.setattr(studio_camera, "CsiCamera", fallback)
    assert studio_camera.open_studio_camera() is fallback.return_value
    fallback.assert_called_once_with(width=320, height=240, lock_exposure=False)


def test_advanced_controls_require_instructor_and_restore_driver_defaults(monkeypatch):
    from jetbot_nstru.app import camera
    monkeypatch.setattr(camera, "verify", lambda p: p == "mock")
    props = dict(aelock=False, awblock=False, gainrange="1 16", exposuretimerange="1000 30000000", wbmode=1)
    device = SimpleNamespace(sensor=SimpleNamespace(get_property=props.get, set_property=props.__setitem__),
                             defaults=props.copy())
    panel = CameraPanel(Context({}))
    panel.attach(device)
    fields = dict(ms=12, gain=3, wb=4, contrast=110, saturation=90)
    with pytest.raises(ValueError):
        panel.handle("/advanced", fields)
    assert props == device.defaults
    panel.handle("/advanced", dict(fields, password="mock"))
    assert props["exposuretimerange"] == "12000000 12000000"
    assert props["gainrange"] == "3 3" and props["wbmode"] == 4
    assert not np.array_equal(panel.process(field(), 0., "signs"), field())
    assert "password" not in panel.values
    panel.handle("/reset", {})
    assert props == device.defaults


def test_monitor_recovers_after_board_error(monkeypatch):
    pytest.importorskip("PIL")
    lib = Mock()
    display = lib.SSD1306_128_32.return_value
    display.width, display.height = 128, 32
    monkeypatch.setitem(sys.modules, "Adafruit_SSD1306", lib)
    oled = Oled()
    oled.show("PAIRED")
    readings = iter([12.6, None, 11.55])
    restored = threading.Event()
    seen = []

    def sample():
        seen.append(oled._labels)
        value = next(readings, 11.55)
        if not value:
            raise OSError("I2C")
        if len(seen) >= 4:
            restored.set()
        return value

    stop = oled.monitor(sample, interval=.01)
    try:
        assert restored.wait(2)
        assert seen[1:4] == [("12.60V", "100%"), ("--.--V", "--%"), ("11.55V", "50%")]
        assert oled._text == "PAIRED"
    finally:
        stop.set()
