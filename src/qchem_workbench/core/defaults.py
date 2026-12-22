from dataclasses import dataclass
from typing import Any

_PYSCF = "PySCF 2.15.1 default"


@dataclass(frozen=True)
class Default:
    value: Any
    source: str
    provisional: bool = True


# The plain name of each setting, as the interface and the command line print it.
SETTING_LABEL: dict[str, str] = {
    "method": "method", "basis": "basis set", "ecp": "effective core potentials",
    "device": "device", "scf_conv_tol": "SCF convergence threshold",
    "scf_max_cycle": "most SCF iterations", "grid_level": "integration grid",
    "optimizer": "optimiser", "opt_max_steps": "most optimisation steps",
    "opt_convergence": "optimisation thresholds", "temperature_k": "temperature",
    "pressure_pa": "pressure", "symmetry_tolerance_bohr": "symmetry tolerance",
    "density_fitting": "density fitting",
}


def setting_label(key: str) -> str:
    return SETTING_LABEL.get(key, key.replace("_", " "))


DEFAULTS: dict[str, Default] = {
    "method": Default("r2scan-3c", "Grimme et al., J. Chem. Phys. 2021, 154, 064103; spec "
                      "section 4, chemistry defaults table"),
    "basis": Default("def2-tzvp", "Spec section 4, chemistry defaults table (higher-level "
                     "options use def2-TZVP)"),
    "ecp": Default("basis-defined", "Basis-set-exchange 0.12 and PySCF 2.15.1: a basis set is "
                   "used with the effective core potential that its own definition in "
                   "basis-set-exchange gives for an element (PySCF's ecp=<basis name> "
                   "convention); elements with none stay all-electron; for the chemist's review"),
    "device": Default("auto", "Spec section 3: the GPU when it is usable and enabled for the "
                      "method, otherwise the CPU"),
    "scf_conv_tol": Default(1e-9, f"{_PYSCF} (scf.hf.SCF.conv_tol)"),
    "scf_max_cycle": Default(100, "PySCF 2.15.1 allows 50 cycles; the workbench allows 100 "
                             "before reporting non-convergence"),
    "grid_level": Default(3, f"{_PYSCF} (dft.gen_grid.Grids.level); a method can set a "
                          "finer grid for frequency tasks (MethodSpec.hessian_grid_level)"),
    "optimizer": Default("geometric", "geomeTRIC 1.1.1, a required dependency of GPU4PySCF "
                         "1.9.2; geomeTRIC against pyberny is an open question for the "
                         "chemist collaborator"),
    "opt_max_steps": Default(100, f"{_PYSCF} (geomopt.geometric_solver.kernel maxsteps)"),
    "opt_convergence": Default(
        {"convergence_energy": 1e-6, "convergence_grms": 3e-4, "convergence_gmax": 4.5e-4,
         "convergence_drms": 1.2e-3, "convergence_dmax": 1.8e-3},
        f"{_PYSCF} (geomopt.geometric_solver.kernel docstring; geomeTRIC defaults)"),
    "temperature_k": Default(298.15, "IUPAC standard ambient temperature"),
    "pressure_pa": Default(101325.0, f"{_PYSCF} (hessian.thermo.thermo pressure, 1 atm)"),
    # PySCF's thermo detects the symmetry number at 1e-5 bohr (pyscf.symm.geom.TOLERANCE), so
    # a structure carrying the rounding noise of an imported file loses its symmetry number.
    "symmetry_tolerance_bohr": Default(
        0.01, "NWChem's default atom-equivalence threshold for automatic symmetry detection "
        "(geometry directive keyword autosym, default 1d-2; threquiv = 1d-2 in "
        "src/geom/geom_input.F, applied to coordinates stored in atomic units); used for the "
        "point group and rotational symmetry number of RRHO thermochemistry"),
}


# The settings the New job form lists as left at their defaults, in the order a researcher meets
# them, with the tasks each applies to. The method is left out because the form shows it as its
# own field. Every key of DEFAULTS is either here or in FORM_EXCLUDED (tests/unit/test_defaults.py).
_ALL_TASKS = ("single-point", "opt", "freq", "opt-freq", "ts", "scan")
_OPT_TASKS = ("opt", "opt-freq", "ts", "scan")
_THERMO_TASKS = ("freq", "opt-freq", "ts")
FORM_SETTINGS: dict[str, tuple[str, ...]] = {
    "basis": _ALL_TASKS, "grid_level": _ALL_TASKS, "scf_conv_tol": _ALL_TASKS,
    "scf_max_cycle": _ALL_TASKS, "optimizer": _OPT_TASKS, "opt_max_steps": _OPT_TASKS,
    "opt_convergence": _OPT_TASKS, "temperature_k": _THERMO_TASKS,
    "pressure_pa": _THERMO_TASKS, "symmetry_tolerance_bohr": _THERMO_TASKS,
    "ecp": _ALL_TASKS, "device": _ALL_TASKS,
}
FORM_EXCLUDED = frozenset({"method"})
