from collections.abc import Mapping
from dataclasses import dataclass
from typing import Any, Literal

from .errors import SettingError, UnknownMethodError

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
    # The engine patch (core/patches.py) the method needs on the GPU, or None. Without its
    # record the method runs on the CPU (gpu_enabled_with).
    gpu_patch: str | None = None
    has_dispersion_source: str = ""
    # True when methods_template already says which effective core potentials the method uses,
    # so the methods paragraph does not add a sentence about them.
    template_states_ecp: bool = False
    # The UV-Vis method this ground-state method resolves to, or None when the UV-Vis step
    # refuses it, in which case uv_vis_refusal says why.
    uv_vis: str | None = None
    uv_vis_refusal: str = ""
    # The NMR method this ground-state method resolves to, or None when the NMR step refuses it,
    # in which case nmr_refusal says why.
    nmr: str | None = None
    nmr_refusal: str = ""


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
        gpu_enabled=True,
        gpu_patch="gpu4pyscf-3c-gcp",
        gpu_source="GPU4PySCF 1.9.2 raises 'Only wb97x-3c is supported' for r2SCAN-3c "
        f"({PROBE}); the engine image backports pyscf/gpu4pyscf#1032, which adds its D4 "
        "dispersion and gCP correction (docs/decisions.md). On water and aspirin the GPU and "
        "CPU energies agree to 2e-11 hartree and the gradients to 3e-6 hartree/bohr (engine "
        "tests in tests/engine/test_engine_r2scan3c_gpu.py; "
        "docs/evidence/2026-12-08-r2scan3c-gpu)",
        methods_template="The electronic structure method was r2SCAN-3c {cite:r2scan3c}, "
        "which combines the r2SCAN functional {cite:r2scan} with the D4 dispersion correction "
        "{cite:d4} and the geometrical counterpoise correction gCP {cite:gcp} in the "
        "def2-mTZVPP basis set, with density fitting of the Coulomb term",
        citations=("r2scan3c", "r2scan", "d4", "gcp"),
        source=f"Grimme et al., J. Chem. Phys. 2021, 154, 064103; {_DEFS_TABLE}",
        notes=(
            "This is the default, a fast all-round method for geometries, "
            "frequencies and energies."
        ),
        hessian_grid_level=5,
        hessian_grid_level_source="PySCF 2.15.1 (pyscf/hessian/rks.py, _check_mgga_grids) "
        f"warns '{MGGA_HESSIAN_GRID_WARNING}' when a meta-GGA Hessian runs below grid level "
        "5; workbench default for r2SCAN-3c frequency tasks, provisional until a chemist "
        f"reviews it ({_DEFS_TABLE})",
        has_dispersion=True,
        has_dispersion_source=(
        "The methods_template of this method states that it includes the D4 dispersion "
        "correction (Grimme et al., J. Chem. Phys. 2021, 154, 064103)"),
        uv_vis_refusal=(
            "r2SCAN-3c is a meta-GGA without exact exchange, a class that underestimates "
            "excitation energies; in the probe of 2026-11-27 it ran slowest and least "
            "reliably, 44 s and unconverged roots against 9 s for PBE0"
        ),
        nmr_refusal=(
            "r2SCAN-3c cannot run the shieldings: neither engine has a shielding code for "
            "meta-GGA functionals; in the probe of 2026-11-27 pyscf-properties raised "
            "NotImplementedError('meta-GGA')"
        ),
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
        uv_vis="b3lyp",
        nmr="b3lyp",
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
        uv_vis="pbe0",
        nmr="pbe0",
    ),
    "pbe0-d3zero": MethodSpec(
        name="pbe0-d3zero", display="PBE0-D3(0)", kind="dft", pyscf_xc="pbe0-d3zero",
        default_basis="def2-tzvp", basis_fixed=False, density_fitting=False,
        density_fitting_source="The workbench chose exact Coulomb and exchange for non-composite "
        "methods; provisional",
        density_fitting_provisional=True,
        gpu_enabled=True,
        gpu_source="On water, the GPU total energy matches the CPU's to 1e-8 hartree and its "
        "dispersion energy to 1e-10 hartree (engine test tests/engine/"
        "test_engine_pbe0_d3zero.py, run on an RTX 3070 on 2026-12-23)",
        methods_template="The electronic structure method was PBE0 {cite:pbe0} {cite:libxc}, "
        "with the D3 dispersion correction with zero damping {cite:d3}, in the {basis} basis "
        "set {cite:def2}",
        citations=("pbe0", "libxc", "d3", "def2"),
        source="QM/MM design of 2026-12-08, decision 8: the published cross-program QM/MM "
        "comparison (Sun and Ryde, J. Chem. Theory Comput. 2025, 21, 7711) used "
        "PBE0-D3(0)/6-31G*; PySCF 2.15.1 accepts xc=\"pbe0-d3zero\" "
        "(docs/evidence/2026-12-08-qmmm-probe, item 4)",
        notes=(
            "PBE0 with the original zero-damped D3 correction, offered so results can be "
            "compared with published work that used it. For new work, PBE0-D3(BJ) is the "
            "usual choice."
        ),
        has_dispersion=True,
        has_dispersion_source=(
        "The method is PBE0 with the D3 dispersion correction and zero damping, as its "
        "methods_template states"),
        uv_vis="pbe0",
        nmr="pbe0",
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
        source="Müller, Hansen and Grimme, J. Chem. Phys. 2023, 158, 014103; offered as "
        f"an option, provisional ({_DEFS_TABLE}; docs/decisions.md)",
        notes=(
            "This range-separated hybrid runs on both the CPU and the GPU. It uses "
            "a compact basis set designed for it, which keeps it cheap. It is newer"
            " than the other options, so fewer published benchmarks use it."
        ),
        has_dispersion=True,
        has_dispersion_source=(
        "The methods_template of this method states that it includes the D4 dispersion "
        "correction (Müller et al., J. Chem. Phys. 2023, 158, 014103)"),
        uv_vis="wb97x-3c",
        nmr_refusal=(
            "ωB97X-3c cannot run the shieldings: its vDZP basis replaces the core electrons of "
            "carbon and heavier atoms with effective core potentials, which removes the core "
            "contribution to the shielding; in the probe of 2026-11-27 the methane carbon "
            "shielding was 4.6 ppm against 195.6 ppm for B3LYP"
        ),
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
        source="Mardirossian and Head-Gordon, Phys. Chem. Chem. Phys. 2014, 16, 9904; "
        "offered for researchers with a GPU",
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
        uv_vis_refusal=(
            "ωB97X-V cannot run its excitations: the CPU code cannot build its VV10 "
            "response, PySCF 2.15.1 `get_ab` raises NotImplementedError, so the "
            "CPU-against-GPU test cannot run"
        ),
        nmr_refusal=(
            "ωB97X-V cannot run the shieldings: neither engine includes the VV10 term in the "
            "shielding response"
        ),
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
        uv_vis="hf",
        nmr="hf",
    ),
}

