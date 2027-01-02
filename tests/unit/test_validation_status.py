"""The validation-status registry and the notes jobs carry for unvalidated capabilities."""

from pathlib import Path

import pytest

from qchem_workbench.core.calculation import CalculationRequest, Task, resolve
from qchem_workbench.core.nmr_step import NmrRequest
from qchem_workbench.core.uvvis import UvVisRequest
from qchem_workbench.core.validation_status import (
    REGENERATE,
    custom_script_capabilities,
    lookup,
    render_page,
    unvalidated_capabilities,
)

PAGE = Path(__file__).parents[2] / "docs" / "validation-status.md"
WATER = ("O", "H", "H")


def _notes(request: CalculationRequest, elements=WATER, charges=(0,)) -> list[str]:
    return [u.note for u in unvalidated_capabilities(resolve(request), elements, charges)]


def test_the_default_method_is_validated_with_its_published_report():
    entry = lookup("method:r2scan-3c/def2-mtzvpp")
    assert entry.status == "validated"
    assert entry.evidence == ("docs/evidence/2026-11-28-validation-workstation/"
                              "a1-rescored-2026-11-30/README.md")


def test_uv_vis_and_its_solvent_model_are_validated_by_their_published_report():
    entry = lookup("spectrum:uv-vis")
    report = "docs/evidence/2026-12-31-uv-vis-validation/README.md"
    assert (entry.status, entry.evidence) == ("validated", report)
    assert (lookup("solvent:pcm").status, lookup("solvent:pcm").evidence) == ("validated", report)
    assert (PAGE.parents[1] / report).is_file()
    assert "Sarkar et al. 2021" in entry.reference


def test_an_unknown_capability_key_is_refused():
    with pytest.raises(KeyError):
        lookup("method:b3lyp/sto-3g")


def test_a_single_point_with_a_validated_method_on_an_organic_molecule_has_no_notes():
    assert _notes(CalculationRequest(task=Task.SINGLE_POINT)) == []
    assert _notes(CalculationRequest(task=Task.OPT, method="b3lyp-d3bj")) == []


@pytest.mark.parametrize("step", [
    {}, {"solvent": "ethanol"}, {"method": "pbe0"}, {"method": "b3lyp", "basis": "aug-cc-pVTZ"},
    {"method": "wb97x-3c"}, {"method": "hf"}])
def test_a_uv_vis_step_at_a_level_the_tiers_tested_carries_no_note(step):
    request = CalculationRequest(task=Task.SINGLE_POINT, uv_vis=UvVisRequest(**step))
    assert _notes(request) == []


@pytest.mark.parametrize(("step", "level"), [
    ({"approximation": "tda"}, "CAM-B3LYP/def2-TZVP (TDA)"),
    ({"method": "wb97x-3c", "approximation": "tda"}, "ωB97X-3c (TDA)"),
    ({"method": "pbe0", "basis": "def2-svp"}, "PBE0/def2-SVP"),
    ({"method": "hf", "basis": "aug-cc-pvtz"}, "Hartree-Fock/aug-cc-pVTZ")])
def test_a_uv_vis_step_at_an_untested_level_names_it_in_its_note(step, level):
    request = CalculationRequest(task=Task.SINGLE_POINT, uv_vis=UvVisRequest(**step))
    assert _notes(request) == [
        f"UV-Vis spectra with {level} are unvalidated. Please check your work."]


def test_a_metal_carries_the_exact_metals_note():
    notes = _notes(CalculationRequest(task=Task.SINGLE_POINT), ("Zn", "Cl", "Cl"))
    assert notes == ["Metals are unvalidated. Please check your work."]


def test_other_elements_are_named_in_their_note_in_periodic_order():
    notes = _notes(CalculationRequest(task=Task.OPT), ("I", "C", "Br", "H"))
    assert notes == ["Molecules with Br, I are unvalidated. Please check your work."]


