# Whole default jobs on the CPU, and the workbench's estimates

Five whole single points at the default settings ran on 8 threads of a cluster (`../2026-12-23-periodic-defaults/run.py`). All completed without warnings. `results.jsonl` holds the values as they were reported from the runs; the gaps are rounded.

| Crystal | SCF | Job's memory (GB) | Time (s) | Hours | Peak memory (MB) | Energy (hartree) | Gap (eV) |
|---|---|---|---|---|---|---|---|
| MgO | multigrid | 16 | 29670.5 | 8.2 | 9522 | -79.4529526924526 | 4.6110863 |
| MgO | FFTDF | 16 | 36665.2 | 10.2 | 11920 | -79.45295268777396 | 4.6110864 |
| quartz | multigrid | 16 | 36547.8 | 10.2 | 10224 | -108.51454296878501 | 7.2375467 |
| quartz | FFTDF | 32 | 36943.8 | 10.3 | 23628 | -108.51454296489513 | 7.2375517 |
| quartz | FFTDF | 12 | 40497.0 | 11.2 | 10205 | -108.51454296489516 | 7.2375517 |

**The multigrid SCF saves little in a whole job:** 19% of the time for magnesium oxide and 1% for quartz. The two integrators agree to 2.3e-9 hartree per atom in magnesium oxide and 4.3e-10 in quartz.

## Where the time goes

The multigrid SCF alone took 1431 s in magnesium oxide and 2728 s in quartz (`../2026-12-24-cpu-multigrid`). That leaves 28,200 s, or 95%, and 33,800 s, or 93%, for the rest of the jobs. These jobs compute no band structure, and symmetry makes magnesium oxide's forces zero, so the runner skips them. The rest of its job is therefore almost all stress. In quartz it is the stress and the forces, which these runs did not time apart.

The earlier estimate counted the stress as three FFTDF cycles. That holds for the probe's 4 k-points. The stress evaluates nine strain derivatives of every basis function at every k-point, so its time grows with the k-points times the basis functions, about four times as fast as the estimate assumed for magnesium oxide. The earlier estimate also made an FFTDF cycle grow with the basis functions. Magnesium oxide (22 functions) and quartz (117) show that it does not: the part for each k-point and mesh point is between 2.5e-6 and 3.2e-6 s in both, depending on how the first cycle is counted. The two errors cancelled in the FFTDF jobs that set the old constants. The multigrid jobs showed them.

## The new estimate

`core/periodic_cost.py` has separate terms for the SCF, the stress and the forces. The constants were fitted to the times of the cutoff probe (`../2026-12-23-periodic-meshes`), the multigrid probe, the ten engine test cases and the whole jobs, and then rounded.

| Whole job at the defaults | Measured (h) | Earlier estimate (h) | New estimate (h) | New / measured |
|---|---|---|---|---|
| silicon, FFTDF | 0.10 | 0.10 | 0.11 | 1.17 |
| MgO, multigrid | 8.2 | 5.8 | 7.8 | 0.94 |
| MgO, FFTDF | 10.2 | 11.8 | 10.8 | 1.06 |
| quartz, multigrid | 10.2 | 4.3 | 10.9 | 1.08 |
| quartz, FFTDF, 32 GB | 10.3 | 12.5 | 11.2 | 1.09 |
| quartz, FFTDF, 12 GB | 11.2 | 12.5 | 11.2 | 0.99 |
| quartz at 426.5 hartree, FFTDF | 7.2 | 9.0 | 8.0 | 1.12 |

The engine test cases, with the integrator that a job of that size uses (8 to 27 k-points):

| Case | SCF | Measured (s) | New estimate (s) | New / measured |
|---|---|---|---|---|
| silicon | FFTDF | 48 | 53 | 1.11 |
| silicon-pbesol | FFTDF | 46 | 53 | 1.16 |
| aluminium | FFTDF | 346 | 273 | 0.79 |
| aln | FFTDF | 359 | 437 | 1.22 |
| hbn | FFTDF | 480 | 384 | 0.80 |
| lif | multigrid | 1553 | 959 | 0.62 |
| bn-layer | multigrid | 346 | 766 | 2.22 |
| zns | multigrid | 2053 | 1977 | 0.96 |
| mgo | multigrid | 2472 | 2570 | 1.04 |
| urea | multigrid | 4084 | 5342 | 1.31 |

Lithium fluoride is the only case below 0.7. Raising the fixed time of a multigrid cycle until it passes makes bn-layer's estimate 2.6 times its time, so the constant stays, and the warning in the app says that jobs took from half to 1.6 times their estimates.

## Memory

Quartz peaked at 10.2 GB both with multigrid in 16 GB and with FFTDF in 12 GB, and the count of arrays gave 8.4 GB. The estimate now has a margin of 1.25, which gives 10.5 GB for quartz. It is also at least 5.9 GB for any job whose stress fills one block of basis functions. PySCF gives that block a fixed size, whatever memory the job has, and silicon in the cutoff probe peaked at 5.9 GB with one.

## What is not known

- **Magnesium oxide's memory.** The estimate is 6.2 GB, and the job peaked at 9.5 GB in 16 GB. PySCF uses more memory when a job has it, and no run had less, so the least it needs is not known.
- **The forces at many k-points.** Quartz is the only whole job that computed them, and its time does not separate them from the stress. A crystal of magnesium or fluorine whose symmetry does not make the forces zero computes them on a denser mesh and may take longer than its estimate.
- **Lithium, boron and hydrogen.** The SCFs of lithium fluoride, lithium oxide and hexagonal boron nitride took longer than the model gives. Their diffuse functions may be the reason; nobody has checked.
- The cluster was shared, so the same job can differ: quartz took 10% longer with 12 GB than with 32 GB.
