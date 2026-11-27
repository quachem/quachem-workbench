# Plan 1 test run

## Run after the four follow-up fixes

Date: 2026-11-23, on the same machine. These fixes cover symmetry failures, the linear and planar symmetry tests, the GPU flag rule and the methods-paragraph argument. They changed `runner/symmetry.py`, `runner/frequencies.py`, `runner/run.py`, `runner/device.py`, `executors/local.py`, `core/result.py`, `core/methods_text.py` and `cli/main.py`, so only the affected suites ran. The full engine suite, the Docker integration test and the end-to-end run were not repeated, and the production image was not rebuilt.

| Suite | Command | Result |
|---|---|---|
| Host unit and invariants | `python -m uv run --extra app pytest tests/unit tests/invariants` | 282 passed, 1 skipped in 2.12 s (the POSIX permission-bit test). |
| Lint | `python -m uv run ruff check .` | All checks passed. |
| Engine tests these fixes touch (test image `sha256:82cc7d47510a7d562e96e581cb6f7351f5282c977bb613419deee7ed7d24ccdb`, GPU visible) | `bash scripts/engine-tests.sh tests/engine/test_engine_run_bundle.py tests/engine/test_engine_symmetry.py tests/engine/test_engine_frequencies.py -v -k "<selection>"`. The selection is all of `test_engine_run_bundle.py` and `test_engine_symmetry.py`, and every test in `test_engine_frequencies.py` that calls `harmonic_analysis_with_ir`. | 52 passed, 29 deselected in 547.25 s. Exit code 0. |

No test failed. The production image and end-to-end results below come from the run before these fixes.

## Run after the final review fixes

Date: 2026-11-23. Branch `plan-1-engine-core` as of 2026-11-23 (the working tree held no changes to tracked files when the suites ran).

### Hardware

- GPU: NVIDIA GeForce RTX 3070, compute capability 8.6, 8589410304 bytes of memory, CUDA driver version 13030 and CUDA runtime version 12080, as `qcw engine info --json` reported from the GPU probe inside the engine container (below).
- Launch mode: `concurrentManagedAccess` is 0 on this machine under WSL2, so the runner uses synchronous kernel launches (`CUDA_LAUNCH_BLOCKING=1`) for GPU jobs, and `qcw engine info` reports `"launch_mode": "synchronous"`.

### Images

| Image | Image ID |
|---|---|
| `qcw-engine:0.1.0.dev0` (production, built with `qcw engine build --json`) | `sha256:f62fb39f885d19a40bd56ec0ea3d7c1fd5f856bf5825f47d819dea0e9013ecd2` |
| `qcw-engine-test:dev` (built by `scripts/engine-tests.sh`) | `sha256:a7b39f29701ffc7c1f8c125efc8885d316602688c9f3395b34e7b01e703049f6` |

`qcw engine info --json` printed:

```json
{"schema": "qcw.engine-info.v1", "image": "qcw-engine:0.1.0.dev0", "digest": "sha256:f62fb39f885d19a40bd56ec0ea3d7c1fd5f856bf5825f47d819dea0e9013ecd2", "gpu": {"found": true, "name": "NVIDIA GeForce RTX 3070", "compute_capability": "8.6", "total_memory_bytes": 8589410304, "driver_version": 13030, "runtime_version": 12080, "concurrent_managed_access": false, "usable": true, "reason": null, "launch_mode": "synchronous"}}
```

### Suites

| Suite | Command | Result |
|---|---|---|
| Host unit and invariants | `python -m uv run --extra app pytest tests/unit tests/invariants` | 268 passed, 1 skipped in 1.93 s. The skipped test is `tests/unit/test_result_and_bundle.py:177`, which needs POSIX permission bits. |
| Lint | `python -m uv run ruff check .` | All checks passed. |
| Engine (inside `qcw-engine-test:dev`, GPU visible, no network) | `bash scripts/engine-tests.sh -v` | 88 passed in 1552.31 s (0:25:52). Exit code 0. |
| Docker integration | `QCW_DOCKER_TESTS=1 python -m uv run --extra app pytest tests/docker -v` | 1 passed in 5.35 s (`test_engine_container_completes_a_job_with_no_network`). |

No test failed, so no test was rerun.

### End-to-end command-line run on the GPU

Command: `python -m uv run --extra app qcw run water-b3lyp-opt-freq.toml --out <scratch folder outside the repository> --json`. The input file, also outside the repository, sets `task = "opt-freq"`, `method = "b3lyp-d3bj"` and `basis = "def2-svp"` for the water geometry of `examples/water-opt-freq.toml`.

- Exit code: 0, after 61.5 s of wall time. Output schema: `qcw.run.v1`.
- Status: completed. Device: gpu, with `gpu_mode` synchronous on the NVIDIA GeForce RTX 3070 (from the result's provenance).
- Energy: -76.35888970311282 hartree.
- Harmonic frequencies from `result.json`: 1638.718831857584, 3791.4179665174015 and 3886.5133155133726 cm-1.
- `is_minimum`: true, with `imaginary_count` 0, a residual gradient of 4.35e-6 hartree/bohr RMS, and no warnings.
- Thermochemistry: point group C2v, symmetry number 2; Gibbs energy -76.35532876596184 hartree (absolute, including E).
- Dipole: (0.0, 0.0, -2.0046) debye about the centre of mass (`dipole_origin` "centre_of_mass").
- Phase: gas. The result's provenance records image digest `sha256:f62fb39f885d19a40bd56ec0ea3d7c1fd5f856bf5825f47d819dea0e9013ecd2`, which equals the production image ID above.

## Earlier run, before the final review fixes

Date: 2026-11-23. Production image `sha256:62ce5b74a49161ef9c4737b62f3a23148fca00c6c02c13c3af83ece9d0bc88e2`, test image `sha256:342111d7f2ab5a039973f010e3ed05b50e3aa594ba8d1ab3863bb820efdd4587`. The host suite gave 229 passed and 1 skipped, the engine suite 71 passed in 1845.06 s, and the Docker integration test 1 passed. At that point `qcw engine info` printed only the image tag and digest. The end-to-end run of `examples/water-opt-freq.toml` (r2SCAN-3c, so on the CPU) exited with 0, gave -76.4189210416461 hartree and frequencies of 1652.4499048124792, 3818.6399381986953 and 3936.781084530134 cm-1, and was a minimum.

## Earlier evidence

- [Engine probes](2026-11-23-engine-probe/) show the versions and methods that the engine image supports.
- [Residual-gradient measurement](2026-11-23-residual-gradient/) supports the stationary-point check that frequency jobs apply.
- [Symmetry measurements](2026-11-23-symmetry/) support the 0.01 bohr symmetry tolerance.
- [GPU agreement](2026-11-23-gpu-agreement/) shows the GPU-against-CPU differences for B3LYP-D3(BJ), PBE0-D3(BJ) and Hartree-Fock.
- [Licence metadata](2026-11-23-licences/) lists the licence metadata of every installed package.
