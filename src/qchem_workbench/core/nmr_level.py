"""The level of an NMR calculation: what a TMS reference and a fitted regression must match
before the workbench converts a job's shieldings to shifts with them (docs/decisions.md,
"NMR references")."""

from pydantic import BaseModel, ConfigDict

from .basis import display_name
from .calculation import ResolvedCalculation
from .engine_commits import REPOSITORY_PACKAGES, UNKNOWN_COMMIT, known
from .methods import METHODS, NMR_METHODS, method_display
from .result import Result

TMS_SMILES = "C[Si](C)(C)C"
TMS_FORMULA = "C4H12Si"

# The engine packages whose versions decide a shielding: PySCF (with its Libxc), the shielding
# code of pyscf-properties, and the basis-set definitions. The GPU packages do not count, because
# the GPU-against-CPU engine test bounds the difference between the devices.
LEVEL_PACKAGES = ("pyscf", "pyscf-properties", "basis-set-exchange")


class NmrLevel(BaseModel):
    model_config = ConfigDict(frozen=True)

    geometry_method: str
    geometry_basis: str
    geometry_grid_level: int | None  # None for Hartree-Fock
    nmr_method: str
    nmr_basis: str
    nmr_grid_level: int | None  # None for Hartree-Fock
    # Sorted (package, version) pairs of LEVEL_PACKAGES; empty before a job has run.
    engine_versions: tuple[tuple[str, str], ...] = ()
    # Sorted (package, commit) pairs of the packages installed from a repository
    # (core/engine_commits.py), "unknown" when the result records none; empty before a job has
    # run.
    engine_commits: tuple[tuple[str, str], ...] = ()

    def commits_known(self) -> bool:
        """Whether the level names the commit of every repository package."""
        found = dict(self.engine_commits)
        return all(known(found.get(name)) for name in REPOSITORY_PACKAGES)

    def label(self) -> str:
        """For example "B3LYP/pcSseg-2 at r2SCAN-3c structures"."""
        nmr = NMR_METHODS[self.nmr_method].display
        return (f"{nmr}/{display_name(self.nmr_basis)} at "
                f"{method_display(self.geometry_method, self.geometry_basis)} structures")


def _level(calc: ResolvedCalculation, versions: tuple[tuple[str, str], ...],
           commits: tuple[tuple[str, str], ...] = ()) -> NmrLevel:
    if calc.nmr is None:
        raise ValueError("the calculation has no NMR step")
    method = calc.value("method")
    nmr_method = calc.nmr["method"].value
    return NmrLevel(
        geometry_method=method, geometry_basis=calc.value("basis"),
        geometry_grid_level=None if METHODS[method].kind == "hf" else calc.value("grid_level"),
        nmr_method=nmr_method, nmr_basis=calc.nmr["basis"].value,
        nmr_grid_level=(None if NMR_METHODS[nmr_method].kind == "hf"
                        else calc.nmr["grid_level"].value),
        engine_versions=versions, engine_commits=commits)


def level_of_calculation(calc: ResolvedCalculation) -> NmrLevel:
    return _level(calc, ())


def level_of_result(result: Result) -> NmrLevel:
    """The level a result's shieldings were computed at, with its engine versions."""
    prov = result.provenance
    calc = ResolvedCalculation(task=prov.task, settings=prov.settings, nmr=prov.settings_nmr)
    versions = tuple(sorted((k, v) for k, v in prov.engine_versions.items()
                            if k in LEVEL_PACKAGES))
    commits = tuple((k, prov.engine_commits.get(k, UNKNOWN_COMMIT)) for k in REPOSITORY_PACKAGES)
    return _level(calc, versions, commits)


def same_level(a: NmrLevel, b: NmrLevel, *, versions: bool = True) -> bool:
    """Equal methods, basis sets and grid levels; with ``versions``, engine versions and the
    commits of repository packages count when both levels have versions, and a commit that
    either level lacks is no match. The device never counts."""
    fields = ("geometry_method", "geometry_basis", "geometry_grid_level", "nmr_method",
              "nmr_basis", "nmr_grid_level")
    if any(getattr(a, f) != getattr(b, f) for f in fields):
        return False
    if not versions or not (a.engine_versions and b.engine_versions):
        return True
    return same_engine(a, b)


def same_engine(a: NmrLevel, b: NmrLevel) -> bool:
    """Equal engine versions and equal, known commits of the repository packages."""
    return (a.engine_versions == b.engine_versions and a.commits_known() and b.commits_known()
            and a.engine_commits == b.engine_commits)


def engine_mismatch(result_level: NmrLevel, other: NmrLevel, what: str) -> str:
    """Why `what` (a TMS reference or a regression) at the same methods does not apply to a
    result: the result or `what` does not record its pyscf-properties commit, or they ran other
    package versions or commits."""
    if not result_level.commits_known():
        return (f"This result does not record which commit of pyscf-properties computed its "
                f"shieldings, because it ran before the workbench recorded it, so {what} is "
                "not matched to it. Run the job again to convert its shieldings to shifts.")
    if not other.commits_known():
        return (f"{what[0].upper()}{what[1:]} does not record which commit of pyscf-properties "
                "computed it, so it is not used.")
    versions = ", ".join([f"{k} {v}" for k, v in other.engine_versions]
                         + [f"{k} commit {v}" for k, v in other.engine_commits])
    return (f"{what[0].upper()}{what[1:]} was computed with other versions or commits of "
            f"PySCF, pyscf-properties or basis-set-exchange ({versions}), so it is not used for "
            "this result.")
