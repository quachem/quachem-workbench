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
    # True when the package must be installed: a missing package then lacks the feature too.
    required: bool = False


# The UV-Vis step was built and checked on PySCF 2.15.1. On PySCF 2.14 its triplet TDA and TDHF
# roots differ from 2.15.1's by electronvolts (the venv-engine job, tests/engine/
# test_engine_excited_stability.py), so the step needs 2.15.
UV_VIS = FeatureFloor(
    "uv-vis", "pyscf", "2.15",
    "UV-Vis spectra need PySCF 2.15 or later, on which the workbench's UV-Vis step was built and "
    "checked; on PySCF 2.14 its triplet excitation energies differ by electronvolts")

# PySCF 2.15 added the PCM `solvent` setter that sets eps and eps_optical from its solvent table
# (pyscf/solvent/pcm.py, _set_solvent) and the optical dielectric constant that non-equilibrium
# excitations use. Before 2.15, `with_solvent.solvent` sets nothing and every solvent would be
# water.
UV_VIS_SOLVENT = FeatureFloor(
    "uv-vis-solvent", "pyscf", "2.15",
    "UV-Vis spectra with a solvent need PySCF 2.15 or later, which sets the solvent's dielectric "
    "constants by name and has the optical one that non-equilibrium excitations use")

# PySCF 2.15 added the composite 3c methods (pyscf/dft/dft3c.py), which r2SCAN-3c and ωB97X-3c
# are built on; PySCF 2.14 has no such module.
COMPOSITE_3C = FeatureFloor(
    "composite-3c", "pyscf", "2.15",
    "r2SCAN-3c and ωB97X-3c need PySCF 2.15 or later, which added the composite 3c methods; "
    "choose another method, such as B3LYP-D3(BJ), on this environment")

# The NMR step was built and checked on PySCF 2.15.1 with pyscf-properties at commit 4eee5a43,
# whose shielding code the CPU path calls (runner/nmr.py). pyscf-properties has no releases on
# PyPI, so any installed version passes.
NMR = FeatureFloor(
    "nmr", "pyscf", "2.15",
    "NMR shieldings need PySCF 2.15 or later, on which the workbench's NMR step was built and "
    "checked")
NMR_PROPERTIES = FeatureFloor(
    "nmr-properties", "pyscf-properties", "0",
    "NMR shieldings need pyscf-properties (github.com/pyscf/properties), which holds the CPU "
    "shielding code", required=True)

FLOORS = (UV_VIS, UV_VIS_SOLVENT, COMPOSITE_3C, NMR, NMR_PROPERTIES)


def _version(text: str | None) -> tuple[int, ...]:
    from ..runner.envcheck import version_tuple

    return version_tuple(text or "0")


def missing_features(versions: dict[str, str]) -> list[FeatureFloor]:
    """The features the installed versions lack. A package that is not installed lacks none
    here, because the environment check reports it (runner/envcheck.py), unless the feature
    requires it."""
    return [f for f in FLOORS
            if (f.required and not versions.get(f.package))
            or (versions.get(f.package) and _version(versions[f.package]) < _version(f.version))]


def calculation_needs(calc: ResolvedCalculation) -> list[FeatureFloor]:
    """The features of FLOORS a calculation uses."""
    from .methods import METHODS

    needs = []
    if METHODS[calc.value("method")].kind == "composite-3c":
        needs.append(COMPOSITE_3C)
    if calc.uv_vis is not None:
        needs.append(UV_VIS)
        if calc.uv_vis["solvent"].value is not None:
            needs.append(UV_VIS_SOLVENT)
    if calc.nmr is not None:
        needs += [NMR, NMR_PROPERTIES]
    return needs


def what_it_has(feature: FeatureFloor, versions: dict[str, str]) -> str:
    """The end of a sentence that says what the environment has of the feature's package."""
    if not versions.get(feature.package):
        return f"this environment does not have {feature.package}"
    return f"this environment has {feature.package} {versions[feature.package]}"


def refusal(calc: ResolvedCalculation, versions: dict[str, str]) -> str | None:
    """Why the installed versions cannot run the calculation, or None."""
    missing = {f.key for f in missing_features(versions)}
    for feature in calculation_needs(calc):
        if feature.key in missing:
            return f"{feature.message}, and {what_it_has(feature, versions)}."
    return None
