"""Behaviour of the HTTP API over the real job manager. The contract itself (routes, declared
errors, field limits, the published document) is checked in test_api_contract.py."""

import errno
import json
import threading
import time
from datetime import timedelta
from pathlib import Path

import pytest

from qchem_workbench.service.audit import read_changes


def _post_input(env, text, **fields):
    return env.client.post("/api/v1/submissions",
                           json={"project": env.project_id, "input_toml": text, **fields},
                           headers=env.auth())


def test_health_answers_without_a_credential(api_env):
    from qchem_workbench import __version__

    assert api_env.client.get("/api/v1/health").json() == {
        "status": "ok", "version": __version__, "instance": api_env.ctx.info.instance,
        "proof": None}
    assert len(api_env.ctx.info.instance) == 32  # 16 random bytes in hex


def test_health_with_a_nonce_proves_the_token_without_revealing_it(api_env):
    import hashlib
    import hmac

    nonce = "0123456789abcdef" * 2
    body = api_env.client.get("/api/v1/health", params={"nonce": nonce}).json()
    token, instance = api_env.ctx.credentials.token, api_env.ctx.info.instance
    message = (nonce + "\n" + instance + "\n" + "8765").encode()
    assert body["proof"] == hmac.new(token.encode(), message, hashlib.sha256).hexdigest()
    assert token not in str(body)


def test_health_refuses_a_nonce_that_is_not_32_to_128_hex_digits(api_env):
    for nonce in ("abc", "g" * 32, "a" * 129):
        assert api_env.client.get("/api/v1/health",
                                  params={"nonce": nonce}).status_code == 422, nonce


def test_every_other_route_needs_a_credential(api_env):
    assert api_env.client.get("/api/v1/jobs").status_code == 401


# Projects -----------------------------------------------------------------------------------

def test_creating_a_project_records_the_command_line_route_and_actor(api_env, tmp_path):
    r = api_env.client.post("/api/v1/projects", json={"name": "Tautomers",
                                                       "path": str(tmp_path / "taut")},
                            headers=api_env.auth("agent-1"))
    assert r.status_code == 201
    body = r.json()
    assert (body["name"], body["route"], body["actor"]) == ("Tautomers", "cli", "agent-1")
    assert (tmp_path / "taut" / "project.json").is_file()


def test_a_project_without_a_path_is_created_under_the_projects_root(api_env, tmp_path):
    api_env.ctx.settings.update(projects_root=str(tmp_path / "root"))
    r = api_env.client.post("/api/v1/projects", json={"name": "Keto Enol"},
                            headers=api_env.auth())
    assert Path(r.json()["path"]) == (tmp_path / "root" / "keto-enol").resolve()


def test_a_project_with_a_relative_path_is_refused_with_422(api_env):
    r = api_env.client.post("/api/v1/projects", json={"name": "Rel", "path": "rel/folder"},
                            headers=api_env.auth())
    assert r.status_code == 422 and "not an absolute path" in r.json()["detail"]


def test_a_second_project_with_the_same_name_is_refused_with_409(api_env, tmp_path):
    r = api_env.client.post("/api/v1/projects", json={"name": "test",
                                                       "path": str(tmp_path / "other")},
                            headers=api_env.auth())
    assert r.status_code == 409 and "already exists" in r.json()["detail"]


def test_a_project_folder_on_a_full_disk_is_refused_with_507(api_env, tmp_path, monkeypatch):
    def full(*args, **kwargs):
        raise OSError(errno.ENOSPC, "No space left on device")

    monkeypatch.setattr(api_env.ctx.storage, "create_project", full)
    r = api_env.client.post("/api/v1/projects", json={"name": "Big",
                                                       "path": str(tmp_path / "big")},
                            headers=api_env.auth())
    assert r.status_code == 507 and "is full" in r.json()["detail"]


def test_an_unreadable_project_list_is_a_500_that_names_the_file(api_env_factory):
    env = api_env_factory(raise_server_exceptions=False)
    env.ctx.storage.registry_path.write_text("not json", encoding="utf-8")
    r = env.client.get("/api/v1/projects", headers=env.auth())
    assert r.status_code == 500
    assert str(env.ctx.storage.registry_path) in r.json()["detail"]


# Submissions --------------------------------------------------------------------------------

def test_a_submission_creates_one_queued_job_per_molecule_from_the_sent_input(api_env):
    body = api_env.submit(2, actor="agent-1", set_name="pair")
    assert [j["state"] for j in body["jobs"]] == ["queued", "queued"]
    assert [j["name"] for j in body["jobs"]] == ["water-1", "water-2"]
    assert body["set_id"] is not None and body["approval_required"] is False
    assert body["jobs"][0]["route"] == "cli" and body["jobs"][0]["actor"] == "agent-1"
    assert body["jobs"][0]["provisional_defaults"]


def test_a_submission_with_an_unknown_basis_is_refused_with_422(api_env):
    text = ('[calculation]\ntask = "single-point"\nmethod = "b3lyp-d3bj"\n'
            'basis = "def2-svvp"\n[[molecule]]\nname = "h2"\nxyz = "H 0 0 0\\nH 0 0 0.74"\n')
    r = _post_input(api_env, text)
    assert r.status_code == 422
    assert "unknown basis set 'def2-svvp'" in r.json()["detail"]


def test_a_script_job_input_without_its_script_is_refused_with_422(api_env):
    r = _post_input(api_env, '[script]\nfile = "run.py"\n')
    assert r.status_code == 422 and "run.py was not sent" in r.json()["detail"]


def test_a_submission_whose_xyz_file_was_not_sent_is_refused_with_422(api_env, water_input):
    r = _post_input(api_env, water_input)
    assert r.status_code == 422 and "was not sent with the input" in r.json()["detail"]


def test_a_submitted_file_named_with_a_parent_folder_is_refused_with_422(api_env, water_input,
                                                                         water_xyz):
    text = water_input.replace('"water.xyz"', '"../water.xyz"')
    r = _post_input(api_env, text, files={"../water.xyz": water_xyz})
    assert r.status_code == 422 and "not a relative file path" in r.json()["detail"]


def test_a_dependency_id_that_names_a_folder_is_refused_with_422(api_env, water_input,
                                                                 water_xyz):
    r = _post_input(api_env, water_input, files={"water.xyz": water_xyz},
                    after=["../../elsewhere/jobs/x"])
    assert r.status_code == 422 and "after.0" in r.json()["detail"]


def test_a_submission_to_an_unknown_target_is_refused_with_404(api_env, water_input, water_xyz):
    r = _post_input(api_env, water_input, files={"water.xyz": water_xyz}, target="cluster")
    assert r.status_code == 404 and "no compute target named 'cluster'" in r.json()["detail"]


def test_a_start_time_without_a_time_zone_is_refused_with_422(api_env, water_input, water_xyz):
    r = _post_input(api_env, water_input, files={"water.xyz": water_xyz},
                    not_before="2026-11-25T20:00:00")
    assert r.status_code == 422 and "has no time zone" in r.json()["detail"]


def test_a_command_line_submission_above_the_limits_is_held_for_approval(api_env):
    from qchem_workbench.jobs.approval import ApprovalLimits

    api_env.ctx.settings.update(approval=ApprovalLimits(max_jobs_per_submission=1))
    body = api_env.submit(2)
    assert body["approval_required"] is True
    assert body["approval_reasons"] == ["2 jobs in one submission is above the limit of 1"]
    api_env.tick()
    job = api_env.client.get(f"/api/v1/jobs/{body['jobs'][0]['job_id']}",
                             headers=api_env.auth()).json()
    assert job["state"] == "queued" and job["holds"][0]["code"] == "awaiting_approval"


def _three_over_the_limit(api_env):
    from qchem_workbench.jobs.approval import ApprovalLimits

    api_env.ctx.settings.update(approval=ApprovalLimits(max_jobs_per_submission=2))
    return api_env.submit(3)["jobs"]


def test_each_job_of_a_submission_carries_the_submissions_reason_once_and_no_reason_of_its_own(
        api_env):
    jobs = _three_over_the_limit(api_env)
    assert {j["submission_id"] for j in jobs} == {jobs[0]["submission_id"]}
    assert [(j["approval_reasons"], j["submission_reasons"]) for j in jobs] == [
        ([], ["3 jobs in one submission is above the limit of 2"])] * 3


def test_approving_a_submission_approves_every_job_that_still_waits(api_env):
    jobs = _three_over_the_limit(api_env)
    r = api_env.browser().post(
        f"/api/v1/approvals/submissions/{jobs[0]['submission_id']}/approve")
    assert r.status_code == 200, r.text
    assert [j["approval"] for j in r.json()] == ["approved", "approved", "approved"]
    assert api_env.client.get("/api/v1/approvals", headers=api_env.auth()).json() == []


def _small_and_large(api_env):
    """A command-line submission of hydrogen (2 atoms) and water (3 atoms) with max_atoms = 2,
    so only water is above a limit."""
    from helpers import SMALL_AND_LARGE_INPUT

    from qchem_workbench.jobs.approval import ApprovalLimits

    api_env.ctx.settings.update(approval=ApprovalLimits(max_atoms=2))
    r = _post_input(api_env, SMALL_AND_LARGE_INPUT)
    assert r.status_code == 201, r.text
    return r.json()


def test_a_submission_of_a_small_and_a_large_molecule_holds_only_the_large_one(api_env):
    body = _small_and_large(api_env)
    hydrogen, water = body["jobs"]
    assert [(j["name"], j["approval"]) for j in body["jobs"]] == [
        ("hydrogen", "not_required"), ("water", "pending")]
    assert body["approval_required"] is True
    assert body["waiting_job_ids"] == [water["job_id"]]
    assert body["approval_reasons"] == ["a molecule with 3 atoms is above the limit of 2 atoms"]
    assert body["submission_id"] == hydrogen["submission_id"] == water["submission_id"]


def test_a_submission_over_the_job_count_holds_every_job_including_small_ones(api_env):
    from qchem_workbench.jobs.approval import ApprovalLimits

    api_env.ctx.settings.update(approval=ApprovalLimits(max_jobs_per_submission=1))
    body = api_env.submit(2)
    assert body["waiting_job_ids"] == [j["job_id"] for j in body["jobs"]]
    assert [j["approval"] for j in body["jobs"]] == ["pending", "pending"]


def test_a_submission_within_the_limits_lists_no_waiting_jobs(api_env):
    body = api_env.submit(2)
    assert (body["approval_required"], body["waiting_job_ids"], body["approval_reasons"]) == (
        False, [], [])


