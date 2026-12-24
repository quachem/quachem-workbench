import importlib.util
import os
import shutil
import stat
import subprocess
import sys

import pytest

from qchem_workbench.core.bundle import BUNDLE_FILE, LOG_FILE, OUTPUT_DIR, RESULT_FILE
from qchem_workbench.core.molecule import Molecule
from qchem_workbench.core.result import read_result
from qchem_workbench.runner.device import gpu_is_usable
from qchem_workbench.runner.run import ENGINE_PACKAGES, run_bundle

from .conftest import GPU, in_image_only, write_bundle

PLANAR_NH3 = Molecule.from_xyz(
    "N 0 0 0\nH 1.0 0 0\nH -0.5 0.8660254 0\nH -0.5 -0.8660254 0", name="planar ammonia"
)


def result_of(directory):
    return read_result(directory / OUTPUT_DIR / RESULT_FILE)


def run_new_bundle(parent, molecule, **request):
    directory = write_bundle(parent, molecule, **request)
    code = run_bundle(directory)
    return code, directory, result_of(directory)


@pytest.fixture(scope="module")
def opt_freq_water(tmp_path_factory, water):
    """The default r2SCAN-3c opt-freq job on water: optimisation and frequencies at level 5."""
    code, directory, result = run_new_bundle(tmp_path_factory.mktemp("opt-freq"), water,
                                             task="opt-freq")
    assert code == 0
    return directory, result


def test_opt_freq_bundle_writes_a_completed_minimum_with_provenance(opt_freq_water, water):
    directory, result = opt_freq_water
    assert result.status == "completed" and result.phase == "gas"
    assert result.vibrations.is_minimum and result.thermochemistry is not None
    assert result.final_molecule.parent_hash == water.content_hash
    # An auto job runs r2SCAN-3c on the GPU when the container has a usable one.
    assert result.provenance.device == ("gpu" if gpu_is_usable(GPU) else "cpu")
    assert result.provenance.device_reason
    assert result.provenance.device_warning is None  # the test sets no QCW_GPU_ASSIGNED
    assert result.provenance.engine_versions["pyscf"] == "2.15.1"
    assert result.provenance.molecule_hash == water.content_hash
    assert (directory / OUTPUT_DIR / LOG_FILE).stat().st_size > 0


def test_opt_freq_water_thermochemistry_records_point_group_c2v_and_symmetry_number_2(
    opt_freq_water,
):
    thermo = opt_freq_water[1].thermochemistry
    assert (thermo.point_group, thermo.symmetry_number) == ("C2v", 2)


def test_opt_freq_water_dipole_is_recorded_about_the_centre_of_mass(opt_freq_water):
    assert opt_freq_water[1].dipole_origin == "centre_of_mass"


def test_opt_freq_result_records_a_residual_gradient_below_the_thresholds_and_no_warning(
    opt_freq_water,
):
    g = opt_freq_water[1].vibrations.residual_gradient
    # Literal values from this engine (2026-11-23): the frequency step's gradient at the
    # structure geomeTRIC accepted, on the same level-5 grid as the optimisation.
    assert g.rms_hartree_per_bohr == pytest.approx(1.820e-5, abs=2e-6)
    assert g.max_hartree_per_bohr == pytest.approx(1.846e-5, abs=2e-6)
    assert g.grid_level == 5
    assert g.is_stationary is True and g.warning is None


def test_freq_on_a_structure_optimised_at_grid_level_3_records_its_level_5_residual_gradient(
    tmp_path, water,
):
    # A plain r2SCAN-3c optimisation keeps grid level 3, and the frequency job that follows
    # uses level 5, so the frequencies come from a different grid than the optimisation.
    code, _, optimised = run_new_bundle(tmp_path, water, task="opt")
    assert code == 0 and optimised.provenance.settings["grid_level"].value == 3
    code, _, result = run_new_bundle(tmp_path, optimised.final_molecule, task="freq")
    assert code == 0
    g = result.vibrations.residual_gradient
    # Measured on 2026-11-23: about a tenth of the thresholds (3e-4 RMS and 4.5e-4 maximum),
    # so the change of grid leaves this water structure stationary.
    assert g.grid_level == 5
    assert g.rms_hartree_per_bohr == pytest.approx(2.866e-5, abs=2e-6)
    assert g.max_hartree_per_bohr == pytest.approx(2.969e-5, abs=2e-6)
    assert g.is_stationary is True and result.vibrations.is_minimum is True


# One O-H bond stretched from 0.958 to 1.120 angstrom, so the structure is far from a stationary
# point while every vibrational mode stays real.
DISTORTED_WATER = Molecule.from_xyz(
    "O 0.0 0.0 0.1173\nH 0.0 0.9 -0.55\nH 0.0 -0.7572 -0.4692", name="distorted water"
)


