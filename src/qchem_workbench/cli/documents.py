"""Every JSON document the command line prints, as models, and the published JSON Schemas.

`qcw schemas` prints them; docs/schemas/ holds the published copies, and
tests/unit/test_schemas.py fails when a model drifts from them. Until the first release a
schema changes in place at version 1. From the first release, a change that removes or renames
a field or narrows a type raises the version: the document name becomes .v2 and stored records
get schema_version 2 (docs/decisions.md).
"""

import json
from pathlib import Path
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, create_model

from ..api.editor_models import CommandInfo, StructureOut
from ..api.models import (
    AutomationSetupOut,
    ClusterSetupOut,
    ComparisonOut,
    ElasticConstantsPlanOut,
    EquationOfStatePlanOut,
    JobEntry,
    JobKind,
    JobOut,
    JobScriptOut,
    OutputFileOut,
    PeriodicResultOut,
    PeriodicSummaryOut,
    ProjectOut,
    ScaleFactorOut,
    ScriptOut,
    ScriptTemplateOut,
    ServiceOut,
    SetOut,
    SpectrumMatchRow,
    TargetOut,
)
from ..api.molecules import FragmentOut
from ..api.ts import ScanOut, TsOut
from ..core.bundle import JobBundle
from ..core.molecule import Molecule, StructureRecord
from ..core.periodic_result import PeriodicResult
from ..core.prepare_result import PreparationResult
from ..core.protein import ProteinSystem
from ..core.qmmm_result import QmmmResult
from ..core.reaction_sets import BarrierTable
from ..core.result import Result
from ..core.script_result import OutputFile, Reported, ScriptResult
from ..core.validation_status import UnvalidatedCapability
from ..jobs.model import JobEvent, JobSpec
from ..service.policy import AgentApprovalState
from ..service.settings import Settings
from ..storage.annotations import IrAnnotations, NmrAnnotations, NmrSetAnnotations, UvVisAnnotations
from ..storage.records import JobSetRecord, ProjectRecord

_CONFIG = ConfigDict(extra="forbid", populate_by_name=True)


def _document(name: str, /, **fields) -> type[BaseModel]:
    model_name = "".join(part.title() for part in name.replace("-", ".").split(".")[1:-1])
    return create_model(model_name + "Document", __config__=_CONFIG,
                        schema_=(Literal[name], Field(alias="schema")), **fields)


ErrorDocument = _document("qcw.error.v1", error=(str, ...), code=(int, ...),
                          reason=(str | None, None))


class RunScript(BaseModel):
    """What a script job of `qcw run` reported, as `qcw jobs result` gives it in full: the
    energies, structures and values, the files it wrote and how the script ended. The workbench
    makes no claim about these values, so they carry trust_label."""

    model_config = ConfigDict(extra="forbid")

    name: str  # the script's file name, such as single_point.py
    exit_code: int | None  # null: the script did not start
    trust_label: Literal["Computed by your script"]
    reported: Reported
    files: list[OutputFile]  # `qcw jobs files JOB_ID` copies them
    unvalidated_notes: list[str]


class RunEntry(BaseModel):
    """One job of `qcw run`. "waiting" marks a job still queued or running when the command
    stopped (a timeout), and "awaiting_approval" one that waits for the researcher's approval
    in the workbench window when the command stopped. A script job has kind "script", no phase
    and no calculation values; its reported values are in script. A periodic, QM/MM or protein
    preparation job has its own kind, no phase and its result in summary_lines, the lines that
    `qcw jobs result` prints; `qcw jobs result JOB_ID --json` gives the result in full."""

    model_config = ConfigDict(extra="forbid")

    job_id: str
    kind: JobKind = "calculation"
    molecule: str | None
    # The calculation's task, such as "ts"; None for a script job.
    task: str | None = None
    directory: str
    phase: Literal["gas"] | None
    provisional_defaults: list[str]
    status: Literal["completed", "failed", "cancelled", "waiting", "awaiting_approval"]
    energy_hartree: float | None
    is_minimum: bool | None
    imaginary_count: int | None
    not_minimum_cause: str | None = None  # "1 imaginary frequency (845i cm⁻¹)"
    warnings: list[str]
    device: Literal["cpu", "gpu"] | None
    thermochemistry: dict[str, Any] | None
    failure: dict[str, Any] | None
    methods_paragraph: str | None
    citations: list[dict[str, Any]]
    stand_in: bool  # the stub engine wrote the result; no calculation was run
    ground_state_kept: bool = False  # a property step failed after the ground-state task finished
    failed_step: Literal["UV-Vis", "NMR"] | None = None  # that step, when ground_state_kept
    script: RunScript | None = None  # a script job's reported values; null for a calculation
    summary_lines: list[str] = Field(default_factory=list)


