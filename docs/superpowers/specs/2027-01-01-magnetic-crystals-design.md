# Magnetic crystals

The developer approved this design on 2027-01-01. The code is written, and `docs/decisions.md`, "Magnetic crystals", records what was settled. Checks 1 and 2 are written as engine tests, and the validation in check 3 has not run. Crystals are computed today with every electron paired. That is wrong for iron, nickel and many oxides, and DFT+U needs spin first.

## What the researcher gets

- **Starting moments.** A moment in Bohr magnetons for an element (`Fe = 4`), or for single atoms (+2 and −2). Atoms without one start at 0. Without any starting moment a crystal is computed as today.
- **Comparing orders.** One job set runs the same crystal non-magnetic, ferromagnetic and with each antiferromagnetic pattern the researcher gives, and ranks them by energy. One run can settle on the wrong order without a sign of it.
- **Results.** The total moment, the moment of each atom, and the band edges, gap and density of states of each spin. A warning says when the final moments differ from the starting pattern: an atom that lost its moment, or one whose sign flipped.

Not included: non-collinear moments, spin-orbit coupling, and patterns guessed by the app.

## Job file

```toml
[periodic]
method = "pbe"
smearing = true

[magnetism]
moments = { Ni = 2 }            # by element, in Bohr magnetons
# atom_moments = [2, -2, 0, 0]  # or one value for each atom
compare_orders = true           # non-magnetic, ferromagnetic and each pattern below

[[magnetism.pattern]]
name = "antiferromagnetic"
atom_moments = [2, -2, 0, 0]
```

The ferromagnetic order takes the sizes of the starting moments, all positive. A moment cannot be larger than the atom's valence electrons in the pseudopotential allow.

## Settled points

- **Engine.** The unrestricted k-point Kohn-Sham object (`KUKS`) for the semilocal methods, and for the hybrid band-gap step. PySCF 2.15.1 has its forces and stress (`pbc/grad/kuks.py`, `kuks_stress.py`; neither covers meta-GGA, which periodic jobs do not offer).
- **The starting density** puts each atom's moment into its two spin densities. The total over the cell follows the sum of the moments.
- **The total moment.** Without smearing PySCF fixes the number of electrons of each spin, so the total stays at the starting sum, which must be a whole number that fits the electron count. Only the moments of the atoms change. With smearing both spins share one Fermi level and the total is free. The result states which of the two applied, and the job is refused with the reason when the sum does not fit.
- **Symmetry.** Atoms with different starting moments count as different atoms wherever the symmetry decides something: forces set to zero, `keep_symmetry`, and the k-points. The reported space group stays that of the structure without moments, and the result says so.
- **Half of the k-points** stays valid, because without spin-orbit coupling each spin has the same energies at k and −k.
- **Moments of the atoms** are Mulliken spin populations. They depend on the basis set, and the result says so.
- **GPU.** Off for magnetic crystals until GPU-against-CPU cases pass (`core/periodic_gpu.py`). The cases are written with this feature.
- **Comparing energies.** The orders of one set must share their settings, k-mesh, plane-wave mesh and device. An order that ended in another pattern than it started with keeps its energy in the table, with the pattern it ended in.
- **Equation of state.** Allowed, and the starting moments stay with the atoms.
- **Elastic constants and adsorption energies.** Refused with the reason in this version, because their symmetry and their isolated parts would need moments of their own.
- **Record formats.** A job or result without magnetism keeps its present form.

## Checks

1. Engine tests: a magnetic object started from zero moments gives the energy, forces and stress of today's restricted one. The forces and stress of a magnetic crystal agree with finite differences of its energy, on a cell with antiferromagnetic atoms too.
2. The sum rules: the moments of the atoms add up to the total, and so do the two densities of states.
3. Validation: the moments and orders of iron, nickel and nickel oxide against published PBE values. Until then the feature carries its unvalidated note.
