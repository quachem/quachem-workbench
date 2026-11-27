#!/usr/bin/env bash
# Time B3LYP-D3(BJ)/def2-SVP opt-freq on water and ethanol: 0.8.1 GPU normal, 0.9.0 GPU
# synchronous, and CPU (0.8.1 image; libxc's GPU build is not used on the CPU). Holds the GPU lock.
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
    "$tag" python $here/bench.py "$here/$out" "$mode"
}
run_all() {
  one qcw-engine-test:libxc081 gpu-normal bench-081-gpu-normal.json
  one qcw-engine-test:libxc090 gpu-synchronous bench-090-gpu-synchronous.json
  one qcw-engine-test:libxc081 cpu bench-cpu.json
}
export -f one run_all; export repo here
bash "$here/gpu-lock.sh" bash -c run_all
