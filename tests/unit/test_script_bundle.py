import json
from datetime import UTC, datetime

import pytest

from qchem_workbench.core.bundle import (
    BUNDLE_FILE,
    OUTPUT_DIR,
    EngineImage,
    JobBundle,
    write_bundle_files,
)
from qchem_workbench.core.calculation import CalculationRequest, Task, resolve
from qchem_workbench.core.gpu import job_wants_gpu
from qchem_workbench.core.script import ScriptRequest, resolve_script
from qchem_workbench.jobs.model import JobSpec

NOW = datetime(2026, 11, 23, 12, 0, 0, tzinfo=UTC)
IMAGE = EngineImage(reference="qcw-engine:test", digest="sha256:" + "f" * 64)
CALC = resolve(CalculationRequest(task=Task.SINGLE_POINT, method="hf", basis="def2-svp",
                                  device="cpu"))
SCRIPT = resolve_script(ScriptRequest(file="run.py", inputs=["a.csv"], device="gpu"),
                        "print(1)\n", {"a.csv": b"x"})


def _bundle(molecule=None, **fields) -> JobBundle:
    return JobBundle(job_id="j", created_at=NOW, molecule=molecule, calculation=None,
                     script=SCRIPT, image=IMAGE, **fields)


def test_a_script_bundle_writes_its_script_inputs_and_structure(water):
    files = _bundle(water).files({"a.csv": b"x"})
    assert sorted(files) == ["inputs/a.csv", "script/run.py", "structure/structure.json",
                             "structure/structure.xyz"]
    assert (files["script/run.py"], files["inputs/a.csv"]) == (b"print(1)\n", b"x")


def test_the_structure_json_holds_the_elements_coordinates_charge_multiplicity_and_name(water):
    data = json.loads(_bundle(water).files({"a.csv": b"x"})["structure/structure.json"])
    assert (sorted(data), data["elements"], data["charge"], data["multiplicity"],
            data["name"]) == (["charge", "coordinates_angstrom", "elements", "multiplicity",
                               "name"], ["O", "H", "H"], 0, 1, "water")


def test_the_structure_xyz_names_the_molecule_and_its_charge_on_its_comment_line(water):
    xyz = _bundle(water).files({"a.csv": b"x"})["structure/structure.xyz"].decode()
    assert xyz.splitlines()[:2] == ["3", "water charge=0 multiplicity=1"]


def test_a_script_bundle_without_a_molecule_has_no_structure_folder():
    assert sorted(_bundle().files({"a.csv": b"x"})) == ["inputs/a.csv", "script/run.py"]


def test_a_calculation_bundle_has_no_extra_files(water):
    bundle = JobBundle(job_id="j", created_at=NOW, molecule=water, calculation=CALC, image=IMAGE)
    assert bundle.files({}) == {}


def test_an_input_whose_bytes_differ_from_the_recorded_hash_is_refused():
    with pytest.raises(ValueError, match="a.csv"):
        _bundle().files({"a.csv": b"changed"})


def test_a_missing_input_is_refused():
    with pytest.raises(ValueError, match="a.csv"):
        _bundle().files({})


def test_a_bundle_needs_a_calculation_or_a_script_and_not_both(water):
    with pytest.raises(ValueError, match="calculation or a script"):
        JobBundle(job_id="j", created_at=NOW, molecule=water, calculation=CALC, script=SCRIPT,
                  image=IMAGE)
    with pytest.raises(ValueError, match="calculation or a script"):
        JobBundle(job_id="j", created_at=NOW, molecule=water, calculation=None, image=IMAGE)


def test_a_calculation_bundle_needs_a_molecule():
    with pytest.raises(ValueError, match="molecule"):
        JobBundle(job_id="j", created_at=NOW, molecule=None, calculation=CALC, image=IMAGE)


def test_a_calculation_bundle_json_has_no_script_key(water):
    bundle = JobBundle(job_id="j", created_at=NOW, molecule=water, calculation=CALC, image=IMAGE)
    assert "script" not in json.loads(bundle.model_dump_json())


def test_a_script_bundle_reads_back_with_its_script(tmp_path):
    _bundle().write(tmp_path / "b")
    assert JobBundle.read(tmp_path / "b").script == SCRIPT


def test_a_gpu_script_wants_the_gpu_and_a_cpu_script_does_not():
    cpu = SCRIPT.model_copy(update={"device": "cpu"})
    assert (job_wants_gpu(None, SCRIPT), job_wants_gpu(None, cpu)) == (True, False)


def test_a_calculation_wants_the_gpu_by_the_calculation_rule():
    gpu = resolve(CalculationRequest(task=Task.SINGLE_POINT, method="hf", basis="def2-svp",
                                     device="gpu"))
    assert (job_wants_gpu(CALC, None), job_wants_gpu(gpu, None)) == (False, True)


def test_write_bundle_files_never_replaces_a_file_with_other_bytes(tmp_path):
    write_bundle_files(tmp_path, {"script/run.py": b"a"})
    with pytest.raises(FileExistsError):
        write_bundle_files(tmp_path, {"script/run.py": b"b"})


def test_write_bundle_files_accepts_the_same_bytes_again(tmp_path):
    write_bundle_files(tmp_path, {"script/run.py": b"a"})
    write_bundle_files(tmp_path, {"script/run.py": b"a"})
    assert (tmp_path / "script" / "run.py").read_bytes() == b"a"


