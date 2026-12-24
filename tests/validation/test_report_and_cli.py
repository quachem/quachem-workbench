import json

import pytest

from qchem_workbench.core.scale_factors import (
    ScaleFactorError,
    check_scale_factor,
    load_scale_factors,
)
from qchem_workbench.executors.base import EngineUnavailable
from qchem_workbench.validation import __main__ as cli
from qchem_workbench.validation.report import (
    render_report,
    report_problems,
    scale_factor_document,
    write_report,
)
from qchem_workbench.validation.tier_a0 import TOLERANCE_SOURCE, TOLERANCES

STATS = {"n": 1, "md": 0.012, "mad": 0.012, "rmsd": 0.012, "max_abs": 0.012}
RESULTS = {
    "schema": "qcw.validation.v1", "profile": "smoke", "image_digest": "sha256:" + "a" * 64,
    "started_at": "2026-11-25T01:00:00+00:00", "finished_at": "2026-11-25T02:00:00+00:00",
    "datasets": {"psi4": {"key": "psi4", "citation": "Psi4 citation", "terms": "LGPL-3.0",
                          "terms_source": "https://example.org/licence"}},
    "environment": {"workbench_version": "0.1.0", "engine_versions": {"pyscf": "2.15.1"},
                    "target": "local",
                    "gpu": {"name": "NVIDIA GeForce RTX 3070", "compute_capability": "8.6"},
                    "gpu_mode": "synchronous"},
    "tiers": {
        "a0": {"tolerances": TOLERANCES, "tolerance_source": TOLERANCE_SOURCE,
               "devices": [{"molecule": "water", "method": "b3lyp-d3bj", "task": "freq",
                            "energy_difference_hartree": 3e-12,
                            "gradient_difference_hartree_per_bohr": 2e-7,
                            "frequency_difference_cm1": 0.004,
                            "intensity_difference_km_mol": 0.0007, "passed": True}],
               "skipped_methods": [{"method": "r2scan-3c", "reason": "not supported"}],
               "psi4": [{"case": "scf1", "kind": "hf", "method": "hf", "basis": "cc-pvqz",
                         "reference_source": "https://example.org/scf1",
                         "nuclear_repulsion_reference": 2.6458860533,
                         "nuclear_repulsion_computed": 2.6458860546,
                         "nuclear_repulsion_difference": 1.3e-9,
                         "energy_reference": -25.10354689562797,
                         "energy_computed": -25.103546896, "energy_difference": 3.72e-10,
                         "energy_tolerance": 1e-6, "dispersion_removed_hartree": 0.0,
                         "passed": True}]},
        "gmtkn": {"a1_reaction_tolerance_kcal": 0.1, "a1_mad_tolerance_kcal": 0.02,
                  "tolerance_source": "Spec section 6, tier A1", "a1_scoring": 2,
                  "plans": [{"method": "r2scan-3c", "basis": None,
                             "published_page": "r2SCAN-3c", "published_column": "r2SCAN-3c",
                             "subsets": [{"name": "ACONF", "reactions": [
                                 {"index": 1, "systems": ["B_T", "B_G"], "reference": 0.598,
                                  "computed": 0.61, "deviation": 0.012, "published": 0.56}],
                                 "failed_systems": [], "complete": True, "b_stats": STATS,
                                 "a1": {"reactions_compared": 1,
                                        "reactions_within_tolerance": 1,
                                        "published_mad": 0.07, "computed_mad": 0.05,
                                        "largest_page_reference_difference": 0.205,
                                        "passed": True}}],
                             "pooled_b_stats": STATS}]},
        "c": {"cccbdb_release": ["Release 22 (May 2022)"], "methods": [{
            "method": "b3lyp-d3bj", "basis": "def2-tzvp",
            "fit": {"n": 3, "factor": 0.955087346194744, "relative_factor": 0.9581914813377725,
                    "rms_residual_cm1": 11.77035654642785, "ratio_spread": 0.002,
                    "standard_error": 0.003},
            "unscaled_stats_cm1": STATS, "scaled_stats_cm1": STATS,
            "published_factors": [{"factor": 0.9671, "label": "B3LYP, D3BJ, def2-TZVP",
                                   "source": "D. S. Tikhonov et al., ChemPhysChem 2024"}],
            "not_minimum": [],
            "molecules": [{"molecule": "water", "status": "completed", "modes": [
                {"n": 1, "fundamental": 3657.0, "grade": "A", "deg": 1, "harmonic": 3830.0,
                 "included": True, "exclusion_reason": None}]}],
            "dipole_stats_debye": STATS, "nonpolar_dipoles_debye": {},
            "geometry_stats": {"distance_all_angstrom": {"n": 1, "md": 0.0083, "mad": 0.0083,
                                                         "rmsd": 0.0083, "max_abs": 0.0083},
                               "distance_equilibrium_angstrom": None,
                               "angle_all_degree": None, "angle_equilibrium_degree": None}}]},
    },
}


