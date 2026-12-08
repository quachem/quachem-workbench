# arm64 engine and published images

The engine image runs only on x86-64 today, and every researcher builds it locally. This design adds arm64 (aarch64), so the workbench runs on Apple silicon Macs through Docker Desktop, on ARM CPU clusters and later on NVIDIA GH200 GPU nodes, and it publishes the engine as layered images so researchers download only what their computer and jobs need. The developer approved the direction and its scope on 4 December 2026 and set it before 1.0. Plan: `docs/superpowers/plans/2026-12-04-arm64-engine.md`.

## Decided

- **Images are published on GHCR under the quachem organisation** (developer, 4 December 2026). This settles spec section 8's open question: the project publishes built images with the licence files they need.
- **Layered images, built by GitHub Actions from tagged releases** (developer, 8 December 2026). The engine is published as a small fixed set of images that share layers:
  - **Core** (CPU): Python, PySCF with its patch, the dispersion and basis-set packages, geomeTRIC and the job runner. It stays well under 1 GB.
  - **GPU**: the pinned `nvidia/cuda` base with CuPy, cuTENSOR, GPU4PySCF and the patched Libxc.
  - **QM/MM** add-on: OpenMM, PDBFixer and openff-forcefields. **Materials** add-on: ASE and spglib.
  - Published set: `ghcr.io/quachem/engine:<ENGINE_VERSION>-cpu`, `-gpu`, `-cpu-full` and `-gpu-full`, where `full` adds both add-ons. The CPU tags hold amd64 and arm64; the GPU tags hold amd64, and arm64 for GH200 (sm_90) after Phase 2. Four images cover every combination a target needs: the two add-ons together are a small fraction of the GPU layer, so splitting them into separate QM/MM and Materials images would double the build matrix to save a download that Docker skips anyway for layers it already has.
  - The core and add-on layers are built once per architecture and copied into each image with `COPY --link`, so they are byte-identical across images, and every image runs the same pinned PySCF. A CI check compares the layer digests.
  - Builds use registry layer caching, so unchanged stages, the CUDA compiles included, are reused. A published version tag is never replaced. The image name leaves out the app's name, so the Plan 7 rename does not move it.
- **The workbench chooses the image.** A target without a usable NVIDIA GPU gets a CPU image. A job that needs an add-on, such as a QM/MM job, needs a `full` image: the workbench pulls it, or says which layer the target's image lacks and how to get it. Results record the image ID, the variant and the manifest digest.
- **`qcw engine build` pulls by default.** It downloads the release's record, `engine-images.json`, pulls the image for this computer by its manifest digest and checks the image ID against the record. `qcw engine build --from-source` builds locally as today.
- **Remote targets fetch from GHCR where they can.** A Docker workstation runs `docker pull`. An Apptainer build job runs `apptainer pull`. `enroot import` fails on the compute nodes of the tested cluster, so an enroot build job keeps its own unpack-and-`mksquashfs` path and downloads the image layers from GHCR with `curl`, checking each layer's SHA-256. When the target cannot reach GHCR, each path falls back to today's upload from the researcher's computer.
- **Release notes list the images.** The release workflow appends a section with each variant's reference and digest and one line per platform on how to get it: Windows or Linux PC, Apple silicon Mac, Slurm with Apptainer, Slurm with Pyxis and enroot, GH200 nodes.
- **Builders.** Published images are always built by GitHub's native runners, so the pipeline is public and auditable. An Apple silicon Mac on the developer's network (16 GB, Docker Desktop with about 12 GB) is the development builder and test bench for arm64, including compiling the GH200 CUDA image, since nvcc needs no GPU. Compiling on a rented GH200 is a fallback only.
- **Compile parallelism is a build argument.** `BUILD_JOBS` (default 2) limits parallel compile jobs and nvcc threads in every CUDA stage, sized for 16 GB. CI uses the Mac's value, so a Mac build predicts the CI build.
- **No new host runtime dependency.** The add-on layers' packages (OpenMM, PDBFixer, openff-forcefields, ASE, spglib) are engine packages the developer approved on 8 December 2026, with their licences in `docs/decisions.md`. Docker is already required and httpx already ships. CI uses the runners' `docker buildx` and `gh` with the workflow's token; cluster scripts use `curl`, `tar`, `sha256sum`, `apptainer` and `mksquashfs`.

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

- **One Dockerfile.** Each published image is a build target (`engine-cpu`, `engine-gpu`, `engine-cpu-full`, `engine-gpu-full`). The CPU images start from plain Ubuntu and the GPU images from the pinned `nvidia/cuda` devel base; both install the same pinned Ubuntu packages and then receive the core, GPU and add-on layers as `COPY --link` copies of stages built once per architecture. A last small layer holds the image's variant and its patch record. The GPU packages carry the marker `platform_machine == "x86_64"` in the core lock and install in the GPU layer; the GH200 build installs CuPy and cuTENSOR from its own hashed lock and the two source-built wheels.
- **No GPU without GPU4PySCF.** The device probe reports the GPU as unusable when GPU4PySCF is missing, with a reason that names the GPU image, so a job on a CPU image runs on the CPU and says why.
- **Variant choice.** The target check records `uname -m`, the NVIDIA GPUs it sees and whether `https://ghcr.io/v2/` answers. A target's `image_variant` setting is `auto` by default: a target with NVIDIA GPUs (or a Slurm target with GPU partitions) gets a GPU image, arm64 only after Phase 2, and every other target a CPU image; the job's add-on needs choose between the plain and `full` image.
- **Provenance.** Results record the Docker image ID as today, and the image's variant from `/opt/qcw/variant`. The release record maps each image ID to its variant, GHCR reference and manifest digest.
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
