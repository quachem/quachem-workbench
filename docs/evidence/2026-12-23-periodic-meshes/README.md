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
| li2o | O | 1.0 | 93³ |  | 7.2e-08 |  | 1.1e-05 |  |  |
| li2o | O | 0.8 | 83³ | 1.8e-08 | 9.4e-08 | 1.4e-05 | 2.0e-05 | 2.3e-09 | 1.1e-06 |
| li2o | O | 0.6 | 73³ | 4.4e-08 | 1.8e-07 | 2.2e-05 | 2.2e-05 | 8.9e-09 | 1.3e-06 |
| li2o | O | 0.5 | 67³ | 1.3e-07 | 3.1e-07 | 1.6e-05 | 1.1e-05 | 9.4e-09 | 5.1e-06 |
| li2o | O | 0.4 | 59³ | 1.8e-07 | 1.8e-07 | 3.2e-05 | 2.1e-05 | 1.7e-08 | 1.0e-05 |
| li2o | O | 0.3 | 51³ | 7.2e-08 | 5.3e-08 | 4.6e-05 | 3.6e-05 | 1.4e-07 | 3.1e-05 |
| li2o | O | 0.2 | 43³ | 9.3e-07 | 7.9e-06 | 6.6e-04 | 6.5e-04 | 8.5e-07 | 1.2e-04 |
| zns | Zn | 1.0 | 95³ |  | 3.6e-09 |  | 3.5e-07 |  |  |
| zns | Zn | 0.8 | 85³ | 9.6e-09 | 5.4e-08 | 4.4e-06 | 4.7e-06 | 1.9e-08 | 1.1e-07 |
| zns | Zn | 0.6 | 73³ | 1.7e-09 | 5.9e-07 | 3.7e-05 | 3.8e-05 | 1.5e-08 | 2.3e-07 |
| zns | Zn | 0.5 | 67³ | 1.8e-08 | 1.5e-06 | 9.2e-05 | 9.2e-05 | 5.7e-08 | 3.7e-06 |
| zns | Zn | 0.4 | 61³ | 1.8e-07 | 1.1e-07 | 4.3e-05 | 4.3e-05 | 3.8e-07 | 1.6e-05 |
| zns | Zn | 0.3 | 53³ | 3.3e-06 | 1.3e-05 | 6.7e-04 | 6.7e-04 | 6.4e-07 | 4.7e-05 |
| zns | Zn | 0.2 | 43³ | 7.5e-06 | 2.6e-06 | 3.1e-03 | 3.1e-03 | 2.1e-06 | 2.4e-04 |
| lif-f | F | 1.0 | 91³ |  | 5.9e-08 |  | 2.0e-05 |  |  |
| lif-f | F | 0.8 | 81³ | 2.6e-07 | 4.1e-07 | 3.3e-05 | 4.3e-05 | 5.1e-09 | 2.5e-05 |
| lif-f | F | 0.6 | 71³ | 3.5e-07 | 5.9e-07 | 7.8e-05 | 7.7e-05 | 1.1e-08 | 2.3e-05 |
| lif-f | F | 0.5 | 65³ | 7.3e-09 | 2.1e-07 | 7.5e-05 | 6.2e-05 | 3.4e-08 | 2.6e-05 |
| lif-f | F | 0.4 | 59³ | 3.1e-07 | 6.7e-07 | 3.8e-05 | 1.8e-05 | 3.5e-08 | 2.7e-05 |
| lif-f | F | 0.3 | 51³ | 2.1e-07 | 3.2e-06 | 1.5e-04 | 1.5e-04 | 3.6e-07 | 4.3e-06 |
| lif-f | F | 0.2 | 41³ | 3.9e-06 | 1.5e-05 | 1.7e-03 | 1.7e-03 | 2.4e-06 | 5.4e-05 |

**What the rows support.** A row passes when it changes the energy by at most 1e-6 hartree per atom, the gap by at most 1e-3 eV, and the forces and the stress by at most a tenth of a relaxation's default thresholds (4.5e-5 hartree/bohr and 3.4e-7 hartree/bohr³), with the net force inside the same limit. The error does not fall smoothly: zinc sulfide's and lithium fluoride's forces come back within the limit at 0.4 after a failure at 0.5. Such a pass is chance, so it does not count. The default is one step above the lowest share from which every row passes, in every crystal that tests the element, and never below 0.4. A unit test applies this rule to `probe.jsonl`.

| Element | Share of PySCF's cutoff | Forces, if different | From |
|---|---|---|---|
| H, C, N, Si | 0.4 | | LiH, diamond, AlN, Si |
| O | 0.5 | | Li2O fails at 0.3, by 1e-6 hartree/bohr in a force. SiO2 and CaO pass at 0.3 |
| F | 0.5 | 1.0 | LiF. Its forces pass at 0.8 and fail at 0.6 |
| Mg | 0.5 | 1.5 | MgO. Its forces pass at 1.25 and fail at 1.0 |
| Li | 0.51 | | LiH at hydrogen's 0.4 |
| Ca | 0.751 | | CaO at 0.4 of oxygen's cutoff |
| Zn | 1.067 | | ZnO at 0.8 of oxygen's cutoff. ZnS alone would give 0.8 |

