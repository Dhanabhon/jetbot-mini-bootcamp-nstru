"""Studio camera corrections run before the preview, dataset capture and driving vision."""
import math

import cv2
import numpy as np

from ..line import detect_line
from ..signs import sign_features, STUDIO_CONFIG
from ..studio_camera import configure
from .classroom import verify
from .core import Panel
from .camera_ui import CONTROLS, SCRIPT

DEFAULT = dict(ev=0, contrast=100, saturation=100, lock=False, gain=0, ms=0, wb=0)
LIMITS = dict(ev=(-15, 15), contrast=(75, 125), saturation=(70, 130), gain=(0, 8), ms=(0, 30), wb=(0, 9))
HARDWARE = ("lock", "gain", "ms", "wb")


def validated(data):
    settings = {k: data.get(k, v) for k, v in DEFAULT.items()}
    for key, (low, high) in LIMITS.items():
        value = settings[key]
        if type(value) is not int or not low <= value <= high:
            raise ValueError("ค่ากล้องอยู่นอกช่วง")
    if type(settings["lock"]) is not bool:
        raise ValueError("ตรวจค่าล็อกกล้อง")
    return settings


def measure(frame):
    grey = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
    hist = cv2.calcHist([grey], [0], None, [256], [0, 256]).ravel()
    low, high = np.searchsorted(hist.cumsum(), [grey.size*.05, grey.size*.9])
    glare = float(hist[250:].sum()/grey.size)
    dark = float(hist[:6].sum()/grey.size)
    sharp = float(cv2.Laplacian(grey, cv2.CV_32F).var())
    return dict(light=int(high), contrast=int(high-low), glare=round(glare, 3),
                dark=round(dark, 3), sharp=round(sharp, 1))


def guidance(m):
    if m["light"] < 100 or m["dark"] > .45:
        return "bad", "ภาพมืดเกินไป", "เพิ่มแสงหรือเลื่อนความสว่างไปทางขวา"
    if m["glare"] > .08 or m["light"] > 245:
        return "bad", "ภาพสว่างเกินไป", "หลบแสงสะท้อนหรือเลื่อนความสว่างไปทางซ้าย"
    if m["contrast"] < 35:
        return "warn", "ยังแยกรายละเอียดไม่ได้", "หันกล้องให้เห็นทั้งเส้นดำและพื้นสนาม"
    if m["sharp"] < 32:
        return "warn", "ภาพยังไม่ชัด", "วางรถให้นิ่งแล้วตรวจเลนส์กล้อง"
    if m["light"] < 130:
        return "warn", "มืดไปนิด", "เลื่อนความสว่างไปทางขวาอีกนิด"
    if m["light"] > 232 or m["glare"] > .035:
        return "warn", "สว่างไปนิด", "เลื่อนความสว่างไปทางซ้ายอีกนิด"
    return "ok", "แสงเหมาะแล้ว", "บันทึกค่า แล้วลองถ่ายป้ายที่ระยะใช้งานจริง"


def scene(frame, cfg):
    line = detect_line(frame, cfg)
    feature = sign_features(frame, STUDIO_CONFIG)
    checks = dict(track=None, green=None, red=None, blue=None, arrow=None)
    if line.found:
        checks["track"] = bool(line.width_ratio < .8)
    if line.green_box:
        checks["green"] = True
    if feature:
        checks[feature.colour] = bool(min(feature.box[2:]) >= 32)
        if feature.colour == "blue" and (feature.balance is not None or not feature.readable):
            checks["arrow"] = bool(feature.readable)
    return checks


def photo_warning(frame, feature):
    if feature:
        x, y, w, h = feature.box
        frame = frame[y:y+h, x:x+w]
    quality = measure(frame)
    if quality["glare"] > .25:
        return "อาจมีแสงสะท้อน ลองเอียงป้ายเล็กน้อย"
    if quality["light"] < 65:
        return "ภาพมืด ลองเพิ่มแสง"
    if quality["sharp"] < 32:
        return "ภาพอาจเบลอ ถือป้ายให้นิ่ง"
    if feature and not feature.readable:
        return "ยังเห็นลูกศรไม่ชัด ลองเปลี่ยนมุมป้าย"
    return ""


