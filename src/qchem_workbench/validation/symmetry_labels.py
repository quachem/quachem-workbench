"""Irreducible-representation labels of excited states, in the axis convention of Mulliken.

The UV-Vis step labels each state when a validation job asks for it (the ``validation_symmetry``
key of [calculation.uv_vis]); runner/excited.py calls ``state_irrep`` inside the engine image.
The validation suite compares those labels with QUESTDB's (validation/quest.py), so this module
also spells QUESTDB's labels the way PySCF spells irreducible representations.

In C2v, D2 and D2h the names of the B representations depend on which axis is called x, y or z:
in C2v, B1 is symmetric under the reflection containing the x axis and B2 under the one
containing y; in D2 and D2h, B1, B2 and B3 transform as z, y and x. The names of the other
abelian groups (C1, Cs, Ci, C2, C2h) do not depend on the axes. PySCF 2.15.1 names the
representations in its own standard frame, whose axes ``mol._symm_axes`` holds as rows
(pyscf/gto/mole.py, ``_build_symmetry``). ``state_irrep`` renames them into the frame that
R. S. Mulliken's report on notation (J. Chem. Phys. 23, 1997 (1955), recommendations 5a and
5b) fixes from the structure alone:

- C2v: z along the C2 axis and, for a planar molecule, x perpendicular to the plane (5a).
- D2h: for a planar molecule, x perpendicular to the plane and z along the in-plane axis that
  passes through the greater number of atoms or, if that does not decide, cuts the greater
  number of bonds (5b).

Mulliken's report states that recommendations 5a to 5d do not fix the B labels of nonplanar
C2v and D2h molecules, and leaves them to an explicit statement of the axes (recommendation 4).
For them the workbench takes as the molecular plane the symmetry plane that holds the most
non-hydrogen atoms or, if that does not decide, the most bonds. This is a workbench choice,
provisional until a chemist's review. It counts atoms and then bonds as recommendation 5d does
when it places the reflection planes of a nonplanar C4v or C6v molecule, but no recommendation
of Mulliken's states it. It was written after the TDDFT probe in
docs/evidence/2026-11-28-uv-vis-validation had shown the frames of diazirine and
difluorodiazirine, so the probe's agreement for nonplanar molecules counts as consistency and
not as an independent check. A structure whose frame these rules do not fix (a D2 molecule, a
nonplanar molecule whose symmetry planes tie on non-hydrogen atoms and bonds, or a D2h molecule
whose in-plane axes pass through as many atoms and cut as many bonds as each other) gets no
label. PySCF's ``_adjust_planar_c2v`` and ``_adjust_planar_d2h``
(pyscf/symm/geom.py) apply the planar rules without the bond count, and only to some
orientations, so this module works the frame out from the structure itself.
"""

import re

import numpy as np

from ..core.result import OrbitalPair

# An orbital whose largest weight in one irreducible representation is below this value has
# no single label, and the state built on it is left unlabelled. Workbench choice, provisional:
# a symmetry-adapted SCF gives weights of 1 to rounding, and an SCF without symmetry in an
# axis-aligned frame differs from 1 only by numerical noise.
PURITY = 0.99

ABELIAN = ("C1", "Cs", "Ci", "C2", "C2v", "C2h", "D2", "D2h")
_C2V_AXIS = {"B1": 0, "B2": 1}  # the axis lying in the reflection plane each B is symmetric in
_D2_AXIS = {"B1": 2, "B2": 1, "B3": 0}  # the axis each B transforms as

# Distance (bohr) within which an atom, or a bond's midpoint, counts as lying on a symmetry
# plane or axis. Workbench choice: PySCF finds the symmetry to within 1e-5 bohr, and an atom off
# a plane lies at least a few tenths of a bohr from it.
ON_ELEMENT_BOHR = 1e-3
# Two atoms count as bonded when they are closer than this factor times the sum of their
# covalent radii (pyscf.data.radii.COVALENT). Workbench choice, provisional; it serves only the
# bond count of Mulliken's recommendation 5b.
BOND_FACTOR = 1.25


def normalise_label(label: str) -> str:
    """QUESTDB's state label in PySCF's spelling: ``^1B_{1u}`` -> ``B1u``, ``^1A''`` -> ``A"``,
    ``^3A_2`` -> ``A2``. A fluorescence marker ``[F]`` and spaces are dropped."""
    text = label.replace("[F]", "").strip()
    text = re.sub(r"^\^\s*\d", "", text)
    text = text.replace("''", '"')
    return re.sub(r"[\\{}_^\s]", "", text)


