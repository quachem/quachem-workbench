import io
import zipfile

import pytest

from qchem_workbench.api.downloads import DownloadTokens
from qchem_workbench.chem.prepare import MAX_SMILES_CHARS
from qchem_workbench.storage.archive import ArchiveChanged


def test_the_method_list_carries_each_methods_caveat_notes(api_env):
    body = api_env.client.get("/api/v1/methods", headers=api_env.auth()).json()
    r2 = next(m for m in body["methods"] if m["name"] == "r2scan-3c")
    assert (r2["display"], r2["basis_fixed"], r2["gpu_enabled"]) == ("r2SCAN-3c", True, False)
    assert r2["notes"] and r2["source"]
    assert body["default_method"] == "r2scan-3c" and body["default_method_provisional"] is True
    assert {"name": "def2-svp", "display": "def2-SVP"} in body["bases"]


def test_the_method_list_needs_a_credential(api_env):
    assert api_env.client.get("/api/v1/methods").status_code == 401


def test_a_browser_session_can_read_the_method_list_and_prepare_a_structure(api_env):
    browser = api_env.browser()
    assert browser.get("/api/v1/methods").status_code == 200
    assert browser.post("/api/v1/molecules/prepare",
                        json={"format": "smiles", "text": "O"}).status_code == 200


def test_preparing_smiles_returns_the_3d_structure_and_its_xyz(api_env):
    body = api_env.client.post("/api/v1/molecules/prepare", headers=api_env.auth(),
                               json={"format": "smiles", "text": "CC=O",
                                     "name": "acetaldehyde"}).json()
    assert body["formula"] == "C2H4O" and body["xyz"].startswith("7\nacetaldehyde\n")
    assert len(body["molecule"]["elements"]) == 7


def test_a_structure_rdkit_cannot_read_is_refused_with_422(api_env):
    r = api_env.client.post("/api/v1/molecules/prepare", headers=api_env.auth(),
                            json={"format": "mol", "text": "nonsense"})
    assert r.status_code == 422 and "could not read the structure" in r.json()["detail"]


def test_a_smiles_string_over_the_limit_is_refused_with_422_naming_the_limit(api_env):
    r = api_env.client.post("/api/v1/molecules/prepare", headers=api_env.auth(),
                            json={"format": "smiles", "text": "C" * (MAX_SMILES_CHARS + 1)})
    assert r.status_code == 422 and str(MAX_SMILES_CHARS) in r.json()["detail"]


def test_an_unknown_format_or_extra_field_is_refused_with_422(api_env):
    for body in ({"format": "cif", "text": "x"}, {"format": "smiles", "text": "O", "extra": 1}):
        r = api_env.client.post("/api/v1/molecules/prepare", headers=api_env.auth(), json=body)
        assert r.status_code == 422


def test_a_request_body_over_the_service_limit_is_refused_with_413(api_env):
    r = api_env.client.post("/api/v1/molecules/prepare", headers=api_env.auth(),
                            content=b"x" * (17 * 1024 * 1024))
    assert r.status_code == 413


def test_a_project_archive_is_a_zip_with_its_methods_document(api_env):
    r = api_env.client.get(f"/api/v1/projects/{api_env.project_id}/archive",
                           headers=api_env.auth())
    assert r.headers["content-type"] == "application/zip"
    assert r.headers["content-disposition"] == 'attachment; filename="project.zip"'
    assert "project/METHODS.md" in zipfile.ZipFile(io.BytesIO(r.content)).namelist()


def test_an_archive_of_an_unknown_project_is_404(api_env):
    r = api_env.client.get("/api/v1/projects/nope/archive", headers=api_env.auth())
    assert r.status_code == 404


def test_an_archive_needs_a_credential(api_env):
    assert api_env.client.get(f"/api/v1/projects/{api_env.project_id}/archive").status_code == 401


def test_an_archive_never_holds_the_token_or_a_sign_in_file(api_env):
    api_env.client.post("/api/v1/auth/browser-code", headers=api_env.auth())
    token = api_env.ctx.home.token.read_text().strip()
    r = api_env.client.get(f"/api/v1/projects/{api_env.project_id}/archive",
                           headers=api_env.auth())
    archive = zipfile.ZipFile(io.BytesIO(r.content))
    assert token.encode() not in b"".join(archive.read(n) for n in archive.namelist())
    assert not any("signin" in n or n.endswith("/token") for n in archive.namelist())


