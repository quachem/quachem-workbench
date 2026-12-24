"""Routes for transition-state and scan jobs: the saddle point and its IRC path, a normal mode as
an XYZ animation, the IRC and the scan as files, and a transition-state search from a scan
point."""

from typing import Annotated, Literal

from fastapi import APIRouter, Query
from fastapi.responses import Response
from pydantic import BaseModel, ConfigDict, Field

from ..core.calculation import CalculationRequest, Task, resolve
from ..core.errors import InputError
from ..core.result import OptimisationStep, Result
from ..core.stationary import StationaryPoint, stationary_message
from ..core.ts_exports import NoPath, irc_csv, irc_xyz, mode_frames, scan_csv
from ..core.units import HARTREE_TO_KJ_PER_MOL
from ..jobs.manager import InvalidOperation
from ..storage.base import NotFound
from ..storage.paper import marked_stand_in
from .app import Ctx, Who, _checked_id, _submit, errors, finished_result
from .models import MAX_TARGET_NAME_CHARS, SubmissionOut

router = APIRouter(prefix="/api/v1")

STANDALONE_NOTE = ("This transition state is not part of a reaction set, so its IRC ends were "
                   "not compared with a reactant and a product.")
SCAN_NOT_FINISHED = "The scan has not finished."


class IrcPointOut(BaseModel):
    direction: Literal["forward", "backward"]
    signed_path_bohr_amu: float = Field(description=(
        "Mass-weighted distance from the saddle point, negative along the backward direction."))
    relative_kj_mol: float = Field(description="Energy relative to the saddle point.")
    index: int = Field(description="The point's index in the result's irc.points.")


class IrcEndOut(BaseModel):
    direction: Literal["forward", "backward"]
    fragments: list[str]
    bonds: list[tuple[int, int]] = Field(description="0-based bonds of the end's structure.")
    relative_kj_mol: float | None = Field(description=(
        "The optimised end's energy relative to the saddle point; null when the end was not "
        "optimised."))
    optimisation_converged: bool | None
    problem: str | None


class IrcOut(BaseModel):
    points: list[IrcPointOut]
    ends: list[IrcEndOut]
    evaluations: int
    problem: str | None


class ReactionSetRef(BaseModel):
    set_id: str
    name: str


class TsOut(BaseModel):
    """A ts job's saddle point, its search and its IRC."""

    stationary_point: StationaryPoint | None = Field(description=(
        "Null when the job has no frequencies, for example after a failed search."))
    imaginary_cm1: float | None = Field(description=(
        "The largest imaginary frequency, as a negative number; null without one."))
    message: str | None = Field(description="Why the structure is not a transition state.")
    guess_imaginary_count: int | None
    trajectory: list[OptimisationStep]
    converged: bool | None
    irc: IrcOut | None
    standalone_note: str | None
    reaction_sets: list[ReactionSetRef] = Field(description=(
        "The reaction sets the job belongs to, whose barrier tables compare its IRC ends."))


class ScanPointOut(BaseModel):
    grid_index: list[int]
    targets: list[float]
    achieved: list[float] | None
    relative_kj_mol: float | None = Field(description=(
        "Energy relative to the lowest converged point; null for a point without an energy."))
    converged: bool


class ScanCoordinateOut(BaseModel):
    kind: Literal["distance", "angle", "dihedral"]
    atoms: list[int] = Field(description="1-based atom numbers.")
    values: list[float]
    unit: Literal["angstrom", "degree"]


class ScanOut(BaseModel):
    coordinates: list[ScanCoordinateOut]
    points: list[ScanPointOut] = Field(description="In visiting order.")
    guess_point: int | None = Field(description="Index into points of the guess.")
    guess_warning: str | None
    saddle_points: list[int]


class TsFromScanIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    point: int | None = Field(default=None, ge=0, description=(
        "0-based index into the scan's points; the scan's guess when null."))
    irc: bool = True
    target: str | None = Field(default=None, min_length=1, max_length=MAX_TARGET_NAME_CHARS)
    priority: int = Field(default=0, ge=-1000, le=1000)


def _ts_result(ctx, job_id: str) -> Result:
    result = finished_result(ctx, job_id)
    if result.provenance.task is not Task.TS:
        raise NotFound(f"job {job_id} is not a transition-state search")
    return result