@pytest.mark.parametrize("name", ["../x.py", "script/../../x.py", "/abs.py", "a\\b.py"])
def test_write_bundle_files_refuses_a_path_outside_the_bundle(tmp_path, name):
    with pytest.raises(ValueError):
        write_bundle_files(tmp_path / "b", {name: b"a"})


# The job record and the job folder -----------------------------------------------------------

def test_a_preset_job_record_has_no_script_or_approval_skipped_key(job_spec):
    data = json.loads(job_spec().model_dump_json())
    assert ("script" in data, "approval_skipped" in data) == (False, False)


def test_a_job_record_needs_a_calculation_or_a_script_and_not_both(job_spec):
    with pytest.raises(ValueError, match="calculation or a script"):
        job_spec(script=SCRIPT)
    with pytest.raises(ValueError, match="calculation or a script"):
        job_spec(calculation=None)


def test_a_script_job_record_may_have_no_molecule_and_has_the_kind_script(job_spec):
    spec = JobSpec.model_validate({**job_spec().model_dump(), "molecule": None,
                                   "calculation": None, "script": SCRIPT})
    assert (spec.kind, job_spec().kind) == ("script", "calculation")


def test_a_script_jobs_inputs_are_saved_once_and_read_back_by_hash(manager_env):
    job = manager_env.submit_script("run.py", "print(1)\n", inputs={"a.csv": b"x"})
    assert manager_env.storage.script_inputs(job.spec.job_id) == {"a.csv": b"x"}


def test_a_changed_input_in_the_job_folder_is_refused_when_read(manager_env):
    job = manager_env.submit_script("run.py", "print(1)\n", inputs={"a.csv": b"x"})
    (manager_env.storage.job_path(job.spec.job_id) / "script-inputs" / "a.csv").write_bytes(b"y")
    with pytest.raises(ValueError, match="a.csv"):
        manager_env.storage.script_inputs(job.spec.job_id)


def test_a_preset_job_folder_has_no_script_inputs_folder(manager_env):
    manager = manager_env.manager()
    job = manager.submit(manager_env.request())[0]
    path = manager_env.storage.job_path(job.spec.job_id)
    assert (sorted(p.name for p in path.iterdir()),
            manager_env.storage.script_inputs(job.spec.job_id)) == (
        ["events.jsonl", "job.json"], {})


def test_a_script_submission_without_a_molecule_makes_one_job_and_no_set(manager_env):
    views = manager_env.manager().submit(manager_env.script_request("run.py", "print(1)\n"))
    assert ([v.spec.molecule for v in views], views[0].spec.set_id) == ([None], None)


def test_a_started_script_job_has_its_script_inputs_structure_and_output_folder_in_its_bundle(
        manager_env):
    manager = manager_env.manager()
    job = manager.submit(manager_env.script_request(
        "run.py", "print(1)\n", inputs={"a.csv": b"x"}, molecules=[manager_env.water]))[0]
    manager_env.tick(manager)
    bundle_dir = manager_env.storage.bundle_dir(job.spec.job_id)
    assert (sorted(p.relative_to(bundle_dir).as_posix() for p in bundle_dir.rglob("*")
                   if p.is_file()),
            (bundle_dir / OUTPUT_DIR).is_dir(),
            JobBundle.read(bundle_dir).script.name) == (
        [BUNDLE_FILE, "inputs/a.csv", "script/run.py", "structure/structure.json",
         "structure/structure.xyz"], True, "run.py")


def test_a_started_preset_job_has_only_its_bundle_file(manager_env):
    manager = manager_env.manager()
    job = manager.submit(manager_env.request())[0]
    manager_env.tick(manager)
    bundle_dir = manager_env.storage.bundle_dir(job.spec.job_id)
    assert [p.name for p in bundle_dir.iterdir()] == [BUNDLE_FILE]


def test_a_script_job_whose_input_changed_fails_to_start(manager_env):
    manager = manager_env.manager()
    job = manager.submit(manager_env.script_request("run.py", "print(1)\n",
                                                    inputs={"a.csv": b"x"}))[0]
    (manager_env.storage.job_path(job.spec.job_id) / "script-inputs" / "a.csv").write_bytes(b"y")
    manager_env.tick(manager)
    status = manager_env.storage.status(job.spec.job_id)
    assert (status.state, status.failure.reason, "a.csv" in status.failure.message) == (
        "failed", "submission_failed", True)


def test_a_script_job_records_the_custom_script_note_at_submission(manager_env):
    from qchem_workbench.core.validation_status import custom_script_capabilities
    job = manager_env.submit_script("run.py", "print(1)\n")
    spec = job.spec
    assert spec.unvalidated == custom_script_capabilities()
    assert spec.unvalidated[0].note.endswith("Please check your work.")


def test_the_structure_file_of_an_ion_carries_its_charge_and_multiplicity_on_its_comment_line():
    from qchem_workbench.core.bundle import structure_files
    from qchem_workbench.core.molecule import Molecule
    ion = Molecule(name="hydroxide", elements=("O", "H"),
                   coordinates_angstrom=((0.0, 0.0, 0.0), (0.0, 0.0, 0.97)), charge=-1,
                   multiplicity=1)
    xyz = structure_files(ion)["structure.xyz"].decode()
    assert xyz.splitlines()[1] == "hydroxide charge=-1 multiplicity=1"
