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
        "no reference data: the run has no tier A1 cases")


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


def test_uv_vis_a1_matches_a_state_with_a_tddft_index_at_that_position_within_its_irrep(
        make_result):
    # The method places a B1 Rydberg state (6.148 eV) below the B1 valence state that the
    # reference lists as QUESTDB's 1B1 (cyclopropene with B3LYP).
    run = _labelled_run(make_result, [("B1", 6.148, 0.0036), ("B2", 6.150, 0.064),
                                      ("B1", 6.362, 0.0042)])
    ref = ReferenceState("cam-b3lyp", 1, "1B1 sigma-pi*", 6.363, 0.004, "B1", 2, "reason")
    section = run_uvvis_a1(run, [_case(ref)])
    [state] = section["rows"][0]["states"]
    assert (state["index"], state["tddft_index"], state["computed_ev"]) == (1, 2, 6.362)
    assert state["tddft_index_note"] == "reason"
    assert section["rows"][0]["passed"] is True


def test_uv_vis_a1_asks_for_twice_the_tddft_index_of_a_state_that_gives_one(make_result):
    specs = []
    run = _recording(_labelled_run(make_result, [("B1", 6.1, 0.0), ("B1", 6.4, 0.0)]), specs)
    ref = ReferenceState("cam-b3lyp", 1, "1B1", 6.4, 0.0, "B1", 2, "reason")
    run_uvvis_a1(run, [_case(ref)])
    assert dict(specs[0].uv_vis)["states"] == 4


def test_uv_vis_a1_data_needs_an_irrep_and_a_note_for_a_tddft_index(tmp_path):
    path = tmp_path / "f.xyz"
    path.write_text(FORMALDEHYDE_XYZ, encoding="utf-8")
    state = {"method": "b3lyp", "index": 1, "label": "1B1", "energy_ev": 6.4,
             "oscillator_strength": 0.0, "irrep": "B1", "tddft_index": 2}
    entries = [{"id": "x", "source": "quest/xyz/water.xyz", "state": [state]}]
    with pytest.raises(ValueError, match="tddft_index without an irrep and a tddft_index_note"):
        read_a1_cases(entries, load_sources(), lambda source: path)
    state["tddft_index_note"] = "reason"
    [case] = read_a1_cases(entries, load_sources(), lambda source: path)
    assert (case.states[0].tddft_index, case.states[0].position) == (2, 2)


def test_the_report_names_the_tddft_index_and_its_reason_under_the_state_table(make_result):
    run = _labelled_run(make_result, [("B1", 6.148, 0.0036), ("B1", 6.362, 0.0042)])
    ref = ReferenceState("cam-b3lyp", 1, "1B1 sigma-pi*", 6.363, 0.004, "B1", 2,
                         "the method places a pi-3s B1 state below it")
    section = {"a0": {"tolerances": UV_VIS_A0_TOLERANCES, "tolerance_source": "s", "rows": [],
                      "skipped": []},
               "a1": run_uvvis_a1(run, [_case(ref)])}
    text = render_report({"schema": RESULTS_SCHEMA, "profile": "p", "image_digest": "d",
                          "started_at": "t", "datasets": {}, "environment": {"target": "local"},
                          "tiers": {"uv-vis": section}})
    assert ("1B1 sigma-pi* is matched to computed B1 state 2: the method places a pi-3s B1 "
            "state below it") in text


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


def test_the_smoke_profile_runs_its_uv_vis_a0_jobs_and_the_a1_formaldehyde_case(
        tmp_path, fake_run_uv):
    results = _smoke_results(tmp_path, fake_run_uv)
    assert results["schema"] == RESULTS_SCHEMA
    section = results["tiers"]["uv-vis"]
    assert [(r["molecule"], r["method"], r["solvent"], r["passed"])
            for r in section["a0"]["rows"]] == [("formaldehyde", "cam-b3lyp", None, True),
                                                ("formaldehyde", "cam-b3lyp", "ethanol", True)]
    assert [(r["molecule"], r["method"], r["basis"]) for r in section["a1"]["rows"]] == [
        ("formaldehyde", "b3lyp", "aug-cc-pvtz"), ("formaldehyde", "pbe0", "aug-cc-pvtz"),
        ("formaldehyde", "cam-b3lyp", "aug-cc-pvtz")]
    assert "no_reference_data" not in section["a1"]
    [plan] = section["b"]["plans"]
    assert (plan["method"], plan["basis"], [r["molecule"] for r in plan["rows"]]) == (
        "cam-b3lyp", "def2-tzvp", ["formaldehyde"])


