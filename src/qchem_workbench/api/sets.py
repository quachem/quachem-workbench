"""Routes that treat a job set as one thing: the grouped job listing, in which each job set is
one entry beside the jobs that are in no set."""

from typing import Annotated

from fastapi import APIRouter, Query

from ..jobs.model import JobState
from .app import Ctx, Who, errors
from .models import (
    MAX_NAME_CHARS,
    EntryPage,
    JobEntry,
    JobOut,
    SetSummaryOut,
    StateCounts,
    job_outs,
)

router = APIRouter(prefix="/api/v1")


def _set_summary(ctx, set_id: str, matching: set[str]) -> SetSummaryOut:
    """A set's summary: counts over every job of the set, and the members that match."""
    record = ctx.storage.job_set(set_id)
    outs: dict[str, JobOut] = {o.job_id: o for o in job_outs(ctx.manager.views(set_id=set_id),
                                                             ctx.storage)}
    ordered = [outs[j] for j in record.job_ids if j in outs]
    counts = StateCounts()
    for out in ordered:
        setattr(counts, out.state.value, getattr(counts, out.state.value) + 1)
    return SetSummaryOut(
        set_id=record.set_id, project_id=record.project_id, name=record.name,
        created_at=record.created_at, job_count=len(ordered), state_counts=counts,
        not_minimum=sum(o.is_minimum is False for o in ordered),
        members=[o for o in ordered if o.job_id in matching])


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
    first, like GET /jobs. A set is listed when any of its jobs matches, and its members are
    the jobs that match. total counts entries, across all pages."""
    project_id = ctx.storage.find_project(project).record.project_id if project else None
    filters = {"project_id": project_id, "states": state, "q": q}
    keys = ctx.storage.entries(**filters, limit=limit, offset=offset)
    job_ids = [key for kind, key in keys if kind == "job"]
    singles = ({o.job_id: o for o in job_outs(ctx.manager.views(job_ids=job_ids), ctx.storage)}
               if job_ids else {})
    items = []
    for kind, key in keys:
        if kind == "job":
            if key in singles:  # a job removed between the two reads is left out
                items.append(JobEntry(kind="job", job=singles[key], set=None))
            continue
        matching = {s.job_id for s, _ in ctx.storage.jobs(set_id=key, **filters)}
        items.append(JobEntry(kind="set", job=None, set=_set_summary(ctx, key, matching)))
    return EntryPage(items=items, total=ctx.storage.entry_count(**filters), limit=limit,
                     offset=offset)
