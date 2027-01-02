# Barrier heights

Run from 2026-12-31 to 2027-01-01 for the barriers profile (`validation/profiles.py`). It compares the workbench with the closed-shell reactions of seven barrier subsets of GMTKN55 (Goerigk et al., Phys. Chem. Chem. Phys. 2017, 19, 32184). The structures are the published ones, so this tests the energies of barriers. Finding a transition state is tested separately.

- **BHPERI** (26 reactions): pericyclic reactions.
- **BH76** (20 of 76): substitutions of fluoride, chloride and hydroxide ions, and three other reactions. The other 56 have an open-shell system.
- **BHDIV10** (10): mixed reactions, four with boron.
- **BHROT27** (27): rotation around single bonds.
- **PX13** (13) and **WCPT18** (18): proton exchange in clusters, and proton transfer with and without water.
- **INV24** (24): inversion, of molecules of up to 42 atoms. Only the two 3c methods ran it.

## How it ran

The 1510 single points ran on CPUs of a university cluster with PySCF 2.15.1 and used 456,634 s of job time. `results.json` and `report.md` were written by `gather` and `report`. The cluster's home path is then replaced with `<home>`.

## Reproduction of published values (tier A1)

The tolerance is 0.1 kcal/mol for a reaction and 0.02 kcal/mol for the mean absolute deviation (MAD) of a subset.

| Level | Reactions within tolerance | Subsets that pass |
|---|---|---|
| r2SCAN-3c | 134 of 137 | BHPERI, BH76, BHDIV10, BHROT27, WCPT18 |
| PBE0-D3(BJ)/def2-QZVP | 114 of 114 | BHPERI, BH76, BHDIV10, BHROT27, PX13 |

The misses are reported, and the tolerances stay as they were:

- **r2SCAN-3c, three reactions.** PX13 reaction 3, four ammonia molecules, is 44.85 against 44.58 kcal/mol. Finer grids change it by 0.03 and leaving out density fitting by 0.07. INV24's sumanene is 22.35 against 21.69, and triindenotriphenylene 74.09 against 73.84. The cause is not known.
- **r2SCAN-3c, one molecule.** The self-consistent field of the transition state of PCl₃ (INV24) does not converge, so that barrier is missing and the MAD of INV24 is not compared.
- **PBE0-D3(BJ)/def2-QZVP, WCPT18.** Every reaction is within its tolerance, and the MAD is 4.37 against 4.33. The reactions with water are all lower by 0.03 to 0.09.
- **BH76's basis set.** The workbench agrees with the published PBE0 page in def2-QZVP for 20 of 20 reactions, and in def2-QZVPD, which has diffuse functions, for 4 of 20, so the page's values belong to def2-QZVP. The report lists the second as a failure.

## Error against the reference values (tier B)

Mean absolute deviations from the high-level references, in kcal/mol:

| Level | BHPERI | BH76 | BHDIV10 | BHROT27 | PX13 | WCPT18 | INV24 |
|---|---|---|---|---|---|---|---|
| r2SCAN-3c | 4.72 | 7.78 | 5.20 | 0.60 | 6.49 | 4.42 | 1.63 |
| ωB97X-3c | 2.57 | 2.41 | 1.07 | 0.52 | 2.34 | 1.81 | 2.24 |
| ωB97X-V/def2-TZVP | 1.97 | 2.68 | 0.92 | 0.37 | 3.96 | 2.50 | |
| PBE0-D3(BJ)/def2-TZVP | 3.49 | 4.56 | 4.79 | 0.65 | 7.92 | 5.20 | |
| PBE0-D3(BJ)/def2-QZVP | 3.25 | 3.01 | 4.79 | 0.58 | 6.56 | 4.37 | |
| B3LYP-D3(BJ)/def2-TZVP | 1.33 | 5.72 | 3.25 | 0.49 | 5.96 | 3.33 | |

- **r2SCAN-3c, the default method, gives barriers that are too low**, by 4 to 8 kcal/mol in most subsets. ωB97X-3c has a smaller error in every subset but INV24.
- **Small anions need diffuse functions.** They lower the error of BH76 from 4.56 to 1.77 kcal/mol for PBE0-D3(BJ), from 5.72 to 2.88 for B3LYP-D3(BJ) and from 2.68 to 0.86 for ωB97X-V (def2-TZVP against def2-TZVPD).

`report.md` has Hartree-Fock as well.

## What this covers

- The anions are F⁻, Cl⁻, OH⁻ and their complexes with small molecules, all of charge −1.
- Boron appears in six reactions.
- Every job is a single point on a published structure. No GPU run is part of this report.
