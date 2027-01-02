"""The second-order solver after an SCF that did not converge (runner/scf_fallback.py), on a fake
SCF object whose solutions, their energies and their stability each test lists."""

import json
from datetime import UTC, datetime

import numpy as np
import pytest

from qchem_workbench.api.summary import result_summary
from qchem_workbench.core.bundle import OUTPUT_DIR, RESULT_FILE, EngineImage, JobBundle
from qchem_workbench.core.calculation import CalculationRequest, resolve
from qchem_workbench.core.molecule import Molecule
from qchem_workbench.core.result import Orbitals, Result, ScfAttempt, ScfFallback, read_result
from qchem_workbench.runner import engine, run
from qchem_workbench.runner.errors import CalculationFailed
from qchem_workbench.runner.scf_fallback import second_order_scf

DIGEST = "sha256:" + "d" * 64


class FakeScf:
    """An SCF object whose first solver stops at ``last`` hartree without converging. ``runs``
    maps where a Newton run starts ("guess", "last", or the orbitals of a followed instability)
    to (converged, energy, name of the solution). ``unstable`` maps an unstable solution to the
    orbitals along its instability; ``unchecked`` names solutions whose check does not finish."""

    init_guess = "minao"

    def __init__(self, runs, unstable=(), unchecked=(), last=-5.0, external=True, max_cycle=100,
                 converges=False):
        self.runs, self.unstable, self.unchecked = runs, dict(unstable), unchecked
        self.external, self.max_cycle, self.converges = external, max_cycle, converges
        self.mol, self.mo_coeff, self.mo_energy, self.converged = None, None, None, False
        self.mo_occ, self.e_tot = np.array([2.0, 0.0]), last
        self.newton_runs, self.newton_cycles, self.checks = [], [], 0

    def kernel(self):
        self.converged, self.mo_coeff = self.converges, "unconverged orbitals"
        return self.e_tot

    def get_init_guess(self, mol, key):
        return "guess"

    def make_rdm1(self):
        return "last"

    def newton(self):
        return FakeNewton(self)

    def stability(self, internal=True, external=False, return_status=False, **options):
        self.checks += 1
        if self.mo_coeff in self.unchecked:
            raise RuntimeError("the Davidson solver doesn't converge")
        rotated = self.unstable.get(self.mo_coeff)
        return rotated, None, rotated is None, self.external


class FakeNewton:
    def __init__(self, mf):
        self.mf, self.max_cycle = mf, mf.max_cycle
        self.mo_coeff, self.mo_occ, self.mo_energy = mf.mo_coeff, mf.mo_occ, None

    def kernel(self, mo_coeff=None, mo_occ=None, dm0=None):
        # As GPU4PySCF 1.9.2: orbitals the solver still holds win over dm0.
        start = mo_coeff or self.mo_coeff or dm0
        self.mf.newton_runs.append(start)
        self.mf.newton_cycles.append(self.max_cycle)
        self.converged, energy, self.mo_coeff = self.mf.runs[start]
        self.mo_occ, self.mo_energy = np.array([2.0, 0.0]), np.array([-0.5, 0.1])
        return energy


NOT_CONVERGED = CalculationFailed("scf_not_converged", "The SCF did not converge in 100 cycles.")


def solve(mf):
    """(energy or the failure, the last record)"""
    mf.kernel()
    records = []
    try:
        outcome = second_order_scf(mf, "gpu", NOT_CONVERGED, records.append)
    except CalculationFailed as exc:
        outcome = exc
    return outcome, records[-1]


def test_the_lower_of_two_stable_solutions_is_accepted_and_both_are_recorded():
    mf = FakeScf({"guess": (True, -10.0, "ground"), "last": (True, -9.97, "excited")})
    energy, record = solve(mf)
    assert energy == -10.0
    assert [(a.start, a.energy_hartree, a.stable) for a in record.attempts] == [
        ("fresh_guess", -10.0, True), ("unconverged_density", -9.97, True)]
    assert (record.solutions_compared, record.first_solver_cycles) == (2, 100)


def test_the_scf_object_holds_the_accepted_solution_after_a_higher_one_was_found_last():
    mf = FakeScf({"guess": (True, -10.0, "ground"), "last": (True, -9.97, "excited")})
    solve(mf)
    assert (mf.mo_coeff, mf.e_tot, mf.converged) == ("ground", -10.0, True)


