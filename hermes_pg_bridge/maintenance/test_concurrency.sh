#!/usr/bin/env bash
# Adversarial concurrency audit. Runs the Python harness (scenarios 1-4,6)
# against an ephemeral PG17 cluster plus the Node receiver tests (scenario 5).
# Exits non-zero on any FAIL. Never touches production.
set -euo pipefail
umask 077
cd "$(dirname "$0")"
bin=/usr/lib/postgresql/17/bin
venv=${PSYCOPG_PYTHON:-/home/kali/bridge-pg-v2/.venv/bin/python}
node=${NODE_BIN:-/home/kali/.hermes/node/bin/node}
if [[ ! -x "$venv" ]]; then echo "missing venv python: $venv" >&2; exit 2; fi
tmp=$(mktemp -d /tmp/pg-concurrency.XXXXXXXX)
cleanup() {
  if [[ -f "$tmp/data/postmaster.pid" ]]; then
    "$bin/pg_ctl" -D "$tmp/data" -m fast -w stop || return 1
  fi
  rm -rf -- "$tmp"
}
trap cleanup EXIT
unset PGHOST PGHOSTADDR PGPORT PGSERVICE PGSERVICEFILE PGOPTIONS PGPASSWORD PGPASSFILE PGDATABASE PGUSER
export NODE_BIN="$node"
"$venv" test_concurrency.py --ephemeral-dir "$tmp"
"$node" --test test_receiver_concurrency.mjs
echo CONCURRENCY_TESTS_OK