@pytest.mark.parametrize("line", [
    "| water | b3lyp-d3bj | freq | 3.0e-12 | 2.0e-07 | 0.004 | pass |",
    "| scf1 | hf/cc-pvqz | -25.1035468956 | -25.1035468960 | 1.3e-09 | 3.7e-10 | pass |",
    "| r2scan-3c/own basis | ACONF | 1 of 1 | 0.07 | 0.05 | 0.205 | pass |",
    "| ACONF | 1 | 0.01 | 0.01 | 0.01 | 0.01 |",
    "| b3lyp-d3bj | def2-tzvp | 0.9551 | 0.9582 | 3 | 11.8 | 0.9671 (B3LYP, D3BJ, def2-TZVP; "
    "D. S. Tikhonov et al.) |",
    "| b3lyp-d3bj | bond lengths, all (Å) | 1 | 0.0083 | 0.0083 | 0.0083 | 0.0083 |",
    "| b3lyp-d3bj | bond lengths, equilibrium only (Å) | 0 | n/a | n/a | n/a | n/a |",
    "| 1 | 3657 | A | 3830.0 | yes |",
    "r2scan-3c is not compared. The workbench records that it does not run on the GPU in this "
    "engine version: not supported.",
    "Every workbench value below was computed through the workbench service and its local "
    "executor in the pinned engine image, as each job's provenance records. "
    "Reference values come from the sources cited under Reference data.",
    "- Engine image digest: `sha256:" + "a" * 64 + "`.",
])
def test_the_report_shows_each_measured_value_beside_its_reference(line):
    assert line in render_report(RESULTS).splitlines()


def test_the_scale_factor_document_names_the_report_and_the_image(tmp_path):
    document = scale_factor_document(RESULTS, "docs/evidence/x/report.md")
    assert document["image_digest"] == "sha256:" + "a" * 64
    assert document["workbench_version"] == "0.1.0" and document["profile"] == "smoke"
    assert document["factors"] == [{"method": "b3lyp-d3bj", "basis": "def2-tzvp",
                                    "factor": 0.955087346194744,
                                    "relative_factor": 0.9581914813377725,
                                    "n_fundamentals": 3,
                                    "rms_residual_cm1": 11.77035654642785}]
    path = tmp_path / "factors.json"
    path.write_text(json.dumps(document), encoding="utf-8")
    factor = load_scale_factors(path)[("b3lyp-d3bj", "def2-tzvp")]
    assert factor.factor == 0.955087346194744 and factor.provisional is True
    assert "docs/evidence/x/report.md" in factor.source


def test_no_scale_factors_are_known_before_the_first_fit(tmp_path):
    assert load_scale_factors(tmp_path / "absent.json") == {}


def test_a_scale_factor_file_with_another_schema_is_rejected(tmp_path):
    path = tmp_path / "factors.json"
    path.write_text('{"schema": "other"}', encoding="utf-8")
    with pytest.raises(ValueError, match="expected schema"):
        load_scale_factors(path)


def test_write_report_puts_the_report_and_results_in_a_dated_evidence_folder(tmp_path):
    folder = write_report(RESULTS, tmp_path)
    assert folder == tmp_path / "2026-11-25-validation-smoke"
    assert (folder / "report.md").read_text(encoding="utf-8").startswith(
        "# Validation report (smoke profile)\n")
    assert json.loads((folder / "results.json").read_text(encoding="utf-8")) == RESULTS


def test_the_report_command_with_rescore_a1_writes_the_rescored_results_from_the_cache(
        tmp_path, monkeypatch):
    seen = {}

    def rescore(results, fetcher):
        seen["cache"] = fetcher.cache_dir
        return _broken(**{"tiers/gmtkn/a1_rescored": True})

    monkeypatch.setattr(cli, "rescore_results", rescore)
    path = tmp_path / "results.json"
    path.write_text(json.dumps(_broken(**{"tiers/gmtkn/a1_scoring": 1})), encoding="utf-8")
    assert cli.main(["report", "--results", str(path), "--evidence", str(tmp_path),
                     "--rescore-a1", "--cache", str(tmp_path / "cache")]) == 0
    assert seen["cache"] == tmp_path / "cache"
    written = json.loads((tmp_path / "2026-11-25-validation-smoke" / "results.json").read_text(
        encoding="utf-8"))
    assert written["tiers"]["gmtkn"]["a1_rescored"] is True


def test_the_report_command_without_rescore_a1_exits_3_on_results_of_an_earlier_a1_rule(
        tmp_path):
    path = tmp_path / "results.json"
    path.write_text(json.dumps(_broken(**{"tiers/gmtkn/a1_scoring": 1})), encoding="utf-8")
    assert cli.main(["report", "--results", str(path), "--evidence", str(tmp_path)]) == 3


