# syntax=docker/dockerfile:1

# The engine is built as layers that its images share (docs/decisions.md, "The engine image and
# the local executor"):
#   engine-cpu  the Ubuntu base (os-cpu), the core layer and a metadata layer
#   engine-gpu  the CUDA devel base (os-gpu), the same core layer, the GPU layer and a metadata
#               layer; built for amd64 only until arm64 GH200 support is added
#   engine-cpu-full, engine-gpu-full  the layers of engine-cpu or engine-gpu, then the QM/MM and
#               Materials add-on layers and their own metadata layer
# The core layer is /opt/venv, built once on os-cpu with PySCF, its patch and the job runner, and
# its licence files in /opt/qcw/licenses/core. It is copied into each image with COPY --link, so
# it is the same layer in every image of one architecture. The copy takes the whole /opt of the
# core stage, which holds only those two folders, so that the layer's /opt entry comes from the
# core stage too; a copy of /opt/venv alone gives /opt the time of the export in Docker's own
# image store, and the layers then differ. The GPU layer holds GPU4PySCF, its Libxc wheel with
# the patched libxc.so, CuPy and cuTENSOR. The QM/MM layer holds OpenMM, PDBFixer and the OpenFF
# force fields, and the Materials layer ASE, spglib and matplotlib. The GPU, QM/MM and Materials
# layers are each installed into an empty folder laid out as the image's root, so that its copy
# holds the layer's site-packages, its commands in /opt/venv/bin and its licence files in
# /opt/qcw/licenses/<layer>, and every folder entry of the layer comes from the layer's stage.
# Each layer carries its own licence files, so a shared layer stays the same in every image
# (container/engine/licenses; docs/decisions.md, "Dependency licences"). The metadata layer holds
# the rest of /opt/qcw: the variant name (cpu, gpu, cpu-full or gpu-full), the merged patch
# record, the sources the licences ask for and /opt/qcw/licenses/SOURCES.md, which joins the
# SOURCES.md of the image's layers. engine-test adds the test runner to the image ENGINE_TARGET
# names.
#
# ENGINE_VERSION and REVISION, which the release workflow passes, set the OCI labels
# org.opencontainers.image.version and org.opencontainers.image.revision; the labels are empty in
# a build without them. LICENSES_* are the SPDX expressions of each layer's licences, which the
# images join in org.opencontainers.image.licenses.
#
# BUILD_JOBS sets the parallel jobs of every compile, so a build on a 16 GB machine predicts the
# CI build. SOURCE_DATE_EPOCH, when CI passes it, fixes the timestamps of the files that pip
# builds and, with the exporter's rewrite-timestamp=true, of every layer.
#
# The engine's Libxc, built with the host-memory patch (container/engine/patches/;
# docs/decisions.md, "The engine image builds Libxc with the host-memory patch"). The stage
# builds the exact sources of the gpu4pyscf-libxc-cuda12x 0.9.0 wheel, Libxc 7.1.2 and
# gpu4pyscf's libxc_prune.patch at ec51bd32. It uses the image, CMake options and CUDA
# architectures of gpu4pyscf's libxc_wheel.yml run 37396684151 (gpu4pyscf/lib/CMakeLists.txt
# lines 145 to 158 and .github/workflows/libxc_wheel.yml line 17 at ec51bd32). Every download is
# fetched by git commit (Libxc, the commit of tag 7.1.2) or checked against a pinned SHA-256 (the
# prune patch), and the patch file is checked against LIBXC_HOST_MEMORY_PATCH_SHA256.
# The patch replaces the libxc.so of exactly one wheel: the gpu-layer stage fails unless gpu.lock
# installed gpu4pyscf-libxc-cuda12x 0.9.0 with its original libxc.so.
ARG TARGETARCH
ARG ENGINE_TARGET=engine-gpu
ARG BUILD_JOBS=2
ARG LIBXC_HOST_MEMORY_PATCH_SHA256=65d5a04d0f356d508fdbcbbcb60c1e927db15aec14e60229d1d61e81198ee225
ARG GPU4PYSCF_COMMIT=ec51bd32dcac670abf01a41001239c6b968d6381
ARG LIBXC_COMMIT=f1eb21e8d6743ed5ba519b8950c1ae02c3f5acd9
ARG LIBXC_WHEEL_VERSION=0.9.0
ARG LIBXC_WHEEL_LIBRARY_SHA256=b0aa4652dc95243e4192f73e42c5359f2f16dfc0c307acfd764c89c5478976a9
ARG UBUNTU_SNAPSHOT=20261124T000000Z
ARG PYSCF_COMMIT=643c127ea6f86811de060a7845184bf51235e5be
ARG PYSCF_KRYLOV_PATCH_SHA256=7402df14f6a10b039773a73a943d41f31c5a7ce1891860bb5f9b5173daf86531
ARG ENGINE_VERSION=
ARG REVISION=
ARG LICENSES_CORE="Apache-2.0 AND BSD-3-Clause AND MIT AND PSF-2.0 AND MPL-2.0 AND LGPL-3.0-or-later AND LGPL-2.1-or-later AND GPL-2.0-or-later AND GPL-3.0-or-later WITH GCC-exception-3.1 AND LicenseRef-geomeTRIC-BSD-3-Clause-Non-AI"
ARG LICENSES_GPU="LicenseRef-NVIDIA-Deep-Learning-Container-License AND LicenseRef-NVIDIA-CUDA-EULA AND LicenseRef-NVIDIA-cuTENSOR"
ARG LICENSES_ADD_ONS="CC-BY-4.0 AND CC-BY-3.0 AND OFL-1.1 AND FTL AND LicenseRef-Matplotlib"

