"""Installed root-owned, run with /usr/bin/python3 -I. Calls only fixed commands.
Only for new images; never takes over a provisioned robot. No repo imports as root.
"""
import os
import secrets
import subprocess
import time
import uuid
from pathlib import Path

HOME = Path("/home/jetson")
CONFIG = HOME / ".jetbot-nstru"
STATE = Path("/var/lib/jetbot-setup")
PROFILE = "nstru-studio-ap"
CHANNELS = (36, 40, 44, 48, 149, 153, 157, 161)


def run(*args):
    return subprocess.run(args, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                          timeout=35).returncode == 0


def hotspot(name, password, number):
    nm = "/usr/bin/nmcli"
    if not run(nm, "con", "show", PROFILE):
        if not run(nm, "con", "add", "type", "wifi", "ifname", "wlan0", "con-name", PROFILE,
                   "ssid", name, "connection.autoconnect", "no"):
            return False
    for band, channel in (("a", CHANNELS[number-1]), ("bg", (1, 6, 11)[(number-1) % 3])):
        if run(nm, "con", "modify", PROFILE, "802-11-wireless.mode", "ap", "802-11-wireless.ssid", name,
               "802-11-wireless.band", band, "802-11-wireless.channel", str(channel),
               "ipv4.method", "shared", "802-11-wireless-security.key-mgmt", "wpa-psk",
               "802-11-wireless-security.psk", password, "connection.autoconnect", "yes",
               "connection.autoconnect-priority", "150") and run(nm, "con", "up", PROFILE):
            return True
    return False


def worker(mode, device, number, password):
    code = subprocess.run(["/usr/sbin/runuser", "-u", "jetson", "--", "/usr/bin/python3",
                           "-u", "studio_setup.py", mode, device, str(number)], input=password.encode()).returncode
    return code


def provision(device, password, network=hotspot, ui=worker, command=run):
    suffix = device[:4].upper()
    if not network("JETBOT-SETUP-" + suffix, password, int(suffix, 16) % 8 + 1):
        return False
    number = ui("choose", device, 0, password) - 100
    if number not in range(1, 9):
        return False
    if not network("JETBOT-%02d" % number, password, number):
        return False
    if ui("confirm", device, number, password) != 0:
        return False
    if not command("/usr/bin/hostnamectl", "set-hostname", "jetbot-%02d" % number):
        return False
    return ui("commit", device, number, password) == 0


def main():
    STATE.mkdir(mode=0o700, exist_ok=True)
    os.umask(0o077)
    key = STATE / "identity"
    if not key.exists():
        tmp = STATE / "new"
        tmp.write_text(str(uuid.uuid4()) + " " + "{:08d}".format(secrets.randbelow(100_000_000)))
        tmp.replace(key)
    device, password = key.read_text().split()
    while not (CONFIG / "robot.conf").exists():
        if provision(device, password):
            break
        time.sleep(2)
    if not run("/bin/systemctl", "start", "--no-block", "jetbot-studio.service"):
        raise SystemExit(1)


if __name__ == "__main__":
    main()
