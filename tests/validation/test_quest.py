from dataclasses import replace
from pathlib import Path

import pytest

from qchem_workbench.core.methods import UV_VIS_METHODS
from qchem_workbench.core.molecule import Molecule
from qchem_workbench.core.result import ExcitedState, OrbitalPair
from qchem_workbench.core.uvvis import UV_VIS_DEFAULTS
from qchem_workbench.core.validation_status import VALIDATED_UV_VIS_LEVELS
from qchem_workbench.validation.jobs import JobOutcome
from qchem_workbench.validation.profiles import PROFILES
from qchem_workbench.validation.quest import QuestState, read_quest
from qchem_workbench.validation.report import render_report, report_problems
from qchem_workbench.validation.sources import load_sources
from qchem_workbench.validation.suite import RESULTS_SCHEMA, _uvvis_b_plan
from qchem_workbench.validation.uvvis import (
    B_BASES,
    B_METHODS,
    BLevel,
    QuestData,
    QuestEntry,
    QuestMolecule,
    b_category,
    b_left_out,
    b_levels,
    b_states_requested,
    compare_tda,
    load_b_data,
    read_tddft_states,
    run_uvvis_b,
)

# data/json/MAIN/Acetaldehyde.json of QUESTDB (github.com/pfloos/QUESTDB) at commit
# dc2ce7b5b26f9763c808cd06d7abd3de06974b6f, copied unchanged; CC BY-SA 4.0 (LICENSE at that
# commit), Véril et al., WIREs Comput. Mol. Sci. 2021, 11, e1517. The file holds two records.
ACETALDEHYDE_JSON = """\
[
  {
    "Molecule": "Acetaldehyde",
    "Size": 3,
    "Group": 35,
    "State": "^1A''",
    "Spin": 1,
    "V/R": "V",
    "Type": "npi",
    "%T1 [CC3/AVTZ]": 91.3,
    "f [LR-CC3/AVTZ]": 0.0,
    "TBE/AVTZ": 4.304,
    "Method": "CCSDTQ/AVDZ + [CCSDT/AVTZ - CCSDT/AVDZ]",
    "Safe ? (~50 meV)": "Y",
    "TBE/AVQZ": 4.311,
    "Corr. Method": "CC3",
    "CIS(D)": 4.36,
    "CC2": 4.411,
    "EOM-MP2": 4.313,
    "STEOM-CCSD": 4.254,
    "CCSD": 4.362,
    "CCSD(T)(a)*": 4.315,
    "CCSDR(3)": 4.315,
    "CCSDT-3": 4.324,
    "CC3": 4.314,
    "CCSDT": 4.293,
    "SOS-ADC(2) [TM]": 4.388,
    "SOS-CC2": 4.538,
    "SCS-CC2": 4.496,
    "SOS-ADC(2) [QC]": 4.184,
    "ADC(2)": 4.237,
    "ADC(3)": 4.286,
    "ADC(2.5)": 4.2615,
    "CASSCF": 4.62,
    "CASPT2": 4.35,
    "CASPT2 (No IPEA)": 4.13,
    "CASPT3": 4.44,
    "CASPT3 (No IPEA)": 4.41,
    "SC-NEVPT2": 4.42,
    "PC-NEVPT2": 4.39
  },
  {
    "Molecule": "Acetaldehyde",
    "Size": 3,
    "Group": 35,
    "State": "^3A''",
    "Spin": 3,
    "V/R": "V",
    "Type": "npi",
    "%T1 [CC3/AVTZ]": 97.9,
    "TBE/AVTZ": 3.948,
    "Method": "CCSDTQ/6-31+G(d) + [CCSDT/AVTZ - CCSDT/6-31+G(d)]",
    "Safe ? (~50 meV)": "Y",
    "TBE/AVQZ": 3.961,
    "Corr. Method": "CC3",
    "CIS(D)": 3.961,
    "CC2": 3.981,
    "EOM-MP2": 3.916,
    "STEOM-CCSD": 4.004,
    "CCSD": 3.951,
    "CC3": 3.954,
    "CCSDT": 3.937,
    "SOS-ADC(2) [TM]": 4.068,
    "SOS-CC2": 4.2,
    "SCS-CC2": 4.126,
    "SOS-ADC(2) [QC]": 3.885,
    "ADC(2)": 3.825,
    "ADC(3)": 3.894,
    "ADC(2.5)": 3.8595,
    "CASSCF": 4.28,
    "CASPT2": 3.94,
    "CASPT2 (No IPEA)": 3.71,
    "CASPT3": 4.06,
    "CASPT3 (No IPEA)": 4.03,
    "SC-NEVPT2": 4.03,
    "PC-NEVPT2": 4.0
  }
]
"""


