"""The workbench's fitted NMR regressions, and published regressions at matching levels.

``data/nmr_regressions.json`` is written by
``python -m qchem_workbench.validation report --nmr-regressions`` from a workstation or full
validation run (tier C against DELTA50's measured shifts), and names the report, engine image,
workbench version and profile it came from. A fit σ = m·δ_exp + b converts a shielding to a shift
as δ = (σ − b)/m. A regression applies to a result only when its levels match, including the
versions of PySCF, pyscf-properties and basis-set-exchange that each level records, whichever
image or environment ran it (docs/decisions.md, "NMR references and their programs", the
paragraph on regressions and engines).
Every regression is provisional until the chemist collaborator reviews it.

``data/published_nmr_regressions.toml`` holds published regressions with their sources and the
program their authors used. It holds none yet, because no published regression found so far was
fitted at a geometry level the workbench runs (docs/decisions.md, "NMR references and their
programs").
"""

import json
import tomllib
from dataclasses import dataclass
from pathlib import Path
from typing import Literal

from .nmr_level import NmrLevel, same_level

DATA_DIR = Path(__file__).parent / "data"
REGRESSIONS_FILE = DATA_DIR / "nmr_regressions.json"
PUBLISHED_REGRESSIONS_FILE = DATA_DIR / "published_nmr_regressions.toml"
SCHEMA = "qcw.nmr-regressions.v1"

Nucleus = Literal["H", "C"]


class RegressionFileError(ValueError):
    """The regression file exists but cannot be read."""


@dataclass(frozen=True)
class Regression:
    level: NmrLevel
    nucleus: Nucleus
    slope: float
    intercept: float
    rmsd_ppm: float
    loo_rmsd_ppm: float
    probe_rmsd_ppm: float | None
    n: int
    source: str
    provisional: bool
    image_digest: str
    workbench_version: str
    profile: str


def load_regressions(path: Path = REGRESSIONS_FILE) -> list[Regression]:
    """The fitted regressions; [] before the first fit."""
    path = Path(path)
    if not path.is_file():
        return []
    try:
        document = json.loads(path.read_text(encoding="utf-8"))
        if document.get("schema") != SCHEMA:
            raise RegressionFileError(
                f"{path}: expected schema {SCHEMA}, found {document.get('schema')}")
        source = (f"Fitted by the workbench's validation suite against the measured shifts of "
                  f"DELTA50 (Cohen et al., Molecules 2023, 28, 2449); {document['report']}; "
                  f"engine {document['image_digest']}")
        return [Regression(
                    level=NmrLevel.model_validate(r["level"]), nucleus=r["nucleus"],
                    slope=r["slope"], intercept=r["intercept"], rmsd_ppm=r["rmsd_ppm"],
                    loo_rmsd_ppm=r["loo_rmsd_ppm"], probe_rmsd_ppm=r.get("probe_rmsd_ppm"),
                    n=r["n"], source=source, provisional=document["provisional"],
                    image_digest=document["image_digest"],
                    workbench_version=document["workbench_version"],
                    profile=document["profile"])
                for r in document["regressions"]]
    except RegressionFileError:
        raise
    except (ValueError, KeyError, TypeError, AttributeError) as exc:
        raise RegressionFileError(f"{path}: the file is not a readable regression document "
                                  f"({type(exc).__name__}: {exc})") from exc


def regression_for(level: NmrLevel, nucleus: str,
                   path: Path = REGRESSIONS_FILE) -> tuple[Regression | None, str | None]:
    """(regression, None) when one matches the level and the engine versions the level records
    (LEVEL_PACKAGES); (None, plain reason) otherwise. The image or environment does not count:
    the shieldings depend on those packages, not on how they were installed. Both the regression
    and the result must record the versions."""
    at_level = [r for r in load_regressions(path)
                if r.nucleus == nucleus and same_level(r.level, level, versions=False)]
    if not at_level:
        return None, (f"The workbench has not fitted a regression for {level.label()} "
                      "yet.")
    for r in at_level:
        if r.level.engine_versions and r.level.engine_versions == level.engine_versions:
            return r, None
    fitted = ", ".join(f"{k} {v}" for k, v in at_level[0].level.engine_versions) or "not recorded"
    return None, (f"The workbench's regression for {level.label()} was fitted with other "
                  f"versions of PySCF, pyscf-properties or basis-set-exchange ({fitted}), so "
                  "it is not used for this result.")


@dataclass(frozen=True)
class PublishedRegression:
    id: str
    level: NmrLevel
    nucleus: Nucleus
    slope: float
    intercept: float
    source: str
    citation: str
    program: str


def load_published(path: Path = PUBLISHED_REGRESSIONS_FILE) -> list[PublishedRegression]:
    path = Path(path)
    if not path.is_file():
        return []
    rows = tomllib.loads(path.read_text(encoding="utf-8")).get("regression", [])
    return [PublishedRegression(
                id=r["id"], nucleus=r["nucleus"], slope=r["slope"], intercept=r["intercept"],
                source=r["source"], citation=r["citation"], program=r["program"],
                level=NmrLevel(geometry_method=r["geometry_method"],
                               geometry_basis=r["geometry_basis"],
                               geometry_grid_level=r.get("geometry_grid_level"),
                               nmr_method=r["nmr_method"], nmr_basis=r["nmr_basis"],
                               nmr_grid_level=r.get("nmr_grid_level")))
            for r in rows]


def published_regressions(level: NmrLevel, nucleus: str,
                          path: Path = PUBLISHED_REGRESSIONS_FILE) -> list[PublishedRegression]:
    """The published regressions fitted at exactly this geometry level and shielding level, in
    the file's order. Each records the program its authors used."""
    return [r for r in load_published(path) if r.nucleus == nucleus and same_level(r.level, level)]
