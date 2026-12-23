import pytest

from qchem_workbench.core.errors import SettingError, UnknownMethodError
from qchem_workbench.core.methods import METHODS, NMR_METHODS, nmr_method_name, uv_vis_method_name


def test_every_method_is_enabled_on_the_gpu():
    # Spec section 4: a method runs on the GPU only after its CPU-against-GPU engine test passes.
    assert [name for name, spec in METHODS.items() if not spec.gpu_enabled] == []


def test_wb97x_v_has_no_cpu_gradients():
    assert METHODS["wb97x-v"].cpu_gradients is False


def test_every_other_method_has_cpu_gradients():
    for name, spec in METHODS.items():
        if name != "wb97x-v":
            assert spec.cpu_gradients is True, name


def test_only_wb97x_3c_has_a_methods_template_that_states_its_core_potentials():
    stating = {name for name, spec in METHODS.items() if spec.template_states_ecp}
    assert stating == {"wb97x-3c"}


def test_the_template_flag_agrees_with_the_template_text():
    for name, spec in METHODS.items():
        mentions = "effective core potentials" in spec.methods_template
        assert spec.template_states_ecp == mentions, name


def test_b3lyp_d3bj_resolves_to_b3lyp_for_shieldings_with_a_note():
    name, note = nmr_method_name("B3LYP-D3(BJ)")
    assert name == "b3lyp" and "does not change shieldings" in note


def test_cam_b3lyp_is_an_nmr_method_that_runs_on_the_cpu_only():
    m = NMR_METHODS["cam-b3lyp"]
    assert (m.gpu_supported, m.gpu_enabled) == (False, False) and "range-separated" in m.gpu_source


@pytest.mark.parametrize("name,reason", [("r2scan-3c", "meta-GGA"), ("wb97x-3c", "4.6 ppm"),
                                         ("wb97x-v", "VV10")])
def test_a_method_refused_for_shieldings_names_its_reason(name, reason):
    with pytest.raises(SettingError, match=reason):
        nmr_method_name(name)


def test_an_unknown_nmr_method_is_refused_with_the_offered_ones():
    with pytest.raises(UnknownMethodError, match="b3lyp, cam-b3lyp, hf, pbe0"):
        nmr_method_name("m06-2x")


def test_the_uv_vis_lookup_still_resolves_b3lyp_d3bj_to_b3lyp():
    assert uv_vis_method_name("B3LYP-D3(BJ)")[0] == "b3lyp"
