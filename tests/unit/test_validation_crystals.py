"""The crystal tiers without an engine: their cases, result files, scoring and report."""

import json

import numpy as np
import pytest

from qchem_workbench.core.units import HARTREE_TO_EV
from qchem_workbench.validation.crystals import tier_a0, tier_a1, tier_b, tier_c
from qchem_workbench.validation.crystals.__main__ import main
from qchem_workbench.validation.crystals.cases import RESULT_SCHEMA, read_case_result
from qchem_workbench.validation.crystals.eos import EquationOfState, epsilon, fit, nu
from qchem_workbench.validation.crystals.report import collect, render
from qchem_workbench.validation.crystals.structures import (
    first_molecule,
    from_prototype,
    from_volume,
    in_box,
    scaled,
)
from qchem_workbench.validation.crystals.suite import all_cases

ENVIRONMENT = {"workbench_version": "0.9.0", "engine_versions": {"pyscf": "2.15.1"},
               "threads": 8, "device": "cpu"}


def write_result(case, folder, values, **fields):
    document = {"schema": RESULT_SCHEMA, "case": case.id, "key": case.key, "status": "completed",
                "values": values, "seconds": 60.0, "environment": ENVIRONMENT, **fields}
    case.result_path(folder).write_text(json.dumps(document), encoding="utf-8")


def case_named(name):
    return next(c for c in all_cases() if c.id == name)


def test_every_case_has_its_own_id_and_file_and_settings_that_resolve(tmp_path):
    cases = all_cases()
    assert len({c.id for c in cases}) == len(cases)
    assert len({c.result_path(tmp_path) for c in cases}) == len(cases)
    assert all(c.key.startswith("sha256:") for c in cases)


def test_the_magnesium_oxide_cell_has_the_cited_lattice_constant_and_bond_length():
    mgo = from_prototype("mgo", "rocksalt", ["Mg", "O"], 4.188)
    assert mgo.volume_angstrom3 == pytest.approx(4.188**3 / 4)
    images = [np.array(mgo.coordinates_angstrom[1]) + np.array(n) @ np.array(
        mgo.lattice_vectors_angstrom) for n in np.ndindex(2, 2, 2)]
    assert min(np.linalg.norm(x - n) for x in images for n in [
        np.array(m) @ np.array(mgo.lattice_vectors_angstrom) for m in np.ndindex(2, 2, 2)]) == \
        pytest.approx(2.094)


def test_scaling_a_cell_by_a_volume_ratio_keeps_the_fractional_coordinates():
    urea = case_named("a0/urea/kmesh-25").structure
    larger = scaled(urea, 1.06)
    assert larger.volume_angstrom3 == pytest.approx(1.06 * urea.volume_angstrom3)
    assert np.allclose(larger.fractional_coordinates(), urea.fractional_coordinates())


def test_the_hydrogen_atoms_of_the_ice_model_are_one_angstrom_from_their_oxygen():
    ice = case_named("a0/ice/kmesh-25").structure
    lattice, xyz = np.array(ice.lattice_vectors_angstrom), np.array(ice.coordinates_angstrom)
    shifts = np.array([np.array(n) - 1 for n in np.ndindex(3, 3, 3)]) @ lattice
    distances = np.array([[min(np.linalg.norm(h - o + s) for s in shifts) for o in xyz[:4]]
                          for h in xyz[4:]])
    assert distances.min(axis=1) == pytest.approx([1.0] * 8, abs=1e-3)
    assert (distances < 1.2).sum(axis=0).tolist() == [2, 2, 2, 2]


def test_the_k_mesh_check_fails_above_1_mev_per_atom():
    def row(difference_hartree):
        return tier_a0.score("silicon", {
            "kmesh-25": {"energy_hartree": -7.9, "atoms": 2},
            "kmesh-40": {"energy_hartree": -7.9 - difference_hartree, "atoms": 2}})["kmesh"]
    assert row(7.0e-5)["passed"]  # 0.95 meV per atom
    assert not row(7.7e-5)["passed"]  # 1.05 meV per atom


def test_the_gpu_check_fails_above_1e_6_hartree_per_atom():
    cpu = {"energy_hartree": -7.9, "forces_hartree_per_bohr": [[0, 0, 0.01], [0, 0, -0.01]],
           "stress_hartree_per_bohr3": [[1e-4, 0, 0]] * 3, "bands_ev": [[1.0, 2.0]]}
    assert tier_a0.score("silicon", {"cpu": cpu, "gpu": cpu | {
        "energy_hartree": -7.9 + 1.9e-6}})["device"]["passed"]
    assert not tier_a0.score("silicon", {"cpu": cpu, "gpu": cpu | {
        "energy_hartree": -7.9 + 2.1e-6}})["device"]["passed"]


