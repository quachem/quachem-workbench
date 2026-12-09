import threading
import time
from pathlib import Path

from conftest import IMAGE_ID, browser_login, hpc_body
from remote_fakes import PASSWORD

ROOT = "/home/clg_test/qcw"
SIF = f"{ROOT}/images/qcw-engine-cccccccccccc.sif"


def _target(env, name="hpc", headers=None):
    r = env.client.get("/api/v1/targets", headers=headers or env.auth())
    return next(t for t in r.json() if t["name"] == name)


def _until(check, what, seconds=20.0):
    deadline = time.monotonic() + seconds
    while time.monotonic() < deadline:
        value = check()
        if value:
            return value
        time.sleep(0.02)
    raise AssertionError(f"{what} did not happen within {seconds} s")


def _image(env, state):
    def check():
        image = _target(env)["image"]
        return image if image["state"] == state else None
    return _until(check, f"the image state {state!r}")


def _prompts(browser):
    return _until(lambda: browser.get("/api/v1/auth/prompts").json(), "a login prompt")


def _connected(env, cluster, *, engine="stub"):
    browser = env.browser()
    assert browser.post("/api/v1/targets", json=hpc_body(cluster, engine=engine)
                        ).status_code == 201
    browser.post("/api/v1/targets/hpc/connect")
    browser_login(browser, "hpc")
    return browser


# Creating and removing targets ----------------------------------------------------------------

def test_creating_a_slurm_target_saves_it_and_makes_its_command_line_jobs_need_approval(
        api_remote):
    env, cluster = api_remote
    r = env.client.post("/api/v1/targets", json=hpc_body(cluster),
                        headers=env.auth("agent-1"))
    assert r.status_code == 201
    assert r.json()["connection"]["summary"] == "disconnected"
    assert "hpc" in env.ctx.settings.load().approval.targets_requiring_approval
    saved = env.ctx.home.targets.read_text(encoding="utf-8")
    assert '"name": "hpc"' in saved


def test_a_second_target_with_the_same_name_is_refused(api_remote):
    env, cluster = api_remote
    env.client.post("/api/v1/targets", json=hpc_body(cluster), headers=env.auth())
    r = env.client.post("/api/v1/targets", json=hpc_body(cluster), headers=env.auth())
    assert r.status_code == 409


def test_a_remote_target_is_refused_when_the_service_has_no_remote_services(api_env, cluster):
    r = api_env.client.post("/api/v1/targets", json=hpc_body(cluster),
                            headers=api_env.auth())
    assert (r.status_code, r.json()["reason"]) == (503, "engine_unavailable")
    assert "hpc" not in api_env.ctx.manager.targets


def _finished_on_hpc(env, cluster) -> str:
    """A job run on the stub Slurm target hpc (root /home/clg_test/qcw) to its result."""
    browser = _connected(env, cluster)
    job_id = env.submit(target="hpc")["jobs"][0]["job_id"]
    browser.post(f"/api/v1/approvals/{job_id}/approve")
    env.tick()
    cluster.finish(cluster.slurm_id_of(job_id), write_result=False)
    for _ in range(10):
        env.tick(seconds=120)
    return job_id


def _job(env, job_id):
    return env.client.get(f"/api/v1/jobs/{job_id}", headers=env.auth()).json()


def test_a_remote_job_names_its_folder_on_the_host(api_remote):
    env, cluster = api_remote
    job_id = _finished_on_hpc(env, cluster)
    assert _job(env, job_id)["remote_folder"] == f"{ROOT}/jobs/{job_id}"


def test_a_remote_job_not_yet_handed_over_has_no_folder_on_the_host(api_remote):
    env, cluster = api_remote
    env.client.post("/api/v1/targets", json=hpc_body(cluster), headers=env.auth())
    [job] = env.submit(target="hpc")["jobs"]
    assert job["remote_folder"] is None


def test_changing_the_targets_root_after_a_job_finished_leaves_its_folder_unchanged(
        api_remote):
    env, cluster = api_remote
    job_id = _finished_on_hpc(env, cluster)
    moved = {**hpc_body(cluster)["remote"], "remote_root": "/home/clg_test/elsewhere"}
    assert env.client.patch("/api/v1/targets/hpc", json={"remote": moved},
                            headers=env.auth()).status_code == 200
    assert _job(env, job_id)["remote_folder"] == f"{ROOT}/jobs/{job_id}"


def test_a_removed_target_keeps_the_folder_of_its_finished_job(api_remote):
    env, cluster = api_remote
    job_id = _finished_on_hpc(env, cluster)
    assert env.client.delete("/api/v1/targets/hpc", headers=env.auth()).status_code == 204
    assert _job(env, job_id)["remote_folder"] == f"{ROOT}/jobs/{job_id}"


def test_a_local_job_has_no_folder_on_a_host(api_env):
    [job] = api_env.submit()["jobs"]
    assert job["remote_folder"] is None


def test_removing_a_target_with_queued_jobs_is_refused(api_remote):
    env, cluster = api_remote
    env.client.post("/api/v1/targets", json=hpc_body(cluster), headers=env.auth())
    env.submit(target="hpc")
    r = env.client.delete("/api/v1/targets/hpc", headers=env.auth())
    assert r.status_code == 409
    assert "hpc" in env.ctx.manager.targets


