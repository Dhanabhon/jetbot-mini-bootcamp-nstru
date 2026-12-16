"""Debug view: draw what the robot sees and decides, then show it in a notebook or a browser.

Overlays are drawn on the robot so trainees see exactly what the code used.
Written for Python 3.6 (JetPack 4 on Jetson Nano): no dataclasses, no `X | None`.

Notebook (robot standing still, tuning thresholds):
    image = ipywidgets.Image(format="jpeg")
    image.value = encode_jpeg(draw_overlay(frame, state))

Browser (robot driving):
    server = MjpegServer(port=8080).start()   # open http://<robot-ip>:8080
    server.push(draw_overlay(frame, state))   # call every loop; extra frames are dropped

A tool can serve its own page and take JSON from it with page= and on_post=
(see notebooks/solutions/03_line_tuner.py).
"""
import ipaddress
import json
import socket
import threading
import time
from functools import lru_cache
from http.server import BaseHTTPRequestHandler, HTTPServer
from socketserver import ThreadingMixIn
from urllib.parse import urlsplit
from typing import Callable, List, NamedTuple, Optional, Tuple

import cv2
import numpy as np

from .line import Box
from .signs import Detection

# BGR
LINE_ROI_COLOR = (39, 159, 239)
STEERING_COLOR = (136, 234, 77)
JUNCTION_COLOR = (65, 177, 255)
CENTROID_COLOR = (74, 75, 226)
SIGN_BOX_COLOR = (89, 196, 151)
TEXT_COLOR = (232, 239, 241)
FONT = cv2.FONT_HERSHEY_SIMPLEX
FONT_SCALE = 0.4
HUD_ROW_HEIGHT = 16
MAX_POST_BYTES = 4096  # settings from a page are tiny; refuse anything bigger


class VizState(NamedTuple):
    """Everything the overlay can show. Leave a field as None to hide it."""

    fsm_state: str = ""
    line_roi: Optional[Box] = None
    cx: Optional[int] = None  # line centroid x; None while the line is lost
    cy: Optional[int] = None  # row to draw the centroid on; defaults to the ROI middle
    steer: Optional[float] = None
    motor_left: Optional[float] = None
    motor_right: Optional[float] = None
    sign: Optional[Detection] = None
    fps: Optional[float] = None
    steering_roi: Optional[Box] = None
    junction_roi: Optional[Box] = None


def hud_lines(state: VizState) -> List[str]:
    """Text rows for the top-left HUD. ASCII only: cv2.putText cannot draw Thai.

    At most two short rows, so the HUD does not cover signs in the top of the frame.
    Line error and sign label are drawn next to the centroid and sign box instead.
    """
    status = []
    if state.fsm_state:
        status.append(state.fsm_state)
    if state.fps is not None:
        status.append("{:.0f} fps".format(state.fps))
    control = []
    if state.steer is not None:
        control.append("steer {:+.2f}".format(state.steer))
    if state.motor_left is not None:
        control.append("L {:.2f}".format(state.motor_left))
    if state.motor_right is not None:
        control.append("R {:.2f}".format(state.motor_right))
    return ["  ".join(row) for row in (status, control) if row]


@lru_cache(maxsize=8)
def _dashes(box):
    """Cache the fixed road perimeter. One OpenCV call draws all four sides."""
    x, y, w, h = box
    right, bottom = x + w - 1, y + h - 1
    horizontal = [[(i, row), (min(i+8, right), row)]
                  for row in (y, bottom) for i in range(x, right, 18)]
    vertical = [[(col, i), (col, min(i+8, bottom))]
                for col in (x, right) for i in range(y, bottom, 18)]
    return tuple(np.asarray(segment, dtype=np.int32) for segment in horizontal + vertical)


