# Periodic calculations: the GPU against the CPU

`tests/engine/test_engine_periodic_gpu.py` compares each GPU path with CPU values computed on another computer and stored in `tests/fixtures/periodic/`. A method is enabled on the GPU only after all of its cases have passed, so every method is still off.

The GPU cases ran on 2026-12-23 at commit 53ec458 on an RTX 3070 with half of its memory, each as its own run. The versions in the output are PySCF 2.15.1, Python 3.12.3 and NumPy 2.2.6. The largest differences:

**These runs used PySCF's own plane-wave cutoff.** The default cutoffs of silicon, nitrogen and other elements have since been lowered (`docs/evidence/2026-12-23-periodic-meshes`), so the reference files and every case have to run again before a method is enabled.

| Case | Energy (hartree/atom) | Forces (hartree/bohr) | Stress (hartree/bohr³) | Bands or gap (eV) | Time (s) | Result |
|---|---|---|---|---|---|---|
| Tolerance, semilocal | 1e-6 | 1e-5 | 1e-6 | 1e-3 | | |
| silicon | 7.3e-10 | 4.8e-9 | 2.4e-11 | 2.5e-7 | 44 | pass |
| aln | | | | | | not run |
| hbn | 1.1e-9 | 1.3e-7 | 6.8e-10 | 1.8e-5 | 95 | pass |
| urea | | | | | | not run |
| Tolerance, hybrid | 1e-4 | | | 1e-2 | | |
| silicon-pbe0 | 1.8e-5 | | | 1.8e-6 | 51 | pass |
| silicon-hse06 | 1.8e-5 | | | 6.6e-6 | 75 | pass |
| sic-hse06 | | | | | | not run |
| sic-pbe0 | | | | | | not run |

The first plan had magnesium oxide in the place of `aln` and the two `sic` cases. Its mesh has 39 times the points of silicon's (`docs/evidence/2026-12-23-periodic-meshes`), and the CPU reference ran out of memory at 48 GB. Aluminium nitride and silicon carbide are polar and finish sooner, but no case now has a semicore pseudopotential or the rock-salt structure, and only urea has oxygen.

## Hybrids on the CPU

The hybrid cases compare Gaussian density fitting with plane-wave fitting on the CPU. The same comparison for Gaussian density fitting on the CPU, from the values in the reference files:

| Case | Energy (hartree/atom) | Gap (eV) | Result |
|---|---|---|---|
| Tolerance | 1e-4 | 1e-2 | |
| silicon-pbe0 | -8.89e-5 | -7.4e-3 | pass, close to both limits |
| silicon-hse06 | -9.08e-5 | -7.9e-3 | pass, close to both limits |

The error is systematic: it has the same sign and size for both functionals, and the CPU's gap is too small. The GPU's error for PBE0 is five times smaller in the energy and negligible in the gap. PySCF integrates the functional on atom-centred grids when it uses Gaussian density fitting, and GPU4PySCF keeps the uniform mesh. That is the cause: with the uniform mesh the CPU's error for PBE0 falls to 1.3e-5 hartree per atom and 0.09 meV (`docs/evidence/2026-12-23-periodic-meshes`). The runner now keeps the uniform mesh on the CPU as well. The `gdf` values in both reference files come from before the change.
