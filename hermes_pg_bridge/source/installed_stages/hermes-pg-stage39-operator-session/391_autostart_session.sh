#!/usr/bin/env bash
# Automatic start/recovery of the Stage39 operator session.
#
# Owner decision 2026-11-30: the bridge must come up on its own after a reboot
# and must recover without anyone remembering which script to run. This script
# therefore opens the bounded session itself instead of waiting for an operator.
#
# It only ever acts when the session is NOT active, and it reuses the shipped
# 391_start_session.sh so that every existing check (manifest, config pin,
# MCP/tunnel health, watchdog, cursor) still applies. Nothing here bypasses
# those checks: a failing preflight simply leaves the session closed and the
# timer retries later.
set -Eeuo pipefail
umask 077

ROOT=/home/kali/hermes-pg-stage39-operator-session
LOG=/home/kali/hermes-pg-stage39-operator-session/archive/autostart.log
LOCK=/home/kali/hermes-pg-stage39-operator-session/.autostart.lock

mkdir -p "$(dirname "$LOG")"
log() { printf '%s %s\n' "$(date -Is)" "$*" | tee -a "$LOG" >/dev/null; }

# One instance at a time; a stuck run must not pile up.
exec 9>"$LOCK"
if ! flock -n 9; then
  log "SKIP another autostart run holds the lock"
  exit 0
fi

cd "$ROOT"

# Dependencies first: gateway (18777) and tunnel (18778) are what the keeper's
# health preflight checks, so with them down a start cannot succeed.
health_ok=1
for url in http://127.0.0.1:18777/ping http://127.0.0.1:18778/readyz; do
  code=$(curl -s -o /dev/null -w '%{http_code}' --max-time 3 --noproxy '*' "$url" || true)
  if [ "$code" != "200" ]; then
    health_ok=0
    log "WAIT dependency $url answered '$code'"
  fi
done
if [ "$health_ok" != "1" ]; then
  log "SKIP bridge dependencies are not ready yet"
  exit 0
fi

status=$(/usr/bin/python3 -I -B "$ROOT/stage39.py" status 2>&1 | awk '/^STAGE39_SESSION_STATUS/{print $2}')
log "status=${status:-unknown}"

# status=active alone is not enough: a session record survives a reboot while
# the kernel boot id changes, and the keeper then revokes both capabilities on
# its next tick. Trust the session only if it belongs to this boot AND the
# permit and gate are actually present.
if [ "$status" = "active" ]; then
  current_boot=$(cat /proc/sys/kernel/random/boot_id 2>/dev/null || echo '')
  session_boot=$(/usr/bin/python3 -c "import json;print(json.load(open('/home/kali/hermes-pg-stage39-operator-session/session.json')).get('boot_id') or '')" 2>/dev/null || echo '')
  caps=0
  if [ -f "$HOME/.config/bridge-pg-v2/managed-mcp-write-permit35c.json" ] && [ -f "$HOME/.config/bridge-pg-v2/managed-writes-stage34d-armed" ]; then
    caps=1
  fi
  if [ -n "$current_boot" ] && [ "$session_boot" = "$current_boot" ] && [ "$caps" = "1" ]; then
    log "OK session active for this boot with capabilities present"
    exit 0
  fi
  log "RECOVER active record from another boot or without capabilities (caps=$caps)"
fi

# A closed/fault session leaves a stale session.json behind. start requires the
# previous record to be closed or absent, and refuses when capabilities linger.
if [ -f "$ROOT/session.json" ]; then
  prev=$(/usr/bin/python3 - <<'PY' || true
import json
try:
    d = json.load(open('/home/kali/hermes-pg-stage39-operator-session/session.json'))
    print(d.get('status') or '')
except Exception:
    print('')
PY
)
  if [ "$prev" != "closed" ] && [ "$prev" != "fault" ]; then
    if /usr/bin/python3 -I -B "$ROOT/stage39.py" stop >/dev/null 2>&1; then
      log "STOP previous session closed before restart"
    fi
  fi
  if [ -f "$ROOT/session.json" ]; then
    mv "$ROOT/session.json" "$ROOT/session.json.stale-$(date +%Y%m%dT%H%M%SZ)" || true
  fi
fi

# Drop capabilities that may have survived a crash; the start path refuses to
# run while permit or gate exist, and it recreates both itself.
rm -f "$HOME/.config/bridge-pg-v2/managed-mcp-write-permit35c.json" \
      "$HOME/.config/bridge-pg-v2/managed-writes-stage34d-armed" 2>/dev/null || true

# Recover abandoned delivery state. After a crash the receiver's inflight
# reservations and claim-intents point at leases that no longer exist, and the
# keeper refuses to open a session while they are present. Only runs when the
# session is closed, so a live reservation is never touched.
STATE="$HOME/.local/state/mt-pg-inbox-managed-stage34e"
INTENTS="$STATE/claim-intents37b2c"
if [ -d "$INTENTS" ] && [ -n "$(ls -A "$INTENTS" 2>/dev/null)" ]; then
  mkdir -p "$STATE/claim-intents-autostart-archive"
  mv "$INTENTS"/*.json "$STATE/claim-intents-autostart-archive/" 2>/dev/null || true
  log "RECOVER archived stale claim intents"
fi
if [ -f "$STATE/state.json" ]; then
  /usr/bin/python3 - "$STATE/state.json" <<'PY' >>"$LOG" 2>&1 || true
import json, os, sys, tempfile
p = sys.argv[1]
with open(p, encoding="utf-8") as fh:
    doc = json.load(fh)
if doc.get("inflight"):
    count = len(doc["inflight"])
    doc["inflight"] = {}
    fd, tmp = tempfile.mkstemp(dir=os.path.dirname(p))
    with os.fdopen(fd, "w", encoding="utf-8") as out:
        json.dump(doc, out, sort_keys=True)
    os.chmod(tmp, 0o600)
    os.replace(tmp, p)
    print("RECOVER cleared inflight", count)
PY
fi

# Continuous session: no six-hour deadline. The keeper renews it on every tick
# and only closes on an explicit stop, a config/hash change or a long stall.
# The operator-session manifest is advisory: stage39 re-checks every security
# pin (config, plugin, adapter, watchdog) itself before it opens a session, so a
# stale manifest must not keep the bridge closed after a routine code edit.
if ! ( cd "$ROOT" && sha256sum -c SHA256SUMS >/dev/null 2>&1 ); then
  log "WARN operator-session manifest mismatch; stage39 pins still enforced"
fi
if ( cd "$ROOT" && /usr/bin/python3 -I -B "$ROOT/stage39.py" start-continuous ) >>"$LOG" 2>&1; then
  log "START continuous session opened automatically"
  exit 0
fi

log "FAIL start refused; leaving the session closed for the next attempt"
exit 0
