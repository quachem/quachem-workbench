"""Routes for periodic jobs: checking a [periodic] job input before it is submitted, and a
finished job's structure as a file."""

from pathlib import Path
from typing import Annotated, Literal

from fastapi import APIRouter, Query
from fastapi.responses import Response

from ..core.errors import InputError
from ..core.inputfile import parse_job_input
from ..core.periodic_result import PeriodicResult
from ..structio.crystals import (
    SUFFIXES,
    ElasticConstantsPlan,
    EquationOfStatePlan,
    periodic_plan,
    write_crystal,
)
from .app import Ctx, Who, _checked_id, errors, finished_periodic_result
from .downloads import attachment
from .models import (
    ElasticConstantsPlanOut,
    EquationOfStatePlanOut,
    PeriodicCheckIn,
    PeriodicCheckOut,
    StrainOut,
    periodic_summary,
)

router = APIRouter(prefix="/api/v1", tags=["periodic"])

CRYSTAL_RESPONSE = {200: {"description": "The structure as a CIF, POSCAR or extended XYZ file.",
                          "content": {"text/plain": {"schema": {"type": "string"}}}}}


@router.post("/periodic/check", response_model=PeriodicCheckOut, responses=errors(403))
def periodic_check(body: PeriodicCheckIn, ctx: Ctx, who: Who) -> PeriodicCheckOut:
    """Read a job input with a [periodic] table as a submission would, and return each job it
    gives with every resolved setting and its k-mesh, or the reason it is refused. The request
    changes nothing."""
    try:
        job = parse_job_input(body.input_toml, Path("the job input"),
                              script_files=body.script_files)
        if job.periodic is None:
            raise InputError("the job input has no [periodic] table")
        jobs, plan = periodic_plan(job)
    except InputError as exc:
        return PeriodicCheckOut(problem=str(exc).removeprefix("the job input: "), jobs=[])
    config = ctx.manager.targets.get(body.target) if body.target else None
    eos = elastic = None
    if isinstance(plan, EquationOfStatePlan):
        eos = EquationOfStatePlanOut(volume_fractions=list(plan.fractions),
                                     settings=plan.settings)
    elif isinstance(plan, ElasticConstantsPlan):
        s = plan.symmetry
        elastic = ElasticConstantsPlanOut(
            space_group=s.space_group, crystal_system=s.crystal_system,
            conventional_cell=s.conventional_cell,
            independent_constants=list(s.constants().names),
            strains=[StrainOut(component=c, strain=e) for c, e in plan.strains],
            settings=plan.settings)
    return PeriodicCheckOut(
        problem=None, jobs=[periodic_summary(j, config) for j in jobs],
        equation_of_state=eos, elastic_constants=elastic)


@router.get("/jobs/{job_id}/crystal", response_class=Response,
            responses={**errors(404, 409), **CRYSTAL_RESPONSE})
def job_crystal(job_id: str, ctx: Ctx, who: Who,
                format: Annotated[Literal["cif", "poscar", "extxyz"], Query(description=(
                    "cif: a P 1 CIF with every atom of the cell. poscar: a VASP 5 POSCAR, whose "
                    "fixed atoms have F F F. extxyz: extended XYZ with the lattice."))] = "cif",
                ) -> Response:
    """The final structure of a finished periodic job as a file. A failed relaxation gives the
    last structure it reached. 409 for other jobs, a job that has not finished, or a result
    without a structure."""
    result: PeriodicResult = finished_periodic_result(ctx, _checked_id(job_id, "job"))
    structure = result.final_structure
    if structure is None:
        from ..jobs.manager import InvalidOperation

        raise InvalidOperation(f"job {job_id} failed before it reached a structure")
    name = f"{ctx.storage.spec(job_id).name}{SUFFIXES[format]}"
    return Response(content=write_crystal(structure, format).encode("utf-8"),
                    media_type="text/plain; charset=utf-8",
                    headers={"Content-Disposition": attachment(name)})
