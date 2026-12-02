from qchem_workbench.core.defaults import DEFAULTS, FORM_EXCLUDED, FORM_SETTINGS


def test_every_default_is_listed_on_the_new_job_form_or_left_out_on_purpose():
    assert set(DEFAULTS) == set(FORM_SETTINGS) | FORM_EXCLUDED
    assert not set(FORM_SETTINGS) & FORM_EXCLUDED


def test_a_single_point_form_leaves_out_the_optimiser_and_thermochemistry_settings():
    single = {k for k, tasks in FORM_SETTINGS.items() if "single-point" in tasks}
    assert single == {"basis", "grid_level", "scf_conv_tol", "scf_max_cycle", "ecp", "device"}


def test_a_uv_vis_setting_is_named_with_its_uv_vis_prefix():
    from qchem_workbench.core.setting_names import setting_label

    keys = ("uv_vis.method", "uv_vis.scf_conv_tol", "uv_vis.pcm_radii")
    assert [setting_label(k) for k in keys] == [
        "UV-Vis method", "UV-Vis SCF convergence threshold", "UV-Vis cavity radii"]


def test_every_uv_vis_default_has_a_plain_name():
    from qchem_workbench.core.setting_names import UV_VIS_SETTING_LABEL
    from qchem_workbench.core.uvvis import UV_VIS_DEFAULTS

    assert sorted(set(UV_VIS_DEFAULTS) - set(UV_VIS_SETTING_LABEL)) == []


def test_every_setting_a_resolved_uv_vis_step_records_has_a_plain_name():
    from qchem_workbench.core.calculation import CalculationRequest, Task, resolve
    from qchem_workbench.core.setting_names import UV_VIS_SETTING_LABEL

    keys: set[str] = set()
    for step in ({}, {"solvent": "water"}, {"method": "wb97x-3c"},
                 {"validation_symmetry": True}):
        keys |= set(resolve(CalculationRequest(task=Task.OPT, uv_vis=step)).uv_vis)
    assert sorted(keys - set(UV_VIS_SETTING_LABEL)) == []


def test_the_uv_vis_provisional_list_the_mock_uses_equals_the_service_s():
    import importlib.util
    import json
    import tempfile
    from pathlib import Path

    root = Path(__file__).resolve().parents[2]
    spec = importlib.util.spec_from_file_location(
        "uvvis_provisional_fixture", root / "scripts" / "uvvis_provisional_fixture.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    with tempfile.TemporaryDirectory() as folder:
        written = Path(folder) / "uvvis-provisional.json"
        module.main(written)
        committed = root / "tests" / "fixtures" / "uvvis-provisional.json"
        assert json.loads(written.read_text("utf-8")) == json.loads(committed.read_text("utf-8"))
