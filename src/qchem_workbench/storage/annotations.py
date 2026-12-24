"""The researcher's data for a job's spectra. The IR record holds measured peaks, a measured trace
and the chosen scale factor and line width, saved from the job page's IR tab or with
`qcw jobs peaks`. The UV-Vis record holds measured bands, a measured trace, the broadening width,
the energy shift and the chosen axis, saved from the job page's UV-Vis view or with
`qcw jobs uv-vis-bands`.

The records are saved as <job folder>/researcher/ir.json and <job folder>/researcher/uv-vis.json
and replaced atomically on every save. They are the researcher's data, so a re-run job starts
without them. The project archive includes them, because the archive takes each job folder's
files as they are (storage/archive.py).
"""

import math
import threading
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from ..core.spectrum import DEFAULT_FWHM_EV, UvVisDisplay
from ..jobs.model import Route
from .base import CorruptRecord
from .files import replace_text

RESEARCHER_DIR = "researcher"
IR_FILE = "ir.json"
UV_VIS_FILE = "uv-vis.json"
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
    """The record holds more peaks, bands or trace points than a saved record may."""


def check_size(peaks: int, trace_points: int, *, kind: Literal["ir", "uv-vis"] = "ir") -> None:
    """Refuse more than MAX_PEAKS peaks (bands, for UV-Vis) or a trace of more than
    MAX_TRACE_POINTS points."""
    what = "peaks" if kind == "ir" else "bands"
    if peaks > MAX_PEAKS:
        raise RecordTooLarge(f"the record has {peaks} measured {what}; a job may save at most "
                             f"{MAX_PEAKS} {what}")
    if trace_points > MAX_TRACE_POINTS:
        cut = "400-4000 cm-1" if kind == "ir" else "190-800 nm"
        raise RecordTooLarge(f"the measured trace has {trace_points} points; a job may save a "
                             f"trace of at most {MAX_TRACE_POINTS} points, so thin it or cut it "
                             f"to {cut} first")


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


def _now() -> datetime:
    """The time a save is stamped with; tests replace it to put two saves in one clock tick."""
    return datetime.now(UTC)


class _RecordStore:
    """A researcher record of one job, saved as <job folder>/researcher/<file>."""

    model: type[BaseModel]
    file: str
    what: str  # how messages name the data: "IR" or "UV-Vis"

    def __init__(self, job_folder: Path):
        self.path = Path(job_folder) / RESEARCHER_DIR / self.file

    def _load(self):
        try:
            text = self.path.read_text(encoding="utf-8")
        except FileNotFoundError:
            return None
        try:
            return self.model.model_validate_json(text)
        except ValueError as exc:
            raise CorruptRecord(f"{self.path} is not a readable {self.what} record: "
                                f"{exc}") from exc

    def save(self, record: BaseModel, base: object = ANY_BASE):
        """Replace the record and return it as saved. With `base`, the save goes ahead only while
        the saved record's updated_at is still `base` (None: nothing saved yet); otherwise it
        raises StaleRecord, so a save from one window never overwrites a later save from another.
        The store stamps updated_at itself, under the lock, with a time later than the previous
        save's: two saves within one tick of the system clock would otherwise share a stamp, and
        a stale save naming that stamp would be accepted."""
        with _lock(self.path):
            current = self._load()
            saved_at = current.updated_at if current else None
            if base is not ANY_BASE and saved_at != base:
                raise StaleRecord(
                    f"another window or the command line saved this job's {self.what} data "
                    "after it was read; read it again and repeat the change")
            stamp = _now()
            if saved_at is not None and stamp <= saved_at:
                stamp = saved_at + timedelta(microseconds=1)
            record = record.model_copy(update={"updated_at": stamp})
            self.path.parent.mkdir(exist_ok=True)
            replace_text(self.path, record.model_dump_json(indent=1) + "\n")
            return record


class IrAnnotationStore(_RecordStore):
    """The IR record of the job whose folder is `job_folder`."""

    model = IrAnnotations
    file = IR_FILE
    what = "IR"

    def load(self) -> IrAnnotations | None:
        """The saved record, or None when the researcher has saved none. A file that cannot be
        read as a record raises CorruptRecord naming the file."""
        return self._load()


# The UV-Vis record ------------------------------------------------------------------------------

MIN_FWHM_EV, MAX_FWHM_EV = 0.01, 2.0
MAX_SHIFT_EV = 3.0


def check_fwhm_ev(value: float) -> float:
    if not (math.isfinite(value) and MIN_FWHM_EV <= value <= MAX_FWHM_EV):
        raise ValueError(f"the broadening width must be between {MIN_FWHM_EV:g} and "
                         f"{MAX_FWHM_EV:g} eV; {value:g} eV was given")
    return value


