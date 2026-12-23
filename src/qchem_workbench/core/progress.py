"""The progress of a running job: which stage the runner is in and, for a geometry
optimisation, the step it has reached and how that step went (docs/decisions.md, "Live
progress of running jobs").

The runner appends one JSON line to output/progress.jsonl in the job bundle at each stage change
and after each optimisation step. The file is append-only and holds nothing the result does not
also hold or supersede, so the result and its provenance never depend on it. The service reads
the lines added since its last read while the job runs (read_progress_file) and shows the latest.

This module needs only the standard library and pydantic, so the runner, the executors and the
service share it.
"""

import math
import os
import sys
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, ValidationError, model_validator

from .safe_files import FileRefused, open_regular

PROGRESS_FILE = "progress.jsonl"
# The most a single read takes from the file. A job writes a few hundred bytes per step, so this
# covers thousands of steps; a larger backlog is read over the following polls.
MAX_READ_BYTES = 1 << 20

# scf: the SCF on the starting structure (a single point or a frequency job). optimisation: the
# geometry optimisation; a record without a step marks its start. final_scf: the SCF on the
# optimised structure. hessian: the residual gradient and the Hessian of a frequency job.
# ir_intensities: the dipole derivatives that give the IR intensities. excited_states: the
# UV-Vis step, its own SCF and the excited states (runner/excited.py). nmr: the NMR step, its
# own SCF and the shielding tensors (runner/nmr.py). script: a script job's
# script is running; its records may carry the latest message the script sent through
# qcw_script.progress. ts_hessian: the analytic Hessian at a transition-state guess. ts_search: the
# transition-state search, with a step per evaluation like an optimisation. irc: the intrinsic
# reaction coordinate in both directions. irc_ends: the optimisations of the IRC's two ends.
# scan: a relaxed scan, one constrained optimisation per point (runner/ts.py, irc.py, scan.py).
# relaxation: a periodic job's relaxation, with a step per evaluation; bands: its band path;
# band_gap_step: its hybrid single point (runner/periodic/run.py).
Stage = Literal["scf", "optimisation", "final_scf", "hessian", "ir_intensities",
                "excited_states", "nmr", "script", "ts_hessian", "ts_search", "irc", "irc_ends",
                "scan", "relaxation", "bands", "band_gap_step"]
# Stages whose records carry an optimisation step, an energy and gradient norms.
STEP_STAGES = ("optimisation", "ts_search", "relaxation")
MESSAGE_MAX_CHARS = 200

# The stages each task runs, in the runner's order: runner/run.py runs the optimisation, then the
# SCF on the final structure ("final_scf", or "scf" without an optimisation), then for a
# frequency task runner/frequencies.py reports "hessian" and, once the Hessian's orbital
# response is solved, "ir_intensities". A job with a UV-Vis step then runs "excited_states",
# and a job with an NMR step then runs "nmr".
_PLANNED: dict[str, tuple[Stage, ...]] = {
    "single-point": ("scf",),
    "opt": ("optimisation", "final_scf"),
    "freq": ("scf", "hessian", "ir_intensities"),
    "opt-freq": ("optimisation", "final_scf", "hessian", "ir_intensities"),
    "ts": ("ts_hessian", "ts_search", "final_scf", "hessian", "ir_intensities", "irc",
           "irc_ends"),
    "scan": ("scan",),
    "script": ("script",),
}


def planned_stages(task: str, uv_vis: bool = False, nmr: bool = False) -> tuple[Stage, ...]:
    """The stages a job of this task runs, in order; uv_vis: the job has a UV-Vis step, and nmr:
    an NMR step, which run after the ground-state task in that order. A script job's task is
    "script"."""
    return (_PLANNED[str(task)] + (("excited_states",) if uv_vis else ())
            + (("nmr",) if nmr else ()))


def periodic_stages(task: str, bands: bool = False, band_gap: bool = False) -> tuple[Stage, ...]:
    """The stages of a periodic job, in the runner's order. A relaxation whose last step used the
    final structure's own plane-wave mesh skips final_scf."""
    return (("scf",) if task == "single-point" else ("relaxation", "final_scf")) + (
        (("bands",) if bands else ()) + (("band_gap_step",) if band_gap else ()))