class CameraPanel(Panel):
    name, title = "camera", "ปรับกล้อง"
    controls, script = CONTROLS, SCRIPT

    def __init__(self, ctx):
        super().__init__(ctx)
        ctx.lighting = self
        saved = ctx.params.get("camera")
        saved = saved if isinstance(saved, dict) else {}
        try:
            self.values = validated(saved)
        except ValueError:
            self.values, saved = DEFAULT.copy(), {}
        self.reference = saved.get("light")
        if type(self.reference) is not int or not 1 <= self.reference <= 255:
            self.reference = None
        self.device = None
        self.restore_at = self.auto_at = None
        self.retry = self.failures = 0
        self.notified = False
        self.previous = None
        self.message = ""
        self._reset()

    def attach(self, device):
        if hasattr(device, "defaults"):
            self.device = device
        if any(self.values[k] for k in HARDWARE):
            self.restore_at = self.ctx.clock() + 2

    def _reset(self):
        v = self.values
        self.lut = None
        if v["ev"] or v["contrast"] != 100:
            levels = (np.arange(256)*2**(v["ev"]/10.) - 128)*v["contrast"]/100. + 128
            self.lut = np.clip(np.rint(levels), 0, 255).astype(np.uint8)
        self.last = float("-inf")
        self.since = None
        self.samples = []
        self.steady_light = None
        self.metrics, self.checks = {}, {}
        self.status = ("warn", "กำลังตรวจแสง", "วางรถให้นิ่งบนสนาม")

    def _apply(self, settings):
        if any(settings[k] != self.values[k] for k in HARDWARE) or self.restore_at is not None:
            if self.device:
                configure(self.device, settings)
            elif any(settings[k] for k in HARDWARE):
                raise ValueError("กล้องนี้ไม่รองรับการตั้งค่าฮาร์ดแวร์")
            self.restore_at = None
        self.values = settings
        self.auto_at = None
        self.notified = False
        self.message = "ปรับภาพแล้ว ยังไม่ได้บันทึก"
        self._reset()

    def restore(self, now):
        if self.restore_at is not None and now >= self.restore_at:
            try:
                self._apply(self.values)
                self.message = "ใช้ค่ากล้องที่บันทึกแล้ว"
            except ValueError:
                self.values.update({k: DEFAULT[k] for k in HARDWARE})
                self.restore_at = None
                self._reset()
                self.message = "ใช้ค่าฮาร์ดแวร์เดิมไม่ได้ ตรวจกล้องอีกครั้ง"

    def process(self, frame, now, active):
        self.restore(now)
        if active != self.previous:
            self.previous = active
            self.notified = False
            self._reset()
        if self.auto_at is not None and now >= self.auto_at and active == "camera":
            light = int(np.median(self.samples + [measure(frame)["light"]]))
            ev = round(10*math.log2(185./max(1, light)))
            self._apply(dict(self.values, ev=max(-15, min(15, ev))))
        if self.lut is not None:
            frame = cv2.LUT(frame, self.lut)
        if self.values["saturation"] != 100:
            grey = cv2.cvtColor(cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY), cv2.COLOR_GRAY2BGR)
            ratio = self.values["saturation"]/100.
            frame = cv2.addWeighted(frame, ratio, grey, 1-ratio, 0)
        if active not in ("camera", "signs", "mission") or now-self.last < .2:
            return frame
        if now-self.last > .6:
            self.since = None
        self.last = now
        self.metrics = measure(frame)
        if active != "camera":
            return frame
        if self.auto_at and self.auto_at-now < .75:
            self.samples.append(self.metrics["light"])
        self.checks = scene(frame, self.ctx.line)
        self.status = guidance(self.metrics)
        if self.auto_at or self.restore_at:
            self.status = ("warn", "กำลังปรับแสง", "วางรถให้นิ่งสักครู่")
        if self.status[0] != "ok":
            self.since = None
        else:
            if self.since is None or abs(self.steady_light-self.metrics["light"]) > 15:
                self.since = now
                self.steady_light = self.metrics["light"]
            if now - self.since < 1.5:
                self.status = ("warn", "แสงใกล้พอดีแล้ว", "รอให้แสงนิ่งสักครู่")
            elif not self.notified:
                self.notified = True
                self.ctx.beep()
        return frame

    def warning(self, model=None):
        if self.metrics and model and model.get("light") and abs(self.metrics["light"]-model["light"]) >= 40:
            return "แสงต่างจากรูปที่ใช้ฝึก AI ลองทดสอบป้ายอีกครั้ง"
        if self.metrics and self.reference and abs(self.metrics["light"]-self.reference) >= 40:
            return "แสงต่างจากตอนบันทึก ลองตรวจที่หน้าปรับกล้อง"
        return ""

    def state(self):
        props = list(self.device.defaults) if self.device else []
        return dict(values=self.values, status=self.status, checks=self.checks, metrics=self.metrics,
                    props=props, adjusting=self.auto_at is not None or self.restore_at is not None,
                    reference=self.reference, note=self.message, warning=self.warning())

    def halt(self, message):
        if self.auto_at is not None:
            self.message = "หยุดปรับอัตโนมัติแล้ว"
            self.auto_at = None

    def handle(self, action, data):
        now = self.ctx.clock()
        if action == "/reset":
            self._apply(DEFAULT.copy())
        elif self.restore_at is not None:
            raise ValueError("รอกล้องพร้อมก่อน")
        elif action == "/adjust":
            self._apply(validated(dict(self.values, ev=data.get("ev"), lock=data.get("lock", self.values["lock"]))))
        elif action == "/auto":
            self._apply(dict(self.values, ev=0, lock=False))
            self.auto_at = now + 1
            self.message = "กำลังวัดแสงจากสนาม"
        elif action == "/advanced":
            if now < self.retry:
                raise ValueError("ลองอีกครั้งหลังครบ 30 วินาที")
            if not verify(data.get("password")):
                self.failures += 1
                if self.failures >= 5:
                    self.retry, self.failures = now + 30, 0
                raise ValueError("รหัสวิทยากรไม่ถูกต้อง")
            self.failures = 0
            changes = {k: data[k] for k in ("contrast", "saturation", "gain", "ms", "wb") if k in data}
            self._apply(validated(dict(self.values, lock=False, **changes)))
        elif action == "/save":
            if self.auto_at is not None or now-self.last > .6 or self.status[0] != "ok":
                raise ValueError("รอข้อความแสงเหมาะแล้วก่อนบันทึก")
            saved = dict(self.values, light=self.metrics["light"])
            try:
                self.ctx.save(camera=saved)
            except OSError as exc:
                raise ValueError("บันทึกค่ากล้องไม่ได้ ตรวจพื้นที่บนรถ") from exc
            self.ctx.params["camera"] = saved
            self.reference = saved["light"]
            self.message = "บันทึกค่ากล้องแล้ว"
        else:
            return None
        return self.state()