def relabel(label: str, group: str, axes: tuple[int, int, int]) -> str:
    """Map an irreducible representation named in PySCF's standard frame to another frame.
    ``axes[i]`` is the axis of the other frame that PySCF's axis i lies along. For C2v, the C2
    axis must be the other frame's z axis, because the names B1 and B2 are defined only for
    that orientation."""
    if group not in ("C2v", "D2", "D2h"):
        return label
    if sorted(axes) != [0, 1, 2]:
        raise ValueError(f"{axes} is not a permutation of the axes")
    if group == "C2v":
        if axes[2] != 2:
            raise ValueError("the C2 axis is not the z axis, so B1 and B2 have no "
                             "conventional names in that frame")
        if label not in _C2V_AXIS:
            return label
        target = axes[_C2V_AXIS[label]]
        return next(name for name, axis in _C2V_AXIS.items() if axis == target)
    head, tail = label[:2], label[2:]
    if head not in _D2_AXIS:
        return label
    target = axes[_D2_AXIS[head]]
    return next(name for name, axis in _D2_AXIS.items() if axis == target) + tail


def _plane_normal(coords: np.ndarray, candidates: tuple[int, ...]) -> int | None:
    """The one axis among ``candidates`` perpendicular to a plane through the origin that holds
    every atom of ``coords``, or None when there is no such axis or more than one."""
    normals = [k for k in candidates if np.all(np.abs(coords[:, k]) < ON_ELEMENT_BOHR)]
    return normals[0] if len(normals) == 1 else None


def _bonds(coords: np.ndarray, radii: np.ndarray) -> list[tuple[int, int]]:
    return [(i, j) for i in range(len(coords)) for j in range(i + 1, len(coords))
            if np.linalg.norm(coords[i] - coords[j]) <= BOND_FACTOR * (radii[i] + radii[j])]


def _molecular_plane(charges: np.ndarray, coords: np.ndarray, radii: np.ndarray,
                     candidates: tuple[int, ...]) -> int:
    """The axis perpendicular to the molecule's plane or, for a nonplanar molecule, to the
    symmetry plane that holds the most non-hydrogen atoms or, if that does not decide, the most
    bonds."""
    normal = _plane_normal(coords, candidates)
    if normal is not None:
        return normal
    bonds = _bonds(coords, radii)
    scores = {}
    for k in candidates:
        inside = np.abs(coords[:, k]) < ON_ELEMENT_BOHR
        scores[k] = (int(np.count_nonzero(inside & (charges > 1))),
                     sum(bool(inside[i] and inside[j]) for i, j in bonds))
    best = max(scores.values())
    normals = [k for k in candidates if scores[k] == best]
    if len(normals) != 1:
        raise ValueError("the Mulliken convention does not fix the axes: the molecule is not "
                         "planar, and no symmetry plane holds more non-hydrogen atoms or more "
                         "bonds than the others")
    return normals[0]


def _on_axis(points: np.ndarray, axis: int) -> np.ndarray:
    others = [k for k in range(3) if k != axis]
    return np.all(np.abs(points[:, others]) < ON_ELEMENT_BOHR, axis=1)


def _bonds_cut(coords: np.ndarray, radii: np.ndarray, axis: int) -> int:
    """The bonds the axis crosses: bonds whose midpoint lies on it and whose atoms do not."""
    on = _on_axis(coords, axis)
    return sum(bool(_on_axis(((coords[i] + coords[j]) / 2)[None, :], axis)[0])
               for i, j in _bonds(coords, radii) if not (on[i] or on[j]))