# Base images pinned by digest (spec section 9). The cpu image starts from plain Ubuntu 24.04
# (the index digest, whose arm64 manifest docs/evidence/2026-12-04-arm64-inputs records). The gpu
# image starts from the CUDA devel base, because CuPy 13 compiles kernels at run time and needs
# the CUDA headers.
FROM ubuntu:24.04@sha256:168a88cc61bdd95c8f871e3903d4e0a525e340c2b28a70dadd6d1503ecc7c391 AS ubuntu

# The gpu image is built for amd64 only. On arm64 the stages it needs resolve to this one, which
# stops the build with a plain message before anything amd64-only is pulled.
FROM ubuntu AS gpu-unsupported
RUN echo "The gpu engine image is built for amd64 only; arm64 GPU (GH200) support is not added yet. Build engine-cpu on arm64." >&2 \
 && exit 1

FROM pyscf/gpu4pyscf-pypa-manylinux2014@sha256:79c24e4a4bc6e577447f7ae0990e52d1fedc5d3344bab753738f2b6821a006f6 AS libxc-amd64
ARG BUILD_JOBS
ARG LIBXC_HOST_MEMORY_PATCH_SHA256
ARG GPU4PYSCF_COMMIT
ARG LIBXC_COMMIT
ARG LIBXC_WHEEL_VERSION
ARG LIBXC_WHEEL_LIBRARY_SHA256
ARG CUDA_ARCHITECTURES="70-real;80;90-real;100-real;120-real"
# The same CUDA environment as gpu4pyscf's builder/build_libxc.sh.
ENV CMAKE_BUILD_PARALLEL_LEVEL=${BUILD_JOBS} \
    MAX_JOBS=${BUILD_JOBS} \
    CUDA_HOME=/usr/local/cuda \
    PATH=/usr/local/cuda/bin:/opt/rh/devtoolset-10/root/usr/bin:/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin \
    LD_LIBRARY_PATH=/usr/local/cuda/lib64
# A generated archive is not byte-stable, so Libxc is fetched by commit; BuildKit checks the
# commit, and f1eb21e8 is the commit of tag 7.1.2 (GitLab API, repository/tags/7.1.2).
ADD https://gitlab.com/libxc/libxc.git#${LIBXC_COMMIT} /build/libxc-7.1.2
ADD --checksum=sha256:e99235ecd9c6fb19d8de9d105de7dfc588135441d637e5eb9210fe15d838feda \
    https://raw.githubusercontent.com/pyscf/gpu4pyscf/${GPU4PYSCF_COMMIT}/gpu4pyscf/lib/libxc_prune.patch /build/libxc_prune.patch
COPY container/engine/patches/libxc-host-memory-7.1.2.patch /build/
RUN cd /build \
 && echo "${LIBXC_HOST_MEMORY_PATCH_SHA256}  libxc-host-memory-7.1.2.patch" | sha256sum -c - \
 && grep -q 'AC_INIT(\[libxc\],\[7\.1\.2\]' libxc-7.1.2/configure.ac \
 && mkdir -p /out/sources \
 && tar czf /out/sources/libxc-7.1.2-${LIBXC_COMMIT}.tar.gz libxc-7.1.2 \
 && cd libxc-7.1.2 \
 && patch -p1 --batch --forward -i /build/libxc_prune.patch \
 && patch -p1 --batch --forward -i /build/libxc-host-memory-7.1.2.patch \
 && cmake -S . -B build -DBUILD_SHARED_LIBS=ON -DENABLE_CUDA=ON -DBUILD_TESTING=OFF \
      -DENABLE_FORTRAN=OFF -DMAXORDER=3 -DDISABLE_FHC=ON -DENABLE_XHOST:STRING=OFF \
      -DCMAKE_INSTALL_PREFIX=/build/install -DCMAKE_INSTALL_LIBDIR=lib \
      "-DCMAKE_C_CREATE_SHARED_LIBRARY=<CMAKE_C_COMPILER> <CMAKE_SHARED_LIBRARY_C_FLAGS> <LANGUAGE_COMPILE_FLAGS> <LINK_FLAGS> <CMAKE_SHARED_LIBRARY_CREATE_C_FLAGS> -o <TARGET> <OBJECTS> <LINK_LIBRARIES>" \
      "-DCMAKE_CUDA_ARCHITECTURES=${CUDA_ARCHITECTURES}" -DCMAKE_CUDA_FLAGS=--threads=1 \
 && cmake --build build -j "${BUILD_JOBS}" \
 && cmake --install build \
 && cp -L /build/install/lib/libxc.so /out/libxc.so \
 && cp COPYING /out/sources/libxc-COPYING \
 && cp /build/libxc_prune.patch /build/libxc-host-memory-7.1.2.patch /out/sources/ \
 && printf '{"schema": "qcw.engine-patches.v1", "patches": [{"name": "libxc-host-memory", "file": "libxc-host-memory-7.1.2.patch", "sha256": "%s", "source_commit": "%s", "libxc_commit": "%s", "libxc_source": "https://gitlab.com/libxc/libxc.git (tag 7.1.2)", "prune_patch": "https://raw.githubusercontent.com/pyscf/gpu4pyscf/%s/gpu4pyscf/lib/libxc_prune.patch", "cuda_architectures": "%s", "replaces_wheel": "gpu4pyscf-libxc-cuda12x==%s", "replaces_library_sha256": "%s", "library": "gpu4pyscf/lib/deps/lib/libxc.so", "library_sha256": "%s"}]}\n' \
      "${LIBXC_HOST_MEMORY_PATCH_SHA256}" "${GPU4PYSCF_COMMIT}" "${LIBXC_COMMIT}" "${GPU4PYSCF_COMMIT}" \
      "${CUDA_ARCHITECTURES}" "${LIBXC_WHEEL_VERSION}" "${LIBXC_WHEEL_LIBRARY_SHA256}" \
      "$(sha256sum /out/libxc.so | cut -d' ' -f1)" > /out/engine-patches.json

