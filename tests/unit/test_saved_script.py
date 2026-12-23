"""A finished job saved as a plain PySCF script (saved_script/): literal scripts for small jobs,
the checks every script passes, and the jobs the workbench refuses to save. The engine tests in
tests/engine/test_engine_saved_script.py compare each script's numbers with its job's."""

import ast
from pathlib import Path

import pytest
from conftest import make_provenance

from qchem_workbench.core.calculation import Task
from qchem_workbench.core.methods import METHODS
from qchem_workbench.core.molecule import Molecule
from qchem_workbench.core.result import STUB_ENGINE_KEY, EnginePatch, Failure, Result
from qchem_workbench.core.script import ScriptRequest, resolve_script
from qchem_workbench.saved_script import ScriptRefused, save_as_script

FIXTURES = Path(__file__).parents[1] / "fixtures" / "saved-scripts"
HYDROGEN_IODIDE = Molecule.from_xyz("2\nHI\nH 0 0 0\nI 0 0 1.609\n")


def job(molecule, task=Task.SINGLE_POINT, *, provenance=None, **request) -> Result:
    """The completed result of a job on `molecule`. `request` holds the job's settings, and
    `provenance` replaces fields of the result's provenance."""
    device = "gpu" if request.get("device") == "gpu" else "cpu"
    record = make_provenance(molecule, task=task, **{**request, "device": device})
    record = record.model_copy(update={"device": device, "ecp": {}, **(provenance or {})})
    return Result(result_id="11111111-1111-4111-8111-111111111111",
                  job_id="22222222-2222-4222-8222-222222222222", status="completed",
                  energy_hartree=-76.0, final_molecule=molecule, scf_converged=True,
                  provenance=record)


def saved(molecule, *args, name="water", **kwargs) -> str:
    script = save_as_script(name, molecule, job(molecule, *args, **kwargs))
    ast.parse(script.text)
    request = ScriptRequest(file=script.file_name, device=script.device)
    assert resolve_script(request, script.text, {}).text == script.text
    return script.text


def expected(name: str) -> str:
    return (FIXTURES / f"{name}.txt").read_text(encoding="utf-8")


KRYLOV = EnginePatch(name="pyscf-krylov-per-rhs-lindep", sha256="b" * 64, source_commit="c",
                     libxc_commit=None)
GCP = EnginePatch(name="gpu4pyscf-3c-gcp", sha256="d" * 64, source_commit="e", libxc_commit=None)

# The literal scripts in tests/fixtures/saved-scripts, by file name.


def test_a_hartree_fock_single_point_gives_this_script(water):
    assert saved(water, method="hf", basis="def2-svp") == expected("hf-single-point")


def test_a_single_point_with_iodine_names_its_core_potential(water):
    assert saved(HYDROGEN_IODIDE, name="HI", provenance={"ecp": {"I": "def2-tzvp"}},
                 method="b3lyp-d3bj") == expected("b3lyp-iodine-single-point")


def test_a_gpu_optimisation_gives_this_script(water):
    assert saved(water, Task.OPT, method="r2scan-3c", device="gpu",
                 provenance={"gpu_mode": "synchronous", "engine_patches": (GCP, KRYLOV)}
                 ) == expected("r2scan-3c-gpu-optimisation")


# What every script holds ---------------------------------------------------------------------

@pytest.mark.parametrize("method", list(METHODS))
@pytest.mark.parametrize("task", [Task.SINGLE_POINT, Task.OPT])
@pytest.mark.parametrize("device", ["cpu", "gpu"])
def test_every_script_parses_passes_the_script_job_checks_and_imports_no_workbench(
        water, method, task, device):
    text = saved(water, task, method=method, device=device)
    modules = {n.module if isinstance(n, ast.ImportFrom) else n.names[0].name
               for n in ast.walk(ast.parse(text)) if isinstance(n, ast.Import | ast.ImportFrom)}
    allowed = {"numpy", "pyscf", "gpu4pyscf", "os"}
    assert {m.split(".")[0] for m in modules} <= allowed


def test_a_setting_says_whether_the_researcher_chose_it(water):
    text = saved(water, method="pbe0-d3bj", grid_level=5)
    assert "mf.grids.level = 5  # DFT integration grid, 0 to 9; set in the job" in text
    assert "mf.max_cycle = 100  # most SCF cycles; the workbench's default" in text


def test_the_script_keeps_every_digit_of_the_coordinates():
    molecule = Molecule(elements=("H", "H"), coordinates_angstrom=(
        (0.1 + 0.2, 1e-17, 0.0), (0.0, 0.0, 0.7412345678901234)))
    text = saved(molecule, method="hf")
    assert '("H", (0.30000000000000004, 1e-17, 0.0)),' in text
    assert '("H", (0.0, 0.0, 0.7412345678901234)),' in text


@pytest.mark.parametrize("name", [
    "x\nimport os", "x\r\nimport os", "x\u2028import os", "x\x0cimport os", '"""\nimport os'])
def test_a_job_name_never_becomes_code(water, name):
    tree = ast.parse(saved(water, method="hf", name=name))
    plain = ast.parse(saved(water, method="hf"))
    assert ast.dump(tree) == ast.dump(plain)


def test_the_script_leaves_out_the_target_the_actor_and_the_image(water):
    text = saved(water, method="hf", provenance={"target": "secret-host", "actor": "secret-actor"})
    assert "secret" not in text and "sha256" not in text and "qcw-engine" not in text


def test_the_file_name_comes_from_the_jobs_name(water):
    names = [save_as_script(n, water, job(water, method="hf")).file_name
             for n in ("water", "../a b/ü", "", "CON")]
    assert names == ["water-single-point.py", "a-b-single-point.py", "job-single-point.py",
                     "CON-single-point.py"]


# Jobs the workbench does not save ------------------------------------------------------------

def refusal(molecule, result) -> str:
    with pytest.raises(ScriptRefused) as caught:
        save_as_script("water", molecule, result)
    return str(caught.value)


def test_a_failed_job_is_refused(water):
    failed = job(water).model_copy(update={
        "status": "failed", "failure": Failure(reason="scf_not_converged", message="No.")})
    assert "did not complete" in refusal(water, failed)


def test_a_stand_in_result_is_refused(water):
    stub = job(water, provenance={"engine_versions": {STUB_ENGINE_KEY: "1"}})
    assert "no calculation ran" in refusal(water, stub)


def test_a_result_of_another_structure_is_refused(water):
    assert "is not the one its result names" in refusal(HYDROGEN_IODIDE, job(water))


def test_a_core_potential_plain_pyscf_cannot_load_by_name_is_refused():
    result = job(HYDROGEN_IODIDE, method="hf", basis="cc-pwcvtz-pp")
    assert "from basis-set-exchange itself" in refusal(HYDROGEN_IODIDE, result)


def test_a_result_that_does_not_record_its_core_potentials_is_refused():
    result = job(HYDROGEN_IODIDE, method="hf", provenance={"ecp": None})
    assert "does not say which effective core potentials" in refusal(HYDROGEN_IODIDE, result)


def test_a_setting_that_is_not_a_finite_number_is_refused(water):
    assert "inf" in refusal(water, job(water, method="hf", scf_conv_tol=float("inf")))
