import pytest

from qchem_workbench.core.errors import SettingError
from qchem_workbench.core.solvents import find_solvent


def test_ethanol_has_the_dielectric_constant_and_refractive_index_of_the_engine_table():
    s = find_solvent("Ethanol")
    assert (s.name, s.epsilon, s.refractive_index) == ("ethanol", 24.852, 1.3611)


def test_an_engine_alias_names_its_solvent():
    assert find_solvent("DCM").name == "dichloromethane"


def test_water_uses_the_engines_more_accurate_dielectric_constant():
    assert find_solvent("water").epsilon == 78.3553


def test_an_unknown_solvent_is_refused_with_close_matches():
    with pytest.raises(SettingError, match="unknown solvent 'ethanl'.*ethanol"):
        find_solvent("ethanl")


@pytest.mark.parametrize("text", ["", "   ", "	"])
def test_an_empty_or_blank_solvent_name_is_refused_not_matched_to_the_placeholder(text):
    with pytest.raises(SettingError, match="solvent name is empty"):
        find_solvent(text)