@pytest.fixture
def fake_run_quest(make_result):
    """``fake_run_quest(singlet=[...], triplet=[...])`` is a ``run(spec)`` callable that answers
    each tier B job with the states of the spin its step asks for. A state is a (label, energy
    in eV) pair; a list may be None for a job that fails."""
    from helpers import excited_block

    def build(singlet=(), triplet=()):
        given = {"singlet": singlet, "triplet": triplet}

        def run(spec):
            spin = dict(spec.uv_vis)["spin"]
            if given[spin] is None:
                return JobOutcome(spec, "failed", Path("failed-job"), None,
                                  {"reason": "ground_state_unstable", "message": "Unstable."})
            states = [_state(k, spin, label, e) for k, (label, e) in enumerate(given[spin], 1)]
            device = dict(spec.calculation)["device"]
            block = excited_block(spec.molecule, states).model_copy(update={"device": device})
            result = make_result(-114.0, method="hf", basis="def2-svp", device=device,
                                 molecule=spec.molecule)
            return JobOutcome(spec, "completed", Path("completed-job"),
                              result.model_copy(update={"excited_states": block}), None)

        return run

    return build


def _state(index, spin, label, energy):
    return ExcitedState(index=index, spin=spin, energy_ev=energy, energy_hartree=energy / 27.2114,
                        wavelength_nm=1239.84 / energy, oscillator_strength=0.0,
                        transition_dipole_au=(0.0, 0.0, 0.0),
                        pairs=(OrbitalPair(occupied=7, virtual=8, label="HOMO → LUMO",
                                           weight=0.9),),
                        converged=True, symmetry=label)


def _quest(label, tbe, *, spin=1, nature="V", flags=(), safe=True):
    return QuestState(molecule="Formaldehyde", label=label, spin=spin, nature=nature, type="npi",
                      flags=frozenset(flags), tbe_ev=tbe, safe=safe, t1_percent=90.0)


FORMALDEHYDE = Molecule.from_xyz("C 0 0 -0.60\nO 0 0 0.61\nH 0 0.93 -1.18\nH 0 -0.93 -1.18",
                                 name="formaldehyde")
# A literal QUESTDB-like record set: a valence singlet, a Rydberg singlet, a valence singlet that
# QUESTDB marks as not safe, a valence triplet, a genuine double and a fluorescence state.
STATES = (_quest("^1A_2", 4.0), _quest("^1B_2", 7.0, nature="R"),
          _quest("^1A_1", 9.0, safe=False), _quest("^3A_2", 3.5, spin=3),
          _quest("^1A_1", 10.4, flags=("GD",)), _quest("^1A'' [F]", 2.8, flags=("FL",)))
MOLECULE = QuestMolecule("formaldehyde", FORMALDEHYDE, "C2v", STATES)
DATA = QuestData([], [("benzene", "D6h")], {"ethylene": "its labels use another frame"})


def _run(run, methods=("cam-b3lyp",), bases=("def2-tzvp",), molecules=(MOLECULE,),
         levels=None, **kw):
    levels = b_levels(methods, bases) if levels is None else levels
    return run_uvvis_b(run, list(molecules), levels, DATA, **kw)


def test_read_quest_reads_the_two_states_of_the_acetaldehyde_file():
    states = read_quest(ACETALDEHYDE_JSON)
    assert [(s.molecule, s.label, s.spin, s.nature, s.type, s.tbe_ev, s.safe, s.flags,
             s.t1_percent) for s in states] == [
        ("Acetaldehyde", "^1A''", 1, "V", "npi", 4.304, True, frozenset(), 91.3),
        ("Acetaldehyde", "^3A''", 3, "V", "npi", 3.948, True, frozenset(), 97.9)]


def test_read_quest_reads_the_special_feature_flag_and_an_absent_t1_percentage():
    text = ('[{"Molecule": "Formaldehyde ", "State": "^1A_1", "Spin": 1, "V/R": "V", '
            '"Type": "dou", "TBE/AVTZ": 10.426, "Safe ? (~50 meV)": "Y", "Special ?": "GD"}, '
            '{"Molecule": "X", "State": "^1A_1", "Spin": 1, "V/R": "V", "Type": "ppi", '
            '"TBE/AVTZ": 9.0, "Safe ? (~50 meV)": "N", "%T1 [CC3/AVTZ]": null}]')
    first, second = read_quest(text)
    assert (first.molecule, first.flags, first.t1_percent) == ("Formaldehyde",
                                                               frozenset({"GD"}), None)
    assert second.safe is False


