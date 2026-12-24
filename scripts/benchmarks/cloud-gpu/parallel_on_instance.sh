#!/bin/bash
# Runs on the instance: the named bundle directories N at a time on one GPU, each with the
# local executor's docker run command, with the CPU threads split between the N slots.
# Usage: parallel_on_instance.sh <image-digest> <N> <logdir> <time-limit-s|0> <bundle-dir> [...]
# Settings (environment): IMAGE_REF (default qcw-engine:0.4.0), recorded in each result.
# Writes <logdir>/times.txt (start/end per job), <logdir>/job-<name>.txt (container output),
# <logdir>/gpu.csv (nvidia-smi every 3 s: time, memory used MiB, total MiB, GPU and memory
# utilisation %) and <logdir>/gpu-apps.csv (per-process GPU memory every 3 s).
set -u
digest="$1"; N="$2"; L="$3"; LIMIT="$4"; shift 4
ref=${IMAGE_REF:-qcw-engine:0.4.0}
mkdir -p "$L"
cores=$(nproc); per=$(( cores / N )); [ "$per" -lt 1 ] && per=1
echo "$(date -u +%FT%TZ) phase N=$N jobs=$# cores=$cores threads_per_job=$per limit_s=$LIMIT" >> "$L/times.txt"

nvidia-smi --query-gpu=timestamp,memory.used,memory.total,utilization.gpu,utilization.memory \
  --format=csv,noheader,nounits -l 3 > "$L/gpu.csv" 2>/dev/null &
smi=$!
( while true; do
    nvidia-smi --query-compute-apps=pid,used_memory --format=csv,noheader,nounits 2>/dev/null \
      | sed "s/^/$(date -u +%T), /"; sleep 3; done ) > "$L/gpu-apps.csv" &
apps=$!
stop_samplers() { kill "$smi" "$apps" 2>/dev/null; wait "$smi" "$apps" 2>/dev/null; }
trap 'stop_samplers' EXIT

run_one() {
  local d="$1" name; name=$(basename "$d")
  chmod -R a+rwX "$d"
  sed -i "s/sha256:[0-9a-f]\{64\}/$digest/" "$d/bundle.json"
  echo "$(date -u +%FT%TZ) start $name" >> "$L/times.txt"
  local lim=(); [ "$LIMIT" != 0 ] && lim=(timeout --signal=TERM --kill-after=30 "$LIMIT")
  "${lim[@]}" docker run --rm --name "qcwb-$name" --network none -v "$d":/bundle -v qcw-cache:/cache \
    --cpus "$per" -e OMP_NUM_THREADS="$per" -e QCW_IMAGE_REFERENCE="$ref" \
    -e QCW_IMAGE_DIGEST="$digest" --gpus all "$digest" /bundle > "$L/job-$name.txt" 2>&1
  local rc=$?
  # A time limit stops the docker client; stop the container this script named, if still running.
  { [ "$rc" = 124 ] || [ "$rc" = 137 ]; } && docker kill "qcwb-$name" >/dev/null 2>&1
  echo "$(date -u +%FT%TZ) end $name exit $rc" >> "$L/times.txt"
}

for d in "$@"; do
  while [ "$(jobs -rp | wc -l)" -ge $((N + 2)) ]; do wait -n; done   # N jobs + 2 samplers
  run_one "$d" &
done
while [ "$(jobs -rp | wc -l)" -gt 2 ]; do wait -n; done
echo "$(date -u +%FT%TZ) phase end N=$N" >> "$L/times.txt"
