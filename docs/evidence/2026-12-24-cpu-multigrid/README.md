# PySCF's multigrid as the CPU path for crystals

PySCF 2.15.1 has a multigrid integrator that is much faster than plane-wave density fitting (FFTDF) on large meshes, but it gave a different energy for magnesium oxide. The cause is a box of mesh points that is too small in skewed cells. With the box turned off the energy agrees with FFTDF to 1.9e-9 hartree per atom, far inside the limit of 1e-6 for adopting it. The runner therefore uses multigrid with that correction for the SCF of crystals with a large mesh.

## The measurements with PySCF's own settings

The values come from the reports of runs on 2026-12-24, on 8 threads of a cluster with PySCF 2.15.1. The energies are without D3.

| Crystal | k-mesh | Mesh | Multigrid | FFTDF | Difference (hartree/atom) | Multigrid SCF (s) | FFTDF (s) |
|---|---|---|---|---|---|---|---|
| silicon, atom off its site | 3 × 3 × 3 | 41³ | | | -1.6e-10 | 88 | 63 for the SCF |
| MgO, atom off its site | 2 × 2 × 1 | 99³ | -79.3452334063 | -79.3453097755 | 3.8e-5 | 616 | 1345 for the SCF |
| MgO, default job | 9 × 9 × 9 | 99³ | -79.4313255125 | -79.4314082239 | 4.1e-5 | 1431, 7 cycles | 36665 for the whole job |
| quartz, default job | 6 × 6 × 5 | 99 × 99 × 109 | -108.4673097349 | | 1.0e-8 from GPU4PySCF's multigrid | 2728, 9 cycles | 25946 for the whole job on a smaller mesh |

GPU4PySCF's multigrid agrees with FFTDF for magnesium oxide to 6.1e-8 hartree per atom (`docs/evidence/2026-12-23-periodic-gpu`).

## What the source shows

These points come from reading `pyscf/pbc/dft/multigrid/multigrid.py` and `multigrid_pair.py`.

**A box that is too small in a skewed cell.** `_eval_rho_bra` and `_eval_rho_ket` put the density of an atom's tight functions on a box of mesh points around the atom. They compute the edges of the box as `b.dot(atom_position - rcut)` and `b.dot(atom_position + rcut)`, which subtracts the radius from x, y and z and converts the result to fractional coordinates. That is the box around the sphere only when the lattice vectors are at right angles. In general the half-width along a lattice vector is the radius times the length of the reciprocal vector. In the primitive cell of rock salt, zinc blende and diamond, PySCF's box has 0.577 (1/√3) of the width it needs, so it cuts off part of the density.

PySCF uses the box only when the radius is at most 0.6 of the largest lattice component (`R_RATIO_SUBLOOP`), and only for an atom whose whole box is inside the cell. Three facts follow from that:

- In magnesium oxide the box is used for **oxygen**, which is at the middle of the cell. Magnesium is at the corner, so its functions always get the whole mesh, also when it is 0.05 Å off its site.
- In silicon the functions are too diffuse for the box.
- In a hexagonal cell such as quartz's, with a along x, the box is as wide as it needs to be or wider.

The potential matrix (`eval_mat`) and the pseudopotential use no such box, and GPU4PySCF's integrator has none. `box.py` repeats PySCF's formulas for the radii and the groups of functions in plain NumPy. It finds four groups of oxygen functions with the small box in magnesium oxide, which leave between 1e-4 and 6e-4 electrons each outside it, some of them negative, with a rough free-atom occupation. It finds no small box in silicon, zinc sulfide or a hexagonal cell with quartz's lattice.

**Confirmed for magnesium oxide.** The probe below shows that the box causes the whole difference there. The other candidates were not needed to explain it.

**The other candidates.**

