from qchem_workbench.core.calculation import CalculationRequest, Task, resolve
from qchem_workbench.core.result import Failure
from qchem_workbench.jobs.manager import NewJob, SubmissionRequest
from qchem_workbench.jobs.model import JobState
from qchem_workbench.jobs.references import REFERENCE_PROJECT_NAME, reference_project_id


def nmr_request(env, **nmr):
    calc = resolve(CalculationRequest(task=Task.OPT, method="hf", basis="def2-svp",
                                      device="cpu", nmr=nmr))
    return SubmissionRequest(project_id=env.project_id, calculation=calc,
                             molecules=(NewJob(name="water", molecule=env.water),), route="cli")


def manager_for(env, tmp_path):
    from qchem_workbench.jobs.manager import JobManager
    from qchem_workbench.jobs.targets import TargetConfig

    return JobManager(env.storage, {"local": env.executor},
                      {"local": TargetConfig(name="local")}, clock=env.clock,
                      reference_folder=lambda: tmp_path / "references")


def references(env):
    project_id = reference_project_id(env.storage)
    if project_id is None:
        return []
    return env.storage.jobs(project_id=project_id)


def test_the_first_nmr_job_at_a_level_submits_one_tms_reference_job(manager_env, tmp_path):
    manager = manager_for(manager_env, tmp_path)
    [job] = manager.submit(nmr_request(manager_env))
    [(spec, _)] = references(manager_env)
    assert spec.molecule.formula == "C4H12Si" and spec.calculation.task == Task.OPT
    assert (spec.calculation.value("method"), spec.calculation.value("basis"),
            spec.calculation.nmr["basis"].value) == ("hf", "def2-svp", "pcsseg-2")
    assert spec.name == "TMS reference, B3LYP/pcSseg-2 at HF/def2-SVP structures"
    assert job.spec.depends_on == ()


def test_the_references_project_is_named_and_created_in_the_reference_folder(
    manager_env, tmp_path,
):
    manager_for(manager_env, tmp_path).submit(nmr_request(manager_env))
    info = manager_env.storage.find_project(REFERENCE_PROJECT_NAME)
    assert info.path == (tmp_path / "references").resolve()


def test_a_second_nmr_job_at_the_same_level_reuses_the_pending_reference(manager_env, tmp_path):
    manager = manager_for(manager_env, tmp_path)
    manager.submit(nmr_request(manager_env))
    manager.submit(nmr_request(manager_env))
    assert len(references(manager_env)) == 1


def test_a_job_at_another_nmr_basis_gets_its_own_reference(manager_env, tmp_path):
    manager = manager_for(manager_env, tmp_path)
    manager.submit(nmr_request(manager_env))
    manager.submit(nmr_request(manager_env, basis="pcsseg-1"))
    assert len(references(manager_env)) == 2


def test_a_failed_reference_is_replaced_by_the_next_submission_at_its_level(
    manager_env, tmp_path, completed_result,
):
    manager = manager_for(manager_env, tmp_path)
    [job] = manager.submit(nmr_request(manager_env))
    manager.cancel(job.spec.job_id, route="cli")  # the local target runs one job at a time
    [(spec, _)] = references(manager_env)
    manager_env.tick(manager)
    failed = completed_result.model_copy(update={
        "job_id": spec.job_id, "status": "failed", "vibrations": None,
        "thermochemistry": None, "failure": Failure(reason="scf_not_converged", message="no")})
    manager_env.executor.finish(spec.job_id, failed)
    manager_env.tick(manager)
    manager.submit(nmr_request(manager_env))
    states = [(st.state, st.outcome) for _, st in references(manager_env)]
    assert states[0] == (JobState.FINISHED, "failed") and len(states) == 2


def test_a_job_without_an_nmr_step_submits_no_reference(manager_env, tmp_path):
    manager_for(manager_env, tmp_path).submit(manager_env.request(1))
    assert references(manager_env) == []
