"""Validation profiles: which molecules, methods and subsets a run covers.

``smoke`` checks the pipeline end to end in a few jobs. ``workstation`` is sized for one
workstation with an 8 GB GPU: every tier A0 and tier C job, tier A1 and tier B for every GMTKN55
subset with the two 3c methods, and tier B with the four def2-TZVP methods on the subsets of 26
atoms or fewer. ``full`` adds Amino20x4 (up to 36 atoms) for the def2-TZVP methods and the
PBE0-D3(BJ)/def2-QZVP reproduction on every subset; it runs locally over several nights, or on
a cluster once the Slurm executor (Plan 3) exists. The UV-Vis tier ("uv-vis") runs formaldehyde
with CAM-B3LYP in ``smoke`` (tier A0, and tier B in def2-TZVP) and every tier A0 molecule and
method, every tier A1 case and every tier C molecule in the other two profiles, with tier B for
every molecule and the choices the workbench offers: each UV-Vis method in def2-TZVP, the step's
default basis (validation/uvvis.py B_METHODS and B_BASES). The optional profile
``uv-vis-b-all-bases`` runs only UV-Vis tier B, every method in def2-TZVP and def2-TZVPD, the
wider plan of the UV-Vis design; run it with ``--tiers uv-vis``. Workbench choices, provisional.

``barriers`` runs tiers A1 and B on the closed-shell reactions of the seven GMTKN55 barrier
subsets, and ``coverage`` on proton affinities (PA26, cations) and heavier main-group elements
(HEAVY28); run both with ``--tiers gmtkn``.

``metals`` runs tier B on the 41 metal-organic reactions of MOR41 and ``metals-a1`` reproduces
the paper's published def2-QZVPP values on those of up to 60 atoms (validation/tier_metals.py);
run both with ``--tiers metals``.

``ts-search`` measures how often a transition-state search from an imperfect guess finds the
saddle point (validation/ts_search.py); run it with ``--tiers ts-search``.

``QUEUED_LARGE`` defines tier B on larger molecules (validation/large.py): the GMTKN55 subsets
PCONF21 and MCONF, which the profile ``conformers`` runs with the two 3c methods, and L7 and
S30L, which no profile runs yet because they are sized for a data-centre GPU.
"""

from dataclasses import dataclass, replace

from .uvvis import B_ALL_BASES

ALL_METHODS = ("r2scan-3c", "wb97x-3c", "b3lyp-d3bj", "pbe0-d3bj", "wb97x-v", "hf")
SMALL_SUBSETS = ("ISO34", "TAUT15", "ACONF", "SCONF", "BUT14DIOL")
ALL_SUBSETS = SMALL_SUBSETS + ("Amino20x4",)
# The barrier subsets. INV24 reaches 42 atoms, so only the 3c methods run on it; the others have
# systems of up to 23 atoms.
SMALL_BARRIER_SUBSETS = ("BHPERI", "BH76", "BHDIV10", "BHROT27", "PX13", "WCPT18")
BARRIER_SUBSETS = SMALL_BARRIER_SUBSETS + ("INV24",)
COVERAGE_SUBSETS = ("PA26", "HEAVY28")
TZVP_METHODS = ("b3lyp-d3bj", "pbe0-d3bj", "wb97x-v", "hf")
A0_DEVICE_METHODS = ("b3lyp-d3bj", "pbe0-d3bj", "wb97x-3c", "wb97x-v", "hf", "r2scan-3c")


@dataclass(frozen=True)
class GmtknPlan:
    method: str
    basis: str | None  # None: the method's own basis
    subsets: tuple[str, ...]
    # The GMTKN55 results page (functional folder) and column whose per-reaction values tier
    # A1 reproduces; None for a tier B-only plan.
    published_page: str | None = None
    published_column: str | None = None
    first_reactions: int | None = None  # only the first n reactions of each subset (smoke)


@dataclass(frozen=True)
class TsSearchPlan:
    """The transition states a profile searches for, with one method in its default basis."""

    method: str
    subsets: tuple[str, ...]
    max_atoms: int


