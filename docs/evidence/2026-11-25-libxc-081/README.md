# gpu4pyscf-libxc-cuda12x 0.8.1 against 0.9.0 under WSL2

Measured 2026-11-25 on the development machine: Windows 11, Docker Desktop with the WSL2 backend, NVIDIA GeForce RTX 3070 (compute capability 8.6), driver 610.88, `concurrentManagedAccess = 0`. The investigation follows up pyscf/gpu4pyscf#1067 and the comment there that reports 0.8.1 runs without synchronous launches.

## Images

Both images were built from branch `engine-libxc-wsl2` with `docker build -f container/engine/Dockerfile --target engine-test -t <tag> .`, the build step of `scripts/engine-tests.sh`.

| Tag | Image ID | Lock |
|---|---|---|
| `qcw-engine-test:libxc081` | `sha256:f1e7d10c66069cadd7fa166ec615b2bcb65424da583371fe415f786d2cab5dd9` | the lock of 2026-11-25 before the upgrade, gpu4pyscf-libxc-cuda12x 0.8.1, `sha256:c788f2ca50ef036076754e6167169c957834885430bfc2e23e3b8111942c686a` |
| `qcw-engine-test:libxc090` | `sha256:3e4d7aeb0fc6b5105588449ff578effd740d74d8c8981b84599070478894e765` | the lock on main after the upgrade (2026-11-25), gpu4pyscf-libxc-cuda12x 0.9.0, `sha256:23936ac9b9ac1214d3ef015e607f8a14e85119f565a6588e68a27e7e8a560880` |

The 0.8.1 lock was made with the procedure in Plan 2a: the version line in `container/engine/requirements.lock` was changed and its old hash removed, then `python -m uv pip compile container/engine/requirements.lock --generate-hashes --python-version 3.12 --python-platform x86_64-manylinux_2_39 --no-header --no-strip-markers -o container/engine/requirements.lock` was run (uv 0.13.9). Only the libxc line and its hash changed. The hash equals the one PyPI lists and the sha256 of the downloaded wheel.

