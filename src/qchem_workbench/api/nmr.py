"""Routes for a job's NMR view: the 1H and 13C shifts of its shieldings with the conversion that
produced them, and a new TMS reference job for its level."""

from datetime import datetime
from pathlib import Path
from typing import Annotated, Literal

from fastapi import APIRouter, Query
from fastapi.responses import Response
from pydantic import BaseModel, ConfigDict, Field

from ..chem.conformers import ConformerSettings
from ..core.errors import InputError
from ..core.methods_text import with_citations
from ..core.molecule import Molecule
from ..core.nmr_level import engine_mismatch, level_of_result, same_level
from ..core.nmr_regressions import published_regressions
from ..core.nmr_sets import NmrSetAverage
from ..core.nmr_shifts import (
    SHIFT_NUCLEI,
    NmrDisplay,
    NmrShifts,
    TmsConversion,
    choose_conversions,
    shifts_for,
    tms_conversion,
)
from ..core.nmr_step import check_nmr_basis_covers
from ..core.result import Result
from ..jobs.manager import SubmissionRequest
from ..jobs.references import ReferenceState, reference_state
from ..storage.annotations import MeasuredShiftIn
from ..storage.base import NotFound
from .app import Ctx, Who, _checked_id, errors, finished_result
from .models import (
    MAX_DEPENDENCIES,
    MAX_FILES,
    MAX_INPUT_CHARS,
    MAX_NAME_CHARS,
    MAX_TARGET_NAME_CHARS,
    Id,
    Priority,
    SubmissionOut,
    XyzFiles,
)

router = APIRouter(prefix="/api/v1")


class PublishedRegressionOut(BaseModel):
    id: str
    nucleus: Literal["H", "C"]
    label: str
    citation: str


class NmrShiftsOut(NmrShifts):
    published: list[PublishedRegressionOut] = Field(description=(
        "The published regressions fitted at this job's levels, which reference=published:<id> "
        "chooses."))
    reference_job_id: str | None = Field(description="The newest TMS reference job at the "
                                         "job's level; null when there is none.")
    reference_state: ReferenceState = Field(description=(
        "finished: its shieldings convert this job's; pending: it has not finished; failed: it "
        "ended without shieldings; missing: there is none, or it ran on another engine."))


class NmrReferenceOut(BaseModel):
    reference_job_id: str


def _check_count(measured) -> None:
    """413 for more measured shifts of a nucleus than a record holds."""
    from ..storage.annotations import MAX_MEASURED_SHIFTS, RecordTooLarge

    for nucleus, values in measured.items():
        if len(values) > MAX_MEASURED_SHIFTS:
            raise RecordTooLarge(f"{len(values)} measured {nucleus} shifts is more than "
                                 f"{MAX_MEASURED_SHIFTS}, the most a record holds")


class NmrAnnotationsOut(BaseModel):
    measured: dict[Literal["H", "C"], list[MeasuredShiftIn]]
    merges: list[list[int]]
    splits: list[int]
    reference: str
    nucleus_view: Literal["H", "C"]
    updated_at: datetime | None


class NmrAnnotationsIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    measured: dict[Literal["H", "C"], list[MeasuredShiftIn]] = Field(
        default_factory=lambda: {"H": [], "C": []})
    merges: list[list[int]] = Field(default_factory=list, max_length=300)
    splits: list[int] = Field(default_factory=list, max_length=300)
    reference: str = "auto"
    nucleus_view: Literal["H", "C"] = "H"
    base_updated_at: datetime | None = Field(default=None, description=(
        "The updated_at of the record the change was based on (null: nothing saved yet)."))


def _nmr_result(ctx, job_id: str) -> Result:
    result = finished_result(ctx, job_id)
    if result.nmr is None:
        raise NotFound(f"job {job_id} has no NMR shieldings: its input has no "
                       "[calculation.nmr] step, or the step did not finish")
    return result