def check_shift_ev(value: float) -> float:
    if not (math.isfinite(value) and -MAX_SHIFT_EV <= value <= MAX_SHIFT_EV):
        raise ValueError(f"the energy shift must be between -{MAX_SHIFT_EV:g} and "
                         f"{MAX_SHIFT_EV:g} eV; {value:g} eV was given")
    return value


FWHM_EV_DESCRIPTION = ("Gaussian broadening width (full width at half maximum) in eV, between "
                       "0.01 and 2.")
SHIFT_EV_DESCRIPTION = ("Uniform energy shift in eV added to every excitation energy, between -3 "
                        "and 3: an empirical adjustment, which every export and the methods "
                        "paragraph state.")
FWHM_EV_LIMITS = {"minimum": MIN_FWHM_EV, "maximum": MAX_FWHM_EV}
SHIFT_EV_LIMITS = {"minimum": -MAX_SHIFT_EV, "maximum": MAX_SHIFT_EV}
AXIS_DESCRIPTION = ("The axis the job page draws the spectrum on: wavelength in nm, energy in eV "
                    "or wavenumber in cm-1.")


class Band(BaseModel):
    """A measured absorption maximum: its wavelength, its molar absorption coefficient when the
    researcher has one, and a label."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    wavelength_nm: float = Field(gt=0, le=5000, allow_inf_nan=False, description="nm")
    epsilon: float | None = Field(default=None, ge=0, allow_inf_nan=False, description=(
        "Molar absorption coefficient ε in L mol-1 cm-1; null when it was not measured."))
    label: str = Field(default="", max_length=MAX_LABEL_CHARS)


class UvVisTrace(BaseModel):
    """A measured UV-Vis spectrum as the researcher loaded it: wavelengths in nm and the file's
    own values (absorbance, ε in L mol-1 cm-1, or log10 ε)."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    name: str = Field(max_length=MAX_LABEL_CHARS, description="The file the trace came from.")
    kind: Literal["absorbance", "epsilon", "log-epsilon"]
    x_nm: list[Annotated[FiniteFloat, Field(gt=0)]]
    y: list[FiniteFloat]

    @model_validator(mode="after")
    def _shape(self) -> "UvVisTrace":
        if len(self.x_nm) != len(self.y):
            raise ValueError(f"the measured trace has {len(self.x_nm)} wavelengths but "
                             f"{len(self.y)} values")
        check_size(0, len(self.x_nm), kind="uv-vis")
        return self


class UvVisAnnotations(BaseModel):
    """researcher/uv-vis.json: the researcher's UV-Vis data for one job."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    schema_version: Literal[1] = 1
    bands: list[Band] = Field(default_factory=list)
    trace: UvVisTrace | None = None
    fwhm_ev: float = Field(default=DEFAULT_FWHM_EV, description=FWHM_EV_DESCRIPTION,
                           json_schema_extra=FWHM_EV_LIMITS)
    shift_ev: float = Field(default=0.0, description=SHIFT_EV_DESCRIPTION,
                            json_schema_extra=SHIFT_EV_LIMITS)
    axis: Literal["nm", "ev", "cm-1"] = Field(default="nm", description=AXIS_DESCRIPTION)
    updated_at: datetime | None = Field(default=None, description=(
        "When the record was last saved; null for a job without saved UV-Vis data."))
    route: Route | None = None
    actor: str | None = None

    @field_validator("fwhm_ev")
    @classmethod
    def _fwhm(cls, value: float) -> float:
        return check_fwhm_ev(value)

    @field_validator("shift_ev")
    @classmethod
    def _shift(cls, value: float) -> float:
        return check_shift_ev(value)

    @model_validator(mode="after")
    def _size(self) -> "UvVisAnnotations":
        check_size(len(self.bands), 0, kind="uv-vis")
        return self

    @property
    def display(self) -> UvVisDisplay:
        """The width and shift the job page draws the spectrum with."""
        return UvVisDisplay(fwhm_ev=self.fwhm_ev, shift_ev=self.shift_ev)


class UvVisAnnotationStore(_RecordStore):
    """The UV-Vis record of the job whose folder is `job_folder`."""

    model = UvVisAnnotations
    file = UV_VIS_FILE
    what = "UV-Vis"

    def load(self) -> UvVisAnnotations | None:
        """The saved record, or None when the researcher has saved none. A file that cannot be
        read as a record raises CorruptRecord naming the file."""
        return self._load()


# The NMR records --------------------------------------------------------------------------------

NMR_FILE = "nmr.json"
MAX_MEASURED_SHIFTS = 1000
MIN_SHIFT_PPM, MAX_SHIFT_PPM = -50.0, 400.0
SET_ATOMS_REFUSED = ("Atom numbers differ between candidates, so measured shifts for a set cannot "
                     "name atoms.")


class MeasuredShiftIn(BaseModel):
    """A measured shift: its value in ppm, the atoms it belongs to (0-based; empty when it is
    not assigned) and a label."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    value_ppm: float = Field(allow_inf_nan=False)
    atoms: list[Annotated[int, Field(ge=0)]] = Field(default_factory=list, max_length=300)
    label: str = Field(default="", max_length=100)

    @field_validator("value_ppm")
    @classmethod
    def _range(cls, value: float) -> float:
        if not MIN_SHIFT_PPM <= value <= MAX_SHIFT_PPM:
            raise ValueError(f"a measured shift must be between {MIN_SHIFT_PPM:g} and "
                             f"{MAX_SHIFT_PPM:g} ppm, not {value:g}")
        return value


