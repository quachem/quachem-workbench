# NMR validation, tier A0: GPU against CPU shieldings

Run on 2026-12-23 for the NMR plan (`docs/superpowers/plans/2026-11-28-nmr.md`, Task 23). Tier A0 computes B3LYP and PBE0 GIAO shieldings in pcSseg-1 on the CPU and on the GPU for methane, ethylene, benzene, acetone, acetonitrile and methanol, and passes when every atom's isotropic shielding agrees within 1e-3 ppm (provisional tolerance).

- **Result:** all 12 molecule and method pairs pass. The largest difference is 1.5e-4 ppm (benzene, B3LYP), and every row is listed in `report.md`.
- **How it ran:** the jobs were planned with `python -m qchem_workbench.validation plan --profile workstation --tiers nmr` and run one at a time with `run-jobs` (`validation/batch.py`). Each job's coordinates were fixed at planning, so both devices computed the same structure.
- **CPU jobs:** the 12 CPU jobs ran on a Slurm cluster in a Python environment with PySCF 2.15.1, at commit 936c977. The run section of `report.md` names the environment's packages and modules. The home folder in its path is replaced with `<home>`.
- **GPU jobs:** the 12 GPU jobs ran on an NVIDIA GeForce RTX 3070 through the workbench service, in the engine image `qcw-engine-test:qmmm` with the workbench at commit 063abe8 mounted. Each took 34 to 62 s.
- **What this shows:** the GPU and CPU paths of the NMR step give the same shieldings. It says nothing about agreement with experiment, which tier C (DELTA50) tests.
- **Files:** `results.json` and `report.md` hold only the tier A0 section. The tier C rows of the same results file were left out, because tier C had not run yet.
