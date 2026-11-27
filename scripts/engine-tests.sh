#!/usr/bin/env bash
# Build the engine-test image and run the engine tests inside it.
# GPU tests run when Docker can see an NVIDIA GPU; they are skipped otherwise.
# Arguments go to pytest. Without a test path (an argument starting with tests/), the script
# runs tests/engine; for example: bash scripts/engine-tests.sh tests/engine/test_engine_symmetry.py -v
#
# QCW_ENGINE_TEST_TAG names the image (default qcw-engine-test:dev). Give each worktree its own
# tag so parallel worktrees never test each other's image.
# Runs from all worktrees on this machine take turns through one lock, because they share the
# GPU and its memory. The lock is a directory under the system temporary folder; a run that
# finds it held waits, and it reports which process holds it.
set -euo pipefail
cd "$(dirname "$0")/.."
tag="${QCW_ENGINE_TEST_TAG:-qcw-engine-test:dev}"

lock_root="${TMPDIR:-${TEMP:-/tmp}}"
lock="$lock_root/qcw-engine-tests.lock"
until mkdir "$lock" 2>/dev/null; do
  holder="$(cat "$lock/owner" 2>/dev/null || echo unknown)"
  echo "engine-tests: waiting for the GPU lock held by $holder ($lock)" >&2
  sleep 20
done
echo "pid $$ in $PWD" > "$lock/owner"
trap 'rm -rf "$lock"' EXIT

docker build -f container/engine/Dockerfile --target engine-test -t "$tag" .
gpu_args=()
if command -v nvidia-smi >/dev/null 2>&1; then gpu_args=(--gpus all); fi
repo="$PWD"
if command -v cygpath >/dev/null 2>&1; then repo="$(cygpath -w "$PWD")"; fi
paths=(tests/engine)
for arg in "$@"; do
  case "$arg" in tests/*) paths=() ;; esac
done
digest="$(docker image inspect --format '{{.Id}}' "$tag")"
MSYS_NO_PATHCONV=1 docker run --rm "${gpu_args[@]}" --network none \
  -v "$repo":/repo -w /repo -e OMP_NUM_THREADS="$(nproc)" \
  -e QCW_IMAGE_REFERENCE="$tag" -e QCW_IMAGE_DIGEST="$digest" \
  "$tag" python -m pytest -p no:cacheprovider "${paths[@]}" "$@"