def test_uv_vis_device_cpu_moves_tiers_a1_and_b_to_the_cpu_and_leaves_a0_on_both_devices(
        tmp_path, fake_run_uv):
    specs = []
    runner = _runner(_recording(fake_run_uv(cpu=[(4.0, 0.0), (8.0, 0.1)]), specs))
    results = run_profile(PROFILES["smoke"], _TextFetcher(tmp_path), runner, ("uv-vis",),
                          uv_vis_device="cpu")
    devices = {}
    for spec in specs:
        # Tier A0 computes in def2-SVP; tier A1 in aug-cc-pVTZ and tier B in def2-TZVP.
        kind = "a0" if dict(spec.uv_vis).get("basis") == "def2-svp" else "other"
        devices.setdefault(kind, set()).add(dict(spec.calculation)["device"])
    assert devices == {"a0": {"cpu", "gpu"}, "other": {"cpu"}}
    section = results["tiers"]["uv-vis"]
    assert (section["a1"]["device"], section["b"]["device"]) == ("cpu", "cpu")
    assert all(r["passed"] for r in section["a0"]["rows"])


def test_a_profile_that_names_an_unknown_uv_vis_molecule_is_rejected(tmp_path, fake_run_uv):
    runner = _runner(fake_run_uv(cpu=[4.0]))
    profile = Profile("test", (), (), (), (), (), (), uv_vis_a0_molecules=("unobtainium",))
    with pytest.raises(ValueError, match="unknown UV-Vis A0 molecules"):
        run_profile(profile, _TextFetcher(tmp_path), runner, ("uv-vis",))


def test_the_smoke_profile_without_an_a1_data_file_skips_a1_and_names_its_cases(
        tmp_path, fake_run_uv, monkeypatch):
    monkeypatch.setattr("qchem_workbench.validation.suite.load_a1_entries", lambda: None)
    section = _smoke_results(tmp_path, fake_run_uv)["tiers"]["uv-vis"]
    assert section["a1"]["rows"] == []
    assert section["a1"]["no_reference_data"] == NO_A1_DATA
    assert section["a1"]["skipped_cases"] == ["formaldehyde"]


def test_the_report_states_that_tier_a1_has_no_reference_data_and_the_frozen_core_difference(
        tmp_path, fake_run_uv, monkeypatch):
    monkeypatch.setattr("qchem_workbench.validation.suite.load_a1_entries", lambda: None)
    text = render_report(_smoke_results(tmp_path, fake_run_uv))
    assert "## UV-Vis, tier A0: CPU against GPU" in text
    assert "## UV-Vis, tier A1: published TDDFT excitations" in text
    assert f"Tier A1 ran no jobs because there is {NO_A1_DATA}." in text
    assert "the workbench correlates all electrons" in text
    assert "| formaldehyde | cam-b3lyp | ethanol |" in text


def _committed_a1():
    from qchem_workbench.validation.uvvis import load_a1_entries
    return {c["id"]: c for c in load_a1_entries()}


def test_the_committed_uv_vis_a1_data_holds_ten_cases_whose_geometries_are_cited_sources():
    cases = _committed_a1()
    assert list(cases) == ["formaldehyde", "ethylene", "ketene", "diazomethane", "diazirine",
                           "cf2", "silylidene", "cyclopropene", "thioformaldehyde", "hcf"]
    assert sum(len(c["state"]) for c in cases.values()) == 78
    sources = load_sources()
    assert all(sources[c["source"]].dataset == "quest" for c in cases.values())
    assert {s["method"] for c in cases.values() for s in c["state"]} == {
        "b3lyp", "pbe0", "cam-b3lyp"}