def test_a_result_computed_with_other_settings_is_reported_as_a_failure(tmp_path):
    case = case_named("a0/silicon/direct")
    write_result(case, tmp_path, {}, key="sha256:" + "0" * 64)
    assert "run the case again" in read_case_result(case, tmp_path)["problem"]


def test_the_report_counts_the_cases_and_shows_a_failed_one_with_its_reason(tmp_path):
    write_result(case_named("a0/silicon/direct"), tmp_path,
                 {"energy_hartree": -7.9, "direct_energy_hartree": -7.9 + 5e-9})
    failed = case_named("a0/urea/gpu")
    write_result(failed, tmp_path, {}, status="failed", problem="OutOfMemoryError: 8 GB")
    results = collect(tmp_path)
    text = render(results)
    assert f"1 of {len(all_cases())} cases of the full profile have completed, 1 failed" in text
    assert "- a0/urea/gpu: OutOfMemoryError: 8 GB" in text
    assert "| silicon | 5.0e-09 | pass |" in text


def test_an_unknown_case_stops_the_command_before_anything_runs(tmp_path, capsys):
    assert main(["run", "a0/silicon/nothing", "--results", str(tmp_path)]) == 2
    assert "no such case: a0/silicon/nothing" in capsys.readouterr().err


def test_the_list_command_prints_the_cases_of_a_prefix(capsys):
    assert main(["list", "a0/silicon/"]) == 0
    assert capsys.readouterr().out.split() == [
        f"a0/silicon/{x}" for x in ("kmesh-25", "kmesh-40", "direct", "differences", "cpu", "gpu")]


def test_the_estimate_command_sizes_every_case_without_an_engine(capsys):
    assert main(["estimate"]) == 0
    rows = [json.loads(line) for line in capsys.readouterr().out.splitlines()]
    assert [r["case"] for r in rows] == [c.id for c in all_cases()]
    silicon = rows[0]
    assert (silicon["pw_mesh"], silicon["kpoints"]) == ([27, 27, 27], 343)


# Tier A1 ------------------------------------------------------------------------------------------

EOS = EquationOfState(volume=20.0, bulk_modulus=100 / 160.2176634, bulk_derivative=4.5)


def test_the_birch_murnaghan_fit_recovers_the_parameters_of_a_made_up_curve():
    volumes = [20.0 * r for r in tier_a1.RATIOS]
    found = fit(volumes, EOS.energy(volumes) - 215.3)
    assert found.volume == pytest.approx(20.0, rel=1e-8)
    assert found.bulk_modulus * 160.2176634 == pytest.approx(100, rel=1e-6)
    assert found.bulk_derivative == pytest.approx(4.5, rel=1e-5)


def test_energies_without_a_minimum_among_the_volumes_are_refused():
    with pytest.raises(ValueError, match="no minimum"):
        fit([22, 23, 24, 25, 26, 27, 28], EOS.energy([22, 23, 24, 25, 26, 27, 28]))


def test_epsilon_and_nu_are_zero_for_identical_curves():
    assert (epsilon(EOS, EOS), nu(EOS, EOS)) == (0, 0)


def test_nu_of_a_one_percent_larger_volume_is_about_one():
    assert nu(EquationOfState(20.2, EOS.bulk_modulus, 4.5), EOS) == pytest.approx(0.995, abs=1e-3)


def test_the_cells_of_tier_a1_hold_the_atoms_and_the_volume_of_the_reference():
    for crystal in tier_a1.load_crystals():
        cell = from_volume(crystal["id"], crystal["prototype"], crystal["elements"],
                           crystal["volume"])
        assert len(cell.elements) == crystal["atoms"], crystal["id"]
        assert cell.volume_angstrom3 == pytest.approx(crystal["volume"], rel=1e-9)


def eos_points(crystal: dict, curve: EquationOfState, gap: float = 5.0) -> dict:
    return {r: {"volume_angstrom3": crystal["volume"] * r, "band_edges": {"gap_ev": gap},
                "energy_hartree": float(curve.energy(crystal["volume"] * r)) / HARTREE_TO_EV - 74}
            for r in tier_a1.RATIOS}


def test_a_volume_two_percent_off_the_all_electron_one_fails_and_one_percent_off_passes():
    [mgo] = [c for c in tier_a1.load_crystals() if c["id"] == "MgO"]

    def scored(error):
        return tier_a1.score(mgo, eos_points(mgo, EquationOfState(
            mgo["volume"] * (1 + error), mgo["bulk_modulus"], mgo["bulk_derivative"])))
    assert scored(0.01)["volume_percent"] == pytest.approx(1.0, abs=1e-3)
    assert scored(0.01)["passed"] and not scored(0.02)["passed"]


def test_a_crystal_without_a_pbe_gap_is_left_out_of_tier_a1():
    [ge] = [c for c in tier_a1.load_crystals() if c["id"] == "Ge-diamond"]
    row = tier_a1.score(ge, eos_points(ge, EOS, gap=0.05))
    assert row["excluded"] == "its PBE gap is 0.05 eV, below 0.1 eV"


