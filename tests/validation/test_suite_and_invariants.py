import subprocess
import sys
from pathlib import Path

import pytest

from qchem_workbench.core.calculation import Task
from qchem_workbench.validation.fetch import ChecksumMismatch, Fetcher
from qchem_workbench.validation.jobs import JobRunError, JobSpec, QcwRunner
from qchem_workbench.validation.profiles import PROFILES, Profile
from qchem_workbench.validation.sources import load_sources
from qchem_workbench.validation.suite import RESULTS_SCHEMA, run_profile
from qchem_workbench.validation.tier_a0 import TOLERANCE_SOURCE as A0_SOURCE
from qchem_workbench.validation.tier_c import load_published_factors
from qchem_workbench.validation.tier_gmtkn import TOLERANCE_SOURCE as A1_SOURCE

REPO = Path(__file__).parents[2]


class TextFetcher:
    def __init__(self, tmp_path, texts):
        self.tmp_path, self.texts = tmp_path, texts

    def file(self, source):
        path = self.tmp_path / source.key.replace("/", "_")
        path.write_text(self.texts[source.key], encoding="utf-8")
        return path


def test_run_profile_collects_the_requested_tiers_into_one_document(tmp_path, make_result,
                                                                    fake_runner):
    profile = Profile("test", ("water",), ("hf",), ("scf1",), (), (), ())
    fetcher = TextFetcher(tmp_path, {"psi4/scf1/input.dat":
                                     "nucenergy = 2.6458860533\nrefenergy = -25.1035468956\n"})

    def answer(spec):
        calc = dict(spec.calculation)
        if calc["task"] == "freq":
            return make_result(-76.0, method="hf", task=Task.FREQ, device=calc["device"],
                               frequencies=[1600.0, 3800.0, 3900.0])
        return make_result(-25.1035468956, method="hf", nuclear=2.6458860546)

    runner = fake_runner(answer)
    runner.image_digest, runner.environment = "sha256:" + "a" * 64, {}
    results = run_profile(profile, fetcher, runner, ("a0",))
    assert results["schema"] == RESULTS_SCHEMA == "qcw.validation.v1"
    assert set(results["tiers"]) == {"a0"}
    assert results["tiers"]["a0"]["psi4"][0]["passed"] is True
    assert results["tiers"]["a0"]["devices"][0]["passed"] is True


def test_a_profile_that_names_an_unknown_molecule_is_rejected(tmp_path, fake_runner):
    profile = Profile("test", ("unobtainium",), ("hf",), (), (), (), ())
    runner = fake_runner(lambda spec: None)
    runner.image_digest, runner.environment = "sha256:" + "a" * 64, {}
    with pytest.raises(ValueError, match="unknown A0 molecules"):
        run_profile(profile, TextFetcher(tmp_path, {}), runner, ("a0",))


def test_every_profile_names_only_known_methods_and_subsets():
    sources = load_sources()
    for profile in PROFILES.values():
        for plan in profile.gmtkn:
            for subset in plan.subsets:
                assert f"gmtkn55/{subset}.tar" in sources
                if plan.published_page:
                    assert f"gmtkn55/results/{subset}/{plan.published_page}.html" in sources


# Invariants: one test per guarantee, named in plain English.

def test_every_reference_file_is_checked_against_its_recorded_sha256_before_use(tmp_path):
    source = load_sources()["psi4/scf1/input.dat"]
    (tmp_path / "psi4" / "scf1").mkdir(parents=True)
    (tmp_path / "psi4" / "scf1" / "input.dat").write_text("edited", encoding="utf-8")
    with pytest.raises(ChecksumMismatch):
        Fetcher(tmp_path, get=lambda url: b"").file(source)


def test_downloaded_reference_data_and_validation_runs_are_never_committed():
    ignored = (REPO / ".gitignore").read_text(encoding="utf-8").splitlines()
    assert "validation-cache/" in ignored and "validation-runs/" in ignored


def test_every_validation_job_runs_through_qcw_run(tmp_path, water):
    calls = []

    def command(args):
        calls.append(args)
        if args[3:5] == ["jobs", "list"]:  # the service has no job of an earlier session
            return subprocess.CompletedProcess(args, 0, stdout='{"jobs": []}', stderr="")
        raise RuntimeError("stop after recording the command")

    runner = QcwRunner(tmp_path, "qcw-engine:test", "sha256:" + "a" * 64, command=command,
                       log=lambda m: None)
    with pytest.raises(RuntimeError):
        runner.run(JobSpec.make("a0", "water hf cpu", water, task="freq", method="hf",
                                device="cpu"))
    assert calls[-1][:4] == [sys.executable, "-m", "qchem_workbench.cli.main", "run"]
    assert "--image" not in calls[-1]


