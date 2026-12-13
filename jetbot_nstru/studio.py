"""Read-only discovery for provisioned robots. No GPIO imports on the desktop."""
import json
import os
import time
import uuid
from pathlib import Path


def identity(directory=None):
    folder = Path(directory) if directory else Path.home() / ".jetbot-nstru"
    number = int((folder / "robot.conf").read_text().strip())
    if not 1 <= number <= 99:
        raise ValueError("Invalid robot.conf number")
    path = folder / "studio.id"
    if not path.exists():
        tmp = path.with_suffix(".tmp")
        tmp.write_text(str(uuid.uuid4()))
        os.replace(str(tmp), str(path))
    return dict(apiVersion=1, deviceId=str(uuid.UUID(path.read_text().strip())),
                ssid="JETBOT-{:02d}".format(number))


class Discovery:
    def __init__(self, info, clock=time.monotonic):
        self.info = info
        self.clock = clock
        self.last_frame = None

    def frame_processed(self):
        self.last_frame = self.clock()

    def get(self, path):
        if path not in ("/api/v1/info", "/api/v1/health"):
            return None
        last = self.last_frame
        status = "starting" if last is None else "ready" if self.clock() - last < 2 else "stale"
        data = dict(self.info, status=status) if path.endswith("/info") else dict(status=status)
        return "application/json", json.dumps(data).encode()


class RobotDiscovery(Discovery):
    def __init__(self, directory=None):
        import hashlib
        self.digest = lambda s: hashlib.sha256(s.encode()).hexdigest()
        self.directory = Path(directory) if directory else Path.home() / ".jetbot-nstru"
        super().__init__(identity(self.directory))
        nickname = self.directory / "studio.name"
        if nickname.exists():
            self.info["nickname"] = nickname.read_text().strip()[:24]
        self.file = self.directory / "studio.owner"
        self.owner = self.file.read_text().strip() if self.file.exists() else None

    @property
    def paired(self):
        return bool(self.owner)

    def authorized(self, token):
        import secrets
        return self.paired and secrets.compare_digest(self.owner, self.digest(token))

    def approve(self, token):
        if self.paired:
            raise ValueError("จับคู่แล้ว")
        self.replace_owner(token)

    def replace_owner(self, token):
        """Commit the new digest before revoking the old session in memory."""
        tmp = self.file.with_suffix(".new")
        tmp.write_text(self.digest(token))
        os.replace(str(tmp), str(self.file))
        self.owner = self.digest(token)
