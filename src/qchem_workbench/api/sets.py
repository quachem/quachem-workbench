"""Routes that treat a job set as one thing: the grouped job listing, in which each job set is
one entry beside the jobs that are in no set, the comparison of a set's energies and the set's
download for a paper."""

import dataclasses
from typing import Annotated

from fastapi import APIRouter, Query
from fastapi.responses import Response
from pydantic import TypeAdapter

from ..core.bundle import OUTPUT_DIR, RESULT_FILE
from ..core.elastic_sets import EosBulkModulus, elastic_csv
from ..core.eos_sets import eos_csv
from ..core.errors import InputError
from ..core.isomers import IsomerInput, compare, result_isomer_input
from ..core.magnetic_sets import orders_csv
from ..core.methods import method_display
from ..core.methods_text import set_citations, set_methods_paragraph
from ..core.periodic_methods import (
    elastic_methods,
    eos_methods,
    magnetic_methods,
    periodic_citations,
    periodic_methods_paragraph,
)
from ..core.periodic_result import PeriodicResult
from ..core.periodic_sets import (
    compare_elastic_constants,
    compare_equation_of_state,
    compare_magnetic_orders,
    compare_periodic,
    same_settings,
)
from ..core.qmmm_compare import compare_qmmm
from ..core.qmmm_methods import qmmm_citations, qmmm_methods_paragraph
from ..core.qmmm_result import QmmmResult
from ..core.result import Result, is_stub
from ..core.script_result import read_job_result
from ..core.setting import ResolvedSetting
from ..core.spectrum_files import uv_vis_description
from ..core.spectrum_match import (
    BEST_MARGIN,
    COMMON_EXPLANATION,
    PEAK_EXPLANATION,
    TRACE_EXPLANATION,
    Peaks,
    Trace,
    best_match,
    match_score,
)
from ..jobs.manager import InvalidOperation
from ..jobs.model import JobState
from ..storage.paper import paper_zip
from ..storage.periodic_paper import elastic_paper_zip, eos_paper_zip, magnetic_paper_zip
from .app import Ctx, Who, _set, errors, uv_vis_display, with_job_record
from .downloads import attachment, zip_response
from .models import (
    GAS_PHASE,
    MAX_NAME_CHARS,
    SPECTRUM_MATCH_NOTE,
    ComparisonOut,
    EntryPage,
    JobEntry,
    PaperLinkOut,
    SetCalculation,
    SetOut,
    SetSummaryOut,
    SpectrumMatchIn,
    SpectrumMatchOut,
    SpectrumMatchRow,
    StateCounts,
    job_outs,
)
from .nmr import nmr_set_sentences
from .reactions import reaction_table
from .results import PAPER_ZIP_RESPONSE, paper_download, paper_entry, paper_link

router = APIRouter(prefix="/api/v1")


@router.get("/job-entries", response_model=EntryPage, responses=errors(404))
def list_job_entries(ctx: Ctx, who: Who,
                     project: Annotated[str | None, Query(max_length=MAX_NAME_CHARS)] = None,
                     state: Annotated[list[JobState] | None, Query()] = None,
                     q: Annotated[str | None, Query(min_length=1, max_length=MAX_NAME_CHARS,
                                                    description=(
                         "Only jobs whose name, molecule name, molecular formula, script name or "
                         "job ID contains this text, ignoring case. % and _ match themselves."))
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
    # The jobs of an assembled reaction set name no set or another one, so with a filter its
    # matching members are read by their IDs, in one pass for every such set on the page.
    assembled = [r for r in records.values() if r.kind == "reaction" and not members[r.set_id]]
    if assembled and filtered:
        ids = {job_id for r in assembled for job_id in r.job_ids}
        found = {o.job_id: o for o in job_outs(ctx.manager.views(job_ids=ids, **filters),
                                               ctx.storage)}
        for r in assembled:
            members[r.set_id] = [found[i] for i in r.job_ids if i in found]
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
            kind="script" if "script" in fact.kinds else "calculation",
            job_count=sum(fact.state_counts.values()),
            state_counts=StateCounts(**fact.state_counts), not_minimum=fact.not_minimum,
            targets=fact.targets,
            calculations=_set_calculations(fact.calculations),
            members=members[key] if filtered else None)))
    return EntryPage(items=items, total=ctx.storage.entry_count(**filters), limit=limit,
                     offset=offset)


