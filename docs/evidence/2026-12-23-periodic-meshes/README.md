# The plane-wave mesh of periodic jobs

The CPU reference for magnesium oxide was killed for memory at 48 GB after 2 h 36 min on 8 threads. Its SCF had converged. PySCF had chosen a cutoff of 2911.9 hartree and a mesh of 139 × 139 × 139 points, against 145.3 hartree and 41 × 41 × 41 for silicon.

## Why the mesh is so large

PySCF 2.15.1 takes the cutoff from the tightest primitive function of the basis set, so that nuclear attraction integrals keep a precision of 1e-8 (`estimate_ke_cutoff` in `pyscf/pbc/gto/cell.py`). The cutoff is close to 4a·ln(C/1e-8) for a primitive with exponent a. Magnesium has a = 30.65 in DZVP-MOLOPT-SR-GTH, because its pseudopotential keeps the 2s and 2p electrons, and silicon has about 1.3. One such element sets the mesh of the whole cell.

`core/periodic_cost.py` holds the formula, and it gives the meshes of the silicon, hexagonal boron nitride and magnesium oxide runs exactly. The cutoffs in the default basis set, in hartree:

| Range | Elements |
|---|---|
| Above 1000 | Mg 2912, Na 2220, Ne 1952, F 1353, Be 1237, Ni 1166, O 1066, Co 1005 |
| 700 to 1000 | Mn 994, Fe 992, Cr 985, V 941, Ga 888, He 875, Ti 871, Sc 824, Zn 800, H 788, N 767, Zr 744, Cu 720 |
| Lower | C 570, Ca 568, B 321, Cl 264, S 250, P 188, Si 145, Al 139 |

## Why the job ran out of memory

This is from reading PySCF's source; nobody has measured it. Two parts of the gradient need more memory than PySCF plans for:

- `pyscf/pbc/grad/krhf.py`, `get_hcore`, holds the basis functions and their first derivatives on the whole mesh, which takes at least 112 bytes times the points times the basis functions: 7 GB for magnesium oxide and 53 GB for the urea crystal.
- `pyscf/pbc/grad/krks.py`, `get_vxc`, holds three copies of each block of basis functions, and the size of the block allows for two. With `max_memory` at 75% of the job's limit, the three copies take about the whole limit, however large it is.

`runner/periodic/gradient.py` computes the same gradient in blocks.

## Results of the probe

`probe.py` ran on a cluster on 2026-12-23 with 8 threads and 32 GB. `probe.jsonl` holds the output so far. Other work was loading the cluster, so the times are rough.

**The gradient in blocks** (silicon, 3 × 3 × 3 k-points, at fb34d6a) equals PySCF's to 1.2e-15 hartree/bohr. It took 25.5 s and PySCF's took 136.1 s. The process had used at most 7.8 GB when the new gradient ended and 22.6 GB when PySCF's ended.

**The grids of the hybrid step** (silicon, PBE0, 2 × 2 × 2 k-points), against plane-wave fitting on the CPU:

