#!/usr/bin/env bash
# Local liveness only. claim_message already handles expired leases.
# Other recipients and unresolved deliveries must not be requeued here.
set -Eeuo pipefail
umask 077

STATE=/home/kali/.local/state/mt-pg-inbox-managed-stage34e
LOG=/home/kali/.local/state/mt-pg-inbox-managed-stage34e/watchdog.log
STALL_SECONDS=1200

mkdir -p "$(dirname "$LOG")"
log() { printf '%s %s\n' "$(date -Is)" "$*" >>"$LOG"; }

# Receiver liveness: the plugin writes inbox.log on every tick.
if [ -f "$STATE/inbox.log" ]; then
  age=$(( $(date +%s) - $(stat -c %Y "$STATE/inbox.log") ))
  if [ "$age" -gt "$STALL_SECONDS" ]; then
    log "STALL receiver has not ticked for ${age}s"
    if command -v notify-send >/dev/null 2>&1; then
      notify-send -u normal "PG bridge" "Inbox receiver has not ticked for $((age/60)) min. Restart the MultiTool app to resume delivery." || true
    fi
  else
    log "OK receiver ticked ${age}s ago"
  fi
else
  log "STALL inbox.log missing"
fi