def test_freq_on_distorted_water_is_flagged_and_never_claimed_as_a_minimum(tmp_path):
    code, _, result = run_new_bundle(tmp_path, DISTORTED_WATER, task="freq", method="hf",
                                     basis="def2-svp")
    assert code == 0 and result.status == "completed"
    vib = result.vibrations
    g = vib.residual_gradient
    # Literal values from this engine (2026-11-23).
    assert g.rms_hartree_per_bohr == pytest.approx(9.4667e-2, abs=1e-6)
    assert g.max_hartree_per_bohr == pytest.approx(1.19993e-1, abs=1e-6)
    assert g.grid_level is None  # Hartree-Fock has no integration grid
    assert vib.frequencies_cm1 == pytest.approx([1761.605, 2184.695, 4017.974], abs=0.01)
    assert vib.imaginary_count == 0
    assert vib.is_minimum is False
    assert g.warning.startswith("This structure is not at a stationary point for this method.")
    # RRHO thermochemistry assumes a stationary minimum, so it is withheld (docs/decisions.md).
    assert result.thermochemistry is None


@in_image_only
def test_result_records_the_image_from_the_environment_and_its_variant(make_bundle, water):
    directory = make_bundle(water, task="single-point")
    assert run_bundle(directory) == 0
    provenance = result_of(directory).provenance
    image = provenance.image
    assert provenance.engine_variant in ("cpu", "gpu", "cpu-full", "gpu-full")
    assert image.reference == os.environ["QCW_IMAGE_REFERENCE"]
    assert image.digest == os.environ["QCW_IMAGE_DIGEST"]
    assert image.digest.startswith("sha256:")


def test_result_file_is_world_readable_with_mode_0644(make_bundle, water):
    directory = make_bundle(water, task="single-point")
    run_bundle(directory)
    mode = stat.S_IMODE((directory / OUTPUT_DIR / RESULT_FILE).stat().st_mode)
    assert mode == 0o644


def test_engine_versions_cover_every_pinned_package_that_is_installed(make_bundle, water):
    directory = make_bundle(water, task="single-point")
    run_bundle(directory)
    versions = result_of(directory).provenance.engine_versions
    expected = {"pyscf", "geometric", "numpy"}
    if importlib.util.find_spec("gpu4pyscf") is not None:  # the gpu images
        expected.add("gpu4pyscf-cuda12x")
    assert expected <= set(versions)
    assert set(versions) <= set(ENGINE_PACKAGES)


def test_a_result_records_the_pyscf_properties_commit_that_the_engine_lock_pins(make_bundle, water):
    directory = make_bundle(water, task="single-point")
    run_bundle(directory)
    # container/engine/requirements.lock installs pyscf-properties from this commit's archive.
    assert result_of(directory).provenance.engine_commits == {
        "pyscf-properties": "4eee5a430fb47eca5962f36fdcaf75c2b87e7ede"}


def test_failed_scf_writes_a_failed_result_and_returns_2(make_bundle, water):
    directory = make_bundle(water, task="single-point", scf_max_cycle=1)
    assert run_bundle(directory) == 2
    result = result_of(directory)
    assert result.status == "failed" and result.failure.reason == "scf_not_converged"
    assert result.failure.last_energy_hartree is not None
    assert result.scf_converged is False


def test_unconverged_optimisation_keeps_the_last_structure_as_final_molecule(
    make_bundle, water
):
    directory = make_bundle(water, task="opt", opt_max_steps=1)
    assert run_bundle(directory) == 2
    result = result_of(directory)
    assert result.failure.reason == "optimisation_not_converged"
    assert result.optimisation_converged is False
    assert result.final_molecule is not None
    assert result.final_molecule.parent_hash == water.content_hash
    assert result.final_molecule.content_hash != water.content_hash
    assert result.vibrations is None and result.thermochemistry is None


def test_structure_with_an_imaginary_frequency_is_not_marked_a_minimum(make_bundle):
    directory = make_bundle(PLANAR_NH3, task="freq")
    assert run_bundle(directory) == 0
    result = result_of(directory)
    assert result.vibrations.imaginary_count >= 1
    assert result.vibrations.is_minimum is False
    assert result.thermochemistry is None


def test_cpu_request_for_wb97xv_optimisation_writes_device_unavailable(make_bundle, water):
    directory = make_bundle(water, task="opt", method="wb97x-v", basis="def2-svp",
                            device="cpu")
    assert run_bundle(directory) == 2
    result = result_of(directory)
    assert result.failure.reason == "device_unavailable"
    assert result.provenance.device is None  # refused: no device ran the job
    assert "ωB97X-V" in result.failure.message
    # The suggestions name a way to run it, never the CPU that was refused.
    assert result.failure.suggestions
    assert 'Set device = "auto" or "cpu".' not in result.failure.suggestions


def test_the_same_bundle_run_twice_gives_the_same_energy_to_1e_8(make_bundle, water, tmp_path):
    first = make_bundle(water, task="single-point")
    second = tmp_path / "copy"
    shutil.copytree(first, second)
    run_bundle(first)
    run_bundle(second)
    assert result_of(first).energy_hartree == pytest.approx(
        result_of(second).energy_hartree, abs=1e-8
    )


