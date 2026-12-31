"""Setting up a cluster from its address over the API (api/cluster_setups.py)."""

import json

from conftest import hpc_body, open_setup, setup_body

from qchem_workbench.jobs.targets import load_targets

BASE = "/api/v1/cluster-setups"


def _script(browser, settings=None):
    r = browser.post(f"{BASE}/hpc/test-script", json=settings or {})
    assert r.status_code == 200, r.text
    return r.json()


def test_a_setup_gives_a_reason_for_every_proposed_setting(api_setup):
    env, cluster = api_setup
    _, setup = open_setup(env, cluster)
    settings = setup["proposal"]["settings"]
    assert {s["key"]: s["value"] for s in settings}["partition"] == "compute"
    assert all(s["reason"] for s in settings)


def test_a_setup_is_not_a_target_and_takes_no_job(api_setup):
    env, cluster = api_setup
    browser, _ = open_setup(env, cluster)
    assert "hpc" not in [t["name"] for t in browser.get("/api/v1/targets").json()]
    assert "hpc" not in load_targets(env.ctx.home.targets)


def test_accepting_a_setup_saves_the_target_and_keeps_its_login_open(api_setup):
    env, cluster = api_setup
    browser, _ = open_setup(env, cluster)
    logins = list(cluster.logins)
    r = browser.post(f"{BASE}/hpc/accept", json={"time_limit": "06:00:00"})
    assert r.status_code == 201, r.text
    target = r.json()
    slurm = target["config"]["remote"]["slurm"]
    assert (slurm["partition"], slurm["account"], slurm["time_limit"]) == (
        "compute", "main", "06:00:00")
    assert target["config"]["remote"]["runtime"] == "cluster"
    assert target["connection"]["interactive"] == "open"
    assert load_targets(env.ctx.home.targets)["hpc"].remote.slurm.time_limit == "06:00:00"
    assert "hpc" in env.ctx.settings.load().approval.targets_requiring_approval
    assert browser.get(BASE).json() == []
    assert cluster.logins == logins


def test_a_setup_that_cannot_be_saved_stays_open(api_setup, monkeypatch):
    env, cluster = api_setup
    browser, _ = open_setup(env, cluster)

    def full(*args):
        raise OSError(28, "No space left on device", "targets.json")
    monkeypatch.setattr("qchem_workbench.api.app.save_targets", full)
    assert browser.post(f"{BASE}/hpc/accept", json={}).status_code == 507
    assert "hpc" not in env.ctx.manager.targets
    setup = browser.get(f"{BASE}/hpc").json()
    assert setup["connection"]["interactive"] == "open"
    assert setup["proposal"] is not None


def test_a_setting_that_needs_a_choice_refuses_the_target_until_it_is_chosen(api_setup):
    from remote_fakes import discovery_answers

    env, cluster = api_setup
    cluster.discovery = discovery_answers("several-accounts")
    browser, _ = open_setup(env, cluster)
    r = browser.post(f"{BASE}/hpc/accept", json={})
    assert r.status_code == 422
    assert "Account to charge" in r.json()["detail"]
    assert browser.post(f"{BASE}/hpc/accept", json={"account": "def-lee"}).status_code == 201


def test_the_proposal_follows_the_chosen_partition(api_setup):
    from remote_fakes import discovery_answers

    env, cluster = api_setup
    cluster.discovery = discovery_answers("several-accounts")
    browser, _ = open_setup(env, cluster)

    def gpus(partition):
        r = browser.post(f"{BASE}/hpc/proposal",
                         json={"account": "rrg-lee", "partition": partition})
        return next(s["value"] for s in r.json()["settings"] if s["key"] == "gpus_per_job")
    assert (gpus("cpu"), gpus("gpu")) == (0, 1)


def test_the_shown_test_job_is_submitted_and_its_submission_is_recorded(api_setup):
    env, cluster = api_setup
    browser, _ = open_setup(env, cluster)
    shown = _script(browser)
    r = browser.post(f"{BASE}/hpc/test", json={"script_sha256": shown["sha256"]})
    assert (r.status_code, r.json()["test"]["state"]) == (202, "waiting")
    assert cluster.submitted == [shown["script"]]
    last = json.loads(env.ctx.home.changes.read_text(encoding="utf-8").splitlines()[-1])
    assert last["kind"] == "cluster_setup"
    assert last["data"]["script_sha256"] == shown["sha256"]


def test_a_new_target_cannot_take_the_name_and_login_of_an_open_setup(api_setup):
    env, cluster = api_setup
    browser, _ = open_setup(env, cluster)
    r = env.client.post("/api/v1/targets", json=hpc_body(cluster), headers=env.auth("agent-1"))
    assert r.status_code == 409
    setup = browser.get(f"{BASE}/hpc").json()
    assert setup["connection"]["interactive"] == "open"


def test_a_setup_cannot_take_the_name_of_a_target(api_setup):
    env, cluster = api_setup
    env.client.post("/api/v1/targets", json=hpc_body(cluster), headers=env.auth())
    r = env.browser().post(BASE, json=setup_body(cluster))
    assert r.status_code == 409


def test_cancelling_a_setup_closes_its_login(api_setup):
    env, cluster = api_setup
    browser, _ = open_setup(env, cluster)
    assert browser.delete(f"{BASE}/hpc").status_code == 204
    assert browser.get(f"{BASE}/hpc").status_code == 404
    assert "hpc" not in env.ctx.remote.hub.names()


def test_a_setup_that_waits_for_its_login_is_published_and_alerted_like_a_target(api_setup):
    env, cluster = api_setup
    alerts = []
    env.ctx.notifier.alert = lambda title, text: alerts.append(title)
    open_setup(env, cluster)
    kinds = {payload["name"] for kind, payload in env.published if kind == "cluster-setup"}
    assert kinds == {"hpc"}
    assert "Login needed for hpc" in alerts


class _PortalStub:
    """Stands in for the session, which would open a browser window."""

    role, state, last_error, connected_since = "interactive", "closed", None, None
    login_pod, met_prompt, dropped, retryable = None, False, False, False
    opened = []

    def __init__(self, name, endpoint, url, *, own_description, on_change, clock):
        self.endpoint, self.url = endpoint, url

    async def open(self, requested_by):
        self.opened.append((self.url, self.endpoint.username, requested_by))

    async def close(self):
        pass


def test_a_setup_from_a_website_address_signs_in_there(api_setup, monkeypatch):
    env, _ = api_setup
    monkeypatch.setattr("qchem_workbench.remote.hub.PortalSession", _PortalStub)
    monkeypatch.setattr(_PortalStub, "opened", [])
    r = env.browser().post(BASE, json={"name": "web", "username": "ada",
                                       "portal_url": "https://ondemand.example.edu/pun/x"})
    assert r.status_code == 201, r.text
    assert (r.json()["host"], r.json()["portal_url"]) == (
        "ondemand.example.edu", "https://ondemand.example.edu")
    env.ctx.remote.hub.wait_until_settled("web", 10)
    assert _PortalStub.opened == [("https://ondemand.example.edu", "ada", "interface")]


def test_a_setup_needs_one_address_and_a_website_address_with_https(api_setup):
    env, _ = api_setup
    browser = env.browser()
    for address in ({}, {"host": "hpc.example.edu", "portal_url": "https://od.example.edu"},
                    {"portal_url": "http://od.example.edu"}):
        r = browser.post(BASE, json={"name": "web", "username": "ada", **address})
        assert r.status_code == 422, address
    assert "web" not in env.ctx.remote.setups
