#!/bin/bash
# For a JetBot prepared by tools/robot_setup.py with nstru_status enabled.
set -eu
cd /home/jetson/jetbot-mini-bootcamp-nstru
test "$(id -un)" = jetson
case "${1:-}" in
  check)
    /usr/bin/python3 -c 'from jetbot_nstru.app.race import RACE_PANELS; from jetbot_nstru.studio import Discovery; from tools.robot_setup import saved_robot_number; assert saved_robot_number(), "missing robot.conf"'
    command -v curl >/dev/null
    if [ -n "${STUDIO_LAN_IFACE:-}" ]; then
      ip -o -4 addr show dev "$STUDIO_LAN_IFACE" scope global | grep ' inet '
    else
      nmcli -t -f NAME connection show --active | grep -Ex 'nstru-hotspot|nstru-studio-ap' ||
        { echo 'No JetBot hotspot. For a trusted LAN set STUDIO_LAN_IFACE=wlan0.' >&2; exit 1; }
    fi
    ;;
  firstboot)
    # Only new, prepared images. Never replace the current bootcamp hotspot.
    test ! -e "$HOME/.jetbot-nstru/robot.conf" || { echo 'Existing robot: use install'; exit 1; }
    /usr/bin/python3 -c 'from studio_setup import Setup; from jetbot_studio import PANELS'
    systemctl is-enabled --quiet nstru_status.service
    sudo install -D -m 644 deployment/robot/provision.py /usr/local/lib/jetbot-setup.py
    sudo install -m 644 deployment/robot/jetbot-{setup,studio}.service /etc/systemd/system/
    sudo systemctl daemon-reload
    sudo systemctl disable --now nstru_status.service
    sudo systemctl enable jetbot-studio.service jetbot-setup.service
    sudo systemctl start jetbot-setup.service
    ;;
  unpair)
    test -f "$HOME/.jetbot-nstru/studio.owner"
    sudo systemctl stop jetbot-studio
    mv "$HOME/.jetbot-nstru/studio.owner" "$HOME/.jetbot-nstru/studio.owner.previous"
    sudo systemctl start jetbot-studio
    ;;
  install)
    bash "$0" check
    if ! systemctl is-enabled --quiet jetbot-studio.service; then
      systemctl is-enabled --quiet nstru_status.service || { echo 'Expected nstru_status enabled'; exit 1; }
    fi
    sudo install -m 644 deployment/robot/jetbot-studio.service /etc/systemd/system/
    sudo systemctl daemon-reload
    trap 'echo "Restoring nstru_status"; bash "$0" restore' ERR
    sudo systemctl disable --now nstru_status.service
    sudo systemctl enable jetbot-studio.service
    sudo systemctl restart jetbot-studio.service
    for _ in {1..30}; do
      if curl -fs --max-time 1 http://127.0.0.1:8080/api/v1/health | grep -q '"ready"' && systemctl is-active --quiet jetbot-studio; then
        echo 'Studio ready'
        exit 0
      fi
      sleep 1
    done
    echo 'No frames received'
    false
    ;;
  restore)
    if systemctl is-enabled --quiet jetbot-setup.service; then
      sudo systemctl disable --now jetbot-setup.service
    fi
    sudo systemctl disable --now jetbot-studio.service
    sudo systemctl enable --now nstru_status.service
    ;;
  *) echo 'Usage: bash deployment/robot/service.sh check|install|restore|unpair|firstboot'; exit 2 ;;
esac
