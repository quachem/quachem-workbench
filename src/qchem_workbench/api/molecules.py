"""Routes for getting a molecule in and for taking a project out (spec section 4, "Molecule input
and editing" and "Sharing"): the method list with its caveat notes, the preparation of a
structure from SMILES, a sketch or a file, and the project archive. They use the same
credentials and error documents as every other route. The PubChem name lookup uses its
own client (chem/pubchem.py).
"""

import threading
from pathlib import Path
from typing import Annotated, Any, Literal

import anyio.to_thread
from fastapi import APIRouter, Depends, FastAPI, HTTPException, Query, Request
from fastapi.responses import JSONResponse, Response, StreamingResponse
from fastapi.security import APIKeyQuery
from pydantic import BaseModel, ConfigDict, Field

from ..chem.depict import depiction_svg, molblock_2d, rdkit_molecule
from ..chem.prepare import MAX_ATOMS, MAX_SMILES_CHARS, prepare_molecule
from ..chem.pubchem import (
    MAX_NAME_CHARS,
    LookupNotFound,
    LookupTurnedOff,
    LookupUnavailable,
    NameLookup,
)
from ..chem.smiles_help import explain_smiles, looks_like_name
from ..core.basis import (
    UnknownBasisError,
    basis_elements,
    check_basis_covers,
    display_name,
    search_basis_names,
)
from ..core.calculation import resolve
from ..core.defaults import DEFAULTS, FORM_SETTINGS, SETTING_LABEL
from ..core.errors import InputError, SettingError
from ..core.inputfile import parse_job_input
from ..core.methods import (
    BASIS_DISPLAY,
    METHODS,
    NMR_METHODS,
    NMR_REFUSED,
    UV_VIS_METHODS,
    UV_VIS_REFUSED,
)
from ..core.molecule import Molecule, parse_xyz
from ..core.nmr_step import NMR_DEFAULTS, NMR_SETTING_LABELS
from ..core.setting_names import UV_VIS_SETTING_LABEL, setting_label, uv_vis_setting_label
from ..core.solvents import all_solvents
from ..core.uvvis import uv_vis_defaults
from ..core.validation_status import (
    UnvalidatedCapability,
    custom_script_capabilities,
    unvalidated_capabilities,
)
from ..storage.archive import (
    ArchiveRefused,
    ArchiveTooLarge,
    ExportStream,
    plan_export,
    stream_export,
)
from .app import Ctx, Who, errors
from .downloads import ZipDownload, disposition, zip_response
from .models import (
    MAX_FILES,
    MAX_INPUT_CHARS,
    SolventOut,
    UvVisDefaultOut,
    UvVisMethodOut,
    UvVisRefusedOut,
    XyzFiles,
)

router = APIRouter(prefix="/api/v1")
MAX_STRUCTURE_CHARS = 1_000_000
# Preparation is CPU work in a thread of the service's pool. At most two run at once, so a
# burst of requests waits its turn and the scheduler and the other routes keep their threads.
_PREPARING = threading.BoundedSemaphore(2)
# The longest a request waits for its turn before it is refused with 503, so that waiting
# requests never fill the service's thread pool.
WAIT_FOR_TURN_S = 3.0
# At most two archives are made at once, and one per project.
_ARCHIVING = threading.BoundedSemaphore(2)
_ARCHIVING_PROJECTS: set[str] = set()
_ARCHIVING_LOCK = threading.Lock()


class Busy(Exception):
    """The service is doing as much of this as it will at once (503)."""


class MethodOut(BaseModel):
    name: str
    display: str
    default_basis: str
    basis_fixed: bool = Field(description="True when the method is defined with its own basis "
                                          "set, so the basis cannot be chosen.")
    gpu_enabled: bool
    cpu_gradients: bool = Field(
        description="False when optimisations and frequencies need the GPU.")
    density_fitting: bool = Field(description="True when the method runs with density fitting.")
    density_fitting_provisional: bool = Field(description=(
        "True when the density-fitting choice is a provisional default of the workbench."))
    density_fitting_source: str
    notes: str = Field(description="Plain-language caveats, shown wherever a researcher chooses "
                                   "a method.")
    source: str


class BasisOut(BaseModel):
    name: str
    display: str