# How many optimisation energies the service keeps for a running job.
TRAIL_ENERGIES = 200


class OptimisationThresholds(BaseModel):
    """The optimiser's convergence thresholds, from the job's resolved opt_convergence setting
    (geomeTRIC's convergence_energy, _grms, _gmax, _drms and _dmax)."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    energy_hartree: float
    rms_gradient_hartree_per_bohr: float
    max_gradient_hartree_per_bohr: float
    rms_displacement_angstrom: float
    max_displacement_angstrom: float

    @classmethod
    def from_setting(cls, opt_convergence: Mapping[str, float]) -> "OptimisationThresholds":
        return cls(energy_hartree=opt_convergence["convergence_energy"],
                   rms_gradient_hartree_per_bohr=opt_convergence["convergence_grms"],
                   max_gradient_hartree_per_bohr=opt_convergence["convergence_gmax"],
                   rms_displacement_angstrom=opt_convergence["convergence_drms"],
                   max_displacement_angstrom=opt_convergence["convergence_dmax"])


class ProgressRecord(BaseModel):
    """One line of output/progress.jsonl."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    schema_version: Literal[1] = 1
    at: datetime = Field(description="When the runner wrote the record (UTC).")
    stage: Stage
    step: int | None = Field(default=None, ge=1, description=(
        "The optimisation step: PySCF's geometry optimisation cycle, which counts each energy "
        "and gradient evaluation geomeTRIC asks for, starting at 1 for the starting structure. "
        "Null outside the optimisation and at its start."))
    energy_hartree: float | None = Field(default=None, description=(
        "The SCF energy at this step's structure."))
    energy_change_hartree: float | None = Field(default=None, description=(
        "This step's energy minus the previous step's; negative when the energy went down. "
        "Null for the first step."))
    max_gradient_hartree_per_bohr: float | None = Field(default=None, description=(
        "The largest per-atom gradient norm, as geomeTRIC's convergence test takes it "
        "(geomeTRIC 1.1.1, geometric/optimize.py, OptObject.calcGradNorm)."))
    rms_gradient_hartree_per_bohr: float | None = Field(default=None, description=(
        "The root mean square of the per-atom gradient norms, as geomeTRIC takes it."))
    thresholds: OptimisationThresholds | None = Field(default=None, description=(
        "The optimiser's convergence thresholds; null outside the optimisation."))
    max_stress_gpa: float | None = Field(default=None, exclude_if=lambda value: value is None,
                                         description=(
        "The largest component of the stress in a cell relaxation, in GPa; absent otherwise."))
    # Left out of the line when null, so a preset job's lines are unchanged.
    message: str | None = Field(default=None, max_length=MESSAGE_MAX_CHARS,
                                exclude_if=lambda value: value is None, description=(
        "The latest message a script job's script sent through qcw_script.progress, at most "
        "200 characters; absent for a preset job's stages."))

    @model_validator(mode="after")
    def _message_only_for_a_script(self) -> "ProgressRecord":
        if self.message is not None and self.stage != "script":
            raise ValueError("only a record of the stage script carries a message")
        return self


