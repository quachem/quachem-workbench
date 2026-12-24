#!/usr/bin/env bash
# Plan Task 1: run probe.py in the engine image with the script-job container flags.
# Usage: bash probe.sh [image]   (default qcw-engine:0.4.0). On Git Bash it converts paths
# with cygpath and sets MSYS_NO_PATHCONV=1 so Docker receives C:/... paths.
set -u
export MSYS_NO_PATHCONV=1
IMAGE="${1:-qcw-engine:0.4.0}"
HERE="$(cd "$(dirname "$0")" && pwd)"
B="$(mktemp -d)"
mkdir -p "$B/output"
echo '{"probe": true}' > "$B/bundle.json"
chmod -R a+rwX "$B"
host() { if command -v cygpath >/dev/null; then cygpath -m "$1"; else echo "$1"; fi; }
HB="$(host "$B")"; HP="$(host "$HERE")"

echo "image: $IMAGE $(docker image inspect "$IMAGE" --format '{{.Id}}')"
FLAGS=(--rm --network none --read-only --tmpfs /tmp:rw,exec,size=8g
       -v "$HB:/bundle:ro" -v "$HB/output:/bundle/output" -v "$HP:/probe:ro"
       -e HOME=/tmp -e CUPY_CACHE_DIR=/tmp/qcw-cupy -e PYSCF_MAX_MEMORY=1234)

echo "== 1. Docker, CPU (the local script-job command)"
docker run "${FLAGS[@]}" --entrypoint python "$IMAGE" /probe/probe.py
echo "exit: $?"

echo "== 2. Docker, --gpus all, with a CuPy kernel compile into the private cache"
docker run "${FLAGS[@]}" --gpus all --entrypoint sh "$IMAGE" -c \
  'python /probe/probe.py && python -c "import cupy; print(\"cupy sum:\", int(cupy.arange(10).sum()))" && echo "cupy cache files: $(find /tmp/qcw-cupy -type f | wc -l)"'
echo "exit: $?"

echo "== output folder on the host after the runs"
ls -l "$B/output"
rm -rf "$B"
