"""One-use permission for one preset demonstration on the paired robot."""
import os
from pathlib import Path
import secrets
import tempfile
import time

TOKEN = Path.home() / ".jetbot-nstru" / "route.code"


def issue():
    code = str(100000 + secrets.randbelow(900000))
    with tempfile.NamedTemporaryFile(mode="w", dir=str(TOKEN.parent), delete=False) as handle:
        handle.write(code)
    os.replace(handle.name, str(TOKEN))
    return code


def consume(code):
    if not isinstance(code, str) or len(code) != 6 or any(c not in "0123456789" for c in code):
        return False
    try:
        with TOKEN.open() as handle:
            age = time.time() - os.fstat(handle.fileno()).st_mtime
            expected = handle.read()
        TOKEN.unlink()
        return 0 <= age <= 300 and secrets.compare_digest(expected, code)
    except OSError:
        return False


if __name__ == "__main__":
    print(issue())
