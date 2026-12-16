from unittest.mock import Mock

import pytest

from deployment.robot.provision import provision
from jetbot_nstru.app.core import Context
from jetbot_nstru.app.studio import ManualPanel, Workshop, Controller, RacePanel
from jetbot_nstru.studio import RobotDiscovery
from studio_setup import Setup


@pytest.fixture
def rig(tmp_path):
    (tmp_path / 'robot.conf').write_text('01')
    info = RobotDiscovery(tmp_path)
    now = [0.]
    def clock():
        return now[0]
    ctx = Context({}, robot=Mock(), oled=Mock(), clock=clock)
    key = Mock()
    key.pressed.return_value = False
    manual = ManualPanel(ctx)
    race = RacePanel(ctx, key=key, log_path=str(tmp_path / 'race.csv'))
    from test_app import line_frame
    race.step(line_frame(), now[0], 20)
    app = Workshop([manual, race], ctx, clock)
    control = Controller(app, info)
    creds = dict(_id=info.info['deviceId'], _token='a'*32, _client='b'*32)
    return control, creds, now


def test_press_approves_one_owner(rig, tmp_path):
    gate, auth, now = rig
    with pytest.raises(ValueError):
        gate.post('/manual/arm', auth.copy())
    assert gate.post('/pair', auth.copy())['pairCode']
    gate.key.pressed.return_value = True
    assert gate.step(None, 0., 20)[1] is None
    gate.key.pressed.return_value = False
    assert gate.step(None, .1, 20)[1] is None
    assert RobotDiscovery(tmp_path).authorized(auth['_token'])
    assert gate.post('/pair', auth.copy())['paired']
    assert gate.post('/ping', auth.copy())['active'] == 'manual'
    for bad in [dict(_id='other'), dict(_token='f'*32), dict(_client='c'*32)]:
        with pytest.raises(ValueError):
            gate.post('/manual/arm', dict(auth, **bad))


@pytest.mark.parametrize("speed", [10, 35, 100])
def test_hold_expiry_not_extended_by_polls(rig, speed):
    gate, auth, now = rig
    gate.discovery.approve(auth['_token'])
    token = gate.post('/manual/arm', auth.copy())['ticket']
    drive = dict(auth, key='w', ticket=token, speed=speed, seq=1)
    gate.post('/manual/drive', drive.copy())
    assert gate.step(None, 0., 20)[1] == (speed / 100., speed / 100.)
    now[0] = .29
    gate.post('/ping', auth.copy())
    now[0] = .31
    assert gate.step(None, .31, 20)[1] is None
    with pytest.raises(ValueError):
        gate.post('/manual/drive', dict(drive, seq=2))


@pytest.mark.parametrize("change", [dict(seq=1), dict(seq=2, speed=9), dict(seq=2, speed=101),
                                    dict(seq=2, speed=True), dict(seq=2, key="x")])
def test_discard_stale_or_invalid_commands(rig, change):
    gate, auth, now = rig
    gate.discovery.approve(auth['_token'])
    ticket = gate.post('/manual/arm', auth.copy())['ticket']
    data = dict(auth, ticket=ticket, key='d', seq=1, speed=25)
    gate.post('/manual/drive', data.copy())
    with pytest.raises(ValueError):
        gate.post('/manual/drive', dict(data, **change))
    assert gate.step(None, 0., 20)[1] is None


def test_lock_and_emergency_stop_while_paused(rig):
    gate, auth, _ = rig
    gate.discovery.approve(auth['_token'])
    gate.post('/select',dict(auth, panel="mission"))
    panel = gate.app.panels['mission']
    gate.post("/mission/start", auth.copy())
    panel._toggle(0)
    with pytest.raises(ValueError):
        gate.post('/select',dict(auth, panel="manual"))
    panel._toggle(.8)
    assert panel.paused
    with pytest.raises(ValueError):
        gate.post('/mission/set',dict(auth, turn_speed=.35))
    gate.post('/halt',auth.copy())
    assert not gate.app.racing()


def test_new_robot_confirmation_and_recovery():
    device = "a3f2"
    network = Mock(return_value=True)
    command = Mock(return_value=True)
    assert not provision(device,"test",network,Mock(side_effect=[103,1]),command)
    command.assert_not_called()
    assert provision(device,"test",network,Mock(side_effect=[103,0,0]),command)
    assert [call.args[0] for call in network.call_args_list] == ["JETBOT-SETUP-A3F2","JETBOT-03"]*2
    assert command.call_args.args[-1]=="jetbot-03"
    assert not provision(device,"test",network,Mock(return_value=0),command)