FROM gpu-unsupported AS libxc-arm64
FROM libxc-${TARGETARCH} AS libxc

FROM nvidia/cuda:12.6.3-devel-ubuntu24.04@sha256:392c0df7b577ecae17a17f6ba7f2009c217bb4422f8431c053ae9af61a8c148a AS cuda-amd64
FROM gpu-unsupported AS cuda-arm64
FROM cuda-${TARGETARCH} AS cuda

# A folder of already-downloaded .deb files, empty unless the build passes one with
# `--build-context debs=<folder>` (scripts/fetch_debs.py fills it; CI keeps it in its cache). The
# operating-system step takes a file from it only when the file's SHA-256 matches the pinned list.
FROM scratch AS debs

# Both bases run the same operating-system step (container/engine/os-packages.sh): the pinned
# Ubuntu .deb files of that base (apt-debs-<base>-<arch>.txt), the qcw user and the runner's
# folders.
FROM ubuntu AS os-cpu
ARG TARGETARCH
ARG UBUNTU_SNAPSHOT
RUN --mount=type=bind,source=container/engine/os-packages.sh,target=/tmp/os/os-packages.sh \
    --mount=type=bind,source=container/engine/apt-debs-cpu-amd64.txt,target=/tmp/os/apt-debs-cpu-amd64.txt \
    --mount=type=bind,source=container/engine/apt-debs-cpu-arm64.txt,target=/tmp/os/apt-debs-cpu-arm64.txt \
    --mount=type=bind,from=debs,target=/tmp/os/debs \
    sh /tmp/os/os-packages.sh cpu "${TARGETARCH}" /tmp/os "${UBUNTU_SNAPSHOT}"

FROM cuda AS os-gpu
ARG TARGETARCH
ARG UBUNTU_SNAPSHOT
RUN --mount=type=bind,source=container/engine/os-packages.sh,target=/tmp/os/os-packages.sh \
    --mount=type=bind,source=container/engine/apt-debs-gpu-amd64.txt,target=/tmp/os/apt-debs-gpu-amd64.txt \
    --mount=type=bind,from=debs,target=/tmp/os/debs \
    sh /tmp/os/os-packages.sh gpu "${TARGETARCH}" /tmp/os "${UBUNTU_SNAPSHOT}"

# The core packages. Every Python package is installed from a hashed lock without dependency
# resolution, so pip installs exactly the listed files and nothing else. pip check confirms the
# set is complete.
FROM os-cpu AS core-packages
ARG SOURCE_DATE_EPOCH
RUN python3 -m venv /opt/venv
ENV PATH=/opt/venv/bin:$PATH \
    PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1
RUN --mount=type=bind,source=container/engine/build.lock,target=/tmp/locks/build.lock \
    --mount=type=bind,source=container/engine/requirements.lock,target=/tmp/locks/requirements.lock \
    pip install --no-cache-dir --require-hashes --no-deps -r /tmp/locks/build.lock \
 && pip install --no-cache-dir --require-hashes --no-deps --no-build-isolation \
      -r /tmp/locks/requirements.lock \
 && pip check

