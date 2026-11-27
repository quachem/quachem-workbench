#!/usr/bin/env bash
# Run a command while holding the shared GPU lock that scripts/engine-tests.sh uses.
set -euo pipefail
lock="${TMPDIR:-${TEMP:-/tmp}}/qcw-engine-tests.lock"
until mkdir "$lock" 2>/dev/null; do
  echo "waiting for the GPU lock held by $(cat "$lock/owner" 2>/dev/null || echo unknown)" >&2
  sleep 20
done
echo "pid $$ in $PWD (libxc evidence)" > "$lock/owner"
trap 'rm -rf "$lock"' EXIT
"$@"
