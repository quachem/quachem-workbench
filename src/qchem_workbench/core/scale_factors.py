"""The workbench's own frequency scale factors, fitted by validation tier C.

``data/frequency_scale_factors.json`` is written by
``python -m qchem_workbench.validation report --scale-factors`` from a workstation or full
validation run, and names the report, engine image, workbench version and profile it came from.
Every factor is provisional until the chemist collaborator reviews it (spec section 4,
chemistry defaults table).

``data/published_scale_factors.toml`` holds published factors with their sources, which the
validation report shows beside the fitted ones and the job page offers (``published_factors``).
``factors_for_job`` gives the job page both: the fitted factor only when it was fitted on the
result's engine image, and the published factors for the job's method and basis set.
"""

import json
import logging
import tomllib
from dataclasses import dataclass, field
from pathlib import Path
from typing import Literal

DATA_DIR = Path(__file__).parent / "data"
SCALE_FACTORS_FILE = DATA_DIR / "frequency_scale_factors.json"
PUBLISHED_FACTORS_FILE = DATA_DIR / "published_scale_factors.toml"
FITTED_CITATION = "the workbench's validation"
log = logging.getLogger("qchem_workbench.scale_factors")
SCHEMA = "qcw.frequency-scale-factors.v1"


class ScaleFactorError(ValueError):
    """The scale factor file is missing or malformed, or its factor does not apply to the job."""


@dataclass(frozen=True)
class ScaleFactor:
    method: str
    basis: str
    factor: float
    relative_factor: float
    n_fundamentals: int
    rms_residual_cm1: float
    source: str
    provisional: bool = True
    image_digest: str = ""
    workbench_version: str = ""
    profile: str = ""


def load_scale_factors(path: Path = SCALE_FACTORS_FILE) -> dict[tuple[str, str], ScaleFactor]:
    """Return the fitted factors keyed by (method, basis); empty before the first fit.

    A file that exists but cannot be read as a scale factor document raises ScaleFactorError
    with the file's path.
    """
    path = Path(path)
    if not path.is_file():
        return {}
    try:
        document = json.loads(path.read_text(encoding="utf-8"))
        if document.get("schema") != SCHEMA:
            raise ScaleFactorError(
                f"{path}: expected schema {SCHEMA}, found {document.get('schema')}")
        source = (f"Fitted by the workbench's validation suite against Shimanouchi's fundamentals "
                  f"(NSRDS-NBS 39); {document['report']}; engine image "
                  f"{document['image_digest']}")
        return {(f["method"], f["basis"]): ScaleFactor(
                    method=f["method"], basis=f["basis"], factor=f["factor"],
                    relative_factor=f["relative_factor"], n_fundamentals=f["n_fundamentals"],
                    rms_residual_cm1=f["rms_residual_cm1"], source=source,
                    provisional=document["provisional"], image_digest=document["image_digest"],
                    workbench_version=document["workbench_version"],
                    profile=document["profile"])
                for f in document["factors"]}
    except ScaleFactorError:
        raise
    except (ValueError, KeyError, TypeError, AttributeError) as exc:
        raise ScaleFactorError(f"{path}: the file is not a readable scale factor document "
                               f"({type(exc).__name__}: {exc})") from exc


def check_scale_factor(method: str, basis: str, image_digest: str,
                       path: Path = SCALE_FACTORS_FILE) -> ScaleFactor:
    """Return the factor for (method, basis) when it was fitted on ``image_digest``.

    Raises ScaleFactorError when the file is missing or malformed, has no factor for the
    method and basis, or was fitted on another engine image. The returned factor keeps its
    ``provisional`` flag for the caller to show.
    """
    path = Path(path)
    if not path.is_file():
        raise ScaleFactorError(
            f"no scale factor file at {path}; run the validation suite's report command with "
            "--scale-factors on a workstation or full run")
    factors = load_scale_factors(path)
    if (method, basis) not in factors:
        raise ScaleFactorError(f"no fitted factor for {method}/{basis} in {path}")
    factor = factors[(method, basis)]
    if factor.image_digest != image_digest:
        raise ScaleFactorError(f"the factor for {method}/{basis} was fitted on image "
                               f"{factor.image_digest}, not {image_digest}")
    return factor


@dataclass(frozen=True)
class PublishedFactor:
    """A published fundamental-frequency scale factor, labelled as its source labels the model
    chemistry, with the program its authors computed the frequencies with."""

    method: str
    basis: str
    label: str
    factor: float
    source: str
    citation: str
    program: str
    relative_factor: float | None = None


def _published(path: Path = PUBLISHED_FACTORS_FILE) -> list[PublishedFactor]:
    rows = tomllib.loads(Path(path).read_text(encoding="utf-8"))["factor"]
    return [PublishedFactor(method=r["method"], basis=r["basis"], label=r["label"],
                            factor=r["factor"], source=r["source"], citation=r["citation"],
                            program=r["program"],
                            relative_factor=r.get("relative_factor")) for r in rows]


