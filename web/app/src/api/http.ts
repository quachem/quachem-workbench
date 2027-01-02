// The adapter that talks to the workbench service over its local HTTP API.
//
// A browser session needs two secrets (docs/decisions.md, "The local HTTP API trusts the token
// file and browser sessions, and checks Host and Origin"): the HttpOnly qcw_session cookie, which the browser attaches by
// itself, and the session key, which the service's sign-in page stores in sessionStorage under
// "qcwSessionKey". This file is the only place that reads the key, and it sends it in the
// X-QCW-Session-Key header of every request. The key never goes into a URL or into storage that outlives the tab.
import createClient, { type Middleware } from "openapi-fetch";
import { ApiError, DISK_FULL_MESSAGE, REASON_MESSAGE, ServiceUnreachable } from "./port";
import type { EntryQuery, JobQuery, LinkState, SetQuery, LiveEvent, WorkbenchApi } from "./port";
import type { paths } from "./schema";
import { readSse } from "./sse";
import type { ClusterSettings, ClusterSetupIn, ClusterSetupOut, ClusterTestIn, ClusterTestScriptOut, SetupProposalOut,
  ApprovalLimits, ApproveIn, ScriptSwitchesOut, ArchiveLinkOut, PaperLinkOut, EntryPage, ErrorOut, HealthOut, JobOut, JobPage, MethodsOut, BasisListOut, BasisCheckOut, MoveIn, NameLookupOut, FetchedFileOut, PrepareIn, PreparedOut, EditorSessionIn, EditorStateOut, CheckOut, DepictIn, DepictOut, ProjectIn, ProjectPatch,
  ProjectOut, RebuildOut, RegisterIn, ResultOut, ScaleFactorsOut, IrAnnotations, IrAnnotationsIn, UvVisAnnotations, UvVisAnnotationsIn, StartMode, StartModeOut, ServiceOut, SetOut, ComparisonOut, SpectrumMatchIn, SpectrumMatchOut, SetPage, Settings, SettingsPatch, SubmissionIn, SubmissionOut, TargetOut,
  ProgressOut, TargetPatch, AuthAnswerIn, AuthPromptOut, AutomationKeyIn, AutomationSetupOut, ImageBuildIn, TargetConfig, UnvalidatedCheckIn, UnvalidatedCheckOut,
  ScriptFilesOut, ScriptOut, ScriptResultOut, ScriptTemplateOut, JobScriptOut,
  QmmmResultOut, PreparationResultOut, ProteinSystem, QmmmCheckIn, QmmmCheckOut, PeriodicResultOut, PeriodicCheckIn, PeriodicCheckOut,
  NmrShiftsMatchOut, NmrAnnotationsOut, NmrAnnotationsIn, NmrReferenceOut, NmrSetAverage, NmrSetAnnotationsOut,
  NmrSetAnnotationsIn, NmrSetIn, NmrSetSubmissionOut,
  BarrierTable, ReactionAnnotationsIn, ReactionAnnotationsOut, TsFromScanIn, TsOut, ScanOut, ReactionSetIn, ReactionFromJobsIn,
} from "./types";

export const SESSION_KEY_STORAGE = "qcwSessionKey";
export const SESSION_KEY_HEADER = "X-QCW-Session-Key";

/** The session key the sign-in page stored, or null when this tab has not been signed in. */
export function readSessionKey(storage: Pick<Storage, "getItem"> | null = safeSessionStorage()): string | null {
  try {
    const key = storage?.getItem(SESSION_KEY_STORAGE) ?? null;
    return key === "" ? null : key;
  } catch {
    return null; // storage can be blocked by browser settings
  }
}

function safeSessionStorage(): Storage | null {
  try {
    return typeof window === "undefined" ? null : window.sessionStorage;
  } catch {
    return null;
  }
}

export interface HttpOptions {
  /** The service's address, for example http://127.0.0.1:8765; defaults to the page's folder. */
  baseUrl?: string;
  fetch?: typeof fetch;
  /** Where the session key comes from; defaults to this tab's sessionStorage. */
  sessionKey?: () => string | null;
  /** Milliseconds before reopening the event stream after it ended or failed. */
  retryMs?: number;
  /** Milliseconds without any bytes (the service sends a keep-alive every 15 s) before the stream is reopened. */
  idleMs?: number;
}

export function pageBaseUrl(href: string): string {
  const url = new URL(".", href.split("#")[0]);
  return url.href.replace(/\/$/, "");
}

