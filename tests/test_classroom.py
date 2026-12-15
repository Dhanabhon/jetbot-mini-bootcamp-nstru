"""The public Workshop path is shared by the paired controller and demo server."""
import json
import pytest
from jetbot_nstru.app import classroom
from jetbot_nstru.app.core import Context
from jetbot_nstru.app.studio import Workshop, Tuning, LinePanel, TrimPanel, RacePanel
from jetbot_nstru.app.teacher import Teacher
from studio_demo import DemoRace
from test_race import FakeKey
from test_app import line_frame
from unittest.mock import Mock


@pytest.fixture
def lesson(tmp_path, monkeypatch):
    now = [0.]
    ctx = Context({}, save=lambda **data: ctx.params.update(data), battery=lambda:12., clock=lambda:now[0])
    race = DemoRace(ctx, key=False, log_path=str(tmp_path/"race_log.csv"))
    app = Workshop([race, Tuning(ctx), LinePanel(ctx), TrimPanel(ctx), Teacher(ctx, tmp_path, True)], ctx, ctx.clock)
    monkeypatch.setattr(classroom, "verify", lambda value: value == "fixture")
    return app, race, now


def test_team_policy_and_tunable_power(lesson):
    app, r, _ = lesson
    assert r.driving.profile == "nstru" and r.driving.ceiling == .35
    for data in [dict(profile="competition"), dict(wait=False), dict(search=False),
                 dict(practice="route"), dict(sign_timeout=2), dict(practice="calibrate",profile="demo")]:
        with pytest.raises(ValueError):
            app.handle("/mission/set", data)
    with pytest.raises(ValueError):
        app.handle("/mission/program", {"route":["PARKING"]})
    app.handle("/select", {"panel":"pid"})
    for maximum in [1., .91, .12, .35]:
        app.handle("/pid/set", dict(max_speed=maximum))
        assert r.driving.ceiling == maximum
        assert r.driving.apply((1., -.2), maximum, 0)[0] == maximum
    app.handle("/select", {"panel":"mission"})
    app.handle("/mission/set", dict(turn_speed=.42, turn_confirm=5, approach_speed=.21))
    app.handle("/mission/start", {})
    assert r.cfg.demo and r.cfg.search and r.cfg.align and r.cfg.think == .5
    assert r.cfg.sign_timeout == 7 and r.cfg.turn_speed == .42 and r.cfg.turn_confirm == 5
    with pytest.raises(ValueError):
        app.handle("/mission/defaults", dict(confirm=True))


def test_instructor_timeout_and_token(lesson):
    app, r, now = lesson
    for _ in range(5):
        with pytest.raises(ValueError):
            app.handle("/mission/unlock", dict(password="wrong"))
    with pytest.raises(ValueError):
        app.handle("/mission/unlock", dict(password="fixture"))
    now[0] += 31
    token = app.handle("/mission/unlock", dict(password="fixture"))["lesson"]
    assert token not in str(app.handle("/ping", {}))
    for path in ["/mission/set", "/mission/start", "/mission/program"]:
        with pytest.raises(ValueError):
            app.handle(path, {"profile":"competition"})
    app.handle("/mission/set", dict(profile="competition", _lesson=token))
    app.handle("/mission/set", dict(practice="route", _lesson=token))
    app.handle("/mission/program", dict(route=["PARKING"], _lesson=token))
    now[0] += 301
    app.handle("/ping", {})
    assert r.driving.profile == "nstru" and r.practice == "full" and not r.driving.route_until
    with pytest.raises(ValueError):
        app.handle("/mission/set", dict(profile="standard", _lesson=token))


def test_score_log_and_reset(lesson, tmp_path):
    app, r, _ = lesson
    t = app.teacher
    t.models[1] = {"accuracy":1, "count":1, "validation":1}
    t.preview, t.scores, t.last = 1, [1.], 0.
    for mode in ["hybrid", "classic", "ai"]:
        app.handle("/select", {"panel":"signs"})
        t.preview, t.scores, t.last = 1, [1.], 0.
        app.handle("/signs/deploy", dict(mode=mode))
        app.handle("/select", {"panel":"mission"})
        app.handle("/mission/start", {})
        r.started = 0.
        r._finish("test", True)
        assert bool(r.result) == (mode=="ai")
        assert (tmp_path/"race_log.csv").exists() == (mode=="ai")
    detail = json.loads(next(row[2] for row in r.events if row[1]=="TUNING"))
    assert detail["profile"] == "nstru" and detail["pid"]["max_speed"] == .35
    assert "TUNING" in (tmp_path/"race_events.csv").read_text()
    token = app.handle("/mission/unlock", {"password":"fixture"})["lesson"]
    app.handle("/mission/start", {"_lesson":token})
    r.started = 0.
    r._finish("demo", True)
    assert not r.result and len((tmp_path/"race_log.csv").read_text().splitlines()) == 2
    app.handle("/mission/lock", {})
    app.handle("/mission/set", {"turn_speed":.55})
    with pytest.raises(ValueError):
        app.handle("/mission/defaults", {})
    app.handle("/mission/defaults", {"confirm":True})
    assert 1 in t.models and t.active is None and t.mode=="classic"
    assert r.ctx.params["max_speed"] == .35 and r.settings["turn_speed"] != .55


def test_expiry_cancels_armed_robot(tmp_path, monkeypatch):
    now = [0.]
    ctx = Context({}, robot=Mock(), battery=lambda:12., clock=lambda:now[0])
    key = FakeKey()
    r = RacePanel(ctx, key=key, log_path=str(tmp_path/"race_log.csv"))
    app = Workshop([r], ctx, ctx.clock)
    monkeypatch.setattr(classroom, "verify", lambda value: True)
    token = app.handle("/mission/unlock", {})["lesson"]
    app.step(line_frame(), 0., 20)
    assert app.handle("/mission/start", {"_lesson":token})["armed"]
    now[0] = 301
    app.handle("/ping", {})
    assert not r.armed and not r.running and r.driving.profile == "nstru"
