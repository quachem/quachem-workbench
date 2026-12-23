"""The space group of a periodic structure, from spglib."""

from ...core.crystal import PeriodicStructure
from ...core.elements import ATOMIC_NUMBER
from ...core.periodic_result import SpaceGroup

# Provisional, as in the editor (chem/crystal.py, SYMPREC_ANGSTROM).
SYMPREC_ANGSTROM = 1e-3


def space_group(structure: PeriodicStructure,
                tolerance: float = SYMPREC_ANGSTROM) -> SpaceGroup | None:
    """The space group within the tolerance in Å, or None for a slab, which has a layer group,
    and for a structure in which spglib finds none."""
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