_GPU_EVIDENCE = ("tests/engine/test_engine_excited_gpu.py; "
                 "docs/evidence/2026-11-28-uv-vis-gpu-agreement")


def _gpu_source(basis: str, approximations: str, de: str, df: str, triplet_de: str) -> str:
    return (f"Engine tests test_gpu_and_cpu_excitations_agree_in_the_gas_phase and "
            f"test_gpu_and_cpu_triplet_excitations_agree_in_the_gas_phase (formaldehyde, "
            f"pyridine and ethylene in {basis}, {approximations}, singlets and triplets): largest "
            f"differences {de} eV and {df} for singlets and {triplet_de} eV for triplets, whose "
            f"oscillator strengths are zero on both devices ({_GPU_EVIDENCE})")


def _pcm_gpu_source(basis: str, approximations: str, de: str, df: str, triplet_de: str) -> str:
    return (f"Engine tests test_gpu_and_cpu_excitations_agree_in_iefpcm_ethanol and "
            f"test_gpu_and_cpu_triplet_excitations_agree_in_iefpcm_ethanol (formaldehyde, "
            f"pyridine and ethylene in {basis}, {approximations}, singlets and triplets, "
            f"non-equilibrium IEF-PCM ethanol): largest differences {de} eV and {df} for "
            f"singlets and {triplet_de} eV for triplets, whose oscillator strengths are zero on "
            f"both devices ({_GPU_EVIDENCE})")


