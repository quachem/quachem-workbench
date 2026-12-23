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
    "kpoint_density_angstrom": "k-point density", "kmesh": "k-mesh",
    "smearing_width_ev": "smearing width", "relax_max_steps": "most relaxation steps",
    "force_threshold_ev_per_angstrom": "force threshold",
    "stress_threshold_gpa": "stress threshold", "keep_symmetry": "keep the symmetry",
    "dos_broadening_ev": "density of states broadening",
    "band_points_per_inverse_angstrom": "band path density",
    "overlap_threshold": "overlap eigenvalue threshold",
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


# The QM/MM defaults (docs/superpowers/specs/2026-12-08-qmmm-design.md, "Defaults"), all
# provisional until the chemist collaborator reviews them and the size benchmark sets the limits.
_QMMM_DESIGN = "QM/MM design of 2026-12-08, defaults table"
QMMM_DEFAULTS: dict[str, Default] = {
    "method": Default("wb97x-3c", "Müller et al., J. Chem. Phys. 2023, 158, 014103; runs on "
                      f"the GPU in GPU4PySCF 1.9.2; {_QMMM_DESIGN}"),
    "boundary_charges": Default("rcd", "Redistributed charge and dipole scheme, Lin and "
                                "Truhlar, J. Phys. Chem. A 2005, 109, 3991; Sun and Ryde, J. "
                                "Chem. Theory Comput. 2025, 21, 7711 found ComQum and ORCA "
                                "agree to 1 kJ/mol with it"),
    "movable_radius_angstrom": Default(5.0, "Workbench choice under the 6 Å of Sun and Ryde, "
                                       "J. Chem. Theory Comput. 2025, 21, 7711; whole residues "
                                       "and waters with an atom within the radius move"),
    "max_quantum_atoms": Default(150, "Published active-site models use 50 to 150 quantum "
                                 f"atoms; {_QMMM_DESIGN}; to be set by the size benchmark"),
    "max_movable_atoms": Default(500, f"{_QMMM_DESIGN}; to be set by the size benchmark"),
    "link_ratio": Default(0.714, "The ff14SB equilibrium lengths CT-HC 1.090 Å and CT-CT "
                          "1.526 Å (1.090 / 1.526 = 0.714); Amber ff14SB, Maier et al., J. "
                          "Chem. Theory Comput. 2015, 11, 3696"),
}


# The periodic defaults (docs/superpowers/specs/2026-12-08-periodic-dft-design.md, section 5.1),
# all provisional until the chemist collaborator reviews them.
_PERIODIC_DESIGN = "periodic DFT design of 2026-12-08, section 5.1"
PERIODIC_DEFAULTS: dict[str, Default] = {
    "method": Default("pbe-d3bj", "PBE: Perdew, Burke and Ernzerhof, Phys. Rev. Lett. 1996, 77, "
                      "3865; D3(BJ): Grimme, Ehrlich and Goerigk, J. Comput. Chem. 2011, 32, "
                      "1456, with the PBE parameters of simple-dftd3"),
    "basis": Default("gth-dzvp-molopt-sr", "VandeVondele and Hutter, J. Chem. Phys. 2007, 127, "
                     "114105: optimised on molecules for condensed-phase use, with short-range "
                     "functions that limit linear dependence"),
    "device": Default("auto", "Spec section 3: the GPU when it is usable and enabled for the "
                      "method, otherwise the CPU"),
    "kpoint_density_angstrom": Default(25.0, "Workbench choice for insulators, checked by the "
                                       "k-convergence test of validation tier A0; Monkhorst and "
                                       f"Pack, Phys. Rev. B 1976, 13, 5188; {_PERIODIC_DESIGN}"),
    "scf_conv_tol": Default(1e-8, "Workbench choice, tight enough that forces and stresses stay "
                            f"smooth; {_PERIODIC_DESIGN}"),
    "scf_max_cycle": Default(100, "Workbench choice, as for molecules"),
    "smearing": Default(None, "Off: insulators and semiconductors need none; "
                        f"{_PERIODIC_DESIGN}"),
    "smearing_width_ev": Default(0.272114, "0.01 hartree, a workbench choice; "
                                 f"{_PERIODIC_DESIGN}"),
    "relax_max_steps": Default(200, f"Workbench choice; {_PERIODIC_DESIGN}"),
    "force_threshold_ev_per_angstrom": Default(
        0.023, "The molecular optimiser's maximum-gradient threshold (4.5e-4 hartree/bohr, "
        "geomeTRIC's default)"),
    "stress_threshold_gpa": Default(0.1, "Workbench choice: it changes the lattice constant of "
                                    "silicon (bulk modulus about 98 GPa) by about 0.03%; "
                                    f"{_PERIODIC_DESIGN}"),
    "keep_symmetry": Default(True, "Workbench choice: it stops a cell relaxation from drifting "
                             "into a lower symmetry through numerical noise (ASE FixSymmetry); "
                             "off for relax-atoms, where an adsorbate breaks the symmetry"),
    "dos_broadening_ev": Default(0.1, f"Workbench choice for display; {_PERIODIC_DESIGN}"),
    "band_points_per_inverse_angstrom": Default(
        40, "Workbench choice, on the special points of Setyawan and Curtarolo, Comput. Mater. "
        "Sci. 2010, 49, 299"),
    "overlap_threshold": Default(1e-7, "Workbench choice, below PySCF 2.15.1's 1e-6 "
                                 "(scf.hf.overlap_zero_eigenvalue_threshold); "
                                 f"{_PERIODIC_DESIGN}"),
    "band_gap_method": Default(
        "hse06", "Heyd, Scuseria and Ernzerhof, J. Chem. Phys. 2003, 118, 8207, erratum 2006, "
        "124, 219906; Krukau et al., J. Chem. Phys. 2006, 125, 224106. Borlido et al., J. Chem. "
        "Theory Comput. 2019, 15, 5069 found hybrids among the more accurate functionals for "
        "band gaps"),
    "band_gap_kpoint_density_angstrom": Default(
        12.5, "Workbench choice: half the density of the geometry step, because the cost of "
        "exact exchange grows with the square of the number of k-points; for the chemist's "
        "review"),
}