def published_factors(method: str, basis: str,
                      path: Path = PUBLISHED_FACTORS_FILE) -> list[PublishedFactor]:
    """The published factors for (method, basis), in the file's order. The file holds only
    published values whose source names the program, which each entry records as provenance
    (docs/decisions.md, "Scale factors on the IR tab (provisional)")."""
    return [f for f in _published(path) if f.method == method and f.basis == basis]


@dataclass(frozen=True)
class OfferedFactor:
    factor: float
    label: str
    source: str
    citation: str
    provisional: bool
    kind: Literal["fitted", "published"]


@dataclass(frozen=True)
class JobScaleFactors:
    fitted: OfferedFactor | None
    fitted_note: str | None
    published: list[OfferedFactor] = field(default_factory=list)


def factors_for_job(method: str, basis: str, image_digest: str,
                    path: Path | None = None,
                    published_path: Path | None = None) -> JobScaleFactors:
    """The factors the job page offers for a result of (method, basis) from the engine image
    ``image_digest``: the workbench's fitted factor when ``check_scale_factor`` accepts it, with
    a plain-language note when it does not, and the published factors. Every offered factor is
    provisional until the chemist collaborator reviews it."""
    from .methods import METHODS

    path = SCALE_FACTORS_FILE if path is None else Path(path)
    published_path = PUBLISHED_FACTORS_FILE if published_path is None else Path(published_path)
    display = METHODS[method].display if method in METHODS else method
    fitted, note = None, None
    try:
        factors = load_scale_factors(path)
    except ScaleFactorError as exc:
        log.warning("the fitted scale factors cannot be read: %s", exc)
        factors, note = {}, ("The workbench's fitted factors cannot be read, so none is offered; "
                             "the service log names the problem.")
    if note is None:
        found = factors.get((method, basis))
        if found is None:
            note = f"The workbench has not fitted a factor for {display} yet."
        elif found.image_digest != image_digest:
            note = (f"The workbench's factor for {display} was fitted with another engine "
                    "image, so it is not used for this result."
                    if not image_digest.startswith("environment:") else
                    f"The workbench's factor for {display} was fitted with the engine image, "
                    "and none has been fitted with this environment's package versions, so "
                    "it is not used for this result.")
        else:
            fitted = OfferedFactor(factor=found.factor, label=display, source=found.source,
                                   citation=FITTED_CITATION, provisional=found.provisional,
                                   kind="fitted")
    published = [OfferedFactor(factor=f.factor, label=f.label,
                               source=f"{f.source}; computed with {f.program}",
                               citation=f.citation, provisional=True, kind="published")
                 for f in published_factors(method, basis, published_path)]
    return JobScaleFactors(fitted=fitted, fitted_note=note, published=published)


@dataclass(frozen=True)
class StartingFactor:
    """The factor a job's spectrum uses before the researcher chooses one, and where it comes
    from, as the header of a frequencies file names it."""

    factor: float
    kind: Literal["saved", "fitted", "published", "unscaled"]
    source: str


UNSCALED_SOURCE = "unscaled; no factor is saved with the job or offered for its level of theory"


def starting_factor(saved: float | None, offers: JobScaleFactors | None) -> StartingFactor:
    """The factor of one job by the rule the IR tab, the job set page and the download for a
    paper share (docs/decisions.md, "Scale factors on the IR tab (provisional)"): the factor
    saved with the job, otherwise the workbench's factor fitted on the job's engine image,
    otherwise the first published factor for its method and basis set, otherwise 1 (unscaled).
    startingFactorFor in web/app/src/chem/startingFactor.ts applies the same rule, and tests
    check both against tests/fixtures/starting-factor.json."""
    if saved is not None:
        return StartingFactor(saved, "saved", "saved with the job by the researcher")
    if offers is not None and offers.fitted is not None:
        f = offers.fitted
        return StartingFactor(f.factor, "fitted",
                              f"fitted by the workbench's validation for {f.label} on the engine "
                              "image that computed this result"
                              f"{', provisional' if f.provisional else ''}")
    if offers is not None and offers.published:
        f = offers.published[0]
        return StartingFactor(f.factor, "published",
                              f"published by {f.citation} for {f.label}"
                              f"{', provisional' if f.provisional else ''}")
    return StartingFactor(1.0, "unscaled", UNSCALED_SOURCE)


def common_factor(starts: list[StartingFactor]) -> float | None:
    """The one factor that several jobs drawn together use: their starting factor when every job
    starts with the same one, and None when they differ (the caller then draws them unscaled).
    The job set page (commonFactor in startingFactor.ts) and the set's spectra.csv use it."""
    factors = {s.factor for s in starts}
    return next(iter(factors)) if len(factors) == 1 else None