def test_the_local_target_cannot_be_removed(api_remote):
    env, _ = api_remote
    assert env.client.delete("/api/v1/targets/local", headers=env.auth()).status_code == 409


def test_removing_a_target_without_open_jobs_forgets_it_in_the_file_the_manager_and_the_hub(
        api_remote):
    env, cluster = api_remote
    env.client.post("/api/v1/targets", json=hpc_body(cluster), headers=env.auth())
    r = env.client.delete("/api/v1/targets/hpc", headers=env.auth())
    assert r.status_code == 204
    assert [t["name"] for t in env.client.get("/api/v1/targets",
                                              headers=env.auth()).json()] == ["local"]
    assert '"hpc"' not in env.ctx.home.targets.read_text(encoding="utf-8")
    assert "hpc" not in env.ctx.manager.executors
    assert env.ctx.remote.hub.names() == []


def test_changing_the_engine_and_remote_settings_of_a_target_reaches_the_hub(api_remote):
    env, cluster = api_remote
    body = hpc_body(cluster)
    env.client.post("/api/v1/targets", json=body, headers=env.auth())
    remote = {**body["remote"], "poll_seconds": 300.0, "max_poll_seconds": 900.0}
    r = env.client.patch("/api/v1/targets/hpc", json={"engine": "real", "remote": remote},
                         headers=env.auth())
    assert r.status_code == 200
    config = env.ctx.remote.hub.config("hpc")
    assert (config.engine, config.remote.poll_seconds) == ("real", 300.0)
    assert '"poll_seconds": 300.0' in env.ctx.home.targets.read_text(encoding="utf-8")


def test_remote_settings_for_the_local_target_are_refused(api_remote):
    env, cluster = api_remote
    remote = hpc_body(cluster)["remote"]
    r = env.client.patch("/api/v1/targets/local", json={"remote": remote}, headers=env.auth())
    assert r.status_code == 422


# Connecting and login prompts -----------------------------------------------------------------

def test_connecting_from_the_command_line_puts_every_prompt_in_the_browser_only(api_remote):
    env, cluster = api_remote
    env.client.post("/api/v1/targets", json=hpc_body(cluster), headers=env.auth())
    r = env.client.post("/api/v1/targets/hpc/connect", headers=env.auth())
    assert r.status_code == 202
    assert env.client.get("/api/v1/auth/prompts", headers=env.auth()).status_code == 403
    kinds = browser_login(env.browser(), "hpc")
    assert kinds == ["host_key", "keyboard_interactive", "keyboard_interactive"]
    connection = _target(env)["connection"]
    assert (connection["summary"], connection["facts"]["user"]) == ("connected", "clg_test")
    assert len(connection["host_key_fingerprints"]) == 1


def test_a_connect_request_with_an_actor_label_is_refused_and_starts_no_login(api_remote):
    env, cluster = api_remote
    env.client.post("/api/v1/targets", json=hpc_body(cluster), headers=env.auth())
    r = env.client.post("/api/v1/targets/hpc/connect", headers=env.auth("agent-1"))
    assert r.status_code == 403
    assert r.json()["detail"].startswith("A request with an actor label cannot start a login")
    assert env.ctx.remote.hub.broker.pending() == [] and cluster.logins == []
    assert _target(env)["connection"]["summary"] == "disconnected"


def test_an_automation_check_with_an_actor_label_is_refused_and_asks_nothing(api_remote):
    env, cluster = api_remote
    env.client.post("/api/v1/targets", json=hpc_body(cluster), headers=env.auth())
    env.client.post("/api/v1/targets/hpc/automation/key", headers=env.auth(), json={
        "host": "127.0.0.1", "port": cluster.port, "source_addresses": ["127.0.0.1"]})
    r = env.client.post("/api/v1/targets/hpc/automation/check", headers=env.auth("agent-1"))
    assert r.status_code == 403
    assert r.json()["detail"].startswith("A request with an actor label cannot check the "
                                         "automation host")
    assert env.ctx.remote.hub.broker.pending() == []


def test_while_a_prompt_waits_the_command_line_sees_a_count_and_no_prompt_text(api_remote):
    env, cluster = api_remote
    env.client.post("/api/v1/targets", json=hpc_body(cluster), headers=env.auth())
    env.client.post("/api/v1/targets/hpc/connect", headers=env.auth())
    _until(lambda: _target(env)["connection"]["waiting_prompts"], "a waiting prompt")
    connection = _target(env)["connection"]
    assert connection["summary"] == "waiting_for_you"
    assert "SHA256" not in str(connection) and "Password" not in str(connection)


def test_a_prompt_answer_with_the_wrong_number_of_answers_is_refused(api_remote):
    env, cluster = api_remote
    browser = env.browser()
    env.client.post("/api/v1/targets", json=hpc_body(cluster), headers=env.auth())
    browser.post("/api/v1/targets/hpc/connect")
    host_key = _prompts(browser)[0]
    browser.post(f"/api/v1/auth/prompts/{host_key['prompt_id']}/answer",
                 json={"accept_host_key": True})
    password = _until(lambda: [p for p in browser.get("/api/v1/auth/prompts").json()
                               if p["kind"] != "host_key"], "the password prompt")[0]
    r = browser.post(f"/api/v1/auth/prompts/{password['prompt_id']}/answer",
                     json={"responses": ["a", "b"]})
    assert (r.status_code, r.json()["detail"]) == (422, "this prompt needs 1 answer(s), not 2")


