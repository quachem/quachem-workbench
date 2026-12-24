# GPU memory per job

This folder records how much GPU memory a job used with and without a share of the GPU's memory (docs/decisions.md, "GPU memory per job"). `probe.py` produced the rows below, each job in its own runner process.

- Machine: the developer's Windows 11 workstation with an NVIDIA GeForce RTX 3070 (8 GB, 8589410304 bytes as CUDA reports it), which also drives the desktop. The engine runs in Docker on WSL2.
- Engine: the engine-test image of this branch, GPU4PySCF 1.9.2.
- Memory: the GPU's `memory.used` from `nvidia-smi`, read every 0.2 s, less the first reading of the run. The reading covers the whole GPU, so the desktop's own changes during a run are inside it. "Pool" is the largest size of CuPy's memory pool that the runner saw (`largest_pool_bytes` in the result).
- The probe stops a run that grows more than 3500 MiB above its first reading, so no run filled the card.

## Before the share

With GPU4PySCF's own settings, every request above 100 MB goes straight to `cudaMalloc`, outside the pool and its limit. A pyridine UV-Vis job (Hartree-Fock/def2-SVP ground state, then the default step, CAM-B3LYP/def2-TZVP with 10 states) given a 3 GB pool limit grew past 3500 MiB above the first reading and was stopped, and so did the same job given 1.25 GB. The UV-Vis benchmark of 2026-11-28 measured 4 to 5.5 GiB above the baseline for such jobs.

## With the share

| Job | Share | Result | Memory above the first reading (MiB) | Pool (MiB) | Pool limit (MiB) | Time (s) |
|---|---|---|---|---|---|---|
| ethanol, r2SCAN-3c frequencies | default (no desktop) | completed | 918 | 286.5 | 6604.3 | 62.7 |
| ethanol, r2SCAN-3c frequencies | 3 GB | completed | 1108 | 286.5 | 2304.0 | 43.9 |
| ethanol, r2SCAN-3c frequencies | 1 GB | completed | 939 | 250.5 | 256.0 | 26.0 |
| pyridine, default UV-Vis step | 3 GB | gpu_out_of_memory | 2628 | 2204.9 | 2304.0 | 76.7 |
| pyridine, default UV-Vis step | 1.25 GB | gpu_out_of_memory | 899 | 413.8 | 512.0 | 70.6 |

These rows used a margin of 768 MiB for the memory outside the pool, so the pool limits are 256 MiB higher than the runner now sets (1 GiB margin). The ethanol energy was -155.0010586311311 hartree at every share, and the 21 frequencies agreed to 1e-8 cm⁻¹. At 1 GB the pool limit was below the 286.5 MiB the job takes by default, and the job planned smaller batches and finished. Pyridine's UV-Vis step fails at 3 GB in the Davidson solver, which asked for 537 MB with 2.31 GB in use; its subspace arrays are sized by the number of states, not by free memory.

An earlier run of formaldehyde's default UV-Vis step gave the same ground-state energy (-113.77838473545052 against -113.77838473545054 hartree) and the same ten excitation energies to 1e-10 eV with the default share and with 3 GB, using 791 and 788 MiB.

## The memory outside the pool

The memory above the first reading less the pool's largest size was 420 to 690 MiB in these runs, and 822 MiB in the 3 GB ethanol run, while the desktop was in use. The runner sets aside 1 GiB of each share for it.

## Repeating it

See the docstring of `probe.py`. The engine test `tests/engine/test_engine_gpu_memory.py` runs the ethanol and pyridine cases, in about 3.5 minutes on this machine.
