"""Routes for reaction sets: submit a reactant, a transition-state guess and a product from one
job file, read the set's barrier table, and save the researcher's choices for it
(docs/decisions.md, "Reaction sets")."""

import tomllib
from pathlib import Path
from typing import Annotated, Literal

from fastapi import APIRouter, Query
from pydantic import BaseModel, ConfigDict, Field

from ..core.calculation import CalculationRequest, Task, resolve
from ..core.errors import InputError
from ..core.reaction_sets import BarrierTable, Choices, barrier_table
from ..storage.base import NotFound
from ..storage.records import ReactionMember, ReactionSetInfo
from .app import Ctx, Who, _checked_id, _submit, errors
from .models import MAX_NAME_CHARS, MAX_TARGET_NAME_CHARS, SubmissionOut

router = APIRouter(prefix="/api/v1")

ROLES = ("reactant", "product", "ts", "reactant-complex", "product-complex")
TASK_REFUSAL = ("A reaction set chooses each job's task from its role, so leave task out of "
                "[calculation].")
ONE_TS = 'A reaction set needs exactly one molecule with role = "ts".'
A_REACTANT = 'A reaction set needs at least one molecule with role = "reactant".'
EVERY_ROLE = ("Every molecule of a reaction set needs a role: reactant, product, ts, "
              "reactant-complex or product-complex.")


class ReactionSetIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    project: str = Field(min_length=1, max_length=MAX_NAME_CHARS, description=(
        "The project's name or ID."))
    name: str = Field(min_length=1, max_length=200)
    input_toml: str = Field(min_length=1, max_length=1_000_000, description=(
        "A job file whose [calculation] has no task and whose molecules each carry a role."))
    files: dict[str, str] = Field(default_factory=dict, description=(
        "XYZ files the job file names with xyz_file, keyed by that name."))
    target: str = Field(default="local", min_length=1, max_length=MAX_TARGET_NAME_CHARS)
    after: list[str] = Field(default_factory=list)
    priority: int = Field(default=0, ge=-1000, le=1000)


def _calculations(data: dict) -> tuple[CalculationRequest, CalculationRequest]:
    """The opt-freq request of the minima and the ts request of the guess, from the job file's
    [calculation] without a task."""
    calculation = dict(data.get("calculation") or {})
    if "task" in calculation:
        raise InputError(TASK_REFUSAL)
    ts_table = calculation.pop("ts", None)
    try:
        minima = CalculationRequest(task=Task.OPT_FREQ, **calculation)
        ts = CalculationRequest(task=Task.TS, ts=ts_table, **calculation)
    except ValueError as exc:
        raise InputError(f"the reaction set's [calculation] is not valid: {exc}") from exc
    return minima, ts


@router.post("/sets/reaction", response_model=SubmissionOut, status_code=201,
             responses=errors(403, 404, 409, 413, 507))
def submit_reaction_set(body: ReactionSetIn, ctx: Ctx, who: Who) -> SubmissionOut:
    """Submit a reaction set from one job file: each reactant, product and complex runs as
    opt-freq, and the transition-state guess as ts, all at the job file's level, named
    "{set name}: {molecule name}", in one job set of kind "reaction". 422 when [calculation]
    names a task, when the file has no ts molecule or more than one, no reactant, or a molecule
    without a role."""
    from ..chem.materialise import build_molecules
    from ..core.inputfile import JobInput

    project = ctx.storage.find_project(body.project)
    try:
        data = tomllib.loads(body.input_toml)
    except tomllib.TOMLDecodeError as exc:
        raise InputError(f"the reaction set's job file is not valid TOML: {exc}") from exc
    for key in data:
        if key not in ("calculation", "molecule"):
            raise InputError(f"a reaction set's job file has [calculation] and [[molecule]], "
                             f"not [{key}]")
    minima_request, ts_request = _calculations(data)
    specs = data.get("molecule") or []
    roles = [m.get("role") if isinstance(m, dict) else None for m in specs]
    if not specs or any(r not in ROLES for r in roles):
        raise InputError(EVERY_ROLE)
    if roles.count("ts") != 1:
        raise InputError(ONE_TS)
    if "reactant" not in roles:
        raise InputError(A_REACTANT)
    try:
        job = JobInput(calculation=minima_request, molecules=specs, base_dir=None,
                       source_path=Path("the reaction set's job file"), files=body.files)
    except ValueError as exc:
        raise InputError(f"the reaction set's molecules are not valid: {exc}") from exc
    molecules = build_molecules(job)
    minima, ts = resolve(minima_request), resolve(ts_request)
    calculations = [ts if m.role == "ts" else minima for m in job.molecules]
    _check_coverage(calculations, molecules)
    names = [f"{body.name}: {m.name}" for m in job.molecules]
    info = ReactionSetInfo(members=tuple(
        ReactionMember(job_id="pending", role=m.role, count=m.count) for m in job.molecules))
    return _submit(ctx, who, project_id=project.record.project_id, calculation=minima,
                   molecules=molecules, names=names, target=body.target, after=body.after,
                   priority=body.priority, set_name=body.name, reaction_set=info,
                   calculations=calculations)


