from dataclasses import replace

import pytest

from qchem_workbench.core.inputfile import load_job_input
from qchem_workbench.core.methods import UV_VIS_METHODS
from qchem_workbench.core.molecule import Molecule
from qchem_workbench.validation.jobs import JobSpec
from qchem_workbench.validation.profiles import PROFILES, Profile
from qchem_workbench.validation.report import render_report, report_problems
from qchem_workbench.validation.sources import load_sources
from qchem_workbench.validation.suite import RESULTS_SCHEMA, run_profile
from qchem_workbench.validation.uvvis import (
    FROZEN_CORE_NOTE,
    NO_A1_DATA,
    UV_VIS_A0_TOLERANCES,
    UV_VIS_A1_TOLERANCES,
    A0Entry,
    A1Case,
    ReferenceState,
    UvVisMolecule,
    load_a0_entries,
    read_a1_cases,
    read_xyz,
    run_uvvis_a0,
    run_uvvis_a1,
)

FORMALDEHYDE_XYZ = """4
Formaldehyde literal test geometry
C  0.0 0.0 -0.52
O  0.0 0.0 0.68
H  0.0 0.93 -1.10
H  0.0 -0.93 -1.10
"""
FORMALDEHYDE = UvVisMolecule(
    "formaldehyde", Molecule.from_xyz(FORMALDEHYDE_XYZ, name="formaldehyde"),
    "quest/xyz/formaldehyde_1.xyz")


def _case(*states, basis="aug-cc-pvtz"):
    return A1Case("formaldehyde", FORMALDEHYDE.molecule, "quest/xyz/formaldehyde_1.xyz", basis,
                  tuple(states))


def _ref(index, energy, f, method="cam-b3lyp", label="x", irrep=None):
    return ReferenceState(method, index, label, energy, f, irrep)


def _recording(run, specs):
    def recording(spec):
        specs.append(spec)
        return run(spec)

    return recording


def test_uv_vis_a0_passes_when_gpu_and_cpu_states_agree_within_1e_4_ev(fake_run_uv):
    section = run_uvvis_a0(fake_run_uv(cpu=[4.0, 8.6], gpu=[4.00005, 8.60008]), [FORMALDEHYDE],
                           ["cam-b3lyp"])
    assert section["rows"][0]["passed"] is True
    assert section["rows"][0]["max_energy_difference_ev"] == pytest.approx(8e-5)


def test_uv_vis_a0_fails_when_a_state_differs_by_more_than_1e_4_ev(fake_run_uv):
    section = run_uvvis_a0(fake_run_uv(cpu=[4.0, 8.6], gpu=[4.0, 8.6002]), [FORMALDEHYDE],
                           ["cam-b3lyp"])
    assert section["rows"][0]["passed"] is False


def test_uv_vis_a0_fails_when_an_oscillator_strength_differs_by_more_than_1e_4(fake_run_uv):
    section = run_uvvis_a0(fake_run_uv(cpu=[(4.0, 0.1000)], gpu=[(4.0, 0.1002)]),
                           [FORMALDEHYDE], ["cam-b3lyp"])
    row = section["rows"][0]
    assert row["passed"] is False
    assert row["max_oscillator_strength_difference"] == pytest.approx(2e-4)


def test_uv_vis_a0_passes_an_energy_difference_below_its_tolerance_with_equal_strengths(
        fake_run_uv):
    section = run_uvvis_a0(fake_run_uv(cpu=[(4.0, 0.1)], gpu=[(4.00009, 0.1)]),
                           [FORMALDEHYDE], ["cam-b3lyp"])
    assert section["rows"][0]["passed"] is True
    assert section["rows"][0]["max_oscillator_strength_difference"] == 0.0


def test_uv_vis_a0_compares_the_gas_phase_and_ethanol_on_both_devices(fake_run_uv):
    specs = []
    run = _recording(fake_run_uv(cpu=[4.0], gpu=[4.0]), specs)
    section = run_uvvis_a0(run, [FORMALDEHYDE], ["cam-b3lyp"])
    assert [(r["solvent"], r["passed"]) for r in section["rows"]] == [(None, True),
                                                                      ("ethanol", True)]
    steps = [(dict(s.calculation)["device"], dict(s.uv_vis)) for s in specs]
    gas = {"method": "cam-b3lyp", "basis": "def2-svp", "states": 5, "spin": "singlet",
           "approximation": "tddft"}
    assert steps == [("cpu", gas), ("gpu", gas), ("cpu", gas | {"solvent": "ethanol"}),
                     ("gpu", gas | {"solvent": "ethanol"})]
    assert all(s.tier == "uv-vis" for s in specs)