def test_the_report_command_writes_the_report_and_the_fitted_factors(tmp_path, monkeypatch):
    results = tmp_path / "results-workstation.json"
    results.write_text(json.dumps(_broken(profile="workstation")), encoding="utf-8")
    factors = tmp_path / "core" / "frequency_scale_factors.json"
    monkeypatch.setattr(cli, "SCALE_FACTORS_FILE", factors)
    assert cli.main(["report", "--results", str(results), "--evidence", str(tmp_path),
                     "--scale-factors"]) == 0
    assert (tmp_path / "2026-11-25-validation-workstation" / "report.md").is_file()
    assert json.loads(factors.read_text(encoding="utf-8"))["factors"][0]["method"] == \
        "b3lyp-d3bj"


def test_the_run_command_exits_4_when_the_engine_image_is_unavailable(monkeypatch, capsys):
    class NoEngine:
        def __init__(self, image):
            pass

        def image_reference(self):
            raise EngineUnavailable("Docker was not found.")

    monkeypatch.setattr("qchem_workbench.executors.local.LocalDockerExecutor", NoEngine)
    assert cli.main(["run", "--profile", "smoke"]) == 4
    assert "Docker was not found." in capsys.readouterr().err


def test_an_unknown_tier_is_a_usage_error():
    with pytest.raises(SystemExit) as exc:
        cli.main(["run", "--profile", "smoke", "--tiers", "a0,z"])
    assert exc.value.code == 2

def _broken(**changes):
    import copy
    results = copy.deepcopy(RESULTS)
    for path, value in changes.items():
        node = results
        *parents, last = path.split("/")
        for key in parents:
            node = node[int(key)] if isinstance(node, list) else node[key]
        node[int(last) if isinstance(node, list) else last] = value
    return results


def test_the_report_opens_with_every_failed_section_and_its_reason():
    results = _broken(**{
        "tiers/a0/devices_error": "RuntimeError: boom",
        "tiers/a0/psi4/0/problem": "the energy is not finite",
        "tiers/gmtkn/plans/0/run_failed": True,
        "tiers/gmtkn/plans/0/error": "OSError: disk full",
        "tiers/c/methods/0/failed": ["water"],
        "tiers/c/methods/0/molecules/0": {
            "molecule": "water", "status": "failed",
            "problems": ["water b3lyp-d3bj: the job failed"],
            "failure": {"reason": "scf_not_converged"}},
    })
    results["tiers"]["gmtkn"]["plans"][0]["subsets"][0]["load_error"] = "KeyError: x"
    results["tiers"]["gmtkn"]["plans"][0]["subsets"][0]["failed_systems"] = [
        {"system": "B_T", "failure": "scf did not converge"}]
    head = "\n".join(render_report(results).splitlines()[:30])
    for text in ("Tier A0 CPU against GPU: RuntimeError: boom",
                 "Tier A0 Psi4 scf1: the energy is not finite",
                 "Tier A1/B r2scan-3c/own basis: OSError: disk full",
                 "Tier A1/B r2scan-3c/own basis, ACONF: could not be loaded: KeyError: x",
                 "Tier A1/B r2scan-3c/own basis, ACONF/B_T: scf did not converge",
                 "Tier C b3lyp-d3bj, water: water b3lyp-d3bj: the job failed "
                 "(scf_not_converged)"):
        assert text in head


def test_a_failed_tier_is_listed_and_does_not_break_the_report():
    results = _broken(**{"tiers/gmtkn": {"failed": True, "error": "ValueError: bad profile"}})
    report = render_report(results)
    assert "- Tier A1/B: ValueError: bad profile" in report.splitlines()[:30]
    assert "## Tier C" in report


def test_a_method_that_could_not_run_in_tier_c_still_renders():
    results = _broken(**{"tiers/c/methods": [{"method": "hf", "run_failed": True,
                                              "error": "OSError: gone"}]})
    results["tiers"]["gmtkn"]["plans"].append(
        {"method": "hf", "basis": "def2-qzvp", "subsets": [], "run_failed": True,
         "error": "OSError: gone"})
    assert "Tier C hf: OSError: gone" in render_report(results)


def test_findings_that_are_not_errors_are_listed_apart_from_errors():
    results = _broken(**{"tiers/c/methods/0/not_minimum": ["ethane"],
                         "tiers/c/methods/0/count_mismatch": ["allene"]})
    lines = render_report(results).splitlines()
    assert "- Tier C b3lyp-d3bj, not a minimum: ethane" in lines
    assert "- Tier C b3lyp-d3bj, mode count differs from Shimanouchi: allene" in lines
    assert "No section failed with an error." in lines


def test_a_clean_run_says_no_section_failed():
    assert "No section failed with an error." in render_report(RESULTS).splitlines()


