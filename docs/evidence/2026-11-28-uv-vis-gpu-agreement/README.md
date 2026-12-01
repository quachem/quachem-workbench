# GPU against CPU for the UV-Vis methods

Run on 2026-11-30 and 2026-12-01 by Claude for the developer, as Task 10 of the UV-Vis plan. The tests run the UV-Vis step (`runner/excited.py`, `excited_states`) on the CPU and on the GPU for each method, compare the 5 reported singlets and, in a second run, the 5 reported triplets, and the step's GPU enablement in `core/methods.py` follows from the results. The gate is 1e-4 eV in energy and 1e-4 in oscillator strength for every reported state.

## What ran

- `tests/engine/test_engine_excited_gpu.py`, run by `bash scripts/engine-tests.sh tests/engine/test_engine_excited_gpu.py -v -s -rA` on the local NVIDIA GeForce RTX 3070 (8 GB, compute capability 8.6, no concurrent managed access) under Docker Desktop with WSL2. The launch mode was `normal`, because the image's patch record includes the Libxc host-memory patch. The engine versions are PySCF 2.15.1 and GPU4PySCF 1.9.2 in image `qcw-engine-test:uvvis`.
- Molecules: formaldehyde (the 2026-11-27 probe geometry) and pyridine and ethylene from QUESTDB at commit `dc2ce7b5b26f9763c808cd06d7abd3de06974b6f` (`geometries/xyz/pyridine.xyz`, `geometries/xyz/ethylene.xyz`).
- Each case uses the step's resolved settings with 5 states, which means 3 extra roots are computed and not reported. The basis set is def2-SVP, or vDZP for ωB97X-3c. The phases are the gas phase and IEF-PCM ethanol with non-equilibrium solvation. Each of the 5 methods ran with TDDFT and TDA (for Hartree-Fock, TDHF and CIS), for singlets and for triplets, which made 120 tests. Since 2026-12-01 the file leaves out the three TDHF triplet cases whose restricted ground state is unstable (see below), which makes 117 tests.
- The triplet tests assert that both devices report an oscillator strength of exactly zero for every triplet, because the step sets it to zero for a spin-forbidden transition. A job with `spin = "both"` runs the singlet and the triplet calculations on one SCF, so the two sets of tests cover it.

## Logs

The logs are filtered, because `-s` writes several hundred kilobytes of engine output per run. Each file keeps the image ID, the pytest header, every test ID with its `MAXDIFF` line and outcome, and everything from the first `FAILURES`, `ERRORS`, `warnings summary` or `short test summary info` section to the end, which includes the summary line. The filter is this awk program, applied to the raw output:

```awk
/^=+ (FAILURES|ERRORS|warnings summary|short test summary info) =+$/ { tail = 1 }
tail { print; next }
/writing image sha256|naming to docker|test session starts|^platform |^rootdir|^collect|MAXDIFF|^(PASSED|FAILED|ERROR|SKIPPED|XFAIL|XPASS)/ { print; next }
/^tests\/[^ ]*::/ { sub(/ #INFO.*/, ""); print }
```

- `engine-tests-singlets.txt` records the singlet run on image `sha256:5fb2de621747a0e0f470f4a3ffd17e62c16a1bd292868e905996f329492562d2`. The image was built before the enablement flags were set, and the flags do not affect a test that names the device.
- `engine-tests-triplets.txt` records the triplet run (`-k triplet`) on image `sha256:b6fa4e46a95ec9dd714cdf44a495a0ef349fb91bd6ea40baa3fdf85604d19581`.
- `engine-tests-full-suite.txt` records the full engine suite (`bash scripts/engine-tests.sh -v -s -rA`) on the final code, with the stability check of 2026-12-01 in place, on image `sha256:6f6fe36a519b8c6e3a0a5914f03638a09f01b0f3a46cc4dc2dd2f822e8d0d6f8`, with 399 passed and 1 expected failure in 3 h 36 min. Its filter also keeps the `STABILITY`, `UNSTABLE` and `STABLE` lines of the stability tests. Its 117 `MAXDIFF` lines give the maxima in the table below.
- `engine-tests-first-run-excerpt.txt` is an excerpt of the first singlet run, whose PCM cases failed (see below).

Each `MAXDIFF` line gives the largest energy and oscillator-strength differences of one case, followed by both devices' energies.

## Results