def test_the_committed_uv_vis_a1_formaldehyde_states_are_sarkar_tables_s6_and_s12():
    states = [(s["irrep"], s["index"], s["energy_ev"], s["oscillator_strength"])
              for s in _committed_a1()["formaldehyde"]["state"] if s["method"] == "cam-b3lyp"]
    assert states == [("A2", 1, 3.914, 0.0), ("B2", 1, 6.885, 0.019), ("B2", 2, 7.750, 0.036),
                      ("A1", 1, 7.777, 0.045), ("A1", 2, 9.328, 0.125)]


def test_the_committed_uv_vis_a1_data_leaves_out_the_two_misprinted_values():
    cases = _committed_a1()
    formaldehyde = {(s["method"], s["irrep"], s["index"]) for s in cases["formaldehyde"]["state"]}
    ethylene = {(s["method"], s["irrep"]) for s in cases["ethylene"]["state"]}
    assert ("b3lyp", "B2", 1) not in formaldehyde and ("pbe0", "B2", 1) in formaldehyde
    assert ("pbe0", "B1u") not in ethylene and ("b3lyp", "B1u") in ethylene


def test_the_committed_uv_vis_a1_data_leaves_out_the_pbe0_diazirine_2a1_energy_of_the_a2_state():
    diazirine = {(s["method"], s["irrep"]) for s in _committed_a1()["diazirine"]["state"]}
    assert ("pbe0", "A1") not in diazirine
    assert ("b3lyp", "A1") in diazirine and ("cam-b3lyp", "A1") in diazirine


def test_the_committed_uv_vis_a1_thioformaldehyde_rydberg_state_is_named_b2_as_in_questdb():
    [state] = [s for s in _committed_a1()["thioformaldehyde"]["state"]
               if s["method"] == "pbe0" and s["label"].startswith("1B2")]
    assert (state["irrep"], state["energy_ev"], state["oscillator_strength"]) == (
        "B2", 5.647, 0.006)


def test_the_committed_uv_vis_a1_cases_read_with_their_methods_in_file_order(tmp_path):
    entries = list(_committed_a1().values())
    cases = read_a1_cases(entries, load_sources(), _TextFetcher(tmp_path).file)
    assert [c.methods() for c in cases] == [["b3lyp", "pbe0", "cam-b3lyp"]] * 10
    assert {c.basis for c in cases} == {"aug-cc-pvtz"}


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


# Tier C: measured band maxima in solution (Jacquemin et al. 2009, with each value's primary
# reference). The entries below are literal test data, not transcriptions.
def _c_entry(id_, nm, solvent="ethanol", smiles="O=Cc1ccccc1"):
    from qchem_workbench.validation.uvvis import ExperimentEntry
    return ExperimentEntry(id=id_, name=id_, smiles=smiles, solvent=solvent,
                           lambda_max_nm=nm, source=f"primary reference of {id_}")


def _c_run(make_result, states_by_label, failed=()):
    """A run(spec) for tier C: an "opt" job answers with FORMALDEHYDE as its final structure,
    and a UV-Vis job answers with the (energy in eV, oscillator strength) singlets listed under
    its label. A label in ``failed`` fails."""
    from helpers import excited_block, excited_state

    from qchem_workbench.validation.jobs import JobOutcome

    def run(spec):
        from pathlib import Path
        if spec.label in failed:
            return JobOutcome(spec, "failed", Path("failed-job"), None,
                              {"reason": "engine_error", "message": "The engine stopped."})
        if dict(spec.calculation)["task"] == "opt":
            result = make_result(-114.0, method="r2scan-3c", molecule=FORMALDEHYDE.molecule)
            return JobOutcome(spec, "completed", Path("completed-job"), result, None)
        states = [excited_state(k, e, f)
                  for k, (e, f) in enumerate(states_by_label[spec.label], 1)]
        result = make_result(-114.0, method="hf", basis="def2-svp", molecule=spec.molecule)
        block = excited_block(spec.molecule, states)
        return JobOutcome(spec, "completed", Path("completed-job"),
                          result.model_copy(update={"excited_states": block}), None)

    return run


