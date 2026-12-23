"""The dipole of a slab across its vacuum. The first version has no dipole correction, so a slab
with a large dipole is refused: its periodic images would act on each other through the vacuum."""

from collections.abc import Sequence

import numpy as np

from ...core.crystal import PeriodicStructure, vacuum_gap
from ..errors import CalculationFailed

# Provisional, in e·Å per Å² of surface.
MAX_DIPOLE_PER_AREA = 0.1


def dipole_per_area(structure: PeriodicStructure, charges: Sequence[float]) -> float:
    """The dipole along c of these atomic charges (e), per area of the slab, in e·Å/Å². The slab
    is measured whole even when it straddles the cell's face."""
    lattice = np.array(structure.lattice_vectors_angstrom)
    height = float(np.linalg.norm(lattice[2]))
    _, start = vacuum_gap(lattice, structure.coordinates_angstrom)
    z = (np.array(structure.fractional_coordinates())[:, 2] - start + 1e-9) % 1.0 * height
    q = np.asarray(charges, float)
    area = float(np.linalg.norm(np.cross(lattice[0], lattice[1])))
    return float((q - q.mean()) @ z) / area


def check_dipole(structure: PeriodicStructure, charges: Sequence[float],
                 energy_hartree: float) -> None:
    if not structure.is_slab:
        return
    found = abs(dipole_per_area(structure, charges))
    if found > MAX_DIPOLE_PER_AREA:
        raise CalculationFailed(
            "slab_dipole",
            f"The slab has a dipole of {found:.2f} e·Å per Å² across its vacuum (from Mulliken "
            f"charges), above the limit of {MAX_DIPOLE_PER_AREA:g}, and the workbench has no "
            "dipole correction yet.",
            suggestions=["Cut a slab whose two faces are the same.",
                         "Place the same adsorbate on both faces."],
            last_energy_hartree=energy_hartree)
