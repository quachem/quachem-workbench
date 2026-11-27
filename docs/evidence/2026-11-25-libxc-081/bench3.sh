#!/usr/bin/env bash
# Three runs each of B3LYP-D3(BJ)/def2-SVP opt-freq on water and ethanol (bench.py) for:
# the patched 0.9.0 build in normal mode, 0.8.1 in normal mode, and 0.9.0 in synchronous mode.
# The runs are interleaved by configuration within each round. Holds the GPU lock throughout.
set -euo pipefail
cd "$(dirname "$0")/../../.."
here=docs/evidence/2026-11-25-libxc-081
repo="$(cygpath -w "$PWD")"
one() {
  local tag="$1" mode="$2" out="$3"
  local digest; digest="$(docker image inspect --format '{{.Id}}' "$tag")"
  MSYS_NO_PATHCONV=1 docker run --rm --gpus all --network none -v "$repo":/repo -w /repo \
    -e OMP_NUM_THREADS="$(nproc)" -e PYTHONPATH=/repo/$here \
    -e QCW_IMAGE_REFERENCE="$tag" -e QCW_IMAGE_DIGEST="$digest" \
    "$tag" python $here/bench.py "$here/bench3/$out" "$mode"
}
run_all() {
  mkdir -p "$here/bench3"
  for r in 1 2 3; do
    one qcw-engine-test:libxc090-hostmem gpu-normal "hostmem-gpu-normal-$r.json"
    one qcw-engine-test:libxc081 gpu-normal "081-gpu-normal-$r.json"
    one qcw-engine-test:libxc090 gpu-synchronous "090-gpu-synchronous-$r.json"
  done
}
export -f one run_all; export repo here
bash "$here/gpu-lock.sh" bash -c run_all
