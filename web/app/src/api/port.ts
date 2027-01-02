// The one interface every screen uses to reach the workbench. Two adapters implement it:
// http.ts talks to the service, and mock/mockApi.ts simulates it for development and tests.
import type { ClusterSettings, ClusterSetupIn, ClusterSetupOut, ClusterTestIn, ClusterTestScriptOut, SetupProposalOut,
  ApprovalLimits, ApproveIn, ScriptSwitchesOut, EntryPage, ErrorOut, HealthOut, JobOut, JobPage, ArchiveLinkOut, PaperLinkOut, JobState, MethodsOut, BasisListOut, BasisCheckOut, MoveIn, NameLookupOut, FetchedFileOut, PrepareIn, PreparedOut, EditorSessionIn, EditorStateOut, CheckOut, DepictIn, DepictOut,
  ProjectIn, ProjectOut, ProjectPatch, RebuildOut, RegisterIn, ResultOut, ScaleFactorsOut, IrAnnotations, IrAnnotationsIn, UvVisAnnotations, UvVisAnnotationsIn, StartMode, ComparisonOut, SpectrumMatchIn, SpectrumMatchOut, StartModeOut, ServiceOut, SetOut, SetPage, Settings, SettingsPatch, SubmissionIn,
  ProgressOut, SubmissionOut, TargetOut, TargetPatch, AuthAnswerIn, AuthPromptOut, AutomationKeyIn, AutomationSetupOut, ImageBuildIn,
  TargetConfig, UnvalidatedCheckIn, UnvalidatedCheckOut, ScriptFilesOut, ScriptOut, ScriptResultOut, ScriptTemplateOut,
  JobScriptOut, QmmmResultOut, PreparationResultOut, ProteinSystem, QmmmCheckIn, QmmmCheckOut, PeriodicResultOut, PeriodicCheckIn, PeriodicCheckOut,
  NmrShiftsMatchOut, NmrAnnotationsOut, NmrAnnotationsIn, NmrReferenceOut, NmrSetAverage,
  NmrSetAnnotationsOut, NmrSetAnnotationsIn, NmrSetIn, NmrSetSubmissionOut,
  BarrierTable, ReactionAnnotationsIn, ReactionAnnotationsOut, TsFromScanIn, TsOut, ScanOut, ReactionSetIn, ReactionFromJobsIn,
} from "./types";

export interface JobQuery {
  project?: string;
  state?: JobState[];
  set_id?: string;
  target?: string;
  /** "newest" (the default) or "queue", the order in which the scheduler takes queued jobs. */
  order?: "newest" | "queue";
  /** Text to find in the job name, molecule name, Hill formula or job ID, ignoring case (1 to 200 characters). */
  q?: string;
  limit?: number;
  offset?: number;
}

/** The filters of the grouped job listing, in which each job set is one entry. */
export type EntryQuery = Pick<JobQuery, "project" | "state" | "q" | "limit" | "offset">;

/** The page sizes the interface asks for; the service allows up to 1000 jobs and 200 sets. */
export const JOB_PAGE_SIZE = 200;
export const SET_PAGE_SIZE = 50;

export interface SetQuery {
  limit?: number;
  offset?: number;
}

/** The browser's link to the service's event stream. */
export type LinkState = "open" | "retrying" | "signed-out";

export type LiveEvent =
  | { kind: "job"; id: string; job: JobOut }
  | { kind: "target"; id: string; target: TargetOut }
  /** The login, checks or test job of a cluster that is being set up changed. */
  | { kind: "cluster-setup"; id: string; setup: ClusterSetupOut }
  /** A project was renamed; its jobs and job sets carry the new name when read again. */
  | { kind: "project"; id: string; project: ProjectOut }
  /** A running job's latest progress; the service sends no job event with it. */
  | { kind: "progress"; id: string; jobId: string; progress: ProgressOut }
  | { kind: "resync" }
  /** Bytes arrived on the stream, including the service's keep-alive comments. */
  | { kind: "heard" }
  | { kind: "link"; state: LinkState };

/** What the researcher reads when the service's disk is full (HTTP 507). */
export const DISK_FULL_MESSAGE =
  "The disk is full, so the service could not save this. Free some space and try again.";

/** What the researcher reads for each reason a 503 or 507 carries (ErrorOut.reason). */
export const REASON_MESSAGE: Record<NonNullable<ErrorOut["reason"]>, string> = {
  not_ready: "The service is not ready yet: it is starting, or it is rebuilding its job index after an " +
    "unclean stop. Wait a moment and try again; a large number of jobs can take a minute or more.",
  settings_unusable: "The service cannot use its settings file (settings.json). Correct or remove the " +
    "file, then try again.",
  keyring_unavailable: "The system keyring cannot store or read the email password. Unlock or set up " +
    "the keyring, then try again.",
  engine_unavailable: "The engine for this target cannot be reached. Check that Docker is running and " +
    "the engine image is built, then try again.",
  storage_full: DISK_FULL_MESSAGE,
  editor_sessions_full: "The service already holds 32 editor sessions that were used in the last 30 " +
    "minutes. Close an editor window, or try again later.",
  agent_script_approval_forced_by_policy: "The administrator of this computer requires your approval " +
    "of every script an agent submits, so it cannot be turned off.",
  script_jobs_off: "Script jobs are switched off. Switch them on in Settings, unless the administrator of " +
    "this computer switched them off.",
  script_jobs_off_by_policy: "The administrator of this computer switched script jobs off, so they cannot " +
    "be switched on.",
};

