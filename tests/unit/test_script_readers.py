"""Every reader of a job record handles a script job: the API's job and set views, the index,
the notices, the activity lines and the command line's job lines."""

import hashlib
from datetime import UTC, datetime

from conftest import script_request

from qchem_workbench.cli.activity import job_lines
from qchem_workbench.cli.job_cmds import job_line
from qchem_workbench.jobs.model import JobState

SCAN = "print(1)\n"
SCAN_SHA = hashlib.sha256(SCAN.encode()).hexdigest()
SINCE = datetime(2026, 11, 23, 0, 0, tzinfo=UTC)


def _submit(env, name="scan.py", **options):
    return env.ctx.manager.submit(script_request(env.project_id, name, SCAN, **options))


def test_a_script_job_is_shown_with_its_kind_and_script_and_no_calculation(api_env):
    job = _submit(api_env, inputs={"a.csv": b"x"}, device="gpu")[0]
    out = api_env.client.get(f"/api/v1/jobs/{job.spec.job_id}", headers=api_env.auth()).json()
    assert (out["kind"], out["script"], out["task"], out["method"], out["basis"],
            out["method_display"], out["provisional_defaults"]) == (
        "script", {"name": "scan.py", "sha256": SCAN_SHA, "device": "gpu", "inputs": ["a.csv"],
                   "time_limit_minutes": 1440}, None, None, None, None, ["time_limit_minutes"])


def test_a_calculation_job_is_shown_with_the_kind_calculation_and_no_script(api_env):
    job = api_env.submit()["jobs"][0]
    assert (job["kind"], job["script"], job["task"]) == ("calculation", None, "single-point")


def test_a_script_job_without_a_molecule_is_listed_with_the_other_jobs(api_env):
    _submit(api_env)
    api_env.submit()
    out = api_env.client.get("/api/v1/jobs", headers=api_env.auth()).json()
    assert sorted(j["kind"] for j in out["items"]) == ["calculation", "script"]


def test_the_index_rebuilt_from_the_folders_keeps_a_script_jobs_kind(manager_env):
    job = manager_env.submit_script("scan.py", SCAN)
    manager_env.clock.advance(seconds=1)
    manager_env.submit_script("other.py", SCAN)
    manager_env.manager().submit(manager_env.request())
    manager_env.storage.rebuild_index()
    found = manager_env.storage.jobs(kind="script")
    assert ([s.job_id for s, _ in found][:1], len(found),
            manager_env.storage.job_count(kind="calculation")) == ([job.spec.job_id], 2, 1)


def test_a_search_finds_a_script_job_by_its_script_name(manager_env):
    job = manager_env.submit_script("scan.py", SCAN, molecules=[manager_env.water])
    assert [s.job_id for s, _ in manager_env.storage.jobs(q="SCAN.PY")] == [job.spec.job_id]


def test_a_cancelled_script_job_without_a_molecule_sends_its_notice(manager_env):
    notices = []
    manager = manager_env.manager()
    manager.notice_listeners.append(notices.append)
    job = manager_env.submit_script("scan.py", SCAN, manager=manager)
    manager.cancel(job.spec.job_id, route="cli")
    assert (notices[-1].title, notices[-1].message) == (
        "Job cancelled: scan", "scan in project Test was cancelled.")


def test_a_script_that_finished_with_a_failure_is_announced_as_a_failed_script(manager_env):
    notices = []
    manager = manager_env.manager()
    manager.notice_listeners.append(notices.append)
    job = manager_env.submit_script("scan.py", SCAN, manager=manager)
    status = job.status.model_copy(update={"state": JobState.FINISHED, "outcome": "failed"})
    with manager._locked():
        manager._notify_ended(job.spec, status)
    assert (notices[-1].title, notices[-1].message) == (
        "Script failed: scan", "The script scan.py for scan in project Test failed; its result "
        "states the reason.")