class DefaultOut(BaseModel):
    key: str = Field(description="The setting's name in a job input.")
    label: str = Field(description="The setting's plain name, as the interface prints it.")
    value: Any = Field(description="The value the workbench uses when the researcher leaves "
                                   "the setting alone.")
    provisional: bool = Field(description="True until a chemist has reviewed the default.")
    source: str
    tasks: list[str] = Field(description="The tasks the setting applies to.")


class BasisListOut(BaseModel):
    curated: list[BasisOut] = Field(description="The basis sets the workbench offers first.")
    matches: list[BasisOut] = Field(description="Every basis set whose name contains the "
                                                "search text, best match first.")


class BasisCheckIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: str = Field(min_length=1, max_length=100)
    elements: list[str] = Field(max_length=120, description=(
        "The element symbols of the molecules the basis set is for."))


class BasisCheckOut(BaseModel):
    ok: bool
    message: str = Field(description="What the check found, in plain words.")
    suggestions: list[str] = Field(description="Close basis set names when the name is unknown.")


class NmrMethodOut(BaseModel):
    name: str
    display: str
    default_basis: str
    gpu_enabled: bool = Field(description=(
        "True when the NMR step of this method may run on the GPU, because its GPU-against-CPU "
        "engine test passes."))
    notes: str
    source: str


class MethodsOut(BaseModel):
    methods: list[MethodOut]
    bases: list[BasisOut]
    defaults: list[DefaultOut] = Field(description=(
        "Every setting a job leaves at its default, in the order a researcher meets them."))
    default_method: str
    default_method_source: str
    default_method_provisional: bool
    uv_vis_methods: list[UvVisMethodOut] = Field(description=(
        "The methods the UV-Vis step offers, which differ from the ground-state methods."))
    uv_vis_refused: list[UvVisRefusedOut] = Field(description=(
        "Ground-state methods the UV-Vis step refuses, each with the reason."))
    uv_vis_defaults: dict[str, UvVisDefaultOut] = Field(description=(
        "The UV-Vis step's defaults by setting name, and the display defaults fwhm_ev and "
        "shift_ev, each with its source."))
    uv_vis_labels: dict[str, str] = Field(description=(
        "The plain name of each UV-Vis step setting, by its name without the uv_vis. prefix."))
    setting_labels: dict[str, str] = Field(description=(
        "The plain name of each setting outside the UV-Vis and NMR steps, "
        "crystal settings included."))
    solvents: list[SolventOut] = Field(description=(
        "The solvents a UV-Vis step can name, with the constants of the solvent model."))
    nmr_methods: list[NmrMethodOut] = Field(description=(
        "The methods the NMR step offers."))
    nmr_refused: list[UvVisRefusedOut] = Field(description=(
        "Ground-state methods the NMR step refuses, each with the reason."))
    nmr_defaults: dict[str, UvVisDefaultOut] = Field(description=(
        "The NMR step's defaults by setting name, each with its source."))



class PrepareIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    format: Literal["smiles", "xyz", "mol", "sdf", "pdb"]
    text: str = Field(min_length=1, max_length=MAX_STRUCTURE_CHARS, description=(
        f"The SMILES string (at most {MAX_SMILES_CHARS} characters) or the file's text."))
    name: str | None = Field(default=None, min_length=1, max_length=200)
    charge: int | None = Field(default=None, ge=-20, le=20, description=(
        "The charge the researcher expects; refused when it contradicts the structure."))


class FragmentOut(BaseModel):
    formula: str
    smiles: str
    xyz: str = Field(description="This molecule alone as XYZ text.")
    molecule: Molecule


class PreparedOut(BaseModel):
    molecule: Molecule | None = Field(description=(
        "The whole structure, or null when `fragments` share no 3D frame "
        "(`together_geometry` false): read `fragments` then."))
    formula: str = Field(description="The formula of the whole structure, all molecules together.")
    xyz: str | None = Field(description=(
        "The structure as XYZ text, which the job input then carries; null when `molecule` is."))
    warnings: list[str]
    together_geometry: bool = Field(default=False, description=(
        "Meaningful when `fragments` is not empty. True when the molecules share a real 3D "
        "frame (a MOL or SDF record with 3D coordinates, a PDB file), so `molecule` is the whole "
        "structure and can be kept as a complex. False for a SMILES string, a flat sketch and "
        "an SDF file of several records: `molecule` and `xyz` are then null and the molecules "
        "can only be added one by one."))
    fragments: list[FragmentOut] = Field(default_factory=list, description=(
        "Empty for one molecule. For a structure of two or more separate molecules (a sketch "
        "of several, a SMILES string with a dot, an SDF file with several records), every "
        "molecule, largest first, so the researcher can add each as its own molecule."))


