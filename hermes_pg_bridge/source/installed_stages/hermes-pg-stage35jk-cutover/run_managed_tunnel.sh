#!/usr/bin/env bash
# Stage35K protected production candidate; only started by exact systemd unit.
set -Eeuo pipefail
set +x
umask 077
ulimit -c 0
[[ $(id -un) == kali && "$HOME" == /home/kali && ${EUID} != 0 ]] || exit 2
ROOT=/home/kali/hermes-pg-stage35jk-cutover
[[ -f "$ROOT/stage35k-cutover-attempt.json" && ! -L "$ROOT/stage35k-cutover-attempt.json" ]] || exit 2
KEY=/home/kali/.config/hermes-secure-tunnel-canary/runtime.key
LOCAL_KEY=/home/kali/.config/bridge-pg-v2/managed-mcp-local-key35c
BIN=/home/kali/.local/libexec/hermes-secure-tunnel-canary/v0.0.21/tunnel-client
for secret in "$KEY" "$LOCAL_KEY"; do
  [[ -f $secret && ! -L $secret && $(stat -c %u "$secret") == $(id -u) &&
     $(stat -c %a "$secret") == 600 && $(stat -c %h "$secret") == 1 ]] || exit 2
done
[[ -x "$BIN" && ! -L "$BIN" ]] || exit 2
export CONTROL_PLANE_API_KEY="$(head -n 1 "$KEY")"
[[ -n "$CONTROL_PLANE_API_KEY" ]] || exit 2
export CONTROL_PLANE_TUNNEL_ID='tunnel_6b02fe0b07f4819194b5adf2ff5e6a6a'
export MCP_SERVER_URL='http://127.0.0.1:18777/mcp'
export MCP_OAUTH_DISCOVERY='disabled'
export MCP_EXTRA_HEADERS='X-Bridge-Local-Key: file:/home/kali/.config/bridge-pg-v2/managed-mcp-local-key35c'
# Existing identity preserved. Never send credential value through stdout.
# F18: verify the pinned executable before every managed tunnel launch.
if [ ! -f "$BIN" ] || [ -L "$BIN" ] || [ "$(/usr/bin/sha256sum -- "$BIN" | /usr/bin/cut -d' ' -f1)" != "4919b37dc9da3dc6e39a78e271a6b6984c11b6f16b481d603b976f538a9ed87d" ]; then
  printf '%s\n' 'MANAGED_TUNNEL_BINARY_DRIFT' >&2
  exit 2
fi
# Supervise the client inside the unit instead of bolting a separate timer on top.
# While /readyz answers, systemd's watchdog is fed; after three consecutive failed
# probes the supervisor exits non-zero and systemd (Restart=always) restarts it.
"$BIN" run --health.listen-addr 127.0.0.1:18778 &
child=$!
trap 'kill "$child" 2>/dev/null || true' TERM INT EXIT
fails=0
while kill -0 "$child" 2>/dev/null; do
  if /usr/bin/curl -sf -o /dev/null --max-time 3 --noproxy '*' \
       http://127.0.0.1:18778/readyz; then
    fails=0
    /usr/bin/systemd-notify WATCHDOG=1 2>/dev/null || true
  else
    fails=$((fails + 1))
    if [ "$fails" -ge 3 ]; then
      printf '%s\n' 'MANAGED_TUNNEL_HEALTH_LOST' >&2
      kill "$child" 2>/dev/null || true
      sleep 2
      kill -9 "$child" 2>/dev/null || true
      wait "$child" 2>/dev/null || true
      exit 1
    fi
  fi
  sleep 10
done
wait "$child"
exit $?