def test_setup_declines_wrong_robot_and_duplicate():
    setup=Setup("a3f2",3)
    for invalid in [dict(id="other",number=3),dict(id="a3f2",number=1)]:
        with pytest.raises(ValueError):
            setup.post('/setup',dict(invalid, alias='abc'))
    assert setup.post('/setup',dict(id='a3f2',number=3,alias='abc'))['ok']
    with pytest.raises(ValueError):
        setup.post('/setup',dict(id='a3f2',number=3,alias='abc'))


def test_stall_blocks_restarting_motion():
    from jetbot_nstru.app.motor_guard import MotorGuard
    now = [0.]
    robot = Mock()
    guard = MotorGuard(robot, clock=lambda: now[0])
    guard.apply((.1, .1), .3)
    now[0] = .301
    guard.check()
    robot.stop.assert_called_once()
    with pytest.raises(RuntimeError):
        guard.apply((.1, .1), 1.)
    assert robot.set_motors.call_count == 1


def test_studio_start_waits_for_a_fresh_key_press(rig):
    from test_app import line_frame
    gate, auth, now = rig
    gate.discovery.approve(auth['_token'])
    gate.post('/select', dict(auth, panel='mission'))
    panel = gate.app.panels['mission']
    frame = line_frame()

    def step(t, down):
        now[0] = t
        gate.key.pressed.return_value = down
        return gate.step(frame, t, 20)[1]

    assert step(.01, True) is None
    assert step(.09, False) is None
    assert not gate.post('/mission/start', auth.copy())['running']
    assert step(.4, False) is None and panel.started is None
    assert step(.6, True) is None
    assert step(.7, False) is not None
    assert panel.started == .7 and gate.app.racing()
    gate.post('/halt', auth.copy())
    assert step(1., True) is None
    assert step(1.1, False) is None and not panel.running


@pytest.mark.parametrize('cancel', ['/halt', '/mission/stop', '/select', '/release', 'timeout'])
def test_cancel_waiting_for_key(rig, cancel):
    from test_app import line_frame
    gate, auth, now = rig
    gate.discovery.approve(auth['_token'])
    gate.post('/select', dict(auth, panel='mission'))
    assert gate.post('/mission/start', auth.copy())['armed']
    if cancel == 'timeout':
        now[0] = 2.
        gate.step(line_frame(), now[0], 20)
    else:
        gate.post(cancel, dict(auth, panel='manual'))
    assert not gate.app.panels['mission'].state()['armed']


def test_race_requires_working_released_key(rig):
    gate, auth, _ = rig
    gate.discovery.approve(auth['_token'])
    gate.post('/select', dict(auth, panel='mission'))
    panel = gate.app.panels['mission']
    panel.key.pressed.return_value = True
    with pytest.raises(ValueError):
        gate.post('/mission/start', auth.copy())
    panel.key = None
    with pytest.raises(ValueError):
        gate.post('/mission/start', auth.copy())
    assert not panel.running and not panel.armed


@pytest.fixture
def maintenance(rig):
    from jetbot_nstru.app.maintenance import MaintenancePanel
    gate, auth, now = rig
    panel = MaintenancePanel(gate.app.ctx)
    gate.app.panels[panel.name] = panel
    gate = Controller(gate.app, gate.discovery)
    panel.refresh_at = float('inf')
    panel._execute = Mock()
    gate.discovery.approve(auth['_token'])
    gate.post('/select', dict(auth, panel=panel.name))
    gate.step(None, now[0], 20)
    return panel, gate, auth, now


@pytest.mark.parametrize("target", ["studio", "camera", "reboot"])
def test_maintenance_requires_owner_and_physical_confirmation(maintenance, target):
    from threading import Event
    panel, gate, auth, now = maintenance
    called = Event()
    panel._execute.side_effect = lambda action: called.set()
    path = '/maintenance/request'
    for change in [dict(_token='0'*32), dict(_client='0'*32), dict(target='ssh'), dict(target=None)]:
        with pytest.raises(ValueError):
            gate.post(path, dict(dict(auth, target=target), **change))
    gate.key.pressed.return_value = True
    with pytest.raises(ValueError):
        gate.post(path, dict(auth, target=target))
    gate.key.pressed.return_value = False
    assert gate.post(path, dict(auth, target=target))['pending'] == target
    assert not panel.busy
    gate.key.pressed.return_value = True
    assert gate.step(None, .1, 20)[1] is None
    panel._execute.assert_not_called()
    gate.key.pressed.return_value = False
    assert gate.step(None, .3, 20)[1] is None
    assert called.wait(1)
    panel._execute.assert_called_once_with(target)
    with pytest.raises(ValueError):
        gate.post('/select', dict(auth, panel='manual'))


