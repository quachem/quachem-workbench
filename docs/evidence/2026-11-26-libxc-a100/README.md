# The patched Libxc on an A100 with concurrent managed access

Measured 2026-11-27 (UTC; the evening of 2026-11-26 in the project lead's time zone) by Claude for the project lead, on a rented Lambda Cloud instance, from `main` as of 2026-11-26.

## Machine

- Instance type `gpu_1x_a100_sxm4` (1x A100 40 GB SXM4, 30 vCPUs, 200 GiB memory) in region `us-east-1`, at 199 cents per hour from the instance-types API. No persistent filesystem was attached.
- GPU `NVIDIA A100-SXM4-40GB`, compute capability 8.0, driver 570.148.08 (CUDA 12.8), Docker 28.3.1 (`logs/nvidia-smi.txt`, `logs/docker-version.txt`).
- The engine's GPU probe (`python -m qchem_workbench.runner.gpuprobe` in the image, `logs/gpuprobe.json`) reports `concurrent_managed_access: true`, driver and runtime version 12080, and the `libxc-host-memory` patch record (patch SHA-256 `65d5a04d…e225`, gpu4pyscf `ec51bd32`, Libxc `f1eb21e8`). CuPy's device properties agree: `concurrentManagedAccess` 1, `managedMemory` 1, `pageableMemoryAccess` 1 (`logs/gpu-props.txt`).
- On this GPU `launch_mode()` chooses normal launches because the GPU has concurrent managed access, so the patched library runs with asynchronous launches here, as it does on a GPU without concurrent managed access when the record is present.

## Image

- `qcw-engine-test:dev`, `sha256:aad85d77c8665c5d55cc726a06ac15107c9783d0890a160ded2fd9f7502e86f3` (`logs/image-id.txt`), built on the instance from `container/engine/Dockerfile` (target `engine-test`) with BuildKit and an empty cache (`logs/build.txt`). The digest differs from the RTX 3070 image's, because the build ran on another machine at another time.
- The build, including the Libxc stage for `70-real;80;90-real;100-real;120-real`, took 9 min 57 s on 30 vCPUs (03:11:41 to 03:21:38).
- `CUDA_LAUNCH_BLOCKING` is unset in the image (`logs/launch-blocking-env.txt`), and `run.sh` ran the suite with `env -u CUDA_LAUNCH_BLOCKING`.

## Results

- `logs/engine-suite.txt`: `bash scripts/engine-tests.sh -rfE` passed 210 of 210 tests in 17 min 52 s, with no failures or errors. The run also reported 215 warnings.
- `logs/repro.json` (`docs/evidence/2026-11-25-libxc-081/repro.py`, normal launches): water/def2-SVP against the CPU. LDA 5.8e-12, PBE 7.3e-12, B3LYP 7.2e-12, PBE0 7.3e-12, r2SCAN 4.1e-12 and ωB97X-V 6.1e-9 Eh. On the RTX 3070 the same check gave differences of the same size, at most 7.4e-12 Eh and 6.1e-9 Eh for ωB97X-V.
- `logs/omega.json` (`omega_check.py`): omega overrides and `_set_omega` after evaluation agree with the CPU to 3.6e-15 in exc and vrho, and vsigma agrees to 2.0e-14 relative to max(1, |vsigma|). Setting omega to 0.4 changed exc by up to 0.022, and setting the default back reproduced the first result exactly.
- `logs/bench-runner-choice-{1,2,3}.json` and `logs/bench-log-{1,2,3}.txt` (`bench.py`, B3LYP-D3(BJ)/def2-SVP opt-freq, the runner choosing the launch mode): the runner chose normal mode in every job.
  - Water: median 23.99 s (23.99, 23.93, 23.99).
  - Ethanol: median 34.97 s (34.94, 35.03, 34.97).
  - Energies match the CPU energies of `docs/evidence/2026-11-25-libxc-081/bench-cpu.json` to 3.6e-12 (water) and 3.1e-11 Eh (ethanol).
  - The water job of about 45 s at the start of each file is bench.py's warm-up job, which fills the CuPy kernel cache of a fresh container.
  - On the RTX 3070 with the same patch, the medians were 22.9 s and 46.1 s.

## Times and cost

All times are UTC on 2026-11-27, from `logs/times.txt` and the helper's output.

- 03:07:19 launch request; 03:10:58 status active; 03:11 self-terminate timer installed; 03:11:41 build started; 03:21:40 suite started; 03:39:36 suite finished; 03:39:42 to 03:48:02 water, omega and bench checks; 03:48:39 terminate request; 03:50:19 the API reported the instance as `terminated`.
- The instance ran 41 min 20 s from the launch request to the terminate request, and 43 min to the `terminated` status. At $1.99 per hour that is about $1.37 to $1.43.
- Afterwards the API listed no instances and no file systems.

## Procedure

- `scripts/lam.py` reads the Lambda API key from `~/.config/qcw/lambda-api-key` and sends it only as the Authorization header to `https://cloud.lambda.ai/api/v1`. It lists A100 instance types, registers the `qcw-cloud-gpu` SSH key, launches, reports status and terminates. Its `pushkey` command sends the key over SSH standard input into `/root/.lambda-key` (mode 600, owner root) on the instance.
- `scripts/selfterm.sh` terminates the instance through the API, reading an Authorization header file that is built on the instance from the root-only key file. A transient systemd timer (`systemd-run --on-active`) was set to run it 85 min after the launch request, so it would have fired even if this PC had slept. It never fired, because the instance was terminated first. The timer counts on the monotonic clock; its displayed wall-clock time moved from 04:32:22 at install to 04:35:38 at the end (`logs/selfterm-timer.txt`), so the instance's wall clock changed by about 3 min during the run.
- `scripts/run.sh` ran on the instance: the Docker GPU check, the image build, the GPU probe and the suite. `scripts/waiter.sh` started `scripts/extras.sh` after the suite. The container user could not write `/out/repro.json` and `/out/omega.json` in that first pass, so after making the logs directory writable `scripts/extras2.sh` repeated `repro.py` and `omega_check.py` and added bench runs 2 and 3. Before its write failed, the first pass printed six energy differences of the same size (`repro-log.txt` holds the second pass).
- `logs/engine-info.txt` records that `qcw engine info` does not run inside the engine image, which does not install the CLI's dependency `typer`; the probe above provides the same GPU fields. Later runs use `docker run --rm --gpus all <image> engine-info`, the runner's own command, which needs no `typer`.
- `scripts/scan.py` checked every file in this directory for any 8-character piece of the API key and found none.
