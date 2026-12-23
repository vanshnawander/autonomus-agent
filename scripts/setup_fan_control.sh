#!/usr/bin/env bash
# Lets this project turn the fans of an MSI laptop to full speed and back.
#
#   sudo scripts/setup_fan_control.sh           install (then reboot once)
#   scripts/setup_fan_control.sh --check        does it work?
#   sudo scripts/setup_fan_control.sh --remove  undo everything
#
# Installs the open-source msi-ec kernel driver at a fixed commit through DKMS,
# so it is rebuilt after kernel updates. The driver only loads if it knows this
# laptop's firmware. A udev rule lets your user write one file, the fan switch;
# nothing else gets extra rights.
set -euo pipefail

REPO=https://github.com/BeardOverflow/msi-ec
COMMIT=92102fc149707bc918cd9935eb80aca65c8310d6
SOURCE=/usr/local/src/msi-ec
RULE=/etc/udev/rules.d/90-msi-fan.rules
LOAD=/etc/modules-load.d/msi-ec.conf
SWITCH=/sys/devices/platform/msi-ec/cooler_boost
MOK=/var/lib/shim-signed/mok/MOK.der

if [[ "${1:-}" == "--check" ]]; then
  if [[ -w "$SWITCH" ]]; then echo "ready: fan boost is $(cat "$SWITCH")"; exit 0; fi
  if [[ -e "$SWITCH" ]]; then echo "the switch exists but $USER may not write it: log out and in, or run the setup again"; exit 1; fi
  echo "no fan switch: run the setup, then reboot. If you did, the driver may not know this laptop: sudo dmesg | grep msi"; exit 1
fi

[[ $EUID -eq 0 && -n "${SUDO_USER:-}" ]] || { echo "run with sudo from your own account"; exit 1; }

if [[ "${1:-}" == "--remove" ]]; then
  [[ -d "$SOURCE" ]] && make -C "$SOURCE" dkms-uninstall
  rm -f "$RULE" "$LOAD"
  rm -rf "$SOURCE"
  udevadm control --reload
  echo "removed; reboot to finish"; exit 0
fi

grep -qi "micro-star" /sys/class/dmi/id/sys_vendor || { echo "this is not an MSI laptop"; exit 1; }
echo "$(cat /sys/class/dmi/id/product_name), board $(cat /sys/class/dmi/id/board_name)"

apt-get -o Acquire::ForceIPv4=true install -y dkms git build-essential mokutil "linux-headers-$(uname -r)"
if [[ ! -d "$SOURCE/.git" ]]; then git clone -4 "$REPO" "$SOURCE"; fi
git -C "$SOURCE" fetch -4 -q origin "$COMMIT"
git -C "$SOURCE" -c advice.detachedHead=false checkout -q "$COMMIT"
if dkms status | grep -q '^msi_ec\|^msi-ec'; then
  echo "driver already installed"
else
  make -C "$SOURCE" dkms-install
fi

group="$(id -gn "$SUDO_USER")"
cat > "$RULE" <<EOF
# Fan switch writable by $SUDO_USER (group $group). Made by setup_fan_control.sh.
ACTION!="remove", SUBSYSTEM=="platform", KERNEL=="msi-ec", RUN+="/bin/chgrp $group $SWITCH", RUN+="/bin/chmod 0664 $SWITCH"
EOF
echo msi-ec > "$LOAD"
udevadm control --reload

if mokutil --sb-state 2>/dev/null | grep -q enabled && [[ -f "$MOK" ]] && ! mokutil --test-key "$MOK" 2>/dev/null | grep -q "already enrolled"; then
  cat <<'EOF'

Secure Boot is on, so this computer must be told once to trust drivers built here.
Choose a password now. After the reboot a blue "MOK management" screen appears:
  Enroll MOK > Continue > Yes > type that password > Reboot
EOF
  mokutil --import "$MOK"
fi
echo
echo "Installed. Reboot, then run: scripts/setup_fan_control.sh --check"
