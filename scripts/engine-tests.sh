#!/usr/bin/env bash
# Build the engine-test image and run the engine tests inside it.
# GPU tests run when Docker can see an NVIDIA GPU; they are skipped otherwise.
# Arguments go to pytest. Without a test path (an argument starting with tests/), the script
# runs tests/engine; for example: bash scripts/engine-tests.sh tests/engine/test_engine_symmetry.py -v
#
# QCW_ENGINE_TEST_TAG names the image (default qcw-engine-test:dev). Give each worktree its own
# tag so parallel worktrees never test each other's image.
# QCW_ENGINE_TARGET chooses the image under test: engine-gpu (the default on amd64) or
# engine-cpu (the default on arm64, which has no gpu image yet), or the full images with the
# QM/MM and Materials layers, engine-cpu-full and engine-gpu-full. QCW_ENGINE_PLATFORM (for example
# linux/arm64) builds and runs the image for that platform; without it Docker uses this
# machine's. QCW_ENGINE_BUILD_JOBS (2) sets the parallel compile jobs of the build.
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

platform_args=()
if [ -n "${QCW_ENGINE_PLATFORM:-}" ]; then platform_args=(--platform "$QCW_ENGINE_PLATFORM"); fi
case "${QCW_ENGINE_PLATFORM:-$(docker version --format '{{.Server.Arch}}')}" in
  *arm64*|*aarch64*) target="${QCW_ENGINE_TARGET:-engine-cpu}" ;;
  *) target="${QCW_ENGINE_TARGET:-engine-gpu}" ;;
esac
docker build -f container/engine/Dockerfile --target engine-test -t "$tag" "${platform_args[@]}" \
  --build-arg ENGINE_TARGET="$target" \
  --build-arg BUILD_JOBS="${QCW_ENGINE_BUILD_JOBS:-2}" .
gpu_args=()
if command -v nvidia-smi >/dev/null 2>&1; then gpu_args=(--gpus all); fi
repo="$PWD"
if command -v cygpath >/dev/null 2>&1; then repo="$(cygpath -w "$PWD")"; fi
paths=(tests/engine)
for arg in "$@"; do
  case "$arg" in tests/*) paths=() ;; esac
done
digest="$(docker image inspect --format '{{.Id}}' "$tag")"
MSYS_NO_PATHCONV=1 docker run --rm "${platform_args[@]}" "${gpu_args[@]}" --network none \
  -v "$repo":/repo -w /repo -e OMP_NUM_THREADS="$(nproc)" \
  -e QCW_IMAGE_REFERENCE="$tag" -e QCW_IMAGE_DIGEST="$digest" \
  "$tag" python -m pytest -p no:cacheprovider "${paths[@]}" "$@"