def test_tier_b_pairs_each_state_and_reports_the_deviations_by_kind(fake_run_quest):
    run = fake_run_quest(singlet=[("A2", 4.2), ("B2", 7.4), ("A1", 9.3), ("A1", 10.1)],
                         triplet=[("A2", 3.4)])
    [plan] = _run(run)["plans"]
    stats = {k: (v["n"], round(v["msd"], 6)) for k, v in plan["stats"].items()}
    assert stats == {"valence singlets": (1, 0.2), "valence triplets": (1, -0.1),
                     "Rydberg": (1, 0.4)}
    assert (plan["paired"], plan["unsafe_left_out"], plan["unmatched"], plan["not_paired"]) == (
        4, 1, 0, 2)


def test_tier_b_runs_one_labelled_gpu_job_per_spin_with_one_and_a_half_times_the_states_plus_two(
        fake_run_quest):
    specs = []
    run = fake_run_quest(singlet=[("A2", 4.2)], triplet=[("A2", 3.4)])
    _run(lambda spec: specs.append(spec) or run(spec))
    assert [s.label for s in specs] == ["formaldehyde cam-b3lyp def2-tzvp singlet",
                                        "formaldehyde cam-b3lyp def2-tzvp triplet"]
    steps = [dict(s.uv_vis) for s in specs]
    assert [(x["spin"], x["states"], x["basis"], x["validation_symmetry"]) for x in steps] == [
        ("singlet", 7, "def2-tzvp", True), ("triplet", 4, "def2-tzvp", True)]
    assert {dict(s.calculation)["device"] for s in specs} == {"gpu"}


def test_tier_b_asks_for_states_up_to_one_and_a_half_ev_above_the_highest_estimate_of_each_spin(
        fake_run_quest):
    specs = []
    run = fake_run_quest(singlet=[("A2", 4.2)], triplet=[("A2", 3.4)])
    _run(lambda spec: specs.append(spec) or run(spec))
    # Singlets paired up to 9.0 eV and triplets up to 3.5 eV: 10.5 eV is 118.080 nm and 5.0 eV
    # is 247.968 nm.
    assert [dict(s.uv_vis)["min_wavelength_nm"] for s in specs] == [118.08, 247.968]


def test_tier_b_asks_for_at_most_50_states():
    assert [b_states_requested(n) for n in (1, 4, 32, 40)] == [4, 8, 50, 50]


def test_tier_b_runs_a_method_that_defines_its_own_basis_once(fake_run_quest):
    section = _run(fake_run_quest(singlet=[("A2", 4.2)], triplet=[("A2", 3.4)]),
                   methods=("wb97x-3c", "hf"), bases=("def2-tzvp", "def2-tzvpd"))
    assert [(p["method"], p["basis"]) for p in section["plans"]] == [
        ("wb97x-3c", "grimme vdzp"), ("hf", "def2-tzvp"), ("hf", "def2-tzvpd")]


def test_tier_b_by_default_covers_every_uv_vis_method_the_step_offers_in_its_default_basis():
    assert B_METHODS == tuple(UV_VIS_METHODS) == ("cam-b3lyp", "pbe0", "b3lyp", "wb97x-3c", "hf")
    assert B_BASES == (UV_VIS_DEFAULTS["basis"].value,) == ("def2-tzvp",)


# A molecule whose QUESTDB states are all singlets: tier B runs no triplet job for it.
SINGLETS_ONLY = QuestMolecule("formaldehyde-singlets", FORMALDEHYDE, "C2v",
                              (_quest("^1A_2", 4.0),))


def _profile_b_jobs(name, fake_run_quest):
    specs = []
    run = fake_run_quest(singlet=[("A2", 4.2)], triplet=[("A2", 3.4)])
    section = run_uvvis_b(lambda spec: specs.append(spec) or run(spec),
                          [MOLECULE, SINGLETS_ONLY], _uvvis_b_plan(PROFILES[name]), DATA)
    return section, specs


def test_the_workstation_profile_runs_tier_b_in_five_plans_and_15_jobs_for_two_molecules(
        fake_run_quest):
    section, specs = _profile_b_jobs("workstation", fake_run_quest)
    assert [(p["method"], p["basis"]) for p in section["plans"]] == [
        ("cam-b3lyp", "def2-tzvp"), ("pbe0", "def2-tzvp"), ("b3lyp", "def2-tzvp"),
        ("wb97x-3c", "grimme vdzp"), ("hf", "def2-tzvp")]
    # Five plans: the molecule with both spins takes two jobs each, the other one.
    assert len(specs) == 15
    assert {dict(s.uv_vis).get("basis") for s in specs} == {"def2-tzvp", None}


def test_the_full_profile_runs_the_same_tier_b_as_the_workstation_profile():
    assert _uvvis_b_plan(PROFILES["full"]) == _uvvis_b_plan(PROFILES["workstation"])