@pytest.mark.parametrize("element", ["B", "Si", "P", "Br", "Sb", "Te", "I"])
def test_an_element_compared_for_energies_has_no_note_in_a_single_point(element):
    assert _notes(CalculationRequest(task=Task.SINGLE_POINT), (element, "H")) == []


def test_an_element_no_tier_computed_keeps_its_note_in_a_single_point():
    assert _notes(CalculationRequest(task=Task.SINGLE_POINT), ("Se", "H", "H")) == [
        "Molecules with Se are unvalidated. Please check your work."]


def test_an_nmr_step_keeps_the_note_of_an_element_compared_for_energies_only():
    request = CalculationRequest(task=Task.SINGLE_POINT, nmr=NmrRequest())
    assert "Molecules with Si are unvalidated. Please check your work." in _notes(
        request, ("Si", "H"))


@pytest.mark.parametrize(("task", "charge"), [
    (Task.OPT, 1), (Task.OPT, -1), (Task.SINGLE_POINT, 2), (Task.SINGLE_POINT, -2)])
def test_an_ion_outside_the_compared_energies_carries_the_charged_molecules_note(task, charge):
    notes = _notes(CalculationRequest(task=task), ("N", "H"), (charge,))
    assert notes == ["Charged molecules are unvalidated. Please check your work."]


@pytest.mark.parametrize("charge", [1, -1])
def test_the_single_point_energy_of_an_ion_of_charge_one_has_no_note(charge):
    assert _notes(CalculationRequest(task=Task.SINGLE_POINT), ("N", "H"), (charge,)) == []


def test_the_energies_of_cations_and_heavier_elements_cite_the_coverage_report():
    report = "docs/evidence/2026-12-31-coverage/README.md"
    for key in ("elements:energies", "charge:cation-energies"):
        assert (lookup(key).status, lookup(key).evidence) == ("validated", report)
    assert (PAGE.parents[1] / report).is_file()


def test_the_energies_of_anions_and_boron_cite_the_barrier_report():
    report = "docs/evidence/2026-12-31-ts-barriers/README.md"
    for key in ("elements:boron-energies", "charge:anion-energies"):
        assert (lookup(key).status, lookup(key).evidence) == ("validated", report)
    assert (PAGE.parents[1] / report).is_file()


def test_large_molecules_are_queued_with_l7_s30l_pconf21_and_mconf_named():
    entry = lookup("size:large")
    assert entry.status == "queued"
    for name in ("PCONF21", "MCONF", "L7", "S30L", "Sedlak et al.", "Sure and Grimme"):
        assert name in entry.reference


def test_a_molecule_of_37_atoms_carries_the_large_molecules_note():
    request = resolve(CalculationRequest(task=Task.SINGLE_POINT))
    notes = [u.note for u in unvalidated_capabilities(request, WATER, (0,), (37,))]
    assert notes == ["Molecules of more than 36 atoms are unvalidated. Please check your work."]


def test_a_molecule_of_36_atoms_carries_no_size_note():
    request = resolve(CalculationRequest(task=Task.SINGLE_POINT))
    assert unvalidated_capabilities(request, WATER, (0,), (36,)) == ()


def test_a_basis_set_other_than_the_methods_default_is_named_in_its_note():
    request = CalculationRequest(task=Task.SINGLE_POINT, method="hf", basis="def2-svp")
    assert _notes(request) == ["HF/def2-SVP is unvalidated. Please check your work."]


def test_a_basis_set_validated_for_energies_only_is_unvalidated_for_an_optimisation():
    single = CalculationRequest(task=Task.SINGLE_POINT, method="pbe0-d3bj", basis="def2-qzvp")
    opt = CalculationRequest(task=Task.OPT, method="pbe0-d3bj", basis="def2-qzvp")
    assert _notes(single) == []
    assert _notes(opt) == ["PBE0-D3(BJ)/def2-QZVP is unvalidated. Please check your work."]


def test_a_frequency_job_carries_the_thermochemistry_and_ir_intensity_notes():
    assert _notes(CalculationRequest(task=Task.OPT_FREQ)) == [
        "Thermochemistry is unvalidated. Please check your work.",
        "IR intensities are unvalidated. Please check your work."]


