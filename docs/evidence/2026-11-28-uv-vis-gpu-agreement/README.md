# GPU against CPU for the UV-Vis methods

Run on 2026-11-30 by Claude for the project lead, as Task 10 of the UV-Vis plan. The test runs the UV-Vis step (`runner/excited.py`, `excited_states`) on the CPU and on the GPU for each method, compares the 5 reported singlets, and the step's GPU enablement in `core/methods.py` follows from the result. The gate is 1e-4 eV in energy and 1e-4 in oscillator strength for every reported state.

## What ran

- `tests/engine/test_engine_excited_gpu.py`, run by `bash scripts/engine-tests.sh tests/engine/test_engine_excited_gpu.py -v -s -rA` on the local NVIDIA GeForce RTX 3070 (8 GB, compute capability 8.6, no concurrent managed access) under Docker Desktop with WSL2. The launch mode was `normal`, because the image's patch record includes the Libxc host-memory patch.
- Image `qcw-engine-test:uvvis`, ID `sha256:5fb2de621747a0e0f470f4a3ffd17e62c16a1bd292868e905996f329492562d2` (`engine-tests.txt`, line 134), with PySCF 2.15.1 and GPU4PySCF 1.9.2. The image was built from the branch with the `excited.py` change below and before the enablement flags were set.
- Molecules: formaldehyde (the 2026-11-27 probe geometry) and pyridine and ethylene from QUESTDB at commit `dc2ce7b5b26f9763c808cd06d7abd3de06974b6f` (`geometries/xyz/pyridine.xyz`, `geometries/xyz/ethylene.xyz`).
- Each case uses the step's resolved settings with 5 states, which means 3 extra roots are computed and not reported. The basis set is def2-SVP, or vDZP for ωB97X-3c. The phases are the gas phase and IEF-PCM ethanol with non-equilibrium solvation. Each of the 5 methods ran with TDDFT and TDA (for Hartree-Fock, TDHF and CIS), which makes 60 tests.
- `engine-tests.txt` holds the full output. Each `MAXDIFF` line gives the largest energy and oscillator-strength differences of one case, followed by both devices' energies.

## Results

All 60 tests passed (`engine-tests.txt`, last line). The table gives the largest differences over the three molecules and both approximations.

| Method | Gas: max ΔE (eV) | Gas: max Δf | PCM ethanol: max ΔE (eV) | PCM ethanol: max Δf | GPU enabled |
|---|---|---|---|---|---|
| CAM-B3LYP | 3.27e-6 | 3.28e-6 | 1.43e-5 | 3.35e-6 | gas and PCM |
| PBE0 | 1.82e-5 | 9.22e-7 | 1.95e-5 | 2.34e-6 | gas and PCM |
| B3LYP | 1.77e-5 | 7.45e-6 | 3.20e-5 | 2.12e-6 | gas and PCM |
| ωB97X-3c | 2.97e-5 | 7.09e-6 | 3.49e-5 | 5.85e-6 | gas and PCM |
| Hartree-Fock | 7.61e-6 | 3.30e-6 | 8.55e-6 | 5.28e-6 | gas and PCM |

- **TDHF with PCM.** The 2026-11-28 PCM probe asked for 5 roots and no extra roots, and the GPU dropped formaldehyde's 9.950 eV state. With the step's 3 extra roots, both devices return the state: the CPU gives 4.64141, 9.83479, 9.95010, 10.91065 and 11.48516 eV, and the GPU gives 4.64141, 9.83478, 9.95009, 10.91065 and 11.48516 eV (`MAXDIFF pcm formaldehyde hf tddft`). Hartree-Fock is therefore enabled with PCM.
- **Dielectric constant on the GPU.** The first run (`engine-tests-first-run-excerpt.txt`, image `sha256:ddec5a5d…`) failed every GPU PCM case with `TypeError` at `float(mf.with_solvent.eps)`. GPU4PySCF 1.9.2's `PCM` object leaves `eps` as `None` after `solvent = "ethanol"`. Its `build()` calls `get_eps()`, which returns `eps` when it is set and otherwise the static constant from the solvent table by the solvent's name (`gpu4pyscf/solvent/pcm.py`, `PCM.get_eps` and `PCM.build`). The step now records the value that `build()` uses (`excited.engine_eps`), and it still raises an error when that value differs from the resolved setting. In the second run, the PCM tests also assert that the GPU and the CPU record the same `epsilon` and `epsilon_optical`, and all of them passed. The gas-phase results of the first run match the second run.

## Consequence

The step's `auto` device choice uses the GPU for every UV-Vis method in the gas phase and with PCM when a usable GPU is present. Each method's `gpu_source` and `pcm_gpu_source` cite this folder and the test file. After the flags were set, the full engine suite (`bash scripts/engine-tests.sh`, which includes this test file) passed on image `sha256:b6fa4e46a95ec9dd714cdf44a495a0ef349fb91bd6ea40baa3fdf85604d19581` with 304 passed and 1 expected failure.
