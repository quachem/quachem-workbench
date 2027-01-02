"""The arithmetic of periodic results that needs no engine: band edges, the density of states,
the Fermi level, the slab dipole and the choice of device (runner/periodic)."""

import numpy as np
import pytest
from periodic_cases import SILICON, slab

from qchem_workbench.core.bundle import JobBundle
from qchem_workbench.core.periodic import PeriodicRequest, prepare_periodic_job
from qchem_workbench.core.periodic_result import SpaceGroup
from qchem_workbench.core.progress import ProgressWriter, read_progress_file, summary
from qchem_workbench.executors.arch import job_kind, required_layers
from qchem_workbench.runner.errors import CalculationFailed
from qchem_workbench.runner.periodic.bands import (
    density_of_states,
    edges_from_levels,
    fermi_level,
    spin_edges,
    spin_resolved_dos,
)
from qchem_workbench.runner.periodic.run import symmetry_warning
from qchem_workbench.runner.periodic.scf import Levels, mesh_gap_ev
from qchem_workbench.runner.periodic.slab import check_dipole, dipole_per_area

HARTREE = 27.211386245981


def levels(rows, occupied=1, kpoints=((0, 0, 0), (0.5, 0, 0.5))) -> Levels:
    """Levels in eV, with the first `occupied` of each k-point holding two electrons."""
    return Levels(tuple(np.array(r) / HARTREE for r in rows),
                  tuple(np.array([2.0] * occupied + [0.0] * (len(r) - occupied)) for r in rows),
                  np.array(kpoints, float))


def test_an_indirect_gap_names_the_k_point_of_each_edge():
    e = edges_from_levels(levels([[5.0, 8.0], [3.0, 6.0]]))
    assert (e.vbm_ev, e.cbm_ev, e.gap_ev) == pytest.approx((5.0, 6.0, 1.0))
    assert (e.vbm_kpoint, e.cbm_kpoint, e.direct) == ((0, 0, 0), (0.5, 0, 0.5), False)


def test_a_gap_is_direct_when_one_of_several_equal_edges_shares_its_k_point():
    e = edges_from_levels(levels([[5.0, 8.0], [5.0, 6.0]]))
    assert e.direct is True and e.vbm_kpoint == e.cbm_kpoint == (0.5, 0, 0.5)


def test_a_cell_without_empty_levels_has_no_mesh_gap_and_no_band_edges():
    full = levels([[5.0], [5.0]])
    assert mesh_gap_ev(full) is None
    with pytest.raises(CalculationFailed, match="no empty band"):
        edges_from_levels(full)


def one_spin(rows, occupied) -> Levels:
    """Levels in eV of one spin, with the first `occupied` of each k-point holding one electron."""
    found = levels(rows, occupied)
    return Levels(found.energies, tuple(o / 2 for o in found.occupations), found.kpoints, 1)


def test_the_gap_of_a_magnetic_crystal_runs_between_the_spins_and_each_spin_has_its_own():
    up, down = one_spin([[1.0, 5.0], [2.0, 6.0]], 1), one_spin([[3.0, 7.0], [2.5, 4.5]], 1)
    both = edges_from_levels(up, down)
    assert (both.vbm_ev, both.cbm_ev, both.direct) == (pytest.approx(3.0), pytest.approx(4.5),
                                                       False)
    assert mesh_gap_ev(up, down) == pytest.approx(1.5)
    assert (spin_edges(up).gap_ev, spin_edges(down).gap_ev) == pytest.approx((3.0, 1.5))


def test_a_spin_without_electrons_or_without_empty_levels_has_no_gap_of_its_own():
    up, down = one_spin([[1.0], [2.0]], 1), one_spin([[3.0], [4.0]], 0)
    assert spin_edges(up) is None and spin_edges(down) is None
    assert edges_from_levels(up, down).gap_ev == pytest.approx(1.0)


def test_the_densities_of_states_of_the_spins_add_up_to_the_whole_for_every_element():
    dos = spin_resolved_dos(
        np.array([0.0, 1.0, 0.5]), np.array([1.0, 1.0, 1.0]), np.array([0, 0, 1]),
        {"Ni": np.array([0.9, 0.2, 0.6]), "O": np.array([0.1, 0.8, 0.4])})
    assert list(dos.per_element) == ["Ni", "O"]
    for whole, up, down in ((dos.total, dos.spin_up.total, dos.spin_down.total),
                            *((dos.per_element[e], dos.spin_up.per_element[e],
                               dos.spin_down.per_element[e]) for e in ("Ni", "O"))):
        assert np.add(up, down) == pytest.approx(whole, abs=2e-6)
    assert sum(dos.spin_up.total) * 0.01 == pytest.approx(2.0, abs=1e-3)


