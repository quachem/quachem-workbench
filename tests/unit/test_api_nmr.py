import pytest
from conftest import make_provenance
from helpers import nmr_block, nmr_result_for

from qchem_workbench.chem.smiles import molecule_from_smiles
from qchem_workbench.core.calculation import CalculationRequest, Task, resolve
from qchem_workbench.jobs.manager import NewJob, SubmissionRequest
from qchem_workbench.jobs.references import reference_project_id

ACETONE = molecule_from_smiles("CC(C)=O", name="acetone")
TMS = molecule_from_smiles("C[Si](C)(C)C", name="TMS")
# Acetone: C0 C1 C2 O3 H4..H9; TMS: C0 Si1 C2 C3 C4 H5..H16.
ACETONE_ISOS = [180.0, 0.0, 180.0, -400.0, 29.9, 29.9, 29.9, 29.9, 29.9, 30.2]
TMS_ISOS = [184.0, 400.0, 184.0, 184.0, 184.0] + [31.8] * 12


def _finish(env, job_id, molecule, isos):
    env.tick()
    env.executor.finish(job_id, nmr_result_for(molecule, nmr_block(molecule, isos)))
    env.tick()


@pytest.fixture
def nmr_job(api_env, tmp_path):
    """api_env with an acetone opt job with an NMR step at the default levels, which submits
    its TMS reference; the acetone job finishes with literal shieldings. Gives (env, job_id,
    reference job ID)."""
    manager = api_env.ctx.manager
    manager.reference_folder = lambda: tmp_path / "references"
    [view] = manager.submit(SubmissionRequest(
        project_id=api_env.project_id,
        calculation=resolve(CalculationRequest(task=Task.OPT, nmr={})),
        molecules=(NewJob(name="acetone", molecule=ACETONE),), route="cli",
        priority=1))  # before its reference: the local target runs one job at a time
    [(ref, _)] = api_env.ctx.storage.jobs(project_id=reference_project_id(api_env.ctx.storage))
    _finish(api_env, view.spec.job_id, ACETONE, ACETONE_ISOS)
    return api_env, view.spec.job_id, ref.job_id


def test_the_nmr_route_gives_shifts_against_the_finished_tms_reference(nmr_job):
    env, job_id, ref_id = nmr_job
    _finish(env, ref_id, TMS, TMS_ISOS)
    data = env.client.get(f"/api/v1/jobs/{job_id}/nmr", headers=env.auth()).json()
    assert data["conversions"]["C"]["kind"] == "tms" and data["reference_state"] == "finished"
    shifts = {a["atom"]: a["shift_ppm"] for a in data["atoms"]}
    assert (shifts[1], shifts[0]) == (pytest.approx(184.0), pytest.approx(4.0))
    assert shifts[3] is None
    assert "gas-phase shifts" in " ".join(data["notes"])


def test_the_nmr_route_shows_shieldings_without_shifts_while_the_reference_is_pending(nmr_job):
    env, job_id, ref_id = nmr_job
    data = env.client.get(f"/api/v1/jobs/{job_id}/nmr", headers=env.auth()).json()
    assert data["reference_state"] == "pending" and data["reference_job_id"] == ref_id
    assert all(a["shift_ppm"] is None for a in data["atoms"])
    assert data["atoms"][1]["shielding_ppm"] == 0.0
    assert any("appear when the TMS reference job" in n for n in data["notes"])


def test_the_nmr_route_answers_404_for_a_result_without_an_nmr_block(api_env, completed_result):
    job_id = api_env.submit(1)["jobs"][0]["job_id"]
    api_env.tick()
    api_env.executor.finish(job_id, completed_result)
    api_env.tick()
    response = api_env.client.get(f"/api/v1/jobs/{job_id}/nmr", headers=api_env.auth())
    assert response.status_code == 404


def test_a_published_regression_that_does_not_match_the_level_is_refused_with_422(nmr_job):
    env, job_id, _ = nmr_job
    response = env.client.get(f"/api/v1/jobs/{job_id}/nmr?reference=published:none",
                              headers=env.auth())
    assert response.status_code == 422


