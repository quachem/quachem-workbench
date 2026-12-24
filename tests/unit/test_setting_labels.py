from qchem_workbench.core.setting_names import setting_label, uv_vis_setting_label
from qchem_workbench.core.uvvis import uv_vis_defaults


def test_every_uv_vis_default_has_a_readable_label_that_starts_with_uv_vis():
    labels = {k: uv_vis_setting_label(k) for k in uv_vis_defaults()}
    missing = [k for k, label in labels.items() if not label.removeprefix("UV-Vis ").strip()
               or not label.startswith("UV-Vis ") or "_" in label]
    assert missing == []


def test_the_uv_vis_approximation_is_labelled_uv_vis_approximation():
    assert uv_vis_setting_label("approximation") == "UV-Vis approximation"


def test_a_job_s_provisional_keys_read_as_plain_names_for_both_steps():
    assert [setting_label(k) for k in ("grid_level", "uv_vis.pcm_lebedev_order")] == [
        "integration grid", "UV-Vis cavity Lebedev grid order"]


def test_the_mock_service_names_each_uv_vis_setting_as_the_service_does():
    import json
    from pathlib import Path

    from qchem_workbench.core.setting_names import UV_VIS_SETTING_LABEL

    root = Path(__file__).resolve().parents[2]
    mock = root / "web" / "app" / "src" / "api" / "mock" / "methods.json"
    data = json.loads(mock.read_text("utf-8"))
    assert data["uv_vis_labels"] == UV_VIS_SETTING_LABEL
    assert {k: d["label"] for k, d in data["uv_vis_defaults"].items()} == {
        k: uv_vis_setting_label(k) for k in data["uv_vis_defaults"]}


def test_the_mock_service_names_each_crystal_setting_as_the_service_does():
    import json
    from pathlib import Path

    from qchem_workbench.api.molecules import methods_out

    root = Path(__file__).resolve().parents[2]
    mock = root / "web" / "app" / "src" / "api" / "mock" / "methods.json"
    labels = methods_out().setting_labels
    assert json.loads(mock.read_text("utf-8"))["setting_labels"] == labels
    assert labels["dos_broadening_ev"] == "density of states broadening (eV)"