@pytest.mark.parametrize("cancel", ["/halt", "/maintenance/cancel", "/release", "/select", "timeout", "disconnect"])
def test_maintenance_discards_request(maintenance, cancel):
    panel, gate, auth, now = maintenance
    gate.post('/maintenance/request', dict(auth, target='reboot'))
    if cancel == "timeout":
        now[0] = 20.
        gate.post('/ping', auth.copy())
    elif cancel == "disconnect":
        now[0] = 2.
    else:
        gate.post(cancel, dict(auth, panel='manual'))
    gate.key.pressed.return_value = True
    gate.step(None, now[0], 20)
    gate.key.pressed.return_value = False
    gate.step(None, now[0]+.1, 20)
    assert not panel.pending and not panel.busy
    panel._execute.assert_not_called()


def test_service_status_and_fixed_commands(monkeypatch):
    from jetbot_nstru.app import maintenance
    output = "Id=jetbot-studio.service\nActiveState=active\nLoadState=loaded\n\nId=jetbot-setup.service\nLoadState=not-found\nActiveState=inactive\n"
    monkeypatch.setattr(maintenance.subprocess, 'check_output', Mock(return_value=output))
    assert maintenance.services() == {'jetbot-studio': 'active', 'jetbot-setup': 'missing'}
    run = Mock()
    monkeypatch.setattr(maintenance.subprocess, 'run', run)
    maintenance.execute('camera')
    run.assert_called_once_with(['sudo', '-n', '/bin/systemctl', '--no-block', 'restart',
                                 'nvargus-daemon.service', 'jetbot-studio.service'], check=True, timeout=5)
    with pytest.raises(KeyError):
        maintenance.execute('unknown')
    assert run.call_count == 1


def transfer_request(gate, owner):
    gate.discovery.approve(owner['_token'])
    new = dict(owner, _token='c'*32, _client='d'*32)
    assert gate.post('/pair', new.copy()) == {'otherOwner': True}
    result = gate.post('/transfer', dict(new, action='request'))
    assert result['code'] in gate.app.ctx.oled_text
    return new


def test_transfer_needs_continuous_hold_and_revokes_old_owner(rig, tmp_path):
    gate, owner, now = rig
    new = transfer_request(gate, owner)
    with pytest.raises(ValueError):
        gate.post('/transfer', dict(new, _client='e'*32, action='cancel'))
    with pytest.raises(ValueError):
        gate.post('/transfer', dict(new, _token='f'*32, action='request'))
    gate.post('/ping', owner.copy())
    for tick in range(20):
        now[0] = tick * .25
        gate.key.pressed.return_value = tick != 6
        gate.post('/transfer', dict(new, action='poll'))
        assert gate.step(None, now[0], 20)[1] is None
        assert gate.discovery.authorized(owner['_token']) == (tick < 19)
    assert RobotDiscovery(tmp_path).authorized(new['_token'])
    assert gate.post('/ping', new.copy())['active'] == 'manual'
    assert gate.post('/ping', owner.copy()) == {'otherOwner': True}
    with pytest.raises(ValueError):
        gate.post('/manual/arm', owner.copy())


@pytest.mark.parametrize('cause', ['cancel', 'disconnect', 'owner-drive', 'timeout', 'lost-frames'])
def test_transfer_abort_keeps_owner(rig, cause):
    gate, owner, now = rig
    new = transfer_request(gate, owner)
    gate.key.pressed.return_value = True
    gate.step(None, 0, 20)
    if cause == 'cancel':
        gate.post('/transfer', dict(new, action='cancel'))
    if cause == 'owner-drive':
        gate.post('/manual/arm', owner.copy())
    if cause == 'lost-frames':
        for t in (1, 2, 3):
            now[0] = t
            gate.post('/transfer', dict(new, action='poll'))
    now[0] = 46 if cause == 'timeout' else 3.5
    gate.step(None, now[0], 20)
    assert gate.discovery.authorized(owner['_token'])
    if cause != 'lost-frames':
        assert gate.transfer is None


@pytest.mark.parametrize('block', ['arm', 'running', 'paused', 'manual', 'held', 'oled'])
def test_reject_transfer_while_busy_or_no_confirmation(rig, block):
    gate, owner, now = rig
    gate.discovery.approve(owner['_token'])
    race = gate.app.panels['mission']
    if block == 'arm':
        race.armed = True
    elif block in ('running', 'paused'):
        setattr(race, block, True)
    elif block == 'manual':
        gate.post('/manual/arm', owner.copy())
    elif block == 'held':
        gate.key.pressed.return_value = True
    else:
        gate.app.ctx.oled.show.side_effect = OSError()
    with pytest.raises(ValueError):
        gate.post('/transfer', dict(owner, _token='c'*32, action='request'))
    assert gate.transfer is None
    assert gate.discovery.authorized(owner['_token'])


