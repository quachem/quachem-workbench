"""The grouped job list: one entry per job outside a set and one per job set; and the
comparison of a set's energies."""

import json
import math

import pytest
from helpers import finished_isomer_set

from qchem_workbench.api.sets import _set_calculations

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
        ["local"], [{"task": "single-point", "method": "hf", "basis": "def2-svp",
                     "method_display": "HF/def2-SVP", "uv_vis_display": None}])


UV_VIS_STEP = '[calculation.uv_vis]\nsolvent = "ethanol"\n'


def _post_with(api_env, step, molecules):
    """A set of the given molecules with the UV-Vis step text after the calculation (or none)."""
    text = CALCULATION + (step or "") + "".join(
        f'[[molecule]]\nname = "{name}"\nsmiles = "{smiles}"\n' for name, smiles in molecules)
    response = api_env.client.post(
        "/api/v1/submissions", json={"project": api_env.project_id, "input_toml": text,
                                     "set_name": "UV set"}, headers=api_env.auth())
    assert response.status_code == 201, response.text


def test_a_set_of_uv_vis_jobs_names_the_uv_vis_step_in_its_calculation(api_env):
    _post_with(api_env, UV_VIS_STEP, ISOMERS)
    [entry] = _entries(api_env)["items"]
    assert [c["uv_vis_display"] for c in entry["set"]["calculations"]] == [
        "UV-Vis, 10 singlet states, CAM-B3LYP/def2-TZVP, in ethanol (IEF-PCM)"]


def test_a_set_of_jobs_without_a_uv_vis_step_has_no_uv_vis_display(api_env):
    _isomers(api_env)
    [entry] = _entries(api_env, q="oxirane")["items"]
    assert [c["uv_vis_display"] for c in entry["set"]["calculations"]] == [None]


def _stored_step(**request):
    """A UV-Vis step as a job's stored spec holds it (what the index reads)."""
    from qchem_workbench.core.calculation import CalculationRequest, resolve
    calc = resolve(CalculationRequest(task="single-point", uv_vis=request))
    return json.dumps({k: v.model_dump(mode="json") for k, v in calc.uv_vis.items()})


def test_a_set_with_and_without_a_uv_vis_step_lists_two_calculations():
    rows = [("single-point", "hf", "def2-svp", None),
            ("single-point", "hf", "def2-svp", _stored_step(solvent="ethanol")),
            ("single-point", "hf", "def2-svp", _stored_step(solvent="ethanol", states=10))]
    assert [(c.method_display, c.uv_vis_display) for c in _set_calculations(rows)] == [
        ("HF/def2-SVP", None),
        ("HF/def2-SVP", "UV-Vis, 10 singlet states, CAM-B3LYP/def2-TZVP, in ethanol (IEF-PCM)")]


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


# The set comparison ------------------------------------------------------------------------

def _finished_isomers(api_env, completed_result):
    return finished_isomer_set(api_env, completed_result, _post(
        api_env, ISOMERS, set_name="C2H4O isomers")["jobs"])


def _comparison(api_env, set_id):
    response = api_env.client.get(f"/api/v1/sets/{set_id}/comparison", headers=api_env.auth())
    assert response.status_code == 200, response.text
    return response.json()


def test_the_comparison_ranks_the_finished_isomers_lowest_g_first(api_env, completed_result):
    set_id = _finished_isomers(api_env, completed_result)[0]["set_id"]
    [group] = _comparison(api_env, set_id)["groups"]
    assert [(r["rank"], r["name"]) for r in group["rows"]] == [
        (1, "acetaldehyde"), (2, "vinyl alcohol"), (3, "oxirane")]


def test_the_comparison_states_the_ranking_in_one_sentence(api_env, completed_result):
    set_id = _finished_isomers(api_env, completed_result)[0]["set_id"]
    [group] = _comparison(api_env, set_id)["groups"]
    assert group["sentences"]["kJ/mol"] == (
        "Acetaldehyde is lowest in G; vinyl alcohol is 42.01 kJ/mol higher and oxirane is "
        "112.90 kJ/mol higher.")


def test_the_comparison_carries_the_gas_phase_label(api_env, completed_result):
    set_id = _finished_isomers(api_env, completed_result)[0]["set_id"]
    body = _comparison(api_env, set_id)
    assert (body["gas_phase"], body["stand_in"]) == ("All results are gas-phase values.", False)


