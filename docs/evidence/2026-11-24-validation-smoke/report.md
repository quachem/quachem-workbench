# Validation report (smoke profile)

## Failed sections and findings

No section failed with an error.

Findings for review; they leave the exit code at 0:

- Tier A1/B r2scan-3c/own basis, ACONF: incomplete (sliced): The subset is incomplete, so its MAD is not compared.

Every workbench value below was computed through `qcw run` in the pinned engine image. Reference values come from the sources cited under Reference data.

Provisional choices, for the chemist collaborator's review:

- Tier A0, A1 and C tolerances are those of spec section 6, provisional until a pilot run and a chemist's review.
- Tier C uses fundamentals of grades A to C, observed in the gas phase, and not marked as estimated or calculated (OC, CF, SF).
- Tier C pairs computed harmonic frequencies with fundamentals by frequency order, counting degeneracy; the per-mode tables below let a reader check each pair.
- Tier C counts each distinct fundamental once in the scale-factor fit.
- Each fitted scale factor, relative factor and tolerance is provisional until the chemist collaborator reviews it.
- CCCBDB geometry comments are classified as equilibrium, vibrationally averaged, substitution, mass-dependent or not stated; only comments that say re or equilibrium count as equilibrium structures.

Provisional settings the jobs resolved, with their sources:

- basis = def2-tzvp (b3lyp-d3bj, hf): Spec section 4, chemistry defaults table (higher-level options use def2-TZVP)
- density_fitting = False (b3lyp-d3bj, pbe0-d3bj): Workbench choice: exact Coulomb and exchange for non-composite methods; provisional
- grid_level = 3 (b3lyp-d3bj, hf, pbe0-d3bj, r2scan-3c): PySCF 2.15.1 default (dft.gen_grid.Grids.level); a method can set a finer grid for frequency tasks (MethodSpec.hessian_grid_level)
- opt_convergence = {'convergence_energy': 1e-06, 'convergence_grms': 0.0003, 'convergence_gmax': 0.00045, 'convergence_drms': 0.0012, 'convergence_dmax': 0.0018} (b3lyp-d3bj, hf, pbe0-d3bj, r2scan-3c): PySCF 2.15.1 default (geomopt.geometric_solver.kernel docstring; geomeTRIC defaults)
- opt_max_steps = 100 (b3lyp-d3bj, hf, pbe0-d3bj, r2scan-3c): PySCF 2.15.1 default (geomopt.geometric_solver.kernel maxsteps)
- optimizer = geometric (b3lyp-d3bj, hf, pbe0-d3bj, r2scan-3c): geomeTRIC 1.1.1, a required dependency of GPU4PySCF 1.9.2; geomeTRIC against pyberny is an open question for the chemist collaborator
- pressure_pa = 101325.0 (b3lyp-d3bj, hf, pbe0-d3bj, r2scan-3c): PySCF 2.15.1 default (hessian.thermo.thermo pressure, 1 atm)
- scf_conv_tol = 1e-09 (b3lyp-d3bj, hf, pbe0-d3bj, r2scan-3c): PySCF 2.15.1 default (scf.hf.SCF.conv_tol)
- scf_max_cycle = 100 (b3lyp-d3bj, hf, pbe0-d3bj, r2scan-3c): PySCF 2.15.1 allows 50 cycles; the workbench allows 100 before reporting non-convergence
- symmetry_tolerance_bohr = 0.01 (b3lyp-d3bj, hf, pbe0-d3bj, r2scan-3c): NWChem's default atom-equivalence threshold for automatic symmetry detection (geometry directive keyword autosym, default 1d-2; threquiv = 1d-2 in src/geom/geom_input.F, applied to coordinates stored in atomic units); used for the point group and rotational symmetry number of RRHO thermochemistry
- temperature_k = 298.15 (b3lyp-d3bj, hf, pbe0-d3bj, r2scan-3c): IUPAC standard ambient temperature
- density_fitting = False (hf): Workbench choice: exact Coulomb and exchange; provisional

## Run

- Profile: smoke, from 2026-11-24T22:58:00.895476+00:00 to 2026-11-24T22:58:01.145229+00:00.
- Engine image digest: `sha256:71be68e2cf2ac0bede142dae75aff376a2f16fa9b36070bd512211a00998500f`.
- Workbench version: 0.1.0.dev0.
- Engine packages: basis-set-exchange 0.12, cupy-cuda12x 13.4.1, cutensor-cu12 2.2.0, geometric 1.1.1, gpu4pyscf-cuda12x 1.9.2, gpu4pyscf-libxc-cuda12x 0.9.0, numpy 2.2.6, pyscf 2.15.1, pyscf-dispersion 1.7.0, pyscf-properties 0.1.0, scipy 1.18.1.
- GPU: NVIDIA GeForce RTX 3070 (compute capability 8.6), launch mode synchronous.

