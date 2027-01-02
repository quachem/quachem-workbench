"""The space group of a periodic structure, and what its symmetry says about the forces, from
spglib."""

import numpy as np

from ...core.crystal import PeriodicStructure
from ...core.elements import ATOMIC_NUMBER
from ...core.periodic_result import SpaceGroup

# Provisional, as in the editor (chem/crystal.py, SYMPREC_ANGSTROM).
SYMPREC_ANGSTROM = 1e-3
# Forces are taken as zero only when the symmetry holds to this distance in Å.
EXACT_SYMPREC_ANGSTROM = 1e-6


def space_group(structure: PeriodicStructure,
                tolerance: float = SYMPREC_ANGSTROM) -> SpaceGroup | None:
    """The space group within the tolerance in Å, or None for a slab, which has a layer group,
    and for a structure in which spglib finds none. The moments of a magnetic crystal do not
    enter."""
    if structure.is_slab:
        return None
    import spglib
    import spglib.error

    # spglib's documented new behaviour, as the editor sets it: errors are raised.
    spglib.error.OLD_ERROR_HANDLING = False
    try:
        dataset = spglib.get_symmetry_dataset(
            (structure.lattice_vectors_angstrom, structure.fractional_coordinates(),
             [ATOMIC_NUMBER[e] for e in structure.elements]), symprec=tolerance)
    except spglib.SpglibError:
        return None
    return SpaceGroup(symbol=dataset.international, number=int(dataset.number))


def forces_vanish(lattice, fractional, numbers) -> bool:
    """numbers: equal for equivalent atoms of one element (core/magnetism.py, symmetry_labels).
    True when the symmetry of the crystal makes the force on every atom zero, as in rock salt
    or diamond. The symmetry operations act on the 3N force components; the average of the traces
    of their matrices is the number of independent forces they allow."""
    import spglib
    import spglib.error

    spglib.error.OLD_ERROR_HANDLING = False
    try:
        found = spglib.get_symmetry((lattice, fractional, numbers),
                                    symprec=EXACT_SYMPREC_ANGSTROM)
    except spglib.SpglibError:
        return False
    fractional = np.asarray(fractional, float)
    total = 0.0
    for rotation, translation in zip(found["rotations"], found["translations"], strict=True):
        moved = fractional @ rotation.T + translation - fractional
        kept = (abs(moved - np.rint(moved)) < 1e-5).all(axis=1).sum()
        total += kept * np.trace(rotation)
    return round(total / len(found["rotations"])) == 0