def mulliken_frame(group: str, charges, coords, radii) -> tuple[int, int, int]:
    """For each of PySCF's axes, the axis of Mulliken's frame it lies along (0 x, 1 y, 2 z).
    ``coords`` are the atoms' positions in PySCF's standard frame (bohr), ``charges`` their
    nuclear charges and ``radii`` their covalent radii (bohr). A group whose names do not
    depend on the axes keeps PySCF's frame. Raises ValueError when the convention does not fix
    the frame."""
    charges = np.asarray(charges)
    coords = np.asarray(coords, dtype=float)
    radii = np.asarray(radii, dtype=float)
    if group == "C2v":
        # PySCF's z axis is the C2 axis; x goes perpendicular to the plane (5a).
        x = _molecular_plane(charges, coords, radii, (0, 1))
        return (0, 1, 2) if x == 0 else (1, 0, 2)
    if group == "D2h":
        x = _molecular_plane(charges, coords, radii, (0, 1, 2))
        a, b = (k for k in range(3) if k != x)
        atoms = [int(np.count_nonzero(_on_axis(coords, k))) for k in (a, b)]
        bonds = [_bonds_cut(coords, radii, k) for k in (a, b)]
        if atoms[0] != atoms[1]:
            z = a if atoms[0] > atoms[1] else b
        elif bonds[0] != bonds[1]:
            z = a if bonds[0] > bonds[1] else b
        else:
            raise ValueError(
                "the Mulliken convention does not fix the in-plane axes: each passes through "
                f"{atoms[0]} atoms and cuts {bonds[0]} bonds")
        frame = [1, 1, 1]
        frame[x], frame[z] = 0, 2
        return tuple(frame)  # type: ignore[return-value]
    if group == "D2":
        raise ValueError("the Mulliken convention does not fix the axes of a D2 molecule")
    return (0, 1, 2)


def nuclear_charges(mol) -> np.ndarray:
    """Each atom's nuclear charge, from its element. ``mol.atom_charges()`` subtracts the core
    electrons an ECP replaces (iodine with a 28-electron ECP gives 25), which would look up the
    wrong covalent radius."""
    from pyscf import gto

    return np.array([gto.charge(mol.atom_pure_symbol(i)) for i in range(mol.natm)])


def mulliken_axes(mol) -> tuple[int, int, int]:
    """``mulliken_frame`` for a PySCF molecule built with symmetry."""
    from pyscf.data import radii

    coords = (mol.atom_coords() - mol._symm_orig) @ np.asarray(mol._symm_axes).T
    charges = nuclear_charges(mol)
    return mulliken_frame(mol.groupname, charges, coords,
                          [radii.COVALENT[int(z)] for z in charges])


def orbital_irreps(mol, mo_coeff) -> tuple[list[str], np.ndarray]:
    """The irreducible representation of each column of ``mo_coeff`` in PySCF's frame and its
    weight in it, from the projection on ``mol.symm_orb`` as in pyscf.symm.label_orb_symm."""
    mo = np.asarray(mo_coeff)
    s = mol.intor_symmetric("int1e_ovlp")
    s_mo = s @ mo
    norm = np.zeros((len(mol.irrep_name), mo.shape[1]))
    for k, c in enumerate(mol.symm_orb):
        moso = c.T @ s_mo
        ovlp = c.T @ s @ c
        norm[k] = np.einsum("ki,ki->i", moso, np.linalg.solve(ovlp, moso))
    norm /= norm.sum(axis=0)
    best = np.argmax(norm, axis=0)
    return [mol.irrep_name[k] for k in best], norm[best, np.arange(mo.shape[1])]


def _product(group: str, a: str, b: str) -> str:
    """The direct product of two irreducible representations of an abelian group. PySCF numbers
    the representations of D2h and its subgroups so that the product's number is the bitwise
    XOR of the factors' (pyscf/symm/param.py, IRREP_ID_TABLE)."""
    from pyscf import symm

    return symm.irrep_id2name(group, symm.irrep_name2id(group, a) ^ symm.irrep_name2id(group, b))


def state_irrep(mol_sym, mo_coeff, pair: OrbitalPair) -> str:
    """The irreducible representation of the state whose strongest orbital pair is ``pair``:
    the product of the occupied and virtual orbitals' representations, in Mulliken's frame of
    the structure (``mulliken_axes``), so the label does not depend on how the input structure
    is oriented. Raises ValueError for a group outside ABELIAN, for an orbital with no single
    label (weight below PURITY) and for a structure whose frame the convention does not fix."""
    group = mol_sym.groupname
    if group not in ABELIAN:
        raise ValueError(f"the point group {group} is not one of {', '.join(ABELIAN)}")
    mo = np.asarray(mo_coeff.get() if hasattr(mo_coeff, "get") else mo_coeff)
    names, weights = orbital_irreps(mol_sym, mo[:, [pair.occupied, pair.virtual]])
    if float(weights.min()) < PURITY:
        raise ValueError(f"orbital pair {pair.label} has an orbital without a single "
                         f"irreducible representation (largest weight {weights.min():.3f})")
    label = _product(group, names[0], names[1])
    if group in ("C2v", "D2", "D2h"):
        label = relabel(label, group, mulliken_axes(mol_sym))
    return label