def test_the_comparison_lists_unfinished_jobs_last_without_energies(api_env):
    set_id = _post(api_env, ISOMERS, set_name="C2H4O isomers")["jobs"][0]["set_id"]
    [group] = _comparison(api_env, set_id)["groups"]
    assert [(r["name"], r["delta_e_kj"], r["note"]) for r in group["rows"]] == [
        ("acetaldehyde", None, "no result yet"), ("vinyl alcohol", None, "no result yet"),
        ("oxirane", None, "no result yet")]


def test_the_comparison_of_a_set_that_does_not_exist_is_404(api_env):
    response = api_env.client.get("/api/v1/sets/set-missing/comparison", headers=api_env.auth())
    assert response.status_code == 404


# Which candidate matches a measured spectrum -------------------------------------------------

def _match(api_env, set_id, **body):
    return api_env.client.post(f"/api/v1/sets/{set_id}/spectrum-match",
                               json={"factor": 1.0, "fwhm": 10.0, **body}, headers=api_env.auth())


def _two_isomers(api_env, completed_result):
    jobs = _post(api_env, ISOMERS[:2], set_name="C2H4O pair")["jobs"]
    return finished_isomer_set(api_env, completed_result, jobs)[0]["set_id"]


def test_a_peak_at_1748_ranks_acetaldehyde_above_vinyl_alcohol(api_env, completed_result):
    response = _match(api_env, _two_isomers(api_env, completed_result), peaks=[1748.0])
    assert response.status_code == 200, response.text
    assert [r["name"] for r in response.json()["rows"]] == ["acetaldehyde", "vinyl alcohol"]


def test_one_peak_on_one_of_acetaldehydes_two_strong_bands_scores_half_of_exp_minus_one_fifteenth(
        api_env, completed_result):
    rows = _match(api_env, _two_isomers(api_env, completed_result), peaks=[1748.0]).json()["rows"]
    assert [r["score"] for r in rows] == pytest.approx([0.5 * math.exp(-2 / 30), 0.0])


def test_a_clear_lead_names_acetaldehyde_the_best_match(api_env, completed_result):
    set_id = _two_isomers(api_env, completed_result)
    body = _match(api_env, set_id, peaks=[1748.0]).json()
    best = next(r["name"] for r in body["rows"] if r["job_id"] == body["best_job_id"])
    assert (best, body["best_note"]) == ("acetaldehyde", None)


def test_a_peak_list_match_explains_its_score_in_plain_words(api_env, completed_result):
    body = _match(api_env, _two_isomers(api_env, completed_result), peaks=[1748.0]).json()
    assert body["kind"] == "peaks"
    assert body["explanation"].startswith("Peak-list score: 1 means every measured peak")
    assert "not on one scale" in body["explanation"]


def test_the_match_says_it_suggests_and_does_not_prove(api_env, completed_result):
    body = _match(api_env, _two_isomers(api_env, completed_result), peaks=[1748.0]).json()
    assert body["note"] == ("A match score compares the shapes of the predicted and measured "
                            "spectra; it suggests which candidate fits best and does not prove "
                            "the structure. The method is provisional.")


def test_a_measured_trace_with_a_band_at_3650_ranks_vinyl_alcohol_first(api_env,
                                                                       completed_result):
    from qchem_workbench.core.spectrum_match import predicted_curve

    x = [400.0 + 4 * i for i in range(901)]
    y = [100 - v for v in predicted_curve([(3650.0, 80.0)], 1.0, 10.0, x)]
    rows = _match(api_env, _two_isomers(api_env, completed_result),
                  trace={"x": x, "y": y, "kind": "transmittance"}).json()["rows"]
    assert [r["name"] for r in rows] == ["vinyl alcohol", "acetaldehyde"]


def test_a_job_without_a_result_is_listed_last_without_a_score(api_env):
    set_id = _post(api_env, ISOMERS[:2], set_name="C2H4O pair")["jobs"][0]["set_id"]
    rows = _match(api_env, set_id, peaks=[1748.0]).json()["rows"]
    assert [(r["score"], r["reason"]) for r in rows] == [(None, "no result yet")] * 2