def test_the_all_bases_profile_runs_tier_b_in_nine_plans_and_27_jobs_for_two_molecules(
        fake_run_quest):
    section, specs = _profile_b_jobs("uv-vis-b-all-bases", fake_run_quest)
    assert [(p["method"], p["basis"]) for p in section["plans"]] == [
        ("cam-b3lyp", "def2-tzvp"), ("cam-b3lyp", "def2-tzvpd"), ("pbe0", "def2-tzvp"),
        ("pbe0", "def2-tzvpd"), ("b3lyp", "def2-tzvp"), ("b3lyp", "def2-tzvpd"),
        ("wb97x-3c", "grimme vdzp"), ("hf", "def2-tzvp"), ("hf", "def2-tzvpd")]
    assert len(specs) == 27


def test_the_all_bases_profile_runs_only_uv_vis_tier_b_for_every_molecule():
    profile = PROFILES["uv-vis-b-all-bases"]
    assert profile.uv_vis_b is None
    assert (profile.uv_vis_a0_molecules, profile.uv_vis_a1_cases, profile.uv_vis_c) == ((), (), ())
    assert (profile.a0_molecules, profile.gmtkn, profile.c_molecules) == ((), (), ())


def test_tier_b_reports_a_state_with_no_partner_below_the_last_computed_state_as_unmatched(
        fake_run_quest):
    run = fake_run_quest(singlet=[("A2", 4.2), ("B1", 7.4), ("B1", 10.6)],
                         triplet=[("A2", 3.4)])
    [plan] = _run(run)["plans"]
    unmatched = [s for s in plan["rows"][0]["states"] if "unmatched" in s]
    assert [(s["label"], s["unmatched"]) for s in unmatched] == [
        ("^1B_2", "no computed singlet B2 state number 1: 0 were computed"),
        ("^1A_1", "no computed singlet A1 state number 1: 0 were computed")]
    assert (plan["unmatched"], plan["not_reached"]) == (2, 0)
    assert "Rydberg" not in plan["stats"]


def test_tier_b_reports_a_state_beyond_the_last_computed_state_as_not_reached(fake_run_quest):
    run = fake_run_quest(singlet=[("A2", 4.2), ("B1", 7.4)], triplet=[("A2", 3.4)])
    [plan] = _run(run)["plans"]
    not_reached = [s for s in plan["rows"][0]["states"] if "not_reached" in s]
    assert [(s["label"], s["not_reached"]) for s in not_reached] == [
        ("^1B_2", "no computed singlet B2 state number 1: 0 were computed; the computed singlet "
                  "states stop at 7.400 eV, below this state's estimate plus 1.5 eV"),
        ("^1A_1", "no computed singlet A1 state number 1: 0 were computed; the computed singlet "
                  "states stop at 7.400 eV, below this state's estimate plus 1.5 eV")]
    assert (plan["unmatched"], plan["not_reached"]) == (0, 2)


def test_tier_b_leaves_out_fluorescence_and_genuine_double_states_with_the_reason(
        fake_run_quest):
    [plan] = _run(fake_run_quest(singlet=[("A2", 4.2)], triplet=[("A2", 3.4)]))["plans"]
    assert [(s["label"], s["reason"].split(",")[0]) for s in plan["rows"][0]["left_out"]] == [
        ("^1A_1", "a genuine double excitation (GD)"),
        ("^1A'' [F]", "an emission energy at QUESTDB's excited-state structure")]


def test_a_quest_record_whose_label_and_spin_disagree_is_not_paired():
    state = _quest("^1B_{1u}", 4.48, spin=3)
    assert b_left_out(state) == ("QUESTDB's label ^1B_{1u} gives multiplicity 1 and its Spin "
                                 "field 3")


def test_charge_transfer_partial_double_and_mixed_states_are_kinds_of_their_own():
    assert [b_category(s) for s in (
        _quest("^1A_1", 5.0, flags=("sCT",)), _quest("^1A_1", 5.0, nature="R", flags=("wCT",)),
        _quest("^1A_1", 5.0, flags=("PD",)), _quest("^1A_1", 5.0, nature="M"),
        _quest("^3A_1", 5.0, spin=3, nature="R"))] == [
        "charge transfer", "charge transfer", "partial double", "mixed valence-Rydberg",
        "Rydberg"]


def test_a_state_flagged_both_charge_transfer_and_partial_double_counts_as_charge_transfer():
    assert b_category(_quest("^1A_1", 5.0, flags=("sCT", "PD"))) == "charge transfer"


def test_a_failed_job_is_a_problem_of_its_molecule_and_an_error_of_the_report(fake_run_quest):
    section = _run(fake_run_quest(singlet=None, triplet=[("A2", 3.4)]))
    [row] = section["plans"][0]["rows"]
    assert row["problems"] == ["singlet job: the gpu job failed: ground_state_unstable: "
                               "Unstable."]
    errors, findings = report_problems({"tiers": {"uv-vis": {"b": section}}})
    assert errors == ["UV-Vis tier B formaldehyde cam-b3lyp/def2-tzvp: singlet job: the gpu job "
                      "failed: ground_state_unstable: Unstable."]
    assert findings == []


