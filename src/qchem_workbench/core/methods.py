from dataclasses import dataclass
from typing import Literal

PROBE = "Engine probe of 2026-11-23 (docs/evidence/2026-11-23-engine-probe)"


@dataclass(frozen=True)
class MethodSpec:
    name: str
    display: str
    kind: Literal["composite-3c", "dft", "hf"]
    pyscf_xc: str | None
    default_basis: str
    basis_fixed: bool
    density_fitting: bool
    density_fitting_source: str
    # True when the density-fitting choice is a workbench decision, False when the
    # method's definition requires it.
    density_fitting_provisional: bool
    gpu_enabled: bool
    gpu_source: str
    methods_template: str
    citations: tuple[str, ...]
    source: str
    # Plain-language caveats shown wherever a researcher chooses a method.
    notes: str
    # False when the CPU engine has no analytic gradients, so optimisations and
    # frequencies need the GPU.
    cpu_gradients: bool = True
    cpu_gradients_source: str = ""
    # The DFT grid level for tasks that compute a Hessian (freq and opt-freq), used unless the
    # job input sets grid_level. None keeps the general default. Provisional.
    hessian_grid_level: int | None = None
    hessian_grid_level_source: str = ""
    # True when the method's total energy includes an empirical dispersion term, which the
    # result records as dispersion_hartree. Validation tier A0 removes it before comparing with
    # references that lack it, and the engine tests check it is recorded.
    has_dispersion: bool = False
    has_dispersion_source: str = ""
    # True when methods_template already says which effective core potentials the method uses,
    # so the methods paragraph does not add a sentence about them.
    template_states_ecp: bool = False


_DEFS_TABLE = "Spec section 4, chemistry defaults table"
# Quoted from PySCF 2.15.1, pyscf/hessian/rks.py, _check_mgga_grids, which the RKS Hessian
# calls for every meta-GGA.
MGGA_HESSIAN_GRID_WARNING = (
    "MGGA Hessian is sensitive to dft grids. grids.level {grids.level} may not be dense enough."
)
_D3BJ = "with the D3 dispersion correction {cite:d3} and Becke-Johnson damping {cite:bj}"

