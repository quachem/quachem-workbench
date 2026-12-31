# UV-Vis validation: work up to December 2026

**The published report is `../2026-12-31-uv-vis-validation`.** This page records the runs that led to it, as they stood before the report.

This page gives the result of each UV-Vis validation tier (`validation/uvvis.py`, plan `docs/superpowers/plans/2026-11-28-uv-vis.md`, Tasks 17 to 19) and what still has to run. Every tier has run, on engines that preceded the current one. No single report covers all four tiers yet, so UV-Vis spectra stay marked as unvalidated.

## Result of each tier

| Tier | What it compares | Result | Engine | Evidence |
|---|---|---|---|---|
| A0 | GPU against CPU: six QUESTDB molecules, every UV-Vis method, gas phase and ethanol | 60 of 60 pass; largest differences 4.0e-5 eV and 8.9e-6 in f | a build of the fix branch, `sha256:b664a982…`; both halves ran locally | `../2026-12-09-uv-vis-davidson-space/validation-a0-a1` |
| A1 | Sarkar et al. 2021 TD-DFT values for B3LYP, PBE0 and CAM-B3LYP in aug-cc-pVTZ, ten molecules | 30 of 30 pass on the GPU, and 30 of 30 on the CPU | the same build on the GPU; 0.4.1 on the CPU | the same folder; `../2026-12-08-cluster-uv-vis` |
| B | QUESTDB theoretical best estimates for 64 molecules, five methods in def2-TZVP (ωB97X-3c in vDZP) | All 600 jobs have a result. The mean absolute deviation for valence singlets is 0.295 eV with CAM-B3LYP and 0.296 eV with PBE0 | 594 jobs on 0.4.1 and six on 0.4.3, all on the CPU | `../2026-12-08-cluster-uv-vis` (tables only) |
| C | Measured band maxima of 30 dyes in solution, Jacquemin et al. 2009 | Mean absolute deviation 0.648 eV in the gas phase and 0.374 eV with IEF-PCM | 0.4.0, on the CPU; ten jobs repeated on 0.4.1 agree within 2.3e-8 eV | `../2026-12-08-cluster-uv-vis` (tables only) |

Tiers B and C have no pass or fail limit. The tier B statistics in the tables leave out the six jobs that ran later on 0.4.3.

## What still has to run

