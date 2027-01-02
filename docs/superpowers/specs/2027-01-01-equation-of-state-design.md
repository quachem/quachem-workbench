# Design: equation of state of a crystal

A researcher gives the workbench one crystal, normally one that a `relax-cell` job has already relaxed. The workbench computes its energy at several volumes, fits the third-order Birch-Murnaghan equation, and reports the equilibrium volume V0, the lattice parameters at V0, the bulk modulus B0 and its pressure derivative B0'. It carries the note "Periodic DFT is unvalidated. Please check your work."

## The job file

```toml
[periodic]                 # method, basis, k-points, cutoff, smearing and device, as for other crystal jobs
method = "pbe"

[equation_of_state]
points = 7                 # default; 5 to 15
range_percent = 6          # default: from 94% to 106% of the crystal's volume; 1 to 15
# relax_atoms = true       # default: only when the symmetry leaves atoms free

[[crystal]]
file = "silicon.cif"
```

## How it works

- **The set.** Each volume is an ordinary periodic job, `single-point` or `relax-atoms`, so the job runner and the engine image do not change. The set's record has the kind `equation-of-state`, the volume fraction of each job and the three settings with their sources.
- **Volumes.** Equally spaced in volume. Seven from 94% to 106% is the choice of the ACWF verification study (Bosoni et al., Nat. Rev. Phys. 2024, 6, 45, [10.1038/s42254-023-00655-3](https://doi.org/10.1038/s42254-023-00655-3)). Provisional.
- **Cells.** The lattice vectors and the atoms scale by the same factor, so the shape of the cell is that of the starting crystal at every volume. The result says so for a crystal that is not cubic.
- **k-mesh.** The workbench turns the k-point density into a mesh at the smallest volume, whose cell lengths are shortest and need the most points, and uses that mesh at every volume. The plane-wave cutoff depends only on the basis set and the elements, so it is the same too.
- **Atoms.** When the symmetry makes every force zero, as in diamond or rock salt, each job is a single point. Otherwise each job relaxes the atoms in its fixed cell.
- **The fit.** `core/eos.py`, which the crystal validation tiers use as well. It is linear in V^(-2/3) and needs no starting guess (Birch, Phys. Rev. 1947, 71, 809, [10.1103/PhysRev.71.809](https://doi.org/10.1103/PhysRev.71.809)).

## When the workbench refuses or warns

- **No fit:** fewer than 5 finished volumes; jobs that differ in a shared setting, the k-mesh or the device; no energy minimum between the smallest and the largest volume. The reason says what to do next.
- **A warning beside the fit:** fewer than two volumes on one side of V0; a residual (root mean square) above 1% of the spread of the energies; space groups, dropped basis functions or density fitting that differ between volumes.

## Assumptions to confirm

1. Seven volumes and ±6% suit soft molecular crystals as well as hard solids. Soft crystals may need a wider range.
2. One k-mesh for all volumes is better than one density. The larger cells then get a slightly denser mesh than the density asks for.
3. The plane-wave cutoff stays the same and the number of mesh points follows the cell, so the energies can show small steps. The residual shows them.
4. Symmetry is judged at 1e-6 Å, by the runner's own test. A file with rounded coordinates can fail it, and its atoms are then relaxed, which costs time and is still correct.
5. The residual limit of 1% is a workbench choice.
6. Jobs on different devices are not compared, because a GPU job can use a denser plane-wave mesh.
7. With smearing, the fit uses the free energy E − TS, as the other comparisons do.
8. Bands and the hybrid band gap are refused here, because they would run once for each volume and the fit does not use them.

## Limits

- The D3(BJ) pair cutoff can put small steps in the energies (`docs/decisions.md`, "Periodic dispersion"), and the default method has that dispersion. The size of the effect on B0 has not been measured.
- The volumes are energies of static nuclei: no zero-point energy, temperature or pressure.
- Every periodic single point also computes the forces and the stress, which the fit does not use and which take most of the time on a CPU. An energy-only job needs a change in the runner and a new engine image, so it is left out here.
- No slabs, no other equation of state, and no replacement of a failed volume in an existing set.
