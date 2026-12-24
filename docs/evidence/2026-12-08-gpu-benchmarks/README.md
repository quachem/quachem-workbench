# GPU benchmarks: RTX 3070, A100 and H100

Measured from 2026-12-03 to 2026-12-08 by Claude for the developer. The same six pyridine UV-Vis jobs ran one at a time on the developer's RTX 3070 and on rented Lambda Cloud A100 and H100 instances. A second H100 run measured eight of those jobs at once and one 168-atom molecule. The scripts are in [scripts/benchmarks/cloud-gpu](../../../scripts/benchmarks/cloud-gpu/README.md).

## Jobs

The jobs are pyridine's UV-Vis tier B jobs from the validation suite's workstation profile, built by `make_bundles.py` from the suite's own job definitions and run with the local executor's `docker run` command, with every CPU thread given to the job. Each job computed the same number of excited states on every machine.

- Six timed GPU jobs: ωB97X-3c singlets, PBE0/def2-TZVP triplets and singlets, CAM-B3LYP/def2-TZVPD singlets, Hartree-Fock/def2-TZVP singlets and CAM-B3LYP/def2-TZVP singlets.
- One warm-up job ran first in each cloud run (Hartree-Fock/def2-TZVP triplets, which stops with `ground_state_unstable` as it does locally). The first job in a fresh container fills the CuPy kernel cache, so it is not counted.
- One tier A0 job ran on the CPU in each cloud run: pyridine, CAM-B3LYP/def2-SVP, 5 singlets, gas phase.

Job time is `finished_at` minus `started_at` in each result's provenance. `extract.py` reads the result files in this folder and writes `gpu-benchmarks.json` and `jobs.csv`.

## Machines

| Machine | GPU | CPU | Price | Date | Image digest |
|---|---|---|---|---|---|
| Developer's workstation | RTX 3070, 8 GB | AMD Ryzen 5 3600, 6 cores, 12 threads | own hardware | 2026-12-03 | `sha256:8d18c527…7befb` |
| Lambda `gpu_1x_a100_sxm4` | A100 SXM4 40 GB | 30 vCPUs, 200 GiB | $1.99 per hour | 2026-12-04 | `sha256:1b1ab36f…a010` |
| Lambda `gpu_1x_h100_sxm5` | H100 SXM 80 GB HBM3 | 26 vCPUs, Xeon Platinum 8480+ | $4.89 per hour | 2026-12-08 | `sha256:1b1ab36f…a010` |

Both images are builds of `qcw-engine:0.4.0` with PySCF 2.15.1 and GPU4PySCF 1.9.2. The RTX 3070 times come from the tier B pilot of 2026-12-03 (`rtx3070/pilot-pyridine.json`, copied from `docs/evidence/2026-11-28-uv-vis-validation/pilot-tier-b-timing.json` on the `uv-vis` branch). Both cloud instances report CUDA 12.8 in each result's provenance. Instance IDs and addresses are left out.

## Results

| Job | RTX 3070 (s) | A100 (s) | H100 (s) | A100 speed-up | H100 speed-up |
|---|---|---|---|---|---|
| ωB97X-3c singlets | 78.9 | 52.2 | 42.9 | 1.51 | 1.84 |
| PBE0/def2-TZVP triplets | 89.5 | 35.7 | 30.6 | 2.51 | 2.92 |
| CAM-B3LYP/def2-TZVPD singlets | 521.4 | 149.8 | 109.3 | 3.48 | 4.77 |
| Hartree-Fock/def2-TZVP singlets | 90.9 | 46.2 | 39.5 | 1.97 | 2.30 |
| PBE0/def2-TZVP singlets | 109.4 | 41.6 | 34.8 | 2.63 | 3.14 |
| CAM-B3LYP/def2-TZVP singlets | 192.7 | 61.6 | 51.4 | 3.13 | 3.75 |
| **Six jobs** | **1082.8** | **387.1** | **308.5** | **2.80** | **3.51** |
| Tier A0 on the CPU | did not finish in 13 min | 110.8 | 99.6 | | |

Speed-ups are against the RTX 3070. The H100 ran the six jobs 1.25 times faster than the A100 (1.17 to 1.37 per job). The largest job gained the most on both cards. Pyridine has 11 atoms, and these jobs do not fill a large GPU, so one job at a time leaves most of an A100 or H100 idle.

At the hourly price, the six jobs cost $0.21 of A100 time and $0.42 of H100 time. For jobs of this size the A100 does the same work for half the price.

## Runs and cost