def test_uv_vis_a0_leaves_the_basis_of_a_method_that_defines_its_own_unset(fake_run_uv):
    specs = []
    run_uvvis_a0(_recording(fake_run_uv(cpu=[4.0]), specs), [FORMALDEHYDE], ["wb97x-3c"])
    assert "basis" not in dict(specs[0].uv_vis)


def test_uv_vis_a0_reports_a_failed_job_as_a_problem(fake_run_uv):
    section = run_uvvis_a0(fake_run_uv(cpu=[4.0], gpu=lambda spec: None), [FORMALDEHYDE],
                           ["cam-b3lyp"])
    row = section["rows"][0]
    assert row["passed"] is False
    assert "the gpu job failed: engine_error: The engine stopped." in row["problem"]


def test_uv_vis_a0_reports_different_state_counts_as_a_problem(fake_run_uv):
    section = run_uvvis_a0(fake_run_uv(cpu=[4.0, 8.6], gpu=[4.0]), [FORMALDEHYDE], ["cam-b3lyp"])
    assert section["rows"][0]["problem"] == "2 singlet states on the cpu, 1 on the gpu"


def test_uv_vis_a0_reports_a_pair_with_no_singlet_states_on_either_device_as_a_problem(
        fake_run_uv):
    section = run_uvvis_a0(fake_run_uv(cpu=[], gpu=[]), [FORMALDEHYDE], ["cam-b3lyp"])
    row = section["rows"][0]
    assert row["passed"] is False
    assert row["problem"] == "no singlet states were computed on the cpu or the gpu"


def test_uv_vis_a0_states_are_compared_in_energy_order(fake_run_uv):
    section = run_uvvis_a0(fake_run_uv(cpu=[4.0, 8.6], gpu=[4.0, 8.6]), [FORMALDEHYDE],
                           ["cam-b3lyp"])
    assert [s["index"] for s in section["rows"][0]["states"]] == [1, 2]


def test_the_uv_vis_a0_data_lists_six_molecules_whose_files_have_checksums():
    entries = load_a0_entries()
    assert [e.id for e in entries] == ["formaldehyde", "ethylene", "pyridine", "acetone",
                                       "water", "benzene"]
    sources = load_sources()
    for e in entries:
        assert sources[e.source].dataset == "quest"
        assert "dc2ce7b5b26f9763c808cd06d7abd3de06974b6f" in sources[e.source].url


def test_the_uv_vis_a0_geometries_are_read_through_the_fetcher(tmp_path):
    path = tmp_path / "f.xyz"
    path.write_text(FORMALDEHYDE_XYZ, encoding="utf-8")
    [molecule] = read_xyz([A0Entry("formaldehyde", "quest/xyz/formaldehyde_1.xyz")],
                          load_sources(), lambda source: path)
    assert molecule.molecule.elements == ("C", "O", "H", "H")


def test_uv_vis_a1_with_no_reference_data_runs_nothing_and_says_so():
    calls = []
    section = run_uvvis_a1(calls.append, None)
    assert calls == []
    assert section["rows"] == []
    assert section["no_reference_data"] == NO_A1_DATA == (
        "no reference data yet: the Sarkar et al. 2021 supporting-information tables are still "
        "to be transcribed")


def test_uv_vis_a1_passes_states_within_0_02_ev_and_0_005_in_oscillator_strength(fake_run_uv):
    case = _case(_ref(1, 4.00, 0.0000), _ref(2, 8.00, 0.1000))
    section = run_uvvis_a1(fake_run_uv(cpu=[(4.0199, 0.0049), (7.9801, 0.1049)]), [case])
    row = section["rows"][0]
    assert row["passed"] is True
    assert row["max_energy_difference_ev"] == pytest.approx(0.0199)
    assert row["max_oscillator_strength_difference"] == pytest.approx(0.0049)