_YANAI = "Yanai, Tew and Handy, Chem. Phys. Lett. 2004, 393, 51; design 2026-11-28 section 2.2"
_JACQUEMIN = ("Jacquemin, Wathelet, Perpète and Adamo, J. Chem. Theory Comput. 2009, 5, 2420; "
              "design section 2.2")
_DESIGN = "Design section 2.2"


@dataclass(frozen=True)
class UvVisMethod:
    name: str
    display: str
    kind: Literal["composite-3c", "dft", "hf"]
    pyscf_xc: str | None
    default_basis: str
    basis_fixed: bool
    # True for B3LYP and PBE0, whose charge-transfer underestimate triggers the Λ warning.
    global_hybrid: bool
    citations: tuple[str, ...]
    source: str
    notes: str
    # True only when the GPU-against-CPU engine test passes (test_engine_excited_gpu.py).
    gpu_enabled: bool
    gpu_source: str
    pcm_gpu_enabled: bool
    pcm_gpu_source: str


def _uv(name, display, kind, xc, basis, fixed, hybrid, citations, source, notes, gpu, pcm_gpu):
    """gpu and pcm_gpu: (enabled, source) from the GPU-against-CPU engine tests."""
    return UvVisMethod(
        name=name, display=display, kind=kind, pyscf_xc=xc, default_basis=basis,
        basis_fixed=fixed, global_hybrid=hybrid, citations=citations, source=source,
        notes=notes, gpu_enabled=gpu[0], gpu_source=gpu[1], pcm_gpu_enabled=pcm_gpu[0],
        pcm_gpu_source=pcm_gpu[1],
    )


UV_VIS_METHODS: dict[str, UvVisMethod] = {m.name: m for m in (
    _uv("cam-b3lyp", "CAM-B3LYP", "dft", "camb3lyp", "def2-tzvp", False, False,
        ("camb3lyp", "libxc"), _YANAI,
        "This range-separated hybrid is the default because it handles charge-transfer and "
        "Rydberg excitations better than global hybrids. For ordinary valence excitations it "
        "tends to give somewhat higher energies than PBE0.",
        (True, _gpu_source("def2-SVP", "TDDFT and TDA", "3.27e-6", "3.28e-6", "2.95e-6")),
        (True, _pcm_gpu_source("def2-SVP", "TDDFT and TDA", "1.43e-5", "3.35e-6", "1.62e-5"))),
    _uv("pbe0", "PBE0", "dft", "pbe0", "def2-tzvp", False, True, ("pbe0", "libxc"), _JACQUEMIN,
        "This global hybrid is often close to measured band maxima for valence excitations of "
        "organic molecules. It underestimates charge-transfer excitations; the workbench warns "
        "when a state looks like one.",
        (True, _gpu_source("def2-SVP", "TDDFT and TDA", "1.82e-5", "9.22e-7", "1.97e-5")),
        (True, _pcm_gpu_source("def2-SVP", "TDDFT and TDA", "1.95e-5", "2.34e-6", "2.52e-5"))),
    _uv("b3lyp", "B3LYP", "dft", "b3lyp", "def2-tzvp", False, True, ("b3lyp", "lyp", "libxc"),
        _JACQUEMIN,
        "This is the most widely used global hybrid, useful for comparison with published work. "
        "It underestimates charge-transfer excitations; the workbench warns when a state looks "
        "like one.",
        (True, _gpu_source("def2-SVP", "TDDFT and TDA", "1.77e-5", "7.45e-6", "1.76e-5")),
        (True, _pcm_gpu_source("def2-SVP", "TDDFT and TDA", "3.20e-5", "2.12e-6", "3.26e-5"))),
    _uv("wb97x-3c", "ωB97X-3c", "composite-3c", "wb97x-3c", "grimme vdzp", True, False,
        ("wb97x3c", "wb97xv"), _DESIGN,
        "This is a quick screening option. Its compact basis set has no diffuse functions, and "
        "the workbench has found no published excitation benchmark of it.",
        (True, _gpu_source("vDZP", "TDDFT and TDA", "2.97e-5", "7.09e-6", "2.90e-5")),
        (True, _pcm_gpu_source("vDZP", "TDDFT and TDA", "3.49e-5", "5.85e-6", "3.69e-5"))),
    _uv("hf", "Hartree-Fock", "hf", None, "def2-tzvp", False, False, (), _DESIGN,
        "Hartree-Fock (CIS or TDHF) includes no electron correlation and overestimates "
        "excitation energies by about 1 eV or more. It is useful for teaching.",
        (True, _gpu_source("def2-SVP", "TDHF and CIS", "7.61e-6", "3.30e-6", "8.44e-6")),
        (True, _pcm_gpu_source("def2-SVP", "TDHF and CIS", "8.55e-6", "5.28e-6", "1.76e-5"))),
)}