def _reference(ctx, result: Result) -> tuple[ReferenceState, str | None, TmsConversion | None,
                                              str | None]:
    """(state, reference job ID, TMS conversion when finished at the same engine, a note)."""
    level = level_of_result(result)
    state, spec = reference_state(ctx.storage, level)
    if spec is None:
        return state, None, None, ("No TMS reference job exists at this level. Choose Compute "
                                   "the TMS reference to submit one.")
    if state == "pending":
        return state, spec.job_id, None, (f"The shifts appear when the TMS reference job "
                                          f"{spec.name} has finished.")
    if state == "failed":
        return state, spec.job_id, None, ("The TMS reference job failed. Choose Compute the TMS "
                                          "reference again.")
    reference = finished_result(ctx, spec.job_id)
    if reference.nmr is None:
        return "missing", spec.job_id, None, (
            "The TMS reference has no shieldings. Choose Compute the TMS reference again.")
    reference_level = level_of_result(reference)
    if not same_level(reference_level, level):
        if not level.commits_known():
            return "missing", spec.job_id, None, engine_mismatch(level, reference_level,
                                                                 "a TMS reference")
        return "missing", spec.job_id, None, (
            "The TMS reference at this level ran on other engine versions or another "
            "pyscf-properties commit, or does not record its commit, so it is not used. Choose "
            "Compute the TMS reference to submit one with this engine.")
    return state, spec.job_id, tms_conversion(reference, spec.job_id, level), None


def nmr_display(ctx, result: Result, policy: str | None = None) -> NmrDisplay | None:
    """The conversions the job's NMR view uses (the conversion saved with the job unless
    `policy` names one), for its methods paragraph; None for a result without shieldings. A
    conversion that cannot be chosen leaves the paragraph's general sentence."""
    from ..storage.annotations import NmrAnnotations
    from ..storage.base import CorruptRecord

    if result.nmr is None:
        return None
    if policy is None:
        try:
            policy = (_job_store(ctx, result.job_id).load() or NmrAnnotations()).reference
        except CorruptRecord:
            policy = "auto"
    try:
        _, _, tms, _ = _reference(ctx, result)
        conversions, _ = choose_conversions(result, policy=policy, tms=tms)
    except (ValueError, NotFound):
        return NmrDisplay()
    return NmrDisplay(conversions=conversions)


class PairOut(BaseModel):
    value_ppm: float
    atoms: list[int]
    label: str
    group: str | None
    computed_ppm: float | None
    difference_ppm: float | None = Field(description="Computed minus measured.")
    how: Literal["assigned", "ordered", "unpaired"]


class MatchOut(BaseModel):
    pairs: list[PairOut]
    unpaired_groups: list[str]
    mae_ppm: float | None
    max_abs_ppm: float | None
    note: str


PAIRING_NOTE = ("Measured shifts without atom numbers are paired with computed groups in order "
                "of value, so that the sum of the differences is smallest. This pairing is a "
                "reading aid, not an assignment.")


class NmrShiftsMatchOut(NmrShiftsOut):
    match: dict[Literal["H", "C"], MatchOut | None] = Field(description=(
        "The measured shifts saved with the job paired with the computed groups of each "
        "nucleus; null for a nucleus without measured shifts or without computed shifts."))


def _match(shifts: NmrShifts, measured) -> dict:
    from ..core.nmr import ComputedGroup, MeasuredShift, match_shifts

    out: dict = {}
    for nucleus in SHIFT_NUCLEI:
        values = measured.get(nucleus, [])
        groups = [ComputedGroup(g.key, g.atoms, g.shift_ppm) for g in shifts.groups
                  if g.element == nucleus and g.shift_ppm is not None]
        if not values or not groups:
            out[nucleus] = None
            continue
        try:
            m = match_shifts([MeasuredShift(v.value_ppm, tuple(v.atoms), v.label)
                              for v in values], groups)
        except ValueError as exc:
            raise InputError(str(exc)) from exc
        out[nucleus] = MatchOut(
            pairs=[PairOut(value_ppm=p.measured.value_ppm, atoms=list(p.measured.atoms),
                           label=p.measured.label, group=p.group_key,
                           computed_ppm=p.computed_ppm, difference_ppm=p.difference_ppm,
                           how=p.how) for p in m.pairs],
            unpaired_groups=m.unpaired_groups, mae_ppm=m.mae_ppm, max_abs_ppm=m.max_abs_ppm,
            note=PAIRING_NOTE)
    return out