def test_uv_vis_a1_fails_a_state_whose_energy_differs_by_more_than_0_02_ev(fake_run_uv):
    case = _case(_ref(1, 4.00, 0.0), _ref(2, 8.00, 0.1))
    section = run_uvvis_a1(fake_run_uv(cpu=[(4.0, 0.0), (8.03, 0.1)]), [case])
    row = section["rows"][0]
    assert row["passed"] is False
    assert [s["passed"] for s in row["states"]] == [True, False]


def test_uv_vis_a1_fails_a_state_whose_oscillator_strength_differs_by_more_than_0_005(
        fake_run_uv):
    case = _case(_ref(1, 4.00, 0.100))
    section = run_uvvis_a1(fake_run_uv(cpu=[(4.0, 0.106)]), [case])
    assert section["rows"][0]["passed"] is False


def test_uv_vis_a1_matches_a_reference_state_to_the_computed_singlet_of_the_same_order(
        fake_run_uv):
    case = _case(_ref(2, 8.00, 0.1, label="second"))
    section = run_uvvis_a1(fake_run_uv(cpu=[(4.0, 0.0), (8.0, 0.1), (9.0, 0.3)]), [case])
    state = section["rows"][0]["states"][0]
    assert (state["computed_ev"], state["computed_oscillator_strength"]) == (8.0, 0.1)


def test_uv_vis_a1_asks_for_as_many_states_as_the_last_reference_state_in_the_case_basis(
        fake_run_uv):
    specs = []
    run = _recording(fake_run_uv(cpu=[(4.0, 0.0), (8.0, 0.1), (9.0, 0.3)]), specs)
    case = _case(_ref(1, 4.0, 0.0, "b3lyp"), _ref(3, 9.0, 0.3, "b3lyp"),
                 _ref(1, 4.5, 0.0, "pbe0"))
    section = run_uvvis_a1(run, [case])
    assert [s.label for s in specs] == ["formaldehyde b3lyp aug-cc-pvtz",
                                        "formaldehyde pbe0 aug-cc-pvtz"]
    assert [(dict(s.uv_vis)["method"], dict(s.uv_vis)["states"], dict(s.uv_vis)["basis"])
            for s in specs] == [("b3lyp", 3, "aug-cc-pvtz"), ("pbe0", 1, "aug-cc-pvtz")]
    assert [r["method"] for r in section["rows"]] == ["b3lyp", "pbe0"]


def test_uv_vis_a1_matches_a_state_that_names_its_irrep_within_that_irrep(make_result):
    run = _labelled_run(make_result, [("A2", 4.0, 0.0), ("B2", 7.0, 0.04), ("A1", 8.0, 0.1),
                                      ("A1", 9.0, 0.3)])
    case = _case(_ref(2, 9.0, 0.3, label="2 1A1", irrep="A1"), _ref(1, 4.0, 0.0, irrep="A2"))
    section = run_uvvis_a1(run, [case])
    states = section["rows"][0]["states"]
    assert [(s["irrep"], s["index"], s["computed_ev"]) for s in states] == [
        ("A1", 2, 9.0), ("A2", 1, 4.0)]


def test_uv_vis_a1_asks_for_labels_and_twice_the_states_of_the_irreps_it_matches(make_result):
    specs = []
    run = _recording(_labelled_run(make_result, [("A2", 4.0, 0.0), ("A1", 8.0, 0.1)]), specs)
    run_uvvis_a1(run, [_case(_ref(1, 4.0, 0.0, irrep="A2"), _ref(1, 8.0, 0.1, irrep="A1"))])
    step = dict(specs[0].uv_vis)
    assert (step["states"], step["validation_symmetry"]) == (4, True)


def test_uv_vis_a1_reports_a_missing_state_of_an_irrep_as_a_problem(make_result):
    run = _labelled_run(make_result, [("A2", 4.0, 0.0), ("B1", 9.0, 0.0)])
    section = run_uvvis_a1(run, [_case(_ref(1, 8.0, 0.1, label="1A1", irrep="A1"))])
    assert section["rows"][0]["problem"] == ("the reference state 1 A1 (1A1) has no computed "
                                             "singlet state: 0 A1 states were computed")


def test_uv_vis_a1_does_not_match_by_irrep_above_an_unlabelled_computed_singlet(make_result):
    run = _labelled_run(make_result, [(None, 4.0, 0.0), ("A1", 8.0, 0.1)])
    section = run_uvvis_a1(run, [_case(_ref(1, 8.0, 0.1, label="1A1", irrep="A1"))])
    assert section["rows"][0]["problem"] == (
        "the reference state 1 A1 (1A1) cannot be matched: a computed singlet without a label "
        "lies at or below 8.000 eV")


