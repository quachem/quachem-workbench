import os
from datetime import UTC, datetime
from pathlib import Path

import pytest

pytest.importorskip("pyscf")

from qchem_workbench.core.bundle import EngineEnvironment, EngineImage, JobBundle  # noqa: E402
from qchem_workbench.core.calculation import CalculationRequest, resolve  # noqa: E402
from qchem_workbench.core.ids import new_id  # noqa: E402
from qchem_workbench.runner.device import gpu_is_usable, launch_mode, probe_gpu  # noqa: E402
from qchem_workbench.runner.patches import installed_patches  # noqa: E402

# Select the GPU launch mode once, before any test imports CuPy (spec section 9), by the same
# rule as the runner: the image's patch record decides it on a GPU without concurrent managed
# access.
GPU = probe_gpu()
if GPU is not None and launch_mode(GPU, installed_patches()) == "synchronous":
    os.environ["CUDA_LAUNCH_BLOCKING"] = "1"


# The tests that need more than the runner's version floor (PySCF 2.14.0;
# tests/engine/floor-requirements.txt), by the reason, with the test names. The venv-engine job
# skips them there; the engine image runs them all. core/engine_features.py refuses the same
# features on a cluster whose PySCF is older than 2.15.
NEEDS_PYSCF_2_15 = {
    "PySCF 2.14 has no composite 3c methods (pyscf/dft/dft3c.py), and these tests run r2SCAN-3c "
    "or wB97X-3c, by name or as the default method": {
        "test_water_dipole_points_along_z_with_1_85_debye",
        "test_the_dipole_of_neutral_water_is_1_853_debye_along_z",
        "test_scf_that_cannot_converge_reports_scf_not_converged_with_last_energy",
        "test_r2scan3c_water_energy_matches_the_engine_probe",
        "test_r2scan3c_uses_the_def2_mtzvpp_basis",
        "test_r2scan3c_single_point_equals_a_direct_pyscf_call",
        "test_unconverged_optimisation_keeps_the_last_structure_as_final_molecule",
        "test_structure_with_an_imaginary_frequency_is_not_marked_a_minimum",
        "test_module_command_runs_a_bundle_and_exits_with_its_code",
        "test_freq_on_a_structure_optimised_at_grid_level_3_records_its_level_5_residual_gradient",
        "test_failed_scf_writes_a_failed_result_and_returns_2",
        "test_a_second_run_in_the_same_bundle_returns_1_and_keeps_the_first_result",
        "test_opt_freq_water_thermochemistry_records_point_group_c2v_and_symmetry_number_2",
        "test_opt_freq_water_dipole_is_recorded_about_the_centre_of_mass",
        "test_opt_freq_result_records_a_residual_gradient_below_the_thresholds_and_no_warning",
        "test_opt_freq_bundle_writes_a_completed_minimum_with_provenance",
        "test_scf_failure_during_optimisation_is_reported_as_scf_not_converged",
        "test_r2scan3c_water_optimises_to_the_probe_bond_length",
        "test_optimisation_that_runs_out_of_steps_is_reported_as_not_converged",
        "test_wb97x_3c_water_frequencies_and_intensities_on_the_cpu",
        "test_r2scan3c_water_frequencies_at_grid_level_3_match_the_engine_probe",
        "test_r2scan3c_hessian_below_grid_level_5_logs_the_pyscf_mgga_grid_warning",
        "test_cpu_residual_gradient_matches_energy_differences_on_a_frozen_grid[r2scan-3c]",
        "test_cpu_r2scan3c_dipole_derivatives_match_finite_differences_on_a_frozen_grid",
        "test_cpu_frequency_hessian_equals_a_fresh_hessian_kernel[wb97x-3c]",
        "test_cpu_frequency_hessian_equals_a_fresh_hessian_kernel[r2scan-3c]",
        "test_cpu_dipole_derivatives_match_finite_differences_of_the_dipole[wb97x-3c]",
        "test_cpu_dipole_derivatives_match_finite_differences_of_the_dipole[r2scan-3c]",
        "test_r2scan3c_water_rrho_thermochemistry_uses_298_15_k_and_1_atm_by_default",
        "test_r2scan3c_water_rrho_thermochemistry_matches_literal_values",
        "test_r2scan3c_water_rrho_thermochemistry_matches_a_hand_rrho_calculation",
        "test_default_r2scan3c_water_job_records_this_residual_gradient",
        "test_default_r2scan3c_water_job_gives_these_ir_intensities",
        "test_default_r2scan3c_water_job_gives_these_frequencies",
        "test_default_r2scan3c_job_on_the_unoptimised_water_fixture_withholds_thermochemistry",
        "test_default_r2scan3c_job_on_the_unoptimised_water_fixture_is_not_a_minimum",
        "test_wb97x_3c_resolves_the_basis_its_dft3c_molecule_is_built_in",
        "test_a_cpu_single_point_records_a_non_zero_dispersion_term_for_each_dispersion_method"
        "[wb97x-3c]",
        "test_a_cpu_single_point_records_a_non_zero_dispersion_term_for_each_dispersion_method"
        "[r2scan-3c]",
        "test_r2scan_3c_runs_bromine_whose_def2_mtzvpp_rij_fitting_basis_does_not_exist",
        "test_a_3c_method_builds_every_element_from_hydrogen_to_radon",
        "test_bismuthine_gets_the_potential_of_its_3c_method",
        "test_a_saved_script_names_the_basis_that_dft3c_sets_for_each_3c_method",
        "test_r2scan_3c_hydrogen_iodide_has_26_electrons_with_the_def2_ecp_on_iodine",
        "test_r2scan_3c_energy_of_hydrogen_iodide_equals_dft3c_with_the_def2_ecp_set_by_hand",
        "test_ecp_names_records_the_potential_of_a_plain_basis_and_of_wb97x_3c",
        "test_the_recorded_method_bases_match_what_pyscfs_dft3c_sets",
        "test_a_saved_single_point_gives_the_jobs_energy[r2scan-3c]",
        "test_a_saved_single_point_gives_the_jobs_energy[wb97x-3c]",
        "test_a_saved_single_point_uses_the_jobs_core_potential_for_iodine[r2scan-3c]",
        "test_a_saved_optimisation_ends_at_the_jobs_structure_and_energy[r2scan-3c]",
        "test_a_saved_optimisation_with_frequencies_gives_the_jobs_frequencies[r2scan-3c]",
        "test_a_saved_optimisation_with_frequencies_gives_the_jobs_frequencies[wb97x-3c]",
    },
    "The UV-Vis step needs PySCF 2.15: on 2.14 its triplet roots differ by electronvolts and "
    "PCM has no solvent setter": {
        "test_the_tdhf_solve_drops_a_root_exactly_when_a_plus_b_from_pyscf_get_ab_has_a_negative_"
        "eigenvalue",
        "test_the_lowest_tda_root_of_the_step_is_the_lowest_eigenvalue_of_a",
        "test_hf_triplets_of_ethylene_in_ethanol_run_under_full_response",
        "test_cis_triplets_of_stretched_h2_fail_the_step_with_the_negative_root",
        "test_cis_triplets_of_ethylene_still_run_and_start_at_the_lowest_eigenvalue_of_a",
        "test_the_pcm_block_records_the_dielectric_constants_the_engine_used",
        "test_pcm_ethanol_energies_of_formaldehyde_match_a_direct_non_equilibrium_pyscf_call",
        "test_an_opt_job_with_a_uv_vis_step_writes_states_at_its_optimised_structure",
        "test_each_template_gives_the_preset_jobs_energy_for_water[uv-vis]",
        "test_a_saved_uv_vis_step_gives_the_jobs_states",
        "test_a_script_of_a_job_that_retried_its_states_gives_the_jobs_states",
        "test_a_step_that_does_not_converge_in_6_iterations_converges_when_retried_with_18",
        "test_a_step_that_needs_more_roots_converges_on_the_second_retry_and_reports_five",
        "test_the_first_singlet_has_the_label_quest_gives_it",
        "test_the_step_labels_each_state_only_when_a_validation_job_asks",
        "test_labelling_the_states_leaves_their_energies_and_strengths_unchanged",
    },
    "The NMR step needs PySCF 2.15 and pyscf-properties, which only the image installs": {
        "test_methane_shieldings_in_def2_svp_match_the_probe",
        "test_acetone_b3lyp_shieldings_match_a_direct_pyscf_properties_call",
        "test_each_atom_records_a_tensor_whose_trace_is_three_times_its_isotropic_value",
        "test_the_two_methyl_carbons_of_acetone_have_equal_shieldings_by_symmetry",
        "test_the_step_records_the_cphf_settings_the_engine_used",
        "test_an_opt_job_with_an_nmr_step_writes_shieldings_at_its_optimised_structure",
        "test_a_saved_nmr_step_gives_the_jobs_shieldings",
        "test_a_result_records_the_pyscf_properties_commit_that_the_engine_lock_pins",
        "test_a_saved_optimisation_with_uv_vis_and_nmr_steps_gives_the_jobs_numbers",
    },
    "These tests check the engine image's own pins: the basis coverage file made with PySCF "
    "2.15.1, pyscf-properties, which only the image installs, and the image's PySCF version": {
        "test_the_coverage_file_was_made_with_the_pinned_engine",
        "test_the_coverage_file_lists_every_pyscf_alias_and_every_exchange_basis",
        "test_cpu_ir_intensities_equal_pyscf_properties_for_hartree_fock",
        "test_a_script_job_reads_the_structure_and_reports_through_qcw_script",
    },
    "Outside the image a script runs as an ordinary job with the host's network "
    "(docs/decisions.md, \"Cluster software on Slurm\")": {
        "test_a_script_job_cannot_open_a_network_connection",
    },
}


