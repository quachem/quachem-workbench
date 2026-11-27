"""The workbench's own frequency scale factors, fitted by validation tier C.

``data/frequency_scale_factors.json`` is written by
``python -m qchem_workbench.validation report --scale-factors`` from a workstation or full
validation run, and names the report, engine image, workbench version and profile it came from.
Every factor is provisional until the chemist collaborator reviews it (spec section 4,
chemistry defaults table).
"""

import json
from dataclasses import dataclass
from pathlib import Path

SCALE_FACTORS_FILE = Path(__file__).parent / "data" / "frequency_scale_factors.json"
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
        source = (f"Fitted by validation tier C against Shimanouchi's fundamentals "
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