_STEP = TypeAdapter(dict[str, ResolvedSetting])


def _set_calculations(rows) -> list[SetCalculation]:
    """The different calculations of a set's jobs: ground-state task and level plus the UV-Vis
    step, each once, in the order of submission."""
    found: dict[tuple[str, str, str, str | None], SetCalculation] = {}
    for task, method, basis, step_json in rows:
        step = (uv_vis_description(_STEP.validate_json(step_json))
                if step_json is not None else None)
        found.setdefault((task, method, basis, step), SetCalculation(
            task=task, method=method, basis=basis, method_display=method_display(method, basis),
            uv_vis_display=step))
    return list(found.values())


def _readable(ctx, job_id: str) -> Result | None:
    try:
        result = read_job_result(ctx.storage.bundle_dir(job_id) / OUTPUT_DIR / RESULT_FILE)
    except (OSError, ValueError):  # removed or edited after the job settled: no result to compare
        return None
    if not isinstance(result, Result):  # a script's energies never enter a comparison
        return None
    return with_job_record(ctx, job_id, result)


def _qmmm_result(ctx, job_id: str) -> QmmmResult | None:
    try:
        result = read_job_result(ctx.storage.bundle_dir(job_id) / OUTPUT_DIR / RESULT_FILE)
    except (OSError, ValueError):
        return None
    return result if isinstance(result, QmmmResult) else None


def _periodic_jobs(ctx, found) -> list[tuple[object, object]]:
    """Each job of a periodic set with its result, or None before it has one."""
    jobs = []
    for j in found.jobs:
        result = None
        if j.state == JobState.FINISHED:
            try:
                result = read_job_result(ctx.storage.bundle_dir(j.job_id) / OUTPUT_DIR
                                         / RESULT_FILE)
            except (OSError, ValueError):
                result = None
        jobs.append((j, result))
    return jobs


def _periodic_comparison(ctx, found) -> ComparisonOut:
    """The comparison of a periodic set, with the methods text of its first completed result:
    the compared jobs share a method, so the text differs only in the k-mesh. An equation of
    state adds its volumes and its fit to the text, elastic constants their strains, and a
    comparison of magnetic orders the orders."""
    jobs = _periodic_jobs(ctx, found)
    done = [r for _, r in jobs if isinstance(r, PeriodicResult) and r.status == "completed"]
    text = periodic_methods_paragraph(done[0]) if done else None
    citations = periodic_citations(done[0]) if done else []
    if found.set_kind == "equation-of-state":
        volumes = {m.job_id: m.volume_fraction
                   for m in ctx.storage.job_set(found.set_id).equation_of_state.members}
        compared = compare_equation_of_state([(j.name, volumes[j.job_id], r) for j, r in jobs])
        if compared.equation_of_state is not None:
            text, citations = eos_methods(done[0], compared.equation_of_state,
                                          tuple(volumes.values()))
    elif found.set_kind == "elastic-constants":
        info = ctx.storage.job_set(found.set_id).elastic_constants
        strains = {m.job_id: (m.component, m.strain) for m in info.members}
        compared = compare_elastic_constants(
            [(j.name, *strains[j.job_id], r) for j, r in jobs], info.symmetry)
        if (elastic := compared.elastic_constants) is not None:
            text, citations = elastic_methods(done[0], elastic,
                                              [e for _, e in strains.values()])
            if elastic.fit is not None:
                compared = compared.model_copy(update={"elastic_constants": elastic.model_copy(
                    update={"equations_of_state": _bulk_moduli(ctx, found, done[0])})})
    elif found.set_kind == "magnetic-orders":
        starts = [ctx.storage.spec(j.job_id).periodic.resolved.magnetism for j, _ in jobs]
        compared = compare_magnetic_orders([
            (j.name, start.order, start.atom_moments, r)
            for (j, r), start in zip(jobs, starts, strict=True)])
        if (orders := compared.magnetic_orders) is not None:
            text, citations = magnetic_methods(done[0], orders)
    else:
        compared = compare_periodic([(j.name, j.periodic.role if j.periodic else None, r)
                                     for j, r in jobs])
    return ComparisonOut(
        groups=[], gas_phase=None, periodic=compared, stand_in=False, methods_paragraph=text,
        citations=[dataclasses.asdict(c) for c in citations])