def test_uv_vis_c_reports_the_msd_and_mad_of_the_lowest_bright_states_against_measured_maxima(
        make_result):
    from qchem_workbench.validation.uvvis import run_uvvis_c
    states = {"a gas": [(2.5, 0.01), (3.10, 0.4)], "a solvent": [(3.0, 0.5)],
              "b gas": [(2.90, 0.2), (3.5, 0.9)], "b solvent": [(2.8, 0.3)]}
    section = run_uvvis_c(_c_run(make_result, states), [_c_entry("a", 400.0),
                                                        _c_entry("b", 430.0)])
    assert section["gas"]["msd_ev"] == pytest.approx(0.00852079361755198)
    assert section["gas"]["mad_ev"] == pytest.approx(0.00852079361755198)
    assert section["gas"]["n"] == 2
    [a, _] = section["rows"]
    assert a["measured_ev"] == pytest.approx(3.0996049608)
    assert (a["gas"]["computed_ev"], a["gas"]["state_index"]) == (3.10, 2)
    assert a["pcm"]["deviation_ev"] == pytest.approx(3.0 - 3.0996049608)


def test_uv_vis_c_reports_a_molecule_with_no_bright_state_and_leaves_it_out_of_the_statistics(
        make_result):
    from qchem_workbench.validation.uvvis import NO_BRIGHT_STATE, run_uvvis_c
    states = {"a gas": [(3.10, 0.4)], "a solvent": [(3.0, 0.5)],
              "b gas": [(2.5, 0.05), (2.9, 0.09)], "b solvent": [(2.8, 0.3)]}
    section = run_uvvis_c(_c_run(make_result, states), [_c_entry("a", 400.0),
                                                        _c_entry("b", 430.0)])
    assert section["rows"][1]["gas"] == {"no_bright_state": NO_BRIGHT_STATE, "states": 2}
    assert NO_BRIGHT_STATE == "no bright state computed"
    assert (section["gas"]["n"], section["pcm"]["n"]) == (1, 2)


def test_uv_vis_c_optimises_each_structure_once_and_runs_the_default_step_gas_phase_and_solvent(
        make_result):
    from qchem_workbench.validation.uvvis import run_uvvis_c
    specs = []
    states = {"a gas": [(3.1, 0.4)], "a solvent": [(3.0, 0.4)]}
    run_uvvis_c(_recording(_c_run(make_result, states), specs),
                [_c_entry("a", 400.0, solvent="acetonitrile")])
    opt, gas, solvent = specs
    assert (opt.molecule, dict(opt.calculation), opt.uv_vis) == (
        "O=Cc1ccccc1", {"task": "opt"}, None)
    assert gas.molecule == FORMALDEHYDE.molecule and solvent.molecule == FORMALDEHYDE.molecule
    assert (gas.uv_vis, solvent.uv_vis) == ((), (("solvent", "acetonitrile"),))
    assert dict(gas.calculation) == {"task": "single-point", "method": "hf", "basis": "def2-svp"}


def test_uv_vis_c_reports_a_failed_structure_job_as_a_problem_and_runs_no_uv_vis_job(
        make_result):
    from qchem_workbench.validation.uvvis import run_uvvis_c
    specs = []
    section = run_uvvis_c(_recording(_c_run(make_result, {}, failed=("a structure",)), specs),
                          [_c_entry("a", 400.0)])
    assert len(specs) == 1
    assert section["rows"][0]["problem"].startswith("the structure job failed")
    assert section["gas"]["n"] == 0


def test_uv_vis_c_with_no_reference_data_runs_nothing_and_says_so():
    from qchem_workbench.validation.uvvis import NO_C_DATA, run_uvvis_c
    section = run_uvvis_c(lambda spec: pytest.fail("no job should run"), [])
    assert section["rows"] == [] and section["no_reference_data"] == NO_C_DATA


def test_the_uv_vis_c_section_states_what_the_comparison_leaves_out():
    from qchem_workbench.validation.uvvis import C_NOTE, run_uvvis_c
    section = run_uvvis_c(lambda spec: None, [])
    assert section["note"] == C_NOTE
    assert "vibronic structure" in C_NOTE and "band maxima" in C_NOTE
    assert section["bright_threshold"] == 0.1


def test_a_uv_vis_job_file_with_an_empty_step_reads_back_as_the_default_step(tmp_path):
    spec = JobSpec.make("uv-vis", "a gas", FORMALDEHYDE.molecule, uv_vis={},
                        task="single-point", method="hf", basis="def2-svp")
    path = tmp_path / "input.toml"
    path.write_text(spec.input_toml(), encoding="utf-8")
    assert load_job_input(path).calculation.uv_vis is not None