def _mode(n):
    return {"n": n, "fundamental": 865.0, "grade": "A", "deg": 1, "harmonic": 900.0,
            "included": True, "exclusion_reason": None}


def _with_molecules(*records):
    return _broken(**{"tiers/c/methods/0/molecules": list(records)})


def test_the_flags_section_lists_the_allene_and_carbon_dioxide_modes_with_their_status():
    from qchem_workbench.validation.tier_c import CHEMIST_FLAGS

    results = _with_molecules(
        {"molecule": "allene", "status": "completed", "modes": [_mode(4)]},
        {"molecule": "carbon-dioxide", "status": "completed", "modes": [_mode(1)]})
    lines = render_report(results).splitlines()
    start = lines.index("## Flags for the chemist")
    section = "\n".join(lines[start:start + 12])
    assert CHEMIST_FLAGS[("allene", 4)] in section
    assert CHEMIST_FLAGS[("carbon-dioxide", 1)] in section
    assert "allene mode 4 (b3lyp-d3bj): compared and in the fit" in section


@pytest.mark.parametrize("record, status", [
    ({"molecule": "allene", "status": "failed", "problems": ["job failed"]},
     "not compared because the job failed: job failed"),
    ({"molecule": "allene", "status": "completed", "is_minimum": False,
      "not_minimum_reason": "the structure has an imaginary frequency"},
     "not compared because the structure is not a minimum"),
    ({"molecule": "allene", "status": "completed", "is_minimum": True,
      "frequency_problem": "CCCBDB lists 6 modes"},
     "not compared because the mode count differs from Shimanouchi's: CCCBDB lists 6 modes"),
])
def test_a_flagged_mode_is_listed_even_when_its_molecule_was_not_compared(record, status):
    from qchem_workbench.validation.tier_c import CHEMIST_FLAGS

    lines = render_report(_with_molecules(record)).splitlines()
    text = "\n".join(lines[lines.index("## Flags for the chemist"):][:8])
    assert CHEMIST_FLAGS[("allene", 4)] in text and status in text


def test_the_report_lists_each_provisional_setting_the_results_record_with_its_source():
    results = _broken(**{"environment/provisional_settings": [
        {"setting": "grid_level", "value": 5, "source": "PySCF warning; provisional",
         "methods": ["r2scan-3c"]}]})
    assert ("- grid_level = 5 (r2scan-3c): PySCF warning; provisional"
            in render_report(results).splitlines())


def test_the_report_shows_the_tolerances_as_provisional():
    report = render_report(RESULTS)
    assert any("provisional" in line for line in report.splitlines() if "Tolerances" in line)


def test_the_report_shows_a_dipole_with_its_reference_and_citation():
    results = _broken(**{"tiers/c/methods/0/molecules/0/dipole": {
        "reference": 1.85, "computed": 1.9, "deviation": 0.05,
        "reference_source": "CCCBDB dipole", "comment": ""}})
    assert "| water | 1.850 | 1.900 | 0.050 | CCCBDB dipole |" in render_report(
        results).splitlines()


def test_the_report_shows_a_geometry_value_with_its_reference_and_citation():
    results = _broken(**{"tiers/c/methods/0/molecules/0/geometry": [{
        "label": "O1-H2", "kind": "distance", "atoms": [1, 2], "reference": 0.9572,
        "computed": 0.9611, "structure_type": "equilibrium", "reference_source": "CCCBDB geom",
        "deviation": 0.0039}]})
    assert ("| water | O1-H2 (distance) | equilibrium | 0.9572 | 0.9611 | 0.0039 | CCCBDB geom |"
            in render_report(results).splitlines())


def test_the_exit_code_is_3_when_a_section_failed_with_an_error(tmp_path, monkeypatch, capsys):
    results = _broken(**{"tiers/a0/devices_error": "RuntimeError: boom"})
    path = tmp_path / "results.json"
    path.write_text(json.dumps(results), encoding="utf-8")
    assert cli.main(["report", "--results", str(path), "--evidence", str(tmp_path)]) == 3
    assert (tmp_path / "2026-11-25-validation-smoke" / "report.md").is_file()
    assert "failed with an error" in capsys.readouterr().err


def test_a_finding_outside_tolerance_does_not_change_the_exit_code(tmp_path):
    results = _broken(**{"tiers/gmtkn/plans/0/subsets/0/a1/passed": False,
                         "tiers/a0/devices/0/passed": False,
                         "tiers/c/methods/0/not_minimum": ["ethane"]})
    path = tmp_path / "results.json"
    path.write_text(json.dumps(results), encoding="utf-8")
    assert cli.main(["report", "--results", str(path), "--evidence", str(tmp_path)]) == 0


