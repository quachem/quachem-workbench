# Validation report (workstation profile)

## Failed sections and findings

No section failed with an error.

Findings for review; they leave the exit code at 0:

- Tier A0 CPU against GPU acetylene b3lyp-d3bj freq: outside the tolerance
- Tier A0 CPU against GPU formaldehyde b3lyp-d3bj freq: outside the tolerance
- Tier A0 CPU against GPU formic-acid b3lyp-d3bj freq: outside the tolerance
- Tier A0 CPU against GPU hydrogen-cyanide pbe0-d3bj freq: outside the tolerance
- Tier A0 CPU against GPU formic-acid pbe0-d3bj freq: outside the tolerance
- Tier A0 CPU against GPU acetylene wb97x-3c freq: outside the tolerance
- Tier A0 CPU against GPU ethylene wb97x-3c freq: outside the tolerance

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
- density_fitting = False (b3lyp-d3bj, pbe0-d3bj, wb97x-v): The workbench chose exact Coulomb and exchange for non-composite methods; provisional
- ecp = basis-defined (b3lyp-d3bj, hf, pbe0-d3bj, wb97x-v): Basis-set-exchange 0.12 and PySCF 2.15.1: a basis set is used with the effective core potential that its own definition in basis-set-exchange gives for an element (PySCF's ecp=<basis name> convention); elements with none stay all-electron; for the chemist's review
- grid_level = 3 (b3lyp-d3bj, hf, pbe0-d3bj, wb97x-3c, wb97x-v): PySCF 2.15.1 default (dft.gen_grid.Grids.level); a method can set a finer grid for frequency tasks (MethodSpec.hessian_grid_level)
- opt_convergence = {'convergence_energy': 1e-06, 'convergence_grms': 0.0003, 'convergence_gmax': 0.00045, 'convergence_drms': 0.0012, 'convergence_dmax': 0.0018} (b3lyp-d3bj, hf, pbe0-d3bj, wb97x-3c, wb97x-v): PySCF 2.15.1 default (geomopt.geometric_solver.kernel docstring; geomeTRIC defaults)
- opt_max_steps = 100 (b3lyp-d3bj, hf, pbe0-d3bj, wb97x-3c, wb97x-v): PySCF 2.15.1 default (geomopt.geometric_solver.kernel maxsteps)
- optimizer = geometric (b3lyp-d3bj, hf, pbe0-d3bj, wb97x-3c, wb97x-v): geomeTRIC 1.1.1, a required dependency of GPU4PySCF 1.9.2; geomeTRIC against pyberny is an open question for the chemist collaborator
- pressure_pa = 101325.0 (b3lyp-d3bj, hf, pbe0-d3bj, wb97x-3c, wb97x-v): PySCF 2.15.1 default (hessian.thermo.thermo pressure, 1 atm)
- scf_conv_tol = 1e-09 (b3lyp-d3bj, hf, pbe0-d3bj, wb97x-3c, wb97x-v): PySCF 2.15.1 default (scf.hf.SCF.conv_tol)
- scf_max_cycle = 100 (b3lyp-d3bj, hf, pbe0-d3bj, wb97x-3c, wb97x-v): PySCF 2.15.1 allows 50 cycles; the workbench allows 100 before reporting non-convergence
- symmetry_tolerance_bohr = 0.01 (b3lyp-d3bj, hf, pbe0-d3bj, wb97x-3c, wb97x-v): NWChem's default atom-equivalence threshold for automatic symmetry detection (geometry directive keyword autosym, default 1d-2; threquiv = 1d-2 in src/geom/geom_input.F, applied to coordinates stored in atomic units); used for the point group and rotational symmetry number of RRHO thermochemistry
- temperature_k = 298.15 (b3lyp-d3bj, hf, pbe0-d3bj, wb97x-3c, wb97x-v): IUPAC standard ambient temperature
- density_fitting = False (wb97x-3c): The workbench chose exact Coulomb and exchange; PySCF has no dedicated auxiliary basis for vDZP (pyscf/dft/dft3c.py); provisional
- density_fitting = False (hf): The workbench chose exact Coulomb and exchange; provisional

## Run

- Profile: workstation.
- Compute window, from the jobs' own times: 2026-11-28T23:14:06.630469+00:00 to 2026-11-29T01:08:46.366952+00:00.
- Total job time: 5852 s across 111 jobs.
- Sessions of the suite that wrote these results:
  - 2026-11-28T23:14:00.768191+00:00 to 2026-11-29T01:08:49.684766+00:00: 111 jobs run, 0 reused.
- Engine image digest: `sha256:66155f1f530552db707ee42dd73c22fc84fd68d33a39696eda9c890ef1cedd07`.
- Workbench version: 0.1.0.
- Engine packages: basis-set-exchange 0.12, cupy-cuda12x 13.4.1, cutensor-cu12 2.2.0, geometric 1.1.1, gpu4pyscf-cuda12x 1.9.2, gpu4pyscf-libxc-cuda12x 0.9.0, numpy 2.2.6, pyscf 2.15.1, pyscf-dispersion 1.7.0, pyscf-properties 0.1.0, scipy 1.18.1.
- Compute target: local.
- GPU: NVIDIA GeForce RTX 3070 (compute capability 8.6), launch mode normal.

## Reference data

- cccbdb: NIST Computational Chemistry Comparison and Benchmark Database, NIST Standard Reference Database Number 101, Release 22, May 2022, R. D. Johnson III (ed.), https://doi.org/10.18434/T47C7Z. Terms: The site offers no bulk download. The suite reads two pages per molecule at run time, at most one request every 15 seconds, and keeps the pages only in its local cache. (https://www.nist.gov/open/copyright-fair-use-and-licensing-statements-srd-data-software-and-technical-series-publications)
- gmtkn55: L. Goerigk, A. Hansen, C. Bauer, S. Ehrlich, A. Najibi and S. Grimme, Phys. Chem. Chem. Phys. 2017, 19, 32184-32215, https://doi.org/10.1039/C7CP04913G. Terms: No licence or terms of use stated on the GMTKN55 pages (checked 2026-11-24). Downloaded at run time and cited; not redistributed. (https://www.chemie.uni-bonn.de/grimme/de/software/gmtkn/gmtkn55)
- psi4: D. G. A. Smith et al., Psi4 1.4: Open-source software for high-throughput quantum chemistry, J. Chem. Phys. 2020, 152, 184108, https://doi.org/10.1063/5.0006002; test files from psi4/psi4 at tag v1.10 (commit f2492db10de56b30b188239bdc6b4cfbc4a23bd5). Terms: LGPL-3.0 (COPYING.LESSER at the pinned commit). The input and output files are downloaded at run time and not redistributed; the molecular geometries of the four test inputs are copied into a0.toml, with this citation, as small factual inputs under the LGPL-3.0. (https://github.com/psi4/psi4/blob/f2492db10de56b30b188239bdc6b4cfbc4a23bd5/COPYING.LESSER)
- shimanouchi: T. Shimanouchi, Tables of Molecular Vibrational Frequencies, Consolidated Volume I, NSRDS-NBS 39 (National Bureau of Standards, Washington, 1972), https://nvlpubs.nist.gov/nistpubs/Legacy/NSRDS/nbsnsrds39.pdf. Terms: The PDF's title page states: copyright 1972 by the Secretary of Commerce on behalf of the United States Government. The suite downloads the PDF at run time to check its committed, cited transcription. (https://www.nist.gov/open/copyright-fair-use-and-licensing-statements-srd-data-software-and-technical-series-publications)

## Tier A0: pipeline correctness

Tolerances (Spec section 6, tier A0 (provisional until a pilot run and a chemist's review)): energy 1e-06 hartree, gradient 1e-05 hartree/bohr, frequencies 0.5 cm-1 between the CPU and the GPU; nuclear repulsion 1e-08 hartree, Hartree-Fock energy 1e-06 hartree and DFT energy 5e-05 hartree against Psi4.

### CPU against GPU

| Molecule | Method | Task | Energy (hartree) | Gradient (hartree/bohr) | Frequency (cm-1) | Result |
|---|---|---|---|---|---|---|
| water | b3lyp-d3bj | freq | 1.6e-13 | 1.5e-07 | 0.003 | pass |
| ammonia | b3lyp-d3bj | freq | 2.6e-12 | 1.0e-07 | 0.007 | pass |
| methane | b3lyp-d3bj | freq | 9.9e-13 | 9.0e-08 | 0.002 | pass |
| hydrogen-cyanide | b3lyp-d3bj | freq | 6.7e-13 | 2.2e-07 | 0.003 | pass |
| acetylene | b3lyp-d3bj | freq | 1.7e-12 | 1.4e-06 | 1.150 | FAIL |
| formaldehyde | b3lyp-d3bj | freq | 2.0e-12 | 2.3e-07 | 0.566 | FAIL |
| methanol | b3lyp-d3bj | freq | 1.3e-12 | 5.7e-07 | 0.023 | pass |
| ethylene | b3lyp-d3bj | freq | 1.1e-11 | 1.3e-06 | 0.279 | pass |
| formic-acid | b3lyp-d3bj | freq | 2.5e-11 | 4.7e-06 | 0.554 | FAIL |
| acetonitrile | b3lyp-d3bj | freq | 3.1e-11 | 1.9e-06 | 0.024 | pass |
| water | pbe0-d3bj | freq | 7.4e-13 | 1.7e-07 | 0.004 | pass |
| ammonia | pbe0-d3bj | freq | 1.7e-12 | 1.4e-07 | 0.014 | pass |
| methane | pbe0-d3bj | freq | 1.3e-12 | 7.5e-08 | 0.001 | pass |
| hydrogen-cyanide | pbe0-d3bj | freq | 2.8e-13 | 2.5e-07 | 0.504 | FAIL |
| acetylene | pbe0-d3bj | freq | 3.4e-13 | 2.2e-07 | 0.305 | pass |
| formaldehyde | pbe0-d3bj | freq | 2.6e-12 | 2.4e-07 | 0.110 | pass |
| methanol | pbe0-d3bj | freq | 1.1e-12 | 5.3e-07 | 0.039 | pass |
| ethylene | pbe0-d3bj | freq | 3.0e-12 | 1.4e-07 | 0.285 | pass |
| formic-acid | pbe0-d3bj | freq | 9.7e-12 | 3.5e-06 | 0.992 | FAIL |
| acetonitrile | pbe0-d3bj | freq | 9.2e-12 | 4.5e-07 | 0.035 | pass |
| water | wb97x-3c | freq | 1.8e-12 | 3.9e-07 | 0.183 | pass |
| ammonia | wb97x-3c | freq | 5.7e-12 | 3.7e-07 | 0.087 | pass |
| methane | wb97x-3c | freq | 8.3e-12 | 5.3e-08 | 0.032 | pass |
| hydrogen-cyanide | wb97x-3c | freq | 2.5e-14 | 1.8e-07 | 0.043 | pass |
| acetylene | wb97x-3c | freq | 2.1e-12 | 6.0e-08 | 0.556 | FAIL |
| formaldehyde | wb97x-3c | freq | 3.9e-12 | 1.4e-07 | 0.029 | pass |
| methanol | wb97x-3c | freq | 1.6e-11 | 5.1e-07 | 0.222 | pass |
| ethylene | wb97x-3c | freq | 2.0e-11 | 6.5e-08 | 1.074 | FAIL |
| formic-acid | wb97x-3c | freq | 3.8e-13 | 6.7e-07 | 0.210 | pass |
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
| water | hf | freq | 2.3e-12 | 1.5e-07 | 0.001 | pass |
| ammonia | hf | freq | 1.5e-12 | 7.9e-08 | 0.000 | pass |
| methane | hf | freq | 9.0e-13 | 2.8e-08 | 0.002 | pass |
| hydrogen-cyanide | hf | freq | 1.7e-12 | 3.2e-08 | 0.000 | pass |
| acetylene | hf | freq | 4.3e-12 | 1.7e-07 | 0.002 | pass |
| formaldehyde | hf | freq | 6.5e-12 | 9.9e-08 | 0.001 | pass |
| methanol | hf | freq | 9.3e-12 | 4.0e-07 | 0.009 | pass |
| ethylene | hf | freq | 4.7e-12 | 1.5e-07 | 0.001 | pass |
| formic-acid | hf | freq | 1.6e-11 | 1.8e-07 | 0.004 | pass |
| acetonitrile | hf | freq | 6.6e-12 | 2.2e-07 | 0.001 | pass |

r2scan-3c is not compared. The workbench records that it does not run on the GPU in this engine version: Engine probe of 2026-11-23 (docs/evidence/2026-11-23-engine-probe): GPU4PySCF 1.9.2 raises 'Only wb97x-3c is supported'; support is merged upstream (pyscf/gpu4pyscf#1032) but unreleased.

### Against Psi4

| Psi4 test | Method/basis | Reference (hartree) | Workbench (hartree) | Nuclear repulsion difference | Energy difference | Result |
|---|---|---|---|---|---|---|
| scf1 | hf/cc-pvqz | -25.1035468956 | -25.1035468958 | 2.3e-11 | 1.6e-10 | pass |
| castup1 | hf/cc-pvdz | -76.0214184452 | -76.0214184459 | 3.7e-11 | 7.7e-10 | pass |
| sad1 | hf/cc-pvdz | -76.0167894713 | -76.0167894720 | 2.1e-10 | 6.5e-10 | pass |
| scf4-1 | hf/cc-pvdz | -76.0213254470 | -76.0213254470 | 4.5e-11 | 2.7e-12 | pass |
| scf4-2 | hf/cc-pvdz | -76.0217097323 | -76.0217097323 | 4.8e-12 | 1.3e-12 | pass |
| scf4-3 | hf/cc-pvdz | -76.0214819691 | -76.0214819691 | 1.2e-10 | 9.8e-12 | pass |
| scf4-4 | hf/cc-pvdz | -76.0214579633 | -76.0214579633 | 4.1e-11 | 3.7e-12 | pass |
| scf4-5 | hf/cc-pvdz | -75.9901040247 | -75.9901040247 | 1.3e-10 | 2.1e-11 | pass |
| scf4-6 | hf/cc-pvdz | -75.9897957873 | -75.9897957873 | 8.5e-11 | 1.0e-11 | pass |
| dft-b3lyp | b3lyp-d3bj/aug-cc-pvdz | -76.4445770970 | -76.4445768854 | 2.6e-10 | 2.1e-07 | pass |
| dft-custom-hybrid-pbe0 | pbe0-d3bj/cc-pvdz | -128.8050966825 | -128.8050966758 | 0.0e+00 | 6.6e-09 | pass |

For DFT cases the workbench energy is shown without its dispersion term, which Psi4's reference does not include.

## Appendix: every compared value