- *The mesh of each group of functions* (`KE_RATIO`, 1.3). A group gets a mesh whose cutoff is at least PySCF's estimate for its tightest function, or the whole mesh of the job. The step only decides how many meshes there are, so it should not matter.
- *Precision* (`EXTRA_PREC` and `cell.precision`). The functions are cut where they fall below about 1e-15, far below the difference.
- *The pseudopotential.* `get_pp` uses the same plane-wave form as FFTDF for the long-range part and the non-local part. It computes the short-range local part analytically, and FFTDF and GPU4PySCF compute it on the mesh. Oxygen's pseudopotential has the same terms as magnesium's, and quartz agrees with the GPU.

**MultiGridNumInt2 is not an alternative.** It works at the Γ point only: `nr_rks`, `eval_rho` and `eval_mat` raise `NotImplementedError` for any other k-point. The probe includes it at Γ, where it is a second opinion.

## The probe

`probe.py` ran on 8 threads of a cluster on 2026-12-24. `results.jsonl` holds its output.

**Which atoms get the box** (`boxes`): oxygen in magnesium oxide, on its meshes of 53, 59, 87 and 99 points, and fluorine in lithium fluoride. No atom in silicon, diamond, zinc sulfide or zinc oxide gets it. The box would have 0.577 of the width it needs on some meshes of magnesium oxide, lithium fluoride and zinc sulfide, and at least the full width in zinc oxide.

**Magnesium oxide without the box** (`terms mgo`, 2 × 2 × 1 k-points, 99³ points):

| SCF | Energy (hartree) | From FFTDF (hartree/atom) | Time (s) | Peak memory |
|---|---|---|---|---|
| FFTDF | -79.3453097755 | | 1345 | |
| multigrid without the box | -79.3453097793 | -1.9e-9 | 468.7, 8 cycles | 968 MB |

For the density of that SCF, each variant of the multigrid differs from FFTDF as follows. The electrons are those of the cell, and the energies are in hartree per atom.