class NameLookupOut(NameLookup):
    """PubChem's compound for a typed name. Every field was checked before it was kept; show
    them as text, never as HTML."""


def methods_out() -> MethodsOut:
    default = DEFAULTS["method"]
    return MethodsOut(
        methods=[MethodOut(name=m.name, display=m.display, default_basis=m.default_basis,
                           basis_fixed=m.basis_fixed, gpu_enabled=m.gpu_enabled,
                           cpu_gradients=m.cpu_gradients, notes=m.notes, source=m.source,
                           density_fitting=m.density_fitting,
                           density_fitting_provisional=m.density_fitting_provisional,
                           density_fitting_source=m.density_fitting_source)
                 for m in METHODS.values()],
        bases=[BasisOut(name=k, display=v) for k, v in sorted(BASIS_DISPLAY.items())],
        defaults=[DefaultOut(key=k, label=setting_label(k), value=DEFAULTS[k].value,
                             provisional=DEFAULTS[k].provisional, source=DEFAULTS[k].source,
                             tasks=list(FORM_SETTINGS[k]))
                  for k in FORM_SETTINGS],
        default_method=default.value, default_method_source=default.source,
        default_method_provisional=default.provisional,
        uv_vis_methods=[UvVisMethodOut(name=m.name, display=m.display,
                                       default_basis=m.default_basis, basis_fixed=m.basis_fixed,
                                       gpu_enabled=m.gpu_enabled,
                                       pcm_gpu_enabled=m.pcm_gpu_enabled, notes=m.notes,
                                       source=m.source)
                        for m in UV_VIS_METHODS.values()],
        uv_vis_refused=[UvVisRefusedOut(name=k, display=METHODS[k].display, reason=reason)
                        for k, reason in UV_VIS_REFUSED.items()],
        uv_vis_defaults={k: UvVisDefaultOut(label=uv_vis_setting_label(k), value=d.value,
                                            source=d.source,
                                            provisional=d.provisional)
                         for k, d in uv_vis_defaults().items()},
        uv_vis_labels=dict(UV_VIS_SETTING_LABEL),
        setting_labels=dict(SETTING_LABEL),
        solvents=[SolventOut(name=s.name, epsilon=s.epsilon,
                             refractive_index=s.refractive_index) for s in all_solvents()],
        nmr_methods=[NmrMethodOut(name=m.name, display=m.display, default_basis=m.default_basis,
                                  gpu_enabled=m.gpu_supported and m.gpu_enabled, notes=m.notes,
                                  source=m.source)
                     for m in NMR_METHODS.values()],
        nmr_refused=[UvVisRefusedOut(name=k, display=METHODS[k].display, reason=reason)
                     for k, reason in NMR_REFUSED.items()],
        nmr_defaults={k: UvVisDefaultOut(label=NMR_SETTING_LABELS.get(k, k), value=d.value,
                                         source=d.source, provisional=d.provisional)
                      for k, d in NMR_DEFAULTS.items()})


@router.get("/methods", response_model=MethodsOut, responses=errors(validates=False))
def list_methods(ctx: Ctx, who: Who) -> MethodsOut:
    return methods_out()


@router.get("/basis-sets", response_model=BasisListOut, responses=errors())
def list_basis_sets(ctx: Ctx, who: Who, q: Annotated[str, Query(max_length=100)] = "",
                    limit: Annotated[int, Query(ge=1, le=100)] = 20) -> BasisListOut:
    """The curated basis sets, and every basis set whose name contains `q`, ignoring case,
    hyphens, underscores and spaces."""
    return BasisListOut(
        curated=[BasisOut(name=k, display=v) for k, v in sorted(BASIS_DISPLAY.items())],
        matches=[BasisOut(name=n, display=d) for n, d in search_basis_names(q, limit)])


