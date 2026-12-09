#!/bin/bash
# Local driver for the packing and size benchmark: runs bench_on_instance.sh on the instance,
# phase 1 (several jobs at once on one GPU) then phase 2 (large molecules one at a time).
# Run it from the work folder (bundles/ and the engine archive), alongside watchdog.sh.
# Usage: run_benchmark.sh <instance-id> <launch-iso> <cap-seconds> <outdir> [large-job-limit-s]
# Settings (environment): N_LIST (default "8"), LARGE (default "L168"); see bench_on_instance.sh.
#
# Logs are fetched when phase 1 ends and every 5 minutes in phase 2, so a cut at the cap still
# leaves the data gathered so far. Any failed setup step terminates the instance at once.
set -u
ID=$1; L0=$(date -u -d "$2" +%s); CAP=$3; OUT=$4; LARGE_LIMIT=${5:-2400}
N_LIST=${N_LIST:-8}; LARGE=${LARGE:-L168}
. "$(dirname "$0")/driver_common.sh"

# Fetch into a temporary file first, so a cut-off transfer never replaces a good earlier one.
fetch() {
  timeout 120 $S ubuntu@"$H" 'sudo tar czf - logs run.out 2>/dev/null' > "$OUT.tgz.part" \
    && tar tzf "$OUT.tgz.part" >/dev/null 2>&1 && mv "$OUT.tgz.part" "$OUT.tgz" \
    && tar xzf "$OUT.tgz" -C "$OUT" && log "fetched ($1): $(ls "$OUT"/logs 2>/dev/null | tr '\n' ' ')"
}

setup_instance parallel_on_instance.sh bench_on_instance.sh summarise.py
$S ubuntu@"$H" "nohup sudo HOME=/home/ubuntu N_LIST='$N_LIST' LARGE='$LARGE' IMAGE_REF='$IMAGE_REF' bash bench_on_instance.sh $DIGEST $LARGE_LIMIT > run.out 2>&1 < /dev/null &" \
  || fail "bench start failed"
log "bench started"
p1=0; last=$(now)
until [ "$(now)" -ge $JOBS_END ]; do
  st=$($S ubuntu@"$H" 'cd ~/logs 2>/dev/null && ls BENCH_DONE PHASE1_DONE 2>/dev/null | tr "\n" " "' 2>/dev/null)
  case "$st" in *BENCH_DONE*) log "bench done"; break;; esac
  if [ $p1 = 0 ] && [[ "$st" == *PHASE1_DONE* ]]; then log "phase 1 done"; fetch "phase 1"; p1=1; last=$(now)
  elif [ $p1 = 1 ] && [ $(( $(now) - last )) -ge 300 ]; then fetch "phase 2 progress"; last=$(now); fi
  sleep 20; done
fetch "final" || log "final fetch failed; keeping the last good fetch"
term "finished"