def _labelled_run(make_result, states):
    """A run(spec) that answers every job with these (label, energy, f) singlets on the GPU."""
    from pathlib import Path

    from helpers import excited_block, excited_state

    from qchem_workbench.validation.jobs import JobOutcome

    def run(spec):
        block = excited_block(spec.molecule, [
            excited_state(k, e, f).model_copy(update={"symmetry": label})
            for k, (label, e, f) in enumerate(states, 1)]).model_copy(update={"device": "gpu"})
        result = make_result(-114.0, method="hf", basis="def2-svp", device="gpu",
                             molecule=spec.molecule)
        return JobOutcome(spec, "completed", Path("completed-job"),
                          result.model_copy(update={"excited_states": block}), None)

    return run


def test_uv_vis_a1_reports_a_reference_state_the_workbench_did_not_compute_as_a_problem(
        fake_run_uv):
    case = _case(_ref(3, 9.0, 0.3, label="third"))
    section = run_uvvis_a1(fake_run_uv(cpu=[(4.0, 0.0)]), [case])
    assert section["rows"][0]["problem"] == ("the reference state 3 (third) has no computed "
                                             "singlet state: 1 were computed")


def test_uv_vis_a1_lists_a_reference_method_not_enabled_on_the_gpu_as_skipped_and_runs_the_rest(
        fake_run_uv, monkeypatch):
    spec = UV_VIS_METHODS["b3lyp"]
    monkeypatch.setitem(UV_VIS_METHODS, "b3lyp",
                        replace(spec, gpu_enabled=False, gpu_source="test reason"))
    specs = []
    run = _recording(fake_run_uv(cpu=[(4.0, 0.0)]), specs)
    case = _case(_ref(1, 4.0, 0.0, "b3lyp"), _ref(1, 4.0, 0.0, "pbe0"))
    section = run_uvvis_a1(run, [case])
    assert section["skipped"] == [{"molecule": "formaldehyde", "method": "b3lyp",
                                   "reason": "test reason"}]
    assert [s.label for s in specs] == ["formaldehyde pbe0 aug-cc-pvtz"]
    assert [r["method"] for r in section["rows"]] == ["pbe0"]
    assert section["rows"][0]["passed"] is True


def test_uv_vis_a1_states_that_the_workbench_correlates_all_electrons_unlike_the_reference():
    section = run_uvvis_a1(lambda spec: None, None)
    assert section["frozen_core_note"] == FROZEN_CORE_NOTE
    assert "the workbench correlates all electrons" in FROZEN_CORE_NOTE
    assert "frozen core" in FROZEN_CORE_NOTE


def test_uv_vis_a1_reads_its_cases_from_literal_data(tmp_path):
    entries = [{"id": "formaldehyde", "source": "quest/xyz/formaldehyde_1.xyz",
                "state": [{"method": "b3lyp", "index": 1, "label": "1A2 n-pi*",
                           "energy_ev": 3.9, "oscillator_strength": 0.0}]}]
    path = tmp_path / "f.xyz"
    path.write_text(FORMALDEHYDE_XYZ, encoding="utf-8")
    [case] = read_a1_cases(entries, load_sources(), lambda source: path)
    assert case.basis == "aug-cc-pvtz"
    assert case.states == (ReferenceState("b3lyp", 1, "1A2 n-pi*", 3.9, 0.0),)
    entries[0]["state"][0]["irrep"] = "A2"
    [case] = read_a1_cases(entries, load_sources(), lambda source: path)
    assert case.states[0].irrep == "A2"


def test_uv_vis_a1_data_may_name_only_uv_vis_methods(tmp_path):
    path = tmp_path / "f.xyz"
    path.write_text(FORMALDEHYDE_XYZ, encoding="utf-8")
    entries = [{"id": "x", "source": "quest/xyz/water.xyz",
                "state": [{"method": "b3lyp-vwn5", "index": 1, "label": "l", "energy_ev": 1.0,
                           "oscillator_strength": 0.0}]}]
    with pytest.raises(ValueError, match="unknown UV-Vis method 'b3lyp-vwn5'"):
        read_a1_cases(entries, load_sources(), lambda source: path)