def test_a_custom_script_job_carries_the_exact_own_scripts_note():
    assert [u.note for u in custom_script_capabilities()] == [
        "Your own scripts are unvalidated. Please check your work."]


def test_the_published_validation_status_page_matches_the_registry():
    assert PAGE.read_text(encoding="utf-8") == render_page(), (
        f"docs/validation-status.md differs from the registry; regenerate it with: {REGENERATE}")


# Jobs, results and the API ------------------------------------------------------------------

TDA_NOTE = ("UV-Vis spectra with CAM-B3LYP/def2-TZVP (TDA) are unvalidated. Please check your "
            "work.")

UV_VIS_INPUT = ('[calculation]\ntask = "single-point"\ndevice = "cpu"\n[calculation.uv_vis]\n'
                'approximation = "tda"\n'
                '[[molecule]]\nname = "water"\nxyz_file = "water.xyz"\n')
VALIDATED_INPUT = ('[calculation]\ntask = "single-point"\ndevice = "cpu"\n'
                   '[[molecule]]\nname = "water"\nxyz_file = "water.xyz"\n')


def _submit(env, text: str) -> dict:
    from conftest import WATER_XYZ

    r = env.client.post("/api/v1/submissions", headers=env.auth(), json={
        "project": env.project_id, "input_toml": text, "files": {"water.xyz": WATER_XYZ}})
    assert r.status_code == 201, r.text
    return r.json()["jobs"][0]


def test_a_job_with_a_uv_vis_step_records_its_note_and_the_api_returns_it(api_env):
    job = _submit(api_env, UV_VIS_INPUT)
    expected = [{"key": "spectrum:uv-vis-other",
                 "note": TDA_NOTE}]
    assert job["unvalidated"] == expected
    spec = api_env.ctx.storage.spec(job["job_id"])
    assert [u.note for u in spec.unvalidated] == [expected[0]["note"]]
    shown = api_env.client.get(f"/api/v1/jobs/{job['job_id']}", headers=api_env.auth()).json()
    assert shown["unvalidated"] == expected


def test_the_result_of_a_job_with_an_unvalidated_capability_lists_its_note_as_a_warning(
        api_env, completed_result):
    job_id = api_env.submit(1)["jobs"][0]["job_id"]  # HF/def2-SVP
    api_env.tick()
    api_env.executor.finish(job_id, completed_result)
    api_env.tick()
    body = api_env.client.get(f"/api/v1/jobs/{job_id}/result", headers=api_env.auth()).json()
    assert body["summary"]["warnings"] == ["HF/def2-SVP is unvalidated. Please check your work."]


def test_a_job_that_uses_only_validated_capabilities_has_no_notes(api_env, completed_result):
    job = _submit(api_env, VALIDATED_INPUT)
    assert job["unvalidated"] == []
    api_env.tick()
    api_env.executor.finish(job["job_id"], completed_result)
    api_env.tick()
    body = api_env.client.get(f"/api/v1/jobs/{job['job_id']}/result",
                              headers=api_env.auth()).json()
    assert body["summary"]["warnings"] == []


def test_the_form_check_returns_the_notes_of_an_input_before_it_is_submitted(api_env):
    text = ('[calculation]\ntask = "single-point"\n[calculation.uv_vis]\n'
            'approximation = "tda"\n[[molecule]]\nname = "a"\nsmiles = "[NH4+]"\n'
            '[[molecule]]\nname = "b"\nxyz = "Zn 0 0 0\\nBr 2.2 0 0\\nBr -2.2 0 0"\n')
    r = api_env.client.post("/api/v1/validation-status/check", headers=api_env.auth(),
                            json={"input_toml": text})
    assert r.status_code == 200, r.text
    assert [u["note"] for u in r.json()["unvalidated"]] == [
        "Metals are unvalidated. Please check your work.",
        "Molecules with Br are unvalidated. Please check your work.",
        "Charged molecules are unvalidated. Please check your work.",
        TDA_NOTE]


