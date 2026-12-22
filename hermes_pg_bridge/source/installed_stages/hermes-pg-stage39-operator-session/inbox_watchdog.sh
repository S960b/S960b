#!/usr/bin/env bash
# Keeps the managed-inbox delivery path self-healing.
#
# Two failure modes are handled here:
#  1. A delivery stays "leased" after its lease expired (a crash or a killed
#     receiver). It is returned to "pending" so the receiver can claim it again.
#  2. The receiver plugin (it lives inside the desktop app, so it cannot be a
#     systemd unit of its own) stops ticking. That is recorded and surfaced.
set -Eeuo pipefail
umask 077

STATE=/home/kali/.local/state/mt-pg-inbox-managed-stage34e
LOG=/home/kali/.local/state/mt-pg-inbox-managed-stage34e/watchdog.log
SSH_KEY=/home/kali/.ssh/mt_tun_ed25519
HOST=root@REDACTED_IPv4
STALL_SECONDS=1200

mkdir -p "$(dirname "$LOG")"
log() { printf '%s %s\n' "$(date -Is)" "$*" >>"$LOG"; }

psql_remote() {
  local sql=$1
  /usr/bin/ssh -i "$SSH_KEY" -o BatchMode=yes -o StrictHostKeyChecking=yes \
    -o ConnectTimeout=8 "$HOST" \
    "su -s /bin/sh postgres -c \"psql -X -qAt -F'|' -d bridge -c \\\"$sql\\\"\"" 2>/dev/null
}

if ! command -v ssh >/dev/null 2>&1; then
  log "SKIP ssh missing"
  exit 0
fi

# 1. Requeue deliveries whose lease expired more than ten minutes ago.
sql="update bridge.outbox set status='pending', lease_token=null, lease_owner=null, lease_until=null, available_at=clock_timestamp() where status='leased' and lease_until < clock_timestamp() - interval '10 minutes' returning delivery_id"
requeued=$(psql_remote "$sql" || true)
if [ -n "${requeued:-}" ]; then
  log "REQUEUED expired leases: $(echo "$requeued" | tr '\n' ' ')"
fi

# 2. Receiver liveness: the plugin writes inbox.log on every tick.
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