## Reference data

- cccbdb: NIST Computational Chemistry Comparison and Benchmark Database, NIST Standard Reference Database Number 101, Release 22, May 2022, R. D. Johnson III (ed.), https://doi.org/10.18434/T47C7Z. Terms: The site offers no bulk download. The suite reads two pages per molecule at run time, at most one request every 15 seconds, and keeps the pages only in its local cache. (https://www.nist.gov/open/copyright-fair-use-and-licensing-statements-srd-data-software-and-technical-series-publications)
- gmtkn55: L. Goerigk, A. Hansen, C. Bauer, S. Ehrlich, A. Najibi and S. Grimme, Phys. Chem. Chem. Phys. 2017, 19, 32184-32215, https://doi.org/10.1039/C7CP04913G. Terms: No licence or terms of use stated on the GMTKN55 pages (checked 2026-11-24). Downloaded at run time and cited; not redistributed. (https://www.chemie.uni-bonn.de/grimme/de/software/gmtkn/gmtkn55)
- psi4: D. G. A. Smith et al., Psi4 1.4: Open-source software for high-throughput quantum chemistry, J. Chem. Phys. 2020, 152, 184108, https://doi.org/10.1063/5.0006002; test files from psi4/psi4 at tag v1.10 (commit f2492db10de56b30b188239bdc6b4cfbc4a23bd5). Terms: LGPL-3.0 (COPYING.LESSER at the pinned commit). Downloaded at run time; not redistributed. (https://github.com/psi4/psi4/blob/f2492db10de56b30b188239bdc6b4cfbc4a23bd5/COPYING.LESSER)
- shimanouchi: T. Shimanouchi, Tables of Molecular Vibrational Frequencies, Consolidated Volume I, NSRDS-NBS 39 (National Bureau of Standards, Washington, 1972), https://nvlpubs.nist.gov/nistpubs/Legacy/NSRDS/nbsnsrds39.pdf. Terms: The PDF's title page states: copyright 1972 by the Secretary of Commerce on behalf of the United States Government. The suite downloads the PDF at run time to check its committed, cited transcription. (https://www.nist.gov/open/copyright-fair-use-and-licensing-statements-srd-data-software-and-technical-series-publications)

## Tier A0: pipeline correctness

