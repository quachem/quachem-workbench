# UV-Vis: the Davidson solve missed benzene's bright E1u pair on the GPU, 2026-12-09

Tier A0 (`2026-12-09-validation-workstation-a-only`) failed five benzene cases because the GPU spectra had no bright E1u pair, which the CPU spectra had. The cause is in the Davidson solver's settings, and the fix is in `runner/excited.py` (`davidson_space_inc`, now in `core/uvvis.py`, recorded in `docs/decisions.md`, "UV-Vis step: the Davidson solve").

## Cause

- GPU4PySCF 1.9.2 sets `MAX_SPACE_INC = None` in `gpu4pyscf/tdscf/_lr_eig.py` (pull request 704 in pyscf/gpu4pyscf, merged 30 March 2026, released in 1.7.0; master still has it). PySCF 2.15.1 sets 20. Both solvers follow `max(nroots, min(MAX_SPACE_INC, half the vector length))` Ritz vectors, so the GPU followed exactly the 8 roots the step asked for.
- For benzene with B3LYP/def2-SVP and 8 roots, the initial guess has 10 vectors (the 8 lowest orbital gaps and their degenerate partners). After the first iteration the solver keeps 8 Ritz vectors, and the E1u pair's Ritz values start above them. The solver never expands toward the pair and converges on the higher states (`cpu-space-inc-none-davidson-log.txt`).
- PySCF on the CPU misses the pair in the same way with `MAX_SPACE_INC = None`, and GPU4PySCF finds it with 20 (`cpu-space-inc.py` and `cpu-space-inc-output.txt`, `repro.py` and `repro-output.txt`). The engines' arithmetic agrees. The difference comes from this one setting.
- A full diagonalisation of PySCF's A and B matrices (`exact.py`, `exact-output.txt`) gives 5.52472, 6.26971, 7.33247, 7.33247 and 7.58572 eV for the five lowest roots. At 8 roots the solver misses the pair with None and finds every root with 10, 12, 16 or 20. At 30 roots it finds every root both with 30 and with 60.
- No GPU4PySCF issue reported this when we searched on 9 December 2026. We reported it as [pyscf/gpu4pyscf#1105](https://github.com/pyscf/gpu4pyscf/issues/1105) on 12 December 2026 (`upstream-issue-1105.md`).

## Fix

- The step sets the engine's `MAX_SPACE_INC` to twice its roots, and at least 20, for each TD calculation on both devices, and then restores the engine's value. At ten roots or fewer this is PySCF's own value, so CPU jobs of that size run as before. Twice the roots is a workbench choice, provisional; the step's three extra roots cover a root missed at the top of the list, and they do not cover one missed in the middle.
- Unit tests check the value and its restoration after a solve and after an error (`tests/unit/test_runner_excited.py`). Engine tests check that benzene's B3LYP singlets match the full diagonalisation on each device, with the E1u pair at f = 0.593, and that the GPU and the CPU agree for TDDFT and TDA (`engine-tests-benzene.txt`: 4 passed, largest difference 2.7e-6 eV).

## How far the fault reached

On 23 December 2026 `compare-saved-jobs.py` compared the states of the validation jobs saved on 8 to 11 December, job by job, without running anything. `saved-jobs.txt` is its output. The pre-fix image is `qcw-engine:0.4.0`, whose TD solve is the one in releases 0.3.0 to 0.8.0: all of them pin GPU4PySCF 1.9.2 and none sets `MAX_SPACE_INC`.

- **GPU, before the fix:** 90 jobs on 14 molecules of up to 12 atoms, with at most 13 states computed. The five benzene jobs above are the only ones with a missing state. Of benzene's ten jobs, ωB97X-3c and HF in both phases and CAM-B3LYP in ethanol have the pair.
- **CPU, before the fix:** no state is missing in 569 jobs on 65 molecules, with at most 53 states computed. Benzene has the pair in all ten of its jobs.
- **GPU, after the fix:** no state is missing against the CPU in 168 jobs on 64 molecules, with at most 34 states computed. Of these, 138 are tier B jobs with CAM-B3LYP and PBE0 in def2-TZVP. The largest difference is 1.2e-4 eV.

Benzene is the only molecule here with a bright pair of equal energy that a job asked for, and no pre-fix GPU job tested another number of states for it. These jobs therefore do not show which other molecules a GPU spectrum from those releases is wrong for.

**The merged code, 23 December 2026.** `test_benzene_b3lyp_tddft_finds_the_bright_degenerate_e1u_pair_on_each_device[gpu]` ran on the RTX 3070 in the engine image, with the source mounted. The code of the main branch before the merge (`a7f0156`) failed it: its states 3 to 5 were 7.58572, 7.58574 and 7.76690 eV, so the pair at 7.33247 eV was missing. The merged code passed.

**What GPU4PySCF 1.9.2's code says.** For TDDFT the solver starts from the N lowest orbital gaps and any within 1e-3 hartree of the last one, and it then improves only the N lowest approximate states. Benzene starts with ten vectors for N = 8, so two of them are set aside in the first cycle. The code does not need two states of equal energy for this: a single state that others overtake in a later cycle is set aside in the same way. In a molecule without symmetry such a state mixes into the ones being improved and can come back, but the code does not guarantee it. The runs below measure these cases.

**Six cases on the RTX 3070, 23 December 2026.** `reach.py` solves each case with the pre-fix setting and compares it with the fixed setting and ten more states. The workbench computes three more states than it reports. Every solve converged. `reach.txt` holds the output.

| Case | Computed / reported | Missing with the pre-fix setting |
|---|---|---|
| Benzene, D6h, B3LYP/def2-SVP | 8/5 | the bright pair at 7.332 eV (f = 0.593 each) |
| | 10/7, 13/10, 23/20 | none |
| | 18/15 | a dark pair at 9.093 eV, the 15th and 16th states |
| Benzene, D6h, CAM-B3LYP/def2-TZVP, the default job | 13/10 | none |
| Benzene, D6h, B3LYP/def2-SVP, Tamm-Dancoff approximation | 8/5, 13/10 | none |
| Naphthalene, D2h, B3LYP/def2-SVP | 6/3 | the dark 6th state, 6.409 eV |
| | 8/5 | the dark 8th state, 6.679 eV |
| | 10/7 | the dark 8th and 9th states, 6.679 and 6.690 eV |
| | 13/10, 18/15 | none |
| Benzene with each coordinate moved by up to 0.005 Å, and by up to 0.05 Å | 8/5, 13/10 | none |
| 1-Phenylethanol, no symmetry | 6/3, 8/5, 10/7, 13/10, 18/15 | none |

- **States of equal energy are not needed.** Naphthalene has no states that are equal by symmetry, and it loses single states.
- **Every loss is in a symmetric molecule.** Moving benzene's atoms by 0.005 Å was enough to bring the pair back. A structure the workbench optimised can be closer to symmetric than that, and no run tested one.
- **A bright band was lost only in benzene with five states reported.** Dark states were lost at several state counts, including benzene with 15 reported, where one of the two lost states belongs to the reported ones. Asking for more states is therefore not a safeguard.
- **At the default of ten reported states, nothing was lost** in benzene, both distorted benzenes, naphthalene and 1-phenylethanol.
- The Tamm-Dancoff approximation has a solver of its own, which moves on to higher states as the lower ones converge. It lost nothing in this one test.
- One molecule without symmetry lost nothing. That does not show that others are safe.

## Tiers A0 and A1 after the fix

- All 150 jobs ran locally on the image built from this branch, `qcw-engine:uvdebug`, `sha256:b664a982970e1f74957cb363f672eac5df4877017a2da9ae48233581238f9160`. The 60 CPU jobs ran with `--devices cpu --parallel 3` (9045 s), and the 90 GPU jobs ran on the RTX 3070 with `--devices gpu --parallel 2` (2835 s). The report and results are in `validation-a0-a1/`.
- Tier A0: 60 of 60 pass. The largest differences are 4.0e-5 eV and 8.9e-6 in oscillator strength, and the ten benzene rows agree to 3.3e-5 eV.
- Tier A1: 30 of 30 pass, with the two data changes below.

## Tier A1 findings

- Cyclopropene with B3LYP and PBE0: each method places a π→3s Rydberg B1 state (HOMO→LUMO+1, a diffuse virtual orbital with ⟨r²⟩ 66 bohr²) below the σ→π* state (HOMO−1→LUMO, the compact π* orbital with ⟨r²⟩ 14 bohr²) that QUESTDB and the reference list. CAM-B3LYP orders them the other way (`a1cpu.py`, `a1cpu-cyclopropene.txt`, from the CPU). The reference's 1B1 matches the second B1 state to 0.001 eV. Tier A1 data can now give a state's position in the method's own order (`tddft_index`) with the reason, and the report prints the reason under the state's table.
- Diazirine with PBE0: Table S6 prints 7.723 eV for 2A1, and Table S12 prints f = 0.110. The workbench's A1 state has f = 0.1095 at 7.7536 eV, and its dark A2 n→3p state is at 7.7231 eV. With a frozen core and the (99, 590) grid, both states move by 0.0003 eV or less (`a1cpu-diazirine-pbe0.txt`). The B3LYP and CAM-B3LYP 2A1 values agree with the reference to 0.0005 eV. Table S6's PBE0 value is therefore taken as the A2 state's energy, and the state is left out like the two misprints already listed in `uvvis_sarkar_a1.toml`.
- These runs measure the frozen-core and grid difference for diazirine with PBE0 at 0.0015 eV or less for every state.
