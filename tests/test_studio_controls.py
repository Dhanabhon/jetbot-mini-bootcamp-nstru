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
    ctx = Context({}, oled=Mock(), clock=clock)
    key = Mock()
    key.pressed.return_value = False
    manual = ManualPanel(ctx)
    race = RacePanel(ctx, key=key, log_path=str(tmp_path / 'race.csv'))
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


def test_hold_expiry_not_extended_by_polls(rig):
    gate, auth, now = rig
    gate.discovery.approve(auth['_token'])
    token = gate.post('/manual/arm', auth.copy())['ticket']
    drive = dict(auth, key='w', ticket=token, speed=25, seq=1)
    gate.post('/manual/drive', drive.copy())
    assert gate.step(None, 0., 20)[1] == (.25, .25)
    now[0] = .29
    gate.post('/ping', auth.copy())
    now[0] = .31
    assert gate.step(None, .31, 20)[1] is None
    with pytest.raises(ValueError):
        gate.post('/manual/drive', dict(drive, seq=2))


@pytest.mark.parametrize("change", [dict(seq=1), dict(speed=36), dict(speed=True), dict(key="x")])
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