def pyscf_below_2_15() -> bool:
    from importlib.metadata import version

    from qchem_workbench.runner.envcheck import version_tuple

    return version_tuple(version("pyscf")) < (2, 15)


def pytest_collection_modifyitems(config, items):
    usable = gpu_is_usable(GPU)
    skip = pytest.mark.skip(reason="no usable NVIDIA GPU in the container")
    below = pyscf_below_2_15()
    for item in items:
        item.add_marker(pytest.mark.engine)
        if "gpu" in item.keywords and not usable:
            item.add_marker(skip)
        if below:
            for reason, names in NEEDS_PYSCF_2_15.items():
                if item.name in names or item.originalname in names:
                    item.add_marker(pytest.mark.skip(reason=reason))


# The engine tests run in the engine image (QCW_IMAGE_REFERENCE and QCW_IMAGE_DIGEST set by
# scripts/engine-tests.sh) and in a plain Python environment at the runner's version floor
# (QCW_ENVIRONMENT_PATH set by the host-tests workflow's venv-engine job).
IN_IMAGE = bool(os.environ.get("QCW_IMAGE_REFERENCE"))
in_image_only = pytest.mark.skipif(not IN_IMAGE, reason="checks the engine image")


def runs_in() -> dict:
    """The bundle fields for where these tests run: the image, or the plain environment."""
    if IN_IMAGE:
        return {"image": EngineImage(reference=os.environ["QCW_IMAGE_REFERENCE"],
                                     digest=os.environ["QCW_IMAGE_DIGEST"])}
    return {"environment": EngineEnvironment(path=os.environ["QCW_ENVIRONMENT_PATH"])}


