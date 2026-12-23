"""The crystal tiers without an engine: their cases, result files, scoring and report."""

import json

import numpy as np
import pytest

from qchem_workbench.validation.crystals import tier_a0
from qchem_workbench.validation.crystals.__main__ import main
from qchem_workbench.validation.crystals.cases import RESULT_SCHEMA, read_case_result
from qchem_workbench.validation.crystals.report import collect, render
from qchem_workbench.validation.crystals.structures import from_prototype, scaled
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
    assert f"1 of {len(all_cases())} cases have completed, 1 failed" in text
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
    assert main(["estimate", ""]) == 0
    rows = [json.loads(line) for line in capsys.readouterr().out.splitlines()]
    assert [r["case"] for r in rows] == [c.id for c in all_cases()]
    silicon = rows[0]
    assert (silicon["pw_mesh"], silicon["kpoints"]) == ([41, 41, 41], 343)
    assert silicon["scf_minutes_on_8_threads"] == 8.4
