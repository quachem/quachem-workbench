from pathlib import Path

import pytest
from pydantic import ValidationError

from qchem_workbench.core.calculation import CalculationRequest, Task, resolve
from qchem_workbench.core.errors import SettingError, UnknownMethodError
from qchem_workbench.core.inputfile import parse_job_input


def uv(**step):
    return resolve(CalculationRequest(task=Task.OPT, uv_vis=step)).uv_vis


def test_an_empty_uv_vis_step_resolves_to_cam_b3lyp_def2_tzvp_full_tddft_for_ten_singlets():
    s = uv()
    assert {k: s[k].value for k in ("method", "basis", "approximation", "states", "extra_states",
                                    "max_states", "spin", "conv_tol", "max_cycle", "grid_level",
                                    "solvent")} == {
        "method": "cam-b3lyp", "basis": "def2-tzvp", "approximation": "tddft", "states": 10,
        "extra_states": 3, "max_states": 50, "spin": "singlet", "conv_tol": 1e-5,
        "max_cycle": 100, "grid_level": 3, "solvent": None}


def test_every_uv_vis_default_records_its_source_and_the_chemistry_ones_are_provisional():
    s = uv()
    assert all(v.source.strip() for v in s.values())
    for key in ("method", "basis", "approximation", "states", "extra_states", "spin", "solvent"):
        assert s[key].provisional, key


def test_b3lyp_d3bj_resolves_to_b3lyp_and_records_the_resolution():
    s = uv(method="B3LYP-D3(BJ)")
    assert s["method"].value == "b3lyp"
    assert s["method_resolution"].value == (
        "B3LYP-D3(BJ) resolves to B3LYP for the excitations, because an empirical dispersion "
        "term depends only on the nuclear positions and does not change excitation energies "
        "(design section 1.3)")


def test_pbe0_d3bj_resolves_to_pbe0_and_records_the_resolution():
    s = uv(method="pbe0-d3bj")
    assert s["method"].value == "pbe0"
    assert s["method_resolution"].value.startswith("PBE0-D3(BJ) resolves to PBE0 for the")


@pytest.mark.parametrize("name", ["hf", "wb97x-3c", "cam-b3lyp"])
def test_a_method_that_needs_no_resolution_records_none(name):
    assert "method_resolution" not in uv(method=name)


@pytest.mark.parametrize("name,reason", [
    ("r2scan-3c", "meta-GGA without exact exchange"),
    ("wb97x-v", "the CPU code cannot build its VV10 response, PySCF 2.15.1 `get_ab` raises "
                "NotImplementedError, so the CPU-against-GPU test cannot run")])
def test_a_refused_method_is_refused_with_its_reason(name, reason):
    with pytest.raises(SettingError, match=reason):
        uv(method=name)


def test_an_unknown_method_is_refused_with_the_offered_ones():
    with pytest.raises(UnknownMethodError, match="cam-b3lyp"):
        uv(method="m06-2x")


def test_wb97x_3c_keeps_its_own_basis_and_refuses_another():
    assert uv(method="wb97x-3c")["basis"].value == "grimme vdzp"
    with pytest.raises(SettingError, match="vDZP"):
        uv(method="wb97x-3c", basis="def2-svp")


def test_a_named_solvent_sets_iefpcm_non_equilibrium_with_the_engine_dielectric_constants():
    s = uv(solvent="ethanol")
    assert (s["solvent_model"].value, s["solvation"].value) == ("IEF-PCM", "non-equilibrium")
    assert (s["epsilon"].value, s["epsilon_optical"].value) == (24.852, pytest.approx(1.3611 ** 2))


def test_the_gas_phase_has_no_solvent_model():
    s = uv()
    assert (s["solvent_model"].value, s["epsilon"].value) == (None, None)


def test_the_step_takes_the_ground_state_scf_tolerance():
    calc = resolve(CalculationRequest(task=Task.OPT, scf_conv_tol=1e-10, uv_vis={}))
    assert calc.uv_vis["scf_conv_tol"].value == 1e-10


