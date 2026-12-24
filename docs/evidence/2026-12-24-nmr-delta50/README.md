# NMR validation, tier C: DELTA50 measured shifts

Run from 2026-12-23 to 2026-12-24 for the NMR plan (`docs/superpowers/plans/2026-11-28-nmr.md`, Task 25). Tier C compares computed ¹H and ¹³C shifts with the measured shifts of DELTA50: 50 small organic molecules measured in CDCl₃ at 298 K (Cohen et al., Molecules 2023, 28, 2449, CC BY 4.0). It has 114 ¹H and 143 ¹³C shift rows. The paper's own computed values are not used.

## How it ran

- Each compound starts from a lowest force-field conformer, apart from the two exceptions below. It is optimised with r2SCAN-3c, and the optimisation job computes B3LYP/pcSseg-2 shieldings at the end. Single points at that structure give B3LYP/pcSseg-1, PBE0/pcSseg-2 and CAM-B3LYP/pcSseg-2. TMS is computed the same way.
- The 212 tier C jobs (51 molecules × 4 levels, plus the 8 reruns described below) ran on CPUs of a university cluster. They ran one job at a time with `validation/batch.py`, in a Python environment installed from `container/engine/requirements.lock` (PySCF 2.15.1, pyscf-properties at commit 4eee5a43, basis-set-exchange 0.12). The tier A0 jobs in the same results ran earlier (`../2026-12-23-nmr-tier-a0`).
- The jobs that ran before the runner recorded package commits got the pyscf-properties commit by hand, from the lock file that installed the environment. The run section of `report.md` says so.
- `results.json` and `report.md` were written by `gather` and `report` and then redacted: the cluster's home path is replaced with `<home>` and its module list is removed. `variants.md` was written by `variants.py`.
- Each level's fitted line, σ = m·δ + b, is the app's conversion for results at that level (`src/qchem_workbench/core/data/nmr_regressions.json`). The line is provisional.

## Corrections made after the first results

The first gathered results showed outliers. Two kinds of input error caused them, and both were then checked for across all 50 compounds by rule, not only for the outliers.

- **Atoms the SMILES cannot tell apart.** The two methyls of DMF and of DMAc, the two methyls on C2 of 2-methyl-2-butene, and the two vinyl hydrogens of 3,3-dimethyl-1-butene carry different measured shifts. The SMILES does not say which atom is which, so the first results assigned them arbitrarily, or by computed shielding for the vinyl hydrogens. Each now follows the geometry of the computed structure, using a rule recorded in the transcription:
  - 2-methyl-2-butene, DMAc and 3,3-dimethyl-1-butene follow the paper's coordinates.
  - DMF follows a published NOE assignment, which puts the downfield methyl (36.48 ppm) opposite the carbonyl oxygen (Quintanilla-Licea et al., Molecules 2002, 7, 662, and the earlier work it cites). The paper's DMF coordinates put it on the oxygen's side, which contradicts that assignment and the paper's own DMAc geometry.
  - A test (`test_every_pair_of_shifts_the_smiles_cannot_tell_apart_is_assigned_by_a_geometry_rule`) checks every compound by symmetry class. It finds exactly these four.
- **A starting conformer that differs from the paper's dominant one.** Every computed structure was compared with the paper's coordinates by heavy-atom RMSD after the best alignment, mirror images included. 45 compounds agree within 0.031 Å. The other five are:
  - **N-methylpiperidine** (0.54 Å): MMFF94 ranks the axial methyl lowest, and the paper's conformer has it equatorial. It now starts from the lowest equatorial conformer, and after optimisation the C2-N3-C4-C6 dihedral is −177.1°, against 174.9° in the paper.
  - **Nitroethane** (0.53 Å): the paper eclipses the C-C bond with an N-O bond, and MMFF94's only minimum has the nitro group perpendicular. The starting dihedral is now set to the paper's 0°. The r2SCAN-3c optimisation kept it: C1-C2-N3-O5 is −0.1° after 8 steps.
  - **Propionitrile** (0.62 Å) and **pyrimidine** (0.37 Å): neither has another conformer. The RMSD comes from damaged coordinates in the paper's supporting information.
  - **N-methylpyrrolidine** (0.26 Å): its coordinates are damaged too, but its ring and methyl dihedrals agree within 8°.
- N-methylpiperidine and nitroethane were rerun at all four levels (8 jobs).

