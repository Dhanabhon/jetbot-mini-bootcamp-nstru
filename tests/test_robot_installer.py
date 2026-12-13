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