@router.post("/basis-sets/check", response_model=BasisCheckOut, responses=errors(403))
def check_basis_set(body: BasisCheckIn, ctx: Ctx, who: Who) -> BasisCheckOut:
    """Check a basis set name against the elements of the molecules it is for, as the job
    would when it is submitted. A refused name answers 200 with `ok` false."""
    try:
        covered = basis_elements(body.name)
        check_basis_covers(body.name, body.elements)
    except UnknownBasisError as exc:
        return BasisCheckOut(ok=False, message=str(exc), suggestions=exc.suggestions)
    except SettingError as exc:
        return BasisCheckOut(ok=False, message=str(exc), suggestions=[])
    if covered is None:
        message = (f"{display_name(body.name)} is a valid basis set name; the engine checks which "
                   "elements it "
                   "defines when the job starts.")
    else:
        message = (f"{display_name(body.name)} covers "
                   f"{', '.join(body.elements) or 'every element'}.")
    return BasisCheckOut(ok=True, message=message, suggestions=[])


def prepared_out(prepared) -> PreparedOut:
    apart = bool(prepared.fragments) and not prepared.together_geometry
    return PreparedOut(
        molecule=None if apart else prepared.molecule, formula=prepared.formula,
        xyz=None if apart else prepared.molecule.to_xyz(),
        warnings=prepared.warnings, together_geometry=prepared.together_geometry,
        fragments=[FragmentOut(formula=f.formula, smiles=f.smiles, xyz=f.molecule.to_xyz(),
                               molecule=f.molecule) for f in prepared.fragments])


@router.post("/molecules/prepare", response_model=PreparedOut, responses=errors(403))
def prepare(body: PrepareIn, ctx: Ctx, who: Who) -> PreparedOut:
    """Build the 3D structure a job would run from SMILES, a sketch's MOL block or a structure
    file, on this computer with RDKit. Nothing is stored; the job input carries the result. A
    structure of more than 300 atoms or a SMILES string of more than 2000 characters is
    refused with 422."""
    if not _PREPARING.acquire(timeout=WAIT_FOR_TURN_S):
        raise Busy("the service is preparing other structures; try again in a moment")
    try:
        prepared = prepare_molecule(body.format, body.text, name=body.name, charge=body.charge)
    finally:
        _PREPARING.release()
    return prepared_out(prepared)


class CheckIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    text: str = Field(min_length=1, max_length=MAX_SMILES_CHARS, description=(
        "The SMILES string to check, as typed."))


class SmilesProblemOut(BaseModel):
    message: str = Field(description="What is wrong, in plain words.")
    fix: str | None = Field(description="What to type instead, when there is a likely fix.")
    position: int | None = Field(description="The 0-based index of the character at fault.")


class CheckOut(BaseModel):
    ok: bool = Field(description="True when RDKit reads the string, several molecules included.")
    formula: str | None = Field(description="The formula with hydrogens, all molecules together.")
    atoms: int | None = Field(description="The atom count with hydrogens.")
    fragments: int = Field(description="How many separate molecules the string holds; 0 when it "
                                       "cannot be read.")
    problems: list[SmilesProblemOut]
    looks_like_name: bool = Field(description="True when the text reads as a molecule name.")


class DepictIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    format: Literal["smiles", "xyz", "mol"]
    text: str = Field(min_length=1, max_length=MAX_STRUCTURE_CHARS)
    theme: Literal["light", "dark"] = "light"


class DepictOut(BaseModel):
    molblock: str = Field(description="The structure as a MOL block with 2D coordinates, for "
                                      "the sketcher.")


@router.post("/molecules/check", response_model=CheckOut, responses=errors(403))
def check_smiles(body: CheckIn, ctx: Ctx, who: Who) -> CheckOut:
    """Check a SMILES string without preparing it: no 3D coordinates are made, so the answer
    takes milliseconds and the form can ask as the researcher types. A string with a dot is
    several molecules and is `ok`; `problems` holds plain-language explanations otherwise."""
    from rdkit import Chem
    from rdkit.Chem import rdMolDescriptors

    text = body.text.strip()
    name = looks_like_name(text)
    if not _PREPARING.acquire(timeout=WAIT_FOR_TURN_S):
        raise Busy("the service is checking other structures; try again in a moment")
    try:
        mol = None if any(c.isspace() for c in text) else Chem.MolFromSmiles(text)
        if mol is None:
            return CheckOut(ok=False, formula=None, atoms=None, fragments=0, looks_like_name=name,
                            problems=[SmilesProblemOut(message=p.message, fix=p.fix,
                                                       position=p.position)
                                      for p in explain_smiles(text)])
        with_hydrogens = Chem.AddHs(mol)
        if with_hydrogens.GetNumAtoms() > MAX_ATOMS:
            return CheckOut(ok=False, formula=None, atoms=None, fragments=0, looks_like_name=False,
                            problems=[SmilesProblemOut(
                                message=f"This molecule has {with_hydrogens.GetNumAtoms()} atoms "
                                        f"with its hydrogens; the workbench handles at most "
                                        f"{MAX_ATOMS}.",
                                fix="Draw a smaller molecule or a fragment of it.", position=None)])
        return CheckOut(ok=True, formula=rdMolDescriptors.CalcMolFormula(with_hydrogens),
                        atoms=with_hydrogens.GetNumAtoms(),
                        fragments=len(Chem.GetMolFrags(mol)), problems=[], looks_like_name=name)
    finally:
        _PREPARING.release()


class UnvalidatedCheckIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    input_toml: str = Field(min_length=1, max_length=MAX_INPUT_CHARS, description=(
        "The job input as POST /submissions takes it."))
    files: XyzFiles = Field(default_factory=dict, max_length=MAX_FILES)


class UnvalidatedCheckOut(BaseModel):
    unvalidated: list[UnvalidatedCapability] = Field(description=(
        "The capabilities the jobs of this input would use that the validation suite has not "
        "yet shown correct, each once, with the note each job would carry."))


def _elements_and_charge(spec, files) -> tuple[tuple[str, ...], int] | None:
    """The elements, hydrogens included, and the charge of one molecule of a job input, or None
    when the molecule cannot be read; the New job form explains such a molecule itself."""
    from rdkit import Chem

    if spec.smiles is not None:
        mol = Chem.MolFromSmiles(spec.smiles)
        if mol is None:
            return None
        mol = Chem.AddHs(mol)
        return tuple(a.GetSymbol() for a in mol.GetAtoms()), Chem.GetFormalCharge(mol)
    text = spec.xyz if spec.xyz is not None else files.get(spec.xyz_file)
    try:
        elements, _ = parse_xyz(text or "")
    except ValueError:
        return None
    return elements, spec.charge if spec.charge is not None else 0


@router.post("/validation-status/check", response_model=UnvalidatedCheckOut,
             responses=errors(403))
def check_unvalidated(body: UnvalidatedCheckIn, ctx: Ctx, who: Who) -> UnvalidatedCheckOut:
    """The notes the jobs of a job input would carry for unvalidated capabilities, as the New
    job form shows them before the researcher submits (docs/validation-status.md). Molecules
    that cannot be read are left out; the input's own mistakes are refused as POST /submissions
    refuses them."""
    job = parse_job_input(body.input_toml, Path("the job input"), files=body.files)
    if job.script is not None:  # a script job carries the custom-script note, whatever it runs
        return UnvalidatedCheckOut(unvalidated=list(custom_script_capabilities()))
    calculation = resolve(job.calculation)
    elements: set[str] = set()
    charges: set[int] = set()
    atom_counts: set[int] = set()
    if not _PREPARING.acquire(timeout=WAIT_FOR_TURN_S):
        raise Busy("the service is checking other structures; try again in a moment")
    try:
        for spec in job.molecules:
            read = _elements_and_charge(spec, body.files)
            if read is not None:
                elements.update(read[0])
                charges.add(read[1])
                atom_counts.add(len(read[0]))
    finally:
        _PREPARING.release()
    return UnvalidatedCheckOut(
        unvalidated=list(unvalidated_capabilities(calculation, elements, charges, atom_counts)))


@router.post("/molecules/depict", response_model=DepictOut, responses={
    **errors(403),
    200: {"description": "The 2D drawing as image/svg+xml, or with ?molblock=1 a JSON document "
                         "with the MOL block.",
          "content": {"image/svg+xml": {"schema": {"type": "string"}},
                      "application/json": {"schema": {"$ref": "#/components/schemas/DepictOut"}}}}})
