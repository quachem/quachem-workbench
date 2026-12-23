# Periodic calculations: the GPU against the CPU

`tests/engine/test_engine_periodic_gpu.py` compares each GPU path with CPU values computed on another computer and stored in `tests/fixtures/periodic/`. A method is enabled on the GPU only after all of its cases have passed, so every method is still off.

The GPU cases ran on 2026-12-23 at commit 53ec458 on an RTX 3070 with half of its memory, each as its own run. The versions in the output are PySCF 2.15.1, Python 3.12.3 and NumPy 2.2.6. The largest differences:

| Case | Energy (hartree/atom) | Forces (hartree/bohr) | Stress (hartree/bohr³) | Bands or gap (eV) | Time (s) | Result |
|---|---|---|---|---|---|---|
| Tolerance, semilocal | 1e-6 | 1e-5 | 1e-6 | 1e-3 | | |
| silicon | 7.3e-10 | 4.8e-9 | 2.4e-11 | 2.5e-7 | 44 | pass |
| mgo | | | | | | not run |
| hbn | | | | | | not run |
| urea | | | | | | not run |
| Tolerance, hybrid | 1e-4 | | | 1e-2 | | |
| silicon-pbe0 | 1.8e-5 | | | 1.8e-6 | 51 | pass |
| silicon-hse06 | | | | | | not run |
| mgo-hse06 | | | | | | not run |
| mgo-pbe0 | | | | | | not run |

The hybrid cases compare Gaussian density fitting on the GPU with plane-wave fitting on the CPU. The same comparison for Gaussian density fitting on the CPU, from the values in `silicon-pbe0.json`:

| Case | Energy (hartree/atom) | Gap (eV) | Result |
|---|---|---|---|
| Tolerance | 1e-4 | 1e-2 | |
| silicon-pbe0 | 8.9e-5 | 7.4e-3 | pass, close to both limits |

The two devices differ from each other by 7.1e-5 hartree per atom in this case. The output shows that GPU4PySCF generates its own auxiliary basis for silicon, which may explain it; nobody has compared the two auxiliary bases.
