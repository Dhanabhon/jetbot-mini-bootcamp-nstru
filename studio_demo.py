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

from jetbot_nstru.app.core import Context
from jetbot_nstru.app.studio import Workshop, ManualPanel, Tuning, studio_page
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
        dx, dy = {"left": (-21, 0), "right": (21, 0), "straight": (0, -21)}[label]
        cv2.arrowedLine(frame, (x-dx, y-dy), (x+dx, y+dy), white, 7, tipLength=.42)


def serve(directory, launch=False):
    title = "DEMO · สนามจำลอง · บันทึกชั่วคราว"
    ctx = Context({}, save=lambda **data: ctx.params.update(data), battery=lambda: 12.1)
    teacher = Teacher(ctx, directory, demo=True)
    panels = [ManualPanel(ctx), TrimPanel(ctx), LinePanel(ctx), Tuning(ctx), teacher,
              RacePanel(ctx, key=False, log_path=os.path.join(directory, "demo.csv"))]
    app = Workshop(panels, ctx)
    live = live_routes(app, title, "DEMO")
    discovery = Discovery(dict(apiVersion=1, deviceId="demo-local", ssid="JETBOT-DEMO"))
    track = Track()
    def handle(path, data):
        if path == "/reset-track":
            with app.gate:
                app.handle("/halt", {})
                track.__init__()
            return {}
        return app.handle(path, data)

    with MjpegServer(port=18080, bind="127.0.0.1", page=studio_page(title, panels, "demo-local", demo=True), on_post=handle,
                     on_get=lambda path: discovery.get(path) or live(path)) as server:
        print("DEMO http://127.0.0.1:18080/   Ctrl+C to stop", flush=True)
        if launch:
            import webbrowser
            webbrowser.open("http://127.0.0.1:18080/")
        last = time.monotonic()
        while True:
            now = time.monotonic()
            with app.gate:
                frame = track.frame()
                if app.active in ("signs", "mission"):
                    draw_sign(frame, teacher.scene, now)
                image, motors = app.step(frame, now, 20.)
                track.advance(motors, min(.1, now - last))
            last = now
            server.push(image)
            discovery.frame_processed()
            time.sleep(max(0., .05 - (time.monotonic() - now)))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--open", action="store_true", help="Open the demo in your browser")
    parser.add_argument("--child", action="store_true")
    args = parser.parse_args()
    if args.child:
        def parent_watch():
            sys.stdin.buffer.read()
            import _thread
            _thread.interrupt_main()
        threading.Thread(target=parent_watch, daemon=True).start()
    try:
        with tempfile.TemporaryDirectory() as folder:
            serve(folder, args.open)
    except KeyboardInterrupt:
        pass
