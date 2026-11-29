# Validation report (workstation profile)

## Failed sections and findings

**1 section(s) failed with an error.** The results for these are missing or incomplete:

- Tier A0 CPU against GPU ethylene wb97x-3c freq: the cpu job failed: engine_error: LinAlgError: Singular matrix

Findings for review; they leave the exit code at 0:

- Tier A0 CPU against GPU acetylene b3lyp-d3bj freq: outside the tolerance
- Tier A0 CPU against GPU formaldehyde b3lyp-d3bj freq: outside the tolerance
- Tier A0 CPU against GPU formic-acid b3lyp-d3bj freq: outside the tolerance
- Tier A0 CPU against GPU hydrogen-cyanide pbe0-d3bj freq: outside the tolerance
- Tier A0 CPU against GPU formic-acid pbe0-d3bj freq: outside the tolerance
- Tier A0 CPU against GPU acetylene wb97x-3c freq: outside the tolerance
- Tier A1/B r2scan-3c/own basis, Amino20x4: reaction 1 is left out of the A1 comparison by a recorded page erratum

## Flags for the chemist

- carbon-dioxide mode 1 (r2scan-3c): compared and in the fit. a deperturbed Fermi-resonance value (comment FR); kept as printed, flagged for the chemist
- allene mode 4 (r2scan-3c): compared and in the fit. Shimanouchi prints 865 cm-1 for this b1 mode, which is IR-inactive in D2d, in the gas IR column; kept as printed, flagged for the chemist
- carbon-dioxide mode 1 (wb97x-3c): compared and in the fit. a deperturbed Fermi-resonance value (comment FR); kept as printed, flagged for the chemist
- allene mode 4 (wb97x-3c): compared and in the fit. Shimanouchi prints 865 cm-1 for this b1 mode, which is IR-inactive in D2d, in the gas IR column; kept as printed, flagged for the chemist
- carbon-dioxide mode 1 (b3lyp-d3bj): compared and in the fit. a deperturbed Fermi-resonance value (comment FR); kept as printed, flagged for the chemist
- allene mode 4 (b3lyp-d3bj): compared and in the fit. Shimanouchi prints 865 cm-1 for this b1 mode, which is IR-inactive in D2d, in the gas IR column; kept as printed, flagged for the chemist
- carbon-dioxide mode 1 (pbe0-d3bj): compared and in the fit. a deperturbed Fermi-resonance value (comment FR); kept as printed, flagged for the chemist
- allene mode 4 (pbe0-d3bj): compared and in the fit. Shimanouchi prints 865 cm-1 for this b1 mode, which is IR-inactive in D2d, in the gas IR column; kept as printed, flagged for the chemist
- carbon-dioxide mode 1 (wb97x-v): compared and in the fit. a deperturbed Fermi-resonance value (comment FR); kept as printed, flagged for the chemist
- allene mode 4 (wb97x-v): compared and in the fit. Shimanouchi prints 865 cm-1 for this b1 mode, which is IR-inactive in D2d, in the gas IR column; kept as printed, flagged for the chemist
- carbon-dioxide mode 1 (hf): compared and in the fit. a deperturbed Fermi-resonance value (comment FR); kept as printed, flagged for the chemist
- allene mode 4 (hf): compared and in the fit. Shimanouchi prints 865 cm-1 for this b1 mode, which is IR-inactive in D2d, in the gas IR column; kept as printed, flagged for the chemist

Every workbench value below was computed through the workbench service and its local executor in the pinned engine image, as each job's provenance records. Reference values come from the sources cited under Reference data.

Provisional choices, for the chemist collaborator's review:

- Tier A0, A1 and C tolerances are those of spec section 6, provisional until a pilot run and a chemist's review.
- Tier C uses fundamentals of grades A to C, observed in the gas phase, and not marked as estimated or calculated (OC, CF, SF).
- Tier C pairs computed harmonic frequencies with fundamentals by frequency order, counting degeneracy; the per-mode tables below let a reader check each pair.
- Tier C counts each distinct fundamental once in the scale-factor fit.
- Each fitted scale factor, relative factor and tolerance is provisional until the chemist collaborator reviews it.
- CCCBDB geometry comments are classified as equilibrium, vibrationally averaged, substitution, mass-dependent or not stated; only comments that say re or equilibrium count as equilibrium structures.

Provisional settings the jobs resolved, with their sources:

- basis = def2-tzvp (b3lyp-d3bj, hf, pbe0-d3bj, wb97x-v): Spec section 4, chemistry defaults table (higher-level options use def2-TZVP)
- density_fitting = False (b3lyp-d3bj, pbe0-d3bj, wb97x-v): Workbench choice: exact Coulomb and exchange for non-composite methods; provisional
- ecp = basis-defined (b3lyp-d3bj, hf, pbe0-d3bj, wb97x-v): Basis-set-exchange 0.12 and PySCF 2.15.1: a basis set is used with the effective core potential that its own definition in basis-set-exchange gives for an element (PySCF's ecp=<basis name> convention); elements with none stay all-electron; for the chemist's review
- grid_level = 3 (b3lyp-d3bj, hf, pbe0-d3bj, r2scan-3c, wb97x-3c, wb97x-v): PySCF 2.15.1 default (dft.gen_grid.Grids.level); a method can set a finer grid for frequency tasks (MethodSpec.hessian_grid_level)
- opt_convergence = {'convergence_energy': 1e-06, 'convergence_grms': 0.0003, 'convergence_gmax': 0.00045, 'convergence_drms': 0.0012, 'convergence_dmax': 0.0018} (b3lyp-d3bj, hf, pbe0-d3bj, r2scan-3c, wb97x-3c, wb97x-v): PySCF 2.15.1 default (geomopt.geometric_solver.kernel docstring; geomeTRIC defaults)
- opt_max_steps = 100 (b3lyp-d3bj, hf, pbe0-d3bj, r2scan-3c, wb97x-3c, wb97x-v): PySCF 2.15.1 default (geomopt.geometric_solver.kernel maxsteps)
- optimizer = geometric (b3lyp-d3bj, hf, pbe0-d3bj, r2scan-3c, wb97x-3c, wb97x-v): geomeTRIC 1.1.1, a required dependency of GPU4PySCF 1.9.2; geomeTRIC against pyberny is an open question for the chemist collaborator
- pressure_pa = 101325.0 (b3lyp-d3bj, hf, pbe0-d3bj, r2scan-3c, wb97x-3c, wb97x-v): PySCF 2.15.1 default (hessian.thermo.thermo pressure, 1 atm)
- scf_conv_tol = 1e-09 (b3lyp-d3bj, hf, pbe0-d3bj, r2scan-3c, wb97x-3c, wb97x-v): PySCF 2.15.1 default (scf.hf.SCF.conv_tol)
- scf_max_cycle = 100 (b3lyp-d3bj, hf, pbe0-d3bj, r2scan-3c, wb97x-3c, wb97x-v): PySCF 2.15.1 allows 50 cycles; the workbench allows 100 before reporting non-convergence
- symmetry_tolerance_bohr = 0.01 (b3lyp-d3bj, hf, pbe0-d3bj, r2scan-3c, wb97x-3c, wb97x-v): NWChem's default atom-equivalence threshold for automatic symmetry detection (geometry directive keyword autosym, default 1d-2; threquiv = 1d-2 in src/geom/geom_input.F, applied to coordinates stored in atomic units); used for the point group and rotational symmetry number of RRHO thermochemistry
- temperature_k = 298.15 (b3lyp-d3bj, hf, pbe0-d3bj, r2scan-3c, wb97x-3c, wb97x-v): IUPAC standard ambient temperature
- density_fitting = False (wb97x-3c): Workbench choice: exact Coulomb and exchange; PySCF has no dedicated auxiliary basis for vDZP (pyscf/dft/dft3c.py); provisional
- density_fitting = False (hf): Workbench choice: exact Coulomb and exchange; provisional
- grid_level = 5 (r2scan-3c): PySCF 2.15.1 (pyscf/hessian/rks.py, _check_mgga_grids) warns 'MGGA Hessian is sensitive to dft grids. grids.level {grids.level} may not be dense enough.' when a meta-GGA Hessian runs below grid level 5; workbench default for r2SCAN-3c frequency tasks, set by the project lead on 2026-11-23 for the chemist collaborator to review (Spec section 4, chemistry defaults table)

## Run

- Profile: workstation.
- Compute window, from the jobs' own times: 2026-11-27T05:51:56.173794+00:00 to 2026-11-28T20:12:03.132851+00:00.
- Total job time: 120529 s across 1601 jobs.
- Sessions of the suite that wrote these results:
  - 2026-11-27T05:51:34.897793+00:00 to 2026-11-28T19:42:31.692752+00:00: 1601 jobs run, 0 reused.
  - 2026-11-28T19:57:35.767231+00:00 to 2026-11-28T20:12:08.863240+00:00: 4 jobs run, 1597 reused.
- Engine image digest: `sha256:8bf3b0589f433e5ab4203bc27f3bdba1824a29bbdcd1455a11ba714ba7db04c5`.
- Workbench version: 0.1.0.dev0.
- Engine packages: basis-set-exchange 0.12, cupy-cuda12x 13.4.1, cutensor-cu12 2.2.0, geometric 1.1.1, gpu4pyscf-cuda12x 1.9.2, gpu4pyscf-libxc-cuda12x 0.9.0, numpy 2.2.6, pyscf 2.15.1, pyscf-dispersion 1.7.0, pyscf-properties 0.1.0, scipy 1.18.1.
- Compute target: local.
- GPU: NVIDIA GeForce RTX 3070 (compute capability 8.6), launch mode normal.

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
| water | b3lyp-d3bj | freq | 2.7e-13 | 1.5e-07 | 0.003 | pass |
| ammonia | b3lyp-d3bj | freq | 2.7e-12 | 1.0e-07 | 0.007 | pass |
| methane | b3lyp-d3bj | freq | 1.1e-12 | 9.0e-08 | 0.002 | pass |
| hydrogen-cyanide | b3lyp-d3bj | freq | 7.2e-13 | 2.2e-07 | 0.003 | pass |
| acetylene | b3lyp-d3bj | freq | 1.2e-12 | 1.4e-06 | 1.150 | FAIL |
| formaldehyde | b3lyp-d3bj | freq | 2.1e-12 | 2.3e-07 | 0.566 | FAIL |
| methanol | b3lyp-d3bj | freq | 1.7e-12 | 5.7e-07 | 0.023 | pass |
| ethylene | b3lyp-d3bj | freq | 1.0e-11 | 1.3e-06 | 0.279 | pass |
| formic-acid | b3lyp-d3bj | freq | 2.5e-11 | 4.7e-06 | 0.554 | FAIL |
| acetonitrile | b3lyp-d3bj | freq | 3.1e-11 | 1.9e-06 | 0.024 | pass |
| water | pbe0-d3bj | freq | 7.7e-13 | 1.7e-07 | 0.004 | pass |
| ammonia | pbe0-d3bj | freq | 1.8e-12 | 1.4e-07 | 0.014 | pass |
| methane | pbe0-d3bj | freq | 1.4e-12 | 7.5e-08 | 0.001 | pass |
| hydrogen-cyanide | pbe0-d3bj | freq | 2.3e-13 | 2.5e-07 | 0.504 | FAIL |
| acetylene | pbe0-d3bj | freq | 5.7e-13 | 2.2e-07 | 0.305 | pass |
| formaldehyde | pbe0-d3bj | freq | 2.7e-12 | 2.4e-07 | 0.110 | pass |
| methanol | pbe0-d3bj | freq | 1.3e-12 | 5.3e-07 | 0.039 | pass |
| ethylene | pbe0-d3bj | freq | 2.6e-12 | 1.4e-07 | 0.285 | pass |
| formic-acid | pbe0-d3bj | freq | 1.0e-11 | 3.5e-06 | 0.992 | FAIL |
| acetonitrile | pbe0-d3bj | freq | 9.4e-12 | 4.5e-07 | 0.035 | pass |
| water | wb97x-3c | freq | 1.8e-12 | 3.9e-07 | 0.183 | pass |
| ammonia | wb97x-3c | freq | 5.7e-12 | 3.7e-07 | 0.087 | pass |
| methane | wb97x-3c | freq | 8.3e-12 | 5.3e-08 | 0.032 | pass |
| hydrogen-cyanide | wb97x-3c | freq | 0.0e+00 | 1.8e-07 | 0.043 | pass |
| acetylene | wb97x-3c | freq | 2.1e-12 | 6.0e-08 | 0.556 | FAIL |
| formaldehyde | wb97x-3c | freq | 3.9e-12 | 1.4e-07 | 0.029 | pass |
| methanol | wb97x-3c | freq | 1.6e-11 | 5.1e-07 | 0.222 | pass |
| ethylene | wb97x-3c | freq | n/a | n/a | n/a | FAIL (the cpu job failed: engine_error: LinAlgError: Singular matrix) |
| formic-acid | wb97x-3c | freq | 3.6e-13 | 6.7e-07 | 0.210 | pass |
| acetonitrile | wb97x-3c | freq | 4.7e-12 | 7.2e-07 | 0.096 | pass |
| water | wb97x-v | single-point | 1.3e-08 | n/a | n/a | pass |
| ammonia | wb97x-v | single-point | 2.1e-08 | n/a | n/a | pass |
| methane | wb97x-v | single-point | 7.0e-09 | n/a | n/a | pass |
| hydrogen-cyanide | wb97x-v | single-point | 1.8e-08 | n/a | n/a | pass |
| acetylene | wb97x-v | single-point | 1.6e-08 | n/a | n/a | pass |
| formaldehyde | wb97x-v | single-point | 1.0e-08 | n/a | n/a | pass |
| methanol | wb97x-v | single-point | 1.2e-08 | n/a | n/a | pass |
| ethylene | wb97x-v | single-point | 8.5e-09 | n/a | n/a | pass |
| formic-acid | wb97x-v | single-point | 1.3e-08 | n/a | n/a | pass |
| acetonitrile | wb97x-v | single-point | 1.4e-08 | n/a | n/a | pass |
| water | hf | freq | 2.2e-12 | 1.5e-07 | 0.001 | pass |
| ammonia | hf | freq | 1.5e-12 | 7.9e-08 | 0.000 | pass |
| methane | hf | freq | 9.8e-13 | 2.8e-08 | 0.002 | pass |
| hydrogen-cyanide | hf | freq | 1.9e-12 | 3.2e-08 | 0.000 | pass |
| acetylene | hf | freq | 4.1e-12 | 1.7e-07 | 0.002 | pass |
| formaldehyde | hf | freq | 6.7e-12 | 9.9e-08 | 0.001 | pass |
| methanol | hf | freq | 9.1e-12 | 4.0e-07 | 0.009 | pass |
| ethylene | hf | freq | 4.7e-12 | 1.5e-07 | 0.001 | pass |
| formic-acid | hf | freq | 1.6e-11 | 1.8e-07 | 0.004 | pass |
| acetonitrile | hf | freq | 6.9e-12 | 2.2e-07 | 0.001 | pass |

r2scan-3c is not compared. The workbench records that it does not run on the GPU in this engine version: Engine probe of 2026-11-23 (docs/evidence/2026-11-23-engine-probe): GPU4PySCF 1.9.2 raises 'Only wb97x-3c is supported'; support is merged upstream (pyscf/gpu4pyscf#1032) but unreleased.

### Against Psi4

| Psi4 test | Method/basis | Reference (hartree) | Workbench (hartree) | Nuclear repulsion difference | Energy difference | Result |
|---|---|---|---|---|---|---|
| scf1 | hf/cc-pvqz | -25.1035468956 | -25.1035468958 | 2.3e-11 | 1.6e-10 | pass |
| castup1 | hf/cc-pvdz | -76.0214184452 | -76.0214184459 | 3.7e-11 | 7.7e-10 | pass |
| sad1 | hf/cc-pvdz | -76.0167894713 | -76.0167894720 | 2.1e-10 | 6.5e-10 | pass |
| scf4-1 | hf/cc-pvdz | -76.0213254470 | -76.0213254470 | 4.5e-11 | 2.6e-12 | pass |
| scf4-2 | hf/cc-pvdz | -76.0217097323 | -76.0217097323 | 4.8e-12 | 1.3e-12 | pass |
| scf4-3 | hf/cc-pvdz | -76.0214819691 | -76.0214819691 | 1.2e-10 | 9.7e-12 | pass |
| scf4-4 | hf/cc-pvdz | -76.0214579633 | -76.0214579633 | 4.1e-11 | 3.7e-12 | pass |
| scf4-5 | hf/cc-pvdz | -75.9901040247 | -75.9901040247 | 1.3e-10 | 2.1e-11 | pass |
| scf4-6 | hf/cc-pvdz | -75.9897957873 | -75.9897957873 | 8.5e-11 | 1.0e-11 | pass |
| dft-b3lyp | b3lyp-d3bj/aug-cc-pvdz | -76.4445770970 | -76.4445768854 | 2.6e-10 | 2.1e-07 | pass |
| dft-custom-hybrid-pbe0 | pbe0-d3bj/cc-pvdz | -128.8050966825 | -128.8050966758 | 0.0e+00 | 6.6e-09 | pass |

For DFT cases the workbench energy is shown without its dispersion term, which Psi4's reference does not include.

## Tier A1: reproduction of published GMTKN55 results

Tolerances (Spec section 6, tier A1 (provisional until a pilot run and a chemist's review)): 0.1 kcal/mol per reaction, and each subset's MAD within 0.02 kcal/mol of the published MAD.

| Method/basis | Subset | Reactions within tolerance | Published MAD (kcal/mol) | Workbench MAD (kcal/mol) | Largest page-reference difference (kcal/mol) | Result |
|---|---|---|---|---|---|---|
| r2scan-3c/own basis | ISO34 | 34 of 34 | 1.37 | 1.38 | 0.000 | pass |
| r2scan-3c/own basis | TAUT15 | 15 of 15 | 1.32 | 1.31 | 0.000 | pass |
| r2scan-3c/own basis | ACONF | 15 of 15 | 0.07 | 0.07 | 0.205 | pass |
| r2scan-3c/own basis | SCONF | 17 of 17 | 0.35 | 0.34 | 0.000 | pass |
| r2scan-3c/own basis | BUT14DIOL | 64 of 64 | 0.17 | 0.18 | 0.000 | pass |
| r2scan-3c/own basis | Amino20x4 | 79 of 79 (1 excluded) | 0.20 | 0.20 | 0.000 | pass |
| pbe0-d3bj/def2-qzvp | ACONF | 15 of 15 | 0.06 | 0.06 | 0.000 | pass |

The published value of a reaction is the subset's .res reference value plus the results page's deviation, because the pages measure their deviations from the .res values, and the workbench MAD is taken against the .res values. The last numeric column shows how far the page's "Ref." column is from the .res values.

The suite scored tier A1 (rule 2) when it wrote this report, from the reaction energies in the results file and the reference files in its cache.

- r2scan-3c/own basis, ACONF: the results page's "Ref." column differs from the .res reference values by up to 0.205 kcal/mol, and on every row the difference equals the page's deviation to within 0.01 kcal/mol. The column therefore holds the r2SCAN-3c results rounded to 0.01 kcal/mol, and the suite does not use it.
- r2scan-3c/own basis, Amino20x4: reaction 1 (page deviation -0.92 kcal/mol) is left out of the per-reaction comparison and stays in tier B and in the MAD. The page prints a deviation of -0.92 kcal/mol for reaction 1 (ALA_xag to ALA_xac, reference 1.169), and its own summary rows contradict that cell: with -0.92 the page's 80 deviations give an MD of -0.017, an MAD of 0.209 and an RMSD of 0.263 kcal/mol, while the page prints -0.01, 0.20 and 0.24, which match a deviation near zero for that reaction. The suite treats the cell as a transcription error on the page. The erratum is recorded in validation/data/gmtkn55_page_errata.toml.

## Tier B: method error against GMTKN55 reference values

Deviations are the workbench's reaction energy minus the reference, in kcal/mol (1 kcal/mol = 4.184 kJ/mol). Tier B has no pass or fail threshold.

### r2scan-3c/own basis

| Subset | n | MD | MAD | RMSD | Max |
|---|---|---|---|---|---|
| ISO34 | 34 | 0.12 | 1.38 | 1.92 | 5.78 |
| TAUT15 | 15 | -0.03 | 1.31 | 1.72 | 4.04 |
| ACONF | 15 | 0.00 | 0.07 | 0.09 | 0.19 |
| SCONF | 17 | 0.13 | 0.34 | 0.42 | 0.85 |
| BUT14DIOL | 64 | -0.12 | 0.18 | 0.22 | 0.65 |
| Amino20x4 | 80 | -0.00 | 0.20 | 0.24 | 0.59 |
| all | 225 | -0.01 | 0.45 | 0.90 | 5.78 |

Pooled MAD: 1.87 kJ/mol.

### wb97x-3c/own basis

| Subset | n | MD | MAD | RMSD | Max |
|---|---|---|---|---|---|
| ISO34 | 34 | -0.25 | 1.10 | 1.51 | 3.50 |
| TAUT15 | 15 | -0.21 | 0.91 | 1.09 | 2.19 |
| ACONF | 15 | 0.15 | 0.15 | 0.17 | 0.31 |
| SCONF | 17 | -0.15 | 0.20 | 0.26 | 0.52 |
| BUT14DIOL | 64 | 0.22 | 0.22 | 0.24 | 0.41 |
| Amino20x4 | 80 | -0.00 | 0.29 | 0.35 | 0.75 |
| all | 225 | 0.01 | 0.42 | 0.70 | 3.50 |

Pooled MAD: 1.75 kJ/mol.

### pbe0-d3bj/def2-qzvp

| Subset | n | MD | MAD | RMSD | Max |
|---|---|---|---|---|---|
| ACONF | 15 | 0.06 | 0.06 | 0.07 | 0.16 |
| all | 15 | 0.06 | 0.06 | 0.07 | 0.16 |

Pooled MAD: 0.24 kJ/mol.

### b3lyp-d3bj/def2-tzvp

| Subset | n | MD | MAD | RMSD | Max |
|---|---|---|---|---|---|
| ISO34 | 34 | -0.30 | 1.95 | 2.75 | 10.32 |
| TAUT15 | 15 | -0.28 | 1.25 | 1.42 | 2.19 |
| ACONF | 15 | -0.05 | 0.07 | 0.09 | 0.21 |
| SCONF | 17 | 0.10 | 0.66 | 0.91 | 2.76 |
| BUT14DIOL | 64 | 0.67 | 0.68 | 0.71 | 1.19 |
| all | 145 | 0.20 | 0.97 | 1.52 | 10.32 |

Pooled MAD: 4.05 kJ/mol.

### pbe0-d3bj/def2-tzvp

| Subset | n | MD | MAD | RMSD | Max |
|---|---|---|---|---|---|
| ISO34 | 34 | -0.44 | 1.55 | 1.96 | 4.43 |
| TAUT15 | 15 | 0.23 | 1.20 | 1.45 | 2.82 |
| ACONF | 15 | 0.04 | 0.04 | 0.05 | 0.13 |
| SCONF | 17 | 0.21 | 0.61 | 0.75 | 2.04 |
| BUT14DIOL | 64 | 0.52 | 0.53 | 0.57 | 1.08 |
| all | 145 | 0.18 | 0.80 | 1.15 | 4.43 |

Pooled MAD: 3.34 kJ/mol.

### wb97x-v/def2-tzvp

| Subset | n | MD | MAD | RMSD | Max |
|---|---|---|---|---|---|
| ISO34 | 34 | -0.81 | 1.38 | 1.77 | 3.80 |
| TAUT15 | 15 | -0.24 | 1.08 | 1.22 | 2.13 |
| ACONF | 15 | -0.03 | 0.03 | 0.04 | 0.07 |
| SCONF | 17 | 0.03 | 0.34 | 0.49 | 1.36 |
| BUT14DIOL | 64 | 0.37 | 0.38 | 0.40 | 0.66 |
| all | 145 | -0.05 | 0.65 | 1.00 | 3.80 |

Pooled MAD: 2.70 kJ/mol.

### hf/def2-tzvp

| Subset | n | MD | MAD | RMSD | Max |
|---|---|---|---|---|---|
| ISO34 | 34 | 0.04 | 2.70 | 3.73 | 12.55 |
| TAUT15 | 15 | -1.06 | 1.87 | 2.75 | 6.32 |
| ACONF | 15 | 1.50 | 1.50 | 1.67 | 2.87 |
| SCONF | 17 | -1.54 | 2.99 | 3.35 | 6.20 |
| BUT14DIOL | 64 | -1.24 | 1.29 | 1.39 | 2.36 |
| all | 145 | -0.67 | 1.90 | 2.55 | 12.55 |

Pooled MAD: 7.96 kJ/mol.

## Tier C: comparison with experiment

Harmonic frequencies are compared with Shimanouchi's gas-phase fundamentals (NSRDS-NBS 39); geometries and dipole moments with CCCBDB (Release 22 (May 2022)).

### Frequency scale factors

| Method | Basis | Fitted factor | Relative factor | Fundamentals | RMS after scaling (cm-1) | Published factors |
|---|---|---|---|---|---|---|
| r2scan-3c | def2-mtzvpp | 0.9670 | 0.9711 | 158 | 32.5 | 0.9688 (r2SCAN-3c; D. S. Tikhonov et al.) |
| wb97x-3c | grimme vdzp | 0.9374 | 0.9465 | 158 | 34.7 | none found |
| b3lyp-d3bj | def2-tzvp | 0.9665 | 0.9712 | 158 | 29.3 | 0.9671 (B3LYP, D3BJ, def2-TZVP; D. S. Tikhonov et al.); 0.959 (B3LYP/def2-TZVP (no dispersion correction); S. Kanchanakungwankul et al.) |
| pbe0-d3bj | def2-tzvp | 0.9595 | 0.9648 | 158 | 32.8 | 0.9591 (PBE0, D3BJ, def2-TZVP; D. S. Tikhonov et al.) |
| wb97x-v | def2-tzvp | 0.9565 | 0.9606 | 158 | 31.7 | none found |
| hf | def2-tzvp | 0.9117 | 0.9021 | 158 | 42.1 | none found |

The fitted factor minimises the squared error of the scaled harmonic frequencies (Scott and Radom, J. Phys. Chem. 1996, 100, 16502); the relative factor minimises the squared relative error (Tikhonov et al., ChemPhysChem 2024, 25, e202400547, equation 5). Both are provisional until the chemist collaborator reviews them.

### Frequency errors

| Method | Frequencies | n | MD | MAD | RMSD | Max |
|---|---|---|---|---|---|---|
| r2scan-3c | unscaled | 158 | 55.1 | 59.1 | 76.9 | 211.0 |
| r2scan-3c | scaled | 158 | -5.6 | 24.1 | 32.5 | 173.7 |
| wb97x-3c | unscaled | 158 | 110.6 | 112.2 | 140.8 | 300.5 |
| wb97x-3c | scaled | 158 | -8.3 | 27.0 | 34.7 | 168.4 |
| b3lyp-d3bj | unscaled | 158 | 56.6 | 60.3 | 76.6 | 212.6 |
| b3lyp-d3bj | scaled | 158 | -5.2 | 20.3 | 29.3 | 174.7 |
| pbe0-d3bj | unscaled | 158 | 68.8 | 71.6 | 92.4 | 215.6 |
| pbe0-d3bj | scaled | 158 | -6.4 | 24.7 | 32.8 | 169.6 |
| wb97x-v | unscaled | 158 | 75.9 | 78.6 | 98.2 | 221.2 |
| wb97x-v | scaled | 158 | -5.1 | 23.5 | 31.7 | 171.6 |
| hf | unscaled | 158 | 178.8 | 178.9 | 202.4 | 474.6 |
| hf | scaled | 158 | 5.2 | 31.1 | 42.1 | 195.0 |

### Dipole moments (debye)

| Method | n | MD | MAD | RMSD | Max |
|---|---|---|---|---|---|
| r2scan-3c | 14 | 0.072 | 0.076 | 0.103 | 0.230 |
| wb97x-3c | 14 | 0.182 | 0.182 | 0.195 | 0.300 |
| b3lyp-d3bj | 14 | 0.065 | 0.072 | 0.094 | 0.207 |
| pbe0-d3bj | 14 | 0.051 | 0.081 | 0.103 | 0.218 |
| wb97x-v | 14 | 0.083 | 0.085 | 0.106 | 0.218 |
| hf | 14 | 0.194 | 0.195 | 0.221 | 0.347 |

### Geometries

| Method | Quantity | n | MD | MAD | RMSD | Max |
|---|---|---|---|---|---|---|
| r2scan-3c | bond lengths, all (Å) | 43 | 0.0016 | 0.0051 | 0.0069 | 0.0245 |
| r2scan-3c | bond lengths, equilibrium only (Å) | 4 | 0.0034 | 0.0034 | 0.0034 | 0.0044 |
| r2scan-3c | angles, all (degrees) | 41 | 0.01 | 0.34 | 0.46 | 1.28 |
| r2scan-3c | angles, equilibrium only (degrees) | 2 | -0.20 | 0.23 | 0.30 | 0.43 |
| wb97x-3c | bond lengths, all (Å) | 43 | -0.0059 | 0.0066 | 0.0084 | 0.0203 |
| wb97x-3c | bond lengths, equilibrium only (Å) | 4 | -0.0027 | 0.0027 | 0.0042 | 0.0081 |
| wb97x-3c | angles, all (degrees) | 41 | 0.18 | 0.41 | 0.59 | 1.83 |
| wb97x-3c | angles, equilibrium only (degrees) | 2 | 0.56 | 0.64 | 0.85 | 1.19 |
| b3lyp-d3bj | bond lengths, all (Å) | 43 | -0.0016 | 0.0047 | 0.0058 | 0.0144 |
| b3lyp-d3bj | bond lengths, equilibrium only (Å) | 4 | 0.0020 | 0.0027 | 0.0030 | 0.0047 |
| b3lyp-d3bj | angles, all (degrees) | 41 | 0.11 | 0.41 | 0.56 | 1.41 |
| b3lyp-d3bj | angles, equilibrium only (degrees) | 2 | 0.26 | 0.51 | 0.57 | 0.77 |
| pbe0-d3bj | bond lengths, all (Å) | 43 | -0.0042 | 0.0060 | 0.0076 | 0.0180 |
| pbe0-d3bj | bond lengths, equilibrium only (Å) | 4 | -0.0000 | 0.0021 | 0.0025 | 0.0040 |
| pbe0-d3bj | angles, all (degrees) | 41 | 0.07 | 0.41 | 0.51 | 1.11 |
| pbe0-d3bj | angles, equilibrium only (degrees) | 2 | 0.20 | 0.38 | 0.43 | 0.58 |
| wb97x-v | bond lengths, all (Å) | 43 | -0.0013 | 0.0048 | 0.0057 | 0.0143 |
| wb97x-v | bond lengths, equilibrium only (Å) | 4 | 0.0024 | 0.0024 | 0.0028 | 0.0041 |
| wb97x-v | angles, all (degrees) | 41 | 0.09 | 0.32 | 0.44 | 1.08 |
| wb97x-v | angles, equilibrium only (degrees) | 2 | 0.34 | 0.38 | 0.51 | 0.72 |
| hf | bond lengths, all (Å) | 43 | -0.0150 | 0.0155 | 0.0177 | 0.0319 |
| hf | bond lengths, equilibrium only (Å) | 4 | -0.0087 | 0.0087 | 0.0098 | 0.0160 |
| hf | angles, all (degrees) | 41 | 0.27 | 0.54 | 0.89 | 2.98 |
| hf | angles, equilibrium only (degrees) | 2 | 0.87 | 1.16 | 1.45 | 2.03 |

## Appendix: every compared value

### ISO34, r2scan-3c/own basis

| # | Systems | Reference | Workbench | Deviation | Published |
|---|---|---|---|---|---|
| 1 | E1 P1 | 1.490 | -3.421 | -4.911 | -3.42 |
| 2 | E1 P2 | 23.360 | 19.819 | -3.541 | 19.83 |
| 3 | E3 P3 | 7.270 | 5.623 | -1.647 | 5.65 |
| 4 | E4 P4 | 1.060 | 1.150 | 0.090 | 1.15 |
| 5 | E5 E4 | 1.230 | 0.997 | -0.233 | 1.00 |
| 6 | E4 P6 | 2.490 | 2.959 | 0.469 | 2.95 |
| 7 | E7 P7 | 11.150 | 11.825 | 0.675 | 11.84 |
| 8 | E8 P8 | 22.590 | 21.242 | -1.348 | 21.25 |
| 9 | E9 P9 | 6.540 | 8.317 | 1.777 | 8.33 |
| 10 | E10 P10 | 3.800 | 3.710 | -0.090 | 3.72 |
| 11 | E11 P11 | 1.580 | 0.506 | -1.074 | 0.45 |
| 12 | E12 P12 | 45.650 | 51.433 | 5.783 | 51.41 |
| 13 | E13 P13 | 36.850 | 40.243 | 3.393 | 40.28 |
| 14 | E14 P14 | 24.580 | 26.898 | 2.318 | 26.88 |
| 15 | E15 P15 | 8.250 | 9.455 | 1.205 | 9.45 |
| 16 | E16 P16 | 10.020 | 8.194 | -1.826 | 8.21 |
| 17 | E17 P17 | 28.510 | 29.989 | 1.479 | 29.98 |
| 18 | E18 P18 | 11.680 | 10.488 | -1.192 | 10.50 |
| 19 | E19 E20 | 4.580 | 3.855 | -0.725 | 3.85 |
| 20 | E20 P20 | 18.120 | 17.825 | -0.295 | 17.82 |
| 21 | E21 P21 | 1.160 | 1.544 | 0.384 | 1.54 |
| 22 | E22 E21 | 4.650 | 4.356 | -0.294 | 4.37 |
| 23 | E23 P23 | 5.540 | 5.872 | 0.332 | 5.87 |
| 24 | E24 P24 | 12.260 | 12.881 | 0.621 | 12.88 |
| 25 | E25 P25 | 26.140 | 26.030 | -0.110 | 26.03 |
| 26 | E26 P26 | 17.140 | 18.267 | 1.127 | 18.26 |
| 27 | E27 P27 | 66.060 | 62.964 | -3.096 | 62.97 |
| 28 | E28 P28 | 31.260 | 32.846 | 1.586 | 32.83 |
| 29 | E29 P29 | 13.050 | 12.377 | -0.673 | 12.36 |
| 30 | E30 P30 | 9.980 | 11.544 | 1.564 | 11.55 |
| 31 | E31 P31 | 15.230 | 15.806 | 0.576 | 15.78 |
| 32 | E32 P32 | 6.640 | 6.334 | -0.306 | 6.33 |
| 33 | E33 P33 | 8.700 | 9.110 | 0.410 | 9.09 |
| 34 | E34 P34 | 6.770 | 8.431 | 1.661 | 8.42 |

### TAUT15, r2scan-3c/own basis

| # | Systems | Reference | Workbench | Deviation | Published |
|---|---|---|---|---|---|
| 1 | 1a 1b | 4.300 | 6.394 | 2.094 | 6.40 |
| 2 | 2a 2b | 6.560 | 10.596 | 4.036 | 10.61 |
| 3 | 3a 3b | -5.440 | -6.649 | -1.209 | -6.68 |
| 4 | 3a 3c | 5.250 | 7.054 | 1.804 | 7.07 |
| 5 | 3a 3d | 13.030 | 14.126 | 1.096 | 14.12 |
| 6 | 4a 4b | 0.930 | -0.811 | -1.741 | -0.81 |
| 7 | 5a 5b | 0.740 | -0.949 | -1.689 | -0.95 |
| 8 | 5a 5c | 1.450 | 0.825 | -0.625 | 0.82 |
| 9 | 6a 6b | -0.170 | -0.814 | -0.644 | -0.81 |
| 10 | 6a 6c | -0.870 | -1.740 | -0.870 | -1.74 |
| 11 | 6a 6d | 2.850 | 2.697 | -0.153 | 2.70 |
| 12 | 7a 7b | 2.150 | 2.337 | 0.187 | 2.33 |
| 13 | 8a 8b | 0.550 | 0.542 | -0.008 | 0.53 |
| 14 | 9a 9b | 0.950 | 1.339 | 0.389 | 1.34 |
| 15 | 10a 10b | -0.450 | -3.603 | -3.153 | -3.60 |

### ACONF, r2scan-3c/own basis

| # | Systems | Reference | Workbench | Deviation | Published |
|---|---|---|---|---|---|
| 1 | B_T B_G | 0.598 | 0.592 | -0.006 | 0.58 |
| 2 | P_TT P_TG | 0.614 | 0.622 | 0.008 | 0.59 |
| 3 | P_TT P_GG | 0.961 | 0.857 | -0.104 | 0.83 |
| 4 | P_TT P_GX | 2.813 | 2.889 | 0.076 | 2.87 |
| 5 | H_ttt H_gtt | 0.595 | 0.568 | -0.027 | 0.57 |
| 6 | H_ttt H_tgt | 0.604 | 0.592 | -0.012 | 0.60 |
| 7 | H_ttt H_tgg | 0.934 | 0.818 | -0.116 | 0.81 |
| 8 | H_ttt H_gtg | 1.178 | 1.098 | -0.080 | 1.11 |
| 9 | H_ttt H_g+t+g- | 1.302 | 1.320 | 0.018 | 1.32 |
| 10 | H_ttt H_ggg | 1.250 | 1.125 | -0.125 | 1.13 |
| 11 | H_ttt H_g+x-t+ | 2.632 | 2.652 | 0.020 | 2.65 |
| 12 | H_ttt H_t+g+x- | 2.740 | 2.782 | 0.042 | 2.81 |
| 13 | H_ttt H_g+x-g- | 3.283 | 3.395 | 0.112 | 3.40 |
| 14 | H_ttt H_x+g-g- | 3.083 | 3.140 | 0.057 | 3.13 |
| 15 | H_ttt H_x+g-x+ | 4.925 | 5.119 | 0.194 | 5.13 |

### SCONF, r2scan-3c/own basis

| # | Systems | Reference | Workbench | Deviation | Published |
|---|---|---|---|---|---|
| 1 | C1 C2 | 0.860 | 0.783 | -0.077 | 0.78 |
| 2 | C1 C3 | 2.280 | 2.908 | 0.628 | 2.91 |
| 3 | C1 C4 | 3.080 | 3.593 | 0.513 | 3.60 |
| 4 | C1 C5 | 4.600 | 4.775 | 0.175 | 4.78 |
| 5 | C1 C6 | 4.870 | 5.104 | 0.234 | 5.11 |
| 6 | C1 C7 | 4.160 | 4.455 | 0.295 | 4.48 |
| 7 | C1 C8 | 4.380 | 4.430 | 0.050 | 4.46 |
| 8 | C1 C9 | 6.190 | 6.342 | 0.152 | 6.36 |
| 9 | C1 C10 | 6.180 | 6.503 | 0.323 | 6.51 |
| 10 | C1 C11 | 5.650 | 5.897 | 0.247 | 5.91 |
| 11 | C1 C12 | 5.590 | 6.115 | 0.525 | 6.12 |
| 12 | C1 C13 | 5.930 | 6.348 | 0.418 | 6.37 |
| 13 | C1 C14 | 6.310 | 6.382 | 0.072 | 6.38 |
| 14 | C1 C15 | 6.220 | 6.362 | 0.142 | 6.35 |
| 15 | G1 G2 | 0.200 | 0.419 | 0.219 | 0.44 |
| 16 | G1 G3 | 6.160 | 5.349 | -0.811 | 5.37 |
| 17 | G1 G4 | 5.540 | 4.686 | -0.854 | 4.68 |

### BUT14DIOL, r2scan-3c/own basis

| # | Systems | Reference | Workbench | Deviation | Published |
|---|---|---|---|---|---|
| 1 | B1 B2 | 0.150 | -0.137 | -0.287 | -0.12 |
| 2 | B1 B3 | 0.300 | 0.314 | 0.014 | 0.34 |
| 3 | B1 B4 | 1.310 | 1.149 | -0.161 | 1.18 |
| 4 | B1 B5 | 1.440 | 1.429 | -0.011 | 1.44 |
| 5 | B1 B6 | 1.720 | 1.550 | -0.170 | 1.56 |
| 6 | B1 B7 | 2.070 | 1.417 | -0.653 | 1.45 |
| 7 | B1 B8 | 1.770 | 1.950 | 0.180 | 1.96 |
| 8 | B1 B9 | 2.250 | 1.936 | -0.314 | 1.95 |
| 9 | B1 B10 | 2.030 | 1.960 | -0.070 | 1.97 |
| 10 | B1 B11 | 2.100 | 1.926 | -0.174 | 1.96 |
| 11 | B1 B12 | 2.000 | 2.040 | 0.040 | 2.04 |
| 12 | B1 B13 | 2.150 | 2.103 | -0.047 | 2.12 |
| 13 | B1 B14 | 2.220 | 1.960 | -0.260 | 1.99 |
| 14 | B1 B15 | 2.420 | 2.076 | -0.344 | 2.08 |
| 15 | B1 B16 | 2.230 | 2.322 | 0.092 | 2.34 |
| 16 | B1 B17 | 2.250 | 2.216 | -0.034 | 2.23 |
| 17 | B1 B18 | 2.580 | 2.418 | -0.162 | 2.43 |
| 18 | B1 B19 | 2.590 | 2.282 | -0.308 | 2.30 |
| 19 | B1 B20 | 2.630 | 2.343 | -0.287 | 2.36 |
| 20 | B1 B21 | 2.480 | 2.527 | 0.047 | 2.54 |
| 21 | B1 B22 | 2.740 | 2.548 | -0.192 | 2.57 |
| 22 | B1 B23 | 2.550 | 2.620 | 0.070 | 2.63 |
| 23 | B1 B24 | 2.530 | 2.687 | 0.157 | 2.71 |
| 24 | B1 B25 | 2.720 | 2.625 | -0.095 | 2.65 |
| 25 | B1 B26 | 2.690 | 2.513 | -0.177 | 2.52 |
| 26 | B1 B27 | 2.490 | 2.801 | 0.311 | 2.82 |
| 27 | B1 B28 | 2.720 | 2.706 | -0.014 | 2.74 |
| 28 | B1 B29 | 2.830 | 2.598 | -0.232 | 2.61 |
| 29 | B1 B30 | 2.850 | 2.568 | -0.282 | 2.57 |
| 30 | B1 B31 | 2.850 | 2.568 | -0.282 | 2.57 |
| 31 | B1 B32 | 2.520 | 2.764 | 0.244 | 2.78 |
| 32 | B1 B33 | 2.630 | 2.743 | 0.113 | 2.76 |
| 33 | B1 B34 | 3.100 | 2.701 | -0.399 | 2.71 |
| 34 | B1 B35 | 2.720 | 2.564 | -0.156 | 2.58 |
| 35 | B1 B36 | 2.830 | 2.598 | -0.232 | 2.63 |
| 36 | B1 B37 | 2.790 | 2.691 | -0.099 | 2.71 |
| 37 | B1 B38 | 2.790 | 2.775 | -0.015 | 2.79 |
| 38 | B1 B39 | 3.060 | 2.872 | -0.188 | 2.88 |
| 39 | B1 B40 | 3.100 | 3.193 | 0.093 | 3.20 |
| 40 | B1 B41 | 3.300 | 3.143 | -0.157 | 3.15 |
| 41 | B1 B42 | 3.150 | 3.407 | 0.257 | 3.42 |
| 42 | B1 B43 | 3.290 | 3.201 | -0.089 | 3.21 |
| 43 | B1 B44 | 3.590 | 3.287 | -0.303 | 3.29 |
| 44 | B1 B45 | 3.180 | 3.057 | -0.123 | 3.08 |
| 45 | B1 B46 | 3.180 | 3.057 | -0.123 | 3.08 |
| 46 | B1 B47 | 3.370 | 3.095 | -0.275 | 3.11 |
| 47 | B1 B48 | 3.450 | 2.951 | -0.499 | 2.99 |
| 48 | B1 B49 | 3.330 | 3.187 | -0.143 | 3.20 |
| 49 | B1 B50 | 3.330 | 3.187 | -0.143 | 3.20 |
| 50 | B1 B51 | 3.370 | 3.119 | -0.251 | 3.14 |
| 51 | B1 B52 | 3.610 | 3.260 | -0.350 | 3.27 |
| 52 | B1 B53 | 3.420 | 3.397 | -0.023 | 3.40 |
| 53 | B1 B54 | 3.150 | 3.219 | 0.069 | 3.23 |
| 54 | B1 B55 | 3.310 | 3.357 | 0.047 | 3.38 |
| 55 | B1 B56 | 3.450 | 3.365 | -0.085 | 3.39 |
| 56 | B1 B57 | 3.320 | 3.485 | 0.165 | 3.51 |
| 57 | B1 B58 | 3.570 | 3.466 | -0.104 | 3.49 |
| 58 | B1 B59 | 3.520 | 3.494 | -0.026 | 3.51 |
| 59 | B1 B60 | 3.500 | 3.507 | 0.007 | 3.53 |
| 60 | B1 B61 | 3.650 | 3.521 | -0.129 | 3.54 |
| 61 | B1 B62 | 3.780 | 3.459 | -0.321 | 3.47 |
| 62 | B1 B63 | 4.150 | 4.065 | -0.085 | 4.08 |
| 63 | B1 B64 | 4.310 | 4.047 | -0.263 | 4.06 |
| 64 | B1 B65 | 4.700 | 4.313 | -0.387 | 4.34 |

### Amino20x4, r2scan-3c/own basis

| # | Systems | Reference | Workbench | Deviation | Published |
|---|---|---|---|---|---|
| 1 | ALA_xag ALA_xac | 1.169 | 1.156 | -0.013 | 0.25 (excluded from A1) |
| 2 | ALA_xag ALA_xak | 3.049 | 2.682 | -0.367 | 2.70 |
| 3 | ALA_xag ALA_xai | 3.319 | 3.124 | -0.195 | 3.13 |
| 4 | ALA_xag ALA_xab | 5.044 | 5.305 | 0.261 | 5.30 |
| 5 | ARG_xci ARG_xak | 1.576 | 2.167 | 0.591 | 2.13 |
| 6 | ARG_xci ARG_xbv | 2.529 | 2.824 | 0.295 | 2.77 |
| 7 | ARG_xci ARG_xbx | 2.800 | 2.859 | 0.059 | 2.81 |
| 8 | ARG_xci ARG_xby | 6.459 | 6.815 | 0.356 | 6.79 |
| 9 | ASN_xaf ASN_xaj | 0.388 | 0.333 | -0.055 | 0.31 |
| 10 | ASN_xaf ASN_xae | 4.109 | 3.775 | -0.334 | 3.77 |
| 11 | ASN_xaf ASN_xab | 4.760 | 4.669 | -0.091 | 4.66 |
| 12 | ASN_xaf ASN_xah | 6.532 | 6.301 | -0.231 | 6.29 |
| 13 | ASP_xaz ASP_xad | 0.157 | 0.244 | 0.087 | 0.26 |
| 14 | ASP_xaz ASP_xay | 1.974 | 1.894 | -0.080 | 1.90 |
| 15 | ASP_xaz ASP_xau | 2.897 | 2.770 | -0.127 | 2.77 |
| 16 | ASP_xaz ASP_xbc | 3.113 | 2.897 | -0.216 | 2.90 |
| 17 | CYS_xai CYS_xah | 0.277 | 0.230 | -0.047 | 0.23 |
| 18 | CYS_xai CYS_xag | 0.979 | 0.532 | -0.447 | 0.53 |
| 19 | CYS_xai CYS_xao | 0.992 | 0.996 | 0.004 | 0.99 |
| 20 | CYS_xai CYS_xal | 2.373 | 2.418 | 0.045 | 2.42 |
| 21 | GLN_xai GLN_xan | 0.424 | 0.247 | -0.177 | 0.27 |
| 22 | GLN_xai GLN_xat | 3.272 | 3.553 | 0.281 | 3.57 |
| 23 | GLN_xai GLN_xap | 4.045 | 4.171 | 0.126 | 4.18 |
| 24 | GLN_xai GLN_xal | 4.152 | 3.933 | -0.219 | 3.93 |
| 25 | GLU_xbi GLU_xav | 1.335 | 1.085 | -0.250 | 1.08 |
| 26 | GLU_xbi GLU_xal | 1.545 | 1.297 | -0.248 | 1.27 |
| 27 | GLU_xbi GLU_xar | 2.939 | 2.816 | -0.123 | 2.80 |
| 28 | GLU_xbi GLU_xad | 5.216 | 5.031 | -0.185 | 5.06 |
| 29 | GLY_xac GLY_xae | 1.091 | 0.995 | -0.096 | 0.99 |
| 30 | GLY_xac GLY_xad | 2.627 | 2.280 | -0.347 | 2.28 |
| 31 | GLY_xac GLY_xab | 2.743 | 2.501 | -0.242 | 2.50 |
| 32 | GLY_xac GLY_xag | 4.086 | 3.588 | -0.498 | 3.60 |
| 33 | HIS_xaq HIS_xam | 2.769 | 2.651 | -0.118 | 2.63 |
| 34 | HIS_xaq HIS_xah | 2.992 | 3.165 | 0.173 | 3.13 |
| 35 | HIS_xaq HIS_xau | 7.318 | 7.105 | -0.213 | 7.09 |
| 36 | HIS_xaq HIS_xav | 7.370 | 7.300 | -0.070 | 7.28 |
| 37 | ILE_xae ILE_xaj | 0.187 | 0.214 | 0.027 | 0.22 |
| 38 | ILE_xae ILE_xaq | 0.595 | 0.834 | 0.239 | 0.83 |
| 39 | ILE_xae ILE_xag | 0.963 | 1.075 | 0.112 | 1.09 |
| 40 | ILE_xae ILE_xak | 0.995 | 1.051 | 0.056 | 1.06 |
| 41 | LEU_xap LEU_xad | 0.338 | 0.214 | -0.124 | 0.19 |
| 42 | LEU_xap LEU_xae | 1.524 | 1.430 | -0.094 | 1.43 |
| 43 | LEU_xap LEU_xbb | 1.686 | 1.577 | -0.109 | 1.56 |
| 44 | LEU_xap LEU_xaq | 1.952 | 2.094 | 0.142 | 2.07 |
| 45 | LYS_xap LYS_xao | 0.058 | -0.141 | -0.199 | -0.13 |
| 46 | LYS_xap LYS_xan | 0.199 | 0.185 | -0.014 | 0.19 |
| 47 | LYS_xap LYS_xas | 0.456 | 0.495 | 0.039 | 0.49 |
| 48 | LYS_xap LYS_xat | 0.540 | 0.326 | -0.214 | 0.34 |
| 49 | MET_xbf MET_xag | 1.814 | 2.050 | 0.236 | 2.04 |
| 50 | MET_xbf MET_xbm | 2.459 | 2.608 | 0.149 | 2.57 |
| 51 | MET_xbf MET_xav | 2.466 | 2.457 | -0.009 | 2.43 |
| 52 | MET_xbf MET_xbo | 2.896 | 3.088 | 0.192 | 3.06 |
| 53 | PHE_xaw PHE_xab | 0.872 | 1.291 | 0.419 | 1.29 |
| 54 | PHE_xaw PHE_xar | 1.719 | 2.181 | 0.462 | 2.19 |
| 55 | PHE_xaw PHE_xan | 1.840 | 1.928 | 0.088 | 1.94 |
| 56 | PHE_xaw PHE_xal | 1.889 | 2.405 | 0.516 | 2.43 |
| 57 | PRO_xae PRO_xad | 1.396 | 1.543 | 0.147 | 1.56 |
| 58 | PRO_xae PRO_xac | 3.211 | 2.715 | -0.496 | 2.70 |
| 59 | PRO_xae PRO_xaf | 4.187 | 3.790 | -0.397 | 3.77 |
| 60 | PRO_xae PRO_xab | 6.014 | 5.624 | -0.390 | 5.61 |
| 61 | SER_xad SER_xah | 3.026 | 3.119 | 0.093 | 3.13 |
| 62 | SER_xad SER_xaf | 3.103 | 3.205 | 0.102 | 3.20 |
| 63 | SER_xad SER_xak | 3.513 | 3.747 | 0.234 | 3.73 |
| 64 | SER_xad SER_xar | 4.183 | 4.326 | 0.143 | 4.31 |
| 65 | THR_xaq THR_xab | 1.339 | 1.279 | -0.060 | 1.27 |
| 66 | THR_xaq THR_xag | 3.080 | 2.997 | -0.083 | 2.99 |
| 67 | THR_xaq THR_xah | 3.506 | 3.195 | -0.311 | 3.19 |
| 68 | THR_xaq THR_xal | 4.224 | 4.133 | -0.091 | 4.16 |
| 69 | TRP_xao TRP_xag | 1.293 | 1.577 | 0.284 | 1.57 |
| 70 | TRP_xao TRP_xah | 2.828 | 2.665 | -0.163 | 2.67 |
| 71 | TRP_xao TRP_xaf | 3.244 | 3.468 | 0.224 | 3.47 |
| 72 | TRP_xao TRP_xac | 4.057 | 3.744 | -0.313 | 3.80 |
| 73 | TYR_xag TYR_xar | 0.093 | 0.088 | -0.005 | 0.10 |
| 74 | TYR_xag TYR_xab | 0.903 | 1.333 | 0.430 | 1.32 |
| 75 | TYR_xag TYR_xah | 1.707 | 1.793 | 0.086 | 1.83 |
| 76 | TYR_xag TYR_xan | 1.772 | 2.219 | 0.447 | 2.23 |
| 77 | VAL_xad VAL_xaj | 0.849 | 1.043 | 0.194 | 1.03 |
| 78 | VAL_xad VAL_xah | 0.860 | 0.993 | 0.133 | 0.97 |
| 79 | VAL_xad VAL_xaf | 1.355 | 1.673 | 0.318 | 1.67 |
| 80 | VAL_xad VAL_xak | 1.484 | 1.535 | 0.051 | 1.54 |

### ISO34, wb97x-3c/own basis

| # | Systems | Reference | Workbench | Deviation | Published |
|---|---|---|---|---|---|
| 1 | E1 P1 | 1.490 | -0.599 | -2.089 | n/a |
| 2 | E1 P2 | 23.360 | 19.858 | -3.502 | n/a |
| 3 | E3 P3 | 7.270 | 4.828 | -2.442 | n/a |
| 4 | E4 P4 | 1.060 | 1.104 | 0.044 | n/a |
| 5 | E5 E4 | 1.230 | 0.956 | -0.274 | n/a |
| 6 | E4 P6 | 2.490 | 2.905 | 0.415 | n/a |
| 7 | E7 P7 | 11.150 | 8.399 | -2.751 | n/a |
| 8 | E8 P8 | 22.590 | 22.917 | 0.327 | n/a |
| 9 | E9 P9 | 6.540 | 6.286 | -0.254 | n/a |
| 10 | E10 P10 | 3.800 | 2.799 | -1.001 | n/a |
| 11 | E11 P11 | 1.580 | -1.567 | -3.147 | n/a |
| 12 | E12 P12 | 45.650 | 47.878 | 2.228 | n/a |
| 13 | E13 P13 | 36.850 | 37.845 | 0.995 | n/a |
| 14 | E14 P14 | 24.580 | 21.580 | -3.000 | n/a |
| 15 | E15 P15 | 8.250 | 8.038 | -0.212 | n/a |
| 16 | E16 P16 | 10.020 | 8.750 | -1.270 | n/a |
| 17 | E17 P17 | 28.510 | 28.242 | -0.268 | n/a |
| 18 | E18 P18 | 11.680 | 11.918 | 0.238 | n/a |
| 19 | E19 E20 | 4.580 | 5.264 | 0.684 | n/a |
| 20 | E20 P20 | 18.120 | 19.579 | 1.459 | n/a |
| 21 | E21 P21 | 1.160 | 1.265 | 0.105 | n/a |
| 22 | E22 E21 | 4.650 | 2.826 | -1.824 | n/a |
| 23 | E23 P23 | 5.540 | 5.322 | -0.218 | n/a |
| 24 | E24 P24 | 12.260 | 11.589 | -0.671 | n/a |
| 25 | E25 P25 | 26.140 | 26.542 | 0.402 | n/a |
| 26 | E26 P26 | 17.140 | 17.394 | 0.254 | n/a |
| 27 | E27 P27 | 66.060 | 66.684 | 0.624 | n/a |
| 28 | E28 P28 | 31.260 | 31.321 | 0.061 | n/a |
| 29 | E29 P29 | 13.050 | 15.207 | 2.157 | n/a |
| 30 | E30 P30 | 9.980 | 10.599 | 0.619 | n/a |
| 31 | E31 P31 | 15.230 | 17.686 | 2.456 | n/a |
| 32 | E32 P32 | 6.640 | 7.272 | 0.632 | n/a |
| 33 | E33 P33 | 8.700 | 9.338 | 0.638 | n/a |
| 34 | E34 P34 | 6.770 | 6.911 | 0.141 | n/a |

### TAUT15, wb97x-3c/own basis

| # | Systems | Reference | Workbench | Deviation | Published |
|---|---|---|---|---|---|
| 1 | 1a 1b | 4.300 | 3.276 | -1.024 | n/a |
| 2 | 2a 2b | 6.560 | 5.630 | -0.930 | n/a |
| 3 | 3a 3b | -5.440 | -7.350 | -1.910 | n/a |
| 4 | 3a 3c | 5.250 | 4.442 | -0.808 | n/a |
| 5 | 3a 3d | 13.030 | 15.222 | 2.192 | n/a |
| 6 | 4a 4b | 0.930 | -0.083 | -1.013 | n/a |
| 7 | 5a 5b | 0.740 | -0.410 | -1.150 | n/a |
| 8 | 5a 5c | 1.450 | 1.130 | -0.320 | n/a |
| 9 | 6a 6b | -0.170 | -0.828 | -0.658 | n/a |
| 10 | 6a 6c | -0.870 | -1.432 | -0.562 | n/a |
| 11 | 6a 6d | 2.850 | 3.215 | 0.365 | n/a |
| 12 | 7a 7b | 2.150 | 2.809 | 0.659 | n/a |
| 13 | 8a 8b | 0.550 | 0.486 | -0.064 | n/a |
| 14 | 9a 9b | 0.950 | 2.627 | 1.677 | n/a |
| 15 | 10a 10b | -0.450 | -0.115 | 0.335 | n/a |

### ACONF, wb97x-3c/own basis

| # | Systems | Reference | Workbench | Deviation | Published |
|---|---|---|---|---|---|
| 1 | B_T B_G | 0.598 | 0.646 | 0.048 | n/a |
| 2 | P_TT P_TG | 0.614 | 0.679 | 0.065 | n/a |
| 3 | P_TT P_GG | 0.961 | 1.083 | 0.122 | n/a |
| 4 | P_TT P_GX | 2.813 | 2.955 | 0.142 | n/a |
| 5 | H_ttt H_gtt | 0.595 | 0.653 | 0.058 | n/a |
| 6 | H_ttt H_tgt | 0.604 | 0.674 | 0.070 | n/a |
| 7 | H_ttt H_tgg | 0.934 | 1.084 | 0.150 | n/a |
| 8 | H_ttt H_gtg | 1.178 | 1.289 | 0.111 | n/a |
| 9 | H_ttt H_g+t+g- | 1.302 | 1.414 | 0.112 | n/a |
| 10 | H_ttt H_ggg | 1.250 | 1.470 | 0.220 | n/a |
| 11 | H_ttt H_g+x-t+ | 2.632 | 2.809 | 0.177 | n/a |
| 12 | H_ttt H_t+g+x- | 2.740 | 2.888 | 0.148 | n/a |
| 13 | H_ttt H_g+x-g- | 3.283 | 3.530 | 0.247 | n/a |
| 14 | H_ttt H_x+g-g- | 3.083 | 3.332 | 0.249 | n/a |
| 15 | H_ttt H_x+g-x+ | 4.925 | 5.237 | 0.312 | n/a |

### SCONF, wb97x-3c/own basis

| # | Systems | Reference | Workbench | Deviation | Published |
|---|---|---|---|---|---|
| 1 | C1 C2 | 0.860 | 0.863 | 0.003 | n/a |
| 2 | C1 C3 | 2.280 | 2.157 | -0.123 | n/a |
| 3 | C1 C4 | 3.080 | 2.953 | -0.127 | n/a |
| 4 | C1 C5 | 4.600 | 4.101 | -0.499 | n/a |
| 5 | C1 C6 | 4.870 | 4.352 | -0.518 | n/a |
| 6 | C1 C7 | 4.160 | 4.035 | -0.125 | n/a |
| 7 | C1 C8 | 4.380 | 4.188 | -0.192 | n/a |
| 8 | C1 C9 | 6.190 | 5.758 | -0.432 | n/a |
| 9 | C1 C10 | 6.180 | 5.828 | -0.352 | n/a |
| 10 | C1 C11 | 5.650 | 5.674 | 0.024 | n/a |
| 11 | C1 C12 | 5.590 | 5.713 | 0.123 | n/a |
| 12 | C1 C13 | 5.930 | 5.833 | -0.097 | n/a |
| 13 | C1 C14 | 6.310 | 6.047 | -0.263 | n/a |
| 14 | C1 C15 | 6.220 | 6.228 | 0.008 | n/a |
| 15 | G1 G2 | 0.200 | 0.185 | -0.015 | n/a |
| 16 | G1 G3 | 6.160 | 6.396 | 0.236 | n/a |
| 17 | G1 G4 | 5.540 | 5.259 | -0.281 | n/a |

### BUT14DIOL, wb97x-3c/own basis

| # | Systems | Reference | Workbench | Deviation | Published |
|---|---|---|---|---|---|
| 1 | B1 B2 | 0.150 | 0.190 | 0.040 | n/a |
| 2 | B1 B3 | 0.300 | 0.390 | 0.090 | n/a |
| 3 | B1 B4 | 1.310 | 1.498 | 0.188 | n/a |
| 4 | B1 B5 | 1.440 | 1.699 | 0.259 | n/a |
| 5 | B1 B6 | 1.720 | 2.011 | 0.291 | n/a |
| 6 | B1 B7 | 2.070 | 2.172 | 0.102 | n/a |
| 7 | B1 B8 | 1.770 | 1.914 | 0.144 | n/a |
| 8 | B1 B9 | 2.250 | 2.337 | 0.087 | n/a |
| 9 | B1 B10 | 2.030 | 2.158 | 0.128 | n/a |
| 10 | B1 B11 | 2.100 | 2.257 | 0.157 | n/a |
| 11 | B1 B12 | 2.000 | 2.209 | 0.209 | n/a |
| 12 | B1 B13 | 2.150 | 2.274 | 0.124 | n/a |
| 13 | B1 B14 | 2.220 | 2.326 | 0.106 | n/a |
| 14 | B1 B15 | 2.420 | 2.590 | 0.170 | n/a |
| 15 | B1 B16 | 2.230 | 2.429 | 0.199 | n/a |
| 16 | B1 B17 | 2.250 | 2.456 | 0.206 | n/a |
| 17 | B1 B18 | 2.580 | 2.761 | 0.181 | n/a |
| 18 | B1 B19 | 2.590 | 2.785 | 0.195 | n/a |
| 19 | B1 B20 | 2.630 | 2.894 | 0.264 | n/a |
| 20 | B1 B21 | 2.480 | 2.727 | 0.247 | n/a |
| 21 | B1 B22 | 2.740 | 2.920 | 0.180 | n/a |
| 22 | B1 B23 | 2.550 | 2.792 | 0.242 | n/a |
| 23 | B1 B24 | 2.530 | 2.786 | 0.256 | n/a |
| 24 | B1 B25 | 2.720 | 2.940 | 0.220 | n/a |
| 25 | B1 B26 | 2.690 | 2.914 | 0.224 | n/a |
| 26 | B1 B27 | 2.490 | 2.721 | 0.231 | n/a |
| 27 | B1 B28 | 2.720 | 2.986 | 0.266 | n/a |
| 28 | B1 B29 | 2.830 | 3.097 | 0.267 | n/a |
| 29 | B1 B30 | 2.850 | 3.034 | 0.184 | n/a |
| 30 | B1 B31 | 2.850 | 3.034 | 0.184 | n/a |
| 31 | B1 B32 | 2.520 | 2.753 | 0.233 | n/a |
| 32 | B1 B33 | 2.630 | 2.874 | 0.244 | n/a |
| 33 | B1 B34 | 3.100 | 3.331 | 0.231 | n/a |
| 34 | B1 B35 | 2.720 | 2.975 | 0.255 | n/a |
| 35 | B1 B36 | 2.830 | 3.140 | 0.310 | n/a |
| 36 | B1 B37 | 2.790 | 3.032 | 0.242 | n/a |
| 37 | B1 B38 | 2.790 | 2.998 | 0.208 | n/a |
| 38 | B1 B39 | 3.060 | 3.256 | 0.196 | n/a |
| 39 | B1 B40 | 3.100 | 3.258 | 0.158 | n/a |
| 40 | B1 B41 | 3.300 | 3.454 | 0.154 | n/a |
| 41 | B1 B42 | 3.150 | 3.305 | 0.155 | n/a |
| 42 | B1 B43 | 3.290 | 3.495 | 0.205 | n/a |
| 43 | B1 B44 | 3.590 | 3.687 | 0.097 | n/a |
| 44 | B1 B45 | 3.180 | 3.421 | 0.241 | n/a |
| 45 | B1 B46 | 3.180 | 3.421 | 0.241 | n/a |
| 46 | B1 B47 | 3.370 | 3.669 | 0.299 | n/a |
| 47 | B1 B48 | 3.450 | 3.861 | 0.411 | n/a |
| 48 | B1 B49 | 3.330 | 3.662 | 0.332 | n/a |
| 49 | B1 B50 | 3.330 | 3.662 | 0.332 | n/a |
| 50 | B1 B51 | 3.370 | 3.652 | 0.282 | n/a |
| 51 | B1 B52 | 3.610 | 3.820 | 0.210 | n/a |
| 52 | B1 B53 | 3.420 | 3.584 | 0.164 | n/a |
| 53 | B1 B54 | 3.150 | 3.465 | 0.315 | n/a |
| 54 | B1 B55 | 3.310 | 3.616 | 0.306 | n/a |
| 55 | B1 B56 | 3.450 | 3.768 | 0.318 | n/a |
| 56 | B1 B57 | 3.320 | 3.643 | 0.323 | n/a |
| 57 | B1 B58 | 3.570 | 3.885 | 0.315 | n/a |
| 58 | B1 B59 | 3.520 | 3.746 | 0.226 | n/a |
| 59 | B1 B60 | 3.500 | 3.813 | 0.313 | n/a |
| 60 | B1 B61 | 3.650 | 3.939 | 0.289 | n/a |
| 61 | B1 B62 | 3.780 | 4.118 | 0.338 | n/a |
| 62 | B1 B63 | 4.150 | 4.355 | 0.205 | n/a |
| 63 | B1 B64 | 4.310 | 4.506 | 0.196 | n/a |
| 64 | B1 B65 | 4.700 | 5.026 | 0.326 | n/a |

### Amino20x4, wb97x-3c/own basis

| # | Systems | Reference | Workbench | Deviation | Published |
|---|---|---|---|---|---|
| 1 | ALA_xag ALA_xac | 1.169 | 1.585 | 0.416 | n/a |
| 2 | ALA_xag ALA_xak | 3.049 | 3.074 | 0.025 | n/a |
| 3 | ALA_xag ALA_xai | 3.319 | 3.471 | 0.152 | n/a |
| 4 | ALA_xag ALA_xab | 5.044 | 5.608 | 0.564 | n/a |
| 5 | ARG_xci ARG_xak | 1.576 | 1.956 | 0.380 | n/a |
| 6 | ARG_xci ARG_xbv | 2.529 | 3.278 | 0.749 | n/a |
| 7 | ARG_xci ARG_xbx | 2.800 | 3.106 | 0.306 | n/a |
| 8 | ARG_xci ARG_xby | 6.459 | 6.891 | 0.432 | n/a |
| 9 | ASN_xaf ASN_xaj | 0.388 | 0.133 | -0.255 | n/a |
| 10 | ASN_xaf ASN_xae | 4.109 | 3.942 | -0.167 | n/a |
| 11 | ASN_xaf ASN_xab | 4.760 | 4.541 | -0.219 | n/a |
| 12 | ASN_xaf ASN_xah | 6.532 | 6.025 | -0.507 | n/a |
| 13 | ASP_xaz ASP_xad | 0.157 | -0.460 | -0.617 | n/a |
| 14 | ASP_xaz ASP_xay | 1.974 | 2.209 | 0.235 | n/a |
| 15 | ASP_xaz ASP_xau | 2.897 | 3.239 | 0.342 | n/a |
| 16 | ASP_xaz ASP_xbc | 3.113 | 2.582 | -0.531 | n/a |
| 17 | CYS_xai CYS_xah | 0.277 | 0.385 | 0.108 | n/a |
| 18 | CYS_xai CYS_xag | 0.979 | 0.676 | -0.303 | n/a |
| 19 | CYS_xai CYS_xao | 0.992 | 1.191 | 0.199 | n/a |
| 20 | CYS_xai CYS_xal | 2.373 | 2.152 | -0.221 | n/a |
| 21 | GLN_xai GLN_xan | 0.424 | 0.781 | 0.357 | n/a |
| 22 | GLN_xai GLN_xat | 3.272 | 3.709 | 0.437 | n/a |
| 23 | GLN_xai GLN_xap | 4.045 | 4.295 | 0.250 | n/a |
| 24 | GLN_xai GLN_xal | 4.152 | 4.600 | 0.448 | n/a |
| 25 | GLU_xbi GLU_xav | 1.335 | 1.436 | 0.101 | n/a |
| 26 | GLU_xbi GLU_xal | 1.545 | 1.539 | -0.006 | n/a |
| 27 | GLU_xbi GLU_xar | 2.939 | 3.134 | 0.195 | n/a |
| 28 | GLU_xbi GLU_xad | 5.216 | 5.402 | 0.186 | n/a |
| 29 | GLY_xac GLY_xae | 1.091 | 0.396 | -0.695 | n/a |
| 30 | GLY_xac GLY_xad | 2.627 | 2.151 | -0.476 | n/a |
| 31 | GLY_xac GLY_xab | 2.743 | 2.110 | -0.633 | n/a |
| 32 | GLY_xac GLY_xag | 4.086 | 3.523 | -0.563 | n/a |
| 33 | HIS_xaq HIS_xam | 2.769 | 2.283 | -0.486 | n/a |
| 34 | HIS_xaq HIS_xah | 2.992 | 2.913 | -0.079 | n/a |
| 35 | HIS_xaq HIS_xau | 7.318 | 6.952 | -0.366 | n/a |
| 36 | HIS_xaq HIS_xav | 7.370 | 7.009 | -0.361 | n/a |
| 37 | ILE_xae ILE_xaj | 0.187 | 0.170 | -0.017 | n/a |
| 38 | ILE_xae ILE_xaq | 0.595 | 0.700 | 0.105 | n/a |
| 39 | ILE_xae ILE_xag | 0.963 | 0.684 | -0.279 | n/a |
| 40 | ILE_xae ILE_xak | 0.995 | 0.676 | -0.319 | n/a |
| 41 | LEU_xap LEU_xad | 0.338 | 0.178 | -0.160 | n/a |
| 42 | LEU_xap LEU_xae | 1.524 | 1.515 | -0.009 | n/a |
| 43 | LEU_xap LEU_xbb | 1.686 | 1.550 | -0.136 | n/a |
| 44 | LEU_xap LEU_xaq | 1.952 | 2.009 | 0.057 | n/a |
| 45 | LYS_xap LYS_xao | 0.058 | 0.047 | -0.011 | n/a |
| 46 | LYS_xap LYS_xan | 0.199 | 0.218 | 0.019 | n/a |
| 47 | LYS_xap LYS_xas | 0.456 | 0.571 | 0.115 | n/a |
| 48 | LYS_xap LYS_xat | 0.540 | 0.693 | 0.153 | n/a |
| 49 | MET_xbf MET_xag | 1.814 | 2.050 | 0.236 | n/a |
| 50 | MET_xbf MET_xbm | 2.459 | 2.408 | -0.051 | n/a |
| 51 | MET_xbf MET_xav | 2.466 | 2.341 | -0.125 | n/a |
| 52 | MET_xbf MET_xbo | 2.896 | 2.914 | 0.018 | n/a |
| 53 | PHE_xaw PHE_xab | 0.872 | 1.292 | 0.420 | n/a |
| 54 | PHE_xaw PHE_xar | 1.719 | 2.072 | 0.353 | n/a |
| 55 | PHE_xaw PHE_xan | 1.840 | 2.030 | 0.190 | n/a |
| 56 | PHE_xaw PHE_xal | 1.889 | 2.139 | 0.250 | n/a |
| 57 | PRO_xae PRO_xad | 1.396 | 1.505 | 0.109 | n/a |
| 58 | PRO_xae PRO_xac | 3.211 | 2.625 | -0.586 | n/a |
| 59 | PRO_xae PRO_xaf | 4.187 | 3.703 | -0.484 | n/a |
| 60 | PRO_xae PRO_xab | 6.014 | 5.695 | -0.319 | n/a |
| 61 | SER_xad SER_xah | 3.026 | 3.189 | 0.163 | n/a |
| 62 | SER_xad SER_xaf | 3.103 | 3.306 | 0.203 | n/a |
| 63 | SER_xad SER_xak | 3.513 | 3.304 | -0.209 | n/a |
| 64 | SER_xad SER_xar | 4.183 | 3.877 | -0.306 | n/a |
| 65 | THR_xaq THR_xab | 1.339 | 0.751 | -0.588 | n/a |
| 66 | THR_xaq THR_xag | 3.080 | 2.809 | -0.271 | n/a |
| 67 | THR_xaq THR_xah | 3.506 | 2.813 | -0.693 | n/a |
| 68 | THR_xaq THR_xal | 4.224 | 3.819 | -0.405 | n/a |
| 69 | TRP_xao TRP_xag | 1.293 | 2.033 | 0.740 | n/a |
| 70 | TRP_xao TRP_xah | 2.828 | 3.169 | 0.341 | n/a |
| 71 | TRP_xao TRP_xaf | 3.244 | 3.821 | 0.577 | n/a |
| 72 | TRP_xao TRP_xac | 4.057 | 4.327 | 0.270 | n/a |
| 73 | TYR_xag TYR_xar | 0.093 | 0.117 | 0.024 | n/a |
| 74 | TYR_xag TYR_xab | 0.903 | 1.353 | 0.450 | n/a |
| 75 | TYR_xag TYR_xah | 1.707 | 1.898 | 0.191 | n/a |
| 76 | TYR_xag TYR_xan | 1.772 | 2.144 | 0.372 | n/a |
| 77 | VAL_xad VAL_xaj | 0.849 | 0.917 | 0.068 | n/a |
| 78 | VAL_xad VAL_xah | 0.860 | 0.569 | -0.291 | n/a |
| 79 | VAL_xad VAL_xaf | 1.355 | 1.546 | 0.191 | n/a |
| 80 | VAL_xad VAL_xak | 1.484 | 1.520 | 0.036 | n/a |

### ACONF, pbe0-d3bj/def2-qzvp

| # | Systems | Reference | Workbench | Deviation | Published |
|---|---|---|---|---|---|
| 1 | B_T B_G | 0.598 | 0.634 | 0.036 | 0.63 |
| 2 | P_TT P_TG | 0.614 | 0.664 | 0.050 | 0.64 |
| 3 | P_TT P_GG | 0.961 | 1.066 | 0.105 | 1.05 |
| 4 | P_TT P_GX | 2.813 | 2.889 | 0.076 | 2.87 |
| 5 | H_ttt H_gtt | 0.595 | 0.604 | 0.009 | 0.60 |
| 6 | H_ttt H_tgt | 0.604 | 0.625 | 0.021 | 0.63 |
| 7 | H_ttt H_tgg | 0.934 | 1.019 | 0.085 | 1.02 |
| 8 | H_ttt H_gtg | 1.178 | 1.227 | 0.049 | 1.24 |
| 9 | H_ttt H_g+t+g- | 1.302 | 1.307 | 0.005 | 1.31 |
| 10 | H_ttt H_ggg | 1.250 | 1.412 | 0.162 | 1.42 |
| 11 | H_ttt H_g+x-t+ | 2.632 | 2.675 | 0.043 | 2.68 |
| 12 | H_ttt H_t+g+x- | 2.740 | 2.768 | 0.028 | 2.79 |
| 13 | H_ttt H_g+x-g- | 3.283 | 3.349 | 0.066 | 3.35 |
| 14 | H_ttt H_x+g-g- | 3.083 | 3.149 | 0.066 | 3.14 |
| 15 | H_ttt H_x+g-x+ | 4.925 | 4.980 | 0.055 | 4.98 |

### ISO34, b3lyp-d3bj/def2-tzvp

| # | Systems | Reference | Workbench | Deviation | Published |
|---|---|---|---|---|---|
| 1 | E1 P1 | 1.490 | -2.127 | -3.617 | n/a |
| 2 | E1 P2 | 23.360 | 23.592 | 0.232 | n/a |
| 3 | E3 P3 | 7.270 | 9.105 | 1.835 | n/a |
| 4 | E4 P4 | 1.060 | 1.036 | -0.024 | n/a |
| 5 | E5 E4 | 1.230 | 0.861 | -0.369 | n/a |
| 6 | E4 P6 | 2.490 | 2.939 | 0.449 | n/a |
| 7 | E7 P7 | 11.150 | 15.070 | 3.920 | n/a |
| 8 | E8 P8 | 22.590 | 21.008 | -1.582 | n/a |
| 9 | E9 P9 | 6.540 | 7.903 | 1.363 | n/a |
| 10 | E10 P10 | 3.800 | 2.494 | -1.306 | n/a |
| 11 | E11 P11 | 1.580 | -1.553 | -3.133 | n/a |
| 12 | E12 P12 | 45.650 | 55.965 | 10.315 | n/a |
| 13 | E13 P13 | 36.850 | 38.323 | 1.473 | n/a |
| 14 | E14 P14 | 24.580 | 23.380 | -1.200 | n/a |
| 15 | E15 P15 | 8.250 | 7.107 | -1.143 | n/a |
| 16 | E16 P16 | 10.020 | 12.842 | 2.822 | n/a |
| 17 | E17 P17 | 28.510 | 25.614 | -2.896 | n/a |
| 18 | E18 P18 | 11.680 | 12.235 | 0.555 | n/a |
| 19 | E19 E20 | 4.580 | 4.108 | -0.472 | n/a |
| 20 | E20 P20 | 18.120 | 18.354 | 0.234 | n/a |
| 21 | E21 P21 | 1.160 | 1.040 | -0.120 | n/a |
| 22 | E22 E21 | 4.650 | 3.241 | -1.409 | n/a |
| 23 | E23 P23 | 5.540 | 4.466 | -1.074 | n/a |
| 24 | E24 P24 | 12.260 | 10.138 | -2.122 | n/a |
| 25 | E25 P25 | 26.140 | 28.243 | 2.103 | n/a |
| 26 | E26 P26 | 17.140 | 15.496 | -1.644 | n/a |
| 27 | E27 P27 | 66.060 | 60.299 | -5.761 | n/a |
| 28 | E28 P28 | 31.260 | 33.517 | 2.257 | n/a |
| 29 | E29 P29 | 13.050 | 9.492 | -3.558 | n/a |
| 30 | E30 P30 | 9.980 | 8.853 | -1.127 | n/a |
| 31 | E31 P31 | 15.230 | 12.383 | -2.847 | n/a |
| 32 | E32 P32 | 6.640 | 4.180 | -2.460 | n/a |
| 33 | E33 P33 | 8.700 | 8.320 | -0.380 | n/a |
| 34 | E34 P34 | 6.770 | 7.174 | 0.404 | n/a |

### TAUT15, b3lyp-d3bj/def2-tzvp

| # | Systems | Reference | Workbench | Deviation | Published |
|---|---|---|---|---|---|
| 1 | 1a 1b | 4.300 | 5.432 | 1.132 | n/a |
| 2 | 2a 2b | 6.560 | 8.504 | 1.944 | n/a |
| 3 | 3a 3b | -5.440 | -7.152 | -1.712 | n/a |
| 4 | 3a 3c | 5.250 | 6.540 | 1.290 | n/a |
| 5 | 3a 3d | 13.030 | 13.810 | 0.780 | n/a |
| 6 | 4a 4b | 0.930 | -1.031 | -1.961 | n/a |
| 7 | 5a 5b | 0.740 | -1.453 | -2.193 | n/a |
| 8 | 5a 5c | 1.450 | -0.003 | -1.453 | n/a |
| 9 | 6a 6b | -0.170 | -1.610 | -1.440 | n/a |
| 10 | 6a 6c | -0.870 | -2.342 | -1.472 | n/a |
| 11 | 6a 6d | 2.850 | 2.749 | -0.101 | n/a |
| 12 | 7a 7b | 2.150 | 2.374 | 0.224 | n/a |
| 13 | 8a 8b | 0.550 | 0.475 | -0.075 | n/a |
| 14 | 9a 9b | 0.950 | 2.835 | 1.885 | n/a |
| 15 | 10a 10b | -0.450 | -1.566 | -1.116 | n/a |

### ACONF, b3lyp-d3bj/def2-tzvp

| # | Systems | Reference | Workbench | Deviation | Published |
|---|---|---|---|---|---|
| 1 | B_T B_G | 0.598 | 0.591 | -0.007 | n/a |
| 2 | P_TT P_TG | 0.614 | 0.610 | -0.004 | n/a |
| 3 | P_TT P_GG | 0.961 | 0.992 | 0.031 | n/a |
| 4 | P_TT P_GX | 2.813 | 2.744 | -0.069 | n/a |
| 5 | H_ttt H_gtt | 0.595 | 0.552 | -0.043 | n/a |
| 6 | H_ttt H_tgt | 0.604 | 0.576 | -0.028 | n/a |
| 7 | H_ttt H_tgg | 0.934 | 0.943 | 0.009 | n/a |
| 8 | H_ttt H_gtg | 1.178 | 1.130 | -0.048 | n/a |
| 9 | H_ttt H_g+t+g- | 1.302 | 1.213 | -0.089 | n/a |
| 10 | H_ttt H_ggg | 1.250 | 1.322 | 0.072 | n/a |
| 11 | H_ttt H_g+x-t+ | 2.632 | 2.556 | -0.076 | n/a |
| 12 | H_ttt H_t+g+x- | 2.740 | 2.627 | -0.113 | n/a |
| 13 | H_ttt H_g+x-g- | 3.283 | 3.219 | -0.064 | n/a |
| 14 | H_ttt H_x+g-g- | 3.083 | 2.929 | -0.154 | n/a |
| 15 | H_ttt H_x+g-x+ | 4.925 | 4.715 | -0.210 | n/a |

### SCONF, b3lyp-d3bj/def2-tzvp

| # | Systems | Reference | Workbench | Deviation | Published |
|---|---|---|---|---|---|
| 1 | C1 C2 | 0.860 | 0.753 | -0.107 | n/a |
| 2 | C1 C3 | 2.280 | 2.959 | 0.679 | n/a |
| 3 | C1 C4 | 3.080 | 3.641 | 0.561 | n/a |
| 4 | C1 C5 | 4.600 | 4.786 | 0.186 | n/a |
| 5 | C1 C6 | 4.870 | 5.076 | 0.206 | n/a |
| 6 | C1 C7 | 4.160 | 4.907 | 0.747 | n/a |
| 7 | C1 C8 | 4.380 | 4.958 | 0.578 | n/a |
| 8 | C1 C9 | 6.190 | 6.473 | 0.283 | n/a |
| 9 | C1 C10 | 6.180 | 6.717 | 0.537 | n/a |
| 10 | C1 C11 | 5.650 | 6.339 | 0.689 | n/a |
| 11 | C1 C12 | 5.590 | 6.484 | 0.894 | n/a |
| 12 | C1 C13 | 5.930 | 6.070 | 0.140 | n/a |
| 13 | C1 C14 | 6.310 | 6.703 | 0.393 | n/a |
| 14 | C1 C15 | 6.220 | 6.758 | 0.538 | n/a |
| 15 | G1 G2 | 0.200 | -0.090 | -0.290 | n/a |
| 16 | G1 G3 | 6.160 | 4.580 | -1.580 | n/a |
| 17 | G1 G4 | 5.540 | 2.784 | -2.756 | n/a |

### BUT14DIOL, b3lyp-d3bj/def2-tzvp

| # | Systems | Reference | Workbench | Deviation | Published |
|---|---|---|---|---|---|
| 1 | B1 B2 | 0.150 | 0.011 | -0.139 | n/a |
| 2 | B1 B3 | 0.300 | 0.820 | 0.520 | n/a |
| 3 | B1 B4 | 1.310 | 1.707 | 0.397 | n/a |
| 4 | B1 B5 | 1.440 | 1.864 | 0.424 | n/a |
| 5 | B1 B6 | 1.720 | 2.010 | 0.290 | n/a |
| 6 | B1 B7 | 2.070 | 2.131 | 0.061 | n/a |
| 7 | B1 B8 | 1.770 | 2.869 | 1.099 | n/a |
| 8 | B1 B9 | 2.250 | 2.821 | 0.571 | n/a |
| 9 | B1 B10 | 2.030 | 2.870 | 0.840 | n/a |
| 10 | B1 B11 | 2.100 | 3.004 | 0.904 | n/a |
| 11 | B1 B12 | 2.000 | 3.193 | 1.193 | n/a |
| 12 | B1 B13 | 2.150 | 2.925 | 0.775 | n/a |
| 13 | B1 B14 | 2.220 | 2.794 | 0.574 | n/a |
| 14 | B1 B15 | 2.420 | 3.073 | 0.653 | n/a |
| 15 | B1 B16 | 2.230 | 3.116 | 0.886 | n/a |
| 16 | B1 B17 | 2.250 | 3.068 | 0.818 | n/a |
| 17 | B1 B18 | 2.580 | 3.210 | 0.630 | n/a |
| 18 | B1 B19 | 2.590 | 3.156 | 0.566 | n/a |
| 19 | B1 B20 | 2.630 | 3.178 | 0.548 | n/a |
| 20 | B1 B21 | 2.480 | 3.269 | 0.789 | n/a |
| 21 | B1 B22 | 2.740 | 3.337 | 0.597 | n/a |
| 22 | B1 B23 | 2.550 | 3.426 | 0.876 | n/a |
| 23 | B1 B24 | 2.530 | 3.594 | 1.064 | n/a |
| 24 | B1 B25 | 2.720 | 3.408 | 0.688 | n/a |
| 25 | B1 B26 | 2.690 | 3.319 | 0.629 | n/a |
| 26 | B1 B27 | 2.490 | 3.529 | 1.039 | n/a |
| 27 | B1 B28 | 2.720 | 3.522 | 0.802 | n/a |
| 28 | B1 B29 | 2.830 | 3.376 | 0.546 | n/a |
| 29 | B1 B30 | 2.850 | 3.405 | 0.555 | n/a |
| 30 | B1 B31 | 2.850 | 3.405 | 0.555 | n/a |
| 31 | B1 B32 | 2.520 | 3.562 | 1.042 | n/a |
| 32 | B1 B33 | 2.630 | 3.506 | 0.876 | n/a |
| 33 | B1 B34 | 3.100 | 3.635 | 0.535 | n/a |
| 34 | B1 B35 | 2.720 | 3.347 | 0.627 | n/a |
| 35 | B1 B36 | 2.830 | 3.677 | 0.847 | n/a |
| 36 | B1 B37 | 2.790 | 3.481 | 0.691 | n/a |
| 37 | B1 B38 | 2.790 | 3.572 | 0.782 | n/a |
| 38 | B1 B39 | 3.060 | 3.640 | 0.580 | n/a |
| 39 | B1 B40 | 3.100 | 3.966 | 0.866 | n/a |
| 40 | B1 B41 | 3.300 | 3.942 | 0.642 | n/a |
| 41 | B1 B42 | 3.150 | 4.060 | 0.910 | n/a |
| 42 | B1 B43 | 3.290 | 3.958 | 0.668 | n/a |
| 43 | B1 B44 | 3.590 | 3.986 | 0.396 | n/a |
| 44 | B1 B45 | 3.180 | 3.961 | 0.781 | n/a |
| 45 | B1 B46 | 3.180 | 3.961 | 0.781 | n/a |
| 46 | B1 B47 | 3.370 | 3.907 | 0.537 | n/a |
| 47 | B1 B48 | 3.450 | 3.974 | 0.524 | n/a |
| 48 | B1 B49 | 3.330 | 4.069 | 0.739 | n/a |
| 49 | B1 B50 | 3.330 | 4.069 | 0.739 | n/a |
| 50 | B1 B51 | 3.370 | 3.950 | 0.580 | n/a |
| 51 | B1 B52 | 3.610 | 4.034 | 0.424 | n/a |
| 52 | B1 B53 | 3.420 | 4.108 | 0.688 | n/a |
| 53 | B1 B54 | 3.150 | 4.228 | 1.078 | n/a |
| 54 | B1 B55 | 3.310 | 4.118 | 0.808 | n/a |
| 55 | B1 B56 | 3.450 | 4.078 | 0.628 | n/a |
| 56 | B1 B57 | 3.320 | 4.325 | 1.005 | n/a |
| 57 | B1 B58 | 3.570 | 4.190 | 0.620 | n/a |
| 58 | B1 B59 | 3.520 | 4.264 | 0.744 | n/a |
| 59 | B1 B60 | 3.500 | 4.302 | 0.802 | n/a |
| 60 | B1 B61 | 3.650 | 4.262 | 0.612 | n/a |
| 61 | B1 B62 | 3.780 | 4.329 | 0.549 | n/a |
| 62 | B1 B63 | 4.150 | 4.763 | 0.613 | n/a |
| 63 | B1 B64 | 4.310 | 4.714 | 0.404 | n/a |
| 64 | B1 B65 | 4.700 | 4.873 | 0.173 | n/a |

### ISO34, pbe0-d3bj/def2-tzvp

| # | Systems | Reference | Workbench | Deviation | Published |
|---|---|---|---|---|---|
| 1 | E1 P1 | 1.490 | -1.814 | -3.304 | n/a |
| 2 | E1 P2 | 23.360 | 18.934 | -4.426 | n/a |
| 3 | E3 P3 | 7.270 | 3.880 | -3.390 | n/a |
| 4 | E4 P4 | 1.060 | 1.018 | -0.042 | n/a |
| 5 | E5 E4 | 1.230 | 0.764 | -0.466 | n/a |
| 6 | E4 P6 | 2.490 | 3.274 | 0.784 | n/a |
| 7 | E7 P7 | 11.150 | 8.407 | -2.743 | n/a |
| 8 | E8 P8 | 22.590 | 22.161 | -0.429 | n/a |
| 9 | E9 P9 | 6.540 | 8.028 | 1.488 | n/a |
| 10 | E10 P10 | 3.800 | 2.468 | -1.332 | n/a |
| 11 | E11 P11 | 1.580 | -1.528 | -3.108 | n/a |
| 12 | E12 P12 | 45.650 | 49.087 | 3.437 | n/a |
| 13 | E13 P13 | 36.850 | 39.476 | 2.626 | n/a |
| 14 | E14 P14 | 24.580 | 24.106 | -0.474 | n/a |
| 15 | E15 P15 | 8.250 | 7.575 | -0.675 | n/a |
| 16 | E16 P16 | 10.020 | 7.294 | -2.726 | n/a |
| 17 | E17 P17 | 28.510 | 26.473 | -2.037 | n/a |
| 18 | E18 P18 | 11.680 | 11.964 | 0.284 | n/a |
| 19 | E19 E20 | 4.580 | 4.401 | -0.179 | n/a |
| 20 | E20 P20 | 18.120 | 18.224 | 0.104 | n/a |
| 21 | E21 P21 | 1.160 | 1.034 | -0.126 | n/a |
| 22 | E22 E21 | 4.650 | 3.995 | -0.655 | n/a |
| 23 | E23 P23 | 5.540 | 4.960 | -0.580 | n/a |
| 24 | E24 P24 | 12.260 | 11.356 | -0.904 | n/a |
| 25 | E25 P25 | 26.140 | 24.373 | -1.767 | n/a |
| 26 | E26 P26 | 17.140 | 17.235 | 0.095 | n/a |
| 27 | E27 P27 | 66.060 | 63.681 | -2.379 | n/a |
| 28 | E28 P28 | 31.260 | 29.686 | -1.574 | n/a |
| 29 | E29 P29 | 13.050 | 15.057 | 2.007 | n/a |
| 30 | E30 P30 | 9.980 | 9.436 | -0.544 | n/a |
| 31 | E31 P31 | 15.230 | 18.062 | 2.832 | n/a |
| 32 | E32 P32 | 6.640 | 9.097 | 2.457 | n/a |
| 33 | E33 P33 | 8.700 | 9.942 | 1.242 | n/a |
| 34 | E34 P34 | 6.770 | 8.217 | 1.447 | n/a |

### TAUT15, pbe0-d3bj/def2-tzvp

| # | Systems | Reference | Workbench | Deviation | Published |
|---|---|---|---|---|---|
| 1 | 1a 1b | 4.300 | 6.556 | 2.256 | n/a |
| 2 | 2a 2b | 6.560 | 9.378 | 2.818 | n/a |
| 3 | 3a 3b | -5.440 | -6.533 | -1.093 | n/a |
| 4 | 3a 3c | 5.250 | 7.874 | 2.624 | n/a |
| 5 | 3a 3d | 13.030 | 14.280 | 1.250 | n/a |
| 6 | 4a 4b | 0.930 | -0.421 | -1.351 | n/a |
| 7 | 5a 5b | 0.740 | -0.689 | -1.429 | n/a |
| 8 | 5a 5c | 1.450 | 1.081 | -0.369 | n/a |
| 9 | 6a 6b | -0.170 | -0.967 | -0.797 | n/a |
| 10 | 6a 6c | -0.870 | -1.672 | -0.802 | n/a |
| 11 | 6a 6d | 2.850 | 2.953 | 0.103 | n/a |
| 12 | 7a 7b | 2.150 | 2.747 | 0.597 | n/a |
| 13 | 8a 8b | 0.550 | 0.427 | -0.123 | n/a |
| 14 | 9a 9b | 0.950 | 2.040 | 1.090 | n/a |
| 15 | 10a 10b | -0.450 | -1.801 | -1.351 | n/a |

### ACONF, pbe0-d3bj/def2-tzvp

| # | Systems | Reference | Workbench | Deviation | Published |
|---|---|---|---|---|---|
| 1 | B_T B_G | 0.598 | 0.624 | 0.026 | n/a |
| 2 | P_TT P_TG | 0.614 | 0.649 | 0.035 | n/a |
| 3 | P_TT P_GG | 0.961 | 1.041 | 0.080 | n/a |
| 4 | P_TT P_GX | 2.813 | 2.873 | 0.060 | n/a |
| 5 | H_ttt H_gtt | 0.595 | 0.590 | -0.005 | n/a |
| 6 | H_ttt H_tgt | 0.604 | 0.612 | 0.008 | n/a |
| 7 | H_ttt H_tgg | 0.934 | 0.995 | 0.061 | n/a |
| 8 | H_ttt H_gtg | 1.178 | 1.194 | 0.016 | n/a |
| 9 | H_ttt H_g+t+g- | 1.302 | 1.286 | -0.016 | n/a |
| 10 | H_ttt H_ggg | 1.250 | 1.382 | 0.132 | n/a |
| 11 | H_ttt H_g+x-t+ | 2.632 | 2.663 | 0.031 | n/a |
| 12 | H_ttt H_t+g+x- | 2.740 | 2.750 | 0.010 | n/a |
| 13 | H_ttt H_g+x-g- | 3.283 | 3.333 | 0.050 | n/a |
| 14 | H_ttt H_x+g-g- | 3.083 | 3.128 | 0.045 | n/a |
| 15 | H_ttt H_x+g-x+ | 4.925 | 4.969 | 0.044 | n/a |

### SCONF, pbe0-d3bj/def2-tzvp

| # | Systems | Reference | Workbench | Deviation | Published |
|---|---|---|---|---|---|
| 1 | C1 C2 | 0.860 | 0.765 | -0.095 | n/a |
| 2 | C1 C3 | 2.280 | 2.985 | 0.705 | n/a |
| 3 | C1 C4 | 3.080 | 3.673 | 0.593 | n/a |
| 4 | C1 C5 | 4.600 | 4.870 | 0.270 | n/a |
| 5 | C1 C6 | 4.870 | 5.197 | 0.327 | n/a |
| 6 | C1 C7 | 4.160 | 4.900 | 0.740 | n/a |
| 7 | C1 C8 | 4.380 | 4.948 | 0.568 | n/a |
| 8 | C1 C9 | 6.190 | 6.504 | 0.314 | n/a |
| 9 | C1 C10 | 6.180 | 6.782 | 0.602 | n/a |
| 10 | C1 C11 | 5.650 | 6.309 | 0.659 | n/a |
| 11 | C1 C12 | 5.590 | 6.456 | 0.866 | n/a |
| 12 | C1 C13 | 5.930 | 6.445 | 0.515 | n/a |
| 13 | C1 C14 | 6.310 | 6.664 | 0.354 | n/a |
| 14 | C1 C15 | 6.220 | 6.696 | 0.476 | n/a |
| 15 | G1 G2 | 0.200 | -0.025 | -0.225 | n/a |
| 16 | G1 G3 | 6.160 | 5.109 | -1.051 | n/a |
| 17 | G1 G4 | 5.540 | 3.498 | -2.042 | n/a |

### BUT14DIOL, pbe0-d3bj/def2-tzvp

| # | Systems | Reference | Workbench | Deviation | Published |
|---|---|---|---|---|---|
| 1 | B1 B2 | 0.150 | -0.022 | -0.172 | n/a |
| 2 | B1 B3 | 0.300 | 0.766 | 0.466 | n/a |
| 3 | B1 B4 | 1.310 | 1.682 | 0.372 | n/a |
| 4 | B1 B5 | 1.440 | 1.715 | 0.275 | n/a |
| 5 | B1 B6 | 1.720 | 1.822 | 0.102 | n/a |
| 6 | B1 B7 | 2.070 | 2.005 | -0.065 | n/a |
| 7 | B1 B8 | 1.770 | 2.690 | 0.920 | n/a |
| 8 | B1 B9 | 2.250 | 2.625 | 0.375 | n/a |
| 9 | B1 B10 | 2.030 | 2.682 | 0.652 | n/a |
| 10 | B1 B11 | 2.100 | 2.885 | 0.785 | n/a |
| 11 | B1 B12 | 2.000 | 3.076 | 1.076 | n/a |
| 12 | B1 B13 | 2.150 | 2.722 | 0.572 | n/a |
| 13 | B1 B14 | 2.220 | 2.584 | 0.364 | n/a |
| 14 | B1 B15 | 2.420 | 2.970 | 0.550 | n/a |
| 15 | B1 B16 | 2.230 | 2.900 | 0.670 | n/a |
| 16 | B1 B17 | 2.250 | 2.890 | 0.640 | n/a |
| 17 | B1 B18 | 2.580 | 2.981 | 0.401 | n/a |
| 18 | B1 B19 | 2.590 | 2.967 | 0.377 | n/a |
| 19 | B1 B20 | 2.630 | 3.015 | 0.385 | n/a |
| 20 | B1 B21 | 2.480 | 3.063 | 0.583 | n/a |
| 21 | B1 B22 | 2.740 | 3.111 | 0.371 | n/a |
| 22 | B1 B23 | 2.550 | 3.212 | 0.662 | n/a |
| 23 | B1 B24 | 2.530 | 3.416 | 0.886 | n/a |
| 24 | B1 B25 | 2.720 | 3.173 | 0.453 | n/a |
| 25 | B1 B26 | 2.690 | 3.127 | 0.437 | n/a |
| 26 | B1 B27 | 2.490 | 3.297 | 0.807 | n/a |
| 27 | B1 B28 | 2.720 | 3.340 | 0.620 | n/a |
| 28 | B1 B29 | 2.830 | 3.192 | 0.362 | n/a |
| 29 | B1 B30 | 2.850 | 3.236 | 0.386 | n/a |
| 30 | B1 B31 | 2.850 | 3.236 | 0.386 | n/a |
| 31 | B1 B32 | 2.520 | 3.355 | 0.835 | n/a |
| 32 | B1 B33 | 2.630 | 3.275 | 0.645 | n/a |
| 33 | B1 B34 | 3.100 | 3.521 | 0.421 | n/a |
| 34 | B1 B35 | 2.720 | 3.140 | 0.420 | n/a |
| 35 | B1 B36 | 2.830 | 3.530 | 0.700 | n/a |
| 36 | B1 B37 | 2.790 | 3.244 | 0.454 | n/a |
| 37 | B1 B38 | 2.790 | 3.353 | 0.563 | n/a |
| 38 | B1 B39 | 3.060 | 3.509 | 0.449 | n/a |
| 39 | B1 B40 | 3.100 | 3.943 | 0.843 | n/a |
| 40 | B1 B41 | 3.300 | 3.897 | 0.597 | n/a |
| 41 | B1 B42 | 3.150 | 4.019 | 0.869 | n/a |
| 42 | B1 B43 | 3.290 | 3.931 | 0.641 | n/a |
| 43 | B1 B44 | 3.590 | 3.940 | 0.350 | n/a |
| 44 | B1 B45 | 3.180 | 3.817 | 0.637 | n/a |
| 45 | B1 B46 | 3.180 | 3.817 | 0.637 | n/a |
| 46 | B1 B47 | 3.370 | 3.755 | 0.385 | n/a |
| 47 | B1 B48 | 3.450 | 3.806 | 0.356 | n/a |
| 48 | B1 B49 | 3.330 | 3.901 | 0.571 | n/a |
| 49 | B1 B50 | 3.330 | 3.901 | 0.571 | n/a |
| 50 | B1 B51 | 3.370 | 3.809 | 0.439 | n/a |
| 51 | B1 B52 | 3.610 | 3.982 | 0.372 | n/a |
| 52 | B1 B53 | 3.420 | 4.081 | 0.661 | n/a |
| 53 | B1 B54 | 3.150 | 4.078 | 0.928 | n/a |
| 54 | B1 B55 | 3.310 | 3.948 | 0.638 | n/a |
| 55 | B1 B56 | 3.450 | 3.912 | 0.462 | n/a |
| 56 | B1 B57 | 3.320 | 4.153 | 0.833 | n/a |
| 57 | B1 B58 | 3.570 | 4.022 | 0.452 | n/a |
| 58 | B1 B59 | 3.520 | 4.184 | 0.664 | n/a |
| 59 | B1 B60 | 3.500 | 4.131 | 0.631 | n/a |
| 60 | B1 B61 | 3.650 | 4.093 | 0.443 | n/a |
| 61 | B1 B62 | 3.780 | 4.190 | 0.410 | n/a |
| 62 | B1 B63 | 4.150 | 4.663 | 0.513 | n/a |
| 63 | B1 B64 | 4.310 | 4.625 | 0.315 | n/a |
| 64 | B1 B65 | 4.700 | 4.838 | 0.138 | n/a |

### ISO34, wb97x-v/def2-tzvp

| # | Systems | Reference | Workbench | Deviation | Published |
|---|---|---|---|---|---|
| 1 | E1 P1 | 1.490 | -0.045 | -1.535 | n/a |
| 2 | E1 P2 | 23.360 | 19.853 | -3.507 | n/a |
| 3 | E3 P3 | 7.270 | 3.978 | -3.292 | n/a |
| 4 | E4 P4 | 1.060 | 1.118 | 0.058 | n/a |
| 5 | E5 E4 | 1.230 | 0.995 | -0.235 | n/a |
| 6 | E4 P6 | 2.490 | 2.722 | 0.232 | n/a |
| 7 | E7 P7 | 11.150 | 7.818 | -3.332 | n/a |
| 8 | E8 P8 | 22.590 | 22.060 | -0.530 | n/a |
| 9 | E9 P9 | 6.540 | 6.203 | -0.337 | n/a |
| 10 | E10 P10 | 3.800 | 3.052 | -0.748 | n/a |
| 11 | E11 P11 | 1.580 | -0.140 | -1.720 | n/a |
| 12 | E12 P12 | 45.650 | 45.772 | 0.122 | n/a |
| 13 | E13 P13 | 36.850 | 37.788 | 0.938 | n/a |
| 14 | E14 P14 | 24.580 | 22.911 | -1.669 | n/a |
| 15 | E15 P15 | 8.250 | 7.258 | -0.992 | n/a |
| 16 | E16 P16 | 10.020 | 8.023 | -1.997 | n/a |
| 17 | E17 P17 | 28.510 | 25.887 | -2.623 | n/a |
| 18 | E18 P18 | 11.680 | 12.275 | 0.595 | n/a |
| 19 | E19 E20 | 4.580 | 4.866 | 0.286 | n/a |
| 20 | E20 P20 | 18.120 | 18.067 | -0.053 | n/a |
| 21 | E21 P21 | 1.160 | 1.145 | -0.015 | n/a |
| 22 | E22 E21 | 4.650 | 1.905 | -2.745 | n/a |
| 23 | E23 P23 | 5.540 | 4.651 | -0.889 | n/a |
| 24 | E24 P24 | 12.260 | 10.473 | -1.787 | n/a |
| 25 | E25 P25 | 26.140 | 24.648 | -1.492 | n/a |
| 26 | E26 P26 | 17.140 | 16.187 | -0.953 | n/a |
| 27 | E27 P27 | 66.060 | 62.262 | -3.798 | n/a |
| 28 | E28 P28 | 31.260 | 29.345 | -1.915 | n/a |
| 29 | E29 P29 | 13.050 | 15.414 | 2.364 | n/a |
| 30 | E30 P30 | 9.980 | 9.626 | -0.354 | n/a |
| 31 | E31 P31 | 15.230 | 18.037 | 2.807 | n/a |
| 32 | E32 P32 | 6.640 | 8.482 | 1.842 | n/a |
| 33 | E33 P33 | 8.700 | 7.982 | -0.718 | n/a |
| 34 | E34 P34 | 6.770 | 7.172 | 0.402 | n/a |

### TAUT15, wb97x-v/def2-tzvp

| # | Systems | Reference | Workbench | Deviation | Published |
|---|---|---|---|---|---|
| 1 | 1a 1b | 4.300 | 2.992 | -1.308 | n/a |
| 2 | 2a 2b | 6.560 | 5.337 | -1.223 | n/a |
| 3 | 3a 3b | -5.440 | -7.011 | -1.571 | n/a |
| 4 | 3a 3c | 5.250 | 3.889 | -1.361 | n/a |
| 5 | 3a 3d | 13.030 | 15.128 | 2.098 | n/a |
| 6 | 4a 4b | 0.930 | 0.000 | -0.930 | n/a |
| 7 | 5a 5b | 0.740 | -0.407 | -1.147 | n/a |
| 8 | 5a 5c | 1.450 | 0.976 | -0.474 | n/a |
| 9 | 6a 6b | -0.170 | -1.258 | -1.088 | n/a |
| 10 | 6a 6c | -0.870 | -1.597 | -0.727 | n/a |
| 11 | 6a 6d | 2.850 | 3.278 | 0.428 | n/a |
| 12 | 7a 7b | 2.150 | 2.553 | 0.403 | n/a |
| 13 | 8a 8b | 0.550 | 0.489 | -0.061 | n/a |
| 14 | 9a 9b | 0.950 | 3.084 | 2.134 | n/a |
| 15 | 10a 10b | -0.450 | 0.792 | 1.242 | n/a |

### ACONF, wb97x-v/def2-tzvp

| # | Systems | Reference | Workbench | Deviation | Published |
|---|---|---|---|---|---|
| 1 | B_T B_G | 0.598 | 0.601 | 0.003 | n/a |
| 2 | P_TT P_TG | 0.614 | 0.616 | 0.002 | n/a |
| 3 | P_TT P_GG | 0.961 | 0.950 | -0.011 | n/a |
| 4 | P_TT P_GX | 2.813 | 2.764 | -0.049 | n/a |
| 5 | H_ttt H_gtt | 0.595 | 0.574 | -0.021 | n/a |
| 6 | H_ttt H_tgt | 0.604 | 0.599 | -0.005 | n/a |
| 7 | H_ttt H_tgg | 0.934 | 0.911 | -0.023 | n/a |
| 8 | H_ttt H_gtg | 1.178 | 1.131 | -0.047 | n/a |
| 9 | H_ttt H_g+t+g- | 1.302 | 1.281 | -0.021 | n/a |
| 10 | H_ttt H_ggg | 1.250 | 1.230 | -0.020 | n/a |
| 11 | H_ttt H_g+x-t+ | 2.632 | 2.575 | -0.057 | n/a |
| 12 | H_ttt H_t+g+x- | 2.740 | 2.675 | -0.065 | n/a |
| 13 | H_ttt H_g+x-g- | 3.283 | 3.238 | -0.045 | n/a |
| 14 | H_ttt H_x+g-g- | 3.083 | 3.018 | -0.065 | n/a |
| 15 | H_ttt H_x+g-x+ | 4.925 | 4.867 | -0.058 | n/a |

### SCONF, wb97x-v/def2-tzvp

| # | Systems | Reference | Workbench | Deviation | Published |
|---|---|---|---|---|---|
| 1 | C1 C2 | 0.860 | 0.779 | -0.081 | n/a |
| 2 | C1 C3 | 2.280 | 2.611 | 0.331 | n/a |
| 3 | C1 C4 | 3.080 | 3.308 | 0.228 | n/a |
| 4 | C1 C5 | 4.600 | 4.728 | 0.128 | n/a |
| 5 | C1 C6 | 4.870 | 4.953 | 0.083 | n/a |
| 6 | C1 C7 | 4.160 | 4.296 | 0.136 | n/a |
| 7 | C1 C8 | 4.380 | 4.412 | 0.032 | n/a |
| 8 | C1 C9 | 6.190 | 6.424 | 0.234 | n/a |
| 9 | C1 C10 | 6.180 | 6.539 | 0.359 | n/a |
| 10 | C1 C11 | 5.650 | 5.974 | 0.324 | n/a |
| 11 | C1 C12 | 5.590 | 6.045 | 0.455 | n/a |
| 12 | C1 C13 | 5.930 | 6.196 | 0.266 | n/a |
| 13 | C1 C14 | 6.310 | 6.497 | 0.187 | n/a |
| 14 | C1 C15 | 6.220 | 6.656 | 0.436 | n/a |
| 15 | G1 G2 | 0.200 | 0.058 | -0.142 | n/a |
| 16 | G1 G3 | 6.160 | 5.092 | -1.068 | n/a |
| 17 | G1 G4 | 5.540 | 4.178 | -1.362 | n/a |

### BUT14DIOL, wb97x-v/def2-tzvp

| # | Systems | Reference | Workbench | Deviation | Published |
|---|---|---|---|---|---|
| 1 | B1 B2 | 0.150 | 0.078 | -0.072 | n/a |
| 2 | B1 B3 | 0.300 | 0.378 | 0.078 | n/a |
| 3 | B1 B4 | 1.310 | 1.360 | 0.050 | n/a |
| 4 | B1 B5 | 1.440 | 1.398 | -0.042 | n/a |
| 5 | B1 B6 | 1.720 | 1.702 | -0.018 | n/a |
| 6 | B1 B7 | 2.070 | 1.838 | -0.232 | n/a |
| 7 | B1 B8 | 1.770 | 2.305 | 0.535 | n/a |
| 8 | B1 B9 | 2.250 | 2.503 | 0.253 | n/a |
| 9 | B1 B10 | 2.030 | 2.433 | 0.403 | n/a |
| 10 | B1 B11 | 2.100 | 2.392 | 0.292 | n/a |
| 11 | B1 B12 | 2.000 | 2.434 | 0.434 | n/a |
| 12 | B1 B13 | 2.150 | 2.486 | 0.336 | n/a |
| 13 | B1 B14 | 2.220 | 2.467 | 0.247 | n/a |
| 14 | B1 B15 | 2.420 | 2.621 | 0.201 | n/a |
| 15 | B1 B16 | 2.230 | 2.739 | 0.509 | n/a |
| 16 | B1 B17 | 2.250 | 2.682 | 0.432 | n/a |
| 17 | B1 B18 | 2.580 | 2.966 | 0.386 | n/a |
| 18 | B1 B19 | 2.590 | 2.915 | 0.325 | n/a |
| 19 | B1 B20 | 2.630 | 3.010 | 0.380 | n/a |
| 20 | B1 B21 | 2.480 | 2.990 | 0.510 | n/a |
| 21 | B1 B22 | 2.740 | 3.107 | 0.367 | n/a |
| 22 | B1 B23 | 2.550 | 3.066 | 0.516 | n/a |
| 23 | B1 B24 | 2.530 | 3.050 | 0.520 | n/a |
| 24 | B1 B25 | 2.720 | 3.239 | 0.519 | n/a |
| 25 | B1 B26 | 2.690 | 3.128 | 0.438 | n/a |
| 26 | B1 B27 | 2.490 | 3.146 | 0.656 | n/a |
| 27 | B1 B28 | 2.720 | 3.175 | 0.455 | n/a |
| 28 | B1 B29 | 2.830 | 3.215 | 0.385 | n/a |
| 29 | B1 B30 | 2.850 | 3.158 | 0.308 | n/a |
| 30 | B1 B31 | 2.850 | 3.158 | 0.308 | n/a |
| 31 | B1 B32 | 2.520 | 3.100 | 0.580 | n/a |
| 32 | B1 B33 | 2.630 | 3.227 | 0.597 | n/a |
| 33 | B1 B34 | 3.100 | 3.318 | 0.218 | n/a |
| 34 | B1 B35 | 2.720 | 3.185 | 0.465 | n/a |
| 35 | B1 B36 | 2.830 | 3.211 | 0.381 | n/a |
| 36 | B1 B37 | 2.790 | 3.317 | 0.527 | n/a |
| 37 | B1 B38 | 2.790 | 3.246 | 0.456 | n/a |
| 38 | B1 B39 | 3.060 | 3.384 | 0.324 | n/a |
| 39 | B1 B40 | 3.100 | 3.546 | 0.446 | n/a |
| 40 | B1 B41 | 3.300 | 3.638 | 0.338 | n/a |
| 41 | B1 B42 | 3.150 | 3.539 | 0.389 | n/a |
| 42 | B1 B43 | 3.290 | 3.673 | 0.383 | n/a |
| 43 | B1 B44 | 3.590 | 3.824 | 0.234 | n/a |
| 44 | B1 B45 | 3.180 | 3.564 | 0.384 | n/a |
| 45 | B1 B46 | 3.180 | 3.564 | 0.384 | n/a |
| 46 | B1 B47 | 3.370 | 3.739 | 0.369 | n/a |
| 47 | B1 B48 | 3.450 | 3.765 | 0.315 | n/a |
| 48 | B1 B49 | 3.330 | 3.798 | 0.468 | n/a |
| 49 | B1 B50 | 3.330 | 3.798 | 0.468 | n/a |
| 50 | B1 B51 | 3.370 | 3.702 | 0.332 | n/a |
| 51 | B1 B52 | 3.610 | 3.889 | 0.279 | n/a |
| 52 | B1 B53 | 3.420 | 3.814 | 0.394 | n/a |
| 53 | B1 B54 | 3.150 | 3.692 | 0.542 | n/a |
| 54 | B1 B55 | 3.310 | 3.870 | 0.560 | n/a |
| 55 | B1 B56 | 3.450 | 3.946 | 0.496 | n/a |
| 56 | B1 B57 | 3.320 | 3.973 | 0.653 | n/a |
| 57 | B1 B58 | 3.570 | 4.061 | 0.491 | n/a |
| 58 | B1 B59 | 3.520 | 3.828 | 0.308 | n/a |
| 59 | B1 B60 | 3.500 | 4.058 | 0.558 | n/a |
| 60 | B1 B61 | 3.650 | 4.126 | 0.476 | n/a |
| 61 | B1 B62 | 3.780 | 4.146 | 0.366 | n/a |
| 62 | B1 B63 | 4.150 | 4.430 | 0.280 | n/a |
| 63 | B1 B64 | 4.310 | 4.523 | 0.213 | n/a |
| 64 | B1 B65 | 4.700 | 4.945 | 0.245 | n/a |

### ISO34, hf/def2-tzvp

| # | Systems | Reference | Workbench | Deviation | Published |
|---|---|---|---|---|---|
| 1 | E1 P1 | 1.490 | 1.597 | 0.107 | n/a |
| 2 | E1 P2 | 23.360 | 27.008 | 3.648 | n/a |
| 3 | E3 P3 | 7.270 | 9.847 | 2.577 | n/a |
| 4 | E4 P4 | 1.060 | 1.608 | 0.548 | n/a |
| 5 | E5 E4 | 1.230 | 0.483 | -0.747 | n/a |
| 6 | E4 P6 | 2.490 | 2.342 | -0.148 | n/a |
| 7 | E7 P7 | 11.150 | 15.511 | 4.361 | n/a |
| 8 | E8 P8 | 22.590 | 21.603 | -0.987 | n/a |
| 9 | E9 P9 | 6.540 | 5.960 | -0.580 | n/a |
| 10 | E10 P10 | 3.800 | 0.234 | -3.566 | n/a |
| 11 | E11 P11 | 1.580 | -10.967 | -12.547 | n/a |
| 12 | E12 P12 | 45.650 | 55.930 | 10.280 | n/a |
| 13 | E13 P13 | 36.850 | 37.816 | 0.966 | n/a |
| 14 | E14 P14 | 24.580 | 19.813 | -4.767 | n/a |
| 15 | E15 P15 | 8.250 | 6.987 | -1.263 | n/a |
| 16 | E16 P16 | 10.020 | 13.793 | 3.773 | n/a |
| 17 | E17 P17 | 28.510 | 26.565 | -1.945 | n/a |
| 18 | E18 P18 | 11.680 | 13.298 | 1.618 | n/a |
| 19 | E19 E20 | 4.580 | 6.760 | 2.180 | n/a |
| 20 | E20 P20 | 18.120 | 20.820 | 2.700 | n/a |
| 21 | E21 P21 | 1.160 | 1.185 | 0.025 | n/a |
| 22 | E22 E21 | 4.650 | 0.906 | -3.744 | n/a |
| 23 | E23 P23 | 5.540 | 4.439 | -1.101 | n/a |
| 24 | E24 P24 | 12.260 | 9.556 | -2.704 | n/a |
| 25 | E25 P25 | 26.140 | 30.922 | 4.782 | n/a |
| 26 | E26 P26 | 17.140 | 15.818 | -1.322 | n/a |
| 27 | E27 P27 | 66.060 | 69.291 | 3.231 | n/a |
| 28 | E28 P28 | 31.260 | 34.515 | 3.255 | n/a |
| 29 | E29 P29 | 13.050 | 11.431 | -1.619 | n/a |
| 30 | E30 P30 | 9.980 | 10.933 | 0.953 | n/a |
| 31 | E31 P31 | 15.230 | 12.350 | -2.880 | n/a |
| 32 | E32 P32 | 6.640 | 3.563 | -3.077 | n/a |
| 33 | E33 P33 | 8.700 | 10.302 | 1.602 | n/a |
| 34 | E34 P34 | 6.770 | 4.450 | -2.320 | n/a |

### TAUT15, hf/def2-tzvp

| # | Systems | Reference | Workbench | Deviation | Published |
|---|---|---|---|---|---|
| 1 | 1a 1b | 4.300 | -0.038 | -4.338 | n/a |
| 2 | 2a 2b | 6.560 | 0.238 | -6.322 | n/a |
| 3 | 3a 3b | -5.440 | -9.375 | -3.935 | n/a |
| 4 | 3a 3c | 5.250 | -0.058 | -5.308 | n/a |
| 5 | 3a 3d | 13.030 | 12.053 | -0.977 | n/a |
| 6 | 4a 4b | 0.930 | 1.073 | 0.143 | n/a |
| 7 | 5a 5b | 0.740 | 0.611 | -0.129 | n/a |
| 8 | 5a 5c | 1.450 | 1.853 | 0.403 | n/a |
| 9 | 6a 6b | -0.170 | -0.229 | -0.059 | n/a |
| 10 | 6a 6c | -0.870 | -0.297 | 0.573 | n/a |
| 11 | 6a 6d | 2.850 | 3.857 | 1.007 | n/a |
| 12 | 7a 7b | 2.150 | 1.311 | -0.839 | n/a |
| 13 | 8a 8b | 0.550 | 0.483 | -0.067 | n/a |
| 14 | 9a 9b | 0.950 | 3.355 | 2.405 | n/a |
| 15 | 10a 10b | -0.450 | 1.101 | 1.551 | n/a |

### ACONF, hf/def2-tzvp

| # | Systems | Reference | Workbench | Deviation | Published |
|---|---|---|---|---|---|
| 1 | B_T B_G | 0.598 | 1.131 | 0.533 | n/a |
| 2 | P_TT P_TG | 0.614 | 1.186 | 0.572 | n/a |
| 3 | P_TT P_GG | 0.961 | 2.381 | 1.420 | n/a |
| 4 | P_TT P_GX | 2.813 | 4.270 | 1.457 | n/a |
| 5 | H_ttt H_gtt | 0.595 | 1.195 | 0.600 | n/a |
| 6 | H_ttt H_tgt | 0.604 | 1.247 | 0.643 | n/a |
| 7 | H_ttt H_tgg | 0.934 | 2.493 | 1.559 | n/a |
| 8 | H_ttt H_gtg | 1.178 | 2.393 | 1.215 | n/a |
| 9 | H_ttt H_g+t+g- | 1.302 | 2.475 | 1.173 | n/a |
| 10 | H_ttt H_ggg | 1.250 | 3.691 | 2.441 | n/a |
| 11 | H_ttt H_g+x-t+ | 2.632 | 4.279 | 1.647 | n/a |
| 12 | H_ttt H_t+g+x- | 2.740 | 4.338 | 1.598 | n/a |
| 13 | H_ttt H_g+x-g- | 3.283 | 5.492 | 2.209 | n/a |
| 14 | H_ttt H_x+g-g- | 3.083 | 5.671 | 2.588 | n/a |
| 15 | H_ttt H_x+g-x+ | 4.925 | 7.799 | 2.874 | n/a |

### SCONF, hf/def2-tzvp

| # | Systems | Reference | Workbench | Deviation | Published |
|---|---|---|---|---|---|
| 1 | C1 C2 | 0.860 | 0.878 | 0.018 | n/a |
| 2 | C1 C3 | 2.280 | 0.134 | -2.146 | n/a |
| 3 | C1 C4 | 3.080 | 0.928 | -2.152 | n/a |
| 4 | C1 C5 | 4.600 | 1.666 | -2.934 | n/a |
| 5 | C1 C6 | 4.870 | 1.842 | -3.028 | n/a |
| 6 | C1 C7 | 4.160 | 1.483 | -2.677 | n/a |
| 7 | C1 C8 | 4.380 | 1.674 | -2.706 | n/a |
| 8 | C1 C9 | 6.190 | 2.160 | -4.030 | n/a |
| 9 | C1 C10 | 6.180 | 2.131 | -4.049 | n/a |
| 10 | C1 C11 | 5.650 | 2.598 | -3.052 | n/a |
| 11 | C1 C12 | 5.590 | 2.562 | -3.028 | n/a |
| 12 | C1 C13 | 5.930 | 3.239 | -2.691 | n/a |
| 13 | C1 C14 | 6.310 | 3.105 | -3.205 | n/a |
| 14 | C1 C15 | 6.220 | 3.432 | -2.788 | n/a |
| 15 | G1 G2 | 0.200 | 0.529 | 0.329 | n/a |
| 16 | G1 G3 | 6.160 | 11.986 | 5.826 | n/a |
| 17 | G1 G4 | 5.540 | 11.739 | 6.199 | n/a |

### BUT14DIOL, hf/def2-tzvp

| # | Systems | Reference | Workbench | Deviation | Published |
|---|---|---|---|---|---|
| 1 | B1 B2 | 0.150 | 0.322 | 0.172 | n/a |
| 2 | B1 B3 | 0.300 | 0.208 | -0.092 | n/a |
| 3 | B1 B4 | 1.310 | 1.655 | 0.345 | n/a |
| 4 | B1 B5 | 1.440 | 1.834 | 0.394 | n/a |
| 5 | B1 B6 | 1.720 | 2.323 | 0.603 | n/a |
| 6 | B1 B7 | 2.070 | 2.008 | -0.062 | n/a |
| 7 | B1 B8 | 1.770 | 0.070 | -1.700 | n/a |
| 8 | B1 B9 | 2.250 | 0.720 | -1.530 | n/a |
| 9 | B1 B10 | 2.030 | 0.431 | -1.599 | n/a |
| 10 | B1 B11 | 2.100 | 1.325 | -0.775 | n/a |
| 11 | B1 B12 | 2.000 | 1.184 | -0.816 | n/a |
| 12 | B1 B13 | 2.150 | 0.519 | -1.631 | n/a |
| 13 | B1 B14 | 2.220 | 0.755 | -1.465 | n/a |
| 14 | B1 B15 | 2.420 | 1.712 | -0.708 | n/a |
| 15 | B1 B16 | 2.230 | 0.338 | -1.892 | n/a |
| 16 | B1 B17 | 2.250 | 0.781 | -1.469 | n/a |
| 17 | B1 B18 | 2.580 | 0.813 | -1.767 | n/a |
| 18 | B1 B19 | 2.590 | 1.255 | -1.335 | n/a |
| 19 | B1 B20 | 2.630 | 1.415 | -1.215 | n/a |
| 20 | B1 B21 | 2.480 | 0.707 | -1.773 | n/a |
| 21 | B1 B22 | 2.740 | 0.929 | -1.811 | n/a |
| 22 | B1 B23 | 2.550 | 0.665 | -1.885 | n/a |
| 23 | B1 B24 | 2.530 | 0.806 | -1.724 | n/a |
| 24 | B1 B25 | 2.720 | 0.668 | -2.052 | n/a |
| 25 | B1 B26 | 2.690 | 1.045 | -1.645 | n/a |
| 26 | B1 B27 | 2.490 | 0.131 | -2.359 | n/a |
| 27 | B1 B28 | 2.720 | 1.253 | -1.467 | n/a |
| 28 | B1 B29 | 2.830 | 1.625 | -1.205 | n/a |
| 29 | B1 B30 | 2.850 | 1.443 | -1.407 | n/a |
| 30 | B1 B31 | 2.850 | 1.443 | -1.407 | n/a |
| 31 | B1 B32 | 2.520 | 0.485 | -2.035 | n/a |
| 32 | B1 B33 | 2.630 | 0.446 | -2.184 | n/a |
| 33 | B1 B34 | 3.100 | 2.438 | -0.662 | n/a |
| 34 | B1 B35 | 2.720 | 1.122 | -1.598 | n/a |
| 35 | B1 B36 | 2.830 | 2.236 | -0.594 | n/a |
| 36 | B1 B37 | 2.790 | 0.759 | -2.031 | n/a |
| 37 | B1 B38 | 2.790 | 0.866 | -1.924 | n/a |
| 38 | B1 B39 | 3.060 | 1.798 | -1.262 | n/a |
| 39 | B1 B40 | 3.100 | 1.677 | -1.423 | n/a |
| 40 | B1 B41 | 3.300 | 2.050 | -1.250 | n/a |
| 41 | B1 B42 | 3.150 | 2.087 | -1.063 | n/a |
| 42 | B1 B43 | 3.290 | 1.999 | -1.291 | n/a |
| 43 | B1 B44 | 3.590 | 2.351 | -1.239 | n/a |
| 44 | B1 B45 | 3.180 | 1.897 | -1.283 | n/a |
| 45 | B1 B46 | 3.180 | 1.897 | -1.283 | n/a |
| 46 | B1 B47 | 3.370 | 2.326 | -1.044 | n/a |
| 47 | B1 B48 | 3.450 | 3.140 | -0.310 | n/a |
| 48 | B1 B49 | 3.330 | 2.238 | -1.092 | n/a |
| 49 | B1 B50 | 3.330 | 2.238 | -1.092 | n/a |
| 50 | B1 B51 | 3.370 | 2.183 | -1.187 | n/a |
| 51 | B1 B52 | 3.610 | 2.478 | -1.132 | n/a |
| 52 | B1 B53 | 3.420 | 2.089 | -1.331 | n/a |
| 53 | B1 B54 | 3.150 | 1.831 | -1.319 | n/a |
| 54 | B1 B55 | 3.310 | 1.651 | -1.659 | n/a |
| 55 | B1 B56 | 3.450 | 1.920 | -1.530 | n/a |
| 56 | B1 B57 | 3.320 | 1.569 | -1.751 | n/a |
| 57 | B1 B58 | 3.570 | 2.034 | -1.536 | n/a |
| 58 | B1 B59 | 3.520 | 2.604 | -0.916 | n/a |
| 59 | B1 B60 | 3.500 | 1.856 | -1.644 | n/a |
| 60 | B1 B61 | 3.650 | 2.091 | -1.559 | n/a |
| 61 | B1 B62 | 3.780 | 2.771 | -1.009 | n/a |
| 62 | B1 B63 | 4.150 | 3.002 | -1.148 | n/a |
| 63 | B1 B64 | 4.310 | 3.267 | -1.043 | n/a |
| 64 | B1 B65 | 4.700 | 3.877 | -0.823 | n/a |

### Dipole moments by molecule, r2scan-3c (debye)

| Molecule | Reference | Workbench | Deviation | Source |
|---|---|---|---|---|
| water | 1.857 | 1.862 | 0.005 | 1991Sho/Ebe:5875-5882 |
| ammonia | 1.476 | 1.576 | 0.100 | 1970Shi:3572-3576 |
| carbon-dioxide | 0.000 | 0.000 | 0.000 | NSRDS-NBS10 |
| hydrogen-cyanide | 2.980 | 3.032 | 0.052 | NSRDS-NBS10 |
| formaldehyde | 2.332 | 2.344 | 0.012 | 2003The/Cal:8910-8915 |
| methane | 0.000 | 0.000 | 0.000 | NSRDS-NBS10 |
| carbon-tetrafluoride | 0.000 | 0.000 | 0.000 | NSRDS-NBS10 |
| fluoromethane | 1.847 | 1.885 | 0.038 | 1974Hel/Hel(II/6) |
| chloromethane | 1.870 | 2.100 | 0.230 | NSRDS-NBS10 |
| formic-acid | 1.410 | 1.560 | 0.150 | 1984Gra/Gub |
| methanol | 1.672 | 1.647 | -0.025 | 1981Sas/Lee:228-230 |
| methylamine | 1.310 | 1.331 | 0.021 | NSRDS-NBS10 |
| acetylene | 0.000 | 0.000 | 0.000 | NSRDS-NBS10 |
| ethylene | 0.000 | 0.000 | 0.000 | NSRDS-NBS10 |
| acetonitrile | 3.919 | 4.079 | 0.160 | 1974Hel/Hel(II/6) |
| ethylene-oxide | 1.890 | 1.889 | -0.001 | NSRDS-NBS10 |
| acetaldehyde | 2.750 | 2.872 | 0.122 | 1978Tur/Cox:533-559 |
| ethane | 0.000 | 0.000 | 0.000 | NSRDS-NBS10 |
| dimethyl-ether | 1.302 | 1.319 | 0.017 | 1963BLu/Kas:2753-2760 |
| allene | 0.000 | 0.000 | 0.000 | NSRDS-NBS10 |
| propyne | 0.780 | 0.911 | 0.131 | NSRDS-NBS10 |
| cyclopropane | 0.000 | 0.000 | 0.000 | NSRDS-NBS10 |

### Geometry by molecule, r2scan-3c (Å or degrees)

| Molecule | Coordinate | Structure type | Reference | Workbench | Deviation | Source |
|---|---|---|---|---|---|---|
| water | rOH (distance) | equilibrium | 0.9580 | 0.9617 | 0.0037 | 1979Hoy/Bun:1 |
| water | aHOH (angle) | equilibrium | 104.4776 | 104.0487 | -0.4289 | 1979Hoy/Bun:1 |
| ammonia | rNH (distance) | not stated | 1.0120 | 1.0142 | 0.0022 | 1966Herzberg |
| ammonia | aHNH (angle) | not stated | 106.6700 | 105.9766 | -0.6934 | 1966Herzberg |
| carbon-dioxide | rCO (distance) | not stated | 1.1620 | 1.1634 | 0.0014 | 1966Herzberg |
| carbon-dioxide | aOCO (angle) | not stated | 180.0000 | 180.0000 | -0.0000 | 1966Herzberg |
| hydrogen-cyanide | rCH (distance) | not stated | 1.0640 | 1.0692 | 0.0052 | 1966Herzberg |
| hydrogen-cyanide | rCN (distance) | not stated | 1.1560 | 1.1507 | -0.0053 | 1966Herzberg |
| hydrogen-cyanide | aHCN (angle) | not stated | 180.0000 | 180.0000 | 0.0000 | 1966Herzberg |
| formaldehyde | rCH (distance) | not stated | 1.1110 | 1.1127 | 0.0017 | Gurvich |
| formaldehyde | rCO (distance) | not stated | 1.2050 | 1.2032 | -0.0018 | Gurvich |
| formaldehyde | aHCH (angle) | not stated | 116.1330 | 116.0439 | -0.0891 | Gurvich |
| formaldehyde | aHCO (angle) | not stated | 121.9000 | 121.9462 | 0.0462 | Gurvich |
| methane | rCH (distance) | equilibrium | 1.0870 | 1.0914 | 0.0044 | 1979Hir:213 |
| methane | aHCH (angle) | not stated | 109.4710 | 109.4712 | 0.0002 | 1974sve/kov |
| carbon-tetrafluoride | rCF (distance) | not stated | 1.3150 | 1.3311 | 0.0161 | 1998Kuc |
| carbon-tetrafluoride | aFCF (angle) | not stated | 109.4712 | 109.4712 | 0.0000 |  |
| fluoromethane | rCH (distance) | not stated | 1.0870 | 1.0951 | 0.0081 | 1999Dem/Bre:129 |
| fluoromethane | rCF (distance) | not stated | 1.3830 | 1.3928 | 0.0098 | 1999Dem/Bre:129 |
| fluoromethane | aHCH (angle) | not stated | 110.2000 | 110.0710 | -0.1290 | 1999Dem/Bre:129 |
| fluoromethane | aHCF (angle) | not stated | 108.7300 | 108.8640 | 0.1340 | 1999Dem/Bre:129 |
| chloromethane | rCCl (distance) | not stated | 1.7850 | 1.8095 | 0.0245 | 1973Dun/McK:232 |
| chloromethane | rCH (distance) | not stated | 1.0900 | 1.0902 | 0.0002 | 1973Dun/McK:232 |
| chloromethane | aHCCl (angle) | not stated | 108.1600 | 108.2965 | 0.1365 | 1973Dun/McK:232 |
| chloromethane | aHCH (angle) | not stated | 110.7500 | 110.6198 | -0.1302 | 1973Dun/McK:232 |
| formic-acid | rCO (distance) | not stated | 1.2020 | 1.2017 | -0.0003 | 1966Herzberg |
| formic-acid | rCO (distance) | not stated | 1.3430 | 1.3492 | 0.0062 | 1966Herzberg |
| formic-acid | rCH (distance) | not stated | 1.0970 | 1.1018 | 0.0048 | 1966Herzberg |
| formic-acid | rOH (distance) | not stated | 0.9720 | 0.9722 | 0.0002 | 1966Herzberg |
| formic-acid | aOCO (angle) | not stated | 124.9000 | 125.1415 | 0.2415 | 1966Herzberg |
| formic-acid | aHCO (angle) | not stated | 124.1000 | 125.3779 | 1.2779 | 1966Herzberg |
| formic-acid | aHOC (angle) | not stated | 106.3000 | 107.1459 | 0.8459 | 1966Herzberg |
| methanol | rOH (distance) | not stated | 0.9560 | 0.9621 | 0.0061 | 1955Ven/Gor:1200 |
| methanol | rCO (distance) | not stated | 1.4270 | 1.4261 | -0.0009 | 1955Ven/Gor:1200 |
| methanol | rCH (distance) | not stated | 1.0960 | 1.0928 | -0.0032 | 1955Ven/Gor:1200 |
| methanol | aHCH (angle) | not stated | 109.0300 | 108.2790 | -0.7510 | 1955Ven/Gor:1200 |
| methanol | aHOC (angle) | not stated | 108.8700 | 108.0289 | -0.8411 | 1955Ven/Gor:1200 |
| methanol | dHCOH (dihedral) | not stated | 180.0000 | 180.0000 | -0.0000 | 1955Ven/Gor:1200 |
| acetylene | rCH (distance) | mass-dependent | 1.0630 | 1.0637 | 0.0007 | 1998Kuc |
| acetylene | rCC (distance) | mass-dependent | 1.2030 | 1.2007 | -0.0023 | 1998Kuc |
| acetylene | aHCC (angle) | not stated | 180.0000 | 180.0000 | 0.0000 | 1966Herzberg |
| ethylene | rCC (distance) | not stated | 1.3390 | 1.3270 | -0.0120 | 1966Herzberg |
| ethylene | rCH (distance) | not stated | 1.0860 | 1.0866 | 0.0006 | 1966Herzberg |
| ethylene | aHCH (angle) | not stated | 117.6000 | 116.7797 | -0.8203 | 1966Herzberg |
| ethylene | aHCC (angle) | not stated | 121.2000 | 121.6104 | 0.4104 | 1966Herzberg |
| acetonitrile | rCN (distance) | not stated | 1.1570 | 1.1547 | -0.0023 | 1966Herzberg |
| acetonitrile | rCC (distance) | not stated | 1.4580 | 1.4506 | -0.0074 | 1966Herzberg |
| acetonitrile | rCH (distance) | not stated | 1.1040 | 1.0935 | -0.0105 | 1966Herzberg |
| acetonitrile | aHCH (angle) | not stated | 109.5000 | 108.8603 | -0.6397 | 1966Herzberg |
| acetonitrile | aHCC (angle) | not stated | 109.4400 | 110.0811 | 0.6411 | 1966Herzberg |
| ethylene-oxide | rCC (distance) | not stated | 1.4590 | 1.4643 | 0.0053 | 1995Kuchitsu(II/23) |
| ethylene-oxide | rCO (distance) | not stated | 1.4250 | 1.4315 | 0.0065 | 1995Kuchitsu(II/23) |
| ethylene-oxide | rCH (distance) | not stated | 1.0840 | 1.0903 | 0.0063 | 1995Kuchitsu(II/23) |
| ethylene-oxide | aCOC (angle) | not stated | 61.5940 | 61.5205 | -0.0735 | 1995Kuchitsu(II/23) |
| ethylene-oxide | aHCH (angle) | not stated | 116.7500 | 115.8027 | -0.9473 | 1995Kuchitsu(II/23) |
| ethylene-oxide | aHCC (angle) | not stated | 119.0780 | 119.4624 | 0.3844 | 1995Kuchitsu(II/23) |
| ethylene-oxide | aHCO (angle) | not stated | 114.7040 | 115.1358 | 0.4318 | 1995Kuchitsu(II/23) |
| ethylene-oxide | dHCCO (dihedral) | not stated | 103.0170 | -103.3857 | 153.5973 | 1995Kuchitsu(II/23) |
| ethylene-oxide | aCCO (angle) | not stated | 59.2000 | 59.2398 | 0.0398 | 1995Kuchitsu(II/23) |
| ethane | rCC (distance) | not stated | 1.5360 | 1.5271 | -0.0089 | 1966Herzberg |
| ethane | rCH (distance) | not stated | 1.0910 | 1.0948 | 0.0038 | 1966Herzberg |
| ethane | aHCH (angle) | not stated | 108.0000 | 107.5739 | -0.4261 | 1966Herzberg |
| ethane | aHCC (angle) | not stated | 110.9100 | 111.3074 | 0.3974 | 1966Herzberg |
| dimethyl-ether | rCO (distance) | substitution | 1.4110 | 1.4158 | 0.0048 | 2003Nii/Hay:65 |
| dimethyl-ether | rCH (distance) | substitution | 1.0850 | 1.0929 | 0.0079 | 2003Nii/Hay:65 |
| dimethyl-ether | rCH (distance) | substitution | 1.0990 | 1.1025 | 0.0035 | 2003Nii/Hay:65 |
| dimethyl-ether | aCOC (angle) | substitution | 111.2000 | 111.6500 | 0.4500 | 2003Nii/Hay:65 |
| dimethyl-ether | aHCO (angle) | substitution | 107.1200 | 107.3171 | 0.1971 | 2003Nii/Hay:65 |
| dimethyl-ether | aHCO (angle) | substitution | 111.0100 | 111.4951 | 0.4851 | 2003Nii/Hay:65 |
| dimethyl-ether | aHCH (angle) | substitution | 109.2100 | 109.0089 | -0.2011 | 2003Nii/Hay:65 |
| dimethyl-ether | aHCH (angle) | substitution | 108.0300 | 108.4599 | 0.4299 | 2003Nii/Hay:65 |
| allene | rCC (distance) | not stated | 1.3080 | 1.3014 | -0.0066 | 1966Herzberg |
| allene | rCH (distance) | not stated | 1.0870 | 1.0870 | -0.0000 | 1966Herzberg |
| allene | aHCH (angle) | not stated | 118.2000 | 117.7104 | -0.4896 | 1966Herzberg |
| allene | aHCC (angle) | not stated | 120.9000 | 121.1719 | 0.2719 | 1966Herzberg |
| propyne | rCH (distance) | not stated | 1.0960 | 1.0949 | -0.0011 | 1973Dun/McK:232 |
| propyne | rCH (distance) | not stated | 1.0600 | 1.0629 | 0.0029 | 1973Dun/McK:232 |
| propyne | rCC (distance) | not stated | 1.4600 | 1.4502 | -0.0098 | 1973Dun/McK:232 |
| propyne | rCC (distance) | not stated | 1.2070 | 1.2040 | -0.0030 | 1973Dun/McK:232 |
| propyne | aHCH (angle) | not stated | 108.2800 | 108.0455 | -0.2345 | 1966Herzberg |
| propyne | aHCC (angle) | not stated | 110.6300 | 110.8615 | 0.2315 | 1973Dun/McK:232 |
| cyclopropane | rCC (distance) | equilibrium | 1.5010 | 1.5039 | 0.0029 | 1998Kuc |
| cyclopropane | rCH (distance) | equilibrium | 1.0830 | 1.0854 | 0.0024 | 1998Kuc |
| cyclopropane | aHCH (angle) | equilibrium | 114.5000 | 114.5292 | 0.0292 | 1998Kuc |
| cyclopropane | aCCC (angle) | not stated | 60.0000 | 60.0001 | 0.0001 | 1998Kuc |
| cyclopropane | aHCC (angle) | not stated | 117.9000 | 117.9246 | 0.0246 | 1998Kuc |

### water, r2scan-3c

| Mode | Fundamental (cm-1) | Grade | Harmonic (cm-1) | In fit |
|---|---|---|---|---|
| 1 | 3657 | A | 3818.6 | yes |
| 2 | 1595 | A | 1652.4 | yes |
| 3 | 3756 | A | 3936.8 | yes |

### ammonia, r2scan-3c

| Mode | Fundamental (cm-1) | Grade | Harmonic (cm-1) | In fit |
|---|---|---|---|---|
| 1 | 3337 | A | 3472.2 | yes |
| 2 | 950 | C | 1069.2 | yes |
| 3 | 3444 | A | 3610.4 | yes |
| 4 | 1627 | A | 1669.6 | yes |

### carbon-dioxide, r2scan-3c

| Mode | Fundamental (cm-1) | Grade | Harmonic (cm-1) | In fit |
|---|---|---|---|---|
| 1 | 1333 | C | 1356.8 | yes |
| 2 | 667 | A | 689.8 | yes |
| 3 | 2349 | A | 2432.5 | yes |

### hydrogen-cyanide, r2scan-3c

| Mode | Fundamental (cm-1) | Grade | Harmonic (cm-1) | In fit |
|---|---|---|---|---|
| 1 | 3311 | A | 3441.1 | yes |
| 2 | 712 | A | 755.3 | yes |
| 3 | 2097 | A | 2186.8 | yes |

### formaldehyde, r2scan-3c

| Mode | Fundamental (cm-1) | Grade | Harmonic (cm-1) | In fit |
|---|---|---|---|---|
| 1 | 2783 | A | 2855.2 | yes |
| 2 | 1746 | A | 1811.1 | yes |
| 3 | 1500 | A | 1530.3 | yes |
| 4 | 2843 | A | 2908.1 | yes |
| 5 | 1249 | A | 1263.5 | yes |
| 6 | 1167 | A | 1188.6 | yes |

### methane, r2scan-3c

| Mode | Fundamental (cm-1) | Grade | Harmonic (cm-1) | In fit |
|---|---|---|---|---|
| 1 | 2917 | A | 3016.4 | yes |
| 2 | 1534 | A | 1555.2 | yes |
| 3 | 3019 | A | 3148.2 | yes |
| 4 | 1306 | C | 1331.7 | yes |

### carbon-tetrafluoride, r2scan-3c

| Mode | Fundamental (cm-1) | Grade | Harmonic (cm-1) | In fit |
|---|---|---|---|---|
| 1 | 909 | B | 899.1 | yes |
| 2 | 435 | B | 422.5 | yes |
| 3 | 1281 | D | 1232.4 | no (grade D) |
| 4 | 632 | B | 620.0 | yes |

### fluoromethane, r2scan-3c

| Mode | Fundamental (cm-1) | Grade | Harmonic (cm-1) | In fit |
|---|---|---|---|---|
| 1 | 2930 | E | 3004.7 | no (grade E) |
| 2 | 1464 | A | 1483.2 | yes |
| 3 | 1049 | A | 1056.5 | yes |
| 4 | 3006 | A | 3102.0 | yes |
| 5 | 1467 | A | 1484.6 | yes |
| 6 | 1182 | A | 1192.5 | yes |

### chloromethane, r2scan-3c

| Mode | Fundamental (cm-1) | Grade | Harmonic (cm-1) | In fit |
|---|---|---|---|---|
| 1 | 2937 | E | 3051.4 | no (grade E) |
| 2 | 1355 | A | 1383.8 | yes |
| 3 | 732 | A | 703.0 | yes |
| 4 | 3039 | B | 3165.8 | yes |
| 5 | 1452 | A | 1475.5 | yes |
| 6 | 1017 | A | 1037.8 | yes |

### formic-acid, r2scan-3c

| Mode | Fundamental (cm-1) | Grade | Harmonic (cm-1) | In fit |
|---|---|---|---|---|
| 1 | 3570 | D | 3724.6 | no (grade D) |
| 2 | 2943 | C | 3029.4 | yes |
| 3 | 1770 | C | 1810.1 | yes |
| 4 | 1387 | C | 1399.8 | yes |
| 5 | 1229 | C | 1305.0 | yes |
| 6 | 1105 | C | 1111.6 | yes |
| 7 | 625 | C | 630.5 | yes |
| 8 | 1033 | C | 1040.0 | yes |
| 9 | 638 | C | 686.7 | yes |

### methanol, r2scan-3c

| Mode | Fundamental (cm-1) | Grade | Harmonic (cm-1) | In fit |
|---|---|---|---|---|
| 1 | 3681 | A | 3844.7 | yes |
| 2 | 3000 | C | 3106.6 | yes |
| 3 | 2844 | A | 2968.7 | yes |
| 4 | 1477 | B | 1488.3 | yes |
| 5 | 1455 | A | 1476.2 | yes |
| 6 | 1345 | B | 1378.4 | yes |
| 7 | 1060 | D | 1085.5 | no (grade D) |
| 8 | 1033 | A | 1031.9 | yes |
| 9 | 2960 | C | 3029.9 | yes |
| 10 | 1477 | B | 1505.0 | yes |
| 11 | 1165 | C | 1171.9 | no (condensed-phase value) |
| 12 | 295 | - | 319.2 | no (no grade) |

### methylamine, r2scan-3c

| Mode | Fundamental (cm-1) | Grade | Harmonic (cm-1) | In fit |
|---|---|---|---|---|
| 1 | 3361 | B | 3500.0 | yes |
| 2 | 2961 | B | 3048.9 | yes |
| 3 | 2820 | B | 2950.7 | yes |
| 4 | 1623 | B | 1659.0 | yes |
| 5 | 1473 | B | 1492.2 | yes |
| 6 | 1430 | B | 1453.5 | yes |
| 7 | 1130 | A | 1041.8 | yes |
| 8 | 1044 | A | 983.2 | yes |
| 9 | 780 | A | 848.6 | yes |
| 10 | 3427 | C | 3588.4 | yes |
| 11 | 2985 | C | 3092.2 | yes |
| 12 | 1485 | D | 1513.8 | no (grade D) |
| 13 | 1419 | D | 1350.9 | no (grade D) |
| 14 | 1195 | D | 1175.4 | no (grade D) |
| 15 | 268 | B | 304.4 | yes |

### acetylene, r2scan-3c

| Mode | Fundamental (cm-1) | Grade | Harmonic (cm-1) | In fit |
|---|---|---|---|---|
| 1 | 3374 | C | 3529.6 | yes |
| 2 | 1974 | C | 2072.2 | yes |
| 3 | 3289 | B | 3428.6 | yes |
| 4 | 612 | C | 612.9 | yes |
| 5 | 730 | A | 763.3 | yes |

### ethylene, r2scan-3c

| Mode | Fundamental (cm-1) | Grade | Harmonic (cm-1) | In fit |
|---|---|---|---|---|
| 1 | 3026 | B | 3135.8 | yes |
| 2 | 1623 | D | 1689.1 | no (grade D) |
| 3 | 1342 | B | 1385.9 | yes |
| 4 | 1023 | E | 1072.4 | no (grade E) |
| 5 | 3103 | B | 3202.5 | yes |
| 6 | 1236 | C | 1250.2 | no (condensed-phase value) |
| 7 | 949 | A | 974.2 | yes |
| 8 | 943 | C | 971.6 | no (condensed-phase value) |
| 9 | 3106 | B | 3229.9 | yes |
| 10 | 826 | A | 839.4 | yes |
| 11 | 2989 | A | 3122.5 | yes |
| 12 | 1444 | B | 1468.6 | yes |

### acetonitrile, r2scan-3c

| Mode | Fundamental (cm-1) | Grade | Harmonic (cm-1) | In fit |
|---|---|---|---|---|
| 1 | 2954 | A | 3035.5 | yes |
| 2 | 2267 | A | 2347.9 | yes |
| 3 | 1385 | C | 1399.9 | no (comment OC) |
| 4 | 920 | A | 938.6 | yes |
| 5 | 3009 | A | 3123.9 | yes |
| 6 | 1448 | D | 1463.8 | no (grade D) |
| 7 | 1041 | A | 1055.3 | yes |
| 8 | 362 | B | 389.5 | yes |

### ethylene-oxide, r2scan-3c

| Mode | Fundamental (cm-1) | Grade | Harmonic (cm-1) | In fit |
|---|---|---|---|---|
| 1 | 3006 | C | 3068.0 | yes |
| 2 | 1498 | B | 1535.3 | yes |
| 3 | 1271 | B | 1181.7 | yes |
| 4 | 1120 | D | 1143.5 | no (grade D) |
| 5 | 877 | B | 897.5 | yes |
| 6 | 3063 | D | 3154.1 | no (grade D) |
| 7 | 1300 | E | 1303.3 | no (grade E) |
| 8 | 860 | E | 855.0 | no (grade E) |
| 9 | 3006 | C | 3073.7 | yes |
| 10 | 1472 | B | 1501.8 | yes |
| 11 | 1151 | D | 1171.8 | no (grade D) |
| 12 | 892 | D | 1050.2 | no (grade D) |
| 13 | 3065 | B | 3169.7 | yes |
| 14 | 1142 | D | 1147.0 | no (grade D) |
| 15 | 822 | B | 823.6 | yes |

### acetaldehyde, r2scan-3c

| Mode | Fundamental (cm-1) | Grade | Harmonic (cm-1) | In fit |
|---|---|---|---|---|
| 1 | 3005 | C | 3144.9 | yes |
| 2 | 2917 | D | 3010.5 | no (grade D) |
| 3 | 2822 | C | 2843.3 | yes |
| 4 | 1743 | C | 1802.0 | yes |
| 5 | 1441 | C | 1460.0 | yes |
| 6 | 1400 | C | 1418.8 | yes |
| 7 | 1352 | C | 1364.2 | yes |
| 8 | 1113 | C | 1133.0 | yes |
| 9 | 919 | C | 1130.0 | yes |
| 10 | 509 | C | 517.3 | yes |
| 11 | 2967 | C | 3083.0 | yes |
| 12 | 1420 | C | 1450.5 | yes |
| 13 | 867 | C | 886.7 | yes |
| 14 | 763 | C | 763.9 | yes |
| 15 | 150 | C | 150.4 | yes |

### ethane, r2scan-3c

| Mode | Fundamental (cm-1) | Grade | Harmonic (cm-1) | In fit |
|---|---|---|---|---|
| 1 | 2954 | B | 3018.0 | yes |
| 2 | 1388 | B | 1419.6 | yes |
| 3 | 995 | A | 1009.6 | yes |
| 4 | 289 | B | 311.2 | yes |
| 5 | 2896 | B | 3016.2 | yes |
| 6 | 1379 | A | 1398.6 | yes |
| 7 | 2969 | A | 3084.5 | yes |
| 8 | 1468 | A | 1497.3 | yes |
| 9 | 1190 | E | 1221.0 | no (grade E) |
| 10 | 2985 | A | 3109.3 | yes |
| 11 | 1469 | C | 1499.2 | yes |
| 12 | 822 | A | 829.5 | yes |

### dimethyl-ether, r2scan-3c

| Mode | Fundamental (cm-1) | Grade | Harmonic (cm-1) | In fit |
|---|---|---|---|---|
| 1 | 2996 | B | 3106.3 | yes |
| 2 | 2817 | B | 2939.7 | yes |
| 3 | 1464 | D | 1482.3 | no (grade D) |
| 4 | 1452 | D | 1453.1 | no (grade D) |
| 5 | 1244 | B | 1268.3 | yes |
| 6 | 928 | B | 940.3 | yes |
| 7 | 418 | C | 421.9 | yes |
| 8 | 2952 | C | 3004.3 | no (condensed-phase value) |
| 9 | 1464 | D | 1482.6 | no (grade D) |
| 10 | 1150 | C | 1160.2 | no (condensed-phase value) |
| 11 | 203 | E | 219.5 | no (grade E) |
| 12 | 2996 | B | 3108.0 | yes |
| 13 | 2817 | B | 2951.5 | yes |
| 14 | 1464 | D | 1490.2 | no (grade D) |
| 15 | 1452 | D | 1471.9 | no (grade D) |
| 16 | 1227 | C | 1193.0 | no (condensed-phase value) |
| 17 | 1102 | B | 1111.9 | yes |
| 18 | 2925 | B | 2998.2 | yes |
| 19 | 1464 | D | 1510.5 | no (grade D) |
| 20 | 1179 | B | 1172.8 | yes |
| 21 | 242 | C | 259.5 | yes |

### allene, r2scan-3c

| Mode | Fundamental (cm-1) | Grade | Harmonic (cm-1) | In fit |
|---|---|---|---|---|
| 1 | 3015 | A | 3125.6 | yes |
| 2 | 1443 | A | 1473.3 | yes |
| 3 | 1073 | A | 1118.9 | yes |
| 4 | 865 | C | 889.7 | yes |
| 5 | 3007 | A | 3121.5 | yes |
| 6 | 1957 | C | 2055.6 | yes |
| 7 | 1398 | C | 1416.0 | yes |
| 8 | 3086 | A | 3203.2 | yes |
| 9 | 999 | A | 1014.8 | yes |
| 10 | 841 | A | 844.5 | yes |
| 11 | 355 | A | 406.3 | yes |

### propyne, r2scan-3c

| Mode | Fundamental (cm-1) | Grade | Harmonic (cm-1) | In fit |
|---|---|---|---|---|
| 1 | 3334 | C | 3485.5 | yes |
| 2 | 2918 | E | 3017.0 | no (grade E) |
| 3 | 2142 | A | 2228.1 | yes |
| 4 | 1382 | D | 1405.7 | no (grade D) |
| 5 | 931 | C | 962.5 | yes |
| 6 | 3008 | A | 3095.5 | yes |
| 7 | 1452 | B | 1468.0 | yes |
| 8 | 1053 | A | 1051.1 | yes |
| 9 | 633 | C | 629.3 | yes |
| 10 | 328 | C | 363.6 | yes |

### cyclopropane, r2scan-3c

| Mode | Fundamental (cm-1) | Grade | Harmonic (cm-1) | In fit |
|---|---|---|---|---|
| 1 | 3038 | C | 3128.2 | yes |
| 2 | 1479 | D | 1518.6 | no (grade D) |
| 3 | 1188 | C | 1221.0 | yes |
| 4 | 1126 | D | 1155.2 | no (grade D) |
| 5 | 1070 | D | 1077.2 | no (grade D) |
| 6 | 3103 | C | 3227.4 | yes |
| 7 | 854 | C | 873.3 | yes |
| 8 | 3025 | C | 3122.9 | yes |
| 9 | 1438 | C | 1473.3 | yes |
| 10 | 1029 | C | 1047.3 | yes |
| 11 | 866 | C | 912.6 | yes |
| 12 | 3082 | C | 3206.7 | yes |
| 13 | 1188 | C | 1224.9 | yes |
| 14 | 739 | C | 750.3 | yes |

### Dipole moments by molecule, wb97x-3c (debye)

| Molecule | Reference | Workbench | Deviation | Source |
|---|---|---|---|---|
| water | 1.857 | 2.018 | 0.161 | 1991Sho/Ebe:5875-5882 |
| ammonia | 1.476 | 1.673 | 0.197 | 1970Shi:3572-3576 |
| carbon-dioxide | 0.000 | 0.000 | 0.000 | NSRDS-NBS10 |
| hydrogen-cyanide | 2.980 | 3.204 | 0.224 | NSRDS-NBS10 |
| formaldehyde | 2.332 | 2.604 | 0.272 | 2003The/Cal:8910-8915 |
| methane | 0.000 | 0.000 | 0.000 | NSRDS-NBS10 |
| carbon-tetrafluoride | 0.000 | 0.000 | 0.000 | NSRDS-NBS10 |
| fluoromethane | 1.847 | 2.005 | 0.158 | 1974Hel/Hel(II/6) |
| chloromethane | 1.870 | 1.979 | 0.109 | NSRDS-NBS10 |
| formic-acid | 1.410 | 1.617 | 0.207 | 1984Gra/Gub |
| methanol | 1.672 | 1.801 | 0.129 | 1981Sas/Lee:228-230 |
| methylamine | 1.310 | 1.418 | 0.108 | NSRDS-NBS10 |
| acetylene | 0.000 | 0.000 | 0.000 | NSRDS-NBS10 |
| ethylene | 0.000 | 0.000 | 0.000 | NSRDS-NBS10 |
| acetonitrile | 3.919 | 4.212 | 0.293 | 1974Hel/Hel(II/6) |
| ethylene-oxide | 1.890 | 2.091 | 0.201 | NSRDS-NBS10 |
| acetaldehyde | 2.750 | 3.050 | 0.300 | 1978Tur/Cox:533-559 |
| ethane | 0.000 | 0.000 | 0.000 | NSRDS-NBS10 |
| dimethyl-ether | 1.302 | 1.422 | 0.120 | 1963BLu/Kas:2753-2760 |
| allene | 0.000 | 0.000 | 0.000 | NSRDS-NBS10 |
| propyne | 0.780 | 0.847 | 0.067 | NSRDS-NBS10 |
| cyclopropane | 0.000 | 0.000 | 0.000 | NSRDS-NBS10 |

### Geometry by molecule, wb97x-3c (Å or degrees)

| Molecule | Coordinate | Structure type | Reference | Workbench | Deviation | Source |
|---|---|---|---|---|---|---|
| water | rOH (distance) | equilibrium | 0.9580 | 0.9577 | -0.0003 | 1979Hoy/Bun:1 |
| water | aHOH (angle) | equilibrium | 104.4776 | 105.6725 | 1.1949 | 1979Hoy/Bun:1 |
| ammonia | rNH (distance) | not stated | 1.0120 | 1.0096 | -0.0024 | 1966Herzberg |
| ammonia | aHNH (angle) | not stated | 106.6700 | 107.6324 | 0.9624 | 1966Herzberg |
| carbon-dioxide | rCO (distance) | not stated | 1.1620 | 1.1559 | -0.0061 | 1966Herzberg |
| carbon-dioxide | aOCO (angle) | not stated | 180.0000 | 180.0000 | 0.0000 | 1966Herzberg |
| hydrogen-cyanide | rCH (distance) | not stated | 1.0640 | 1.0687 | 0.0047 | 1966Herzberg |
| hydrogen-cyanide | rCN (distance) | not stated | 1.1560 | 1.1460 | -0.0100 | 1966Herzberg |
| hydrogen-cyanide | aHCN (angle) | not stated | 180.0000 | 180.0000 | 0.0000 | 1966Herzberg |
| formaldehyde | rCH (distance) | not stated | 1.1110 | 1.1020 | -0.0090 | Gurvich |
| formaldehyde | rCO (distance) | not stated | 1.2050 | 1.1967 | -0.0083 | Gurvich |
| formaldehyde | aHCH (angle) | not stated | 116.1330 | 116.7588 | 0.6258 | Gurvich |
| formaldehyde | aHCO (angle) | not stated | 121.9000 | 121.6210 | -0.2790 | Gurvich |
| methane | rCH (distance) | equilibrium | 1.0870 | 1.0868 | -0.0002 | 1979Hir:213 |
| methane | aHCH (angle) | not stated | 109.4710 | 109.4712 | 0.0002 | 1974sve/kov |
| carbon-tetrafluoride | rCF (distance) | not stated | 1.3150 | 1.3165 | 0.0015 | 1998Kuc |
| carbon-tetrafluoride | aFCF (angle) | not stated | 109.4712 | 109.4712 | 0.0000 |  |
| fluoromethane | rCH (distance) | not stated | 1.0870 | 1.0875 | 0.0005 | 1999Dem/Bre:129 |
| fluoromethane | rCF (distance) | not stated | 1.3830 | 1.3809 | -0.0021 | 1999Dem/Bre:129 |
| fluoromethane | aHCH (angle) | not stated | 110.2000 | 110.2255 | 0.0255 | 1999Dem/Bre:129 |
| fluoromethane | aHCF (angle) | not stated | 108.7300 | 108.7054 | -0.0246 | 1999Dem/Bre:129 |
| chloromethane | rCCl (distance) | not stated | 1.7850 | 1.7787 | -0.0063 | 1973Dun/McK:232 |
| chloromethane | rCH (distance) | not stated | 1.0900 | 1.0837 | -0.0063 | 1973Dun/McK:232 |
| chloromethane | aHCCl (angle) | not stated | 108.1600 | 108.4783 | 0.3183 | 1973Dun/McK:232 |
| chloromethane | aHCH (angle) | not stated | 110.7500 | 110.4450 | -0.3050 | 1973Dun/McK:232 |
| formic-acid | rCO (distance) | not stated | 1.2020 | 1.1933 | -0.0087 | 1966Herzberg |
| formic-acid | rCO (distance) | not stated | 1.3430 | 1.3316 | -0.0114 | 1966Herzberg |
| formic-acid | rCH (distance) | not stated | 1.0970 | 1.0938 | -0.0032 | 1966Herzberg |
| formic-acid | rOH (distance) | not stated | 0.9720 | 0.9657 | -0.0063 | 1966Herzberg |
| formic-acid | aOCO (angle) | not stated | 124.9000 | 124.6619 | -0.2381 | 1966Herzberg |
| formic-acid | aHCO (angle) | not stated | 124.1000 | 124.9189 | 0.8189 | 1966Herzberg |
| formic-acid | aHOC (angle) | not stated | 106.3000 | 108.1293 | 1.8293 | 1966Herzberg |
| methanol | rOH (distance) | not stated | 0.9560 | 0.9564 | 0.0004 | 1955Ven/Gor:1200 |
| methanol | rCO (distance) | not stated | 1.4270 | 1.4080 | -0.0190 | 1955Ven/Gor:1200 |
| methanol | rCH (distance) | not stated | 1.0960 | 1.0867 | -0.0093 | 1955Ven/Gor:1200 |
| methanol | aHCH (angle) | not stated | 109.0300 | 108.3129 | -0.7171 | 1955Ven/Gor:1200 |
| methanol | aHOC (angle) | not stated | 108.8700 | 109.4448 | 0.5748 | 1955Ven/Gor:1200 |
| methanol | dHCOH (dihedral) | not stated | 180.0000 | -180.0000 | 0.0000 | 1955Ven/Gor:1200 |
| acetylene | rCH (distance) | mass-dependent | 1.0630 | 1.0653 | 0.0023 | 1998Kuc |
| acetylene | rCC (distance) | mass-dependent | 1.2030 | 1.1976 | -0.0054 | 1998Kuc |
| acetylene | aHCC (angle) | not stated | 180.0000 | 180.0000 | 0.0000 | 1966Herzberg |
| ethylene | rCC (distance) | not stated | 1.3390 | 1.3215 | -0.0175 | 1966Herzberg |
| ethylene | rCH (distance) | not stated | 1.0860 | 1.0827 | -0.0033 | 1966Herzberg |
| ethylene | aHCH (angle) | not stated | 117.6000 | 116.9201 | -0.6799 | 1966Herzberg |
| ethylene | aHCC (angle) | not stated | 121.2000 | 121.5427 | 0.3427 | 1966Herzberg |
| acetonitrile | rCN (distance) | not stated | 1.1570 | 1.1485 | -0.0085 | 1966Herzberg |
| acetonitrile | rCC (distance) | not stated | 1.4580 | 1.4533 | -0.0047 | 1966Herzberg |
| acetonitrile | rCH (distance) | not stated | 1.1040 | 1.0866 | -0.0174 | 1966Herzberg |
| acetonitrile | aHCH (angle) | not stated | 109.5000 | 109.1608 | -0.3392 | 1966Herzberg |
| acetonitrile | aHCC (angle) | not stated | 109.4400 | 109.7852 | 0.3452 | 1966Herzberg |
| ethylene-oxide | rCC (distance) | not stated | 1.4590 | 1.4539 | -0.0051 | 1995Kuchitsu(II/23) |
| ethylene-oxide | rCO (distance) | not stated | 1.4250 | 1.4116 | -0.0134 | 1995Kuchitsu(II/23) |
| ethylene-oxide | rCH (distance) | not stated | 1.0840 | 1.0840 | -0.0000 | 1995Kuchitsu(II/23) |
| ethylene-oxide | aCOC (angle) | not stated | 61.5940 | 61.9890 | 0.3950 | 1995Kuchitsu(II/23) |
| ethylene-oxide | aHCH (angle) | not stated | 116.7500 | 115.7259 | -1.0241 | 1995Kuchitsu(II/23) |
| ethylene-oxide | aHCC (angle) | not stated | 119.0780 | 119.5358 | 0.4578 | 1995Kuchitsu(II/23) |
| ethylene-oxide | aHCO (angle) | not stated | 114.7040 | 115.1737 | 0.4697 | 1995Kuchitsu(II/23) |
| ethylene-oxide | dHCCO (dihedral) | not stated | 103.0170 | -103.2947 | 153.6883 | 1995Kuchitsu(II/23) |
| ethylene-oxide | aCCO (angle) | not stated | 59.2000 | 59.0055 | -0.1945 | 1995Kuchitsu(II/23) |
| ethane | rCC (distance) | not stated | 1.5360 | 1.5157 | -0.0203 | 1966Herzberg |
| ethane | rCH (distance) | not stated | 1.0910 | 1.0896 | -0.0014 | 1966Herzberg |
| ethane | aHCH (angle) | not stated | 108.0000 | 107.5347 | -0.4653 | 1966Herzberg |
| ethane | aHCC (angle) | not stated | 110.9100 | 111.3442 | 0.4342 | 1966Herzberg |
| dimethyl-ether | rCO (distance) | substitution | 1.4110 | 1.3978 | -0.0132 | 2003Nii/Hay:65 |
| dimethyl-ether | rCH (distance) | substitution | 1.0850 | 1.0869 | 0.0019 | 2003Nii/Hay:65 |
| dimethyl-ether | rCH (distance) | substitution | 1.0990 | 1.0948 | -0.0042 | 2003Nii/Hay:65 |
| dimethyl-ether | aCOC (angle) | substitution | 111.2000 | 112.7436 | 1.5436 | 2003Nii/Hay:65 |
| dimethyl-ether | aHCO (angle) | substitution | 107.1200 | 107.7370 | 0.6170 | 2003Nii/Hay:65 |
| dimethyl-ether | aHCO (angle) | substitution | 111.0100 | 111.3380 | 0.3280 | 2003Nii/Hay:65 |
| dimethyl-ether | aHCH (angle) | substitution | 109.2100 | 108.9127 | -0.2973 | 2003Nii/Hay:65 |
| dimethyl-ether | aHCH (angle) | substitution | 108.0300 | 108.5464 | 0.5164 | 2003Nii/Hay:65 |
| allene | rCC (distance) | not stated | 1.3080 | 1.2997 | -0.0083 | 1966Herzberg |
| allene | rCH (distance) | not stated | 1.0870 | 1.0818 | -0.0052 | 1966Herzberg |
| allene | aHCH (angle) | not stated | 118.2000 | 118.4079 | 0.2079 | 1966Herzberg |
| allene | aHCC (angle) | not stated | 120.9000 | 120.7953 | -0.1047 | 1966Herzberg |
| propyne | rCH (distance) | not stated | 1.0960 | 1.0879 | -0.0081 | 1973Dun/McK:232 |
| propyne | rCH (distance) | not stated | 1.0600 | 1.0641 | 0.0041 | 1973Dun/McK:232 |
| propyne | rCC (distance) | not stated | 1.4600 | 1.4552 | -0.0048 | 1973Dun/McK:232 |
| propyne | rCC (distance) | not stated | 1.2070 | 1.1992 | -0.0078 | 1973Dun/McK:232 |
| propyne | aHCH (angle) | not stated | 108.2800 | 108.3708 | 0.0908 | 1966Herzberg |
| propyne | aHCC (angle) | not stated | 110.6300 | 110.5503 | -0.0797 | 1973Dun/McK:232 |
| cyclopropane | rCC (distance) | equilibrium | 1.5010 | 1.4929 | -0.0081 | 1998Kuc |
| cyclopropane | rCH (distance) | equilibrium | 1.0830 | 1.0808 | -0.0022 | 1998Kuc |
| cyclopropane | aHCH (angle) | equilibrium | 114.5000 | 114.4159 | -0.0841 | 1998Kuc |
| cyclopropane | aCCC (angle) | not stated | 60.0000 | 60.0000 | -0.0000 | 1998Kuc |
| cyclopropane | aHCC (angle) | not stated | 117.9000 | 117.9716 | 0.0716 | 1998Kuc |

### water, wb97x-3c

| Mode | Fundamental (cm-1) | Grade | Harmonic (cm-1) | In fit |
|---|---|---|---|---|
| 1 | 3657 | A | 3943.9 | yes |
| 2 | 1595 | A | 1639.0 | yes |
| 3 | 3756 | A | 4054.7 | yes |

### ammonia, wb97x-3c

| Mode | Fundamental (cm-1) | Grade | Harmonic (cm-1) | In fit |
|---|---|---|---|---|
| 1 | 3337 | A | 3589.0 | yes |
| 2 | 950 | C | 1034.5 | yes |
| 3 | 3444 | A | 3727.3 | yes |
| 4 | 1627 | A | 1689.4 | yes |

### carbon-dioxide, wb97x-3c

| Mode | Fundamental (cm-1) | Grade | Harmonic (cm-1) | In fit |
|---|---|---|---|---|
| 1 | 1333 | C | 1433.9 | yes |
| 2 | 667 | A | 687.8 | yes |
| 3 | 2349 | A | 2512.4 | yes |

### hydrogen-cyanide, wb97x-3c

| Mode | Fundamental (cm-1) | Grade | Harmonic (cm-1) | In fit |
|---|---|---|---|---|
| 1 | 3311 | A | 3510.1 | yes |
| 2 | 712 | A | 754.1 | yes |
| 3 | 2097 | A | 2280.4 | yes |

### formaldehyde, wb97x-3c

| Mode | Fundamental (cm-1) | Grade | Harmonic (cm-1) | In fit |
|---|---|---|---|---|
| 1 | 2783 | A | 3004.0 | yes |
| 2 | 1746 | A | 1893.9 | yes |
| 3 | 1500 | A | 1554.8 | yes |
| 4 | 2843 | A | 3088.7 | yes |
| 5 | 1249 | A | 1290.1 | yes |
| 6 | 1167 | A | 1218.3 | yes |

### methane, wb97x-3c

| Mode | Fundamental (cm-1) | Grade | Harmonic (cm-1) | In fit |
|---|---|---|---|---|
| 1 | 2917 | A | 3105.7 | yes |
| 2 | 1534 | A | 1589.3 | yes |
| 3 | 3019 | A | 3244.7 | yes |
| 4 | 1306 | C | 1360.7 | yes |

### carbon-tetrafluoride, wb97x-3c

| Mode | Fundamental (cm-1) | Grade | Harmonic (cm-1) | In fit |
|---|---|---|---|---|
| 1 | 909 | B | 932.3 | yes |
| 2 | 435 | B | 441.8 | yes |
| 3 | 1281 | D | 1302.2 | no (grade D) |
| 4 | 632 | B | 642.4 | yes |

### fluoromethane, wb97x-3c

| Mode | Fundamental (cm-1) | Grade | Harmonic (cm-1) | In fit |
|---|---|---|---|---|
| 1 | 2930 | E | 3122.4 | no (grade E) |
| 2 | 1464 | A | 1513.2 | yes |
| 3 | 1049 | A | 1094.0 | yes |
| 4 | 3006 | A | 3232.7 | yes |
| 5 | 1467 | A | 1525.1 | yes |
| 6 | 1182 | A | 1219.8 | yes |

### chloromethane, wb97x-3c

| Mode | Fundamental (cm-1) | Grade | Harmonic (cm-1) | In fit |
|---|---|---|---|---|
| 1 | 2937 | E | 3152.3 | no (grade E) |
| 2 | 1355 | A | 1413.0 | yes |
| 3 | 732 | A | 773.2 | yes |
| 4 | 3039 | B | 3274.9 | yes |
| 5 | 1452 | A | 1514.0 | yes |
| 6 | 1017 | A | 1053.5 | yes |

### formic-acid, wb97x-3c

| Mode | Fundamental (cm-1) | Grade | Harmonic (cm-1) | In fit |
|---|---|---|---|---|
| 1 | 3570 | D | 3863.8 | no (grade D) |
| 2 | 2943 | C | 3166.0 | yes |
| 3 | 1770 | C | 1898.6 | yes |
| 4 | 1387 | C | 1428.0 | yes |
| 5 | 1229 | C | 1335.5 | yes |
| 6 | 1105 | C | 1183.9 | yes |
| 7 | 625 | C | 649.5 | yes |
| 8 | 1033 | C | 1076.3 | yes |
| 9 | 638 | C | 678.6 | yes |

### methanol, wb97x-3c

| Mode | Fundamental (cm-1) | Grade | Harmonic (cm-1) | In fit |
|---|---|---|---|---|
| 1 | 3681 | A | 3981.5 | yes |
| 2 | 3000 | C | 3218.5 | yes |
| 3 | 2844 | A | 3083.8 | yes |
| 4 | 1477 | B | 1532.8 | yes |
| 5 | 1455 | A | 1512.0 | yes |
| 6 | 1345 | B | 1385.5 | yes |
| 7 | 1060 | D | 1124.4 | no (grade D) |
| 8 | 1033 | A | 1088.5 | yes |
| 9 | 2960 | C | 3159.6 | yes |
| 10 | 1477 | B | 1541.1 | yes |
| 11 | 1165 | C | 1203.8 | no (condensed-phase value) |
| 12 | 295 | - | 290.4 | no (no grade) |

### methylamine, wb97x-3c

| Mode | Fundamental (cm-1) | Grade | Harmonic (cm-1) | In fit |
|---|---|---|---|---|
| 1 | 3361 | B | 3621.1 | yes |
| 2 | 2961 | B | 3160.9 | yes |
| 3 | 2820 | B | 3069.4 | yes |
| 4 | 1623 | B | 1692.0 | yes |
| 5 | 1473 | B | 1532.5 | yes |
| 6 | 1430 | B | 1489.9 | yes |
| 7 | 1130 | A | 1116.9 | yes |
| 8 | 1044 | A | 994.5 | yes |
| 9 | 780 | A | 839.1 | yes |
| 10 | 3427 | C | 3707.7 | yes |
| 11 | 2985 | C | 3201.0 | yes |
| 12 | 1485 | D | 1547.5 | no (grade D) |
| 13 | 1419 | D | 1365.8 | no (grade D) |
| 14 | 1195 | D | 1194.1 | no (grade D) |
| 15 | 268 | B | 294.0 | yes |

### acetylene, wb97x-3c

| Mode | Fundamental (cm-1) | Grade | Harmonic (cm-1) | In fit |
|---|---|---|---|---|
| 1 | 3374 | C | 3574.8 | yes |
| 2 | 1974 | C | 2130.4 | yes |
| 3 | 3289 | B | 3470.0 | yes |
| 4 | 612 | C | 671.2 | yes |
| 5 | 730 | A | 772.4 | yes |

### ethylene, wb97x-3c

| Mode | Fundamental (cm-1) | Grade | Harmonic (cm-1) | In fit |
|---|---|---|---|---|
| 1 | 3026 | B | 3222.5 | yes |
| 2 | 1623 | D | 1745.9 | no (grade D) |
| 3 | 1342 | B | 1402.0 | yes |
| 4 | 1023 | E | 1072.9 | no (grade E) |
| 5 | 3103 | B | 3295.9 | yes |
| 6 | 1236 | C | 1260.9 | no (condensed-phase value) |
| 7 | 949 | A | 998.3 | yes |
| 8 | 943 | C | 987.5 | no (condensed-phase value) |
| 9 | 3106 | B | 3318.5 | yes |
| 10 | 826 | A | 844.5 | yes |
| 11 | 2989 | A | 3203.4 | yes |
| 12 | 1444 | B | 1491.5 | yes |

### acetonitrile, wb97x-3c

| Mode | Fundamental (cm-1) | Grade | Harmonic (cm-1) | In fit |
|---|---|---|---|---|
| 1 | 2954 | A | 3138.8 | yes |
| 2 | 2267 | A | 2452.5 | yes |
| 3 | 1385 | C | 1440.0 | no (comment OC) |
| 4 | 920 | A | 959.2 | yes |
| 5 | 3009 | A | 3245.3 | yes |
| 6 | 1448 | D | 1506.8 | no (grade D) |
| 7 | 1041 | A | 1083.0 | yes |
| 8 | 362 | B | 378.9 | yes |

### ethylene-oxide, wb97x-3c

| Mode | Fundamental (cm-1) | Grade | Harmonic (cm-1) | In fit |
|---|---|---|---|---|
| 1 | 3006 | C | 3168.4 | yes |
| 2 | 1498 | B | 1585.3 | yes |
| 3 | 1271 | B | 1203.0 | yes |
| 4 | 1120 | D | 1189.5 | no (grade D) |
| 5 | 877 | B | 949.1 | yes |
| 6 | 3063 | D | 3268.4 | no (grade D) |
| 7 | 1300 | E | 1358.5 | no (grade E) |
| 8 | 860 | E | 922.6 | no (grade E) |
| 9 | 3006 | C | 3177.4 | yes |
| 10 | 1472 | B | 1529.1 | yes |
| 11 | 1151 | D | 1197.5 | no (grade D) |
| 12 | 892 | D | 1073.4 | no (grade D) |
| 13 | 3065 | B | 3280.0 | yes |
| 14 | 1142 | D | 1195.0 | no (grade D) |
| 15 | 822 | B | 840.0 | yes |

### acetaldehyde, wb97x-3c

| Mode | Fundamental (cm-1) | Grade | Harmonic (cm-1) | In fit |
|---|---|---|---|---|
| 1 | 3005 | C | 3244.1 | yes |
| 2 | 2917 | D | 3113.1 | no (grade D) |
| 3 | 2822 | C | 2999.6 | yes |
| 4 | 1743 | C | 1891.2 | yes |
| 5 | 1441 | C | 1502.2 | yes |
| 6 | 1400 | C | 1454.4 | yes |
| 7 | 1352 | C | 1413.4 | yes |
| 8 | 1113 | C | 1163.8 | yes |
| 9 | 919 | C | 1160.0 | yes |
| 10 | 509 | C | 524.3 | yes |
| 11 | 2967 | C | 3203.5 | yes |
| 12 | 1420 | C | 1493.4 | yes |
| 13 | 867 | C | 926.1 | yes |
| 14 | 763 | C | 794.0 | yes |
| 15 | 150 | C | 150.3 | yes |

### ethane, wb97x-3c

| Mode | Fundamental (cm-1) | Grade | Harmonic (cm-1) | In fit |
|---|---|---|---|---|
| 1 | 2954 | B | 3108.5 | yes |
| 2 | 1388 | B | 1463.1 | yes |
| 3 | 995 | A | 1049.3 | yes |
| 4 | 289 | B | 310.6 | yes |
| 5 | 2896 | B | 3104.3 | yes |
| 6 | 1379 | A | 1431.6 | yes |
| 7 | 2969 | A | 3183.0 | yes |
| 8 | 1468 | A | 1532.2 | yes |
| 9 | 1190 | E | 1243.2 | no (grade E) |
| 10 | 2985 | A | 3203.1 | yes |
| 11 | 1469 | C | 1532.3 | yes |
| 12 | 822 | A | 843.2 | yes |

### dimethyl-ether, wb97x-3c

| Mode | Fundamental (cm-1) | Grade | Harmonic (cm-1) | In fit |
|---|---|---|---|---|
| 1 | 2996 | B | 3213.7 | yes |
| 2 | 2817 | B | 3052.6 | yes |
| 3 | 1464 | D | 1521.6 | no (grade D) |
| 4 | 1452 | D | 1489.2 | no (grade D) |
| 5 | 1244 | B | 1296.8 | yes |
| 6 | 928 | B | 991.5 | yes |
| 7 | 418 | C | 423.7 | yes |
| 8 | 2952 | C | 3131.3 | no (condensed-phase value) |
| 9 | 1464 | D | 1526.0 | no (grade D) |
| 10 | 1150 | C | 1191.8 | no (condensed-phase value) |
| 11 | 203 | E | 203.9 | no (grade E) |
| 12 | 2996 | B | 3214.0 | yes |
| 13 | 2817 | B | 3061.7 | yes |
| 14 | 1464 | D | 1526.2 | no (grade D) |
| 15 | 1452 | D | 1516.6 | no (grade D) |
| 16 | 1227 | C | 1263.2 | no (condensed-phase value) |
| 17 | 1102 | B | 1158.0 | yes |
| 18 | 2925 | B | 3123.4 | yes |
| 19 | 1464 | D | 1545.0 | no (grade D) |
| 20 | 1179 | B | 1225.0 | yes |
| 21 | 242 | C | 247.0 | yes |

### allene, wb97x-3c

| Mode | Fundamental (cm-1) | Grade | Harmonic (cm-1) | In fit |
|---|---|---|---|---|
| 1 | 3015 | A | 3216.6 | yes |
| 2 | 1443 | A | 1509.3 | yes |
| 3 | 1073 | A | 1134.1 | yes |
| 4 | 865 | C | 889.9 | yes |
| 5 | 3007 | A | 3214.4 | yes |
| 6 | 1957 | C | 2107.3 | yes |
| 7 | 1398 | C | 1443.1 | yes |
| 8 | 3086 | A | 3313.8 | yes |
| 9 | 999 | A | 1033.5 | yes |
| 10 | 841 | A | 880.7 | yes |
| 11 | 355 | A | 371.9 | yes |

### propyne, wb97x-3c

| Mode | Fundamental (cm-1) | Grade | Harmonic (cm-1) | In fit |
|---|---|---|---|---|
| 1 | 3334 | C | 3527.7 | yes |
| 2 | 2918 | E | 3122.8 | no (grade E) |
| 3 | 2142 | A | 2296.1 | yes |
| 4 | 1382 | D | 1442.2 | no (grade D) |
| 5 | 931 | C | 968.0 | yes |
| 6 | 3008 | A | 3219.0 | yes |
| 7 | 1452 | B | 1511.4 | yes |
| 8 | 1053 | A | 1076.9 | yes |
| 9 | 633 | C | 682.4 | yes |
| 10 | 328 | C | 348.8 | yes |

### cyclopropane, wb97x-3c

| Mode | Fundamental (cm-1) | Grade | Harmonic (cm-1) | In fit |
|---|---|---|---|---|
| 1 | 3038 | C | 3216.6 | yes |
| 2 | 1479 | D | 1567.0 | no (grade D) |
| 3 | 1188 | C | 1235.5 | yes |
| 4 | 1126 | D | 1171.5 | no (grade D) |
| 5 | 1070 | D | 1110.2 | no (grade D) |
| 6 | 3103 | C | 3314.0 | yes |
| 7 | 854 | C | 876.6 | yes |
| 8 | 3025 | C | 3204.8 | yes |
| 9 | 1438 | C | 1495.8 | yes |
| 10 | 1029 | C | 1083.8 | yes |
| 11 | 866 | C | 935.1 | yes |
| 12 | 3082 | C | 3297.2 | yes |
| 13 | 1188 | C | 1252.0 | yes |
| 14 | 739 | C | 760.6 | yes |

### Dipole moments by molecule, b3lyp-d3bj (debye)

| Molecule | Reference | Workbench | Deviation | Source |
|---|---|---|---|---|
| water | 1.857 | 2.064 | 0.207 | 1991Sho/Ebe:5875-5882 |
| ammonia | 1.476 | 1.674 | 0.198 | 1970Shi:3572-3576 |
| carbon-dioxide | 0.000 | 0.000 | 0.000 | NSRDS-NBS10 |
| hydrogen-cyanide | 2.980 | 3.030 | 0.050 | NSRDS-NBS10 |
| formaldehyde | 2.332 | 2.330 | -0.002 | 2003The/Cal:8910-8915 |
| methane | 0.000 | 0.000 | 0.000 | NSRDS-NBS10 |
| carbon-tetrafluoride | 0.000 | 0.000 | 0.000 | NSRDS-NBS10 |
| fluoromethane | 1.847 | 1.869 | 0.022 | 1974Hel/Hel(II/6) |
| chloromethane | 1.870 | 1.949 | 0.079 | NSRDS-NBS10 |
| formic-acid | 1.410 | 1.525 | 0.115 | 1984Gra/Gub |
| methanol | 1.672 | 1.702 | 0.030 | 1981Sas/Lee:228-230 |
| methylamine | 1.310 | 1.347 | 0.037 | NSRDS-NBS10 |
| acetylene | 0.000 | 0.000 | 0.000 | NSRDS-NBS10 |
| ethylene | 0.000 | 0.000 | 0.000 | NSRDS-NBS10 |
| acetonitrile | 3.919 | 4.002 | 0.083 | 1974Hel/Hel(II/6) |
| ethylene-oxide | 1.890 | 1.930 | 0.040 | NSRDS-NBS10 |
| acetaldehyde | 2.750 | 2.809 | 0.059 | 1978Tur/Cox:533-559 |
| ethane | 0.000 | 0.000 | 0.000 | NSRDS-NBS10 |
| dimethyl-ether | 1.302 | 1.251 | -0.051 | 1963BLu/Kas:2753-2760 |
| allene | 0.000 | 0.000 | 0.000 | NSRDS-NBS10 |
| propyne | 0.780 | 0.821 | 0.041 | NSRDS-NBS10 |
| cyclopropane | 0.000 | 0.000 | 0.000 | NSRDS-NBS10 |

### Geometry by molecule, b3lyp-d3bj (Å or degrees)

| Molecule | Coordinate | Structure type | Reference | Workbench | Deviation | Source |
|---|---|---|---|---|---|---|
| water | rOH (distance) | equilibrium | 0.9580 | 0.9627 | 0.0047 | 1979Hoy/Bun:1 |
| water | aHOH (angle) | equilibrium | 104.4776 | 105.2446 | 0.7670 | 1979Hoy/Bun:1 |
| ammonia | rNH (distance) | not stated | 1.0120 | 1.0136 | 0.0016 | 1966Herzberg |
| ammonia | aHNH (angle) | not stated | 106.6700 | 107.3247 | 0.6547 | 1966Herzberg |
| carbon-dioxide | rCO (distance) | not stated | 1.1620 | 1.1597 | -0.0023 | 1966Herzberg |
| carbon-dioxide | aOCO (angle) | not stated | 180.0000 | 180.0000 | 0.0000 | 1966Herzberg |
| hydrogen-cyanide | rCH (distance) | not stated | 1.0640 | 1.0667 | 0.0027 | 1966Herzberg |
| hydrogen-cyanide | rCN (distance) | not stated | 1.1560 | 1.1461 | -0.0099 | 1966Herzberg |
| hydrogen-cyanide | aHCN (angle) | not stated | 180.0000 | 180.0000 | 0.0000 | 1966Herzberg |
| formaldehyde | rCH (distance) | not stated | 1.1110 | 1.1075 | -0.0035 | Gurvich |
| formaldehyde | rCO (distance) | not stated | 1.2050 | 1.1989 | -0.0061 | Gurvich |
| formaldehyde | aHCH (angle) | not stated | 116.1330 | 115.9069 | -0.2261 | Gurvich |
| formaldehyde | aHCO (angle) | not stated | 121.9000 | 122.0470 | 0.1470 | Gurvich |
| methane | rCH (distance) | equilibrium | 1.0870 | 1.0892 | 0.0022 | 1979Hir:213 |
| methane | aHCH (angle) | not stated | 109.4710 | 109.4712 | 0.0002 | 1974sve/kov |
| carbon-tetrafluoride | rCF (distance) | not stated | 1.3150 | 1.3259 | 0.0109 | 1998Kuc |
| carbon-tetrafluoride | aFCF (angle) | not stated | 109.4712 | 109.4712 | 0.0000 |  |
| fluoromethane | rCH (distance) | not stated | 1.0870 | 1.0909 | 0.0039 | 1999Dem/Bre:129 |
| fluoromethane | rCF (distance) | not stated | 1.3830 | 1.3893 | 0.0063 | 1999Dem/Bre:129 |
| fluoromethane | aHCH (angle) | not stated | 110.2000 | 110.1111 | -0.0889 | 1999Dem/Bre:129 |
| fluoromethane | aHCF (angle) | not stated | 108.7300 | 108.8239 | 0.0939 | 1999Dem/Bre:129 |
| chloromethane | rCCl (distance) | not stated | 1.7850 | 1.7942 | 0.0092 | 1973Dun/McK:232 |
| chloromethane | rCH (distance) | not stated | 1.0900 | 1.0858 | -0.0042 | 1973Dun/McK:232 |
| chloromethane | aHCCl (angle) | not stated | 108.1600 | 108.3532 | 0.1932 | 1973Dun/McK:232 |
| chloromethane | aHCH (angle) | not stated | 110.7500 | 110.5658 | -0.1842 | 1973Dun/McK:232 |
| formic-acid | rCO (distance) | not stated | 1.2020 | 1.1966 | -0.0054 | 1966Herzberg |
| formic-acid | rCO (distance) | not stated | 1.3430 | 1.3439 | 0.0009 | 1966Herzberg |
| formic-acid | rCH (distance) | not stated | 1.0970 | 1.0974 | 0.0004 | 1966Herzberg |
| formic-acid | rOH (distance) | not stated | 0.9720 | 0.9719 | -0.0001 | 1966Herzberg |
| formic-acid | aOCO (angle) | not stated | 124.9000 | 125.1883 | 0.2883 | 1966Herzberg |
| formic-acid | aHCO (angle) | not stated | 124.1000 | 125.2568 | 1.1568 | 1966Herzberg |
| formic-acid | aHOC (angle) | not stated | 106.3000 | 107.7125 | 1.4125 | 1966Herzberg |
| methanol | rOH (distance) | not stated | 0.9560 | 0.9621 | 0.0061 | 1955Ven/Gor:1200 |
| methanol | rCO (distance) | not stated | 1.4270 | 1.4207 | -0.0063 | 1955Ven/Gor:1200 |
| methanol | rCH (distance) | not stated | 1.0960 | 1.0891 | -0.0069 | 1955Ven/Gor:1200 |
| methanol | aHCH (angle) | not stated | 109.0300 | 108.3471 | -0.6829 | 1955Ven/Gor:1200 |
| methanol | aHOC (angle) | not stated | 108.8700 | 108.7176 | -0.1524 | 1955Ven/Gor:1200 |
| methanol | dHCOH (dihedral) | not stated | 180.0000 | 180.0000 | -0.0000 | 1955Ven/Gor:1200 |
| acetylene | rCH (distance) | mass-dependent | 1.0630 | 1.0627 | -0.0003 | 1998Kuc |
| acetylene | rCC (distance) | mass-dependent | 1.2030 | 1.1968 | -0.0062 | 1998Kuc |
| acetylene | aHCC (angle) | not stated | 180.0000 | 180.0000 | 0.0000 | 1966Herzberg |
| ethylene | rCC (distance) | not stated | 1.3390 | 1.3246 | -0.0144 | 1966Herzberg |
| ethylene | rCH (distance) | not stated | 1.0860 | 1.0834 | -0.0026 | 1966Herzberg |
| ethylene | aHCH (angle) | not stated | 117.6000 | 116.5433 | -1.0567 | 1966Herzberg |
| ethylene | aHCC (angle) | not stated | 121.2000 | 121.7291 | 0.5291 | 1966Herzberg |
| acetonitrile | rCN (distance) | not stated | 1.1570 | 1.1493 | -0.0077 | 1966Herzberg |
| acetonitrile | rCC (distance) | not stated | 1.4580 | 1.4544 | -0.0036 | 1966Herzberg |
| acetonitrile | rCH (distance) | not stated | 1.1040 | 1.0902 | -0.0138 | 1966Herzberg |
| acetonitrile | aHCH (angle) | not stated | 109.5000 | 108.7871 | -0.7129 | 1966Herzberg |
| acetonitrile | aHCC (angle) | not stated | 109.4400 | 110.1566 | 0.7166 | 1966Herzberg |
| ethylene-oxide | rCC (distance) | not stated | 1.4590 | 1.4628 | 0.0038 | 1995Kuchitsu(II/23) |
| ethylene-oxide | rCO (distance) | not stated | 1.4250 | 1.4279 | 0.0029 | 1995Kuchitsu(II/23) |
| ethylene-oxide | rCH (distance) | not stated | 1.0840 | 1.0856 | 0.0016 | 1995Kuchitsu(II/23) |
| ethylene-oxide | aCOC (angle) | not stated | 61.5940 | 61.6260 | 0.0320 | 1995Kuchitsu(II/23) |
| ethylene-oxide | aHCH (angle) | not stated | 116.7500 | 115.5633 | -1.1867 | 1995Kuchitsu(II/23) |
| ethylene-oxide | aHCC (angle) | not stated | 119.0780 | 119.5781 | 0.5001 | 1995Kuchitsu(II/23) |
| ethylene-oxide | aHCO (angle) | not stated | 114.7040 | 115.2263 | 0.5223 | 1995Kuchitsu(II/23) |
| ethylene-oxide | dHCCO (dihedral) | not stated | 103.0170 | -103.4199 | 153.5631 | 1995Kuchitsu(II/23) |
| ethylene-oxide | aCCO (angle) | not stated | 59.2000 | 59.1870 | -0.0130 | 1995Kuchitsu(II/23) |
| ethane | rCC (distance) | not stated | 1.5360 | 1.5262 | -0.0098 | 1966Herzberg |
| ethane | rCH (distance) | not stated | 1.0910 | 1.0919 | 0.0009 | 1966Herzberg |
| ethane | aHCH (angle) | not stated | 108.0000 | 107.5567 | -0.4433 | 1966Herzberg |
| ethane | aHCC (angle) | not stated | 110.9100 | 111.3232 | 0.4132 | 1966Herzberg |
| dimethyl-ether | rCO (distance) | substitution | 1.4110 | 1.4094 | -0.0016 | 2003Nii/Hay:65 |
| dimethyl-ether | rCH (distance) | substitution | 1.0850 | 1.0890 | 0.0040 | 2003Nii/Hay:65 |
| dimethyl-ether | rCH (distance) | substitution | 1.0990 | 1.0983 | -0.0007 | 2003Nii/Hay:65 |
| dimethyl-ether | aCOC (angle) | substitution | 111.2000 | 112.4969 | 1.2969 | 2003Nii/Hay:65 |
| dimethyl-ether | aHCO (angle) | substitution | 107.1200 | 107.4591 | 0.3391 | 2003Nii/Hay:65 |
| dimethyl-ether | aHCO (angle) | substitution | 111.0100 | 111.4453 | 0.4353 | 2003Nii/Hay:65 |
| dimethyl-ether | aHCH (angle) | substitution | 109.2100 | 109.0406 | -0.1694 | 2003Nii/Hay:65 |
| dimethyl-ether | aHCH (angle) | substitution | 108.0300 | 108.3600 | 0.3300 | 2003Nii/Hay:65 |
| allene | rCC (distance) | not stated | 1.3080 | 1.3001 | -0.0079 | 1966Herzberg |
| allene | rCH (distance) | not stated | 1.0870 | 1.0840 | -0.0030 | 1966Herzberg |
| allene | aHCH (angle) | not stated | 118.2000 | 117.4130 | -0.7870 | 1966Herzberg |
| allene | aHCC (angle) | not stated | 120.9000 | 121.2957 | 0.3957 | 1966Herzberg |
| propyne | rCH (distance) | not stated | 1.0960 | 1.0919 | -0.0041 | 1973Dun/McK:232 |
| propyne | rCH (distance) | not stated | 1.0600 | 1.0619 | 0.0019 | 1973Dun/McK:232 |
| propyne | rCC (distance) | not stated | 1.4600 | 1.4541 | -0.0059 | 1973Dun/McK:232 |
| propyne | rCC (distance) | not stated | 1.2070 | 1.1995 | -0.0075 | 1973Dun/McK:232 |
| propyne | aHCH (angle) | not stated | 108.2800 | 107.9877 | -0.2923 | 1966Herzberg |
| propyne | aHCC (angle) | not stated | 110.6300 | 110.9171 | 0.2871 | 1973Dun/McK:232 |
| cyclopropane | rCC (distance) | equilibrium | 1.5010 | 1.5035 | 0.0025 | 1998Kuc |
| cyclopropane | rCH (distance) | equilibrium | 1.0830 | 1.0816 | -0.0014 | 1998Kuc |
| cyclopropane | aHCH (angle) | equilibrium | 114.5000 | 114.2543 | -0.2457 | 1998Kuc |
| cyclopropane | aCCC (angle) | not stated | 60.0000 | 59.9997 | -0.0003 | 1998Kuc |
| cyclopropane | aHCC (angle) | not stated | 117.9000 | 118.0385 | 0.1385 | 1998Kuc |

### water, b3lyp-d3bj

| Mode | Fundamental (cm-1) | Grade | Harmonic (cm-1) | In fit |
|---|---|---|---|---|
| 1 | 3657 | A | 3785.4 | yes |
| 2 | 1595 | A | 1616.8 | yes |
| 3 | 3756 | A | 3890.6 | yes |

### ammonia, b3lyp-d3bj

| Mode | Fundamental (cm-1) | Grade | Harmonic (cm-1) | In fit |
|---|---|---|---|---|
| 1 | 3337 | A | 3464.0 | yes |
| 2 | 950 | C | 1025.5 | yes |
| 3 | 3444 | A | 3584.4 | yes |
| 4 | 1627 | A | 1670.9 | yes |

### carbon-dioxide, b3lyp-d3bj

| Mode | Fundamental (cm-1) | Grade | Harmonic (cm-1) | In fit |
|---|---|---|---|---|
| 1 | 1333 | C | 1371.7 | yes |
| 2 | 667 | A | 676.8 | yes |
| 3 | 2349 | A | 2410.3 | yes |

### hydrogen-cyanide, b3lyp-d3bj

| Mode | Fundamental (cm-1) | Grade | Harmonic (cm-1) | In fit |
|---|---|---|---|---|
| 1 | 3311 | A | 3445.6 | yes |
| 2 | 712 | A | 767.1 | yes |
| 3 | 2097 | A | 2203.4 | yes |

### formaldehyde, b3lyp-d3bj

| Mode | Fundamental (cm-1) | Grade | Harmonic (cm-1) | In fit |
|---|---|---|---|---|
| 1 | 2783 | A | 2880.8 | yes |
| 2 | 1746 | A | 1819.0 | yes |
| 3 | 1500 | A | 1534.7 | yes |
| 4 | 2843 | A | 2936.4 | yes |
| 5 | 1249 | A | 1267.0 | yes |
| 6 | 1167 | A | 1202.6 | yes |

### methane, b3lyp-d3bj

| Mode | Fundamental (cm-1) | Grade | Harmonic (cm-1) | In fit |
|---|---|---|---|---|
| 1 | 2917 | A | 3031.9 | yes |
| 2 | 1534 | A | 1556.5 | yes |
| 3 | 3019 | A | 3134.1 | yes |
| 4 | 1306 | C | 1340.9 | yes |

### carbon-tetrafluoride, b3lyp-d3bj

| Mode | Fundamental (cm-1) | Grade | Harmonic (cm-1) | In fit |
|---|---|---|---|---|
| 1 | 909 | B | 897.8 | yes |
| 2 | 435 | B | 434.6 | yes |
| 3 | 1281 | D | 1250.3 | no (grade D) |
| 4 | 632 | B | 620.8 | yes |

### fluoromethane, b3lyp-d3bj

| Mode | Fundamental (cm-1) | Grade | Harmonic (cm-1) | In fit |
|---|---|---|---|---|
| 1 | 2930 | E | 3031.3 | no (grade E) |
| 2 | 1464 | A | 1488.0 | yes |
| 3 | 1049 | A | 1052.1 | yes |
| 4 | 3006 | A | 3110.9 | yes |
| 5 | 1467 | A | 1493.7 | yes |
| 6 | 1182 | A | 1194.1 | yes |

### chloromethane, b3lyp-d3bj

| Mode | Fundamental (cm-1) | Grade | Harmonic (cm-1) | In fit |
|---|---|---|---|---|
| 1 | 2937 | E | 3072.3 | no (grade E) |
| 2 | 1355 | A | 1380.7 | yes |
| 3 | 732 | A | 701.5 | yes |
| 4 | 3039 | B | 3166.7 | yes |
| 5 | 1452 | A | 1483.8 | yes |
| 6 | 1017 | A | 1026.1 | yes |

### formic-acid, b3lyp-d3bj

| Mode | Fundamental (cm-1) | Grade | Harmonic (cm-1) | In fit |
|---|---|---|---|---|
| 1 | 3570 | D | 3704.4 | no (grade D) |
| 2 | 2943 | C | 3046.9 | yes |
| 3 | 1770 | C | 1817.7 | yes |
| 4 | 1387 | C | 1403.9 | yes |
| 5 | 1229 | C | 1300.6 | yes |
| 6 | 1105 | C | 1122.3 | yes |
| 7 | 625 | C | 630.1 | yes |
| 8 | 1033 | C | 1054.6 | yes |
| 9 | 638 | C | 684.2 | yes |

### methanol, b3lyp-d3bj

| Mode | Fundamental (cm-1) | Grade | Harmonic (cm-1) | In fit |
|---|---|---|---|---|
| 1 | 3681 | A | 3812.5 | yes |
| 2 | 3000 | C | 3110.1 | yes |
| 3 | 2844 | A | 2990.8 | yes |
| 4 | 1477 | B | 1495.0 | yes |
| 5 | 1455 | A | 1481.5 | yes |
| 6 | 1345 | B | 1369.0 | yes |
| 7 | 1060 | D | 1081.2 | no (grade D) |
| 8 | 1033 | A | 1043.5 | yes |
| 9 | 2960 | C | 3034.7 | yes |
| 10 | 1477 | B | 1509.4 | yes |
| 11 | 1165 | C | 1170.5 | no (condensed-phase value) |
| 12 | 295 | - | 303.5 | no (no grade) |

### methylamine, b3lyp-d3bj

| Mode | Fundamental (cm-1) | Grade | Harmonic (cm-1) | In fit |
|---|---|---|---|---|
| 1 | 3361 | B | 3490.2 | yes |
| 2 | 2961 | B | 3058.7 | yes |
| 3 | 2820 | B | 2965.4 | yes |
| 4 | 1623 | B | 1665.5 | yes |
| 5 | 1473 | B | 1496.3 | yes |
| 6 | 1430 | B | 1459.2 | yes |
| 7 | 1130 | A | 1057.0 | yes |
| 8 | 1044 | A | 975.9 | yes |
| 9 | 780 | A | 829.9 | yes |
| 10 | 3427 | C | 3564.7 | yes |
| 11 | 2985 | C | 3094.0 | yes |
| 12 | 1485 | D | 1517.9 | no (grade D) |
| 13 | 1419 | D | 1347.3 | no (grade D) |
| 14 | 1195 | D | 1168.8 | no (grade D) |
| 15 | 268 | B | 302.4 | yes |

### acetylene, b3lyp-d3bj

| Mode | Fundamental (cm-1) | Grade | Harmonic (cm-1) | In fit |
|---|---|---|---|---|
| 1 | 3374 | C | 3515.9 | yes |
| 2 | 1974 | C | 2072.2 | yes |
| 3 | 3289 | B | 3418.1 | yes |
| 4 | 612 | C | 619.8 | yes |
| 5 | 730 | A | 764.0 | yes |

### ethylene, b3lyp-d3bj

| Mode | Fundamental (cm-1) | Grade | Harmonic (cm-1) | In fit |
|---|---|---|---|---|
| 1 | 3026 | B | 3143.6 | yes |
| 2 | 1623 | D | 1692.6 | no (grade D) |
| 3 | 1342 | B | 1383.5 | yes |
| 4 | 1023 | E | 1063.1 | no (grade E) |
| 5 | 3103 | B | 3199.6 | yes |
| 6 | 1236 | C | 1246.5 | no (condensed-phase value) |
| 7 | 949 | A | 983.0 | yes |
| 8 | 943 | C | 978.2 | no (condensed-phase value) |
| 9 | 3106 | B | 3227.9 | yes |
| 10 | 826 | A | 837.7 | yes |
| 11 | 2989 | A | 3129.8 | yes |
| 12 | 1444 | B | 1479.0 | yes |

### acetonitrile, b3lyp-d3bj

| Mode | Fundamental (cm-1) | Grade | Harmonic (cm-1) | In fit |
|---|---|---|---|---|
| 1 | 2954 | A | 3051.7 | yes |
| 2 | 2267 | A | 2367.4 | yes |
| 3 | 1385 | C | 1413.8 | no (comment OC) |
| 4 | 920 | A | 931.8 | yes |
| 5 | 3009 | A | 3119.8 | yes |
| 6 | 1448 | D | 1474.1 | no (grade D) |
| 7 | 1041 | A | 1063.6 | yes |
| 8 | 362 | B | 383.8 | yes |

### ethylene-oxide, b3lyp-d3bj

| Mode | Fundamental (cm-1) | Grade | Harmonic (cm-1) | In fit |
|---|---|---|---|---|
| 1 | 3006 | C | 3087.3 | yes |
| 2 | 1498 | B | 1540.6 | yes |
| 3 | 1271 | B | 1177.5 | yes |
| 4 | 1120 | D | 1151.0 | no (grade D) |
| 5 | 877 | B | 890.1 | yes |
| 6 | 3063 | D | 3165.9 | no (grade D) |
| 7 | 1300 | E | 1301.3 | no (grade E) |
| 8 | 860 | E | 845.0 | no (grade E) |
| 9 | 3006 | C | 3093.3 | yes |
| 10 | 1472 | B | 1507.2 | yes |
| 11 | 1151 | D | 1169.4 | no (grade D) |
| 12 | 892 | D | 1045.8 | no (grade D) |
| 13 | 3065 | B | 3181.5 | yes |
| 14 | 1142 | D | 1160.5 | no (grade D) |
| 15 | 822 | B | 820.5 | yes |

### acetaldehyde, b3lyp-d3bj

| Mode | Fundamental (cm-1) | Grade | Harmonic (cm-1) | In fit |
|---|---|---|---|---|
| 1 | 3005 | C | 3139.0 | yes |
| 2 | 2917 | D | 3025.7 | no (grade D) |
| 3 | 2822 | C | 2866.4 | yes |
| 4 | 1743 | C | 1812.4 | yes |
| 5 | 1441 | C | 1469.3 | yes |
| 6 | 1400 | C | 1424.9 | yes |
| 7 | 1352 | C | 1379.5 | yes |
| 8 | 1113 | C | 1137.8 | yes |
| 9 | 919 | C | 1131.6 | yes |
| 10 | 509 | C | 511.3 | yes |
| 11 | 2967 | C | 3077.8 | yes |
| 12 | 1420 | C | 1460.1 | yes |
| 13 | 867 | C | 888.6 | yes |
| 14 | 763 | C | 775.9 | yes |
| 15 | 150 | C | 158.7 | yes |

### ethane, b3lyp-d3bj

| Mode | Fundamental (cm-1) | Grade | Harmonic (cm-1) | In fit |
|---|---|---|---|---|
| 1 | 2954 | B | 3031.4 | yes |
| 2 | 1388 | B | 1423.1 | yes |
| 3 | 995 | A | 999.9 | yes |
| 4 | 289 | B | 307.3 | yes |
| 5 | 2896 | B | 3030.3 | yes |
| 6 | 1379 | A | 1412.1 | yes |
| 7 | 2969 | A | 3074.5 | yes |
| 8 | 1468 | A | 1502.4 | yes |
| 9 | 1190 | E | 1223.4 | no (grade E) |
| 10 | 2985 | A | 3100.0 | yes |
| 11 | 1469 | C | 1505.7 | yes |
| 12 | 822 | A | 828.4 | yes |

### dimethyl-ether, b3lyp-d3bj

| Mode | Fundamental (cm-1) | Grade | Harmonic (cm-1) | In fit |
|---|---|---|---|---|
| 1 | 2996 | B | 3112.3 | yes |
| 2 | 2817 | B | 2961.7 | yes |
| 3 | 1464 | D | 1488.6 | no (grade D) |
| 4 | 1452 | D | 1460.6 | no (grade D) |
| 5 | 1244 | B | 1267.8 | yes |
| 6 | 928 | B | 941.0 | yes |
| 7 | 418 | C | 413.7 | yes |
| 8 | 2952 | C | 3009.4 | no (condensed-phase value) |
| 9 | 1464 | D | 1490.5 | no (grade D) |
| 10 | 1150 | C | 1162.4 | no (condensed-phase value) |
| 11 | 203 | E | 211.5 | no (grade E) |
| 12 | 2996 | B | 3113.7 | yes |
| 13 | 2817 | B | 2973.6 | yes |
| 14 | 1464 | D | 1497.4 | no (grade D) |
| 15 | 1452 | D | 1481.9 | no (grade D) |
| 16 | 1227 | C | 1194.2 | no (condensed-phase value) |
| 17 | 1102 | B | 1118.4 | yes |
| 18 | 2925 | B | 3004.5 | yes |
| 19 | 1464 | D | 1514.9 | no (grade D) |
| 20 | 1179 | B | 1193.3 | yes |
| 21 | 242 | C | 245.9 | yes |

### allene, b3lyp-d3bj

| Mode | Fundamental (cm-1) | Grade | Harmonic (cm-1) | In fit |
|---|---|---|---|---|
| 1 | 3015 | A | 3129.0 | yes |
| 2 | 1443 | A | 1485.9 | yes |
| 3 | 1073 | A | 1113.1 | yes |
| 4 | 865 | C | 883.3 | yes |
| 5 | 3007 | A | 3124.4 | yes |
| 6 | 1957 | C | 2047.0 | yes |
| 7 | 1398 | C | 1429.0 | yes |
| 8 | 3086 | A | 3198.7 | yes |
| 9 | 999 | A | 1020.2 | yes |
| 10 | 841 | A | 872.8 | yes |
| 11 | 355 | A | 372.6 | yes |

### propyne, b3lyp-d3bj

| Mode | Fundamental (cm-1) | Grade | Harmonic (cm-1) | In fit |
|---|---|---|---|---|
| 1 | 3334 | C | 3474.1 | yes |
| 2 | 2918 | E | 3032.3 | no (grade E) |
| 3 | 2142 | A | 2229.2 | yes |
| 4 | 1382 | D | 1417.1 | no (grade D) |
| 5 | 931 | C | 945.5 | yes |
| 6 | 3008 | A | 3089.8 | yes |
| 7 | 1452 | B | 1478.2 | yes |
| 8 | 1053 | A | 1058.0 | yes |
| 9 | 633 | C | 662.1 | yes |
| 10 | 328 | C | 347.7 | yes |

### cyclopropane, b3lyp-d3bj

| Mode | Fundamental (cm-1) | Grade | Harmonic (cm-1) | In fit |
|---|---|---|---|---|
| 1 | 3038 | C | 3138.4 | yes |
| 2 | 1479 | D | 1521.5 | no (grade D) |
| 3 | 1188 | C | 1214.5 | yes |
| 4 | 1126 | D | 1153.8 | no (grade D) |
| 5 | 1070 | D | 1094.7 | no (grade D) |
| 6 | 3103 | C | 3225.8 | yes |
| 7 | 854 | C | 864.6 | yes |
| 8 | 3025 | C | 3131.7 | yes |
| 9 | 1438 | C | 1477.8 | yes |
| 10 | 1029 | C | 1054.2 | yes |
| 11 | 866 | C | 882.7 | yes |
| 12 | 3082 | C | 3204.1 | yes |
| 13 | 1188 | C | 1214.5 | yes |
| 14 | 739 | C | 746.0 | yes |

### Dipole moments by molecule, pbe0-d3bj (debye)

| Molecule | Reference | Workbench | Deviation | Source |
|---|---|---|---|---|
| water | 1.857 | 2.068 | 0.211 | 1991Sho/Ebe:5875-5882 |
| ammonia | 1.476 | 1.694 | 0.218 | 1970Shi:3572-3576 |
| carbon-dioxide | 0.000 | 0.000 | 0.000 | NSRDS-NBS10 |
| hydrogen-cyanide | 2.980 | 3.033 | 0.053 | NSRDS-NBS10 |
| formaldehyde | 2.332 | 2.312 | -0.020 | 2003The/Cal:8910-8915 |
| methane | 0.000 | 0.000 | 0.000 | NSRDS-NBS10 |
| carbon-tetrafluoride | 0.000 | 0.000 | 0.000 | NSRDS-NBS10 |
| fluoromethane | 1.847 | 1.793 | -0.054 | 1974Hel/Hel(II/6) |
| chloromethane | 1.870 | 1.919 | 0.049 | NSRDS-NBS10 |
| formic-acid | 1.410 | 1.552 | 0.142 | 1984Gra/Gub |
| methanol | 1.672 | 1.674 | 0.002 | 1981Sas/Lee:228-230 |
| methylamine | 1.310 | 1.350 | 0.040 | NSRDS-NBS10 |
| acetylene | 0.000 | 0.000 | 0.000 | NSRDS-NBS10 |
| ethylene | 0.000 | 0.000 | 0.000 | NSRDS-NBS10 |
| acetonitrile | 3.919 | 4.016 | 0.097 | 1974Hel/Hel(II/6) |
| ethylene-oxide | 1.890 | 1.847 | -0.043 | NSRDS-NBS10 |
| acetaldehyde | 2.750 | 2.807 | 0.057 | 1978Tur/Cox:533-559 |
| ethane | 0.000 | 0.000 | 0.000 | NSRDS-NBS10 |
| dimethyl-ether | 1.302 | 1.216 | -0.086 | 1963BLu/Kas:2753-2760 |
| allene | 0.000 | 0.000 | 0.000 | NSRDS-NBS10 |
| propyne | 0.780 | 0.836 | 0.056 | NSRDS-NBS10 |
| cyclopropane | 0.000 | 0.000 | 0.000 | NSRDS-NBS10 |

### Geometry by molecule, pbe0-d3bj (Å or degrees)

| Molecule | Coordinate | Structure type | Reference | Workbench | Deviation | Source |
|---|---|---|---|---|---|---|
| water | rOH (distance) | equilibrium | 0.9580 | 0.9596 | 0.0016 | 1979Hoy/Bun:1 |
| water | aHOH (angle) | equilibrium | 104.4776 | 105.0594 | 0.5818 | 1979Hoy/Bun:1 |
| ammonia | rNH (distance) | not stated | 1.0120 | 1.0127 | 0.0007 | 1966Herzberg |
| ammonia | aHNH (angle) | not stated | 106.6700 | 107.0501 | 0.3801 | 1966Herzberg |
| carbon-dioxide | rCO (distance) | not stated | 1.1620 | 1.1568 | -0.0052 | 1966Herzberg |
| carbon-dioxide | aOCO (angle) | not stated | 180.0000 | 180.0000 | 0.0000 | 1966Herzberg |
| hydrogen-cyanide | rCH (distance) | not stated | 1.0640 | 1.0687 | 0.0047 | 1966Herzberg |
| hydrogen-cyanide | rCN (distance) | not stated | 1.1560 | 1.1456 | -0.0104 | 1966Herzberg |
| hydrogen-cyanide | aHCN (angle) | not stated | 180.0000 | 180.0000 | 0.0000 | 1966Herzberg |
| formaldehyde | rCH (distance) | not stated | 1.1110 | 1.1087 | -0.0023 | Gurvich |
| formaldehyde | rCO (distance) | not stated | 1.2050 | 1.1954 | -0.0096 | Gurvich |
| formaldehyde | aHCH (angle) | not stated | 116.1330 | 115.9596 | -0.1734 | Gurvich |
| formaldehyde | aHCO (angle) | not stated | 121.9000 | 122.0204 | 0.1204 | Gurvich |
| methane | rCH (distance) | equilibrium | 1.0870 | 1.0896 | 0.0026 | 1979Hir:213 |
| methane | aHCH (angle) | not stated | 109.4710 | 109.4712 | 0.0002 | 1974sve/kov |
| carbon-tetrafluoride | rCF (distance) | not stated | 1.3150 | 1.3178 | 0.0028 | 1998Kuc |
| carbon-tetrafluoride | aFCF (angle) | not stated | 109.4712 | 109.4712 | 0.0000 |  |
| fluoromethane | rCH (distance) | not stated | 1.0870 | 1.0924 | 0.0054 | 1999Dem/Bre:129 |
| fluoromethane | rCF (distance) | not stated | 1.3830 | 1.3760 | -0.0070 | 1999Dem/Bre:129 |
| fluoromethane | aHCH (angle) | not stated | 110.2000 | 109.8477 | -0.3523 | 1999Dem/Bre:129 |
| fluoromethane | aHCF (angle) | not stated | 108.7300 | 109.0923 | 0.3623 | 1999Dem/Bre:129 |
| chloromethane | rCCl (distance) | not stated | 1.7850 | 1.7730 | -0.0120 | 1973Dun/McK:232 |
| chloromethane | rCH (distance) | not stated | 1.0900 | 1.0874 | -0.0026 | 1973Dun/McK:232 |
| chloromethane | aHCCl (angle) | not stated | 108.1600 | 108.6359 | 0.4759 | 1973Dun/McK:232 |
| chloromethane | aHCH (angle) | not stated | 110.7500 | 110.2934 | -0.4566 | 1973Dun/McK:232 |
| formic-acid | rCO (distance) | not stated | 1.2020 | 1.1942 | -0.0078 | 1966Herzberg |
| formic-acid | rCO (distance) | not stated | 1.3430 | 1.3351 | -0.0079 | 1966Herzberg |
| formic-acid | rCH (distance) | not stated | 1.0970 | 1.0990 | 0.0020 | 1966Herzberg |
| formic-acid | rOH (distance) | not stated | 0.9720 | 0.9691 | -0.0029 | 1966Herzberg |
| formic-acid | aOCO (angle) | not stated | 124.9000 | 125.1310 | 0.2310 | 1966Herzberg |
| formic-acid | aHCO (angle) | not stated | 124.1000 | 125.1151 | 1.0151 | 1966Herzberg |
| formic-acid | aHOC (angle) | not stated | 106.3000 | 107.2534 | 0.9534 | 1966Herzberg |
| methanol | rOH (distance) | not stated | 0.9560 | 0.9592 | 0.0032 | 1955Ven/Gor:1200 |
| methanol | rCO (distance) | not stated | 1.4270 | 1.4090 | -0.0180 | 1955Ven/Gor:1200 |
| methanol | rCH (distance) | not stated | 1.0960 | 1.0904 | -0.0056 | 1955Ven/Gor:1200 |
| methanol | aHCH (angle) | not stated | 109.0300 | 108.0800 | -0.9500 | 1955Ven/Gor:1200 |
| methanol | aHOC (angle) | not stated | 108.8700 | 108.5072 | -0.3628 | 1955Ven/Gor:1200 |
| methanol | dHCOH (dihedral) | not stated | 180.0000 | 180.0000 | -0.0000 | 1955Ven/Gor:1200 |
| acetylene | rCH (distance) | mass-dependent | 1.0630 | 1.0647 | 0.0017 | 1998Kuc |
| acetylene | rCC (distance) | mass-dependent | 1.2030 | 1.1970 | -0.0060 | 1998Kuc |
| acetylene | aHCC (angle) | not stated | 180.0000 | 180.0000 | 0.0000 | 1966Herzberg |
| ethylene | rCC (distance) | not stated | 1.3390 | 1.3230 | -0.0160 | 1966Herzberg |
| ethylene | rCH (distance) | not stated | 1.0860 | 1.0847 | -0.0013 | 1966Herzberg |
| ethylene | aHCH (angle) | not stated | 117.6000 | 116.6682 | -0.9318 | 1966Herzberg |
| ethylene | aHCC (angle) | not stated | 121.2000 | 121.6650 | 0.4650 | 1966Herzberg |
| acetonitrile | rCN (distance) | not stated | 1.1570 | 1.1490 | -0.0080 | 1966Herzberg |
| acetonitrile | rCC (distance) | not stated | 1.4580 | 1.4492 | -0.0088 | 1966Herzberg |
| acetonitrile | rCH (distance) | not stated | 1.1040 | 1.0910 | -0.0130 | 1966Herzberg |
| acetonitrile | aHCH (angle) | not stated | 109.5000 | 108.8403 | -0.6597 | 1966Herzberg |
| acetonitrile | aHCC (angle) | not stated | 109.4400 | 110.0976 | 0.6576 | 1966Herzberg |
| ethylene-oxide | rCC (distance) | not stated | 1.4590 | 1.4579 | -0.0011 | 1995Kuchitsu(II/23) |
| ethylene-oxide | rCO (distance) | not stated | 1.4250 | 1.4155 | -0.0095 | 1995Kuchitsu(II/23) |
| ethylene-oxide | rCH (distance) | not stated | 1.0840 | 1.0870 | 0.0030 | 1995Kuchitsu(II/23) |
| ethylene-oxide | aCOC (angle) | not stated | 61.5940 | 61.9896 | 0.3956 | 1995Kuchitsu(II/23) |
| ethylene-oxide | aHCH (angle) | not stated | 116.7500 | 115.6381 | -1.1119 | 1995Kuchitsu(II/23) |
| ethylene-oxide | aHCC (angle) | not stated | 119.0780 | 119.4876 | 0.4096 | 1995Kuchitsu(II/23) |
| ethylene-oxide | aHCO (angle) | not stated | 114.7040 | 115.3374 | 0.6334 | 1995Kuchitsu(II/23) |
| ethylene-oxide | dHCCO (dihedral) | not stated | 103.0170 | -103.5218 | 153.4612 | 1995Kuchitsu(II/23) |
| ethylene-oxide | aCCO (angle) | not stated | 59.2000 | 59.0052 | -0.1948 | 1995Kuchitsu(II/23) |
| ethane | rCC (distance) | not stated | 1.5360 | 1.5186 | -0.0174 | 1966Herzberg |
| ethane | rCH (distance) | not stated | 1.0910 | 1.0926 | 0.0016 | 1966Herzberg |
| ethane | aHCH (angle) | not stated | 108.0000 | 107.4776 | -0.5224 | 1966Herzberg |
| ethane | aHCC (angle) | not stated | 110.9100 | 111.3973 | 0.4873 | 1966Herzberg |
| dimethyl-ether | rCO (distance) | substitution | 1.4110 | 1.3989 | -0.0121 | 2003Nii/Hay:65 |
| dimethyl-ether | rCH (distance) | substitution | 1.0850 | 1.0903 | 0.0053 | 2003Nii/Hay:65 |
| dimethyl-ether | rCH (distance) | substitution | 1.0990 | 1.0997 | 0.0007 | 2003Nii/Hay:65 |
| dimethyl-ether | aCOC (angle) | substitution | 111.2000 | 112.0532 | 0.8532 | 2003Nii/Hay:65 |
| dimethyl-ether | aHCO (angle) | substitution | 107.1200 | 107.7072 | 0.5872 | 2003Nii/Hay:65 |
| dimethyl-ether | aHCO (angle) | substitution | 111.0100 | 111.5479 | 0.5379 | 2003Nii/Hay:65 |
| dimethyl-ether | aHCH (angle) | substitution | 109.2100 | 108.8943 | -0.3157 | 2003Nii/Hay:65 |
| dimethyl-ether | aHCH (angle) | substitution | 108.0300 | 108.1895 | 0.1595 | 2003Nii/Hay:65 |
| allene | rCC (distance) | not stated | 1.3080 | 1.2993 | -0.0087 | 1966Herzberg |
| allene | rCH (distance) | not stated | 1.0870 | 1.0849 | -0.0021 | 1966Herzberg |
| allene | aHCH (angle) | not stated | 118.2000 | 117.7302 | -0.4698 | 1966Herzberg |
| allene | aHCC (angle) | not stated | 120.9000 | 121.1394 | 0.2394 | 1966Herzberg |
| propyne | rCH (distance) | not stated | 1.0960 | 1.0925 | -0.0035 | 1973Dun/McK:232 |
| propyne | rCH (distance) | not stated | 1.0600 | 1.0639 | 0.0039 | 1973Dun/McK:232 |
| propyne | rCC (distance) | not stated | 1.4600 | 1.4494 | -0.0106 | 1973Dun/McK:232 |
| propyne | rCC (distance) | not stated | 1.2070 | 1.1999 | -0.0071 | 1973Dun/McK:232 |
| propyne | aHCH (angle) | not stated | 108.2800 | 108.0441 | -0.2359 | 1966Herzberg |
| propyne | aHCC (angle) | not stated | 110.6300 | 110.8632 | 0.2332 | 1973Dun/McK:232 |
| cyclopropane | rCC (distance) | equilibrium | 1.5010 | 1.4970 | -0.0040 | 1998Kuc |
| cyclopropane | rCH (distance) | equilibrium | 1.0830 | 1.0827 | -0.0003 | 1998Kuc |
| cyclopropane | aHCH (angle) | equilibrium | 114.5000 | 114.3167 | -0.1833 | 1998Kuc |
| cyclopropane | aCCC (angle) | not stated | 60.0000 | 59.9995 | -0.0005 | 1998Kuc |
| cyclopropane | aHCC (angle) | not stated | 117.9000 | 118.0133 | 0.1133 | 1998Kuc |

### water, pbe0-d3bj

| Mode | Fundamental (cm-1) | Grade | Harmonic (cm-1) | In fit |
|---|---|---|---|---|
| 1 | 3657 | A | 3851.7 | yes |
| 2 | 1595 | A | 1622.9 | yes |
| 3 | 3756 | A | 3959.5 | yes |

### ammonia, pbe0-d3bj

| Mode | Fundamental (cm-1) | Grade | Harmonic (cm-1) | In fit |
|---|---|---|---|---|
| 1 | 3337 | A | 3501.2 | yes |
| 2 | 950 | C | 1032.5 | yes |
| 3 | 3444 | A | 3630.2 | yes |
| 4 | 1627 | A | 1670.0 | yes |

### carbon-dioxide, pbe0-d3bj

| Mode | Fundamental (cm-1) | Grade | Harmonic (cm-1) | In fit |
|---|---|---|---|---|
| 1 | 1333 | C | 1393.6 | yes |
| 2 | 667 | A | 687.3 | yes |
| 3 | 2349 | A | 2453.7 | yes |

### hydrogen-cyanide, pbe0-d3bj

| Mode | Fundamental (cm-1) | Grade | Harmonic (cm-1) | In fit |
|---|---|---|---|---|
| 1 | 3311 | A | 3456.9 | yes |
| 2 | 712 | A | 776.0 | yes |
| 3 | 2097 | A | 2222.9 | yes |

### formaldehyde, pbe0-d3bj

| Mode | Fundamental (cm-1) | Grade | Harmonic (cm-1) | In fit |
|---|---|---|---|---|
| 1 | 2783 | A | 2900.6 | yes |
| 2 | 1746 | A | 1851.7 | yes |
| 3 | 1500 | A | 1531.8 | yes |
| 4 | 2843 | A | 2960.7 | yes |
| 5 | 1249 | A | 1266.9 | yes |
| 6 | 1167 | A | 1206.8 | yes |

### methane, pbe0-d3bj

| Mode | Fundamental (cm-1) | Grade | Harmonic (cm-1) | In fit |
|---|---|---|---|---|
| 1 | 2917 | A | 3046.9 | yes |
| 2 | 1534 | A | 1551.2 | yes |
| 3 | 3019 | A | 3167.7 | yes |
| 4 | 1306 | C | 1326.6 | yes |

### carbon-tetrafluoride, pbe0-d3bj

| Mode | Fundamental (cm-1) | Grade | Harmonic (cm-1) | In fit |
|---|---|---|---|---|
| 1 | 909 | B | 922.5 | yes |
| 2 | 435 | B | 441.3 | yes |
| 3 | 1281 | D | 1294.2 | no (grade D) |
| 4 | 632 | B | 632.6 | yes |

### fluoromethane, pbe0-d3bj

| Mode | Fundamental (cm-1) | Grade | Harmonic (cm-1) | In fit |
|---|---|---|---|---|
| 1 | 2930 | E | 3043.1 | no (grade E) |
| 2 | 1464 | A | 1485.4 | yes |
| 3 | 1049 | A | 1098.3 | yes |
| 4 | 3006 | A | 3130.5 | yes |
| 5 | 1467 | A | 1489.3 | yes |
| 6 | 1182 | A | 1199.1 | yes |

### chloromethane, pbe0-d3bj

| Mode | Fundamental (cm-1) | Grade | Harmonic (cm-1) | In fit |
|---|---|---|---|---|
| 1 | 2937 | E | 3084.7 | no (grade E) |
| 2 | 1355 | A | 1377.9 | yes |
| 3 | 732 | A | 742.7 | yes |
| 4 | 3039 | B | 3186.7 | yes |
| 5 | 1452 | A | 1476.8 | yes |
| 6 | 1017 | A | 1029.0 | yes |

### formic-acid, pbe0-d3bj

| Mode | Fundamental (cm-1) | Grade | Harmonic (cm-1) | In fit |
|---|---|---|---|---|
| 1 | 3570 | D | 3765.2 | no (grade D) |
| 2 | 2943 | C | 3063.7 | yes |
| 3 | 1770 | C | 1853.1 | yes |
| 4 | 1387 | C | 1404.1 | yes |
| 5 | 1229 | C | 1317.2 | yes |
| 6 | 1105 | C | 1149.9 | yes |
| 7 | 625 | C | 635.5 | yes |
| 8 | 1033 | C | 1063.4 | yes |
| 9 | 638 | C | 693.3 | yes |

### methanol, pbe0-d3bj

| Mode | Fundamental (cm-1) | Grade | Harmonic (cm-1) | In fit |
|---|---|---|---|---|
| 1 | 3681 | A | 3879.4 | yes |
| 2 | 3000 | C | 3131.5 | yes |
| 3 | 2844 | A | 3005.3 | yes |
| 4 | 1477 | B | 1490.0 | yes |
| 5 | 1455 | A | 1477.0 | yes |
| 6 | 1345 | B | 1374.0 | yes |
| 7 | 1060 | D | 1107.4 | no (grade D) |
| 8 | 1033 | A | 1064.2 | yes |
| 9 | 2960 | C | 3057.5 | yes |
| 10 | 1477 | B | 1505.5 | yes |
| 11 | 1165 | C | 1173.6 | no (condensed-phase value) |
| 12 | 295 | - | 307.2 | no (no grade) |

### methylamine, pbe0-d3bj

| Mode | Fundamental (cm-1) | Grade | Harmonic (cm-1) | In fit |
|---|---|---|---|---|
| 1 | 3361 | B | 3532.2 | yes |
| 2 | 2961 | B | 3080.8 | yes |
| 3 | 2820 | B | 2986.8 | yes |
| 4 | 1623 | B | 1664.4 | yes |
| 5 | 1473 | B | 1490.5 | yes |
| 6 | 1430 | B | 1452.0 | yes |
| 7 | 1130 | A | 1090.9 | yes |
| 8 | 1044 | A | 975.0 | yes |
| 9 | 780 | A | 833.5 | yes |
| 10 | 3427 | C | 3612.0 | yes |
| 11 | 2985 | C | 3119.9 | yes |
| 12 | 1485 | D | 1512.1 | no (grade D) |
| 13 | 1419 | D | 1347.5 | no (grade D) |
| 14 | 1195 | D | 1169.8 | no (grade D) |
| 15 | 268 | B | 306.4 | yes |

### acetylene, pbe0-d3bj

| Mode | Fundamental (cm-1) | Grade | Harmonic (cm-1) | In fit |
|---|---|---|---|---|
| 1 | 3374 | C | 3528.2 | yes |
| 2 | 1974 | C | 2084.3 | yes |
| 3 | 3289 | B | 3427.2 | yes |
| 4 | 612 | C | 635.9 | yes |
| 5 | 730 | A | 771.9 | yes |

### ethylene, pbe0-d3bj

| Mode | Fundamental (cm-1) | Grade | Harmonic (cm-1) | In fit |
|---|---|---|---|---|
| 1 | 3026 | B | 3161.8 | yes |
| 2 | 1623 | D | 1704.3 | no (grade D) |
| 3 | 1342 | B | 1381.7 | yes |
| 4 | 1023 | E | 1067.3 | no (grade E) |
| 5 | 3103 | B | 3222.7 | yes |
| 6 | 1236 | C | 1238.8 | no (condensed-phase value) |
| 7 | 949 | A | 984.3 | yes |
| 8 | 943 | C | 979.3 | no (condensed-phase value) |
| 9 | 3106 | B | 3250.5 | yes |
| 10 | 826 | A | 827.9 | yes |
| 11 | 2989 | A | 3146.2 | yes |
| 12 | 1444 | B | 1466.3 | yes |

### acetonitrile, pbe0-d3bj

| Mode | Fundamental (cm-1) | Grade | Harmonic (cm-1) | In fit |
|---|---|---|---|---|
| 1 | 2954 | A | 3070.2 | yes |
| 2 | 2267 | A | 2392.8 | yes |
| 3 | 1385 | C | 1401.0 | no (comment OC) |
| 4 | 920 | A | 951.3 | yes |
| 5 | 3009 | A | 3150.9 | yes |
| 6 | 1448 | D | 1464.4 | no (grade D) |
| 7 | 1041 | A | 1053.4 | yes |
| 8 | 362 | B | 390.1 | yes |

### ethylene-oxide, pbe0-d3bj

| Mode | Fundamental (cm-1) | Grade | Harmonic (cm-1) | In fit |
|---|---|---|---|---|
| 1 | 3006 | C | 3103.1 | yes |
| 2 | 1498 | B | 1543.3 | yes |
| 3 | 1271 | B | 1177.4 | yes |
| 4 | 1120 | D | 1159.4 | no (grade D) |
| 5 | 877 | B | 927.6 | yes |
| 6 | 3063 | D | 3186.9 | no (grade D) |
| 7 | 1300 | E | 1326.9 | no (grade E) |
| 8 | 860 | E | 899.0 | no (grade E) |
| 9 | 3006 | C | 3110.9 | yes |
| 10 | 1472 | B | 1499.2 | yes |
| 11 | 1151 | D | 1173.0 | no (grade D) |
| 12 | 892 | D | 1051.9 | no (grade D) |
| 13 | 3065 | B | 3202.5 | yes |
| 14 | 1142 | D | 1160.2 | no (grade D) |
| 15 | 822 | B | 819.2 | yes |

### acetaldehyde, pbe0-d3bj

| Mode | Fundamental (cm-1) | Grade | Harmonic (cm-1) | In fit |
|---|---|---|---|---|
| 1 | 3005 | C | 3169.1 | yes |
| 2 | 2917 | D | 3045.7 | no (grade D) |
| 3 | 2822 | C | 2889.7 | yes |
| 4 | 1743 | C | 1847.0 | yes |
| 5 | 1441 | C | 1460.3 | yes |
| 6 | 1400 | C | 1422.7 | yes |
| 7 | 1352 | C | 1369.0 | yes |
| 8 | 1113 | C | 1137.1 | yes |
| 9 | 919 | C | 1134.6 | yes |
| 10 | 509 | C | 509.3 | yes |
| 11 | 2967 | C | 3111.0 | yes |
| 12 | 1420 | C | 1451.1 | yes |
| 13 | 867 | C | 898.3 | yes |
| 14 | 763 | C | 770.8 | yes |
| 15 | 150 | C | 160.1 | yes |

### ethane, pbe0-d3bj

| Mode | Fundamental (cm-1) | Grade | Harmonic (cm-1) | In fit |
|---|---|---|---|---|
| 1 | 2954 | B | 3049.7 | yes |
| 2 | 1388 | B | 1417.5 | yes |
| 3 | 995 | A | 1026.2 | yes |
| 4 | 289 | B | 309.3 | yes |
| 5 | 2896 | B | 3049.0 | yes |
| 6 | 1379 | A | 1398.5 | yes |
| 7 | 2969 | A | 3105.6 | yes |
| 8 | 1468 | A | 1495.5 | yes |
| 9 | 1190 | E | 1216.8 | no (grade E) |
| 10 | 2985 | A | 3131.0 | yes |
| 11 | 1469 | C | 1496.7 | yes |
| 12 | 822 | A | 822.0 | yes |

### dimethyl-ether, pbe0-d3bj

| Mode | Fundamental (cm-1) | Grade | Harmonic (cm-1) | In fit |
|---|---|---|---|---|
| 1 | 2996 | B | 3134.5 | yes |
| 2 | 2817 | B | 2977.3 | yes |
| 3 | 1464 | D | 1483.8 | no (grade D) |
| 4 | 1452 | D | 1453.7 | no (grade D) |
| 5 | 1244 | B | 1270.7 | yes |
| 6 | 928 | B | 977.7 | yes |
| 7 | 418 | C | 413.1 | yes |
| 8 | 2952 | C | 3034.0 | no (condensed-phase value) |
| 9 | 1464 | D | 1483.9 | no (grade D) |
| 10 | 1150 | C | 1163.4 | no (condensed-phase value) |
| 11 | 203 | E | 213.8 | no (grade E) |
| 12 | 2996 | B | 3135.9 | yes |
| 13 | 2817 | B | 2988.7 | yes |
| 14 | 1464 | D | 1490.8 | no (grade D) |
| 15 | 1452 | D | 1475.1 | no (grade D) |
| 16 | 1227 | C | 1225.4 | no (condensed-phase value) |
| 17 | 1102 | B | 1133.7 | yes |
| 18 | 2925 | B | 3027.9 | yes |
| 19 | 1464 | D | 1510.2 | no (grade D) |
| 20 | 1179 | B | 1194.6 | yes |
| 21 | 242 | C | 248.7 | yes |

### allene, pbe0-d3bj

| Mode | Fundamental (cm-1) | Grade | Harmonic (cm-1) | In fit |
|---|---|---|---|---|
| 1 | 3015 | A | 3149.7 | yes |
| 2 | 1443 | A | 1477.0 | yes |
| 3 | 1073 | A | 1119.9 | yes |
| 4 | 865 | C | 885.3 | yes |
| 5 | 3007 | A | 3146.1 | yes |
| 6 | 1957 | C | 2071.4 | yes |
| 7 | 1398 | C | 1414.4 | yes |
| 8 | 3086 | A | 3226.8 | yes |
| 9 | 999 | A | 1009.6 | yes |
| 10 | 841 | A | 870.1 | yes |
| 11 | 355 | A | 376.1 | yes |

### propyne, pbe0-d3bj

| Mode | Fundamental (cm-1) | Grade | Harmonic (cm-1) | In fit |
|---|---|---|---|---|
| 1 | 3334 | C | 3485.3 | yes |
| 2 | 2918 | E | 3051.9 | no (grade E) |
| 3 | 2142 | A | 2246.8 | yes |
| 4 | 1382 | D | 1403.9 | no (grade D) |
| 5 | 931 | C | 963.3 | yes |
| 6 | 3008 | A | 3122.8 | yes |
| 7 | 1452 | B | 1468.4 | yes |
| 8 | 1053 | A | 1047.5 | yes |
| 9 | 633 | C | 671.9 | yes |
| 10 | 328 | C | 353.0 | yes |

### cyclopropane, pbe0-d3bj

| Mode | Fundamental (cm-1) | Grade | Harmonic (cm-1) | In fit |
|---|---|---|---|---|
| 1 | 3038 | C | 3159.1 | yes |
| 2 | 1479 | D | 1519.9 | no (grade D) |
| 3 | 1188 | C | 1210.7 | yes |
| 4 | 1126 | D | 1154.0 | no (grade D) |
| 5 | 1070 | D | 1088.0 | no (grade D) |
| 6 | 3103 | C | 3250.6 | yes |
| 7 | 854 | C | 858.6 | yes |
| 8 | 3025 | C | 3151.3 | yes |
| 9 | 1438 | C | 1466.1 | yes |
| 10 | 1029 | C | 1054.2 | yes |
| 11 | 866 | C | 915.3 | yes |
| 12 | 3082 | C | 3229.2 | yes |
| 13 | 1188 | C | 1224.4 | yes |
| 14 | 739 | C | 741.1 | yes |

### Dipole moments by molecule, wb97x-v (debye)

| Molecule | Reference | Workbench | Deviation | Source |
|---|---|---|---|---|
| water | 1.857 | 2.074 | 0.217 | 1991Sho/Ebe:5875-5882 |
| ammonia | 1.476 | 1.694 | 0.218 | 1970Shi:3572-3576 |
| carbon-dioxide | 0.000 | 0.000 | 0.000 | NSRDS-NBS10 |
| hydrogen-cyanide | 2.980 | 3.071 | 0.091 | NSRDS-NBS10 |
| formaldehyde | 2.332 | 2.396 | 0.064 | 2003The/Cal:8910-8915 |
| methane | 0.000 | 0.000 | 0.000 | NSRDS-NBS10 |
| carbon-tetrafluoride | 0.000 | 0.000 | 0.000 | NSRDS-NBS10 |
| fluoromethane | 1.847 | 1.862 | 0.015 | 1974Hel/Hel(II/6) |
| chloromethane | 1.870 | 1.945 | 0.075 | NSRDS-NBS10 |
| formic-acid | 1.410 | 1.537 | 0.127 | 1984Gra/Gub |
| methanol | 1.672 | 1.721 | 0.049 | 1981Sas/Lee:228-230 |
| methylamine | 1.310 | 1.383 | 0.073 | NSRDS-NBS10 |
| acetylene | 0.000 | 0.000 | 0.000 | NSRDS-NBS10 |
| ethylene | 0.000 | 0.000 | 0.000 | NSRDS-NBS10 |
| acetonitrile | 3.919 | 4.019 | 0.100 | 1974Hel/Hel(II/6) |
| ethylene-oxide | 1.890 | 1.928 | 0.038 | NSRDS-NBS10 |
| acetaldehyde | 2.750 | 2.843 | 0.093 | 1978Tur/Cox:533-559 |
| ethane | 0.000 | 0.000 | 0.000 | NSRDS-NBS10 |
| dimethyl-ether | 1.302 | 1.289 | -0.013 | 1963BLu/Kas:2753-2760 |
| allene | 0.000 | 0.000 | 0.000 | NSRDS-NBS10 |
| propyne | 0.780 | 0.795 | 0.015 | NSRDS-NBS10 |
| cyclopropane | 0.000 | 0.000 | 0.000 | NSRDS-NBS10 |

### Geometry by molecule, wb97x-v (Å or degrees)

| Molecule | Coordinate | Structure type | Reference | Workbench | Deviation | Source |
|---|---|---|---|---|---|---|
| water | rOH (distance) | equilibrium | 0.9580 | 0.9614 | 0.0034 | 1979Hoy/Bun:1 |
| water | aHOH (angle) | equilibrium | 104.4776 | 105.1980 | 0.7204 | 1979Hoy/Bun:1 |
| ammonia | rNH (distance) | not stated | 1.0120 | 1.0137 | 0.0017 | 1966Herzberg |
| ammonia | aHNH (angle) | not stated | 106.6700 | 107.3056 | 0.6356 | 1966Herzberg |
| carbon-dioxide | rCO (distance) | not stated | 1.1620 | 1.1593 | -0.0027 | 1966Herzberg |
| carbon-dioxide | aOCO (angle) | not stated | 180.0000 | 180.0000 | 0.0000 | 1966Herzberg |
| hydrogen-cyanide | rCH (distance) | not stated | 1.0640 | 1.0700 | 0.0060 | 1966Herzberg |
| hydrogen-cyanide | rCN (distance) | not stated | 1.1560 | 1.1457 | -0.0103 | 1966Herzberg |
| hydrogen-cyanide | aHCN (angle) | not stated | 180.0000 | 180.0000 | 0.0000 | 1966Herzberg |
| formaldehyde | rCH (distance) | not stated | 1.1110 | 1.1080 | -0.0030 | Gurvich |
| formaldehyde | rCO (distance) | not stated | 1.2050 | 1.1993 | -0.0057 | Gurvich |
| formaldehyde | aHCH (angle) | not stated | 116.1330 | 116.2529 | 0.1199 | Gurvich |
| formaldehyde | aHCO (angle) | not stated | 121.9000 | 121.8749 | -0.0251 | Gurvich |
| methane | rCH (distance) | equilibrium | 1.0870 | 1.0911 | 0.0041 | 1979Hir:213 |
| methane | aHCH (angle) | not stated | 109.4710 | 109.4712 | 0.0002 | 1974sve/kov |
| carbon-tetrafluoride | rCF (distance) | not stated | 1.3150 | 1.3232 | 0.0082 | 1998Kuc |
| carbon-tetrafluoride | aFCF (angle) | not stated | 109.4712 | 109.4712 | 0.0000 |  |
| fluoromethane | rCH (distance) | not stated | 1.0870 | 1.0930 | 0.0060 | 1999Dem/Bre:129 |
| fluoromethane | rCF (distance) | not stated | 1.3830 | 1.3855 | 0.0025 | 1999Dem/Bre:129 |
| fluoromethane | aHCH (angle) | not stated | 110.2000 | 110.1017 | -0.0983 | 1999Dem/Bre:129 |
| fluoromethane | aHCF (angle) | not stated | 108.7300 | 108.8331 | 0.1031 | 1999Dem/Bre:129 |
| chloromethane | rCCl (distance) | not stated | 1.7850 | 1.7765 | -0.0085 | 1973Dun/McK:232 |
| chloromethane | rCH (distance) | not stated | 1.0900 | 1.0884 | -0.0016 | 1973Dun/McK:232 |
| chloromethane | aHCCl (angle) | not stated | 108.1600 | 108.6223 | 0.4623 | 1973Dun/McK:232 |
| chloromethane | aHCH (angle) | not stated | 110.7500 | 110.3066 | -0.4434 | 1973Dun/McK:232 |
| formic-acid | rCO (distance) | not stated | 1.2020 | 1.1970 | -0.0050 | 1966Herzberg |
| formic-acid | rCO (distance) | not stated | 1.3430 | 1.3417 | -0.0013 | 1966Herzberg |
| formic-acid | rCH (distance) | not stated | 1.0970 | 1.0991 | 0.0021 | 1966Herzberg |
| formic-acid | rOH (distance) | not stated | 0.9720 | 0.9703 | -0.0017 | 1966Herzberg |
| formic-acid | aOCO (angle) | not stated | 124.9000 | 124.8178 | -0.0822 | 1966Herzberg |
| formic-acid | aHCO (angle) | not stated | 124.1000 | 125.1773 | 1.0773 | 1966Herzberg |
| formic-acid | aHOC (angle) | not stated | 106.3000 | 107.2008 | 0.9008 | 1966Herzberg |
| methanol | rOH (distance) | not stated | 0.9560 | 0.9608 | 0.0048 | 1955Ven/Gor:1200 |
| methanol | rCO (distance) | not stated | 1.4270 | 1.4179 | -0.0091 | 1955Ven/Gor:1200 |
| methanol | rCH (distance) | not stated | 1.0960 | 1.0913 | -0.0047 | 1955Ven/Gor:1200 |
| methanol | aHCH (angle) | not stated | 109.0300 | 108.3625 | -0.6675 | 1955Ven/Gor:1200 |
| methanol | aHOC (angle) | not stated | 108.8700 | 108.4573 | -0.4127 | 1955Ven/Gor:1200 |
| methanol | dHCOH (dihedral) | not stated | 180.0000 | -180.0000 | 0.0000 | 1955Ven/Gor:1200 |
| acetylene | rCH (distance) | mass-dependent | 1.0630 | 1.0666 | 0.0036 | 1998Kuc |
| acetylene | rCC (distance) | mass-dependent | 1.2030 | 1.1965 | -0.0065 | 1998Kuc |
| acetylene | aHCC (angle) | not stated | 180.0000 | 180.0000 | 0.0000 | 1966Herzberg |
| ethylene | rCC (distance) | not stated | 1.3390 | 1.3247 | -0.0143 | 1966Herzberg |
| ethylene | rCH (distance) | not stated | 1.0860 | 1.0860 | -0.0000 | 1966Herzberg |
| ethylene | aHCH (angle) | not stated | 117.6000 | 116.7796 | -0.8204 | 1966Herzberg |
| ethylene | aHCC (angle) | not stated | 121.2000 | 121.6092 | 0.4092 | 1966Herzberg |
| acetonitrile | rCN (distance) | not stated | 1.1570 | 1.1485 | -0.0085 | 1966Herzberg |
| acetonitrile | rCC (distance) | not stated | 1.4580 | 1.4617 | 0.0037 | 1966Herzberg |
| acetonitrile | rCH (distance) | not stated | 1.1040 | 1.0914 | -0.0126 | 1966Herzberg |
| acetonitrile | aHCH (angle) | not stated | 109.5000 | 109.0999 | -0.4001 | 1966Herzberg |
| acetonitrile | aHCC (angle) | not stated | 109.4400 | 109.8622 | 0.4222 | 1966Herzberg |
| ethylene-oxide | rCC (distance) | not stated | 1.4590 | 1.4618 | 0.0028 | 1995Kuchitsu(II/23) |
| ethylene-oxide | rCO (distance) | not stated | 1.4250 | 1.4215 | -0.0035 | 1995Kuchitsu(II/23) |
| ethylene-oxide | rCH (distance) | not stated | 1.0840 | 1.0879 | 0.0039 | 1995Kuchitsu(II/23) |
| ethylene-oxide | aCOC (angle) | not stated | 61.5940 | 61.8881 | 0.2941 | 1995Kuchitsu(II/23) |
| ethylene-oxide | aHCH (angle) | not stated | 116.7500 | 115.7233 | -1.0267 | 1995Kuchitsu(II/23) |
| ethylene-oxide | aHCC (angle) | not stated | 119.0780 | 119.5111 | 0.4331 | 1995Kuchitsu(II/23) |
| ethylene-oxide | aHCO (angle) | not stated | 114.7040 | 115.1950 | 0.4910 | 1995Kuchitsu(II/23) |
| ethylene-oxide | dHCCO (dihedral) | not stated | 103.0170 | -103.3553 | 153.6277 | 1995Kuchitsu(II/23) |
| ethylene-oxide | aCCO (angle) | not stated | 59.2000 | 59.0559 | -0.1441 | 1995Kuchitsu(II/23) |
| ethane | rCC (distance) | not stated | 1.5360 | 1.5265 | -0.0095 | 1966Herzberg |
| ethane | rCH (distance) | not stated | 1.0910 | 1.0939 | 0.0029 | 1966Herzberg |
| ethane | aHCH (angle) | not stated | 108.0000 | 107.6190 | -0.3810 | 1966Herzberg |
| ethane | aHCC (angle) | not stated | 110.9100 | 111.2651 | 0.3551 | 1966Herzberg |
| dimethyl-ether | rCO (distance) | substitution | 1.4110 | 1.4074 | -0.0036 | 2003Nii/Hay:65 |
| dimethyl-ether | rCH (distance) | substitution | 1.0850 | 1.0913 | 0.0063 | 2003Nii/Hay:65 |
| dimethyl-ether | rCH (distance) | substitution | 1.0990 | 1.1003 | 0.0013 | 2003Nii/Hay:65 |
| dimethyl-ether | aCOC (angle) | substitution | 111.2000 | 111.9144 | 0.7144 | 2003Nii/Hay:65 |
| dimethyl-ether | aHCO (angle) | substitution | 107.1200 | 107.5805 | 0.4605 | 2003Nii/Hay:65 |
| dimethyl-ether | aHCO (angle) | substitution | 111.0100 | 111.3242 | 0.3142 | 2003Nii/Hay:65 |
| dimethyl-ether | aHCH (angle) | substitution | 109.2100 | 109.0633 | -0.1467 | 2003Nii/Hay:65 |
| dimethyl-ether | aHCH (angle) | substitution | 108.0300 | 108.4395 | 0.4095 | 2003Nii/Hay:65 |
| allene | rCC (distance) | not stated | 1.3080 | 1.3027 | -0.0053 | 1966Herzberg |
| allene | rCH (distance) | not stated | 1.0870 | 1.0854 | -0.0016 | 1966Herzberg |
| allene | aHCH (angle) | not stated | 118.2000 | 118.1429 | -0.0571 | 1966Herzberg |
| allene | aHCC (angle) | not stated | 120.9000 | 120.9220 | 0.0220 | 1966Herzberg |
| propyne | rCH (distance) | not stated | 1.0960 | 1.0928 | -0.0032 | 1973Dun/McK:232 |
| propyne | rCH (distance) | not stated | 1.0600 | 1.0659 | 0.0059 | 1973Dun/McK:232 |
| propyne | rCC (distance) | not stated | 1.4600 | 1.4627 | 0.0027 | 1973Dun/McK:232 |
| propyne | rCC (distance) | not stated | 1.2070 | 1.1989 | -0.0081 | 1973Dun/McK:232 |
| propyne | aHCH (angle) | not stated | 108.2800 | 108.3362 | 0.0562 | 1966Herzberg |
| propyne | aHCC (angle) | not stated | 110.6300 | 110.5836 | -0.0464 | 1973Dun/McK:232 |
| cyclopropane | rCC (distance) | equilibrium | 1.5010 | 1.5021 | 0.0011 | 1998Kuc |
| cyclopropane | rCH (distance) | equilibrium | 1.0830 | 1.0841 | 0.0011 | 1998Kuc |
| cyclopropane | aHCH (angle) | equilibrium | 114.5000 | 114.4558 | -0.0442 | 1998Kuc |
| cyclopropane | aCCC (angle) | not stated | 60.0000 | 59.9997 | -0.0003 | 1998Kuc |
| cyclopropane | aHCC (angle) | not stated | 117.9000 | 117.9553 | 0.0553 | 1998Kuc |

### water, wb97x-v

| Mode | Fundamental (cm-1) | Grade | Harmonic (cm-1) | In fit |
|---|---|---|---|---|
| 1 | 3657 | A | 3844.2 | yes |
| 2 | 1595 | A | 1623.5 | yes |
| 3 | 3756 | A | 3948.4 | yes |

### ammonia, wb97x-v

| Mode | Fundamental (cm-1) | Grade | Harmonic (cm-1) | In fit |
|---|---|---|---|---|
| 1 | 3337 | A | 3507.0 | yes |
| 2 | 950 | C | 1029.1 | yes |
| 3 | 3444 | A | 3630.6 | yes |
| 4 | 1627 | A | 1674.9 | yes |

### carbon-dioxide, wb97x-v

| Mode | Fundamental (cm-1) | Grade | Harmonic (cm-1) | In fit |
|---|---|---|---|---|
| 1 | 1333 | C | 1392.8 | yes |
| 2 | 667 | A | 688.6 | yes |
| 3 | 2349 | A | 2425.1 | yes |

### hydrogen-cyanide, wb97x-v

| Mode | Fundamental (cm-1) | Grade | Harmonic (cm-1) | In fit |
|---|---|---|---|---|
| 1 | 3311 | A | 3458.2 | yes |
| 2 | 712 | A | 786.5 | yes |
| 3 | 2097 | A | 2239.2 | yes |

### formaldehyde, wb97x-v

| Mode | Fundamental (cm-1) | Grade | Harmonic (cm-1) | In fit |
|---|---|---|---|---|
| 1 | 2783 | A | 2929.4 | yes |
| 2 | 1746 | A | 1850.1 | yes |
| 3 | 1500 | A | 1536.9 | yes |
| 4 | 2843 | A | 2992.6 | yes |
| 5 | 1249 | A | 1271.6 | yes |
| 6 | 1167 | A | 1213.5 | yes |

### methane, wb97x-v

| Mode | Fundamental (cm-1) | Grade | Harmonic (cm-1) | In fit |
|---|---|---|---|---|
| 1 | 2917 | A | 3051.8 | yes |
| 2 | 1534 | A | 1560.6 | yes |
| 3 | 3019 | A | 3168.2 | yes |
| 4 | 1306 | C | 1342.1 | yes |

### carbon-tetrafluoride, wb97x-v

| Mode | Fundamental (cm-1) | Grade | Harmonic (cm-1) | In fit |
|---|---|---|---|---|
| 1 | 909 | B | 918.0 | yes |
| 2 | 435 | B | 438.5 | yes |
| 3 | 1281 | D | 1293.4 | no (grade D) |
| 4 | 632 | B | 627.8 | yes |

### fluoromethane, wb97x-v

| Mode | Fundamental (cm-1) | Grade | Harmonic (cm-1) | In fit |
|---|---|---|---|---|
| 1 | 2930 | E | 3055.2 | no (grade E) |
| 2 | 1464 | A | 1493.0 | yes |
| 3 | 1049 | A | 1088.6 | yes |
| 4 | 3006 | A | 3143.2 | yes |
| 5 | 1467 | A | 1498.2 | yes |
| 6 | 1182 | A | 1200.4 | yes |

### chloromethane, wb97x-v

| Mode | Fundamental (cm-1) | Grade | Harmonic (cm-1) | In fit |
|---|---|---|---|---|
| 1 | 2937 | E | 3094.7 | no (grade E) |
| 2 | 1355 | A | 1397.7 | yes |
| 3 | 732 | A | 754.2 | yes |
| 4 | 3039 | B | 3194.0 | yes |
| 5 | 1452 | A | 1489.8 | yes |
| 6 | 1017 | A | 1039.4 | yes |

### formic-acid, wb97x-v

| Mode | Fundamental (cm-1) | Grade | Harmonic (cm-1) | In fit |
|---|---|---|---|---|
| 1 | 3570 | D | 3769.6 | no (grade D) |
| 2 | 2943 | C | 3085.2 | yes |
| 3 | 1770 | C | 1850.9 | yes |
| 4 | 1387 | C | 1406.9 | yes |
| 5 | 1229 | C | 1317.1 | yes |
| 6 | 1105 | C | 1152.9 | yes |
| 7 | 625 | C | 636.0 | yes |
| 8 | 1033 | C | 1068.5 | yes |
| 9 | 638 | C | 682.6 | yes |

### methanol, wb97x-v

| Mode | Fundamental (cm-1) | Grade | Harmonic (cm-1) | In fit |
|---|---|---|---|---|
| 1 | 3681 | A | 3876.2 | yes |
| 2 | 3000 | C | 3142.4 | yes |
| 3 | 2844 | A | 3020.5 | yes |
| 4 | 1477 | B | 1501.0 | yes |
| 5 | 1455 | A | 1486.4 | yes |
| 6 | 1345 | B | 1375.2 | yes |
| 7 | 1060 | D | 1102.0 | no (grade D) |
| 8 | 1033 | A | 1067.5 | yes |
| 9 | 2960 | C | 3074.6 | yes |
| 10 | 1477 | B | 1513.8 | yes |
| 11 | 1165 | C | 1177.3 | no (condensed-phase value) |
| 12 | 295 | - | 300.6 | no (no grade) |

### methylamine, wb97x-v

| Mode | Fundamental (cm-1) | Grade | Harmonic (cm-1) | In fit |
|---|---|---|---|---|
| 1 | 3361 | B | 3536.3 | yes |
| 2 | 2961 | B | 3092.4 | yes |
| 3 | 2820 | B | 3006.5 | yes |
| 4 | 1623 | B | 1670.9 | yes |
| 5 | 1473 | B | 1502.3 | yes |
| 6 | 1430 | B | 1463.3 | yes |
| 7 | 1130 | A | 1086.8 | yes |
| 8 | 1044 | A | 976.8 | yes |
| 9 | 780 | A | 838.6 | yes |
| 10 | 3427 | C | 3612.5 | yes |
| 11 | 2985 | C | 3129.6 | yes |
| 12 | 1485 | D | 1521.3 | no (grade D) |
| 13 | 1419 | D | 1351.8 | no (grade D) |
| 14 | 1195 | D | 1174.6 | no (grade D) |
| 15 | 268 | B | 298.6 | yes |

### acetylene, wb97x-v

| Mode | Fundamental (cm-1) | Grade | Harmonic (cm-1) | In fit |
|---|---|---|---|---|
| 1 | 3374 | C | 3522.6 | yes |
| 2 | 1974 | C | 2099.9 | yes |
| 3 | 3289 | B | 3420.1 | yes |
| 4 | 612 | C | 689.1 | yes |
| 5 | 730 | A | 785.1 | yes |

### ethylene, wb97x-v

| Mode | Fundamental (cm-1) | Grade | Harmonic (cm-1) | In fit |
|---|---|---|---|---|
| 1 | 3026 | B | 3168.5 | yes |
| 2 | 1623 | D | 1720.1 | no (grade D) |
| 3 | 1342 | B | 1387.8 | yes |
| 4 | 1023 | E | 1070.4 | no (grade E) |
| 5 | 3103 | B | 3227.2 | yes |
| 6 | 1236 | C | 1247.6 | no (condensed-phase value) |
| 7 | 949 | A | 1007.2 | yes |
| 8 | 943 | C | 992.1 | no (condensed-phase value) |
| 9 | 3106 | B | 3252.4 | yes |
| 10 | 826 | A | 834.0 | yes |
| 11 | 2989 | A | 3149.2 | yes |
| 12 | 1444 | B | 1476.6 | yes |

### acetonitrile, wb97x-v

| Mode | Fundamental (cm-1) | Grade | Harmonic (cm-1) | In fit |
|---|---|---|---|---|
| 1 | 2954 | A | 3083.8 | yes |
| 2 | 2267 | A | 2412.3 | yes |
| 3 | 1385 | C | 1417.5 | no (comment OC) |
| 4 | 920 | A | 938.8 | yes |
| 5 | 3009 | A | 3166.0 | yes |
| 6 | 1448 | D | 1479.3 | no (grade D) |
| 7 | 1041 | A | 1066.2 | yes |
| 8 | 362 | B | 389.6 | yes |

### ethylene-oxide, wb97x-v

| Mode | Fundamental (cm-1) | Grade | Harmonic (cm-1) | In fit |
|---|---|---|---|---|
| 1 | 3006 | C | 3113.6 | yes |
| 2 | 1498 | B | 1555.7 | yes |
| 3 | 1271 | B | 1179.9 | yes |
| 4 | 1120 | D | 1172.4 | no (grade D) |
| 5 | 877 | B | 931.3 | yes |
| 6 | 3063 | D | 3196.7 | no (grade D) |
| 7 | 1300 | E | 1329.3 | no (grade E) |
| 8 | 860 | E | 907.6 | no (grade E) |
| 9 | 3006 | C | 3122.0 | yes |
| 10 | 1472 | B | 1508.8 | yes |
| 11 | 1151 | D | 1179.7 | no (grade D) |
| 12 | 892 | D | 1055.6 | no (grade D) |
| 13 | 3065 | B | 3211.6 | yes |
| 14 | 1142 | D | 1176.9 | no (grade D) |
| 15 | 822 | B | 823.3 | yes |

### acetaldehyde, wb97x-v

| Mode | Fundamental (cm-1) | Grade | Harmonic (cm-1) | In fit |
|---|---|---|---|---|
| 1 | 3005 | C | 3173.5 | yes |
| 2 | 2917 | D | 3056.5 | no (grade D) |
| 3 | 2822 | C | 2921.1 | yes |
| 4 | 1743 | C | 1849.3 | yes |
| 5 | 1441 | C | 1474.4 | yes |
| 6 | 1400 | C | 1429.5 | yes |
| 7 | 1352 | C | 1387.7 | yes |
| 8 | 1113 | C | 1145.6 | yes |
| 9 | 919 | C | 1140.2 | yes |
| 10 | 509 | C | 511.2 | yes |
| 11 | 2967 | C | 3123.0 | yes |
| 12 | 1420 | C | 1464.9 | yes |
| 13 | 867 | C | 902.4 | yes |
| 14 | 763 | C | 779.1 | yes |
| 15 | 150 | C | 153.2 | yes |

### ethane, wb97x-v

| Mode | Fundamental (cm-1) | Grade | Harmonic (cm-1) | In fit |
|---|---|---|---|---|
| 1 | 2954 | B | 3056.8 | yes |
| 2 | 1388 | B | 1434.2 | yes |
| 3 | 995 | A | 1023.3 | yes |
| 4 | 289 | B | 304.7 | yes |
| 5 | 2896 | B | 3054.5 | yes |
| 6 | 1379 | A | 1410.4 | yes |
| 7 | 2969 | A | 3111.8 | yes |
| 8 | 1468 | A | 1505.7 | yes |
| 9 | 1190 | E | 1225.5 | no (grade E) |
| 10 | 2985 | A | 3135.0 | yes |
| 11 | 1469 | C | 1507.5 | yes |
| 12 | 822 | A | 826.1 | yes |

### dimethyl-ether, wb97x-v

| Mode | Fundamental (cm-1) | Grade | Harmonic (cm-1) | In fit |
|---|---|---|---|---|
| 1 | 2996 | B | 3142.6 | yes |
| 2 | 2817 | B | 2991.7 | yes |
| 3 | 1464 | D | 1495.0 | no (grade D) |
| 4 | 1452 | D | 1463.3 | no (grade D) |
| 5 | 1244 | B | 1276.2 | yes |
| 6 | 928 | B | 974.2 | yes |
| 7 | 418 | C | 418.3 | yes |
| 8 | 2952 | C | 3049.0 | no (condensed-phase value) |
| 9 | 1464 | D | 1496.3 | no (grade D) |
| 10 | 1150 | C | 1168.3 | no (condensed-phase value) |
| 11 | 203 | E | 208.2 | no (grade E) |
| 12 | 2996 | B | 3144.7 | yes |
| 13 | 2817 | B | 3002.1 | yes |
| 14 | 1464 | D | 1500.9 | no (grade D) |
| 15 | 1452 | D | 1486.8 | no (grade D) |
| 16 | 1227 | C | 1229.6 | no (condensed-phase value) |
| 17 | 1102 | B | 1134.8 | yes |
| 18 | 2925 | B | 3044.0 | yes |
| 19 | 1464 | D | 1518.4 | no (grade D) |
| 20 | 1179 | B | 1199.7 | yes |
| 21 | 242 | C | 251.5 | yes |

### allene, wb97x-v

| Mode | Fundamental (cm-1) | Grade | Harmonic (cm-1) | In fit |
|---|---|---|---|---|
| 1 | 3015 | A | 3162.0 | yes |
| 2 | 1443 | A | 1492.9 | yes |
| 3 | 1073 | A | 1120.4 | yes |
| 4 | 865 | C | 893.6 | yes |
| 5 | 3007 | A | 3160.0 | yes |
| 6 | 1957 | C | 2079.8 | yes |
| 7 | 1398 | C | 1428.8 | yes |
| 8 | 3086 | A | 3243.1 | yes |
| 9 | 999 | A | 1023.8 | yes |
| 10 | 841 | A | 889.7 | yes |
| 11 | 355 | A | 379.0 | yes |

### propyne, wb97x-v

| Mode | Fundamental (cm-1) | Grade | Harmonic (cm-1) | In fit |
|---|---|---|---|---|
| 1 | 3334 | C | 3478.0 | yes |
| 2 | 2918 | E | 3068.1 | no (grade E) |
| 3 | 2142 | A | 2263.8 | yes |
| 4 | 1382 | D | 1419.8 | no (grade D) |
| 5 | 931 | C | 950.4 | yes |
| 6 | 3008 | A | 3140.9 | yes |
| 7 | 1452 | B | 1484.2 | yes |
| 8 | 1053 | A | 1060.9 | yes |
| 9 | 633 | C | 706.0 | yes |
| 10 | 328 | C | 357.5 | yes |

### cyclopropane, wb97x-v

| Mode | Fundamental (cm-1) | Grade | Harmonic (cm-1) | In fit |
|---|---|---|---|---|
| 1 | 3038 | C | 3165.4 | yes |
| 2 | 1479 | D | 1537.3 | no (grade D) |
| 3 | 1188 | C | 1218.4 | yes |
| 4 | 1126 | D | 1160.9 | no (grade D) |
| 5 | 1070 | D | 1104.5 | no (grade D) |
| 6 | 3103 | C | 3252.9 | yes |
| 7 | 854 | C | 861.4 | yes |
| 8 | 3025 | C | 3155.0 | yes |
| 9 | 1438 | C | 1478.2 | yes |
| 10 | 1029 | C | 1073.2 | yes |
| 11 | 866 | C | 918.9 | yes |
| 12 | 3082 | C | 3232.7 | yes |
| 13 | 1188 | C | 1228.5 | yes |
| 14 | 739 | C | 748.6 | yes |

### Dipole moments by molecule, hf (debye)

| Molecule | Reference | Workbench | Deviation | Source |
|---|---|---|---|---|
| water | 1.857 | 2.111 | 0.254 | 1991Sho/Ebe:5875-5882 |
| ammonia | 1.476 | 1.676 | 0.200 | 1970Shi:3572-3576 |
| carbon-dioxide | 0.000 | 0.000 | 0.000 | NSRDS-NBS10 |
| hydrogen-cyanide | 2.980 | 3.259 | 0.279 | NSRDS-NBS10 |
| formaldehyde | 2.332 | 2.679 | 0.347 | 2003The/Cal:8910-8915 |
| methane | 0.000 | 0.000 | 0.000 | NSRDS-NBS10 |
| carbon-tetrafluoride | 0.000 | 0.000 | 0.000 | NSRDS-NBS10 |
| fluoromethane | 1.847 | 1.960 | 0.113 | 1974Hel/Hel(II/6) |
| chloromethane | 1.870 | 2.138 | 0.268 | NSRDS-NBS10 |
| formic-acid | 1.410 | 1.707 | 0.297 | 1984Gra/Gub |
| methanol | 1.672 | 1.773 | 0.101 | 1981Sas/Lee:228-230 |
| methylamine | 1.310 | 1.385 | 0.075 | NSRDS-NBS10 |
| acetylene | 0.000 | 0.000 | 0.000 | NSRDS-NBS10 |
| ethylene | 0.000 | 0.000 | 0.000 | NSRDS-NBS10 |
| acetonitrile | 3.919 | 4.177 | 0.258 | 1974Hel/Hel(II/6) |
| ethylene-oxide | 1.890 | 2.075 | 0.185 | NSRDS-NBS10 |
| acetaldehyde | 2.750 | 3.053 | 0.303 | 1978Tur/Cox:533-559 |
| ethane | 0.000 | 0.000 | 0.000 | NSRDS-NBS10 |
| dimethyl-ether | 1.302 | 1.344 | 0.042 | 1963BLu/Kas:2753-2760 |
| allene | 0.000 | 0.000 | 0.000 | NSRDS-NBS10 |
| propyne | 0.780 | 0.770 | -0.010 | NSRDS-NBS10 |
| cyclopropane | 0.000 | 0.000 | 0.000 | NSRDS-NBS10 |

### Geometry by molecule, hf (Å or degrees)

| Molecule | Coordinate | Structure type | Reference | Workbench | Deviation | Source |
|---|---|---|---|---|---|---|
| water | rOH (distance) | equilibrium | 0.9580 | 0.9420 | -0.0160 | 1979Hoy/Bun:1 |
| water | aHOH (angle) | equilibrium | 104.4776 | 106.5079 | 2.0303 | 1979Hoy/Bun:1 |
| ammonia | rNH (distance) | not stated | 1.0120 | 0.9992 | -0.0128 | 1966Herzberg |
| ammonia | aHNH (angle) | not stated | 106.6700 | 108.1724 | 1.5024 | 1966Herzberg |
| carbon-dioxide | rCO (distance) | not stated | 1.1620 | 1.1354 | -0.0266 | 1966Herzberg |
| carbon-dioxide | aOCO (angle) | not stated | 180.0000 | 180.0000 | 0.0000 | 1966Herzberg |
| hydrogen-cyanide | rCH (distance) | not stated | 1.0640 | 1.0580 | -0.0060 | 1966Herzberg |
| hydrogen-cyanide | rCN (distance) | not stated | 1.1560 | 1.1241 | -0.0319 | 1966Herzberg |
| hydrogen-cyanide | aHCN (angle) | not stated | 180.0000 | 180.0000 | 0.0000 | 1966Herzberg |
| formaldehyde | rCH (distance) | not stated | 1.1110 | 1.0937 | -0.0173 | Gurvich |
| formaldehyde | rCO (distance) | not stated | 1.2050 | 1.1773 | -0.0277 | Gurvich |
| formaldehyde | aHCH (angle) | not stated | 116.1330 | 115.9838 | -0.1492 | Gurvich |
| formaldehyde | aHCO (angle) | not stated | 121.9000 | 122.0077 | 0.1077 | Gurvich |
| methane | rCH (distance) | equilibrium | 1.0870 | 1.0828 | -0.0042 | 1979Hir:213 |
| methane | aHCH (angle) | not stated | 109.4710 | 109.4712 | 0.0002 | 1974sve/kov |
| carbon-tetrafluoride | rCF (distance) | not stated | 1.3150 | 1.2955 | -0.0195 | 1998Kuc |
| carbon-tetrafluoride | aFCF (angle) | not stated | 109.4712 | 109.4712 | 0.0000 |  |
| fluoromethane | rCH (distance) | not stated | 1.0870 | 1.0817 | -0.0053 | 1999Dem/Bre:129 |
| fluoromethane | rCF (distance) | not stated | 1.3830 | 1.3607 | -0.0223 | 1999Dem/Bre:129 |
| fluoromethane | aHCH (angle) | not stated | 110.2000 | 110.0096 | -0.1904 | 1999Dem/Bre:129 |
| fluoromethane | aHCF (angle) | not stated | 108.7300 | 108.9273 | 0.1973 | 1999Dem/Bre:129 |
| chloromethane | rCCl (distance) | not stated | 1.7850 | 1.7821 | -0.0029 | 1973Dun/McK:232 |
| chloromethane | rCH (distance) | not stated | 1.0900 | 1.0771 | -0.0129 | 1973Dun/McK:232 |
| chloromethane | aHCCl (angle) | not stated | 108.1600 | 108.3165 | 0.1565 | 1973Dun/McK:232 |
| chloromethane | aHCH (angle) | not stated | 110.7500 | 110.6008 | -0.1492 | 1973Dun/McK:232 |
| formic-acid | rCO (distance) | not stated | 1.2020 | 1.1754 | -0.0266 | 1966Herzberg |
| formic-acid | rCO (distance) | not stated | 1.3430 | 1.3190 | -0.0240 | 1966Herzberg |
| formic-acid | rCH (distance) | not stated | 1.0970 | 1.0854 | -0.0116 | 1966Herzberg |
| formic-acid | rOH (distance) | not stated | 0.9720 | 0.9483 | -0.0237 | 1966Herzberg |
| formic-acid | aOCO (angle) | not stated | 124.9000 | 124.9431 | 0.0431 | 1966Herzberg |
| formic-acid | aHCO (angle) | not stated | 124.1000 | 124.5281 | 0.4281 | 1966Herzberg |
| formic-acid | aHOC (angle) | not stated | 106.3000 | 109.2787 | 2.9787 | 1966Herzberg |
| methanol | rOH (distance) | not stated | 0.9560 | 0.9407 | -0.0153 | 1955Ven/Gor:1200 |
| methanol | rCO (distance) | not stated | 1.4270 | 1.3982 | -0.0288 | 1955Ven/Gor:1200 |
| methanol | rCH (distance) | not stated | 1.0960 | 1.0808 | -0.0152 | 1955Ven/Gor:1200 |
| methanol | aHCH (angle) | not stated | 109.0300 | 108.3966 | -0.6334 | 1955Ven/Gor:1200 |
| methanol | aHOC (angle) | not stated | 108.8700 | 110.0407 | 1.1707 | 1955Ven/Gor:1200 |
| methanol | dHCOH (dihedral) | not stated | 180.0000 | -180.0000 | 0.0000 | 1955Ven/Gor:1200 |
| acetylene | rCH (distance) | mass-dependent | 1.0630 | 1.0551 | -0.0079 | 1998Kuc |
| acetylene | rCC (distance) | mass-dependent | 1.2030 | 1.1803 | -0.0227 | 1998Kuc |
| acetylene | aHCC (angle) | not stated | 180.0000 | 180.0000 | 0.0000 | 1966Herzberg |
| ethylene | rCC (distance) | not stated | 1.3390 | 1.3140 | -0.0250 | 1966Herzberg |
| ethylene | rCH (distance) | not stated | 1.0860 | 1.0750 | -0.0110 | 1966Herzberg |
| ethylene | aHCH (angle) | not stated | 117.6000 | 116.6598 | -0.9402 | 1966Herzberg |
| ethylene | aHCC (angle) | not stated | 121.2000 | 121.6703 | 0.4703 | 1966Herzberg |
| acetonitrile | rCN (distance) | not stated | 1.1570 | 1.1263 | -0.0307 | 1966Herzberg |
| acetonitrile | rCC (distance) | not stated | 1.4580 | 1.4641 | 0.0061 | 1966Herzberg |
| acetonitrile | rCH (distance) | not stated | 1.1040 | 1.0810 | -0.0230 | 1966Herzberg |
| acetonitrile | aHCH (angle) | not stated | 109.5000 | 109.2816 | -0.2184 | 1966Herzberg |
| acetonitrile | aHCC (angle) | not stated | 109.4400 | 109.6568 | 0.2168 | 1966Herzberg |
| ethylene-oxide | rCC (distance) | not stated | 1.4590 | 1.4498 | -0.0092 | 1995Kuchitsu(II/23) |
| ethylene-oxide | rCO (distance) | not stated | 1.4250 | 1.3979 | -0.0271 | 1995Kuchitsu(II/23) |
| ethylene-oxide | rCH (distance) | not stated | 1.0840 | 1.0760 | -0.0080 | 1995Kuchitsu(II/23) |
| ethylene-oxide | aCOC (angle) | not stated | 61.5940 | 62.4691 | 0.8751 | 1995Kuchitsu(II/23) |
| ethylene-oxide | aHCH (angle) | not stated | 116.7500 | 115.2906 | -1.4594 | 1995Kuchitsu(II/23) |
| ethylene-oxide | aHCC (angle) | not stated | 119.0780 | 119.8218 | 0.7438 | 1995Kuchitsu(II/23) |
| ethylene-oxide | aHCO (angle) | not stated | 114.7040 | 115.2859 | 0.5819 | 1995Kuchitsu(II/23) |
| ethylene-oxide | dHCCO (dihedral) | not stated | 103.0170 | -103.1894 | 153.7936 | 1995Kuchitsu(II/23) |
| ethylene-oxide | aCCO (angle) | not stated | 59.2000 | 58.7655 | -0.4345 | 1995Kuchitsu(II/23) |
| ethane | rCC (distance) | not stated | 1.5360 | 1.5242 | -0.0118 | 1966Herzberg |
| ethane | rCH (distance) | not stated | 1.0910 | 1.0848 | -0.0062 | 1966Herzberg |
| ethane | aHCH (angle) | not stated | 108.0000 | 107.6998 | -0.3002 | 1966Herzberg |
| ethane | aHCC (angle) | not stated | 110.9100 | 111.1894 | 0.2794 | 1966Herzberg |
| dimethyl-ether | rCO (distance) | substitution | 1.4110 | 1.3889 | -0.0221 | 2003Nii/Hay:65 |
| dimethyl-ether | rCH (distance) | substitution | 1.0850 | 1.0809 | -0.0041 | 2003Nii/Hay:65 |
| dimethyl-ether | rCH (distance) | substitution | 1.0990 | 1.0888 | -0.0102 | 2003Nii/Hay:65 |
| dimethyl-ether | aCOC (angle) | substitution | 111.2000 | 114.1580 | 2.9580 | 2003Nii/Hay:65 |
| dimethyl-ether | aHCO (angle) | substitution | 107.1200 | 107.8664 | 0.7464 | 2003Nii/Hay:65 |
| dimethyl-ether | aHCO (angle) | substitution | 111.0100 | 111.4478 | 0.4378 | 2003Nii/Hay:65 |
| dimethyl-ether | aHCH (angle) | substitution | 109.2100 | 108.8039 | -0.4061 | 2003Nii/Hay:65 |
| dimethyl-ether | aHCH (angle) | substitution | 108.0300 | 108.4066 | 0.3766 | 2003Nii/Hay:65 |
| allene | rCC (distance) | not stated | 1.3080 | 1.2919 | -0.0161 | 1966Herzberg |
| allene | rCH (distance) | not stated | 1.0870 | 1.0745 | -0.0125 | 1966Herzberg |
| allene | aHCH (angle) | not stated | 118.2000 | 118.0900 | -0.1100 | 1966Herzberg |
| allene | aHCC (angle) | not stated | 120.9000 | 120.9561 | 0.0561 | 1966Herzberg |
| propyne | rCH (distance) | not stated | 1.0960 | 1.0827 | -0.0133 | 1973Dun/McK:232 |
| propyne | rCH (distance) | not stated | 1.0600 | 1.0545 | -0.0055 | 1973Dun/McK:232 |
| propyne | rCC (distance) | not stated | 1.4600 | 1.4643 | 0.0043 | 1973Dun/McK:232 |
| propyne | rCC (distance) | not stated | 1.2070 | 1.1819 | -0.0251 | 1973Dun/McK:232 |
| propyne | aHCH (angle) | not stated | 108.2800 | 108.4956 | 0.2156 | 1966Herzberg |
| propyne | aHCC (angle) | not stated | 110.6300 | 110.4301 | -0.1999 | 1973Dun/McK:232 |
| cyclopropane | rCC (distance) | equilibrium | 1.5010 | 1.4956 | -0.0054 | 1998Kuc |
| cyclopropane | rCH (distance) | equilibrium | 1.0830 | 1.0740 | -0.0090 | 1998Kuc |
| cyclopropane | aHCH (angle) | equilibrium | 114.5000 | 114.2098 | -0.2902 | 1998Kuc |
| cyclopropane | aCCC (angle) | not stated | 60.0000 | 60.0000 | 0.0000 | 1998Kuc |
| cyclopropane | aHCC (angle) | not stated | 117.9000 | 118.0564 | 0.1564 | 1998Kuc |

### water, hf

| Mode | Fundamental (cm-1) | Grade | Harmonic (cm-1) | In fit |
|---|---|---|---|---|
| 1 | 3657 | A | 4110.1 | yes |
| 2 | 1595 | A | 1734.5 | yes |
| 3 | 3756 | A | 4212.1 | yes |

### ammonia, hf

| Mode | Fundamental (cm-1) | Grade | Harmonic (cm-1) | In fit |
|---|---|---|---|---|
| 1 | 3337 | A | 3682.2 | yes |
| 2 | 950 | C | 1099.0 | yes |
| 3 | 3444 | A | 3806.1 | yes |
| 4 | 1627 | A | 1791.7 | yes |

### carbon-dioxide, hf

| Mode | Fundamental (cm-1) | Grade | Harmonic (cm-1) | In fit |
|---|---|---|---|---|
| 1 | 1333 | C | 1511.4 | yes |
| 2 | 667 | A | 777.0 | yes |
| 3 | 2349 | A | 2555.6 | yes |

### hydrogen-cyanide, hf

| Mode | Fundamental (cm-1) | Grade | Harmonic (cm-1) | In fit |
|---|---|---|---|---|
| 1 | 3311 | A | 3611.5 | yes |
| 2 | 712 | A | 880.4 | yes |
| 3 | 2097 | A | 2410.3 | yes |

### formaldehyde, hf

| Mode | Fundamental (cm-1) | Grade | Harmonic (cm-1) | In fit |
|---|---|---|---|---|
| 1 | 2783 | A | 3086.2 | yes |
| 2 | 1746 | A | 1995.4 | yes |
| 3 | 1500 | A | 1651.1 | yes |
| 4 | 2843 | A | 3155.0 | yes |
| 5 | 1249 | A | 1369.5 | yes |
| 6 | 1167 | A | 1337.9 | yes |

### methane, hf

| Mode | Fundamental (cm-1) | Grade | Harmonic (cm-1) | In fit |
|---|---|---|---|---|
| 1 | 2917 | A | 3151.4 | yes |
| 2 | 1534 | A | 1664.3 | yes |
| 3 | 3019 | A | 3249.6 | yes |
| 4 | 1306 | C | 1453.0 | yes |

### carbon-tetrafluoride, hf

| Mode | Fundamental (cm-1) | Grade | Harmonic (cm-1) | In fit |
|---|---|---|---|---|
| 1 | 909 | B | 1010.0 | yes |
| 2 | 435 | B | 479.9 | yes |
| 3 | 1281 | D | 1445.6 | no (grade D) |
| 4 | 632 | B | 693.7 | yes |

### fluoromethane, hf

| Mode | Fundamental (cm-1) | Grade | Harmonic (cm-1) | In fit |
|---|---|---|---|---|
| 1 | 2930 | E | 3184.5 | no (grade E) |
| 2 | 1464 | A | 1617.4 | yes |
| 3 | 1049 | A | 1168.3 | yes |
| 4 | 3006 | A | 3261.8 | yes |
| 5 | 1467 | A | 1618.2 | yes |
| 6 | 1182 | A | 1306.3 | yes |

### chloromethane, hf

| Mode | Fundamental (cm-1) | Grade | Harmonic (cm-1) | In fit |
|---|---|---|---|---|
| 1 | 2937 | E | 3218.2 | no (grade E) |
| 2 | 1355 | A | 1503.9 | yes |
| 3 | 732 | A | 769.3 | yes |
| 4 | 3039 | B | 3315.3 | yes |
| 5 | 1452 | A | 1602.5 | yes |
| 6 | 1017 | A | 1115.6 | yes |

### formic-acid, hf

| Mode | Fundamental (cm-1) | Grade | Harmonic (cm-1) | In fit |
|---|---|---|---|---|
| 1 | 3570 | D | 4070.2 | no (grade D) |
| 2 | 2943 | C | 3241.6 | yes |
| 3 | 1770 | C | 1993.4 | yes |
| 4 | 1387 | C | 1532.6 | yes |
| 5 | 1229 | C | 1418.9 | yes |
| 6 | 1105 | C | 1253.6 | yes |
| 7 | 625 | C | 696.0 | yes |
| 8 | 1033 | C | 1192.2 | yes |
| 9 | 638 | C | 697.0 | yes |

### methanol, hf

| Mode | Fundamental (cm-1) | Grade | Harmonic (cm-1) | In fit |
|---|---|---|---|---|
| 1 | 3681 | A | 4155.6 | yes |
| 2 | 3000 | C | 3250.0 | yes |
| 3 | 2844 | A | 3141.5 | yes |
| 4 | 1477 | B | 1619.0 | yes |
| 5 | 1455 | A | 1608.8 | yes |
| 6 | 1345 | B | 1479.1 | yes |
| 7 | 1060 | D | 1171.9 | no (grade D) |
| 8 | 1033 | A | 1151.7 | yes |
| 9 | 2960 | C | 3184.0 | yes |
| 10 | 1477 | B | 1629.4 | yes |
| 11 | 1165 | C | 1278.8 | no (condensed-phase value) |
| 12 | 295 | - | 320.8 | no (no grade) |

### methylamine, hf

| Mode | Fundamental (cm-1) | Grade | Harmonic (cm-1) | In fit |
|---|---|---|---|---|
| 1 | 3361 | B | 3719.1 | yes |
| 2 | 2961 | B | 3195.3 | yes |
| 3 | 2820 | B | 3117.8 | yes |
| 4 | 1623 | B | 1796.5 | yes |
| 5 | 1473 | B | 1614.8 | yes |
| 6 | 1430 | B | 1580.7 | yes |
| 7 | 1130 | A | 1133.8 | yes |
| 8 | 1044 | A | 1040.2 | yes |
| 9 | 780 | A | 902.9 | yes |
| 10 | 3427 | C | 3794.4 | yes |
| 11 | 2985 | C | 3227.4 | yes |
| 12 | 1485 | D | 1633.4 | no (grade D) |
| 13 | 1419 | D | 1456.1 | no (grade D) |
| 14 | 1195 | D | 1266.9 | no (grade D) |
| 15 | 268 | B | 321.0 | yes |

### acetylene, hf

| Mode | Fundamental (cm-1) | Grade | Harmonic (cm-1) | In fit |
|---|---|---|---|---|
| 1 | 3374 | C | 3667.8 | yes |
| 2 | 1974 | C | 2214.7 | yes |
| 3 | 3289 | B | 3558.1 | yes |
| 4 | 612 | C | 797.0 | yes |
| 5 | 730 | A | 867.2 | yes |

### ethylene, hf

| Mode | Fundamental (cm-1) | Grade | Harmonic (cm-1) | In fit |
|---|---|---|---|---|
| 1 | 3026 | B | 3293.2 | yes |
| 2 | 1623 | D | 1818.5 | no (grade D) |
| 3 | 1342 | B | 1475.4 | yes |
| 4 | 1023 | E | 1140.2 | no (grade E) |
| 5 | 3103 | B | 3344.4 | yes |
| 6 | 1236 | C | 1343.2 | no (condensed-phase value) |
| 7 | 949 | A | 1105.7 | yes |
| 8 | 943 | C | 1085.0 | no (condensed-phase value) |
| 9 | 3106 | B | 3373.2 | yes |
| 10 | 826 | A | 891.6 | yes |
| 11 | 2989 | A | 3272.9 | yes |
| 12 | 1444 | B | 1590.0 | yes |

### acetonitrile, hf

| Mode | Fundamental (cm-1) | Grade | Harmonic (cm-1) | In fit |
|---|---|---|---|---|
| 1 | 2954 | A | 3198.2 | yes |
| 2 | 2267 | A | 2594.6 | yes |
| 3 | 1385 | C | 1533.5 | no (comment OC) |
| 4 | 920 | A | 960.1 | yes |
| 5 | 3009 | A | 3273.6 | yes |
| 6 | 1448 | D | 1591.7 | no (grade D) |
| 7 | 1041 | A | 1159.2 | yes |
| 8 | 362 | B | 427.3 | yes |

### ethylene-oxide, hf

| Mode | Fundamental (cm-1) | Grade | Harmonic (cm-1) | In fit |
|---|---|---|---|---|
| 1 | 3006 | C | 3244.5 | yes |
| 2 | 1498 | B | 1677.3 | yes |
| 3 | 1271 | B | 1295.8 | yes |
| 4 | 1120 | D | 1275.1 | no (grade D) |
| 5 | 877 | B | 977.0 | yes |
| 6 | 3063 | D | 3324.9 | no (grade D) |
| 7 | 1300 | E | 1413.9 | no (grade E) |
| 8 | 860 | E | 965.6 | no (grade E) |
| 9 | 3006 | C | 3255.9 | yes |
| 10 | 1472 | B | 1628.9 | yes |
| 11 | 1151 | D | 1291.1 | no (grade D) |
| 12 | 892 | D | 1150.0 | no (grade D) |
| 13 | 3065 | B | 3342.0 | yes |
| 14 | 1142 | D | 1282.2 | no (grade D) |
| 15 | 822 | B | 876.6 | yes |

### acetaldehyde, hf

| Mode | Fundamental (cm-1) | Grade | Harmonic (cm-1) | In fit |
|---|---|---|---|---|
| 1 | 3005 | C | 3273.8 | yes |
| 2 | 2917 | D | 3163.9 | no (grade D) |
| 3 | 2822 | C | 3076.3 | yes |
| 4 | 1743 | C | 1998.1 | yes |
| 5 | 1441 | C | 1589.2 | yes |
| 6 | 1400 | C | 1543.4 | yes |
| 7 | 1352 | C | 1508.6 | yes |
| 8 | 1113 | C | 1256.2 | yes |
| 9 | 919 | C | 1222.0 | yes |
| 10 | 509 | C | 547.1 | yes |
| 11 | 2967 | C | 3215.9 | yes |
| 12 | 1420 | C | 1576.6 | yes |
| 13 | 867 | C | 950.7 | yes |
| 14 | 763 | C | 848.9 | yes |
| 15 | 150 | C | 167.2 | yes |

### ethane, hf

| Mode | Fundamental (cm-1) | Grade | Harmonic (cm-1) | In fit |
|---|---|---|---|---|
| 1 | 2954 | B | 3161.0 | yes |
| 2 | 1388 | B | 1547.4 | yes |
| 3 | 995 | A | 1048.7 | yes |
| 4 | 289 | B | 328.6 | yes |
| 5 | 2896 | B | 3155.0 | yes |
| 6 | 1379 | A | 1520.5 | yes |
| 7 | 2969 | A | 3197.5 | yes |
| 8 | 1468 | A | 1612.5 | yes |
| 9 | 1190 | E | 1323.2 | no (grade E) |
| 10 | 2985 | A | 3225.1 | yes |
| 11 | 1469 | C | 1617.2 | yes |
| 12 | 822 | A | 880.7 | yes |

### dimethyl-ether, hf

| Mode | Fundamental (cm-1) | Grade | Harmonic (cm-1) | In fit |
|---|---|---|---|---|
| 1 | 2996 | B | 3248.0 | yes |
| 2 | 2817 | B | 3115.7 | yes |
| 3 | 1464 | D | 1618.3 | no (grade D) |
| 4 | 1452 | D | 1585.8 | no (grade D) |
| 5 | 1244 | B | 1389.2 | yes |
| 6 | 928 | B | 1032.8 | yes |
| 7 | 418 | C | 439.5 | yes |
| 8 | 2952 | C | 3163.4 | no (condensed-phase value) |
| 9 | 1464 | D | 1618.7 | no (grade D) |
| 10 | 1150 | C | 1266.6 | no (condensed-phase value) |
| 11 | 203 | E | 200.9 | no (grade E) |
| 12 | 2996 | B | 3250.5 | yes |
| 13 | 2817 | B | 3130.6 | yes |
| 14 | 1464 | D | 1620.6 | no (grade D) |
| 15 | 1452 | D | 1607.3 | no (grade D) |
| 16 | 1227 | C | 1334.0 | no (condensed-phase value) |
| 17 | 1102 | B | 1218.9 | yes |
| 18 | 2925 | B | 3162.1 | yes |
| 19 | 1464 | D | 1635.8 | no (grade D) |
| 20 | 1179 | B | 1302.4 | yes |
| 21 | 242 | C | 256.3 | yes |

### allene, hf

| Mode | Fundamental (cm-1) | Grade | Harmonic (cm-1) | In fit |
|---|---|---|---|---|
| 1 | 3015 | A | 3284.3 | yes |
| 2 | 1443 | A | 1606.8 | yes |
| 3 | 1073 | A | 1175.0 | yes |
| 4 | 865 | C | 996.6 | yes |
| 5 | 3007 | A | 3282.0 | yes |
| 6 | 1957 | C | 2173.7 | yes |
| 7 | 1398 | C | 1544.7 | yes |
| 8 | 3086 | A | 3361.9 | yes |
| 9 | 999 | A | 1108.6 | yes |
| 10 | 841 | A | 969.2 | yes |
| 11 | 355 | A | 409.4 | yes |

### propyne, hf

| Mode | Fundamental (cm-1) | Grade | Harmonic (cm-1) | In fit |
|---|---|---|---|---|
| 1 | 3334 | C | 3618.7 | yes |
| 2 | 2918 | E | 3179.8 | no (grade E) |
| 3 | 2142 | A | 2386.9 | yes |
| 4 | 1382 | D | 1535.2 | no (grade D) |
| 5 | 931 | C | 972.4 | yes |
| 6 | 3008 | A | 3242.8 | yes |
| 7 | 1452 | B | 1596.2 | yes |
| 8 | 1053 | A | 1152.2 | yes |
| 9 | 633 | C | 805.9 | yes |
| 10 | 328 | C | 391.6 | yes |

### cyclopropane, hf

| Mode | Fundamental (cm-1) | Grade | Harmonic (cm-1) | In fit |
|---|---|---|---|---|
| 1 | 3038 | C | 3278.4 | yes |
| 2 | 1479 | D | 1650.5 | no (grade D) |
| 3 | 1188 | C | 1281.1 | yes |
| 4 | 1126 | D | 1252.7 | no (grade D) |
| 5 | 1070 | D | 1211.7 | no (grade D) |
| 6 | 3103 | C | 3362.3 | yes |
| 7 | 854 | C | 915.2 | yes |
| 8 | 3025 | C | 3265.4 | yes |
| 9 | 1438 | C | 1592.6 | yes |
| 10 | 1029 | C | 1169.2 | yes |
| 11 | 866 | C | 941.0 | yes |
| 12 | 3082 | C | 3338.2 | yes |
| 13 | 1188 | C | 1313.1 | yes |
| 14 | 739 | C | 795.7 | yes |