def test_cancelling_the_waiting_jobs_of_a_submission_cancels_only_the_job_that_waits(api_env):
    body = _small_and_large(api_env)
    hydrogen, water = body["jobs"]
    r = api_env.client.post(f"/api/v1/submissions/{body['submission_id']}/cancel-waiting",
                            headers=api_env.auth())
    assert r.status_code == 200, r.text
    assert [(j["name"], j["state"]) for j in r.json()] == [("water", "cancelled")]
    kept = api_env.client.get(f"/api/v1/jobs/{hydrogen['job_id']}", headers=api_env.auth()).json()
    assert (kept["state"], kept["approval"]) == ("queued", "not_required")


def test_cancelling_the_waiting_jobs_leaves_an_approved_job_queued(api_env):
    jobs = _three_over_the_limit(api_env)
    api_env.browser().post(f"/api/v1/approvals/{jobs[0]['job_id']}/approve")
    r = api_env.client.post(f"/api/v1/submissions/{jobs[0]['submission_id']}/cancel-waiting",
                            headers=api_env.auth())
    assert [j["job_id"] for j in r.json()] == [jobs[1]["job_id"], jobs[2]["job_id"]]
    first = api_env.client.get(f"/api/v1/jobs/{jobs[0]['job_id']}", headers=api_env.auth()).json()
    assert (first["state"], first["approval"]) == ("queued", "approved")


def test_cancelling_the_waiting_jobs_leaves_a_running_job_alone(api_env):
    body = _small_and_large(api_env)
    hydrogen = body["jobs"][0]
    api_env.tick()  # hydrogen needs no approval, so it starts
    r = api_env.client.post(f"/api/v1/submissions/{body['submission_id']}/cancel-waiting",
                            headers=api_env.auth())
    assert [j["name"] for j in r.json()] == ["water"]
    kept = api_env.client.get(f"/api/v1/jobs/{hydrogen['job_id']}", headers=api_env.auth()).json()
    assert kept["state"] in ("submitted", "running") and not kept["cancel_requested"]


def test_cancelling_the_waiting_jobs_when_none_waits_returns_an_empty_list(api_env):
    body = api_env.submit(1)
    r = api_env.client.post(f"/api/v1/submissions/{body['submission_id']}/cancel-waiting",
                            headers=api_env.auth())
    assert (r.status_code, r.json()) == (200, [])


def test_cancelling_the_waiting_jobs_of_an_unknown_submission_is_404(api_env):
    r = api_env.client.post("/api/v1/submissions/0123456789abcdef/cancel-waiting",
                            headers=api_env.auth())
    assert r.status_code == 404


def test_approving_a_submission_after_one_job_was_approved_approves_the_two_that_still_wait(
        api_env):
    jobs = _three_over_the_limit(api_env)
    api_env.browser().post(f"/api/v1/approvals/{jobs[0]['job_id']}/approve")
    r = api_env.browser().post(f"/api/v1/approvals/submissions/{jobs[0]['submission_id']}/approve")
    assert [j["job_id"] for j in r.json()] == [jobs[1]["job_id"], jobs[2]["job_id"]]


def test_the_token_cannot_approve_a_submission(api_env):
    jobs = _three_over_the_limit(api_env)
    r = api_env.client.post(
        f"/api/v1/approvals/submissions/{jobs[0]['submission_id']}/approve",
        headers=api_env.auth())
    assert r.status_code == 403


def test_a_gpu_job_on_a_gpu_target_without_a_usable_gpu_shows_the_gpu_unavailable_hold(
        api_env_factory):
    from qchem_workbench.jobs.targets import TargetConfig

    env = api_env_factory(targets={"local": TargetConfig(name="local", gpu_devices=("0",))})
    job_id = env.submit(1, device="gpu")["jobs"][0]["job_id"]
    env.tick()
    job = env.client.get(f"/api/v1/jobs/{job_id}", headers=env.auth()).json()
    assert job["state"] == "queued"
    assert job["holds"] == [{"code": "gpu_unavailable", "message": (
        "target local is set up for GPUs, but it lists no usable GPU now; the job waits "
        "for one and does not run on the CPU")}]


# Job listings -------------------------------------------------------------------------------

def test_job_listing_filters_by_project_and_state(api_env):
    first = api_env.submit(1)["jobs"][0]["job_id"]
    api_env.submit(1)
    api_env.tick()
    r = api_env.client.get("/api/v1/jobs", params={"project": "Test", "state": "submitted"},
                           headers=api_env.auth())
    assert [j["job_id"] for j in r.json()["items"]] == [first]
    assert r.json()["total"] == 1


def test_job_listings_come_newest_first_with_the_total_and_the_page(api_env):
    ids = [api_env.submit(1)["jobs"][0]["job_id"] for _ in range(3)]
    r = api_env.client.get("/api/v1/jobs", params={"limit": 2}, headers=api_env.auth())
    page = r.json()
    assert [j["job_id"] for j in page["items"]] == [ids[2], ids[1]]
    assert (page["total"], page["limit"], page["offset"]) == (3, 2, 0)
    r = api_env.client.get("/api/v1/jobs", params={"limit": 2, "offset": 2},
                           headers=api_env.auth())
    assert [j["job_id"] for j in r.json()["items"]] == [ids[0]]


def test_jobs_submitted_together_are_listed_in_the_order_the_submission_gave(api_env):
    ids = [j["job_id"] for j in api_env.submit(3)["jobs"]]
    r = api_env.client.get("/api/v1/jobs", headers=api_env.auth())
    assert [j["name"] for j in r.json()["items"]] == ["water-1", "water-2", "water-3"]
    assert [j["job_id"] for j in r.json()["items"]] == ids


def test_listing_jobs_reads_the_project_folders_once_per_request(api_env, monkeypatch):
    api_env.submit(5)
    calls = []
    original = api_env.ctx.storage.projects
    monkeypatch.setattr(api_env.ctx.storage, "projects",
                        lambda: calls.append(1) or original())
    r = api_env.client.get("/api/v1/jobs", headers=api_env.auth())
    assert len(r.json()["items"]) == 5 and len(calls) == 1


def test_set_listings_come_newest_first_with_each_sets_jobs_in_submission_order(api_env):
    older = api_env.submit(2, set_name="older")
    newer = api_env.submit(2, set_name="newer")
    page = api_env.client.get("/api/v1/sets", params={"project": "Test"},
                              headers=api_env.auth()).json()
    assert [s["set_id"] for s in page["items"]] == [newer["set_id"], older["set_id"]]
    assert (page["total"], page["limit"], page["offset"]) == (2, 50, 0)
    assert [j["name"] for j in page["items"][0]["jobs"]] == ["water-1", "water-2"]


# Job edits ----------------------------------------------------------------------------------

def test_cancelling_through_the_api_records_the_route_and_actor(api_env):
    from qchem_workbench.storage.eventlog import read_events

    job_id = api_env.submit(1)["jobs"][0]["job_id"]
    r = api_env.client.post(f"/api/v1/jobs/{job_id}/cancel", headers=api_env.auth("agent-1"))
    assert r.json()["state"] == "cancelled"
    events = read_events(api_env.ctx.storage.job_path(job_id) / "events.jsonl")
    assert ("cancel_requested", "cli", "agent-1") in [(e.kind, e.route, e.actor) for e in events]


def test_changing_the_priority_of_a_job_that_is_not_queued_is_refused_with_409(api_env):
    job_id = api_env.submit(1)["jobs"][0]["job_id"]
    api_env.client.post(f"/api/v1/jobs/{job_id}/cancel", headers=api_env.auth())
    r = api_env.client.post(f"/api/v1/jobs/{job_id}/priority", json={"priority": 5},
                            headers=api_env.auth())
    assert r.status_code == 409 and "only a queued job" in r.json()["detail"]


def test_moving_a_job_to_the_top_of_its_queue(api_env):
    ids = [j["job_id"] for j in api_env.submit(3)["jobs"]]
    r = api_env.client.post(f"/api/v1/jobs/{ids[2]}/move", json={"to": "top"},
                            headers=api_env.auth())
    queued = api_env.client.get("/api/v1/jobs", params={"state": "queued"},
                                headers=api_env.auth()).json()["items"]
    first = min(queued, key=lambda j: (-j["priority"], j["position"]))
    assert r.status_code == 200 and first["job_id"] == ids[2]


def test_a_move_that_names_two_places_is_refused_with_422(api_env):
    ids = [j["job_id"] for j in api_env.submit(2)["jobs"]]
    r = api_env.client.post(f"/api/v1/jobs/{ids[1]}/move",
                            json={"to": "top", "before": ids[0]}, headers=api_env.auth())
    assert r.status_code == 422 and "exactly one of before, after or to" in r.json()["detail"]


def test_a_move_relative_to_an_id_that_names_a_folder_is_refused_with_422(api_env):
    job_id = api_env.submit(1)["jobs"][0]["job_id"]
    r = api_env.client.post(f"/api/v1/jobs/{job_id}/move", json={"before": "../x"},
                            headers=api_env.auth())
    assert r.status_code == 422 and "before" in r.json()["detail"]


def test_a_finished_job_returns_its_result_and_summary(api_env, completed_result):
    job_id = api_env.submit(1)["jobs"][0]["job_id"]
    api_env.tick()
    api_env.executor.finish(job_id, completed_result)
    api_env.tick()
    body = api_env.client.get(f"/api/v1/jobs/{job_id}/result", headers=api_env.auth()).json()
    assert body["summary"]["status"] == "completed"
    assert body["summary"]["phase"] == "gas"
    assert body["summary"]["is_minimum"] is True
    assert body["summary"]["methods_paragraph"]
    assert body["result"]["energy_hartree"] == -76.41888582246563
    assert body["result"]["job_id"] == job_id


def _finished_water(env, result) -> str:
    job_id = env.submit(1)["jobs"][0]["job_id"]
    env.tick()
    env.executor.finish(job_id, result)
    env.tick()
    return job_id