def ts_out(result: Result, *, reaction_sets: tuple[ReactionSetRef, ...] = ()) -> TsOut:
    vib, search, irc = result.vibrations, result.ts_search, result.irc
    irc_out = None
    if irc is not None:
        saddle = result.energy_hartree

        def relative(energy: float | None) -> float | None:
            return None if energy is None or saddle is None else (
                (energy - saddle) * HARTREE_TO_KJ_PER_MOL)

        irc_out = IrcOut(
            points=[IrcPointOut(direction=p.direction,
                                signed_path_bohr_amu=(p.path_bohr_amu if p.direction == "forward"
                                                      else -p.path_bohr_amu + 0.0),
                                relative_kj_mol=relative(p.energy_hartree), index=i)
                    for i, p in enumerate(irc.points)],
            ends=[IrcEndOut(direction=e.direction, fragments=list(e.fragments),
                            bonds=[tuple(b) for b in e.bonds],
                            relative_kj_mol=relative(e.optimised_energy_hartree),
                            optimisation_converged=e.optimisation_converged, problem=e.problem)
                  for e in irc.ends],
            evaluations=irc.evaluations, problem=irc.problem)
    imaginary = [f for f in vib.frequencies_cm1 if f < 0] if vib is not None else []
    return TsOut(
        stationary_point=vib.stationary_point if vib is not None else None,
        imaginary_cm1=min(imaginary) if imaginary else None,
        message=(stationary_message(vib.frequencies_cm1, vib.residual_gradient.is_stationary)
                 if vib is not None else None),
        guess_imaginary_count=search.guess_imaginary_count if search is not None else None,
        trajectory=list(search.trajectory) if search is not None else [],
        converged=search.converged if search is not None else None,
        irc=irc_out, standalone_note=None if reaction_sets else STANDALONE_NOTE,
        reaction_sets=list(reaction_sets))


@router.get("/jobs/{job_id}/ts", response_model=TsOut, responses=errors(404, 409))
def job_ts(job_id: str, ctx: Ctx, who: Who) -> TsOut:
    """A ts job's saddle point: its classification, imaginary frequency, the search's steps and
    the IRC path with energies relative to the saddle point in kJ/mol. 404 for a job that is
    not a transition-state search; 409 when it has no result."""
    job_id = _checked_id(job_id, "job")
    result = _ts_result(ctx, job_id)
    return ts_out(result, reaction_sets=tuple(
        ReactionSetRef(set_id=s.set_id, name=s.name)
        for s in ctx.storage.reaction_sets_of(job_id)))


TEXT_RESPONSE = {200: {"description": "The file's text.",
                       "content": {"text/plain": {"schema": {"type": "string"}},
                                   "text/csv": {"schema": {"type": "string"}}}}}


@router.get("/jobs/{job_id}/mode", response_class=Response,
            responses={**errors(404, 409), **TEXT_RESPONSE})
def job_mode(job_id: str, ctx: Ctx, who: Who,
             index: Annotated[int, Query(ge=0, le=100_000, description=(
                 "0-based index of the mode, in the order of the frequencies; 0 is the "
                 "imaginary mode of a first-order saddle."))] = 0,
             frames: Annotated[int, Query(ge=2, le=100)] = 20) -> Response:
    """A normal mode as a multi-frame XYZ animation, its largest atom displacement 0.3 Å. 404
    when the result has no normal modes or no mode of that index."""
    result = finished_result(ctx, _checked_id(job_id, "job"))
    vib = result.vibrations
    if vib is None or vib.normal_modes is None:
        raise NotFound(f"job {job_id} has no normal modes")
    if index >= len(vib.normal_modes):
        raise NotFound(f"job {job_id} has {len(vib.normal_modes)} normal modes; there is no "
                       f"mode {index}")
    try:
        text = mode_frames(result.final_molecule, vib.normal_modes[index], frames, index=index)
    except NoPath as exc:
        raise NotFound(str(exc)) from exc
    text = marked_stand_in(text, result, "xyz")
    return Response(content=text.encode("utf-8"), media_type="text/plain; charset=utf-8")


@router.get("/jobs/{job_id}/irc", response_class=Response,
            responses={**errors(404, 409), **TEXT_RESPONSE})
def job_irc(job_id: str, ctx: Ctx, who: Who,
            format: Annotated[Literal["csv", "xyz"], Query(description=(
                "csv: one row per point from the backward end to the forward end; xyz: the "
                "same points as frames."))] = "csv") -> Response:
    """A ts job's IRC path as a file. 404 when the job has no IRC path."""
    result = _ts_result(ctx, _checked_id(job_id, "job"))
    try:
        text = irc_csv(result) if format == "csv" else irc_xyz(result)
    except NoPath as exc:
        raise NotFound(f"job {job_id}: {exc}") from exc
    text = marked_stand_in(text, result, format)
    media = "text/csv" if format == "csv" else "text/plain"
    return Response(content=text.encode("utf-8"), media_type=f"{media}; charset=utf-8")