def draw_overlay(frame: np.ndarray, state: VizState) -> np.ndarray:
    """Return a copy of a BGR frame with ROI, centroid, sign box and HUD drawn on it."""
    out = frame.copy()
    height, width = out.shape[:2]
    center_x = width // 2

    if state.line_roi is not None:
        x, y, roi_w, roi_h = state.line_roi
        if state.steering_roi is None:
            cv2.rectangle(out, (x, y), (x + roi_w - 1, y + roi_h - 1), LINE_ROI_COLOR, 2)
        else:
            # Draw dashes last so both colours survive even at identical heights.
            sx, sy, sw, sh = state.steering_roi
            cv2.rectangle(out, (sx, sy), (sx+sw-1, sy+sh-1), STEERING_COLOR, 2)
            if state.junction_roi is not None:
                cv2.polylines(out, _dashes(state.junction_roi), False, JUNCTION_COLOR, 2)
            # Point at the selected top edge in this exact frame, independently
            # of the slower page status refresh.
            cv2.rectangle(out, (x, y-8), (x+15, y+8), (0, 0, 0), -1)
            cv2.fillConvexPoly(out, np.array([(x+4, y-5), (x+11, y), (x+4, y+5)], np.int32), TEXT_COLOR)
        cv2.line(out, (center_x, y), (center_x, y + roi_h - 1), TEXT_COLOR, 1)
        if state.cx is None:
            _label(out, "LINE LOST", (x + (18 if state.steering_roi else 4), y + 14), CENTROID_COLOR)

    if state.cx is not None:
        cy = state.cy if state.cy is not None else _default_cy(state.line_roi, height)
        cv2.line(out, (center_x, cy), (state.cx, cy), CENTROID_COLOR, 2)
        cv2.circle(out, (state.cx, cy), 5, CENTROID_COLOR, -1)
        error = "err {:+d}".format(state.cx - center_x)
        label_x = state.cx + 8
        if state.steering_roi:
            text_w = cv2.getTextSize(error, FONT, FONT_SCALE, 1)[0][0]
            if label_x + text_w + 2 >= width:
                label_x = state.cx - text_w - 8
        _label(out, error, (label_x, cy - 8), CENTROID_COLOR)

    if state.sign is not None:
        x, y, box_w, box_h = state.sign.box
        cv2.rectangle(out, (x, y), (x + box_w, y + box_h), SIGN_BOX_COLOR, 2)
        text = "{} {:.2f}".format(state.sign.label, state.sign.confidence)
        _label(out, text, (x, max(HUD_ROW_HEIGHT, y - 4)), SIGN_BOX_COLOR)

    for row, text in enumerate(hud_lines(state)):
        _label(out, text, (6, HUD_ROW_HEIGHT * (row + 1)), TEXT_COLOR)
    return out


def with_mask(overlay: np.ndarray, mask: np.ndarray) -> np.ndarray:
    """Stack the threshold mask under the overlay, scaled to the same width."""
    mask_bgr = cv2.cvtColor(mask, cv2.COLOR_GRAY2BGR) if mask.ndim == 2 else mask
    width = overlay.shape[1]
    height = max(1, int(round(mask_bgr.shape[0] * width / mask_bgr.shape[1])))
    return np.vstack([overlay, cv2.resize(mask_bgr, (width, height))])


def encode_jpeg(image: np.ndarray, quality: int = 70) -> bytes:
    ok, buf = cv2.imencode(".jpg", image, [cv2.IMWRITE_JPEG_QUALITY, quality])
    if not ok:
        raise RuntimeError("JPEG encoding failed for image of shape {}".format(image.shape))
    return buf.tobytes()


def _default_cy(line_roi: Optional[Box], frame_height: int) -> int:
    if line_roi is None:
        return frame_height - 20
    return line_roi[1] + line_roi[3] // 2


def _label(image: np.ndarray, text: str, origin: Tuple[int, int], color) -> None:
    """Draw text on a black box so it stays readable on any floor."""
    (text_w, text_h), baseline = cv2.getTextSize(text, FONT, FONT_SCALE, 1)
    x, y = origin
    cv2.rectangle(image, (x - 2, y - text_h - 2), (x + text_w + 2, y + baseline), (0, 0, 0), -1)
    cv2.putText(image, text, (x, y), FONT, FONT_SCALE, color, 1, cv2.LINE_AA)


_PAGE = b"""<!doctype html><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>JetBot debug view</title>
<body style="margin:0;background:#111;display:flex;justify-content:center">
<img src="/stream" style="max-width:100%;height:auto;image-rendering:pixelated" alt="JetBot camera">
</body>"""


def host_allowed(host: Optional[str]) -> bool:
    """True if the Host header names this robot by IP address, localhost or its own hostname.

    DNS rebinding points an attacker's domain at 10.42.0.1, so the browser treats that page as the same origin
    as the tuner. Its requests still carry the attacker's domain in Host, and that is what this refuses.
    """
    name = urlsplit("//" + (host or "")).hostname
    if not name:
        return False
    try:
        ipaddress.ip_address(name)
        return True
    except ValueError:
        own = socket.gethostname().lower()
        return name.lower() in ("localhost", own, own + ".local")


class _ThreadingServer(ThreadingMixIn, HTTPServer):
    daemon_threads = True  # a viewer left open must not keep the kernel alive
    allow_reuse_address = True  # re-running the notebook cell can rebind the port