def test_the_run_section_shows_the_compute_window_the_job_time_and_every_session():
    results = _broken(**{
        "compute": {"started_at": "2026-11-24T20:00:00+00:00",
                    "finished_at": "2026-11-24T20:25:00+00:00", "job_seconds": 1800.0,
                    "jobs": 2},
        "sessions": [{"started_at": "2026-11-24T20:00:00+00:00",
                      "finished_at": "2026-11-24T20:26:00+00:00", "jobs_run": 2,
                      "jobs_reused": 0},
                     {"started_at": "2026-11-24T22:58:00+00:00",
                      "finished_at": "2026-11-24T22:58:01+00:00", "jobs_run": 0,
                      "jobs_reused": 2}]})
    lines = render_report(results).splitlines()
    assert ("- Compute window, from the jobs' own times: 2026-11-24T20:00:00+00:00 to "
            "2026-11-24T20:25:00+00:00.") in lines
    assert "- Total job time: 1800 s across 2 jobs." in lines
    assert ("  - 2026-11-24T20:00:00+00:00 to 2026-11-24T20:26:00+00:00: 2 jobs run, "
            "0 reused.") in lines
    assert ("  - 2026-11-24T22:58:00+00:00 to 2026-11-24T22:58:01+00:00: 0 jobs run, "
            "2 reused.") in lines


def test_the_a1_tolerance_line_says_provisional():
    from qchem_workbench.validation.tier_gmtkn import TOLERANCE_SOURCE as A1_SOURCE

    lines = render_report(_broken(**{"tiers/gmtkn/tolerance_source": A1_SOURCE})).splitlines()
    assert any("provisional" in line for line in lines if "per reaction" in line)


def test_a_sliced_a1_subset_is_listed_in_the_summary_with_its_cause_and_note():
    results = _broken(**{
        "tiers/gmtkn/plans/0/subsets/0/incomplete_because": ["sliced"],
        "tiers/gmtkn/plans/0/subsets/0/a1/note": "The subset is incomplete, so its MAD is not "
                                                 "compared."})
    lines = render_report(results).splitlines()
    assert ("- Tier A1/B r2scan-3c/own basis, ACONF: incomplete (sliced): The subset is "
            "incomplete, so its MAD is not compared.") in lines


def test_a_device_row_problem_is_listed_in_the_summary_and_the_exit_code_is_3(tmp_path):
    results = _broken(**{"tiers/a0/devices/0/problem": "the gpu result has no vibrations"})
    lines = render_report(results).splitlines()
    assert ("- Tier A0 CPU against GPU water b3lyp-d3bj freq: the gpu result has no vibrations"
            in lines)
    path = tmp_path / "results.json"
    path.write_text(json.dumps(results), encoding="utf-8")
    assert cli.main(["report", "--results", str(path), "--evidence", str(tmp_path)]) == 3


def test_the_run_command_exits_3_when_a_section_failed_with_an_error(monkeypatch, tmp_path):
    class Engine:
        def __init__(self, image):
            pass

        def image_reference(self):
            return type("Reference", (), {"digest": "sha256:" + "a" * 64})()

    failed = _broken(**{"tiers/a0/devices_error": "RuntimeError: boom"})
    monkeypatch.setattr("qchem_workbench.executors.local.LocalDockerExecutor", Engine)
    monkeypatch.setattr(cli, "run_profile", lambda *args, **kwargs: failed)
    assert cli.main(["run", "--profile", "smoke", "--runs", str(tmp_path)]) == 3
    assert (tmp_path / "results-smoke.json").is_file()


def test_the_run_command_exits_0_when_no_section_failed(monkeypatch, tmp_path):
    class Engine:
        def __init__(self, image):
            pass

        def image_reference(self):
            return type("Reference", (), {"digest": "sha256:" + "a" * 64})()

    monkeypatch.setattr("qchem_workbench.executors.local.LocalDockerExecutor", Engine)
    monkeypatch.setattr(cli, "run_profile", lambda *args, **kwargs: RESULTS)
    assert cli.main(["run", "--profile", "smoke", "--runs", str(tmp_path)]) == 0


def test_a_bug_that_raises_a_bare_value_error_exits_1(monkeypatch, tmp_path, capsys):
    path = tmp_path / "results.json"
    path.write_text(json.dumps(RESULTS), encoding="utf-8")

    def bug(results, evidence):
        raise ValueError("a bug")

    monkeypatch.setattr(cli, "write_report", bug)
    assert cli.main(["report", "--results", str(path)]) == 1
    assert "internal error" in capsys.readouterr().err


def test_a_results_file_that_is_not_a_validation_document_exits_2(tmp_path):
    path = tmp_path / "results.json"
    path.write_text('{"schema": "other"}', encoding="utf-8")
    assert cli.main(["report", "--results", str(path), "--evidence", str(tmp_path)]) == 2
    assert cli.main(["report", "--results", str(tmp_path / "absent.json")]) == 2


