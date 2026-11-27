"""A check that no two atoms that are not bonded sit on top of each other.

RDKit embeds the separate molecules of a flat structure (a sketch, a SMILES string with a dot)
without keeping them apart, and a file can carry coordinates from a failed edit. A quantum-
chemistry run of such a structure either fails or gives a meaningless energy, so the structure is
refused with the two atoms named, both when it is prepared and when a job is submitted.
"""

import math

from .errors import InputError
from .molecule import Molecule

# Provisional until the chemist collaborator's review (docs/decisions.md, "Structure
# preparation and the project archive"): no real non-bonded contact is closer than the
# 0.74 angstrom of H-H in H2, and 0.5 angstrom leaves a wide margin below the shortest van der
# Waals contact, so a closer pair is an overlap, not chemistry. Workbench choice; the value has
# no literature source.
MIN_NON_BONDED_DISTANCE_ANGSTROM = 0.5


def check_atom_spacing(molecule: Molecule) -> None:
    """Raise InputError naming the first two atoms that are closer than
    MIN_NON_BONDED_DISTANCE_ANGSTROM and not bonded to each other. Atom numbers count from 1."""
    bonded = {tuple(sorted((a, b))) for a, b, _ in (molecule.bonds or ())}
    xyz = molecule.coordinates_angstrom
    for i in range(len(xyz)):
        for j in range(i + 1, len(xyz)):
            distance = math.dist(xyz[i], xyz[j])
            if distance < MIN_NON_BONDED_DISTANCE_ANGSTROM and (i, j) not in bonded:
                name = f"{molecule.name}: " if molecule.name else ""
                raise InputError(
                    f"{name}atom {i + 1} ({molecule.elements[i]}) and atom {j + 1} "
                    f"({molecule.elements[j]}) are {distance:.2f} angstrom apart and are not "
                    f"bonded, closer than the {MIN_NON_BONDED_DISTANCE_ANGSTROM} angstrom the "
                    "workbench accepts; the structure has overlapping atoms")