_C_TOML = '''
[[molecule]]
id = "a"
name = "Molecule a"
smiles = "O=Cc1ccccc1"
solvent = "{solvent}"
lambda_max_nm = 400.0
source = "{source}"
band = "{band}"
'''


def test_the_uv_vis_c_data_reads_each_entry_with_its_solvent_and_source(tmp_path):
    from qchem_workbench.validation.uvvis import load_c_entries
    path = tmp_path / "c.toml"
    path.write_text(_C_TOML.format(solvent="Ethanol", source="Ref. 1", band="lowest bright"),
                    encoding="utf-8")
    [entry] = load_c_entries(path)
    assert (entry.id, entry.solvent, entry.lambda_max_nm, entry.source) == (
        "a", "ethanol", 400.0, "Ref. 1")


@pytest.mark.parametrize("solvent,source,band,message", [
    ("unobtainium", "Ref. 1", "lowest bright", "unknown solvent"),
    ("ethanol", "", "lowest bright", "no source"),
    ("ethanol", "Ref. 1", "brightest", "band"),
])
def test_the_uv_vis_c_data_refuses_an_entry_it_cannot_compare(tmp_path, solvent, source, band,
                                                              message):
    from qchem_workbench.validation.uvvis import load_c_entries
    path = tmp_path / "c.toml"
    path.write_text(_C_TOML.format(solvent=solvent, source=source, band=band), encoding="utf-8")
    with pytest.raises(ValueError, match=message):
        load_c_entries(path)


def test_the_committed_uv_vis_c_data_loads_and_cites_its_dataset():
    from qchem_workbench.validation.sources import load_datasets
    from qchem_workbench.validation.uvvis import C_FILE, load_c_entries
    entries = load_c_entries()
    assert len({e.id for e in entries}) == len(entries)
    assert "jacquemin2009" in C_FILE.read_text(encoding="utf-8")
    assert "jacquemin2009" in load_datasets()


def test_a_uv_vis_c_entry_given_in_ev_keeps_that_value_and_converts_it_to_nm(tmp_path):
    from qchem_workbench.validation.uvvis import load_c_entries
    path = tmp_path / "c.toml"
    path.write_text(_C_TOML.replace("lambda_max_nm = 400.0", "measured_ev = 2.55").format(
        solvent="ethanol", source="Ref. 1", band="lowest bright"), encoding="utf-8")
    [entry] = load_c_entries(path)
    assert entry.measured_ev == 2.55 and entry.energy_ev() == 2.55
    assert entry.lambda_max_nm == pytest.approx(486.2125428753)


@pytest.mark.parametrize("value", ["", "lambda_max_nm = 400.0\nmeasured_ev = 3.1"])
def test_a_uv_vis_c_entry_with_neither_or_both_values_is_refused(tmp_path, value):
    from qchem_workbench.validation.uvvis import load_c_entries
    path = tmp_path / "c.toml"
    path.write_text(_C_TOML.replace("lambda_max_nm = 400.0", value).format(
        solvent="ethanol", source="Ref. 1", band="lowest bright"), encoding="utf-8")
    with pytest.raises(ValueError, match="either measured_ev or lambda_max_nm"):
        load_c_entries(path)


def test_uv_vis_c_compares_with_the_measured_value_in_ev_when_the_entry_gives_one(make_result):
    from qchem_workbench.validation.uvvis import ExperimentEntry, run_uvvis_c
    entry = ExperimentEntry(id="a", name="a", smiles="O=Cc1ccccc1", solvent="ethanol",
                            lambda_max_nm=486.2125428753, source="Ref. 1", measured_ev=2.55)
    states = {"a gas": [(2.70, 0.4)], "a solvent": [(2.60, 0.5)]}
    [row] = run_uvvis_c(_c_run(make_result, states), [entry])["rows"]
    assert row["measured_ev"] == 2.55
    assert row["gas"]["deviation_ev"] == pytest.approx(0.15)
    assert row["pcm"]["deviation_ev"] == pytest.approx(0.05)