class ApprovalWait(BaseModel):
    """Why `qcw run` or `qcw jobs wait` stopped with exit code 9: each job it still follows
    waits for the researcher's approval in the workbench window. The jobs stay queued."""

    model_config = ConfigDict(extra="forbid")

    job_ids: list[str]  # the jobs that wait for approval
    reasons: list[str]  # why they wait, such as "a script that an agent submitted"
    agent_script_approval: AgentApprovalState | None = Field(description=(
        "Whether a script that a request with an actor label submits waits for approval: on, "
        "off (the researcher turned it off in the workbench window) or forced_by_policy; null "
        "when the service did not say."))
    message: str  # the plain-language explanation the command prints
    check: list[str]  # commands that show or follow the jobs


class PortalStep(BaseModel):
    """One step of qcw portal check. note is the error text of a failed step."""

    name: str
    passed: bool
    note: str


class EditLine(BaseModel):
    """One command line of `qcw edit run` and how it went."""

    model_config = ConfigDict(extra="forbid")

    line: str
    ok: bool
    message: str | None
    error: str | None


DOCUMENTS: dict[str, type[BaseModel]] = {m.model_fields["schema_"].annotation.__args__[0]: m
                                         for m in [
    ErrorDocument,
    # approval: set when the command stopped because the jobs wait for approval (exit code 9).
    _document("qcw.run.v1", jobs=(list[RunEntry], ...), error=(ErrorDocument | None, None),
              approval=(ApprovalWait | None, None)),
    _document("qcw.methods.v1", methods=(list[dict[str, Any]], ...),
              defaults=(dict[str, Any], ...),
              uv_vis_methods=(list[dict[str, Any]], ...),
              uv_vis_refused=(list[dict[str, Any]], ...),
              uv_vis_defaults=(dict[str, Any], ...),
              nmr_methods=(list[dict[str, Any]], ...),
              nmr_refused=(list[dict[str, Any]], ...),
              nmr_defaults=(dict[str, Any], ...),
              solvents=(list[dict[str, Any]], ...)),
    _document("qcw.engine-info.v1", image=(str, ...), digest=(str, ...),
              gpu=(dict[str, Any], ...)),
    _document("qcw.engine-build.v1", image=(str, ...), digest=(str, ...), source=(str, ...),
              architecture=(Literal["amd64", "arm64"], ...),
              variant=(Literal["cpu", "gpu", "cpu-full", "gpu-full"], ...)),
    _document("qcw.service.v1", running=(bool, ...), service=(ServiceOut | None, None)),
    _document("qcw.autostart.v1", platform=(str, ...),
              action=(Literal["install", "uninstall"], ...),
              mode=(Literal["login", "boot"], ...), installed=(bool, ...),
              description=(str, ...)),
    _document("qcw.projects.v1", projects=(list[ProjectOut], ...)),
    _document("qcw.project.v1", project=(ProjectOut, ...)),
    _document("qcw.submit.v1", jobs=(list[JobOut], ...), set_id=(str | None, ...),
              submission_id=(str, ...), approval_required=(bool, ...),
              waiting_job_ids=(list[str], ...), approval_reasons=(list[str], ...)),
    # A listing holds the jobs or sets shown, total (every match, across all pages, as GET /jobs
    # and GET /sets count them) and offset (how many come before the first one shown).
    _document("qcw.jobs.v1", jobs=(list[JobOut], ...), total=(int, ...), offset=(int, ...)),
    _document("qcw.job-entries.v1", entries=(list[JobEntry], ...), total=(int, ...),
              offset=(int, ...)),
    _document("qcw.job.v1", job=(JobOut, ...)),
    _document("qcw.wait.v1", jobs=(list[JobOut], ...), timed_out=(bool, ...),
              approval=(ApprovalWait | None, None)),
    # annotations: the researcher's IR data saved with the job (GET /jobs/{job_id}/ir-annotations),
    # null with annotations_problem saying why when the saved file cannot be read.
    # script_refusal: why qcw jobs script cannot save the job, or null when it can. A service that
    # was started before an upgrade does not send it.
    _document("qcw.result.v1", kind=(Literal["calculation"], "calculation"),
              job_id=(str, ...), summary=(dict[str, Any], ...),
              script_refusal=(str | None, None),
              result=(dict[str, Any], ...), annotations=(IrAnnotations | None, ...),
              annotations_problem=(str | None, None)),
    # A script job's result (GET /jobs/{job_id}/result with kind "script"): result is the
    # ScriptResult, whose values the workbench labels "Computed by your script".
    _document("qcw.script-result.v1", kind=(Literal["script"], ...), job_id=(str, ...),
              trust_label=(Literal["Computed by your script"], ...),
              unvalidated_notes=(list[str], ...), stand_in=(bool, ...),
              result=(ScriptResult, ...)),
    # A QM/MM job's result (GET /jobs/{job_id}/result with kind "qmmm"), with the methods
    # paragraph the command line writes from it.
    _document("qcw.qmmm-result.v1", kind=(Literal["qmmm"], ...), job_id=(str, ...),
              unvalidated_notes=(list[str], ...), result=(QmmmResult, ...),
              methods_paragraph=(str, ...)),
    _document("qcw.preparation-result.v1", kind=(Literal["prepare-protein"], ...),
              job_id=(str, ...), unvalidated_notes=(list[str], ...),
              result=(PreparationResult, ...)),
    # A periodic job's result (GET /jobs/{job_id}/result with kind "periodic").
    _document("qcw.periodic-result.v1", **{
        name: (field.annotation, ...) for name, field in PeriodicResultOut.model_fields.items()}),
    # POST /periodic/check: the jobs a [periodic] job file gives, or why it is refused.
    _document("qcw.periodic-check.v1", problem=(str | None, ...),
              jobs=(list[PeriodicSummaryOut], ...),
              equation_of_state=(EquationOfStatePlanOut | None, None),
              elastic_constants=(ElasticConstantsPlanOut | None, None)),
    # qcw portal check: the steps tried on a cluster's Open OnDemand website.
    _document("qcw.portal-check.v1", version=(str | None, ...), known_version=(bool, ...),
              passed=(bool, ...), steps=(list[PortalStep], ...)),
    # The final structure of a periodic job, written to path or in text.
    _document("qcw.crystal.v1", job_id=(str, ...),
              format=(Literal["cif", "poscar", "extxyz"], ...), path=(str | None, ...),
              bytes=(int, ...), text=(str | None, ...)),
    _document("qcw.system.v1", system=(ProteinSystem, ...)),
    # POST /qmmm/check: every problem of a QM/MM setup on its system.
    _document("qcw.qmmm-check.v1", problems=(list[str], ...), metal_note=(str | None, ...),
              open_shell_note=(str | None, None),
              boundary_bonds=(list[tuple[int, int]], ...), movable_atoms=(list[int], ...)),
    # The output files of a script job copied into folder: each as listed by GET
    # /jobs/{job_id}/files, written to folder/path.
    _document("qcw.files.v1", job_id=(str, ...), folder=(str, ...),
              files=(list[OutputFileOut], ...),
              trust_label=(Literal["Computed by your script"], ...),
              unvalidated_notes=(list[str], ...)),
    # path is the file --out wrote, or null when the script was printed.
    _document("qcw.script.v1", script=(ScriptOut, ...), path=(str | None, None)),
    _document("qcw.job-script.v1", job_script=(JobScriptOut, ...)),
    # The starter templates; with --write, written names the file the chosen one went to.
    _document("qcw.templates.v1", templates=(list[ScriptTemplateOut], ...),
              written=(str | None, None)),
    _document("qcw.ir-annotations.v1", job_id=(str, ...), annotations=(IrAnnotations, ...)),
    _document("qcw.uv-vis-annotations.v1", job_id=(str, ...),
              annotations=(UvVisAnnotations, ...)),
    # A job's spectrum file: written to path, or printed and given in text when path is null.
    _document("qcw.spectrum.v1", job_id=(str, ...), 
              kind=(Literal["uv-vis", "ir", "bands", "dos"], ...),
              format_=(Literal["csv", "jcamp"], Field(alias="format")),
              path=(str | None, ...), bytes=(int, ...), text=(str | None, ...)),
    # A ts job's saddle point (GET /jobs/{job_id}/ts) and a scan job's points
    # (GET /jobs/{job_id}/scan).
    _document("qcw.ts.v1", job_id=(str, ...), ts=(TsOut, ...)),
    # A reaction set's barrier table (GET /sets/{set_id}/reaction) and a dry run's roles.
    _document("qcw.barrier.v1", set_id=(str, ...), table=(BarrierTable, ...)),
    _document("qcw.reaction-plan.v1", molecules=(list[dict[str, Any]], ...)),
    _document("qcw.reaction-choices.v1", set_id=(str, ...), choices=(dict[str, Any], ...)),
    _document("qcw.scan.v1", job_id=(str, ...), scan=(ScanOut, ...)),
    # A file of a ts or scan job: the IRC path, a mode animation, the scan as CSV or a scan
    # point's structure; written to path, or printed and given in text when path is null.
    _document("qcw.ts-file.v1", job_id=(str, ...),
              kind=(Literal["irc", "mode", "scan", "scan-point"], ...),
              format_=(Literal["csv", "xyz"], Field(alias="format")),
              path=(str | None, ...), bytes=(int, ...), text=(str | None, ...)),
    # The NMR commands (cli/nmr_cmds.py): the documents of the API routes they call.
    _document("qcw.nmr-shifts.v1", job_id=(str, ...), shifts=(dict[str, Any], ...)),
    _document("qcw.nmr-annotations.v1", job_id=(str, ...), annotations=(dict[str, Any], ...)),
    _document("qcw.nmr-export.v1", job_id=(str, ...), nucleus=(Literal["H", "C"], ...),
              format_=(Literal["csv", "jcamp"], Field(alias="format")),
              path=(str | None, ...), text=(str | None, ...)),
    _document("qcw.nmr-reference.v1", job_id=(str, ...), reference_job_id=(str, ...)),
    _document("qcw.nmr-conformers.v1", candidates=(list[dict[str, Any]], ...)),
    _document("qcw.nmr-set-submission.v1", submission=(dict[str, Any], ...)),
    _document("qcw.nmr-set.v1", set_id=(str, ...), average=(dict[str, Any], ...)),
    _document("qcw.nmr-set-annotations.v1", set_id=(str, ...),
              annotations=(dict[str, Any], ...)),
    _document("qcw.scale-factors.v1", job_id=(str, ...), fitted=(ScaleFactorOut | None, ...),
              fitted_note=(str | None, ...), published=(list[ScaleFactorOut], ...)),
    # comparison: the set's energies compared (GET /sets/{set_id}/comparison), which
    # `qcw sets show` gives and `qcw sets cancel` and `qcw sets reschedule` leave null.
    _document("qcw.set.v1", set_=(SetOut, Field(alias="set")),
              comparison=(ComparisonOut | None, None)),
    # An equation of state's CSV file: written to path, or printed and given in text when path is
    # null. The same values are in the comparison of qcw.set.v1.
    _document("qcw.equation-of-state.v1", set_id=(str, ...), path=(str | None, ...),
              bytes=(int, ...), text=(str | None, ...)),
    # The CSV file of a crystal's elastic constants, in the same way.
    _document("qcw.elastic-constants.v1", set_id=(str, ...), path=(str | None, ...),
              bytes=(int, ...), text=(str | None, ...)),
    # The CSV file of a comparison of magnetic orders, in the same way.
    _document("qcw.magnetic-orders.v1", set_id=(str, ...), path=(str | None, ...),
              bytes=(int, ...), text=(str | None, ...)),
    _document("qcw.spectrum-match.v1", rows=(list[SpectrumMatchRow], ...),
              kind=(Literal["peaks", "trace"], ...), explanation=(str, ...),
              best_job_id=(str | None, ...), best_note=(str | None, ...), note=(str, ...)),
    _document("qcw.sets.v1", sets=(list[SetOut], ...), total=(int, ...), offset=(int, ...)),
    _document("qcw.targets.v1", targets=(list[TargetOut], ...)),
    _document("qcw.target.v1", target=(TargetOut, ...)),
    _document("qcw.target-removed.v1", name=(str, ...)),
    # A cluster that is being set up from its address (cli/discover_cmds.py), and the script of
    # its short test job.
    _document("qcw.cluster-setup.v1", setup=(ClusterSetupOut, ...)),
    _document("qcw.cluster-setups.v1", setups=(list[ClusterSetupOut], ...)),
    _document("qcw.test-script.v1", script=(str, ...), sha256=(str, ...), folder=(str, ...)),
    _document("qcw.automation.v1", automation=(AutomationSetupOut, ...)),
    _document("qcw.settings.v1", settings=(Settings, ...)),
    _document("qcw.approvals.v1", jobs=(list[JobOut], ...), approve_in=(str, ...)),
    _document("qcw.index-rebuild.v1", projects=(int, ...), jobs=(int, ...), sets=(int, ...),
              problems=(list[str], ...)),
    _document("qcw.molecule.v1", molecule=(Molecule | None, ...), formula=(str, ...),
              xyz=(str | None, ...), warnings=(list[str], ...), fragments=(list[FragmentOut], ...),
              together_geometry=(bool, ...), out=(str | None, ...), files=(list[str], ...)),
    _document("qcw.check.v1", text=(str, ...), ok=(bool, ...), formula=(str | None, ...),
              atoms=(int | None, ...), fragments=(int, ...), problems=(list[dict[str, Any]], ...),
              looks_like_name=(bool, ...)),
    _document("qcw.basis-sets.v1", query=(str, ...), curated=(list[dict[str, Any]], ...),
              matches=(list[dict[str, Any]], ...)),
    _document("qcw.unvalidated.v1", unvalidated=(list[UnvalidatedCapability], ...)),
    _document("qcw.basis-check.v1", name=(str, ...), elements=(list[str], ...), ok=(bool, ...),
              message=(str, ...), suggestions=(list[str], ...)),
    _document("qcw.draw.v1", out=(str, ...), kind=(Literal["svg", "molblock"], ...)),
    _document("qcw.lookup.v1", query=(str, ...), cid=(int, ...), title=(str, ...),
              smiles=(str, ...), formula=(str, ...), charge=(int, ...), url=(str, ...),
              attribution=(str, ...), matches=(list[dict[str, Any]], ...)),
    _document("qcw.export.v1", project=(str, ...), path=(str, ...), bytes=(int, ...),
              files=(int, ...), skipped=(int, ...)),
    # The download for a paper of one job (set_id null) or of a job set (job_id null).
    _document("qcw.paper.v1", job_id=(str | None, ...), set_id=(str | None, ...),
              path=(str, ...), bytes=(int, ...), files=(int, ...)),
    # started_service: this command started the service, in the background, because it was
    # not running.
    _document("qcw.open.v1", opened=(bool, ...), url=(str | None, ...),
              started_service=(bool, ...)),
    _document("qcw.guide.v1", text=(str, ...)),
    _document("qcw.schemas.v1", schemas=(dict[str, Any], ...)),
    # The structures after the run, the active one as a molecule record (null when a
    # calculation cannot use it), the command log, each command line, the files written, and
    # the error that stopped the run.
    _document("qcw.edit.v1", structures=(list[StructureOut], ...), active=(int, ...),
              molecule=(Molecule | None, ...), log=(str, ...), lines=(list[EditLine], ...),
              written=(list[str], ...), error=(str | None, None)),
    _document("qcw.edit-commands.v1", commands=(list[CommandInfo], ...),
              selection_keywords=(list[str], ...)),
    _document("qcw.fetch.v1", file_name=(str, ...), written=(list[str], ...)),
]}

