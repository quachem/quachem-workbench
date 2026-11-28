"""The researcher's IR data for a job: measured peaks, a measured trace and the chosen scale factor
and line width, saved from the job page's IR tab or with `qcw jobs peaks`.

The record is saved as <job folder>/researcher/ir.json and replaced atomically on every save. It is
the researcher's data, so a re-run job starts without it. The project archive includes it, because
the archive takes each job folder's files as they are (storage/archive.py).
"""

import threading
from datetime import datetime
from pathlib import Path
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

from ..jobs.model import Route
from .base import CorruptRecord
from .files import replace_text

RESEARCHER_DIR = "researcher"
IR_FILE = "ir.json"
MAX_PEAKS = 2000
MAX_TRACE_POINTS = 20_000
MAX_LABEL_CHARS = 200
FiniteFloat = Annotated[float, Field(allow_inf_nan=False)]


# save(record) without a base replaces whatever is saved.
ANY_BASE = object()
_LOCKS: dict[str, threading.Lock] = {}
_LOCKS_LOCK = threading.Lock()


def _lock(path: Path) -> threading.Lock:
    with _LOCKS_LOCK:
        return _LOCKS.setdefault(str(path), threading.Lock())


class StaleRecord(Exception):
    """The saved record changed after the caller read it."""


class RecordTooLarge(ValueError):
    """The record holds more peaks or trace points than a saved record may."""


def check_size(peaks: int, trace_points: int) -> None:
    """Refuse more than MAX_PEAKS peaks or a trace of more than MAX_TRACE_POINTS points."""
    if peaks > MAX_PEAKS:
        raise RecordTooLarge(f"the record has {peaks} measured peaks; a job may save at most "
                             f"{MAX_PEAKS} peaks")
    if trace_points > MAX_TRACE_POINTS:
        raise RecordTooLarge(f"the measured trace has {trace_points} points; a job may save a "
                             f"trace of at most {MAX_TRACE_POINTS} points, so thin it or cut it "
                             "to 400-4000 cm-1 first")


class Peak(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    wavenumber: float = Field(gt=0, lt=10000, allow_inf_nan=False, description="cm-1")
    label: str = Field(default="", max_length=MAX_LABEL_CHARS)
    intensity: Literal["vs", "s", "m", "w", "vw", "br"] | None = Field(default=None, description=(
        "The intensity letter of the peak table: very strong, strong, medium, weak, very weak, "
        "or br for broad."))


class Trace(BaseModel):
    """A measured spectrum as the researcher loaded it: wavenumbers in cm-1 and the file's own
    values."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    name: str = Field(max_length=MAX_LABEL_CHARS, description="The file the trace came from.")
    kind: Literal["absorbance", "transmittance"]
    x: list[FiniteFloat]
    y: list[FiniteFloat]

    @model_validator(mode="after")
    def _shape(self) -> "Trace":
        if len(self.x) != len(self.y):
            raise ValueError(f"the measured trace has {len(self.x)} wavenumbers but "
                             f"{len(self.y)} values")
        check_size(0, len(self.x))
        return self


class IrAnnotations(BaseModel):
    """researcher/ir.json: the researcher's IR data for one job."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    schema_version: Literal[1] = 1
    peaks: list[Peak] = Field(default_factory=list)
    trace: Trace | None = None
    scale_factor: float | None = Field(default=None, gt=0, le=2, allow_inf_nan=False)
    fwhm: float | None = Field(default=None, gt=0, le=500, allow_inf_nan=False,
                               description="Line width (full width at half maximum) in cm-1.")
    updated_at: datetime | None = Field(default=None, description=(
        "When the record was last saved; null for a job without saved IR data."))
    route: Route | None = None
    actor: str | None = None

    @model_validator(mode="after")
    def _size(self) -> "IrAnnotations":
        check_size(len(self.peaks), 0)
        return self


class IrAnnotationStore:
    """The IR record of the job whose folder is `job_folder`."""

    def __init__(self, job_folder: Path):
        self.path = Path(job_folder) / RESEARCHER_DIR / IR_FILE

    def load(self) -> IrAnnotations | None:
        """The saved record, or None when the researcher has saved none. A file that cannot be
        read as a record raises CorruptRecord naming the file."""
        try:
            text = self.path.read_text(encoding="utf-8")
        except FileNotFoundError:
            return None
        try:
            return IrAnnotations.model_validate_json(text)
        except ValueError as exc:
            raise CorruptRecord(f"{self.path} is not a readable IR record: {exc}") from exc

    def save(self, record: IrAnnotations, base: object = ANY_BASE) -> None:
        """Replace the record. With `base`, the save goes ahead only while the saved record's
        updated_at is still `base` (None: nothing saved yet); otherwise it raises StaleRecord, so
        a save from one window never overwrites a later save from another."""
        with _lock(self.path):
            if base is not ANY_BASE:
                current = self.load()
                saved_at = current.updated_at if current else None
                if saved_at != base:
                    raise StaleRecord(
                        "another window or the command line saved this job's IR data after it "
                        "was read; read it again and repeat the change")
            self.path.parent.mkdir(exist_ok=True)
            replace_text(self.path, record.model_dump_json(indent=1) + "\n")
