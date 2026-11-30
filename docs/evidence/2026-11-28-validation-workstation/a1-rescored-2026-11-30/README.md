# Tier A1 rescored against the corrected GMTKN55 pages

The GMTKN55 maintainers corrected two r²SCAN-3c results pages on 2026-11-30 after the project's report. The ACONF page's "Ref." column now holds the reference values, where it held the r²SCAN-3c results before. The Amino20x4 page now prints a deviation of −0.02 kcal/mol for reaction 1, where it printed −0.92 before. The corrected Amino20x4 page also prints −0.26 kcal/mol for reaction 26, where it printed −0.27 before.

The validation suite pins the corrected pages' checksums in `src/qchem_workbench/validation/data/sources.toml`, and `gmtkn55_page_errata.toml` has no entries. The suite then wrote the full run's report again from `../full-run/results.json` with a reference cache fetched on 2026-11-30. The original reports in `../full-run/` and `../a0-patched-image/` are unchanged.

## Tier A1 result

| Method/basis | Subset | Reactions within tolerance | Published MAD (kcal/mol) | Workbench MAD (kcal/mol) | Result |
|---|---|---|---|---|---|
| r2scan-3c/own basis | ISO34 | 34 of 34 | 1.37 | 1.38 | pass |
| r2scan-3c/own basis | TAUT15 | 15 of 15 | 1.32 | 1.31 | pass |
| r2scan-3c/own basis | ACONF | 15 of 15 | 0.07 | 0.07 | pass |
| r2scan-3c/own basis | SCONF | 17 of 17 | 0.35 | 0.34 | pass |
| r2scan-3c/own basis | BUT14DIOL | 64 of 64 | 0.17 | 0.18 | pass |
| r2scan-3c/own basis | Amino20x4 | 80 of 80 | 0.20 | 0.20 | pass |
| pbe0-d3bj/def2-qzvp | ACONF | 15 of 15 | 0.06 | 0.06 | pass |

Amino20x4 reaction 1 now enters the per-reaction comparison: the published value is 1.149 kcal/mol and the workbench gives 1.156. Every other tier A1 and tier B value equals the one in `../full-run/report.md` except the published value of Amino20x4 reaction 26, which moves from 1.27 to 1.28 kcal/mol. The list of provisional choices uses the current suite's wording for the tolerances. The command exits 3 because of the tier A0 ethylene failure of image A, as the original full-run report does.

## Files

- `report.md`: the report that the suite wrote. The results document it wrote with it differs from `../full-run/results.json` only in tier A1 scoring, and the command below writes it again.

## Command

At the commit that adds this folder, with a fresh cache:

```
python -m uv run --extra app --extra validation python -m qchem_workbench.validation fetch --profile workstation --cache <cache>
python -m uv run --extra app --extra validation python -m qchem_workbench.validation report --results docs/evidence/2026-11-28-validation-workstation/full-run/results.json --evidence <folder> --rescore-a1 --cache <cache>
```
