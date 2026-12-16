"""Keep torch and the CUDA context out of the long-lived Studio service."""
import socket
import subprocess
import sys

import cv2
import numpy as np

from .. import cnn

SIZE = cnn.INPUT_SIZE
VECTOR_BYTES = 512 * 4


def receive(channel, count):
    result = bytearray()
    while len(result) < count:
        part = channel.recv(count - len(result))
        if not part:
            raise EOFError("encoder disconnected")
        result.extend(part)
    return result


def serve(channel):
    from ..sign_learning import Features
    features = Features(False)
    first = True
    while True:
        try:
            frame = receive(channel, SIZE * SIZE * 3)
        except EOFError:
            return
        vector = features(np.frombuffer(frame, np.uint8).reshape(SIZE, SIZE, 3))
        if first:
            # Return unused CPU weight buffers after the first GPU transfer.
            # Trim once, never in the live loop.
            if sys.platform == "linux":
                import ctypes
                trim = getattr(ctypes.CDLL(None), "malloc_trim", None)
                if trim:
                    trim(0)
            first = False
        channel.sendall(np.asarray(vector, dtype=np.float32).reshape(512).tobytes())


class Encoder:
    """One local worker, one request at a time. Never start a process from race.detect."""
    def __init__(self):
        self.process = self.channel = None
        self.failed = False

    def unavailable(self):
        process = self.process
        return self.failed or (process is not None and process.poll() is not None)

    def _start(self):
        parent, child = socket.socketpair()
        with child:
            try:
                fd = child.fileno()
                self.process = subprocess.Popen(
                    [sys.executable, "-m", "jetbot_nstru.app.ai_encoder", str(fd)],
                    cwd=cnn.REPO_ROOT, pass_fds=(fd,), stdin=subprocess.DEVNULL)
            except Exception:
                parent.close()
                raise
        self.channel = parent

    def __call__(self, frame):
        if self.failed:
            raise RuntimeError("คืน RAM แล้วเลือกโมเดลใหม่")
        try:
            if self.process is None:
                self._start()
                self.channel.settimeout(90)
            image = cv2.resize(frame, (SIZE, SIZE))
            if image.dtype != np.uint8 or image.shape != (SIZE, SIZE, 3):
                raise ValueError("ภาพจากกล้องไม่ถูกต้อง")
            self.channel.sendall(image.tobytes())
            output = receive(self.channel, VECTOR_BYTES)
            self.channel.settimeout(.25)
            return np.frombuffer(output, np.float32)
        except Exception:
            # A partial response cannot be reused for another frame. No implicit
            # cold restart (especially during a race) after a transport failure.
            self.failed = True
            raise

    def release(self):
        if self.channel is not None:
            self.channel.close()
        p = self.process
        if p is not None:
            try:
                p.wait(timeout=2)
            except subprocess.TimeoutExpired:
                p.kill()
                p.wait(timeout=3)
        self.process = self.channel = None
        self.failed = False


if __name__ == "__main__":
    with socket.socket(fileno=int(sys.argv[1])) as connection:
        serve(connection)