def test_the_tolerances_are_the_design_values():
    assert UV_VIS_A0_TOLERANCES == {"energy_ev": 1e-4, "oscillator_strength": 1e-4}
    assert UV_VIS_A1_TOLERANCES == {"energy_ev": 0.02, "oscillator_strength": 0.005}


def test_the_smoke_profile_runs_formaldehyde_with_cam_b3lyp_and_lists_one_a1_molecule():
    smoke = PROFILES["smoke"]
    assert smoke.uv_vis_a0_molecules == ("formaldehyde",)
    assert smoke.uv_vis_a0_methods == ("cam-b3lyp",)
    assert smoke.uv_vis_a1_cases == ("formaldehyde",)
    assert (smoke.uv_vis_b, smoke.uv_vis_b_methods, smoke.uv_vis_b_bases) == (
        ("formaldehyde",), ("cam-b3lyp",), ("def2-tzvp",))
    assert smoke.uv_vis_c == ()


def test_the_workstation_and_full_profiles_run_every_uv_vis_a0_a1_and_b_case():
    for name in ("workstation", "full"):
        profile = PROFILES[name]
        assert profile.uv_vis_a0_molecules is None
        assert profile.uv_vis_a0_methods is None
        assert profile.uv_vis_a1_cases is None
        assert (profile.uv_vis_b, profile.uv_vis_b_methods, profile.uv_vis_b_bases) == (
            None, None, None)


def test_every_profile_names_only_known_uv_vis_a0_molecules_and_methods():
    known = {e.id for e in load_a0_entries()}
    for profile in PROFILES.values():
        assert set(profile.uv_vis_a0_molecules or ()) <= known
        assert set(profile.uv_vis_a0_methods or ()) <= set(UV_VIS_METHODS)


class _TextFetcher:
    def __init__(self, tmp_path):
        self.tmp_path = tmp_path

    def file(self, source):
        path = self.tmp_path / source.key.replace("/", "_")
        path.write_text(FORMALDEHYDE_JSON if source.key.endswith(".json") else FORMALDEHYDE_XYZ,
                        encoding="utf-8")
        return path


# Two literal QUESTDB-style records for the smoke profile's tier B molecule.
FORMALDEHYDE_JSON = (
    '[{"Molecule": "Formaldehyde ", "State": "^1A_2", "Spin": 1, "V/R": "V", "Type": "npi", '
    '"TBE/AVTZ": 3.966, "Safe ? (~50 meV)": "Y"}, '
    '{"Molecule": "Formaldehyde ", "State": "^3A_2", "Spin": 3, "V/R": "V", "Type": "npi", '
    '"TBE/AVTZ": 3.572, "Safe ? (~50 meV)": "Y"}]')


def _runner(run):
    runner = type("Runner", (), {})()
    runner.run = run
    runner.image_digest, runner.environment = "sha256:" + "a" * 64, {"target": "local"}
    return runner


def _smoke_results(tmp_path, fake_run_uv):
    runner = _runner(fake_run_uv(cpu=[(4.0, 0.0), (8.0, 0.1)]))
    return run_profile(PROFILES["smoke"], _TextFetcher(tmp_path), runner, ("uv-vis",))


def test_the_smoke_profile_runs_its_uv_vis_a0_jobs_and_skips_a1_without_reference_data(
        tmp_path, fake_run_uv):
    results = _smoke_results(tmp_path, fake_run_uv)
    assert results["schema"] == RESULTS_SCHEMA
    section = results["tiers"]["uv-vis"]
    assert [(r["molecule"], r["method"], r["solvent"], r["passed"])
            for r in section["a0"]["rows"]] == [("formaldehyde", "cam-b3lyp", None, True),
                                                ("formaldehyde", "cam-b3lyp", "ethanol", True)]
    assert section["a1"]["rows"] == []
    assert section["a1"]["no_reference_data"] == NO_A1_DATA
    assert section["a1"]["skipped_cases"] == ["formaldehyde"]
    [plan] = section["b"]["plans"]
    assert (plan["method"], plan["basis"], [r["molecule"] for r in plan["rows"]]) == (
        "cam-b3lyp", "def2-tzvp", ["formaldehyde"])


def test_a_profile_that_names_an_unknown_uv_vis_molecule_is_rejected(tmp_path, fake_run_uv):
    runner = _runner(fake_run_uv(cpu=[4.0]))
    profile = Profile("test", (), (), (), (), (), (), uv_vis_a0_molecules=("unobtainium",))
    with pytest.raises(ValueError, match="unknown UV-Vis A0 molecules"):
        run_profile(profile, _TextFetcher(tmp_path), runner, ("uv-vis",))