def test_every_published_scale_factor_names_its_source():
    for factor in load_published_factors():
        assert "https://" in factor["source"]


def test_every_validation_tolerance_names_the_spec_section_it_comes_from():
    assert A0_SOURCE.startswith("Spec section 6, tier A0")
    assert A1_SOURCE.startswith("Spec section 6, tier A1")


# Failure handling in the suite.

def _digest_runner(fake_runner, answer):
    runner = fake_runner(answer)
    runner.image_digest, runner.environment = "sha256:" + "a" * 64, {}
    return runner


def test_a_tier_that_cannot_run_becomes_a_failed_section_and_the_other_tiers_still_run(
        tmp_path, make_result, fake_runner, monkeypatch):
    from qchem_workbench.validation import suite

    def broken(*args, **kwargs):
        raise ValueError("CCCBDB lists 4 atoms, which give 6 modes, but the transcription has 5")

    monkeypatch.setattr(suite, "load_cccbdb", broken)
    profile = Profile("test", ("water",), ("hf",), ("scf1",), (), ("water",), ("hf",))
    fetcher = TextFetcher(tmp_path, {"psi4/scf1/input.dat":
                                     "nucenergy = 2.6458860533\nrefenergy = -25.1035468956\n"})
    runner = _digest_runner(fake_runner, lambda spec: make_result(-25.1035468956, method="hf"))
    results = suite.run_profile(profile, fetcher, runner, ("a0", "c"))
    assert results["tiers"]["c"]["failed"] is True
    assert "ValueError" in results["tiers"]["c"]["error"] and "6 modes" in \
        results["tiers"]["c"]["error"]
    assert "psi4" in results["tiers"]["a0"]


def test_a_changed_or_unavailable_reference_file_stops_the_run_instead_of_being_recorded(
        tmp_path, fake_runner):
    class Broken:
        def file(self, source):
            raise ChecksumMismatch("psi4/scf1/input.dat changed")

    profile = Profile("test", ("water",), ("hf",), ("scf1",), (), (), ())
    runner = _digest_runner(fake_runner, lambda spec: None)
    with pytest.raises(ChecksumMismatch):
        run_profile(profile, Broken(), runner, ("a0",))


def test_a_job_that_cannot_run_stops_every_tier_instead_of_becoming_a_section_failure(
        tmp_path, fake_runner):
    def cannot_run(spec):
        raise JobRunError("the job ran on the engine image sha256:c, not the pinned image")

    fetcher = TextFetcher(tmp_path, {"psi4/scf1/input.dat":
                                     "nucenergy = 2.6458860533\nrefenergy = -25.1035468956\n"})
    for profile in (Profile("test", ("water",), ("hf",), ("scf1",), (), (), ()),
                    Profile("test", ("water",), ("hf",), (), (), (), ())):
        with pytest.raises(JobRunError, match="not the pinned image"):
            run_profile(profile, fetcher, _digest_runner(fake_runner, cannot_run), ("a0",))


def test_a_failed_job_is_never_counted_as_a_pass(tmp_path, fake_runner):
    profile = Profile("test", ("water",), ("hf",), ("scf1",), (), (), ())
    fetcher = TextFetcher(tmp_path, {"psi4/scf1/input.dat":
                                     "nucenergy = 2.6458860533\nrefenergy = -25.1035468956\n"})
    runner = _digest_runner(fake_runner, lambda spec: None)
    a0 = run_profile(profile, fetcher, runner, ("a0",))["tiers"]["a0"]
    rows = a0["psi4"] + a0["devices"]
    assert rows and all(row["passed"] is False and "failed" in row["problem"] for row in rows)


def test_a_validation_run_never_reuses_a_result_from_a_different_image_digest_or_version(
        monkeypatch, water):
    from qchem_workbench.validation import jobs

    spec = JobSpec.make("a0", "water hf cpu", water, task="freq", method="hf", device="cpu")
    first = spec.key("sha256:" + "a" * 64)
    assert spec.key("sha256:" + "b" * 64) != first
    monkeypatch.setattr(jobs, "__version__", "999.0.0")
    assert spec.key("sha256:" + "a" * 64) != first


def test_no_tolerance_in_the_suite_differs_from_the_specs_value():
    from qchem_workbench.validation.tier_a0 import TOLERANCES
    from qchem_workbench.validation.tier_gmtkn import (
        A1_MAD_TOLERANCE_KCAL,
        A1_REACTION_TOLERANCE_KCAL,
    )

    assert TOLERANCES == {"energy_hartree": 1e-6, "gradient_hartree_per_bohr": 1e-5,
                          "frequency_cm1": 0.5, "psi4_nuclear_repulsion_hartree": 1e-8,
                          "psi4_hf_energy_hartree": 1e-6, "psi4_dft_energy_hartree": 5e-5}
    assert (A1_REACTION_TOLERANCE_KCAL, A1_MAD_TOLERANCE_KCAL) == (0.10, 0.02)