METHODS: dict[str, MethodSpec] = {
    "r2scan-3c": MethodSpec(
        name="r2scan-3c", display="r2SCAN-3c", kind="composite-3c", pyscf_xc="r2scan-3c",
        default_basis="def2-mtzvpp", basis_fixed=True, density_fitting=True,
        density_fitting_source="r2SCAN-3c is defined with RI-J density fitting "
        "(Grimme et al., J. Chem. Phys. 2021, 154, 064103; PySCF dft3c)",
        density_fitting_provisional=False,
        gpu_enabled=False,
        gpu_source=f"{PROBE}: GPU4PySCF 1.9.2 raises 'Only wb97x-3c is supported'; "
        "support is merged upstream (pyscf/gpu4pyscf#1032) but unreleased",
        methods_template="The electronic structure method was r2SCAN-3c {cite:r2scan3c}, "
        "which combines the r2SCAN functional {cite:r2scan} with the D4 dispersion correction "
        "{cite:d4} and the geometrical counterpoise correction gCP {cite:gcp} in the "
        "def2-mTZVPP basis set, with density fitting of the Coulomb term",
        citations=("r2scan3c", "r2scan", "d4", "gcp"),
        source=f"Grimme et al., J. Chem. Phys. 2021, 154, 064103; {_DEFS_TABLE}",
        notes=(
            "This is the default, a fast all-round method for geometries, "
            "frequencies and energies. It runs on the CPU only for now, because the"
            " released GPU engine does not support it yet."
        ),
        hessian_grid_level=5,
        hessian_grid_level_source="PySCF 2.15.1 (pyscf/hessian/rks.py, _check_mgga_grids) "
        f"warns '{MGGA_HESSIAN_GRID_WARNING}' when a meta-GGA Hessian runs below grid level "
        "5; workbench default for r2SCAN-3c frequency tasks, set by the project lead on "
        f"2026-11-23 for the chemist collaborator to review ({_DEFS_TABLE})",
        has_dispersion=True,
        has_dispersion_source=(
        "The methods_template of this method states that it includes the D4 dispersion "
        "correction (Grimme et al., J. Chem. Phys. 2021, 154, 064103)"),
    ),
    "b3lyp-d3bj": MethodSpec(
        name="b3lyp-d3bj", display="B3LYP-D3(BJ)", kind="dft", pyscf_xc="b3lyp-d3bj",
        default_basis="def2-tzvp", basis_fixed=False, density_fitting=False,
        density_fitting_source="The workbench chose exact Coulomb and exchange for non-composite "
        "methods; provisional",
        density_fitting_provisional=True,
        gpu_enabled=True,
        gpu_source=f"{PROBE}: CPU and GPU energies agree to 7e-12 hartree. On the water "
        "fixture in def2-SVP, the GPU gradient, frequencies and IR intensities agree with the "
        "CPU to 2.7e-7 hartree/bohr, 0.004 cm-1 and 0.0007 km/mol (engine tests "
        "test_gpu_and_cpu_frequencies_and_intensities_agree_in_def2_svp and "
        "test_gpu_frequency_job_records_the_cpu_residual_gradient_in_def2_svp; "
        "docs/evidence/2026-11-23-gpu-agreement)",
        methods_template="The electronic structure method was B3LYP {cite:b3lyp} {cite:lyp}, "
        "in the Libxc definition with VWN-RPA correlation {cite:libxc}, " + _D3BJ
        + ", in the {basis} basis set {cite:def2}",
        citations=("b3lyp", "lyp", "libxc", "d3", "bj", "def2"),
        source=f"{_DEFS_TABLE}; variant from {PROBE} (Libxc functional 402)",
        notes=(
            "This is the most widely used hybrid, and it is useful for comparison "
            "with published work. The workbench uses the Libxc definition with VWN-"
            "RPA correlation; some programs use VWN5 instead, which gives slightly "
            "different energies."
        ),
        has_dispersion=True,
        has_dispersion_source=(
        "The method is B3LYP with the D3 dispersion correction and Becke-Johnson "
        "damping, as its methods_template states"),
    ),
    "pbe0-d3bj": MethodSpec(
        name="pbe0-d3bj", display="PBE0-D3(BJ)", kind="dft", pyscf_xc="pbe0-d3bj",
        default_basis="def2-tzvp", basis_fixed=False, density_fitting=False,
        density_fitting_source="The workbench chose exact Coulomb and exchange for non-composite "
        "methods; provisional",
        density_fitting_provisional=True,
        gpu_enabled=True,
        gpu_source=f"{PROBE}: CPU and GPU energies agree to 7e-12 hartree. On the water "
        "fixture in def2-SVP, the GPU gradient, frequencies and IR intensities agree with the "
        "CPU to 2.4e-7 hartree/bohr, 0.006 cm-1 and 0.001 km/mol (engine tests "
        "test_gpu_and_cpu_frequencies_and_intensities_agree_in_def2_svp and "
        "test_gpu_frequency_job_records_the_cpu_residual_gradient_in_def2_svp; "
        "docs/evidence/2026-11-23-gpu-agreement)",
        methods_template="The electronic structure method was PBE0 {cite:pbe0} {cite:libxc}, "
        + _D3BJ + ", in the {basis} basis set {cite:def2}",
        citations=("pbe0", "libxc", "d3", "bj", "def2"),
        source=_DEFS_TABLE,
        notes=(
            "This widely used hybrid has no empirical fitting in the functional "
            "itself, which makes it a useful second opinion beside B3LYP-D3(BJ)."
        ),
        has_dispersion=True,
        has_dispersion_source=(
        "The method is PBE0 with the D3 dispersion correction and Becke-Johnson "
        "damping, as its methods_template states"),
    ),
    "wb97x-3c": MethodSpec(
        name="wb97x-3c", display="ωB97X-3c", kind="composite-3c", pyscf_xc="wb97x-3c",
        default_basis="grimme vdzp", basis_fixed=True, density_fitting=False,
        template_states_ecp=True,
        density_fitting_source="The workbench chose exact Coulomb and exchange; PySCF has no "
        "dedicated auxiliary basis for vDZP (pyscf/dft/dft3c.py); provisional",
        density_fitting_provisional=True,
        gpu_enabled=True,
        gpu_source=f"{PROBE} (probes 4 and 4b): CPU and GPU agree to 9e-13 hartree in energy, "
        "4e-7 hartree/bohr in gradient and 0.2 cm-1 in frequencies",
        methods_template="The electronic structure method was ωB97X-3c {cite:wb97x3c}, which "
        "combines the ωB97X-V functional {cite:wb97xv} without its VV10 term with the D4 "
        "dispersion correction {cite:d4} in the vDZP basis set and its effective core "
        "potentials",
        citations=("wb97x3c", "wb97xv", "d4"),
        source="Müller, Hansen and Grimme, J. Chem. Phys. 2023, 158, 014103; approved by "
        f"the project lead on 2026-11-23 ({_DEFS_TABLE}; docs/decisions.md)",
        notes=(
            "This range-separated hybrid runs on both the CPU and the GPU. It uses "
            "a compact basis set designed for it, which keeps it cheap. It is newer"
            " than the other options, so fewer published benchmarks use it."
        ),
        has_dispersion=True,
        has_dispersion_source=(
        "The methods_template of this method states that it includes the D4 dispersion "
        "correction (Müller et al., J. Chem. Phys. 2023, 158, 014103)"),
    ),
    "wb97x-v": MethodSpec(
        name="wb97x-v", display="ωB97X-V", kind="dft", pyscf_xc="wb97x-v",
        default_basis="def2-tzvp", basis_fixed=False, density_fitting=False,
        density_fitting_source="The workbench chose exact Coulomb and exchange for non-composite "
        "methods; provisional",
        density_fitting_provisional=True,
        gpu_enabled=True,
        gpu_source=f"{PROBE} (probe 3): GPU energy, gradient and Hessian run; the GPU energy "
        "matches the CPU to 6e-9 hartree",
        methods_template="The electronic structure method was ωB97X-V {cite:wb97xv} "
        "{cite:libxc}, including its VV10 nonlocal correlation {cite:vv10}, in the {basis} "
        "basis set {cite:def2}",
        citations=("wb97xv", "libxc", "vv10", "def2"),
        source="Mardirossian and Head-Gordon, Phys. Chem. Chem. Phys. 2014, 16, 9904; added "
        "at the project lead's request on 2026-11-23 for researchers with a GPU",
        notes=(
            "Its developers, and an independent assessment on the GMTKN55 benchmark "
            "(Najibi and Goerigk, 2018), found it accurate and robust. Optimisations and "
            "frequencies need an NVIDIA GPU, because the CPU engine has no gradients for it, while "
            "single-point energies also run on the CPU. Without a GPU, choose "
            "ωB97X-3c."
        ),
        cpu_gradients=False,
        cpu_gradients_source=f"{PROBE} (probe 3): PySCF 2.15.1 raises NotImplementedError "
        "for the ωB97X-V CPU gradient",
    ),
    "hf": MethodSpec(
        name="hf", display="Hartree-Fock", kind="hf", pyscf_xc=None,
        default_basis="def2-tzvp", basis_fixed=False, density_fitting=False,
        density_fitting_source="The workbench chose exact Coulomb and exchange; provisional",
        density_fitting_provisional=True,
        gpu_enabled=True,
        gpu_source="On the water fixture in def2-SVP, GPU Hartree-Fock agrees with the CPU to "
        "1.7e-11 hartree in energy, 6.9e-7 hartree/bohr in gradient, 0.002 cm-1 in frequencies "
        "and 0.0005 km/mol in IR intensities (engine tests "
        "test_gpu_and_cpu_frequencies_and_intensities_agree_in_def2_svp and "
        "test_gpu_frequency_job_records_the_cpu_residual_gradient_in_def2_svp; "
        "docs/evidence/2026-11-23-gpu-agreement)",
        methods_template="The electronic structure method was restricted Hartree-Fock in "
        "the {basis} basis set {cite:def2}",
        citations=("def2",),
        source=_DEFS_TABLE,
        notes=(
            "Hartree-Fock includes no electron correlation, so its energies and "
            "frequencies are less accurate than the other options. It is mainly "
            "useful for teaching and for checking results."
        ),
    ),
}

