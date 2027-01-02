# Coverage validation: cations and heavier main-group elements

Run from 2026-12-31 to 2027-01-01 for the coverage profile (`validation/profiles.py`). It compares seven levels of theory with two subsets of GMTKN55 (Goerigk et al., Phys. Chem. Chem. Phys. 2017, 19, 32184):

- **PA26:** 26 proton affinities, whose products are closed-shell cations of charge +1. The set adds silicon and phosphorus.
- **HEAVY28:** 28 non-covalent interaction energies between hydrides of lead, bismuth, antimony and tellurium, and with small molecules that include HBr and HI.

The largest molecule has 22 atoms. All 630 jobs are single points.

## How it ran

- The jobs ran on CPUs of a university cluster with `validation plan`, `run-jobs` and `gather`, in a Python environment with PySCF 2.15.1. They used 113,693 s of job time.
- The first run found a bug. r2SCAN-3c and ωB97X-3c stopped with an error for elements beyond xenon, because the workbench built the molecule in PySCF's default basis set first. The bug is fixed (PR #95), and the jobs that had failed were run again with the fix.
- `results.json` and `report.md` were written by `gather` and `report`. The cluster's home path is then replaced with `<home>`.

## Reproduction of published values (tier A1)

The tolerance is 0.1 kcal/mol for a reaction and 0.02 kcal/mol for the mean absolute deviation (MAD) of a subset. MADs are in kcal/mol.

| Level | Subset | Reactions within tolerance | Published MAD | Workbench MAD | Result |
|---|---|---|---|---|---|
| r2SCAN-3c | PA26 | 26 of 26 | 1.92 | 1.92 | pass |
| r2SCAN-3c | HEAVY28 | 27 of 27 | 0.28 | 0.29 | pass |
| PBE0-D3(BJ)/def2-QZVP | PA26 | 24 of 26 | 2.88 | 2.84 | fail |
| PBE0-D3(BJ)/def2-QZVP | HEAVY28 | 28 of 28 | 0.31 | 0.31 | pass |

- The two PA26 reactions outside the tolerance are the proton affinities of H₂ (−0.24 kcal/mol from the published value) and SiH₄ (−0.13). The cause is not known. The tolerance stays as it was, and the miss is reported.
- The results page for r2SCAN-3c prints X.XX for HEAVY28 reaction 19, so 27 reactions can be compared.

## Error against the reference values (tier B)

Mean absolute deviations from the coupled-cluster references, in kcal/mol:

| Level | PA26 | HEAVY28 |
|---|---|---|
| r2SCAN-3c | 1.92 | 0.28 |
| ωB97X-3c | 2.42 | 0.25 |
| ωB97X-V/def2-TZVP | 2.44 | 0.26 |
| PBE0-D3(BJ)/def2-TZVP | 2.72 | 0.39 |
| PBE0-D3(BJ)/def2-QZVP | 2.84 | 0.31 |
| B3LYP-D3(BJ)/def2-TZVP | 2.79 | 0.46 |
| HF/def2-TZVP | 6.44 | 1.90 |

## What this covers

- The heavy elements are tested in weak interactions between closed-shell hydrides. Bond energies, structures and frequencies of their compounds are not tested here.
- The charged molecules are cations. Anions are in the barrier-height subsets, which have their own report.
- HEAVYSB11 is left out, because every one of its reactions has an open-shell fragment and the workbench computes closed-shell molecules.
- The jobs ran on CPUs. No GPU run is part of this report.