def test_computing_the_reference_again_replaces_a_failed_one(nmr_job, completed_result):
    from qchem_workbench.core.result import Failure

    env, job_id, ref_id = nmr_job
    env.tick()
    env.executor.finish(ref_id, completed_result.model_copy(update={
        "status": "failed", "vibrations": None, "thermochemistry": None,
        "failure": Failure(reason="scf_not_converged", message="no")}))
    env.tick()
    assert env.client.get(f"/api/v1/jobs/{job_id}/nmr",
                          headers=env.auth()).json()["reference_state"] == "failed"
    new = env.client.post(f"/api/v1/jobs/{job_id}/nmr/reference", headers=env.auth()).json()
    assert new["reference_job_id"] != ref_id
    data = env.client.get(f"/api/v1/jobs/{job_id}/nmr", headers=env.auth()).json()
    assert (data["reference_state"], data["reference_job_id"]) == ("pending",
                                                                   new["reference_job_id"])


def test_computing_the_reference_while_one_is_pending_answers_the_pending_one(nmr_job):
    env, job_id, ref_id = nmr_job
    new = env.client.post(f"/api/v1/jobs/{job_id}/nmr/reference", headers=env.auth()).json()
    assert new["reference_job_id"] == ref_id


_ = make_provenance


def test_the_result_routes_methods_paragraph_states_the_conversion_the_nmr_view_uses(nmr_job):
    env, job_id, ref_id = nmr_job
    before = env.client.get(f"/api/v1/jobs/{job_id}/result", headers=env.auth()).json()
    assert "as stated with the shift table" in before["summary"]["methods_paragraph"]
    _finish(env, ref_id, TMS, TMS_ISOS)
    after = env.client.get(f"/api/v1/jobs/{job_id}/result", headers=env.auth()).json()
    assert "relative to tetramethylsilane" in after["summary"]["methods_paragraph"]


def test_measured_shifts_saved_with_the_job_are_paired_in_the_nmr_route(nmr_job):
    env, job_id, ref_id = nmr_job
    _finish(env, ref_id, TMS, TMS_ISOS)
    saved = env.client.put(f"/api/v1/jobs/{job_id}/nmr-annotations", headers=env.auth(), json={
        "measured": {"H": [], "C": [{"value_ppm": 206.0, "atoms": [], "label": ""}]},
        "reference": "auto", "nucleus_view": "C"})
    assert saved.status_code == 200
    match = env.client.get(f"/api/v1/jobs/{job_id}/nmr", headers=env.auth()).json()["match"]
    assert match["H"] is None
    [pair] = match["C"]["pairs"]
    assert (pair["how"], pair["group"], pair["difference_ppm"]) == ("ordered", "C2",
                                                                   pytest.approx(-22.0))


def test_a_saved_merge_joins_two_groups_in_the_nmr_route(nmr_job):
    env, job_id, _ = nmr_job
    env.client.put(f"/api/v1/jobs/{job_id}/nmr-annotations", headers=env.auth(),
                   json={"merges": [[0, 1]]})
    groups = env.client.get(f"/api/v1/jobs/{job_id}/nmr", headers=env.auth()).json()["groups"]
    assert [g["atoms"] for g in groups if g["element"] == "C"] == [[0, 1, 2]]


def test_a_measured_shift_of_500_ppm_is_refused_with_the_range(nmr_job):
    env, job_id, _ = nmr_job
    r = env.client.put(f"/api/v1/jobs/{job_id}/nmr-annotations", headers=env.auth(), json={
        "measured": {"H": [{"value_ppm": 500.0}], "C": []}})
    assert r.status_code == 422 and "between -50 and 400 ppm" in r.text


def test_a_second_save_based_on_an_old_record_is_refused_with_409(nmr_job):
    env, job_id, _ = nmr_job
    url = f"/api/v1/jobs/{job_id}/nmr-annotations"
    env.client.put(url, headers=env.auth(), json={"reference": "tms"})
    r = env.client.put(url, headers=env.auth(), json={"reference": "auto"})
    assert r.status_code == 409


