"""Per-car calibration, driving styles and conservative camera motion checks."""
import cv2
import numpy as np

from . import route_code
from .. import fsm

STAGES = ("left", "right", "launch", "pivot")
PROFILES = ("demo", "standard", "competition")
DEFAULT_ROUTE = ("STRAIGHT", "LEFT", "STRAIGHT", "RIGHT", "STRAIGHT", "PARKING")


class MotionCheck:
    """Look for unchanged ground while driving. A plain lane gives weaker evidence."""
    def __init__(self):
        self.reference = None
        self.since = None
        self.reason = ""

    def stalled(self, frame, now, motors, mode):
        if not motors or mode not in (fsm.FOLLOW, fsm.PARK_APPROACH):
            self.__init__()
            return False
        ground = frame[frame.shape[0]//2:]
        small = cv2.resize(cv2.cvtColor(ground, cv2.COLOR_BGR2GRAY), (80, 36), interpolation=cv2.INTER_AREA)
        small = cv2.GaussianBlur(small, (3, 3), 0)
        if self.reference is None or np.count_nonzero(cv2.absdiff(small, self.reference) > 16) >= 24:
            self.reference, self.since = small, now
            self.reason = ""
            return False
        # A white floor with a single vertical line can look stationary while moving.
        textured = np.count_nonzero(cv2.absdiff(small[2:], small[:-2]) > 20) >= 50
        if now - self.since > 1.5:
            self.reason = "ภาพพื้นเปลี่ยนน้อย ตรวจว่าล้อหมุนหรือไม่"
        return now - self.since >= (2.5 if textured else 8.)


class Driving:
    def __init__(self, ctx, studio):
        self.ctx = ctx
        self.profile = "demo" if studio else "competition"
        self.search = self.wait = False
        self.route = DEFAULT_ROUTE
        self.route_until = 0
        self.stage, self.power = "left", 15
        self.trial = None
        self.values = {}
        saved = ctx.params.get("motor_calibration", {})
        if isinstance(saved, dict):
            self.values = {k: v for k, v in saved.items() if k in STAGES and type(v) is int and 10 <= v <= 35}
        self.reset()

    def reset(self):
        self.index = 0
        self.motion = MotionCheck()
        self.launch_at = None
        self.trial = None

    @property
    def ceiling(self):
        maximum = self.ctx.pid["max_speed"]
        if self.profile == "demo":
            return min(maximum, max(.30, max(self.values.values(), default=0)/100.))
        return min(maximum, .40) if self.profile == "standard" else maximum

    def configure(self, cfg):
        if self.profile == "nstru":
            cfg = cfg._replace(demo=True, think=.5, align=True, search=True, sign_timeout=7.)
        else:
            demo = self.profile == "demo"
            pause = demo or (self.profile == "standard" and self.wait)
            cfg = cfg._replace(demo=demo, think=.5 if pause else 0., align=True,
                               search=demo and self.search,
                               sign_timeout=max(7., cfg.sign_timeout) if demo else cfg.sign_timeout,
                               turn_speed=min(.28, cfg.turn_speed) if demo else cfg.turn_speed,
                               park_speed=min(.18, cfg.park_speed) if demo else cfg.park_speed)
        if cfg.demo and "pivot" in self.values:
            cfg = cfg._replace(align_speed=self.search_power(cfg.turn_speed))
        return cfg

    def program(self, data, simulator):
        route = data.get("route")
        if (not isinstance(route, list) or not 1 <= len(route) <= 16 or route[-1] != "PARKING"
                or any(item not in ("LEFT", "RIGHT", "STRAIGHT") for item in route[:-1])):
            raise ValueError("เลือก 1–16 แยกและจบด้วย P")
        if not simulator and not route_code.consume(data.get("code")):
            raise ValueError("รหัสไม่ถูกต้องหรือหมดอายุ ขอรหัสใหม่จากเครื่องมือวิทยากร")
        self.route = tuple(route)
        self.route_until = self.ctx.clock()+300

    def trial_settings(self, stage, power):
        if stage not in STAGES or type(power) is not int or not 10 <= power <= 35:
            raise ValueError("เลือกขั้นทดสอบและกำลัง 10–35%")
        self.stage, self.power, self.trial = stage, power, None

    def confirm(self):
        if not self.trial or self.trial != (self.stage, self.power):
            raise ValueError("ทดสอบล้อขั้นนี้ก่อนยืนยัน")
        values = dict(self.values, **{self.stage: self.power})
        self.ctx.save(motor_calibration=values)
        self.values = values
        self.trial = None
        self.stage = STAGES[(STAGES.index(self.stage)+1) % len(STAGES)]

    def pulse(self):
        p = self.power/100.
        return {"left": (p, 0.), "right": (0., p), "launch": (p, p), "pivot": (-p, p)}[self.stage]

    def search_power(self, turn_speed):
        # The calibrated pivot is measured with both wheels on the floor.
        need = self.values.get("pivot", 18) / 100.
        return need if need <= min(turn_speed, self.ceiling) else 0.

    def apply(self, motors, limit, now):
        if not motors:
            self.launch_at = None
            return None
        limit = min(limit, self.ceiling)
        if self.values and self.profile in ("demo", "nstru"):
            pivot = motors[0]*motors[1] < 0
            if self.launch_at is None or pivot:
                self.launch_at = now
            floor = self.values.get("pivot" if pivot else "launch", 0) if pivot or now-self.launch_at < .25 else 0
            # Never raise the outside ceiling, turn a stopped wheel on or reverse a wheel.
            adjusted = []
            for value, wheel in zip(motors, STAGES):
                minimum = max(floor, self.values.get(wheel, 0))/100.
                if abs(value) < .04:
                    adjusted.append(0.)
                else:
                    adjusted.append((1 if value > 0 else -1)*min(limit, max(minimum, abs(value))))
            motors = tuple(adjusted)
        scale = limit / max(limit, abs(motors[0]), abs(motors[1]))
        return tuple(v*scale for v in motors)

    def snapshot(self):
        return dict(profile=self.profile, search=self.search, wait=self.wait, ceiling=round(self.ceiling*100),
                    stage=self.stage, power=self.power, trial=bool(self.trial), values=self.values,
                    route=self.route, index=self.index, unlocked=self.ctx.clock() < self.route_until,
                    motion=self.motion.reason)