def depict(body: DepictIn, ctx: Ctx, who: Who,
           molblock: Annotated[bool, Query(description="Answer with the MOL block as JSON "
                                                         "instead of the image.")] = False):
    """Draw a structure in 2D with RDKit, from a SMILES string, an XYZ file (bonds are found
    from the distances) or a MOL block. A structure of more than 300 atoms is refused with 422.
    The image has no script and is meant for an <img> element."""
    if not _PREPARING.acquire(timeout=WAIT_FOR_TURN_S):
        raise Busy("the service is drawing other structures; try again in a moment")
    try:
        try:
            mol = rdkit_molecule(body.format, body.text)
        except ValueError as exc:
            raise InputError(str(exc)) from exc
        if mol.GetNumAtoms() > MAX_ATOMS:
            raise InputError(f"this structure has {mol.GetNumAtoms()} atoms; the service draws "
                             f"at most {MAX_ATOMS}")
        if molblock:
            return DepictOut(molblock=molblock_2d(mol))
        svg = depiction_svg(mol, dark=body.theme == "dark")
    finally:
        _PREPARING.release()
    return Response(svg, media_type="image/svg+xml", headers={
        "Cache-Control": "no-store", "X-Content-Type-Options": "nosniff"})


@router.get("/lookup/name", response_model=NameLookupOut, responses=errors(404, 409))
def lookup_name(q: Annotated[str, Query(min_length=1, max_length=MAX_NAME_CHARS, description=(
        "The molecule name. It is the only thing sent to PubChem (NCBI), over HTTPS."))],
                ctx: Ctx, who: Who) -> NameLookupOut:
    """Look a molecule name up in PubChem (https://pubchem.ncbi.nlm.nih.gov). The typed name goes
    to PubChem; no structure, project name or identifier does. 409 without sending anything
    while name lookup is turned off in the settings, 404 for a name PubChem does not know, 422
    for text that cannot be a name, and 503 while PubChem cannot answer, is busy or answered with
    data that failed its checks. Answers are cached on this computer."""
    if not ctx.settings.load().name_lookup:
        raise LookupTurnedOff("name lookup is turned off in the settings, so no name is sent "
                              "to PubChem; turn it on in the settings to look names up")
    return NameLookupOut(**ctx.pubchem.lookup(q).model_dump())


def _reserve_archive(key: str) -> None:
    """Take one of the two archive slots and the project's own, or raise Busy."""
    with _ARCHIVING_LOCK:
        if key in _ARCHIVING_PROJECTS:
            raise Busy("an archive of this project is already being made; try again when it is "
                       "done")
        if not _ARCHIVING.acquire(blocking=False):
            raise Busy("two archives are being made already; try again in a moment")
        _ARCHIVING_PROJECTS.add(key)


def _release_archive(key: str) -> None:
    with _ARCHIVING_LOCK:
        _ARCHIVING_PROJECTS.discard(key)
    _ARCHIVING.release()


def _protected(ctx) -> list:
    return [ctx.home.root, ctx.sign_in_files.folder]


class _ArchiveResponse(StreamingResponse):
    """A ZIP response whose body is read from the archive stream in a worker thread, one chunk at
    a time. However the response ends (finished, the browser went away, an error), the stream is
    cancelled, so the writer stops and the archive slots are given back."""

    def __init__(self, stream: ExportStream, **kwargs):
        async def body():
            while (chunk := await anyio.to_thread.run_sync(stream.next_chunk)) is not None:
                yield chunk

        super().__init__(body(), **kwargs)
        self._stream = stream

    async def __call__(self, scope, receive, send) -> None:
        try:
            await super().__call__(scope, receive, send)
        finally:
            self._stream.cancel()


def _archive_response(ctx, info, plan=None) -> Response:
    """The archive of a project, streamed: the response starts at once and the ZIP follows as the
    files are compressed, so a large project needs no waiting room and no memory. The files left
    out are known before the first byte and are in the headers. The slots are taken now, so a
    busy service answers 503 before anything is sent, and are held until the writing ends or the
    response is dropped. A `plan` made earlier (by an archive link) is served as it is."""
    key = str(info.path)
    _reserve_archive(key)
    try:
        plan = plan or plan_export(info.path, protected=_protected(ctx))
        stream = stream_export(plan, on_done=lambda: _release_archive(key))
    except BaseException:
        _release_archive(key)
        raise
    return _ArchiveResponse(stream, media_type="application/zip", headers={
        "Content-Disposition": disposition(info.path.name), "Cache-Control": "no-store",
        "X-QCW-Archive-Files": str(plan.files), "X-QCW-Archive-Skipped": str(len(plan.skipped)),
        "X-Accel-Buffering": "no"})