def test_a_host_key_prompt_answered_without_a_decision_is_refused(api_remote):
    env, cluster = api_remote
    browser = env.browser()
    env.client.post("/api/v1/targets", json=hpc_body(cluster), headers=env.auth())
    browser.post("/api/v1/targets/hpc/connect")
    prompt = _prompts(browser)[0]
    assert prompt["kind"] == "host_key"
    assert prompt["host_key"]["fingerprint"].startswith("SHA256:")
    r = browser.post(f"/api/v1/auth/prompts/{prompt['prompt_id']}/answer",
                     json={"responses": []})
    assert r.status_code == 422
    assert browser.get("/api/v1/auth/prompts").json()[0]["prompt_id"] == prompt["prompt_id"]


def test_answering_a_prompt_that_no_longer_waits_is_not_found(api_remote):
    env, _ = api_remote
    r = env.browser().post("/api/v1/auth/prompts/no-such-prompt/answer",
                           json={"responses": ["x"]})
    assert r.status_code == 404


def test_cancelling_a_prompt_in_the_browser_ends_the_login_with_the_reason(api_remote):
    env, cluster = api_remote
    browser = env.browser()
    env.client.post("/api/v1/targets", json=hpc_body(cluster), headers=env.auth())
    browser.post("/api/v1/targets/hpc/connect")
    prompt = _prompts(browser)[0]
    assert env.client.post(f"/api/v1/auth/prompts/{prompt['prompt_id']}/cancel",
                           headers=env.auth()).status_code == 403
    assert browser.post(f"/api/v1/auth/prompts/{prompt['prompt_id']}/cancel").status_code == 204
    connection = _until(lambda: (c := _target(env)["connection"])["summary"] == "disconnected"
                        and c, "the login to end")
    assert "cancelled" in connection["last_error"]
    assert cluster.logins == []


def test_removing_a_trusted_host_key_is_browser_only_and_forgets_it(api_remote):
    env, cluster = api_remote
    browser = _connected(env, cluster)
    assert env.client.delete("/api/v1/targets/hpc/host-key",
                             headers=env.auth()).status_code == 403
    r = browser.delete("/api/v1/targets/hpc/host-key")
    assert r.status_code == 200
    assert r.json()["connection"]["host_key_fingerprints"] == []


def test_a_new_login_prompt_sends_one_desktop_alert_that_names_the_target_only(api_remote):
    env, cluster = api_remote
    alerts = []

    class Recorder:
        def status(self):
            return "desktop notifications are on"

        def alert(self, title, message):
            alerts.append((title, message))
    env.ctx.notifier = Recorder()
    env.client.post("/api/v1/targets", json=hpc_body(cluster), headers=env.auth())
    env.client.post("/api/v1/targets/hpc/connect", headers=env.auth())
    _prompts(env.browser())
    _until(lambda: alerts, "a desktop alert")
    time.sleep(0.2)  # more announcements of the same prompt send no second alert
    assert alerts == [("Login needed for hpc",
                       "The workbench window asks for your answer to log in to 127.0.0.1.")]


def test_target_events_carry_the_connection_state(api_remote):
    env, cluster = api_remote
    env.client.post("/api/v1/targets", json=hpc_body(cluster), headers=env.auth())
    env.client.post("/api/v1/targets/hpc/connect", headers=env.auth())
    browser_login(env.browser(), "hpc")

    def summaries():
        found = [p["connection"]["summary"] for kind, p in env.published
                 if kind == "target" and p["name"] == "hpc"]
        return found if found and found[-1] == "connected" else None
    found = _until(summaries, "a connected target event")
    assert "waiting_for_you" in found


def test_a_hub_or_broker_listener_returns_while_another_thread_holds_the_manager_lock(
        api_remote):
    env, cluster = api_remote
    env.client.post("/api/v1/targets", json=hpc_body(cluster), headers=env.auth())
    hub = env.ctx.remote.hub
    held, release = threading.Event(), threading.Event()

    def hold():
        with env.ctx.manager._lock:
            held.set()
            release.wait(10)
    holder = threading.Thread(target=hold)
    holder.start()
    try:
        assert held.wait(5)
        before = len(env.published)
        started = time.monotonic()
        for listener in [*hub.listeners, *hub.broker.listeners,
                         *env.ctx.remote.images.listeners]:
            listener("hpc")
        assert time.monotonic() - started < 0.5
        assert len(env.published) == before  # the work waits on the events thread
    finally:
        release.set()
        holder.join()
    _until(lambda: len(env.published) > before, "the target event after the lock is released")


# Automation host and engine image -------------------------------------------------------------

def test_the_automation_key_route_generates_the_key_and_gives_the_restricted_line(api_remote):
    env, cluster = api_remote
    env.client.post("/api/v1/targets", json=hpc_body(cluster), headers=env.auth())
    r = env.client.post("/api/v1/targets/hpc/automation/key", headers=env.auth(), json={
        "host": "robot.example.org", "source_addresses": ["203.0.113.*"]})
    assert r.status_code == 200
    body = r.json()
    assert body["authorized_keys_line"].startswith(
        f'restrict,from="203.0.113.*",command="{ROOT}/bin/qcw-remote-guard {ROOT} clg_test" '
        "ssh-ed25519 ")
    assert Path(body["key_path"]).is_file()
    assert _target(env)["config"]["remote"]["automation"]["host"] == "robot.example.org"