# Ground-state methods the UV-Vis step refuses, with the reason shown to the researcher.
UV_VIS_REFUSED: dict[str, str] = {
    name: spec.uv_vis_refusal for name, spec in METHODS.items() if spec.uv_vis is None
}


@dataclass(frozen=True)
class NmrMethod:
    name: str
    display: str
    kind: Literal["dft", "hf"]
    pyscf_xc: str | None
    default_basis: str
    citations: tuple[str, ...]
    source: str
    notes: str
    # False when the GPU engine has no shielding code for the method.
    gpu_supported: bool
    # True only when the GPU-against-CPU engine test passes (test_engine_nmr_gpu.py).
    gpu_enabled: bool
    gpu_source: str


_NMR_GPU_SOURCE = ("Engine tests test_gpu_and_cpu_isotropic_shieldings_agree_to_1e_3_ppm and "
                   "test_gpu_and_cpu_tensors_agree_to_1e_3_ppm_for_acetone (methane and acetone, "
                   "def2-SVP and pcSseg-1): largest difference {d} ppm "
                   "(docs/evidence/2026-11-28-nmr-gpu-agreement)")

NMR_METHODS: dict[str, NmrMethod] = {m.name: m for m in (
    NmrMethod(
        name="b3lyp", display="B3LYP", kind="dft", pyscf_xc="b3lyp", default_basis="pcsseg-2",
        citations=("b3lyp", "lyp", "libxc"),
        source="Lodewyk, Siebert and Tantillo, Chem. Rev. 2012, 112, 1839; design 2026-11-28 "
        "section 3.2",
        notes="This global hybrid is the default because it is the functional most often used "
        "for computed 1H and 13C shifts of organic molecules, so its results compare directly "
        "with published work. The workbench uses the Libxc definition with VWN-RPA correlation.",
        gpu_supported=True, gpu_enabled=True, gpu_source=_NMR_GPU_SOURCE.format(d="2.34e-4"),
    ),
    NmrMethod(
        name="pbe0", display="PBE0", kind="dft", pyscf_xc="pbe0", default_basis="pcsseg-2",
        citations=("pbe0", "libxc"), source="Design 2026-11-28 section 3.2",
        notes="This global hybrid is a common alternative to B3LYP for shieldings.",
        gpu_supported=True, gpu_enabled=True, gpu_source=_NMR_GPU_SOURCE.format(d="2.19e-4"),
    ),
    NmrMethod(
        name="cam-b3lyp", display="CAM-B3LYP", kind="dft", pyscf_xc="camb3lyp",
        default_basis="pcsseg-2", citations=("camb3lyp", "libxc"),
        source="Cohen et al., Molecules 2023, 28, 2449; design section 3.2",
        notes="This range-separated hybrid runs on the CPU only, because the GPU engine has no "
        "shielding code for range-separated functionals.",
        gpu_supported=False, gpu_enabled=False,
        gpu_source="GPU4PySCF 1.9.2 asserts 'The module of NMR shielding does not support "
        "range-separated functional yet' (probe of 2026-11-27, probe-gpu.txt), so this method "
        "runs on the CPU",
    ),
    NmrMethod(
        name="hf", display="Hartree-Fock", kind="hf", pyscf_xc=None, default_basis="pcsseg-2",
        citations=(), source="Design section 3.1",
        notes="Hartree-Fock includes no electron correlation; its shieldings are useful for "
        "teaching and for comparison.",
        gpu_supported=False, gpu_enabled=False,
        gpu_source="GPU4PySCF 1.9.2's shielding code reads mf._numint, which a Hartree-Fock "
        "object lacks ('RHF' object has no attribute '_numint'; probe of 2026-11-27), so "
        "Hartree-Fock shieldings run on the CPU",
    ),
)}