def _empty_measured() -> dict[str, list[MeasuredShiftIn]]:
    return {"H": [], "C": []}


def _check_measured(measured: dict[str, list[MeasuredShiftIn]]) -> None:
    for nucleus, values in measured.items():
        if len(values) > MAX_MEASURED_SHIFTS:
            raise RecordTooLarge(f"{len(values)} measured {nucleus} shifts is more than "
                                 f"{MAX_MEASURED_SHIFTS}, the most a record holds")


class NmrAnnotations(BaseModel):
    """researcher/nmr.json: the researcher's NMR data for one job: measured shifts, merges and
    splits of the equivalence groups, and the conversion chosen on the NMR view."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    schema_version: Literal[1] = 1
    measured: dict[Literal["H", "C"], list[MeasuredShiftIn]] = Field(
        default_factory=_empty_measured)
    merges: list[list[Annotated[int, Field(ge=0)]]] = Field(default_factory=list,
                                                            max_length=300)
    splits: list[Annotated[int, Field(ge=0)]] = Field(default_factory=list, max_length=300)
    reference: str = Field(default="auto", pattern=r"^(auto|tms|regression|published:[\w.-]+)$",
                           description="The conversion: auto, tms, regression or "
                                       "published:<id>.")
    nucleus_view: Literal["H", "C"] = "H"
    updated_at: datetime | None = Field(default=None, description=(
        "When the record was last saved; null for a job without saved NMR data."))
    route: Route | None = None
    actor: str | None = None

    @model_validator(mode="after")
    def _size(self) -> "NmrAnnotations":
        _check_measured(self.measured)
        return self


class NmrSetAnnotations(BaseModel):
    """The researcher's NMR data for one NMR set: measured shifts without atom numbers, which
    differ between candidates, and the conversion chosen on the set's NMR view."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    schema_version: Literal[1] = 1
    measured: dict[Literal["H", "C"], list[MeasuredShiftIn]] = Field(
        default_factory=_empty_measured)
    reference: str = Field(default="auto", pattern=r"^(auto|tms|regression|published:[\w.-]+)$")
    updated_at: datetime | None = None
    route: Route | None = None
    actor: str | None = None

    @model_validator(mode="after")
    def _no_atoms(self) -> "NmrSetAnnotations":
        _check_measured(self.measured)
        if any(m.atoms for values in self.measured.values() for m in values):
            raise ValueError(SET_ATOMS_REFUSED)
        return self


class NmrAnnotationStore(_RecordStore):
    """The NMR record of the job whose folder is `job_folder`."""

    model = NmrAnnotations
    file = NMR_FILE
    what = "NMR"

    def load(self) -> NmrAnnotations | None:
        return self._load()


class NmrSetAnnotationStore(_RecordStore):
    """The NMR record of a job set, saved as <project>/sets/researcher/<set id>-nmr.json: in a
    folder of its own, because the index reads every JSON file in sets/ as a set record."""

    model = NmrSetAnnotations
    file = NMR_FILE
    what = "NMR"

    def __init__(self, project_folder: Path, set_id: str):
        self.path = Path(project_folder) / "sets" / RESEARCHER_DIR / f"{set_id}-nmr.json"

    def load(self) -> NmrSetAnnotations | None:
        return self._load()


class ReactionSetAnnotations(BaseModel):
    """The researcher's display choices for one reaction set: the thermochemistry, the standard
    state, the Wigner correction and the energy unit (core/reaction_sets.py, Choices)."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    schema_version: Literal[1] = 1
    thermo: Literal["rrho", "qrrho"] = "rrho"
    standard_state: Literal["1atm", "1M"] = "1atm"
    wigner: bool = False
    unit: Literal["kj", "kcal"] = "kj"
    updated_at: datetime | None = None
    route: Route | None = None
    actor: str | None = None


class ReactionSetAnnotationStore(_RecordStore):
    """The reaction record of a job set, saved as <project>/sets/researcher/<set id>-reaction.json,
    beside the NMR set records."""

    model = ReactionSetAnnotations
    file = "reaction.json"
    what = "reaction set"

    def __init__(self, project_folder: Path, set_id: str):
        self.path = Path(project_folder) / "sets" / RESEARCHER_DIR / f"{set_id}-reaction.json"

    def load(self) -> ReactionSetAnnotations | None:
        return self._load()