def test_a_second_run_in_the_same_bundle_returns_1_and_keeps_the_first_result(
    make_bundle, water
):
    directory = make_bundle(water, task="single-point")
    assert run_bundle(directory) == 0
    first_bytes = (directory / OUTPUT_DIR / RESULT_FILE).read_bytes()
    assert run_bundle(directory) == 1
    assert (directory / OUTPUT_DIR / RESULT_FILE).read_bytes() == first_bytes


@in_image_only
def test_missing_image_variables_return_1_and_write_no_result(
    make_bundle, water, monkeypatch, capsys
):
    directory = make_bundle(water, task="single-point")
    monkeypatch.delenv("QCW_IMAGE_DIGEST")
    assert run_bundle(directory) == 1
    assert not (directory / OUTPUT_DIR / RESULT_FILE).exists()
    assert "QCW_IMAGE_DIGEST" in capsys.readouterr().err


@in_image_only
def test_a_digest_without_the_sha256_prefix_returns_1(make_bundle, water, monkeypatch):
    directory = make_bundle(water, task="single-point")
    monkeypatch.setenv("QCW_IMAGE_DIGEST", "abc123")
    assert run_bundle(directory) == 1
    assert not (directory / OUTPUT_DIR / RESULT_FILE).exists()


def test_a_directory_without_a_bundle_returns_1(tmp_path):
    assert run_bundle(tmp_path) == 1
    assert not (tmp_path / OUTPUT_DIR).exists()


def test_a_corrupt_bundle_file_returns_1(make_bundle, water):
    directory = make_bundle(water, task="single-point")
    (directory / BUNDLE_FILE).write_text("{not json", encoding="utf-8")
    assert run_bundle(directory) == 1


def test_module_command_runs_a_bundle_and_exits_with_its_code(make_bundle, water):
    directory = make_bundle(water, task="single-point", scf_max_cycle=1)
    proc = subprocess.run(
        [sys.executable, "-m", "qchem_workbench.runner", str(directory)],
        capture_output=True, text=True, check=False,
    )
    assert proc.returncode == 2
    assert result_of(directory).failure.reason == "scf_not_converged"


@pytest.mark.gpu
def test_gpu_bundle_records_the_gpu_and_its_launch_mode(make_bundle, water):
    directory = make_bundle(water, task="single-point", method="b3lyp-d3bj", basis="def2-svp")
    assert run_bundle(directory) == 0
    prov = result_of(directory).provenance
    assert prov.device == "gpu" and prov.gpu is not None
    # The engine image carries the Libxc host-memory patch, so it launches normally on any GPU.
    assert prov.gpu_mode == "normal"
    # The image's record, then the Krylov fix the runner applied at run time.
    assert [p.name for p in prov.engine_patches] == ["libxc-host-memory", "gpu4pyscf-3c-gcp",
                                                     "pyscf-krylov-per-rhs-lindep"]


@pytest.mark.gpu
def test_gpu_frequency_job_on_planar_ammonia_is_not_a_minimum_and_has_no_thermochemistry(
    make_bundle,
):
    directory = make_bundle(PLANAR_NH3, task="freq", method="b3lyp-d3bj", basis="def2-svp",
                            device="gpu")
    assert run_bundle(directory) == 0
    result = result_of(directory)
    assert result.provenance.device == "gpu"
    assert result.vibrations.imaginary_count == 1
    assert result.vibrations.is_minimum is False
    assert result.thermochemistry is None


def test_an_opt_job_with_a_uv_vis_step_writes_states_at_its_optimised_structure(make_bundle, water):
    from qchem_workbench.core.result import read_result
    from qchem_workbench.runner.run import run_bundle
    bundle = make_bundle(water, task="opt", method="hf", basis="def2-svp", device="cpu",
                         uv_vis={"method": "hf", "basis": "def2-svp", "states": 3})
    assert run_bundle(bundle) == 0
    r = read_result(bundle / "output" / "result.json")
    assert r.excited_states.molecule_hash == r.final_molecule.content_hash
    assert r.final_molecule.content_hash != water.content_hash
    assert len(r.excited_states.states) == 3
    assert r.provenance.settings_uv_vis["method"].value == "hf"


def test_an_opt_job_with_an_nmr_step_writes_shieldings_at_its_optimised_structure(
    make_bundle, water
):
    from qchem_workbench.core.result import read_result
    from qchem_workbench.runner.run import run_bundle

    bundle = make_bundle(water, task="opt", method="hf", basis="def2-svp", device="cpu",
                         nmr={"method": "hf", "basis": "def2-svp"})
    assert run_bundle(bundle) == 0
    r = read_result(bundle / "output" / "result.json")
    assert r.nmr.molecule_hash == r.final_molecule.content_hash != water.content_hash
    assert len(r.nmr.atoms) == 3 and r.provenance.settings_nmr["method"].value == "hf"
