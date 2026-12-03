from qchem_workbench.core.setting_labels import plain_setting_label, uv_vis_setting_label
from qchem_workbench.core.uvvis import uv_vis_defaults


def test_every_uv_vis_default_has_a_readable_label_that_starts_with_uv_vis():
    labels = {k: uv_vis_setting_label(k) for k in uv_vis_defaults()}
    missing = [k for k, label in labels.items() if not label.removeprefix("UV-Vis ").strip()
               or not label.startswith("UV-Vis ") or "_" in label]
    assert missing == []


def test_the_uv_vis_approximation_is_labelled_uv_vis_approximation():
    assert uv_vis_setting_label("approximation") == "UV-Vis approximation"


def test_a_job_s_provisional_keys_read_as_plain_names_for_both_steps():
    assert [plain_setting_label(k) for k in ("grid_level", "uv_vis.pcm_lebedev_order")] == [
        "integration grid", "UV-Vis PCM Lebedev order"]