def test_building_the_image_of_a_stub_engine_target_is_refused(api_remote):
    env, cluster = api_remote
    env.client.post("/api/v1/targets", json=hpc_body(cluster), headers=env.auth())
    r = env.client.post("/api/v1/targets/hpc/image", json={}, headers=env.auth())
    assert r.status_code == 409


def test_an_image_build_cancelled_through_the_api_cancels_its_slurm_job_and_a_retry_builds(
        api_remote):
    env, cluster = api_remote
    _connected(env, cluster, engine="real")
    r = env.client.post("/api/v1/targets/hpc/image", json={"image": "qcw-engine:0.1.0"},
                        headers=env.auth())
    assert r.status_code == 202
    building = _until(lambda: (i := _target(env)["image"])["build_job"] and i, "the build job")
    assert env.client.post("/api/v1/targets/hpc/image", json={},
                           headers=env.auth()).status_code == 409
    assert env.client.post("/api/v1/targets/hpc/image/cancel",
                           headers=env.auth()).status_code == 202
    cancelled = _image(env, "cancelled")
    assert cluster.jobs[building["build_job"]].state == "CANCELLED"
    assert f"scancel {building['build_job']}" in cluster.commands()
    assert cancelled["message"].startswith(f"You cancelled the image build (Slurm job "
                                           f"{building['build_job']}) on 127.0.0.1.")

    def complete_second_build():
        _until(lambda: sum(j.name.startswith("qcw-image-") for j in cluster.jobs.values()) == 2,
               "the second build job")
        cluster.complete_image_build(SIF, IMAGE_ID)
    finisher = threading.Thread(target=complete_second_build)
    finisher.start()
    assert env.client.post("/api/v1/targets/hpc/image", json={"image": "qcw-engine:0.1.0"},
                           headers=env.auth()).status_code == 202
    finisher.join()
    ready = _image(env, "ready")
    assert (ready["reference"], ready["digest"]) == (SIF, IMAGE_ID)


def test_cancelling_when_no_image_build_runs_is_refused(api_remote):
    env, cluster = api_remote
    env.client.post("/api/v1/targets", json=hpc_body(cluster, engine="real"),
                    headers=env.auth())
    r = env.client.post("/api/v1/targets/hpc/image/cancel", headers=env.auth())
    assert r.status_code == 409


# Jobs and secrets -----------------------------------------------------------------------------

def test_a_job_on_a_stub_slurm_target_runs_through_the_api_to_its_result(api_remote):
    env, cluster = api_remote
    browser = _connected(env, cluster)
    job_id = env.submit(target="hpc")["jobs"][0]["job_id"]
    browser.post(f"/api/v1/approvals/{job_id}/approve")
    env.tick()
    slurm_id = cluster.slurm_id_of(job_id)
    cluster.finish(slurm_id, write_result=False)
    for _ in range(10):
        env.tick(seconds=120)
    job = env.client.get(f"/api/v1/jobs/{job_id}", headers=env.auth()).json()
    assert (job["state"], job["outcome"], job["target"]) == ("finished", "completed", "hpc")
    assert env.client.get(f"/api/v1/jobs/{job_id}/result",
                          headers=env.auth()).status_code == 200


def test_no_login_answer_reaches_the_change_log_the_service_log_or_any_event(api_remote):
    env, cluster = api_remote
    _connected(env, cluster)
    home = env.ctx.home.root
    for path in home.rglob("*"):
        if path.is_file():
            assert PASSWORD.encode() not in path.read_bytes(), path
    assert PASSWORD not in str(env.published)


# A removed target leaves nothing behind (Task 13 review, 2026-11-25) ------------------------

def _with_key_and_image_record(env, cluster):
    env.client.post("/api/v1/targets", json=hpc_body(cluster, engine="real"),
                    headers=env.auth())
    env.client.post("/api/v1/targets/hpc/automation/key", headers=env.auth(), json={
        "host": "robot.example.org", "source_addresses": ["203.0.113.*"]})
    env.ctx.remote.images._set("hpc", "failed", "apptainer build exited with code 1.")
    folder = env.ctx.remote.hub.targets_dir / "hpc"
    assert (folder / "automation_ed25519").is_file() and (folder / "image-build.json").is_file()
    return folder


def test_a_target_created_again_after_its_removal_starts_with_no_key_or_image_record(
        api_remote):
    env, cluster = api_remote
    folder = _with_key_and_image_record(env, cluster)
    assert env.client.delete("/api/v1/targets/hpc", headers=env.auth()).status_code == 204
    assert not folder.exists()
    assert env.client.post("/api/v1/targets", json=hpc_body(cluster, engine="real"),
                           headers=env.auth()).status_code == 201
    target = _target(env)
    assert target["config"]["remote"]["automation"] is None
    assert (target["image"]["state"], target["image"]["build_job"]) == ("missing", None)
    assert not (folder / "automation_ed25519").exists()