@dataclass(frozen=True)
class MetalsPlan:
    """One method on the MOR41 reactions (validation/tier_metals.py). ``compare_published``
    adds tier A1, the comparison with the published values of the same method and basis.
    ``max_atoms`` leaves out the reactions with a larger system."""

    method: str
    basis: str | None  # None: the method's own basis
    compare_published: bool = False
    max_atoms: int | None = None


@dataclass(frozen=True)
class Profile:
    name: str
    a0_molecules: tuple[str, ...] | None  # None: every molecule in data/a0.toml
    a0_methods: tuple[str, ...]
    psi4_cases: tuple[str, ...] | None  # None: every case in data/a0.toml
    gmtkn: tuple[GmtknPlan, ...]
    c_molecules: tuple[str, ...] | None  # None: every molecule in the Shimanouchi selection
    c_methods: tuple[str, ...]
    # Tier C's selection of molecules: a file of validation/data.
    c_fundamentals: str = "shimanouchi_fundamentals.toml"
    # UV-Vis (tier "uv-vis"). None means every molecule, method, basis or case the suite has,
    # and () means none. uv_vis_b names tier B's molecules (data/uvvis_quest.toml), and its
    # methods and bases default to validation/uvvis.py B_METHODS and B_BASES, and uv_vis_c
    # names tier C's molecules (data/uvvis_experiment.toml).
    uv_vis_a0_molecules: tuple[str, ...] | None = ()
    uv_vis_a0_methods: tuple[str, ...] | None = ()
    uv_vis_a1_cases: tuple[str, ...] | None = ()
    uv_vis_b: tuple[str, ...] | None = ()
    uv_vis_b_methods: tuple[str, ...] | None = None
    uv_vis_b_bases: tuple[str, ...] | None = None
    uv_vis_c: tuple[str, ...] | None = ()
    # A pilot run (validation run --uv-vis-b-only) times tier B on a few molecules; its results
    # and report say so, so they are never read as the full tier B result.
    pilot: bool = False
    # NMR tier A0 (validation/nmr.py): None for every molecule in data/nmr_a0.toml.
    nmr_a0_molecules: tuple[str, ...] | None = None
    nmr_a0_methods: tuple[str, ...] = ("b3lyp", "pbe0")
    # NMR tier C (validation/delta50.py): DELTA50 compound ids, None for every compound, () for
    # none; and the (NMR method, basis) levels at r2SCAN-3c structures, the first the default.
    nmr_c_compounds: tuple[str, ...] | None = ()
    nmr_c_levels: tuple[tuple[str, str], ...] = (("b3lyp", "pcsseg-2"),)
    # The transition-state search tier (validation/ts_search.py, tier "ts-search").
    ts_search: tuple[TsSearchPlan, ...] = ()
    # The metals tier (validation/tier_metals.py, tier "metals").
    metals: tuple[MetalsPlan, ...] = ()


# NMR tier C levels: the default (B3LYP/pcSseg-2) first, then B3LYP/pcSseg-1, PBE0/pcSseg-2
# and CAM-B3LYP/pcSseg-2, all at r2SCAN-3c structures (NMR plan, Task 25). Workbench choice,
# provisional.
NMR_C_LEVELS = (("b3lyp", "pcsseg-2"), ("b3lyp", "pcsseg-1"), ("pbe0", "pcsseg-2"),
                ("cam-b3lyp", "pcsseg-2"))

_R2SCAN_A1 = dict(published_page="r2SCAN-3c", published_column="r2SCAN-3c")
_PBE0_A1 = dict(published_page="PBE0", published_column="D3(BJ)")


def _gmtkn_profile(name: str, gmtkn: tuple[GmtknPlan, ...]) -> Profile:
    """A profile that runs only tiers A1 and B on GMTKN55 subsets."""
    return Profile(name=name, a0_molecules=(), a0_methods=(), psi4_cases=(), gmtkn=gmtkn,
                   c_molecules=(), c_methods=(), nmr_a0_molecules=(), nmr_a0_methods=())


