"""Readable names for settings, including the UV-Vis step's, as the interface and the command
line print them. Kept out of the modules the job runner imports, because names are for people
and changing one should not change the engine image (tests/invariants/test_engine_version.py)."""

from .defaults import setting_label

# The plain name of each UV-Vis setting, keyed as in core/uvvis.py (UV_VIS_DEFAULTS and the
# display defaults of uv_vis_defaults()).
UV_VIS_SETTING_LABEL: dict[str, str] = {
    "method": "UV-Vis method", "basis": "UV-Vis basis set",
    "approximation": "UV-Vis approximation", "states": "UV-Vis number of states",
    "extra_states": "UV-Vis extra states searched", "max_states": "UV-Vis most states",
    "min_wavelength_nm": "UV-Vis wavelength limit", "spin": "UV-Vis spin",
    "conv_tol": "UV-Vis convergence threshold", "max_cycle": "UV-Vis most iterations",
    "grid_level": "UV-Vis integration grid", "solvent": "UV-Vis solvent",
    "solvent_model": "UV-Vis solvent model", "solvation": "UV-Vis solvation regime",
    "pcm_radii": "UV-Vis PCM radii", "pcm_lebedev_order": "UV-Vis PCM Lebedev order",
    "pcm_discretisation": "UV-Vis PCM discretisation", "fwhm_ev": "UV-Vis band width (FWHM)",
    "shift_ev": "UV-Vis energy shift",
}


def uv_vis_setting_label(key: str) -> str:
    """The name of a UV-Vis setting by its key in [calculation.uv_vis], such as "approximation"."""
    return UV_VIS_SETTING_LABEL.get(key, f"UV-Vis {key.replace('_', ' ')}")


def plain_setting_label(key: str) -> str:
    """The name of any key a job lists among its provisional defaults: a ground-state key, or a
    UV-Vis one written "uv_vis.<key>"."""
    if key.startswith("uv_vis."):
        return uv_vis_setting_label(key.removeprefix("uv_vis."))
    return setting_label(key)
