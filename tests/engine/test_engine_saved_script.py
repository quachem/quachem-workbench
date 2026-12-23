"""A job saved as a plain PySCF script gives the job's numbers (saved_script/): each test runs a
job, saves it, runs the script as a script job and compares what the script prints with the
job's result.

The tolerances are the engine's own noise between two runs of one calculation: 1e-8 hartree for
an energy, and wider ones where a test says why."""

import re

import pytest

from qchem_workbench.core.bundle import OUTPUT_DIR, RESULT_FILE, SCRIPT_LOG
from qchem_workbench.core.molecule import Molecule
from qchem_workbench.core.result import read_result
from qchem_workbench.runner.run import run_bundle
from qchem_workbench.saved_script import save_as_script

from .conftest import write_bundle
from .test_engine_script import run_script

HARTREE = 1e-8
_LINE = re.compile(r"^([^:=]+): (-?\d+(?:\.\d+)?)(?: |$)")


def printed(directory) -> dict[str, list[float]]:
    """The numbers the script printed after "=== Results ===", by label, in order."""
    log = (directory / OUTPUT_DIR / SCRIPT_LOG).read_text(encoding="utf-8")
    values: dict[str, list[float]] = {}
    for line in log.split("=== Results ===")[1].splitlines():
        if match := _LINE.match(line):
            values.setdefault(match[1], []).append(float(match[2]))
    return values


def run_and_save(parent, molecule, **request):
    """The job's result, the numbers its saved script printed and the script job's folder."""
    directory = write_bundle(parent, molecule, **request)
    assert run_bundle(directory) == 0
    job = read_result(directory / OUTPUT_DIR / RESULT_FILE)
    script = save_as_script("job", molecule, job)
    code, folder, result = run_script(parent, script.text, device=script.device)
    assert code == 0, result.failure
    return job, printed(folder), folder


def assert_same_ground_state(job, values, energy=HARTREE, property_=2e-5):
    """`property_` is the tolerance of the dipole (debye) and the orbitals (hartree)."""
    dipole = sum(c * c for c in job.dipole_debye) ** 0.5
    assert values["Total energy"] == [pytest.approx(job.energy_hartree, abs=energy)]
    assert values["Dipole moment"] == [pytest.approx(dipole, abs=property_)]
    assert values["HOMO"] == [pytest.approx(job.orbitals.homo_hartree, abs=property_)]
    assert values["LUMO"] == [pytest.approx(job.orbitals.lumo_hartree, abs=property_)]


def assert_same_structure(job, folder, tolerance=1e-5):
    """The script's final structure against the job's, coordinate by coordinate, in angstrom."""
    text = (folder / OUTPUT_DIR / "files" / "final-structure.xyz").read_text(encoding="utf-8")
    found = Molecule.from_xyz(text)
    assert found.elements == job.final_molecule.elements
    for ours, theirs in zip(found.coordinates_angstrom, job.final_molecule.coordinates_angstrom,
                            strict=True):
        assert ours == pytest.approx(theirs, abs=tolerance)


SINGLE_POINTS = {
    "hf": dict(method="hf", basis="def2-svp"),
    "b3lyp-d3bj": dict(method="b3lyp-d3bj", basis="def2-svp"),
    "r2scan-3c": dict(method="r2scan-3c"),
    "wb97x-3c": dict(method="wb97x-3c"),
}


@pytest.mark.parametrize("method", SINGLE_POINTS)
def test_a_saved_single_point_gives_the_jobs_energy(tmp_path, water, method):
    job, values, _ = run_and_save(tmp_path, water, task="single-point", device="cpu",
                                  **SINGLE_POINTS[method])
    assert_same_ground_state(job, values)


@pytest.mark.parametrize("request_", [dict(method="b3lyp-d3bj", basis="def2-svp"),
                                      dict(method="r2scan-3c")],
                         ids=["b3lyp-d3bj", "r2scan-3c"])
def test_a_saved_single_point_uses_the_jobs_core_potential_for_iodine(tmp_path, request_):
    molecule = Molecule.from_xyz("2\nHI\nH 0 0 0\nI 0 0 1.609\n")
    job, values, _ = run_and_save(tmp_path, molecule, task="single-point", device="cpu",
                                  **request_)
    assert set(job.provenance.ecp) == {"I"}
    assert_same_ground_state(job, values)


def test_a_saved_single_point_of_an_ion_keeps_its_charge(tmp_path):
    hydroxide = Molecule.from_xyz("2\nOH-\nO 0 0 0\nH 0 0 0.97\n", charge=-1)
    job, values, _ = run_and_save(tmp_path, hydroxide, task="single-point", device="cpu",
                                  method="hf", basis="def2-svp")
    assert_same_ground_state(job, values)


@pytest.mark.parametrize("request_", [dict(method="b3lyp-d3bj", basis="def2-svp"),
                                      dict(method="r2scan-3c")],
                         ids=["b3lyp-d3bj", "r2scan-3c"])
def test_a_saved_optimisation_ends_at_the_jobs_structure_and_energy(tmp_path, water, request_):
    job, values, folder = run_and_save(tmp_path, water, task="opt", device="cpu", **request_)
    assert_same_ground_state(job, values, energy=1e-7, property_=1e-4)
    assert_same_structure(job, folder)


@pytest.mark.gpu
@pytest.mark.parametrize("method", ["b3lyp-d3bj", "r2scan-3c"])
def test_a_saved_gpu_optimisation_ends_at_the_jobs_structure_and_energy(tmp_path, water, method):
    # Two GPU runs of one optimisation differ by more than two CPU runs, so the structure is
    # compared to 1e-4 angstrom and the energy to 1e-6 hartree.
    job, values, folder = run_and_save(tmp_path, water, task="opt", device="gpu",
                                       **SINGLE_POINTS[method])
    assert job.provenance.device == "gpu"
    assert_same_ground_state(job, values, energy=1e-6, property_=1e-3)
    assert_same_structure(job, folder, tolerance=1e-4)
