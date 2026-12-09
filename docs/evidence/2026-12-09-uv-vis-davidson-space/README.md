# UV-Vis: the Davidson solve missed benzene's bright E1u pair on the GPU, 2026-12-09

Tier A0 (`2026-12-09-validation-workstation-a-only`) failed five benzene cases because the GPU spectra had no bright E1u pair, which the CPU spectra had. The cause is in the Davidson solver's settings, and the fix is in `runner/excited.py` (`davidson_space_inc`, recorded in `docs/decisions.md`, "UV-Vis step: the Davidson solve").

## Cause

- GPU4PySCF 1.9.2 sets `MAX_SPACE_INC = None` in `gpu4pyscf/tdscf/_lr_eig.py` (pull request 704 in pyscf/gpu4pyscf, merged 30 March 2026, released in 1.7.0; master still has it). PySCF 2.15.1 sets 20. Both solvers follow `max(nroots, min(MAX_SPACE_INC, half the vector length))` Ritz vectors, so the GPU followed exactly the 8 roots the step asked for.
- For benzene with B3LYP/def2-SVP and 8 roots, the initial guess has 10 vectors (the 8 lowest orbital gaps and their degenerate partners). After the first iteration the solver keeps 8 Ritz vectors, and the E1u pair's Ritz values start above them. The solver never expands toward the pair and converges on the higher states (`cpu-space-inc-none-davidson-log.txt`).
- PySCF on the CPU misses the pair in the same way with `MAX_SPACE_INC = None`, and GPU4PySCF finds it with 20 (`cpu-space-inc.py` and `cpu-space-inc-output.txt`, `repro.py` and `repro-output.txt`). The engines' arithmetic agrees. The difference comes from this one setting.
- A full diagonalisation of PySCF's A and B matrices (`exact.py`, `exact-output.txt`) gives 5.52472, 6.26971, 7.33247, 7.33247 and 7.58572 eV for the five lowest roots. At 8 roots the solver misses the pair with None and finds every root with 10, 12, 16 or 20. At 30 roots it finds every root both with 30 and with 60.
- No GPU4PySCF issue reports this (searched 9 December 2026). A draft issue is in `DRAFT-upstream-issue.md`, not posted.

## Fix

- The step sets the engine's `MAX_SPACE_INC` to twice its roots, and at least 20, for each TD calculation on both devices, and then restores the engine's value. At ten roots or fewer this is PySCF's own value, so CPU jobs of that size run as before. Twice the roots is a workbench choice, provisional; the step's three extra roots cover a root missed at the top of the list, and they do not cover one missed in the middle.
- Unit tests check the value and its restoration after a solve and after an error (`tests/unit/test_runner_excited.py`). Engine tests check that benzene's B3LYP singlets match the full diagonalisation on each device, with the E1u pair at f = 0.593, and that the GPU and the CPU agree for TDDFT and TDA (`engine-tests-benzene.txt`: 4 passed, largest difference 2.7e-6 eV).

## Tiers A0 and A1 after the fix

- All 150 jobs ran locally on the image built from this branch, `qcw-engine:uvdebug`, `sha256:b664a982970e1f74957cb363f672eac5df4877017a2da9ae48233581238f9160`. The 60 CPU jobs ran with `--devices cpu --parallel 3` (9045 s), and the 90 GPU jobs ran on the RTX 3070 with `--devices gpu --parallel 2` (2835 s). The report and results are in `validation-a0-a1/`.
- Tier A0: 60 of 60 pass. The largest differences are 4.0e-5 eV and 8.9e-6 in oscillator strength, and the ten benzene rows agree to 3.3e-5 eV.
- Tier A1: 30 of 30 pass, with the two data changes below.

## Tier A1 findings

- Cyclopropene with B3LYP and PBE0: each method places a π→3s Rydberg B1 state (HOMO→LUMO+1, a diffuse virtual orbital with ⟨r²⟩ 66 bohr²) below the σ→π* state (HOMO−1→LUMO, the compact π* orbital with ⟨r²⟩ 14 bohr²) that QUESTDB and the reference list. CAM-B3LYP orders them the other way (`a1cpu.py`, `a1cpu-cyclopropene.txt`, from the CPU). The reference's 1B1 matches the second B1 state to 0.001 eV. Tier A1 data can now give a state's position in the method's own order (`tddft_index`) with the reason, and the report prints the reason under the state's table.
- Diazirine with PBE0: Table S6 prints 7.723 eV for 2A1, and Table S12 prints f = 0.110. The workbench's A1 state has f = 0.1095 at 7.7536 eV, and its dark A2 n→3p state is at 7.7231 eV. With a frozen core and the (99, 590) grid, both states move by 0.0003 eV or less (`a1cpu-diazirine-pbe0.txt`). The B3LYP and CAM-B3LYP 2A1 values agree with the reference to 0.0005 eV. Table S6's PBE0 value is therefore taken as the A2 state's energy, and the state is left out like the two misprints already listed in `uvvis_sarkar_a1.toml`.
- These runs measure the frozen-core and grid difference for diazirine with PBE0 at 0.0015 eV or less for every state.