def test_a_finished_job_offers_the_fitted_factor_of_its_engine_image(api_env, completed_result,
                                                                     tmp_path, monkeypatch):
    from qchem_workbench.core import scale_factors

    path = tmp_path / "fitted.json"
    path.write_text(json.dumps({
        "schema": scale_factors.SCHEMA, "report": "docs/evidence/r/report.md",
        "image_digest": "sha256:" + "a" * 64, "workbench_version": "0", "profile": "full",
        "provisional": True, "factors": [{"method": "hf", "basis": "def2-svp", "factor": 0.9050,
                                          "relative_factor": 0.91, "n_fundamentals": 158,
                                          "rms_residual_cm1": 40.0}]}))
    monkeypatch.setattr(scale_factors, "SCALE_FACTORS_FILE", path)
    job_id = _finished_water(api_env, completed_result)
    body = api_env.client.get(f"/api/v1/jobs/{job_id}/scale-factors",
                              headers=api_env.auth()).json()
    assert (body["fitted"]["factor"], body["fitted"]["kind"], body["fitted"]["label"],
            body["fitted_note"], body["published"]) == (0.905, "fitted", "Hartree-Fock", None, [])


def test_a_finished_job_without_a_fitted_factor_is_told_why(api_env, completed_result, tmp_path,
                                                            monkeypatch):
    from qchem_workbench.core import scale_factors

    monkeypatch.setattr(scale_factors, "SCALE_FACTORS_FILE", tmp_path / "absent.json")
    job_id = _finished_water(api_env, completed_result)
    body = api_env.client.get(f"/api/v1/jobs/{job_id}/scale-factors",
                              headers=api_env.auth()).json()
    assert (body["fitted"], body["fitted_note"]) == (
        None, "The workbench has not fitted a factor for Hartree-Fock yet.")


def test_the_scale_factors_of_a_job_that_has_not_finished_are_refused_with_409(api_env):
    job_id = api_env.submit(1)["jobs"][0]["job_id"]
    r = api_env.client.get(f"/api/v1/jobs/{job_id}/scale-factors", headers=api_env.auth())
    assert r.status_code == 409 and "has no result" in r.json()["detail"]


def test_the_result_of_a_job_that_has_not_finished_is_refused_with_409(api_env):
    job_id = api_env.submit(1)["jobs"][0]["job_id"]
    r = api_env.client.get(f"/api/v1/jobs/{job_id}/result", headers=api_env.auth())
    assert r.status_code == 409 and "has no result" in r.json()["detail"]


def test_a_record_the_service_cannot_build_is_its_own_500_not_the_callers_422(
        api_env_factory, monkeypatch):
    from pydantic import ValidationError

    from qchem_workbench.jobs.targets import TargetConfig

    env = api_env_factory(raise_server_exceptions=False)
    job_id = env.submit(1)["jobs"][0]["job_id"]

    def unreadable(job_id):
        try:
            TargetConfig.model_validate({})
        except ValidationError as exc:
            raise exc from None

    monkeypatch.setattr(env.ctx.storage, "status", unreadable)
    r = env.client.get(f"/api/v1/jobs/{job_id}/result", headers=env.auth())
    assert r.status_code == 500 and "the service failed" in r.json()["detail"]


def test_rescheduling_a_set_moves_every_queued_job_in_it(api_env):
    body = api_env.submit(2)
    later = (api_env.clock.now + timedelta(hours=10)).isoformat()
    r = api_env.client.post(f"/api/v1/sets/{body['set_id']}/reschedule",
                            json={"not_before": later}, headers=api_env.auth())
    assert [j["not_before"] for j in r.json()["jobs"]] == [later.replace("+00:00", "Z")] * 2


def test_cancelling_a_set_cancels_every_job_in_it(api_env):
    body = api_env.submit(2)
    r = api_env.client.post(f"/api/v1/sets/{body['set_id']}/cancel", headers=api_env.auth())
    assert [j["state"] for j in r.json()["jobs"]] == ["cancelled", "cancelled"]


def test_rerunning_a_job_creates_a_new_job_that_names_the_original(api_env):
    job_id = api_env.submit(1)["jobs"][0]["job_id"]
    r = api_env.client.post(f"/api/v1/jobs/{job_id}/rerun", json={}, headers=api_env.auth())
    new = r.json()["jobs"][0]
    assert r.status_code == 201 and new["job_id"] != job_id
    assert api_env.ctx.storage.spec(new["job_id"]).rerun_of == job_id


# Targets and settings -----------------------------------------------------------------------

def test_changing_a_target_saves_it_records_the_change_and_applies_it(api_env):
    r = api_env.client.patch("/api/v1/targets/local",
                             json={"max_concurrent": 2, "run_windows": ["daily 20:00-07:00"]},
                             headers=api_env.auth("agent-1"))
    assert r.json()["config"]["max_concurrent"] == 2
    assert api_env.ctx.manager.targets["local"].run_windows == ("daily 20:00-07:00",)
    saved = json.loads(api_env.ctx.home.targets.read_text())
    assert saved["targets"][0]["max_concurrent"] == 2
    [change] = read_changes(api_env.ctx.home.changes)
    assert (change["kind"], change["route"], change["actor"]) == ("target", "cli", "agent-1")


def test_a_target_change_with_a_window_that_cannot_be_read_is_refused_with_422(api_env):
    r = api_env.client.patch("/api/v1/targets/local", json={"run_windows": ["weeknights"]},
                             headers=api_env.auth())
    assert r.status_code == 422 and "weeknights" in r.json()["detail"]


def test_two_target_changes_at_once_both_take_effect(api_env, monkeypatch):
    from qchem_workbench.api import app as app_module

    original = app_module.save_targets

    def slow_save(path, targets):
        time.sleep(0.05)  # widens the window in which an unlocked change would be lost
        original(path, targets)

    monkeypatch.setattr(app_module, "save_targets", slow_save)
    bodies = [{"max_concurrent": 3}, {"min_free_disk_mb": 512}]
    threads = [threading.Thread(target=api_env.client.patch, args=("/api/v1/targets/local",),
                                kwargs={"json": b, "headers": api_env.auth()}) for b in bodies]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    [saved] = json.loads(api_env.ctx.home.targets.read_text())["targets"]
    assert (saved["max_concurrent"], saved["min_free_disk_mb"]) == (3, 512)
    running = api_env.ctx.manager.targets["local"]
    assert (running.max_concurrent, running.min_free_disk_mb) == (3, 512)


def test_a_target_change_that_cannot_be_saved_leaves_the_running_target_unchanged(
        api_env, monkeypatch):
    from qchem_workbench.api import app as app_module
    from qchem_workbench.storage.base import StorageFull

    def full(path, targets):
        raise StorageFull(f"the disk that holds {path} is full")

    monkeypatch.setattr(app_module, "save_targets", full)
    r = api_env.client.patch("/api/v1/targets/local", json={"max_concurrent": 4},
                             headers=api_env.auth())
    assert r.status_code == 507
    assert api_env.ctx.manager.targets["local"].max_concurrent == 1


def test_an_unreadable_targets_file_is_a_500_that_names_the_file(api_env):
    api_env.ctx.home.targets.write_text('{"targets": [{"name": "Bad Name"}]}', encoding="utf-8")
    r = api_env.client.patch("/api/v1/targets/local", json={"max_concurrent": 2},
                             headers=api_env.auth())
    assert r.status_code == 500
    assert str(api_env.ctx.home.targets) in r.json()["detail"]
    assert api_env.ctx.manager.targets["local"].max_concurrent == 1


def test_a_relative_projects_root_is_refused_with_422(api_env):
    r = api_env.client.patch("/api/v1/settings", json={"projects_root": "projects"},
                             headers=api_env.auth())
    assert r.status_code == 422 and "not an absolute path" in r.json()["detail"]
    assert api_env.ctx.settings.load().projects_root is None


def test_changing_settings_through_the_api_saves_and_records_them(api_env):
    r = api_env.client.patch("/api/v1/settings", json={"engine_image": "qcw-engine:next"},
                             headers=api_env.auth("agent-1"))
    assert r.json()["engine_image"] == "qcw-engine:next"
    assert api_env.ctx.settings.load().engine_image == "qcw-engine:next"
    [change] = read_changes(api_env.ctx.home.changes)
    assert (change["kind"], change["data"]) == ("settings", {"engine_image": "qcw-engine:next"})


def test_rebuilding_the_index_reports_what_it_found(api_env):
    api_env.submit(2)
    r = api_env.client.post("/api/v1/index/rebuild", headers=api_env.auth())
    assert r.json() == {"projects": 1, "jobs": 2, "sets": 1, "problems": []}


def test_the_service_status_reports_reconciliation_sleep_and_notifications(api_env):
    body = api_env.client.get("/api/v1/service", headers=api_env.auth()).json()
    assert body["reconciled"] is True and body["port"] == 8765
    assert body["sleep"] == "sleep is allowed: no job is queued or running"
    assert body["notifications"] == "desktop notifications are on"


def test_the_event_stream_replays_job_events_after_a_last_event_id(api_env):
    job_id = api_env.submit(1)["jobs"][0]["job_id"]
    headers = {**api_env.auth(), "Last-Event-ID": "test:0"}
    with api_env.client.stream("GET", "/api/v1/events", params={"max_events": 1},
                               headers=headers) as r:
        text = "".join(r.iter_text())
    assert text.startswith("id: test:1\nevent: job\n")
    assert json.loads(text.split("data: ", 1)[1])["job_id"] == job_id


def test_an_unknown_job_is_404(api_env):
    assert api_env.client.get("/api/v1/jobs/nope", headers=api_env.auth()).status_code == 404


def test_a_job_id_that_is_not_an_identifier_is_404_without_reading_the_storage(api_env):
    r = api_env.client.get("/api/v1/jobs/..x", headers=api_env.auth())
    assert r.status_code == 404 and "no job has the identifier '..x'" in r.json()["detail"]


def test_a_request_with_a_foreign_host_is_refused_with_400(api_env):
    r = api_env.client.get("/api/v1/jobs", headers={**api_env.auth(), "Host": "evil.test"})
    assert r.status_code == 400


# The demonstration target ---------------------------------------------------------------------

@pytest.fixture
def demo_env(api_env_factory):
    from qchem_workbench.executors.stub import StubExecutor
    from qchem_workbench.jobs.targets import DEMO_TARGET

    return api_env_factory(targets={"stub": DEMO_TARGET},
                           executors={"stub": StubExecutor(run_seconds=0)})


def test_the_demonstration_target_is_listed_as_stub(demo_env):
    demo_env.client.get("/api/v1/targets", headers=demo_env.auth())
    demo_env.tick()  # the requested check runs on the scheduler pass
    targets = demo_env.client.get("/api/v1/targets", headers=demo_env.auth()).json()
    assert [(t["name"], t["config"]["kind"], t["available"]) for t in targets] == [
        ("local", "local-docker", True), ("stub", "stub", True)]


