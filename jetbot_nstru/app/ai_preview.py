"""Single-flight sign preview. Only the camera loop publishes worker results."""
from concurrent.futures import ThreadPoolExecutor
import math

from .ai_health import LOAD_MIB, TRAIN_MIB, READ_MIB, problem
from .ai_encoder import Encoder


class Preview:
    interval = .2  # At most five previews/sec. Race inference still uses every frame.

    def __init__(self, teacher):
        self.teacher = teacher
        self.pool = ThreadPoolExecutor(max_workers=1, thread_name_prefix="studio-ai")
        self.future = None
        self.validated = {}
        self.warm = False
        self.releasing = False
        health = getattr(teacher.ctx, "ai_health", None)
        if health:
            health.runtime = self
        self.reset()

    def reset(self):
        # An in-flight CUDA call cannot be interrupted. Discard its result on return.
        self.request = None
        self.stage = 0
        self.error = ""
        self.interrupted = False
        self.last = self.scored_at = float("-inf")
        self.teacher.scores = []

    def busy(self):
        future = self.future
        return self.releasing or (future is not None and not future.done())

    def event(self, name, slot):
        health = getattr(self.teacher.ctx, "ai_health", None)
        if health:
            health.event(name, slot)

    def resident(self):
        encoder = self.teacher.features
        return self.warm or (isinstance(encoder, Encoder) and encoder.process is not None)

    def minimum(self, train=False):
        if not self.resident() and not self.busy() and not self.teacher.training:
            return LOAD_MIB
        return TRAIN_MIB if train or self.teacher.training else READ_MIB

    def issue(self, train=False):
        encoder = self.teacher.features
        if not self.releasing and isinstance(encoder, Encoder) and encoder.unavailable():
            return "ตัวอ่าน AI หยุดทำงาน กดคืน RAM แล้วเลือกโมเดลอีกครั้ง"
        health = getattr(self.teacher.ctx, "ai_health", None)
        return problem(health.current(), self.minimum(train)) if health else ""

    def can_release(self):
        encoder = self.teacher.features
        return (not self.releasing and not self.teacher.training and
                (not self.busy() or self.stage == 4) and
                (self.resident() or isinstance(encoder, Encoder) and encoder.failed))

    def release(self):
        t = self.teacher
        if not self.can_release():
            raise ValueError("รอ AI ประมวลผลเสร็จก่อนคืน RAM")
        self.reset()
        self.validated.clear()
        t.mode, t.active, t.preview = "classic", None, None
        t.reading = t.input_preview = None
        self.releasing = True
        t.message = "กำลังคืน RAM ให้รถ"
        # Serialize teardown after any last live frame, outside the camera lock.
        self.future = None
        self.pool.submit(self._release)

    def _release(self):
        t = self.teacher
        try:
            if isinstance(t.features, Encoder):
                t.features.release()
            self.warm = False
            t.message = "คืน RAM แล้ว · ใช้ Classic อยู่ เลือกโมเดลใหม่เมื่อต้องการใช้ AI"
            self.event("released", None)
        except Exception:
            self.error = t.message = "คืน RAM ไม่สำเร็จ ลองอีกครั้งหรือรีสตาร์ต Studio"
            self.event("release_failed", None)
        finally:
            self.releasing = False

    def verified(self, slot):
        return slot in self.validated and self.validated[slot] is self.teacher.models.get(slot)

    def begin(self, slot):
        if self.releasing:
            raise ValueError("กำลังคืน RAM ให้รถ")
        issue = self.issue()
        if issue:
            self.event("blocked", slot)
            raise ValueError(issue)
        self.reset()
        self.stage = 1
        self.event("prepare", slot)

    def ready_for_race(self):
        t = self.teacher
        if self.busy():
            return "รอ AI ประมวลผลเสร็จ"
        if t.mode == "classic":
            return ""
        if self.interrupted and not self.verified(t.active):
            return self.issue() or "เลือกโมเดลแล้วทดสอบภาพสดอีกครั้ง"
        if self.error and not self.verified(t.active):
            return self.error
        if not self.verified(t.active):
            return "รอ AI ทดสอบภาพสด"
        return self.issue()

    def _fail(self, slot, message):
        self.reset()
        self.validated.pop(slot, None)
        self.error = message
        self.interrupted = not message
        self.event("preview_failed", slot)

    def step(self, frame, slot, now):
        t = self.teacher
        if now-self.scored_at > 1:
            t.scores = []
            if self.stage == 4:
                self.stage = 3
        if self.error or self.interrupted or self.busy():
            return
        if self.future is not None:
            future, self.future = self.future, None
            request, self.request = self.request, None
            if request and request[0] == slot and request[1] is t.models.get(slot):
                try:
                    scores = future.result().tolist()
                    if len(scores) != 6 or not all(math.isfinite(x) for x in scores):
                        raise ValueError("ผล AI ไม่สมบูรณ์")
                except Exception:
                    self._fail(slot, "ทดสอบ AI ไม่สำเร็จ ตรวจโมเดลและทรัพยากรรถ แล้วเลือกช่องอีกครั้ง")
                    return
                self.warm = True
                if self.issue():
                    self._fail(slot, "")
                    return
                if 0 <= now-request[2] <= 1:
                    self.validated[slot] = request[1]
                    self.scored_at = request[2]
                    t.scores = scores
                    if self.stage != 4:
                        self.event("preview_ready", slot)
                    self.stage = 4
                else:
                    # Cold initialization can finish long after this image was taken.
                    self.stage = 3
                    t.scores = []
        if now-self.last < self.interval:
            return
        issue = self.issue()
        if issue:
            self._fail(slot, "")
            return
        if self.stage < 2:
            self.stage = 2
        self.last = now
        self.request = (slot, t.models[slot], now)
        self.future = self.pool.submit(t.predict, frame.copy(), slot)
