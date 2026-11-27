#!/bin/bash
# Runs on the instance after the suite: six functionals on water against the CPU, the omega check,
# and one B3LYP-D3(BJ)/def2-SVP opt-freq run of water and ethanol with the runner choosing the launch mode.
set -u
cd ~/qcw
L=~/logs; tag=qcw-engine-test:dev; here=docs/evidence/2026-11-25-libxc-081
digest="$(docker image inspect --format '{{.Id}}' $tag)"
r() { docker run --rm --gpus all --network none -v "$PWD":/repo -v $L:/out -w /repo \
  -e OMP_NUM_THREADS="$(nproc)" -e PYTHONPATH=/repo/$here \
  -e QCW_IMAGE_REFERENCE=$tag -e QCW_IMAGE_DIGEST="$digest" $tag "$@"; }
echo "extras-start $(date -u +%FT%TZ)" >> $L/times.txt
r python $here/repro.py /out/repro.json > $L/repro-log.txt 2>&1; echo "repro-exit $? $(date -u +%FT%TZ)" >> $L/times.txt
r python $here/omega_check.py /out/omega.json > $L/omega-log.txt 2>&1; echo "omega-exit $? $(date -u +%FT%TZ)" >> $L/times.txt
r python $here/bench.py /out/bench-runner-choice.json gpu-synchronous water ethanol > $L/bench-log.txt 2>&1; echo "bench-exit $? $(date -u +%FT%TZ)" >> $L/times.txt
echo done > $L/EXTRAS_DONE
