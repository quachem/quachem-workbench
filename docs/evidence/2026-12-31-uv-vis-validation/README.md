# UV-Vis validation report, 31 December 2026

This report compares the workbench's UV-Vis spectra with published reference data in four tiers. It covers full TDDFT (TDHF for Hartree-Fock) on closed-shell molecules. It does not cover the Tamm-Dancoff approximation or other basis sets, and the workbench still marks those as unvalidated. The tolerances and the pairing rules are provisional until a chemist reviews them.

## Results

| Tier | What it compares | Result |
|---|---|---|
| A0 | GPU against CPU: six molecules, every UV-Vis method, gas phase and ethanol | 60 of 60 pass. Largest differences: 4.0e-5 eV, and 8.9e-6 in oscillator strength |
| A1 | The TDDFT values of Sarkar et al. 2021: ten molecules, 78 states, B3LYP, PBE0 and CAM-B3LYP in aug-cc-pVTZ | 30 of 30 pass. Largest differences: 0.009 eV, and 0.0045 in oscillator strength |
| B | QUESTDB's theoretical best estimates for 64 small molecules | Mean absolute deviation for valence singlets: 0.29 to 0.31 eV with the four density functionals |
| C | Measured band maxima of 30 dyes in solution, from Jacquemin et al. 2009, with CAM-B3LYP/def2-TZVP | Mean absolute deviation: 0.65 eV in the gas phase and 0.37 eV with the solvent model |

Tiers A0 and A1 show that the workbench runs the methods correctly. Tiers B and C show how accurate the methods are, so they have no pass or fail limit.

## Tier B: how far each method is from the best estimates

Deviations are computed minus reference, in eV. MSD is the mean signed deviation and MAD the mean absolute deviation; n is the number of states. States that QUESTDB marks as not safe are left out.

| Method | Valence singlets MSD / MAD (n) | Valence triplets MSD / MAD (n) | Rydberg MSD / MAD (n) |
|---|---|---|---|
| CAM-B3LYP/def2-TZVP | +0.143 / 0.295 (147) | −0.462 / 0.468 (127) | +0.850 / 0.884 (153) |
| PBE0/def2-TZVP | +0.047 / 0.296 (147) | −0.539 / 0.540 (125) | +0.719 / 0.753 (152) |
| B3LYP/def2-TZVP | −0.049 / 0.294 (147) | −0.489 / 0.489 (131) | +0.495 / 0.571 (152) |
| ωB97X-3c | +0.235 / 0.314 (147) | −0.312 / 0.342 (129) | +0.760 / 0.787 (152) |
| HF/def2-TZVP | +0.876 / 0.965 (147) | −1.035 / 1.286 (41) | +1.732 / 1.743 (136) |

- **Triplets** come out too low with full TDDFT, by 0.3 to 0.5 eV on average with the functionals.
- **Rydberg states** come out too high, because these basis sets have no diffuse functions, which Rydberg states need.
- **Hartree-Fock** is much less accurate than the functionals.
- **44 triplet jobs give no states,** 34 of them with Hartree-Fock, because the restricted ground state is unstable toward triplets. The workbench stops these jobs and says so. PySCF's own stability analysis finds 43 of the 44 ground states unstable (`stability.txt`). The other one, nitrosomethane with PBE0, is at the edge of stability (`../2026-12-31-uv-vis-near-instability`).

## Tier C: dyes in solution

| Phase | MSD (eV) | MAD (eV) | RMSD (eV) |
|---|---|---|---|
| Gas phase | +0.645 | 0.648 | 0.892 |
| IEF-PCM, in the solvent of the measurement | +0.330 | 0.374 | 0.493 |

A measured band maximum is not a vertical excitation energy, and the calculation models neither vibronic structure nor hydrogen bonds to the solvent. Some deviation is therefore expected.

The tier compares each measured band with the lowest state whose oscillator strength is at least 0.1, a rule that was set before the runs. For the three dyes with the largest deviations in solution, a weaker state lies closer to the measured band:

| Dye | Measured (eV) | State the rule takes (eV) | Weaker state (eV) and its oscillator strength |
|---|---|---|---|
| 2-chloro-3-(methylamino)-1,4-naphthoquinone | 2.73 | 4.57 | 2.82, 0.060 |
| 2-hydroxyanthraquinone | 3.28 | 4.24 | 3.62, 0.047 |
| Acridine | 3.53 | 4.05 | 3.56, 0.095 |

A limit of 0.04 would take these three states and change no other dye. The deviation in solution would then be 0.279 eV instead of 0.374 eV. The result above keeps the original rule, because this limit was found after seeing the data.

## Which engine ran each tier

| Tier | Engine | Computer |
|---|---|---|
| A0 and A1 | 0.9.0 image on the GPU; the same packages from PyPI on the CPU | RTX 3070, and a university cluster |
| B | 0.4.1 for 545 jobs. The other 55 had stopped, or had used an instability check that 0.10.1 corrected, and ran again with that correction: 11 gave states and 44 stopped as above | the cluster's CPUs |
| C | 0.4.0 | the cluster's CPUs |

Later engines give the same numbers where they were checked:

- **Tier B:** 70 jobs on seven molecules ran again on the GPU with the 0.9.0 image. The 284 states that both runs paired agree within 1e-4 eV.
- **Tier C:** ten jobs on five dyes ran again on the cluster with the 0.9.2 workbench, each with its structure optimised again. The compared state agrees within 5.3e-8 eV in every job.

## Files

- `tier-a-report.md` and `tier-a-results.json`: the suite's report and results for tiers A0 and A1. The cluster's folder names are replaced by `<home>`.
- `tier-b-states.csv`: every compared state of tier B, with its engine. The best estimates and state labels are from QUESTDB (CC BY-SA 4.0).
- `tier-c.csv`: every dye of tier C.
- `tables.py`: prints the tier B and tier C statistics from the two CSV files.
- `stability.txt` and `stability-3c.py`: PySCF's stability analysis of the refused ground states, and the script for the two ωB97X-3c jobs.

## References

- R. Sarkar, M. Boggio-Pasqua, P.-F. Loos and D. Jacquemin, J. Chem. Theory Comput. 2021, 17, 1117, https://doi.org/10.1021/acs.jctc.0c01228
- M. Véril et al., QUESTDB, WIREs Comput. Mol. Sci. 2021, 11, e1517, https://doi.org/10.1002/wcms.1517; data at commit `dc2ce7b5` of github.com/pfloos/QUESTDB
- D. Jacquemin, V. Wathelet, E. A. Perpète and C. Adamo, J. Chem. Theory Comput. 2009, 5, 2420, https://doi.org/10.1021/ct900298e
