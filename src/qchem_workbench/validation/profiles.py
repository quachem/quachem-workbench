"""Validation profiles: which molecules, methods and subsets a run covers.

``smoke`` checks the pipeline end to end in a few jobs. ``workstation`` is sized for one
workstation with an 8 GB GPU: every tier A0 and tier C job, tier A1 and tier B for every GMTKN55
subset with the two 3c methods, and tier B with the four def2-TZVP methods on the subsets of 26
atoms or fewer. ``full`` adds Amino20x4 (up to 36 atoms) for the def2-TZVP methods and the
PBE0-D3(BJ)/def2-QZVP reproduction on every subset; it runs locally over several nights, or on
a cluster once the Slurm executor (Plan 3) exists. Workbench choices, provisional.

``QUEUED_LARGE`` defines tier B on larger molecules (validation/large.py): the GMTKN55 subsets
PCONF21 and MCONF, L7 and S30L. No profile runs it yet; it is sized for a data-centre GPU.
"""

from dataclasses import dataclass

ALL_METHODS = ("r2scan-3c", "wb97x-3c", "b3lyp-d3bj", "pbe0-d3bj", "wb97x-v", "hf")
SMALL_SUBSETS = ("ISO34", "TAUT15", "ACONF", "SCONF", "BUT14DIOL")
ALL_SUBSETS = SMALL_SUBSETS + ("Amino20x4",)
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
class Profile:
    name: str
    a0_molecules: tuple[str, ...] | None  # None: every molecule in data/a0.toml
    a0_methods: tuple[str, ...]
    psi4_cases: tuple[str, ...] | None  # None: every case in data/a0.toml
    gmtkn: tuple[GmtknPlan, ...]
    c_molecules: tuple[str, ...] | None  # None: every molecule in the Shimanouchi selection
    c_methods: tuple[str, ...]
    # NMR tier A0 (validation/nmr.py): None for every molecule in data/nmr_a0.toml.
    nmr_a0_molecules: tuple[str, ...] | None = None
    nmr_a0_methods: tuple[str, ...] = ("b3lyp", "pbe0")
    # NMR tier C (validation/delta50.py): DELTA50 compound ids, None for every compound, () for
    # none; and the (NMR method, basis) levels at r2SCAN-3c structures, the first the default.
    nmr_c_compounds: tuple[str, ...] | None = ()
    nmr_c_levels: tuple[tuple[str, str], ...] = (("b3lyp", "pcsseg-2"),)


# NMR tier C levels: the default (B3LYP/pcSseg-2) first, then B3LYP/pcSseg-1, PBE0/pcSseg-2
# and CAM-B3LYP/pcSseg-2, all at r2SCAN-3c structures (NMR plan, Task 25). Workbench choice,
# provisional.
NMR_C_LEVELS = (("b3lyp", "pcsseg-2"), ("b3lyp", "pcsseg-1"), ("pbe0", "pcsseg-2"),
                ("cam-b3lyp", "pcsseg-2"))

_R2SCAN_A1 = dict(published_page="r2SCAN-3c", published_column="r2SCAN-3c")
_PBE0_A1 = dict(published_page="PBE0", published_column="D3(BJ)")

PROFILES: dict[str, Profile] = {
    "smoke": Profile(
        name="smoke",
        a0_molecules=("water",),
        a0_methods=("b3lyp-d3bj", "hf"),
        psi4_cases=("scf1", "dft-custom-hybrid-pbe0"),
        gmtkn=(GmtknPlan("r2scan-3c", None, ("ACONF",), first_reactions=1, **_R2SCAN_A1),),
        c_molecules=("water",),
        c_methods=("b3lyp-d3bj",),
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
        nmr_c_compounds=None,
        nmr_c_levels=NMR_C_LEVELS,
    ),
}


# Tier B on larger molecules, defined and queued. The suite can fetch and read these sets
# (validation/large.py), and the validation-status registry lists them for "size:large"; no
# profile runs them until a data-centre GPU run is approved. Workbench choices, provisional.
LARGE_GMTKN_SUBSETS = ("PCONF21", "MCONF")
LARGE_SETS = ("L7", "S30L")
LARGE_METHODS = ("r2scan-3c", "wb97x-3c")
QUEUED_LARGE: tuple[GmtknPlan, ...] = (
    GmtknPlan("r2scan-3c", None, LARGE_GMTKN_SUBSETS, **_R2SCAN_A1),
    GmtknPlan("wb97x-3c", None, LARGE_GMTKN_SUBSETS),
)