The 0.2 row of calcium oxide has not been added. It cannot lower a share.

**What rock salt cannot show.** The probe moves the first atom off its site. The second atom of a rock-salt cell stays at the middle of the cell, where the mesh is symmetric about it, so the mesh puts no error on its force. Calcium oxide therefore does not test oxygen's force, and the first lithium fluoride rows do not test fluorine's. `li2o` and `lif-f` move the oxygen and the fluorine. Lithium hydride does not test hydrogen's force either, but moving the whole crystal against the mesh changes its energy by at most 1e-9 hartree per atom at 0.4, too little for a force error near the limit.

**Fluorine** passes for energy, stress and gap at 0.4 and fails at 0.3, so its SCF keeps 0.5. Its forces need 0.8, and one step above is PySCF's whole cutoff. The runner computes them on that mesh and keeps the SCF, which takes most of the time, on the smaller one.

**Zinc oxide needs more.** Its forces fail at 0.5 of oxygen's cutoff (533 hartree), where they change by 7.9e-5 hartree/bohr, and it passes from 0.6 (640 hartree). One step above is 853 hartree, and the workbench assigns that to zinc.

Zinc is the likely cause. In lithium oxide the force on oxygen changes by at most 3.2e-5 hartree/bohr from 427 to 853 hartree. In zinc sulfide the change is all on the zinc atom, and it is 9.2e-5 at 400 hartree and 3.7e-5 at 480. The error of one atom depends on where it is between two mesh points, so the pass at 480 does not show that zinc is safe at 533 in another cell. Both zinc crystals pass at every cutoff from 640 hartree. The zinc oxide rows do not give the change of each atom, so this is an inference. The default does not depend on it, because it comes from the zinc oxide rows themselves.

**Magnesium is different.** Its energy, stress and gap pass down to 0.4 and fail at 0.3, so the SCF uses 0.5. The `forces` part of the probe computed the forces of one SCF on finer meshes. The change is from the finest:

| Share | Mesh | Largest change (hartree/bohr) | Net force (hartree/bohr) | Time (s) |
|---|---|---|---|---|
| 0.4 | 89³ | 2.6e-04 | 2.7e-04 | 107 |
| 0.6 | 107³ | 4.5e-05 | 3.4e-05 | 189 |
| 0.8 | 125³ | 1.2e-04 | 1.1e-04 | 307 |
| 1.0 | 139³ | 6.0e-05 | 5.0e-05 | 404 |
| 1.25 | 155³ | 6.0e-06 | 1.5e-05 | 564 |
| 1.5 | 169³ |  | 1.1e-05 | 726 |

PySCF's own cutoff fails, and 1.25 is the lowest share that passes, so the forces of a cell with magnesium use 1.5. No finer mesh has tested 1.5 itself. The force on magnesium moves by up to 4.2e-4 hartree/bohr between eight positions of the mesh at 0.4, and their mean has a net force of 7.2e-6. Averaging positions could therefore replace the dense mesh later. The runner does not do it.

The energy changes by only 1.7e-7 hartree per atom when the crystal moves against the mesh at PySCF's cutoff. The two numbers fit one picture: a ripple in the energy with an amplitude A and the period h of the mesh gives a force of 2πA/h, and with h = 0.040 bohr and the measured 3.4e-7 hartree per cell that is 5e-5 hartree/bohr.

**Multigrid** (silicon, 3 × 3 × 3 k-points). PySCF's multigrid SCF on the CPU agrees with plane-wave fitting to 1.6e-10 hartree per atom, but it took 88.2 s against 62.8 s, so the runner keeps FFTDF for a mesh of this size. For large meshes it uses multigrid with a correction (`docs/evidence/2026-12-24-cpu-multigrid`).

**Symmetry** (silicon, 4 × 4 × 4 k-points). PySCF's space-group symmetry left 8 of 64 k-points and took 83.9 s against 105.3 s. PySCF's own time reversal left 36 of 64 k-points and saved 17% of the time, because its density build evaluates the basis functions at all 64 (`nr_rks` in `pyscf/pbc/dft/numint.py`). `runner/periodic/time_reversal.py` uses the reduced set for the density as well, and an engine test shows that its SCF equals PySCF's on all k-points.

Magnesium oxide at 4 × 4 × 4 k-points gives the same picture on a large mesh (99³ points, FFTDF, 8 threads). The energies agree to 1e-13 hartree per atom.

| PySCF's symmetry | k-points | SCF (s) |
|---|---|---|
| none | 64 | 4379 |
| time reversal | 36 | 4027 |
| space group | 8 | 3288 |

The space group leaves an eighth of the k-points and saves 25% of the time, so the runner does not use it.
