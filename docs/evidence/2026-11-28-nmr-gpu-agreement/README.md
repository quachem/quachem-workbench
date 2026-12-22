# GPU against CPU for the NMR step

Run on 2026-12-22 by Claude for the developer (NMR plan, Task 10), on the local GPU with the machine-wide GPU lock.

- Machine: Windows 11, Docker Desktop with WSL2, NVIDIA GeForce RTX 3070 (8 GB), driver 610.88.
- Image `qcw-engine-test:nmr`, ID `sha256:44cd84a77cf773f9d96743fb1b9c2f5da67745d06c3e6a658c63c778a079bdf2`, built by `scripts/engine-tests.sh` from this branch. PySCF 2.15.1, GPU4PySCF 1.9.2, pyscf-properties 4eee5a43. Normal launch mode.
- Command and output: `engine-tests.txt`. All 19 tests passed: the 8 CPU tests of `tests/engine/test_engine_nmr.py`, the opt job with an NMR step in `tests/engine/test_engine_run_bundle.py`, and the 10 tests of `tests/engine/test_engine_nmr_gpu.py`.
- The NMR step's SCF used its defaults: 1e-10 hartree in energy and 1e-6 in the orbital gradient (`docs/evidence/2026-11-28-nmr-probe`, "SCF tolerance checks"), grid level 3.

| Method | Molecule | Basis | Largest isotropic difference (ppm) | Result |
|---|---|---|---|---|
| B3LYP | methane | def2-SVP | 1.82e-4 | pass |
| PBE0 | methane | def2-SVP | 2.19e-4 | pass |
| B3LYP | acetone | def2-SVP | 2.34e-4 | pass |
| PBE0 | acetone | def2-SVP | 3.21e-5 | pass |
| B3LYP | methane | pcSseg-1 | 7.58e-5 | pass |
| PBE0 | methane | pcSseg-1 | 1.33e-4 | pass |
| B3LYP | acetone | pcSseg-1 | 7.60e-5 | pass |
| PBE0 | acetone | pcSseg-1 | 1.68e-5 | pass |

The largest difference of any tensor element for acetone in pcSseg-1 was 1.73e-4 ppm for B3LYP and 4.43e-5 ppm for PBE0. The tolerance is 1e-3 ppm (provisional). B3LYP and PBE0 are therefore enabled on the GPU.

CAM-B3LYP and Hartree-Fock run on the CPU only: GPU4PySCF 1.9.2 asserts that its shielding code does not support range-separated functionals, and its code reads `mf._numint`, which a Hartree-Fock object lacks (probe of 2026-11-27, `docs/evidence/2026-11-27-spectroscopy-ts-probe`).