def test_the_committed_uv_vis_c_data_holds_30_molecules_from_the_jacquemin_2009_si():
    from qchem_workbench.validation.uvvis import load_c_entries
    entries = {e.id: e for e in load_c_entries()}
    assert len(entries) == 30
    assert len({e.solvent for e in entries.values()}) == 8
    aq = entries["aq_1_nh2"]
    assert (aq.solvent, aq.measured_ev, aq.smiles) == (
        "ethanol", 2.55, "Nc1cccc2C(=O)c3ccccc3C(=O)c12")
    assert aq.source.startswith("J. Fabian and M. Nepras, Coll. Czech. Chem. Comm. 45, 2605")
    assert "SI Table IX, row 1-NH2, ref. 22" in aq.source
    ni = entries["ni_4_nhme_me"]
    assert (ni.solvent, ni.measured_ev) == ("ethanol", 2.84)
    assert (entries["ab_4_cn"].solvent, entries["ab_4_cn"].measured_ev) == ("acetonitrile", 3.86)
    assert (entries["co_7_oh"].solvent, entries["co_7_oh"].measured_ev) == ("water", 3.83)


def test_the_workstation_and_full_profiles_run_every_uv_vis_c_molecule():
    for name in ("workstation", "full"):
        assert PROFILES[name].uv_vis_c is None


def _c_results(section):
    return {"schema": RESULTS_SCHEMA, "profile": "p", "image_digest": "d", "started_at": "t",
            "datasets": {}, "environment": {"target": "local"},
            "tiers": {"uv-vis": {"c": section}}}


def test_the_report_shows_tier_c_gas_phase_beside_the_solvent(make_result):
    from qchem_workbench.validation.uvvis import run_uvvis_c
    states = {"a gas": [(3.10, 0.4)], "a solvent": [(3.0, 0.5)]}
    text = render_report(_c_results(run_uvvis_c(_c_run(make_result, states),
                                                [_c_entry("a", 400.0)])))
    assert "## UV-Vis, tier C: measured band maxima in solution" in text
    assert ("| a | ethanol | 400.0 | 3.100 | 3.100 | +0.000 | 3.000 | -0.100 | "
            "primary reference of a |") in text
    assert "| Gas phase | 1 | +0.000 | 0.000 | 0.000 | 0.000 |" in text


def test_the_report_states_that_tier_c_has_no_reference_data():
    from qchem_workbench.validation.uvvis import NO_C_DATA, run_uvvis_c
    text = render_report(_c_results(run_uvvis_c(lambda spec: None, [])))
    assert f"Tier C ran no jobs because there is {NO_C_DATA}." in text


def test_a_tier_c_row_with_a_problem_is_an_error_and_one_with_no_bright_state_a_finding():
    section = {"rows": [{"molecule": "a", "solvent": "ethanol",
                         "problem": "the structure job failed"},
                        {"molecule": "b", "solvent": "ethanol",
                         "gas": {"no_bright_state": "no bright state computed", "states": 10},
                         "pcm": {"no_bright_state": "no bright state computed", "states": 10}}]}
    errors, findings = report_problems({"tiers": {"uv-vis": {"c": section}}})
    assert errors == ["UV-Vis tier C a: the structure job failed"]
    assert findings == ["UV-Vis tier C b in the gas phase: no bright state computed",
                        "UV-Vis tier C b in ethanol (IEF-PCM): no bright state computed"]


def test_a_pilot_run_is_marked_as_a_pilot_in_the_report_and_its_tier_b_section():
    results = {"schema": RESULTS_SCHEMA, "profile": "workstation-b-only", "image_digest": "d",
               "started_at": "t", "datasets": {}, "environment": {"target": "local"},
               "pilot": {"uv_vis_b": ["formaldehyde", "pyridine"]},
               "tiers": {"uv-vis": {"b": {"plans": [], "skipped": [], "left_out_molecules": [],
                                          "outside": [], "categories": [],
                                          "matching_note": "m", "category_note": "c"}}}}
    text = render_report(results)
    assert text.count("This is a pilot run of tier B for 2 molecules (formaldehyde, pyridine)") == 2
    assert "not the full tier B result" in text


