import re
from pathlib import Path

from qchem_workbench.core import units

UNITS_TS = Path(__file__).parents[2] / "web" / "app" / "src" / "chem" / "units.ts"


def test_the_python_energy_conversions_equal_the_ones_the_web_interface_uses():
    text = UNITS_TS.read_text(encoding="utf-8")
    kj = float(re.search(r"HARTREE_TO_KJ_PER_MOL = ([0-9.]+);", text).group(1))
    kcal_in_j = float(re.search(r"HARTREE_TO_KCAL_PER_MOL = HARTREE_TO_KJ_PER_MOL / ([0-9.]+);",
                                text).group(1))
    assert units.HARTREE_TO_KJ_PER_MOL == kj
    assert units.KCAL_TO_KJ == kcal_in_j
    assert units.HARTREE_TO_KCAL_PER_MOL == kj / kcal_in_j


def test_one_hartree_is_the_codata_2022_number_of_kilojoules_per_mole():
    joules = 4.3597447222060e-18 * 6.02214076e23 / 1000
    assert abs(units.HARTREE_TO_KJ_PER_MOL - joules) < 1e-9


def test_the_python_hartree_in_electronvolts_equals_the_one_the_web_interface_uses():
    text = UNITS_TS.read_text(encoding="utf-8")
    assert units.HARTREE_TO_EV == float(re.search(r"HARTREE_TO_EV = ([0-9.]+);", text).group(1))