RECORDS: dict[str, type[BaseModel]] = {
    "result": Result, "script-result": ScriptResult, "qmmm-result": QmmmResult,
    "periodic-result": PeriodicResult,
    "job-bundle": JobBundle,
    "job-spec": JobSpec, "job-event": JobEvent,
    "project": ProjectRecord, "job-set": JobSetRecord, "molecule": Molecule,
    "ir-annotations": IrAnnotations, "uv-vis-annotations": UvVisAnnotations,
    "nmr-annotations": NmrAnnotations, "nmr-set-annotations": NmrSetAnnotations,
    # The structure record, versions 1 and 2: the form a job keeps its starting structure in and
    # the editor's .json files, and the hand-off to QM/MM and periodic jobs.
    "structure": StructureRecord,
}


def document(name: str, /, **fields) -> dict:
    """Validate a document against its model and return it as JSON-ready data."""
    model = DOCUMENTS[name].model_validate({"schema": name, **fields})
    return model.model_dump(mode="json", by_alias=True)


def json_schemas() -> dict[str, dict]:
    schemas = {name: model.model_json_schema(by_alias=True) for name, model in DOCUMENTS.items()}
    schemas.update({f"records/{name}": model.model_json_schema()
                    for name, model in RECORDS.items()})
    return schemas


def write_schemas(folder: Path) -> list[Path]:
    written = []
    for name, schema in json_schemas().items():
        path = Path(folder) / f"{name}.json"
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(schema, indent=2, sort_keys=True) + "\n", encoding="utf-8",
                        newline="\n")
        written.append(path)
    return written