class MjpegServer:
    """Serve the latest frame as an MJPEG stream, capped at max_fps.

    JPEG encoding is the expensive part on a Jetson Nano, so push() drops frames
    above max_fps instead of slowing the control loop.
    """

    def __init__(self, port: int = 8080, max_fps: float = 10.0, quality: int = 70, page: bytes = _PAGE,
                 on_post: Optional[Callable[[str, dict], Optional[dict]]] = None,
                 on_get: Optional[Callable[[str], Optional[Tuple[str, bytes]]]] = None,
                 bind: str = "0.0.0.0"):
        """on_post(path, data) gets each POSTed JSON object and returns the JSON reply,
        None for an unknown path (404), or raises ValueError/TypeError for bad input (400).
        on_get(path) serves extra read-only GET paths as (content_type, body), or None for 404."""
        if max_fps <= 0:
            raise ValueError("max_fps must be positive, got {}".format(max_fps))
        self._min_interval = 1.0 / max_fps
        self._quality = quality
        self._page = page
        self._on_post = on_post
        self._on_get = on_get
        self._jpeg = None  # type: Optional[bytes]
        self._last_push = float("-inf")
        self._stopped = False
        self._cond = threading.Condition()
        self._httpd = _ThreadingServer((bind, port), _make_handler(self))
        self._thread = threading.Thread(target=self._httpd.serve_forever, daemon=True)

    @property
    def port(self) -> int:
        return self._httpd.server_address[1]

    def start(self) -> "MjpegServer":
        self._thread.start()
        return self

    def stop(self) -> None:
        with self._cond:
            self._stopped = True
            self._cond.notify_all()
        if self._thread.is_alive():  # shutdown() blocks forever if serve_forever never ran
            self._httpd.shutdown()
        self._httpd.server_close()

    def __enter__(self) -> "MjpegServer":
        return self.start()

    def __exit__(self, *exc) -> None:
        self.stop()

    def push(self, image: np.ndarray) -> bool:
        """Offer a frame. Returns True if it was encoded and sent, False if throttled."""
        now = time.monotonic()
        if now - self._last_push < self._min_interval:
            return False
        jpeg = encode_jpeg(image, self._quality)
        with self._cond:
            self._jpeg = jpeg
            self._last_push = now
            self._cond.notify_all()
        return True

    def _wait_frame(self, previous: Optional[bytes], timeout: float = 2.0) -> Optional[bytes]:
        with self._cond:
            self._cond.wait_for(
                lambda: self._stopped or (self._jpeg is not None and self._jpeg is not previous),
                timeout,
            )
            return None if self._stopped else self._jpeg


def _make_handler(server: MjpegServer):
    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *args):
            pass  # keep notebook output clean

        def _foreign_host(self) -> bool:
            if host_allowed(self.headers.get("Host")):
                return False
            self.send_error(403, "unknown Host, open the page by the robot's IP address")
            return True

        def do_GET(self):
            if self._foreign_host():
                return
            path = urlsplit(self.path).path  # a page may add ?t=... to reopen the stream
            if path == "/":
                self._send(200, "text/html; charset=utf-8", server._page)
            elif path == "/stream":
                self._stream()
            else:
                reply = server._on_get(path) if server._on_get is not None else None
                if reply is None:
                    self.send_error(404)
                else:
                    self._send(200, *reply)

        def do_POST(self):
            if self._foreign_host():
                return
            if server._on_post is None:
                self.send_error(404)
                return
            # A JSON content type makes browsers send a CORS preflight, which this server never answers, and a
            # foreign Origin is refused, so a page from another site cannot drive the robot.
            if self.headers.get("Content-Type", "").split(";")[0].strip().lower() != "application/json":
                self.send_error(415, "Content-Type must be application/json")
                return
            origin = self.headers.get("Origin")
            if origin and urlsplit(origin).netloc != self.headers.get("Host"):
                self.send_error(403, "cross-origin request refused")
                return
            try:
                length = int(self.headers.get("Content-Length", 0))
                if not 0 <= length <= MAX_POST_BYTES:
                    raise ValueError("body must be 0..{} bytes".format(MAX_POST_BYTES))
                data = json.loads(self.rfile.read(length).decode("utf-8") or "{}")
                if not isinstance(data, dict):
                    raise ValueError("body must be a JSON object")
                reply = server._on_post(self.path, data)
            except (ValueError, TypeError) as exc:  # bad JSON is a ValueError too
                self._send(400, "application/json", json.dumps({"error": str(exc)}).encode())
                return
            if reply is None:
                self.send_error(404)
            else:
                self._send(200, "application/json", json.dumps(reply).encode())

        def _send(self, code, content_type, body):
            self.send_response(code)
            self.send_header("Content-Type", content_type)
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def _stream(self):
            self.send_response(200)
            self.send_header("Content-Type", "multipart/x-mixed-replace; boundary=frame")
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            previous = None
            try:
                while True:
                    jpeg = server._wait_frame(previous)
                    if jpeg is None:
                        return  # server stopped
                    if jpeg is previous:
                        continue  # timed out with no new frame
                    previous = jpeg
                    header = "--frame\r\nContent-Type: image/jpeg\r\nContent-Length: {}\r\n\r\n"
                    self.wfile.write(header.format(len(jpeg)).encode() + jpeg + b"\r\n")
            except (BrokenPipeError, ConnectionResetError):
                return  # viewer closed the tab

    return Handler
