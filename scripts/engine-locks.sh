#!/usr/bin/env bash
# Recompile the engine's Python locks for x86-64 and aarch64 after a change to
# container/engine/requirements.txt, gpu.txt, gpu-aarch64.txt, gpu-build.txt, qmmm.txt or
# materials.txt. uv keeps the versions already in each lock unless the change needs others.
#
# requirements.lock is the core layer's lock. gpu.lock is the GPU layer's: it is resolved
# against the core and build locks and leaves out every package they install, because the GPU
# layer is copied into the core's site-packages. gpu-aarch64.lock is the arm64 GPU layer's lock
# (CuPy and cuTENSOR; the image builds GPU4PySCF and its Libxc wheel) and gpu-build.lock the arm64
# GPU build stage's (wheel), resolved the same way. The QM/MM and Materials add-on locks (qmmm.lock,
# materials.lock) are resolved the same way against the core, build and GPU locks, so that a full
# image holds each package once. tests/invariants/test_engine_lock_platforms.py checks the result.
set -euo pipefail
cd "$(dirname "$0")/.."
e=container/engine
compile=(python -m uv pip compile --universal --generate-hashes --python-version 3.12 --no-header)
names() { sed -n 's/^\([A-Za-z0-9_.-]*\)==.*/\1/p' "$@" | sort -u; }
"${compile[@]}" "$e/requirements.txt" -o "$e/requirements.lock"
core=()
for name in $(names "$e/requirements.lock" "$e/build.lock"); do
  core+=(--no-emit-package "$name")
done
"${compile[@]}" "$e/gpu.txt" -c "$e/requirements.lock" -c "$e/build.lock" "${core[@]}" -o "$e/gpu.lock"
"${compile[@]}" "$e/gpu-aarch64.txt" -c "$e/requirements.lock" -c "$e/build.lock" -c "$e/gpu.lock" \
  "${core[@]}" -o "$e/gpu-aarch64.lock"
"${compile[@]}" "$e/gpu-build.txt" -c "$e/requirements.lock" -c "$e/build.lock" "${core[@]}" \
  -o "$e/gpu-build.lock"
for name in $(names "$e/gpu.lock"); do
  core+=(--no-emit-package "$name")
done
for addon in qmmm materials; do
  "${compile[@]}" "$e/$addon.txt" -c "$e/requirements.lock" -c "$e/build.lock" -c "$e/gpu.lock" \
    "${core[@]}" -o "$e/$addon.lock"
done