def write_bundle(parent: Path, molecule, **request) -> Path:
    """Write a job bundle for ``molecule`` in a new folder under ``parent``."""
    bundle = JobBundle(
        job_id=new_id(), created_at=datetime.now(UTC), molecule=molecule,
        calculation=resolve(CalculationRequest(**request)),
        **runs_in(),
    )
    directory = parent / bundle.job_id
    bundle.write(directory)
    return directory


@pytest.fixture
def make_bundle(tmp_path):
    def _make(molecule, **request) -> Path:
        return write_bundle(tmp_path, molecule, **request)

    return _make


def run_and_read(directory: Path):
    """Run a bundle written by write_bundle or make_bundle and read its result."""
    from qchem_workbench.core.bundle import OUTPUT_DIR, RESULT_FILE
    from qchem_workbench.core.result import read_result
    from qchem_workbench.runner.run import run_bundle

    run_bundle(directory)
    return read_result(directory / OUTPUT_DIR / RESULT_FILE)


@pytest.fixture(scope="session")
def hcn_saddle(tmp_path_factory):
    """The HF/def2-SVP saddle point of HCN <-> HNC from a ts job without the IRC, its resolved
    calculation and its Hessian (natm, natm, 3, 3), computed once per session."""
    from qchem_workbench.runner.engine import build_scf, run_scf, to_numpy

    from .test_engine_ts import GUESS

    directory = write_bundle(tmp_path_factory.mktemp("hcn-saddle"), GUESS, task="ts",
                             method="hf", basis="def2-svp", device="cpu", ts={"irc": False})
    result = run_and_read(directory)
    calc = resolve(CalculationRequest(task="ts", method="hf", basis="def2-svp", device="cpu"))
    mf = build_scf(result.final_molecule, calc, "cpu")
    run_scf(mf)
    return result.final_molecule, calc, to_numpy(mf.Hessian().kernel())
