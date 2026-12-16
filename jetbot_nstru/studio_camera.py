"""Optional live Argus controls. Keep the existing OpenCV path on minimal JetPack images."""
import logging

import numpy as np

from .hardware import CsiCamera, gstreamer_pipeline

log = logging.getLogger(__name__)


def open_studio_camera():
    try:
        import gi
        gi.require_version("Gst", "1.0")
        from gi.repository import Gst
        Gst.init(None)
        return LiveCamera(Gst)
    except Exception as exc:
        log.warning("Live CSI controls unavailable, using OpenCV AE/AWB: %s", exc)
        return CsiCamera(width=320, height=240, lock_exposure=False)


class LiveCamera:
    def __init__(self, gst):
        self.gst = gst
        source = gstreamer_pipeline(320, 240, 30, 0, False)
        source = source.replace("nvarguscamerasrc", "nvarguscamerasrc name=sensor")
        source = source.replace("appsink ", "appsink name=frames sync=false ")
        self.pipeline = gst.parse_launch(source)
        try:
            self.sensor = self.pipeline.get_by_name("sensor")
            self.sink = self.pipeline.get_by_name("frames")
            self.pipeline.set_state(gst.State.PLAYING)
            self.read()
            self.defaults = {}
            for name in ("aelock", "awblock", "gainrange", "exposuretimerange", "wbmode"):
                if self.sensor.find_property(name):
                    self.defaults[name] = self.sensor.get_property(name)
        except Exception:
            self.release()
            raise

    def read(self):
        sample = self.sink.emit("try-pull-sample", 3*self.gst.SECOND)
        if sample is None:
            raise RuntimeError("กล้องไม่ส่งภาพ")
        buf = sample.get_buffer()
        if buf.get_size() != 320*240*3:
            raise RuntimeError("ขนาดภาพกล้องไม่ตรง")
        return np.frombuffer(buf.extract_dup(0, buf.get_size()), np.uint8).reshape(240, 320, 3).copy()

    def release(self):
        self.pipeline.set_state(self.gst.State.NULL)

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        self.release()


def configure(device, settings):
    """Only report locked when both properties read back correctly. Roll back partial writes."""
    sensor, defaults = device.sensor, device.defaults
    lock = settings["lock"]
    target = {}
    for name, key, factor in (("gainrange", "gain", 1), ("exposuretimerange", "ms", 1000000)):
        value = settings[key]
        if value:
            target[name] = "{0} {0}".format(value * factor)
        elif name in defaults:
            target[name] = defaults[name]
    if settings["wb"]:
        target["wbmode"] = settings["wb"]
    elif "wbmode" in defaults:
        target["wbmode"] = defaults["wbmode"]
    for prop in ("aelock", "awblock"):
        if lock or prop in defaults:
            target[prop] = lock
    if not set(target).issubset(defaults):
        raise ValueError("กล้องนี้ไม่รองรับค่าที่เลือก")
    previous = {name: sensor.get_property(name) for name in target}
    try:
        for name, value in target.items():
            if previous[name] != value:
                sensor.set_property(name, value)
            actual = sensor.get_property(name)
            if name.endswith("range") and actual != value:
                if list(map(float, actual.split())) == list(map(float, value.split())):
                    continue
            if actual != value:
                raise ValueError(name)
    except Exception as exc:
        for name in reversed(list(target)):
            try:
                sensor.set_property(name, previous[name])
            except Exception:
                log.exception("Cannot restore CSI property %s", name)
        raise ValueError("กล้องไม่ยืนยันค่า กรุณาตรวจภาพอีกครั้ง") from exc