def _bulk_moduli(ctx, found, result: PeriodicResult) -> tuple[EosBulkModulus, ...]:
    """The bulk moduli of the project's equations of state that start from the same crystal as
    these elastic constants and share their settings. Every job of both kinds of set records the
    starting crystal as its structure's parent."""
    def start(job_id: str) -> str | None:
        return ctx.storage.spec(job_id).periodic.structure.parent_hash

    crystal = start(found.jobs[0].job_id)
    moduli = []
    for record in ctx.storage.sets(found.project_id):
        if record.equation_of_state is None or start(record.job_ids[0]) != crystal:
            continue
        volumes = {m.job_id: m.volume_fraction for m in record.equation_of_state.members}
        jobs = [(j.name, volumes[j.job_id], r)
                for j, r in _periodic_jobs(ctx, _set(ctx, record.set_id))]
        eos = compare_equation_of_state(jobs).equation_of_state
        if eos is not None and eos.fit is not None and same_settings(
                result, next(r for _, _, r in jobs if r is not None)):
            moduli.append(EosBulkModulus(set_id=record.set_id, name=record.name,
                                         b0_gpa=eos.fit.b0_gpa))
    return tuple(moduli)


def _periodic_notes(found) -> list[str]:
    """The notes the jobs of a periodic set carry, each once."""
    return list(dict.fromkeys(u.note for j in found.jobs for u in j.unvalidated))


def _equation_of_state(ctx, set_id: str) -> tuple[SetOut, ComparisonOut]:
    """An equation-of-state set and its comparison; InvalidOperation for another set and before
    any volume has an energy to give."""
    found = _set(ctx, set_id)
    if found.set_kind != "equation-of-state":
        raise InvalidOperation(f"the job set {found.name} is not an equation of state")
    out = _periodic_comparison(ctx, found)
    if out.periodic.equation_of_state is None:
        raise InvalidOperation(f"the equation of state {found.name} has no energies to give: "
                               f"{out.periodic.reason}")
    return found, out


@router.get("/sets/{set_id}/equation-of-state", response_class=Response,
            responses={**errors(404, 409, validates=False), 200: {
                "description": "The energies and the fit as CSV.",
                "content": {"text/csv": {"schema": {"type": "string"}}}}})
def set_equation_of_state(set_id: str, ctx: Ctx, who: Who) -> Response:
    """An equation of state as CSV: the fitted values and the notes as comment lines, then one
    row per finished volume with its energy and its distance from the fitted curve. GET
    /sets/{set_id}/comparison gives the same as JSON. 409 for another set, and before a volume
    has a completed result."""
    found, out = _equation_of_state(ctx, set_id)
    text = eos_csv(found.name, out.periodic.equation_of_state, _periodic_notes(found))
    return Response(content=text.encode("utf-8"), media_type="text/csv; charset=utf-8",
                    headers={"Content-Disposition": attachment(f"{found.name}.csv")})


def _elastic_constants(ctx, set_id: str) -> tuple[SetOut, ComparisonOut]:
    """A set of elastic constants and its comparison; InvalidOperation for another set and before
    any strained cell has a stress to give."""
    found = _set(ctx, set_id)
    if found.set_kind != "elastic-constants":
        raise InvalidOperation(f"the job set {found.name} is not a set of elastic constants")
    out = _periodic_comparison(ctx, found)
    if out.periodic.elastic_constants is None:
        raise InvalidOperation(f"the elastic constants {found.name} have no stresses to give: "
                               f"{out.periodic.reason}")
    return found, out


