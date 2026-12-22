#!/usr/bin/env bash
# PostgreSQL 17 in a private, ephemeral Unix socket directory, never TCP.
set -euo pipefail
umask 077
cd "$(dirname "$0")"
base=${1:-../source/live/sql/010_schema_full.sql}
migration=${2:-../source/live/sql/012_delivery_receipts.sql}
bin=/usr/lib/postgresql/17/bin
tmp=$(mktemp -d /tmp/pg-maint.XXXXXXXX)
cleanup() {
  if [[ -f "$tmp/data/postmaster.pid" ]]; then
    "$bin/pg_ctl" -D "$tmp/data" -m fast -w stop || return 1
  fi
  rm -rf -- "$tmp"
}
trap cleanup EXIT
unset PGHOST PGHOSTADDR PGPORT PGSERVICE PGSERVICEFILE PGOPTIONS PGPASSWORD PGPASSFILE PGDATABASE PGUSER
"$bin/initdb" -D "$tmp/data" --no-locale -E UTF8 -U postgres --auth-local=trust --auth-host=reject >/dev/null
"$bin/pg_ctl" -D "$tmp/data" -l "$tmp/log" -o "-c listen_addresses='' -k $tmp -p 55439" -w start
"$bin/psql" -X -q -v ON_ERROR_STOP=1 -h "$tmp" -p 55439 -U postgres -d postgres \
  -f "$base" -f "$migration" -f "$migration" -f test_delivery.sql -f test_delivery_invariants.sql
# The concurrency harness spins its own ephemeral cluster (separate tmp dir,
# port 55459), so it is safe to run after this runner has already committed
# a clean DELIVERY_TESTS_OK from the delivery suite.
bash "$(pwd)/test_concurrency.sh"
