"""Playwright fixture, loopback only. No hardware or operator data."""
import tempfile
import time
from pathlib import Path
from unittest.mock import Mock
import numpy as np

from jetbot_nstru.app.core import Context
from jetbot_nstru.app.ai_health import AIHealth
from jetbot_nstru.app.teacher import Teacher
from jetbot_nstru.app.studio import Controller, Workshop, ManualPanel, MaintenancePanel, RacePanel, studio_page
from jetbot_nstru.studio import RobotDiscovery
from jetbot_nstru.viz import MjpegServer
from studio_demo import Track

with tempfile.TemporaryDirectory() as folder:
    (Path(folder) / "robot.conf").write_text("2")
    discovery = RobotDiscovery(folder)
    ctx = Context({}, robot=Mock(), battery=lambda:12.2, beep=Mock(return_value=True), oled=Mock(), save=lambda **data: None)
    key = Mock()
    key.pressed.return_value = False
    health = ctx.ai_health = AIHealth(Path(folder), Mock())
    health.sensors.sample.return_value = dict(inputMv=4896,freeMiB=2498,tempC=36)
    health.start()
    teacher = Teacher(ctx, folder)
    teacher.models[1] = dict(method="full-v1",count=202,accuracy=.95,validation=39,
                             center=np.zeros(512),weights=np.zeros((512,6)))
    def slow_once(frame):
        time.sleep(2.1)
        teacher.features = lambda f: np.zeros(512)
        return np.zeros(512)
    teacher.features = slow_once
    panels = [ManualPanel(ctx), teacher, RacePanel(ctx, key=key), MaintenancePanel(ctx)]
    panels[-1]._execute = Mock()
    panels[-1]._refresh = Mock()
    panels[-1].units = {"jetbot-studio":"active", "nvargus-daemon":"active",
                        "nstru_status":"inactive", "jetbot-setup":"missing"}
    panels[-1].checked = True
    app = Workshop(panels, ctx)
    gate = Controller(app, discovery)

    def post(path, data):
        if path == "/test/ram":
            health.sensors.sample.return_value = dict(inputMv=4896, freeMiB=data["ram"], tempC=36)
            return {}
        if path == "/test/key":
            key.pressed.return_value = data["down"]
            return {}
        return gate.post(path, data)

    page = studio_page("Studio Test", panels, discovery.info["deviceId"])
    with MjpegServer(port=18081, bind="127.0.0.1", page=page, on_get=discovery.get, on_post=post) as server:
        track = Track()
        while True:
            picture, motors = gate.step(track.frame(), time.monotonic(), 20)
            server.push(picture)
            discovery.frame_processed()
            time.sleep(.05)
