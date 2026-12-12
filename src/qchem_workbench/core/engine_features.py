"""Features that need a newer engine package than the runner's version floor (docs/decisions.md,
"Cluster software on Slurm"). The engine image pins versions that have every feature; a
cluster's own environment may not. The runner refuses a job that needs a missing feature before
any calculation runs, and the target's environment lists what its versions lack."""

from dataclasses import dataclass

from .calculation import ResolvedCalculation


@dataclass(frozen=True)
class FeatureFloor:
    key: str
    package: str
    version: str
    message: str


# PySCF 2.15 added the PCM `solvent` setter that sets eps and eps_optical from its solvent table
# (pyscf/solvent/pcm.py, _set_solvent) and the optical dielectric constant that non-equilibrium
# excitations use. Before 2.15, `with_solvent.solvent` sets nothing and every solvent would be
# water.
UV_VIS_SOLVENT = FeatureFloor(
    "uv-vis-solvent", "pyscf", "2.15",
    "UV-Vis spectra with a solvent need PySCF 2.15 or later, which sets the solvent's dielectric "
    "constants by name and has the optical one that non-equilibrium excitations use")

FLOORS = (UV_VIS_SOLVENT,)


def _version(text: str | None) -> tuple[int, ...]:
    from ..runner.envcheck import version_tuple

    return version_tuple(text or "0")


def missing_features(versions: dict[str, str]) -> list[FeatureFloor]:
    """The features the installed versions lack."""
    return [f for f in FLOORS if _version(versions.get(f.package)) < _version(f.version)]


def calculation_needs(calc: ResolvedCalculation) -> list[FeatureFloor]:
    """The features of FLOORS a calculation uses."""
    needs = []
    if calc.uv_vis is not None and calc.uv_vis["solvent"].value is not None:
        needs.append(UV_VIS_SOLVENT)
    return needs


def refusal(calc: ResolvedCalculation, versions: dict[str, str]) -> str | None:
    """Why the installed versions cannot run the calculation, or None."""
    missing = {f.key for f in missing_features(versions)}
    for feature in calculation_needs(calc):
        if feature.key in missing:
            return (f"{feature.message}, and this environment has {feature.package} "
                    f"{versions.get(feature.package, 'missing')}.")
    return None