def test_a_job_on_the_stub_target_finishes_with_a_labelled_stand_in_result(demo_env):
    job_id = demo_env.submit(1, target="stub")["jobs"][0]["job_id"]
    demo_env.tick()  # starts the job; with no run time its result is written at once
    demo_env.tick()  # polls it and settles it from the result file
    assert demo_env.ctx.storage.status(job_id).state == "finished"
    body = demo_env.client.get(f"/api/v1/jobs/{job_id}/result", headers=demo_env.auth()).json()
    assert body["summary"]["status"] == "completed"
    assert "stub-engine" in body["result"]["provenance"]["engine_versions"]
    assert body["summary"]["citations"] == []


def test_a_stand_in_job_running_when_the_service_stops_is_recorded_as_ended_with_it(
        api_env_factory):
    from qchem_workbench.executors.base import Submission
    from qchem_workbench.executors.stub import StubExecutor
    from qchem_workbench.jobs.targets import DEMO_TARGET

    stopped = StubExecutor(run_seconds=600)
    first = api_env_factory(targets={"stub": DEMO_TARGET}, executors={"stub": stopped})
    job_id = first.submit(1, target="stub")["jobs"][0]["job_id"]
    first.tick()  # starts the job, which runs for 600 s
    assert first.ctx.storage.status(job_id).state == "submitted"
    first.close()
    stopped.cancel(Submission(job_id=job_id, handle=f"stub-{job_id}"))  # end its thread
    second = api_env_factory(folder=first.folder, targets={"stub": DEMO_TARGET},
                             executors={"stub": StubExecutor(run_seconds=600)})
    second.tick()  # the start-up reconciliation polls the job
    status = second.ctx.storage.status(job_id)
    assert (status.state, status.failure.reason, status.failure.message) == (
        "failed", "engine_crashed",
        "The demonstration target runs its stand-in jobs inside the workbench service, so this "
        "job ended when the service stopped, before it wrote a result. Re-run the job.")


# A structure's history in the 3D editor -------------------------------------------------------

# Water with one coordinate (0.75720000045) that rounds to 0.7572 at 9 decimals but to
# 0.7572000005 at 10, and from there to 0.757200001: the XYZ text the editor wrote with 10
# decimals gave a job a molecule_hash other than the hash its log ended on.
EDGE_WATER = {"name": "water", "elements": ["O", "H", "H"],
              "coordinates_angstrom": [[0, 0, 0.1173], [0, 0.75720000045, -0.4692],
                                       [0, -0.7572, -0.4692]]}
EDGE_WATER_10_DECIMALS = ("3\nwater\nO 0.0000000000 0.0000000000 0.1173000000\n"
                          "H 0.0000000000 0.7572000005 -0.4692000000\n"
                          "H 0.0000000000 -0.7572000000 -0.4692000000\n")
EDGE_WATER_HASH = "sha256:cc6cb0c42a47e7c7dc4cd6557f92b54c9184787e85c2b8b8fa2c09522a1691ac"
# The 0.1.0 engine image's JobBundle fields (src/qchem_workbench/core/bundle.py at v0.1.0) and
# those of the molecule in it (core/molecule.py); both models refuse a field they do not know.
BUNDLE_FIELDS_0_1_0 = {"schema_version", "job_id", "created_at", "molecule", "calculation",
                       "image", "target", "route", "actor"}
MOLECULE_FIELDS_0_1_0 = {"schema_version", "name", "elements", "coordinates_angstrom", "charge",
                         "multiplicity", "bonds", "parent_hash"}


def _edited(env, lines, structure=EDGE_WATER) -> dict:
    """Opens the structure in an editor session, runs the command lines and returns the export."""
    sid = env.client.post("/api/v1/editor/sessions", json={"structures": [structure]},
                          headers=env.auth()).json()["session_id"]
    for line in lines:
        r = env.client.post(f"/api/v1/editor/sessions/{sid}/commands", json={"line": line},
                            headers=env.auth())
        assert r.json()["ok"], r.text
    return env.client.get(f"/api/v1/editor/sessions/{sid}/export", headers=env.auth()).json()


def _toml(value) -> str:
    """A TOML value for a JSON-like value; a None field of a table is left out."""
    if isinstance(value, dict):
        return "{ " + ", ".join(f"{k} = {_toml(v)}" for k, v in value.items()
                                if v is not None) + " }"
    if isinstance(value, list | tuple):
        return "[" + ", ".join(_toml(v) for v in value) + "]"
    if isinstance(value, bool):
        return "true" if value else "false"
    return json.dumps(value)  # a JSON string or number is a valid TOML one


def _edited_input(exported: dict, *, xyz: str | None = None, charge: int | None = None,
                  start: dict | str | None = None, log: str | None = None) -> str:
    """A job input with the editor's export as the interface writes it: the starting structure
    as a TOML table, or the XYZ text given as `start`."""
    lines = ['[calculation]', 'task = "single-point"', 'method = "hf"', 'basis = "def2-svp"', '',
             '[[molecule]]', 'name = "water"', f"xyz = {json.dumps(xyz or exported['xyz'])}"]
    if charge is not None:
        lines.append(f"charge = {charge}")
    lines += [f"edit_log = {json.dumps(log or exported['log'])}",
              f"edit_start = {_toml(start or exported['start'])}",
              f"edit_start_charge = {exported['start_charge']}",
              f"edit_end_charge = {exported['molecule']['charge']}"]
    return "\n".join(lines) + "\n"


def _submit_edited(env, text: str):
    return env.client.post("/api/v1/submissions", headers=env.auth(), json={
        "project": env.project_id, "input_toml": text, "target": "stub"})


def _end_hash(log: str) -> str:
    return log.rstrip("\n").rsplit("\n", 1)[1].removeprefix("# end ")


def test_a_structure_from_the_editor_submits_with_the_molecule_hash_the_log_ends_on(demo_env):
    exported = _edited(demo_env, ["scene name edited water"])
    r = _submit_edited(demo_env, _edited_input(exported))
    assert r.status_code == 201, r.text
    spec = demo_env.ctx.storage.spec(r.json()["jobs"][0]["job_id"])
    assert (_end_hash(exported["log"]), spec.molecule.content_hash) == (
        EDGE_WATER_HASH, EDGE_WATER_HASH)


def test_a_submission_whose_edit_log_ends_on_another_structure_is_refused(demo_env):
    exported = _edited(demo_env, ["scene name edited water"])
    r = _submit_edited(demo_env, _edited_input(exported, xyz=EDGE_WATER_10_DECIMALS))
    assert (r.status_code, r.json()["detail"]) == (422, (
        f"the job input: molecule 'water': the edit log ends on {EDGE_WATER_HASH}, but this "
        "molecule's atoms and coordinates with charge 0 are sha256:"
        "8a10894e1afbd965915e957c04f1a2e18ed5be98a2dcabb514eed949dc66f44a; the log describes "
        "another structure. Use the structure as the 3D editor exported it, or leave out the "
        "edit_ fields"))


def test_a_submission_whose_edit_start_is_another_structure_is_refused(demo_env):
    exported = _edited(demo_env, ["distance 1, 2, 0.96"])
    r = _submit_edited(demo_env, _edited_input(exported, start="2\n\nO 0 0 0\nH 0 0 0.96\n"))
    assert r.status_code == 422
    assert r.json()["detail"].startswith(
        f"the job input: molecule 'water': the edit log starts from {EDGE_WATER_HASH}, but "
        "edit_start with charge 0 is sha256:")


def test_a_molecule_with_an_edit_log_and_no_starting_structure_is_refused(demo_env):
    text = ('[calculation]\ntask = "single-point"\n\n[[molecule]]\nname = "water"\n'
            'xyz = "3\\n\\nO 0 0 0.1173\\nH 0 0.7572 -0.4692\\nH 0 -0.7572 -0.4692"\n'
            'edit_log = "distance 1, 2, 0.96\\n"\n')
    r = _submit_edited(demo_env, text)
    assert r.status_code == 422
    assert r.json()["detail"].endswith(
        "molecule 'water' has part of an edit history from the 3D editor; add edit_start, "
        "edit_start_charge, edit_end_charge, or leave out every edit_ field")


def test_a_job_whose_charge_was_changed_after_editing_keeps_its_history(demo_env):
    exported = _edited(demo_env, ["scene name edited water"])
    r = _submit_edited(demo_env, _edited_input(exported, charge=2))
    assert r.status_code == 201, r.text
    spec = demo_env.ctx.storage.spec(r.json()["jobs"][0]["job_id"])
    assert (spec.molecule.charge, spec.edit.end_charge) == (2, 0)


def _finished_edited_job(env) -> tuple[str, dict]:
    exported = _edited(env, ["distance 1, 2, 0.96"])
    r = _submit_edited(env, _edited_input(exported))
    assert r.status_code == 201, r.text
    job_id = r.json()["jobs"][0]["job_id"]
    env.tick()  # starts the job; with no run time its result is written at once
    env.tick()  # polls it and settles it from the result file
    return job_id, exported


def test_the_served_result_of_an_edited_job_carries_its_history_in_the_provenance(demo_env):
    job_id, exported = _finished_edited_job(demo_env)
    body = demo_env.client.get(f"/api/v1/jobs/{job_id}/result", headers=demo_env.auth()).json()
    assert body["result"]["provenance"]["edit"] == {
        "log": exported["log"], "start": exported["start"], "start_xyz": None,
        "start_charge": 0, "end_charge": 0}


def test_the_result_file_of_an_edited_job_stays_as_the_engine_wrote_it(demo_env):
    job_id, _ = _finished_edited_job(demo_env)
    path = demo_env.ctx.storage.bundle_dir(job_id) / "output" / "result.json"
    assert json.loads(path.read_text(encoding="utf-8"))["provenance"]["edit"] is None


def test_the_bundle_of_an_edited_job_has_only_fields_the_0_1_0_engine_reads(demo_env):
    job_id, _ = _finished_edited_job(demo_env)
    bundle = json.loads((demo_env.ctx.storage.bundle_dir(job_id) / "bundle.json")
                        .read_text(encoding="utf-8"))
    assert set(bundle) <= BUNDLE_FIELDS_0_1_0
    assert set(bundle["molecule"]) <= MOLECULE_FIELDS_0_1_0


def test_the_paper_download_of_an_edited_job_carries_its_history(demo_env):
    import io
    import zipfile

    job_id, exported = _finished_edited_job(demo_env)
    response = demo_env.client.get(f"/api/v1/jobs/{job_id}/paper", headers=demo_env.auth())
    z = zipfile.ZipFile(io.BytesIO(response.content))
    [name] = [n for n in z.namelist() if n.endswith("-result.json")]
    assert json.loads(z.read(name))["provenance"]["edit"]["log"] == exported["log"]


