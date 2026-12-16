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
    app.handle("/mission/set", {"practice":"rehearsal"})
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
        app.handle("/mission/set", {"practice":"full"})
        if mode != "ai":
            with pytest.raises(ValueError):
                app.handle("/mission/start", {})
        app.handle("/mission/set", {"practice":"full" if mode=="ai" else "rehearsal"})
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
    assert t.applied_config.adaptive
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


def test_whole_car_sets_restore_compare_and_preserve_policy(lesson):
    import numpy as np
    app, r, _ = lesson
    t = app.teacher
    t.models[1] = {"weights":np.ones((2, 2)), "center":np.ones(2)}
    t.mode, t.active, t.applied_votes = "ai", 1, 3
    r.detector = t.detect
    r.driving.values = {"left":24, "pivot":22}
    r.settings["park_speed"] = .15
    app.ctx.pid["max_speed"] = .59
    app.ctx.trim = app.ctx.trim._replace(left_gain=.89)
    app.ctx.line = app.ctx.line._replace(roi_top=.63)
    save = dict(action="save", slot=1, name="ช้า")
    load = dict(action="load", slot=1, confirm=True)
    app.handle("/mission/preset", save)
    with pytest.raises(ValueError):
        app.handle("/mission/preset", save)
    assert "presets" not in app.live()["mission"]
    app.handle("/mission/defaults", {"confirm":True})
    app.handle("/mission/preset", load)
    assert t.applied_config.adaptive
    assert t.active == 1 and t.mode == "ai" and r.voter.min_votes == 3
    assert app.ctx.trim.left_gain == .89 and app.ctx.line.roi_top == .63
    assert app.panels["pid"].driver.settings["max_speed"] == .59
    assert r.settings["park_speed"] == .15 and r.driving.values["left"] == 24
    assert r.driving.profile=="nstru" and not r.running and r.camera_at is None
    assert any(k=="เข้าจอด" and level=="warn" for k,_,level in r.state()["checks"])
    app.handle("/mission/start", {})
    with pytest.raises(ValueError):
        app.handle("/mission/preset", load)
    r.started, r.elapsed = 0., 18.
    r._finish("done", True)
    assert r.state()["presets"][0]["last"]["time"] == 18.
    t.models[1]["weights"][0,0] = .1
    r.settings["park_speed"] = .28
    with pytest.raises(ValueError):
        app.handle("/mission/preset", load)
    assert r.settings["park_speed"] == .28


def test_search_and_parking_caps(lesson):
    from jetbot_nstru import fsm
    from test_app import BLANK
    app, r, _ = lesson
    app.handle("/mission/set", {"practice":"park", "park_speed":.15})
    r.driving.values = dict(left=24,right=24,pivot=26,launch=30)
    app.handle("/mission/start", {})
    _, motors = r.step(line_frame(), 1., 20)
    assert motors == (.15,.15)
    r.run_state = fsm.MissionState(mode=fsm.SEARCH, entered_at=1., side=1)
    assert r.step(BLANK,1.1,20)[1] is None
    assert r.step(BLANK,1.3,20)[1] == (.26,-.26)
    assert r.step(BLANK,1.63,20)[1] is None
    assert not r.running
    assert r.driving.search_power(.20) == 0


def test_pause_preserves_fresh_sign_and_parking_only(tmp_path):
    from test_race_course import make_panel
    from jetbot_nstru import fsm
    r, _ = make_panel(tmp_path, "full")
    r.run_state = fsm.MissionState(pending="LEFT", pending_until=4., remembered=1.)
    r._pause("test")
    r._resume(2.)
    assert r.run_state.pending == "LEFT" and r.run_state.pending_until == 4.
    r._pause("test")
    r._resume(5.)
    assert not r.run_state.pending
    r.run_state = fsm.MissionState(mode=fsm.PARK_OFFSET, count=3)
    r._pause("test")
    r._resume(6.)
    assert r.run_state.mode == fsm.PARK_APPROACH and not r.run_state.count
    assert r.step(line_frame(), 6.1, 20)[1] is not None


def test_train_then_complete_scored_ai_course(tmp_path):
    """End-to-end synthetic signs using the desktop demo feature extractor."""
    import threading
    import cv2
    from studio_demo import Course, draw_sign
    from jetbot_nstru import sign_learning as ml

    ctx = Context({}, battery=lambda: 12.)
    race = DemoRace(ctx, key=False, log_path=str(tmp_path/"race.csv"))
    teacher = Teacher(ctx, tmp_path, True)
    app = Workshop([race, Tuning(ctx), teacher], ctx)
    for label in ml.NAMES:
        (tmp_path/label).mkdir(exist_ok=True)
        for i in range(40):
            frame = Course("full").frame(0.)
            draw_sign(frame, label, i*.23)
            assert cv2.imwrite(str(tmp_path/label/("%02d.jpg" % i)), frame)
    teacher.models[1] = ml.fit(tmp_path, teacher.features, 30, 1.5, True, threading.Event(), lambda _: None)
    teacher.handle("/preview", dict(slot=1))
    teacher.step(Course("full").frame(0.), ctx.clock(), 20)
    teacher.handle("/deploy", dict(mode="ai"))
    app.handle("/mission/start", {})
    course = Course("full")
    for i in range(800):
        now = i/20.
        _, motors = app.step(course.frame(now), now, 20)
        course.advance(motors, .05)
        if not race.running:
            break
    assert race.scored and race.result["finished"] and motors is None
    assert race.junctions == ["ตรงไป", "LEFT", "ตรงไป", "RIGHT", "STOP", "PARKING"]
    assert (tmp_path/"race.csv").exists()