function reasonOf(body: unknown): NonNullable<ErrorOut["reason"]> | null {
  const reason = (body as { reason?: unknown } | null)?.reason;
  return typeof reason === "string" && reason in REASON_MESSAGE ? reason as NonNullable<ErrorOut["reason"]> : null;
}

function detailText(body: unknown, status: number): string {
  const reason = reasonOf(body);
  if (reason) return REASON_MESSAGE[reason];
  if (status === 507) return DISK_FULL_MESSAGE;
  const detail = (body as { detail?: unknown } | null)?.detail;
  if (typeof detail === "string") return detail;
  if (Array.isArray(detail)) {
    // FastAPI's own request validation errors: [{loc, msg, type}, ...]
    return detail.map((d: { loc?: unknown[]; msg?: string }) =>
      `${(d.loc ?? []).filter((p) => p !== "body").join(".")}: ${d.msg ?? ""}`).join("; ");
  }
  return `the service answered with HTTP ${status}`;
}

export class HttpWorkbench implements WorkbenchApi {
  readonly kind = "service" as const;
  private readonly client;
  private readonly baseUrl: string;
  private readonly fetchImpl: typeof fetch;
  private readonly sessionKey: () => string | null;
  private readonly retryMs: number;
  private readonly idleMs: number;

  constructor(options: HttpOptions = {}) {
    this.baseUrl = options.baseUrl ?? pageBaseUrl(window.location.href);
    this.fetchImpl = options.fetch ?? globalThis.fetch.bind(globalThis);
    this.sessionKey = options.sessionKey ?? (() => readSessionKey());
    this.retryMs = options.retryMs ?? 5000;
    this.idleMs = options.idleMs ?? 45000;
    this.client = createClient<paths>({ baseUrl: this.baseUrl, fetch: this.fetchImpl,
      credentials: "same-origin" });
    const withKey: Middleware = {
      onRequest: ({ request }) => {
        const key = this.sessionKey();
        if (key !== null) request.headers.set(SESSION_KEY_HEADER, key);
        return request;
      },
    };
    this.client.use(withKey);
  }

  private async call<T>(request: () => Promise<{ data?: unknown; error?: unknown; response: Response }>): Promise<T> {
    let outcome;
    try {
      outcome = await request();
    } catch (error) {
      throw new ServiceUnreachable(`the workbench service at ${this.baseUrl} is not answering ` +
        `(${(error as Error).message})`);
    }
    const { data, error, response } = outcome;
    if (!response.ok) throw new ApiError(response.status, detailText(error, response.status), reasonOf(error));
    return data as T;
  }

