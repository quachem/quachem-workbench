#!/bin/bash
# Polls Lambda for a free 1x H100 (SXM first, then PCIe) for up to 6 hours, launches one, then
# starts the independent watchdog and the benchmark driver. Run it from the work folder.
# Usage: launch_when_free.sh [cap-seconds] [large-job-limit-s] [outdir]
# The default cap of 2820 s costs at most $3.83 at the $4.89 per hour SXM price of 2026-12-08.
HERE=$(cd "$(dirname "$0")" && pwd)
CAP=${1:-2820}; LARGE_LIMIT=${2:-900}; OUT=${3:-bench}
END=$(( $(date +%s) + 6*3600 ))
lam() { python "$HERE/lam.py" "$@"; }
while [ "$(date +%s)" -lt $END ]; do
  for T in gpu_1x_h100_sxm5 gpu_1x_h100_pcie; do
    R=$(lam types | grep "^$T " | grep -o "'us-[a-z0-9-]*'" | head -1 | tr -d "'")
    if [ -n "$R" ]; then
      L0=$(date -u +%FT%TZ)
      ID=$(lam launch "$R" "$T" qcw-bench-h100 | grep -o '"[0-9a-f]\{32\}"' | head -1 | tr -d '"')
      [ -z "$ID" ] && { echo "$(date -u +%T) launch of $T in $R refused, retrying"; sleep 60; continue 2; }
      echo "$(date -u +%T) launched $T in $R at $L0"
      bash "$HERE/watchdog.sh" "$ID" "$L0" "$CAP" > "$OUT-watchdog.log" 2>&1 &
      bash "$HERE/run_benchmark.sh" "$ID" "$L0" "$CAP" "$OUT" "$LARGE_LIMIT"
      wait; echo "$(date -u +%T) driver and watchdog finished"; lam list; exit 0
    fi
  done
  sleep 120
done
echo "$(date -u +%T) no H100 free in 6 hours; nothing launched"