# The name lookup, against a fake PubChem ----------------------------------------------------

ACETALDEHYDE = {"PropertyTable": {"Properties": [{"CID": 177, "MolecularFormula": "C2H4O",
                                                  "SMILES": "CC=O", "Charge": 0,
                                                  "Title": "Acetaldehyde"}]}}


def _fake_pubchem(api_env, tmp_path, handler=None):
    import httpx

    from qchem_workbench.chem.pubchem import PubChemClient

    sent = []

    def respond(request):
        sent.append(request.content.decode())
        return handler(request) if handler else httpx.Response(200, json=ACETALDEHYDE)

    api_env.ctx.pubchem = PubChemClient(tmp_path / "cache.json",
                                        transport=httpx.MockTransport(respond))
    return sent


def test_a_name_is_looked_up_in_pubchem_when_lookup_is_on(api_env, tmp_path):
    sent = _fake_pubchem(api_env, tmp_path)
    body = api_env.client.get("/api/v1/lookup/name", params={"q": "acetaldehyde"},
                              headers=api_env.auth()).json()
    assert (body["cid"], body["smiles"], body["title"]) == (177, "CC=O", "Acetaldehyde")
    assert body["url"] == "https://pubchem.ncbi.nlm.nih.gov/compound/177"
    assert sent == ["name=acetaldehyde"]


def test_a_lookup_answer_lists_every_match_beside_the_first_ones_fields(api_env, tmp_path):
    import httpx

    rows = [{"CID": 702, "Title": "Ethanol", "SMILES": "CCO", "MolecularFormula": "C2H6O",
             "Charge": 0},
            {"CID": 6432036, "Title": "Ethanol-d", "SMILES": "[2H]OCC",
             "MolecularFormula": "C2H6O", "Charge": 0}]
    _fake_pubchem(api_env, tmp_path, lambda r: httpx.Response(
        200, json={"PropertyTable": {"Properties": rows}}))
    body = api_env.client.get("/api/v1/lookup/name", params={"q": "ethanol"},
                              headers=api_env.auth()).json()
    assert (body["cid"], body["title"]) == (702, "Ethanol")
    assert [(m["cid"], m["title"], m["formula"]) for m in body["matches"]] == [
        (702, "Ethanol", "C2H6O"), (6432036, "Ethanol-d", "C2H6O")]


def test_a_browser_session_can_look_a_name_up(api_env, tmp_path):
    _fake_pubchem(api_env, tmp_path)
    assert api_env.browser().get("/api/v1/lookup/name", params={"q": "x"}).status_code == 200


def test_a_lookup_needs_a_credential(api_env, tmp_path):
    sent = _fake_pubchem(api_env, tmp_path)
    assert api_env.client.get("/api/v1/lookup/name", params={"q": "x"}).status_code == 401
    assert sent == []


def test_no_name_is_sent_to_pubchem_while_lookup_is_off_and_the_answer_says_so(api_env, tmp_path):
    sent = _fake_pubchem(api_env, tmp_path)
    api_env.ctx.settings.update(name_lookup=False)
    r = api_env.client.get("/api/v1/lookup/name", params={"q": "acetaldehyde"},
                           headers=api_env.auth())
    assert r.status_code == 409 and "turned off" in r.json()["detail"] and sent == []


def test_turning_lookup_off_through_the_settings_route_stops_the_next_lookup(api_env, tmp_path):
    sent = _fake_pubchem(api_env, tmp_path)
    assert api_env.client.get("/api/v1/settings", headers=api_env.auth()).json()["name_lookup"]
    changed = api_env.client.patch("/api/v1/settings", json={"name_lookup": False},
                                   headers=api_env.auth())
    assert changed.json()["name_lookup"] is False
    r = api_env.client.get("/api/v1/lookup/name", params={"q": "benzene"}, headers=api_env.auth())
    assert r.status_code == 409 and sent == []


def test_an_unknown_name_is_404_and_pubchem_failing_is_503(api_env, tmp_path):
    import httpx

    _fake_pubchem(api_env, tmp_path, lambda r: httpx.Response(404, json={}))
    r = api_env.client.get("/api/v1/lookup/name", params={"q": "zzz"}, headers=api_env.auth())
    assert r.status_code == 404 and "no compound named 'zzz'" in r.json()["detail"]
    _fake_pubchem(api_env, tmp_path, lambda r: httpx.Response(500))
    r = api_env.client.get("/api/v1/lookup/name", params={"q": "zzz"}, headers=api_env.auth())
    assert r.status_code == 503 and "HTTP 500" in r.json()["detail"]


