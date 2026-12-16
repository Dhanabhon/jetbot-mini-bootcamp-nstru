"""Local-only Studio test track. Never opens a camera, GPIO or motor driver."""
import argparse
import math
import os
import tempfile
import threading
import sys
import time

import cv2
import numpy as np

from jetbot_nstru.app.page import replace_required
from jetbot_nstru.app.core import CameraRate, Context
from jetbot_nstru.app.studio import Workshop, ManualPanel, CameraPanel, Tuning, studio_page
from jetbot_nstru.app.live import live_routes
from jetbot_nstru.app.race import RacePanel, TrimPanel, LinePanel
from jetbot_nstru.app.teacher import Teacher
from jetbot_nstru.studio import Discovery
from jetbot_nstru.viz import MjpegServer


class Track:
    """Approximate differential drive on a sine curve. Not calibrated for physical cars."""
    def __init__(self):
        self.x = self.y = self.yaw = 0.

    def advance(self, motors, dt):
        left, right = motors or (0., 0.)
        self.yaw += (left - right) * dt * 2.0
        distance = (left + right) * dt * .24
        self.x += distance * math.sin(self.yaw)
        self.y += distance * math.cos(self.yaw)

    def frame(self):
        frame = np.full((240, 320, 3), 226, dtype=np.uint8)
        points = []
        for row in range(240):
            ahead = 40. / (row + 50)
            offset = .085 * math.sin((self.y + ahead) * 4) - self.x - ahead * math.sin(self.yaw)
            points.append((int(160 + offset * (row + 80) * 2), row))
        cv2.polylines(frame, [np.array(points, dtype=np.int32)], False, (28, 28, 28), 23)
        for row in range(55, 241, 30):
            offset = int((self.y * 210) % 30)
            cv2.line(frame, (0, row + offset), (319, row + offset), (198, 198, 198), 1)
        cv2.putText(frame, "DEMO  X %+.2f  Y %+.2f" % (self.x, self.y), (10, 21),
                    cv2.FONT_HERSHEY_SIMPLEX, .45, (158, 90, 16), 1, cv2.LINE_AA)
        return frame


def draw_sign(frame, label, now):
    if label == "none":
        return
    x, y = 160 + int(18*math.sin(2*now)), 86 + int(9*math.cos(2*now))
    r = 34 + int(4*math.sin(3*now))
    white, blue = (255, 255, 255), (235, 82, 22)
    if label == "parking":
        cv2.rectangle(frame, (x-r, y-r), (x+r, y+r), blue, -1)
        cv2.putText(frame, "P", (x-17, y+19), cv2.FONT_HERSHEY_SIMPLEX, 1.6, white, 5)
    elif label == "stop":
        cv2.circle(frame, (x, y), r, (18, 22, 230), -1)
        cv2.putText(frame, "STOP", (x-25, y+6), cv2.FONT_HERSHEY_SIMPLEX, .57, white, 2)
    else:
        cv2.circle(frame, (x, y), r, blue, -1)
        if label == "straight":
            cv2.arrowedLine(frame, (x, y+21), (x, y-21), white, 7, tipLength=.42)
        else:
            side = 1 if label == "right" else -1
            cv2.line(frame, (x, y+19), (x, y-9), white, 7)
            cv2.arrowedLine(frame, (x, y-9), (x+side*21, y-9), white, 7, tipLength=.55)


class Course:
    """Synthetic camera for race practice. Travel and turn progress use wheel commands."""
    route = ("straight", "left", "none", "right", "stop", "parking", "T")

    def __init__(self, practice, route=()):
        self.practice = practice
        if practice == "route":
            self.route = tuple(item.lower() for item in route) + ("T",)
        elif practice == "nstru":
            self.route = ("none", "left", "none", "right", "none", "parking", "T")
        elif practice != "full":
            self.route = (practice,)
        self.index = 0
        self.distance = self.rotation = 0.

    def advance(self, motors, dt):
        left, right = motors or (0., 0.)
        self.distance += max(0., left + right) * dt / 2
        label = self.route[self.index]
        if label in ("left", "right"):
            # Only a pivot changes the exit branch. Small trim differences on
            # the approach must not rotate a synthetic intersection.
            if left * right < 0:
                self.rotation += (right-left) * dt * (1 if label == "left" else -1)
            if self.rotation < .32:
                return
        elif self.distance < .69 or label in ("T", "park", "line", "sign"):
            return
        if self.index + 1 < len(self.route):
            self.index += 1
            self.distance = self.rotation = 0.

    def _bar(self, frame, y):
        cv2.line(frame, (0, y), (319, y), (24,)*3, 18)

    def frame(self, now, scene="none"):
        label = self.route[self.index]
        frame = np.full((240, 320, 3), 226, dtype=np.uint8)
        cv2.putText(frame, "DEMO  %d/%d" % (self.index+1, len(self.route)), (8, 20),
                    cv2.FONT_HERSHEY_SIMPLEX, .45, (158, 90, 16), 1)
        if label in ("left", "right") and (self.distance > .96 or self.rotation <= -.32):
            return frame
        if .035 < abs(self.rotation) < .32:
            # The old line leaves one edge and the exit lane approaches from the other.
            side = 1 if label == "left" else -1
            turn = abs(self.rotation)
            offset = turn if turn < .16 else turn - .32
            # The exit remains off-centre until the vehicle faces that branch.
            x = 160 + side * (1 if offset > 0 else -1) * int(62 + abs(offset) * 1000)
            cv2.line(frame, (x + side*55, 0), (x, 239), (24,)*3, 21)
            return frame
        if label in ("T", "park"):
            y = int(166 + (self.distance-.32)*470)
            cv2.line(frame, (160, y), (160, 239), (24,)*3, 21)
            self._bar(frame, y)
            return frame
        frame[:, 150:171] = 24
        if label == "sign":
            draw_sign(frame, scene if scene != "none" else "left", now)
        elif label != "line" and self.rotation < .32:
            y = int(180 + (self.distance-.55)*660)
            self._bar(frame, y)
            cv2.rectangle(frame, (99, y-25), (131, y+25), (0, 210, 0), -1)
            if .08 < self.distance < .54 and self.practice in ("full", "nstru"):
                draw_sign(frame, label, now)
        return frame