def test_an_unstable_hartree_fock_reference_for_triplets_is_not_computed_and_not_an_error(
        fake_run_quest):
    section = _run(fake_run_quest(singlet=[("A2", 4.2)], triplet=None), methods=("hf",))
    [plan] = section["plans"]
    [row] = plan["rows"]
    assert row["problems"] == []
    assert row["not_computed"] == [{"spin": "triplet", "states": 1, "reason": "the Hartree-Fock "
                                    "reference is unstable for triplets"}]
    assert (plan["not_computed_molecules"], plan["not_computed_states"],
            plan["failed_molecules"]) == (1, 1, 0)
    assert "valence triplets" not in plan["stats"]
    assert report_problems({"tiers": {"uv-vis": {"b": section}}}) == ([], [])


def test_an_unstable_kohn_sham_reference_for_triplets_is_not_computed_and_not_an_error(
        fake_run_quest):
    section = _run(fake_run_quest(singlet=[("A2", 4.2)], triplet=None),
                   methods=("cam-b3lyp",))
    [plan] = section["plans"]
    [row] = plan["rows"]
    assert row["problems"] == []
    assert row["not_computed"] == [{"spin": "triplet", "states": 1, "reason": "the restricted "
                                    "Kohn-Sham reference is unstable for triplets"}]
    assert (plan["not_computed_molecules"], plan["failed_molecules"]) == (1, 0)
    assert report_problems({"tiers": {"uv-vis": {"b": section}}}) == ([], [])


def test_an_unstable_hartree_fock_reference_for_singlets_stays_an_error(fake_run_quest):
    section = _run(fake_run_quest(singlet=None, triplet=[("A2", 3.4)]), methods=("hf",))
    [row] = section["plans"][0]["rows"]
    assert (row["problems"], row["not_computed"]) == (
        ["singlet job: the gpu job failed: ground_state_unstable: Unstable."], [])


def test_the_report_counts_hartree_fock_triplets_not_computed_apart_from_errors(fake_run_quest):
    section = _run(fake_run_quest(singlet=[("A2", 4.2)], triplet=None), methods=("hf",))
    results = {"schema": RESULTS_SCHEMA, "profile": "p", "image_digest": "d",
               "started_at": "t", "datasets": {}, "environment": {"target": "local"},
               "tiers": {"uv-vis": {"b": section}}}
    text = render_report(results)
    assert ("hf/def2-tzvp: 1 triplet states not computed, because the restricted ground "
            "state is unstable for triplets with this method, which is a result of the method "
            "and not of the run: formaldehyde. They are left out of the statistics and are not "
            "errors.") in text
    assert ("| formaldehyde | 1 triplet states | not computed | n/a | n/a | n/a | the "
            "Hartree-Fock reference is unstable for triplets |") in text
    assert "No section failed with an error." in text


def test_a_method_not_enabled_on_the_gpu_is_listed_as_skipped(fake_run_quest, monkeypatch):
    monkeypatch.setitem(UV_VIS_METHODS, "pbe0",
                        replace(UV_VIS_METHODS["pbe0"], gpu_enabled=False, gpu_source="reason"))
    section = _run(fake_run_quest(singlet=[("A2", 4.2)], triplet=[("A2", 3.4)]),
                   methods=("pbe0",))
    assert (section["plans"], section["skipped"]) == ([], [{"method": "pbe0",
                                                            "reason": "reason"}])


def test_a_left_out_molecule_runs_no_job_and_is_listed_with_the_reason():
    ethylene = QuestEntry("ethylene", "quest/json/MAIN/Ethylene.json", "quest/xyz/ethylene.xyz",
                          "D2h")
    specs = []
    section = run_uvvis_b(specs.append, [], (BLevel("cam-b3lyp", "def2-tzvp"),), DATA,
                          left_out=[ethylene])
    assert specs == []
    assert section["left_out_molecules"] == [
        {"molecule": "ethylene", "group": "D2h", "reason": "its labels use another frame"}]
    assert section["outside"] == [{"molecule": "benzene", "group": "D6h"}]


def test_the_tier_b_data_names_abelian_molecules_whose_files_have_checksums():
    data = load_b_data()
    sources = load_sources()
    assert len(data.entries) == 65
    assert {e.group for e in data.entries} == {"Cs", "C2", "C2v", "C2h", "D2h"}
    assert all(e.json in sources and e.xyz in sources for e in data.entries)
    ids = {e.id for e in data.entries}
    assert {"formaldehyde", "pyridine", "water"} <= ids and "benzene" not in ids
    assert {e.id: e.charge for e in data.entries if e.charge} == {
        "pyridinium": 1, "streptocyanine_c1": 1, "streptocyanine_c3": 1}
    assert {i for i, _ in data.outside} >= {"benzene", "ammonia", "acetylene", "triazine"}
    assert sorted(data.excluded) == ["cyclobutadiene"]


