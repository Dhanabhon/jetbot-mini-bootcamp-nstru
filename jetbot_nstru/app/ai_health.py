"""Read Jetson telemetry outside the camera lock and retain bounded AI diagnostics."""
import json
import os
import queue
import threading
import time
from pathlib import Path

# Studio's admission limits, not estimates of battery charge or hardware trip points.
# Admission before spawning torch needs room for the whole encoder. Once
# resident, only budget for the current workload on the Nano's shared RAM.
LOAD_MIB, TRAIN_MIB, READ_MIB = 2304, 704, 640
HOT_C, LOW_MV = 80, 4750
MAX_LOG = 256 * 1024


def read(path):
    try:
        return path.read_text().strip()
    except (OSError, UnicodeError):
        return ""


def number(path):
    value = read(path)
    return int(value) if value.isdigit() else None


class Sensors:
    def __init__(self, root=Path("/")):
        self.memory = root/"proc/meminfo"
        self.temps = [p/"temp" for p in (root/"sys/class/thermal").glob("thermal_zone*")
                      if read(p/"type") in ("CPU-therm", "GPU-therm")]
        self.input = None
        for pattern in ("bus/iio/devices/iio:device*", "bus/i2c/drivers/ina3221x/*/iio:device*"):
            for dev in (root/"sys").glob(pattern):
                for name in dev.glob("rail_name_*"):
                    if read(name) == "POM_5V_IN":
                        self.input = dev/("in_voltage" + name.name.split("_")[-1] + "_input")
                        return

    def sample(self):
        mem = None
        for line in read(self.memory).splitlines():
            parts = line.split()
            if len(parts) >= 2 and parts[0] == "MemAvailable:" and parts[1].isdigit():
                mem = int(parts[1]) // 1024
                break
        temps = [v for v in map(number, self.temps) if v is not None and v <= 150000]
        mv = number(self.input) if self.input else None
        return dict(freeMiB=mem, tempC=round(max(temps)/1000., 1) if temps else None, inputMv=mv)


def problem(values, minimum=READ_MIB):
    if not values:
        return "รอข้อมูลระบบจาก Jetson"
    mv, temp, ram = values["inputMv"], values["tempC"], values["freeMiB"]
    if mv is not None and mv < LOW_MV:
        return "ไฟเข้า Jetson ต่ำกว่า 4.75 V ตรวจแหล่งจ่ายไฟ"
    if temp is not None and temp >= HOT_C:
        return "Jetson ร้อนเกินไป พักรถให้เย็นก่อน"
    if ram is None:
        return "อ่าน RAM ว่างไม่ได้ ตรวจระบบก่อนใช้ AI"
    if ram < minimum:
        return "RAM ว่างไม่พอ ปิดโปรแกรมอื่นบนรถแล้วลองใหม่"
    return ""


class AIHealth:
    """Only the sampler writes to disk. Never include training data or credentials."""
    def __init__(self, directory, sensors=None):
        self.path = Path(directory)/"studio-ai.jsonl"
        self.sensors = sensors or Sensors()
        self.runtime = None
        self.last = None
        self.updated = float("-inf")
        self.events = queue.Queue(maxsize=64)
        self.log_ok = True
        self.recent = []
        self.until = 0.
        self.stop = threading.Event()

    def start(self):
        threading.Thread(target=self._run, name="studio-health", daemon=True).start()

    def current(self):
        return self.last if time.monotonic()-self.updated < 3 else None

    def minimum(self):
        return self.runtime.minimum() if self.runtime else LOAD_MIB

    def snapshot(self):
        v = self.current()
        minimum = self.minimum()
        return dict(values=v, minimum=minimum, issue=problem(v, minimum), logOK=self.log_ok, events=self.recent)

    def event(self, name, slot=None):
        try:
            self.events.put_nowait((name, slot))
        except queue.Full:
            self.log_ok = False

    def record(self, name, slot=None):
        now = time.monotonic()
        row = dict(time=time.strftime("%Y-%m-%d %H:%M:%S"), uptime=round(now, 2),
                   event=name, slot=slot, sensors=self.last, minimum=self.minimum())
        if name != "sample":
            self.recent = (self.recent+[row])[-8:]
        try:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            if self.path.exists() and self.path.stat().st_size >= MAX_LOG:
                self.path.replace(str(self.path)+".1")
            fd = os.open(str(self.path), os.O_APPEND | os.O_CREAT | os.O_WRONLY | os.O_NOFOLLOW, 0o600)
            with os.fdopen(fd, "a") as f:
                # After abrupt power loss the previous line may be incomplete.
                if name == "service_start" and os.fstat(f.fileno()).st_size:
                    f.write("\n")
                f.write(json.dumps(row, separators=(",", ":"))+"\n")
                f.flush()
                if name != "sample":
                    os.fsync(f.fileno())
        except OSError:
            self.log_ok = False

    def _run(self):
        try:
            if self.path.is_file() and not self.path.is_symlink():
                with self.path.open("rb") as f:
                    f.seek(max(0, self.path.stat().st_size-8192))
                    for line in f:
                        try:
                            row = json.loads(line)
                            if isinstance(row, dict) and row.get("event") not in (None, "sample"):
                                self.recent = (self.recent+[row])[-6:]
                        except (ValueError, UnicodeError):
                            continue
        except OSError:
            self.log_ok = False
        event, slot = "service_start", None
        previous = None
        while not self.stop.is_set():
            self.last = self.sensors.sample()
            self.updated = time.monotonic()
            issue = problem(self.last, self.minimum())
            if event:
                self.record(event, slot)
                if event in ("prepare", "training", "race_ai"):
                    self.until = self.updated+12
            if issue != previous and (issue or previous):
                self.record("resource_limit" if issue else "resources_ok")
            elif not event and self.updated < self.until:
                self.record("sample")
            previous = issue
            try:
                event, slot = self.events.get(timeout=.5)
            except queue.Empty:
                event, slot = None, None
