import { describe, expect, it, vi } from "vitest";
import { HttpWorkbench, pageBaseUrl, readSessionKey } from "./http";
import { standInSystem } from "./mock/protein";
import { ApiError, OPERATIONS, ServiceUnreachable, type LiveEvent, type Operation, type WorkbenchApi } from "./port";

const CHECK_INPUT = `[calculation]
task = "opt-freq"
[[molecule]]
name = "w"
smiles = "O"
`;

const KEY = "k".repeat(43);

function answering(status: number, body: unknown, key: string | null = KEY) {
  const seen: Request[] = [];
  const fetchImpl = vi.fn(async (input: Request) => {
    seen.push(input);
    return new Response(status === 204 ? null : JSON.stringify(body), { status,
      headers: { "Content-Type": "application/json" } });
  });
  return { seen, api: new HttpWorkbench({ baseUrl: "http://127.0.0.1:8765",
    fetch: fetchImpl as unknown as typeof fetch, sessionKey: () => key }) };
}

/** One call of every operation, with arguments of the right shape. */
const CALLS: Record<Operation, (api: WorkbenchApi) => Promise<unknown>> = {
  health: (a) => a.health(), service: (a) => a.service(), projects: (a) => a.projects(),
  createProject: (a) => a.createProject({ name: "p" }), registerProject: (a) => a.registerProject({ path: "/p" }),
  project: (a) => a.project("p"), renameProject: (a) => a.renameProject("p", { name: "q" }), submit: (a) => a.submit({ project: "p", input_toml: "x", target: "local", priority: 0 }),
  jobs: (a) => a.jobs(), jobEntries: (a) => a.jobEntries(), job: (a) => a.job("j"), result: (a) => a.result("j").catch(() => null), scriptResult: (a) => a.scriptResult("j").catch(() => null),
  qmmmResult: (a) => a.qmmmResult("j").catch(() => null), preparationResult: (a) => a.preparationResult("j").catch(() => null),
  periodicResult: (a) => a.periodicResult("j").catch(() => null), checkPeriodic: (a) => a.checkPeriodic({ input_toml: "x", script_files: {} }),
  jobCrystal: (a) => a.jobCrystal("j", "cif"), jobCurve: (a) => a.jobCurve("j", "bands"),
  jobSystem: (a) => a.jobSystem("j"), checkQmmm: (a) => a.checkQmmm({ system: standInSystem(null), setup: { schema_version: 1, system_hash: "sha256:x", quantum_atoms: [0], charge: 0, multiplicity: 1 } }),
  jobFiles: (a) => a.jobFiles("j"), jobFile: (a) => a.jobFile("j", "plots/scan.csv"), jobScript: (a) => a.jobScript("j"),
  scriptTemplates: (a) => a.scriptTemplates(), scaleFactors: (a) => a.scaleFactors("j"), irAnnotations: (a) => a.irAnnotations("j"), saveIrAnnotations: (a) => a.saveIrAnnotations("j", { peaks: [], base_updated_at: null }), uvVisAnnotations: (a) => a.uvVisAnnotations("j"), saveUvVisAnnotations: (a) => a.saveUvVisAnnotations("j", { bands: [], fwhm_ev: 0.3, shift_ev: 0, axis: "nm", base_updated_at: null }), cancel: (a) => a.cancel("j"),
  setPriority: (a) => a.setPriority("j", 1), move: (a) => a.move("j", { to: "top" }),
  reschedule: (a) => a.reschedule("j", null), rerun: (a) => a.rerun("j"), sets: (a) => a.sets("p"),
  tsFromScan: (a) => a.tsFromScan("j", { irc: true, priority: 0 }), reactionTable: (a) => a.reactionTable("s"),
  reactionAnnotations: (a) => a.reactionAnnotations("s"), saveReactionAnnotations: (a) => a.saveReactionAnnotations("s", { thermo: "rrho", standard_state: "1atm", wigner: false, unit: "kj" }),
  set: (a) => a.set("s"), setComparison: (a) => a.setComparison("s"), spectrumMatch: (a) => a.spectrumMatch("s", { factor: 1, fwhm: 10, peaks: [1748] }), cancelSet: (a) => a.cancelSet("s"), rescheduleSet: (a) => a.rescheduleSet("s", null),
  targets: (a) => a.targets(), patchTarget: (a) => a.patchTarget("local", {}), settings: (a) => a.settings(),
  patchSettings: (a) => a.patchSettings({}), setApprovalLimits: (a) => a.setApprovalLimits({ max_atoms: 50, max_jobs_per_submission: 20, targets_requiring_approval: [], scripts_from_cli: false }),
  approvals: (a) => a.approvals(), approve: (a) => a.approve("j"), approveSubmission: (a) => a.approveSubmission("s"), reject: (a) => a.reject("j"), setAgentScriptApproval: (a) => a.setAgentScriptApproval(true), setScriptJobs: (a) => a.setScriptJobs(false),
  rebuildIndex: (a) => a.rebuildIndex(), setEmailPassword: (a) => a.setEmailPassword("pw"),
  methods: (a) => a.methods(), prepareMolecule: (a) => a.prepareMolecule({ format: "smiles", text: "O" }),
  openEditorSession: (a) => a.openEditorSession({ structures: [] }),
  closeEditorSession: (a) => a.closeEditorSession("s"),
  startMode: (a) => a.startMode(), setStartMode: (a) => a.setStartMode("login"),
  lookupName: (a) => a.lookupName("water"),
  fetchPdbEntry: (a) => a.fetchPdbEntry("1L2Y"),
  basisSets: (a) => a.basisSets("def2"),
  checkBasis: (a) => a.checkBasis("def2-tzvp", ["C", "H"]),
  checkSmiles: (a) => a.checkSmiles("CCO"),
  checkUnvalidated: (a) => a.checkUnvalidated({ input_toml: CHECK_INPUT, files: {} }),
  depict: (a) => a.depict({ format: "smiles", text: "CCO", theme: "light" }),
  depictMolblock: (a) => a.depictMolblock({ format: "smiles", text: "CCO", theme: "light" }),
  projectArchive: (a) => a.projectArchive("p"),
  jobPaper: (a) => a.jobPaper("j"),
  setEquationOfState: (a) => a.setEquationOfState("s"),
  setElasticConstants: (a) => a.setElasticConstants("s"),
  setMagneticOrders: (a) => a.setMagneticOrders("s"),
  setPaper: (a) => a.setPaper("s"),
  createTarget: (a) => a.createTarget({ name: "ws", kind: "ssh", engine: "stub", max_concurrent: 1, cpus_per_job: null,
    gpu_devices: null, jobs_per_gpu: 1, run_windows: [], min_free_disk_mb: 1024, remote: null }),
  deleteTarget: (a) => a.deleteTarget("ws"), connectTarget: (a) => a.connectTarget("ws"),
  disconnectTarget: (a) => a.disconnectTarget("ws"), authPrompts: (a) => a.authPrompts(),
  answerPrompt: (a) => a.answerPrompt("p1", { responses: [] }), cancelPrompt: (a) => a.cancelPrompt("p1"),
  forgetHostKey: (a) => a.forgetHostKey("ws"),
  automationKey: (a) => a.automationKey("ws", { host: "robot.example.org", port: 22,
    source_addresses: ["203.0.113.*"], address_family: "any", regenerate: false }),
  installGuard: (a) => a.installGuard("ws"), checkAutomation: (a) => a.checkAutomation("ws"),
  buildImage: (a) => a.buildImage("ws", { image: null, variant: "auto" }), cancelImageBuild: (a) => a.cancelImageBuild("ws"),
  checkEnvironment: (a) => a.checkEnvironment("ws"), setupEnvironment: (a) => a.setupEnvironment("ws"),
  clusterSetups: (a) => a.clusterSetups(), startClusterSetup: (a) => a.startClusterSetup({ name: "c", host: "h", port: 22, username: "u", use_agent: true, use_ssh_config: true }),
  cancelClusterSetup: (a) => a.cancelClusterSetup("c"), connectClusterSetup: (a) => a.connectClusterSetup("c"),
  checkClusterSetup: (a) => a.checkClusterSetup("c"), proposeClusterSettings: (a) => a.proposeClusterSettings("c", {}),
  clusterTestScript: (a) => a.clusterTestScript("c", {}),
  submitClusterTest: (a) => a.submitClusterTest("c", { settings: {}, script_sha256: "0".repeat(64) }),
  acceptClusterSetup: (a) => a.acceptClusterSetup("c", {}),
  remoteJobScript: (a) => a.remoteJobScript("j"),
  jobNmr: (a) => a.jobNmr("j"), submitNmrReference: (a) => a.submitNmrReference("j"),
  jobNmrExport: (a) => a.jobNmrExport("j", "C", "csv"), jobNmrAnnotations: (a) => a.jobNmrAnnotations("j"),
  saveJobNmrAnnotations: (a) => a.saveJobNmrAnnotations("j", { reference: "auto", nucleus_view: "H", base_updated_at: null }),
  submitNmrSet: (a) => a.submitNmrSet({ project: "p", name: "n", input_toml: "x", conformer_search: true, target: "local", files: {}, after: [], priority: 0 }), setNmr: (a) => a.setNmr("s"),
  tsDetails: (a) => a.tsDetails("j"), modeFile: (a) => a.modeFile("j"), ircFile: (a) => a.ircFile("j", "csv"),
  scanDetails: (a) => a.scanDetails("j"), scanFile: (a) => a.scanFile("j"),
  submitReactionSet: (a) => a.submitReactionSet({ project: "p", name: "n", input_toml: "x", target: "local", files: {}, after: [], priority: 0 }),
  reactionSetFromJobs: (a) => a.reactionSetFromJobs({ project: "p", name: "n", members: [] }),
  setNmrAnnotations: (a) => a.setNmrAnnotations("s"), saveSetNmrAnnotations: (a) => a.saveSetNmrAnnotations("s", { reference: "auto" }),
};