def test_an_unstable_solution_is_followed_to_the_lower_stable_one():
    mf = FakeScf({"guess": (True, -9.9, "saddle"), "last": (False, -9.0, "nothing"),
                  "downhill": (True, -10.0, "ground")}, unstable={"saddle": "downhill"})
    energy, record = solve(mf)
    assert energy == -10.0
    assert record.attempts[0].instabilities_followed == 1 and record.attempts[0].stable is True


def test_an_unstable_lowest_solution_fails_even_when_a_higher_stable_one_exists():
    mf = FakeScf({"guess": (True, -10.0, "saddle"), "last": (True, -9.9, "excited"),
                  "downhill": (False, -9.95, "nothing")}, unstable={"saddle": "downhill"})
    failure, record = solve(mf)
    assert failure.reason == "ground_state_unstable"
    assert failure.last_energy_hartree == -10.0
    assert [a.stable for a in record.attempts] == [False, True]


def test_following_stops_when_the_run_returns_to_the_same_energy():
    mf = FakeScf({"guess": (True, -10.0, "saddle"), "last": (False, -9.0, "nothing"),
                  "downhill": (True, -10.0, "saddle")}, unstable={"saddle": "downhill"})
    failure, _ = solve(mf)
    assert failure.reason == "ground_state_unstable"
    assert mf.newton_runs == ["guess", "downhill", "last"]


def test_one_start_follows_at_most_three_instabilities():
    mf = FakeScf({"guess": (True, -9.0, "s0"), "r0": (True, -9.1, "s1"), "r1": (True, -9.2, "s2"),
                  "r2": (True, -9.3, "s3"), "last": (False, -8.0, "nothing")},
                 unstable={"s0": "r0", "s1": "r1", "s2": "r2", "s3": "r3"})
    failure, record = solve(mf)
    assert failure.reason == "ground_state_unstable"
    assert record.attempts[0].instabilities_followed == 3


def test_a_stable_solution_above_an_energy_an_unconverged_run_reached_is_refused():
    mf = FakeScf({"guess": (True, -9.97, "excited"), "last": (False, -9.99, "nothing")})
    failure, _ = solve(mf)
    assert failure.reason == "scf_not_converged" and "-9.99000000" in failure.message


def test_a_stable_solution_above_the_first_solvers_last_energy_is_refused():
    mf = FakeScf({"guess": (True, -9.97, "excited"), "last": (True, -9.97, "excited")}, last=-9.98)
    failure, _ = solve(mf)
    assert failure.reason == "scf_not_converged"


def test_a_solution_whose_stability_check_does_not_finish_is_refused():
    mf = FakeScf({"guess": (True, -10.0, "odd"), "last": (False, -9.0, "nothing")},
                 unchecked=("odd",))
    failure, record = solve(mf)
    assert failure.reason == "scf_not_converged" and "check" in failure.message
    assert record.attempts[0].stable is None


def test_two_runs_that_do_not_converge_fail_as_before_with_the_lowest_energy_reached():
    mf = FakeScf({"guess": (False, -9.5, "a"), "last": (False, -9.7, "b")})
    failure, _ = solve(mf)
    assert (failure.reason, failure.last_energy_hartree) == ("scf_not_converged", -9.7)


def test_each_newton_run_has_at_most_50_iterations_and_never_more_than_the_jobs_limit():
    runs = {"guess": (True, -10.0, "ground"), "last": (True, -10.0, "ground")}
    default, short = FakeScf(runs), FakeScf(runs, max_cycle=7)
    solve(default)
    solve(short)
    assert (default.newton_cycles, short.newton_cycles) == ([50, 50], [7, 7])


def test_an_engine_without_the_newton_solver_gives_the_first_failure():
    class Old:
        newton = NotImplemented

    with pytest.raises(CalculationFailed) as caught:
        second_order_scf(Old(), "gpu", NOT_CONVERGED, lambda record: None)
    assert caught.value is NOT_CONVERGED


# Through the runner -------------------------------------------------------------------------