def _replay(env, start_json: str, log: str) -> dict:
    sid = env.client.post("/api/v1/editor/sessions", headers=env.auth(), json={
        "file": {"name": "start.json", "text": start_json}}).json()["session_id"]
    return env.client.post(f"/api/v1/editor/sessions/{sid}/replay", json={"log": log},
                           headers=env.auth()).json()


def _replayed_hash(env, spec) -> tuple[bool, str]:
    """Opens the job's stored starting structure as start.json, as the Provenance tab saves it,
    replays the job's log on it, and returns whether every line ran and the end hash."""
    replayed = _replay(env, spec.edit.start.model_dump_json(), spec.edit.log)
    return replayed["ok"], replayed["state"]["structures"][0]["content_hash"]


def _acrolein_edited_job(env):
    prepared = env.client.post("/api/v1/molecules/prepare", headers=env.auth(), json={
        "format": "smiles", "text": "C=CC=O", "name": "acrolein"}).json()["molecule"]
    assert sorted({order for _, _, order in prepared["bonds"]}) == [1.0, 2.0]
    exported = _edited(env, ["delete 8", "delete 7", "addh"], structure=prepared)
    r = _submit_edited(env, _edited_input(exported))
    assert r.status_code == 201, r.text
    return env.ctx.storage.spec(r.json()["jobs"][0]["job_id"])


def test_the_edits_in_a_job_record_replay_to_the_structure_the_job_ran(demo_env):
    job_id, _ = _finished_edited_job(demo_env)
    spec = demo_env.ctx.storage.spec(job_id)
    assert _replayed_hash(demo_env, spec) == (True, spec.molecule.content_hash)


def test_the_edits_of_a_structure_from_smiles_with_a_double_bond_replay_from_the_job_record(
        demo_env):
    # addh after the two deletions reads the bond orders RDKit gave (C=C and C=O).
    spec = _acrolein_edited_job(demo_env)
    assert _replayed_hash(demo_env, spec) == (True, spec.molecule.content_hash)


def test_the_edits_of_a_structure_from_smiles_with_a_double_bond_fail_at_addh_without_bond_orders(
        demo_env):
    # The start without its bonds gets single bonds from the distances, as XYZ text does.
    spec = _acrolein_edited_job(demo_env)
    single = spec.edit.start.model_copy(update={"bonds": None}).model_dump_json()
    replayed = _replay(demo_env, single, spec.edit.log)
    assert replayed["ok"] is False
    assert replayed["error"].startswith('line 3, "addh": the result is now sha256:')


def test_a_submission_whose_log_commands_do_not_lead_from_its_start_to_its_end_is_accepted(
        demo_env):
    # The service checks the log's "# start" and "# end" lines; it does not run the commands
    # between them (docs/decisions.md, "A structure's command log in the job record").
    exported = _edited(demo_env, ["distance 1, 2, 0.96"])
    lines = exported["log"].rstrip("\n").split("\n")
    header = "\n".join(line for line in lines[:-1] if line.startswith("#"))
    log = f"{header}\nthis is not a command\ndelete 1\n{lines[-1]}\n"
    assert "distance" not in log
    r = _submit_edited(demo_env, _edited_input(exported, log=log))
    assert r.status_code == 201, r.text
    assert demo_env.ctx.storage.spec(r.json()["jobs"][0]["job_id"]).edit.log == log


def test_a_submission_with_its_starting_structure_as_xyz_text_is_accepted(demo_env):
    # The form the interface wrote before the molecule record.
    exported = _edited(demo_env, ["scene name edited water"])
    start = "3\nwater\nO 0 0 0.1173\nH 0 0.75720000045 -0.4692\nH 0 -0.7572 -0.4692\n"
    r = _submit_edited(demo_env, _edited_input(exported, start=start))
    assert r.status_code == 201, r.text
    edit = demo_env.ctx.storage.spec(r.json()["jobs"][0]["job_id"]).edit
    assert (edit.start, edit.start_xyz) == (None, start)


def test_a_submission_whose_start_record_and_start_charge_differ_is_refused(demo_env):
    exported = _edited(demo_env, ["scene name edited water"])
    r = _submit_edited(demo_env, _edited_input(exported, start={**exported["start"], "charge": 1}))
    assert (r.status_code, r.json()["detail"]) == (422, (
        "the job input: molecule 'water': edit_start has charge 1, but edit_start_charge is 0; "
        "give the same charge in both"))


def test_a_submission_with_an_edit_start_charge_beyond_1000_is_refused(demo_env):
    exported = _edited(demo_env, ["scene name edited water"])
    text = _edited_input(exported).replace("edit_start_charge = 0", "edit_start_charge = 1001")
    r = _submit_edited(demo_env, text)
    assert r.status_code == 422
    assert "edit_start_charge" in r.json()["detail"]
    assert "less than or equal to 1000" in r.json()["detail"]


def test_a_rerun_keeps_the_edit_history_of_its_structure(demo_env):
    exported = _edited(demo_env, ["angle 2, 1, 3, 104.5"])
    job_id = _submit_edited(demo_env, _edited_input(exported)).json()["jobs"][0]["job_id"]
    rerun = demo_env.client.post(f"/api/v1/jobs/{job_id}/rerun", headers=demo_env.auth(),
                                 json={}).json()["jobs"][0]["job_id"]
    assert demo_env.ctx.storage.spec(rerun).edit.log == exported["log"]


def test_changing_the_demonstration_target_applies_for_this_run_without_saving_it(demo_env):
    r = demo_env.client.patch("/api/v1/targets/stub", json={"max_concurrent": 2},
                              headers=demo_env.auth())
    assert r.json()["config"]["max_concurrent"] == 2
    assert demo_env.ctx.manager.targets["stub"].max_concurrent == 2
    assert not demo_env.ctx.home.targets.exists()


# Target state without waiting on the target ---------------------------------------------------

def test_the_target_list_answers_at_once_while_a_check_of_the_engine_is_blocked(api_env):
    release, asked = threading.Event(), threading.Event()
    original = api_env.executor.capacity

    def blocked_capacity():
        asked.set()
        release.wait(30)
        return original()

    api_env.executor.capacity = blocked_capacity
    first = api_env.client.get("/api/v1/targets", headers=api_env.auth()).json()
    # Never asked yet: its availability is unknown, not assumed.
    assert [(t["name"], t["available"], t["checking"], t["checked_at"]) for t in first] == [
        ("local", None, True, None)]
    ticker = threading.Thread(target=api_env.tick)  # the scheduler pass runs the check
    ticker.start()
    try:
        assert asked.wait(5)
        started = time.monotonic()
        r = api_env.client.get("/api/v1/targets", headers=api_env.auth())
        assert r.status_code == 200 and time.monotonic() - started < 1
        assert r.json()[0]["checking"] is True
    finally:
        release.set()
        ticker.join(10)
    done = api_env.client.get("/api/v1/targets", headers=api_env.auth()).json()[0]
    assert (done["checking"], done["available"]) == (False, True)
    assert done["checked_at"] == api_env.clock.now.isoformat().replace("+00:00", "Z")


def test_a_finished_check_and_a_change_of_availability_are_sent_as_target_events(api_env):
    api_env.client.get("/api/v1/targets", headers=api_env.auth())
    api_env.tick()  # runs the requested check: the target answers
    api_env.executor.reachable = False
    api_env.clock.advance(seconds=31)
    api_env.client.get("/api/v1/targets", headers=api_env.auth())
    api_env.tick()  # checks again: Docker does not answer
    headers = {**api_env.auth(), "Last-Event-ID": "test:0"}
    with api_env.client.stream("GET", "/api/v1/events", params={"max_events": 3},
                               headers=headers) as r:
        text = "".join(r.iter_text())
    messages = [m for m in text.split("\n\n") if m]
    kinds = [m.split("\n")[1] for m in messages]
    data = [json.loads(m.split("data: ", 1)[1]) for m in messages]
    assert kinds == ["event: target"] * 3
    assert [(d["available"], d["unavailable_reason"]) for d in data] == [
        (True, None), (False, "Docker Desktop is not running"),
        (False, "Docker Desktop is not running")]


# Queue order and search across pages ------------------------------------------------------------

WATER_TOML_XYZ = r"O 0 0 0.1173\nH 0 0.7572 -0.4692\nH 0 -0.7572 -0.4692"
METHANOL_TOML_XYZ = (r"C 0 0 0\nO 1.43 0 0\nH -0.36 1.03 0\nH -0.36 -0.51 0.89"
                     r"\nH -0.36 -0.51 -0.89\nH 1.75 0.9 0")


def _submit_named(env, *names, xyz=WATER_TOML_XYZ):
    """Submit one job per name, each molecule given inline as a TOML string."""
    molecules = "".join(f'[[molecule]]\nname = "{n}"\nxyz = "{xyz}"\n' for n in names)
    text = ('[calculation]\ntask = "single-point"\nmethod = "hf"\nbasis = "def2-svp"\n'
            'device = "cpu"\n' + molecules)
    r = _post_input(env, text)
    assert r.status_code == 201, r.text
    env.clock.advance(seconds=1)
    return r.json()["jobs"]


def test_a_queue_order_listing_follows_priority_then_position(api_env):
    first, second, third = (api_env.submit(1)["jobs"][0]["job_id"] for _ in range(3))
    api_env.client.post(f"/api/v1/jobs/{third}/priority", json={"priority": 3},
                        headers=api_env.auth())
    api_env.client.post(f"/api/v1/jobs/{second}/move", json={"before": first},
                        headers=api_env.auth())
    page = api_env.client.get("/api/v1/jobs", params={"order": "queue", "state": "queued"},
                              headers=api_env.auth()).json()
    assert [j["job_id"] for j in page["items"]] == [third, second, first]
    assert page["total"] == 3


def test_a_search_matches_the_job_name_ignoring_case_and_counts_every_match(api_env):
    _submit_named(api_env, "Keto form", "enol form", "keto-enol TS")
    page = api_env.client.get("/api/v1/jobs", params={"q": "KETO", "limit": 1},
                              headers=api_env.auth()).json()
    assert page["total"] == 2 and len(page["items"]) == 1
    names = {j["name"] for j in api_env.client.get(
        "/api/v1/jobs", params={"q": "keto"}, headers=api_env.auth()).json()["items"]}
    assert names == {"Keto form", "keto-enol TS"}