def test_a_b_only_profile_records_in_its_results_that_it_is_a_pilot(tmp_path, fake_run_uv):
    from dataclasses import replace as _replace
    profile = _replace(PROFILES["smoke"], name="smoke-b-only", uv_vis_a0_molecules=(),
                       uv_vis_a0_methods=(), uv_vis_a1_cases=(), pilot=True)
    runner = _runner(fake_run_uv(cpu=[(4.0, 0.0), (8.0, 0.1)]))
    results = run_profile(profile, _TextFetcher(tmp_path), runner, ("uv-vis",))
    assert results["pilot"] == {"uv_vis_b": ["formaldehyde"]}
    assert "pilot" not in _smoke_results(tmp_path, fake_run_uv)


def test_the_committed_cyclopropene_sigma_pi_star_state_is_the_second_b1_for_b3lyp_and_pbe0():
    states = {s["method"]: s.get("tddft_index") for s in _committed_a1()["cyclopropene"]["state"]
              if s["irrep"] == "B1"}
    assert states == {"b3lyp": 2, "pbe0": 2, "cam-b3lyp": None}


def test_uv_vis_a1_with_device_cpu_runs_its_jobs_on_the_cpu_and_records_it(fake_run_uv):
    specs = []
    section = run_uvvis_a1(_recording(fake_run_uv([4.0]), specs),
                           [_case(_ref(1, 4.0, 0.1))], device="cpu")
    assert [s.label for s in specs] == ["formaldehyde cam-b3lyp aug-cc-pvtz cpu"]
    assert dict(specs[0].calculation)["device"] == "cpu"
    assert (section["device"], section["devices_used"]) == ("cpu", ["cpu"])
    assert section["rows"][0]["passed"] is True


def test_uv_vis_a1_runs_on_the_gpu_by_default_and_records_it(fake_run_uv):
    section = run_uvvis_a1(fake_run_uv([4.0]), [_case(_ref(1, 4.0, 0.1))])
    assert (section["device"], section["devices_used"]) == ("gpu", ["gpu"])


def test_uv_vis_c_with_device_cpu_runs_the_structure_and_uv_vis_jobs_on_the_cpu(make_result):
    from qchem_workbench.validation.uvvis import run_uvvis_c
    specs = []
    states = {"a gas cpu": [(3.1, 0.4)], "a solvent cpu": [(3.0, 0.4)]}
    section = run_uvvis_c(_recording(_c_run(make_result, states), specs),
                          [_c_entry("a", 400.0)], device="cpu")
    assert [s.label for s in specs] == ["a structure cpu", "a gas cpu", "a solvent cpu"]
    assert {dict(s.calculation)["device"] for s in specs} == {"cpu"}
    assert section["device"] == "cpu"


def test_uv_vis_c_by_default_names_no_device_and_records_the_devices_its_jobs_ran_on(
        make_result):
    from qchem_workbench.validation.uvvis import run_uvvis_c
    specs = []
    states = {"a gas": [(3.1, 0.4)], "a solvent": [(3.0, 0.4)]}
    section = run_uvvis_c(_recording(_c_run(make_result, states), specs),
                          [_c_entry("a", 400.0)])
    assert all("device" not in dict(s.calculation) for s in specs)
    assert section["device"] is None
    assert section["devices_used"] == ["cpu"]


def test_the_report_says_which_device_each_uv_vis_tier_ran_on(make_result):
    from qchem_workbench.validation.report import _uvvis
    lines = _uvvis({"a0": {"rows": []},
                    "a1": {"rows": [], "device": "cpu", "devices_used": ["cpu"]},
                    "b": {"plans": [], "device": "cpu", "devices_used": ["cpu"],
                          "categories": [], "matching_note": "m", "category_note": "c",
                          "skipped": [], "left_out_molecules": [], "outside": []},
                    "c": {"rows": [], "device": None, "devices_used": ["gpu"],
                          "bright_source": "b", "note": "n", "no_reference_data": "none"}})
    text = "\n".join(lines)
    assert "Tier A0 runs every job on the CPU and on the GPU and compares them." in text
    assert "Tier A1 ran on the CPU, as each job's provenance records." in text
    assert "Tier B ran on the CPU, as each job's provenance records." in text
    assert "Tier C ran on the GPU, as each job's provenance records." in text