def test_both_call_buttons_report_real_buzzer_failure(rig):
    gate, owner, _ = rig
    gate.discovery.approve(owner['_token'])
    beep = gate.app.ctx._beep = Mock(return_value=False, error="ตรวจ Buzzer")
    for path in ('/identify', '/manual/beep'):
        reply = gate.post(path, owner.copy())
        assert reply['message'] == 'ตรวจ Buzzer' and reply['level'] == 'bad'
        beep.assert_called_with(duration=.4)


def test_maintenance_beep_and_pending_action_are_exclusive(maintenance):
    panel, gate, owner, now = maintenance
    sound = gate.app.ctx._beep = Mock(return_value=True)
    assert gate.post('/maintenance/beep', owner.copy())['level'] == 'ok'
    sound.assert_called_once_with(duration=.4)
    gate.post('/maintenance/request', dict(owner, target='camera'))
    with pytest.raises(ValueError):
        gate.post('/maintenance/beep', owner.copy())
    with pytest.raises(ValueError):
        gate.post('/transfer', dict(owner, _token='c'*32, action='request'))
    assert sound.call_count == 1


def test_heartbeat_needs_fresh_reply_even_when_commands_arrive(rig):
    from jetbot_nstru.app.studio import Tuning
    from test_app import line_frame
    gate, auth, now = rig
    gate.discovery.approve(auth["_token"])
    driver = Tuning(gate.app.ctx)
    gate.app.panels["pid"] = driver

    def ping(ack=None):
        return gate.post("/ping", dict(auth, _ack=ack))

    gate.post("/select", dict(auth, panel="pid"))
    first = ping()
    assert not first["confirmed"]
    now[0] = .3
    second = ping(first["challenge"])
    assert second["confirmed"] and first["challenge"] != second["challenge"]
    gate.post("/pid/start", auth.copy())
    assert gate.step(line_frame(), now[0], 20)[1]
    # Lost responses: even valid slider updates and repeated echoes cannot renew the lease.
    for t in (.6, .9, 1.2, 1.5, 1.81):
        now[0] = t
        gate.post("/pid/set", dict(auth, kp=.25))
        assert not ping(first["challenge"])["confirmed"]
        motors = gate.step(line_frame(), t, 20)[1]
        assert (motors is None) == (t > 1.8)
    assert not gate.app.live()["connected"]
    with pytest.raises(ValueError):
        gate.post("/pid/start", auth.copy())
    stale = ping(second["challenge"])
    assert not stale["confirmed"]
    assert ping(stale["challenge"])["confirmed"]
    assert gate.step(line_frame(), now[0], 20)[1] is None
    assert not driver.driver.running
    gate.post("/pid/start", auth.copy())
    assert gate.step(line_frame(), now[0], 20)[1]


def test_key1_run_survives_one_way_loss_but_still_accepts_halt(rig):
    from test_app import line_frame
    gate, auth, now = rig
    gate.discovery.approve(auth["_token"])
    gate.post("/select", dict(auth, panel="mission"))
    challenge = gate.post("/ping", auth.copy())["challenge"]
    gate.post("/ping", dict(auth, _ack=challenge))
    gate.post("/mission/start", auth.copy())
    race = gate.app.panels["mission"]
    race._toggle(0)
    for i in range(1, 42):
        now[0] = i / 20.
        if i % 6 == 0:
            gate.post("/ping", dict(auth, _ack=challenge))
        gate.step(line_frame(), now[0], 20)
    assert race.running and race.key_run and not gate.app.live()["connected"]
    gate.post("/halt", auth.copy())
    assert not race.running


def test_same_operator_second_window_does_not_renew_or_take_control(rig):
    gate, auth, now = rig
    gate.discovery.approve(auth["_token"])
    first = gate.post("/ping", auth.copy())
    other = dict(auth, _client="e"*32)
    now[0] = 1.
    for path in ("/pair", "/ping"):
        assert gate.post(path, dict(other, _ack=first["challenge"])) == {"controlBusy": True}
    with pytest.raises(ValueError):
        gate.post("/manual/arm", other.copy())
    now[0] = 1.61
    assert not gate.app.live()["connected"]
    assert gate.post("/pair", other.copy()) == {"paired": True}
    assert "challenge" in gate.post("/ping", other.copy())
