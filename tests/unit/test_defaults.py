from qchem_workbench.core.defaults import DEFAULTS, FORM_EXCLUDED, FORM_SETTINGS


def test_every_default_is_listed_on_the_new_job_form_or_left_out_on_purpose():
    assert set(DEFAULTS) == set(FORM_SETTINGS) | FORM_EXCLUDED
    assert not set(FORM_SETTINGS) & FORM_EXCLUDED


def test_a_single_point_form_leaves_out_the_optimiser_and_thermochemistry_settings():
    single = {k for k, tasks in FORM_SETTINGS.items() if "single-point" in tasks}
    assert single == {"basis", "grid_level", "scf_conv_tol", "scf_max_cycle", "ecp", "device"}