# PySCF's per-root Krylov fallback, patched so that it solves each root's projected system in
# the eigenvectors of its overlap above lindep (container/engine/patches/; docs/decisions.md,
# "The engine image patches PySCF's per-root Krylov fallback"). The build stops unless the lock
# installed pyscf 2.15.1 with the linalg_helper.py that the patch was made against, and unless
# the patch applies and gives the pinned result. The step writes the core's patch record and
# keeps the patch file in /core-records, outside /opt, so that /opt of the core stage holds only
# the venv; the records stages copy them into the images.
ARG PYSCF_VERSION=2.15.1
ARG PYSCF_COMMIT
ARG PYSCF_KRYLOV_PATCH_SHA256
ARG PYSCF_LINALG_HELPER_SHA256=ea94c37c7e03b19d07cbfd05da56550f72befb9c11e88bed6773dff3d21adc69
ARG PYSCF_LINALG_HELPER_PATCHED_SHA256=04aa4de34688ea41beb5d849b1d0bf112b591d1ede695f2dde7b30186f764b1b
COPY container/engine/patches/pyscf-krylov-per-rhs-lindep-2.15.1.patch /core-records/sources/
RUN cd /opt/venv/lib/python3.12/site-packages \
 && echo "${PYSCF_KRYLOV_PATCH_SHA256}  /core-records/sources/pyscf-krylov-per-rhs-lindep-2.15.1.patch" | sha256sum -c - \
 && test "$(python -c 'from importlib.metadata import version; print(version("pyscf"))')" = "${PYSCF_VERSION}" \
 && echo "${PYSCF_LINALG_HELPER_SHA256}  pyscf/lib/linalg_helper.py" | sha256sum -c - \
 && patch -p1 --batch --forward --no-backup-if-mismatch -i /core-records/sources/pyscf-krylov-per-rhs-lindep-2.15.1.patch \
 && echo "${PYSCF_LINALG_HELPER_PATCHED_SHA256}  pyscf/lib/linalg_helper.py" | sha256sum -c - \
 && rm -f pyscf/lib/__pycache__/linalg_helper.*.pyc \
 && python -m compileall -q pyscf/lib/linalg_helper.py \
 && python -c 'import json, os; e = os.environ; \
record = {"schema": "qcw.engine-patches.v1", "patches": [{"name": "pyscf-krylov-per-rhs-lindep", \
  "file": "pyscf-krylov-per-rhs-lindep-2.15.1.patch", "sha256": e["PYSCF_KRYLOV_PATCH_SHA256"], \
  "source_commit": e["PYSCF_COMMIT"], \
  "pyscf_source": "https://github.com/pyscf/pyscf (tag v" + e["PYSCF_VERSION"] + ")", \
  "replaces_wheel": "pyscf==" + e["PYSCF_VERSION"], \
  "replaces_library_sha256": e["PYSCF_LINALG_HELPER_SHA256"], \
  "library": "pyscf/lib/linalg_helper.py", \
  "library_sha256": e["PYSCF_LINALG_HELPER_PATCHED_SHA256"]}]}; \
open("/core-records/engine-patches.json", "w").write(json.dumps(record) + "\n")'