def test_a_folder_left_by_an_earlier_target_is_cleared_when_the_name_is_added_again(
        api_remote):
    env, cluster = api_remote
    folder = env.ctx.remote.hub.targets_dir / "hpc"
    folder.mkdir(parents=True)
    (folder / "image-build.json").write_text('{"state": "ready"}', encoding="utf-8")
    env.client.post("/api/v1/targets", json=hpc_body(cluster, engine="real"),
                    headers=env.auth())
    assert _target(env)["image"]["state"] == "missing"


def test_removing_a_target_while_its_image_builds_is_refused(api_remote):
    env, cluster = api_remote
    env.client.post("/api/v1/targets", json=hpc_body(cluster, engine="real"),
                    headers=env.auth())
    env.ctx.remote.images._set("hpc", "building", "Building.", build_job="4242")
    r = env.client.delete("/api/v1/targets/hpc", headers=env.auth())
    assert r.status_code == 409 and "cancel the build first" in r.json()["detail"]
    assert "hpc" in env.ctx.manager.targets


def test_the_removal_log_never_holds_the_automation_key(api_remote, caplog, monkeypatch):
    import logging
    import shutil

    env, cluster = api_remote
    folder = _with_key_and_image_record(env, cluster)
    secret = (folder / "automation_ed25519").read_text(encoding="utf-8")

    def refuse(path, *args, **kwargs):
        raise PermissionError(13, "Access is denied", str(path))
    monkeypatch.setattr(shutil, "rmtree", refuse)
    caplog.set_level(logging.DEBUG)
    assert env.client.delete("/api/v1/targets/hpc", headers=env.auth()).status_code == 204
    assert "could not be deleted (Access is denied)" in caplog.text
    assert secret.splitlines()[1] not in caplog.text


def test_a_link_in_place_of_a_target_folder_is_removed_without_following_it(tmp_path):
    import pytest

    from qchem_workbench.remote.hub import ConnectionHub

    outside = tmp_path / "outside"
    outside.mkdir()
    (outside / "keep.txt").write_text("not the workbench's", encoding="utf-8")
    hub = ConnectionHub(tmp_path / "remote", user_known_hosts=None)
    try:
        try:
            (hub.targets_dir / "hpc").symlink_to(outside, target_is_directory=True)
        except OSError:
            pytest.skip("this account cannot create symbolic links")
        inner = hub.target_dir("ws")
        (inner / "link").symlink_to(outside, target_is_directory=True)
        hub.remove_data("hpc")
        hub.remove_data("ws")
        assert not (hub.targets_dir / "hpc").exists() and not inner.exists()
        assert (outside / "keep.txt").read_text(encoding="utf-8") == "not the workbench's"
        with pytest.raises(ValueError, match="not a target name"):
            hub.remove_data("../outside")
    finally:
        hub.close()


def test_a_junction_in_place_of_a_target_folder_is_removed_without_following_it(tmp_path):
    import os

    import pytest

    from qchem_workbench.remote.hub import ConnectionHub

    if os.name != "nt":
        pytest.skip("junctions are a Windows feature")
    import _winapi

    outside = tmp_path / "outside"
    outside.mkdir()
    (outside / "keep.txt").write_text("not the workbench", encoding="utf-8")
    hub = ConnectionHub(tmp_path / "remote", user_known_hosts=None)
    try:
        _winapi.CreateJunction(str(outside), str(hub.targets_dir / "hpc"))
        hub.remove_data("hpc")
        assert not os.path.lexists(hub.targets_dir / "hpc")
        assert (outside / "keep.txt").read_text(encoding="utf-8") == "not the workbench"
    finally:
        hub.close()


def test_the_guide_order_of_connect_key_and_guard_keeps_one_interactive_login(api_remote):
    env, cluster = api_remote
    _connected(env, cluster)
    r = env.client.post("/api/v1/targets/hpc/automation/key", headers=env.auth(), json={
        "host": "127.0.0.1", "port": cluster.port, "source_addresses": ["127.0.0.1"]})
    assert r.status_code == 200
    assert _target(env)["connection"]["summary"] == "connected"
    r = env.client.post("/api/v1/targets/hpc/automation/guard", headers=env.auth())
    assert (r.status_code, r.json()["guard_installed"], r.json()["guard_version"]) == (
        200, True, 3)
    assert cluster.path(f"{ROOT}/bin/qcw-remote-guard").is_file()
    assert cluster.logins == ["interactive"]


# Requests with an actor label never set up remote access (Plan 3 review, round 2) ------------

def test_an_automation_key_request_with_an_actor_label_is_refused_and_makes_no_key(api_remote):
    env, cluster = api_remote
    env.client.post("/api/v1/targets", json=hpc_body(cluster), headers=env.auth())
    r = env.client.post("/api/v1/targets/hpc/automation/key", headers=env.auth("agent-1"),
                        json={"host": "robot.example.org", "source_addresses": ["203.0.113.*"]})
    assert r.status_code == 403
    assert r.json()["detail"].startswith("A request with an actor label cannot create or "
                                         "replace the automation key.")
    assert not (env.ctx.remote.hub.targets_dir / "hpc" / "automation_ed25519").exists()


def test_an_image_build_with_an_actor_label_is_refused(api_remote):
    env, cluster = api_remote
    env.client.post("/api/v1/targets", json=hpc_body(cluster, engine="real"),
                    headers=env.auth())
    r = env.client.post("/api/v1/targets/hpc/image", json={}, headers=env.auth("agent-1"))
    assert r.status_code == 403
    assert _target(env)["image"]["state"] == "missing"