  health(): Promise<HealthOut> { return this.call(() => this.client.GET("/api/v1/health")); }
  service(): Promise<ServiceOut> { return this.call(() => this.client.GET("/api/v1/service")); }
  projects(): Promise<ProjectOut[]> { return this.call(() => this.client.GET("/api/v1/projects")); }
  createProject(body: ProjectIn): Promise<ProjectOut> {
    return this.call(() => this.client.POST("/api/v1/projects", { body }));
  }
  registerProject(body: RegisterIn): Promise<ProjectOut> {
    return this.call(() => this.client.POST("/api/v1/projects/register", { body }));
  }
  renameProject(project: string, body: ProjectPatch): Promise<ProjectOut> {
    return this.call(() => this.client.PATCH("/api/v1/projects/{project}", { params: { path: { project } }, body }));
  }
  project(project: string): Promise<ProjectOut> {
    return this.call(() => this.client.GET("/api/v1/projects/{project}", { params: { path: { project } } }));
  }
  submit(body: SubmissionIn): Promise<SubmissionOut> {
    return this.call(() => this.client.POST("/api/v1/submissions", { body }));
  }
  jobs(query: JobQuery = {}): Promise<JobPage> {
    return this.call(() => this.client.GET("/api/v1/jobs", { params: { query } }));
  }
  jobEntries(query: EntryQuery = {}): Promise<EntryPage> {
    return this.call(() => this.client.GET("/api/v1/job-entries", { params: { query } }));
  }
  job(job_id: string): Promise<JobOut> {
    return this.call(() => this.client.GET("/api/v1/jobs/{job_id}", { params: { path: { job_id } } }));
  }
  async result(job_id: string): Promise<ResultOut> {
    const out = await this.anyResult(job_id);
    if (out.kind !== "calculation") throw new ApiError(409, `job ${job_id} ran a script, so its result is a script result`);
    return out;
  }
  async scriptResult(job_id: string): Promise<ScriptResultOut> {
    const out = await this.anyResult(job_id);
    if (out.kind !== "script") throw new ApiError(409, `job ${job_id} ran a calculation, so its result is not a script result`);
    return out;
  }
  async qmmmResult(job_id: string): Promise<QmmmResultOut> {
    const out = await this.anyResult(job_id);
    if (out.kind !== "qmmm") throw new ApiError(409, `job ${job_id} did not run QM/MM`);
    return out;
  }
  async preparationResult(job_id: string): Promise<PreparationResultOut> {
    const out = await this.anyResult(job_id);
    if (out.kind !== "prepare-protein") throw new ApiError(409, `job ${job_id} did not prepare a protein`);
    return out;
  }
  jobSystem(job_id: string): Promise<ProteinSystem> {
    return this.call(() => this.client.GET("/api/v1/jobs/{job_id}/system", { params: { path: { job_id } } }));
  }
  checkQmmm(body: QmmmCheckIn): Promise<QmmmCheckOut> {
    return this.call(() => this.client.POST("/api/v1/qmmm/check", { body }));
  }
  async periodicResult(job_id: string): Promise<PeriodicResultOut> {
    const out = await this.anyResult(job_id);
    if (out.kind !== "periodic") throw new ApiError(409, `job ${job_id} is not a periodic job`);
    return out;
  }
  checkPeriodic(body: PeriodicCheckIn): Promise<PeriodicCheckOut> {
    return this.call(() => this.client.POST("/api/v1/periodic/check", { body }));
  }
  jobCrystal(job_id: string, format: "cif" | "poscar" | "extxyz"): Promise<string> {
    return this.call(() => this.client.GET("/api/v1/jobs/{job_id}/crystal", { params: { path: { job_id }, query: { format } }, parseAs: "text" }));
  }
  /** The interface writes the IR and UV-Vis files itself (chem/export.ts, chem/uvvisExport.ts); a periodic job's curves come from the service. */
  jobCurve(job_id: string, kind: "bands" | "dos"): Promise<string> {
    return this.call(() => this.client.GET("/api/v1/jobs/{job_id}/spectrum", { params: { path: { job_id }, query: { kind, format: "csv" } }, parseAs: "text" }));
  }
  private anyResult(job_id: string): Promise<ResultOut | ScriptResultOut | QmmmResultOut | PreparationResultOut | PeriodicResultOut> {
    return this.call(() => this.client.GET("/api/v1/jobs/{job_id}/result", { params: { path: { job_id } } }));
  }
  jobFiles(job_id: string): Promise<ScriptFilesOut> {
    return this.call(() => this.client.GET("/api/v1/jobs/{job_id}/files", { params: { path: { job_id } } }));
  }
  jobFile(job_id: string, path: string): Promise<Blob> {
    // A file's path may name folders (plots/scan.png): each part is encoded on its own, so the
    // slashes stay slashes, as the service's {path:path} route expects.
    const pathSerializer = (pattern: string, params: Record<string, unknown>) =>
      pattern.replace("{job_id}", encodeURIComponent(String(params.job_id)))
        .replace("{path}", String(params.path).split("/").map(encodeURIComponent).join("/"));
    return this.call(() => this.client.GET("/api/v1/jobs/{job_id}/files/{path}",
      { params: { path: { job_id, path } }, parseAs: "blob", pathSerializer }));
  }
  jobScript(job_id: string): Promise<ScriptOut> {
    return this.call(() => this.client.GET("/api/v1/jobs/{job_id}/script", { params: { path: { job_id } } }));
  }
  remoteJobScript(job_id: string): Promise<JobScriptOut> {
    return this.call(() => this.client.GET("/api/v1/jobs/{job_id}/job-script", { params: { path: { job_id } } }));
  }
  scriptTemplates(): Promise<ScriptTemplateOut[]> {
    return this.call(() => this.client.GET("/api/v1/script-templates"));
  }
  scaleFactors(job_id: string): Promise<ScaleFactorsOut> {
    return this.call(() => this.client.GET("/api/v1/jobs/{job_id}/scale-factors", { params: { path: { job_id } } }));
  }
  irAnnotations(job_id: string): Promise<IrAnnotations> {
    return this.call(() => this.client.GET("/api/v1/jobs/{job_id}/ir-annotations", { params: { path: { job_id } } }));
  }
  saveIrAnnotations(job_id: string, body: IrAnnotationsIn, options: { keepalive?: boolean } = {}): Promise<IrAnnotations> {
    return this.call(() => this.client.PUT("/api/v1/jobs/{job_id}/ir-annotations",
      { params: { path: { job_id } }, body, keepalive: options.keepalive ?? false }));
  }
  uvVisAnnotations(job_id: string): Promise<UvVisAnnotations> {
    return this.call(() => this.client.GET("/api/v1/jobs/{job_id}/uv-vis-annotations", { params: { path: { job_id } } }));
  }
  saveUvVisAnnotations(job_id: string, body: UvVisAnnotationsIn, options: { keepalive?: boolean } = {}): Promise<UvVisAnnotations> {
    return this.call(() => this.client.PUT("/api/v1/jobs/{job_id}/uv-vis-annotations",
      { params: { path: { job_id } }, body, keepalive: options.keepalive ?? false }));
  }
  jobNmr(job_id: string, reference?: string): Promise<NmrShiftsMatchOut> {
    return this.call(() => this.client.GET("/api/v1/jobs/{job_id}/nmr",
      { params: { path: { job_id }, query: reference ? { reference } : {} } }));
  }
  submitNmrReference(job_id: string): Promise<NmrReferenceOut> {
    return this.call(() => this.client.POST("/api/v1/jobs/{job_id}/nmr/reference", { params: { path: { job_id } } }));
  }
  jobNmrExport(job_id: string, nucleus: "H" | "C", format: "csv" | "jcamp"): Promise<string> {
    return this.call(() => this.client.GET("/api/v1/jobs/{job_id}/nmr/export",
      { params: { path: { job_id }, query: { nucleus, format } }, parseAs: "text" }));
  }
  jobNmrAnnotations(job_id: string): Promise<NmrAnnotationsOut> {
    return this.call(() => this.client.GET("/api/v1/jobs/{job_id}/nmr-annotations", { params: { path: { job_id } } }));
  }
  saveJobNmrAnnotations(job_id: string, body: NmrAnnotationsIn): Promise<NmrAnnotationsOut> {
    return this.call(() => this.client.PUT("/api/v1/jobs/{job_id}/nmr-annotations", { params: { path: { job_id } }, body }));
  }
  submitNmrSet(body: NmrSetIn): Promise<NmrSetSubmissionOut> {
    return this.call(() => this.client.POST("/api/v1/sets/nmr", { body }));
  }
  setNmr(set_id: string, reference?: string): Promise<NmrSetAverage> {
    return this.call(() => this.client.GET("/api/v1/sets/{set_id}/nmr",
      { params: { path: { set_id }, query: reference ? { reference } : {} } }));
  }
  setNmrAnnotations(set_id: string): Promise<NmrSetAnnotationsOut> {
    return this.call(() => this.client.GET("/api/v1/sets/{set_id}/nmr-annotations", { params: { path: { set_id } } }));
  }
  saveSetNmrAnnotations(set_id: string, body: NmrSetAnnotationsIn): Promise<NmrSetAnnotationsOut> {
    return this.call(() => this.client.PUT("/api/v1/sets/{set_id}/nmr-annotations", { params: { path: { set_id } }, body }));
  }
  cancel(job_id: string): Promise<JobOut> {
    return this.call(() => this.client.POST("/api/v1/jobs/{job_id}/cancel", { params: { path: { job_id } } }));
  }
  setPriority(job_id: string, priority: number): Promise<JobOut> {
    return this.call(() => this.client.POST("/api/v1/jobs/{job_id}/priority",
      { params: { path: { job_id } }, body: { priority } }));
  }
  move(job_id: string, body: MoveIn): Promise<JobOut> {
    return this.call(() => this.client.POST("/api/v1/jobs/{job_id}/move", { params: { path: { job_id } }, body }));
  }
  reschedule(job_id: string, not_before: string | null): Promise<JobOut> {
    return this.call(() => this.client.POST("/api/v1/jobs/{job_id}/reschedule",
      { params: { path: { job_id } }, body: { not_before } }));
  }
  rerun(job_id: string, target?: string): Promise<SubmissionOut> {
    return this.call(() => this.client.POST("/api/v1/jobs/{job_id}/rerun",
      { params: { path: { job_id } }, body: { target: target ?? null } }));
  }
  tsFromScan(job_id: string, body: TsFromScanIn): Promise<SubmissionOut> {
    return this.call(() => this.client.POST("/api/v1/jobs/{job_id}/ts-from-scan", { params: { path: { job_id } }, body }));
  }
  tsDetails(job_id: string): Promise<TsOut> {
    return this.call(() => this.client.GET("/api/v1/jobs/{job_id}/ts", { params: { path: { job_id } } }));
  }
  modeFile(job_id: string, index = 0): Promise<Blob> {
    return this.call(() => this.client.GET("/api/v1/jobs/{job_id}/mode", { params: { path: { job_id }, query: { index } }, parseAs: "blob" }));
  }
  ircFile(job_id: string, format: "csv" | "xyz"): Promise<Blob> {
    return this.call(() => this.client.GET("/api/v1/jobs/{job_id}/irc", { params: { path: { job_id }, query: { format } }, parseAs: "blob" }));
  }
  scanDetails(job_id: string): Promise<ScanOut> {
    return this.call(() => this.client.GET("/api/v1/jobs/{job_id}/scan", { params: { path: { job_id } } }));
  }
  scanFile(job_id: string): Promise<Blob> {
    return this.call(() => this.client.GET("/api/v1/jobs/{job_id}/scan-csv", { params: { path: { job_id } }, parseAs: "blob" }));
  }
  submitReactionSet(body: ReactionSetIn): Promise<SubmissionOut> {
    return this.call(() => this.client.POST("/api/v1/sets/reaction", { body }));
  }
  reactionSetFromJobs(body: ReactionFromJobsIn): Promise<SetOut> {
    return this.call(() => this.client.POST("/api/v1/sets/reaction/from-jobs", { body }));
  }
  reactionTable(set_id: string, choices: Partial<ReactionAnnotationsIn> = {}): Promise<BarrierTable> {
    const { thermo, standard_state, wigner } = choices;
    return this.call(() => this.client.GET("/api/v1/sets/{set_id}/reaction",
      { params: { path: { set_id }, query: { thermo, standard_state, wigner } } }));
  }
  reactionAnnotations(set_id: string): Promise<ReactionAnnotationsOut> {
    return this.call(() => this.client.GET("/api/v1/sets/{set_id}/reaction-annotations", { params: { path: { set_id } } }));
  }
  saveReactionAnnotations(set_id: string, body: ReactionAnnotationsIn): Promise<ReactionAnnotationsOut> {
    return this.call(() => this.client.PUT("/api/v1/sets/{set_id}/reaction-annotations", { params: { path: { set_id } }, body }));
  }
  sets(project: string, query: SetQuery = {}): Promise<SetPage> {
    return this.call(() => this.client.GET("/api/v1/sets", { params: { query: { project, ...query } } }));
  }
  set(set_id: string): Promise<SetOut> {
    return this.call(() => this.client.GET("/api/v1/sets/{set_id}", { params: { path: { set_id } } }));
  }
  setComparison(set_id: string): Promise<ComparisonOut> {
    return this.call(() => this.client.GET("/api/v1/sets/{set_id}/comparison", { params: { path: { set_id } } }));
  }
  spectrumMatch(set_id: string, body: SpectrumMatchIn): Promise<SpectrumMatchOut> {
    return this.call(() => this.client.POST("/api/v1/sets/{set_id}/spectrum-match", { params: { path: { set_id } }, body }));
  }
  cancelSet(set_id: string): Promise<SetOut> {
    return this.call(() => this.client.POST("/api/v1/sets/{set_id}/cancel", { params: { path: { set_id } } }));
  }
  rescheduleSet(set_id: string, not_before: string | null): Promise<SetOut> {
    return this.call(() => this.client.POST("/api/v1/sets/{set_id}/reschedule",
      { params: { path: { set_id } }, body: { not_before } }));
  }
  targets(): Promise<TargetOut[]> { return this.call(() => this.client.GET("/api/v1/targets")); }
  patchTarget(name: string, body: TargetPatch): Promise<TargetOut> {
    return this.call(() => this.client.PATCH("/api/v1/targets/{name}", { params: { path: { name } }, body }));
  }
  createTarget(body: TargetConfig): Promise<TargetOut> {
    return this.call(() => this.client.POST("/api/v1/targets", { body }));
  }
  async deleteTarget(name: string): Promise<void> {
    await this.call(() => this.client.DELETE("/api/v1/targets/{name}", { params: { path: { name } } }));
  }
  connectTarget(name: string): Promise<TargetOut> {
    return this.call(() => this.client.POST("/api/v1/targets/{name}/connect", { params: { path: { name } } }));
  }
  disconnectTarget(name: string): Promise<TargetOut> {
    return this.call(() => this.client.POST("/api/v1/targets/{name}/disconnect", { params: { path: { name } } }));
  }
  authPrompts(): Promise<AuthPromptOut[]> { return this.call(() => this.client.GET("/api/v1/auth/prompts")); }
  async answerPrompt(prompt_id: string, body: AuthAnswerIn): Promise<void> {
    await this.call(() => this.client.POST("/api/v1/auth/prompts/{prompt_id}/answer",
      { params: { path: { prompt_id } }, body }));
  }
  async cancelPrompt(prompt_id: string): Promise<void> {
    await this.call(() => this.client.POST("/api/v1/auth/prompts/{prompt_id}/cancel",
      { params: { path: { prompt_id } } }));
  }
  forgetHostKey(name: string): Promise<TargetOut> {
    return this.call(() => this.client.DELETE("/api/v1/targets/{name}/host-key", { params: { path: { name } } }));
  }
  automationKey(name: string, body: AutomationKeyIn): Promise<AutomationSetupOut> {
    return this.call(() => this.client.POST("/api/v1/targets/{name}/automation/key",
      { params: { path: { name } }, body }));
  }
  installGuard(name: string): Promise<AutomationSetupOut> {
    return this.call(() => this.client.POST("/api/v1/targets/{name}/automation/guard", { params: { path: { name } } }));
  }
  checkAutomation(name: string): Promise<TargetOut> {
    return this.call(() => this.client.POST("/api/v1/targets/{name}/automation/check", { params: { path: { name } } }));
  }
  buildImage(name: string, body: ImageBuildIn): Promise<TargetOut> {
    return this.call(() => this.client.POST("/api/v1/targets/{name}/image", { params: { path: { name } }, body }));
  }
  cancelImageBuild(name: string): Promise<TargetOut> {
    return this.call(() => this.client.POST("/api/v1/targets/{name}/image/cancel", { params: { path: { name } } }));
  }
  checkEnvironment(name: string): Promise<TargetOut> {
    return this.call(() => this.client.POST("/api/v1/targets/{name}/environment/check", { params: { path: { name } } }));
  }
  setupEnvironment(name: string): Promise<TargetOut> {
    return this.call(() => this.client.POST("/api/v1/targets/{name}/environment/setup", { params: { path: { name } } }));
  }
  clusterSetups(): Promise<ClusterSetupOut[]> { return this.call(() => this.client.GET("/api/v1/cluster-setups")); }
  startClusterSetup(body: ClusterSetupIn): Promise<ClusterSetupOut> {
    return this.call(() => this.client.POST("/api/v1/cluster-setups", { body }));
  }
  async cancelClusterSetup(name: string): Promise<void> {
    await this.call(() => this.client.DELETE("/api/v1/cluster-setups/{name}", { params: { path: { name } } }));
  }
  connectClusterSetup(name: string): Promise<ClusterSetupOut> {
    return this.call(() => this.client.POST("/api/v1/cluster-setups/{name}/connect", { params: { path: { name } } }));
  }
  checkClusterSetup(name: string): Promise<ClusterSetupOut> {
    return this.call(() => this.client.POST("/api/v1/cluster-setups/{name}/check", { params: { path: { name } } }));
  }
  proposeClusterSettings(name: string, body: ClusterSettings): Promise<SetupProposalOut> {
    return this.call(() => this.client.POST("/api/v1/cluster-setups/{name}/proposal", { params: { path: { name } }, body }));
  }
  clusterTestScript(name: string, body: ClusterSettings): Promise<ClusterTestScriptOut> {
    return this.call(() => this.client.POST("/api/v1/cluster-setups/{name}/test-script", { params: { path: { name } }, body }));
  }
  submitClusterTest(name: string, body: ClusterTestIn): Promise<ClusterSetupOut> {
    return this.call(() => this.client.POST("/api/v1/cluster-setups/{name}/test", { params: { path: { name } }, body }));
  }
  acceptClusterSetup(name: string, body: ClusterSettings): Promise<TargetOut> {
    return this.call(() => this.client.POST("/api/v1/cluster-setups/{name}/accept", { params: { path: { name } }, body }));
  }
  settings(): Promise<Settings> { return this.call(() => this.client.GET("/api/v1/settings")); }
  patchSettings(body: SettingsPatch): Promise<Settings> {
    return this.call(() => this.client.PATCH("/api/v1/settings", { body }));
  }
  setApprovalLimits(body: ApprovalLimits): Promise<Settings> {
    return this.call(() => this.client.PUT("/api/v1/settings/approval", { body }));
  }
  approvals(): Promise<JobOut[]> { return this.call(() => this.client.GET("/api/v1/approvals")); }
  approve(job_id: string, body?: ApproveIn): Promise<JobOut> {
    return this.call(() => this.client.POST("/api/v1/approvals/{job_id}/approve",
      { params: { path: { job_id } }, body: body ?? null }));
  }
  approveSubmission(submission_id: string, body?: ApproveIn): Promise<JobOut[]> {
    return this.call(() => this.client.POST("/api/v1/approvals/submissions/{submission_id}/approve",
      { params: { path: { submission_id } }, body: body ?? null }));
  }
  setAgentScriptApproval(enabled: boolean): Promise<ScriptSwitchesOut> {
    return this.call(() => this.client.PUT("/api/v1/settings/agent-script-approval", { body: { enabled } }));
  }
  setScriptJobs(enabled: boolean): Promise<ScriptSwitchesOut> {
    return this.call(() => this.client.PUT("/api/v1/settings/script-jobs", { body: { enabled } }));
  }
  reject(job_id: string): Promise<JobOut> {
    return this.call(() => this.client.POST("/api/v1/approvals/{job_id}/reject", { params: { path: { job_id } } }));
  }
  rebuildIndex(): Promise<RebuildOut> { return this.call(() => this.client.POST("/api/v1/index/rebuild")); }
  methods(): Promise<MethodsOut> { return this.call(() => this.client.GET("/api/v1/methods")); }
  basisSets(q: string, limit?: number): Promise<BasisListOut> {
    return this.call(() => this.client.GET("/api/v1/basis-sets", { params: { query: { q, limit } } }));
  }
  checkBasis(name: string, elements: string[]): Promise<BasisCheckOut> {
    return this.call(() => this.client.POST("/api/v1/basis-sets/check", { body: { name, elements } }));
  }
  prepareMolecule(body: PrepareIn): Promise<PreparedOut> {
    return this.call(() => this.client.POST("/api/v1/molecules/prepare", { body }));
  }
  openEditorSession(body: EditorSessionIn): Promise<EditorStateOut> {
    return this.call(() => this.client.POST("/api/v1/editor/sessions", { body }));
  }
  async closeEditorSession(session_id: string, options: { keepalive?: boolean } = {}): Promise<void> {
    await this.call(() => this.client.DELETE("/api/v1/editor/sessions/{session_id}",
      { params: { path: { session_id } }, keepalive: options.keepalive ?? false }));
  }
  checkSmiles(text: string, signal?: AbortSignal): Promise<CheckOut> {
    return this.call(() => this.client.POST("/api/v1/molecules/check", { body: { text }, signal }));
  }
  checkUnvalidated(body: UnvalidatedCheckIn, signal?: AbortSignal): Promise<UnvalidatedCheckOut> {
    return this.call(() => this.client.POST("/api/v1/validation-status/check", { body, signal }));
  }
  depict(body: DepictIn, signal?: AbortSignal): Promise<Blob> {
    return this.call(() => this.client.POST("/api/v1/molecules/depict", { body, parseAs: "blob", signal }));
  }
  depictMolblock(body: DepictIn): Promise<DepictOut> {
    return this.call(() => this.client.POST("/api/v1/molecules/depict", { body, params: { query: { molblock: true } } }));
  }
  lookupName(q: string): Promise<NameLookupOut> {
    return this.call(() => this.client.GET("/api/v1/lookup/name", { params: { query: { q } } }));
  }
  fetchPdbEntry(pdb_id: string): Promise<FetchedFileOut> {
    return this.call(() => this.client.GET("/api/v1/editor/fetch", { params: { query: { pdb_id } } }));
  }
  startMode(): Promise<StartModeOut> { return this.call(() => this.client.GET("/api/v1/service/start-mode")); }
  setStartMode(mode: StartMode): Promise<Settings> {
    return this.call(() => this.client.PUT("/api/v1/service/start-mode", { body: { mode } }));
  }
  async projectArchive(project: string): Promise<ArchiveLinkOut> {
    const link = await this.call<ArchiveLinkOut>(() => this.client.POST(
      "/api/v1/projects/{project}/archive-link", { params: { path: { project } } }));
    return { ...link, url: new URL(link.url, `${this.baseUrl}/`).href };
  }
  async jobPaper(jobId: string): Promise<PaperLinkOut> {
    const link = await this.call<PaperLinkOut>(() => this.client.POST(
      "/api/v1/jobs/{job_id}/paper-link", { params: { path: { job_id: jobId } } }));
    return { ...link, url: new URL(link.url, `${this.baseUrl}/`).href };
  }
  setEquationOfState(set_id: string): Promise<string> {
    return this.call(() => this.client.GET("/api/v1/sets/{set_id}/equation-of-state", { params: { path: { set_id } }, parseAs: "text" }));
  }
  setElasticConstants(set_id: string): Promise<string> {
    return this.call(() => this.client.GET("/api/v1/sets/{set_id}/elastic-constants", { params: { path: { set_id } }, parseAs: "text" }));
  }
  setMagneticOrders(set_id: string): Promise<string> {
    return this.call(() => this.client.GET("/api/v1/sets/{set_id}/magnetic-orders", { params: { path: { set_id } }, parseAs: "text" }));
  }
  async setPaper(setId: string): Promise<PaperLinkOut> {
    const link = await this.call<PaperLinkOut>(() => this.client.POST(
      "/api/v1/sets/{set_id}/paper-link", { params: { path: { set_id: setId } } }));
    return { ...link, url: new URL(link.url, `${this.baseUrl}/`).href };
  }
  async setEmailPassword(password: string): Promise<void> {
    await this.call(() => this.client.PUT("/api/v1/settings/email-password", { body: { password } }));
  }

