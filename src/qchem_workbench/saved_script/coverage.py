"""The resolved settings that a saved script does not use, each with its reason.

tests/unit/test_saved_script.py saves a script for every kind of job and fails when the script's
writer neither reads a setting nor finds it here, so a new setting cannot be left out unnoticed,
and when a setting is listed here that the writer does read."""

from ..core.calculation import Task
from ..core.methods import METHODS, NMR_METHODS, UV_VIS_METHODS
from ..core.result import Provenance

_HAS_OPTIMISER = {Task.OPT, Task.OPT_FREQ, Task.TS, Task.SCAN}
_HAS_HESSIAN = {Task.FREQ, Task.OPT_FREQ, Task.TS}
_NO_GRID = "Hartree-Fock uses no integration grid"


def left_out(provenance: Provenance) -> dict[str, str]:
    """Setting (with its step's prefix, as uv_vis.solvent) -> why the script does not use it."""
    task, settings = provenance.task, provenance.settings
    reasons = {
        "device": "the script uses the device that ran the job, which the result records",
        "ecp": "the script names the potential of each element that has one",
    }
    if METHODS[settings["method"].value].kind == "hf":
        reasons["grid_level"] = _NO_GRID
    if task in _HAS_OPTIMISER:
        reasons["optimizer"] = "geomeTRIC is the only optimiser"
    else:
        reasons |= {"optimizer": "the job optimises nothing",
                    "opt_max_steps": "the job optimises nothing"}
        if task not in _HAS_HESSIAN:
            reasons["opt_convergence"] = "the job optimises nothing"
    if task not in _HAS_HESSIAN:
        reasons |= dict.fromkeys(("temperature_k", "pressure_pa", "symmetry_tolerance_bohr"),
                                 "the job computes no thermochemistry")
    if (uv := provenance.settings_uv_vis) is not None:
        reasons |= {f"uv_vis.{k}": v for k, v in _uv_vis(uv).items()}
    if (nmr := provenance.settings_nmr) is not None:
        reasons |= {f"nmr.{k}": v for k, v in _nmr(nmr).items()}
    if provenance.settings_ts is not None:
        reasons |= {f"ts.{k}": v for k, v in _TS.items()}
        if not provenance.settings_ts["irc"].value:
            reasons["ts.irc_max_steps"] = "the job follows no IRC"
    if provenance.settings_scan is not None:
        reasons |= {f"scan.{k}": v for k, v in _SCAN.items()}
    return reasons


def _uv_vis(step: dict) -> dict[str, str]:
    reasons = {"ecp": "the script names the potential of each element that has one"}
    if "method_resolution" in step:
        reasons["method_resolution"] = "it says how the workbench chose the step's method"
    if "validation_symmetry" in step:
        reasons["validation_symmetry"] = ("it names each state's symmetry for the validation "
                                          "suite and changes no energy")
    if UV_VIS_METHODS[step["method"].value].kind == "hf":
        reasons["grid_level"] = _NO_GRID
    if step["min_wavelength_nm"].value is None:
        reasons["max_states"] = "it limits only a search down to a wavelength"
    if step["solvent"].value is None:
        reasons |= dict.fromkeys(
            ("solvent_model", "solvation", "pcm_radii", "pcm_lebedev_order",
             "pcm_discretisation", "epsilon", "epsilon_optical"), "the step has no solvent")
    return reasons


def _nmr(step: dict) -> dict[str, str]:
    reasons = {"ecp": "the script names the potential of each element that has one",
               "gauge": "both engines compute GIAO shieldings unless told otherwise",
               "shift_nuclei": "it chooses the nuclei with shifts, and the script gives the "
                               "shielding of every atom"}
    if "method_resolution" in step:
        reasons["method_resolution"] = "it says how the workbench chose the step's method"
    if NMR_METHODS[step["method"].value].kind == "hf":
        reasons["grid_level"] = _NO_GRID
    return reasons


_GEOMETRIC = "geomeTRIC's own choice for transition=True, which the script passes"
_TS = {"irc": "the script follows the IRC when the result holds one",
       "ts_optimizer": _GEOMETRIC, "ts_coordinate_system": _GEOMETRIC,
       "ts_hessian_update": _GEOMETRIC, "ts_trust_radius_angstrom": _GEOMETRIC,
       "ts_initial_hessian": "the script computes the analytic Hessian at the guess",
       "imaginary_noise_threshold_cm1": "it words the job page's warning about small imaginary "
                                        "frequencies and changes no number"}
_SCAN = {"coordinates": "the script holds the points themselves, in the order visited",
         "scan_constraint": "the script writes the $set constraints",
         "scan_start": "each point of the script starts from the one before",
         "scan_order": "the script holds the points in the order visited"}
