from pathlib import Path

import pytest

from qchem_workbench.core.calculation import Task
from qchem_workbench.core.result import ResidualGradient, Result, Vibrations
from qchem_workbench.validation.jobs import JobOutcome


@pytest.fixture
def make_result(make_prov, water):
    """Build a completed Result as qcw run would write it, with only the fields a test sets."""

    def _make(energy, *, method="b3lyp-d3bj", basis=None, task=Task.SINGLE_POINT,
              device="cpu", molecule=None, frequencies=None, intensities=None, gradient=None,
              dipole=(0.0, 0.0, 0.0), nuclear=None, dispersion=None) -> Result:
        molecule = molecule or water
        request = {"method": method} | ({"basis": basis} if basis else {})
        provenance = make_prov(molecule, task=task, device=device, **request)
        vibrations = None
        if frequencies is not None:
            grid = None if method == "hf" else provenance.settings["grid_level"].value
            rows = gradient or tuple((0.0, 0.0, 0.0) for _ in molecule.elements)
            vibrations = Vibrations(
                frequencies_cm1=frequencies,
                ir_intensities_km_mol=intensities or [0.0] * len(frequencies),
                residual_gradient=ResidualGradient(
                    gradient_hartree_per_bohr=rows, rms_threshold_hartree_per_bohr=3e-4,
                    max_threshold_hartree_per_bohr=4.5e-4, grid_level=grid))
        return Result(result_id="11111111-1111-4111-8111-111111111111",
                      job_id="22222222-2222-4222-8222-222222222222", status="completed",
                      energy_hartree=energy, final_molecule=molecule, dipole_debye=dipole,
                      dipole_origin="centre_of_mass", vibrations=vibrations,
                      nuclear_repulsion_hartree=nuclear, dispersion_hartree=dispersion,
                      provenance=provenance)

    return _make


class FakeRunner:
    """Answers each JobSpec with ``answer(spec)``: a Result, or None for a failed job."""

    def __init__(self, answer):
        self.answer = answer
        self.specs = []

    def run(self, spec) -> JobOutcome:
        self.specs.append(spec)
        result = self.answer(spec)
        if result is None:
            return JobOutcome(spec, "failed", Path("failed-job"), None,
                              {"reason": "scf_not_converged",
                               "message": "The SCF did not converge in 100 cycles."})
        return JobOutcome(spec, "completed", Path("completed-job"), result, None)


@pytest.fixture
def fake_runner():
    return FakeRunner


@pytest.fixture
def fake_run_uv(make_result):
    """``fake_run_uv(cpu, gpu)`` is a ``run(spec)`` callable that answers each JobSpec with a
    completed Result whose excited-states block holds the singlet states given for the device
    named in the spec's ``device`` setting. A state is an energy in eV (oscillator strength
    0.1) or an (energy in eV, oscillator strength) pair. A list may be replaced by a function
    of the spec that returns the list, or by None for a job that fails."""
    from helpers import excited_block, excited_state

    def build(cpu, gpu=None):
        by_device = {"cpu": cpu, "gpu": cpu if gpu is None else gpu}

        def run(spec):
            device = dict(spec.calculation)["device"]
            given = by_device[device]
            given = given(spec) if callable(given) else given
            if given is None:
                return JobOutcome(spec, "failed", Path("failed-job"), None,
                                  {"reason": "engine_error", "message": "The engine stopped."})
            pairs = [s if isinstance(s, tuple) else (s, 0.1) for s in given]
            states = [excited_state(k, e, f) for k, (e, f) in enumerate(pairs, 1)]
            block = excited_block(spec.molecule, states).model_copy(update={"device": device})
            result = make_result(-114.0, method="hf", basis="def2-svp", device=device,
                                 molecule=spec.molecule)
            return JobOutcome(spec, "completed", Path("completed-job"),
                              result.model_copy(update={"excited_states": block}), None)

        return run

    return build