BASIS_DISPLAY: dict[str, str] = {
    "def2-svp": "def2-SVP", "def2-tzvp": "def2-TZVP", "def2-tzvpp": "def2-TZVPP",
    "def2-qzvp": "def2-QZVP", "def2-mtzvpp": "def2-mTZVPP", "grimme vdzp": "vDZP",
}

_METHOD_ALIASES: dict[str, str] = {}
for _spec in METHODS.values():
    _METHOD_ALIASES[_spec.name.lower()] = _spec.name
    _METHOD_ALIASES[_spec.display.lower()] = _spec.name


def canonical_method_name(text: str) -> str | None:
    """Map a canonical or display method name, in any case, to the canonical name."""
    return _METHOD_ALIASES.get(text.strip().lower())


def method_display(method: str, basis: str) -> str:
    """The level of theory as researchers write it: "r2SCAN-3c" for a composite method, whose
    basis set is part of the method, and "B3LYP-D3(BJ)/def2-TZVP" or "HF/def2-SVP" otherwise."""
    from .basis import display_name

    spec = METHODS.get(method)
    if spec is None:
        return f"{method}/{basis}"
    if spec.kind == "composite-3c":
        return spec.display
    name = "HF" if spec.kind == "hf" else spec.display
    return f"{name}/{BASIS_DISPLAY.get(basis) or display_name(basis)}"
