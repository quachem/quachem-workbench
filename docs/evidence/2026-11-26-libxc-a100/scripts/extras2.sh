#!/bin/bash
# Runs on the instance: repeats repro.py and omega_check.py after the logs directory was made
# writable by the container user, and adds bench runs 2 and 3.
set -u
cd ~/qcw
L=~/logs; tag=qcw-engine-test:dev; here=docs/evidence/2026-11-25-libxc-081
digest="$(docker image inspect --format "{{.Id}}" $tag)"
r() { docker run --rm --gpus all --network none -v "$PWD":/repo -v $L:/out -w /repo \
  -e OMP_NUM_THREADS="$(nproc)" -e PYTHONPATH=/repo/$here \
  -e QCW_IMAGE_REFERENCE=$tag -e QCW_IMAGE_DIGEST="$digest" $tag "$@"; }
mv $L/bench-runner-choice.json $L/bench-runner-choice-1.json; mv $L/bench-log.txt $L/bench-log-1.txt
echo "extras2-start $(date -u +%FT%TZ)" >> $L/times.txt
r python $here/repro.py /out/repro.json > $L/repro-log.txt 2>&1; echo "repro-exit $? $(date -u +%FT%TZ)" >> $L/times.txt
r python $here/omega_check.py /out/omega.json > $L/omega-log.txt 2>&1; echo "omega-exit $? $(date -u +%FT%TZ)" >> $L/times.txt
for n in 2 3; do
r python $here/bench.py /out/bench-runner-choice-$n.json gpu-synchronous water ethanol > $L/bench-log-$n.txt 2>&1; echo "bench-$n-exit $? $(date -u +%FT%TZ)" >> $L/times.txt
done
echo done > $L/EXTRAS2_DONE