export class ApiError extends Error {
  readonly status: number;
  readonly detail: string;
  /** Why a 503 or 507 happened, when the service says (ErrorOut.reason). */
  readonly reason: ErrorOut["reason"];

  constructor(status: number, detail: string, reason: ErrorOut["reason"] = null) {
    super(detail);
    this.name = "ApiError";
    this.status = status;
    this.detail = detail;
    this.reason = reason;
  }
}

/** A request that never reached the service, for example because the service is stopped. */
export class ServiceUnreachable extends Error {
  constructor(detail: string) {
    super(detail);
    this.name = "ServiceUnreachable";
  }
}

export interface WorkbenchApi {
  readonly kind: "mock" | "service";
  health(): Promise<HealthOut>;
  service(): Promise<ServiceOut>;
  projects(): Promise<ProjectOut[]>;
  createProject(body: ProjectIn): Promise<ProjectOut>;
  registerProject(body: RegisterIn): Promise<ProjectOut>;
  project(project: string): Promise<ProjectOut>;
  /** Rename a project; the service answers 409 when another project has the name. */
  renameProject(project: string, body: ProjectPatch): Promise<ProjectOut>;
  submit(body: SubmissionIn): Promise<SubmissionOut>;
  /** One page of jobs, newest first unless the query asks for queue order, with the total that match. */
  jobs(query?: JobQuery): Promise<JobPage>;
  /** One page of the job listing with each job set as one entry, newest first, with the total of entries. */
  jobEntries(query?: EntryQuery): Promise<EntryPage>;
  job(jobId: string): Promise<JobOut>;
  /** A calculation job's result. GET /jobs/{job_id}/result answers by the job's kind, so a script job's result is refused here; scriptResult reads it. */
  result(jobId: string): Promise<ResultOut>;
  /** A script job's result, from the same route: how the script ended, what it reported, its files and provenance. A calculation's result is refused here. */
  scriptResult(jobId: string): Promise<ScriptResultOut>;
  /** A QM/MM job's result: the energy and its parts, the boundary, the warnings and the provenance. */
  qmmmResult(jobId: string): Promise<QmmmResultOut>;
  /** A protein preparation's result: the pKa values and states, the chain breaks and the warnings. */
  preparationResult(jobId: string): Promise<PreparationResultOut>;
  /** The protein system a finished preparation or QM/MM job made. */
  jobSystem(jobId: string): Promise<ProteinSystem>;
  /** Every problem a QM/MM job would refuse a setup for, the metal note and the cut bonds. */
  checkQmmm(body: QmmmCheckIn): Promise<QmmmCheckOut>;
  /** A periodic job's result: the energy, the structure, the band edges and the curves, with its labels. */
  periodicResult(jobId: string): Promise<PeriodicResultOut>;
  /** The jobs a [periodic] job input would create, with their cells and k-meshes, or why it is refused. */
  checkPeriodic(body: PeriodicCheckIn): Promise<PeriodicCheckOut>;
  /** A periodic job's final structure as the text of a file. */
  jobCrystal(jobId: string, format: "cif" | "poscar" | "extxyz"): Promise<string>;
  /** A periodic job's band structure or density of states as CSV text. */
  jobCurve(jobId: string, kind: "bands" | "dos"): Promise<string>;
  /** The files a finished script job wrote, as its result lists them, then its log, script.log. */
  jobFiles(jobId: string): Promise<ScriptFilesOut>;
  /**
   * One file of a finished script job, by its path in jobFiles (or script.log). The request carries the session
   * key in its header, which a link cannot, so the file arrives as a Blob for the page to offer as a download.
   */
  jobFile(jobId: string, path: string): Promise<Blob>;
  /** A script job's script text, with its hash, device, time limit and input files. */
  jobScript(jobId: string): Promise<ScriptOut>;
  /** The batch script (Slurm) or launch script (SSH workstation) the workbench wrote for a remote job. */
  remoteJobScript(jobId: string): Promise<JobScriptOut>;
  /** The starter templates for a script job, in the order of the presets. */
  scriptTemplates(): Promise<ScriptTemplateOut[]>;
  /** The scale factors on offer for a finished job: the workbench's fitted factor when it applies to the result's engine image, and published factors with their sources. */
  scaleFactors(jobId: string): Promise<ScaleFactorsOut>;
  /** The researcher's IR data saved with the job; an empty record (updated_at null) when none is saved. */
  irAnnotations(jobId: string): Promise<IrAnnotations>;
  /**
   * Save the researcher's IR data with the job, in place of what it had. The body names the updated_at it was
   * based on; the service answers 409 when the saved record changed since, and 413 above 2,000 peaks or 20,000
   * trace points. `keepalive` lets the request finish while the page closes.
   */
  saveIrAnnotations(jobId: string, body: IrAnnotationsIn, options?: { keepalive?: boolean }): Promise<IrAnnotations>;
  /**
   * The researcher's UV-Vis data saved with the job: measured bands, a measured trace, the broadening width, the
   * energy shift and the axis. A job without saved data answers the defaults (0.3 eV, no shift) with updated_at null.
   */
  uvVisAnnotations(jobId: string): Promise<UvVisAnnotations>;
  /**
   * Save the researcher's UV-Vis data with the job, in place of what it had; the methods paragraph and the
   * service's spectrum files then state the saved width and shift. The body names the updated_at it was based on;
   * the service answers 409 when the saved record changed since, and 413 above 2,000 bands or 20,000 trace points.
   */
  saveUvVisAnnotations(jobId: string, body: UvVisAnnotationsIn, options?: { keepalive?: boolean }): Promise<UvVisAnnotations>;
  /**
   * A finished job's 1H and 13C shifts per group of equivalent atoms, with the conversion of each nucleus, the
   * saved measured shifts paired with them, and notes. `reference` is auto, tms, regression or published:<id>;
   * without it, the conversion saved with the job. 404 when the result has no NMR shieldings.
   */
  jobNmr(jobId: string, reference?: string): Promise<NmrShiftsMatchOut>;
  /** Submit a TMS reference job at the job's level, or answer the pending one. */
  submitNmrReference(jobId: string): Promise<NmrReferenceOut>;
  /** The job's shifts of one nucleus as a CSV file or a JCAMP-DX peak table. */
  jobNmrExport(jobId: string, nucleus: "H" | "C", format: "csv" | "jcamp"): Promise<string>;
  /** The researcher's NMR data saved with the job: measured shifts, merges and splits, the conversion and nucleus. */
  jobNmrAnnotations(jobId: string): Promise<NmrAnnotationsOut>;
  /** Save the researcher's NMR data with the job; 409 when the saved record changed since base_updated_at. */
  saveJobNmrAnnotations(jobId: string, body: NmrAnnotationsIn): Promise<NmrAnnotationsOut>;
  /** Submit an NMR set: candidates from a job file with [calculation.nmr], with or without a conformer search. */
  submitNmrSet(body: NmrSetIn): Promise<NmrSetSubmissionOut>;
  /** An NMR set's Boltzmann-averaged shifts per candidate and their ranking; 404 for another kind of set. */
  setNmr(setId: string, reference?: string): Promise<NmrSetAverage>;
  setNmrAnnotations(setId: string): Promise<NmrSetAnnotationsOut>;
  saveSetNmrAnnotations(setId: string, body: NmrSetAnnotationsIn): Promise<NmrSetAnnotationsOut>;
  cancel(jobId: string): Promise<JobOut>;
  setPriority(jobId: string, priority: number): Promise<JobOut>;
  move(jobId: string, body: MoveIn): Promise<JobOut>;
  reschedule(jobId: string, notBefore: string | null): Promise<JobOut>;
  rerun(jobId: string, target?: string): Promise<SubmissionOut>;
  /** Submit a transition-state search from a point of a finished scan (its guess when point is null), at the scan's level. */
  tsFromScan(jobId: string, body: TsFromScanIn): Promise<SubmissionOut>;
  /** A transition-state job's saddle point, its IRC energies relative to it, and the reaction sets that hold the job. */
  tsDetails(jobId: string): Promise<TsOut>;
  /** The imaginary mode as an XYZ animation, and the IRC path as CSV or XYZ, the files qcw jobs mode and qcw jobs irc write. */
  modeFile(jobId: string, index?: number): Promise<Blob>;
  ircFile(jobId: string, format: "csv" | "xyz"): Promise<Blob>;
  /** A relaxed scan's points with their energies relative to the lowest converged point, and the same as a CSV file. */
  scanDetails(jobId: string): Promise<ScanOut>;
  scanFile(jobId: string): Promise<Blob>;
  /** Submit a reaction set from one job input whose molecules have roles. */
  submitReactionSet(body: ReactionSetIn): Promise<SubmissionOut>;
  /** Assemble a reaction set from finished jobs, which do not run again. */
  reactionSetFromJobs(body: ReactionFromJobsIn): Promise<SetOut>;
  /** A reaction set's barrier table; the choices saved with the set unless the query names others. */
  reactionTable(setId: string, choices?: Partial<ReactionAnnotationsIn>): Promise<BarrierTable>;
  /** The display choices saved with a reaction set, or the defaults. */
  reactionAnnotations(setId: string): Promise<ReactionAnnotationsOut>;
  saveReactionAnnotations(setId: string, body: ReactionAnnotationsIn): Promise<ReactionAnnotationsOut>;
  /** One page of a project's job sets, newest first. */
  sets(project: string, query?: SetQuery): Promise<SetPage>;
  set(setId: string): Promise<SetOut>;
  /** The set's energies compared: each level of theory ranked lowest first, with its sentence. */
  setComparison(setId: string): Promise<ComparisonOut>;
  /** The set's molecules ranked by how well each predicted IR spectrum matches a measured one. */
  spectrumMatch(setId: string, body: SpectrumMatchIn): Promise<SpectrumMatchOut>;
  cancelSet(setId: string): Promise<SetOut>;
  rescheduleSet(setId: string, notBefore: string | null): Promise<SetOut>;
  targets(): Promise<TargetOut[]>;
  patchTarget(name: string, body: TargetPatch): Promise<TargetOut>;
  createTarget(body: TargetConfig): Promise<TargetOut>;
  deleteTarget(name: string): Promise<void>;
  connectTarget(name: string): Promise<TargetOut>;
  disconnectTarget(name: string): Promise<TargetOut>;
  /** Login prompts waiting for this browser; only a browser session can read them. */
  authPrompts(): Promise<AuthPromptOut[]>;
  /** The answer goes straight to the waiting login; nothing here keeps it. */
  answerPrompt(promptId: string, body: AuthAnswerIn): Promise<void>;
  cancelPrompt(promptId: string): Promise<void>;
  forgetHostKey(name: string): Promise<TargetOut>;
  automationKey(name: string, body: AutomationKeyIn): Promise<AutomationSetupOut>;
  installGuard(name: string): Promise<AutomationSetupOut>;
  checkAutomation(name: string): Promise<TargetOut>;
  buildImage(name: string, body: ImageBuildIn): Promise<TargetOut>;
  cancelImageBuild(name: string): Promise<TargetOut>;
  /** Check the cluster's own Python and PySCF again over the login (a target with runtime cluster). */
  checkEnvironment(name: string): Promise<TargetOut>;
  /** Run the proposed setup commands of ~/quachem/env over the login, in the background. */
  setupEnvironment(name: string): Promise<TargetOut>;
  /** The Slurm clusters that are being set up from their address. */
  clusterSetups(): Promise<ClusterSetupOut[]>;
  /** Start to set up a cluster and open its login; its prompts wait in authPrompts. */
  startClusterSetup(body: ClusterSetupIn): Promise<ClusterSetupOut>;
  cancelClusterSetup(name: string): Promise<void>;
  connectClusterSetup(name: string): Promise<ClusterSetupOut>;
  /** Run the read-only checks again. */
  checkClusterSetup(name: string): Promise<ClusterSetupOut>;
  /** The proposal that follows from the chosen account and partition. */
  proposeClusterSettings(name: string, settings: ClusterSettings): Promise<SetupProposalOut>;
  /** The short test job's script; nothing is submitted. */
  clusterTestScript(name: string, settings: ClusterSettings): Promise<ClusterTestScriptOut>;
  /** Submit the test job whose script the researcher saw, by its sha256. */
  submitClusterTest(name: string, body: ClusterTestIn): Promise<ClusterSetupOut>;
  /** Save the cluster as a target; its login stays open. */
  acceptClusterSetup(name: string, settings: ClusterSettings): Promise<TargetOut>;
  settings(): Promise<Settings>;
  patchSettings(body: SettingsPatch): Promise<Settings>;
  setApprovalLimits(body: ApprovalLimits): Promise<Settings>;
  approvals(): Promise<JobOut[]>;
  /** Approve a job; with stop_asking_for_agent_scripts the approval of agent scripts is turned off too. */
  approve(jobId: string, body?: ApproveIn): Promise<JobOut>;
  /** Approve every job of one submission that still waits; only a browser session may. */
  approveSubmission(submissionId: string, body?: ApproveIn): Promise<JobOut[]>;
  /** Turn the approval of scripts that agents submit on or off; off only from this window without an actor label. */
  setAgentScriptApproval(enabled: boolean): Promise<ScriptSwitchesOut>;
  /** Switch script jobs on or off; on only from this window, and not while the policy file switches them off. */
  setScriptJobs(enabled: boolean): Promise<ScriptSwitchesOut>;
  reject(jobId: string): Promise<JobOut>;
  rebuildIndex(): Promise<RebuildOut>;
  /** The methods and basis sets on offer, with each method's caveat notes. */
  methods(): Promise<MethodsOut>;
  /** The curated basis sets, and the basis sets whose name contains `q`, ignoring case, hyphens and spaces. */
  basisSets(q: string, limit?: number): Promise<BasisListOut>;
  /** Check a basis set name against the elements of the molecules it is for. */
  checkBasis(name: string, elements: string[]): Promise<BasisCheckOut>;
  /** Build the 3D structure of a SMILES string, a sketch or a structure file, on the researcher's computer. */
  prepareMolecule(body: PrepareIn): Promise<PreparedOut>;
  /** Open a 3D editor session on a structure file or structure records, which the editor page then shows. */
  openEditorSession(body: EditorSessionIn): Promise<EditorStateOut>;
  /** Close a 3D editor session; `keepalive` lets the request finish while the page closes. */
  closeEditorSession(sessionId: string, options?: { keepalive?: boolean }): Promise<void>;
  /** Check a SMILES string as the researcher types: its formula, or a plain-language explanation of what is wrong. Nothing is prepared. */
  checkSmiles(text: string, signal?: AbortSignal): Promise<CheckOut>;
  /** The notes the jobs of a job input would carry for capabilities that are not validated yet. */
  checkUnvalidated(body: UnvalidatedCheckIn, signal?: AbortSignal): Promise<UnvalidatedCheckOut>;
  /** A 2D drawing of a structure as an SVG image, to show in an img element. */
  depict(body: DepictIn, signal?: AbortSignal): Promise<Blob>;
  /** The same structure as a MOL block with 2D coordinates, to reopen it in the sketcher. */
  depictMolblock(body: DepictIn): Promise<DepictOut>;
  /**
   * Look a molecule name up in PubChem. The service sends the name, and only the name, to PubChem
   * (NCBI) over HTTPS; it answers 409 without sending anything while the researcher has turned
   * name lookup off in the settings.
   */
  lookupName(name: string): Promise<NameLookupOut>;
  /**
   * Download an entry of the RCSB Protein Data Bank as mmCIF by its PDB ID, to open in the 3D
   * editor. The service sends the ID, and only the ID, to files.rcsb.org; it answers 409 without
   * sending anything while lookups are turned off in the settings.
   */
  fetchPdbEntry(pdbId: string): Promise<FetchedFileOut>;
  /** How the service starts (none, at login, at boot), with the caveats of each and the command for the boot mode. */
  startMode(): Promise<StartModeOut>;
  /**
   * Change how the service starts; only a browser session may. The boot mode needs administrator
   * rights, so the service answers 409 with the command to run in the researcher's own terminal;
   * the interface never asks for a password.
   */
  setStartMode(mode: StartMode): Promise<Settings>;
  /**
   * A single-use link to the project's ZIP archive (with its methods document). The browser follows
   * the link, so it streams the file to disk and never holds it in memory; the session key cannot go
   * on a link, so the service answers this call with a link that carries a token that works once,
   * for 60 seconds. `url` is absolute.
   */
  projectArchive(project: string): Promise<ArchiveLinkOut>;
  /**
   * A single-use link to one job's ZIP for a paper: structure, summary, full result, frequencies,
   * saved peaks, METHODS.md and README.txt. The service builds the ZIP when it answers, so a job
   * without a completed result is refused here. `url` is absolute.
   */
  jobPaper(jobId: string): Promise<PaperLinkOut>;
  /** An equation of state as CSV text: the fitted values as comment lines, then one row per volume. */
  setEquationOfState(setId: string): Promise<string>;
  /** A crystal's elastic constants as CSV text: the fitted values as comment lines, then one row per strained cell. */
  setElasticConstants(setId: string): Promise<string>;
  /** A comparison of magnetic orders as CSV text: the notes as comment lines, then one row per finished order. */
  setMagneticOrders(setId: string): Promise<string>;
  /** A single-use link to a job set's ZIP for a paper, with one methods paragraph for the whole set. */
  setPaper(setId: string): Promise<PaperLinkOut>;
  /** Keep the SMTP password in the system keyring through the service; it is never stored here. */
  setEmailPassword(password: string): Promise<void>;
  /** Receive job changes, resync requests and link changes until the returned function runs. */
  subscribe(listener: (event: LiveEvent) => void): () => void;
}

