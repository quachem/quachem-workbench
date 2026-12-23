from qchem_workbench.core.methods import METHODS


def test_every_method_is_enabled_on_the_gpu_except_pbe0_d3zero_until_its_gpu_test_runs():
    # Spec section 4: a method runs on the GPU only after its CPU-against-GPU engine test passes
    # (tests/engine/test_engine_pbe0_d3zero.py), which has not run for PBE0-D3(0) yet.
    assert {name for name, spec in METHODS.items() if not spec.gpu_enabled} == {"pbe0-d3zero"}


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