All 60 singlet tests and all 60 triplet tests passed in the first runs (`engine-tests-singlets.txt`, `engine-tests-triplets.txt`), and all 117 tests passed in the full-suite run on the final code. The table gives the largest differences of the full-suite run over the three molecules and both approximations. The triplet oscillator strengths are zero on both devices, so the table omits them.

| Method | Gas singlets: ΔE (eV) / Δf | Gas triplets: ΔE (eV) | PCM singlets: ΔE (eV) / Δf | PCM triplets: ΔE (eV) | GPU enabled |
|---|---|---|---|---|---|
| CAM-B3LYP | 3.27e-6 / 3.28e-6 | 2.95e-6 | 1.43e-5 / 3.36e-6 | 1.62e-5 | gas and PCM |
| PBE0 | 1.82e-5 / 9.22e-7 | 1.97e-5 | 1.95e-5 / 2.34e-6 | 2.52e-5 | gas and PCM |
| B3LYP | 1.77e-5 / 7.45e-6 | 1.76e-5 | 3.20e-5 / 2.12e-6 | 3.26e-5 | gas and PCM |
| ωB97X-3c | 2.97e-5 / 7.09e-6 | 2.90e-5 | 3.49e-5 / 5.85e-6 | 3.69e-5 | gas and PCM |
| Hartree-Fock | 7.61e-6 / 3.30e-6 | 8.21e-6 | 8.55e-6 / 5.28e-6 | 1.76e-5 | gas and PCM |

- **TDHF with PCM.** The 2026-11-28 PCM probe asked for 5 roots and no extra roots, and the GPU dropped formaldehyde's 9.950 eV state. With the step's 3 extra roots, both devices return the state: the CPU gives 4.64141, 9.83479, 9.95010, 10.91065 and 11.48516 eV, and the GPU gives 4.64141, 9.83478, 9.95009, 10.91065 and 11.48516 eV (`MAXDIFF pcm formaldehyde hf tddft`). Hartree-Fock is therefore enabled with PCM.
- **Dielectric constant on the GPU.** The first run (`engine-tests-first-run-excerpt.txt`, image `sha256:ddec5a5d…`) failed every GPU PCM case with `TypeError` at `float(mf.with_solvent.eps)`. GPU4PySCF 1.9.2's `PCM` object leaves `eps` as `None` after `solvent = "ethanol"`. Its `build()` calls `get_eps()`, which returns `eps` when it is set and otherwise the static constant from the solvent table by the solvent's name (`gpu4pyscf/solvent/pcm.py`, `PCM.get_eps` and `PCM.build`). The step now records the value that `build()` uses (`excited.engine_eps`, with host unit tests in `tests/unit/test_runner_excited.py`), and it still raises an error when that value differs from the resolved setting. The PCM tests also assert that the GPU and the CPU record the same `epsilon` and `epsilon_optical`, and all of them passed. The gas-phase results of the first run match the later run.

- **Unstable TDHF triplets.** In the triplet run, both devices agreed on TDHF triplet lists for ethylene and pyridine that left out the lowest states (ethylene's lowest TDHF triplet was 8.642 eV where CIS gives 3.585 eV), because both engines drop roots with ω² ≤ 0 without an error. Since 2026-12-01 the step checks the restricted ground state for each spin, and these TDHF triplet cases (ethylene in the gas phase, and pyridine in the gas phase and in ethanol) fail with `ground_state_unstable` on both devices (`docs/evidence/2026-12-01-uv-vis-stability`). The agreement tests leave those cases out, and `test_tdhf_triplets_fail_the_step_as_an_unstable_ground_state` in `tests/engine/test_engine_excited_stability.py` checks the failure on both devices.

## Documented limits

- PCM agreement was tested in ethanol only. The step resolves every named solvent through the same `get_eps()` path on the GPU, but no other solvent has been run on both devices.
- The comparison used def2-SVP and vDZP. The step's default basis set, def2-TZVP, has not been compared.

## Consequence

The step's `auto` device choice uses the GPU for every UV-Vis method, for singlets, triplets and both, in the gas phase and with PCM, when a usable GPU is present. Each method's `gpu_source` and `pcm_gpu_source` cite this folder and the test file. The full engine suite on the final code, which includes this test file and the stability check, passed on 2026-12-01 (`engine-tests-full-suite.txt`).
