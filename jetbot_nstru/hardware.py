"""Everything that touches the real JetBot Mini: motors, CSI camera, OLED, battery, buzzer.

Kept apart from the vision and control code so those run and test on a laptop.

VERIFY ON ROBOT marks values that come from the Yahboom / NVIDIA JetBot images but have not
been checked on a bootcamp robot yet. Module 1 has a cell that prints Yahboom's own code so the
instructor can confirm or fix them before the bootcamp.
"""
import logging
import threading

import cv2

log = logging.getLogger(__name__)

# VERIFY ON ROBOT: Yahboom's expansion board MCU, read by its battery display.
BATTERY_I2C_BUS = 1
BATTERY_I2C_ADDRESS = 0x1B
BATTERY_REGISTER = 0x00
BATTERY_SCALE = 13.3 / 1023.0  # raw 10-bit reading to volts
FULL_BATTERY_VOLTAGE = 12.6  # 3S Li-ion, from the syllabus


def open_robot():
    """Motor driver with set_motors(left, right) and stop(), values in -1..1."""
    try:
        from jetbotmini import Robot  # Yahboom JetBot Mini image (VERIFY ON ROBOT)
    except ImportError:
        from jetbot import Robot  # NVIDIA JetBot image
    return Robot()


def gstreamer_pipeline(width: int = 320, height: int = 240, fps: int = 30, flip: int = 0,
                       lock_exposure: bool = True) -> str:
    """CSI camera pipeline that always hands OpenCV the newest frame (drop=true, 1 buffer).

    Capture at the sensor's native 1280x720 and let the GPU scale down, which keeps the full 77 degree view.
    """
    lock = " aelock=true awblock=true" if lock_exposure else ""  # VERIFY ON ROBOT: needs L4T 32.4+
    return (
        "nvarguscamerasrc{lock} ! "
        "video/x-raw(memory:NVMM), width=1280, height=720, framerate={fps}/1 ! "
        "nvvidconv flip-method={flip} ! video/x-raw, width={w}, height={h}, format=BGRx ! "
        "videoconvert ! video/x-raw, format=BGR ! appsink drop=true max-buffers=1"
    ).format(lock=lock, fps=fps, flip=flip, w=width, h=height)


class CsiCamera:
    """IMX219 through GStreamer. Use as a context manager so the camera is always released."""

    def __init__(self, width: int = 320, height: int = 240, fps: int = 30, flip: int = 0,
                 lock_exposure: bool = True):
        self.width = width
        self.height = height
        self._cap = cv2.VideoCapture(gstreamer_pipeline(width, height, fps, flip, lock_exposure), cv2.CAP_GSTREAMER)
        if not self._cap.isOpened() and lock_exposure:
            log.warning("camera refused aelock/awblock, opening with auto exposure")
            self._cap = cv2.VideoCapture(gstreamer_pipeline(width, height, fps, flip, False), cv2.CAP_GSTREAMER)
        if not self._cap.isOpened():
            raise RuntimeError(
                "Cannot open the CSI camera. Another notebook may still hold it: shut down that "
                "kernel, or run `sudo systemctl restart nvargus-daemon`, then try again."
            )

    def read(self):
        ok, frame = self._cap.read()
        if not ok:
            raise RuntimeError("Camera returned no frame. Check the ribbon cable and restart the kernel.")
        return frame

    def release(self) -> None:
        self._cap.release()

    def __enter__(self) -> "CsiCamera":
        return self

    def __exit__(self, *exc) -> None:
        self.release()


