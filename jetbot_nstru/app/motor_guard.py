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

    def _stop(self):
        self.robot.stop()
        self.until = None

    def apply(self, motors, until):
        with self.lock:
            if self.tripped:
                raise RuntimeError("Studio motor timeout")
            if motors is None or self.clock() >= until:
                if self.until is not None:
                    self._stop()
                return
            self.until = until
            self.robot.set_motors(*motors)

    def check(self):
        with self.lock:
            if self.until is not None and self.clock() >= self.until:
                self.tripped = True
                self._stop()

    def _watch(self):
        while not self.closed.wait(.015):
            self.check()

    def close(self):
        self.closed.set()
        with self.lock:
            self._stop()