# The core layer: the core packages, the job runner and the core's licence files. The image runs
# only the job runner, never the service, so the wheel leaves out the interface bundle
# (web/app/dist), which hatch_build.py otherwise requires. The licence folder holds the files in
# container/engine/licenses/core, the workbench's LICENSE and NOTICE, geomeTRIC's licence and
# Ubuntu's texts of the GNU licences and the MPL 2.0, which the other layers' SOURCES.md also
# point to.
FROM core-packages AS core
COPY pyproject.toml README.md LICENSE NOTICE hatch_build.py /src/
COPY src /src/src
RUN QCW_BUILD_WITHOUT_INTERFACE=1 pip install --no-cache-dir --no-deps --no-build-isolation /src
RUN --mount=type=bind,source=container/engine/licenses/core,target=/tmp/licenses \
    dir=/opt/qcw/licenses/core \
 && mkdir -p "$dir" \
 && cp /tmp/licenses/* /src/LICENSE /src/NOTICE "$dir"/ \
 && cp /opt/venv/lib/python3.12/site-packages/geometric-1.1.1.dist-info/licenses/LICENSE \
      "$dir"/geomeTRIC-LICENSE \
 && cp /usr/share/common-licenses/GPL-2 "$dir"/GPL-2.0.txt \
 && cp /usr/share/common-licenses/GPL-3 "$dir"/GPL-3.0.txt \
 && cp /usr/share/common-licenses/LGPL-2.1 "$dir"/LGPL-2.1.txt \
 && cp /usr/share/common-licenses/LGPL-3 "$dir"/LGPL-3.0.txt \
 && cp /usr/share/common-licenses/MPL-2.0 "$dir"/MPL-2.0.txt \
 && chmod 755 /opt/qcw /opt/qcw/licenses "$dir" && chmod 644 "$dir"/*

# The GPU layer: gpu.lock installed into the empty folder /gpu as the files of /opt/venv, which
# the gpu image copies into the image's root, and the layer's licence files: those in
# container/engine/licenses/gpu and NVIDIA's licence of the CUDA base. gpu.lock holds no package
# the core installs (tests/invariants/test_engine_lock_platforms.py), and pip check runs with the
# core packages beside it. The patched Libxc replaces the wheel's libxc.so, but only the libxc.so
# of the wheel it was built from: the build stops if the lock installed another
# gpu4pyscf-libxc-cuda12x version or a different library. runner/patches.py reads the record to
# choose the launch mode and checks the installed library against it.
FROM core-packages AS gpu-layer
ARG LIBXC_WHEEL_VERSION
ARG LIBXC_WHEEL_LIBRARY_SHA256
RUN --mount=type=bind,source=container/engine/gpu.lock,target=/tmp/locks/gpu.lock \
    --mount=type=bind,from=libxc,source=/out,target=/libxc \
    --mount=type=bind,source=container/engine/licenses/gpu,target=/tmp/licenses \
    --mount=type=bind,from=cuda,source=/NGC-DL-CONTAINER-LICENSE,target=/tmp/NGC-DL-CONTAINER-LICENSE \
    site=/gpu/opt/venv/lib/python3.12/site-packages \
 && pip install --no-cache-dir --require-hashes --no-deps --target "$site" -r /tmp/locks/gpu.lock \
 && test "$(PYTHONPATH="$site" python -c 'from importlib.metadata import version; print(version("gpu4pyscf-libxc-cuda12x"))')" = "${LIBXC_WHEEL_VERSION}" \
 && echo "${LIBXC_WHEEL_LIBRARY_SHA256}  $site/gpu4pyscf/lib/deps/lib/libxc.so" | sha256sum -c - \
 && cp /libxc/libxc.so "$site/gpu4pyscf/lib/deps/lib/libxc.so" \
 && PYTHONPATH="$site" pip check \
 && mkdir -p /gpu/opt/qcw/licenses/gpu \
 && cp /tmp/licenses/* /gpu/opt/qcw/licenses/gpu/ \
 && cp /tmp/NGC-DL-CONTAINER-LICENSE \
      /gpu/opt/qcw/licenses/gpu/NVIDIA-Deep-Learning-Container-License.txt \
 && chmod 755 /gpu/opt/qcw /gpu/opt/qcw/licenses /gpu/opt/qcw/licenses/gpu && chmod 644 /gpu/opt/qcw/licenses/gpu/*

# GPU4PySCF's 3c support, backported from pyscf/gpu4pyscf#1032 so that r2SCAN-3c runs on the
# GPU with its D4 dispersion and gCP correction (container/engine/patches/; docs/decisions.md,
# "The engine image backports GPU4PySCF's r2SCAN-3c support"). The build stops unless gpu.lock
# installed gpu4pyscf-cuda12x 1.9.2 with the files the patch was made against, and unless the
# patch gives the pinned files. The patched files stay in the GPU layer. The patch file and its
# record entry, which lists every file the patch changed, are written to /gpu-records, outside
# /gpu, and the records-gpu stage adds them to the image's metadata.
ARG GPU4PYSCF_VERSION=1.9.2
ARG GPU4PYSCF_RELEASE_COMMIT=8536a80c1e03260aab030e108ef1d181a3709057
ARG GPU4PYSCF_3C_PATCH_SHA256=d3f1678b6e3f06bdc9285091620126079e42df81cf3ea71c114165cb960d2386
COPY container/engine/patches/gpu4pyscf-3c-gcp-1.9.2.patch /gpu-records/sources/
COPY container/engine/patches/gpu4pyscf-3c-gcp-1.9.2.sha256 /tmp/gpu4pyscf-3c/
RUN cd /gpu/opt/venv/lib/python3.12/site-packages \
 && echo "${GPU4PYSCF_3C_PATCH_SHA256}  /gpu-records/sources/gpu4pyscf-3c-gcp-1.9.2.patch" | sha256sum -c - \
 && test "$(PYTHONPATH="$PWD" python -c 'from importlib.metadata import version; print(version("gpu4pyscf-cuda12x"))')" = "${GPU4PYSCF_VERSION}" \
 && grep '^before ' /tmp/gpu4pyscf-3c/gpu4pyscf-3c-gcp-1.9.2.sha256 | cut -d' ' -f2- | sha256sum -c - \
 && test ! -e gpu4pyscf/scf/gcp.py \
 && patch -p1 --batch --forward --no-backup-if-mismatch -i /gpu-records/sources/gpu4pyscf-3c-gcp-1.9.2.patch \
 && grep '^after ' /tmp/gpu4pyscf-3c/gpu4pyscf-3c-gcp-1.9.2.sha256 | cut -d' ' -f2- > /tmp/gpu4pyscf-3c/after \
 && sha256sum -c /tmp/gpu4pyscf-3c/after \
 && for f in $(awk '{print $2}' /tmp/gpu4pyscf-3c/after); do \
      rm -f "$(dirname "$f")/__pycache__/$(basename "$f" .py)".*.pyc; done \
 && python -m compileall -q $(awk '{print $2}' /tmp/gpu4pyscf-3c/after) \
 && GPU4PYSCF_VERSION="${GPU4PYSCF_VERSION}" GPU4PYSCF_RELEASE_COMMIT="${GPU4PYSCF_RELEASE_COMMIT}" \
    GPU4PYSCF_3C_PATCH_SHA256="${GPU4PYSCF_3C_PATCH_SHA256}" \
    python -c 'import json, os; e = os.environ; \
files = [line.split() for line in open("/tmp/gpu4pyscf-3c/after")]; \
record = {"schema": "qcw.engine-patches.v1", "patches": [{"name": "gpu4pyscf-3c-gcp", \
  "file": "gpu4pyscf-3c-gcp-1.9.2.patch", "sha256": e["GPU4PYSCF_3C_PATCH_SHA256"], \
  "source_commit": e["GPU4PYSCF_RELEASE_COMMIT"], \
  "gpu4pyscf_source": "https://github.com/pyscf/gpu4pyscf (tag v" + e["GPU4PYSCF_VERSION"] + "), with pyscf/gpu4pyscf#1032", \
  "replaces_wheel": "gpu4pyscf-cuda12x==" + e["GPU4PYSCF_VERSION"], \
  "libraries": [{"library": name, "library_sha256": digest} for digest, name in files]}]}; \
open("/gpu-records/engine-patches.json", "w").write(json.dumps(record) + "\n")' \
 && rm -rf /tmp/gpu4pyscf-3c

# The add-on layers of the full images: qmmm.lock and materials.lock, each installed into the
# empty folder /addon as the files of /opt/venv, with the layer's licence files from
# container/engine/licenses/<layer> in /addon/opt/qcw/licenses/<layer>. The QM/MM layer adds the
# force fields' CC-BY-4.0 licence from their dist-info. pip --target puts the commands in the
# target's bin folder, which moves to /opt/venv/bin; their #! lines name /opt/venv/bin/python3,
# the images' Python. The add-on locks hold no package that the core or GPU locks install
# (tests/invariants/test_engine_lock_platforms.py), and pip check runs with the core packages
# beside each add-on. PDBFixer is published only as an sdist, which pip builds with the core's
# setuptools from build.lock. OpenMM is installed without its CUDA plugin extra, so it has its
# Reference and CPU platforms; its OpenCL plugins are installed but load only where the image has
# an OpenCL loader (libOpenCL.so.1), which no image holds yet.
FROM core-packages AS qmmm-layer
ARG SOURCE_DATE_EPOCH
RUN --mount=type=bind,source=container/engine/qmmm.lock,target=/tmp/locks/qmmm.lock \
    --mount=type=bind,source=container/engine/licenses/qmmm,target=/tmp/licenses \
    site=/addon/opt/venv/lib/python3.12/site-packages \
 && pip install --no-cache-dir --require-hashes --no-deps --no-build-isolation --target "$site" \
      -r /tmp/locks/qmmm.lock \
 && mv "$site/bin" /addon/opt/venv/bin \
 && PYTHONPATH="$site" pip check \
 && mkdir -p /addon/opt/qcw/licenses/qmmm \
 && cp /tmp/licenses/* /addon/opt/qcw/licenses/qmmm/ \
 && cp "$site"/openff_forcefields-2026.11.0.post1.dist-info/licenses/LICENSE \
      /addon/opt/qcw/licenses/qmmm/openff-forcefields-LICENSE \
 && chmod 755 /addon/opt/qcw /addon/opt/qcw/licenses /addon/opt/qcw/licenses/qmmm && chmod 644 /addon/opt/qcw/licenses/qmmm/*

FROM core-packages AS materials-layer
ARG SOURCE_DATE_EPOCH
RUN --mount=type=bind,source=container/engine/materials.lock,target=/tmp/locks/materials.lock \
    --mount=type=bind,source=container/engine/licenses/materials,target=/tmp/licenses \
    site=/addon/opt/venv/lib/python3.12/site-packages \
 && pip install --no-cache-dir --require-hashes --no-deps --target "$site" \
      -r /tmp/locks/materials.lock \
 && mv "$site/bin" /addon/opt/venv/bin \
 && PYTHONPATH="$site" pip check \
 && mkdir -p /addon/opt/qcw/licenses/materials \
 && cp /tmp/licenses/* /addon/opt/qcw/licenses/materials/ \
 && chmod 755 /addon/opt/qcw /addon/opt/qcw/licenses /addon/opt/qcw/licenses/materials && chmod 644 /addon/opt/qcw/licenses/materials/*

# The metadata layer of each image, which is copied into /opt/qcw: the variant name, the patch
# record of the layers the image holds, the sources kept beside them and licenses/SOURCES.md,
# which joins container/engine/licenses/SOURCES-index.md and the SOURCES.md of each layer the
# image holds. Libxc's source, its patches and
# its licence are kept in the gpu image, because Libxc is under the MPL 2.0 (docs/decisions.md).
# ADD from a URL leaves the prune patch readable only by root, so everything is made readable.
FROM core-packages AS records-cpu
RUN --mount=type=bind,source=container/engine/licenses,target=/tmp/licenses \
    mkdir -p /out/licenses \
 && cp -r /core-records/. /out/ \
 && cd /tmp/licenses && cat SOURCES-index.md core/SOURCES.md > /out/licenses/SOURCES.md \
 && echo cpu > /out/variant \
 && chmod -R a+rX /out

FROM core-packages AS records-gpu
RUN --mount=type=bind,from=libxc,source=/out,target=/libxc \
    --mount=type=bind,from=gpu-layer,source=/gpu-records,target=/gpu-records \
    --mount=type=bind,source=container/engine/licenses,target=/tmp/licenses \
    mkdir -p /out/sources /out/licenses \
 && cp -r /core-records/sources/. /libxc/sources/. /gpu-records/sources/. /out/sources/ \
 && cd /tmp/licenses && cat SOURCES-index.md core/SOURCES.md gpu/SOURCES.md > /out/licenses/SOURCES.md \
 && python -c 'import json; load = lambda p: json.load(open(p)); \
record = load("/libxc/engine-patches.json"); \
record["patches"] += load("/core-records/engine-patches.json")["patches"]; \
record["patches"] += load("/gpu-records/engine-patches.json")["patches"]; \
open("/out/engine-patches.json", "w").write(json.dumps(record) + "\n")' \
 && echo gpu > /out/variant \
 && chmod -R a+rX /out

# The full images' metadata: the plain image's records with the full variant name and the
# add-ons' SOURCES.md. The add-ons carry no patches.
FROM records-cpu AS records-cpu-full
RUN --mount=type=bind,source=container/engine/licenses,target=/tmp/licenses \
    cd /tmp/licenses \
 && cat SOURCES-index.md core/SOURCES.md qmmm/SOURCES.md materials/SOURCES.md \
      > /out/licenses/SOURCES.md \
 && echo cpu-full > /out/variant

FROM records-gpu AS records-gpu-full
RUN --mount=type=bind,source=container/engine/licenses,target=/tmp/licenses \
    cd /tmp/licenses \
 && cat SOURCES-index.md core/SOURCES.md gpu/SOURCES.md qmmm/SOURCES.md materials/SOURCES.md \
      > /out/licenses/SOURCES.md \
 && echo gpu-full > /out/variant

FROM os-cpu AS engine-cpu
COPY --link --from=core /opt /opt
COPY --link --from=records-cpu /out /opt/qcw
ARG PYSCF_COMMIT
ARG PYSCF_KRYLOV_PATCH_SHA256
ARG ENGINE_VERSION
ARG REVISION
ARG LICENSES_CORE
LABEL org.quachem.engine.variant="cpu" \
      org.opencontainers.image.source="https://github.com/quachem/quachem-workbench" \
      org.opencontainers.image.revision="${REVISION}" \
      org.opencontainers.image.version="${ENGINE_VERSION}" \
      org.opencontainers.image.licenses="${LICENSES_CORE}" \
      org.qchem-workbench.pyscf-patch.name="pyscf-krylov-per-rhs-lindep" \
      org.qchem-workbench.pyscf-patch.sha256="${PYSCF_KRYLOV_PATCH_SHA256}" \
      org.qchem-workbench.pyscf-patch.source-commit="${PYSCF_COMMIT}"
ENV PATH=/opt/venv/bin:$PATH \
    PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    HOME=/home/qcw \
    CUPY_CACHE_DIR=/cache/cupy
USER 10001:10001
WORKDIR /bundle
ENTRYPOINT ["python", "-m", "qchem_workbench.runner"]
CMD ["/bundle"]

FROM os-gpu AS engine-gpu
COPY --link --from=core /opt /opt
COPY --link --from=gpu-layer /gpu/ /
COPY --link --from=records-gpu /out /opt/qcw
ARG LIBXC_HOST_MEMORY_PATCH_SHA256
ARG GPU4PYSCF_COMMIT
ARG LIBXC_COMMIT
ARG PYSCF_COMMIT
ARG PYSCF_KRYLOV_PATCH_SHA256
ARG ENGINE_VERSION
ARG REVISION
ARG LICENSES_CORE
ARG LICENSES_GPU
LABEL org.quachem.engine.variant="gpu" \
      org.opencontainers.image.source="https://github.com/quachem/quachem-workbench" \
      org.opencontainers.image.revision="${REVISION}" \
      org.opencontainers.image.version="${ENGINE_VERSION}" \
      org.opencontainers.image.licenses="${LICENSES_CORE} AND ${LICENSES_GPU}" \
      org.qchem-workbench.libxc-patch.name="libxc-host-memory" \
      org.qchem-workbench.libxc-patch.sha256="${LIBXC_HOST_MEMORY_PATCH_SHA256}" \
      org.qchem-workbench.libxc-patch.source-commit="${GPU4PYSCF_COMMIT}" \
      org.qchem-workbench.libxc-patch.libxc-commit="${LIBXC_COMMIT}" \
      org.qchem-workbench.pyscf-patch.name="pyscf-krylov-per-rhs-lindep" \
      org.qchem-workbench.pyscf-patch.sha256="${PYSCF_KRYLOV_PATCH_SHA256}" \
      org.qchem-workbench.pyscf-patch.source-commit="${PYSCF_COMMIT}"
ENV PATH=/opt/venv/bin:$PATH \
    PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    HOME=/home/qcw \
    CUPY_CACHE_DIR=/cache/cupy
USER 10001:10001
WORKDIR /bundle
ENTRYPOINT ["python", "-m", "qchem_workbench.runner"]
CMD ["/bundle"]

# The full images repeat the plain images' layer instructions exactly, so that BuildKit builds
# each shared layer once, and add the QM/MM and Materials layers before their metadata layer.
FROM os-cpu AS engine-cpu-full
COPY --link --from=core /opt /opt
COPY --link --from=qmmm-layer /addon/ /
COPY --link --from=materials-layer /addon/ /
COPY --link --from=records-cpu-full /out /opt/qcw
ARG PYSCF_COMMIT
ARG PYSCF_KRYLOV_PATCH_SHA256
ARG ENGINE_VERSION
ARG REVISION
ARG LICENSES_CORE
ARG LICENSES_ADD_ONS
LABEL org.quachem.engine.variant="cpu-full" \
      org.opencontainers.image.source="https://github.com/quachem/quachem-workbench" \
      org.opencontainers.image.revision="${REVISION}" \
      org.opencontainers.image.version="${ENGINE_VERSION}" \
      org.opencontainers.image.licenses="${LICENSES_CORE} AND ${LICENSES_ADD_ONS}" \
      org.qchem-workbench.pyscf-patch.name="pyscf-krylov-per-rhs-lindep" \
      org.qchem-workbench.pyscf-patch.sha256="${PYSCF_KRYLOV_PATCH_SHA256}" \
      org.qchem-workbench.pyscf-patch.source-commit="${PYSCF_COMMIT}"
ENV PATH=/opt/venv/bin:$PATH \
    PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    HOME=/home/qcw \
    CUPY_CACHE_DIR=/cache/cupy
USER 10001:10001
WORKDIR /bundle
ENTRYPOINT ["python", "-m", "qchem_workbench.runner"]
CMD ["/bundle"]

FROM os-gpu AS engine-gpu-full
COPY --link --from=core /opt /opt
COPY --link --from=gpu-layer /gpu/ /
COPY --link --from=qmmm-layer /addon/ /
COPY --link --from=materials-layer /addon/ /
COPY --link --from=records-gpu-full /out /opt/qcw
ARG LIBXC_HOST_MEMORY_PATCH_SHA256
ARG GPU4PYSCF_COMMIT
ARG LIBXC_COMMIT
ARG PYSCF_COMMIT
ARG PYSCF_KRYLOV_PATCH_SHA256
ARG ENGINE_VERSION
ARG REVISION
ARG LICENSES_CORE
ARG LICENSES_GPU
ARG LICENSES_ADD_ONS
LABEL org.quachem.engine.variant="gpu-full" \
      org.opencontainers.image.source="https://github.com/quachem/quachem-workbench" \
      org.opencontainers.image.revision="${REVISION}" \
      org.opencontainers.image.version="${ENGINE_VERSION}" \
      org.opencontainers.image.licenses="${LICENSES_CORE} AND ${LICENSES_GPU} AND ${LICENSES_ADD_ONS}" \
      org.qchem-workbench.libxc-patch.name="libxc-host-memory" \
      org.qchem-workbench.libxc-patch.sha256="${LIBXC_HOST_MEMORY_PATCH_SHA256}" \
      org.qchem-workbench.libxc-patch.source-commit="${GPU4PYSCF_COMMIT}" \
      org.qchem-workbench.libxc-patch.libxc-commit="${LIBXC_COMMIT}" \
      org.qchem-workbench.pyscf-patch.name="pyscf-krylov-per-rhs-lindep" \
      org.qchem-workbench.pyscf-patch.sha256="${PYSCF_KRYLOV_PATCH_SHA256}" \
      org.qchem-workbench.pyscf-patch.source-commit="${PYSCF_COMMIT}"
ENV PATH=/opt/venv/bin:$PATH \
    PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    HOME=/home/qcw \
    CUPY_CACHE_DIR=/cache/cupy
USER 10001:10001
WORKDIR /bundle
ENTRYPOINT ["python", "-m", "qchem_workbench.runner"]
CMD ["/bundle"]

# The image under test: engine-cpu, engine-gpu, engine-cpu-full or engine-gpu-full.
FROM ${ENGINE_TARGET} AS engine-test
USER root
RUN --mount=type=bind,source=container/engine/test.lock,target=/tmp/locks/test.lock \
    pip install --no-cache-dir --require-hashes --no-deps -r /tmp/locks/test.lock \
 && pip check
USER 10001:10001
ENTRYPOINT []
CMD ["python", "-m", "pytest", "--version"]