def _job_store(ctx, job_id: str):
    from ..storage.annotations import NmrAnnotationStore

    return NmrAnnotationStore(ctx.storage.job_path(_checked_id(job_id, "job")))


def job_shifts(ctx, job_id: str, reference: str | None = None) -> NmrShiftsMatchOut:
    """The job's shifts as GET /jobs/{job_id}/nmr serves them: with the saved conversion unless
    `reference` names one, the saved merges and splits, and the saved measured shifts paired."""
    from ..chem.nmr_equivalence import GROUPING_SOURCE, apply_overrides, equivalence_groups
    from ..storage.annotations import NmrAnnotations

    result = _nmr_result(ctx, job_id)
    saved = _job_store(ctx, job_id).load() or NmrAnnotations()
    policy = reference or saved.reference
    state, ref_id, tms, ref_note = _reference(ctx, result)
    try:
        conversions, notes = choose_conversions(result, policy=policy, tms=tms)
    except ValueError as exc:
        raise InputError(str(exc)) from exc
    if ref_note is not None and any(n not in conversions for n in SHIFT_NUCLEI):
        notes.append(ref_note)
    grouping = equivalence_groups(result.final_molecule)
    try:
        groups = apply_overrides(grouping.groups, saved.merges, saved.splits)
    except ValueError as exc:
        raise InputError(f"the saved merges and splits cannot be applied: {exc}") from exc
    shifts = shifts_for(result, conversions, groups, job_id=job_id,
                        rdkit_version=grouping.rdkit_version, grouping_source=GROUPING_SOURCE,
                        warnings=grouping.warnings, notes=notes)
    level = level_of_result(result)
    published = [PublishedRegressionOut(id=r.id, nucleus=r.nucleus,
                                        label=f"{r.source} ({r.program})", citation=r.citation)
                 for nucleus in SHIFT_NUCLEI for r in published_regressions(level, nucleus)]
    return NmrShiftsMatchOut(**shifts.model_dump(), published=published,
                             reference_job_id=ref_id, reference_state=state,
                             match=_match(shifts, saved.measured))


@router.get("/jobs/{job_id}/nmr", response_model=NmrShiftsMatchOut,
            responses=errors(404, 409))
def job_nmr(job_id: str, ctx: Ctx, who: Who,
            reference: Annotated[str | None, Query(description=(
                "How shieldings become shifts: auto (the workbench's fitted regression when one "
                "applies, otherwise TMS), tms, regression, or published:<id>. Without it, the "
                "conversion saved with the job (auto when none is saved)."))] = None,
            ) -> NmrShiftsMatchOut:
    """The 1H and 13C shifts of a finished job's NMR shieldings, per atom and per group of
    equivalent atoms (with the merges and splits saved with the job), with the conversion of
    each nucleus and notes that say which and why, and the saved measured shifts paired with
    the computed groups. Other nuclei show shieldings only. Without a finished TMS reference at
    the job's level and without a regression, every shift is null and a note says why. 404 when
    the result has no NMR shieldings; 422 for a published regression that was not fitted at the
    job's levels."""
    return job_shifts(ctx, job_id, reference)


@router.get("/jobs/{job_id}/nmr-annotations", response_model=NmrAnnotationsOut,
            responses=errors(404, validates=False))
def job_nmr_annotations(job_id: str, ctx: Ctx, who: Who) -> NmrAnnotationsOut:
    """The researcher's NMR data saved with the job: measured shifts, group merges and splits,
    and the conversion and nucleus chosen on the NMR view. A job without saved data answers the
    defaults with updated_at null."""
    from ..storage.annotations import NmrAnnotations

    return NmrAnnotationsOut(**(_job_store(ctx, job_id).load() or NmrAnnotations()).model_dump())