| Grid | Energy (hartree/atom) | Gap (meV) |
|---|---|---|
| Uniform mesh | -1.3e-5 | -0.09 |
| Atom-centred, level 3 (PySCF's default) | -8.9e-5 | -7.4 |
| Atom-centred, level 5 | -3.1e-5 | -1.5 |

The atom-centred grid caused the systematic error of the two silicon references. The runner now keeps the uniform mesh.

**The cutoff** (first atom off its site, 2 × 2 × 1 k-points, PBE), as the size of the largest change from PySCF's own cutoff. The shift is the change in energy when every atom moves by the same vector, and the net force is the sum of the forces. Both should be zero.

| Crystal | Set by | Share | Mesh | Energy (hartree/atom) | Shift (hartree/atom) | Forces (hartree/bohr) | Net force (hartree/bohr) | Stress (hartree/bohr³) | Gap (eV) |
|---|---|---|---|---|---|---|---|---|---|
| silicon | Si | 1.0 | 41³ |  | 6.5e-10 |  | 2.2e-08 |  |  |
| silicon | Si | 0.8 | 37³ | 1.9e-09 | 3.1e-09 | 3.1e-08 | 4.1e-08 | 7.5e-11 | 1.4e-07 |
| silicon | Si | 0.6 | 33³ | 4.5e-10 | 1.5e-09 | 1.9e-08 | 3.1e-08 | 9.4e-11 | 1.1e-07 |
| silicon | Si | 0.5 | 29³ | 3.2e-08 | 2.2e-08 | 4.5e-07 | 4.9e-07 | 4.8e-10 | 2.3e-07 |
| silicon | Si | 0.4 | 27³ | 3.3e-09 | 5.5e-09 | 2.5e-07 | 2.2e-07 | 1.1e-09 | 2.6e-07 |
| silicon | Si | 0.3 | 23³ | 9.2e-09 | 1.7e-07 | 3.5e-06 | 3.9e-06 | 7.2e-09 | 1.0e-06 |
| silicon | Si | 0.2 | 19³ | 5.2e-07 | 4.4e-07 | 2.0e-05 | 2.1e-05 | 4.1e-08 | 1.1e-05 |
| aln | N | 1.0 | 75³ |  | 6.8e-08 |  | 1.8e-06 |  |  |
| aln | N | 0.8 | 67³ | 1.8e-08 | 9.0e-08 | 1.3e-06 | 3.0e-06 | 5.9e-10 | 7.5e-07 |
| aln | N | 0.6 | 59³ | 5.6e-08 | 1.7e-08 | 4.8e-06 | 6.5e-06 | 1.7e-09 | 2.7e-06 |
| aln | N | 0.5 | 53³ | 1.4e-07 | 5.5e-08 | 9.1e-06 | 7.3e-06 | 6.4e-09 | 8.0e-06 |
| aln | N | 0.4 | 49³ | 2.7e-07 | 2.5e-07 | 5.0e-06 | 3.2e-06 | 1.0e-08 | 1.9e-05 |
| aln | N | 0.3 | 41³ | 7.2e-08 | 7.1e-08 | 3.7e-05 | 3.5e-05 | 2.6e-08 | 7.0e-06 |
| aln | N | 0.2 | 35³ | 1.5e-07 | 4.0e-06 | 2.0e-04 | 2.1e-04 | 1.0e-07 | 2.3e-05 |
| lif | F | 1.0 | 91³ |  | 4.1e-08 |  | 5.6e-09 |  |  |
| lif | F | 0.8 | 81³ | 1.3e-07 | 3.3e-07 | 1.0e-08 | 4.7e-09 | 1.8e-08 | 2.6e-05 |
| lif | F | 0.6 | 71³ | 4.1e-07 | 4.3e-07 | 2.2e-08 | 9.3e-09 | 1.5e-08 | 3.0e-05 |
| lif | F | 0.5 | 65³ | 2.7e-07 | 1.0e-07 | 3.2e-08 | 2.3e-08 | 2.8e-08 | 2.8e-05 |
| lif | F | 0.4 | 59³ | 5.2e-07 | 4.3e-07 | 1.1e-07 | 9.4e-08 | 4.9e-08 | 2.3e-05 |
| lif | F | 0.3 | 51³ | 4.2e-06 | 2.7e-06 | 7.6e-08 | 7.2e-08 | 6.5e-07 | 3.0e-05 |
| lif | F | 0.2 | 41³ | 5.3e-05 | 4.6e-05 | 9.0e-07 | 8.6e-07 | 1.9e-06 | 2.4e-04 |
| mgo | Mg | 1.0 | 139³ |  | 1.7e-07 |  | 5.0e-05 |  |  |
| mgo | Mg | 0.8 | 125³ | 4.1e-07 | 5.8e-07 | 1.1e-04 | 1.1e-04 | 1.6e-08 | 3.9e-06 |
| mgo | Mg | 0.6 | 107³ | 2.8e-07 | 4.6e-07 | 7.4e-05 | 3.4e-05 | 3.1e-08 | 1.1e-05 |
| mgo | Mg | 0.5 | 99³ | 1.5e-07 | 1.7e-07 | 1.2e-04 | 1.2e-04 | 2.4e-08 | 2.9e-06 |
| mgo | Mg | 0.4 | 89³ | 9.0e-07 | 3.9e-07 | 2.8e-04 | 2.7e-04 | 2.2e-08 | 1.5e-06 |
| mgo | Mg | 0.3 | 77³ | 7.1e-06 | 7.3e-06 | 1.2e-03 | 1.2e-03 | 6.5e-07 | 7.0e-06 |
| mgo | Mg | 0.2 | 63³ | 8.7e-06 | 8.6e-05 | 3.1e-03 | 3.0e-03 | 3.2e-06 | 2.2e-05 |
| lih | H | 1.0 | 71³ |  | 1.4e-12 |  | 2.2e-10 |  |  |
| lih | H | 0.8 | 63³ | 8.7e-13 | 2.5e-11 | 1.6e-09 | 1.4e-09 | 5.3e-12 | 4.8e-09 |
| lih | H | 0.6 | 55³ | 4.5e-11 | 1.8e-10 | 1.6e-08 | 1.5e-08 | 3.4e-11 | 4.9e-09 |
| lih | H | 0.5 | 51³ | 8.3e-11 | 9.9e-10 | 6.7e-08 | 6.6e-08 | 7.5e-11 | 4.4e-09 |
| lih | H | 0.4 | 45³ | 3.7e-10 | 8.5e-10 | 3.7e-07 | 3.7e-07 | 7.2e-10 | 9.8e-10 |
| lih | H | 0.3 | 39³ | 1.7e-09 | 2.8e-08 | 1.8e-06 | 1.8e-06 | 5.0e-09 | 2.1e-08 |
| lih | H | 0.2 | 33³ | 6.6e-08 | 3.4e-08 | 1.2e-05 | 1.3e-05 | 2.6e-08 | 1.1e-07 |
| zno | O | 1.0 | 93 × 93 × 147 |  | 1.4e-07 |  | 7.4e-06 |  |  |
| zno | O | 0.8 | 83 × 83 × 131 | 2.7e-07 | 8.8e-08 | 2.0e-05 | 4.4e-07 | 5.2e-08 | 2.0e-06 |
| zno | O | 0.6 | 71 × 71 × 115 | 1.6e-07 | 4.9e-07 | 2.8e-05 | 1.6e-05 | 5.1e-08 | 9.3e-06 |
| zno | O | 0.5 | 65 × 65 × 105 | 9.7e-07 | 2.2e-07 | 7.9e-05 | 7.6e-05 | 8.5e-08 | 2.9e-06 |
| zno | O | 0.4 | 59 × 59 × 93 | 5.2e-06 | 7.2e-07 | 7.1e-04 | 7.1e-04 | 7.5e-07 | 5.0e-06 |
| zno | O | 0.3 | 51 × 51 × 81 | 1.7e-05 | 1.6e-05 | 7.3e-04 | 8.3e-04 | 2.1e-06 | 2.3e-04 |
| zno | O | 0.2 | 43 × 43 × 67 | 2.9e-05 | 7.6e-05 | 5.6e-03 | 5.6e-03 | 4.6e-06 | 3.7e-04 |
| sio2 | O | 1.0 | 91³ |  | 2.7e-08 |  | 4.0e-07 |  |  |
| sio2 | O | 0.8 | 83³ | 2.7e-08 | 4.7e-08 | 8.6e-07 | 6.5e-07 | 3.9e-10 | 9.6e-07 |
| sio2 | O | 0.6 | 71³ | 1.2e-07 | 2.4e-07 | 3.7e-06 | 1.5e-06 | 3.4e-09 | 2.4e-06 |
| sio2 | O | 0.5 | 65³ | 2.8e-07 | 1.8e-07 | 6.8e-06 | 2.2e-06 | 1.4e-08 | 6.1e-07 |
| sio2 | O | 0.4 | 59³ | 5.0e-07 | 4.0e-07 | 5.8e-07 | 2.0e-07 | 1.5e-08 | 2.6e-06 |
| sio2 | O | 0.3 | 51³ | 1.4e-07 | 2.5e-07 | 2.7e-05 | 9.2e-06 | 5.7e-08 | 6.4e-06 |
| sio2 | O | 0.2 | 43³ | 1.3e-06 | 2.3e-07 | 1.7e-04 | 5.8e-05 | 3.2e-07 | 6.0e-05 |
| cao | O | 1.0 | 97³ |  | 8.1e-08 |  | 5.2e-08 |  |  |
| cao | O | 0.8 | 87³ | 5.4e-08 | 1.3e-07 | 8.5e-08 | 6.7e-08 | 4.2e-10 | 5.2e-06 |
| cao | O | 0.6 | 75³ | 2.8e-07 | 3.0e-07 | 2.6e-07 | 3.3e-08 | 2.0e-09 | 3.0e-05 |
| cao | O | 0.5 | 69³ | 4.0e-07 | 3.9e-07 | 8.8e-08 | 9.8e-08 | 2.6e-09 | 3.5e-06 |
| cao | O | 0.4 | 61³ | 2.7e-07 | 2.8e-07 | 3.5e-07 | 3.0e-07 | 4.0e-08 | 3.1e-05 |
| cao | O | 0.3 | 53³ | 9.7e-07 | 1.2e-06 | 9.5e-07 | 9.6e-07 | 1.7e-07 | 1.2e-05 |
| diamond | C | 1.0 | 53³ |  | 4.8e-08 |  | 1.3e-06 |  |  |
| diamond | C | 0.8 | 47³ | 9.9e-09 | 2.2e-08 | 2.4e-06 | 3.3e-06 | 6.5e-10 | 3.7e-07 |
| diamond | C | 0.6 | 41³ | 4.2e-08 | 3.3e-08 | 6.8e-06 | 3.8e-06 | 4.9e-09 | 2.8e-06 |
| diamond | C | 0.5 | 39³ | 2.8e-08 | 1.2e-07 | 9.5e-06 | 1.3e-05 | 8.5e-09 | 6.4e-06 |
| diamond | C | 0.4 | 35³ | 6.0e-08 | 7.6e-08 | 1.4e-05 | 1.6e-05 | 1.4e-08 | 7.1e-06 |
| diamond | C | 0.3 | 31³ | 3.6e-07 | 1.8e-07 | 1.0e-05 | 1.1e-05 | 4.5e-08 | 7.6e-06 |
| diamond | C | 0.2 | 25³ | 5.9e-07 | 7.9e-07 | 8.4e-05 | 8.4e-05 | 2.4e-07 | 2.3e-06 |

**What the rows support.** A share passes when it changes the energy by at most 1e-6 hartree per atom, the gap by at most 1e-3 eV, and the forces and the stress by at most a tenth of a relaxation's default thresholds (4.5e-5 hartree/bohr and 3.4e-7 hartree/bohr³), with the net force inside the same limit. The error does not fall smoothly, and each element has one structure behind it, so the default is one step above the lowest share that passes and never below 0.4: 0.4 for hydrogen, carbon, nitrogen, oxygen and silicon, and 0.5 for fluorine. Lithium's share is what lithium hydride gave it at hydrogen's 0.4, and calcium's is what calcium oxide gave it at oxygen's 0.4. The 0.2 row of calcium oxide has not finished, and it cannot lower a share, because none goes below 0.4. A unit test checks these shares against `probe.jsonl`.

**What rock salt cannot show.** The probe moves the first atom off its site. The second atom of a rock-salt cell stays at the middle of the cell, where the mesh is symmetric about it, so the mesh puts no error on its force. The rows of calcium oxide therefore test the energy, stress and gap with oxygen, and calcium's force. Oxygen's force rests on silicon dioxide until lithium oxide has run, whose oxygen is the atom that moves. In the same way, lithium fluoride does not test fluorine's force. The crystal `lif-f` moves the fluorine, and it has not run.

**Zinc oxide needs more.** It fails at 0.5 of oxygen's cutoff (533 hartree), where the forces change by 7.9e-5 hartree/bohr, and passes at 0.6 (640 hartree). One step above is 0.8, or 853 hartree, and that is its default. The workbench assigns this cutoff to zinc, as 1.067 of PySCF's estimate for zinc alone, and oxygen keeps 0.4.

The reason is that a cell gets the highest cutoff of its elements, and silicon dioxide passes at 0.3, 0.4 and 0.5 of the same oxygen cutoff, where the forces change by at most 2.7e-5 hartree/bohr. The error therefore probably comes from zinc, whose pseudopotential keeps the 3d electrons. The rows do not prove it: they give only the largest change of any force, and PySCF's own estimate of the error at 533 hartree is larger for oxygen than for zinc. Two crystals that separate the elements can decide it, and neither has finished: zinc sulfide (`zns`), where sulfur needs only 250 hartree, and lithium oxide (`li2o`), where lithium passed at 316. If lithium oxide fails at 0.4 or 0.3, oxygen's share rises. The probe now also prints the change of each atom's force.

**Magnesium is different.** Its energy, stress and gap pass down to 0.4 and fail at 0.3, so the SCF uses 0.5. Its forces do not pass at any share: they change by 7e-5 to 2.8e-4 hartree/bohr between 0.8 and 0.4. The runner therefore computes the forces of a cell with magnesium on a denser mesh, the one of PySCF's whole cutoff. Nobody has run that yet.

At PySCF's own cutoff its forces already add up to 5.0e-5 hartree/bohr (0.0026 eV/Å), and at 0.8 of it to 1.1e-4. The energy changes by only 1.7e-7 hartree per atom when the crystal moves against the mesh. The two numbers fit one picture: a ripple in the energy with an amplitude A and the period h of the mesh gives a force of 2πA/h, and with h = 0.040 bohr and the measured 3.4e-7 hartree per cell that is 5e-5 hartree/bohr. So the energies, and probably the stress and the gap, are good, and the error of a force on magnesium is not smaller than about 5e-5 hartree/bohr on this mesh. The ripple falls slowly with the cutoff, by about half from 0.8 to 1.0, which suggests the PBE term near the nucleus, where the density changes fast; that part is a guess. The `forces` part of the probe measures the error on finer meshes and averaged over positions against the mesh.

**Multigrid** (silicon, 3 × 3 × 3 k-points). PySCF's multigrid SCF on the CPU agrees with plane-wave fitting to 1.6e-10 hartree per atom, but it took 88.2 s against 62.8 s, so the runner does not use it.

**Symmetry** (silicon, 4 × 4 × 4 k-points). PySCF's space-group symmetry left 8 of 64 k-points and took 83.9 s against 105.3 s. PySCF's own time reversal left 36 of 64 k-points and saved 17% of the time, because its density build evaluates the basis functions at all 64 (`nr_rks` in `pyscf/pbc/dft/numint.py`). `runner/periodic/time_reversal.py` uses the reduced set for the density as well. It has not run yet.