# Ground-state methods the NMR step refuses, with the reason shown to the researcher.
NMR_REFUSED: dict[str, str] = {
    name: spec.nmr_refusal for name, spec in METHODS.items() if spec.nmr is None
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


def property_method_name(text: str, *, table: Mapping[str, Any], refused: Mapping[str, str],
                         field: str, step: str) -> tuple[str, str | None]:
    """(step method name, resolution note) for a step method or a ground-state method name in
    any case. field is the MethodSpec attribute that maps a ground-state method to the step's
    method ("uv_vis" or "nmr"); step names the step in messages ("excitations", "shieldings").
    The note says "B3LYP-D3(BJ) resolves to B3LYP ..." when dispersion was removed.
    Raises SettingError for a refused method, with its reason, and UnknownMethodError otherwise."""
    key = text.strip().lower()
    for m in table.values():
        if key in (m.name, m.display.lower()):
            return m.name, None
    ground = canonical_method_name(text)
    if ground is not None:
        spec = METHODS[ground]
        target = getattr(spec, field)
        if target is None:
            raise SettingError(refused[ground])
        m = table[target]
        note = None
        if spec.has_dispersion and m.name != ground:
            what = "excitation energies" if step == "excitations" else step
            note = (
                f"{spec.display} resolves to {m.display} for the {step}, because an "
                "empirical dispersion term depends only on the nuclear positions and does not "
                f"change {what} (design section 1.3)"
            )
        return m.name, note
    label = "UV-Vis" if field == "uv_vis" else "NMR"
    raise UnknownMethodError(
        f"unknown {label} method {text!r}; available methods: {', '.join(sorted(table))}"
    )


def uv_vis_method_name(text: str) -> tuple[str, str | None]:
    """(UV-Vis method name, resolution note) for a UV-Vis or ground-state name in any case."""
    return property_method_name(text, table=UV_VIS_METHODS, refused=UV_VIS_REFUSED,
                                field="uv_vis", step="excitations")


def nmr_method_name(text: str) -> tuple[str, str | None]:
    """(NMR method name, resolution note) for an NMR or ground-state name in any case."""
    return property_method_name(text, table=NMR_METHODS, refused=NMR_REFUSED, field="nmr",
                                step="shieldings")


def gpu_enabled_with(spec: MethodSpec, patch_names) -> bool:
    """Whether the method runs on the GPU with the engine patches whose names are given: it is
    enabled on the GPU, and the patch it needs there, if any, is among them."""
    return spec.gpu_enabled and (spec.gpu_patch is None or spec.gpu_patch in patch_names)


def gpu_patch_missing(spec: MethodSpec) -> str:
    """Why a method that needs an engine patch on the GPU runs on the CPU without it."""
    return (f"{spec.display} runs on the GPU only with the engine image's GPU4PySCF patch "
            f"{spec.gpu_patch}, which the installed GPU4PySCF lacks, so it runs on the CPU")
