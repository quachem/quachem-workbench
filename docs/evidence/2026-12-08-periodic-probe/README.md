# Engine probe for periodic DFT

Run on 2026-12-08 by Claude for the developer, for the design in `docs/superpowers/specs/2026-12-08-periodic-dft-design.md`. The probe checks what each engine's periodic code does at the pinned versions. It is not a validation run.

## Machine and image

- Windows 11, Docker Desktop with WSL2, NVIDIA GeForce RTX 3070 (8 GB), driver 610.88.
- Image `qcw-engine:0.4.0`, ID `sha256:1b1ab36f63fa462d221d043df6cb87ac4ac80870158e37289288c00cae23a010`: PySCF 2.15.1, GPU4PySCF 1.9.2.
- `OMP_NUM_THREADS=8`; GPU runs with `CUDA_LAUNCH_BLOCKING=1`. The CPU probe and the first GPU probe ran at the same time, so their times show orders of magnitude only, and GPU times include one-time kernel compilation.

## Files

- `probe_cpu.py` and `probe-cpu.txt`: silicon (a = 5.431 Å, primitive cell, `gth-dzvp`, `gth-pbe`) with PBE on 2×2×2, 3×3×3 and 4×4×4 meshes with GDF and FFTDF; gradients with both; the FFTDF stress; PBE0 with GDF; bands at Γ and X.
- `probe_gpu.py` and `probe-gpu.txt`: the same cell on the GPU with GDF (energy, gradient, stress), the default fitting (FFTDF), PBE0, HSE06 and r2SCAN with GDF, `gth-dzvp-molopt-sr`, bands with GDF, and a two-dimensional cell. Its multigrid case called the API wrongly and is repeated in the second probe.
- `probe_gpu2.py` and `probe-gpu2.txt`: FFTDF and multigrid with gradient and stress, and bands with FFTDF and GDF.

## Results

The design's section 1.3 tabulates the numbers. In short: on the GPU, FFTDF and multigrid reproduce the CPU FFTDF energy (−7.84016572 hartree) and stress (−2.024e-4 hartree/bohr³) of silicon; CPU and GPU Gaussian density fits differ by 2.2e-4 hartree per cell; CPU gradients fail with GDF; GPU band paths fail with GDF; and a two-dimensional cell fails on the GPU with GDF.
