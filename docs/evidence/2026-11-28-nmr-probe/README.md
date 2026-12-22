# Engine probe for the NMR step

Run on 2026-12-21 and 22 by Claude for the developer, for the NMR plan (`docs/superpowers/plans/2026-11-28-nmr.md`, Task 2). The probe of 2026-11-27 (`../2026-11-27-spectroscopy-ts-probe/`) covered methane in def2-SVP. This probe checks TMS and acetone in pcSseg-1 and pcSseg-2 on the CPU and the GPU, the coupled-perturbed settings of each engine and a PCM SCF object. It is not a validation run.

## Machine and image

- Windows 11, Docker Desktop with WSL2, NVIDIA GeForce RTX 3070 (8 GB), driver 610.88 (`probe-gpu.txt`, lines 1-2).
- Image `qcw-engine-test:nmr`, built by `scripts/nmr-probe.sh` from `container/engine/Dockerfile` (target `engine-test`), ID `sha256:5bd9645a2fc96ba40500be40672323b9a88bd675e58c51ced8946eb2f42a0d20` (line 124). PySCF is 2.15.1, GPU4PySCF 1.9.2 and pyscf-properties commit 4eee5a43.
- Other agents ran engine tests on the same machine while the probe ran, so the times show what each case took on a busy machine and compare only roughly.

## Files

- `probe_nmr.py`: TMS (a Td structure written for the probe, Si-C 1.8717 Å, C-H 1.093 Å) and acetone, B3LYP and PBE0 on the CPU and the GPU, CAM-B3LYP and Hartree-Fock on the CPU, pcSseg-1 and pcSseg-2, grid level 3, SCF `conv_tol` 1e-9; then acetone in B3LYP/pcSseg-1 with IEF-PCM chloroform on each device.
- `probe-gpu.txt`: the full output. `scripts/nmr-probe.sh` regenerates it.

## Results

- **Every gas-phase case ran** and printed its shieldings (lines 50-121).
- **Neither engine reports convergence of the coupled-perturbed equations.** pyscf-properties' `solve_mo1` returns the orbitals of `pyscf.scf.cphf.solve` and no convergence flag (its source is printed on lines 3-48). The CPU object held `conv_tol=1e-09 max_cycle_cphf=20 cphf=True` (for example line 50). GPU4PySCF's `eval_shielding(mf)` takes no settings (line 49); its source calls `cphf.solve(..., max_cycle=20, tol=1e-10)`. The runner therefore records `cphf_converged = None` (route (b) of the plan; `docs/decisions.md`, "NMR step: engine settings").
- **GPU against CPU.** The largest isotropic differences were 9.8e-5 ppm (TMS, B3LYP/pcSseg-1, line 55), 3.2e-4 ppm (TMS, PBE0/pcSseg-1, line 61), 1.6e-3 ppm (TMS, B3LYP/pcSseg-2, line 73), 6.2e-4 ppm (TMS, PBE0/pcSseg-2, line 79), 1.2e-2 ppm (acetone, B3LYP/pcSseg-1, line 91), 1.1e-2 ppm (acetone, PBE0/pcSseg-1, line 97), 8.0e-3 ppm (acetone, B3LYP/pcSseg-2, line 109) and 2.1e-2 ppm (acetone, PBE0/pcSseg-2, line 115). The acetone differences are largest for the carbonyl oxygen and carbon (for example −386.2898 against −386.3017 ppm for the oxygen, lines 88 and 90). They exceed the plan's 1e-3 ppm tolerance, so the NMR step stays on the CPU for every method until the cause is found and the GPU-against-CPU engine test (`tests/engine/test_engine_nmr_gpu.py`) passes.
- **TMS shieldings** in B3LYP: carbon 178.7309 ppm and hydrogen 31.3096 ppm in pcSseg-1 (line 52), 178.6630 and 31.3116 ppm in pcSseg-2 (line 70). The methyl carbons of acetone are equal by symmetry in every case (for example 149.2260 ppm twice, line 88).
- **Times on the CPU** (busy machine): TMS in B3LYP/pcSseg-2 (355 basis functions) took 434 s for the SCF and 837 s for the shieldings (line 69); CAM-B3LYP took 1947 s for its shieldings (line 81). On the GPU the same B3LYP case took 92 s and 269 s (line 71).
- **PCM.** pyscf-properties refuses a PCM SCF object with `NotImplementedError: NMR shielding with Solvent` (line 122). GPU4PySCF runs one without an error (line 123) and gives shieldings that differ from the gas phase, but the probe does not show whether it includes the solvent's response in the coupled-perturbed equations. The NMR step therefore runs in the gas phase only.

## SCF tolerance check (2026-12-22)

`scf_tolerance.py` repeats acetone in B3LYP/pcSseg-1 on both devices with the SCF converged to 1e-9 and to 1e-12 hartree, and at grid levels 3 and 5 (`scf-tolerance.txt`). At 1e-9 the largest CPU-GPU difference is 1.19e-2 ppm, as in the probe; at 1e-12 it is 5.85e-5 ppm on grid level 3 and 9.6e-7 ppm on level 5. The difference therefore comes from the SCF's convergence, which the shieldings feel more than the energy (the energies differ by 6.2e-11 hartree at 1e-9). The NMR step converges its own SCF to 1e-12 hartree by default (`core/nmr_step.py`, provisional), whatever the job's ground-state tolerance.
