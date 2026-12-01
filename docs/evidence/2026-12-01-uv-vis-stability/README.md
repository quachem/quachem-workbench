# Stability check of the UV-Vis step

Run on 2026-12-01 by Claude for the developer, as Task 10b of the UV-Vis plan. The probes chose how the UV-Vis step (`runner/excited.py`) detects a restricted ground state that is unstable for the spin it computes, and the engine tests check the result on both devices.

## The problem

PySCF 2.15.1 and GPU4PySCF 1.9.2 drop roots without an error. Their TDHF and TDDFT solver (`_lr_eig.real_eig`, through `TDDFT_subspace_eigen_solver`) keeps only roots with ω² > 0, and their TDA solver keeps only roots above `positive_eig_threshold`, 1e-3 hartree. In the Task 10 triplet run, both devices therefore reported 8.642 eV as the lowest TDHF triplet of ethylene, where CIS gives 3.585 eV (`docs/evidence/2026-11-28-uv-vis-gpu-agreement`). The step's earlier test for a root at or below zero never saw such a root.

## What ran

All probes ran in image `qcw-engine-test:uvvis` (PySCF 2.15.1, GPU4PySCF 1.9.2) on the local RTX 3070 and its host CPU, under the engine-tests GPU lock. The molecules are formaldehyde, ethylene and pyridine from `tests/engine`, with the step's resolved settings: def2-SVP (vDZP for ωB97X-3c), the gas phase and IEF-PCM ethanol.

- `probe1.py` compares GPU4PySCF's and PySCF's `mf.stability(internal=True, external=True)` with the lowest eigenvalue of A (TDA) or A + B (TDDFT and TDHF), computed by a Davidson solve on the TD object's own matrix-vector product, and with the lowest root of a 4-state TD run. It also gives the lowest eigenvalue of A − B. `probe1-gpu-excerpt.txt` and `probe1-cpu-partial.txt` are the parts that ran before the probe was stopped; the CPU part ran before the A − B column was added.
- `probe2.py` repeats the comparison with the step's first `response_stability` (13 unit vectors and one random vector as start vectors) against a 13-state TD run (`probe2-gpu-partial.txt`, stopped after pyridine).
- `probe3.py` runs the step's final order: the 13-state TD run, then `response_stability` started from its roots. It covers 3 molecules × 5 methods × 2 phases × 2 approximations × 2 spins on each device (`probe3-gpu.txt` and `probe3-cpu.txt`, 120 rows each).

## Findings

- **The check flags the known cases.** The lowest triplet eigenvalue of A + B for Hartree-Fock is −0.0426 eV for ethylene, −0.7118 eV for pyridine and −0.6205 eV for pyridine in ethanol, on both devices. These are the only negative values among the 240 probe-3 rows. For ethylene in the gas phase, it equals PySCF's RHF → UHF stability eigenvalue (−0.00156247 hartree in the `mf.stability` log), and the engine test checks it against a full diagonalisation of `get_ab()`.
- **Every other case is stable.** The next-lowest value is +0.0273 eV, for HF triplets of ethylene in ethanol, where the TD run gives a real lowest root of 0.4385 eV. This value is just above the 1e-3 hartree (0.0272 eV) threshold on both devices. Probe 3 has no TDA row where the check and the lowest TD root differ by more than 1e-4 eV. The devices agree to within 1e-4 eV on every row.
- **A Davidson solve for one root needs the TD roots among its start vectors.** With 3 unit vectors (probe 1), the GPU missed the lowest CIS singlet of ethylene (9.3424 against 8.4334 eV) and of pyridine, and with 13 unit vectors and a random vector (probe 2), it still missed the lowest CIS singlet of pyridine (6.3607 against 6.1541 eV). A one-root solve converges inside the symmetry blocks its start vectors touch. With the TD calculation's own roots among the start vectors (probe 3), the eigenvalue is variational, so it is at or below what the reported roots imply.
- **Cost.** Over the 120 probe-3 rows, the check took 25 % of the time of the 13-state TD runs on the GPU (321 s against 1261 s, at most 79 % for one row) and 17 % on the CPU (728 s against 4290 s). GPU4PySCF's `mf.stability` with internal and external analysis took 15 to 150 s per molecule in probe 1, and its external analysis also runs a real → complex solve that the step does not need.
- **`mf.stability` does not fit the step.** It uses the equilibrium solvent response, while the TD calculation uses non-equilibrium (optical) PCM. For ethylene HF in ethanol, it reported the reference as stable while the step's own A + B had an eigenvalue of 0.0273 eV. It also has no test for the TDA matrix A, whose low roots the TDA solver drops as well.
- **A − B was positive in every probe-1 case** (4.4 to 6.8 eV). The step does not test it (`docs/decisions.md`, "A failed UV-Vis step").

## Engine tests

`engine-tests.txt` records two runs on image `sha256:1f74429c193116a937e495b7f2ac93fac9bffc5165a55ea9862c001919d64d6f`, filtered by the awk program in `docs/evidence/2026-11-28-uv-vis-gpu-agreement/README.md` with `STABILITY` and `UNSTABLE` lines added.

- Run A covers `tests/engine/test_engine_excited_stability.py` and `tests/engine/test_engine_excited.py`, with 31 passed. On both devices, the check's lowest eigenvalue matches a full diagonalisation of `get_ab()` to 1e-6 hartree for A and A + B, singlet and triplet, on ethylene. TDHF triplets of ethylene and pyridine fail with `ground_state_unstable`, and the ethylene message states −0.0426 eV. CIS triplets and TDHF singlets of ethylene still run.
- Run B covers the Hartree-Fock cases of `tests/engine/test_engine_excited_gpu.py` (`-k hf`), with 24 passed. Those cases now expect `ground_state_unstable` on both devices for TDHF triplets of ethylene (gas phase) and pyridine (gas phase and ethanol), and agreement as before for every other case.