def test_a_search_takes_percent_and_underscore_literally(api_env):
    _submit_named(api_env, "50%_yield", "50 percent yield", "50x_yield")
    for q, expected in (("50%_", {"50%_yield"}), ("%", {"50%_yield"}),
                        ("_y", {"50%_yield", "50x_yield"})):
        items = api_env.client.get("/api/v1/jobs", params={"q": q},
                                   headers=api_env.auth()).json()["items"]
        assert {j["name"] for j in items} == expected, q


def test_a_search_matches_the_molecular_formula_and_the_job_id(api_env):
    [water] = _submit_named(api_env, "solvent")
    [methanol] = _submit_named(api_env, "alcohol", xyz=METHANOL_TOML_XYZ)
    by_formula = api_env.client.get("/api/v1/jobs", params={"q": "ch4o"},
                                    headers=api_env.auth()).json()["items"]
    assert [j["job_id"] for j in by_formula] == [methanol["job_id"]]
    by_id = api_env.client.get("/api/v1/jobs", params={"q": water["job_id"][:8].upper()},
                               headers=api_env.auth()).json()["items"]
    assert [j["job_id"] for j in by_id] == [water["job_id"]]


def test_a_target_whose_running_job_could_not_be_polled_is_unavailable_before_any_check(
        api_env):
    api_env.submit(1)
    api_env.tick()  # starts the job; the target was asked once to start it
    api_env.ctx.manager._checked.clear()  # as after a restart, before any check
    api_env.executor.reachable = False
    api_env.tick()  # the poll fails
    [target] = api_env.client.get("/api/v1/targets", headers=api_env.auth()).json()
    assert (target["available"], target["checked_at"]) == (False, None)
    assert target["unavailable_reason"] == (
        "docker inspect failed: Cannot connect to the Docker daemon")


def test_a_set_id_filter_that_is_not_an_identifier_is_refused_with_422(api_env):
    r = api_env.client.get("/api/v1/jobs", params={"set_id": "../x"}, headers=api_env.auth())
    assert r.status_code == 422 and "set_id" in r.json()["detail"]


def test_jobs_listing_with_job_ids_returns_only_those_jobs(api_env):
    ids = [j["job_id"] for j in api_env.submit(n=3)["jobs"]]
    body = api_env.client.get("/api/v1/jobs", params={"job_id": [ids[2], ids[0]]},
                              headers=api_env.auth()).json()
    assert [j["job_id"] for j in body["items"]] == [ids[0], ids[2]] and body["total"] == 2


def test_jobs_listing_refuses_more_than_100_job_ids(api_env):
    response = api_env.client.get("/api/v1/jobs", params={"job_id": [f"j{i}" for i in range(101)]},
                                  headers=api_env.auth())
    assert response.status_code == 422


def test_an_actor_label_follows_the_rule_its_schema_publishes(api_env):
    from qchem_workbench.api.app import create_app
    from qchem_workbench.api.security import ACTOR_PATTERN

    parameter = next(p for p in create_app(None).openapi()["paths"]["/api/v1/jobs"]["get"]
                     ["parameters"] if p["name"] == "X-QCW-Actor")
    schema = parameter["schema"]
    assert (schema["maxLength"], schema["pattern"]) == (100, ACTOR_PATTERN)
    headers = api_env.auth()
    for actor, status in (("a" * 100, 200), ("a" * 101, 400), ("caf\u00e9", 400)):
        raw = {**headers, "X-QCW-Actor": actor.encode("utf-8")}  # the bytes a client sends
        assert api_env.client.get("/api/v1/jobs", headers=raw).status_code == status, actor


def test_a_body_less_post_with_a_large_content_length_is_refused_with_413(api_env):
    response = api_env.client.post("/api/v1/index/rebuild", headers={
        **api_env.auth(), "Content-Length": str(16 * 1024 * 1024 + 1)}, content=b"")
    assert response.status_code == 413


# Remote targets ---------------------------------------------------------------------------------

@pytest.fixture
def slurm_env(api_env_factory):
    from qchem_workbench.jobs.targets import RemoteConfig, SlurmConfig, TargetConfig

    remote = RemoteConfig(host="hpc.example.org", username="clg_test",
                          remote_root="/home/clg_test/qcw", slurm=SlurmConfig(partition="compute"))
    return api_env_factory(targets={"hpc": TargetConfig(name="hpc", kind="slurm",
                                                           cpus_per_job=8, remote=remote)},
                           executors={})


def test_a_slurm_target_with_no_executor_yet_is_listed_unavailable_with_its_reason(slurm_env):
    slurm_env.client.get("/api/v1/targets", headers=slurm_env.auth())
    slurm_env.tick()
    targets = slurm_env.client.get("/api/v1/targets", headers=slurm_env.auth()).json()
    [target] = [t for t in targets if t["name"] == "hpc"]
    assert (target["name"], target["available"]) == ("hpc", False)
    assert target["unavailable_reason"] == "remote executors are not built yet"


def test_a_target_change_that_tries_to_change_its_kind_is_refused_with_422(slurm_env):
    r = slurm_env.client.patch("/api/v1/targets/hpc", json={"kind": "ssh"},
                               headers=slurm_env.auth())
    assert r.status_code == 422
    assert slurm_env.ctx.manager.targets["hpc"].kind == "slurm"


def test_a_target_change_that_lists_gpu_devices_for_a_slurm_target_is_refused_with_422(
        slurm_env):
    r = slurm_env.client.patch("/api/v1/targets/hpc", json={"gpu_devices": ["0"]},
                               headers=slurm_env.auth())
    assert r.status_code == 422 and "gpus_per_job" in r.json()["detail"]
    assert slurm_env.ctx.manager.targets["hpc"].gpu_devices is None


def _not_minimum(result):
    from qchem_workbench.core.result import Vibrations

    vib = result.vibrations
    return result.model_copy(update={"thermochemistry": None, "vibrations": Vibrations(
        frequencies_cm1=(-844.91, 3869.16, 3990.46), ir_intensities_km_mol=(79.2, 4.8, 42.5),
        residual_gradient=vib.residual_gradient)})


def test_a_finished_job_that_is_not_a_minimum_says_so_in_the_job_itself(api_env,
                                                                        completed_result):
    job_id = api_env.submit(1)["jobs"][0]["job_id"]
    api_env.tick()
    api_env.executor.finish(job_id, _not_minimum(completed_result))
    api_env.tick()
    job = api_env.client.get(f"/api/v1/jobs/{job_id}", headers=api_env.auth()).json()
    listed = api_env.client.get("/api/v1/jobs", headers=api_env.auth()).json()["items"][0]
    assert [(j["state"], j["is_minimum"], j["imaginary_count"]) for j in (job, listed)] == [
        ("finished", False, 1), ("finished", False, 1)]


def test_a_finished_minimum_and_an_unfinished_job_carry_their_minimum_marking(
        api_env, completed_result):
    done, waiting = (j["job_id"] for j in api_env.submit(2)["jobs"])
    api_env.tick()
    api_env.executor.finish(done, completed_result)
    api_env.tick()
    jobs = {j["job_id"]: (j["is_minimum"], j["imaginary_count"]) for j in
            api_env.client.get("/api/v1/jobs", headers=api_env.auth()).json()["items"]}
    assert jobs == {done: (True, 0), waiting: (None, None)}


def test_a_job_finished_before_the_marking_was_recorded_reads_it_from_its_result_file(
        api_env, completed_result):
    from qchem_workbench.core.bundle import OUTPUT_DIR, RESULT_FILE
    from qchem_workbench.core.result import write_result

    job_id = api_env.submit(1)["jobs"][0]["job_id"]
    result = _not_minimum(completed_result).model_copy(update={"job_id": job_id})
    out = api_env.ctx.storage.bundle_dir(job_id) / OUTPUT_DIR
    out.mkdir(parents=True)
    write_result(out / RESULT_FILE, result)
    storage = api_env.ctx.storage
    for data in ({"state": "submitted", "handle": f"qcw-{job_id}"},
                 {"state": "finished", "outcome": "completed", "result_id": result.result_id}):
        storage.append(job_id, "state", route="service", data=data, at=api_env.clock())
    job = api_env.client.get(f"/api/v1/jobs/{job_id}", headers=api_env.auth()).json()
    assert (job["is_minimum"], job["imaginary_count"]) == (False, 1)


def test_a_finished_job_whose_result_failed_carries_the_result_failure_reason(
        api_env, completed_result):
    from qchem_workbench.core.result import Failure

    failed = api_env.submit(1)["jobs"][0]["job_id"]
    api_env.tick()
    api_env.executor.finish(failed, completed_result.model_copy(update={
        "status": "failed", "vibrations": None, "thermochemistry": None, "energy_hartree": None,
        "dipole_debye": None, "dipole_origin": None, "orbitals": None, "final_molecule": None,
        "failure": Failure(reason="gpu_unavailable", message="The GPU could not be used when "
                           "the job started, so no calculation ran.")}))
    api_env.tick()
    job = api_env.client.get(f"/api/v1/jobs/{failed}", headers=api_env.auth()).json()
    assert (job["state"], job["outcome"], job["outcome_reason"], job["failure"]) == (
        "finished", "failed", "gpu_unavailable", None)


def test_a_finished_job_whose_result_completed_has_no_outcome_reason(api_env, completed_result):
    job_id = api_env.submit(1)["jobs"][0]["job_id"]
    api_env.tick()
    api_env.executor.finish(job_id, completed_result)
    api_env.tick()
    job = api_env.client.get(f"/api/v1/jobs/{job_id}", headers=api_env.auth()).json()
    assert (job["outcome"], job["outcome_reason"]) == ("completed", None)


def test_a_job_reports_whether_its_state_is_current_being_checked_or_unreachable(api_env):
    job_id = api_env.submit(1)["jobs"][0]["job_id"]
    job = api_env.client.get(f"/api/v1/jobs/{job_id}", headers=api_env.auth()).json()
    assert (job["state"], job["confirmation"]) == ("queued", "current")  # the service's own queue
    api_env.tick()
    api_env.tick()
    job = api_env.client.get(f"/api/v1/jobs/{job_id}", headers=api_env.auth()).json()
    assert (job["state"], job["confirmation"], job["confirmed_current"]) == (
        "running", "current", True)
    api_env.executor.reachable = False
    api_env.tick()
    job = api_env.client.get(f"/api/v1/jobs/{job_id}", headers=api_env.auth()).json()
    assert (job["state"], job["confirmation"], job["confirmed_current"]) == (
        "running", "target_unreachable", False)


