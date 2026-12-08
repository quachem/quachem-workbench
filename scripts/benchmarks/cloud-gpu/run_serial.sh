#!/bin/bash
# Local driver for the serial benchmark: runs the named bundles one at a time on the instance
# (serial_on_instance.sh), fetches logs and outputs, then terminates the instance.
# Run it from the work folder (bundles/ and the engine archive), alongside watchdog.sh.
# Usage: run_serial.sh <instance-id> <launch-iso> <cap-seconds> <outdir> [bundle ...]
# Default bundles: the warm-up job 15, the six timed pyridine jobs and the tier A0 CPU job 18.
set -u
ID=$1; L0=$(date -u -d "$2" +%s); CAP=$3; OUT=$4; shift 4
BUNDLES=${*:-15 12 05 02 14 04 00 18}
. "$(dirname "$0")/driver_common.sh"

setup_instance serial_on_instance.sh
$S ubuntu@"$H" "nohup sudo HOME=/home/ubuntu bash serial_on_instance.sh $DIGEST $IMAGE_REF $BUNDLES > run.out 2>&1 < /dev/null &" \
  || fail "job start failed"
log "jobs started"
until [ "$(now)" -ge $JOBS_END ]; do
  $S ubuntu@"$H" 'test -f ~/logs/JOBS_DONE' 2>/dev/null && { log "jobs done"; break; }; sleep 15; done
$S ubuntu@"$H" 'sudo tar czf - logs bundles/*/output 2>/dev/null' > "$OUT.tgz" && tar xzf "$OUT.tgz" -C "$OUT"
log "results fetched: $(ls "$OUT"/logs 2>/dev/null | wc -l) log files"
term "finished"
