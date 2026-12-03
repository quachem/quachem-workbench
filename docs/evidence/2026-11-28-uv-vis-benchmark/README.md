# UV-Vis step: time and GPU memory for 10-, 21- and 34-atom molecules

This folder records how long the default UV-Vis step takes, and how much GPU memory it needs, for three molecules on the local GPU and on the CPU, in the gas phase and in ethanol. `scripts/uvvis-benchmark.sh` produced every number here, and `results.json` holds them with the machine description.

## Setup

- Machine: a Windows 11 workstation with an AMD Ryzen 5 3600 (6 cores, 12 threads), 96 GB of RAM (47 GiB visible to Docker) and an NVIDIA GeForce RTX 3070 (8192 MiB, driver 610.88, CUDA driver 13.3, CUDA runtime 12.8). The engine runs in Docker 29.5.2 on the WSL2 backend, and the display runs on the same GPU.
- Engine image: `qcw-engine:0.4.0`, image ID `sha256:8d18c527d1ffb2bf6e953acdce2294ae41722854e106b591d5dcff50a7e3befb`, built with `qcw engine build` from the engine inputs of commit e8b8d0e.
- Launch mode: normal kernel launches on the GPU, because the engine's Libxc keeps its data in host memory (`qcw engine info`).
- Molecules: pyrrole (10 atoms), 4-(dimethylamino)benzonitrile (21 atoms) and coumarin 1, 7-(diethylamino)-4-methylcoumarin (34 atoms), each built from SMILES.
- Structures: each molecule was optimised once with the default method, r2SCAN-3c, on the CPU (the pinned engine cannot run r2SCAN-3c on the GPU). The optimisation took 72 s for pyrrole (6 steps), 809 s for 4-(dimethylamino)benzonitrile (19 steps) and 3209 s for coumarin 1 (24 steps).
- Step: the default UV-Vis step, CAM-B3LYP/def2-TZVP with full TDDFT for 10 singlets. The step computes 13 states for the 10 it reports. The ethanol runs use IEF-PCM.
- Jobs: a `single-point` job with a Hartree-Fock/def2-SVP ground state (as in the validation suite) and the UV-Vis step at the optimised structure, run once for each device and phase. Each job ran alone on the machine, and each time below comes from one run.

## How the times and memory were measured

- The job total is the difference between `finished_at` and `started_at` in the result's provenance.
- The ground state is the time between the progress file's `scf` and `excited_states` stages.
- The step's SCF ends at the second `converged SCF energy` line of the engine log, which a watcher on the host polled every 0.25 s. The excitations run from there until the result file appears. The step's SCF time includes its basis-set and grid set-up and, in the first job after the container starts, the GPU initialisation.
- The peak GPU memory is the highest `memory.used` that `nvidia-smi` reported in samples taken every 500 ms during a GPU job. The value in brackets is the peak minus the first sample of the same run, which is what the display and other programs already held.

## Results

Times are in minutes. HF is the job's own ground state.

| Molecule | Atoms | Device | Phase | Total | HF | Step SCF | Excitations | Peak GPU memory in MiB (above baseline) |
|---|---|---|---|---|---|---|---|---|
| pyrrole | 10 | GPU | gas | 1.6 | 0.1 | 0.5 | 0.9 | 4413 (2329) |
| pyrrole | 10 | GPU | ethanol | 1.7 | 0.1 | 0.6 | 1.0 | 4507 (2423) |
| pyrrole | 10 | CPU | gas | 5.5 | 0.0 | 0.5 | 4.9 | |
| pyrrole | 10 | CPU | ethanol | 6.7 | 0.0 | 0.7 | 5.9 | |
| 4-(dimethylamino)benzonitrile | 21 | GPU | gas | 7.3 | 0.3 | 1.8 | 5.2 | 7620 (5540) |
| 4-(dimethylamino)benzonitrile | 21 | GPU | ethanol | 11.3 | 0.3 | 1.9 | 9.0 | 7772 (5044) |
| 4-(dimethylamino)benzonitrile | 21 | CPU | gas | 108.3 | 0.2 | 5.2 | 102.9 | |
| 4-(dimethylamino)benzonitrile | 21 | CPU | ethanol | 143.2 | not split | not split | not split | |
| coumarin 1 | 34 | GPU | gas | 23.6 | 0.5 | 4.5 | 18.4 | 6724 (4193) |
| coumarin 1 | 34 | GPU | ethanol | 26.8 | 0.5 | 4.8 | 21.4 | 7532 (4986) |
| coumarin 1 | 34 | CPU | gas | 604.9 | 1.5 | 22.7 | 580.8 | |
| coumarin 1 | 34 | CPU | ethanol | not run | | | | |

Notes on the table:

- The first run of 4-(dimethylamino)benzonitrile on the GPU in ethanol took 8.3 minutes with a peak of 7689 MiB, and the repeat in the table took 11.3 minutes. This molecule's GPU jobs peak within about 400 MiB of the card's 8192 MiB, so the time varies from run to run. The other jobs each ran once, so the table does not show their spread. The first run's stage markers were lost to a watcher fault (the watcher followed the service's staging folder for the job), which the script now avoids, so the repeat is the one with a split.
- The CPU run of 4-(dimethylamino)benzonitrile in ethanol also lost its stage markers for that fault, and only its total is known.
- The CPU run of coumarin 1 in ethanol was left out because the gas-phase run took about ten hours. In the other pairs, ethanol added 20 per cent (pyrrole, CPU), 32 per cent (4-(dimethylamino)benzonitrile, CPU) and 14 per cent (coumarin 1, GPU) to the gas-phase total, so it would take roughly 12 to 13 hours.
- A GPU run holds 4 to 5.5 GiB above the baseline, and the four GPU jobs of the two larger molecules reached 6.7 to 7.8 GiB of the 8 GiB card. A molecule larger than coumarin 1 is likely to exceed the card's memory, which this benchmark did not test.

## Comparison with the design's estimates

The design (section 1.8) estimated 10 to 25 minutes on the RTX 3070 and 30 to 80 minutes on the CPU for a molecule of 30 atoms. The largest molecule here has 34 atoms.

- GPU: the estimate held for the gas phase (coumarin 1 took 23.6 minutes). In ethanol it took 26.8 minutes, 1.8 minutes over the upper bound, for a molecule four atoms larger than the estimate's.
- CPU: the estimate did not hold. Coumarin 1 took 605 minutes (10.1 hours), about 7.6 times the upper bound of 80 minutes, and 4-(dimethylamino)benzonitrile with 21 atoms already took 108 minutes. The excitations account for almost all of the CPU time (96 per cent for coumarin 1).
- The GPU was 26 times faster than the CPU for coumarin 1 in the gas phase (23.6 against 605 minutes), 15 times for 4-(dimethylamino)benzonitrile and 3.5 times for pyrrole.

The design's CPU range needs revising to roughly 2 hours for 20 atoms and 10 hours for 34 atoms on this 12-thread CPU. A researcher without a GPU is likely to want the Tamm-Dancoff approximation (`approximation = "tda"`), which this benchmark did not time.

## Repeating the benchmark

`UVVIS_BENCH_HOME=<folder> bash scripts/uvvis-benchmark.sh` runs everything in an isolated data folder, and a stopped run continues where it stopped. The CPU run of coumarin 1 in ethanol was excluded with `UVVIS_BENCH_SKIP=coumarin1-cpu-ethanol`.