| Variant | Electrons | Coulomb | Exchange-correlation | Total |
|---|---|---|---|---|
| as PySCF ships it | -2.8e-4 | -5.1e-5 | 9.0e-5 | 3.8e-5 |
| no boxes (the runner's) | 1.1e-12 | -1.1e-12 | -1.9e-9 | -1.9e-9 |
| boxes that hold the sphere | 4.3e-10 | 3.6e-11 | -2.0e-9 | -2.0e-9 |
| as shipped, precision 1e-11 | -1.2e-5 | -5.6e-6 | 4.6e-6 | -9.9e-7 |
| no boxes, precision 1e-11 | -1.0e-13 | -1.1e-12 | -1.9e-9 | -1.9e-9 |
| no boxes, `EXTRA_PREC` 1e-6 | 3.6e-15 | -1.0e-12 | -1.9e-9 | -1.9e-9 |
| no boxes, two meshes | 2.1e-14 | -1.0e-12 | -1.9e-9 | -1.9e-9 |

The boxes are the cause: the electrons return when they are off or wide enough. The precision and the number of meshes change nothing once the boxes are off. The pseudopotential energy, which uses no box, agrees to 5.2e-12 in every variant.

At the Γ point the multigrid without boxes differs by 2.3e-9 in total, and MultiGridNumInt2 by 1.4e-6, most of it exchange-correlation (1.3e-6).

**Diamond** (`half`, 3 × 3 × 3 k-points, 35³ points): FFTDF on half of the k-points took 46.4 s. Multigrid took 204.0 s on all of them, 6.8e-10 hartree per atom from FFTDF, and 201.1 s on half of them.

## The engine tests

`tests/engine/test_engine_periodic_multigrid.py` ran the ten semilocal cases with the runner's multigrid on 2026-12-24 (commit 12c8b33, 8 threads) and compared them with the committed FFTDF values. All ten passed. The last column is the time of the FFTDF job that wrote the reference, which computes the same quantities.

| Case | Mesh points | k-points | Energy (hartree/atom) | Forces (hartree/bohr) | Stress (hartree/bohr³) | Bands (eV) | Multigrid (s) | FFTDF (s) |
|---|---|---|---|---|---|---|---|---|
| silicon | 19,683 | 27 | 3.6e-10 | 2.1e-10 | 2.8e-12 | 4.8e-7 | 49 | 48 |
| silicon-pbesol | 19,683 | 27 | 4.4e-10 | 4.2e-10 | 1.2e-12 | 4.8e-7 | 49 | 46 |
| aluminium, smeared | 79,507 | 27 | 1.6e-9 | 2.8e-10 | 9.4e-12 | 2.9e-7 | 223 | 346 |
| aln | 117,649 | 27 | 3.8e-9 | 3.2e-10 | 4.1e-11 | 3.4e-7 | 446 | 359 |
| hbn | 173,143 | 9 | 4.2e-9 | 6.4e-8 | 6.6e-10 | 1.8e-5 | 1306 | 480 |
| lif | 274,625 | 8 | 1.2e-9 | 6.3e-11 | 8.5e-12 | 1.2e-7 | 1553 | 1529 |
| bn-layer | 310,985 | 9 | 1.1e-8 | 3.4e-9 | 1.6e-10 | 2.7e-6 | 346 | 278 |
| zns | 912,673 | 8 | 8.0e-12 | 4.7e-12 | 1.2e-11 | 1.0e-8 | 2053 | 2173 |
| mgo | 970,299 | 8 | 1.9e-9 | 7.2e-12 | 1.4e-11 | 8.5e-8 | 2472 | 3294 |
| urea | 1,145,853 | 8 | 1.3e-10 | 1.7e-9 | 9.0e-12 | 9.0e-8 | 4084 | 6439 |

The four short tests of the file pass as well: magnesium oxide keeps its electrons only without the boxes, the size rule, a restart, and the record of a job.

## What the runner does

- **Size rule, provisional.** Multigrid from 250,000 points of the SCF's mesh, FFTDF below. It is about the geometric mean of the meshes of silicon (68,921), whose SCF was faster with FFTDF, and magnesium oxide (970,299), whose SCF was faster with multigrid. The engine tests fit it roughly: at 8 or 9 k-points FFTDF was faster in hbn, 25% faster in bn-layer and equal in lif, and multigrid was faster in the three larger ones. A job at the default k-point density has many more k-points, which cost FFTDF much more than multigrid, so the crossing should then come at a smaller mesh. That has not been timed near the limit.
- **The box.** `runner/periodic/scf.py` sets `R_RATIO_SUBLOOP` to 0. A PySCF without that constant gets FFTDF.
- **All k-points.** Half of them save 3 s of 204 s in diamond, so the multigrid SCF keeps them all.
- **Forces and stress** use FFTDF with the orbitals of the multigrid SCF, because PySCF has no multigrid gradient for k-points on the CPU. They are now most of a large job: about 3.6 of the 4.3 hours that the workbench estimates for quartz at the defaults, where the SCF took 46 minutes. No whole job has run this way yet.
- **The time estimate** has its own term for the multigrid SCF: 15 s for each cycle, a part that grows with the mesh and one that grows with the mesh, the k-points and the basis functions. For the five measured SCFs it is within a factor of 2.1. The estimate of a whole single point is 0.9 to 1.2 of the measured time for the mgo and bn-layer tests, and too short for zns (0.53), urea (0.44) and lif (0.42). The constants stay until whole jobs at the defaults show whether they are too short there too.

## What is not known

- **Elements.** The comparisons cover H, Li, B, C, N, O, F, Mg, Al, Si, S and Zn in the default basis set. Other elements and basis sets use the same code without a comparison.
- **Memory.** The quartz SCF peaked at 10.1 GB, and the workbench's estimate for the job is 8.4 GB. PySCF fits part of its work to the memory it is given, so runs of quartz with 12 GB and 32 GB have to show what it needs.
- **The cutoff shares** in `core/periodic_cost.py` were measured with FFTDF.
- PySCF's developers have not been told about the box.
