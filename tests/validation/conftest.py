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