def test_text_that_cannot_be_a_name_is_422_and_nothing_is_sent(api_env, tmp_path):
    sent = _fake_pubchem(api_env, tmp_path)
    for q in ("", "x" * 201, "a\x00b"):
        r = api_env.client.get("/api/v1/lookup/name", params={"q": q}, headers=api_env.auth())
        assert r.status_code == 422, q
    assert sent == []


def test_a_name_pubchem_rejects_is_422_with_a_plain_reason(api_env, tmp_path):
    import httpx

    _fake_pubchem(api_env, tmp_path, lambda r: httpx.Response(400, json={}))
    r = api_env.client.get("/api/v1/lookup/name", params={"q": "(("}, headers=api_env.auth())
    assert r.status_code == 422 and "PubChem cannot use this name" in r.json()["detail"]


# Empty sketches and busy services ------------------------------------------------------------

def test_the_empty_mol_block_of_an_empty_sketch_is_422_and_not_a_server_error(api_env):
    empty = """
  Ketcher 11252612212D 1   1.00000     0.00000     0

  0  0  0  0  0  0  0  0  0  0999 V2000
M  END
"""

    r = api_env.client.post("/api/v1/molecules/prepare", headers=api_env.auth(),
                            json={"format": "mol", "text": empty})
    assert r.status_code == 422 and "the structure has no atoms" in r.json()["detail"]


def test_a_preparation_that_cannot_start_within_a_few_seconds_is_503_with_a_plain_reason(
        api_env, monkeypatch):
    from qchem_workbench.api import molecules

    monkeypatch.setattr(molecules, "WAIT_FOR_TURN_S", 0.05)
    assert molecules._PREPARING.acquire(blocking=False) and molecules._PREPARING.acquire(
        blocking=False)
    try:
        r = api_env.client.post("/api/v1/molecules/prepare", headers=api_env.auth(),
                                json={"format": "smiles", "text": "O"})
    finally:
        molecules._PREPARING.release()
        molecules._PREPARING.release()
    assert r.status_code == 503
    assert r.json()["detail"] == "the service is preparing other structures; try again in a moment"
    assert api_env.client.post("/api/v1/molecules/prepare", headers=api_env.auth(),
                               json={"format": "smiles", "text": "O"}).status_code == 200


def test_a_second_archive_of_the_same_project_at_the_same_time_is_503(api_env):
    from qchem_workbench.api import molecules

    path = str(api_env.ctx.storage.find_project(api_env.project_id).path)
    molecules._ARCHIVING_PROJECTS.add(path)
    try:
        r = api_env.client.get(f"/api/v1/projects/{api_env.project_id}/archive",
                               headers=api_env.auth())
    finally:
        molecules._ARCHIVING_PROJECTS.discard(path)
    assert r.status_code == 503
    assert r.json()["detail"] == ("an archive of this project is already being made; try again "
                                  "when it is done")
    assert api_env.client.get(f"/api/v1/projects/{api_env.project_id}/archive",
                              headers=api_env.auth()).status_code == 200


def test_a_third_archive_at_the_same_time_is_503_and_the_slots_are_given_back(api_env):
    from qchem_workbench.api import molecules

    assert molecules._ARCHIVING.acquire(blocking=False) and molecules._ARCHIVING.acquire(
        blocking=False)
    try:
        r = api_env.client.get(f"/api/v1/projects/{api_env.project_id}/archive",
                               headers=api_env.auth())
    finally:
        molecules._ARCHIVING.release()
        molecules._ARCHIVING.release()
    assert r.status_code == 503 and "two archives are being made already" in r.json()["detail"]
    for _ in range(3):  # the failed request kept nothing
        assert api_env.client.get(f"/api/v1/projects/{api_env.project_id}/archive",
                                  headers=api_env.auth()).status_code == 200


# The streamed archive and its single-use links ----------------------------------------------

def _project_path(api_env):
    return api_env.ctx.storage.find_project(api_env.project_id).path