function streaming(text: string, status = 200) {
  return new Response(new ReadableStream<Uint8Array>({ start(c) {
    c.enqueue(new TextEncoder().encode(text));
    c.close();
  } }), { status, headers: { "Content-Type": "text/event-stream" } });
}

describe("the service adapter", () => {
  it("serves the API from the folder the page was loaded from", () => {
    expect(pageBaseUrl("http://127.0.0.1:8765/#/jobs")).toBe("http://127.0.0.1:8765");
    expect(pageBaseUrl("https://ood.example/rnode/n1/8765/index.html#/jobs")).toBe("https://ood.example/rnode/n1/8765");
  });

  it("reads the session key the sign-in page stored, and nothing else", () => {
    expect(readSessionKey({ getItem: (k) => (k === "qcwSessionKey" ? KEY : null) })).toBe(KEY);
    expect(readSessionKey({ getItem: () => { throw new Error("blocked"); } })).toBeNull();
  });

  it("sends the session key in a header on every operation, and never in the URL", async () => {
    for (const [op, call] of Object.entries(CALLS) as [Operation, (a: WorkbenchApi) => Promise<unknown>][]) {
      const { api, seen } = answering(OPERATIONS[op].status, {});
      await call(api);
      expect(seen[0]!.headers.get("X-QCW-Session-Key"), op).toBe(KEY);
      expect(seen[0]!.url, op).not.toContain(KEY);
    }
  });

  it("asks for a single-use archive link with the session key, and returns it as an absolute address", async () => {
    const { api, seen } = answering(200, { url: "/api/v1/downloads/archive?token=abc", filename: "p.zip",
      expires_in_seconds: 60, files: 3, skipped: 0 });
    const link = await api.projectArchive("Thesis chapter 3");
    expect(seen[0]!.method).toBe("POST");
    expect(seen[0]!.url).toBe("http://127.0.0.1:8765/api/v1/projects/Thesis%20chapter%203/archive-link");
    expect(seen[0]!.headers.get("X-QCW-Session-Key")).toBe(KEY);
    expect(link).toEqual({ url: "http://127.0.0.1:8765/api/v1/downloads/archive?token=abc", filename: "p.zip",
      expires_in_seconds: 60, files: 3, skipped: 0 });
  });

  it("sends only the typed name to the lookup route, as the q parameter", async () => {
    const { api, seen } = answering(200, {});
    await api.lookupName("vinyl alcohol");
    expect(seen[0]!.url).toBe("http://127.0.0.1:8765/api/v1/lookup/name?q=vinyl%20alcohol");
  });

  it("hands the caller's abort signal to the request, as a real fetch does, so a superseded check is cancelled", async () => {
    const signals: AbortSignal[] = [];
    const fetchImpl = vi.fn(async (input: Request) => {
      signals.push(input.signal);
      if (input.signal.aborted) throw new DOMException("aborted", "AbortError");
      return new Response("{}", { status: 200, headers: { "Content-Type": "application/json" } });
    });
    const api = new HttpWorkbench({ baseUrl: "http://127.0.0.1:8765", fetch: fetchImpl as unknown as typeof fetch, sessionKey: () => KEY });
    const stop = new AbortController();
    stop.abort();
    await expect(api.checkSmiles("CCO", stop.signal)).rejects.toBeDefined();
    await expect(api.depict({ format: "smiles", text: "CCO", theme: "light" }, stop.signal)).rejects.toBeDefined();
    expect(signals.map((s) => s.aborted)).toEqual([true, true]);
  });

  it("sends no session key when this tab has none", async () => {
    const { api, seen } = answering(401, { detail: "no credential" }, null);
    await expect(api.projects()).rejects.toMatchObject({ status: 401 });
    expect(seen[0]!.headers.has("X-QCW-Session-Key")).toBe(false);
  });

  it("sends each job state filter as its own query parameter", async () => {
    const { api, seen } = answering(200, { items: [], total: 0, limit: 200, offset: 0 });
    await api.jobs({ project: "Thesis chapter 3", state: ["queued", "running"] });
    expect(seen[0]!.url).toBe("http://127.0.0.1:8765/api/v1/jobs?project=Thesis%20chapter%203&state=queued&state=running");
  });

  it("turns an error document into an ApiError with the service's own words", async () => {
    const { api } = answering(409, { detail: "job job-1 has no result (it is queued)" });
    await expect(api.result("job-1")).rejects.toEqual(new ApiError(409, "job job-1 has no result (it is queued)"));
  });

  it("sends the script and its input files with the submission as base64 text in script_files", async () => {
    const { api, seen } = answering(201, {});
    await api.submit({ project: "p", input_toml: '[script]\nfile = "run.py"\ninputs = ["guess.xyz"]\n', target: "local",
      priority: 0, script_files: { "run.py": "cHJpbnQoMSkK", "guess.xyz": "MQpIIDAgMCAwCg==" } });
    const body = JSON.parse(await seen[0]!.text()) as { script_files: Record<string, string> };
    expect(body.script_files).toEqual({ "run.py": "cHJpbnQoMSkK", "guess.xyz": "MQpIIDAgMCAwCg==" });
  });

  it("asks for a script job's file with each folder of its path kept as a slash, and returns its bytes", async () => {
    const seen: Request[] = [];
    const fetchImpl = vi.fn(async (input: Request) => {
      seen.push(input);
      return new Response("1,0.96\n", { status: 200, headers: { "Content-Type": "application/octet-stream" } });
    });
    const api = new HttpWorkbench({ baseUrl: "http://127.0.0.1:8765", fetch: fetchImpl as unknown as typeof fetch, sessionKey: () => KEY });
    const blob = await api.jobFile("job-1", "plots/scan 1.csv");
    expect(seen[0]!.url).toBe("http://127.0.0.1:8765/api/v1/jobs/job-1/files/plots/scan%201.csv");
    expect(seen[0]!.headers.get("X-QCW-Session-Key")).toBe(KEY);
    expect(await blob.text()).toBe("1,0.96\n");
  });

  it("reads a script result only through scriptResult and a calculation result only through result", async () => {
    const script = answering(200, { kind: "script", job_id: "job-1" });
    await expect(script.api.result("job-1")).rejects.toMatchObject({ status: 409,
      detail: "job job-1 ran a script, so its result is a script result" });
    expect(await script.api.scriptResult("job-1")).toEqual({ kind: "script", job_id: "job-1" });
    const calculation = answering(200, { kind: "calculation", job_id: "job-2" });
    await expect(calculation.api.scriptResult("job-2")).rejects.toMatchObject({ status: 409 });
    expect(await calculation.api.result("job-2")).toEqual({ kind: "calculation", job_id: "job-2" });
  });

  it("asks for a page of jobs and a page of sets with limit and offset", async () => {
    const jobs = answering(200, { items: [], total: 0, limit: 200, offset: 200 });
    await jobs.api.jobs({ limit: 200, offset: 200 });
    expect(jobs.seen[0]!.url).toBe("http://127.0.0.1:8765/api/v1/jobs?limit=200&offset=200");
    const sets = answering(200, { items: [], total: 0, limit: 50, offset: 50 });
    await sets.api.sets("p", { limit: 50, offset: 50 });
    expect(sets.seen[0]!.url).toBe("http://127.0.0.1:8765/api/v1/sets?project=p&limit=50&offset=50");
  });

  it("says in plain words that the disk is full when the service answers 507", async () => {
    const { api } = answering(507, { detail: "No space left on device: /home/r/.qcw/jobs.db" });
    await expect(api.patchSettings({})).rejects.toMatchObject({ status: 507,
      detail: "The disk is full, so the service could not save this. Free some space and try again." });
  });

  it.each([
    ["not_ready", "The service is not ready yet: it is starting, or it is rebuilding its job index after an " +
      "unclean stop. Wait a moment and try again; a large number of jobs can take a minute or more."],
    ["settings_unusable", "The service cannot use its settings file (settings.json). Correct or remove the " +
      "file, then try again."],
    ["keyring_unavailable", "The system keyring cannot store or read the email password. Unlock or set up " +
      "the keyring, then try again."],
    ["engine_unavailable", "The engine for this target cannot be reached. Check that Docker is running and " +
      "the engine image is built, then try again."],
    ["editor_sessions_full", "The service already holds 32 editor sessions that were used in the last 30 " +
      "minutes. Close an editor window, or try again later."],
  ])("says in plain words what a 503 with reason %s means", async (reason, message) => {
    const { api } = answering(503, { detail: "the service said something technical", reason });
    await expect(api.projects()).rejects.toMatchObject({ status: 503, reason, detail: message });
  });

  it("says that the disk is full for a 507 with reason storage_full", async () => {
    const { api } = answering(507, { detail: "No space left on device", reason: "storage_full" });
    await expect(api.patchSettings({})).rejects.toMatchObject({ status: 507, reason: "storage_full",
      detail: "The disk is full, so the service could not save this. Free some space and try again." });
  });

  it("keeps the service's own message for a 503 without a reason", async () => {
    const { api } = answering(503, { detail: "service not ready" });
    await expect(api.projects()).rejects.toMatchObject({ status: 503, reason: null, detail: "service not ready" });
  });

  it("passes on the service's own message when it answers 500", async () => {
    const { api } = answering(500, { detail: "the index file jobs.db is damaged" });
    await expect(api.jobs()).rejects.toEqual(new ApiError(500, "the index file jobs.db is damaged"));
  });

  it("joins FastAPI's request validation errors into one sentence", async () => {
    const { api } = answering(422, { detail: [{ loc: ["body", "priority"], msg: "Input should be a valid integer" }] });
    await expect(api.setPriority("job-1", 1)).rejects.toMatchObject({ status: 422,
      detail: "priority: Input should be a valid integer" });
  });

  it("reports a service that does not answer as unreachable", async () => {
    const api = new HttpWorkbench({ baseUrl: "http://127.0.0.1:8765", sessionKey: () => KEY,
      fetch: (async () => { throw new TypeError("Failed to fetch"); }) as unknown as typeof fetch });
    await expect(api.health()).rejects.toBeInstanceOf(ServiceUnreachable);
  });
});