# Tier B -------------------------------------------------------------------------------------------

def test_the_band_gap_solids_are_main_group_cells_of_at_most_20_atoms():
    main_group = set("H He Li Be B C N O F Ne Na Mg Al Si P S Cl Ar K Ca Ga Ge As Se Br "
                     "Kr".split())
    for case in tier_b.cases():
        assert set(case.structure.elements) <= main_group and len(case.structure.elements) <= 20


def test_the_band_gap_errors_stand_beside_the_papers_for_the_same_solids():
    found = tier_b.section({"b/Si/pbe": {"gap_ev": 0.60}, "b/C/pbe": {"gap_ev": 4.2}})
    assert [r["solid"] for r in found["rows"]] == ["C", "Si"]
    # Measured 1.17 and 5.5 eV; the paper's PBE gaps are 0.6187 and 4.1509 eV.
    assert found["statistics"]["PBE"]["mean"] == pytest.approx(-0.935)
    assert found["statistics"]["PBE, the paper"]["mean"] == pytest.approx(-0.9502)
    assert found["statistics"]["HSE06"] is None


# Tier C -------------------------------------------------------------------------------------------

def test_the_lattice_energy_is_the_crystal_per_molecule_minus_the_molecule():
    assert tier_c.lattice_energy_kj_mol(-100.0, 4, -24.98) == pytest.approx(-52.51, abs=0.005)


def test_a_lattice_constant_that_is_too_long_has_a_positive_error():
    assert tier_c.relative_error_percent(4.255, 4.188) == pytest.approx(1.5998, abs=1e-4)
    assert tier_c.lattice_constant(4.188**3 / 4) == pytest.approx(4.188)


def test_a_relaxed_molecular_crystal_is_compared_with_the_papers_energy_and_volume():
    # Dolgonos, Hoja and Boese 2019: urea has 102.1 kJ/mol (Table 5) and 140.8 cubic angstrom
    # (Table 2). The measured cell, 145.1, is where the relaxation starts.
    row, = tier_c.section({
        "c-x23/urea": {"energy_hartree": -100.0, "volume_angstrom3": 143.616,
                       "start_volume_angstrom3": 145.1},
        "c-x23-molecule/urea": {"energy_hartree": -49.96}})["x23"]
    assert row["reference_kj_mol"] == pytest.approx(-102.1, abs=0.001)
    assert row["reference_volume"] == 140.8
    assert row["volume_percent"] == pytest.approx(2.0)


def test_the_first_urea_molecule_is_whole_and_keeps_its_bonds_in_a_box():
    elements, xyz = first_molecule(case_named("a0/urea/kmesh-25").structure, 2, "CH4N2O")
    assert sorted(elements) == ["C", "H", "H", "H", "H", "N", "N", "O"]
    box = in_box("urea", elements, xyz, gap=20.0, smallest=0.0)
    placed = np.array(box.coordinates_angstrom)
    c, o = elements.index("C"), elements.index("O")
    assert np.linalg.norm(placed[c] - placed[o]) == pytest.approx(0.2684 * 4.686, abs=1e-6)
    assert placed.min() > 9.9 and box.lattice_parameters().a_angstrom > 20


def test_a_cell_that_does_not_split_into_that_many_molecules_is_refused():
    with pytest.raises(ValueError, match="8 atoms, but the cell holds 16 atoms in 4 molecules"):
        first_molecule(case_named("a0/urea/kmesh-25").structure, 4, "CH4N2O")


def test_a_structure_without_its_hydrogen_atoms_is_refused():
    with pytest.raises(ValueError, match="holds CH4N2O and not C2H6O"):
        first_molecule(case_named("a0/urea/kmesh-25").structure, 2, "C2H6O")


def test_the_device_of_a_run_does_not_make_its_result_stale():
    case = case_named("c-lattice/Si/pbe")
    assert case.on("gpu").key == case.key and case.on("gpu").device == "gpu"
    assert case_named("a0/silicon/cpu").on("gpu").device == "cpu"


def test_a_group_name_selects_its_cases_and_not_those_of_a_longer_name(capsys):
    assert main(["list", "c-lattice/C/"]) == 0
    assert capsys.readouterr().out.split() == [f"c-lattice/C/{m}" for m in tier_c.METHODS]


def test_every_tier_renders_before_anything_has_run(tmp_path):
    text = render(collect(tmp_path))
    assert [line for line in text.splitlines() if line.startswith("## ")] == [
        "## Tier A0: the workbench against itself and against PySCF",
        "## Tier A1: PBE equations of state against all-electron codes",
        "## Tier B: band gaps against experiment",
        "## Tier C: relaxed structures against experiment"]