@pytest.fixture
def run_job(tmp_path, monkeypatch):
    """Runs a job whose SCF object is the given fake and returns its result and its JSON."""
    monkeypatch.setenv(run.IMAGE_REFERENCE_VAR, "img")
    monkeypatch.setenv(run.IMAGE_DIGEST_VAR, DIGEST)
    for name, value in (("ecp_names", lambda *a: {}), ("energy_terms", lambda mf: (0.7, None)),
                        ("scf_properties", lambda mf: ((0.0, 0.0, 0.0), Orbitals(
                            homo_hartree=-0.6, lumo_hartree=0.2)))):
        monkeypatch.setattr(engine, name, value)
    import sys
    import types

    # These modules need SciPy or PySCF, which only the engine has.
    monkeypatch.setitem(sys.modules, "qchem_workbench.runner.frequencies",
                        types.SimpleNamespace(harmonic_analysis_with_ir=None))
    monkeypatch.setitem(sys.modules, "qchem_workbench.runner.optimise",
                        types.SimpleNamespace(optimise=lambda molecule, *a: molecule))
    monkeypatch.setattr("qchem_workbench.runner.scf_fallback._cpu_internal_stability",
                        lambda mf: (mf.stability()[2], mf.stability()[0]))

    def _run(mf, task="single-point"):
        monkeypatch.setattr(engine, "build_scf", lambda *a: mf)
        directory = tmp_path / "job"
        JobBundle(job_id="j1", created_at=datetime.now(UTC),
                  molecule=Molecule.from_xyz("H 0 0 0\nH 0 0 0.74"),
                  calculation=resolve(CalculationRequest(task=task, method="hf", basis="sto-3g",
                                                         device="cpu")),
                  image=EngineImage(reference="img", digest=DIGEST)).write(directory)
        run.run_bundle(directory)
        path = directory / OUTPUT_DIR / RESULT_FILE
        return read_result(path), json.loads(path.read_text(encoding="utf-8"))

    return _run


TWO_SOLUTIONS = {"guess": (True, -10.0, "ground"), "last": (True, -9.97, "excited")}


def test_a_job_whose_first_solver_converges_runs_no_second_solver_and_records_no_new_field(
        run_job):
    mf = FakeScf(TWO_SOLUTIONS, converges=True)
    result, written = run_job(mf)
    assert (result.status, result.energy_hartree) == ("completed", -5.0)
    assert (mf.newton_runs, mf.checks) == ([], 0)
    assert "scf_fallback" not in written


def test_a_job_saved_by_the_second_solver_completes_and_its_record_reads_back(run_job):
    result, written = run_job(FakeScf(TWO_SOLUTIONS))
    assert (result.status, result.energy_hartree, result.scf_converged) == (
        "completed", -10.0, True)
    assert written["scf_fallback"]["solutions_compared"] == 2
    assert result.scf_fallback.unrestricted_stable is True


def test_a_job_with_an_unstable_solution_fails_with_the_reason_and_keeps_the_record(run_job):
    result, _ = run_job(FakeScf({**TWO_SOLUTIONS, "downhill": (False, -9.0, "nothing")},
                                unstable={"ground": "downhill"}))
    assert (result.status, result.failure.reason) == ("failed", "ground_state_unstable")
    assert result.energy_hartree is None and len(result.scf_fallback.attempts) == 2


def test_the_final_scf_of_an_optimisation_still_fails_without_a_second_solver(run_job):
    mf = FakeScf(TWO_SOLUTIONS)
    result, _ = run_job(mf, task="opt")
    assert (result.failure.reason, mf.newton_runs) == ("scf_not_converged", [])


# What the researcher reads --------------------------------------------------------------------


def _with_fallback(result, unrestricted_stable=True):
    block = ScfFallback(first_solver_cycles=100, unrestricted_stable=unrestricted_stable, attempts=(
        ScfAttempt(start="fresh_guess", converged=True, energy_hartree=-76.5, stable=True,
                   instabilities_followed=1),
        ScfAttempt(start="unconverged_density", converged=True, energy_hartree=-76.4, stable=True,
                   instabilities_followed=0)))
    return Result.model_validate({**result.model_dump(), "scf_fallback": block.model_dump()})


def test_the_summary_says_what_the_second_solver_found_and_how_many_solutions_it_compared(
        completed_result):
    [warning] = result_summary(_with_fallback(completed_result))["warnings"]
    assert "did not converge in 100 cycles" in warning
    assert "-76.500000 hartree after following one instability" in warning
    assert "-76.400000 hartree" in warning and "the lowest of the 2 solutions" in warning


def test_the_summary_warns_when_an_unrestricted_solution_is_lower(completed_result):
    warnings = result_summary(_with_fallback(completed_result, False))["warnings"]
    assert "may be a diradical" in warnings[1]


def test_the_methods_paragraph_names_the_second_order_solver(completed_result):
    text = result_summary(_with_fallback(completed_result))["methods_paragraph"]
    assert "second-order (Newton) solver" in text


def test_a_completed_result_without_a_stable_solution_is_refused(completed_result):
    data = _with_fallback(completed_result).model_dump()
    for attempt in data["scf_fallback"]["attempts"]:
        attempt["stable"] = None
    with pytest.raises(ValueError, match="needs a stable solution"):
        Result.model_validate(data)