def test_the_archive_is_streamed_without_a_length_and_says_how_many_files_it_holds_and_leaves_out(
        api_env):
    import os

    outside = _project_path(api_env).parent / "outside.txt"
    outside.write_text("outside")
    job = _project_path(api_env) / "jobs" / "job-1"
    job.mkdir(parents=True)
    (job / "job.json").write_text("{}")
    os.link(outside, job / "linked.txt")
    r = api_env.client.get(f"/api/v1/projects/{api_env.project_id}/archive", headers=api_env.auth())
    assert "content-length" not in r.headers
    assert (r.headers["x-qcw-archive-files"], r.headers["x-qcw-archive-skipped"]) == ("2", "1")
    archive = zipfile.ZipFile(io.BytesIO(r.content))
    assert "- jobs/job-1/linked.txt" in archive.read("project/METHODS.md").decode()


def test_a_link_gives_a_download_that_needs_no_credential_and_works_once(api_env):
    link = api_env.client.post(f"/api/v1/projects/{api_env.project_id}/archive-link",
                               headers=api_env.auth()).json()
    assert link["filename"] == "project.zip" and link["expires_in_seconds"] == 60
    assert (link["files"], link["skipped"]) == (1, 0)
    assert link["url"].startswith("/api/v1/downloads/archive?token=") and len(link["url"]) > 60
    first = api_env.client.get(link["url"])  # no token header, no cookie, no session key
    assert first.status_code == 200 and first.headers["content-type"] == "application/zip"
    assert first.headers["content-disposition"] == 'attachment; filename="project.zip"'
    assert "project/METHODS.md" in zipfile.ZipFile(io.BytesIO(first.content)).namelist()
    again = api_env.client.get(link["url"])
    assert again.status_code == 401
    assert again.json()["detail"] == ("this download link is not valid: it works once, for 60 "
                                      "seconds; ask for a new one")


def test_a_browser_session_asks_for_a_link_and_other_callers_without_credentials_cannot(api_env):
    path = f"/api/v1/projects/{api_env.project_id}/archive-link"
    assert api_env.browser().post(path).status_code == 200
    assert api_env.client.post(path).status_code == 401
    assert api_env.client.post("/api/v1/projects/nope/archive-link",
                               headers=api_env.auth()).status_code == 404


def test_a_guessed_or_missing_token_is_401_and_the_token_is_never_logged(api_env, caplog):
    assert api_env.client.get("/api/v1/downloads/archive").status_code == 401
    assert api_env.client.get("/api/v1/downloads/archive?token=guess").status_code == 401
    link = api_env.client.post(f"/api/v1/projects/{api_env.project_id}/archive-link",
                               headers=api_env.auth()).json()
    token = link["url"].split("token=")[1]
    with caplog.at_level("DEBUG"):
        api_env.client.get(link["url"])
        api_env.client.get(link["url"])
    # the test client's own request log shows the address; the service logs nothing with it
    service = [r.getMessage() for r in caplog.records
               if r.name.startswith(("qchem_workbench", "uvicorn", "fastapi", "starlette"))]
    assert [m for m in service if token in m] == []


def test_a_token_that_is_older_than_sixty_seconds_is_refused(api_env):
    clock = type("Clock", (), {"now": 500.0, "__call__": lambda self: self.now})()
    api_env.ctx.downloads = DownloadTokens(clock=clock)
    link = api_env.client.post(f"/api/v1/projects/{api_env.project_id}/archive-link",
                               headers=api_env.auth()).json()
    clock.now += 60.0
    assert api_env.client.get(link["url"]).status_code == 401


def test_a_link_for_a_project_that_cannot_be_archived_is_409_when_the_link_is_asked_for(api_env):
    api_env.ctx.storage.find_project(api_env.project_id)
    protected = api_env.ctx.home.root
    folder = _project_path(api_env)
    api_env.ctx.home = type(api_env.ctx.home)(folder)  # the service's data folder is the project
    try:
        r = api_env.client.post(f"/api/v1/projects/{api_env.project_id}/archive-link",
                                headers=api_env.auth())
    finally:
        api_env.ctx.home = type(api_env.ctx.home)(protected)
    assert r.status_code == 409 and "the service's own data" in r.json()["detail"]


def _job_folder(api_env):
    job = _project_path(api_env) / "jobs" / "job-1"
    job.mkdir(parents=True)
    (job / "job.json").write_text("{}")
    (job / "events.jsonl").write_text("at link time")
    return job


