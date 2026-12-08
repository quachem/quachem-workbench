# syntax=docker/dockerfile:1

# The engine's Libxc, built with the host-memory patch (container/engine/patches/;
# docs/decisions.md, "The engine image builds Libxc with the host-memory patch"). The stage
# builds the exact sources of the gpu4pyscf-libxc-cuda12x 0.9.0 wheel, Libxc 7.1.2 and
# gpu4pyscf's libxc_prune.patch at ec51bd32. It uses the image, CMake options and CUDA
# architectures of gpu4pyscf's libxc_wheel.yml run 37396684151 (gpu4pyscf/lib/CMakeLists.txt
# lines 145 to 158 and .github/workflows/libxc_wheel.yml line 17 at ec51bd32). Every download is
# fetched by git commit (Libxc, the commit of tag 7.1.2) or checked against a pinned SHA-256 (the
# prune patch), and the patch file is checked against LIBXC_HOST_MEMORY_PATCH_SHA256.
# The patch replaces the libxc.so of exactly one wheel: the runtime stage fails unless
# requirements.lock installed gpu4pyscf-libxc-cuda12x 0.9.0 with its original libxc.so.
#
# One Dockerfile builds each engine variant, chosen by BuildKit's TARGETARCH and ENGINE_VARIANT:
# amd64-default (the CUDA base with GPU4PySCF and the patched Libxc) and arm64-default (plain
# Ubuntu, CPU only). The stages base-<arch>-<variant> and gpu-<arch>-<variant> hold what differs;
# an unknown combination fails at FROM because no stage has that name, and BuildKit builds only
# the stages the chosen variant needs. BUILD_JOBS sets the parallel jobs of every compile, so
# a build on a 16 GB machine predicts the CI build.
ARG TARGETARCH
ARG ENGINE_VARIANT=default
ARG BUILD_JOBS=2
ARG LIBXC_HOST_MEMORY_PATCH_SHA256=65d5a04d0f356d508fdbcbbcb60c1e927db15aec14e60229d1d61e81198ee225
ARG GPU4PYSCF_COMMIT=ec51bd32dcac670abf01a41001239c6b968d6381
ARG LIBXC_COMMIT=f1eb21e8d6743ed5ba519b8950c1ae02c3f5acd9
ARG LIBXC_WHEEL_VERSION=0.9.0
ARG LIBXC_WHEEL_LIBRARY_SHA256=b0aa4652dc95243e4192f73e42c5359f2f16dfc0c307acfd764c89c5478976a9

FROM pyscf/gpu4pyscf-pypa-manylinux2014@sha256:79c24e4a4bc6e577447f7ae0990e52d1fedc5d3344bab753738f2b6821a006f6 AS gpu-amd64-default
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

# Base images pinned by digest (spec section 9). The amd64 image starts from the CUDA devel
# base, because CuPy 13 compiles kernels at run time and needs the CUDA headers. Its labels
# name the Libxc patch that the gpu-amd64-default stage builds.
FROM nvidia/cuda:12.6.3-devel-ubuntu24.04@sha256:392c0df7b577ecae17a17f6ba7f2009c217bb4422f8431c053ae9af61a8c148a AS base-amd64-default
ARG LIBXC_HOST_MEMORY_PATCH_SHA256
ARG GPU4PYSCF_COMMIT
ARG LIBXC_COMMIT
LABEL org.qchem-workbench.libxc-patch.name="libxc-host-memory" \
      org.qchem-workbench.libxc-patch.sha256="${LIBXC_HOST_MEMORY_PATCH_SHA256}" \
      org.qchem-workbench.libxc-patch.source-commit="${GPU4PYSCF_COMMIT}" \
      org.qchem-workbench.libxc-patch.libxc-commit="${LIBXC_COMMIT}"

# The arm64 CPU image needs no CUDA, so it starts from plain Ubuntu 24.04 (the index digest,
# whose arm64 manifest docs/evidence/2026-12-04-arm64-inputs records).
FROM ubuntu:24.04@sha256:168a88cc61bdd95c8f871e3903d4e0a525e340c2b28a70dadd6d1503ecc7c391 AS base-arm64-default

# The arm64 CPU image has no GPU packages and no Libxc; the PySCF step appends its patch to this
# record.
FROM base-arm64-default AS gpu-arm64-default
RUN mkdir -p /out/sources \
 && printf '{"schema": "qcw.engine-patches.v1", "patches": []}\n' > /out/engine-patches.json

FROM gpu-${TARGETARCH}-${ENGINE_VARIANT} AS gpu

FROM base-${TARGETARCH}-${ENGINE_VARIANT} AS engine
ARG TARGETARCH
ARG ENGINE_VARIANT