def _sessions_runner(fake_runner, make_result):
    from datetime import UTC, datetime

    runner = _digest_runner(fake_runner, lambda spec: make_result(-25.1035468956, method="hf"))
    def at(hour, minute):
        return datetime(2026, 11, 24, hour, minute, tzinfo=UTC)

    runner.job_times = {"a": (at(20, 0), at(20, 10)), "b": (at(20, 5), at(20, 25))}
    runner.jobs_run, runner.jobs_reused = 0, 2
    return runner


def test_the_compute_window_and_job_time_come_from_the_jobs_own_times(
        tmp_path, make_result, fake_runner):
    profile = Profile("test", ("water",), ("hf",), ("scf1",), (), ("water",), ("hf",))
    fetcher = TextFetcher(tmp_path, {"psi4/scf1/input.dat":
                                     "nucenergy = 2.6458860533\nrefenergy = -25.1035468956\n"})
    results = run_profile(profile, fetcher, _sessions_runner(fake_runner, make_result), ("a0",))
    assert results["compute"] == {
        "started_at": "2026-11-24T20:00:00+00:00", "finished_at": "2026-11-24T20:25:00+00:00",
        "job_seconds": 1800.0, "wall_seconds": 1500.0, "jobs": 2,
        "per_job": [{"job": "b", "key": "b", "started_at": "2026-11-24T20:05:00+00:00",
                     "seconds": 1200.0},
                    {"job": "a", "key": "a", "started_at": "2026-11-24T20:00:00+00:00",
                     "seconds": 600.0}]}
    assert [(s["jobs_run"], s["jobs_reused"]) for s in results["sessions"]] == [(0, 2)]
    assert results["sessions"][0]["started_at"] == results["started_at"]


def test_write_results_keeps_every_earlier_session(tmp_path):
    import json

    from qchem_workbench.validation.suite import write_results

    def document(start, ran, reused):
        return {"profile": "smoke", "schema": RESULTS_SCHEMA, "started_at": start,
                "finished_at": start, "sessions": [{
                    "started_at": start, "finished_at": start, "jobs_run": ran,
                    "jobs_reused": reused}]}

    write_results(document("2026-11-24T22:00:00+00:00", 22, 0), tmp_path)
    second = document("2026-11-24T22:58:00+00:00", 0, 22)
    path = write_results(second, tmp_path)
    saved = json.loads(path.read_text(encoding="utf-8"))
    assert [(s["jobs_run"], s["jobs_reused"]) for s in saved["sessions"]] == [(22, 0), (0, 22)]
    assert saved["started_at"] == "2026-11-24T22:00:00+00:00"
    assert second["sessions"] == saved["sessions"]


def test_write_results_saves_one_json_document_named_for_the_profile(tmp_path):
    import json

    from qchem_workbench.validation.suite import write_results

    path = write_results({"profile": "smoke", "schema": RESULTS_SCHEMA}, tmp_path / "runs")
    assert path.name == "results-smoke.json"
    assert json.loads(path.read_text(encoding="utf-8"))["schema"] == RESULTS_SCHEMA


def test_a_gmtkn_plan_that_cannot_run_is_reported_with_its_reason_and_the_next_plan_runs(
        tmp_path, fake_runner, monkeypatch):
    from qchem_workbench.validation import suite
    from qchem_workbench.validation.profiles import GmtknPlan

    monkeypatch.setattr(suite, "load_subsets", lambda *args, **kwargs: {})

    def run_plan(run, plan, subsets):
        if plan.method == "hf":
            raise KeyError("ACONF")
        return {"method": plan.method, "subsets": []}

    monkeypatch.setattr(suite, "run_plan", run_plan)
    plans = (GmtknPlan("hf", "def2-tzvp", ("ACONF",)), GmtknPlan("r2scan-3c", None, ("ACONF",)))
    profile = Profile("test", (), (), (), plans, (), ())
    runner = _digest_runner(fake_runner, lambda spec: None)
    sections = suite.run_profile(profile, TextFetcher(tmp_path, {}), runner,
                                 ("gmtkn",))["tiers"]["gmtkn"]["plans"]
    assert sections[0]["run_failed"] is True and "KeyError" in sections[0]["error"]
    assert sections[1] == {"method": "r2scan-3c", "subsets": []}