def test_a_download_serves_the_plan_made_when_the_link_was_issued(api_env):
    job = _job_folder(api_env)
    link = api_env.client.post(f"/api/v1/projects/{api_env.project_id}/archive-link",
                               headers=api_env.auth()).json()
    assert link["files"] == 3
    (job / "added-later.json").write_text("{}")  # not in the plan
    response = api_env.client.get(link["url"])
    names = zipfile.ZipFile(io.BytesIO(response.content)).namelist()
    assert response.headers["x-qcw-archive-files"] == "3"
    assert "project/jobs/job-1/events.jsonl" in names
    assert "project/jobs/job-1/added-later.json" not in names


def test_a_download_of_a_file_removed_after_the_link_ends_with_an_error_not_a_short_archive(
        api_env):
    job = _job_folder(api_env)
    link = api_env.client.post(f"/api/v1/projects/{api_env.project_id}/archive-link",
                               headers=api_env.auth()).json()
    (job / "events.jsonl").unlink()
    with pytest.raises(ArchiveChanged,
                       match="events.jsonl changed while the archive was being written"):
        api_env.client.get(link["url"])


def test_an_archive_response_nobody_iterates_starts_no_writer_and_frees_its_slot_when_dropped(
        api_env):
    import gc
    import threading

    from qchem_workbench.api import molecules

    info = api_env.ctx.storage.find_project(api_env.project_id)
    response = molecules._archive_response(api_env.ctx, info)
    assert str(info.path) in molecules._ARCHIVING_PROJECTS  # busy answers come before the headers
    assert not [t for t in threading.enumerate() if t.name == "archive-writer"]
    del response
    gc.collect()
    assert molecules._ARCHIVING_PROJECTS == set()


def test_preparing_two_separate_molecules_returns_each_with_its_own_xyz(api_env):
    body = api_env.client.post("/api/v1/molecules/prepare", headers=api_env.auth(),
                               json={"format": "smiles", "text": "O.C"}).json()
    assert [f["formula"] for f in body["fragments"]] == ["H2O", "CH4"]
    assert body["fragments"][0]["xyz"].startswith("3\n")
    assert (body["formula"], body["together_geometry"], body["molecule"], body["xyz"]) == (
        "CH6O", False, None, None)


def test_checking_a_smiles_string_returns_its_formula_without_preparing_it(api_env):
    body = api_env.client.post("/api/v1/molecules/check", headers=api_env.auth(),
                               json={"text": "CCO"}).json()
    assert (body["ok"], body["formula"], body["atoms"], body["problems"]) == (True, "C2H6O", 9, [])


def test_checking_the_digit_zero_returns_the_plain_explanation(api_env):
    body = api_env.client.post("/api/v1/molecules/check", headers=api_env.auth(),
                               json={"text": "0"}).json()
    assert body["ok"] is False
    assert body["problems"][0]["fix"] == "For oxygen, type the capital letter O; water is O."


def test_checking_a_string_with_a_dot_reports_two_molecules_and_no_problem(api_env):
    body = api_env.client.post("/api/v1/molecules/check", headers=api_env.auth(),
                               json={"text": "CCO.O"}).json()
    assert (body["ok"], body["fragments"], body["formula"], body["problems"]) == (
        True, 2, "C2H8O2", [])


def test_checking_a_word_says_it_reads_as_a_name(api_env):
    body = api_env.client.post("/api/v1/molecules/check", headers=api_env.auth(),
                               json={"text": "water"}).json()
    assert (body["ok"], body["looks_like_name"]) == (False, True)


def test_a_depiction_is_an_svg_image_without_scripts(api_env):
    r = api_env.client.post("/api/v1/molecules/depict", headers=api_env.auth(),
                            json={"format": "smiles", "text": "CC=O", "theme": "light"})
    assert r.status_code == 200 and r.headers["content-type"].startswith("image/svg+xml")
    assert r.text.lstrip().startswith("<?xml") and "<script" not in r.text


def test_a_depiction_from_an_xyz_file_finds_the_bond_from_the_distance(api_env):
    pair = "2\nC-O\nC 0.000 0.000 0.000\nO 1.430 0.000 0.000\n"
    r = api_env.client.post("/api/v1/molecules/depict", headers=api_env.auth(),
                            params={"molblock": 1}, json={"format": "xyz", "text": pair,
                                                          "theme": "light"})
    assert r.status_code == 200 and r.json()["molblock"].splitlines()[3].split()[:2] == ["2", "1"]