@router.put("/jobs/{job_id}/nmr-annotations", response_model=NmrAnnotationsOut,
            responses=errors(403, 404, 409, 507))
def save_job_nmr_annotations(job_id: str, body: NmrAnnotationsIn, ctx: Ctx,
                             who: Who) -> NmrAnnotationsOut:
    """Save the researcher's NMR data with the job, in place of what it had, as
    <job folder>/researcher/nmr.json. With base_updated_at, the save goes ahead only while the
    saved record is still that one (409 otherwise). More than 1,000 measured shifts of a nucleus
    is refused with 413; a shift outside -50 to 400 ppm with 422."""
    from pydantic import ValidationError

    from ..storage.annotations import NmrAnnotations
    from .app import _validation_text

    store = _job_store(ctx, job_id)
    _check_count(body.measured)
    try:
        record = NmrAnnotations(**body.model_dump(exclude={"base_updated_at"}),
                                route=who.route, actor=who.actor)
    except ValidationError as exc:
        raise InputError(_validation_text(exc.errors())) from exc
    return NmrAnnotationsOut(**store.save(record, base=body.base_updated_at).model_dump())


NMR_EXPORT_TYPES = {"csv": "text/csv; charset=utf-8",
                    "jcamp": "chemical/x-jcamp-dx; charset=utf-8"}


@router.get("/jobs/{job_id}/nmr/export", response_class=Response,
            responses={**errors(404, 409), 200: {
                "description": "The shifts as CSV or a JCAMP-DX peak table.",
                "content": {"text/csv": {"schema": {"type": "string"}},
                            "chemical/x-jcamp-dx": {"schema": {"type": "string"}}}}})
def job_nmr_export(job_id: str, ctx: Ctx, who: Who,
                   nucleus: Annotated[Literal["H", "C"], Query(description="H or C.")],
                   format: Annotated[Literal["csv", "jcamp"], Query(description=(
                       "csv for text/csv, jcamp for a JCAMP-DX 5.01 peak table."))] = "csv",
                   ) -> Response:
    """A finished job's shifts of one nucleus as a file, with the conversion and groups the NMR
    view uses. Each file states its conversion and that the values are for the gas phase."""
    from ..core.nmr_shifts import nmr_csv, nmr_jcamp

    shifts = job_shifts(ctx, job_id)
    name = ctx.storage.spec(job_id).name
    text = (nmr_csv(shifts, nucleus, header=[f"{name}: computed NMR shifts"]) if format == "csv"
            else nmr_jcamp(shifts, nucleus, title=f"{name} computed NMR shifts"))
    return Response(content=text.encode("utf-8"), media_type=NMR_EXPORT_TYPES[format])


@router.post("/jobs/{job_id}/nmr/reference", response_model=NmrReferenceOut,
             responses=errors(403, 404, 409, validates=False))
def submit_nmr_reference(job_id: str, ctx: Ctx, who: Who) -> NmrReferenceOut:
    """Submit a TMS reference job at the job's level on the job's target, in the "NMR
    references" project, and answer its job ID. A pending reference at the level is answered
    instead of a new one; a failed one, or one that ran on another engine version, is replaced."""
    result = _nmr_result(ctx, job_id)
    spec = ctx.storage.spec(_checked_id(job_id, "job"))
    state, ref_id, tms, _ = _reference(ctx, result)
    if state == "pending" or tms is not None:
        return NmrReferenceOut(reference_job_id=ref_id)
    request = SubmissionRequest(project_id=spec.project_id, calculation=spec.calculation,
                                molecules=(), route=who.route, target=spec.target,
                                actor=who.actor)
    new_id = ctx.manager.ensure_reference(request, force=state != "missing" or ref_id is not None)
    return NmrReferenceOut(reference_job_id=new_id)


# NMR sets -------------------------------------------------------------------------------------

class NmrSetIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    project: str = Field(min_length=1, max_length=MAX_NAME_CHARS)  # the project's name or ID
    name: str = Field(min_length=1, max_length=MAX_NAME_CHARS)
    input_toml: str = Field(min_length=1, max_length=MAX_INPUT_CHARS, description=(
        "A job file with [calculation], [calculation.nmr] and one [[molecule]] per candidate "
        "(or per conformer, with conformer_search false and the candidate's name repeated)."))
    files: XyzFiles = Field(default_factory=dict, max_length=MAX_FILES)
    conformer_search: bool = True
    conformer_settings: ConformerSettings | None = None
    target: str = Field(default="local", min_length=1, max_length=MAX_TARGET_NAME_CHARS)
    after: list[Id] = Field(default_factory=list, max_length=MAX_DEPENDENCIES)
    priority: Priority = 0


class ConformerSearchOut(BaseModel):
    candidate: str
    rotatable_bonds: int
    found_in_window: int
    kept: int
    force_field: str
    warnings: list[str]


class NmrSetSubmissionOut(SubmissionOut):
    conformer_searches: list[ConformerSearchOut]


NO_NMR_SECTION = "An NMR set needs a [calculation.nmr] section in its job file."


@router.post("/sets/nmr", response_model=NmrSetSubmissionOut, status_code=201,
             responses=errors(403, 404, 409, 413, 507))
def submit_nmr_set(body: NmrSetIn, ctx: Ctx, who: Who) -> NmrSetSubmissionOut:
    """Submit an NMR set: one job per conformer of each candidate, held in one job set whose
    record names each job's candidate and conformer. With conformer_search, the service searches
    each candidate's conformers with RDKit (chem/conformers.py) and submits the ones it keeps;
    without it, each [[molecule]] is one conformer of the candidate it names, and molecules that
    share a name must be conformers of one molecule. 422 without [calculation.nmr]."""
    from ..chem.conformers import check_same_molecule, search_conformers
    from ..chem.materialise import build_molecules
    from ..core.calculation import resolve
    from ..core.inputfile import parse_job_input
    from ..storage.records import NmrMember, NmrSetInfo
    from .app import _submit

    project = ctx.storage.find_project(body.project)
    job = parse_job_input(body.input_toml, Path("the job input"), files=body.files)
    if job.calculation is None:
        raise InputError("An NMR set runs a calculation, so its job file needs [calculation].")
    if job.calculation.nmr is None:
        raise InputError(NO_NMR_SECTION)
    calculation = resolve(job.calculation)
    molecules = build_molecules(job)
    for molecule in molecules:
        check_nmr_basis_covers(calculation.nmr, molecule.elements)
    by_candidate: dict[str, list[Molecule]] = {}
    for i, molecule in enumerate(molecules):
        by_candidate.setdefault(molecule.name or f"candidate {i + 1}", []).append(molecule)
    submitted: list[Molecule] = []
    members: list[NmrMember] = []
    names: list[str] = []
    searches: list[ConformerSearchOut] = []
    settings = None
    rdkit_version = None
    for candidate, group in by_candidate.items():
        if body.conformer_search:
            if len(group) > 1:
                raise InputError(f"the candidate {candidate} is given {len(group)} times; with a "
                                 "conformer search, give each candidate once")
            search = search_conformers(group[0], body.conformer_settings)
            settings, rdkit_version = search.settings, search.rdkit_version
            searches.append(ConformerSearchOut(
                candidate=candidate, rotatable_bonds=search.rotatable_bonds,
                found_in_window=search.found_in_window, kept=len(search.conformers),
                force_field=search.force_field, warnings=list(search.warnings)))
            for c in search.conformers:
                submitted.append(c.molecule)
                names.append(f"{candidate}, conformer {c.index}")
                members.append(NmrMember(job_id="pending", candidate=candidate,
                                         conformer=c.index,
                                         force_field_energy_kj_mol=c.force_field_energy_kj_mol,
                                         source="conformer-search"))
        else:
            for k, molecule in enumerate(group, 1):
                check_same_molecule(group[0], molecule)
                submitted.append(molecule)
                names.append(f"{candidate}, conformer {k}" if len(group) > 1 else candidate)
                members.append(NmrMember(job_id="pending", candidate=candidate, conformer=k,
                                         source="researcher"))
    info = NmrSetInfo(candidates=tuple(by_candidate), members=tuple(members),
                      conformer_settings=settings, rdkit_version=rdkit_version)
    out = _submit(ctx, who, project_id=project.record.project_id, calculation=calculation,
                  molecules=submitted, target=body.target, after=body.after,
                  priority=body.priority, set_name=body.name, names=names, nmr_set=info)
    return NmrSetSubmissionOut(**out.model_dump(), conformer_searches=searches)


