#!/usr/bin/env bash
# Run the engine tests in an engine-test image, holding the shared GPU lock, the same way as
# scripts/engine-tests.sh but without rebuilding the image. With FORCE_NORMAL=1 the tests run
# in normal launch mode through force_normal_mode.py. Arguments go to pytest.
# Usage: TAG=qcw-engine-test:libxc081 FORCE_NORMAL=1 bash run-tests.sh -m gpu
set -euo pipefail
cd "$(dirname "$0")/../../.."
tag="${TAG:?set TAG to the engine-test image}"
here=docs/evidence/2026-11-25-libxc-081
plugin=()
if [ "${FORCE_NORMAL:-0}" = 1 ]; then plugin=(-p force_normal_mode); fi
repo="$PWD"
if command -v cygpath >/dev/null 2>&1; then repo="$(cygpath -w "$PWD")"; fi
digest="$(docker image inspect --format '{{.Id}}' "$tag")"
echo "image $tag $digest"
MSYS_NO_PATHCONV=1 bash "$here/gpu-lock.sh" docker run --rm --gpus all --network none \
  -v "$repo":/repo -w /repo -e OMP_NUM_THREADS="$(nproc)" -e PYTHONPATH=/repo/$here \
  -e QCW_IMAGE_REFERENCE="$tag" -e QCW_IMAGE_DIGEST="$digest" \
  "$tag" python -m pytest -p no:cacheprovider "${plugin[@]}" tests/engine "$@"
