"""Single-flight sign preview. Only the camera loop publishes worker results."""
from concurrent.futures import ThreadPoolExecutor
import math

from .ai_health import problem


class Preview:
    interval = .2  # At most five previews/sec. Race inference still uses every frame.

    def __init__(self, teacher):
        self.teacher = teacher
        self.pool = ThreadPoolExecutor(max_workers=1, thread_name_prefix="studio-ai")
        self.future = None
        self.validated = {}
        self.reset()

    def reset(self):
        # An in-flight CUDA call cannot be interrupted. Discard its result on return.
        self.request = None
        self.stage = 0
        self.error = ""
        self.last = self.scored_at = float("-inf")
        self.teacher.scores = []

    def busy(self):
        return self.future is not None and not self.future.done()

    def event(self, name, slot):
        health = getattr(self.teacher.ctx, "ai_health", None)
        if health:
            health.event(name, slot)

    def issue(self):
        health = getattr(self.teacher.ctx, "ai_health", None)
        if health:
            return problem(health.current())
        return ""

    def verified(self, slot):
        return slot in self.validated and self.validated[slot] is self.teacher.models.get(slot)

    def begin(self, slot):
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
        if self.error and not self.verified(t.active):
            return self.error
        if not self.verified(t.active):
            return "รอ AI ทดสอบภาพสด"
        return self.issue()

    def _fail(self, slot, message):
        self.reset()
        self.validated.pop(slot, None)
        self.error = message
        self.event("preview_failed", slot)

    def step(self, frame, slot, now):
        t = self.teacher
        if now-self.scored_at > 1:
            t.scores = []
            if self.stage == 4:
                self.stage = 3
        if self.error or self.busy():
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
            self._fail(slot, issue)
            return
        if self.stage < 2:
            self.stage = 2
        self.last = now
        self.request = (slot, t.models[slot], now)
        self.future = self.pool.submit(t.predict, frame.copy(), slot)
