"""How the runner records progress: the optimisation-step callback PySCF's geomeTRIC interface
calls, and the progress file and provenance note of run_bundle. The engine suite
(tests/engine/test_engine_progress.py) runs the same code with PySCF."""

import json
from datetime import UTC, datetime
from types import SimpleNamespace

import numpy as np
import pytest

from qchem_workbench.core.bundle import OUTPUT_DIR, RESULT_FILE, EngineImage, JobBundle
from qchem_workbench.core.calculation import CalculationRequest, resolve
from qchem_workbench.core.molecule import Molecule
from qchem_workbench.core.progress import PROGRESS_FILE, ProgressWriter, read_progress_file
from qchem_workbench.core.result import read_result
from qchem_workbench.runner import run
from qchem_workbench.runner.errors import CalculationFailed
from qchem_workbench.runner.optimise import step_callback

DIGEST = "sha256:" + "d" * 64
AT = datetime(2026, 11, 26, 12, 0, 0, tzinfo=UTC)
CALC = resolve(CalculationRequest(task="opt", method="hf", basis="sto-3g", device="cpu"))


def calc_new_locals(cycle, energy, gradients, converged=True) -> dict:
    """The locals() of PySCFEngine.calc_new that PySCF 2.15.1 passes to the callback
    (pyscf/geomopt/geometric_solver.py): self (the engine), energy, gradients, g_scanner."""
    return {"self": SimpleNamespace(cycle=cycle), "energy": energy,
            "gradients": np.asarray(gradients), "g_scanner": SimpleNamespace(converged=converged),
            "coords": np.zeros((len(gradients), 3)), "mol": None, "dirname": "x"}


def test_the_optimisation_callback_records_pyscfs_cycle_energy_and_gradient(tmp_path):
    writer = ProgressWriter(tmp_path / PROGRESS_FILE, clock=lambda: AT)
    callback = step_callback(writer, CALC)
    callback(calc_new_locals(1, -74.96, [[0.0, 0.0, 0.03], [0.0, 0.04, 0.0], [0.0, 0.0, 0.0]]))
    callback(calc_new_locals(2, -74.9659, [[0.0, 0.0, 3e-4], [0.0, 0.0, 0.0], [0.0, 0.0, 0.0]]))
    records, _ = read_progress_file(tmp_path / PROGRESS_FILE, 0)
    assert [(r.step, r.energy_hartree) for r in records] == [(1, -74.96), (2, -74.9659)]
    assert records[0].max_gradient_hartree_per_bohr == pytest.approx(0.04, rel=1e-12)
    assert records[1].energy_change_hartree == pytest.approx(-0.0059, abs=1e-12)
    assert records[1].thresholds.max_gradient_hartree_per_bohr == 4.5e-4


def test_a_step_whose_scf_did_not_converge_is_not_recorded(tmp_path):
    writer = ProgressWriter(tmp_path / PROGRESS_FILE, clock=lambda: AT)
    step_callback(writer, CALC)(calc_new_locals(1, -74.9, [[0.0, 0.0, 0.1]], converged=False))
    assert read_progress_file(tmp_path / PROGRESS_FILE, 0) == ([], 0)


def test_the_optimisation_callback_given_locals_it_cannot_read_logs_once_and_never_raises(
        tmp_path, capsys):
    writer = ProgressWriter(tmp_path / PROGRESS_FILE, clock=lambda: AT)
    callback = step_callback(writer, CALC)
    callback({"energy": -74.9})  # no engine, no gradients
    callback({"energy": -74.9})
    assert capsys.readouterr().err.count("progress could not be recorded") == 1
    assert writer.written == 0


@pytest.fixture
def bundle_dir(tmp_path, monkeypatch):
    monkeypatch.setenv(run.IMAGE_REFERENCE_VAR, "img")
    monkeypatch.setenv(run.IMAGE_DIGEST_VAR, DIGEST)
    directory = tmp_path / "job"
    JobBundle(job_id="j1", created_at=datetime.now(UTC),
              molecule=Molecule.from_xyz("H 0 0 0\nH 0 0 0.74"),
              calculation=resolve(CalculationRequest(task="single-point", method="hf",
                                                     basis="sto-3g", device="cpu")),
              image=EngineImage(reference="img", digest=DIGEST)).write(directory)
    return directory


def _fake_execute(bundle, device, fields, progress):
    progress.stage("scf")
    fields["energy_hartree"] = -1.117
    fields["scf_converged"] = True


def test_run_bundle_writes_the_progress_file(bundle_dir, monkeypatch):
    monkeypatch.setattr(run, "_execute", _fake_execute)
    assert run.run_bundle(bundle_dir) == 0
    out = bundle_dir / OUTPUT_DIR
    [record] = [json.loads(line) for line in (out / PROGRESS_FILE).read_text().splitlines()]
    assert record["stage"] == "scf"


