"""Per-car race settings. Only a slot number and a name come from the client."""
import hashlib
import math
from copy import deepcopy

from .mission import LIMITS
from .pid import LIMITS as PID_LIMITS
from .line import LIMITS as LINE_LIMITS
from .driving import STAGES
from ..signs import STUDIO_CONFIG, SignVoter


def fingerprint(teacher, slot):
    if slot is None:
        return None
    model = teacher.models.get(slot)
    if model is None:
        raise ValueError("ไม่พบโมเดลเดิมในช่องนี้")
    digest = hashlib.sha256()
    if model.get("method", "full-v1") != "full-v1":
        digest.update(model["method"].encode("ascii"))
    for k in ("center", "weights"):
        digest.update(model[k].tobytes())
    return digest.hexdigest()


def validate(values, limits):
    if set(values) != set(limits):
        raise ValueError("ชุดค่าไม่ครบ")
    for k, (lo, hi) in limits.items():
        v = values[k]
        if type(v) not in (float, int) or not math.isfinite(v) or not lo <= v <= hi:
            raise ValueError("ตรวจค่า " + k)


class Presets:
    def __init__(self, app, race):
        self.app, self.race = app, race
        self.items = app.ctx.params.get("race_sets", {})
        self.selected = None
        self.last = {}

    def current(self):
        r, ctx, t = self.race, self.app.ctx, self.app.teacher
        return dict(pid=dict(ctx.pid), trim=ctx.trim._asdict(),
                    line={k:getattr(ctx.line, k) for k in LINE_LIMITS},
                    calibration=dict(r.driving.values), settings=dict(r.settings),
                    compensate=r.compensate, reference=ctx.params.get("reference_voltage", 12.),
                    reader=t.mode, slot=t.active, confidence=t.applied_threshold,
                    votes=t.applied_votes, balance=t.applied_config.turn_balance,
                    extent=t.applied_config.square_extent)

    def summary(self):
        current = self.current()
        return [dict(name=item["name"], tune=item["tune"], last=self.last.get(str(i)),
                     selected=self.selected == str(i) and item["tune"] == current)
                if item else None for i in range(1, 4) for item in [self.items.get(str(i))]]

    def record(self, elapsed, finished, replacements, scored):
        if self.selected and self.items[self.selected]["tune"] == self.current():
            self.last[self.selected] = dict(time=round(elapsed, 2), finished=finished, stops=replacements, scored=scored)

    def handle(self, data):
        number, action = data.get("slot"), data.get("action")
        if type(number) is not int or not 1 <= number <= 3:
            raise ValueError("เลือกชุด 1 ถึง 3")
        key = str(number)
        item = self.items.get(key)
        ctx, t, r = self.app.ctx, self.app.teacher, self.race
        if action == "save":
            name = data.get("name")
            if not isinstance(name, str) or not 1 <= len(name.strip()) <= 32:
                raise ValueError("ตั้งชื่อชุดไม่เกิน 32 ตัวอักษร")
            if item and data.get("replace") is not True:
                raise ValueError("ยืนยันก่อนบันทึกทับ")
            items = dict(self.items)
            items[key] = dict(name=name.strip(), tune=self.current(), model=fingerprint(t, t.active))
            try:
                ctx.save(race_sets=items)
            except OSError:
                raise ValueError("บันทึกชุดไม่ได้ ตรวจพื้นที่บนรถ")
            ctx.params["race_sets"] = self.items = items
            self.last.pop(key, None)
        elif action == "load" and item and data.get("confirm") is True:
            v = deepcopy(item["tune"])
            if fingerprint(t, v["slot"]) != item["model"]:
                raise ValueError("โมเดลในช่องถูกเปลี่ยน กรุณาทดสอบและบันทึกชุดใหม่")
            validate(v["pid"], dict(PID_LIMITS, max_speed=(.1, 1.)))
            validate(v["line"], LINE_LIMITS)
            validate(v["trim"], dict(left_gain=(.5,1.), right_gain=(.5,1.)))
            validate(v["settings"], LIMITS)
            cal = v["calibration"]
            if any(k not in STAGES or type(n) is not int or not 10 <= n <= 35 for k,n in cal.items()):
                raise ValueError("ตรวจค่าล้อ")
            if (v["reader"] not in ("ai","classic","hybrid") or
                    (v["slot"] is None) != (v["reader"] == "classic") or
                    type(v["votes"]) is not int or not 1 <= v["votes"] <= 7 or
                    not .30 <= v["confidence"] <= .99 or not .05 <= v["balance"] <= .5 or
                    not .75 <= v["extent"] <= .99 or not 0 < v["reference"] < 30 or
                    v["pid"]["min_speed"] > v["pid"]["max_speed"]):
                raise ValueError("ตรวจข้อมูลชุดที่บันทึก")
            if t.runtime:
                if t.runtime.busy():
                    raise ValueError("รอ AI เตรียมพร้อมก่อนเรียกชุด")
                if v["slot"] is not None:
                    t.runtime.begin(v["slot"])
                else:
                    t.runtime.reset()
            ctx.pid = v["pid"]
            ctx.trim = ctx.trim._replace(**v["trim"])
            ctx.line = ctx.line._replace(**v["line"])
            self.app.panels["line"].tuner.cfg = ctx.line
            self.app.panels["pid"].driver.settings = dict(ctx.pid)
            r.driving.values, r.driving.trial = cal, None
            r.settings, r.compensate = v["settings"], v["compensate"]
            ctx.params["reference_voltage"] = v["reference"]
            t.mode, t.active, t.preview = v["reader"], v["slot"], v["slot"]
            t.threshold, t.applied_threshold = round(v["confidence"]*100), v["confidence"]
            t.votes = t.applied_votes = v["votes"]
            t.config = t.applied_config = STUDIO_CONFIG._replace(turn_balance=v["balance"], square_extent=v["extent"])
            t.scores, t.reading = [], None
            r.detector, r.voter = t.detect, SignVoter(2*t.votes-1, t.votes)
            r.camera_at = None  # wait for the restored detector to process a fresh frame
        else:
            raise ValueError("เลือกชุดและยืนยันการเรียกใช้")
        self.selected = key
