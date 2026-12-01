# Stability check of the UV-Vis step

Run on 2026-12-01 by Claude for the developer, as Task 10b of the UV-Vis plan. The probes chose how the UV-Vis step (`runner/excited.py`) detects a restricted ground state that is unstable for the spin it computes, and the engine tests check the result on both devices.

## The problem

PySCF 2.15.1 and GPU4PySCF 1.9.2 drop roots without an error. Their TDHF and TDDFT solver (`_lr_eig.real_eig`, through `TDDFT_subspace_eigen_solver`) keeps only roots with ω² > 0, and their TDA solver keeps only roots above `positive_eig_threshold`, 1e-3 hartree. In the Task 10 triplet run, both devices therefore reported 8.642 eV as the lowest TDHF triplet of ethylene, where CIS gives 3.585 eV (`docs/evidence/2026-11-28-uv-vis-gpu-agreement`). The step's earlier test for a root at or below zero never saw such a root.

## What ran

All probes ran in image `qcw-engine-test:uvvis` (PySCF 2.15.1, GPU4PySCF 1.9.2) on the local RTX 3070 and its host CPU, under the engine-tests GPU lock. The molecules are formaldehyde, ethylene and pyridine from `tests/engine`, with the step's resolved settings: def2-SVP (vDZP for ωB97X-3c), the gas phase and IEF-PCM ethanol. Probes 1 to 3 ran the first version of the check, which used one Davidson root and the 1e-3 hartree threshold for every approximation. Probes 4 and 5 ran the final version.

- `probe1.py` compares GPU4PySCF's and PySCF's `mf.stability(internal=True, external=True)` with the lowest eigenvalue of A (TDA) or A + B (TDDFT and TDHF), computed by a Davidson solve on the TD object's own matrix-vector product, and with the lowest root of a 4-state TD run. It also gives the lowest eigenvalue of A − B. `probe1-gpu-excerpt.txt` and `probe1-cpu-partial.txt` are the parts that ran before the probe was stopped; the CPU part ran before the A − B column was added.
- `probe2.py` repeats the comparison with a one-root solve from 13 unit vectors and one random vector against a 13-state TD run (`probe2-gpu-partial.txt`, stopped after pyridine).
- `probe3.py` runs the 13-state TD run and then the one-root solve started from its roots, for 3 molecules × 5 methods × 2 phases × 2 approximations × 2 spins on each device (`probe3-gpu.txt` and `probe3-cpu.txt`, 120 rows each).
- `probe4.py` reruns the probe-2 pyridine CIS singlet with the final solver setup (13 roots refined from 13 unit vectors, with no TD roots among the start vectors) against the one-root setup and `get_ab()`, and runs the stretched-H2 CIS triplet and the ethylene HF triplet in ethanol through the step (`probe4-gpu.txt`, `probe4-cpu.txt`).
- `probe5.py` repeats the full-response rows of probe 3 on the GPU with the final check, with its time (`probe5-gpu.txt`, 60 rows).

## Findings

