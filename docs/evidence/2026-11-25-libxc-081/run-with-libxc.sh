#!/usr/bin/env bash
# Run a script from this folder in an engine-test image, holding the shared GPU lock, with
# CUDA_LAUNCH_BLOCKING unset (BLOCKING=0, default) or set to 1 (BLOCKING=1), and optionally
# with a libxc.so mounted over the one the image installed.
# Usage: [BLOCKING=1] [LIBXC=<path to libxc.so>] bash run-with-libxc.sh <image> <script> [args]
set -euo pipefail
cd "$(dirname "$0")/../../.."
image="$1"; shift
here=docs/evidence/2026-11-25-libxc-081
site=/opt/venv/lib/python3.12/site-packages/gpu4pyscf
extra=()
if [ -n "${LIBXC:-}" ]; then extra+=(-v "$(cygpath -w "$LIBXC")":$site/lib/deps/lib/libxc.so:ro); fi
if [ "${BLOCKING:-0}" = 1 ]; then extra+=(-e CUDA_LAUNCH_BLOCKING=1); fi
digest="$(docker image inspect --format '{{.Id}}' "$image")"
MSYS_NO_PATHCONV=1 bash "$here/gpu-lock.sh" docker run --rm --gpus all --network none \
  -v "$(cygpath -w "$PWD")":/repo -w /repo -e OMP_NUM_THREADS="$(nproc)" -e PYTHONPATH=/repo/$here \
  -e QCW_IMAGE_REFERENCE="$image" -e QCW_IMAGE_DIGEST="$digest" "${extra[@]}" \
  "$image" python "$here/$1" "${@:2}"