| Run | Launch request (UTC) | Jobs (UTC) | Cost | Outcome |
|---|---|---|---|---|
| A100 | 2026-12-04 06:21:44 | 06:30:49 to 06:40:10 | about $0.66 (20 min to the terminated status) | data in `a100/` |
| H100, first attempt | 2026-12-04 17:46:22 | none | about $2.54 (40 min to the terminate request) | no data |
| H100 | 2026-12-08 18:08:07 | 18:21:02 to 18:28:41 | about $1.70 (from launch to termination after 18:28) | data in `h100/` |
| H100, packing and valinomycin | 2026-12-08 19:23:57 | 19:40:20 to 20:06:03 | about $3.44 (42 min to the terminating status) | data in `h100-packing/`, `h100-valinomycin/` |

The first H100 attempt produced no data because of a bug in the local driver script. The SSH host-key check failed when the script first connected, the script did not test for the failure, and the instance waited idle until the script's time limit terminated it. The fixed driver (`driver_common.sh`) uses a fresh known-hosts file for each run and terminates the instance as soon as any setup step fails. Both H100 runs of 2026-12-08 used the fixed driver. The A100 run used an earlier driver with the same on-machine timer.

Between 9 and 16 minutes of each cloud run went to boot, SSH and streaming the 4.1 GB compressed engine image into `docker load`.

## Files

- `gpu-benchmarks.json`: machines, runs, costs, every job's start, finish and time on each machine, totals, speed-ups, and the packing and valinomycin results.
- `jobs.csv`: one row per job with the three times and state counts.
- `a100/`, `h100/`: `times.txt` (the instance's start and end log per bundle), `jobs/<bundle>/result.json` (the full result with provenance) and, for the H100, `host.txt` (vCPUs, GPU and CPU model).
- `rtx3070/pilot-pyridine.json`: the RTX 3070 times.
- `h100-packing/`: the packing run's `logs/` (`times.txt`, `gpu.csv`, `gpu-apps.csv`, `job-*.txt`), `warmup/`, `jobs/<bundle>-c<copy>/result.json`, `p1-summary.txt`, `host.txt` and `driver.log`.
- `h100-valinomycin/`: `result.json`, `times.txt`, `gpu.csv`, `gpu-apps.csv`, `job-L168.txt` and `p2-summary.txt`.
- `extract.py`: rebuilds the JSON and CSV files from the files above.

Bundle numbers: 15 warm-up, 12 ωB97X-3c, 05 PBE0 triplets, 02 CAM-B3LYP/def2-TZVPD, 14 Hartree-Fock, 04 PBE0 singlets, 00 CAM-B3LYP/def2-TZVP, 18 tier A0 on the CPU.

## Packing on the H100

This run measured how many of the six timed jobs an H100 completes per hour when eight run at once. `launch_when_free.sh` started `run_benchmark.sh` with `N_LIST=8`, `LARGE=L168`, a 900 s limit for the large job and a 2820 s cap. After the warm-up, the instance ran three copies of the six jobs (18 jobs) eight at a time, with 26 / 8 = 3 CPU threads per job.

| | One at a time (26 threads) | Eight at once (3 threads each) |
|---|---|---|
| Jobs | 6 | 18, all completed |
| First start to last finish | 312.6 s | 1056.4 s |
| Jobs per hour | 69.1 | 61.3 |
| Mean time per job | 51.4 s | 415.4 s |
| Peak GPU memory | | 40,030 of 81,559 MiB |
| Mean GPU utilisation | | 50% |

Running eight jobs at once completed fewer jobs per hour than running them one at a time. Each job took about eight times as long with 3 threads as with 26, and the GPU was busy only half the time, so the CPU part of these small jobs limits them. Small UV-Vis jobs like these gain nothing from packing on a large GPU. More CPU threads per job help them more than a larger GPU does, so CPU cluster nodes or a smaller GPU suit them. Times are from each result's provenance; the peak memory and utilisation are from `nvidia-smi` samples every 3 s (`h100-packing/p1-summary.txt`, `h100-packing/logs/gpu.csv`).

## Valinomycin, 168 atoms, on the H100

One ωB97X-3c single point of valinomycin (168 atoms, 1464 basis functions, exact Coulomb and exchange, geometry from the GPU4PySCF benchmark set at commit 6f021080, Apache-2.0) ran alone after the packing phase with all 26 CPU threads. `make_big_bundles.py` built it as bundle L168.

- It completed in 438.0 s (about 7.3 minutes), with the SCF converged (`h100-valinomycin/result.json`).
- Peak GPU memory was 3,071 of 81,559 MiB and mean GPU utilisation 98% (`h100-valinomycin/p2-summary.txt`, `gpu.csv`).

A molecule of this size keeps the H100 busy, which the small pyridine jobs do not. This run measures time only; the workbench's validation covers molecules of up to 36 atoms.

The run cost about $3.44: 42 minutes from the launch request at 19:23:57 UTC to the terminating status at 20:06:08 UTC, at $4.89 per hour, of which 16 minutes went to boot and the image upload. `h100-packing/driver.log` is the driver's log with the instance ID and address removed.