@router.get("/sets/{set_id}/elastic-constants", response_class=Response,
            responses={**errors(404, 409, validates=False), 200: {
                "description": "The stresses and the fit as CSV.",
                "content": {"text/csv": {"schema": {"type": "string"}}}}})
def set_elastic_constants(set_id: str, ctx: Ctx, who: Who) -> Response:
    """A crystal's elastic constants as CSV: the constants, the averages and the notes as comment
    lines, then one row per finished strained cell with its stress and the residual of the fit.
    GET /sets/{set_id}/comparison gives the same as JSON. 409 for another set, and before a
    strained cell has a completed result."""
    found, out = _elastic_constants(ctx, set_id)
    text = elastic_csv(found.name, out.periodic.elastic_constants, _periodic_notes(found))
    return Response(content=text.encode("utf-8"), media_type="text/csv; charset=utf-8",
                    headers={"Content-Disposition": attachment(f"{found.name}.csv")})


def _magnetic_orders(ctx, set_id: str) -> tuple[SetOut, ComparisonOut]:
    """A set of magnetic orders and its comparison; InvalidOperation for another set and before
    two orders have energies to compare."""
    found = _set(ctx, set_id)
    if found.set_kind != "magnetic-orders":
        raise InvalidOperation(f"the job set {found.name} is not a comparison of magnetic orders")
    out = _periodic_comparison(ctx, found)
    if out.periodic.magnetic_orders is None:
        raise InvalidOperation(f"the magnetic orders {found.name} have no comparison to give: "
                               f"{out.periodic.reason}")
    return found, out


@router.get("/sets/{set_id}/magnetic-orders", response_class=Response,
            responses={**errors(404, 409, validates=False), 200: {
                "description": "The energies and the moments as CSV.",
                "content": {"text/csv": {"schema": {"type": "string"}}}}})
def set_magnetic_orders(set_id: str, ctx: Ctx, who: Who) -> Response:
    """A comparison of a crystal's magnetic orders as CSV: the notes as comment lines, then one
    row per finished order with the order it started and ended in, its energy, its total moment and
    the moment of each atom. GET /sets/{set_id}/comparison gives the same as JSON. 409 for another
    set, and before two orders have completed results."""
    found, out = _magnetic_orders(ctx, set_id)
    text = orders_csv(found.name, out.periodic.magnetic_orders, _periodic_notes(found))
    return Response(content=text.encode("utf-8"), media_type="text/csv; charset=utf-8",
                    headers={"Content-Disposition": attachment(f"{found.name}.csv")})


def isomer_input(job, result: Result | None) -> IsomerInput:
    """One job of a set as the comparison reads it; a job without a completed result has no
    energies, and `pending` says whether one may still come."""
    pending = job.state not in (JobState.FINISHED, JobState.FAILED, JobState.CANCELLED)
    return result_isomer_input(job.job_id, job.name, job.method, job.basis, result,
                               pending=pending)


def set_results(ctx, set_id: str, what: str) -> list[tuple[object, Result | None]]:
    """Each job of the set, in submission order, with its result when it finished with one.
    A set of script jobs raises InvalidOperation, which says it has no `what`."""
    found = _set(ctx, set_id)
    if found.kind == "script":
        raise InvalidOperation(f"the job set {found.name} holds script jobs, whose results "
                               f"have no {what}")
    jobs = found.jobs
    return [(j, _readable(ctx, j.job_id) if j.state == JobState.FINISHED else None) for j in jobs]


@router.get("/sets/{set_id}/comparison", response_model=ComparisonOut,
            responses=errors(404, 409, validates=False))