def test_a_job_record_names_its_project_and_its_set(api_env):
    body = api_env.submit(2, set_name="C2H4O isomers")
    job_id = body["jobs"][0]["job_id"]
    job = api_env.client.get(f"/api/v1/jobs/{job_id}", headers=api_env.auth()).json()
    listed = api_env.client.get("/api/v1/jobs", headers=api_env.auth()).json()["items"]
    assert (job["project_name"], job["set_name"]) == ("Test", "C2H4O isomers")
    assert {(j["project_name"], j["set_name"]) for j in listed} == {("Test", "C2H4O isomers")}


def test_a_job_outside_a_set_has_no_set_name(api_env):
    body = api_env.submit(1)
    assert (body["jobs"][0]["set_id"], body["jobs"][0]["set_name"]) == (None, None)


def test_renaming_a_project_changes_its_name_and_keeps_its_folder(api_env):
    before = api_env.client.get("/api/v1/projects/Test", headers=api_env.auth()).json()
    after = api_env.client.patch("/api/v1/projects/Test", headers=api_env.auth(),
                                 json={"name": "Thesis"}).json()
    assert (after["name"], after["path"]) == ("Thesis", before["path"])
    on_disk = json.loads((Path(before["path"]) / "project.json").read_text(encoding="utf-8"))
    assert on_disk["name"] == "Thesis"


def test_renaming_a_project_to_a_name_in_use_is_refused_with_409(api_env, tmp_path):
    api_env.client.post("/api/v1/projects", headers=api_env.auth(),
                        json={"name": "Other", "path": str(tmp_path / "other")})
    r = api_env.client.patch("/api/v1/projects/Test", headers=api_env.auth(),
                             json={"name": "other"})
    assert r.status_code == 409 and r.json()["detail"] == "a project named other already exists"


def test_renaming_a_project_to_its_own_name_in_another_letter_case_is_allowed(api_env):
    r = api_env.client.patch("/api/v1/projects/Test", headers=api_env.auth(),
                             json={"name": "TEST"})
    assert (r.status_code, r.json()["name"]) == (200, "TEST")


def test_a_renamed_project_keeps_its_jobs_and_names_it_on_them(api_env):
    api_env.submit(2, set_name="pair")
    api_env.client.patch("/api/v1/projects/Test", headers=api_env.auth(), json={"name": "Thesis"})
    listed = api_env.client.get("/api/v1/jobs", headers=api_env.auth(),
                                params={"project": "Thesis"}).json()
    assert (listed["total"], {j["project_name"] for j in listed["items"]}) == (2, {"Thesis"})


def test_a_project_counts_its_jobs_and_its_sets(api_env):
    api_env.submit(2, set_name="pair")
    project = api_env.client.get("/api/v1/projects/Test", headers=api_env.auth()).json()
    assert (project["job_count"], project["set_count"]) == (2, 1)


def test_renaming_a_project_announces_a_project_event(api_env):
    seq_before = api_env.ctx.bus.publish("job", {})  # a marker: events after it are the rename's
    api_env.client.patch("/api/v1/projects/Test", headers=api_env.auth(), json={"name": "Thesis"})
    kinds = [kind for seq, kind, _ in api_env.ctx.bus._backlog
             if seq > int(seq_before.split(":")[1])]
    assert kinds == ["project"]


def test_a_job_names_the_jobs_it_waits_for_in_the_order_of_depends_on(api_env):
    first, second = (j["job_id"] for j in api_env.submit(2, set_name="pair")["jobs"])
    after = api_env.submit(1, after=[second, first])["jobs"][0]
    shown = api_env.client.get(f"/api/v1/jobs/{after['job_id']}", headers=api_env.auth()).json()
    assert (shown["depends_on"], shown["depends_on_names"]) == (
        [second, first], ["water-2", "water-1"])


def test_creating_a_project_sends_a_project_event(api_env, tmp_path):
    seq_before = api_env.ctx.bus.publish("job", {})
    r = api_env.client.post("/api/v1/projects", headers=api_env.auth(),
                            json={"name": "New", "path": str(tmp_path / "new")})
    events = [(kind, data) for seq, kind, data in api_env.ctx.bus._backlog
              if seq > int(seq_before.split(":")[1])]
    assert (r.status_code, [(kind, data["name"]) for kind, data in events]) == (
        201, [("project", "New")])


def test_registering_a_project_sends_a_project_event(api_env, tmp_path):
    folder = tmp_path / "elsewhere"
    api_env.ctx.storage.create_project("Elsewhere", folder, route="cli")
    seq_before = api_env.ctx.bus.publish("job", {})
    r = api_env.client.post("/api/v1/projects/register", headers=api_env.auth(),
                            json={"path": str(folder)})
    events = [(kind, data["name"]) for seq, kind, data in api_env.ctx.bus._backlog
              if seq > int(seq_before.split(":")[1])]
    assert (r.status_code, events) == (200, [("project", "Elsewhere")])


def test_the_service_names_the_folder_new_projects_go_in(api_env):
    from qchem_workbench.service.home import default_projects_folder

    service = api_env.client.get("/api/v1/service", headers=api_env.auth()).json()
    assert service["default_projects_folder"] == str(default_projects_folder())


# The researcher's IR data saved with a job -----------------------------------------------------

PEAKS_BODY = {"peaks": [{"wavenumber": 1715, "label": "C=O", "intensity": "s"}], "trace": None,
              "scale_factor": 0.9688, "fwhm": 10.0, "base_updated_at": None}


def test_measured_peaks_saved_through_the_api_survive_a_service_restart(api_env_factory):
    first = api_env_factory()
    job_id = first.submit(1)["jobs"][0]["job_id"]
    r = first.client.put(f"/api/v1/jobs/{job_id}/ir-annotations", json=PEAKS_BODY,
                         headers=first.auth())
    assert r.status_code == 200, r.text
    first.close()
    again = api_env_factory(folder=first.folder)
    body = again.client.get(f"/api/v1/jobs/{job_id}/ir-annotations", headers=again.auth()).json()
    assert (body["peaks"], body["scale_factor"], body["fwhm"], body["route"]) == (
        [{"wavenumber": 1715.0, "label": "C=O", "intensity": "s"}], 0.9688, 10.0, "cli")


def test_a_jobs_annotations_are_refused_with_404_for_an_unknown_job(api_env):
    r = api_env.client.get("/api/v1/jobs/job-unknown/ir-annotations", headers=api_env.auth())
    assert r.status_code == 404


def test_a_job_without_saved_ir_data_answers_an_empty_record(api_env):
    job_id = api_env.submit(1)["jobs"][0]["job_id"]
    body = api_env.client.get(f"/api/v1/jobs/{job_id}/ir-annotations",
                              headers=api_env.auth()).json()
    assert (body["peaks"], body["trace"], body["updated_at"]) == ([], None, None)


def test_a_saved_trace_over_twenty_thousand_points_is_refused_with_413_and_the_reason(api_env):
    job_id = api_env.submit(1)["jobs"][0]["job_id"]
    trace = {"name": "big.csv", "kind": "absorbance", "x": [1000.0] * 20001, "y": [0.5] * 20001}
    r = api_env.client.put(f"/api/v1/jobs/{job_id}/ir-annotations",
                           json={**PEAKS_BODY, "trace": trace}, headers=api_env.auth())
    assert r.status_code == 413 and "at most 20000 points" in r.json()["detail"]


def test_a_saved_trace_with_fewer_values_than_wavenumbers_is_refused_with_422(api_env):
    job_id = api_env.submit(1)["jobs"][0]["job_id"]
    trace = {"name": "t.csv", "kind": "absorbance", "x": [1000.0, 1002.0], "y": [0.5]}
    r = api_env.client.put(f"/api/v1/jobs/{job_id}/ir-annotations",
                           json={**PEAKS_BODY, "trace": trace}, headers=api_env.auth())
    assert r.status_code == 422 and "2 wavenumbers but 1 values" in r.json()["detail"]


def test_a_rerun_job_starts_without_the_originals_measured_peaks(api_env):
    job_id = api_env.submit(1)["jobs"][0]["job_id"]
    api_env.client.put(f"/api/v1/jobs/{job_id}/ir-annotations", json=PEAKS_BODY,
                       headers=api_env.auth())
    rerun = api_env.client.post(f"/api/v1/jobs/{job_id}/rerun", json={},
                                headers=api_env.auth()).json()["jobs"][0]["job_id"]
    body = api_env.client.get(f"/api/v1/jobs/{rerun}/ir-annotations",
                              headers=api_env.auth()).json()
    assert body["peaks"] == []


def test_a_save_based_on_an_older_record_is_refused_with_409_and_changes_nothing(api_env):
    job_id = api_env.submit(1)["jobs"][0]["job_id"]
    url = f"/api/v1/jobs/{job_id}/ir-annotations"
    first = api_env.client.put(url, json=PEAKS_BODY, headers=api_env.auth()).json()
    api_env.client.put(url, json={**PEAKS_BODY, "peaks": [],
                                  "base_updated_at": first["updated_at"]},
                       headers=api_env.auth())
    stale = api_env.client.put(url, json={**PEAKS_BODY, "scale_factor": 0.9,
                                          "base_updated_at": first["updated_at"]},
                               headers=api_env.auth())
    saved = api_env.client.get(url, headers=api_env.auth()).json()
    assert (stale.status_code, "another window or the command line" in stale.json()["detail"],
            saved["peaks"], saved["scale_factor"]) == (409, True, [], 0.9688)


def test_a_save_records_the_interface_route_for_a_browser_and_the_actor_for_the_command_line(
        api_env):
    job_id = api_env.submit(1)["jobs"][0]["job_id"]
    url = f"/api/v1/jobs/{job_id}/ir-annotations"
    browser = api_env.browser().put(url, json=PEAKS_BODY).json()
    cli = api_env.client.put(url, json={**PEAKS_BODY, "base_updated_at": browser["updated_at"]},
                             headers=api_env.auth("claude-code")).json()
    assert [(browser["route"], browser["actor"]), (cli["route"], cli["actor"])] == [
        ("interface", None), ("cli", "claude-code")]


def test_a_browser_save_without_this_services_origin_is_refused_with_403(api_env):
    job_id = api_env.submit(1)["jobs"][0]["job_id"]
    r = api_env.browser().put(f"/api/v1/jobs/{job_id}/ir-annotations", json=PEAKS_BODY,
                              headers={"Origin": "http://elsewhere.example"})
    assert r.status_code == 403


