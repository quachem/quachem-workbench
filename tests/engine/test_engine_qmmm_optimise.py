"""The QM/MM optimisation over the movable atoms (runner/qmmm/optimise.py), on the capped alanine
fixture with the alanine side chain quantum (HF/6-31G*) and a 2 Å movable shell: the ALA residue,
atoms 6-15."""

from pathlib import Path

import numpy as np
import pytest

pytest.importorskip("openmm")

from qchem_workbench.core.progress import (  # noqa: E402
    PROGRESS_FILE,
    ProgressWriter,
    parse_progress,
)
from qchem_workbench.core.protein import ProteinSystem  # noqa: E402
from qchem_workbench.core.qmmm import QmmmRequest, QmmmSetup, resolve_qmmm  # noqa: E402
from qchem_workbench.runner.qmmm.optimise import optimise_qmmm  # noqa: E402
from qchem_workbench.runner.qmmm.total import QmmmModel  # noqa: E402

FIXTURES = Path(__file__).parents[1] / "fixtures" / "protein"


@pytest.fixture(scope="module")
def run(tmp_path_factory):
    system = ProteinSystem.model_validate_json(
        (FIXTURES / "ala-dipeptide-water.system.json").read_text("utf-8"))
    setup = QmmmSetup(system_hash=system.content_hash(), quantum_atoms=(10, 11, 12, 13),
                      charge=0)
    resolved = resolve_qmmm(QmmmRequest(task="opt", method="hf", basis="6-31g*",
                                        movable_radius_angstrom=2.0))
    model = QmmmModel(system, setup, resolved, "cpu")
    path = tmp_path_factory.mktemp("progress") / PROGRESS_FILE
    result = optimise_qmmm(model, ProgressWriter(path))
    return model, result, path


def test_qmmm_optimisation_of_dipeptide_side_chain_converges_with_default_thresholds(run):
    _, result, _ = run
    assert result.converged is True
    assert result.steps[-1].max_gradient_hartree_per_bohr < 4.5e-4


def test_qmmm_optimisation_moves_only_movable_atoms(run):
    model, result, _ = run
    fixed = [i for i in range(28) if i not in model.movable]
    assert model.movable == list(range(6, 16))
    assert result.coordinates[fixed].tobytes() == model.coordinates[fixed].tobytes()
    assert np.abs(result.coordinates[model.movable] - model.coordinates[model.movable]).max() \
        > 1e-3


def test_qmmm_optimisation_records_each_step_energy_and_gradient_norms(run):
    _, result, _ = run
    assert [s.step for s in result.steps] == list(range(1, len(result.steps) + 1))
    assert result.steps[-1].energy_hartree < result.steps[0].energy_hartree
    assert result.energy == pytest.approx(result.steps[-1].energy_hartree, abs=1e-6)


def test_qmmm_optimisation_writes_progress_lines(run):
    _, result, path = run
    records, _ = parse_progress(path.read_bytes(), 0)
    steps = [r for r in records if r.step is not None]
    assert len(steps) == len(result.steps)
    assert steps[-1].energy_hartree == pytest.approx(result.steps[-1].energy_hartree)