def _nmr_set(ctx, set_id: str):
    record = ctx.storage.job_set(_checked_id(set_id, "job set"))
    if record.kind != "nmr" or record.nmr is None:
        raise NotFound(f"the job set {record.name} is not an NMR set")
    return record


@router.get("/sets/{set_id}/nmr", response_model=NmrSetAverage, responses=errors(404))
def set_nmr(set_id: str, ctx: Ctx, who: Who,
            reference: Annotated[str | None, Query(description=(
                "How shieldings become shifts, as for GET /jobs/{job_id}/nmr; without it, the "
                "conversion saved with the set."))] = None,
            ) -> NmrSetAverage:
    """The Boltzmann-averaged shifts of each candidate of an NMR set, with each conformer's
    weight or the reason it was left out, and the candidates ranked against the measured shifts
    saved with the set. 404 for a set that is not an NMR set."""
    from ..core.errors import InputError as _InputError
    from ..core.nmr_sets import RANKING_NOTE, average_candidate, rank_candidates
    from ..storage.annotations import NmrSetAnnotations
    from .sets import _readable

    record = _nmr_set(ctx, set_id)
    if reference is None:
        reference = (_set_store(ctx, record).load() or NmrSetAnnotations()).reference
    status = {spec.job_id: st for spec, st in ctx.storage.jobs(set_id=set_id)}
    candidates = []
    for name in record.nmr.candidates:
        rows = []
        for member in (m for m in record.nmr.members if m.candidate == name):
            st = status.get(member.job_id)
            state = st.state.value if st is not None else "missing"
            result = _readable(ctx, member.job_id) if state == "finished" else None
            rows.append((member, result, state))
        done = [r for _, r, _ in rows if r is not None and r.nmr is not None]
        conversions, notes = {}, []
        if done:
            lowest = min(done, key=lambda r: r.energy_hartree)
            _, _, tms, _ = _reference(ctx, lowest)
            try:
                conversions, notes = choose_conversions(lowest, policy=reference, tms=tms)
            except ValueError as exc:
                raise _InputError(str(exc)) from exc
        candidates.append(average_candidate(name, rows, conversions, job_id=set_id))
    measured = _set_measured(ctx, record)
    ranking, ranked_by = rank_candidates(candidates, measured)
    notes = [RANKING_NOTE] if ranked_by else []
    return NmrSetAverage(set_id=set_id, candidates=tuple(candidates), ranking=ranking,
                         ranked_by=ranked_by, notes=tuple(notes),
                         methods_sentences=with_citations(nmr_set_sentences(record)))


def _set_store(ctx, record):
    from ..storage.annotations import NmrSetAnnotationStore

    return NmrSetAnnotationStore(ctx.storage.project_path(record.project_id), record.set_id)


def _set_measured(ctx, record) -> dict:
    """The measured shifts saved with the set, by nucleus, as core/nmr.py reads them."""
    from ..core.nmr import MeasuredShift

    saved = _set_store(ctx, record).load()
    if saved is None:
        return {}
    return {n: [MeasuredShift(v.value_ppm, (), v.label) for v in values]
            for n, values in saved.measured.items()}


class NmrSetAnnotationsOut(BaseModel):
    measured: dict[Literal["H", "C"], list[MeasuredShiftIn]]
    reference: str
    updated_at: datetime | None


class NmrSetAnnotationsIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    measured: dict[Literal["H", "C"], list[MeasuredShiftIn]] = Field(
        default_factory=lambda: {"H": [], "C": []})
    reference: str = "auto"
    base_updated_at: datetime | None = None


@router.get("/sets/{set_id}/nmr-annotations", response_model=NmrSetAnnotationsOut,
            responses=errors(404, validates=False))
def set_nmr_annotations(set_id: str, ctx: Ctx, who: Who) -> NmrSetAnnotationsOut:
    """The measured shifts and the conversion saved with an NMR set."""
    from ..storage.annotations import NmrSetAnnotations

    record = _nmr_set(ctx, set_id)
    saved = _set_store(ctx, record).load() or NmrSetAnnotations()
    return NmrSetAnnotationsOut(**saved.model_dump())


@router.put("/sets/{set_id}/nmr-annotations", response_model=NmrSetAnnotationsOut,
            responses=errors(403, 404, 409, 507))
def save_set_nmr_annotations(set_id: str, body: NmrSetAnnotationsIn, ctx: Ctx,
                             who: Who) -> NmrSetAnnotationsOut:
    """Save measured shifts and the conversion with an NMR set. Atom numbers differ between
    candidates, so a measured shift that names atoms is refused with 422."""
    from pydantic import ValidationError

    from ..storage.annotations import NmrSetAnnotations
    from .app import _validation_text

    record = _nmr_set(ctx, set_id)
    _check_count(body.measured)
    try:
        saved = NmrSetAnnotations(**body.model_dump(exclude={"base_updated_at"}),
                                  route=who.route, actor=who.actor)
    except ValidationError as exc:
        raise InputError(_validation_text(exc.errors())) from exc
    out = _set_store(ctx, record).save(saved, base=body.base_updated_at)
    return NmrSetAnnotationsOut(**out.model_dump())


def nmr_set_sentences(record) -> str:
    """The conformer sentences of an NMR set's methods text, with their citation tokens."""
    info = record.nmr
    if info.conformer_settings is not None:
        s = {k: v.value for k, v in info.conformer_settings.items()}
        return (f"Conformers were generated with RDKit {info.rdkit_version} {{cite:rdkit}} using "
                "the ETKDG method {cite:etkdg} {cite:etkdgv3} and optimised with "
                f"the MMFF94 force field {{cite:mmff94}}; at most {s['max_conformers']} "
                f"conformers within {s['energy_window_kj_mol']:g} kJ/mol of the lowest were "
                "optimised as described above. Shifts were Boltzmann-averaged over the distinct "
                "conformers.")
    return ("Shifts were Boltzmann-averaged over conformers provided by the researcher.")


def paper_nmr_files(ctx, job_id: str, name: str) -> tuple[tuple[str, str], ...]:
    """The NMR files of a job's download for a paper: each nucleus's shifts as CSV with the
    conversion the NMR view uses, and the measured shifts saved with the job. A job whose shifts
    cannot be computed or whose saved record cannot be read gets none, and the log says why."""
    import json
    import logging

    from ..core.nmr_shifts import nmr_csv
    from ..storage.base import CorruptRecord

    try:
        shifts = job_shifts(ctx, job_id)
        saved = _job_store(ctx, job_id).load()
    except (InputError, NotFound, CorruptRecord) as exc:
        logging.getLogger(__name__).warning(
            "the download for a paper leaves out the NMR shifts of job %s: %s", job_id, exc)
        return ()
    header = [f"{name}: computed NMR shifts"]
    files = [("-nmr-1H.csv", nmr_csv(shifts, "H", header=header)),
             ("-nmr-13C.csv", nmr_csv(shifts, "C", header=header))]
    if saved is not None and any(saved.measured.values()):
        files.append(("-nmr-measured.json", json.dumps(
            {n: [m.model_dump() for m in v] for n, v in saved.measured.items()},
            indent=1) + "\n"))
    return tuple(files)