# The trajectory in the result, through the real _execute with the engine faked ----------------

GRADIENTS = ([[0.0, 0.0, 0.03], [0.0, 0.04, 0.0]], [[0.0, 0.0, 3e-4], [0.0, 0.0, -3e-4]])


@pytest.fixture
def opt_bundle(tmp_path, monkeypatch):
    """An H2 Hartree-Fock optimisation whose engine calls are stand-ins: the fake optimiser
    calls the real step callback with PySCF's calc_new locals for two steps."""
    from qchem_workbench.core.result import Orbitals
    from qchem_workbench.runner import engine
    from qchem_workbench.runner import optimise as optimise_module

    monkeypatch.setenv(run.IMAGE_REFERENCE_VAR, "img")
    monkeypatch.setenv(run.IMAGE_DIGEST_VAR, DIGEST)
    for name, value in (("build_scf", lambda *a: object()), ("ecp_names", lambda *a: {}),
                        ("run_scf", lambda mf: -1.117),
                        ("energy_terms", lambda mf: (0.7, None)),
                        ("scf_properties", lambda mf: ((0.0, 0.0, 0.0), Orbitals(
                            homo_hartree=-0.6, lumo_hartree=0.2)))):
        monkeypatch.setattr(engine, name, value)
    # runner/frequencies.py needs SciPy, which only the engine image has; an opt task never
    # calls it.
    import sys
    import types

    monkeypatch.setitem(sys.modules, "qchem_workbench.runner.frequencies",
                        types.SimpleNamespace(harmonic_analysis_with_ir=None))
    outcome = {"fail": False}

    def fake_optimise(molecule, calc, device, progress=None, steps=None):
        callback = optimise_module.step_callback(progress, calc, steps)
        for cycle, (energy, gradient) in enumerate(zip((-1.10, -1.117), GRADIENTS, strict=True),
                                                   start=1):
            callback(calc_new_locals(cycle, energy, gradient))
        if outcome["fail"]:
            raise CalculationFailed("optimisation_not_converged", "did not converge in 2 steps",
                                    partial_molecule=molecule)
        return molecule

    monkeypatch.setattr(optimise_module, "optimise", fake_optimise)
    directory = tmp_path / "opt"
    JobBundle(job_id="j2", created_at=datetime.now(UTC),
              molecule=Molecule.from_xyz("H 0 0 0\nH 0 0 0.80"),
              calculation=resolve(CalculationRequest(task="opt", method="hf", basis="sto-3g",
                                                     device="cpu", opt_max_steps=2)),
              image=EngineImage(reference="img", digest=DIGEST)).write(directory)
    return directory, outcome


def _trajectory(result):
    return [(s.step, s.energy_hartree, round(s.max_gradient_hartree_per_bohr, 12),
             round(s.rms_gradient_hartree_per_bohr, 12)) for s in result.optimisation_trajectory]


def test_a_completed_optimisation_records_its_step_count_and_trajectory_in_the_result(
        opt_bundle):
    directory, _ = opt_bundle
    assert run.run_bundle(directory) == 0
    result = read_result(directory / OUTPUT_DIR / RESULT_FILE)
    assert result.status == "completed" and result.optimisation_steps == 2
    # Per-atom norms (0.03, 0.04) then (3e-4, 3e-4): max and RMS as geomeTRIC takes them.
    assert _trajectory(result) == [(1, -1.10, 0.04, 0.035355339059),
                                   (2, -1.117, 0.0003, 0.0003)]


def test_an_optimisation_that_ran_out_of_steps_keeps_its_trajectory_in_the_failed_result(
        opt_bundle):
    directory, outcome = opt_bundle
    outcome["fail"] = True
    assert run.run_bundle(directory) == 2
    result = read_result(directory / OUTPUT_DIR / RESULT_FILE)
    assert result.failure.reason == "optimisation_not_converged"
    assert result.optimisation_steps == 2
    assert _trajectory(result) == [(1, -1.10, 0.04, 0.035355339059),
                                   (2, -1.117, 0.0003, 0.0003)]


def test_the_trajectory_is_kept_when_the_progress_file_cannot_be_written(opt_bundle):
    directory, _ = opt_bundle
    (directory / OUTPUT_DIR).mkdir()
    (directory / OUTPUT_DIR / PROGRESS_FILE).mkdir()  # every progress write fails
    assert run.run_bundle(directory) == 0
    result = read_result(directory / OUTPUT_DIR / RESULT_FILE)
    assert result.optimisation_steps == 2