## Results

The errors below are predicted minus measured, in ppm, over all benchmark shifts. Leave-one-out (LOO) errors come from a line fitted without each shift. The molecule of the left-out shift still contributes its other shifts to that line, so this is not an error on independent molecules. DELTA50's 20 probe compounds are not transcribed (docs/decisions.md, "NMR references and their programs").

| Level | ¹H LOO RMSD | ¹H LOO MAE | ¹H largest | ¹³C LOO RMSD | ¹³C LOO MAE | ¹³C largest | ¹H MAE against TMS | ¹³C MAE against TMS |
|---|---|---|---|---|---|---|---|---|
| B3LYP/pcSseg-2 (default) | 0.130 | 0.094 | 0.49 | 2.07 | 1.68 | 6.2 | 0.14 | 7.7 |
| B3LYP/pcSseg-1 | 0.142 | 0.107 | 0.39 | 2.07 | 1.63 | 5.5 | 0.13 | 5.0 |
| PBE0/pcSseg-2 | 0.132 | 0.100 | 0.47 | 1.83 | 1.44 | 5.2 | 0.17 | 7.2 |
| CAM-B3LYP/pcSseg-2 | 0.123 | 0.092 | 0.45 | 1.84 | 1.44 | 5.6 | 0.16 | 8.9 |

- **Fitted lines:** slopes run from −1.02 to −1.06 (¹H) and −1.03 to −1.09 (¹³C).
- **Shifts taken directly against TMS** were 5 to 9 ppm off on average for ¹³C. Most of that error is systematic, and the fitted line removes it.
- **DELTA50 as a yardstick:** the paper reports probe-set RMSDs of 0.07 to 0.19 ppm for ¹H and 0.5 to 2.9 ppm for ¹³C with its best methods, which use PCM chloroform and linear scaling. The plan set no pass or fail rule for tier C.
- **Largest remaining errors:**
  - ¹H: the alkyne hydrogens of 3-butyn-2-one (−0.5) and t-butylacetylene (−0.4). These are gas-phase values compared with CDCl₃ measurements.
  - ¹³C: isobutylene's quaternary carbon (+5 to +6), and the carbonyl carbons of cyclopent-2-en-1-one and the amides (−4 to −5.5).
  - Every row's five largest are listed in `report.md`.

### The three versions and the two DMF assignments

`variants.md` has every row. The ¹³C leave-one-out RMSD / largest error, in ppm, is:

| Level | First results | With the label rules | Final | Final, DMF as in the paper's coordinates |
|---|---|---|---|---|
| B3LYP/pcSseg-2 | 2.54 / 10.1 | 2.29 / 8.3 | 2.07 / 6.2 | 2.18 / 8.6 |
| B3LYP/pcSseg-1 | 2.57 / 10.1 | 2.31 / 8.3 | 2.07 / 5.5 | 2.17 / 8.5 |
| PBE0/pcSseg-2 | 2.36 / 9.6 | 2.09 / 8.5 | 1.83 / 5.2 | 1.95 / 8.2 |
| CAM-B3LYP/pcSseg-2 | 2.36 / 9.7 | 2.10 / 8.7 | 1.84 / 5.6 | 1.95 / 8.5 |

- **¹H:** the leave-one-out RMSD went from 0.138–0.157 in the first results to 0.123–0.142 in the final ones.
- **DMF's methyls with the final B3LYP/pcSseg-2 line:**
  - Under the NOE assignment, 36.48 ppm is predicted at 34.16 (−2.3) and 31.44 ppm at 27.98 (−3.5).
  - Under the paper's coordinates, 36.48 ppm is predicted at 27.98 (−8.5) and 31.44 ppm at 34.16 (+2.7).
  - The other levels differ by less than 0.4 ppm.

## What this shows and what it does not

- **It shows:** with the workbench's fitted line, gas-phase ¹H and ¹³C shifts at these four levels match measured CDCl₃ shifts of 50 small organic molecules (20 atoms or fewer) within the range the DELTA50 authors report for their best methods.
- **It does not show:**
  - an error on independent molecules, because the probe set is not transcribed;
  - results for larger or flexible molecules, other solvents, other nuclei or other levels;
  - that shifts taken directly against TMS are accurate for ¹³C;
  - a chemist's review.
- **NMR shifts stay unvalidated.** The app's note "NMR shifts are unvalidated. Please check your work." stays.