def test_the_report_states_tier_b_deviations_by_kind_and_lists_every_state(fake_run_quest):
    run = fake_run_quest(singlet=[("A2", 4.2), ("B2", 7.4), ("A1", 9.3)], triplet=[("A2", 3.4)])
    section = _run(run, left_out=[QuestEntry("ethylene", "j", "x", "D2h")])
    results = {"schema": RESULTS_SCHEMA, "profile": "p", "image_digest": "d",
               "started_at": "t", "datasets": {}, "environment": {"target": "local"},
               "tiers": {"uv-vis": {"b": section}}}
    text = render_report(results)
    assert "## UV-Vis, tier B: QUESTDB theoretical best estimates" in text
    assert ("| cam-b3lyp | def2-tzvp | TDDFT | valence singlets | 1 | +0.200 | 0.200 | 0.200 | "
            "0.200 |" in text)
    assert ("cam-b3lyp/def2-tzvp: 4 states paired, of which 1 not safe and left out of the "
            "statistics; 0 QUESTDB states unmatched; 0 not reached; 2 not paired by rule; 0 "
            "molecules with a failed job.") in text
    assert "Left out: ethylene (D2h). Its labels use another frame." in text
    assert "Outside the tier, because their point groups are not abelian" in text
    assert "| formaldehyde | ^1A_1 | valence singlets | 9.000 | 9.300 | +0.300 | not safe |" in text


def test_tier_b_runs_on_the_gpu_by_default_and_records_the_device_its_jobs_ran_on(
        fake_run_quest):
    section = _run(fake_run_quest(singlet=[("A2", 4.2)], triplet=[("A2", 3.4)]))
    assert section["device"] == "gpu"
    assert section["plans"][0]["devices_used"] == ["gpu"]


def test_tier_b_with_device_cpu_runs_every_job_on_the_cpu_under_labels_that_name_it(
        fake_run_quest):
    specs = []
    run = fake_run_quest(singlet=[("A2", 4.2)], triplet=[("A2", 3.4)])
    section = _run(lambda spec: specs.append(spec) or run(spec), device="cpu")
    on_gpu = _run(run)
    assert [s.label for s in specs] == ["formaldehyde cam-b3lyp def2-tzvp singlet cpu",
                                        "formaldehyde cam-b3lyp def2-tzvp triplet cpu"]
    assert {dict(s.calculation)["device"] for s in specs} == {"cpu"}
    assert section["device"] == "cpu"
    assert section["plans"][0]["devices_used"] == ["cpu"]
    assert section["plans"][0]["stats"] == on_gpu["plans"][0]["stats"]


def test_the_report_lists_each_molecule_whose_triplets_were_not_computed_by_method(
        fake_run_quest):
    molecules = (MOLECULE, QuestMolecule("ccl2", FORMALDEHYDE, "C2v", STATES))
    section = _run(fake_run_quest(singlet=[("A2", 4.2)], triplet=None),
                   methods=("hf", "cam-b3lyp"), molecules=molecules)
    results = {"schema": RESULTS_SCHEMA, "profile": "p", "image_digest": "d",
               "started_at": "t", "datasets": {}, "environment": {"target": "local"},
               "tiers": {"uv-vis": {"b": section}}}
    text = render_report(results)
    assert ("cam-b3lyp/def2-tzvp: 2 triplet states not computed, because the restricted ground "
            "state is unstable for triplets with this method, which is a result of the method "
            "and not of the run: ccl2, formaldehyde.") in text
    assert ("| ccl2 | 1 triplet states | not computed | n/a | n/a | n/a | the restricted "
            "Kohn-Sham reference is unstable for triplets |") in text


# The Tamm-Dancoff approximation and its comparison with full TDDFT.
TDA = BLevel("cam-b3lyp", "def2-tzvp", "tda")
LEVEL = ("cam-b3lyp", "def2-tzvp")


def _results(section):
    return {"schema": RESULTS_SCHEMA, "profile": "p", "image_digest": "d", "started_at": "t",
            "datasets": {}, "environment": {"target": "local"},
            "tiers": {"uv-vis": {"b": section}}}


