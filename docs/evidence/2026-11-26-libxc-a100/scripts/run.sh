#!/bin/bash
# Runs on the instance: build the engine image, probe the GPU, run the engine suite, then extras.
set -u
cd ~/qcw
L=~/logs; mkdir -p $L
ts() { date -u +%FT%TZ; }
echo "start $(ts)" > $L/times.txt
nvidia-smi > $L/nvidia-smi.txt 2>&1
docker version > $L/docker-version.txt 2>&1
docker run --rm --gpus all nvidia/cuda:12.8.1-base-ubuntu22.04 nvidia-smi > $L/docker-gpu-check.txt 2>&1; echo "docker-gpu-check exit $?" >> $L/times.txt
echo "build-start $(ts)" >> $L/times.txt
DOCKER_BUILDKIT=1 docker build --progress=plain -f container/engine/Dockerfile --target engine-test -t qcw-engine-test:dev . > $L/build.txt 2>&1
echo "build-exit $? $(ts)" >> $L/times.txt
docker image inspect --format '{{.Id}}' qcw-engine-test:dev > $L/image-id.txt 2>&1
docker run --rm --gpus all qcw-engine-test:dev qcw engine info > $L/engine-info.txt 2>&1
echo "engine-info exit $?" >> $L/engine-info.txt
docker run --rm --gpus all qcw-engine-test:dev python -c "import cupy as cp, json; p=cp.cuda.runtime.getDeviceProperties(0); print(json.dumps({'name':p['name'].decode(),'cc':f\"{p['major']}.{p['minor']}\",'concurrentManagedAccess':p['concurrentManagedAccess'],'managedMemory':p['managedMemory'],'pageableMemoryAccess':p['pageableMemoryAccess'],'driver':cp.cuda.runtime.driverGetVersion(),'runtime':cp.cuda.runtime.runtimeGetVersion()}))" > $L/gpu-props.txt 2>&1
docker run --rm qcw-engine-test:dev env | grep -i CUDA_LAUNCH > $L/launch-blocking-env.txt 2>&1; echo "grep exit $? (1 means CUDA_LAUNCH_BLOCKING unset in image)" >> $L/launch-blocking-env.txt
echo "suite-start $(ts)" >> $L/times.txt
env -u CUDA_LAUNCH_BLOCKING bash scripts/engine-tests.sh -rfE > $L/engine-suite.txt 2>&1
echo "suite-exit $? $(ts)" >> $L/times.txt
echo done > $L/SUITE_DONE