def test_a_submission_whose_starting_record_bonds_an_atom_it_does_not_have_is_refused_with_422(
        demo_env):
    exported = _edited(demo_env, ["scene name edited water"])
    start = {**exported["start"], "bonds": [[0, 99, 1.0]]}
    r = _submit_edited(demo_env, _edited_input(exported, start=start))
    assert r.status_code == 422
    assert r.json()["detail"].endswith(
        "molecules.0.edit_start: the starting structure is not one the 3D editor can open: "
        "bonds[0] is [0, 99, 1], and atom index 99 is outside 0 to 2 for a structure of 3 atoms")


# The researcher's UV-Vis data and a job's spectra ----------------------------------------------

def _uv_put(env, job_id, **fields):
    body = {"bands": [], "trace": None, "fwhm_ev": 0.3, "shift_ev": 0.0, "axis": "nm",
            "base_updated_at": None, **fields}
    return env.client.put(f"/api/v1/jobs/{job_id}/uv-vis-annotations", json=body,
                          headers=env.auth())


def _spectrum(env, job_id, kind="uv-vis", fmt="csv"):
    return env.client.get(f"/api/v1/jobs/{job_id}/spectrum",
                          params={"kind": kind, "format": fmt}, headers=env.auth())


def test_the_methods_paragraph_uses_the_width_and_shift_saved_with_the_job(
        api_env_with_uv_result):
    env, job_id = api_env_with_uv_result
    _uv_put(env, job_id, fwhm_ev=0.4, shift_ev=0.1)
    text = env.client.get(f"/api/v1/jobs/{job_id}/result",
                          headers=env.auth()).json()["summary"]["methods_paragraph"]
    assert "0.4 eV full width" in text and "+0.1 eV" in text


def test_the_uv_vis_csv_export_states_the_saved_width_in_its_header(api_env_with_uv_result):
    env, job_id = api_env_with_uv_result
    r = _spectrum(env, job_id)
    assert r.headers["content-type"].startswith("text/csv")
    assert "# Gaussian broadening, FWHM 0.3 eV, on the energy axis" in r.text


def test_the_uv_vis_jcamp_export_is_served_as_jcamp_dx(api_env_with_uv_result):
    env, job_id = api_env_with_uv_result
    r = _spectrum(env, job_id, fmt="jcamp")
    assert r.headers["content-type"].startswith("chemical/x-jcamp-dx")
    assert "##XUNITS=NANOMETERS" in r.text and "##YUNITS=MOLAR ABSORPTIVITY" in r.text


def test_a_uv_vis_spectrum_of_a_job_without_excited_states_is_404_with_the_reason(
        api_env, completed_result):
    job_id = _finished_water(api_env, completed_result)
    r = _spectrum(api_env, job_id)
    assert (r.status_code, r.json()["detail"]) == (
        404, "water-1 has no UV-Vis spectrum: it has no computed excited states")


def test_a_uv_vis_spectrum_of_a_job_whose_ground_state_was_unstable_is_404(
        api_env, completed_result):
    from qchem_workbench.core.result import Failure

    unstable = completed_result.model_copy(update={
        "status": "failed", "ground_state_complete": True,
        "failure": Failure(reason="ground_state_unstable",
                           message="the restricted ground state is unstable")})
    job_id = _finished_water(api_env, unstable)
    r = _spectrum(api_env, job_id)
    assert r.status_code == 404 and "has no UV-Vis spectrum" in r.json()["detail"]


def test_the_ir_spectrum_export_states_the_saved_scale_factor(api_env, completed_result):
    job_id = _finished_water(api_env, completed_result)
    api_env.client.put(f"/api/v1/jobs/{job_id}/ir-annotations", json=PEAKS_BODY,
                       headers=api_env.auth())
    lines = _spectrum(api_env, job_id, kind="ir").text.splitlines()
    assert lines[1:3] == ["# Scale factor 0.9688 (saved with the job by the researcher)",
                          "# Lorentzian line width 10 cm-1 (full width at half maximum)"]


def test_a_spectrum_of_an_unknown_job_is_404(api_env):
    assert _spectrum(api_env, "job-unknown").status_code == 404


def test_a_job_without_saved_uv_vis_data_answers_the_default_width_and_no_shift(api_env):
    job_id = api_env.submit(1)["jobs"][0]["job_id"]
    body = api_env.client.get(f"/api/v1/jobs/{job_id}/uv-vis-annotations",
                              headers=api_env.auth()).json()
    assert (body["bands"], body["fwhm_ev"], body["shift_ev"], body["updated_at"]) == (
        [], 0.3, 0.0, None)


def test_saved_uv_vis_bands_read_back_through_the_api_with_the_route(api_env):
    job_id = api_env.submit(1)["jobs"][0]["job_id"]
    r = _uv_put(api_env, job_id, bands=[{"wavelength_nm": 254, "epsilon": 12000,
                                         "label": "benzenoid"}], shift_ev=-0.2)
    assert r.status_code == 200, r.text
    body = api_env.client.get(f"/api/v1/jobs/{job_id}/uv-vis-annotations",
                              headers=api_env.auth()).json()
    assert (body["bands"], body["shift_ev"], body["route"]) == (
        [{"wavelength_nm": 254.0, "epsilon": 12000.0, "label": "benzenoid"}], -0.2, "cli")


def test_a_uv_vis_width_of_zero_is_refused_with_422_and_the_reason(api_env):
    job_id = api_env.submit(1)["jobs"][0]["job_id"]
    r = _uv_put(api_env, job_id, fwhm_ev=0.0)
    assert r.status_code == 422 and "between 0.01 and 2 eV" in r.json()["detail"]


def test_a_saved_uv_vis_trace_over_twenty_thousand_points_is_refused_with_413(api_env):
    job_id = api_env.submit(1)["jobs"][0]["job_id"]
    trace = {"name": "big.csv", "kind": "absorbance", "x_nm": [300.0] * 20001,
             "y": [0.5] * 20001}
    r = _uv_put(api_env, job_id, trace=trace)
    assert r.status_code == 413 and "at most 20000 points" in r.json()["detail"]


def test_uv_vis_data_of_an_unknown_job_is_refused_with_404(api_env):
    assert _uv_put(api_env, "job-unknown").status_code == 404


def test_a_uv_vis_save_based_on_an_older_record_is_refused_with_409(api_env):
    job_id = api_env.submit(1)["jobs"][0]["job_id"]
    first = _uv_put(api_env, job_id, base_updated_at=None).json()
    _uv_put(api_env, job_id, fwhm_ev=0.5, base_updated_at=first["updated_at"])
    stale = _uv_put(api_env, job_id, fwhm_ev=0.2, base_updated_at=first["updated_at"])
    saved = api_env.client.get(f"/api/v1/jobs/{job_id}/uv-vis-annotations",
                               headers=api_env.auth()).json()
    assert (stale.status_code, saved["fwhm_ev"]) == (409, 0.5)


def test_a_uv_vis_save_without_base_updated_at_is_refused_with_422_and_saves_nothing(api_env):
    job_id = api_env.submit(1)["jobs"][0]["job_id"]
    body = {"bands": [], "trace": None, "fwhm_ev": 0.5, "shift_ev": 0.0, "axis": "nm"}
    r = api_env.client.put(f"/api/v1/jobs/{job_id}/uv-vis-annotations", json=body,
                           headers=api_env.auth())
    saved = api_env.client.get(f"/api/v1/jobs/{job_id}/uv-vis-annotations",
                               headers=api_env.auth()).json()
    assert (r.status_code, saved["fwhm_ev"], saved["updated_at"]) == (422, 0.3, None)


def test_the_methods_route_lists_cam_b3lyp_for_uv_vis_and_not_for_ground_states(api_env):
    data = api_env.client.get("/api/v1/methods", headers=api_env.auth()).json()
    assert "cam-b3lyp" in [m["name"] for m in data["uv_vis_methods"]]
    assert "cam-b3lyp" not in [m["name"] for m in data["methods"]]
    assert {r["name"] for r in data["uv_vis_refused"]} == {"r2scan-3c", "wb97x-v"}
    assert {"name": "water", "epsilon": 78.3553, "refractive_index": 1.3328} in data["solvents"]
    assert (data["uv_vis_defaults"]["fwhm_ev"]["value"],
            data["uv_vis_defaults"]["fwhm_ev"]["provisional"]) == (0.3, True)


def test_the_methods_route_gives_each_uv_vis_default_a_plain_label(api_env):
    data = api_env.client.get("/api/v1/methods", headers=api_env.auth()).json()
    assert (data["uv_vis_defaults"]["pcm_lebedev_order"]["label"]
            == "UV-Vis cavity Lebedev grid order")
    assert all(d["label"].startswith("UV-Vis ") for d in data["uv_vis_defaults"].values())


def test_a_uv_vis_trace_with_a_wavelength_of_zero_is_refused_with_422(api_env):
    job_id = api_env.submit(1)["jobs"][0]["job_id"]
    trace = {"name": "t.csv", "kind": "absorbance", "x_nm": [0.0, 300.0], "y": [0.1, 0.2]}
    assert _uv_put(api_env, job_id, trace=trace).status_code == 422


# A job's UV-Vis step as the job screen describes it --------------------------------------------

def _submit_with_uv_vis(env, step: str | None):
    text = ('[calculation]\ntask = "single-point"\nmethod = "hf"\nbasis = "def2-svp"\n'
            + (f"\n[calculation.uv_vis]\n{step}\n" if step is not None else "")
            + '\n[[molecule]]\nname = "water"\nxyz = """\n3\nwater\n'
              'O 0.0 0.0 0.1173\nH 0.0 0.7572 -0.4692\nH 0.0 -0.7572 -0.4692\n"""\n')
    r = env.client.post("/api/v1/submissions", headers=env.auth(), json={
        "project": env.project_id, "input_toml": text, "target": "stub"})
    assert r.status_code == 201, r.text
    return env.client.get(f"/api/v1/jobs/{r.json()['jobs'][0]['job_id']}",
                          headers=env.auth()).json()


def test_a_job_with_a_solvated_uv_vis_step_describes_it_in_uv_vis_display(demo_env):
    job = _submit_with_uv_vis(demo_env, 'solvent = "ethanol"')
    assert job["uv_vis_display"] == (
        "UV-Vis, 10 singlet states, CAM-B3LYP/def2-TZVP, in ethanol (IEF-PCM)")


def test_a_job_without_a_uv_vis_step_has_no_uv_vis_display(demo_env):
    assert _submit_with_uv_vis(demo_env, None)["uv_vis_display"] is None