def test_a_tda_level_asks_for_tda_and_names_it_in_each_job_label(fake_run_quest):
    specs = []
    run = fake_run_quest(singlet=[("A2", 4.2)], triplet=[("A2", 3.4)])
    section = _run(lambda spec: specs.append(spec) or run(spec), levels=(TDA,))
    assert [s.label for s in specs] == ["formaldehyde cam-b3lyp def2-tzvp tda singlet",
                                        "formaldehyde cam-b3lyp def2-tzvp tda triplet"]
    assert {dict(s.uv_vis)["approximation"] for s in specs} == {"tda"}
    assert section["plans"][0]["approximation"] == "tda"


def test_the_tda_and_bases_profile_runs_14_levels_that_the_registry_does_not_mark_validated(
        fake_run_quest):
    section, specs = _profile_b_jobs("uv-vis-tda-bases", fake_run_quest)
    levels = [(p["method"], p["basis"], p["approximation"]) for p in section["plans"]]
    assert levels == [
        ("cam-b3lyp", "def2-tzvp", "tda"), ("pbe0", "def2-tzvp", "tda"),
        ("b3lyp", "def2-tzvp", "tda"), ("wb97x-3c", "grimme vdzp", "tda"),
        ("hf", "def2-tzvp", "tda"), ("cam-b3lyp", "def2-svp", "tda"),
        ("pbe0", "def2-svp", "tda"), ("b3lyp", "def2-svp", "tda"),
        ("cam-b3lyp", "def2-svp", "tddft"), ("pbe0", "def2-svp", "tddft"),
        ("b3lyp", "def2-svp", "tddft"), ("cam-b3lyp", "def2-tzvpd", "tddft"),
        ("pbe0", "def2-tzvpd", "tddft"), ("b3lyp", "def2-tzvpd", "tddft")]
    assert not set(levels) & VALIDATED_UV_VIS_LEVELS
    assert len(specs) == len({s.key("d") for s in specs}) == 42


def test_a_tda_triplet_job_refused_for_a_low_root_is_not_computed_and_says_which_limit(
        fake_run_quest):
    section = _run(fake_run_quest(singlet=[("A2", 4.2)], triplet=None), levels=(TDA,))
    [row] = section["plans"][0]["rows"]
    assert row["problems"] == []
    assert row["not_computed"] == [{"spin": "triplet", "states": 1, "reason": "the lowest "
                                    "triplet root of the Tamm-Dancoff calculation is below the "
                                    "step's limit of 1e-3 hartree, so the restricted reference "
                                    "is unstable for triplets or close to it"}]
    assert ("cam-b3lyp/def2-tzvp TDA: 1 triplet states not computed, because the lowest triplet "
            "root of the Tamm-Dancoff calculation is below the step's limit of 1e-3 hartree, "
            "which is a result of the method") in render_report(_results(section))


def test_an_unstable_reference_for_tda_singlets_stays_an_error(fake_run_quest):
    section = _run(fake_run_quest(singlet=None, triplet=[("A2", 3.4)]), levels=(TDA,))
    errors, _ = report_problems(_results(section))
    assert errors == ["UV-Vis tier B formaldehyde cam-b3lyp/def2-tzvp TDA: singlet job: the gpu "
                      "job failed: ground_state_unstable: Unstable."]


def test_tda_is_compared_state_by_state_with_the_published_tddft_states(fake_run_quest):
    section = _run(fake_run_quest(singlet=[("A2", 4.3), ("B2", 7.5), ("A1", 9.4)],
                                  triplet=[("A2", 3.6)]), levels=(TDA,))
    # The triplet has no TDDFT value, as when full TDDFT finds the reference unstable.
    published = {LEVEL: {("formaldehyde", "^1A_2", 4.0): 4.2, ("formaldehyde", "^1B_2", 7.0): 7.4,
                         ("formaldehyde", "^1A_1", 9.0): 9.3}}
    [entry] = compare_tda(section, published, "states.csv")
    assert (entry["tddft_source"], entry["only_tda"], entry["only_tddft"], entry["below"]) == (
        "states.csv", 1, 0, [])
    # The 9.0 eV estimate is not safe, so its state stays out of the statistics.
    assert {k: tuple(round(x, 6) for x in v.values()) for k, v in entry["kinds"].items()} == {
        "valence singlets": (1, 0.1, 0.1, 0.3, 0.2), "Rydberg": (1, 0.1, 0.1, 0.5, 0.4)}


def test_tda_is_compared_with_the_tddft_level_of_the_same_run_before_the_published_one(
        fake_run_quest):
    section = _run(fake_run_quest(singlet=[("A2", 4.2)], triplet=[("A2", 3.4)]),
                   levels=(TDA, BLevel("cam-b3lyp", "def2-tzvp")))
    [entry] = compare_tda(section, {LEVEL: {}}, "states.csv")
    assert entry["tddft_source"] == "this run"
    assert entry["kinds"]["valence singlets"]["mean_shift"] == 0.0


