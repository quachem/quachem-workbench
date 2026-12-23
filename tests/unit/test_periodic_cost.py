"""The size of a periodic job before it runs (core/periodic_cost.py), against the meshes that PySCF
2.15.1 printed in engine runs."""

import json
from pathlib import Path

import pytest
from periodic_cases import HBN, MGO, SILICON

from qchem_workbench.core.periodic_cost import element_cutoff, periodic_size

DZVP = "gth-dzvp-molopt-sr"
FIXTURES = Path(__file__).parents[1] / "fixtures" / "periodic"


def test_silicon_gets_the_cutoff_and_the_mesh_of_the_engine_run():
    size = periodic_size(SILICON, DZVP)
    assert size.cutoff_hartree == pytest.approx(145.26285, abs=1e-4)
    assert (size.pw_mesh, size.basis_functions) == ((41, 41, 41), 26)


def test_boron_nitride_gets_the_mesh_of_the_engine_run():
    recorded = json.loads((FIXTURES / "hbn.json").read_text(encoding="utf-8"))["pw_mesh"]
    assert list(periodic_size(HBN, DZVP).pw_mesh) == recorded == [61, 61, 159]


def test_magnesium_sets_the_mesh_of_magnesium_oxide():
    size = periodic_size(MGO, DZVP)
    assert (size.hardest_element, size.pw_mesh) == ("Mg", (139, 139, 139))
    assert size.cutoff_hartree == pytest.approx(2911.9, abs=0.1)


def test_oxygen_needs_seven_times_the_cutoff_of_silicon():
    assert element_cutoff(DZVP, "O") / element_cutoff(DZVP, "Si") == pytest.approx(7.3, abs=0.1)