  /**
   * Read GET /api/v1/events with fetch, so that the request carries the session key, and
   * reopen it after it ends or fails, sending the last event ID so that the service replays
   * what was missed (or answers "resync" when it cannot).
   */
  subscribe(listener: (event: LiveEvent) => void): () => void {
    const stop = new AbortController();
    const link = (state: LinkState) => listener({ kind: "link", state });
    let lastId: string | null = null;
    const wait = (ms: number) => new Promise<void>((resolve) => {
      const t = setTimeout(resolve, ms);
      stop.signal.addEventListener("abort", () => { clearTimeout(t); resolve(); }, { once: true });
    });
    const run = async () => {
      while (!stop.signal.aborted) {
        const key = this.sessionKey();
        if (key === null) {
          link("signed-out");
          await wait(this.retryMs);
          continue;
        }
        // One controller per connection, so the idle watchdog can end this connection alone.
        const connection = new AbortController();
        const onStop = () => connection.abort();
        stop.signal.addEventListener("abort", onStop, { once: true });
        let watchdog: ReturnType<typeof setTimeout> | null = null;
        const rearm = () => {
          if (watchdog !== null) clearTimeout(watchdog);
          watchdog = setTimeout(() => connection.abort(), this.idleMs);
        };
        try {
          const headers: Record<string, string> = { Accept: "text/event-stream", [SESSION_KEY_HEADER]: key };
          if (lastId !== null) headers["Last-Event-ID"] = lastId;
          const response = await this.fetchImpl(`${this.baseUrl}/api/v1/events`,
            { headers, credentials: "same-origin", signal: connection.signal, cache: "no-store" });
          if (response.status === 401) {
            link("signed-out");
          } else if (!response.ok || response.body === null) {
            link("retrying");
          } else {
            link("open");
            rearm();
            await readSse(response.body, (m) => {
              if (m.event === "target") {
                if (m.id !== null) lastId = m.id;
                listener({ kind: "target", id: m.id ?? "", target: JSON.parse(m.data) as TargetOut });
              } else if (m.event === "cluster-setup") {
                if (m.id !== null) lastId = m.id;
                listener({ kind: "cluster-setup", id: m.id ?? "", setup: JSON.parse(m.data) as ClusterSetupOut });
              } else if (m.event === "job") {
                if (m.id !== null) lastId = m.id;
                listener({ kind: "job", id: m.id ?? "", job: JSON.parse(m.data) as JobOut });
              } else if (m.event === "project") {
                if (m.id !== null) lastId = m.id;
                listener({ kind: "project", id: m.id ?? "", project: JSON.parse(m.data) as ProjectOut });
              } else if (m.event === "progress") {
                if (m.id !== null) lastId = m.id;
                const data = JSON.parse(m.data) as { job_id: string; progress: ProgressOut };
                listener({ kind: "progress", id: m.id ?? "", jobId: data.job_id, progress: data.progress });
              } else if (m.event === "resync") {
                listener({ kind: "resync" });
              }
            }, connection.signal, () => { rearm(); listener({ kind: "heard" }); });
            if (!stop.signal.aborted) link("retrying");
          }
        } catch {
          if (stop.signal.aborted) return;
          link("retrying");
        } finally {
          if (watchdog !== null) clearTimeout(watchdog);
          stop.signal.removeEventListener("abort", onStop);
        }
        await wait(this.retryMs);
      }
    };
    void run();
    return () => stop.abort();
  }
}