def test_a_job_recorded_before_notes_were_recorded_works_its_notes_out(job_spec):
    spec = job_spec()  # HF/def2-SVP, recorded without the field
    assert spec.unvalidated is None
    assert [u.note for u in spec.unvalidated_notes()] == [
        "HF/def2-SVP is unvalidated. Please check your work."]


def test_qcw_unvalidated_prints_the_notes_of_a_job_input_without_submitting_it(cli_client,
                                                                              tmp_path):
    import json

    from helpers import runner

    from qchem_workbench.cli import main as cli

    path = tmp_path / "uvvis.toml"
    path.write_text('[calculation]\ntask = "single-point"\n[calculation.uv_vis]\n'
                    'approximation = "tda"\n[[molecule]]\nname = "water"\nsmiles = "O"\n',
                    encoding="utf-8")
    result = runner.invoke(cli.app, ["unvalidated", str(path), "--json"])
    assert result.exit_code == 0, result.output
    assert json.loads(result.stdout) == {"schema": "qcw.unvalidated.v1", "unvalidated": [
        {"key": "spectrum:uv-vis-other",
         "note": TDA_NOTE}]}


def test_the_form_check_of_a_script_input_returns_the_custom_script_note(api_env):
    r = api_env.client.post("/api/v1/validation-status/check", headers=api_env.auth(),
                            json={"input_toml": '[script]\nfile = "run.py"\n'})
    assert r.status_code == 200, r.text
    assert [u["note"] for u in r.json()["unvalidated"]] == [
        "Your own scripts are unvalidated. Please check your work."]


def test_a_ts_job_carries_the_transition_state_note_and_a_scan_job_the_scan_note():
    from qchem_workbench.core.calculation import CalculationRequest, Task, resolve
    from qchem_workbench.core.validation_status import unvalidated_capabilities

    ts = resolve(CalculationRequest(task=Task.TS))
    scan = resolve(CalculationRequest(task=Task.SCAN, scan={"coordinates": [
        {"kind": "distance", "atoms": [1, 2], "start": 1.0, "stop": 1.2, "points": 3}]}))
    ts_notes = [c.note for c in unvalidated_capabilities(ts, ("C", "N", "H"))]
    scan_notes = [c.note for c in unvalidated_capabilities(scan, ("C", "N", "H"))]
    assert "Transition-state searches are unvalidated. Please check your work." in ts_notes
    assert scan_notes == ["Relaxed scans are unvalidated. Please check your work."]


def test_a_job_with_an_nmr_step_carries_the_unvalidated_nmr_note():
    from qchem_workbench.core.calculation import CalculationRequest, Task, resolve
    from qchem_workbench.core.validation_status import unvalidated_capabilities

    calc = resolve(CalculationRequest(task=Task.OPT, nmr={}))
    notes = {c.key: c.note for c in unvalidated_capabilities(calc, ["C", "H"], (0,), (5,))}
    assert notes["spectrum:nmr"] == "NMR shifts are unvalidated. Please check your work."


@pytest.mark.parametrize(("table", "key"), [
    # The [calculation] input the New job form sends for each task and step (submit/jobInput.ts).
    ('task = "scan"\n[calculation.scan]\ncoordinates = [{ kind = "distance", atoms = [1, 2], '
     'start = 1, stop = 2, points = 11 }]', "job-type:relaxed-scan"),
    ('task = "ts"\n[calculation.ts]\nirc = true', "job-type:transition-state"),
    ('task = "opt"\n[calculation.nmr]', "spectrum:nmr"),
])
def test_the_check_answers_the_new_job_forms_input_with_the_steps_note(api_env, table, key):
    r = api_env.client.post("/api/v1/validation-status/check", headers=api_env.auth(), json={
        "input_toml": f'[calculation]\n{table}\n\n[[molecule]]\nname = "molecule-1"\n'
                      'smiles = "C"\n', "files": {}})
    assert r.status_code == 200, r.text
    assert key in [u["key"] for u in r.json()["unvalidated"]]
