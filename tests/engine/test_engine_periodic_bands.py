"""The band path and the hybrid band-gap step of periodic jobs on the CPU
(runner/periodic/bands.py, run.py), a slab, and the hybrid references."""

import json
from pathlib import Path

import numpy as np
import pytest

pytest.importorskip("ase")  # the Materials layer of the full engine images

from periodic_cases import BN_LAYER, HYBRID_CASES, SILICON  # noqa: E402

from qchem_workbench.core.periodic import PeriodicRequest, resolve_periodic  # noqa: E402
from qchem_workbench.runner.periodic.bands import band_energies  # noqa: E402
from qchem_workbench.runner.periodic.scf import (  # noqa: E402
    build_cell,
    build_kscf,
    run_kscf,
    spin_levels,
)
from qchem_workbench.runner.run import run_bundle  # noqa: E402

from .test_engine_periodic_run import result_of, write_periodic_bundle  # noqa: E402

FOLDER = Path(__file__).parents[1] / "fixtures" / "periodic"


def test_band_energies_at_the_meshs_own_k_points_equal_the_scf_levels():
    r = resolve_periodic(PeriodicRequest(method="pbe", basis="gth-szv", kmesh=(2, 2, 2),
                                         scf_conv_tol=1e-10), SILICON)
    mf = build_kscf(build_cell(SILICON, r), r, "cpu")
    run_kscf(mf, r)
    [found] = spin_levels(mf)
    bands = band_energies(mf, found.kpoints, r.value("overlap_threshold"))
    for band, level in zip(bands, found.energies, strict=True):
        assert band / 27.211386245981 == pytest.approx(np.sort(level), abs=1e-6)


def test_a_silicon_job_writes_its_band_path_and_its_hse06_gap(tmp_path):
    directory = write_periodic_bundle(tmp_path, SILICON, method="pbe", basis="gth-dzvp",
                                      kmesh=(2, 2, 2), device="cpu", bands=True,
                                      band_gap={"kmesh": (2, 2, 2)})
    assert run_bundle(directory) == 0
    result = result_of(directory)
    assert result.bands.labels == ("G", "X", "W", "K", "G", "L", "U", "W", "L", "K", "U", "X")
    assert len(result.bands.energies_ev) == len(result.bands.distances)
    valence = max(row[3] for row in result.bands.energies_ev)
    assert valence == pytest.approx(result.band_edges.vbm_ev, abs=1e-3)
    step = result.band_gap_step
    assert (step.method, step.density_fitting, step.device) == ("hse06", "GDF", "cpu")
    print("HSE06 gap", step.band_edges.gap_ev)
    # The probe's GPU value with the same settings (docs/evidence/2026-12-08-periodic-probe).
    assert step.band_edges.gap_ev == pytest.approx(1.633, abs=0.02)


def test_a_boron_nitride_layer_runs_as_a_slab_with_one_k_point_along_its_vacuum(tmp_path):
    directory = write_periodic_bundle(tmp_path, BN_LAYER, basis="gth-szv", kpoint_density=7.0,
                                      device="cpu")
    assert run_bundle(directory) == 0
    result = result_of(directory)
    assert result.phase == "periodic-slab" and result.provenance.kmesh == (3, 3, 1)
    assert result.space_group_final is None
    assert result.band_edges.gap_ev > 3


@pytest.mark.parametrize("name", HYBRID_CASES)
def test_gaussian_fitting_gives_the_plane_wave_hybrid_energy_and_gap_on_the_cpu(name):
    path = FOLDER / f"{name}.json"
    assert path.is_file(), f"{path} is missing; write it with scripts/periodic_reference.py {name}"
    values = json.loads(path.read_text(encoding="utf-8"))
    atoms = len(HYBRID_CASES[name][0].elements)
    assert abs(values["gdf"]["energy_hartree"]
               - values["fftdf"]["energy_hartree"]) / atoms < 1e-4
    assert abs(values["gdf"]["gap_ev"] - values["fftdf"]["gap_ev"]) < 0.01