export type Operation = Exclude<keyof WorkbenchApi, "kind" | "subscribe">;
type Method = "get" | "post" | "patch" | "put" | "delete";

/** Each operation's route and success status in docs/api/openapi.json. */
export const OPERATIONS: Record<Operation, { method: Method; path: string; status: number }> = {
  health: { method: "get", path: "/api/v1/health", status: 200 },
  service: { method: "get", path: "/api/v1/service", status: 200 },
  projects: { method: "get", path: "/api/v1/projects", status: 200 },
  createProject: { method: "post", path: "/api/v1/projects", status: 201 },
  registerProject: { method: "post", path: "/api/v1/projects/register", status: 200 },
  project: { method: "get", path: "/api/v1/projects/{project}", status: 200 },
  renameProject: { method: "patch", path: "/api/v1/projects/{project}", status: 200 },
  submit: { method: "post", path: "/api/v1/submissions", status: 201 },
  jobs: { method: "get", path: "/api/v1/jobs", status: 200 },
  jobEntries: { method: "get", path: "/api/v1/job-entries", status: 200 },
  job: { method: "get", path: "/api/v1/jobs/{job_id}", status: 200 },
  result: { method: "get", path: "/api/v1/jobs/{job_id}/result", status: 200 },
  scriptResult: { method: "get", path: "/api/v1/jobs/{job_id}/result", status: 200 },
  qmmmResult: { method: "get", path: "/api/v1/jobs/{job_id}/result", status: 200 },
  preparationResult: { method: "get", path: "/api/v1/jobs/{job_id}/result", status: 200 },
  jobSystem: { method: "get", path: "/api/v1/jobs/{job_id}/system", status: 200 },
  checkQmmm: { method: "post", path: "/api/v1/qmmm/check", status: 200 },
  periodicResult: { method: "get", path: "/api/v1/jobs/{job_id}/result", status: 200 },
  checkPeriodic: { method: "post", path: "/api/v1/periodic/check", status: 200 },
  jobCrystal: { method: "get", path: "/api/v1/jobs/{job_id}/crystal", status: 200 },
  jobCurve: { method: "get", path: "/api/v1/jobs/{job_id}/spectrum", status: 200 },
  jobFiles: { method: "get", path: "/api/v1/jobs/{job_id}/files", status: 200 },
  jobFile: { method: "get", path: "/api/v1/jobs/{job_id}/files/{path}", status: 200 },
  jobScript: { method: "get", path: "/api/v1/jobs/{job_id}/script", status: 200 },
  remoteJobScript: { method: "get", path: "/api/v1/jobs/{job_id}/job-script", status: 200 },
  scriptTemplates: { method: "get", path: "/api/v1/script-templates", status: 200 },
  scaleFactors: { method: "get", path: "/api/v1/jobs/{job_id}/scale-factors", status: 200 },
  irAnnotations: { method: "get", path: "/api/v1/jobs/{job_id}/ir-annotations", status: 200 },
  saveIrAnnotations: { method: "put", path: "/api/v1/jobs/{job_id}/ir-annotations", status: 200 },
  uvVisAnnotations: { method: "get", path: "/api/v1/jobs/{job_id}/uv-vis-annotations", status: 200 },
  saveUvVisAnnotations: { method: "put", path: "/api/v1/jobs/{job_id}/uv-vis-annotations", status: 200 },
  jobNmr: { method: "get", path: "/api/v1/jobs/{job_id}/nmr", status: 200 },
  submitNmrReference: { method: "post", path: "/api/v1/jobs/{job_id}/nmr/reference", status: 200 },
  jobNmrExport: { method: "get", path: "/api/v1/jobs/{job_id}/nmr/export", status: 200 },
  jobNmrAnnotations: { method: "get", path: "/api/v1/jobs/{job_id}/nmr-annotations", status: 200 },
  saveJobNmrAnnotations: { method: "put", path: "/api/v1/jobs/{job_id}/nmr-annotations", status: 200 },
  submitNmrSet: { method: "post", path: "/api/v1/sets/nmr", status: 201 },
  setNmr: { method: "get", path: "/api/v1/sets/{set_id}/nmr", status: 200 },
  setNmrAnnotations: { method: "get", path: "/api/v1/sets/{set_id}/nmr-annotations", status: 200 },
  saveSetNmrAnnotations: { method: "put", path: "/api/v1/sets/{set_id}/nmr-annotations", status: 200 },
  cancel: { method: "post", path: "/api/v1/jobs/{job_id}/cancel", status: 200 },
  setPriority: { method: "post", path: "/api/v1/jobs/{job_id}/priority", status: 200 },
  move: { method: "post", path: "/api/v1/jobs/{job_id}/move", status: 200 },
  reschedule: { method: "post", path: "/api/v1/jobs/{job_id}/reschedule", status: 200 },
  rerun: { method: "post", path: "/api/v1/jobs/{job_id}/rerun", status: 201 },
  tsFromScan: { method: "post", path: "/api/v1/jobs/{job_id}/ts-from-scan", status: 201 },
  tsDetails: { method: "get", path: "/api/v1/jobs/{job_id}/ts", status: 200 },
  modeFile: { method: "get", path: "/api/v1/jobs/{job_id}/mode", status: 200 },
  ircFile: { method: "get", path: "/api/v1/jobs/{job_id}/irc", status: 200 },
  scanDetails: { method: "get", path: "/api/v1/jobs/{job_id}/scan", status: 200 },
  scanFile: { method: "get", path: "/api/v1/jobs/{job_id}/scan-csv", status: 200 },
  submitReactionSet: { method: "post", path: "/api/v1/sets/reaction", status: 201 },
  reactionSetFromJobs: { method: "post", path: "/api/v1/sets/reaction/from-jobs", status: 201 },
  reactionTable: { method: "get", path: "/api/v1/sets/{set_id}/reaction", status: 200 },
  reactionAnnotations: { method: "get", path: "/api/v1/sets/{set_id}/reaction-annotations", status: 200 },
  saveReactionAnnotations: { method: "put", path: "/api/v1/sets/{set_id}/reaction-annotations", status: 200 },
  sets: { method: "get", path: "/api/v1/sets", status: 200 },
  set: { method: "get", path: "/api/v1/sets/{set_id}", status: 200 },
  setComparison: { method: "get", path: "/api/v1/sets/{set_id}/comparison", status: 200 },
  spectrumMatch: { method: "post", path: "/api/v1/sets/{set_id}/spectrum-match", status: 200 },
  cancelSet: { method: "post", path: "/api/v1/sets/{set_id}/cancel", status: 200 },
  rescheduleSet: { method: "post", path: "/api/v1/sets/{set_id}/reschedule", status: 200 },
  targets: { method: "get", path: "/api/v1/targets", status: 200 },
  patchTarget: { method: "patch", path: "/api/v1/targets/{name}", status: 200 },
  createTarget: { method: "post", path: "/api/v1/targets", status: 201 },
  deleteTarget: { method: "delete", path: "/api/v1/targets/{name}", status: 204 },
  connectTarget: { method: "post", path: "/api/v1/targets/{name}/connect", status: 202 },
  disconnectTarget: { method: "post", path: "/api/v1/targets/{name}/disconnect", status: 200 },
  authPrompts: { method: "get", path: "/api/v1/auth/prompts", status: 200 },
  answerPrompt: { method: "post", path: "/api/v1/auth/prompts/{prompt_id}/answer", status: 204 },
  cancelPrompt: { method: "post", path: "/api/v1/auth/prompts/{prompt_id}/cancel", status: 204 },
  forgetHostKey: { method: "delete", path: "/api/v1/targets/{name}/host-key", status: 200 },
  automationKey: { method: "post", path: "/api/v1/targets/{name}/automation/key", status: 200 },
  installGuard: { method: "post", path: "/api/v1/targets/{name}/automation/guard", status: 200 },
  checkAutomation: { method: "post", path: "/api/v1/targets/{name}/automation/check", status: 202 },
  buildImage: { method: "post", path: "/api/v1/targets/{name}/image", status: 202 },
  cancelImageBuild: { method: "post", path: "/api/v1/targets/{name}/image/cancel", status: 202 },
  checkEnvironment: { method: "post", path: "/api/v1/targets/{name}/environment/check", status: 200 },
  setupEnvironment: { method: "post", path: "/api/v1/targets/{name}/environment/setup", status: 202 },
  clusterSetups: { method: "get", path: "/api/v1/cluster-setups", status: 200 },
  startClusterSetup: { method: "post", path: "/api/v1/cluster-setups", status: 201 },
  cancelClusterSetup: { method: "delete", path: "/api/v1/cluster-setups/{name}", status: 204 },
  connectClusterSetup: { method: "post", path: "/api/v1/cluster-setups/{name}/connect", status: 202 },
  checkClusterSetup: { method: "post", path: "/api/v1/cluster-setups/{name}/check", status: 202 },
  proposeClusterSettings: { method: "post", path: "/api/v1/cluster-setups/{name}/proposal", status: 200 },
  clusterTestScript: { method: "post", path: "/api/v1/cluster-setups/{name}/test-script", status: 200 },
  submitClusterTest: { method: "post", path: "/api/v1/cluster-setups/{name}/test", status: 202 },
  acceptClusterSetup: { method: "post", path: "/api/v1/cluster-setups/{name}/accept", status: 201 },
  settings: { method: "get", path: "/api/v1/settings", status: 200 },
  patchSettings: { method: "patch", path: "/api/v1/settings", status: 200 },
  setApprovalLimits: { method: "put", path: "/api/v1/settings/approval", status: 200 },
  approvals: { method: "get", path: "/api/v1/approvals", status: 200 },
  approve: { method: "post", path: "/api/v1/approvals/{job_id}/approve", status: 200 },
  approveSubmission: { method: "post", path: "/api/v1/approvals/submissions/{submission_id}/approve", status: 200 },
  reject: { method: "post", path: "/api/v1/approvals/{job_id}/reject", status: 200 },
  setAgentScriptApproval: { method: "put", path: "/api/v1/settings/agent-script-approval", status: 200 },
  setScriptJobs: { method: "put", path: "/api/v1/settings/script-jobs", status: 200 },
  rebuildIndex: { method: "post", path: "/api/v1/index/rebuild", status: 200 },
  methods: { method: "get", path: "/api/v1/methods", status: 200 },
  basisSets: { method: "get", path: "/api/v1/basis-sets", status: 200 },
  checkBasis: { method: "post", path: "/api/v1/basis-sets/check", status: 200 },
  prepareMolecule: { method: "post", path: "/api/v1/molecules/prepare", status: 200 },
  openEditorSession: { method: "post", path: "/api/v1/editor/sessions", status: 201 },
  closeEditorSession: { method: "delete", path: "/api/v1/editor/sessions/{session_id}", status: 204 },
  checkSmiles: { method: "post", path: "/api/v1/molecules/check", status: 200 },
  checkUnvalidated: { method: "post", path: "/api/v1/validation-status/check", status: 200 },
  depict: { method: "post", path: "/api/v1/molecules/depict", status: 200 },
  depictMolblock: { method: "post", path: "/api/v1/molecules/depict", status: 200 },
  lookupName: { method: "get", path: "/api/v1/lookup/name", status: 200 },
  fetchPdbEntry: { method: "get", path: "/api/v1/editor/fetch", status: 200 },
  startMode: { method: "get", path: "/api/v1/service/start-mode", status: 200 },
  setStartMode: { method: "put", path: "/api/v1/service/start-mode", status: 200 },
  projectArchive: { method: "post", path: "/api/v1/projects/{project}/archive-link", status: 200 },
  jobPaper: { method: "post", path: "/api/v1/jobs/{job_id}/paper-link", status: 200 },
  setEquationOfState: { method: "get", path: "/api/v1/sets/{set_id}/equation-of-state", status: 200 },
  setElasticConstants: { method: "get", path: "/api/v1/sets/{set_id}/elastic-constants", status: 200 },
  setMagneticOrders: { method: "get", path: "/api/v1/sets/{set_id}/magnetic-orders", status: 200 },
  setPaper: { method: "post", path: "/api/v1/sets/{set_id}/paper-link", status: 200 },
  setEmailPassword: { method: "put", path: "/api/v1/settings/email-password", status: 204 },
};

