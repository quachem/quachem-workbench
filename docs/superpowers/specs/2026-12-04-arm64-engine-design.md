# arm64 engine and published images

The engine image runs only on x86-64 today, and every researcher builds it locally. This design adds arm64 (aarch64), so the workbench runs on Apple silicon Macs through Docker Desktop, on ARM CPU clusters and later on NVIDIA GH200 GPU nodes, and it publishes the engine images so researchers download them. The developer approved the direction and its scope on 4 December 2026 and set it before 1.0. Plan: `docs/superpowers/plans/2026-12-04-arm64-engine.md`.

## Decided

- **Images are published on GHCR under the quachem organisation** (developer, 4 December 2026). This settles spec section 8's open question: the project publishes built images with the licence files they need.
- **Three variants, built by GitHub Actions from tagged releases.** `ghcr.io/quachem/engine:<ENGINE_VERSION>` is one multi-architecture image: amd64 with CPU and GPU support (today's image) and arm64 for the CPU. `ghcr.io/quachem/engine:<ENGINE_VERSION>-gh200` is arm64 with GPU support for GH200 (sm_90). Builds use registry layer caching, so unchanged stages, the CUDA compiles included, are reused. A published version tag is never replaced. The image name leaves out the app's name, so the Plan 7 rename does not move it.
- **`qcw engine build` pulls by default.** It downloads the release's record, `engine-images.json`, pulls the image for this computer by its manifest digest and checks the image ID against the record. `qcw engine build --from-source` builds locally as today.
- **Remote targets fetch from GHCR where they can.** A Docker workstation runs `docker pull`. An Apptainer build job runs `apptainer pull`. `enroot import` fails on the compute nodes of the tested cluster, so an enroot build job keeps its own unpack-and-`mksquashfs` path and downloads the image layers from GHCR with `curl`, checking each layer's SHA-256. When the target cannot reach GHCR, each path falls back to today's upload from the researcher's computer.
- **Release notes list the images.** The release workflow appends a section with each variant's reference and digest and one line per platform on how to get it: Windows or Linux PC, Apple silicon Mac, Slurm with Apptainer, Slurm with Pyxis and enroot, GH200 nodes.
- **Builders.** Published images are always built by GitHub's native runners, so the pipeline is public and auditable. An Apple silicon Mac on the developer's network (16 GB, Docker Desktop with about 12 GB) is the development builder and test bench for arm64, including compiling the GH200 CUDA image, since nvcc needs no GPU. Compiling on a rented GH200 is a fallback only.
- **Compile parallelism is a build argument.** `BUILD_JOBS` (default 2) limits parallel compile jobs and nvcc threads in every CUDA stage, sized for 16 GB. CI uses the Mac's value, so a Mac build predicts the CI build.
- **No new runtime dependency.** Docker is already required and httpx already ships. CI uses the runners' `docker buildx` and `gh` with the workflow's token; cluster scripts use `curl`, `tar`, `sha256sum`, `apptainer` and `mksquashfs`.

## Findings

- Every pinned Python package has an aarch64 wheel or is pure Python, except `gpu4pyscf-cuda12x` 1.9.2 and `gpu4pyscf-libxc-cuda12x` 0.9.0, which have never shipped aarch64 files ([PyPI JSON API](https://pypi.org/pypi/gpu4pyscf-cuda12x/1.9.2/json)).
- The pinned `nvidia/cuda:12.6.3-devel-ubuntu24.04` digest is a multi-architecture index with an arm64 manifest, so the CUDA variants share one base digest.
- The Libxc build image (`pyscf/gpu4pyscf-pypa-manylinux2014`) is amd64 only. The GH200 variant builds Libxc in the arm64 `nvidia/cuda` devel image with the same sources, options and patches.
- The snapshot service refuses `ubuntu-ports` (503 on 4 December, 401 on 8 December 2026), but its snapshot of the primary archive also serves the arm64 indexes and packages, so both architectures install from the same snapshot (`docs/evidence/2026-12-04-arm64-inputs`).
- The CPU path never imports GPU4PySCF (`runner/device.py`). `runner/patches.py` finds site-packages through `gpu4pyscf-libxc-cuda12x`, which a CPU-only image lacks, so it must use `pyscf` instead.
- The image test that proves Libxc never calls `cudaMallocManaged` decodes x86-64 only; the GH200 variant needs an AArch64 decoder.
- `qcw targets image build` sends the local image's architecture without a check, so an x86 image on an ARM cluster fails with an exec-format error.
- GitHub's `ubuntu-24.04-arm` runners are free for public repositories, with 4 vCPUs, 16 GB of memory and a listed 14 GB of disk ([GitHub-hosted runners](https://docs.github.com/en/actions/reference/runners/github-hosted-runners)). The CUDA devel base alone is 3.7 GB compressed, so each build job frees disk first.
- Measured upstream on 4-vCPU GitHub runners: GPU4PySCF's CUDA 12 wheel build takes 16 to 21 minutes for three GPU architectures, and the Libxc CUDA 12 wheel about 46 minutes for five. CUDA compiles under QEMU are far slower, so each architecture builds natively.

## Design

- **One Dockerfile.** `TARGETARCH` and `ENGINE_VARIANT` choose the base stage (CUDA devel for amd64 and GH200, plain Ubuntu for arm64 CPU), the GPU stage (the patched Libxc for amd64, nothing for arm64 CPU, source builds of Libxc and GPU4PySCF for GH200) and the Ubuntu snapshot path. The GPU packages carry the marker `platform_machine == "x86_64"` in the lock; the GH200 variant installs CuPy and cuTENSOR from its own hashed lock and the two source-built wheels.
- **No GPU without GPU4PySCF.** The device probe reports the GPU as unusable when GPU4PySCF is missing, with a reason that names the GH200 image, so a job on the arm64 CPU image runs on the CPU and says why.
- **Variant choice.** The target check records `uname -m`, the NVIDIA GPUs it sees and whether `https://ghcr.io/v2/` answers. A target's `image_variant` setting is `auto` by default: arm64 with NVIDIA GPUs (or a Slurm target with GPU partitions) gets the GH200 image, and every other target gets the default image for its architecture.
- **Provenance.** Results record the Docker image ID as today. The release record maps each image ID to its GHCR reference and digest.
- **CI.** Pull requests that change the engine build the test image on both architectures and run `tests/engine` without the `gpu` mark, reading the release build cache. A test that fails only on arm64 is examined before any tolerance changes.

## Testing and evidence

- Host tests: the lock markers, the site-packages lookup, the probe without GPU4PySCF, the release record and notes, the pull and its checks, the probe's new facts, the variant choice, each target's registry path and its fallback, and the layer-download script against a fixture registry.
- Engine tests in CI on both architectures (CPU), and on the Apple silicon Mac during development.
- Manual checks: a real job on an Apple silicon Mac with the downloaded image, compared with x86; the registry paths on a Docker workstation and an Apptainer cluster, and the fallback on a cluster without internet.
- GH200: one Lambda `gpu_1x_gh200` run, which needs the developer's approval because it may pass the $2 per-run cap. It runs the GPU-marked engine tests and one real job, and records the evidence and the `decisions.md` update.

## Documented limits

- A login node's access to GHCR says nothing about compute nodes; a build job that cannot reach GHCR falls back to the upload once.
- The enroot registry path is checked on a real cluster only when one with internet on its compute nodes is available.
- enroot and Pyxis on an ARM GPU cluster stay untested until a cluster account is available.
- Other ARM GPUs (GB10, GB200) are not targeted. GPU4PySCF reported wrong CCSD results on GB10 ([gpu4pyscf#880](https://github.com/pyscf/gpu4pyscf/issues/880)), which the workbench does not run, but each GPU architecture needs its own validation run.