@dataclass(frozen=True)
class ProgressTrail:
    """What the service keeps of a running job's progress records, in memory: the latest record,
    when the first record and the latest record's stage were written, and the energies of the
    last TRAIL_ENERGIES optimisation steps. Its size is bounded however long the job runs.

    first_at and stage_started_at are on the service's clock, so the elapsed times the service
    reports are measured on one clock. A record's time is written by the engine's clock, which
    on a remote host can differ from the service's; each read moves the records it brings onto
    the service's clock by taking the newest of them as written when it was read. The times are
    therefore late by at most the time between the engine writing that record and the service
    reading it (one status check)."""

    latest: ProgressRecord
    first_at: datetime
    stage_started_at: datetime
    energies_hartree: tuple[float, ...] = ()

    @staticmethod
    def extend(trail: "ProgressTrail | None", records: Sequence[ProgressRecord],
               read_at: datetime) -> "ProgressTrail | None":
        """The trail with the records of one read, at read_at on the service's clock, added in
        the order the runner wrote them."""
        if not records:
            return trail
        offset = read_at - records[-1].at
        energies = list(trail.energies_hartree) if trail else []
        for record in records:
            at = record.at + offset
            if trail is None:
                trail = ProgressTrail(record, at, at)
            elif record.stage != trail.latest.stage:
                trail = ProgressTrail(record, trail.first_at, at)
            else:
                trail = ProgressTrail(record, trail.first_at, trail.stage_started_at)
            if (record.stage in STEP_STAGES and record.step is not None
                    and record.energy_hartree is not None):
                energies.append(record.energy_hartree)
        return ProgressTrail(trail.latest, trail.first_at, trail.stage_started_at,
                             tuple(energies[-TRAIL_ENERGIES:]))


def gradient_norms(rows: Sequence[Sequence[float]]) -> tuple[float, float]:
    """The RMS and the maximum of the per-atom gradient norms, as geomeTRIC's convergence test
    takes them without constraints (geomeTRIC 1.1.1, geometric/optimize.py,
    OptObject.calcGradNorm: atomgrad = sqrt(sum(g**2, axis=1)); rms = sqrt(mean(atomgrad**2));
    max = max(atomgrad))."""
    norms = [math.sqrt(sum(float(v) ** 2 for v in row)) for row in rows]
    return math.sqrt(sum(n * n for n in norms) / len(norms)), max(norms)


def _utc_now() -> datetime:
    return datetime.now(UTC)


class ProgressWriter:
    """Appends progress records for the runner. It never raises: the first failure to build or
    write a record is written to stderr (the engine log), and the writer then stops, so a full
    disk or a bad value never changes a result or fails a job."""

    def __init__(self, path: Path, clock: Callable[[], datetime] = _utc_now):
        self.path = Path(path)
        self._clock = clock
        self._last_energy: float | None = None
        self.written = 0
        self.failed = False

    def stage(self, stage: Stage) -> None:
        self._write(lambda: ProgressRecord(at=self._clock(), stage=stage))

    def record(self, record: ProgressRecord) -> None:
        """Append a record built elsewhere, such as the stub engine's stand-in stages."""
        self._write(lambda: record)

    def optimisation_step(self, step: int, energy: float, gradient: Sequence[Sequence[float]],
                          opt_convergence: Mapping[str, float],
                          stage: Stage = "optimisation") -> None:
        def build() -> ProgressRecord:
            rms, largest = gradient_norms(gradient)
            value = float(energy)
            change = None if self._last_energy is None else value - self._last_energy
            record = ProgressRecord(
                at=self._clock(), stage=stage, step=step, energy_hartree=value,
                energy_change_hartree=change, max_gradient_hartree_per_bohr=largest,
                rms_gradient_hartree_per_bohr=rms,
                thresholds=OptimisationThresholds.from_setting(opt_convergence))
            self._last_energy = value
            return record

        self._write(build)

    def relaxation_step(self, step: int, energy: float, max_gradient: float,
                        max_stress_gpa: float | None) -> None:
        """A step of a periodic relaxation, with the largest force on a free atom in
        hartree/bohr."""
        def build() -> ProgressRecord:
            change = None if self._last_energy is None else energy - self._last_energy
            record = ProgressRecord(
                at=self._clock(), stage="relaxation", step=step, energy_hartree=energy,
                energy_change_hartree=change, max_gradient_hartree_per_bohr=max_gradient,
                max_stress_gpa=max_stress_gpa)
            self._last_energy = energy
            return record

        self._write(build)

    def _write(self, build: Callable[[], ProgressRecord]) -> None:
        if self.failed:
            return
        try:
            data = (build().model_dump_json() + "\n").encode("utf-8")
            # One write call per record in append mode, so a reader sees whole lines; a line
            # it catches half-written has no newline yet and waits for the next read.
            with open(self.path, "ab") as fh:
                fh.write(data)
            self.written += 1
        except Exception as exc:  # progress must never fail the job
            self.fail(exc)

    def fail(self, exc: Exception) -> None:
        """Stop recording, saying why in the engine log the first time."""
        if not self.failed:
            print(f"[qcw] progress could not be recorded ({type(exc).__name__}: {exc}); the "
                  "job continues without it", file=sys.stderr)
        self.failed = True