- **Tiers A0 and A1 on engine 0.9.0:** 150 jobs. The engine's UV-Vis code was merged with later work, and nothing has run on it yet. `python -m qchem_workbench.validation run --profile workstation --tiers uv-vis --uv-vis-a-only`, or `plan`, `run-jobs` and `gather` with the same options on a cluster.
- **A sample of tiers B and C on engine 0.9.0,** to show that the results above carry over, as the check of ten tier C jobs did for 0.4.1. The sample should include the six tier B jobs that needed engine 0.4.3.
- **One report for the four tiers.** The suite refuses to mix engine images in one run, so a single report needs either every job on one image (840 jobs; on the cluster's CPUs, tiers A1 and B took 65 hours of job time on 0.4.1, and tiers A1, B and C took 924 hours on 0.4.0) or a report that names the engine of each tier. The `report.md` and `results.json` of tiers B and C are not published.

The sections below are the records of the smoke runs, the pilot and the estimates made before these runs.

## Smoke runs and the state-label checks

`NOTES-task18.md` records the smoke runs of 2 December 2026 on the local RTX 3070 in `qcw-engine:0.4.0`. Tier A0 passed for formaldehyde with CAM-B3LYP, with largest differences of 3.3e-6 eV in energy and 9.9e-7 in oscillator strength, and tier B paired all 14 QUESTDB states of formaldehyde in def2-TZVP. A smoke run checks the pipeline and is not a validation result.

The state labels follow Mulliken's axis convention (docs/decisions.md, "UV-Vis references and their programs"). `label-frames.txt` and `mulliken-frames.txt`, written by the scripts beside them, show that the convention's frame agrees with the frame a TDDFT probe prefers for all 27 C2v and D2h molecules whose frame the rules fix and the probe can tell apart: 23 planar molecules as independent checks and 4 nonplanar ones as a consistency check. The engine test `tests/engine/test_engine_state_labels.py` checks the first singlet's label of formaldehyde, pyridine, ethylene and tetrazine.

## Tier B pilot

**The pilot timed tier B on four molecules. Its numbers are not the tier B result.** `pilot-tier-b-timing.json` and `NOTES-task18.md` record it: the workstation profile's tier B of that date for formaldehyde, pyridine, tetrazine and pyrazine on 3 December 2026, every method in def2-TZVP and def2-TZVPD, singlets and triplets, 72 jobs in 2.77 hours. Scaled to the 64 compared molecules, that plan needed about 44 hours on the local RTX 3070. Tier B has since been trimmed to def2-TZVP (see the run estimate below), and the pilot's def2-TZVP and ωB97X-3c jobs give its estimate. A report written from a pilot's results (`validation run --uv-vis-b-only`) carries a note at its top and in its tier B section that it is a pilot and not the full tier B result.

## Tier A0 and A1 run attempt of 3 December 2026

The image `qcw-engine:0.4.0` was rebuilt from the engine inputs of this branch on 3 December 2026 (image ID `sha256:1b1ab36f63fa462d221d043df6cb87ac4ac80870158e37289288c00cae23a010`), and tiers A0 and A1 were started on the local RTX 3070 with the new option `--uv-vis-a-only` (the workstation profile without tiers B and C). The run was stopped after 16 minutes, because tier A0 would take far longer than the 3 hours planned for A0 and A1. A0 runs every job on the CPU as well as the GPU: formaldehyde took about 1 minute and ethylene about 2 minutes on the CPU, but pyridine (11 atoms, CAM-B3LYP/def2-SVP, 5 singlets) had not finished its CPU job after 13 minutes. Acetone and benzene are as large or larger, so each method and phase needs roughly an hour of CPU time and the 5 methods in two phases need about 10 hours, before tier A1's 30 GPU jobs. No A0 or A1 result was recorded, and the tolerances are unchanged.

## Running several jobs at once

`python -m qchem_workbench.validation run ... --parallel N` runs N jobs at once on one computer: the suite's service runs N jobs at once with N jobs per GPU and the CPU threads divided by N (docs/decisions.md, "Several jobs on one GPU"). Start with N = 3 or 4 on a large GPU such as an A100, and with N = 2 on the RTX 3070 for small molecules. A run resumes and reuses finished jobs as before, and `results-<profile>.json` records each job's own time (`compute.per_job`), the wall-clock time from the first job's start to the last job's end (`compute.wall_seconds`) and the N of each session.

A smoke check on 4 December 2026 on the local RTX 3070 (12 CPU threads, `qcw-engine:0.4.0`) ran tier A0 for formaldehyde with CAM-B3LYP (gas phase and ethanol, CPU and GPU: 4 jobs) three times. Two runs one job at a time took 207 s and 186 s from the first job's start to the last job's end; with `--parallel 2` it took 69 s. Tier A0 passed in all three. The engine's numbers are not bit-for-bit reproducible even between the two runs one job at a time: energies differed by up to 9e-14 hartree, excitation energies by up to 5e-11 eV and oscillator strengths by up to 3e-13, and some transition dipoles changed sign, which their arbitrary phase allows. The run with `--parallel 2` differed from the first sequential run by the same amounts (up to 2e-13 hartree and 3e-11 eV), so running jobs at once changes the results no more than running them again does.

## Run estimate (8 December 2026)

On 8 December 2026 the developer trimmed tier B to the choices the workbench offers: the five UV-Vis methods in def2-TZVP, with ωB97X-3c in its own vDZP, for singlets and triplets (`docs/decisions.md`, "UV-Vis references and their programs"). Of the 64 compared molecules, 56 have QUESTDB states of both spins and 8 have singlets only, so each method takes 120 jobs. The estimate below scales the pilot's def2-TZVP and ωB97X-3c jobs per spin, 502 s of singlet jobs and 405 s of triplet jobs per molecule over the five methods, to 64 singlet and 56 triplet molecules and adds the pilot's 11 per cent between jobs.

| Tier | Jobs | RTX 3070, one job at a time | With `--parallel 4` | Basis of the estimate |
|---|---|---|---|---|
| A0 | 120 (60 CPU, 60 GPU) | about 10 hours | about 6 to 8 hours | The run attempt of 3 December; the CPU jobs set the time. With 4 jobs at once each CPU job gets 3 of the 12 threads, which the jobs use more efficiently than one job uses 12. Not measured. |
| A1 | 30 GPU | about 1 hour | under 1 hour | Not measured: ten molecules of up to four non-hydrogen atoms in aug-cc-pVTZ, against 28 to 61 s for the pilot's formaldehyde singlets in def2-TZVPD. |
| B | 600 GPU | about 17 hours (15.2 hours of job time) | about 11 hours | The pilot, as above. The speed-up of 1.5 for 4 jobs at once is an assumption: the gaps between jobs and their CPU stages overlap, and the GPU is the limit. Not measured. |
| C | 90 (30 CPU optimisations, 60 GPU) | about 20 to 25 hours | the same: run it one job at a time | `docs/evidence/2026-11-28-uv-vis-benchmark`. A 21-atom GPU job there peaked within 400 MiB of the card's 8 GB, so 4 such jobs at once would run out of GPU memory. |
| Total | 840 | about 48 to 53 hours | about 38 to 45 hours | Tiers A0, A1 and B with `--parallel 4`, tier C one job at a time. |

The only measurement of jobs at once on the RTX 3070 is the smoke check above (4 small tier A0 jobs, 2.8 times faster with `--parallel 2`), so the `--parallel 4` column is an estimate to check on the first night. The advice above of N = 2 on the RTX 3070 still holds for any job that is larger than the pilot's molecules.

## Optional run

`--profile uv-vis-b-all-bases --tiers uv-vis` runs tier B in def2-TZVP and def2-TZVPD, the design's wider plan (1080 jobs, about 42 hours on the RTX 3070).