def set_comparison(set_id: str, ctx: Ctx, who: Who) -> ComparisonOut:
    """The set's energies compared, with the methods text of its completed results and of jobs
    whose UV-Vis step failed after their ground-state task finished: one group
    per method and basis set, each ranked lowest
    first by ΔG when every job with a result has one and otherwise by ΔE, with ΔE+ZPE, ΔH,
    Boltzmann populations at the Gibbs energies' own temperature, a minimum check per job and a
    sentence in each unit that states the ranking. Jobs without a completed result are listed
    last. Structures of different charge are not compared; different spin states, integration
    grids and effective core potentials are compared with a warning. 409 for a set of script
    jobs."""
    found = _set(ctx, set_id)
    if found.kind == "qmmm":
        results = [(j.name, _qmmm_result(ctx, j.job_id) if j.state == JobState.FINISHED
                    else None) for j in found.jobs]
        done = [r for _, r in results if isinstance(r, QmmmResult) and r.status == "completed"]
        return ComparisonOut(groups=[], gas_phase=None, qmmm=compare_qmmm(results),
                             stand_in=False,
                             methods_paragraph=qmmm_methods_paragraph(done[0]) if done else None,
                             citations=[dataclasses.asdict(c) for c in
                                        (qmmm_citations(done[0]) if done else [])])
    if found.kind == "periodic":
        return _periodic_comparison(ctx, found)
    pairs = set_results(ctx, set_id, "energy comparison")
    done = [(j.name, r, uv_vis_display(ctx, j.job_id)) for j, r in pairs
            if r is not None and (r.status == "completed" or r.keeps_ground_state)]
    return ComparisonOut(groups=compare([isomer_input(j, r) for j, r in pairs]),
                         gas_phase=GAS_PHASE,
                         stand_in=any(r is not None and is_stub(r) for _, r in pairs),
                         methods_paragraph=set_methods_paragraph(done) if done else None,
                         citations=[dataclasses.asdict(c) for c in set_citations(done)])


@router.post("/sets/{set_id}/spectrum-match", response_model=SpectrumMatchOut,
             responses=errors(403, 404, 409))
def set_spectrum_match(set_id: str, body: SpectrumMatchIn, ctx: Ctx,
                       who: Who) -> SpectrumMatchOut:
    """Rank the set's jobs by how well each predicted IR spectrum, scaled by factor and broadened
    to fwhm, matches a measured trace or peak list (give exactly one), highest score first. The
    score is provisional (core/spectrum_match.py). The request changes nothing. 409 for a set of
    script jobs."""
    if (body.trace is None) == (body.peaks is None):
        raise InputError("give exactly one of trace and peaks")
    if body.trace is not None:
        if len(body.trace.x) != len(body.trace.y):
            raise InputError(f"the measured spectrum has {len(body.trace.x)} wavenumbers but "
                             f"{len(body.trace.y)} values")
        measured: Trace | Peaks = Trace(x=body.trace.x, y=body.trace.y, kind=body.trace.kind)
    else:
        measured = Peaks(body.peaks or [])
    rows = []
    for job, result in set_results(ctx, set_id, "IR spectra to match"):
        vib = result.vibrations if result is not None else None
        if vib is None:
            reason = "no result yet" if result is None else "no frequencies"
            rows.append(SpectrumMatchRow(job_id=job.job_id, name=job.name, score=None,
                                         reason=reason))
            continue
        modes = list(zip(vib.frequencies_cm1, vib.ir_intensities_km_mol, strict=True))
        try:
            score = match_score(modes, body.factor, body.fwhm, measured)
        except ValueError as exc:
            raise InputError(str(exc)) from exc
        rows.append(SpectrumMatchRow(job_id=job.job_id, name=job.name, score=score, reason=None))
    rows.sort(key=lambda r: (r.score is None, -(r.score or 0.0)))  # stable: submission order
    kind = "trace" if isinstance(measured, Trace) else "peaks"
    best = best_match([(r.job_id, r.score) for r in rows])
    best_note = None
    if best is None and any(r.score for r in rows):
        best_note = (f"No molecule's score leads the next by {BEST_MARGIN:.2f} or more, so the "
                     "workbench names no best match.")
    elif best is None:
        best_note = "Every score is 0, so no molecule matches the measured spectrum."
    return SpectrumMatchOut(
        rows=rows, kind=kind, best_job_id=best, best_note=best_note, note=SPECTRUM_MATCH_NOTE,
        explanation=(TRACE_EXPLANATION if kind == "trace" else PEAK_EXPLANATION) + " "
        + COMMON_EXPLANATION)


