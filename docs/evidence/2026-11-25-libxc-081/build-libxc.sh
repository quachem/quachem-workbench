#!/bin/bash
# Build gpu4pyscf's libxc target from gpu4pyscf ec51bd32 (the gpu4pyscf-libxc 0.9.0 wheel's
# commit), as is ("unpatched") and with libxc_host_memory.patch applied after the prune patch
# ("patched"). CUDA architecture 86-real only (RTX 3070).
set -eux
apt-get update -qq && apt-get install -y -qq --no-install-recommends cmake gfortran git patch ca-certificates >/dev/null
for v in unpatched patched; do
  rm -rf /tmp/lib-$v && cp -r /w/lib-ec51 /tmp/lib-$v
  if [ $v = patched ]; then
    cp /w/libxc_host_memory.patch /tmp/lib-$v/
    sed -i 's#^\(    PATCH_COMMAND patch -p1 --batch --forward -i ${PROJECT_SOURCE_DIR}/libxc_prune.patch\)$#\1\n          COMMAND patch -p1 --batch --forward -i ${PROJECT_SOURCE_DIR}/libxc_host_memory.patch#' /tmp/lib-$v/CMakeLists.txt
    grep -n "PATCH_COMMAND" -A1 /tmp/lib-$v/CMakeLists.txt
  fi
  cmake -S /tmp/lib-$v -B /tmp/b-$v -DCUDA_ARCHITECTURES=86-real -DBUILD_SOLVENT=OFF > /w/cmake-$v.log 2>&1
  cmake --build /tmp/b-$v --target libxc -j 12 > /w/build-$v.log 2>&1
  mkdir -p /w/out-$v && cp -L /tmp/lib-$v/deps/lib/libxc.so /w/out-$v/libxc.so
  ls -la /w/out-$v
done
