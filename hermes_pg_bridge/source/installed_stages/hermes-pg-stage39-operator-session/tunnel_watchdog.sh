#!/usr/bin/env bash
# Watches the OpenAI Secure MCP Tunnel client. The client can die silently and
# the control plane then reports "tunnel-client has not been seen", which breaks
# every ChatGPT call. Restart the unit when the health endpoint stays down.
set -Eeuo pipefail
umask 077
LOG=/home/kali/.local/state/bridge-pg-v2/tunnel-watchdog.log
STATE=/home/kali/.local/state/bridge-pg-v2/tunnel-watchdog.failures
mkdir -p "$(dirname "$LOG")"
log() { printf '%s %s\n' "$(date -Is)" "$*" >>"$LOG"; }

code=$(/usr/bin/curl -s -o /dev/null -w '%{http_code}' --max-time 4 --noproxy '*' \
  http://127.0.0.1:18778/readyz || true)
if [ "$code" = "200" ]; then
  [ -f "$STATE" ] && rm -f "$STATE"
  log "OK readyz=200"
  exit 0
fi

fails=0
[ -f "$STATE" ] && fails=$(cat "$STATE" 2>/dev/null || echo 0)
fails=$((fails + 1))
printf '%s' "$fails" > "$STATE"
log "WARN readyz=$code failures=$fails"

if [ "$fails" -ge 3 ]; then
  rm -f "$STATE"
  log "RESTART tunnel-client after $fails failed probes"
  /usr/bin/systemctl --user restart hermes-pg-tunnel-stage35jk.service || true
fi
