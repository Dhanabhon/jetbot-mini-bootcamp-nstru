"""Studio-only policy. Called under Workshop.gate on the robot and simulator."""
import hashlib
import hmac
import secrets

from .core import PID_DEFAULTS
from .presets import Presets
from .mission import LIMITS, MissionConfig
from ..line import LineConfig
from ..pid import MotorTrim
from ..signs import STUDIO_CONFIG, SignVoter

SALT = bytes.fromhex("ff98f5ec51434bcfb363558d96a45288")
VERIFIER = bytes.fromhex("79f54b68ee158eb3f89515b9768dcbe580ad69f9bb4379303e2c9f3244ce6043")


def verify(password):
    if not isinstance(password, str) or not 1 <= len(password) <= 128:
        return False
    key = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), SALT, 310000)
    return hmac.compare_digest(key, VERIFIER)


class Classroom:
    def __init__(self, app, race):
        self.app, self.race = app, race
        self.sets = Presets(app, race) if app.teacher is not None else None
        self.failures = self.retry = 0
        self.lock()

    def lock(self):
        self.token = ""
        self.until = 0
        r = self.race
        r.driving.profile = "nstru"
        r.driving.search = True
        r.driving.wait = False
        r.driving.route_until = 0
        if r.practice == "route":
            r.practice = "full"

    def busy(self):
        r = self.race
        return r.running or getattr(r, "paused", False) or getattr(r, "armed", False)

    def expire(self):
        r = self.race
        if self.token and self.app._clock() >= self.until:
            if r.running or getattr(r, "paused", False):
                return  # preserve the in-progress run, including its unscored status
            if getattr(r, "armed", False):
                r.halt("หมดเวลาวิทยากร ยกเลิกการเตรียม")
            self.lock()

    def guard(self, path, data):
        self.expire()
        token = data.pop("_lesson", "")
        r = self.race
        if path in ("/halt", "/mission/stop", "/mission/photo", "/ping"):
            return
        if path == "/select":
            if data.get("panel") != "mission" and self.token and not self.busy():
                self.lock()
            return
        if not path.startswith("/mission/") or self.app.active != "mission":
            return
        now = self.app._clock()
        if path == "/mission/preset":
            if not self.sets or self.busy() or self.token:
                raise ValueError("หยุดรถและกลับโหมด NSTRU ก่อนจัดการชุด")
            self.sets.handle(data)
            return r.state()
        if path in ("/mission/unlock", "/mission/lock", "/mission/defaults"):
            if self.busy():
                raise ValueError("หยุดรถและยกเลิกการเตรียมก่อน")
            if path == "/mission/unlock":
                if now < self.retry:
                    raise ValueError("ลองใหม่หลังครบ 30 วินาที")
                if not verify(data.get("password")):
                    self.failures += 1
                    if self.failures >= 5:
                        self.retry, self.failures = now + 30, 0
                    raise ValueError("รหัสวิทยากรไม่ถูกต้อง")
                self.lock()
                self.failures = 0
                self.token = secrets.token_hex(24)
                self.until = now + 300
                r.driving.profile, r.driving.search = "demo", False
                return dict(r.state(), lesson=self.token)
            if path == "/mission/defaults":
                if data.get("confirm") is not True or self.token:
                    raise ValueError("ยืนยันคืนค่าขณะอยู่ในโหมด NSTRU")
                self.defaults()
            self.lock()
            return r.state()
        if self.token:
            if not isinstance(token, str) or not hmac.compare_digest(token.encode(), self.token.encode()):
                raise ValueError("ออกจากโหมดวิทยากรก่อนเริ่มรอบใหม่")
        elif (path == "/mission/program" or
              (path == "/mission/set" and (set(data).intersection(("profile", "search", "wait", "sign_timeout"))
                                           or data.get("practice") == "route"))):
            raise ValueError("ล็อก NSTRU สำหรับทุกทีม")

    def defaults(self):
        r, ctx = self.race, self.app.ctx
        if self.sets:
            self.sets.selected = None
        line = LineConfig()
        pid = dict(PID_DEFAULTS, max_speed=.35)
        cfg = MissionConfig()
        settings = {k: getattr(cfg, k) for k in LIMITS}
        values = dict(settings, left_gain=1., right_gain=1., trim_speed=.35,
                      roi_top=line.roi_top, black_v_max=line.black_v_max,
                      reference_voltage=12., motor_calibration={}, **pid)
        try:
            ctx.save(**values)
        except OSError:
            raise ValueError("บันทึกค่าเริ่มต้นไม่ได้ ตรวจพื้นที่บนรถ")
        ctx.params.update(values)
        ctx.pid, ctx.line, ctx.trim = pid, line, MotorTrim(1., 1.)
        panels = self.app.panels
        if "line" in panels:
            panels["line"].tuner.cfg = line
        if "pid" in panels:
            panels["pid"].driver.settings = dict(pid)
        if "trim" in panels:
            panels["trim"].test_speed, panels["trim"].seconds = .35, 2.
        teacher = self.app.teacher
        if teacher is not None:
            if teacher.runtime:
                teacher.runtime.reset()
            teacher.mode, teacher.active, teacher.preview = "classic", None, None
            teacher.scores = []
            teacher.threshold, teacher.applied_threshold = 70, .7
            teacher.votes = teacher.applied_votes = 4
            teacher.config = teacher.applied_config = STUDIO_CONFIG
            r.detector = teacher.detect
        r.voter = SignVoter(7, 4)
        r.settings, r.compensate, r.watch_only = settings, True, False
        r.driving.values = {}
        r.driving.trial_settings("left", 15)
        r.practice, r.rehearsal = "full", False
        r.message, r.level = "คืนค่าจูน NSTRU แล้ว เลือกโมเดลอีกครั้งก่อนแข่ง", "ok"