def _scan_result(ctx, job_id: str) -> Result:
    result = finished_result(ctx, job_id)
    if result.scan is None:
        raise NotFound(f"job {job_id} has no relaxed scan")
    return result


def scan_out(result: Result) -> ScanOut:
    scan = result.scan
    converged = [p.energy_hartree for p in scan.points if p.converged]
    lowest = min(converged) if converged else None
    return ScanOut(
        coordinates=[ScanCoordinateOut(kind=c.kind, atoms=list(c.atoms), values=list(c.values),
                                       unit=c.unit) for c in scan.coordinates],
        points=[ScanPointOut(grid_index=list(p.grid_index), targets=list(p.targets),
                             achieved=list(p.achieved) if p.achieved is not None else None,
                             relative_kj_mol=(None if p.energy_hartree is None or lowest is None
                                              else (p.energy_hartree - lowest)
                                              * HARTREE_TO_KJ_PER_MOL),
                             converged=p.converged) for p in scan.points],
        guess_point=scan.guess_point, guess_warning=scan.guess_warning,
        saddle_points=list(scan.saddle_points))


@router.get("/jobs/{job_id}/scan", response_model=ScanOut, responses=errors(404, 409))
def job_scan(job_id: str, ctx: Ctx, who: Who) -> ScanOut:
    """A scan job's points with their energies relative to the lowest converged point, its
    guess and, for two coordinates, its saddle points. 404 for a job without a scan."""
    return scan_out(_scan_result(ctx, _checked_id(job_id, "job")))


@router.get("/jobs/{job_id}/scan-csv", response_class=Response,
            responses={**errors(404, 409), **TEXT_RESPONSE})
def job_scan_csv(job_id: str, ctx: Ctx, who: Who) -> Response:
    """A scan job's points as CSV, in grid order. 404 for a job without a scan."""
    result = _scan_result(ctx, _checked_id(job_id, "job"))
    text = marked_stand_in(scan_csv(result), result, "csv")
    return Response(content=text.encode("utf-8"), media_type="text/csv; charset=utf-8")


@router.post("/jobs/{job_id}/ts-from-scan", response_model=SubmissionOut, status_code=201,
             responses=errors(403, 404, 409, 507))
def ts_from_scan(job_id: str, body: TsFromScanIn, ctx: Ctx, who: Who) -> SubmissionOut:
    """Submit a transition-state search from a point of a finished scan (its guess by default),
    in the same project, at the scan's method and basis set with the ts job's own resolved
    settings. 409 when the scan has not finished; 422 when the point did not converge."""
    job_id = _checked_id(job_id, "job")
    spec = ctx.storage.spec(job_id)
    if spec.calculation is None or spec.calculation.task is not Task.SCAN:
        raise NotFound(f"job {job_id} is not a relaxed scan")
    try:
        result = finished_result(ctx, job_id)
    except InvalidOperation as exc:
        raise InvalidOperation(SCAN_NOT_FINISHED) from exc
    scan = result.scan
    if scan is None or result.status != "completed":
        raise InvalidOperation(SCAN_NOT_FINISHED)
    index = scan.guess_point if body.point is None else body.point
    if index is None:
        raise InputError("The scan has no guess point; choose a point.")
    if index >= len(scan.points):
        raise InputError(f"The scan has {len(scan.points)} points; there is no point "
                         f"{index + 1}.")
    point = scan.points[index]
    if not point.converged or point.coordinates_angstrom is None:
        raise InputError(f"Point {index + 1} of the scan did not converge, so it cannot be used "
                         "as a guess.")
    settings = spec.calculation.settings
    request = CalculationRequest(
        task=Task.TS, method=settings["method"].value,
        basis=settings["basis"].value if settings["basis"].origin == "user" else None,
        device=settings["device"].value if settings["device"].origin == "user" else None,
        ts={"irc": body.irc})
    molecule = spec.molecule.with_coordinates(point.coordinates_angstrom)
    name = f"{spec.name}, transition-state search from point {index + 1}"
    return _submit(ctx, who, project_id=spec.project_id, calculation=resolve(request),
                   molecules=[molecule.model_copy(update={"name": name})], names=[name],
                   target=body.target or spec.target, priority=body.priority)