def test_scale_factors_are_not_written_from_a_smoke_run(tmp_path, monkeypatch, capsys):
    path = tmp_path / "results.json"
    path.write_text(json.dumps(RESULTS), encoding="utf-8")
    factors = tmp_path / "factors.json"
    monkeypatch.setattr(cli, "SCALE_FACTORS_FILE", factors)
    code = cli.main(["report", "--results", str(path), "--evidence", str(tmp_path),
                     "--scale-factors"])
    assert code == 2 and not factors.exists()
    assert "workstation or full" in capsys.readouterr().err
    assert (tmp_path / "2026-11-25-validation-smoke" / "report.md").is_file()


def test_scale_factors_are_not_written_when_a_section_failed_with_an_error(tmp_path, monkeypatch,
                                                                         capsys):
    results = _broken(profile="full", **{"tiers/a0/devices_error": "RuntimeError: boom"})
    path = tmp_path / "results.json"
    path.write_text(json.dumps(results), encoding="utf-8")
    factors = tmp_path / "factors.json"
    monkeypatch.setattr(cli, "SCALE_FACTORS_FILE", factors)
    code = cli.main(["report", "--results", str(path), "--evidence", str(tmp_path),
                     "--scale-factors"])
    assert code == 3 and not factors.exists()
    assert "not writing the scale factors" in capsys.readouterr().err


def _factor_file(tmp_path):
    path = tmp_path / "factors.json"
    path.write_text(json.dumps(scale_factor_document(RESULTS, "docs/x/report.md")),
                    encoding="utf-8")
    return path


def test_the_check_returns_the_factor_with_its_provisional_flag_when_image_and_method_match(
        tmp_path):
    factor = check_scale_factor("b3lyp-d3bj", "def2-tzvp", "sha256:" + "a" * 64,
                                _factor_file(tmp_path))
    assert factor.factor == 0.955087346194744 and factor.provisional is True
    assert factor.image_digest == "sha256:" + "a" * 64 and factor.profile == "smoke"
    assert factor.workbench_version == "0.1.0"


def test_the_check_refuses_a_factor_fitted_on_another_image(tmp_path):
    with pytest.raises(ScaleFactorError, match="fitted on image sha256:a+, not sha256:b+"):
        check_scale_factor("b3lyp-d3bj", "def2-tzvp", "sha256:" + "b" * 64,
                           _factor_file(tmp_path))


def test_the_check_refuses_a_method_with_no_fitted_factor(tmp_path):
    with pytest.raises(ScaleFactorError, match="no fitted factor for hf/def2-tzvp"):
        check_scale_factor("hf", "def2-tzvp", "sha256:" + "a" * 64, _factor_file(tmp_path))


def test_the_check_refuses_a_missing_file(tmp_path):
    with pytest.raises(ScaleFactorError, match="no scale factor file"):
        check_scale_factor("hf", "def2-tzvp", "sha256:" + "a" * 64, tmp_path / "absent.json")


@pytest.mark.parametrize("text", ["{not json", '{"schema": "qcw.frequency-scale-factors.v1"}'])
def test_a_malformed_scale_factor_file_is_refused_with_its_path(tmp_path, text):
    path = tmp_path / "factors.json"
    path.write_text(text, encoding="utf-8")
    with pytest.raises(ScaleFactorError, match="factors.json"):
        load_scale_factors(path)


def test_the_run_command_exits_2_and_writes_no_results_when_a_job_cannot_run(
        monkeypatch, tmp_path, capsys):
    from qchem_workbench.validation.jobs import JobRunError

    class DockerThere:
        def __init__(self, image):
            pass

        def image_reference(self):
            from qchem_workbench.executors.stub import StubExecutor
            return StubExecutor().image_reference()

    def stops(*args, **kwargs):
        raise JobRunError("the job ran on another image than the pinned one")

    monkeypatch.setattr("qchem_workbench.executors.local.LocalDockerExecutor", DockerThere)
    monkeypatch.setattr(cli.ServiceSession, "start", lambda self: None)
    monkeypatch.setattr(cli.ServiceSession, "stop", lambda self: None)
    monkeypatch.setattr(cli, "run_profile", stops)
    assert cli.main(["run", "--profile", "smoke", "--runs", str(tmp_path)]) == 2
    assert "another image than the pinned one" in capsys.readouterr().err
    assert not list(tmp_path.glob("results-*.json"))


def test_the_report_lists_the_compute_target_and_every_gpu():
    results = _broken(**{"environment/gpus": [
        {"name": "NVIDIA GeForce RTX 3070", "compute_capability": "8.6", "mode": "synchronous"},
        {"name": "NVIDIA A100", "compute_capability": "8.0", "mode": "normal"}]})
    lines = render_report(results).splitlines()
    assert "- Compute target: local." in lines
    assert ("- GPU: NVIDIA GeForce RTX 3070 (compute capability 8.6), launch mode synchronous."
            in lines)
    assert "- GPU: NVIDIA A100 (compute capability 8.0), launch mode normal." in lines


