import hashlib
import subprocess
import sys
from pathlib import Path


def test_offline_installer_preserves_release_payload(tmp_path):
    builder = Path(__file__).resolve().parents[1] / 'deployment/robot/installer.py'
    archive = tmp_path / 'Robot.tar.gz'
    payload = b'\x1f\x8b\x00\n#utf8\xff'
    archive.write_bytes(payload)
    subprocess.run([sys.executable, str(builder), str(archive)], check=True)
    stub, data = (tmp_path / 'Robot.setup.run').read_bytes().split(b'\n#__ARCHIVE__\n', 1)
    assert data == payload
    assert hashlib.sha256(payload).hexdigest().encode() in stub
    subprocess.run(['bash', '-n'], input=stub, check=True)


def test_hotspot_fallback_and_cleanup(monkeypatch, capsys):
    from deployment.robot import hotspot
    import pytest

    monkeypatch.setattr(hotspot, 'supported_channels', lambda: {36})
    monkeypatch.setattr('builtins.input', lambda prompt: '')
    calls, profiles = [], []

    def install(args, input, check):
        assert args[:4] == ['sudo', 'install', '-m', '600']
        calls.append(args)
        profiles.append(input.decode())

    monkeypatch.setattr(hotspot.subprocess, 'run', install)
    monkeypatch.setattr(hotspot.subprocess, 'check_call', calls.append)
    results = iter([1, 0, 1, 1])
    monkeypatch.setattr(hotspot.subprocess, 'call', lambda args: next(results))
    hotspot.create(2)
    assert 'band=a\nchannel=36' in profiles[0]
    assert 'band=bg\nchannel=6' in profiles[1]
    password = capsys.readouterr().out.split('Password: ')[1].strip()
    assert password and password not in str(calls)
    assert all('psk=' + password in data and 'ssid=JETBOT-02' in data for data in profiles)
    with pytest.raises(SystemExit, match='Could not start'):
        hotspot.create(2)
    assert calls[-1][:5] == ['sudo', 'nmcli', 'con', 'delete', 'uuid']