def test_dos_of_one_level_is_a_unit_gaussian_of_width_0_1_ev():
    dos = density_of_states(np.array([0.0]), np.array([1.0]), {"Si": np.array([1.0])}, 0.1)
    assert sum(dos.total) * 0.01 == pytest.approx(1.0, abs=1e-3)
    assert max(dos.total) == pytest.approx(3.989, abs=1e-3)
    assert dos.energies_ev[int(np.argmax(dos.total))] == pytest.approx(0.0)


def test_the_element_curves_add_up_to_the_total():
    dos = density_of_states(np.array([0.0, 1.0]), np.array([2.0, 2.0]),
                            {"B": np.array([0.25, 0.6]), "N": np.array([0.75, 0.4])})
    total = np.array(dos.per_element["B"]) + np.array(dos.per_element["N"])
    assert np.abs(total - np.array(dos.total)).max() < 2e-6


def test_the_fermi_level_of_two_symmetric_levels_lies_halfway():
    assert fermi_level([np.array([1.0, 3.0])], 2, 0.1) == pytest.approx(2.0)


def test_a_slab_dipole_is_charge_times_height_per_area_even_across_the_cell_face():
    inside = slab(z=(0.0, 2.0))
    across = slab(z=(19.0, 1.0))
    assert dipole_per_area(inside, (-1.0, 1.0)) == pytest.approx(2.0 / 3.84**2)
    assert dipole_per_area(across, (-1.0, 1.0)) == pytest.approx(2.0 / 3.84**2)


def test_a_polar_slab_fails_with_slab_dipole_and_a_crystal_is_not_checked():
    with pytest.raises(CalculationFailed) as failed:
        check_dipole(slab(z=(0.0, 2.0)), (-1.0, 1.0), -7.0)
    assert failed.value.reason == "slab_dipole" and failed.value.last_energy_hartree == -7.0
    check_dipole(SILICON, (-1.0, 1.0), -7.0)


def test_a_changed_space_group_is_a_warning_and_a_kept_one_is_not():
    cubic, trigonal = (SpaceGroup(symbol="Fd-3m", number=227),
                       SpaceGroup(symbol="R-3m", number=166))
    assert symmetry_warning(cubic, trigonal) == (
        "The relaxation changed the space group from Fd-3m (227) to R-3m (166).")
    assert symmetry_warning(cubic, cubic) is None and symmetry_warning(None, None) is None


def test_a_relaxation_step_is_reported_with_its_force_and_stress(tmp_path):
    writer = ProgressWriter(tmp_path / "progress.jsonl")
    writer.relaxation_step(1, -7.8, 1.2e-3, 2.5)
    writer.relaxation_step(2, -7.9, 3.0e-4, 0.04)
    records, _ = read_progress_file(tmp_path / "progress.jsonl", 0)
    assert summary(records[1]) == ("relaxation step 2: energy -7.9000 hartree, down 1.0e-1; "
                                   "max gradient 3.0e-4; max stress 0.04 GPa")


def test_a_periodic_bundle_round_trips_and_needs_the_materials_layer(tmp_path):
    from datetime import UTC, datetime

    from qchem_workbench.core.bundle import EngineImage

    bundle = JobBundle(
        job_id="j1", created_at=datetime(2026, 12, 23, tzinfo=UTC), molecule=None,
        calculation=None, periodic=prepare_periodic_job(SILICON, PeriodicRequest()),
        image=EngineImage(reference="qcw-engine:test", digest="sha256:" + "a" * 64))
    bundle.write(tmp_path / "j1")
    assert JobBundle.read(tmp_path / "j1") == bundle
    assert job_kind(bundle) == "periodic"
    assert required_layers("periodic") == {"materials"}


def test_an_environment_without_the_engine_writes_a_failed_result_that_names_what_is_missing(
        tmp_path, monkeypatch):
    from datetime import UTC, datetime

    from qchem_workbench.core.bundle import OUTPUT_DIR, RESULT_FILE, EngineImage
    from qchem_workbench.core.script_result import read_job_result
    from qchem_workbench.runner import run

    image = EngineImage(reference="qcw-engine:test", digest="sha256:" + "a" * 64)
    monkeypatch.setenv("QCW_IMAGE_REFERENCE", image.reference)
    monkeypatch.setenv("QCW_IMAGE_DIGEST", image.digest)
    monkeypatch.setattr(run, "_engine_versions", lambda: {"pyscf": "2.14.0"})
    bundle = JobBundle(
        job_id="j1", created_at=datetime(2026, 12, 23, tzinfo=UTC), molecule=None,
        calculation=None, periodic=prepare_periodic_job(SILICON, PeriodicRequest()), image=image)
    bundle.write(tmp_path / "j1")
    assert run.run_bundle(tmp_path / "j1") == 2
    result = read_job_result(tmp_path / "j1" / OUTPUT_DIR / RESULT_FILE)
    assert result.kind == "periodic" and result.phase == "periodic-solid"
    assert result.failure.reason == "engine_version_unsupported"
    assert "PySCF 2.15 or later" in result.failure.message
    assert result.provenance.kmesh == (7, 7, 7) and result.provenance.pw_mesh is None