def test_results_from_a_cluster_target_are_no_error_and_the_report_names_the_targets():
    results = _broken(**{"environment/target": "cluster1, local"})
    errors, _ = report_problems(results)
    assert not any("cluster1" in e for e in errors)
    report = render_report(results)
    assert "- Compute target: cluster1, local." in report.splitlines()
    assert ("Every workbench value below was computed through the workbench service on the "
            "compute targets cluster1, local in the pinned engine image, as each job's "
            "provenance records.") in report


def test_results_that_do_not_record_a_target_make_no_claim_about_how_they_were_computed():
    results = _broken()
    del results["environment"]["target"]
    report = render_report(results)
    assert "- Compute target: not recorded in these results." in report.splitlines()
    assert "do not record the compute target" in report
    assert "its local executor in the pinned engine image" not in report


def test_the_run_command_hands_parallel_to_the_service_session_and_the_suite(monkeypatch,
                                                                             tmp_path):
    from qchem_workbench.executors.stub import StubExecutor

    class DockerThere:
        def __init__(self, image):
            pass

        def image_reference(self):
            return StubExecutor().image_reference()

    seen = []

    def stop(profile, fetcher, runner, tiers, parallel=1, uv_vis_device=None):
        seen.append(parallel)
        return {"profile": "smoke", "tiers": {}}

    monkeypatch.setattr("qchem_workbench.executors.local.LocalDockerExecutor", DockerThere)
    monkeypatch.setattr(cli.ServiceSession, "start", lambda self: seen.append(self.parallel))
    monkeypatch.setattr(cli.ServiceSession, "stop", lambda self: None)
    monkeypatch.setattr(cli, "run_profile", stop)
    monkeypatch.setattr(cli, "write_results", lambda results, runs: tmp_path / "r.json")
    base = ["run", "--profile", "smoke", "--runs", str(tmp_path)]
    assert cli.main(base) == 0 and cli.main([*base, "--parallel", "3"]) == 0
    assert seen == [1, 1, 3, 3]


def test_the_run_command_passes_retry_failed_to_the_runner(monkeypatch, tmp_path):
    from qchem_workbench.executors.stub import StubExecutor

    class DockerThere:
        def __init__(self, image):
            pass

        def image_reference(self):
            return StubExecutor().image_reference()

    seen = []

    def stop(profile, fetcher, runner, tiers, parallel=1, uv_vis_device=None):
        seen.append(runner.retry_failed)
        return {"profile": "smoke", "tiers": {}}

    monkeypatch.setattr("qchem_workbench.executors.local.LocalDockerExecutor", DockerThere)
    monkeypatch.setattr(cli.ServiceSession, "start", lambda self: None)
    monkeypatch.setattr(cli.ServiceSession, "stop", lambda self: None)
    monkeypatch.setattr(cli, "run_profile", stop)
    monkeypatch.setattr(cli, "write_results", lambda results, runs: tmp_path / "r.json")
    base = ["run", "--profile", "smoke", "--runs", str(tmp_path)]
    assert cli.main(base) == 0 and cli.main([*base, "--retry-failed"]) == 0
    assert cli.main([*base, "--retry-failed", "scheduler_time_limit,scheduler_out_of_memory"]) == 0
    assert seen == [False, True, frozenset({"scheduler_time_limit", "scheduler_out_of_memory"})]


def test_the_run_command_hands_target_and_devices_to_the_service_session_and_the_runner(
        monkeypatch, tmp_path):
    from qchem_workbench.executors.stub import StubExecutor

    class DockerThere:
        def __init__(self, image):
            pass

        def image_reference(self):
            return StubExecutor().image_reference()

    seen = []

    def stop(profile, fetcher, runner, tiers, parallel=1, uv_vis_device=None):
        seen.append((runner.target, runner.devices, parallel))
        return {"profile": "smoke", "tiers": {}}

    monkeypatch.setattr("qchem_workbench.executors.local.LocalDockerExecutor", DockerThere)
    monkeypatch.setattr(cli.ServiceSession, "start", lambda self: seen.append(self.target))
    monkeypatch.setattr(cli.ServiceSession, "stop", lambda self: None)
    monkeypatch.setattr(cli, "run_profile", stop)
    monkeypatch.setattr(cli, "write_results", lambda results, runs: tmp_path / "r.json")
    base = ["run", "--profile", "smoke", "--runs", str(tmp_path)]
    assert cli.main(base) == 0
    assert cli.main([*base, "--target", "cluster", "--devices", "cpu", "--parallel", "40"]) == 0
    assert seen == ["local", ("local", None, 1),
                    "cluster", ("cluster", frozenset({"cpu"}), 40)]


