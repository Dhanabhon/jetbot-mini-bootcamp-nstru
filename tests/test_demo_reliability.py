"""Repeatable slow demos, one-shot instructor routes and no-motion cases."""
from unittest.mock import Mock

import pytest

from jetbot_nstru import fsm
from jetbot_nstru.app import route_code
from jetbot_nstru.app.core import Context
from jetbot_nstru.app.driving import Driving, MotionCheck
from jetbot_nstru.app.studio import RacePanel
from studio_demo import Course, DemoRace
from test_app import line_frame
from test_race import FakeKey, press
from test_race_course import LANE, MARKER, TEE, make_panel

CFG = fsm.MissionConfig(demo=True, align=True, think=.5, sign_timeout=7., search=True)


def test_sign_memory_and_pause_do_not_transfer_to_another_junction():
    state, _ = fsm.step(fsm.MissionState(), LANE._replace(sign="LEFT"), 0, CFG)
    for t in [1, 2, 3]:
        state, _ = fsm.step(state, LANE, t, CFG)
    bad, cmd = fsm.step(state, LANE._replace(sign="RIGHT"), 3.5, CFG)
    assert bad.mode == fsm.FAILED and cmd.kind == "stop"
    expired, cmd = fsm.step(state, MARKER, 7.1, CFG)
    assert expired.mode == fsm.FAILED and cmd.kind == "stop"
    state, cmd = fsm.step(state, MARKER, 4, CFG)
    assert state.mode == fsm.THINK and cmd.kind == "stop"
    assert fsm.step(state, MARKER, 4.49, CFG)[1].kind == "stop"
    state, cmd = fsm.step(state, MARKER, 4.5, CFG)
    assert state.mode == fsm.CROSS and state.after_cross == "LEFT"


def test_line_search_requires_recent_direction_and_stops():
    lost = LANE._replace(line_found=False, shape="lost")
    state, _ = fsm.step(fsm.MissionState(), LANE._replace(error=-.4), 1., CFG)
    for cfg in [CFG._replace(search=False), CFG._replace(demo=False)]:
        assert fsm.step(state, lost, 1.1, cfg)[0].mode == fsm.FOLLOW
    state, cmd = fsm.step(state, lost, 1.1, CFG)
    assert state.mode == fsm.SEARCH and cmd.kind == "stop"
    assert fsm.step(state, lost, 1.2, CFG)[1].kind == "stop"
    cmd = fsm.step(state, lost, 1.45, CFG)[1]
    assert cmd.left < 0 < cmd.right
    assert fsm.step(state, lost, 1.86, CFG)[0].mode == fsm.FAILED
    aligned, cmd = fsm.step(state, LANE, 1.5, CFG)
    assert aligned.mode == fsm.ALIGN and cmd.kind == "stop"
    for i in range(3):
        aligned, cmd = fsm.step(aligned, LANE, 1.6+i*.05, CFG)
    assert aligned.mode == fsm.FOLLOW and cmd.kind == "follow"


def test_parking_rejects_skew_before_t():
    state, _ = fsm.step(fsm.MissionState(mode=fsm.PARK_APPROACH), LANE._replace(error=.4), 0, CFG)
    state, cmd = fsm.step(state, TEE, .1, CFG)
    assert state.mode == fsm.FAILED and cmd.display == "PARK ANGLE"


def test_stall_never_trips_when_watching_and_pauses_on_static_floor(tmp_path):
    check = MotionCheck()
    for t in range(12):
        assert not check.stalled(line_frame(), t, None, fsm.FOLLOW)
    p, _ = make_panel(tmp_path, "full")
    for i in range(170):
        _, motors = p.step(line_frame(), .3+i*.05, 20)
    assert p.paused and motors is None and any(k == "STALL" for _, k, _ in p.events)


@pytest.mark.parametrize("stage,expected", [("left", (.2, 0)), ("right", (0, .2)),
                                           ("launch", (.2, .2)), ("pivot", (-.2, .2))])
