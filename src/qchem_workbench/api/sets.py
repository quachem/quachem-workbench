"""Routes that treat a job set as one thing: the grouped job listing, in which each job set is
one entry beside the jobs that are in no set, and the comparison of a set's energies."""

from typing import Annotated

from fastapi import APIRouter, Query

from ..core.bundle import OUTPUT_DIR, RESULT_FILE
from ..core.isomers import Conditions, IsomerInput, compare
from ..core.result import Result, is_stub, read_result
from ..jobs.model import JobState
from .app import Ctx, Who, _set, errors
from .models import (
    GAS_PHASE,
    MAX_NAME_CHARS,
    ComparisonOut,
    EntryPage,
    JobEntry,
    SetCalculation,
    SetSummaryOut,
    StateCounts,
    job_outs,
)

router = APIRouter(prefix="/api/v1")


@router.get("/job-entries", response_model=EntryPage, responses=errors(404))
def list_job_entries(ctx: Ctx, who: Who,
                     project: Annotated[str | None, Query(max_length=MAX_NAME_CHARS)] = None,
                     state: Annotated[list[JobState] | None, Query()] = None,
                     q: Annotated[str | None, Query(min_length=1, max_length=MAX_NAME_CHARS,
                                                    description=(
                         "Only jobs whose name, molecule name, molecular formula or job ID "
                         "contains this text, ignoring case. % and _ match themselves."))
                     ] = None,
                     limit: Annotated[int, Query(ge=1, le=1000)] = 200,
                     offset: Annotated[int, Query(ge=0)] = 0) -> EntryPage:
    """One page of the jobs that match the filters, with each job set as one entry: newest
    first, like GET /jobs. A set is listed when any of its jobs matches. Its counts, targets and
    calculations cover every job of the set; with a state filter or a search its members are
    the jobs that match, and without either its members are null (GET /sets/{set_id} lists
    them). total counts entries, across all pages. The page is read with a fixed number of
    queries, however many jobs its sets hold."""
    project_id = ctx.storage.find_project(project).record.project_id if project else None
    filters = {"project_id": project_id, "states": state, "q": q}
    keys = ctx.storage.entries(**filters, limit=limit, offset=offset)
    job_ids = [key for kind, key in keys if kind == "job"]
    set_ids = [key for kind, key in keys if kind == "set"]
    filtered = bool(state) or q is not None
    # Every job outside a set on the page, and with a filter every matching member of the
    # page's sets, read and converted in one pass.
    views = ctx.manager.views(job_ids=job_ids) if job_ids else []
    if set_ids and filtered:
        views += ctx.manager.views(set_ids=set_ids, **filters)
    outs = job_outs(views, ctx.storage)
    singles = {o.job_id: o for o in outs if o.set_id is None}
    members: dict[str, list] = {s: [] for s in set_ids}
    for out in outs:  # in submission order, as the storage reads them
        if out.set_id in members:
            members[out.set_id].append(out)
    records = ctx.storage.job_sets(set_ids)
    facts = ctx.storage.set_facts(set_ids)
    items = []
    for kind, key in keys:
        if kind == "job":
            if key in singles:  # a job removed between the two reads is left out
                items.append(JobEntry(kind="job", job=singles[key], set=None))
            continue
        record, fact = records.get(key), facts[key]
        if record is None:  # a set removed between the two reads is left out
            continue
        items.append(JobEntry(kind="set", job=None, set=SetSummaryOut(
            set_id=record.set_id, project_id=record.project_id, name=record.name,
            created_at=record.created_at, route=record.route, actor=record.actor,
            job_count=sum(fact.state_counts.values()),
            state_counts=StateCounts(**fact.state_counts), not_minimum=fact.not_minimum,
            targets=fact.targets,
            calculations=[SetCalculation(task=t, method=m, basis=b)
                          for t, m, b in fact.calculations],
            members=members[key] if filtered else None)))
    return EntryPage(items=items, total=ctx.storage.entry_count(**filters), limit=limit,
                     offset=offset)


def _readable(ctx, job_id: str) -> Result | None:
    try:
        return read_result(ctx.storage.bundle_dir(job_id) / OUTPUT_DIR / RESULT_FILE)
    except (OSError, ValueError):  # removed or edited after the job settled: no result to compare
        return None


def isomer_input(job, result: Result | None) -> IsomerInput:
    """One job of a set as the comparison reads it; a job without a completed result has no
    energies."""
    done = result is not None and result.status == "completed"
    if not done or result is None:
        return IsomerInput(job_id=job.job_id, name=job.name, method=job.method, basis=job.basis,
                           elements=None, energy_hartree=None)
    vib, thermo = result.vibrations, result.thermochemistry
    return IsomerInput(
        job_id=job.job_id, name=job.name, method=job.method, basis=job.basis,
        elements=list(result.final_molecule.elements) if result.final_molecule else None,
        energy_hartree=result.energy_hartree,
        gibbs_hartree=thermo.gibbs_hartree if thermo else None,
        zpe_hartree=thermo.zpe_hartree if thermo else None,
        enthalpy_hartree=thermo.enthalpy_hartree if thermo else None,
        conditions=(Conditions(temperature_k=thermo.temperature_k, pressure_pa=thermo.pressure_pa)
                    if thermo else None),
        is_minimum=vib.is_minimum if vib else None,
        imaginary_frequencies_cm1=[f for f in vib.frequencies_cm1 if f < 0] if vib else [])


def set_results(ctx, set_id: str) -> list[tuple[object, Result | None]]:
    """Each job of the set, in submission order, with its result when it finished with one."""
    jobs = _set(ctx, set_id).jobs
    return [(j, _readable(ctx, j.job_id) if j.state == JobState.FINISHED else None) for j in jobs]


@router.get("/sets/{set_id}/comparison", response_model=ComparisonOut,
            responses=errors(404, validates=False))
def set_comparison(set_id: str, ctx: Ctx, who: Who) -> ComparisonOut:
    """The set's energies compared: one group per method and basis set, each ranked lowest
    first by ΔG when every job with a result has one and otherwise by ΔE, with ΔE+ZPE, ΔH,
    Boltzmann populations at the Gibbs energies' own temperature, a minimum check per job and a
    sentence that states the ranking. Jobs without a completed result are listed last."""
    pairs = set_results(ctx, set_id)
    return ComparisonOut(groups=compare([isomer_input(j, r) for j, r in pairs]),
                         gas_phase=GAS_PHASE,
                         stand_in=any(r is not None and is_stub(r) for _, r in pairs))