def test_a_change_of_remote_settings_with_an_actor_label_is_refused_but_other_changes_pass(
        api_remote):
    env, cluster = api_remote
    body = hpc_body(cluster)
    env.client.post("/api/v1/targets", json=body, headers=env.auth())
    r = env.client.patch("/api/v1/targets/hpc", json={"remote": body["remote"]},
                         headers=env.auth("agent-1"))
    assert r.status_code == 403
    r = env.client.patch("/api/v1/targets/hpc", json={"max_concurrent": 2},
                         headers=env.auth("agent-1"))
    assert (r.status_code, r.json()["config"]["max_concurrent"]) == (200, 2)


def test_a_refused_key_regeneration_keeps_the_key_that_is_there(api_remote):
    env, cluster = api_remote
    env.client.post("/api/v1/targets", json=hpc_body(cluster), headers=env.auth())
    first = env.client.post("/api/v1/targets/hpc/automation/key", headers=env.auth(), json={
        "host": "robot.example.org", "source_addresses": ["203.0.113.*"]}).json()
    key = Path(first["key_path"])
    before = key.read_bytes()
    r = env.client.post("/api/v1/targets/hpc/automation/key", headers=env.auth(), json={
        "host": "robot.example.org", "source_addresses": ["not an address"],
        "regenerate": True})
    assert r.status_code == 422
    assert key.read_bytes() == before
    again = env.client.post("/api/v1/targets/hpc/automation/key", headers=env.auth(), json={
        "host": "robot.example.org", "source_addresses": ["203.0.113.*"], "regenerate": True})
    assert again.status_code == 200 and again.json()["fingerprint"] != first["fingerprint"]
    assert not key.with_name("automation_ed25519.new").exists()


# Settings that locate open jobs, and a creation that fails (Plan 3 review, round 2) ----------

def test_moving_a_target_with_open_jobs_is_refused_and_other_changes_pass(api_remote):
    env, cluster = api_remote
    body = hpc_body(cluster)
    env.client.post("/api/v1/targets", json=body, headers=env.auth())
    job_id = env.submit(target="hpc")["jobs"][0]["job_id"]
    moved = {**body["remote"], "remote_root": "/home/clg_test/elsewhere"}
    r = env.client.patch("/api/v1/targets/hpc", json={"remote": moved}, headers=env.auth())
    assert r.status_code == 409
    assert r.json()["detail"] == (
        "target hpc has 1 queued or running job(s), and a change of remote.remote_root "
        "would lose track of where their files and results are; let them finish or cancel "
        "them, then change it")
    assert env.ctx.remote.hub.config("hpc").remote.remote_root == "/home/clg_test/qcw"
    slower = {**body["remote"], "poll_seconds": 300.0, "max_poll_seconds": 900.0}
    assert env.client.patch("/api/v1/targets/hpc", json={"remote": slower},
                            headers=env.auth()).status_code == 200
    r = env.client.patch("/api/v1/targets/hpc", json={"engine": "real"}, headers=env.auth())
    assert (r.status_code, "engine" in r.json()["detail"]) == (409, True)
    env.client.post(f"/api/v1/jobs/{job_id}/cancel", headers=env.auth())
    assert env.client.patch("/api/v1/targets/hpc", json={"remote": moved},
                            headers=env.auth()).status_code == 200


def test_an_automation_user_unlike_the_jobs_user_is_refused_while_jobs_are_open(api_remote):
    env, cluster = api_remote
    env.client.post("/api/v1/targets", json=hpc_body(cluster), headers=env.auth())
    env.submit(target="hpc")
    r = env.client.post("/api/v1/targets/hpc/automation/key", headers=env.auth(), json={
        "host": "robot.example.org", "username": "robot_user",
        "source_addresses": ["203.0.113.*"]})
    assert r.status_code == 409 and "remote.automation.username" in r.json()["detail"]
    r = env.client.post("/api/v1/targets/hpc/automation/key", headers=env.auth(), json={
        "host": "robot.example.org", "source_addresses": ["203.0.113.*"]})
    assert r.status_code == 200


def test_a_creation_whose_approval_limits_cannot_be_saved_leaves_no_target(api_remote,
                                                                          monkeypatch):
    import errno

    env, cluster = api_remote

    def full(**changes):
        raise OSError(errno.ENOSPC, "No space left on device", str(env.ctx.home.settings))
    monkeypatch.setattr(env.ctx.settings, "update", full)
    r = env.client.post("/api/v1/targets", json=hpc_body(cluster), headers=env.auth())
    assert (r.status_code, r.json()["reason"]) == (507, "storage_full")
    assert "hpc" not in env.ctx.manager.targets
    assert env.ctx.remote.hub.names() == []
    assert not env.ctx.home.targets.exists()


def test_an_image_reference_that_starts_with_a_dash_is_refused_before_docker(api_remote):
    env, cluster = api_remote
    env.client.post("/api/v1/targets", json=hpc_body(cluster, engine="real"),
                    headers=env.auth())
    r = env.client.post("/api/v1/targets/hpc/image", json={"image": "--privileged"},
                        headers=env.auth())
    assert r.status_code == 422 and "image" in r.json()["detail"]
    assert _target(env)["image"]["state"] == "missing"


