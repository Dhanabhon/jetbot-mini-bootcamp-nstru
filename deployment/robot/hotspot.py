"""Create a protected classroom AP on a JetBot without an NSTRU profile."""
import secrets
import subprocess
import sys
import uuid

from tools import robot_setup as setup


def supported_channels():
    radios = subprocess.check_output(["iw", "list"]).decode()
    if "AP" not in setup.iw_interface_modes(radios):
        sys.exit("Wi-Fi dongle does not report AP mode.")
    return setup.iw_ap_channels(radios)


def create(number):
    primary = setup.pick_channel(number, supported_channels())
    fallback = setup.pick_channel(number, set(setup.CHANNELS_24GHZ))
    ssid = setup.ssid_for(number)
    password = "{:08d}".format(secrets.randbelow(100_000_000))
    print("Wi-Fi: {}   Password: {}".format(ssid, password))
    input("Save this password for the team, then press Enter to continue. ")
    uid = str(uuid.uuid4())
    path = "/etc/NetworkManager/system-connections/" + uid + ".nmconnection"
    for channel in ([primary, fallback] if primary != fallback else [primary]):
        # Keep the password out of process arguments and sudo logs.
        data = """[connection]
id={profile}
uuid={uid}
type=wifi
interface-name=wlan0
autoconnect=true
autoconnect-priority={priority}

[wifi]
mode=ap
ssid={ssid}
band={band}
channel={channel}

[wifi-security]
key-mgmt=wpa-psk
psk={password}

[ipv4]
method=shared
address1={ip}/24

[ipv6]
method=ignore
""".format(profile=setup.HOTSPOT_CONNECTION, uid=uid, priority=setup.HOTSPOT_PRIORITY,
           ssid=ssid, band=setup.band_for(channel), channel=channel, password=password, ip=setup.HOTSPOT_IP)
        subprocess.run(["sudo", "install", "-m", "600", "/dev/stdin", path],
                       input=data.encode(), check=True)
        subprocess.check_call(["sudo", "nmcli", "con", "load", path])
        if subprocess.call(["sudo", "nmcli", "con", "up", "uuid", uid, "ifname", "wlan0"]) == 0:
            return
    subprocess.check_call(["sudo", "nmcli", "con", "delete", "uuid", uid])
    sys.exit("Could not start the hotspot. Check wlan0 and try again.")


if __name__ == "__main__":
    number = setup.parse_robot_number(sys.argv[1])
    if setup.HOTSPOT_CONNECTION in subprocess.check_output(["nmcli", "-g", "NAME", "con", "show"]).decode().splitlines():
        sys.exit("The NSTRU profile already exists.")
    create(number)
