"""Replace a packaged Studio service without changing the robot's network."""
import json
from pathlib import Path
import shutil
import signal
import subprocess
import sys
import tempfile
import time

from tools.robot_setup import saved_robot_number, ssid_for

HOME = Path.home()
SERVICE = "jetbot-studio.service"
UNIT = Path("/etc/systemd/system") / SERVICE
TARGET = HOME / "jetbot-studio-1.0"
BETA = HOME / "jetbot-studio-0.5"
PREVIOUS = HOME / "jetbot-studio-0.3"
OLD = HOME / "jetbot-studio-0.2"
CONFIG = HOME / ".jetbot-nstru"


def installed():
    supported = (TARGET, BETA, PREVIOUS, OLD)
    for path in HOME.glob("jetbot-studio-[0-9]*"):
        if path.is_dir() and path not in supported:
            sys.exit("Unknown or newer Studio version. Refusing downgrade: " + str(path))
    for path in supported + (UNIT,):
        if path.is_symlink():
            sys.exit("Unexpected installation symlink: " + str(path))
    if UNIT.is_file():
        workdir = subprocess.check_output(
            ["systemctl", "show", "-p", "WorkingDirectory", "--value", SERVICE]).decode().strip()
        if workdir not in map(str, supported):
            sys.exit("Unsupported Studio service path: " + workdir)
        return Path(workdir)
    if active("is-active") or active("is-enabled") or subprocess.call(
            ["systemctl", "cat", SERVICE], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL) == 0:
        sys.exit("Custom Studio service detected. No changes.")
    for path in supported:
        if path.exists():
            if not (path / "jetbot_studio.py").is_file():
                sys.exit("Unrecognized installation: " + str(path))
            return path
    return None


def active(action, service=SERVICE):
    return subprocess.call(["systemctl", action, "--quiet", service]) == 0


def systemctl(*args):
    subprocess.check_call(["sudo", "systemctl", *args])


def install_unit(path):
    subprocess.check_call(["sudo", "install", "-m", "644", str(path), str(UNIT)])
    systemctl("daemon-reload")


def verify(ssid, device):
    for _ in range(30):
        try:
            info = json.loads(subprocess.check_output(
                ["curl", "-fs", "--max-time", "1", "http://127.0.0.1:8080/api/v1/info"]))
            if info["ssid"] != ssid or (device and info["deviceId"] != device):
                raise RuntimeError("Robot identity mismatch")
            if info["status"] == "ready" and active("is-active") and active("is-enabled"):
                return
        except (subprocess.CalledProcessError, ValueError, KeyError):
            pass
        time.sleep(1)
    raise RuntimeError("Studio did not become ready")


def replace(source, current, ssid, clean):
    backup = Path(tempfile.mkdtemp(prefix=".studio-backup-", dir=str(HOME)))
    print("Backup:", backup, flush=True)
    was_active = active("is-active")
    enabled = active("is-enabled")
    status = "nstru_status.service"
    status_active = active("is-active", status)
    status_enabled = active("is-enabled", status)
    if UNIT.exists():
        shutil.copy2(str(UNIT), str(backup / SERVICE))
    changed = False
    try:
        if was_active:
            systemctl("stop", SERVICE)
        if subprocess.check_output(["ss", "-H", "-ltn", "sport = :8080"]).strip():
            raise RuntimeError("Port 8080 still in use")
        shutil.copytree(str(CONFIG), str(backup / CONFIG.name), symlinks=True)
        device = (CONFIG / "studio.id").read_text().strip() if (CONFIG / "studio.id").exists() else ""
        if current != TARGET and current.exists():
            shutil.copytree(str(current), str(backup / current.name), symlinks=True)
        keep = ["dataset", "race_log.csv", "race_events.csv", "models/sign_resnet18.pth"]
        if not clean:
            keep.append("my_params.json")
        for name in keep:
            if (current / name).exists():
                subprocess.check_call(["cp", "-a", str(current / name), str(source / name)])
        if TARGET.exists():
            TARGET.rename(backup / TARGET.name)
        source.rename(TARGET)
        changed = True
        install_unit(TARGET / "deployment/robot" / SERVICE)
        if status_enabled or status_active:
            systemctl("disable", "--now", status)
        systemctl("enable", SERVICE)
        systemctl("start", SERVICE)
        verify(ssid, device)
    except BaseException:
        print("Install failed. Restoring previous service from", backup, file=sys.stderr)
        if changed:
            if active("is-active"):
                systemctl("stop", SERVICE)
            if active("is-enabled"):
                systemctl("disable", SERVICE)
            TARGET.rename(backup / "failed")
        if (backup / TARGET.name).exists():
            (backup / TARGET.name).rename(TARGET)
        if changed:
            if (backup / SERVICE).exists():
                install_unit(backup / SERVICE)
            else:
                subprocess.check_call(["sudo", "rm", "-f", str(UNIT)])
                systemctl("daemon-reload")
            if enabled:
                systemctl("enable", SERVICE)
            if status_enabled:
                systemctl("enable", status)
            if status_active:
                systemctl("start", status)
        if was_active:
            systemctl("start", SERVICE)
        print("Previous service state restored. Reboot cancelled.", file=sys.stderr)
        raise


def main():
    current = installed()
    if current is None:
        return 10  # Continue with first-time setup.
    number = saved_robot_number()
    if not number or not current.is_dir():
        sys.exit("Missing installation directory or invalid robot.conf. No changes.")
    ssid = ssid_for(number)
    action = "Upgrade" if current != TARGET else "Repair"
    print("Robot: {}   Installed: {}   Available: 1.0.0".format(ssid, current.name.split("-")[-1]))
    print("Wi-Fi, pairing, photos, models and race history will be kept.")
    if "--check" in sys.argv:
        print(action + " available. No changes.")
        return 0
    print("[1] {} and keep tuning\n[2] Clean install (reset tuning)\n[3] Cancel".format(action))
    choice = input("Select [3]: ").strip()
    if choice not in ("1", "2"):
        sys.exit("Cancelled.")
    print("Stop the robot, lift the wheels, close controllers and save work.")
    if input("Back up, install and REBOOT {} on success? [y/N] ".format(ssid)).lower() != "y":
        sys.exit("Cancelled.")
    subprocess.check_call(["sudo", "true"])
    for sig in (signal.SIGHUP, signal.SIGTERM):
        signal.signal(sig, signal.default_int_handler)
    replace(Path.cwd(), current, ssid, choice == "2")
    print("Studio 1.0.0 ready. Rebooting.", flush=True)
    systemctl("reboot")
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except (OSError, RuntimeError, subprocess.CalledProcessError) as exc:
        sys.exit("Installer error: {}. Check the service and backup before retrying.".format(exc))
    except (KeyboardInterrupt, EOFError):
        sys.exit("Interrupted. Check the service before retrying.")