# Ubuntu packages come from the Ubuntu snapshot service at a fixed time, so a rebuild installs
# the same versions (https://snapshot.ubuntu.com). The snapshot of the primary archive serves
# both amd64 and arm64, so only the pinned list differs by architecture. The CUDA apt source is
# removed because the image installs no CUDA packages beyond the base. The lists pin the
# versions, and tests/engine/test_engine_image.py checks them. pip comes from the pinned
# python3-venv, and patch applies the PySCF patch below.
# The snapshot redirects to HTTPS, and plain Ubuntu has no CA certificates until this step
# installs them, so apt skips TLS peer verification for snapshot.ubuntu.com during this step
# only. apt still checks the InRelease signature with the Ubuntu archive keyring and each
# package's SHA-256 from the signed indexes.
ARG UBUNTU_SNAPSHOT=20261124T000000Z
COPY container/engine/apt-packages.txt container/engine/apt-packages-arm64.txt /tmp/apt/
RUN case "${TARGETARCH}" in \
      amd64) list=/tmp/apt/apt-packages.txt ;; \
      arm64) list=/tmp/apt/apt-packages-arm64.txt ;; \
      *) echo "unsupported architecture: ${TARGETARCH}" >&2; exit 1 ;; \
    esac \
 && rm -f /etc/apt/sources.list.d/cuda*.list \
 && printf 'Acquire::https::snapshot.ubuntu.com::Verify-Peer "false";\n' > /etc/apt/apt.conf.d/99-qcw-snapshot \
 && printf 'Types: deb\nURIs: https://snapshot.ubuntu.com/ubuntu/%s\nSuites: noble noble-updates noble-security\nComponents: main universe\nSigned-By: /usr/share/keyrings/ubuntu-archive-keyring.gpg\n' "${UBUNTU_SNAPSHOT}" > /etc/apt/sources.list.d/ubuntu.sources \
 && apt-get update \
 && grep -v '^#' "$list" | xargs apt-get install -y --no-install-recommends \
 && rm -f /etc/apt/apt.conf.d/99-qcw-snapshot \
 && rm -rf /var/lib/apt/lists/* /tmp/apt
RUN python3 -m venv /opt/venv
ENV PATH=/opt/venv/bin:$PATH \
    PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1

# Every Python package is installed from a hashed lock without dependency resolution, so pip
# installs exactly the listed files and nothing else. pip check confirms the set is complete.
COPY container/engine/build.lock container/engine/requirements.lock /tmp/locks/
RUN pip install --no-cache-dir --require-hashes --no-deps -r /tmp/locks/build.lock \
 && pip install --no-cache-dir --require-hashes --no-deps --no-build-isolation \
      -r /tmp/locks/requirements.lock \
 && pip check

# In a variant with GPU4PySCF, the patched Libxc replaces the wheel's libxc.so, but only the
# libxc.so of the wheel it was built from: the build stops if the lock installed another
# gpu4pyscf-libxc-cuda12x version or a different library. A variant without the patched Libxc
# must not have GPU4PySCF either. The record says what was applied, and runner/patches.py reads
# it to choose the launch mode and checks the installed library against it. Libxc's source, the
# patches and Libxc's licence are kept beside it, because Libxc is under the MPL 2.0
# (docs/decisions.md). The image records its variant in /opt/qcw/variant.
ARG LIBXC_WHEEL_VERSION
ARG LIBXC_WHEEL_LIBRARY_SHA256
RUN --mount=type=bind,from=gpu,source=/out,target=/gpu \
    if [ -f /gpu/libxc.so ]; then \
      test "$(python -c 'from importlib.metadata import version; print(version("gpu4pyscf-libxc-cuda12x"))')" = "${LIBXC_WHEEL_VERSION}" \
      && echo "${LIBXC_WHEEL_LIBRARY_SHA256}  /opt/venv/lib/python3.12/site-packages/gpu4pyscf/lib/deps/lib/libxc.so" | sha256sum -c - \
      && cp /gpu/libxc.so /opt/venv/lib/python3.12/site-packages/gpu4pyscf/lib/deps/lib/libxc.so; \
    else \
      python -c 'import importlib.util, sys; sys.exit(importlib.util.find_spec("gpu4pyscf") is not None)'; \
    fi \
 && mkdir -p /opt/qcw/sources \
 && cp /gpu/engine-patches.json /opt/qcw/engine-patches.json \
 && cp -r /gpu/sources/. /opt/qcw/sources/ \
 && echo "${TARGETARCH}-${ENGINE_VARIANT}" > /opt/qcw/variant

# PySCF's per-root Krylov fallback, patched so that it solves each root's projected system in
# the eigenvectors of its overlap above lindep (container/engine/patches/; docs/decisions.md,
# "The engine image patches PySCF's per-root Krylov fallback"). The build stops unless the lock
# installed pyscf 2.15.1 with the linalg_helper.py that the patch was made against, and unless
# the patch applies and gives the pinned result. The step adds the patch to the record that
# the gpu stage wrote, and keeps the patch file in /opt/qcw/sources.
ARG PYSCF_VERSION=2.15.1
ARG PYSCF_COMMIT=643c127ea6f86811de060a7845184bf51235e5be
ARG PYSCF_KRYLOV_PATCH_SHA256=7402df14f6a10b039773a73a943d41f31c5a7ce1891860bb5f9b5173daf86531
ARG PYSCF_LINALG_HELPER_SHA256=ea94c37c7e03b19d07cbfd05da56550f72befb9c11e88bed6773dff3d21adc69
ARG PYSCF_LINALG_HELPER_PATCHED_SHA256=04aa4de34688ea41beb5d849b1d0bf112b591d1ede695f2dde7b30186f764b1b
COPY container/engine/patches/pyscf-krylov-per-rhs-lindep-2.15.1.patch /opt/qcw/sources/
RUN cd /opt/venv/lib/python3.12/site-packages \
 && echo "${PYSCF_KRYLOV_PATCH_SHA256}  /opt/qcw/sources/pyscf-krylov-per-rhs-lindep-2.15.1.patch" | sha256sum -c - \
 && test "$(python -c 'from importlib.metadata import version; print(version("pyscf"))')" = "${PYSCF_VERSION}" \
 && echo "${PYSCF_LINALG_HELPER_SHA256}  pyscf/lib/linalg_helper.py" | sha256sum -c - \
 && patch -p1 --batch --forward --no-backup-if-mismatch -i /opt/qcw/sources/pyscf-krylov-per-rhs-lindep-2.15.1.patch \
 && echo "${PYSCF_LINALG_HELPER_PATCHED_SHA256}  pyscf/lib/linalg_helper.py" | sha256sum -c - \
 && rm -f pyscf/lib/__pycache__/linalg_helper.*.pyc \
 && python -m compileall -q pyscf/lib/linalg_helper.py \
 && python -c 'import json, os; e = os.environ; path = "/opt/qcw/engine-patches.json"; \
record = json.load(open(path)); \
record["patches"].append({"name": "pyscf-krylov-per-rhs-lindep", \
  "file": "pyscf-krylov-per-rhs-lindep-2.15.1.patch", "sha256": e["PYSCF_KRYLOV_PATCH_SHA256"], \
  "source_commit": e["PYSCF_COMMIT"], \
  "pyscf_source": "https://github.com/pyscf/pyscf (tag v" + e["PYSCF_VERSION"] + ")", \
  "replaces_wheel": "pyscf==" + e["PYSCF_VERSION"], \
  "replaces_library_sha256": e["PYSCF_LINALG_HELPER_SHA256"], \
  "library": "pyscf/lib/linalg_helper.py", \
  "library_sha256": e["PYSCF_LINALG_HELPER_PATCHED_SHA256"]}); \
open(path, "w").write(json.dumps(record) + "\n")'

# ADD from a URL leaves the prune patch readable only by root, so everything is made readable.
RUN chmod -R a+rX /opt/qcw
LABEL org.quachem.engine.variant="${TARGETARCH}-${ENGINE_VARIANT}" \
      org.qchem-workbench.pyscf-patch.name="pyscf-krylov-per-rhs-lindep" \
      org.qchem-workbench.pyscf-patch.sha256="${PYSCF_KRYLOV_PATCH_SHA256}" \
      org.qchem-workbench.pyscf-patch.source-commit="${PYSCF_COMMIT}"

# The image runs only the job runner, never the service, so the wheel leaves out the interface
# bundle (web/app/dist), which hatch_build.py otherwise requires.
COPY pyproject.toml README.md LICENSE NOTICE hatch_build.py /src/
COPY src /src/src
RUN QCW_BUILD_WITHOUT_INTERFACE=1 pip install --no-cache-dir --no-deps --no-build-isolation /src

# The engine runs as an unprivileged user. HOME and the CuPy kernel cache are writable by any
# UID, because on Linux the executor runs the container as the researcher's own UID so that
# the files it writes into the bundle belong to them. The executor mounts the named volume
# qcw-cupy-cache at /cache, which Docker fills from this directory on first use.
RUN useradd --uid 10001 --user-group --create-home --home-dir /home/qcw qcw \
 && chmod 1777 /home/qcw \
 && mkdir -p /cache/cupy && chmod 1777 /cache /cache/cupy
ENV HOME=/home/qcw \
    CUPY_CACHE_DIR=/cache/cupy
USER 10001:10001

WORKDIR /bundle
ENTRYPOINT ["python", "-m", "qchem_workbench.runner"]
CMD ["/bundle"]

FROM engine AS engine-test
USER root
COPY container/engine/test.lock /tmp/locks/test.lock
RUN pip install --no-cache-dir --require-hashes --no-deps -r /tmp/locks/test.lock
USER 10001:10001
ENTRYPOINT []
CMD ["python", "-m", "pytest", "--version"]