def set_paper_download(ctx, set_id: str):
    record = _set(ctx, set_id)
    name = record.name
    if record.set_kind == "magnetic-orders":
        record, out = _magnetic_orders(ctx, set_id)
        done = [(j.job_id, j.name, r) for j, r in _periodic_jobs(ctx, record)
                if isinstance(r, PeriodicResult) and r.status == "completed"]
        return paper_download(name, magnetic_paper_zip(
            name, done, out.periodic.magnetic_orders, out.methods_paragraph,
            [c.full for c in out.citations], _periodic_notes(record)))
    if record.set_kind in ("equation-of-state", "elastic-constants"):
        eos = record.set_kind == "equation-of-state"
        record, out = (_equation_of_state if eos else _elastic_constants)(ctx, set_id)
        done = [(j.job_id, j.name, r) for j, r in _periodic_jobs(ctx, record)
                if isinstance(r, PeriodicResult) and r.status == "completed"]
        compared = out.periodic
        return paper_download(name, (eos_paper_zip if eos else elastic_paper_zip)(
            name, done, compared.equation_of_state if eos else compared.elastic_constants,
            compared.reason, out.methods_paragraph, [c.full for c in out.citations],
            _periodic_notes(record)))
    pairs = set_results(ctx, set_id, "download for a paper")
    entries = [paper_entry(ctx, j.job_id, r) for j, r in pairs]
    if not any(e.completed for e in entries):
        raise InvalidOperation(f"no job of the job set {name} has a completed result, so there "
                               "is nothing to download for a paper")
    comparison = compare([isomer_input(j, r) for j, r in pairs])
    barriers = reaction_table(ctx, set_id) if record.set_kind == "reaction" else None
    conformers = (nmr_set_sentences(ctx.storage.job_set(record.set_id))
                  if record.set_kind == "nmr" else "")
    return paper_download(name, paper_zip(entries, set_name=name, comparison=comparison,
                                          barriers=barriers, set_sentences=conformers))


@router.get("/sets/{set_id}/paper", response_class=Response,
            responses={**errors(404, 409, validates=False), **PAPER_ZIP_RESPONSE})
def set_paper(set_id: str, ctx: Ctx, who: Who) -> Response:
    """A job set as one ZIP for a paper: one folder per molecule with the files of
    GET /jobs/{job_id}/paper, every structure in structures.xyz, the comparison of the set's
    energies (comparison.csv), each molecule's predicted IR spectrum on one 2 cm⁻¹ grid
    (spectra.csv), a reaction set's barriers with its saved choices (barriers.csv), METHODS.md
    with one methods paragraph per level of theory naming its molecules and one numbered
    reference list, and README.txt. For an equation of state the ZIP holds equation-of-state.csv
    and a folder per volume with the files of a periodic job, for elastic constants
    elastic-constants.csv and a folder per strained cell, and for magnetic orders
    magnetic-orders.csv and a folder per order. 409 when no job has a completed
    result or the ZIP is above 200 MB."""
    return zip_response(set_paper_download(ctx, set_id))


@router.post("/sets/{set_id}/paper-link", response_model=PaperLinkOut,
             responses=errors(403, 404, 409, validates=False))
def set_paper_link(set_id: str, ctx: Ctx, who: Who) -> PaperLinkOut:
    """A single-use link to the ZIP of GET /sets/{set_id}/paper, for a browser that downloads by
    following a link; the ZIP is built now, so a set that cannot be downloaded answers 409 here.
    The link works once, for 60 seconds."""
    download = set_paper_download(ctx, set_id)
    return paper_link(ctx, _set(ctx, set_id).project_id, download)
