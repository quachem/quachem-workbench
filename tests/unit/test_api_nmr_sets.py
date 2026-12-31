import io
import json
import zipfile

from qchem_workbench.storage.records import JobSetRecord

BUTANOL_JOB = ('[calculation]\ntask = "opt"\nmethod = "hf"\nbasis = "def2-svp"\n'
               '[calculation.nmr]\n[[molecule]]\nname = "butanol"\nsmiles = "CCCCO"\n')
TWO_CANDIDATES_JOB = ('[calculation]\ntask = "opt"\nmethod = "hf"\nbasis = "def2-svp"\n'
                      '[calculation.nmr]\n'
                      '[[molecule]]\nname = "2-butanol"\nsmiles = "CC(O)CC"\n'
                      '[[molecule]]\nname = "2-methyl-1-propanol"\nsmiles = "CC(C)CO"\n')


def _post(env, **body):
    return env.client.post("/api/v1/sets/nmr", headers=env.auth(),
                           json={"project": "Test", **body})


def test_an_nmr_set_with_a_conformer_search_submits_one_job_per_conformer(api_env):
    out = _post(api_env, name="butanol", input_toml=BUTANOL_JOB,
                conformer_settings={"max_conformers": 3}).json()
    record = api_env.ctx.storage.job_set(out["set_id"])
    assert record.kind == "nmr" and len(record.nmr.members) == len(out["jobs"]) <= 3
    assert {m.candidate for m in record.nmr.members} == {"butanol"} and record.nmr.rdkit_version
    assert out["conformer_searches"][0]["rotatable_bonds"] == 2
    assert [j["name"] for j in out["jobs"]][0] == "butanol, conformer 1"


def test_an_nmr_set_without_an_nmr_section_is_refused_with_the_reason(api_env):
    r = _post(api_env, name="x", input_toml=BUTANOL_JOB.replace("[calculation.nmr]\n", ""),
              conformer_search=False)
    assert r.status_code == 422
    assert "An NMR set needs a [calculation.nmr] section in its job file." in r.text


def test_two_candidates_without_a_search_form_one_set_with_two_candidates(api_env):
    out = _post(api_env, name="isomers", input_toml=TWO_CANDIDATES_JOB,
                conformer_search=False).json()
    record = api_env.ctx.storage.job_set(out["set_id"])
    assert record.nmr.candidates == ("2-butanol", "2-methyl-1-propanol")
    assert [m.source for m in record.nmr.members] == ["researcher", "researcher"]


def test_the_set_nmr_route_lists_each_candidates_conformers_before_any_finishes(api_env):
    out = _post(api_env, name="isomers", input_toml=TWO_CANDIDATES_JOB,
                conformer_search=False).json()
    data = api_env.client.get(f"/api/v1/sets/{out['set_id']}/nmr", headers=api_env.auth()).json()
    assert [c["name"] for c in data["candidates"]] == ["2-butanol", "2-methyl-1-propanol"]
    assert data["candidates"][0]["conformers"][0]["excluded_reason"] == "the job has not finished"
    assert data["ranked_by"] is None


def test_a_plain_set_has_no_nmr_view(api_env):
    out = api_env.submit(2)
    r = api_env.client.get(f"/api/v1/sets/{out['set_id']}/nmr", headers=api_env.auth())
    assert r.status_code == 404


def test_a_version_1_job_set_record_still_reads():
    record = JobSetRecord.model_validate_json(json.dumps({
        "schema_version": 1, "set_id": "s1", "project_id": "p1", "name": "isomers",
        "created_at": "2026-11-23T12:00:00Z", "route": "cli", "actor": None,
        "job_ids": ["j1", "j2"]}))
    assert (record.kind, record.nmr) == ("plain", None)


def test_a_set_measured_shift_with_atom_numbers_is_refused(api_env):
    out = _post(api_env, name="isomers", input_toml=TWO_CANDIDATES_JOB,
                conformer_search=False).json()
    r = api_env.client.put(f"/api/v1/sets/{out['set_id']}/nmr-annotations",
                           headers=api_env.auth(),
                           json={"measured": {"H": [{"value_ppm": 1.0, "atoms": [3]}], "C": []}})
    assert r.status_code == 422 and "Atom numbers differ between candidates" in r.text


def test_set_measured_shifts_read_back_as_they_were_saved(api_env):
    out = _post(api_env, name="isomers", input_toml=TWO_CANDIDATES_JOB,
                conformer_search=False).json()
    url = f"/api/v1/sets/{out['set_id']}/nmr-annotations"
    api_env.client.put(url, headers=api_env.auth(),
                       json={"measured": {"H": [], "C": [{"value_ppm": 69.3}]}})
    assert api_env.client.get(url, headers=api_env.auth()).json()["measured"]["C"][0][
        "value_ppm"] == 69.3


def test_an_nmr_sets_paper_download_says_how_its_conformers_were_found(api_env):
    from helpers import nmr_block, nmr_result_for

    out = _post(api_env, name="butanol", input_toml=BUTANOL_JOB,
                conformer_settings={"max_conformers": 1}).json()
    api_env.tick()
    [job] = out["jobs"]
    molecule = api_env.ctx.storage.spec(job["job_id"]).molecule
    api_env.executor.finish(job["job_id"], nmr_result_for(
        molecule, nmr_block(molecule, [100.0] * len(molecule.elements))))
    api_env.tick()
    r = api_env.client.get(f"/api/v1/sets/{out['set_id']}/paper", headers=api_env.auth())
    text = zipfile.ZipFile(io.BytesIO(r.content)).read("METHODS.md").decode()
    assert "using the ETKDG method (Riniker and Landrum, 2015; Wang et al., 2020)" in text
    assert "NMR shielding tensors were computed" in text and "{cite:" not in text
    assert text.split("## References")[1].count("Merck molecular force field") == 1
