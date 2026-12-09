# UV-Vis tiers A0 and A1: GPU jobs on the local RTX 3070, 2026-12-09

The 60 GPU jobs of tier A0 and the 30 jobs of tier A1 ran through the workbench on a local RTX 3070 (8 GB) with `python -m qchem_workbench.validation run --profile workstation --tiers uv-vis --uv-vis-a-only --devices gpu --parallel 2` in a copy of the runs folder that already held tier A0's 60 CPU jobs from the university Slurm cluster (see `2026-12-08-eureka-uv-vis`). The engine image was `qcw-engine:0.4.0`, `sha256:1b1ab36f63fa462d221d043df6cb87ac4ac80870158e37289288c00cae23a010`, the digest the CPU jobs used. The 90 jobs took 3016 s (50 minutes). The GPU was shared with another engine container, which held about 3.3 GB of its memory.

`report.md` and `results.json` are the suite's report. The cluster's name is replaced by `<cluster>`. No tolerance was changed.

## Tier A0: 55 of 60 pass, 5 benzene cases fail

Every comparison except benzene with B3LYP, PBE0 and CAM-B3LYP in the gas phase, and B3LYP and PBE0 in ethanol, agrees within 0.0001 eV and 0.0001 in oscillator strength; the largest difference among the passing cases is 7.6e-05 eV (ethylene, wB97X-3c, ethanol) and 7.4e-06 in oscillator strength. The five failing cases differ by up to 0.7 in oscillator strength.

The cause is in the states the GPU solver returns. For benzene with PBE0 in the gas phase, the CPU job's states 3 and 4 are the degenerate E1u pair at 7.4008 eV (oscillator strength 0.599 each). The GPU job returns neither: its states 3 to 5 are the dark states at 7.8159 eV and 7.9110 eV (a degenerate pair). Both jobs agree on states 1 and 2 (5.6051 and 6.3600 eV) to 2e-7 eV and on the ground-state energy to 3e-13 hartree. The GPU solver therefore misses a bright degenerate pair within the five requested states, and the comparison by energy order shows it as a difference. The benzene jobs with wB97X-3c and HF, and CAM-B3LYP in ethanol, did not miss it. This is a finding about GPU4PySCF 1.9.2 as the engine uses it, left open for follow-up.

## Tier A1: 27 of 30 pass, 3 fail

- Diazirine with PBE0: the 2A1 n-3p Rydberg state is 7.754 eV against the reference 7.723 eV (0.031 eV, tolerance 0.02), with matching oscillator strength. The report states that the reference's frozen core and ultrafine grid are not reproduced and that their size is unmeasured, so this is a candidate cause that this run does not separate.
- Cyclopropene with B3LYP and PBE0: the reference's 1B1 sigma-pi* state (6.363 eV for B3LYP and 6.462 eV for PBE0, f 0.004) is paired with the workbench's first B1 state at 6.148 and 6.385 eV. For B3LYP the workbench has a second B1 state at 6.362 eV with f 0.0042, which matches the reference to 0.001 eV and in f. The workbench computes a lower B1 Rydberg-like state (HOMO to LUMO+1, f 0.0036) that the reference does not list, so the same-symmetry position pairing in the suite's rule pairs the wrong state. The PBE0 case was not examined at the state level. The tolerance was applied as written, so both cases are recorded as failures.