def test_the_report_states_that_tier_a1_has_no_reference_data_and_the_frozen_core_difference(
        tmp_path, fake_run_uv):
    text = render_report(_smoke_results(tmp_path, fake_run_uv))
    assert "## UV-Vis, tier A0: CPU against GPU" in text
    assert "## UV-Vis, tier A1: published TDDFT excitations" in text
    assert f"Tier A1 ran no jobs because there is {NO_A1_DATA}." in text
    assert "the workbench correlates all electrons" in text
    assert "| formaldehyde | cam-b3lyp | ethanol |" in text


def test_the_report_lists_the_a1_states_beside_their_references(fake_run_uv):
    section = {"a0": {"tolerances": UV_VIS_A0_TOLERANCES, "tolerance_source": "s", "rows": [],
                      "skipped": []},
               "a1": run_uvvis_a1(fake_run_uv(cpu=[(4.01, 0.0), (8.0, 0.1)]),
                                  [_case(_ref(1, 4.0, 0.0, label="1A2"),
                                         _ref(2, 8.0, 0.1, label="1A1"))])}
    results = {"schema": RESULTS_SCHEMA, "profile": "p", "image_digest": "d",
               "started_at": "t", "datasets": {}, "environment": {"target": "local"},
               "tiers": {"uv-vis": section}}
    text = render_report(results)
    assert "| 1 1A2 | 4.000 | 4.010 | 0.0000 | 0.0000 | pass |" in text
    assert "| formaldehyde | cam-b3lyp | 0.010 | 0.0000 | pass |" in text


def test_a_uv_vis_row_outside_its_tolerance_is_a_finding_and_a_row_with_a_problem_an_error(
        fake_run_uv):
    a0 = run_uvvis_a0(fake_run_uv(cpu=[4.0], gpu=[4.1]), [FORMALDEHYDE], ["cam-b3lyp"])
    a0["rows"][1].update(problem="the gpu job failed", passed=False)
    results = {"tiers": {"uv-vis": {"a0": a0, "a1": run_uvvis_a1(lambda s: None, None)}}}
    errors, findings = report_problems(results)
    assert errors == ["UV-Vis tier A0 formaldehyde cam-b3lyp in ethanol: the gpu job failed"]
    assert findings == ["UV-Vis tier A0 formaldehyde cam-b3lyp: outside the tolerance"]


def test_the_job_file_of_a_uv_vis_validation_job_has_the_sub_table_after_the_calculation():
    spec = JobSpec.make("uv-vis", "formaldehyde", FORMALDEHYDE.molecule,
                        uv_vis={"states": 5, "basis": "def2-svp"}, task="single-point",
                        method="hf", basis="def2-svp")
    assert ('[calculation]\nbasis = "def2-svp"\nmethod = "hf"\ntask = "single-point"\n\n'
            '[calculation.uv_vis]\nbasis = "def2-svp"\nstates = 5\n') in spec.input_toml()


def test_the_job_key_covers_the_uv_vis_step():
    a = JobSpec.make("uv-vis", "x", "O", uv_vis={"states": 5}, task="single-point")
    b = JobSpec.make("uv-vis", "x", "O", uv_vis={"states": 6}, task="single-point")
    c = JobSpec.make("uv-vis", "x", "O", task="single-point")
    assert len({a.key("sha256:1"), b.key("sha256:1"), c.key("sha256:1")}) == 3
    assert "uv_vis" not in c.input_toml()


def test_a_uv_vis_job_file_reads_back_through_qcw_as_the_step_that_was_written(tmp_path):
    spec = JobSpec.make("uv-vis", "formaldehyde", FORMALDEHYDE.molecule,
                        uv_vis={"method": "cam-b3lyp", "states": 5, "spin": "singlet",
                                "approximation": "tddft", "solvent": "ethanol"},
                        task="single-point", method="hf", basis="def2-svp", device="cpu")
    path = tmp_path / "input.toml"
    path.write_text(spec.input_toml(), encoding="utf-8")
    job = load_job_input(path)
    assert job.calculation.uv_vis.solvent == "ethanol"
    assert job.calculation.uv_vis.states == 5
