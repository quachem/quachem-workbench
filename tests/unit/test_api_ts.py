import pytest
from conftest import WATER_XYZ
from helpers import scan_result, ts_result

SCAN_INPUT = ('[calculation]\ntask = "scan"\nmethod = "hf"\nbasis = "def2-svp"\ndevice = "cpu"\n'
              '[calculation.scan]\ncoordinates = [{kind = "distance", atoms = [1, 2], '
              'start = 0.9, stop = 1.1, points = 3}]\n'
              '[[molecule]]\nname = "water"\nxyz_file = "water.xyz"\n')


def _finished(api_env, result, **fields) -> str:
    job_id = api_env.submit(1, **fields)["jobs"][0]["job_id"]
    api_env.tick()
    api_env.executor.finish(job_id, result)
    api_env.tick()
    return job_id


@pytest.fixture
def ts_job(api_env):
    return api_env, _finished(api_env, ts_result(irc=True, thermochemistry=True))


@pytest.fixture
def scan_job(api_env):
    response = api_env.client.post("/api/v1/submissions", json={
        "project": api_env.project_id, "input_toml": SCAN_INPUT,
        "files": {"water.xyz": WATER_XYZ}}, headers=api_env.auth())
    assert response.status_code == 201, response.text
    job_id = response.json()["jobs"][0]["job_id"]
    api_env.tick()
    # The second point did not converge; the third is the highest converged point.
    api_env.executor.finish(job_id, scan_result(energies=(-76.0, None, -75.99), guess_point=2))
    api_env.tick()
    return api_env, job_id


def _get(env, path):
    return env.client.get(f"/api/v1{path}", headers=env.auth())


def test_the_ts_route_reports_the_saddle_point_and_its_irc_relative_to_the_saddle(ts_job):
    env, job_id = ts_job
    out = _get(env, f"/jobs/{job_id}/ts").json()
    assert out["stationary_point"] == "first-order saddle" and out["imaginary_cm1"] == -1199.7
    ends = {e["direction"]: round(e["relative_kj_mol"], 3) for e in out["irc"]["ends"]}
    assert ends == {"forward": -169.126, "backward": -210.009}
    assert "not part of a reaction set" in out["standalone_note"]


def test_the_imaginary_mode_animation_has_twenty_frames_of_three_atoms(ts_job):
    env, job_id = ts_job
    text = _get(env, f"/jobs/{job_id}/mode").text
    assert text.count("mode 0, frame") == 20 and len(text.strip().splitlines()) == 20 * 5


def test_a_mode_beyond_the_last_is_404(ts_job):
    env, job_id = ts_job
    assert _get(env, f"/jobs/{job_id}/mode?index=3").status_code == 404


def test_a_job_that_is_not_a_ts_search_has_no_ts_route(api_env, completed_result):
    job_id = _finished(api_env, completed_result)
    assert _get(api_env, f"/jobs/{job_id}/ts").status_code == 404


def test_the_scan_route_gives_energies_relative_to_the_lowest_converged_point(scan_job):
    env, job_id = scan_job
    out = _get(env, f"/jobs/{job_id}/scan").json()
    assert [p["relative_kj_mol"] for p in out["points"]] == [0.0, None, pytest.approx(26.255)]
    assert out["guess_point"] == 2


def test_a_ts_search_from_an_unconverged_scan_point_is_refused(scan_job):
    env, job_id = scan_job
    r = env.client.post(f"/api/v1/jobs/{job_id}/ts-from-scan", json={"point": 1},
                        headers=env.auth())
    assert r.status_code == 422 and "Point 2 of the scan did not converge" in r.json()["detail"]


def test_a_ts_search_from_the_scan_guess_runs_at_the_scans_level(scan_job):
    env, job_id = scan_job
    r = env.client.post(f"/api/v1/jobs/{job_id}/ts-from-scan", json={}, headers=env.auth())
    assert r.status_code == 201, r.text
    [job] = r.json()["jobs"]
    spec = env.ctx.storage.spec(job["job_id"])
    assert (spec.calculation.task, spec.calculation.value("method"),
            spec.calculation.value("basis")) == ("ts", "hf", "def2-svp")
    assert spec.name == "water, transition-state search from point 3"


STAND_IN = ("STAND-IN DATA: no calculation was run; these values must not be reported as "
            "results.")


def _from_stub_engine(result):
    provenance = result.provenance.model_copy(update={"engine_versions": {"stub-engine": "1"}})
    return result.model_copy(update={"provenance": provenance})


def test_every_transition_state_file_of_a_stand_in_result_carries_the_stand_in_label(api_env):
    job_id = _finished(api_env, _from_stub_engine(ts_result(irc=True, thermochemistry=True)))
    assert _get(api_env, f"/jobs/{job_id}/irc?format=csv").text.splitlines()[0] == f"# {STAND_IN}"
    for path, frames in (("irc?format=xyz", None), ("mode", 20)):
        comments = _get(api_env, f"/jobs/{job_id}/{path}").text.splitlines()[1::5]
        assert all(c.startswith(f"{STAND_IN} ") for c in comments), path
        assert frames is None or len(comments) == frames


def test_the_files_of_a_real_result_carry_no_stand_in_label(ts_job):
    env, job_id = ts_job
    assert "STAND-IN" not in _get(env, f"/jobs/{job_id}/irc?format=csv").text
    assert "STAND-IN" not in _get(env, f"/jobs/{job_id}/mode").text
