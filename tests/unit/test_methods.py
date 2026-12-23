from qchem_workbench.core.methods import METHODS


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