def test_a_frequency_job_keeps_grid_level_3_for_its_uv_vis_step():
    calc = resolve(CalculationRequest(task=Task.OPT_FREQ, uv_vis={}))
    assert (calc.value("grid_level"), calc.uv_vis["grid_level"].value) == (5, 3)


def test_a_job_without_the_sub_table_has_no_uv_vis_step():
    assert resolve(CalculationRequest(task=Task.OPT)).uv_vis is None


def test_the_job_file_reads_the_uv_vis_sub_table():
    job = parse_job_input('[calculation]\ntask = "opt"\n[calculation.uv_vis]\nstates = 20\n'
                          'solvent = "acetonitrile"\n[[molecule]]\nname = "x"\nsmiles = "C=O"\n',
                          Path("job.toml"))
    assert job.calculation.uv_vis.states == 20 and job.calculation.uv_vis.solvent == "acetonitrile"


def test_an_unknown_key_in_the_uv_vis_sub_table_is_refused():
    with pytest.raises(ValidationError, match="Extra inputs are not permitted"):
        uv(nstates=5)


def test_the_uv_vis_provisional_defaults_are_listed_with_their_step_prefix():
    calc = resolve(CalculationRequest(task=Task.OPT, uv_vis={}))
    assert "uv_vis.method" in calc.provisional_defaults()


# The short description of a job's UV-Vis step, shown beside its ground-state task ---------

def describe(**step):
    from qchem_workbench.core.spectrum_files import uv_vis_description
    return uv_vis_description(uv(**step))


def test_the_description_of_an_empty_step_names_ten_singlet_states_and_the_default_level():
    assert describe() == "UV-Vis, 10 singlet states, CAM-B3LYP/def2-TZVP"


def test_the_description_of_a_solvated_step_names_the_solvent_and_its_model():
    assert describe(solvent="ethanol", states=5) == (
        "UV-Vis, 5 singlet states, CAM-B3LYP/def2-TZVP, in ethanol (IEF-PCM)")


@pytest.mark.parametrize("spin,text", [
    ("triplet", "UV-Vis, 10 triplet states, PBE0/def2-TZVP"),
    ("both", "UV-Vis, 10 singlet and triplet states, PBE0/def2-TZVP")])
def test_the_description_names_the_spin_of_the_states(spin, text):
    assert describe(method="pbe0", spin=spin) == text


def test_the_description_of_a_method_with_its_own_basis_shows_no_basis():
    assert describe(method="wb97x-3c") == "UV-Vis, 10 singlet states, ωB97X-3c"


def test_the_description_of_a_step_set_by_wavelength_names_the_wavelength():
    assert describe(min_wavelength_nm=250) == (
        "UV-Vis, singlet states down to 250 nm, CAM-B3LYP/def2-TZVP")


def test_the_validation_symmetry_key_adds_a_setting_only_when_it_is_true():
    assert "validation_symmetry" not in uv()
    assert "validation_symmetry" not in uv(validation_symmetry=False)
    setting = uv(validation_symmetry=True)["validation_symmetry"]
    assert (setting.value, setting.origin, setting.provisional) == (True, "user", False)


def test_the_interface_defaults_do_not_list_the_validation_symmetry_key():
    from qchem_workbench.core.uvvis import uv_vis_defaults

    assert "validation_symmetry" not in uv_vis_defaults()


def test_an_excited_state_written_before_state_labels_existed_reads_with_no_label():
    from qchem_workbench.core.result import ExcitedState

    state = ExcitedState.model_validate({
        "index": 1, "spin": "singlet", "energy_ev": 4.0, "energy_hartree": 0.147,
        "wavelength_nm": 310.0, "oscillator_strength": 0.0,
        "transition_dipole_au": [0.0, 0.0, 0.0], "pairs": [], "converged": True})
    assert state.symmetry is None
