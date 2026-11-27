"""Fixtures for the editor's tests: small structures with literal coordinates."""

import pytest

from qchem_workbench.editor.files import read_xyz
from qchem_workbench.editor.structure import Bond, Structure

ETHANOL_XYZ = """9
ethanol
C   -0.0012 -0.0042  0.0000
C    1.5131 -0.0042  0.0000
O    1.9922  1.3436  0.0000
H   -0.3785  1.0247  0.0000
H   -0.3785 -0.5191  0.8909
H   -0.3785 -0.5191 -0.8909
H    1.8902 -0.5191  0.8909
H    1.8902 -0.5191 -0.8909
H    2.9622  1.3133  0.0000
"""


@pytest.fixture
def water(water_xyz) -> Structure:
    """Water from the shared fixture: 1 O, 2 H, 3 H."""
    return read_xyz(water_xyz, name="water")


@pytest.fixture
def ethanol() -> Structure:
    """Ethanol: 1 C, 2 C, 3 O, 4-8 H on the carbons, 9 H on the oxygen."""
    return read_xyz(ETHANOL_XYZ, name="ethanol")


@pytest.fixture
def chain() -> Structure:
    """Four atoms in a chain, 1-2-3-4, with the dihedral 1-2-3-4 at 0 degrees and the angle
    1-2-3 at 90 degrees: atom 1 (0, 1, 0), atom 2 (0, 0, 0), atom 3 (1.5, 0, 0), atom 4
    (1.5, 1, 0). Atom 5 hangs on atom 4, so the side of atom 3 holds three atoms and the side
    of atom 2 holds two."""
    return Structure(elements=("C", "C", "C", "C", "H"),
                     coordinates=((0, 1, 0), (0, 0, 0), (1.5, 0, 0), (1.5, 1, 0), (1.5, 2, 0)),
                     bonds=(Bond(0, 1), Bond(1, 2), Bond(2, 3), Bond(3, 4)))


@pytest.fixture
def ring() -> Structure:
    """Cyclopropane's carbon ring, for the ring checks."""
    return Structure(elements=("C", "C", "C"),
                     coordinates=((0, 0, 0), (1.5, 0, 0), (0.75, 1.299, 0)),
                     bonds=(Bond(0, 1), Bond(1, 2), Bond(0, 2)))


def _rounded(rows) -> list[list[float]]:
    return [[round(c, 6) + 0.0 for c in row] for row in rows]


@pytest.fixture
def rounded():
    """Rounds every coordinate to 6 decimals, so tests can compare positions literally."""
    return _rounded
