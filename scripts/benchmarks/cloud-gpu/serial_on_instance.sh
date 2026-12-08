#!/bin/bash
# Runs on the instance as root (HOME=/home/ubuntu): each named bundle in order, with the same
# docker run command the workbench's local executor uses, every CPU thread given to the job.
# Usage: serial_on_instance.sh <image-digest> <image-reference> <dir> [<dir> ...]
# Writes ~/logs/times.txt (start and end per job), ~/logs/job-<dir>.txt and ~/logs/JOBS_DONE.
set -u
digest="$1"; ref="$2"; shift 2
cd ~/bundles
n=$(nproc)
L=~/logs; mkdir -p $L
docker volume create qcw-cache >/dev/null
docker run --rm --network none --user 0 --entrypoint sh -v qcw-cache:/cache "$digest" -c "mkdir -p /cache/cupy && chmod 1777 /cache /cache/cupy"
for d in "$@"; do
  sed -i "s/sha256:[0-9a-f]\{64\}/$digest/" "$d/bundle.json"
  chmod -R a+rwX "$d"
  gpu="--gpus all"
  python3 -c "import json,sys; sys.exit(0 if json.load(open('$d/bundle.json'))['calculation']['settings']['device']['value'] == 'cpu' else 1)" && gpu=""
  echo "$(date -u +%FT%TZ) start $d gpu=[$gpu]" >> $L/times.txt
  docker run --rm --network none -v ~/bundles/"$d":/bundle -v qcw-cache:/cache --cpus "$n" \
    -e OMP_NUM_THREADS="$n" -e QCW_IMAGE_REFERENCE="$ref" -e QCW_IMAGE_DIGEST="$digest" \
    $gpu "$digest" /bundle > $L/job-"$d".txt 2>&1
  echo "$(date -u +%FT%TZ) end $d exit $?" >> $L/times.txt
done
echo done > $L/JOBS_DONE