@router.get("/projects/{project}/archive", response_class=Response, responses={
    **errors(404, 409, validates=False),
    200: {"description": "The project folder as a ZIP archive, with METHODS.md and README.txt, "
                         "streamed as it is written (no Content-Length). The headers "
                         "X-QCW-Archive-Files and X-QCW-Archive-Skipped say how many files it "
                         "holds and how many were left out.",
          "headers": {"X-QCW-Archive-Files": {"schema": {"type": "integer"}},
                      "X-QCW-Archive-Skipped": {"schema": {"type": "integer"}}},
          "content": {"application/zip": {"schema": {"type": "string", "format": "binary"}}}}})
def project_archive(project: str, ctx: Ctx, who: Who) -> Response:
    """The project's records, results and raw output as one ZIP archive. It never holds the
    service's token or sign-in files and never follows a link; 409 when the files add up to
    more than 2 GiB or the project folder holds the service's own data. A failure after the
    response has started ends the stream abnormally, so a reader sees an incomplete download."""
    return _archive_response(ctx, ctx.storage.find_project(project))


class ArchiveLinkOut(BaseModel):
    url: str = Field(description="The address of the download, relative to the service; it works "
                                 "once, within `expires_in_seconds`.")
    filename: str
    expires_in_seconds: int
    files: int = Field(description="How many files the archive will hold.")
    skipped: int = Field(description="How many files are left out: not plain files, hard-linked "
                                     "under a second name, or swapped for another file while the "
                                     "archive was planned. METHODS.md in the archive lists them.")


@router.post("/projects/{project}/archive-link", response_model=ArchiveLinkOut,
             responses=errors(403, 404, 409, validates=False))
def archive_link(project: str, ctx: Ctx, who: Who) -> ArchiveLinkOut:
    """A single-use link to the project's archive, for a browser that downloads by following a
    link (which cannot send the session key header). The archive is planned now, so a project
    that cannot be archived answers 409 here and not in the download; the link works once, for
    60 seconds, and nothing but the link's token authorises it."""
    info = ctx.storage.find_project(project)
    plan = plan_export(info.path, protected=_protected(ctx))
    token = ctx.downloads.issue(info.record.project_id, plan)
    return ArchiveLinkOut(url=f"/api/v1/downloads/archive?token={token}",
                          filename=f"{info.path.name}.zip", expires_in_seconds=ctx.downloads.ttl,
                          files=plan.files, skipped=len(plan.skipped))


_DOWNLOAD_TOKEN = APIKeyQuery(name="token", scheme_name="downloadToken", auto_error=False,
                              description="A single-use download token from an archive-link "
                                          "route; it works once, within 60 seconds.")


@router.get("/downloads/archive", response_class=Response, responses={
    **errors(409, 507, validates=False),
    200: {"description": "The archive the token was issued for, streamed as in "
                        "GET /projects/{project}/archive, or the download for a paper it was "
                        "issued for, as in GET /jobs/{job_id}/paper or GET /sets/{set_id}/paper.",
          "content": {"application/zip": {"schema": {"type": "string", "format": "binary"}}}}})
def download_archive(ctx: Ctx, token: Annotated[str | None, Depends(_DOWNLOAD_TOKEN)]) -> Response:
    """Fetch an archive with a single-use token, as a browser does when it follows the link from
    POST /projects/{project}/archive-link, POST /jobs/{job_id}/paper-link or
    POST /sets/{set_id}/paper-link. The token is not a session: it opens this one
    download and is gone, whether or not the download succeeds. 401 for a token that is unknown,
    used or older than 60 seconds."""
    taken = ctx.downloads.take(token)
    if taken is None:
        raise HTTPException(401, "this download link is not valid: it works once, for 60 seconds; "
                                 "ask for a new one")
    project_id, plan = taken
    if isinstance(plan, ZipDownload):
        return zip_response(plan)
    return _archive_response(ctx, ctx.storage.project(project_id), plan)


def add_handlers(app: FastAPI) -> None:
    """An archive that cannot be made (too large, or a folder that holds the service's data) and
    a lookup that is turned off are 409, the operation is not possible now. An unknown name is
    404, and PubChem failing is 503."""
    for exc_type, status in ((Busy, 503), (ArchiveTooLarge, 409), (ArchiveRefused, 409),
                             (LookupTurnedOff, 409), (LookupNotFound, 404),
                             (LookupUnavailable, 503)):
        async def handle(request: Request, exc: Exception, status: int = status) -> JSONResponse:
            return JSONResponse({"detail": str(exc)}, status_code=status)
        app.add_exception_handler(exc_type, handle)
