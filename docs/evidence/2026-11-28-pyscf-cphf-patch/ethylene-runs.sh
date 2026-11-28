#!/usr/bin/env bash
# Run the CPU ethylene ωB97X-3c frequency bundle of the 2026-11-27 validation run N times in an
# engine image, each in a fresh copy, and print each run's status and its frequency near
# 3176 cm-1. Usage: bash ethylene-runs.sh <bundle.json> <image> <work folder> <N>
set -euo pipefail
bundle="$1"; image="$2"; work="$3"; n="$4"
digest="$(docker image inspect --format '{{.Id}}' "$image")"
for i in $(seq 1 "$n"); do
  d="$work/run-$i"; mkdir -p "$d"; cp "$bundle" "$d/bundle.json"
  MSYS_NO_PATHCONV=1 docker run --rm --network none -v "$(cygpath -w "$d"):/bundle" \
    --cpus 12 -e OMP_NUM_THREADS=12 -e QCW_IMAGE_REFERENCE="$image" -e QCW_IMAGE_DIGEST="$digest" \
    "$image" /bundle > "$d/stdout.txt" 2>&1 || true
  python -c "import json,sys; d=json.load(open(sys.argv[1])); f=d.get('failure') or {}; v=d.get('vibrations') or {}; print('run', sys.argv[2], d['status'], f.get('reason',''), f.get('message','')[:40], (v.get('frequencies_cm1') or [None]*9)[8], json.dumps(v.get('frequencies_cm1')))" "$(cygpath -w "$d/output/result.json")" "$i"
done