def test_the_nmr_csv_export_states_the_conversion_and_the_gas_phase(nmr_job):
    env, job_id, ref_id = nmr_job
    _finish(env, ref_id, TMS, TMS_ISOS)
    lines = env.client.get(f"/api/v1/jobs/{job_id}/nmr/export", headers=env.auth(),
                           params={"nucleus": "C", "format": "csv"}).text.splitlines()
    assert lines[0] == "# acetone: computed NMR shifts"
    assert lines[1].startswith("# 13C shifts relative to tetramethylsilane")
    assert lines[2] == "# Gas-phase values; measured shifts depend on the solvent."
    assert lines[3:] == ["group,atoms,element,count,shielding_ppm,shift_ppm",
                         "C2,2,C,1,0.0000,184.0000", "C1,1 3,C,2,180.0000,4.0000"]


def test_every_nmr_jcamp_export_states_its_conversion_and_the_gas_phase(nmr_job):
    env, job_id, ref_id = nmr_job
    _finish(env, ref_id, TMS, TMS_ISOS)
    for nucleus in ("H", "C"):
        text = env.client.get(f"/api/v1/jobs/{job_id}/nmr/export", headers=env.auth(),
                              params={"nucleus": nucleus, "format": "jcamp"}).text
        assert "##$QCW PHASE=gas" in text and "tetramethylsilane" in text


def test_the_download_for_a_paper_holds_the_nmr_shifts_of_each_nucleus(nmr_job):
    import io
    import zipfile

    env, job_id, ref_id = nmr_job
    _finish(env, ref_id, TMS, TMS_ISOS)
    response = env.client.get(f"/api/v1/jobs/{job_id}/paper", headers=env.auth())
    names = zipfile.ZipFile(io.BytesIO(response.content)).namelist()
    assert {n.rsplit("/", 1)[-1] for n in names} >= {"acetone-nmr-1H.csv", "acetone-nmr-13C.csv"}


def test_the_methods_route_lists_the_nmr_methods_with_b3lyp_and_pbe0_on_the_gpu(api_env):
    data = api_env.client.get("/api/v1/methods", headers=api_env.auth()).json()
    assert [(m["name"], m["gpu_enabled"]) for m in data["nmr_methods"]] == [
        ("b3lyp", True), ("pbe0", True), ("cam-b3lyp", False), ("hf", False)]
    assert {r["name"] for r in data["nmr_refused"]} == {"r2scan-3c", "wb97x-3c", "wb97x-v"}
    assert data["nmr_defaults"]["basis"]["value"] == "pcsseg-2"


def test_a_result_from_before_the_commit_record_gets_no_shifts_and_is_told_to_run_again(
        api_env, tmp_path):
    manager = api_env.ctx.manager
    manager.reference_folder = lambda: tmp_path / "references"
    [view] = manager.submit(SubmissionRequest(
        project_id=api_env.project_id,
        calculation=resolve(CalculationRequest(task=Task.OPT, nmr={})),
        molecules=(NewJob(name="acetone", molecule=ACETONE),), route="cli", priority=1))
    [(ref, _)] = api_env.ctx.storage.jobs(project_id=reference_project_id(api_env.ctx.storage))
    old = nmr_result_for(ACETONE, nmr_block(ACETONE, ACETONE_ISOS))
    old = old.model_copy(update={"provenance": old.provenance.model_copy(
        update={"engine_commits": {}})})
    api_env.tick()
    api_env.executor.finish(view.spec.job_id, old)
    api_env.tick()
    _finish(api_env, ref.job_id, TMS, TMS_ISOS)
    data = api_env.client.get(f"/api/v1/jobs/{view.spec.job_id}/nmr",
                              headers=api_env.auth()).json()
    assert all(a["shift_ppm"] is None for a in data["atoms"])
    assert any("does not record which commit of pyscf-properties" in n
               and "Run the job again" in n for n in data["notes"])