class Oled:
    """128x32 SSD1306 on I2C bus 0 (address 0x3C), as used by the JetBot stats screen.

    Confirmed on a JetBot Mini with `i2cdetect`: the OLED answers on bus 0, while the expansion
    board MCU (0x1B) sits on bus 1.

    Run `sudo systemctl stop nstru_status jetbotmini_stats` first, or the status service overwrites the screen.
    """

    def __init__(self, i2c_bus: int = 0, height: int = 32):
        import Adafruit_SSD1306
        from PIL import Image, ImageDraw, ImageFont

        model = Adafruit_SSD1306.SSD1306_128_32 if height == 32 else Adafruit_SSD1306.SSD1306_128_64
        self._display = model(rst=None, i2c_bus=i2c_bus, gpio=1)  # gpio=1 skips the reset pin
        self._display.begin()
        self._image = Image.new("1", (self._display.width, self._display.height))
        self._draw = ImageDraw.Draw(self._image)
        self._small = ImageFont.load_default()
        try:
            self._big = ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf", 22)
        except IOError:
            self._big = self._small
        self.clear()

    def clear(self) -> None:
        self._draw.rectangle((0, 0, self._display.width, self._display.height), fill=0)
        self._display.image(self._image)
        self._display.display()

    def show(self, text: str, big: bool = True) -> None:
        """Show one big word (a sign name) or up to 4 small lines separated by newlines."""
        self._draw.rectangle((0, 0, self._display.width, self._display.height), fill=0)
        if big:
            self._draw.text((0, 4), text, font=self._big, fill=255)
        else:
            for row, line in enumerate(text.split("\n")[:4]):
                self._draw.text((0, row * 8), line, font=self._small, fill=255)
        self._display.image(self._image)
        self._display.display()


def _board_bus():
    try:
        from smbus import SMBus
    except ImportError:
        from smbus2 import SMBus
    return SMBus(BATTERY_I2C_BUS)


def read_battery_voltage() -> float:
    """Battery voltage in volts. VERIFY ON ROBOT: register and scale come from Yahboom's battery display."""
    bus = _board_bus()
    try:
        high, low = bus.read_i2c_block_data(BATTERY_I2C_ADDRESS, BATTERY_REGISTER, 2)
    finally:
        bus.close()
    return ((high << 8) + low) * BATTERY_SCALE


BUZZER_REGISTER = 0x06  # Yahboom's own app (yahboom-jetbotmini.py) writes 1 = on, 0 = off here

_buzzer_warned = []  # non-empty once the missing-buzzer warning has been logged


def set_buzzer(on: bool) -> None:
    """Switch the expansion-board buzzer on or off. Yahboom's Robot class has no buzzer attribute."""
    bus = _board_bus()
    try:
        bus.write_byte_data(BATTERY_I2C_ADDRESS, BUZZER_REGISTER, 1 if on else 0)
    finally:
        bus.close()


def beep(robot=None, duration: float = 0.1) -> bool:
    """Sound the buzzer without blocking the control loop. Returns False if the buzzer can't be reached.

    `robot` is unused and kept so the notebooks' `beep(robot)` calls still work. A missing buzzer is
    logged once instead of crashing the mission loop.
    """
    try:
        set_buzzer(True)
    except (ImportError, OSError) as exc:
        if isinstance(exc, ImportError):
            beep.error = "ไม่พบ smbus หรือ smbus2 สำหรับสั่ง Buzzer"
        elif isinstance(exc, FileNotFoundError):
            beep.error = "ไม่พบ " + (exc.filename or "อุปกรณ์ I2C") + " ตรวจไดรเวอร์ I2C และแพ็กเกจ smbus"
        elif isinstance(exc, PermissionError):
            beep.error = "บัญชี jetson ไม่มีสิทธิ์ใช้อุปกรณ์ I2C ของ Buzzer"
        else:
            beep.error = "ติดต่อ Buzzer ไม่ได้ ตรวจบอร์ดและสาย I2C (bus {})".format(BATTERY_I2C_BUS)
        if not _buzzer_warned:
            log.warning("buzzer unreachable on I2C bus %d: %s", BATTERY_I2C_BUS, exc)
            _buzzer_warned.append(True)
        return False
    threading.Timer(duration, set_buzzer, (False,)).start()
    return True


KEY1_PIN = 8  # BCM numbering, Key1_pin in Yahboom's yahboom-jetbotmini.py (tools/robot_setup.py checks it works)


class Key1:
    """KEY1 on the expansion board. Yahboom's code does not say which level means pressed, so the level read
    when this opens counts as "up" and any change from it as "down". Do not hold the key while the program starts."""

    def __init__(self, pin: int = KEY1_PIN):
        import RPi.GPIO as GPIO  # Jetson.GPIO installs under this name, as Yahboom's app uses it

        GPIO.setwarnings(False)
        GPIO.setmode(GPIO.BCM)
        GPIO.setup(pin, GPIO.IN)
        self._gpio, self._pin = GPIO, pin
        self._idle = GPIO.input(pin)

    def pressed(self) -> bool:
        return self._gpio.input(self._pin) != self._idle
