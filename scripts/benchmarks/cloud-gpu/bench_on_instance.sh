#!/bin/bash
# Runs on the instance as root (HOME=/home/ubuntu): phase 1, the packing test, then phase 2,
# the large molecules. Usage: bench_on_instance.sh <image-digest> <large-job-limit-s>
# Settings (environment):
#   N_LIST  packing levels to try in order (default "8"); phase 1 stops raising N when peak GPU
#           memory reaches 80% of the card or jobs per hour rise by less than 5%
#   LARGE   large-molecule bundles to run one at a time with every core (default "L168")
# Markers in ~/logs: PHASE1_DONE, PHASE2_DONE, BENCH_DONE. Each phase has its own log folder.
set -u
digest="$1"; LARGE_LIMIT="$2"
N_LIST=${N_LIST:-8}; LARGE=${LARGE:-L168}
B=~/bundles; R=~/runs; L=~/logs; mkdir -p "$R" "$L"
TIMED="12 05 02 14 04 00"          # the six timed pyridine jobs of the serial runs
fresh() { rm -rf "$2"; mkdir -p "$(dirname "$2")"; cp -r "$B/$1" "$2"; rm -rf "$2/output"; }

docker volume create qcw-cache >/dev/null
docker run --rm --network none --user 0 --entrypoint sh -v qcw-cache:/cache "$digest" \
  -c "mkdir -p /cache/cupy && chmod 1777 /cache /cache/cupy"

# Warm-up: one job alone fills the CuPy kernel cache, as in the serial runs.
fresh 15 "$R/warmup-15"
bash ~/parallel_on_instance.sh "$digest" 1 "$L/p1-warmup" 0 "$R/warmup-15"

# Phase 1: the six timed jobs, copied so that the queue holds at least 2N jobs.
total=$(nvidia-smi --query-gpu=memory.total --format=csv,noheader,nounits | head -1)
prev=0
for N in $N_LIST; do
  copies=$(( (2 * N + 5) / 6 )); dirs=()
  for c in $(seq 1 $copies); do for d in $TIMED; do
    fresh "$d" "$R/n$N/$d-c$c"; dirs+=("$R/n$N/$d-c$c"); done; done
  bash ~/parallel_on_instance.sh "$digest" "$N" "$L/p1-n$N" 0 "${dirs[@]}"
  s=$(python3 ~/summarise.py "$L/p1-n$N"); echo "N=$N $s" | tee -a "$L/p1-summary.txt"
  peak=$(sed -n 's/.*peak_mem_mib=\([0-9]*\).*/\1/p' <<< "$s")
  jph=$(sed -n 's/.*jobs_per_hour=\([0-9.]*\).*/\1/p' <<< "$s")
  if [ "$peak" -ge $(( total * 8 / 10 )) ]; then
    echo "stop after N=$N: peak GPU memory $peak MiB of $total MiB" >> "$L/p1-summary.txt"; break; fi
  if python3 -c "import sys; sys.exit(0 if float('$jph') <= 1.05 * float('$prev') else 1)"; then
    echo "stop after N=$N: $jph jobs/h is not above 1.05 x $prev" >> "$L/p1-summary.txt"; break; fi
  prev=$jph
done
cp -r "$R"/n* "$L/" 2>/dev/null; date -u +%FT%TZ > "$L/PHASE1_DONE"
# The phase-1 copies' outputs are in ~/logs/n*/ now; the driver fetches them at this marker.

# Phase 2: the large molecules one at a time with every core, each with a time limit.
for d in $LARGE; do fresh "$d" "$R/large/$d"; done
for d in $LARGE; do
  bash ~/parallel_on_instance.sh "$digest" 1 "$L/p2-$d" "$LARGE_LIMIT" "$R/large/$d"
  mkdir -p "$L/large"; cp -r "$R/large/$d" "$L/large/"
  echo "$d $(python3 ~/summarise.py "$L/p2-$d")" | tee -a "$L/p2-summary.txt"
done
date -u +%FT%TZ > "$L/PHASE2_DONE"
echo done > "$L/BENCH_DONE"
