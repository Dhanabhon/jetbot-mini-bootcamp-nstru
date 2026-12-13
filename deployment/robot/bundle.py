"""Build an isolated, offline JetBot overlay without including any local robot state."""
import sys
import tarfile
from pathlib import Path

root = Path(__file__).resolve().parents[2]
prefix = "jetbot-studio-0.3"
files = ["LICENSE", "models/resnet18-f37072fd.pth", "jetbot_studio.py", "studio_setup.py", "tools/robot_setup.py",
         "tools/status_display.py", "deployment/robot/hotspot.py", "deployment/robot/upgrade.py", "desktop/src/tooltip.js", "desktop/README.md", "deployment/robot/service.sh", "deployment/robot/provision.py",
         "deployment/robot/jetbot-studio.service", "deployment/robot/jetbot-setup.service"]
files.extend(str(f.relative_to(root)) for f in sorted((root / "jetbot_nstru").rglob("*.py")))
with tarfile.open(sys.argv[1], "w:gz") as archive:
    for name in files:
        data = (root / name).read_bytes()
        if name.startswith("deployment/robot/"):
            data = data.replace(b"/home/jetson/jetbot-mini-bootcamp-nstru", b"/home/jetson/jetbot-studio-0.3")
        import io
        entry = tarfile.TarInfo(prefix + "/" + name)
        entry.size = len(data)
        entry.mode = 0o755 if name.endswith(".sh") else 0o644
        archive.addfile(entry, io.BytesIO(data))
