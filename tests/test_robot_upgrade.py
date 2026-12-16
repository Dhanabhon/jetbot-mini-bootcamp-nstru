import shutil

import pytest

from deployment.robot import upgrade as u


@pytest.fixture
def robot(tmp_path, monkeypatch):
    for name in ('OLD', 'PREVIOUS', 'BETA', 'TARGET', 'CONFIG', 'UNIT'):
        monkeypatch.setattr(u, name, tmp_path / getattr(u, name).name)
    monkeypatch.setattr(u, 'HOME', tmp_path)
    u.CONFIG.mkdir()
    (u.CONFIG / 'studio.id').write_text('team-five')
    (u.CONFIG / 'studio.owner').write_text('paired')
    u.UNIT.write_text('old service')
    stage = tmp_path / 'stage'
    (stage / 'deployment/robot').mkdir(parents=True)
    (stage / 'models').mkdir()
    (stage / 'deployment/robot' / u.SERVICE).write_text('new service')
    calls = []
    monkeypatch.setattr(u, 'active', lambda action, service=u.SERVICE: service == u.SERVICE)
    monkeypatch.setattr(u, 'systemctl', lambda *args: calls.append(args))
    monkeypatch.setattr(u, 'install_unit', lambda path: shutil.copyfile(path, u.UNIT))
    monkeypatch.setattr(u.subprocess, 'check_output', lambda args: b'' if args[0] == 'ss' else
                        b'{"status":"ready","ssid":"JETBOT-05","deviceId":"team-five"}')
    return stage, calls


@pytest.mark.parametrize('version', ['OLD', 'PREVIOUS', 'BETA', 'TARGET'])
@pytest.mark.parametrize('clean', [True, False])
@pytest.mark.parametrize('failed', [True, False])
def test_replace(robot, version, clean, failed):
    stage, calls = robot
    current = getattr(u, version)
    (current / 'dataset/signs').mkdir(parents=True)
    (current / 'dataset/signs/model-A.npz').write_text('trained')
    (current / 'race_events.csv').write_text('event history')
    (current / 'my_params.json').write_text('{"speed": 20}')
    if failed:
        with pytest.raises(RuntimeError, match='identity'):
            u.replace(stage, current, 'JETBOT-06', clean)
        assert u.UNIT.read_text() == 'old service'
        assert (current / 'my_params.json').is_file()
        assert u.TARGET.exists() == (version == 'TARGET')
    else:
        u.replace(stage, current, 'JETBOT-05', clean)
        assert u.UNIT.read_text() == 'new service'
        assert (u.TARGET / 'my_params.json').exists() != clean
        assert (u.TARGET / 'race_events.csv').read_text() == 'event history'
        assert (u.TARGET / 'dataset/signs/model-A.npz').read_text() == 'trained'
    assert calls[0] == ('stop', u.SERVICE)
    assert calls[-1] == ('start', u.SERVICE)
    backup, = u.HOME.glob('.studio-backup-*')
    assert (backup / u.CONFIG.name / 'studio.owner').read_text() == 'paired'
    assert (backup / u.SERVICE).read_text() == 'old service'
    assert (u.CONFIG / 'studio.id').read_text() == 'team-five'


@pytest.mark.parametrize("directory", ["jetbot-studio-0.4", "jetbot-studio-1.1"])
def test_newer_installation_is_never_replaced(robot, directory):
    (u.HOME / directory).mkdir()
    with pytest.raises(SystemExit, match='downgrade'):
        u.installed()
    assert not robot[1]


def test_backup_failure_restarts_old_service_without_swapping(robot, monkeypatch):
    stage, calls = robot
    u.OLD.mkdir()
    def no_space(*args, **kwargs):
        raise OSError("disk full")
    monkeypatch.setattr(shutil, "copytree", no_space)
    with pytest.raises(OSError, match="disk full"):
        u.replace(stage, u.OLD, 'JETBOT-05', False)
    assert u.UNIT.read_text() == 'old service'
    assert calls == [('stop', u.SERVICE), ('start', u.SERVICE)]
    assert not u.TARGET.exists()


def test_camera_timeout_blocks_reboot(robot, monkeypatch):
    monkeypatch.setattr(u.time, "sleep", lambda seconds: None)
    monkeypatch.setattr(u.subprocess, 'check_output', lambda args:
                        b'{"status":"stale","ssid":"JETBOT-05","deviceId":"team-five"}')
    with pytest.raises(RuntimeError, match='not become ready'):
        u.verify('JETBOT-05', 'team-five')

@pytest.mark.parametrize("version,action", [("BETA", "Upgrade"), ("TARGET", "Repair")])
def test_release_check_detects_active_service(robot, monkeypatch, capsys, version, action):
    # The previous folder remains on disk even when the new service is active.
    for path in (u.BETA, u.TARGET):
        path.mkdir()
        (path / "jetbot_studio.py").touch()
    current = getattr(u, version)
    monkeypatch.setattr(u.subprocess, "check_output", lambda args: str(current).encode())
    monkeypatch.setattr(u, "saved_robot_number", lambda: 5)
    monkeypatch.setattr(u.sys, "argv", ["upgrade.py", "--check"])
    assert u.main() == 0
    output = capsys.readouterr().out
    assert "JETBOT-05" in output and "Available: 1.0.0" in output
    assert action + " available. No changes." in output
    assert not robot[1]


def test_release_detects_unregistered_beta_and_rejects_symlinks(robot):
    u.UNIT.unlink()
    u.BETA.mkdir()
    (u.BETA / "jetbot_studio.py").touch()
    from unittest.mock import patch
    with patch.object(u, "active", return_value=False), patch.object(u.subprocess, "call", return_value=1):
        assert u.installed() == u.BETA
        u.TARGET.symlink_to(u.BETA, target_is_directory=True)
        with pytest.raises(SystemExit, match="symlink"):
            u.installed()