PROFILES: dict[str, Profile] = {
    # Run with --tiers ts-search. The systems of up to 12 atoms of the barrier subsets.
    "ts-search": replace(_gmtkn_profile("ts-search", ()), ts_search=(
        TsSearchPlan("r2scan-3c", BARRIER_SUBSETS, max_atoms=12),)),
    "barriers": _gmtkn_profile("barriers", (
        GmtknPlan("r2scan-3c", None, BARRIER_SUBSETS, **_R2SCAN_A1),
        GmtknPlan("wb97x-3c", None, BARRIER_SUBSETS),
        GmtknPlan("pbe0-d3bj", "def2-qzvp", SMALL_BARRIER_SUBSETS, **_PBE0_A1),
        *(GmtknPlan(m, "def2-tzvp", SMALL_BARRIER_SUBSETS) for m in TZVP_METHODS),
        # BH76's nucleophilic substitutions start from small anions, which need diffuse
        # functions: PBE0-D3(BJ) in def2-QZVPD beside def2-QZVP shows which of the two the
        # published page used, and def2-TZVPD beside def2-TZVP shows the effect.
        GmtknPlan("pbe0-d3bj", "def2-qzvpd", ("BH76",), **_PBE0_A1),
        *(GmtknPlan(m, "def2-tzvpd", ("BH76",)) for m in TZVP_METHODS),
    )),
    "coverage": _gmtkn_profile("coverage", (
        GmtknPlan("r2scan-3c", None, COVERAGE_SUBSETS, **_R2SCAN_A1),
        GmtknPlan("wb97x-3c", None, COVERAGE_SUBSETS),
        GmtknPlan("pbe0-d3bj", "def2-qzvp", COVERAGE_SUBSETS, **_PBE0_A1),
        *(GmtknPlan(m, "def2-tzvp", COVERAGE_SUBSETS) for m in TZVP_METHODS),
    )),
    # Run with --tiers metals. MOR41's systems reach 120 atoms. HF is left out because a
    # single determinant without correlation describes transition-metal bonding poorly.
    "metals": replace(_gmtkn_profile("metals", ()), metals=(
        MetalsPlan("r2scan-3c", None), MetalsPlan("wb97x-3c", None),
        *(MetalsPlan(m, "def2-tzvp") for m in TZVP_METHODS if m != "hf"))),
    # def2-QZVPP is large, so this profile keeps the 30 reactions whose systems have at most 60
    # atoms. They hold every transition metal of the set except tungsten.
    "metals-a1": replace(_gmtkn_profile("metals-a1", ()), metals=tuple(
        MetalsPlan(m, "def2-qzvpp", compare_published=True, max_atoms=60)
        for m in TZVP_METHODS if m != "hf")),
    # Run with --tiers c: frequencies, structures and entropies of molecules with B, Si, P, Ge,
    # As, Br, Sb and I. The app's scale factors never come from this profile.
    "heavier-elements": replace(
        _gmtkn_profile("heavier-elements", ()), c_molecules=None, c_methods=ALL_METHODS,
        c_fundamentals="shimanouchi_heavier.toml"),
    "smoke": Profile(
        name="smoke",
        a0_molecules=("water",),
        a0_methods=("b3lyp-d3bj", "hf"),
        psi4_cases=("scf1", "dft-custom-hybrid-pbe0"),
        gmtkn=(GmtknPlan("r2scan-3c", None, ("ACONF",), first_reactions=1, **_R2SCAN_A1),),
        c_molecules=("water",),
        c_methods=("b3lyp-d3bj",),
        uv_vis_a0_molecules=("formaldehyde",),
        uv_vis_a0_methods=("cam-b3lyp",),
        uv_vis_a1_cases=("formaldehyde",),
        uv_vis_b=("formaldehyde",),
        uv_vis_b_methods=("cam-b3lyp",),
        uv_vis_b_bases=("def2-tzvp",),
        nmr_a0_molecules=("methane",),
        nmr_a0_methods=("b3lyp",),
        nmr_c_compounds=("acetonitrile", "acetone", "benzene"),
    ),
    "workstation": Profile(
        name="workstation",
        a0_molecules=None,
        a0_methods=A0_DEVICE_METHODS,
        psi4_cases=None,
        gmtkn=(
            GmtknPlan("r2scan-3c", None, ALL_SUBSETS, **_R2SCAN_A1),
            GmtknPlan("wb97x-3c", None, ALL_SUBSETS),
            GmtknPlan("pbe0-d3bj", "def2-qzvp", ("ACONF",), **_PBE0_A1),
            GmtknPlan("b3lyp-d3bj", "def2-tzvp", SMALL_SUBSETS),
            GmtknPlan("pbe0-d3bj", "def2-tzvp", SMALL_SUBSETS),
            GmtknPlan("wb97x-v", "def2-tzvp", SMALL_SUBSETS),
            GmtknPlan("hf", "def2-tzvp", SMALL_SUBSETS),
        ),
        c_molecules=None,
        c_methods=ALL_METHODS,
        uv_vis_a0_molecules=None,
        uv_vis_a0_methods=None,
        uv_vis_a1_cases=None,
        uv_vis_b=None,
        uv_vis_c=None,
        nmr_c_compounds=None,
        nmr_c_levels=NMR_C_LEVELS,
    ),
    "full": Profile(
        name="full",
        a0_molecules=None,
        a0_methods=A0_DEVICE_METHODS,
        psi4_cases=None,
        gmtkn=(
            GmtknPlan("r2scan-3c", None, ALL_SUBSETS, **_R2SCAN_A1),
            GmtknPlan("wb97x-3c", None, ALL_SUBSETS),
            GmtknPlan("pbe0-d3bj", "def2-qzvp", ALL_SUBSETS, **_PBE0_A1),
            GmtknPlan("b3lyp-d3bj", "def2-tzvp", ALL_SUBSETS),
            GmtknPlan("pbe0-d3bj", "def2-tzvp", ALL_SUBSETS),
            GmtknPlan("wb97x-v", "def2-tzvp", ALL_SUBSETS),
            GmtknPlan("hf", "def2-tzvp", ALL_SUBSETS),
        ),
        c_molecules=None,
        c_methods=ALL_METHODS,
        uv_vis_a0_molecules=None,
        uv_vis_a0_methods=None,
        uv_vis_a1_cases=None,
        uv_vis_b=None,
        uv_vis_c=None,
    ),
    # Optional: UV-Vis tier B only, in def2-TZVP and def2-TZVPD. Its def2-TZVP jobs are the
    # workstation profile's, so a run after that one reuses them.
    "uv-vis-b-all-bases": Profile(
        name="uv-vis-b-all-bases",
        a0_molecules=(),
        a0_methods=(),
        psi4_cases=(),
        gmtkn=(),
        c_molecules=(),
        c_methods=(),
        uv_vis_b=None,
        uv_vis_b_bases=B_ALL_BASES,
        nmr_a0_molecules=(),
        nmr_a0_methods=(),
        nmr_c_compounds=None,
        nmr_c_levels=NMR_C_LEVELS,
    ),
}


# Tier B on larger molecules. The suite can fetch and read these sets (validation/large.py), and
# the validation-status registry lists them for "size:large". The profile "conformers" runs the
# GMTKN55 subsets; L7 and S30L wait for a data-centre GPU run. Workbench choices, provisional.
LARGE_GMTKN_SUBSETS = ("PCONF21", "MCONF")
LARGE_SETS = ("L7", "S30L")
LARGE_METHODS = ("r2scan-3c", "wb97x-3c")
QUEUED_LARGE: tuple[GmtknPlan, ...] = (
    GmtknPlan("r2scan-3c", None, LARGE_GMTKN_SUBSETS, **_R2SCAN_A1),
    GmtknPlan("wb97x-3c", None, LARGE_GMTKN_SUBSETS),
)
PROFILES["conformers"] = _gmtkn_profile("conformers", QUEUED_LARGE)