class DemoRace(RacePanel):
    title = "แข่งจำลอง"
    simulator = studio = True
    practices = RacePanel.practices + ("nstru", "route", "calibrate")
    controls = replace_required(RacePanel.controls,
        ('</select>', '<option value="nstru">ซ้อมสนาม NSTRU</option><option value="calibrate">สอบเทียบมอเตอร์</option><option value="route">เส้นทางวิทยากร</option></select>', 1))

    def _snapshot(self):
        state = super()._snapshot()
        state["key"] = "กด Space เพื่อหยุดรถจำลอง"
        return state


class DriveTimeline:
    """Apply the old wheel command until the new image has been processed."""

    def __init__(self):
        self.world = None
        self.motors = None
        self.last = self.deadline = 0.

    def advance(self, world, now):
        if self.world is world and self.motors:
            dt = min(now, self.deadline) - self.last
            if dt > 0:
                world.advance(self.motors, dt)
        else:
            self.motors = None
        self.world, self.last = world, now

    def apply(self, world, motors, captured, completed, stop_at=None):
        self.advance(world, completed)
        self.deadline = captured + .30
        if stop_at is not None:
            self.deadline = min(self.deadline, stop_at)
        self.motors = motors if completed < self.deadline else None


def serve(directory, launch=False, port=18080, camera_ms=50, processing_ms=0):
    title = "ทดลอง สนามจำลอง (บันทึกชั่วคราว)"
    ctx = Context({}, save=lambda **data: ctx.params.update(data), battery=lambda: 12.1)
    teacher = Teacher(ctx, directory, demo=True)
    panels = [ManualPanel(ctx), TrimPanel(ctx), CameraPanel(ctx), LinePanel(ctx), Tuning(ctx), teacher,
              DemoRace(ctx, key=False, log_path=os.path.join(directory, "demo.csv"))]
    app = Workshop(panels, ctx)
    app.device_id = "demo-local"
    live = live_routes(app, title, "DEMO")
    discovery = Discovery(dict(apiVersion=1, deviceId="demo-local", ssid="JETBOT-DEMO"))
    track = Track()
    race = panels[-1]
    course = Course("full")
    def handle(path, data):
        if path == "/reset-track":
            with app.gate:
                app.handle("/halt", {})
                track.__init__()
            return {}
        return app.handle(path, data)

    with MjpegServer(port=port, bind="127.0.0.1", page=studio_page(title, panels, "demo-local", demo=True), on_post=handle,
                     on_get=lambda path: discovery.get(path) or live(path)) as server:
        print(f"DEMO http://127.0.0.1:{port}/   Ctrl+C to stop", flush=True)
        if launch:
            import webbrowser
            webbrowser.open(f"http://127.0.0.1:{port}/")
        clock = CameraRate(time.monotonic()-camera_ms/1000., 1000./camera_ms)
        drive = DriveTimeline()
        while True:
            with app.gate:
                now = time.monotonic()
                if app.active == "mission":
                    if race.started is None or course.practice != race.practice:
                        course = Course(race.practice, race.driving.route)
                    drive.advance(course, now)
                    frame = course.frame(now, teacher.scene)
                    world = course
                else:
                    drive.advance(track, now)
                    frame = track.frame()
                    if app.active == "camera":
                        draw_sign(frame, "left", now)
                        cv2.rectangle(frame, (206, 160), (241, 195), (22, 156, 48), -1)
                    if app.active == "signs":
                        draw_sign(frame, teacher.scene, now)
                    world = track
                if processing_ms:
                    time.sleep(processing_ms/1000.)
                image, motors = app.step(frame, now, clock.sample(now))
                stop_at = race.motor_stop_at if world is course else None
                drive.apply(world, motors, now, time.monotonic(), stop_at)
            server.push(image)
            discovery.frame_processed()
            time.sleep(max(0., camera_ms/1000. - (time.monotonic() - now)))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--open", action="store_true", help="Open the demo in your browser")
    parser.add_argument("--child", action="store_true")
    parser.add_argument("--port", type=int, default=18080)
    parser.add_argument("--camera-ms", type=int, default=50, help="Target interval between frames")
    parser.add_argument("--processing-ms", type=int, default=0, help="Extra processing delay per frame")
    args = parser.parse_args()
    if not 1 <= args.camera_ms <= 1000 or not 0 <= args.processing_ms <= 1000:
        parser.error("Use 1–1000 ms for the camera and 0–1000 ms for processing")
    if args.child:
        def parent_watch():
            sys.stdin.buffer.read()
            import _thread
            _thread.interrupt_main()
        threading.Thread(target=parent_watch, daemon=True).start()
    try:
        with tempfile.TemporaryDirectory() as folder:
            serve(folder, args.open, args.port, args.camera_ms, args.processing_ms)
    except KeyboardInterrupt:
        pass