def test_a_tda_state_below_its_tddft_partner_is_a_finding(fake_run_quest):
    section = _run(fake_run_quest(singlet=[("A2", 4.2)], triplet=[("A2", 3.4)]), levels=(TDA,))
    published = {LEVEL: {("formaldehyde", "^1A_2", 4.0): 4.3,
                         ("formaldehyde", "^3A_2", 3.5): 3.4005}}
    section["tda_against_tddft"] = compare_tda(section, published, "states.csv")
    errors, findings = report_problems(_results(section))
    assert errors == []
    assert findings == ["UV-Vis tier B formaldehyde cam-b3lyp/def2-tzvp: the ^1A_2 state is at "
                        "4.200 eV with TDA, below 4.300 eV with TDDFT"]


def test_the_report_shows_tda_beside_tddft_and_says_when_a_level_has_no_partner(fake_run_quest):
    run = fake_run_quest(singlet=[("A2", 4.3)], triplet=[("A2", 3.4)])
    section = _run(run, levels=(TDA, BLevel("hf", "def2-tzvp", "tda")))
    published = {LEVEL: {("formaldehyde", "^1A_2", 4.0): 4.2}}
    section["tda_against_tddft"] = compare_tda(section, published, "states.csv")
    text = render_report(_results(section))
    assert "| cam-b3lyp | def2-tzvp | TDA | valence singlets | 1 | +0.300 |" in text
    assert "| hf | def2-tzvp | CIS | valence singlets | 1 | +0.300 |" in text
    assert "### TDA against TDDFT at the same level" in text
    assert ("| cam-b3lyp | def2-tzvp | valence singlets | 1 | +0.100 | 0.100 | 0.300 | 0.200 |"
            in text)
    assert "hf/def2-tzvp: not compared, because neither this run nor the published table" in text
    assert "### UV-Vis tier B, hf/def2-tzvp CIS" in text


def test_the_published_tddft_states_cover_every_method_at_the_default_basis():
    states = read_tddft_states(
        Path(__file__).parents[2] / "docs/evidence/2026-12-31-uv-vis-validation"
        / "tier-b-states.csv")
    assert {k: len(v) for k, v in states.items()} == {
        ("cam-b3lyp", "def2-tzvp"): 445, ("pbe0", "def2-tzvp"): 442, ("b3lyp", "def2-tzvp"): 448,
        ("wb97x-3c", "grimme vdzp"): 446, ("hf", "def2-tzvp"): 338}
    assert states[LEVEL][("acetaldehyde", "^1A''", 4.304)] == 4.3072


def test_every_tda_energy_is_at_or_above_the_tddft_energy_of_the_same_position():
    import numpy as np

    rng = np.random.default_rng(7)
    for _ in range(20):
        x, y = rng.normal(size=(2, 6, 6))
        minus, plus = x @ x.T + 0.1 * np.eye(6), y @ y.T + 0.1 * np.eye(6)  # A-B and A+B
        tddft = np.sqrt(np.sort(np.linalg.eigvals(minus @ plus).real))
        tda = np.linalg.eigvalsh((minus + plus) / 2)
        assert (tda >= tddft - 1e-9).all()


def _report_command(tmp_path, section, states):
    import json

    from qchem_workbench.validation.__main__ import main

    path = tmp_path / "results-p.json"
    path.write_text(json.dumps({**_results(section), "started_at": "2027-01-02T00:00:00"}),
                    encoding="utf-8")
    return main(["report", "--results", str(path), "--evidence", str(tmp_path),
                 "--tddft-states", str(states)])


def test_the_report_command_compares_tda_with_the_states_file_it_is_given(tmp_path,
                                                                         fake_run_quest):
    section = _run(fake_run_quest(singlet=[("A2", 4.3)], triplet=[("A2", 3.4)]), levels=(TDA,))
    states = tmp_path / "states.csv"
    states.write_text("method,basis,molecule,state,questdb_tbe_ev,computed_ev\n"
                      "cam-b3lyp,def2-tzvp,formaldehyde,^1A_2,4.000,4.2000\n", encoding="utf-8")
    assert _report_command(tmp_path, section, states) == 0
    text = (tmp_path / "2027-01-02-validation-p" / "report.md").read_text(encoding="utf-8")
    assert ("| cam-b3lyp | def2-tzvp | valence singlets | 1 | +0.100 | 0.100 | 0.300 | 0.200 |"
            in text)


def test_the_report_command_refuses_a_states_file_it_cannot_read(tmp_path, fake_run_quest,
                                                                capsys):
    section = _run(fake_run_quest(singlet=[("A2", 4.3)], triplet=[("A2", 3.4)]), levels=(TDA,))
    assert _report_command(tmp_path, section, tmp_path / "missing.csv") == 2
    assert "cannot read the TDDFT states in" in capsys.readouterr().err
