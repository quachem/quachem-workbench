# Periodic calculations: the GPU against the CPU

`tests/engine/test_engine_periodic_gpu.py` compares each GPU path with CPU values computed on another computer and stored in `tests/fixtures/periodic/`. A method is enabled on the GPU only after its cases have passed. All of them passed on 2026-12-23 and 2026-12-24, and the last section lists what stays on the CPU.

The cases below ran on 2026-12-23 at commit c2f6476 on an RTX 3070 with half of its memory, each as its own run, at the default cutoffs of `docs/evidence/2026-12-23-periodic-meshes`. The versions in the output are PySCF 2.15.1, Python 3.12.3 and NumPy 2.2.6. The largest differences:

| Case | Energy (hartree/atom) | Forces (hartree/bohr) | Stress (hartree/bohr³) | Bands or gap (eV) | Time (s) | CPU reference (s) | Result |
|---|---|---|---|---|---|---|---|
| Tolerance, semilocal | 1e-6 | 1e-5 | 1e-6 | 1e-3 | | | |
| silicon | 5.6e-10 | 2.2e-8 | 3.7e-11 | 8.0e-7 | 87 | 48 | pass |
| hbn | 3.9e-9 | 8.5e-7 | 1.8e-9 | 3.6e-5 | 78 | 480 | pass |
| aln | 4.9e-9 | 1.2e-8 | 6.5e-10 | 5.7e-7 | 70 | 359 | pass |
| silicon-pbesol | 4.8e-10 | 7.3e-9 | 4.4e-11 | 7.4e-7 | | 46 | pass |
| bn-layer | 1.1e-8 | 1.8e-8 | 1.3e-9 | 1.6e-6 | | 278 | pass |
| aluminium | 7.5e-11 | 2.3e-9 | 2.3e-11 | 4.9e-7 | | 346 | pass |
| urea | 1.6e-10 | 2.6e-6 | 1.6e-9 | 8.7e-5 | 81 | 6439 | pass |
| mgo, lif, zns | | | | | | | not run |
| Tolerance, hybrid | 1e-4 | | | 1e-2 | | | |
| silicon-hse06 | 1.8e-5 | | | 8.6e-6 | 68 | 287 | pass |
| silicon-pbe0 | 1.8e-5 | | | 3.1e-6 | 87 | 135 | pass |
| sic-hse06 | 3.3e-6 | | | 3.6e-5 | | | pass |
| sic-pbe0 | 3.2e-6 | | | 3.8e-5 | 54 | | pass |

`silicon-pbesol`, `bn-layer` and `aluminium` ran on 2026-12-24 at commit 864660a, and `urea` and the two `sic` cases ran later that day with the references of commit b43abba. A cell relaxation of silicon with PBE ended at the same volume on both devices (48.5711 Å³) in 395 s. An empty time was not recorded.

The time of a case includes starting the container and compiling for the GPU, so it says little about long jobs. The hybrid references hold a plane-wave and a Gaussian-fitting calculation. The two columns do not give a speed-up, because the scripts, the threads and the computers differ.

Silicon, hbn and the two silicon hybrids had already passed at commit 53ec458 with PySCF's own, higher cutoffs.

The first plan had magnesium oxide in the place of `aln` and the two `sic` cases. Its CPU reference ran out of memory at PySCF's cutoff. Only urea has oxygen.

## Hybrids on the CPU

The hybrid cases compare Gaussian density fitting with plane-wave fitting on the CPU. The same comparison for Gaussian density fitting on the CPU, from the reference files:

| Case | Energy (hartree/atom) | Gap (meV) |
|---|---|---|
| Tolerance | 1e-4 | 10 |
| silicon-pbe0 | -1.3e-5 | -0.09 |
| silicon-hse06 | -1.3e-5 | -0.10 |

The first references had errors of 9e-5 hartree per atom and 7 to 8 meV, because PySCF integrates the functional on atom-centred grids when it uses Gaussian density fitting. The runner now keeps the uniform mesh (`docs/evidence/2026-12-23-periodic-meshes`).

## What stays on the CPU

`core/periodic_gpu.py` keeps these on the CPU, and refuses them when the user asks for the GPU:

| Crystal or setting | Why | The case that would cover it |
|---|---|---|
| Metals other than aluminium | Most of their pseudopotentials keep semicore or d electrons, whose functions are tighter than any in the cases, and d metals have f functions | `mgo` for Li, Be, Na, Mg, K, Ca and the like; `zns` for the d block |
| Helium, fluorine and neon | Their functions can be tighter than oxygen's in the default basis set, the tightest in the cases | `lif` for fluorine |
| GTH-cc-pVTZ and TZV2P-MOLOPT-GTH | The first has f functions, and the second has tighter functions of hydrogen and oxygen | none yet |
| HSE06 or PBE0 with smearing | Only semilocal smearing has a case | none yet |
| GPU4PySCF older than 1.9.2 | The cases ran with 1.9.2 | none |

The cases hold H, B, C, N, O, Al and Si. The other allowed elements, such as P, S and Cl, have no case of their own. They run on the GPU because none has a tighter function than the cases or one above d.

`mgo`, `lif` and `zns` have not run. Nobody has measured how much GPU memory a job needs or how long it takes for its size, so the workbench gives no estimate for a GPU job.
