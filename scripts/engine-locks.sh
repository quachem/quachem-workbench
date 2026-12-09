#!/usr/bin/env bash
# Recompile the engine's Python locks for x86-64 and aarch64 after a change to
# container/engine/requirements.txt or gpu.txt. uv keeps the versions already in each lock
# unless the change needs others.
#
# requirements.lock is the core layer's lock. gpu.lock is the GPU layer's: it is resolved
# against the core and build locks and leaves out every package they install, because the GPU
# layer is copied into the core's site-packages. tests/invariants/test_engine_lock_platforms.py
# checks the result.
set -euo pipefail
cd "$(dirname "$0")/.."
e=container/engine
compile=(python -m uv pip compile --universal --generate-hashes --python-version 3.12 --no-header)
"${compile[@]}" "$e/requirements.txt" -o "$e/requirements.lock"
core=()
for name in $(sed -n 's/^\([A-Za-z0-9_.-]*\)==.*/\1/p' "$e/requirements.lock" "$e/build.lock" | sort -u); do
  core+=(--no-emit-package "$name")
done
"${compile[@]}" "$e/gpu.txt" -c "$e/requirements.lock" -c "$e/build.lock" "${core[@]}" -o "$e/gpu.lock"