def test_a_depiction_of_text_rdkit_cannot_read_is_refused_with_422(api_env):
    r = api_env.client.post("/api/v1/molecules/depict", headers=api_env.auth(),
                            json={"format": "smiles", "text": "O2", "theme": "light"})
    assert r.status_code == 422


def test_the_molblock_of_ethanol_has_three_heavy_atoms_and_two_bonds(api_env):
    r = api_env.client.post("/api/v1/molecules/depict", headers=api_env.auth(),
                            params={"molblock": 1}, json={"format": "smiles", "text": "CCO",
                                                          "theme": "light"})
    assert r.json()["molblock"].splitlines()[3].split()[:2] == ["3", "2"]


def test_checking_a_smiles_string_of_more_than_300_atoms_says_so_in_plain_words(api_env):
    body = api_env.client.post("/api/v1/molecules/check", headers=api_env.auth(),
                               json={"text": "C" * 120}).json()
    assert body["ok"] is False
    assert body["problems"][0]["message"] == (
        "This molecule has 362 atoms with its hydrogens; the workbench handles at most 300.")


def test_the_basis_list_offers_the_curated_sets_and_finds_others_by_a_loose_name(api_env):
    body = api_env.client.get("/api/v1/basis-sets", params={"q": "DEF2 tzvpp"},
                              headers=api_env.auth()).json()
    assert {"name": "def2-tzvp", "display": "def2-TZVP"} in body["curated"]
    assert body["matches"][0] == {"name": "def2-tzvpp", "display": "def2-TZVPP"}


def test_a_basis_search_without_text_lists_no_matches_and_respects_the_limit(api_env):
    empty = api_env.client.get("/api/v1/basis-sets", headers=api_env.auth()).json()
    assert empty["matches"] == [] and len(empty["curated"]) == 6
    few = api_env.client.get("/api/v1/basis-sets", params={"q": "def2", "limit": 3},
                             headers=api_env.auth()).json()
    assert len(few["matches"]) == 3


def test_a_basis_without_iodine_is_named_before_submission(api_env):
    body = api_env.client.post("/api/v1/basis-sets/check", headers=api_env.auth(),
                               json={"name": "6-31g", "elements": ["C", "H", "I"]}).json()
    assert body["ok"] is False and body["message"].startswith("6-31G does not cover I")


def test_a_basis_covering_every_element_passes_the_check(api_env):
    body = api_env.client.post("/api/v1/basis-sets/check", headers=api_env.auth(),
                               json={"name": "def2-tzvp", "elements": ["C", "H"]}).json()
    assert body == {"ok": True, "message": "def2-TZVP covers C, H.", "suggestions": []}


def test_a_misspelt_basis_name_comes_back_with_suggestions(api_env):
    body = api_env.client.post("/api/v1/basis-sets/check", headers=api_env.auth(),
                               json={"name": "def2-tzvpq", "elements": ["C"]}).json()
    assert body["ok"] is False and "def2-TZVP" in body["suggestions"]


def test_every_default_has_a_plain_label():
    from qchem_workbench.core.defaults import DEFAULTS, SETTING_LABEL
    assert set(DEFAULTS) <= set(SETTING_LABEL) and all("_" not in v for v in SETTING_LABEL.values())


def test_the_method_list_carries_each_default_with_its_plain_label_and_source(api_env):
    body = api_env.client.get("/api/v1/methods", headers=api_env.auth()).json()
    grid = next(d for d in body["defaults"] if d["key"] == "grid_level")
    assert (grid["label"], grid["value"], grid["provisional"]) == ("integration grid", 3, True)
    assert grid["source"].startswith("PySCF 2.15.1 default")


def test_the_method_list_says_which_methods_use_a_provisional_density_fitting_choice(api_env):
    body = api_env.client.get("/api/v1/methods", headers=api_env.auth()).json()
    by_name = {m["name"]: m for m in body["methods"]}
    b3lyp = by_name["b3lyp-d3bj"]
    assert (b3lyp["density_fitting"], b3lyp["density_fitting_provisional"]) == (False, True)
    assert b3lyp["density_fitting_source"].startswith("The workbench chose exact Coulomb")
    assert by_name["r2scan-3c"]["density_fitting_provisional"] is False