def read_progress_file(path: Path, offset: int,
                       max_bytes: int = MAX_READ_BYTES) -> tuple[list[ProgressRecord], int]:
    """The complete records after byte `offset` of a progress file, and the offset after the
    last complete line read. A last line without its newline is still being written and is
    left for the next read; a complete line that is not a valid record is skipped. A missing
    file gives no records; a file shorter than the offset is read again from the start. A
    script job can put anything at the file's name, so a link, a FIFO or another special file
    gives no records and the read never blocks (core/safe_files.py)."""
    try:
        fd = open_regular(Path(path))
    except (FileNotFoundError, FileRefused):
        return [], 0
    try:
        size = os.fstat(fd).st_size
        if size < offset:
            offset = 0
        os.lseek(fd, offset, os.SEEK_SET)
        data = os.read(fd, max_bytes)
    finally:
        os.close(fd)
    return parse_progress(data, offset)


def parse_progress(data: bytes, offset: int) -> tuple[list[ProgressRecord], int]:
    """The complete records in `data`, the bytes of a progress file from byte `offset`, and
    the offset after the last complete line. A remote executor applies the same rules to the
    bytes it reads over its connection."""
    end = data.rfind(b"\n")
    if end < 0:
        return [], offset
    records = []
    for raw in data[:end].split(b"\n"):
        try:
            records.append(ProgressRecord.model_validate_json(raw))
        except ValidationError:
            continue
    return records, offset + end + 1


_STAGE_TEXT: dict[str, str] = {
    "scf": "SCF on the starting structure",
    "optimisation": "optimisation: SCF and gradient on the starting structure",
    "final_scf": "SCF on the optimised structure",
    "hessian": "frequencies (Hessian)",
    "ir_intensities": "IR intensities",
    "excited_states": "UV-Vis excited states",
    "nmr": "NMR shieldings",
    "script": "running your script",
    "ts_hessian": "Hessian at the transition-state guess",
    "ts_search": "transition-state search",
    "irc": "reaction path (IRC) in both directions",
    "irc_ends": "optimisation of the reaction path's ends",
    "scan": "relaxed scan",
    "relaxation": "relaxation: SCF, forces and stress on the starting structure",
    "bands": "band structure",
    "band_gap_step": "hybrid band-gap step",
}


def _sci(value: float) -> str:
    """Two significant figures with a plain exponent: 2.1e-5."""
    mantissa, exponent = f"{abs(value):.1e}".split("e")
    return f"{mantissa}e{int(exponent)}"


def summary(record: ProgressRecord) -> str:
    """The record as one plain line, for the activity lines and the job list."""
    if record.stage == "script" and record.message:
        return f"{_STAGE_TEXT['script']}: {record.message}"
    if record.stage not in STEP_STAGES or record.step is None:
        return _STAGE_TEXT[record.stage]
    name = {"ts_search": "transition-state search"}.get(record.stage, record.stage)
    text = f"{name} step {record.step}"
    if record.energy_hartree is None:
        return text
    text += f": energy {record.energy_hartree:.4f} hartree"
    change = record.energy_change_hartree
    if change == 0:
        text += ", unchanged"
    elif change is not None:
        text += f", {'down' if change < 0 else 'up'} {_sci(change)}"
    if record.max_gradient_hartree_per_bohr is not None:
        text += f"; max gradient {_sci(record.max_gradient_hartree_per_bohr)}"
    if record.max_stress_gpa is not None:
        text += f"; max stress {record.max_stress_gpa:.2f} GPa"
    return text
