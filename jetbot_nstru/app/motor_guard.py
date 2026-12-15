"""A separate stop timer for a stalled Studio camera loop, while Python still runs."""
import threading
import time


class MotorGuard:
    def __init__(self, robot, clock=time.monotonic):
        self.robot, self.clock = robot, clock
        self.lock = threading.Lock()
        self.closed = threading.Event()
        self.thread = threading.Thread(target=self._watch, daemon=True)
        self.until = None
        self.tripped = False
        self.planned = False

    def _stop(self):
        self.robot.stop()
        self.until = None

    def apply(self, motors, until, stop_at=None):
        with self.lock:
            if self.tripped:
                raise RuntimeError("Studio motor timeout")
            # A normal parking stop must never extend the camera watchdog.
            self.planned = stop_at is not None and stop_at <= until
            if self.planned:
                until = stop_at
            if motors is None or self.clock() >= until:
                if self.until is not None:
                    self._stop()
                return
            self.until = until
            self.robot.set_motors(*motors)

    def check(self):
        with self.lock:
            if self.until is not None and self.clock() >= self.until:
                self.tripped = not self.planned
                self._stop()

    def _watch(self):
        delay = .015
        while not self.closed.wait(delay):
            self.check()
            with self.lock:
                delay = .015 if self.until is None else min(.015, max(0., self.until-self.clock()))

    def close(self):
        self.closed.set()
        with self.lock:
            self._stop()
