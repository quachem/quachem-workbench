#!/usr/bin/env bash
# Three runs of B3LYP-D3(BJ)/def2-SVP opt-freq on water and ethanol (bench.py from the 2026-11-25
# evidence) on the engine image that builds the patched Libxc, in the launch mode the runner chooses. Holds the GPU lock.
set -euo pipefail
cd "$(dirname "$0")/../../.."
here=docs/evidence/2026-11-25-libxc-081
here2=docs/evidence/2026-11-26-libxc-engine-patch
repo="$(cygpath -w "$PWD")"
one() {
  local tag="$1" mode="$2" out="$3"
  local digest; digest="$(docker image inspect --format '{{.Id}}' "$tag")"
  MSYS_NO_PATHCONV=1 docker run --rm --gpus all --network none -v "$repo":/repo -w /repo \
    -e OMP_NUM_THREADS="$(nproc)" -e PYTHONPATH=/repo/$here \
    -e QCW_IMAGE_REFERENCE="$tag" -e QCW_IMAGE_DIGEST="$digest" \
    "$tag" python $here/bench.py "$here2/bench/$out" "$mode"
}
run_all() {
  mkdir -p "$here2/bench"
  for r in 1 2 3; do
    one qcw-engine-test:libxc-patched gpu-synchronous "patched-runner-choice-$r.json"  # this bench.py mode runs the runner unforced
  done
}
export -f one run_all; export repo here here2
bash "$here/gpu-lock.sh" bash -c run_all