Tolerances (Spec section 6, tier A0 (provisional until a pilot run and a chemist's review)): energy 1e-06 hartree, gradient 1e-05 hartree/bohr, frequencies 0.5 cm-1 between the CPU and the GPU; nuclear repulsion 1e-08 hartree, Hartree-Fock energy 1e-06 hartree and DFT energy 5e-05 hartree against Psi4.

### CPU against GPU

| Molecule | Method | Task | Energy (hartree) | Gradient (hartree/bohr) | Frequency (cm-1) | Result |
|---|---|---|---|---|---|---|
| water | b3lyp-d3bj | freq | 3.8e-13 | 1.5e-07 | 0.003 | pass |
| water | hf | freq | 2.1e-12 | 1.5e-07 | 0.001 | pass |

### Against Psi4

| Psi4 test | Method/basis | Reference (hartree) | Workbench (hartree) | Nuclear repulsion difference | Energy difference | Result |
|---|---|---|---|---|---|---|
| scf1 | hf/cc-pvqz | -25.1035468956 | -25.1035468958 | 2.3e-11 | 1.6e-10 | pass |
| dft-custom-hybrid-pbe0 | pbe0-d3bj/cc-pvdz | -128.8050966825 | -128.8050966758 | 0.0e+00 | 6.6e-09 | pass |

For DFT cases the workbench energy is shown without its dispersion term, which Psi4's reference does not include.

## Tier A1: reproduction of published GMTKN55 results

Tolerances (Spec section 6, tier A1 (provisional until a pilot run and a chemist's review)): 0.1 kcal/mol per reaction, and each subset's MAD within 0.02 kcal/mol of the published MAD.

| Method/basis | Subset | Reactions within tolerance | Published MAD (kcal/mol) | Workbench MAD (kcal/mol) | Largest page-reference difference (kcal/mol) | Result |
|---|---|---|---|---|---|---|
| r2scan-3c/own basis | ACONF | 1 of 1 | 0.07 | n/a | 0.018 | incomplete |

The published values are GMTKN55's own reference plus its published deviation, both from the results page; the last numeric column shows where that page's reference values differ from the subset's reference file.

## Tier B: method error against GMTKN55 reference values

Deviations are the workbench's reaction energy minus the reference, in kcal/mol (1 kcal/mol = 4.184 kJ/mol). Tier B has no pass or fail threshold.

### r2scan-3c/own basis

| Subset | n | MD | MAD | RMSD | Max |
|---|---|---|---|---|---|
| ACONF | 1 | -0.01 | 0.01 | 0.01 | 0.01 |
| all | 1 | -0.01 | 0.01 | 0.01 | 0.01 |

Pooled MAD: 0.03 kJ/mol.

## Tier C: comparison with experiment

Harmonic frequencies are compared with Shimanouchi's gas-phase fundamentals (NSRDS-NBS 39); geometries and dipole moments with CCCBDB (Release 22 (May 2022)).

### Frequency scale factors

| Method | Basis | Fitted factor | Relative factor | Fundamentals | RMS after scaling (cm-1) | Published factors |
|---|---|---|---|---|---|---|
| b3lyp-d3bj | def2-tzvp | 0.9674 | 0.9725 | 3 | 18.6 | 0.9671 (B3LYP, D3BJ, def2-TZVP; D. S. Tikhonov et al.); 0.959 (B3LYP/def2-TZVP (no dispersion correction); S. Kanchanakungwankul et al.) |

The fitted factor minimises the squared error of the scaled harmonic frequencies (Scott and Radom, J. Phys. Chem. 1996, 100, 16502); the relative factor minimises the squared relative error (Tikhonov et al., ChemPhysChem 2024, 25, e202400547, equation 5). Both are provisional until the chemist collaborator reviews them.

### Frequency errors

| Method | Frequencies | n | MD | MAD | RMSD | Max |
|---|---|---|---|---|---|---|
| b3lyp-d3bj | unscaled | 3 | 94.9 | 94.9 | 108.1 | 134.6 |
| b3lyp-d3bj | scaled | 3 | -6.0 | 14.6 | 18.6 | 30.9 |

### Dipole moments (debye)

| Method | n | MD | MAD | RMSD | Max |
|---|---|---|---|---|---|
| b3lyp-d3bj | 1 | 0.207 | 0.207 | 0.207 | 0.207 |

### Geometries

| Method | Quantity | n | MD | MAD | RMSD | Max |
|---|---|---|---|---|---|---|
| b3lyp-d3bj | bond lengths, all (Å) | 1 | 0.0047 | 0.0047 | 0.0047 | 0.0047 |
| b3lyp-d3bj | bond lengths, equilibrium only (Å) | 1 | 0.0047 | 0.0047 | 0.0047 | 0.0047 |
| b3lyp-d3bj | angles, all (degrees) | 1 | 0.77 | 0.77 | 0.77 | 0.77 |
| b3lyp-d3bj | angles, equilibrium only (degrees) | 1 | 0.77 | 0.77 | 0.77 | 0.77 |

## Appendix: every compared value

### ACONF, r2scan-3c/own basis

| # | Systems | Reference | Workbench | Deviation | Published |
|---|---|---|---|---|---|
| 1 | B_T B_G | 0.598 | 0.592 | -0.006 | 0.56 |

### Dipole moments by molecule, b3lyp-d3bj (debye)

| Molecule | Reference | Workbench | Deviation | Source |
|---|---|---|---|---|
| water | 1.857 | 2.064 | 0.207 | 1991Sho/Ebe:5875-5882 |

### Geometry by molecule, b3lyp-d3bj (Å or degrees)

| Molecule | Coordinate | Structure type | Reference | Workbench | Deviation | Source |
|---|---|---|---|---|---|---|
| water | rOH (distance) | equilibrium | 0.9580 | 0.9627 | 0.0047 | 1979Hoy/Bun:1 |
| water | aHOH (angle) | equilibrium | 104.4776 | 105.2446 | 0.7670 | 1979Hoy/Bun:1 |

### water, b3lyp-d3bj

| Mode | Fundamental (cm-1) | Grade | Harmonic (cm-1) | In fit |
|---|---|---|---|---|
| 1 | 3657 | A | 3785.4 | yes |
| 2 | 1595 | A | 1616.8 | yes |
| 3 | 3756 | A | 3890.6 | yes |

## Note added 2026-11-25

This note was added to the record after the run and changes nothing above it.

- The window in the Run section (2026-11-24T22:58:00 to 22:58:01) belongs to the resumed session that reused the finished jobs, not to the jobs' own run. The jobs' times are in timings.txt, taken from each result's provenance: the smoke run's jobs took 435.1 s in total, and the run took 486 s of wall time.
- The sentence "computed through `qcw run`" dates from before a change on 2026-11-25. At that time `qcw run` ran the job directly on the local executor. Since that change the suite runs every job through a workbench service of its own, and the report says so.
