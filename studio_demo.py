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
from jetbot_nstru.app.race import RacePanel, TrimPanel, LinePanel, SignPanel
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


def serve(directory, launch=False):
    title = "DEMO · สนามจำลอง · บันทึกชั่วคราว"
    ctx = Context({}, save=lambda **data: ctx.params.update(data), battery=lambda: 12.1)
    panels = [ManualPanel(ctx), TrimPanel(ctx), LinePanel(ctx), Tuning(ctx), SignPanel(ctx, directory),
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
                image, motors = app.step(track.frame(), now, 20.)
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