def test_an_image_build_waits_for_the_targets_lock_that_a_removal_holds(api_remote):
    env, cluster = api_remote
    _connected(env, cluster, engine="real")
    answers = []
    with env.ctx.targets_lock:  # as DELETE /targets/{name} holds it while it removes
        request = threading.Thread(target=lambda: answers.append(env.client.post(
            "/api/v1/targets/hpc/image", json={"image": "qcw-engine:0.1.0"},
            headers=env.auth()).status_code))
        request.start()
        time.sleep(0.3)
        assert answers == [] and _target(env)["image"]["state"] == "missing"
    request.join(10)
    assert answers == [202]
    env.client.post("/api/v1/targets/hpc/image/cancel", headers=env.auth())
    _until(lambda: _target(env)["image"]["state"] in ("cancelled", "failed"), "the build to end")


# A cluster's sign-in: CILogon device flow, then a login pod (Plan 3 Task 16, 2026-11-26) --------

def _cilogon(env, cluster, capacity):
    cluster.login_flow, cluster.pod_capacity = "cilogon", capacity
    env.client.post("/api/v1/targets", json=hpc_body(cluster), headers=env.auth())
    browser = env.browser()
    browser.post("/api/v1/targets/hpc/connect")
    # The host key, then the device-code prompt.
    browser_login_host_key = _prompts(browser)[0]
    assert browser_login_host_key["kind"] == "host_key"
    browser.post(f"/api/v1/auth/prompts/{browser_login_host_key['prompt_id']}/answer",
                 json={"accept_host_key": True})
    device = _until(lambda: [p for p in browser.get("/api/v1/auth/prompts").json()
                             if p["kind"] != "host_key"], "the device-code prompt")[0]
    return browser, device


def test_a_device_code_sign_in_offers_its_cilogon_url_and_no_password_field(api_remote):
    from remote_fakes import DEVICE_INSTRUCTIONS, DEVICE_URL

    env, cluster = api_remote
    browser, device = _cilogon(env, cluster, capacity=True)
    assert (device["kind"], device["fields"], device["device_url"], device["instructions"]) == (
        "keyboard_interactive", [], DEVICE_URL, DEVICE_INSTRUCTIONS)
    assert DEVICE_URL not in str(_target(env))  # the command line sees no prompt text
    r = browser.post(f"/api/v1/auth/prompts/{device['prompt_id']}/answer",
                     json={"responses": []})
    assert r.status_code == 204
    connection = _until(lambda: (c := _target(env)["connection"])["summary"] == "connected"
                        and c, "the login")
    assert connection["login_pod"] is None and cluster.logins == ["interactive"]


def test_a_login_pod_that_waits_for_capacity_shows_a_waiting_state_then_connects(api_remote):
    env, cluster = api_remote
    browser, device = _cilogon(env, cluster, capacity=None)
    browser.post(f"/api/v1/auth/prompts/{device['prompt_id']}/answer", json={"responses": []})
    waiting = _until(lambda: (c := _target(env)["connection"])["summary"]
                     == "waiting_for_capacity" and c, "the capacity wait")
    assert (waiting["login_pod"], waiting["message"]) == ("waiting", (
        "Signed in. 127.0.0.1 is waiting for login pod capacity in Slurm partition 'login' "
        "(Slurm reason: Resources). The login goes on by itself once Slurm starts the pod, "
        "which can take minutes; jobs already on the cluster keep running."))
    assert browser.get("/api/v1/auth/prompts").json() == []
    cluster.pod_capacity = True
    _until(lambda: _target(env)["connection"]["summary"] == "connected", "the login")


def test_no_login_pod_capacity_is_a_retryable_error_not_a_refused_sign_in(api_remote):
    env, cluster = api_remote
    browser, device = _cilogon(env, cluster, capacity=False)
    browser.post(f"/api/v1/auth/prompts/{device['prompt_id']}/answer", json={"responses": []})
    connection = _until(lambda: (c := _target(env)["connection"])["summary"] == "disconnected"
                        and c["last_error"] and c, "the end of the login")
    assert (connection["login_pod"], connection["last_error"]) == ("unavailable", (
        "Your sign-in to 127.0.0.1 worked, but there is no login pod capacity now: no capacity "
        "is available in Slurm partition 'login' (Slurm reason: Resources). This is not a "
        "problem with your password or code. Connect again in a few minutes."))
    assert "refused" not in connection["last_error"]
    # Connecting again, once Slurm has room, works without a new host-key question.
    cluster.pod_capacity = True
    browser.post("/api/v1/targets/hpc/connect")
    again = _until(lambda: [p for p in browser.get("/api/v1/auth/prompts").json()], "a prompt")
    assert [p["kind"] for p in again] == ["keyboard_interactive"]
    browser.post(f"/api/v1/auth/prompts/{again[0]['prompt_id']}/answer", json={"responses": []})
    _until(lambda: _target(env)["connection"]["summary"] == "connected", "the second login")


