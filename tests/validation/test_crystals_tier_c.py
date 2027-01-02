"""The cheap routes of tier C for crystals: lattice constants from equations of state, and lattice
energies in the measured cell. The energies are made up; no engine computed them."""

import numpy as np
import pytest

from qchem_workbench.validation.crystals import tier_c
from qchem_workbench.validation.crystals.structures import in_box

[MGO] = [s for s in tier_c.load_solids() if s["id"] == "MgO"]


def birch_murnaghan(volume: float, v0: float) -> float:
    """Hartree, for a bulk modulus of 160.2 GPa (1 eV/Å³) and a pressure derivative of 4."""
    r = (v0 / volume) ** (2 / 3)
    return -79.4 + 9 * v0 / 16 * ((r - 1) ** 3 * 4 + (r - 1) ** 2 * (6 - 4 * r)) / 27.2114


def eos_values(method: str, minimum: float, pbe_minimum: float | None = None) -> dict:
    """The values of magnesium oxide's seven cases, with the minimum at this lattice constant."""
    return {case.id: {
        "volume_angstrom3": case.structure.volume_angstrom3,
        "energy_hartree": birch_murnaghan(case.structure.volume_angstrom3, minimum**3 / 4),
        "scf_energy_hartree": birch_murnaghan(case.structure.volume_angstrom3,
                                              (pbe_minimum or minimum) ** 3 / 4)}
        for case in tier_c.eos_cases() if case.id.startswith(f"c-eos/MgO/{method}/")}


def test_one_set_of_energies_gives_the_lattice_constants_of_pbe_and_pbe_d3():
    found = tier_c.section(eos_values("pbe-d3bj", 4.190, pbe_minimum=4.260))
    [row] = found["eos"]
    assert row["computed"]["pbe-d3bj"] == pytest.approx(4.190, abs=1e-5)
    assert row["computed"]["pbe"] == pytest.approx(4.260, abs=1e-5)
    # Measured 4.188 Å.
    assert found["eos_statistics"]["PBE"]["mean"] == pytest.approx(1.7192, abs=1e-3)


def test_a_crystal_with_six_of_seven_volumes_is_listed_as_incomplete():
    values = eos_values("pbesol", 4.216)
    values.pop("c-eos/MgO/pbesol/0.90")
    found = tier_c.section(values)
    assert found["eos"] == []
    assert found["eos_problems"] == [
        "MgO with PBEsol is not complete: 6 of 7 volumes have run"]


def test_a_crystal_whose_energies_only_fall_is_reported_as_failed():
    found = tier_c.section(eos_values("pbesol", 4.60))
    assert found["eos"] == []
    [problem] = found["eos_problems"]
    assert problem.startswith("MgO with PBEsol FAILED: the energies have no minimum")
    assert f"- {problem}." in tier_c.render(found)


def test_every_volume_of_an_equation_of_state_has_the_k_mesh_and_the_largest_cell_of_its_solid():
    cases = [c for c in tier_c.eos_cases() if c.id.startswith("c-eos/MgO/pbesol/")]
    assert [c.tags["volume_ratio"] for c in cases] == [0.90, 0.93, 0.96, 0.99, 1.02, 1.05, 1.08]
    assert {c.request["kmesh"] for c in cases} == {(9, 9, 9)}
    largest = {round(c.structure.volume_angstrom3 * c.mesh_volume_ratio, 6) for c in cases}
    assert largest == {round(1.08 * 4.216**3 / 4, 6)}


def test_a_lattice_energy_in_the_measured_cell_has_its_own_table_and_claims_no_volume():
    found = tier_c.section({
        "c-x23-cell/ammonia": {"energy_hartree": -46.88, "volume_angstrom3": 128.6,
                               "start_volume_angstrom3": 128.6},
        "c-x23-cell-molecule/ammonia": {"energy_hartree": -11.705}})
    assert found["x23"] == []
    [row] = found["x23_cell"]
    # (-46.88 / 4 + 11.705) hartree, against 9.24952 kcal/mol.
    assert row["lattice_energy_kj_mol"] == pytest.approx(-39.3825, abs=1e-3)
    assert row["reference_kj_mol"] == pytest.approx(-38.7, abs=1e-3)
    assert "| ammonia | -39.4 | -38.7 |" in tier_c.render(found)
    assert list(found["x23_cell_statistics"]) == ["Lattice energy (kJ/mol)"]


def test_a_box_has_the_gap_around_a_long_molecule_and_at_least_the_smallest_side():
    hydrogen = np.array([[0.0, 0.0, 0.0], [0.0, 0.0, 0.74]])
    assert in_box("h2", ["H", "H"], hydrogen, gap=12.0, smallest=20.0).volume_angstrom3 == \
        pytest.approx(8000.0)
    assert in_box("h2", ["H", "H"], hydrogen, gap=12.0, smallest=0.0).volume_angstrom3 == \
        pytest.approx(12.74**3)


CIF = """data_urea
_cell_length_a 5.565
_cell_length_b 5.565
_cell_length_c 4.684
_cell_angle_alpha 90
_cell_angle_beta 90
_cell_angle_gamma 90
_symmetry_space_group_name_H-M 'P 1'
loop_
_atom_site_label
_atom_site_type_symbol
_atom_site_fract_x
_atom_site_fract_y
_atom_site_fract_z
C1 C 0.0 0.5 0.3260
O1 O 0.0 0.5 0.5953
"""


def test_a_saved_structure_is_the_one_of_its_cif_file_and_needs_no_cif_reader(
        tmp_path, monkeypatch):
    entry = {"id": "made-up", "file": "x23/made-up.cif"}
    (tmp_path / "x23").mkdir()
    (tmp_path / "x23/made-up.cif").write_text(CIF, encoding="utf-8")
    monkeypatch.setattr(tier_c, "load_x23", lambda: [entry])
    from_cif = tier_c.crystal_structure(entry, tmp_path)
    tier_c.save_structures(tmp_path)

    def no_reader(*args):
        raise AssertionError("the CIF file was read")

    monkeypatch.setattr(tier_c, "read_crystal_file", no_reader)
    assert tier_c.crystal_structure(entry, tmp_path) == from_cif
    assert from_cif.elements == ("C", "O")