describe("the live event stream", () => {
  it("reads job and resync messages with the session key, then reopens with the last event ID", async () => {
    const requests: { url: string; headers: Record<string, string> }[] = [];
    const fetchImpl = vi.fn(async (url: string, init: RequestInit) => {
      requests.push({ url, headers: init.headers as Record<string, string> });
      return requests.length === 1
        ? streaming('id: e1:4\nevent: job\ndata: {"job_id":"job-1"}\n\n: keep-alive\n\nevent: resync\ndata: {}\n\n')
        : new Promise<Response>(() => {}); // the second stream stays open
    });
    const api = new HttpWorkbench({ baseUrl: "http://127.0.0.1:8765", sessionKey: () => KEY, retryMs: 1,
      fetch: fetchImpl as unknown as typeof fetch });
    const events: LiveEvent[] = [];
    const stop = api.subscribe((e) => events.push(e));
    await vi.waitFor(() => expect(requests).toHaveLength(2));
    stop();
    expect(events).toEqual([{ kind: "link", state: "open" }, { kind: "heard" },
      { kind: "job", id: "e1:4", job: { job_id: "job-1" } },
      { kind: "resync" }, { kind: "link", state: "retrying" }]);
    expect(requests[0]).toEqual({ url: "http://127.0.0.1:8765/api/v1/events",
      headers: { Accept: "text/event-stream", "X-QCW-Session-Key": KEY } });
    expect(requests[1]!.headers["Last-Event-ID"]).toBe("e1:4");
  });

  it("reads a target message as a target event and resumes from its event ID", async () => {
    const requests: Record<string, string>[] = [];
    const fetchImpl = vi.fn(async (_url: string, init: RequestInit) => {
      requests.push(init.headers as Record<string, string>);
      return requests.length === 1
        ? streaming('id: e1:7\nevent: target\ndata: {"name":"stub","checking":false}\n\n')
        : new Promise<Response>(() => {});
    });
    const api = new HttpWorkbench({ baseUrl: "http://127.0.0.1:8765", sessionKey: () => KEY, retryMs: 1,
      fetch: fetchImpl as unknown as typeof fetch });
    const events: LiveEvent[] = [];
    const stop = api.subscribe((e) => events.push(e));
    await vi.waitFor(() => expect(requests).toHaveLength(2));
    stop();
    expect(events.filter((e) => e.kind === "target")).toEqual([
      { kind: "target", id: "e1:7", target: { name: "stub", checking: false } }]);
    expect(requests[1]!["Last-Event-ID"]).toBe("e1:7");
  });

  it("reads a progress message as a progress event for its job and resumes from its event ID", async () => {
    const requests: Record<string, string>[] = [];
    const fetchImpl = vi.fn(async (_url: string, init: RequestInit) => {
      requests.push(init.headers as Record<string, string>);
      return requests.length === 1
        ? streaming('id: e1:9\nevent: progress\ndata: {"job_id":"job-1","progress":{"stage":"hessian"}}\n\n')
        : new Promise<Response>(() => {});
    });
    const api = new HttpWorkbench({ baseUrl: "http://127.0.0.1:8765", sessionKey: () => KEY, retryMs: 1,
      fetch: fetchImpl as unknown as typeof fetch });
    const events: LiveEvent[] = [];
    const stop = api.subscribe((e) => events.push(e));
    await vi.waitFor(() => expect(requests).toHaveLength(2));
    stop();
    expect(events.filter((e) => e.kind === "progress")).toEqual([
      { kind: "progress", id: "e1:9", jobId: "job-1", progress: { stage: "hessian" } }]);
    expect(requests[1]!["Last-Event-ID"]).toBe("e1:9");
  });

  it("counts a keep-alive comment as hearing from the service", async () => {
    const api = new HttpWorkbench({ baseUrl: "http://127.0.0.1:8765", sessionKey: () => KEY, retryMs: 60_000,
      fetch: (async () => streaming(": keep-alive\n\n")) as unknown as typeof fetch });
    const events: LiveEvent[] = [];
    const stop = api.subscribe((e) => events.push(e));
    await vi.waitFor(() => expect(events).toContainEqual({ kind: "heard" }));
    stop();
    expect(events.filter((e) => e.kind === "job")).toEqual([]);
  });

  it("reopens a stream that stays silent past the idle limit, with the last event ID", async () => {
    const requests: Record<string, string>[] = [];
    const fetchImpl = vi.fn(async (_url: string, init: RequestInit) => {
      requests.push(init.headers as Record<string, string>);
      const first = requests.length === 1;
      const body = new ReadableStream<Uint8Array>({ start(c) {
        if (first) c.enqueue(new TextEncoder().encode('id: e1:7\nevent: job\ndata: {"job_id":"j"}\n\n'));
        init.signal!.addEventListener("abort", () => c.error(new DOMException("aborted", "AbortError")));
      } });
      return new Response(body, { status: 200 });
    });
    const api = new HttpWorkbench({ baseUrl: "http://127.0.0.1:8765", sessionKey: () => KEY, retryMs: 1,
      idleMs: 30, fetch: fetchImpl as unknown as typeof fetch });
    const stop = api.subscribe(() => {});
    await vi.waitFor(() => expect(requests.length).toBeGreaterThanOrEqual(2));
    stop();
    expect(requests[1]!["Last-Event-ID"]).toBe("e1:7");
  });

  it("reports a signed-out tab without a request when it has no session key", async () => {
    const fetchImpl = vi.fn();
    const api = new HttpWorkbench({ baseUrl: "http://127.0.0.1:8765", sessionKey: () => null, retryMs: 60_000,
      fetch: fetchImpl as unknown as typeof fetch });
    const events: LiveEvent[] = [];
    const stop = api.subscribe((e) => events.push(e));
    await vi.waitFor(() => expect(events).toEqual([{ kind: "link", state: "signed-out" }]));
    stop();
    expect(fetchImpl).not.toHaveBeenCalled();
  });

  it("reports a signed-out tab when the service refuses the stream with 401", async () => {
    const api = new HttpWorkbench({ baseUrl: "http://127.0.0.1:8765", sessionKey: () => KEY, retryMs: 60_000,
      fetch: (async () => new Response('{"detail":"no"}', { status: 401 })) as unknown as typeof fetch });
    const events: LiveEvent[] = [];
    const stop = api.subscribe((e) => events.push(e));
    await vi.waitFor(() => expect(events).toEqual([{ kind: "link", state: "signed-out" }]));
    stop();
  });
});
