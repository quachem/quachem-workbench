#!/usr/bin/env bash
# Run the transition-state routes probe in the engine-test image on the local GPU. Never on a rented GPU.
set -euo pipefail
cd "$(dirname "$0")/.."
tag="${QCW_ENGINE_TEST_TAG:-qcw-engine-test:ts}"
lock="${TMPDIR:-${TEMP:-/tmp}}/qcw-engine-tests.lock"
# Build first, so the GPU lock is held only while the probe runs.
docker build -f container/engine/Dockerfile --target engine-test -t "$tag" .
until mkdir "$lock" 2>/dev/null; do echo "waiting for the GPU lock: $(cat "$lock/owner" 2>/dev/null)" >&2; sleep 20; done
echo "pid $$ ts-probe in $PWD" > "$lock/owner"; trap 'rm -rf "$lock"' EXIT
repo="$PWD"; command -v cygpath >/dev/null && repo="$(cygpath -w "$PWD")"
out=docs/evidence/2026-11-28-ts-probe
MSYS_NO_PATHCONV=1 docker run --rm --gpus all --network none -v "$repo":/repo -w /repo \
  -e OMP_NUM_THREADS="$(nproc)" "$tag" bash -c \
  "nvidia-smi --query-gpu=name,driver_version,memory.total --format=csv; python -I $out/probe_ts2.py --gpu 2>&1" \
  | tee "$out/probe-gpu.txt"
docker image inspect --format '{{.Id}}' "$tag" >> "$out/probe-gpu.txt"