def test_a_match_with_both_a_trace_and_peaks_is_refused_with_422(api_env, completed_result):
    response = _match(api_env, _two_isomers(api_env, completed_result), peaks=[1748.0],
                      trace={"x": [400.0, 500.0], "y": [1.0, 2.0], "kind": "absorbance"})
    assert response.status_code == 422 and "exactly one" in response.json()["detail"]


def test_a_trace_outside_the_compared_range_is_refused_with_422(api_env, completed_result):
    response = _match(api_env, _two_isomers(api_env, completed_result),
                      trace={"x": [4100.0, 4200.0], "y": [1.0, 2.0], "kind": "absorbance"})
    assert response.status_code == 422 and "does not cover" in response.json()["detail"]


def test_a_cancelled_job_is_left_out_of_the_populations_and_named(api_env, completed_result):
    jobs = _post(api_env, ISOMERS, set_name="C2H4O isomers")["jobs"]
    finished_isomer_set(api_env, completed_result, jobs[:2])
    api_env.client.post(f"/api/v1/jobs/{jobs[2]['job_id']}/cancel", headers=api_env.auth())
    [group] = _comparison(api_env, jobs[0]["set_id"])["groups"]
    assert group["population_note"].endswith("They leave out oxirane, which ended without a "
                                              "result.")


def test_an_unfinished_job_holds_the_populations_back(api_env, completed_result):
    jobs = _post(api_env, ISOMERS, set_name="C2H4O isomers")["jobs"]
    finished_isomer_set(api_env, completed_result, jobs[:2])
    [group] = _comparison(api_env, jobs[0]["set_id"])["groups"]
    assert group["population_note"] == ("Populations appear when every structure has a Gibbs "
                                        "energy; oxirane has none yet.")


# The download for a paper ------------------------------------------------------------------

def test_a_sets_paper_download_names_every_molecule_in_one_methods_paragraph(
        api_env, completed_result):
    import io
    import zipfile
    set_id = _finished_isomers(api_env, completed_result)[0]["set_id"]
    response = api_env.client.get(f"/api/v1/sets/{set_id}/paper", headers=api_env.auth())
    assert response.status_code == 200, response.text
    assert response.headers["content-disposition"] == (
        'attachment; filename="C2H4O_isomers-for-paper.zip"; '
        "filename*=UTF-8''C2H4O%20isomers-for-paper.zip")
    z = zipfile.ZipFile(io.BytesIO(response.content))
    assert "Calculations on the three molecules acetaldehyde, vinyl alcohol and oxirane used" \
        in z.read("METHODS.md").decode()
    assert {"comparison.csv", "spectra.csv", "structures.xyz",
            "oxirane/oxirane-result.json"} <= set(z.namelist())


def test_a_sets_paper_link_downloads_the_same_zip_once(api_env, completed_result):
    set_id = _finished_isomers(api_env, completed_result)[0]["set_id"]
    link = api_env.browser().post(f"/api/v1/sets/{set_id}/paper-link").json()
    assert link["filename"] == "C2H4O isomers-for-paper.zip"
    first = api_env.client.get(link["url"])
    assert (first.status_code, first.headers["x-qcw-archive-files"]) == (200, str(link["files"]))
    assert api_env.client.get(link["url"]).status_code == 401


def test_a_set_without_a_completed_result_has_no_paper_download(api_env):
    set_id = _post(api_env, ISOMERS, set_name="C2H4O isomers")["jobs"][0]["set_id"]
    response = api_env.client.get(f"/api/v1/sets/{set_id}/paper", headers=api_env.auth())
    assert response.status_code == 409
    assert response.json()["detail"] == ("no job of the job set C2H4O isomers has a completed "
                                         "result, so there is nothing to download for a paper")


def test_a_jobs_paper_download_holds_its_files(api_env, completed_result):
    import io
    import zipfile
    job = _finished_isomers(api_env, completed_result)[0]
    response = api_env.client.get(f"/api/v1/jobs/{job['job_id']}/paper", headers=api_env.auth())
    assert response.status_code == 200, response.text
    assert sorted(zipfile.ZipFile(io.BytesIO(response.content)).namelist()) == [
        "METHODS.md", "README.txt", "acetaldehyde-frequencies.csv", "acetaldehyde-result.json",
        "acetaldehyde-summary.txt", "acetaldehyde.xyz"]


