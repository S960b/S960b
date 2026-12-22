#!/usr/bin/env bash
# Offline tests only. SQL has a separate disposable-cluster runner.
set -euo pipefail
cd "$(dirname "$0")/.."
py=${PYTHON_BIN:-python3}
node=${NODE_BIN:-node}
stages=source/installed_stages
receiver="$stages/hermes-pg-stage37b2c-claim-intent"
"$py" -IB maintenance/check_pins.py
for stage in 33c 33e 34d 35c 35g 35jk 37b2c 39; do
  (cd "$stages"/hermes-pg-stage"$stage"-* && "$py" -EB "test_stage$stage.py")
done
"$py" -EB -m unittest discover -s "$stages/hermes-pg-stage35v/tests" -p test_35v.py
"$py" -IB maintenance/test_incidents.py
"$py" -EB maintenance/test_release.py
for js in "$receiver"/*.mjs source/live/bridge_pg/static/*.js; do "$node" --check "$js"; done
"$node" "$receiver/test_intent37b2c.mjs"
"$node" "$receiver/test_candidate37b2c.cjs" source/runtime_plugins/plugin_1.mjs
"$node" --test maintenance/test_receiver.mjs
"$node" --test maintenance/test_receiver_concurrency.mjs
for f in "$stages"/hermes-pg-stage39-*/*.sh maintenance/*.sh; do bash -n "$f"; done
(cd "$stages"/hermes-pg-stage39-* && sha256sum --strict -c SHA256SUMS)
if [[ -x "${PSYCOPG_PYTHON:-/home/kali/bridge-pg-v2/.venv/bin/python}" ]]; then
  bash maintenance/test_concurrency.sh
fi
echo BRIDGE_OFFLINE_OK
