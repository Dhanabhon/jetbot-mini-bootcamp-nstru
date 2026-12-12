import json
import uuid
from urllib.request import urlopen

import pytest

from jetbot_nstru.studio import Discovery, identity
from jetbot_nstru.viz import MjpegServer


def test_identity_survives_restart_and_renumber(tmp_path):
    config = tmp_path / "robot.conf"
    config.write_text("3\n")
    first = identity(tmp_path)
    assert first["ssid"] == "JETBOT-03"
    assert uuid.UUID(first["deviceId"]).version == 4
    assert first == identity(tmp_path)
    config.write_text("8")
    assert identity(tmp_path) == dict(first, ssid="JETBOT-08")


@pytest.mark.parametrize("bad", ["0", "100", "no", ""])
def test_unprovisioned_robot_not_started(tmp_path, bad):
    (tmp_path / "robot.conf").write_text(bad)
    with pytest.raises(ValueError):
        identity(tmp_path)
    assert not (tmp_path / "studio.id").exists()


def test_discovery_http_and_stale_frames(tmp_path):
    (tmp_path / "robot.conf").write_text("01")
    now = [0]
    info = identity(tmp_path)
    api = Discovery(info, clock=lambda: now[0])
    assert api.get("/live") is None
    with MjpegServer(port=0, on_get=api.get) as server:
        def get(path):
            with urlopen("http://127.0.0.1:{}/api/v1/{}".format(server.port, path), timeout=3) as r:
                return json.load(r)
        assert get("health") == {"status": "starting"}
        api.frame_processed()
        assert get("info") == dict(info, status="ready")
        now[0] = 2
        assert get("info") == dict(info, status="stale")
        api.frame_processed()
        assert get("health") == {"status": "ready"}


def test_demo_steering_changes_line_and_stop_freezes_it():
    from studio_demo import Track
    from jetbot_nstru.line import detect_line, LineConfig
    track = Track()
    before = detect_line(track.frame(), LineConfig())
    track.advance((0.5, -0.5), 0.1)
    after = detect_line(track.frame(), LineConfig())
    assert before.found and after.found and after.cx < before.cx
    track.advance(None, 1.0)
    assert detect_line(track.frame(), LineConfig()).cx == after.cx
