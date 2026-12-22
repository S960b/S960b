#!/usr/bin/env bash
# The Python controller serializes session changes with the watchdog.
# Delivery journals belong to the receiver and are never reset here.
set -Eeuo pipefail
umask 077
cd /home/kali/hermes-pg-stage39-operator-session
exec 9>.autostart.lock
flock -n 9 || exit 0
sha256sum --strict -c SHA256SUMS >/dev/null
exec /usr/bin/python3 -I -B ./stage39.py autostart