def test_a_login_pod_that_fails_on_the_first_command_ends_the_login_plainly(api_remote):
    from remote_fakes import NO_CAPACITY

    env, cluster = api_remote
    cluster.probe_extra = NO_CAPACITY.splitlines()
    env.client.post("/api/v1/targets", json=hpc_body(cluster), headers=env.auth())
    env.client.post("/api/v1/targets/hpc/connect", headers=env.auth())
    browser_login_until = env.browser()
    deadline = time.monotonic() + 20
    while time.monotonic() < deadline:
        for prompt in browser_login_until.get("/api/v1/auth/prompts").json():
            from remote_fakes import DUO_PROMPT, PASSCODE
            body = ({"accept_host_key": True} if prompt["kind"] == "host_key" else
                    {"responses": [{"Password: ": PASSWORD, DUO_PROMPT: PASSCODE}[f["text"]]
                                   for f in prompt["fields"]]})
            browser_login_until.post(f"/api/v1/auth/prompts/{prompt['prompt_id']}/answer",
                                     json=body)
        connection = _target(env)["connection"]
        if connection["login_pod"] == "unavailable":
            break
        time.sleep(0.02)
    assert (connection["summary"], connection["login_pod"]) == ("disconnected", "unavailable")
    assert connection["last_error"].startswith("Your sign-in to 127.0.0.1 worked, but there is "
                                               "no login pod capacity now")


# An automation host whose qcw-remote-guard is outdated ------------------------------------------

def test_a_refused_progress_read_marks_the_targets_guard_outdated_until_a_read_is_allowed(
        api_remote):
    env, cluster = api_remote
    _connected(env, cluster)
    hub = env.ctx.remote.hub
    assert _target(env)["automation_guard"] is None
    env.published.clear()
    hub.record_guard_refusal("hpc", 2)
    assert _target(env)["automation_guard"] == {
        "installed_version": 1, "required_version": 3, "outdated": True,
        "message": "The automation host 127.0.0.1 of target hpc refused a command of this "
                   "workbench: its qcw-remote-guard is older than version 3, which this "
                   "workbench needs. Jobs are not affected, but their progress is shown, and a "
                   "job that ran out of memory is reported as such, only while you are logged "
                   "in. Reinstall the guard while you are logged in, with: "
                   "qcw targets automation guard hpc "
                   "(docs/guides/alliance-automation-node.md). If the cluster's support "
                   "reviewed the script, send them the new copy."}
    # The change reaches the window as a target event.
    _until(lambda: any(k == "target" and p["automation_guard"] for k, p in env.published),
           "a target event with the outdated guard")
    hub.record_guard_allowed("hpc")
    assert _target(env)["automation_guard"] is None


# A stub target needs no engine image (found on a real Linux host, 2026-11-27) ---------------

STAND_IN_MESSAGE = ("This target runs the stand-in engine, so it needs no engine image. Its "
                    "jobs get labelled stand-in results; no calculation is run.")


def test_a_stub_slurm_target_reports_that_it_needs_no_engine_image(api_remote):
    env, cluster = api_remote
    env.client.post("/api/v1/targets", json=hpc_body(cluster), headers=env.auth())
    image = _target(env)["image"]
    assert (image["state"], image["reference"], image["message"]) == (
        "stand_in", None, STAND_IN_MESSAGE)


def test_a_stub_workstation_target_with_an_image_setting_still_reports_the_stand_in_engine(
        api_remote):
    from conftest import ssh_target

    env, cluster = api_remote
    body = ssh_target(cluster, name="ws", engine="stub").model_dump(mode="json")
    assert env.client.post("/api/v1/targets", json=body, headers=env.auth()).status_code == 201
    image = _target(env, "ws")["image"]
    assert (image["state"], image["reference"], image["message"]) == (
        "stand_in", None, STAND_IN_MESSAGE)


def test_a_new_target_is_reported_unreachable_at_once_and_reachable_right_after_its_login(
        api_remote):
    env, cluster = api_remote
    stop = threading.Event()
    prober = threading.Thread(target=env.ctx.manager.serve_probe_requests, args=(stop,),
                              kwargs={"wait_seconds": 0.01}, daemon=True)
    prober.start()
    try:
        browser = env.browser()
        assert browser.post("/api/v1/targets", json=hpc_body(cluster)).status_code == 201
        before = _until(lambda: (t := _target(env))["checked_at"] and t, "the first check")
        assert before["available"] is False and before["unavailable_reason"].startswith(
            "Not connected to 127.0.0.1")
        browser.post("/api/v1/targets/hpc/connect")
        browser_login(browser, "hpc")
        after = _until(lambda: (t := _target(env))["available"] and t, "the check after login")
        assert (after["unavailable_reason"], after["connection"]["summary"]) == (None, "connected")
    finally:
        stop.set()
        prober.join()


def test_a_connected_target_reports_its_architecture_ghcr_access_and_image_variant(api_remote):
    env, cluster = api_remote
    cluster.probe_extra += ["arch=aarch64", "registry=401"]
    body = hpc_body(cluster, engine="real")
    body["remote"]["slurm"]["gpus_per_job"] = 1
    env.client.post("/api/v1/targets", json=body, headers=env.auth())
    env.client.post("/api/v1/targets/hpc/connect", headers=env.auth())
    browser_login(env.browser(), "hpc")
    target = _target(env)
    facts = target["connection"]["facts"]
    assert (facts["arch"], facts["registry_reachable"]) == ("aarch64", True)
    assert target["config"]["remote"]["image_variant"] == "auto"
    assert target["image"]["variant"] == "cpu"
    assert target["image"]["variant_note"] == (
        "The GPU engine image is not published for arm64 yet, so jobs run on the CPU with the "
        "cpu image.")