def test_a_queued_job_has_no_paper_download(api_env):
    job = _post(api_env, [("water", "O")])["jobs"][0]
    response = api_env.client.post(f"/api/v1/jobs/{job['job_id']}/paper-link",
                                   headers=api_env.auth())
    assert response.status_code == 409


def test_the_comparison_carries_one_methods_paragraph_for_the_set(api_env, completed_result):
    set_id = _finished_isomers(api_env, completed_result)[0]["set_id"]
    body = _comparison(api_env, set_id)
    assert body["methods_paragraph"].startswith(
        "Calculations on the three molecules acetaldehyde, vinyl alcohol and oxirane used PySCF")
    assert [c["key"] for c in body["citations"]][:1] == ["pyscf"]


def test_the_comparison_of_a_set_without_results_has_no_methods_paragraph(api_env):
    set_id = _post(api_env, ISOMERS, set_name="C2H4O isomers")["jobs"][0]["set_id"]
    body = _comparison(api_env, set_id)
    assert (body["methods_paragraph"], body["citations"]) == (None, [])


# A job whose UV-Vis step failed after its ground-state task finished ----------------------------

def _two_finished_and_one_step_failed(api_env, completed_result):
    from helpers import step_failed_result

    jobs = _post(api_env, ISOMERS, set_name="C2H4O isomers")["jobs"]
    finished_isomer_set(api_env, completed_result, jobs[:2])
    api_env.tick()
    api_env.executor.finish(jobs[2]["job_id"], step_failed_result(completed_result.model_copy(
        update={"energy_hartree": -153.78})))
    api_env.tick()
    return jobs


def test_a_job_whose_uv_vis_step_failed_is_not_ranked_and_the_comparison_says_why(
    api_env, completed_result,
):
    jobs = _two_finished_and_one_step_failed(api_env, completed_result)
    [group] = _comparison(api_env, jobs[0]["set_id"])["groups"]
    oxirane = next(r for r in group["rows"] if r["name"] == "oxirane")
    assert [r["name"] for r in group["rows"] if r["rank"] is not None] == [
        "acetaldehyde", "vinyl alcohol"]
    assert (oxirane["rank"], oxirane["delta_e_kj"], oxirane["note"]) == (
        None, None, "its energy is not compared because the UV-Vis step failed")


def test_a_job_whose_uv_vis_step_failed_still_has_its_ir_spectrum_matched(
    api_env, completed_result,
):
    jobs = _two_finished_and_one_step_failed(api_env, completed_result)
    rows = _match(api_env, jobs[0]["set_id"], peaks=[1748.0]).json()["rows"]
    oxirane = next(r for r in rows if r["name"] == "oxirane")
    assert oxirane["reason"] is None and oxirane["score"] is not None


def test_a_job_whose_uv_vis_step_failed_has_a_paper_download_with_its_frequencies(
    api_env, completed_result,
):
    import io
    import zipfile

    jobs = _two_finished_and_one_step_failed(api_env, completed_result)
    response = api_env.client.get(f"/api/v1/jobs/{jobs[2]['job_id']}/paper",
                                  headers=api_env.auth())
    assert response.status_code == 200, response.text
    assert "oxirane-frequencies.csv" in zipfile.ZipFile(io.BytesIO(response.content)).namelist()


def test_the_set_methods_paragraph_states_the_width_and_shift_saved_with_each_job(
        api_env, uv_result_cam):
    submitted = api_env.submit(2)
    ids = [j["job_id"] for j in submitted["jobs"]]
    for job_id in ids:  # the local target runs one job at a time
        api_env.tick()
        api_env.executor.finish(job_id, uv_result_cam)
    api_env.tick()
    api_env.client.put(f"/api/v1/jobs/{ids[1]}/uv-vis-annotations", headers=api_env.auth(),
                       json={"bands": [], "trace": None, "fwhm_ev": 0.5, "shift_ev": -0.2,
                             "axis": "nm", "base_updated_at": None})
    paragraphs = _comparison(api_env, submitted["set_id"])["methods_paragraph"].split("\n\n")
    assert len(paragraphs) == 2
    assert "0.3 eV full width" in paragraphs[0] and "shift" not in paragraphs[0]
    assert "0.5 eV full width" in paragraphs[1] and "-0.2 eV was applied" in paragraphs[1]