def _check_coverage(calculations, molecules) -> None:
    from ..core.basis import check_basis_covers, check_method_basis_covers
    from ..core.errors import SettingError
    from ..core.methods import METHODS

    problems = []
    for calc, molecule in zip(calculations, molecules, strict=True):
        method = calc.value("method")
        try:
            if METHODS[method].basis_fixed:
                check_method_basis_covers(method, molecule.elements)
            else:
                check_basis_covers(calc.value("basis"), molecule.elements)
        except SettingError as exc:
            problems.append(f"molecule {molecule.name!r}: {exc}")
    if problems:
        raise SettingError("; ".join(problems))


def _reaction_set(ctx, set_id: str):
    record = ctx.storage.job_set(_checked_id(set_id, "job set"))
    if record.kind != "reaction" or record.reaction is None:
        raise NotFound(f"the job set {record.name} is not a reaction set")
    return record


def _store(ctx, record):
    from ..storage.annotations import ReactionSetAnnotationStore

    return ReactionSetAnnotationStore(ctx.storage.project_path(record.project_id),
                                      record.set_id)


def reaction_table(ctx, set_id: str, *, thermo=None, standard_state=None,
                   wigner=None) -> BarrierTable:
    """The barrier table of a reaction set with the saved choices, each overridden when given."""
    from ..storage.annotations import ReactionSetAnnotations
    from .sets import _readable

    record = _reaction_set(ctx, set_id)
    saved = _store(ctx, record).load() or ReactionSetAnnotations()
    choices = Choices(thermo=thermo or saved.thermo,
                      standard_state=standard_state or saved.standard_state,
                      wigner=saved.wigner if wigner is None else wigner)
    status = {spec.job_id: (spec, st) for spec, st in ctx.storage.jobs(set_id=set_id)}
    members = []
    for member in record.reaction.members:
        spec, st = status[member.job_id]
        state = st.state.value
        result = _readable(ctx, member.job_id) if state == "finished" else None
        if state == "finished" and result is None:
            state = "failed"
        members.append((member, result, spec.name, state))
    return barrier_table(set_id, members, choices)


@router.get("/sets/{set_id}/reaction", response_model=BarrierTable, responses=errors(404))
def set_reaction(set_id: str, ctx: Ctx, who: Who,
                 thermo: Annotated[Literal["rrho", "qrrho"] | None, Query(description=(
                     "The Gibbs energy of the rates and the diagram; the saved choice when "
                     "left out."))] = None,
                 standard_state: Annotated[Literal["1atm", "1M"] | None, Query()] = None,
                 wigner: Annotated[bool | None, Query()] = None) -> BarrierTable:
    """A reaction set's barrier table: its members, the forward, reverse and reaction energies
    in kJ/mol, the rates, the energy diagram, the verdict on the IRC's ends, and the reason when
    no barrier can be computed. Without query parameters it uses the choices saved with the set.
    404 for a set that is not a reaction set."""
    return reaction_table(ctx, set_id, thermo=thermo, standard_state=standard_state,
                          wigner=wigner)


class ReactionAnnotationsOut(BaseModel):
    thermo: Literal["rrho", "qrrho"]
    standard_state: Literal["1atm", "1M"]
    wigner: bool
    unit: Literal["kj", "kcal"]
    updated_at: str | None


class ReactionAnnotationsIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    thermo: Literal["rrho", "qrrho"] = "rrho"
    standard_state: Literal["1atm", "1M"] = "1atm"
    wigner: bool = False
    unit: Literal["kj", "kcal"] = "kj"


def _out(saved) -> ReactionAnnotationsOut:
    return ReactionAnnotationsOut(
        thermo=saved.thermo, standard_state=saved.standard_state, wigner=saved.wigner,
        unit=saved.unit,
        updated_at=saved.updated_at.isoformat() if saved.updated_at is not None else None)


@router.get("/sets/{set_id}/reaction-annotations", response_model=ReactionAnnotationsOut,
            responses=errors(404, validates=False))
def reaction_annotations(set_id: str, ctx: Ctx, who: Who) -> ReactionAnnotationsOut:
    """The display choices saved with a reaction set, or the defaults."""
    from ..storage.annotations import ReactionSetAnnotations

    record = _reaction_set(ctx, set_id)
    return _out(_store(ctx, record).load() or ReactionSetAnnotations())


@router.put("/sets/{set_id}/reaction-annotations", response_model=ReactionAnnotationsOut,
            responses=errors(403, 404, 409, 507))
def save_reaction_annotations(set_id: str, body: ReactionAnnotationsIn, ctx: Ctx,
                              who: Who) -> ReactionAnnotationsOut:
    """Save the display choices of a reaction set: the thermochemistry (RRHO or quasi-RRHO),
    the standard state, the Wigner correction and the unit."""
    from ..storage.annotations import ReactionSetAnnotations

    record = _reaction_set(ctx, set_id)
    saved = _store(ctx, record).save(ReactionSetAnnotations(
        **body.model_dump(), route=who.route, actor=who.actor))
    return _out(saved)