- **The check flags the known cases.** The lowest triplet eigenvalue of A + B for Hartree-Fock is −0.0426 eV for ethylene, −0.7118 eV for pyridine and −0.6205 eV for pyridine in ethanol, on both devices. These are the only negative values among the probe-3 and probe-5 rows. For ethylene in the gas phase, it equals PySCF's RHF → UHF stability eigenvalue (−0.00156247 hartree in the `mf.stability` log), and the engine test checks it against a full diagonalisation of `get_ab()`.
- **The threshold depends on the approximation.** Full response drops a root only when ω² ≤ 0, so the step fails a TDDFT or TDHF job when the lowest eigenvalue of A + B is below the solve's residual tolerance, 1e-5 hartree. TDA drops roots at or below 1e-3 hartree, so the step fails a TDA job when its lowest root is below that value. The HF triplet of ethylene in ethanol has an A + B eigenvalue of 1.0034e-3 hartree (0.0273 eV) on the GPU and 1.0035e-3 hartree on the CPU, a hundred times the full-response tolerance, and the step reports its real lowest TDHF triplet at 0.4385 eV on both devices. The next-lowest positive value in probe 5 is 0.3168 eV, for HF triplets of formaldehyde.
- **TDA uses its own solve.** The step turns off the TDA filter (`positive_eig_threshold`) on its TD calculation, so the Davidson solve that computes the spectrum reports the low root. For H2 stretched to 3.0 Å, the CIS triplet run reports −4.3567 eV on both devices, equal to the lowest eigenvalue of A from `get_ab()`, and the step fails with `ground_state_unstable`.
- **A one-root Davidson solve can stop in the wrong symmetry block.** With 3 unit vectors (probe 1), the GPU missed the lowest CIS singlet of ethylene (9.3424 against 8.4334 eV) and of pyridine, and with 13 unit vectors and a random vector (probes 2 and 4), it still stopped at 6.3607 eV for the lowest CIS singlet of pyridine, where `get_ab()` gives 6.1541 eV. GPU4PySCF's `eigh` adds one correction vector per root after the first iteration, so a one-root solve refines only one block. With 13 roots refined from the same 13 unit vectors, the solve gives 6.1541 eV for A and 4.9469 eV for A + B on both devices, equal to `get_ab()` (probe 4). The step's check refines as many roots as the TD calculation and also starts from the TD roots.
- **Cost.** Over the 60 probe-5 rows, the full-response check took 675 s against 529 s for the 13-state TD runs on the GPU (128 %), because it refines 13 roots. A TDA job runs no separate check. GPU4PySCF's `mf.stability` with internal and external analysis took 15 to 150 s per molecule in probe 1.
- **`mf.stability` does not fit the step.** It uses the equilibrium solvent response, while the TD calculation uses non-equilibrium (optical) PCM. For ethylene HF in ethanol, it reported the reference as stable while the step's own A + B had an eigenvalue of 0.0273 eV. It also has no test for the TDA matrix A, whose low roots the TDA solver drops as well.
- **A − B was positive in every probe-1 case** (4.4 to 6.8 eV). The step reports a failure of the engines' A − B factorisation as `ground_state_unstable` (`docs/decisions.md`, "A failed UV-Vis step").

## Engine tests

`engine-tests.txt` records `bash scripts/engine-tests.sh tests/engine/test_engine_excited_stability.py tests/engine/test_engine_excited.py -v -s -rA` on image `sha256:eea782d1f98953013845342b960688fd26e4dd9d24f91f285f629f795ac6b93d`, filtered by the awk program in `docs/evidence/2026-11-28-uv-vis-gpu-agreement/README.md` with `STABILITY`, `UNSTABLE` and `STABLE` lines added. It has 51 passed.

- On both devices, the lowest eigenvalue of A + B from the check, and the lowest TDA root of the step, match a full diagonalisation of `get_ab()` to 1e-6 hartree, for singlets and triplets of ethylene and pyridine, and for stretched H2 under TDA.
- TDHF triplets of ethylene (gas phase) and pyridine (gas phase and ethanol) fail with `ground_state_unstable`, and the ethylene message states −0.0426 eV. The stretched-H2 CIS triplet fails with the TDA message.
- CIS triplets of ethylene, TDHF singlets of ethylene (7.94801 eV) and TDHF triplets of ethylene in ethanol (0.438486 eV on the CPU, 0.438468 eV on the GPU) still run.

The full engine suite on the final code is recorded in `docs/evidence/2026-11-28-uv-vis-gpu-agreement/engine-tests-full-suite.txt`.

## Documented limits

- The `get_ab()` cross-check covers ethylene, pyridine and stretched H2 in the gas phase. The non-equilibrium PCM matrix-vector product that the check uses in a solvent is not compared with `get_ab()`. Only the agreement between the devices supports it (probe 3 and the PCM cases of the engine tests).
- No molecule in the tests has a ground state that is unstable toward complex orbital rotations. The step's handling of the three ways the engines fail on such a ground state is covered by host unit tests that simulate each failure (`tests/unit/test_runner_excited.py`).