def test_calibration_needs_key_and_explicit_confirmation(tmp_path, stage, expected):
    save, key = Mock(), FakeKey()
    p = RacePanel(Context({}, robot=Mock(), save=save), key=key, log_path=str(tmp_path/"log.csv"))
    p.handle("/set", {"practice":"calibrate"})
    p.handle("/trial", {"stage":stage, "power":20})
    p.step(line_frame(), 0, 20)
    with pytest.raises(ValueError):
        p.handle("/confirm_motor", {})
    p.handle("/start", {})
    assert p.step(line_frame(), .1, 20)[1] is None
    assert press(p, key, .2)[1] == expected
    assert p.step(line_frame(), .7, 20)[1] is None
    save.assert_not_called()
    p.handle("/confirm_motor", {})
    save.assert_called_once_with(motor_calibration={stage:20})
    assert not list(tmp_path.glob("*.csv"))


def test_calibrated_power_never_exceeds_ceiling():
    d = Driving(Context({"max_speed":.24, "motor_calibration":{"launch":23, "left":19, "right":21}}), True)
    assert d.apply((.12,.14),.18,0) == (.18,.18)
    assert d.apply((0.,.14),.18,.5) == (0.,.18)
    assert d.apply((.44,.46),.24,1) == (.24,.24)


def test_authorised_route_is_one_use_and_never_scores(tmp_path, monkeypatch):
    monkeypatch.setattr(route_code, "TOKEN", tmp_path/"route.code")
    p = RacePanel(Context({},robot=Mock()), key=FakeKey(),log_path=str(tmp_path/"log.csv"))
    p.handle("/set", {"practice":"route"})
    p.detector = Mock(side_effect=RuntimeError("AI unavailable"))
    p.step(line_frame(), 0, 20)
    assert not p.state()["can_arm"]
    code = route_code.issue()
    with pytest.raises(ValueError):
        p.handle("/program", {"route":["RIGHT"], "code":code})
    route = ["LEFT","STRAIGHT","RIGHT","PARKING"]
    p.handle("/program", {"route":route,"code":code})
    assert not route_code.consume(code)
    p.handle("/start", {})
    press(p, p.key, .1)
    c = Course("route", route)
    for i in range(650):
        t = .25+i*.05
        _, motors = p.step(c.frame(t),t,20)
        c.advance(motors,.05)
        if not p.running:
            break
    assert p.run_state.mode == fsm.DONE
    assert p.result is None and not list(tmp_path.glob("*.csv"))
    assert p.driving.index == 4 and not p.state()["can_arm"]
    p.detector.assert_not_called()


@pytest.mark.parametrize("profile", ["demo", "standard", "competition"])
def test_modes(tmp_path, profile):
    p=DemoRace(Context({}),key=False,log_path=str(tmp_path/"run.csv"))
    assert p.driving.profile == "demo"
    p.handle("/set", {"practice":"nstru","profile":profile})
    p.handle("/start", {})
    c = Course("nstru")
    for i in range(800):
        t=i*.05
        _, motors = p.step(c.frame(t),t,20)
        c.advance(motors,.05)
        if not p.running:
            break
    assert p.run_state.mode == fsm.DONE
    assert any(k == "THINK" for _,k,_ in p.events) == (profile=="demo")
    assert sum(k=="ALIGN" for _,k,_ in p.events) == 2


def test_early_sign_at_sixteen_percent(tmp_path):
    p=DemoRace(Context(dict(max_speed=.16,min_speed=.12,kp=.23,kd=.025)),key=False,log_path=str(tmp_path/"log.csv"))
    p.handle("/set", {"practice":"nstru"})
    p.handle("/start", {})
    c=Course("nstru")
    for i in range(1000):
        t=i/20
        frame=c.frame(t)
        if c.index == 1 and c.distance > .15:
            frame[:130] = 226
        _, motors=p.step(frame,t,20)
        c.advance(motors,.05)
        if not p.running:
            break
    assert p.run_state.mode == fsm.DONE, p.events
    assert [x for _,k,x in p.events if k=="GO"][1] == "LEFT"
