"""Live progress through the API: the progress object of JobOut and the "progress" event."""

import json
from datetime import UTC, datetime

from qchem_workbench.core.bundle import OUTPUT_DIR
from qchem_workbench.core.progress import PROGRESS_FILE, OptimisationThresholds, ProgressRecord

AT = datetime(2026, 11, 23, 12, 0, 5, tzinfo=UTC)
THRESHOLDS = OptimisationThresholds(
    energy_hartree=1e-6, rms_gradient_hartree_per_bohr=3e-4,
    max_gradient_hartree_per_bohr=4.5e-4, rms_displacement_angstrom=1.2e-3,
    max_displacement_angstrom=1.8e-3)
STEP_12 = ProgressRecord(at=AT, stage="optimisation", step=12, energy_hartree=-154.07312,
                         energy_change_hartree=-2.1e-5, max_gradient_hartree_per_bohr=3.4e-4,
                         rms_gradient_hartree_per_bohr=1.9e-4, thresholds=THRESHOLDS)


def _running_job(env) -> str:
    job_id = env.submit(1)["jobs"][0]["job_id"]
    env.tick()
    env.tick()
    out = env.ctx.storage.bundle_dir(job_id) / OUTPUT_DIR
    out.mkdir(exist_ok=True)
    (out / PROGRESS_FILE).write_bytes((STEP_12.model_dump_json() + "\n").encode())
    env.tick()
    return job_id


def test_get_job_returns_the_latest_progress_of_a_running_job(api_env):
    job_id = _running_job(api_env)
    job = api_env.client.get(f"/api/v1/jobs/{job_id}", headers=api_env.auth()).json()
    assert job["state"] == "running"
    assert job["progress"] == {
        "stage": "optimisation", "step": 12, "energy_hartree": -154.07312,
        "energy_change_hartree": -2.1e-5, "max_gradient_hartree_per_bohr": 3.4e-4,
        "rms_gradient_hartree_per_bohr": 1.9e-4,
        "thresholds": {"energy_hartree": 1e-6, "rms_gradient_hartree_per_bohr": 3e-4,
                       "max_gradient_hartree_per_bohr": 4.5e-4,
                       "rms_displacement_angstrom": 1.2e-3,
                       "max_displacement_angstrom": 1.8e-3},
        "message": None, "at": "2026-11-23T12:00:05Z",
        "summary": "optimisation step 12: energy -154.0731 hartree, down 2.1e-5; "
                   "max gradient 3.4e-4",
        # The job is a single point, which plans no optimisation, so the stage has no number.
        # The service read the record at 12:00:16 on its clock, the time the stage is dated.
        "stage_index": None, "stage_count": 1, "stage_started_at": "2026-11-23T12:00:16Z",
        "job_started_at": "2026-11-23T12:00:11Z", "measured_at": "2026-11-23T12:00:16Z",
        "energies_hartree": [-154.07312]}


def test_a_queued_job_has_no_progress(api_env):
    job = api_env.submit(1)["jobs"][0]
    assert job["progress"] is None


def test_new_progress_is_sent_as_a_progress_event_with_the_job_id(api_env):
    job_id = _running_job(api_env)
    headers = {**api_env.auth(), "Last-Event-ID": "test:0"}
    published = api_env.ctx.bus._seq  # every event so far, replayed from the buffer
    with api_env.client.stream("GET", "/api/v1/events", params={"max_events": published},
                               headers=headers) as r:
        text = "".join(r.iter_text())
    messages = [m for m in text.split("\n\n") if m]
    progress = [json.loads(m.split("data: ", 1)[1]) for m in messages
                if m.split("\n")[1] == "event: progress"]
    assert [(p["job_id"], p["progress"]["step"]) for p in progress] == [(job_id, 12)]
    assert progress[0]["progress"]["summary"].startswith("optimisation step 12:")


def test_a_finished_jobs_event_and_job_carry_no_progress(api_env, completed_result):
    job_id = _running_job(api_env)
    api_env.executor.finish(job_id, completed_result)
    api_env.tick()
    job = api_env.client.get(f"/api/v1/jobs/{job_id}", headers=api_env.auth()).json()
    assert (job["state"], job["progress"]) == ("finished", None)


def test_a_running_script_job_shows_running_your_script_with_its_latest_message(api_env):
    from conftest import script_request

    job_id = api_env.ctx.manager.submit(
        script_request(api_env.project_id, "scan.py", "print(1)\n"))[0].spec.job_id
    api_env.tick()
    api_env.tick()
    out = api_env.ctx.storage.bundle_dir(job_id) / OUTPUT_DIR
    out.mkdir(exist_ok=True)
    record = ProgressRecord(at=AT, stage="script", message="conformer 3 of 10")
    (out / PROGRESS_FILE).write_bytes((record.model_dump_json() + "\n").encode())
    api_env.tick()
    progress = api_env.client.get(f"/api/v1/jobs/{job_id}", headers=api_env.auth()).json()[
        "progress"]
    assert (progress["stage"], progress["message"], progress["summary"],
            progress["stage_index"], progress["stage_count"]) == (
        "script", "conformer 3 of 10", "running your script: conformer 3 of 10", 1, 1)