def test_a_set_of_script_jobs_is_shown_with_the_kind_script(api_env, water):
    methane = water.model_copy(update={"name": "water-2"})
    set_id = _submit(api_env, molecules=[water, methane])[0].spec.set_id
    out = api_env.client.get(f"/api/v1/sets/{set_id}", headers=api_env.auth()).json()
    assert (out["kind"], [j["kind"] for j in out["jobs"]]) == ("script", ["script", "script"])


def test_a_set_of_script_jobs_has_no_energy_comparison(api_env, water):
    set_id = _submit(api_env, molecules=[water, water])[0].spec.set_id
    response = api_env.client.get(f"/api/v1/sets/{set_id}/comparison", headers=api_env.auth())
    assert (response.status_code, "script" in response.json()["detail"]) == (409, True)


def test_a_set_of_script_jobs_in_the_grouped_listing_has_no_calculations(api_env, water):
    _submit(api_env, molecules=[water, water])
    out = api_env.client.get("/api/v1/job-entries", headers=api_env.auth()).json()
    entry = out["items"][0]["set"]
    assert (entry["kind"], entry["calculations"], entry["job_count"]) == ("script", [], 2)


def test_a_set_of_calculations_in_the_grouped_listing_has_the_kind_calculation(api_env):
    api_env.submit(2)
    entry = api_env.client.get("/api/v1/job-entries", headers=api_env.auth()).json()["items"][0]
    assert (entry["set"]["kind"], len(entry["set"]["calculations"])) == ("calculation", 1)


def test_a_calculation_result_route_refuses_a_script_job(api_env):
    job = _submit(api_env)[0]
    response = api_env.client.get(f"/api/v1/jobs/{job.spec.job_id}/scale-factors",
                                  headers=api_env.auth())
    assert (response.status_code, "script" in response.json()["detail"]) == (409, True)


def test_running_a_script_job_again_is_refused_until_scripts_can_be_submitted(api_env):
    job = _submit(api_env)[0]
    response = api_env.client.post(f"/api/v1/jobs/{job.spec.job_id}/rerun", json={},
                                   headers=api_env.auth())
    assert (response.status_code, "script" in response.json()["detail"]) == (409, True)


def _script_job_dict(**fields) -> dict:
    job = {"job_id": "j1", "name": "scan", "kind": "script", "state": "queued",
           "task": None, "method": None, "basis": None, "uv_vis_display": None,
           "script": {"name": "scan.py", "sha256": SCAN_SHA, "device": "cpu", "inputs": [],
                      "time_limit_minutes": 1440},
           "target": "local", "outcome": None, "failure": None, "holds": [], "progress": None,
           "approval": "not_required", "created_at": "2026-11-23T12:00:00+00:00",
           "not_before": None, "late_start": None, "confirmed_current": True,
           "history": [{"state": "queued", "at": "2026-11-23T12:00:00+00:00"}]}
    job.update(fields)
    return job


def test_the_job_line_of_a_script_job_names_its_script():
    assert job_line(_script_job_dict()) == "j1  queued     scan  (script scan.py, target local)"


def test_the_job_line_of_a_failed_script_says_the_script_failed():
    line = job_line(_script_job_dict(state="finished", outcome="failed"))
    assert line.endswith("  script failed")


def test_the_activity_line_of_a_new_script_job_names_its_script():
    lines = job_lines(None, _script_job_dict(), since=SINCE, now=SINCE)
    assert lines[0].endswith("scan: submitted (script scan.py) to target local")


def test_the_activity_line_of_a_failed_script_says_the_script_failed():
    job = _script_job_dict(state="finished", outcome="failed", history=[
        {"state": "queued", "at": "2026-11-23T12:00:00+00:00"},
        {"state": "finished", "at": "2026-11-23T12:01:00+00:00"}])
    summary = {"status": "failed", "failure": {"reason": "script_error",
                                              "message": "Traceback\nValueError"}}
    lines = job_lines(_script_job_dict(), job, since=SINCE, now=SINCE, summary=summary)
    assert lines[-1].endswith("scan: the script failed: Traceback")
