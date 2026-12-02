"""The plain name of each setting, as the interface and the command line print it. Kept apart from
defaults.py, which is an engine input: a new name changes no calculation."""
from .defaults import SETTING_LABEL

# The plain name of each setting of the UV-Vis step, by its name without the "uv_vis." prefix.
# A job's provisional list and the Provenance tab write the step's settings as "uv_vis.<name>".
UV_VIS_SETTING_LABEL: dict[str, str] = {
    "method": "UV-Vis method", "basis": "UV-Vis basis set",
    "ecp": "UV-Vis effective core potentials", "density_fitting": "UV-Vis density fitting",
    "approximation": "UV-Vis approximation", "states": "UV-Vis number of states",
    "extra_states": "UV-Vis extra states", "max_states": "UV-Vis maximum number of states",
    "min_wavelength_nm": "UV-Vis shortest wavelength", "spin": "UV-Vis spin",
    "conv_tol": "UV-Vis excited-state convergence threshold",
    "max_cycle": "UV-Vis maximum excited-state iterations",
    "grid_level": "UV-Vis integration grid",
    "scf_conv_tol": "UV-Vis SCF convergence threshold",
    "scf_max_cycle": "UV-Vis maximum SCF iterations", "solvent": "UV-Vis solvent",
    "solvent_model": "UV-Vis solvent model", "solvation": "UV-Vis solvent response",
    "pcm_radii": "UV-Vis cavity radii", "pcm_lebedev_order": "UV-Vis cavity Lebedev grid order",
    "pcm_discretisation": "UV-Vis cavity discretisation",
    "epsilon": "UV-Vis solvent dielectric constant",
    "epsilon_optical": "UV-Vis solvent optical dielectric constant",
    "method_resolution": "UV-Vis method resolution",
    "validation_symmetry": "UV-Vis state symmetry labels",
}
_UV_VIS_PREFIX = "uv_vis."


def setting_label(key: str) -> str:
    if key.startswith(_UV_VIS_PREFIX):
        name = key[len(_UV_VIS_PREFIX):]
        return UV_VIS_SETTING_LABEL.get(name, f"UV-Vis {name.replace('_', ' ')}")
    return SETTING_LABEL.get(key, key.replace("_", " "))