def test_the_run_command_hands_uv_vis_device_to_the_suite(monkeypatch, tmp_path):
    from qchem_workbench.executors.stub import StubExecutor

    class DockerThere:
        def __init__(self, image):
            pass

        def image_reference(self):
            return StubExecutor().image_reference()

    seen = []

    def stop(profile, fetcher, runner, tiers, parallel=1, uv_vis_device=None):
        seen.append(uv_vis_device)
        return {"profile": "smoke", "tiers": {}}

    monkeypatch.setattr("qchem_workbench.executors.local.LocalDockerExecutor", DockerThere)
    monkeypatch.setattr(cli.ServiceSession, "start", lambda self: None)
    monkeypatch.setattr(cli.ServiceSession, "stop", lambda self: None)
    monkeypatch.setattr(cli, "run_profile", stop)
    monkeypatch.setattr(cli, "write_results", lambda results, runs: tmp_path / "r.json")
    base = ["run", "--profile", "smoke", "--runs", str(tmp_path)]
    assert cli.main(base) == 0 and cli.main([*base, "--uv-vis-device", "cpu"]) == 0
    assert seen == [None, "cpu"]


def test_parallel_above_16_without_a_target_is_an_input_error(monkeypatch, tmp_path):
    assert cli.main(["run", "--profile", "smoke", "--runs", str(tmp_path),
                     "--parallel", "17"]) == 2


def test_devices_names_only_cpu_and_gpu():
    with pytest.raises(SystemExit):
        cli.main(["run", "--profile", "smoke", "--devices", "tpu"])


def test_uv_vis_b_only_restricts_the_workstation_profile_to_tier_b_for_the_named_molecules():
    args = cli.argparse.Namespace(profile="workstation", uv_vis_b_only=("formaldehyde", "pyridine"))
    profile = cli._selected_profile(args)
    assert profile.name == "workstation-b-only"
    assert profile.uv_vis_b == ("formaldehyde", "pyridine")
    assert profile.uv_vis_b_methods is None and profile.uv_vis_b_bases is None
    assert profile.uv_vis_a0_molecules == () and profile.uv_vis_a1_cases == ()
    assert profile.uv_vis_c == ()


def test_uv_vis_a_only_leaves_out_tiers_b_and_c_and_keeps_the_a_tiers_of_the_workstation_profile():
    args = cli.argparse.Namespace(profile="workstation", uv_vis_b_only=None, uv_vis_a_only=True)
    profile = cli._selected_profile(args)
    assert profile.name == "workstation-a-only"
    assert profile.uv_vis_b == () and profile.uv_vis_c == ()
    assert profile.uv_vis_a0_molecules is None and profile.uv_vis_a1_cases is None
    assert profile.pilot is False


def test_uv_vis_tiers_keeps_only_the_named_uv_vis_tiers_under_a_name_that_lists_them():
    args = cli.argparse.Namespace(profile="workstation", uv_vis_b_only=None,
                                  uv_vis_tiers=("a1", "b"), uv_vis_c_molecules=None)
    profile = cli._selected_profile(args)
    assert profile.name == "workstation-a1-b"
    assert profile.uv_vis_a0_molecules == () and profile.uv_vis_c == ()
    assert profile.uv_vis_a1_cases is None and profile.uv_vis_b is None
    assert profile.pilot is False


def test_uv_vis_c_molecules_restricts_tier_c_to_the_named_molecules():
    args = cli.argparse.Namespace(profile="workstation", uv_vis_b_only=None,
                                  uv_vis_tiers=("c",), uv_vis_c_molecules=("co_h", "ab_h"))
    profile = cli._selected_profile(args)
    assert profile.name == "workstation-c-subset"
    assert profile.uv_vis_c == ("co_h", "ab_h")
    assert profile.uv_vis_b == () and profile.uv_vis_a1_cases == ()


def test_uv_vis_tiers_names_only_known_tiers():
    assert cli._uv_vis_tiers("a1, b") == ("a1", "b")
    with pytest.raises(cli.argparse.ArgumentTypeError):
        cli._uv_vis_tiers("a1,z")


def test_without_uv_vis_b_only_the_named_profile_is_used_unchanged():
    from qchem_workbench.validation.profiles import PROFILES
    args = cli.argparse.Namespace(profile="smoke", uv_vis_b_only=None)
    assert cli._selected_profile(args) is PROFILES["smoke"]


def test_uv_vis_b_only_accepts_a_comma_separated_list_and_rejects_an_empty_one():
    assert cli._molecule_ids("formaldehyde, pyridine") == ("formaldehyde", "pyridine")
    with pytest.raises(cli.argparse.ArgumentTypeError):
        cli._molecule_ids(" , ")
