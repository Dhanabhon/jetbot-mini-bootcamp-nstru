"""Wrap the release tarball as an offline Bash installer."""
import hashlib
import sys
from pathlib import Path

if len(sys.argv) != 2 or not sys.argv[1].endswith(".tar.gz"):
    sys.exit("Usage: python installer.py <Robot.tar.gz>")
archive = Path(sys.argv[1]).read_bytes()
stub = Path(__file__).with_name("install.sh.in").read_bytes()
digest = hashlib.sha256(archive).hexdigest().encode()
output = Path(sys.argv[1]).with_suffix("").with_suffix(".setup.run")
output.write_bytes(stub.replace(b"@DIGEST@", digest) + archive)
output.chmod(0o755)
