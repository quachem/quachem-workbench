"""The grouped job list: one entry per job outside a set and one per job set."""

ISOMERS = (("acetaldehyde", "CC=O"), ("vinyl alcohol", "C=CO"), ("oxirane", "C1CO1"))
CALCULATION = ('[calculation]\ntask = "single-point"\nmethod = "hf"\nbasis = "def2-svp"\n'
               'device = "cpu"\n')


def _post(api_env, molecules, **fields):
    text = CALCULATION + "".join(f'[[molecule]]\nname = "{name}"\nsmiles = "{smiles}"\n'
                                 for name, smiles in molecules)
    response = api_env.client.post(
        "/api/v1/submissions", json={"project": api_env.project_id, "input_toml": text, **fields},
        headers=api_env.auth())
    assert response.status_code == 201, response.text
    api_env.clock.advance(seconds=1)  # later submissions are newer
    return response.json()


def _isomers(api_env):
    """One set of three isomers and one single job, submitted in that order."""
    isomers = _post(api_env, ISOMERS, set_name="C2H4O isomers")
    water = _post(api_env, [("water", "O")])
    return isomers, water


def _entries(api_env, **params):
    response = api_env.client.get("/api/v1/job-entries", params=params, headers=api_env.auth())
    assert response.status_code == 200, response.text
    return response.json()


def test_a_set_is_one_entry_and_a_single_job_is_another_newest_first(api_env):
    _isomers(api_env)
    page = _entries(api_env)
    assert [(e["kind"], (e["job"] or e["set"])["name"]) for e in page["items"]] == [
        ("job", "water"), ("set", "C2H4O isomers")]
    assert page["total"] == 2


def test_a_set_entry_counts_its_members_by_state(api_env):
    _isomers(api_env)
    s = _entries(api_env)["items"][1]["set"]
    assert (s["job_count"], s["state_counts"]["queued"]) == (3, 3)


def test_a_set_entry_lists_its_matching_members_in_submission_order(api_env):
    _isomers(api_env)
    [entry] = _entries(api_env, q="C2H4O")["items"]
    assert [m["name"] for m in entry["set"]["members"]] == [
        "acetaldehyde", "vinyl alcohol", "oxirane"]


def test_without_a_filter_a_set_entry_carries_no_members(api_env):
    _isomers(api_env)
    assert _entries(api_env)["items"][1]["set"]["members"] is None


def test_a_set_entry_names_the_targets_and_calculations_of_all_its_jobs(api_env):
    _isomers(api_env)
    [entry] = _entries(api_env, q="oxirane")["items"]
    assert (entry["set"]["targets"], entry["set"]["calculations"]) == (
        ["local"], [{"task": "single-point", "method": "hf", "basis": "def2-svp"}])


def _statements(api_env, **params):
    """The SQL statements one listing request runs."""
    seen = []
    api_env.ctx.storage.index._db.set_trace_callback(seen.append)
    try:
        _entries(api_env, **params)
    finally:
        api_env.ctx.storage.index._db.set_trace_callback(None)
    return seen


def test_a_listing_of_a_240_job_set_runs_as_many_queries_as_one_of_a_3_job_set(api_env):
    _isomers(api_env)
    three = len(_statements(api_env))
    assert three > 0
    _post(api_env, [(f"m{i}", "C") for i in range(240)], set_name="large")
    assert len(_statements(api_env)) == three


def test_a_listing_of_a_240_job_set_returns_no_members_while_it_is_collapsed(api_env):
    _post(api_env, [(f"m{i}", "C") for i in range(240)], set_name="large")
    [entry] = _entries(api_env)["items"]
    assert (entry["set"]["job_count"], entry["set"]["members"]) == (240, None)


def test_a_search_for_one_member_keeps_the_set_with_only_that_member(api_env):
    _isomers(api_env)
    page = _entries(api_env, q="oxirane")
    [entry] = page["items"]
    assert (entry["kind"], [m["name"] for m in entry["set"]["members"]]) == ("set", ["oxirane"])


def test_a_search_for_one_member_still_counts_every_member_of_the_set(api_env):
    _isomers(api_env)
    [entry] = _entries(api_env, q="oxirane")["items"]
    assert entry["set"]["job_count"] == 3


def test_a_state_filter_that_no_member_matches_leaves_the_set_out(api_env):
    _isomers(api_env)
    page = _entries(api_env, state="finished")
    assert (page["items"], page["total"]) == ([], 0)


def test_a_page_after_the_first_entry_holds_the_second_entry(api_env):
    _isomers(api_env)
    page = _entries(api_env, limit=1, offset=1)
    assert [e["kind"] for e in page["items"]] == ["set"]


def test_a_page_of_one_entry_still_counts_every_entry(api_env):
    _isomers(api_env)
    assert _entries(api_env, limit=1)["total"] == 2


def test_a_project_filter_for_an_unknown_project_answers_404(api_env):
    response = api_env.client.get("/api/v1/job-entries", params={"project": "Nowhere"},
                                  headers=api_env.auth())
    assert response.status_code == 404
