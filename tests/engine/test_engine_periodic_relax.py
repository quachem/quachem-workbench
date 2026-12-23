"""Relaxations of periodic jobs on the CPU (runner/periodic/relax.py): silicon's cell from 5.60 Å
and one silicon atom beside a fixed one, PBE/SZV-GTH on a 2 x 2 x 2 mesh."""

import numpy as np
import pytest

pytest.importorskip("ase")  # the Materials layer of the full engine images

from periodic_cases import SILICON  # noqa: E402

from qchem_workbench.runner.run import run_bundle  # noqa: E402

from .test_engine_periodic_run import result_of, write_periodic_bundle  # noqa: E402

SETTINGS = dict(method="pbe", basis="gth-szv", kmesh=(2, 2, 2), device="cpu")
SCALE = 5.60 / 5.431
STRETCHED = SILICON.moved(np.array(SILICON.coordinates_angstrom) * SCALE,
                          np.array(SILICON.lattice_vectors_angstrom) * SCALE)
# The second atom 0.1 Å off its site, with the first one fixed.
OFF_SITE = SILICON.moved([(0.0, 0.0, 0.0), (1.43, 1.31, 1.38)]).model_copy(
    update={"fixed_atoms": (0,)})


def test_a_cell_relaxation_of_silicon_ends_cubic_below_both_thresholds(tmp_path):
    directory = write_periodic_bundle(tmp_path, STRETCHED, task="relax-cell", **SETTINGS)
    assert run_bundle(directory) == 0
    result = result_of(directory)
    steps, p = result.relaxation_trajectory, result.lattice
    print("a =", p.a_angstrom * 2**0.5, "steps", len(steps))
    assert result.relaxation_converged is True and len(steps) > 1
    assert steps[-1].max_force_ev_per_angstrom < 0.023 and steps[-1].max_stress_gpa < 0.1
    assert steps[-1].energy_hartree < steps[0].energy_hartree
    assert (p.a_angstrom, p.b_angstrom) == pytest.approx((p.c_angstrom,) * 2, abs=1e-4)
    assert (p.alpha_degrees, p.beta_degrees, p.gamma_degrees) == pytest.approx((60.0,) * 3,
                                                                               abs=1e-3)
    assert result.space_group_initial.number == result.space_group_final.number == 227
    assert result.warnings == ()
    # The stress recomputed at the final structure on its own plane-wave mesh.
    assert np.abs(result.stress_gpa).max() < 0.2


def test_relax_atoms_keeps_the_fixed_atom_and_returns_the_other_to_its_site(tmp_path):
    directory = write_periodic_bundle(tmp_path, OFF_SITE, task="relax-atoms", **SETTINGS)
    assert run_bundle(directory) == 0
    result = result_of(directory)
    first, second = np.array(result.final_structure.coordinates_angstrom)
    assert tuple(first) == (0.0, 0.0, 0.0)
    assert second == pytest.approx(SILICON.coordinates_angstrom[1], abs=0.01)
    assert result.final_structure.lattice_vectors_angstrom == SILICON.lattice_vectors_angstrom
    assert result.stress_gpa is not None
    assert result.relaxation_trajectory[-1].max_stress_gpa is None


def test_a_relaxation_at_its_step_limit_fails_and_keeps_its_steps_and_last_structure(tmp_path):
    directory = write_periodic_bundle(tmp_path, OFF_SITE, task="relax-atoms", relax_max_steps=2,
                                      **SETTINGS)
    assert run_bundle(directory) == 2
    result = result_of(directory)
    assert result.failure.reason == "relaxation_not_converged"
    assert [s.step for s in result.relaxation_trajectory] == [1, 2]
    assert result.final_structure.content_hash != OFF_SITE.content_hash
    assert result.relaxation_converged is False and result.energy_hartree is None