/** Operations in the document that the interface does not call, with the reason. */
export const NOT_USED: Record<string, string> = {
  "post /api/v1/service/stop": "stopping the service is a command-line action (qcw service stop)",
  "post /api/v1/auth/browser-code": "qcw open requests sign-in codes with the command-line token",
  "post /api/v1/submissions/{submission_id}/cancel-waiting": "qcw run --no-approval-wait cancels the jobs that still wait for approval; in the interface the researcher rejects a waiting job on the Approvals page",
  "get /api/v1/projects/{project}/archive": "the interface downloads through a single-use link (archive-link); this route streams the same archive to the command line, which sends its token",
  "get /api/v1/jobs/{job_id}/paper": "the interface downloads through a single-use link (paper-link); this route sends the same ZIP to the command line, which sends its token",
  "get /api/v1/sets/{set_id}/paper": "the interface downloads through a single-use link (paper-link); this route sends the same ZIP to the command line, which sends its token",
  "get /api/v1/jobs/{job_id}/spectrum": "the interface writes its spectrum files in the browser from the result and the saved settings (chem/export.ts for the IR spectrum, chem/uvvisExport.ts for the UV-Vis spectrum and states, which tests/fixtures/uvvis-export.json keeps identical to the service's files); this route serves the same spectra to the command line (qcw jobs spectrum)",
  "get /api/v1/downloads/archive": "a browser follows this link itself, with the single-use token the link carries, so no call of the interface reaches it",
  "get /api/v1/events": "subscribe() reads it as Server-Sent Events; its data is a JobOut or, for event: target, a TargetOut, for event: project, a ProjectOut",
  "get /api/v1/cluster-setups/{name}": "the interface reads every setup with GET /cluster-setups; this route serves the command line (qcw targets discover show)",
  "get /api/v1/editor/vocabulary": "the 3D editor (@qcw/editor) calls the editor routes through its own client",
  "get /api/v1/editor/sessions/{session_id}": "the 3D editor (@qcw/editor) calls the editor routes through its own client",
  "post /api/v1/editor/sessions/{session_id}/commands": "the 3D editor (@qcw/editor) calls the editor routes through its own client",
  "post /api/v1/editor/sessions/{session_id}/input": "the 3D editor (@qcw/editor) calls the editor routes through its own client",
  "post /api/v1/editor/sessions/{session_id}/cancel": "the 3D editor (@qcw/editor) calls the editor routes through its own client",
  "post /api/v1/editor/sessions/{session_id}/complete": "the 3D editor (@qcw/editor) calls the editor routes through its own client",
  "post /api/v1/editor/sessions/{session_id}/replay": "the 3D editor (@qcw/editor) calls the editor routes through its own client",
  "get /api/v1/editor/sessions/{session_id}/export": "the 3D editor (@qcw/editor) calls the editor routes through its own client",
  "get /api/v1/editor/sessions/{session_id}/file": "the 3D editor (@qcw/editor) calls the editor routes through its own client",
  "post /api/v1/editor/sessions/{session_id}/ligand": "the 3D editor (@qcw/editor) calls the editor routes through its own client",
};
