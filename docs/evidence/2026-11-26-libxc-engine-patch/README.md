# The engine image builds Libxc with the host-memory patch

Measured 2026-11-26 on the RTX 3070 under WSL2 (Docker Desktop, driver 610.88, `concurrentManagedAccess = 0`), on branch `engine-libxc-wsl2`.

- Image: `qcw-engine-test:libxc-patched` (`sha256:9112e36c040d8a85d845f826d7cbf7bab30e9b22b9fde30b52c5536426d62e32`, after the review fixes), built by `scripts/engine-tests.sh` from `container/engine/Dockerfile`.
- Build time: the first build, with a cold Libxc stage (Libxc compiled for `70-real;80;90-real;100-real;120-real`), took 1,988 s. Rebuilding the Libxc stage after the patch header changed took 1,499 s. The review round rebuilt the stage with Libxc fetched by git commit in 1,011 s. Later builds reuse the cached stage.
- `engine-suite.txt`: `QCW_ENGINE_TEST_TAG=qcw-engine-test:libxc-patched bash scripts/engine-tests.sh -rfE`. 203 passed in 26 min 11 s, with `CUDA_LAUNCH_BLOCKING` unset because the image's record allows normal launches. The suite includes the record, library and licence checks the wheel the record replaced, and the check that the installed `libxc.so` calls `cudaMalloc` but never `cudaMallocManaged`. The timings below were measured on the image before the review fixes, which changed only how the image is assembled and fetched, not the library sources.
- `repro.json` (`docs/evidence/2026-11-25-libxc-081/repro.py`, no launch blocking): water/def2-SVP against the CPU. LDA 5.8e-12, PBE 7.4e-12, B3LYP 7.4e-12, PBE0 7.3e-12, r2SCAN 4.0e-12 and ωB97X-V 6.1e-9 Eh.
- `omega.json` (`omega_check.py`): omega overrides and `_set_omega` after evaluation agree with the CPU to 4.4e-15. Setting the default omega back reproduces the first result exactly.
- `bench.sh`, `bench/`, `bench-log.txt`: B3LYP-D3(BJ)/def2-SVP opt-freq, three runs, with the runner choosing the launch mode (it chose normal).
  - The files label these runs `runner-choice` (bench.py calls the mode gpu-synchronous because it runs the runner unforced; the runner chose normal). The three water rows of about 47 s with no energy are the warm-up job that opens each run: it fills the CuPy kernel cache of a fresh container, and bench.py records only its time and discards it.
  - Water: median 22.9 s (23.2, 22.9, 22.9).
  - Ethanol: median 46.1 s (46.8, 46.1, 45.0).
  - Energies match the CPU to 3.6e-12 and 3.1e-11 Eh.
  - For comparison, the medians of 2026-11-25 were 46.1 s and 101.3 s for the 0.9.0 wheel in synchronous mode and 27.3 s and 50.7 s for 0.8.1 in normal mode.
