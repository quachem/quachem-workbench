"""Irreducible-representation labels of excited states, in the frame of the input structure.

The UV-Vis step labels each state when a validation job asks for it (the ``validation_symmetry``
key of [calculation.uv_vis]); runner/excited.py calls ``state_irrep`` inside the engine image.
The validation suite compares those labels with QUESTDB's (validation/quest.py), so this module
also spells QUESTDB's labels the way PySCF spells irreducible representations.

PySCF 2.15.1 builds a molecule with ``symmetry=True`` in the coordinates it was given and
names irreducible representations in its own standard frame, whose axes ``mol._symm_axes``
holds as rows in the input frame (pyscf/gto/mole.py, ``_build_symmetry``). For C2v, D2 and D2h
the names of the B representations depend on the axes: in C2v, B1 is symmetric under the
reflection containing the x axis and B2 under the one containing y; in D2 and D2h, B1, B2 and
B3 transform as z, y and x. ``relabel`` maps a name from PySCF's frame to the input frame.
The names of the other abelian groups (C1, Cs, Ci, C2, C2h) do not depend on the axes.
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


def normalise_label(label: str) -> str:
    """QUESTDB's state label in PySCF's spelling: ``^1B_{1u}`` -> ``B1u``, ``^1A''`` -> ``A"``,
    ``^3A_2`` -> ``A2``. A fluorescence marker ``[F]`` and spaces are dropped."""
    text = label.replace("[F]", "").strip()
    text = re.sub(r"^\^\s*\d", "", text)
    text = text.replace("''", '"')
    return re.sub(r"[\\{}_^\s]", "", text)


def relabel(label: str, group: str, axes: tuple[int, int, int]) -> str:
    """Map an irreducible representation named in PySCF's standard frame to the input frame.
    ``axes[i]`` is the input axis that PySCF's axis i lies along. For C2v, the C2 axis must be
    the input z axis, because the names B1 and B2 are defined only for that orientation."""
    if group not in ("C2v", "D2", "D2h"):
        return label
    if sorted(axes) != [0, 1, 2]:
        raise ValueError(f"{axes} is not a permutation of the axes")
    if group == "C2v":
        if axes[2] != 2:
            raise ValueError("the C2 axis is not the input z axis, so B1 and B2 have no "
                             "conventional names in the input frame")
        if label not in _C2V_AXIS:
            return label
        target = axes[_C2V_AXIS[label]]
        return next(name for name, axis in _C2V_AXIS.items() if axis == target)
    head, tail = label[:2], label[2:]
    if head not in _D2_AXIS:
        return label
    target = axes[_D2_AXIS[head]]
    return next(name for name, axis in _D2_AXIS.items() if axis == target) + tail


def frame_axes(mol) -> tuple[int, int, int]:
    """For each of PySCF's axes, the input axis it lies along (rows of ``mol._symm_axes``). The
    molecule's symmetry axes must lie along the input axes."""
    rows = np.abs(np.asarray(mol._symm_axes, dtype=float))
    axes = tuple(int(i) for i in np.argmax(rows, axis=1))
    if not np.allclose(rows.max(axis=1), 1.0, atol=1e-6) or sorted(axes) != [0, 1, 2]:
        raise ValueError("the molecule's symmetry axes do not lie along the input axes")
    return axes  # type: ignore[return-value]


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
    the product of the occupied and virtual orbitals' representations, in the input frame.
    Raises ValueError for a group outside ABELIAN, for an orbital with no single label (weight
    below PURITY) and for symmetry axes that do not lie along the input axes."""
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
        label = relabel(label, group, frame_axes(mol_sym))
    return label