gpu4pyscf-cuda12x 1.9.2 declares `Requires-Dist: gpu4pyscf-libxc-cuda12x>=0.8.1` (its wheel's METADATA), so 0.8.1 meets its requirement, and `pip check` passed in the image build.

## Files

- `repro.py`: water/def2-SVP RKS on the GPU and the CPU for LDA (`lda,vwn`), PBE, B3LYP, PBE0, r2SCAN and ωB97X-V, each in its own process, with `CUDA_LAUNCH_BLOCKING` unset. Results: `repro-libxc081.json`, `repro-libxc090.json`.
- `force_normal_mode.py`: a pytest plugin that removes `CUDA_LAUNCH_BLOCKING` after `tests/engine/conftest.py` has set it and makes the runner's `launch_mode()` return `normal`. `run-tests.sh` runs the engine tests with it, holding the shared GPU lock (`gpu-lock.sh`, the same lock directory as `scripts/engine-tests.sh`).
- `gpu-tests-normal-081.txt`: `TAG=qcw-engine-test:libxc081 FORCE_NORMAL=1 bash docs/evidence/2026-11-25-libxc-081/run-tests.sh -m gpu -v -rA`.
- `full-suite-normal-081.txt`: `TAG=qcw-engine-test:libxc081 FORCE_NORMAL=1 bash docs/evidence/2026-11-25-libxc-081/run-tests.sh -rfE`.
- `bench.py`, `bench.sh`, `bench-*.json`, `bench-log.txt`: time to solution, `bash docs/evidence/2026-11-25-libxc-081/bench.sh`.
- `libxc-so-managed-callers.txt`: which functions in each wheel's `libxc.so` call `cudaMallocManaged`, from `objdump -d`.
- The proper fix (section "Proper fix" below):
  - `make_libxc_patch.py` makes `libxc-host-memory-7.1.2.patch` and `libxc-host-memory-devel.patch` (the patch rebased on Libxc's `devel` branch).
  - `gpu4pyscf-libxc-host-memory.patch` is the change for gpu4pyscf master.
  - `build-libxc.sh` builds Libxc, and `Dockerfile.hostmem` builds the test image.
  - `run-with-libxc.sh`, `omega_check.py`, `xc_timing.py` and `bench3.sh` run the tests and benchmarks. Their results are in `repro-hostmem-patched.json`, `repro-ownbuild-unpatched.json`, `omega-*.json`, `gpu4pyscf-test_libxc-*.txt`, `gpu-tests-normal-hostmem.txt`, `full-suite-normal-hostmem.txt`, `xc-timing/`, `bench3/` and `bench3-log.txt`.

## Results

With 0.9.0 and normal launches, all six functionals segfault in `gpu4pyscf/dft/libxc.py` `compute` (`repro-libxc090.json`). With 0.8.1 and normal launches, all six run, and the GPU energies differ from the CPU by at most 7.3e-12 Eh (6.1e-9 Eh for ωB97X-V) (`repro-libxc081.json`).

On 0.8.1 in forced normal mode, 20 of the 21 GPU tests passed, and the full engine suite passed 184 of 185 tests in 26 minutes. In both runs the one failure is `test_gpu_bundle_records_the_gpu_and_its_launch_mode`, which asserts that the runner chose synchronous mode on a GPU without concurrent managed access; the plugin overrides that choice deliberately. No test crashed. The GPU tests cover energies, gradients, Hessians, frequencies and IR intensities for ωB97X-3c, B3LYP-D3(BJ), PBE0-D3(BJ), ωB97X-V and Hartree-Fock, and an ECP case. r2SCAN-3c is not enabled on the GPU, because GPU4PySCF 1.9.2 does not support it, so no GPU test covers it; `repro.py` covers the r2SCAN functional itself.

Time to solution for B3LYP-D3(BJ)/def2-SVP opt-freq through the runner, one run per entry, with 12 OpenMP threads. Each GPU series began with a discarded water job that filled the CuPy kernel cache.

| Case | 0.8.1 GPU, normal | 0.9.0 GPU, synchronous | CPU | Largest GPU-CPU difference (both GPU runs) |
|---|---|---|---|---|
| Water | 25.1 s | 44.1 s | 16.1 s | 3.5e-12 Eh, 0.004 cm⁻¹, 0.0007 km/mol |
| Ethanol | 47.3 s | 93.0 s | 116.6 s | 3.1e-11 Eh, 0.29 cm⁻¹, 0.18 km/mol |

## Cause of the 0.9.0 crash

gpu4pyscf-libxc 0.9.0 comes from pyscf/gpu4pyscf#935, which builds upstream Libxc 7.1.2 instead of the 7.0.0 fork (`wxj6000/libxc` at `b225c254`) used up to 0.8.1. The fork came from pyscf/gpu4pyscf#180, "Remove unified memory in CUDA libxc". In a CUDA build, Libxc 7.1.2 sets `XC_FLAGS_ON_DEVICE` by default (`src/func_info.c`), and `libxc_malloc_flags` then allocates with `cudaMallocManaged` (`src/util.c`). It allocates `func->info` this way (`xc_func_init_flags` in `src/functionals.c`), along with `params`, `ext_params`, `mix_coef` and `func_aux` (`src/mix_func.c`). The host reads these fields between asynchronous kernel launches: gpu4pyscf's `GDFT_xc_*` and `_xc_*` (`gpu4pyscf/lib/gdft/libxc.cu`) read `func->info`, `func_aux[ii]` and `mix_coef[ii]`, and Libxc's `work_*_inc.c` reads `p->info->flags` before each launch. On a device with `concurrentManagedAccess = 0`, the CPU must not access managed memory while any kernel runs, so the first such read faults.

The fork allocates all of these with `malloc` and copies `info` and `params` into device memory on each call. In 0.8.1's `libxc.so`, `cudaMallocManaged` appears only as part of the statically linked CUDA runtime, and no function calls it. In 0.9.0, `libxc_malloc_flags` and `libxc_calloc_flags` call it (`libxc-so-managed-callers.txt`). The `strings` count, three in both libraries, comes from the CUDA runtime's symbol table and says nothing about use.

A first draft that synchronised the device before each host read (2026-11-25) was rejected as a workaround, because it left the data the host reads in managed memory. Its files were removed. The proper fix follows.

## Proper fix (2026-11-26)

### Where the 0.9.0 wheel comes from

- The gpu4pyscf workflow `libxc_wheel.yml` ran on 2026-10-06 (run 37396684151) at gpu4pyscf commit `ec51bd32dcac670abf01a41001239c6b968d6381`, the merge of #935. `builder/setup_libxc.py` line 37 at that commit sets `VERSION = '0.9.0'`, and `.github/workflows/libxc_wheel.yml` line 17 sets the CUDA 12 architectures `70-real;80;90-real;100-real;120-real`.
- `gpu4pyscf/lib/CMakeLists.txt` lines 145 to 158 at that commit download `https://gitlab.com/libxc/libxc/-/archive/7.1.2/libxc-7.1.2.tar.gz` and apply one patch, `libxc_prune.patch`, with CMake options `-DENABLE_CUDA=ON -DMAXORDER=3 -DDISABLE_FHC=ON`.
- `libxc_prune.patch` changes only `src/sources.mk` and the functional tables `src/funcs_{gga,hyb_gga,hyb_lda,hyb_mgga,key,lda,mgga}.c`. It does not touch memory handling. The prune patch is unchanged on gpu4pyscf master (`ae888c63`).
- So the managed allocations are upstream Libxc 7.1.2's: `src/util.c` lines 333 to 349 (`libxc_malloc_flags`) and 352 onwards (`libxc_calloc_flags`), `src/func_info.c` line 14 (`XC_FLAGS_ON_DEVICE` is the default in a CUDA build), `src/functionals.c` line 305 (`info`) and line 369 (`ext_params`), `src/mix_func.c` lines 27 to 32 (`mix_coef`, `func_aux`, the auxiliary structs), `src/mgga_c_m06l.c` lines 35 and 36, and each functional's init for `params`. Libxc's `devel` branch (38975d63, 2026-11-25) still allocates the same way.

### What the kernels need

The work drivers (`src/work_{lda,gga,mgga}_inc.c`) already copy `*p` into device memory (`pgpu`) for each launch, so `dim`, `cam_*`, `nspin` and the thresholds reach the kernels by value. Through pointers, the kernels read only `p->params` (the Maple-generated code; a search of `src/maple2c` finds `p->dim`, `p->cam_*`, `p->zeta_threshold`, `p->dens_threshold` and `p->params`, and nothing else) and `p->info->flags` (`work_mgga_inc.c` lines 58 to 75). No kernel reads `ext_params`, `mix_coef` or `func_aux`; `xc_mix_func` reads them on the host. No `*_params` struct in the built sources contains a pointer. Managed memory is therefore not required: the kernels need device copies of `info` and `params` only.

### Which project takes it

The defect is upstream Libxc's, so the fix belongs in Libxc (`libxc-host-memory-devel.patch`, against `devel`). Until a Libxc release has it, the gpu4pyscf-libxc build should carry it as a second Libxc patch with the wheel bumped to 0.9.1 (`gpu4pyscf-libxc-host-memory.patch`, against gpu4pyscf master `ae888c63`). gpu4pyscf's own C and Python code needs no change: `GDFT_xc_*` and `libxc.py` read `info`, `func_aux` and `mix_coef`, which are now host memory, and `xc_func_type` keeps its existing field offsets.

### The change (`libxc-host-memory-7.1.2.patch`, generated by `make_libxc_patch.py`)

- `libxc_malloc_flags` and `libxc_calloc_flags` with `XC_FLAGS_ON_DEVICE` return host memory with the block size in a 16-byte header. Host functionals are unchanged.
- `xc_func_type` gains four trailing fields: `info_device`, `params_device`, `params_device_size` and `device_id`. The public function `xc_func_update_device()` copies `info` and `params` (and recursively those of the auxiliary functionals) to the current device. Libxc calls it at the end of `xc_func_init_flags`, in `xc_func_set_ext_params` (used by `xc_func_set_ext_params_name`, and so by gpu4pyscf's `_set_omega`) and in `xc_func_set_fhc_enforcement`. `xc_func_end` frees the copies.
- The work drivers give the kernel a copy of `p` whose `info` and `params` are the device copies, and they recreate the copies first if the current device has changed.
- `xc_mix_func`'s buffers use `cudaMalloc` (`libxc_device_malloc_flags`, `libxc_device_free_flags`), because only kernels touch them. `lda_xc_ksdt.c` uses `memcpy` for its host `params`.
- After the change, `libxc.so` has no call to `cudaMallocManaged` (`objdump -d`, 0 call sites).

### Build

`build-libxc.sh` ran in `nvidia/cuda:12.6.3-devel-ubuntu24.04` (pinned digest). It builds gpu4pyscf's `libxc` CMake target from `gpu4pyscf/lib` at `ec51bd32` with `CUDA_ARCHITECTURES=86-real`, unpatched and with the patch added to `PATCH_COMMAND`. The resulting `libxc.so` sha256 values are `cdf568f8…63fb` (patched) and `800c53ba…ed94` (unpatched). `Dockerfile.hostmem` makes the test image `qcw-engine-test:libxc090-hostmem` (`sha256:ab00400c9e44fa988f2c0f9f5c1ecaf133442db0395dc2859f8177cbfffedfa6`), which is the 0.9.0 image with the patched `libxc.so`. The image keeps the 1.9.2 wheel's `libgdft.so` and Python code.

### Results (RTX 3070, WSL2, `CUDA_LAUNCH_BLOCKING` unset, normal mode)

- `repro-hostmem-patched.json`: LDA 5.9e-12, PBE 7.4e-12, B3LYP 7.2e-12, PBE0 7.4e-12, r2SCAN 4.1e-12 and ωB97X-V 6.1e-9 Eh against the CPU. With the unpatched build of the same source, all six segfault (`repro-ownbuild-unpatched.json`).
- `omega_check.py` (`omega-hostmem-patched.json`):
  - `eval_xc_eff` for CAM-B3LYP, ωB97X-V and LR_HF(0.3)+ITYH,LYP, at the default omega, 0.25 and 0.4, agrees with the CPU to 3.6e-15 in exc and vxc.
  - One CAM-B3LYP `XCfun` was evaluated, then given omega 0.4 with `_set_omega` and evaluated again, then given the default omega and evaluated a third time. It agrees with the CPU at each omega: exc and vrho to 3.6e-15, and vsigma to 2.2e-14 relative to max(1, |vsigma|). The CPU's largest vsigma value is 1.6e11. The change of omega altered exc by up to 0.022, and setting the default back reproduced the first result exactly.
  - The unpatched 0.9.0 wheel under `CUDA_LAUNCH_BLOCKING=1` gives the same agreement (`omega-stock090-blocking.json`).
- gpu4pyscf's own `dft/tests/test_libxc.py` from v1.9.2 had 9 passed and 1 failed on the patched build, and the same on the unpatched 0.9.0 wheel under `CUDA_LAUNCH_BLOCKING=1`. The failure on both is `test_GGA`, where GGA_C_PBE kxc gives 919.51 against a tolerance of 300 (`gpu4pyscf-test_libxc-*.txt`).
- GPU engine tests (`gpu-tests-normal-hostmem.txt`): 20 of 21 passed in 14 min 58 s (0.8.1: 14 min 23 s). Full engine suite (`full-suite-normal-hostmem.txt`): 182 of 185 passed in 44 min.
  - In both runs, one failure is the launch-mode test that the forcing overrides.
  - The other two failures in the full suite are `test_installed_engine_packages_match_the_pinned_versions` and `..._hashed_lock`. They compare the image with the branch's 0.8.1 pin, and this test image is the 0.9.0 image.
  - The GPU tests took the same time as on 0.8.1. The longer full suite therefore came from the CPU tests while the host was more heavily loaded; the 0.8.1 benchmark medians on the same evening were also 7 to 9 % slower than the single runs of the day before.
- Functional evaluation alone (`xc_timing.py`, 2,000,000 points, median of three runs, ms per call):

| Build and mode | LDA_X | LDA_C_VWN | GGA_X_B88 | MGGA_X_R2SCAN |
|---|---|---|---|---|
| Patched, normal | 2.38 | 3.82 | 5.80 | 9.31 |
| Patched, `CUDA_LAUNCH_BLOCKING=1` | 2.46 | 4.36 | 5.65 | 10.42 |
| Unpatched (same source), `CUDA_LAUNCH_BLOCKING=1` | 4.21 | 7.20 | 7.79 | 10.99 |
| 0.9.0 wheel, `CUDA_LAUNCH_BLOCKING=1` | 4.66 | 6.20 | 8.49 | 13.74 |
| 0.8.1 wheel, normal | 2.77 | 9.71 | 6.35 | 11.21 |

  The exc sums are bit-identical across all five. In the same launch mode, the patched build is no slower than the unpatched one on the LDA path that worked before. On this device, managed memory migrates at every launch, so the comparison does not show the speed on a device with concurrent managed access. That case was not measured. In the patch, the per-call work of the drivers is unchanged apart from one `cudaGetDevice` call.
- Time to solution (`bench3.sh`, `bench3/`), B3LYP-D3(BJ)/def2-SVP opt-freq, three interleaved rounds, median (runs):

| Case | Patched 0.9.0, normal | 0.8.1, normal | 0.9.0, synchronous |
|---|---|---|---|
| Water | 27.2 s (34.1, 26.9, 27.2) | 27.3 s (29.1, 27.3, 25.5) | 46.1 s (53.4, 46.1, 44.0) |
| Ethanol | 54.0 s (53.8, 57.3, 54.0) | 50.7 s (50.6, 52.1, 50.7) | 101.3 s (107.5, 101.3, 96.2) |

  All nine runs per case agreed with the CPU run (`bench-cpu.json`) to 3.6e-12 Eh (water) and 3.1e-11 Eh (ethanol) in energy, 0.29 cm⁻¹ in frequency and 0.18 km/mol in IR intensity.

### Not tested

- Devices with concurrent managed access (native Linux), other GPU architectures (the build was sm_86 only), AMD GPUs (HIP; the patch adds the HIP names it needs to `util.h`), and more than one GPU.
- A full wheel build through `builder/build_libxc.sh`.
- The `devel` version of the patch, which was generated by the same script but not compiled.
- Libxc's own test suite, the Fortran bindings and pylibxc.
