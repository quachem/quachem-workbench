// @vitest-environment node
// The mock API must answer exactly as the service's published contract says, so the interface
// built against the mock works against the service. Every response, and every live event, is
// validated against docs/api/openapi.json.
import { readFileSync } from "node:fs";
import { fileURLToPath } from "node:url";
import { Ajv2020 } from "ajv/dist/2020.js";
import addFormats from "ajv-formats";
import { beforeAll, describe, expect, it } from "vitest";
import { MockWorkbench, remoteSettings, slurmSettings } from "./mock/mockApi";
import { NOT_USED, OPERATIONS, type LiveEvent, type Operation } from "./port";
import { REQUIRED_SCHEMAS } from "./types";
import { standInSystem } from "./mock/protein";

const CHECK_INPUT = `[calculation]
task = "opt-freq"
[[molecule]]
name = "w"
smiles = "O"
`;

const OPENAPI_PATH = fileURLToPath(new URL("../../../../docs/api/openapi.json", import.meta.url));
const document = JSON.parse(readFileSync(OPENAPI_PATH, "utf8")) as {
  paths: Record<string, Record<string, { responses: Record<string, {
    content?: Record<string, { schema: object }> }>; security?: Record<string, string[]>[];
    parameters?: { name: string; in: string }[] }>>;
  components: { schemas: Record<string, object> };
};

const ajv = new Ajv2020({ strict: false, allErrors: true });
addFormats.default(ajv);
ajv.addSchema(document as object, "openapi.json");

/** The schema of an operation's success response; null for a response without a body, and "binary" for a
 *  file's bytes (application/octet-stream), and "text" for a file the interface reads as text. */
function responseSchema(op: Operation): object | null | "binary" | "text" {
  const { method, path, status } = OPERATIONS[op];
  const response = document.paths[path]?.[method]?.responses[String(status)];
  if (!response) throw new Error(`docs/api/openapi.json has no ${status} response for ${method} ${path}`);
  if (!response.content) return null;
  if (op === "jobCrystal" || op === "jobCurve" || op === "setEquationOfState" || op === "setElasticConstants" || op === "setMagneticOrders") return "text";
  if (response.content["application/octet-stream"] && !response.content["application/json"]) return "binary";
  if (response.content["text/csv"] && !response.content["application/json"]) return "binary";
  const schema = response.content["application/json"]?.schema;
  if (!schema) throw new Error(`the ${status} response of ${method} ${path} is not JSON`);
  return schema;
}

/** Point a schema taken out of the document at the document's own components. */
function rebase(schema: object): object {
  return JSON.parse(JSON.stringify(schema).replaceAll('"#/components/', '"openapi.json#/components/'));
}

function expectValid(schema: object | null | "binary" | "text", value: unknown, label: string): void {
  if (schema === "text") {
    expect(typeof value, `${label} answers with text`).toBe("string");
    return;
  }
  if (schema === "binary") {
    expect(value, `${label} answers with the file's bytes`).toBeInstanceOf(Blob);
    return;
  }
  if (schema === null) {
    expect(value, `${label} answers without a body`).toBeUndefined();
    return;
  }
  const validate = ajv.compile(rebase(schema));
  const ok = validate(value);
  expect(ok, `${label}: ${ajv.errorsText(validate.errors)}`).toBe(true);
}

describe("the published contract", () => {
  it("defines every schema the interface relies on", () => {
    const missing = REQUIRED_SCHEMAS.filter((name) => !(name in document.components.schemas));
    expect(missing).toEqual([]);
  });

  it("has a route for every operation the interface calls", () => {
    for (const op of Object.keys(OPERATIONS) as Operation[]) {
      expect(() => responseSchema(op), op).not.toThrow();
    }
  });

  it("declares the session-key header on every operation a browser session can call", () => {
    // http.ts adds X-QCW-Session-Key to every request; the contract must expect it wherever a
    // browser session is accepted.
    const missing = Object.entries(document.paths).flatMap(([path, methods]) =>
      Object.entries(methods).filter(([, op]) => (op.security ?? []).some((s) => "browserSession" in s) &&
        !(op.parameters ?? []).some((p) => p.in === "header" && p.name === "X-QCW-Session-Key"))
        .map(([m]) => `${m} ${path}`));
    expect(missing).toEqual([]);
  });

  it("has no operation the interface neither calls nor explains", () => {
    const called = new Set(Object.values(OPERATIONS).map((o) => `${o.method} ${o.path}`));
    const unexplained = Object.entries(document.paths).flatMap(([path, methods]) =>
      Object.keys(methods).map((m) => `${m} ${path}`))
      .filter((key) => !called.has(key) && !(key in NOT_USED));
    expect(unexplained).toEqual([]);
  });
});

/** A fresh demonstration service with one finished QM/MM job or protein preparation, and the job's ID. */
async function finishedProteinJob(kind: "qmmm" | "prepare"): Promise<[MockWorkbench, string]> {
  const own = { t: Date.parse("2026-11-24T09:00:00Z"), now() { return this.t; } };
  const fresh = new MockWorkbench({ clock: own });
  const setup = { schema_version: 1, system_hash: `sha256:${"0".repeat(64)}`, quantum_atoms: [2, 3, 4, 5], charge: 0, multiplicity: 1 };
  const out = await fresh.submit(kind === "qmmm"
    ? { project: "prj-thesis", input_toml: '[qmmm]\nsetup = "a.qmmm.json"\nsystem = "s.system.json"\n',
      script_files: { "a.qmmm.json": btoa(JSON.stringify(setup)), "s.system.json": btoa(JSON.stringify(standInSystem(null))) },
      target: "stub", priority: 0 }
    : { project: "prj-thesis", input_toml: '[prepare]\nstructure = "p.pdb"\n', script_files: { "p.pdb": btoa("END\n") },
      target: "stub", priority: 0 });
  for (const seconds of [5, 600]) {
    own.t += seconds * 1000;
    fresh.tick();
  }
  return [fresh, out.jobs[0]!.job_id];
}

const PERIODIC_INPUT = { input_toml: '[periodic]\ntask = "relax-cell"\nbands = true\n\n[periodic.band_gap]\nmethod = "hse06"\n\n' +
  '[[crystal]]\nname = "silicon"\nfile = "crystal-1.cif"\n', script_files: { "crystal-1.cif": btoa("data_si\n") } };

/** A fresh demonstration service with one finished periodic job, and the job's ID. */
async function finishedPeriodicJob(): Promise<[MockWorkbench, string]> {
  const own = { t: Date.parse("2026-11-24T09:00:00Z"), now() { return this.t; } };
  const fresh = new MockWorkbench({ clock: own });
  const out = await fresh.submit({ project: "prj-thesis", ...PERIODIC_INPUT, target: "local", priority: 0 });
  // The demonstration target runs one job at a time, so its own jobs finish first.
  for (const seconds of Array.from({ length: 24 }, () => 600)) {
    own.t += seconds * 1000;
    fresh.tick();
  }
  return [fresh, out.jobs[0]!.job_id];
}

/** A fresh demonstration service with a finished set of silicon that the table makes, and the set's ID. */
async function finishedSeries(table: string): Promise<[MockWorkbench, string]> {
  const own = { t: Date.parse("2026-11-24T09:00:00Z"), now() { return this.t; } };
  const fresh = new MockWorkbench({ clock: own });
  const out = await fresh.submit({ project: "prj-thesis", target: "local", priority: 0, script_files: PERIODIC_INPUT.script_files,
    input_toml: '[periodic]\n\n' + table + '\n[[crystal]]\nname = "silicon"\nfile = "crystal-1.cif"\n' });
  for (let i = 0; i < 60; i++) {
    own.t += 600_000;
    fresh.tick();
  }
  return [fresh, out.set_id!];
}

const finishedEquationOfState = () => finishedSeries("[equation_of_state]\npoints = 5\n");
const finishedElasticConstants = () => finishedSeries("[elastic_constants]\n");
const finishedMagneticOrders = () => finishedSeries(
  '[magnetism]\nmoments = { Si = 1 }\ncompare_orders = true\n\n[[magnetism.pattern]]\nname = "up and down"\natom_moments = [1, -1]\n');

describe("the mock API answers as the contract says", () => {
  const clock = { t: Date.parse("2026-11-24T09:00:00Z"), now() { return this.t; } };
  const api = new MockWorkbench({ clock });
  const events: LiveEvent[] = [];
  api.subscribe((e) => events.push(e));
  const calls: Record<Operation, () => Promise<unknown>> = {
    health: () => api.health(),
    service: () => api.service(),
    projects: () => api.projects(),
    createProject: () => api.createProject({ name: "Contract check" }),
    registerProject: () => api.registerProject({ path: "~/elsewhere/old-project" }),
    methods: () => api.methods(),
    prepareMolecule: () => api.prepareMolecule({ format: "smiles", text: "CC=O", name: "acetaldehyde" }),
    openEditorSession: () => api.openEditorSession({ structures: [] }),
    closeEditorSession: () => api.closeEditorSession("editor-session-1"),
    lookupName: () => api.lookupName("acetaldehyde"),
    fetchPdbEntry: () => api.fetchPdbEntry("1L2Y"),
    basisSets: () => api.basisSets("def2"),
    checkBasis: () => api.checkBasis("def2-tzvp", ["C", "H"]),
    checkSmiles: () => api.checkSmiles("CCO"),
    checkUnvalidated: () => api.checkUnvalidated({ input_toml: CHECK_INPUT, files: {} }),
    depict: () => api.depict({ format: "smiles", text: "CCO", theme: "light" }),
    depictMolblock: () => api.depictMolblock({ format: "smiles", text: "CCO", theme: "light" }),
    startMode: () => api.startMode(),
    setStartMode: () => api.setStartMode("login"),
    projectArchive: () => api.projectArchive("prj-thesis"),
    jobPaper: () => api.jobPaper("job-water"),
    setEquationOfState: async () => { const [m, id] = await finishedEquationOfState(); return m.setEquationOfState(id); },
    setElasticConstants: async () => { const [m, id] = await finishedElasticConstants(); return m.setElasticConstants(id); },
    setMagneticOrders: async () => { const [m, id] = await finishedMagneticOrders(); return m.setMagneticOrders(id); },
    setPaper: () => api.setPaper("set-c2h4o"),
    project: () => api.project("prj-thesis"),
    renameProject: () => api.renameProject("prj-teaching", { name: "Teaching, renamed" }),
    submit: () => api.submit({ project: "prj-thesis", input_toml:
      '[calculation]\ntask = "opt-freq"\n\n[[molecule]]\nname = "water"\nsmiles = "O"\n',
      files: {}, target: "local", device: null, not_before: null, after: [], priority: 0,
      set_name: null }),
    jobs: () => api.jobs(),
    jobEntries: () => api.jobEntries(),
    job: () => api.job("job-water"),
    result: () => api.result("job-water"),
    scriptResult: () => api.scriptResult("job-script-scan"),
    qmmmResult: async () => { const [m, id] = await finishedProteinJob("qmmm"); return m.qmmmResult(id); },
    preparationResult: async () => { const [m, id] = await finishedProteinJob("prepare"); return m.preparationResult(id); },
    jobSystem: async () => { const [m, id] = await finishedProteinJob("prepare"); return m.jobSystem(id); },
    checkQmmm: () => api.checkQmmm({ system: standInSystem(null), setup: { schema_version: 1, system_hash: `sha256:${"0".repeat(64)}`,
      quantum_atoms: [2, 3, 4, 5], charge: 0, multiplicity: 1, movable_atoms: null }, movable_radius_angstrom: null }),
    periodicResult: async () => { const [m, id] = await finishedPeriodicJob(); return m.periodicResult(id); },
    checkPeriodic: () => api.checkPeriodic(PERIODIC_INPUT),
    jobCrystal: async () => { const [m, id] = await finishedPeriodicJob(); return m.jobCrystal(id, "cif"); },
    jobCurve: async () => { const [m, id] = await finishedPeriodicJob(); return m.jobCurve(id, "bands"); },
    jobFiles: () => api.jobFiles("job-script-scan"),
    jobFile: () => api.jobFile("job-script-scan", "notes/summary.txt"),
    jobScript: () => api.jobScript("job-script-scan"),
    scriptTemplates: () => api.scriptTemplates(),
    scaleFactors: () => api.scaleFactors("job-water"),
    irAnnotations: () => api.irAnnotations("job-water"),
    saveIrAnnotations: () => api.saveIrAnnotations("job-water", { peaks: [{ wavenumber: 1715, label: "C=O", intensity: "s" }],
      trace: null, scale_factor: 0.9688, fwhm: 10, base_updated_at: null }),
    uvVisAnnotations: () => api.uvVisAnnotations("job-water"),
    saveUvVisAnnotations: () => api.saveUvVisAnnotations("job-water", { bands: [{ wavelength_nm: 254, epsilon: 12000,
      label: "benzenoid" }], trace: null, fwhm_ev: 0.3, shift_ev: 0, axis: "nm", base_updated_at: null }),
    cancel: () => api.cancel("job-running"),
    setPriority: () => api.setPriority("job-after-tonight", 5),
    move: () => api.move("job-after-tonight", { to: "top" }),
    reschedule: () => api.reschedule("job-after-tonight", "2026-11-25T03:00:00Z"),
    rerun: () => api.rerun("job-water"),
    tsFromScan: () => api.tsFromScan("job-hcn-scan", { irc: true, priority: 0 }),
    tsDetails: () => api.tsDetails("job-hcn-ts"),
    modeFile: () => api.modeFile("job-hcn-ts"),
    ircFile: () => api.ircFile("job-hcn-ts", "csv"),
    scanDetails: () => api.scanDetails("job-hcn-scan"),
    scanFile: () => api.scanFile("job-hcn-scan"),
    submitReactionSet: () => api.submitReactionSet({ project: "prj-thesis", name: "isomerisation", target: "stub", input_toml:
      '[calculation]\nmethod = "hf"\n\n[[molecule]]\nname = "a"\nsmiles = "C#N"\nrole = "reactant"\n\n[[molecule]]\nname = "guess"\nxyz = "1\\n\\nH 0 0 0"\nrole = "ts"\n',
      files: {}, after: [], priority: 0, not_before: null }),
    reactionSetFromJobs: () => api.reactionSetFromJobs({ project: "prj-thesis", name: "again", members: [
      { job_id: "job-hcn", role: "reactant", count: 1 }, { job_id: "job-hcn-ts", role: "ts", count: 1 }, { job_id: "job-hnc", role: "product", count: 1 }] }),
    reactionTable: () => api.reactionTable("set-hcn"),
    reactionAnnotations: () => api.reactionAnnotations("set-hcn"),
    saveReactionAnnotations: () => api.saveReactionAnnotations("set-hcn", { thermo: "qrrho", standard_state: "1atm", wigner: false, unit: "kj" }),
    sets: () => api.sets("prj-thesis"),
    set: () => api.set("set-c2h4o"),
    setComparison: () => api.setComparison("set-c2h4o"),
    jobNmr: () => api.jobNmr("job-butanone-nmr"),
    submitNmrReference: () => api.submitNmrReference("job-butanone-nmr"),
    jobNmrExport: () => api.jobNmrExport("job-butanone-nmr", "C", "csv"),
    jobNmrAnnotations: () => api.jobNmrAnnotations("job-butanone-nmr"),
    saveJobNmrAnnotations: () => api.saveJobNmrAnnotations("job-butanone-nmr", { measured: { H: [], C: [{ value_ppm: 209.3, atoms: [], label: "" }] },
      merges: [], splits: [], reference: "auto", nucleus_view: "C", base_updated_at: null }),
    submitNmrSet: () => api.submitNmrSet({ project: "Thesis chapter 3", name: "acetone",
      input_toml: '[calculation]\ntask = "opt"\n[calculation.nmr]\n[[molecule]]\nname = "acetone"\nsmiles = "CC(C)=O"\n',
      conformer_search: false, target: "local", files: {}, after: [], priority: 0 }),
    setNmr: () => api.setNmr("set-menthol-nmr"),
    setNmrAnnotations: () => api.setNmrAnnotations("set-menthol-nmr"),
    saveSetNmrAnnotations: () => api.saveSetNmrAnnotations("set-menthol-nmr", { measured: { H: [], C: [{ value_ppm: 71.5, atoms: [], label: "" }] }, reference: "auto" }),
    spectrumMatch: () => api.spectrumMatch("set-c2h4o", { factor: 1, fwhm: 10, peaks: [1748] }),
    cancelSet: () => api.cancelSet("set-c2h4o"),
    rescheduleSet: () => api.rescheduleSet("set-c2h4o", null),
    targets: () => api.targets(),
    patchTarget: () => api.patchTarget("local", { run_windows: ["mon-fri 20:00-07:00"] }),
    createTarget: () => api.createTarget({ name: "ws", kind: "ssh", engine: "stub", max_concurrent: 1,
      cpus_per_job: null, gpu_devices: null, jobs_per_gpu: 1, run_windows: [], min_free_disk_mb: 1024,
      remote: remoteSettings("ws.example.org", "alex", null) }),
    deleteTarget: async () => {
      await api.createTarget({ name: "spare", kind: "ssh", engine: "stub", max_concurrent: 1,
        cpus_per_job: null, gpu_devices: null, jobs_per_gpu: 1, run_windows: [], min_free_disk_mb: 1024,
        remote: remoteSettings("spare.example.org", "alex", null) });
      return api.deleteTarget("spare");
    },
    connectTarget: () => api.connectTarget("hpc"),
    authPrompts: () => api.authPrompts(),
    answerPrompt: async () => {
      await api.connectTarget("hpc");
      const [prompt] = await api.authPrompts();
      return api.answerPrompt(prompt!.prompt_id, { accept_host_key: true });
    },
    cancelPrompt: async () => {
      await api.connectTarget("hpc");
      const [prompt] = await api.authPrompts();
      return api.cancelPrompt(prompt!.prompt_id);
    },
    disconnectTarget: () => api.disconnectTarget("hpc"),
    forgetHostKey: () => api.forgetHostKey("hpc"),
    automationKey: () => api.automationKey("hpc", { host: "robot.example.org", port: 22,
      username: null, source_addresses: ["203.0.113.*"], address_family: "ipv4", regenerate: false }),
    installGuard: async () => {
      await api.connectTarget("hpc");
      for (const answer of [{ accept_host_key: true }, { responses: ["demo"] }, { responses: ["1"] }]) {
        const [prompt] = await api.authPrompts();
        if (prompt) await api.answerPrompt(prompt.prompt_id, answer);
      }
      return api.installGuard("hpc");
    },
    checkAutomation: () => api.checkAutomation("hpc"),
    buildImage: async () => {
      await api.createTarget({ name: "cluster-real", kind: "slurm", engine: "real", max_concurrent: 2,
        cpus_per_job: 8, gpu_devices: null, jobs_per_gpu: 1, run_windows: [], min_free_disk_mb: 1024,
        remote: remoteSettings("cluster.example.org", "alex", slurmSettings()) });
      return api.buildImage("cluster-real", { image: null, variant: "auto" });
    },
    cancelImageBuild: () => api.cancelImageBuild("cluster-real"),
    checkEnvironment: async () => {
      await api.connectTarget("cluster-real");
      for (const answer of [{ accept_host_key: true }, { responses: ["demo"] }, { responses: ["1"] }]) {
        const [prompt] = await api.authPrompts();
        if (prompt) await api.answerPrompt(prompt.prompt_id, answer);
      }
      return api.checkEnvironment("cluster-real");
    },
    setupEnvironment: () => api.setupEnvironment("cluster-real"),
    clusterSetups: () => api.clusterSetups(),
    startClusterSetup: () => api.startClusterSetup({ name: "new", host: "new.example.org", port: 22, username: "alex", use_agent: true, use_ssh_config: true }),
    connectClusterSetup: async () => {
      const out = await api.connectClusterSetup("new");
      for (const answer of [{ accept_host_key: true }, { responses: ["demo"] }, { responses: ["1"] }]) {
        const prompt = (await api.authPrompts()).find((p) => p.target === "new");
        if (prompt) await api.answerPrompt(prompt.prompt_id, answer);
      }
      return out;
    },
    checkClusterSetup: () => api.checkClusterSetup("new"),
    proposeClusterSettings: () => api.proposeClusterSettings("new", { partition: "gpu" }),
    clusterTestScript: () => api.clusterTestScript("new", { account: "def-lee" }),
    submitClusterTest: async () => {
      const { sha256 } = await api.clusterTestScript("new", { account: "def-lee" });
      return api.submitClusterTest("new", { settings: { account: "def-lee" }, script_sha256: sha256 });
    },
    acceptClusterSetup: () => api.acceptClusterSetup("new", { account: "def-lee" }),
    cancelClusterSetup: async () => {
      await api.startClusterSetup({ name: "spare-cluster", host: "spare.example.org", port: 22, username: "alex", use_agent: true, use_ssh_config: true });
      return api.cancelClusterSetup("spare-cluster");
    },
    remoteJobScript: async () => {
      const out = await api.submit({ project: "prj-thesis", input_toml:
        '[calculation]\ntask = "single-point"\n\n[[molecule]]\nname = "water"\nsmiles = "O"\n',
        files: {}, target: "hpc", device: null, not_before: null, after: [], priority: 0, set_name: null });
      return api.remoteJobScript(out.jobs[0]!.job_id);
    },
    settings: () => api.settings(),
    patchSettings: () => api.patchSettings({ engine_image: "qcw-engine:0.1.0" }),
    setApprovalLimits: () => api.setApprovalLimits({ max_jobs_per_submission: 10, max_atoms: 80,
      targets_requiring_approval: [], scripts_from_cli: false }),
    approvals: () => api.approvals(),
    setAgentScriptApproval: () => api.setAgentScriptApproval(true),
    setScriptJobs: () => api.setScriptJobs(false),
    approve: () => api.approve("job-awaiting"),
    approveSubmission: () => api.approveSubmission(
      api.submitFromCommandLine("claude-code", [{ name: "big pair a", atoms: 90 }, { name: "big pair b", atoms: 90 }]).jobs[0]!.submission_id!),
    reject: async () => {
      const held = api.submitFromCommandLine("claude-code", [{ name: "big", atoms: 90 }]);
      return api.reject(held.jobs[0]!.job_id);
    },
    rebuildIndex: () => api.rebuildIndex(),
    setEmailPassword: async () => {
      await api.patchSettings({ notifications: { desktop: true, kinds: ["job_failed"],
        email: { smtp_host: "smtp.example.org", smtp_port: 587, security: "starttls",
          username: "researcher", from_address: "qcw@example.org",
          to_address: "researcher@example.org", include_names: false } } });
      return api.setEmailPassword("app-password");
    },
  };

  beforeAll(() => {
    expect(document.components.schemas.JobOut).toBeDefined();
  });

  for (const op of Object.keys(OPERATIONS) as Operation[]) {
    it(`${op} returns a ${OPERATIONS[op].method.toUpperCase()} ${OPERATIONS[op].path} response`, async () => {
      const answer = await calls[op]();
      if (op === "jobNmrExport") {
        // A text file: the contract declares it as text/csv or chemical/x-jcamp-dx.
        expect(answer as string).toContain("group,atoms,element,count,shielding_ppm,shift_ppm");
        return;
      }
      if (op === "depict") {
        // The image answer is not JSON: the contract declares it as image/svg+xml.
        expect((answer as Blob).type).toBe("image/svg+xml");
        return;
      }
      expectValid(responseSchema(op), answer, op);
    });
  }

  it("returns every stored demonstration result in the contract's shape", async () => {
    for (const id of ["job-water", "job-acetaldehyde", "job-vinyl-alcohol", "job-oxirane",
      "job-not-minimum", "job-scf-failed", "job-uvvis-step-failed"]) {
      expectValid(responseSchema("result"), await api.result(id), id);
    }
  });

  it("returns a submitted script job, and its stand-in result once it has finished, in the contract's shape", async () => {
    const own = { t: clock.t, now() { return this.t; } };
    const fresh = new MockWorkbench({ clock: own });
    expectValid(responseSchema("job"), await fresh.job("job-script-running"), "running script job");
    const out = await fresh.submit({ project: "prj-teaching", input_toml: '[script]\nfile = "run.py"\n',
      script_files: { "run.py": btoa("print(1)\n") }, target: "stub", priority: 0 });
    expectValid(responseSchema("submit"), out, "script submission");
    for (const seconds of [5, 600]) {
      own.t += seconds * 1000;
      fresh.tick();
    }
    expectValid(responseSchema("scriptResult"), await fresh.scriptResult(out.jobs[0]!.job_id), "stand-in script result");
  });

  it("sends live job events whose data is a JobOut", () => {
    clock.t += 10 * 60_000;
    api.tick();
    const jobs = events.filter((e) => e.kind === "job");
    expect(jobs.length).toBeGreaterThan(0);
    // JobMessage: the data line of an "event: job" message holds a JobOut.
    for (const e of jobs) {
      expectValid({ $ref: "#/components/schemas/JobMessage" }, { event: "job", id: e.id, data: e.job }, e.id);
    }
  });

  it("sends live progress events whose data is a job ID and a ProgressOut", () => {
    clock.t += 20_000;
    api.tick();
    const progress = events.filter((e) => e.kind === "progress");
    expect(progress.length).toBeGreaterThan(0);
    for (const e of progress) {
      expectValid({ $ref: "#/components/schemas/ProgressMessage" },
        { event: "progress", id: e.id, data: { job_id: e.jobId, progress: e.progress } }, e.id);
    }
  });

  it("sends live target events whose data is a TargetOut", () => {
    api.startTargetCheck("local");
    clock.t += 60_000;
    api.setTargetAvailable("local", false);
    // The remote operations above sent events for their targets too; these are the local target's.
    const targets = events.filter((e): e is Extract<LiveEvent, { kind: "target" }> =>
      e.kind === "target" && e.target.name === "local");
    expect(targets.map((e) => e.target.checking)).toEqual([true, false]);
    for (const e of targets) {
      expectValid({ $ref: "#/components/schemas/TargetMessage" }, { event: "target", id: e.id, data: e.target }, e.id);
    }
  });

  it("answers a search and a queue-order listing as a JobPage", async () => {
    expectValid(responseSchema("jobs"), await api.jobs({ q: "C2H4O", order: "queue", limit: 2 }), "jobs with q and order");
  });
});

describe("the demonstration's equation of state", () => {
  it("answers with the fitted curve and a table of every volume in the service's shape", async () => {
    const [mock, id] = await finishedEquationOfState();
    const out = await mock.setComparison(id);
    expect((await mock.set(id)).set_kind).toBe("equation-of-state");
    expect(out.periodic!.equation_of_state!.points.map((p) => p.volume_fraction)).toEqual([0.94, 0.97, 1, 1.03, 1.06]);
    expect(out.periodic!.equation_of_state!.fit!.v0_angstrom3).toBe(40.9);
  });
});

describe("the demonstration's elastic constants", () => {
  it("answers with a cubic matrix and the stress of every strained cell in the service's shape", async () => {
    const [mock, id] = await finishedElasticConstants();
    const out = await mock.setComparison(id);
    expectValid(responseSchema("setComparison"), out, "setComparison of elastic constants");
    expect((await mock.set(id)).set_kind).toBe("elastic-constants");
    expect(out.periodic!.elastic_constants!.points.map((p) => [p.component, p.strain])).toEqual([
      [1, -0.01], [1, -0.005], [1, 0.005], [1, 0.01], [4, -0.01], [4, -0.005], [4, 0.005], [4, 0.01]]);
    expect(out.periodic!.elastic_constants!.fit!.constants.map((c) => c.value_gpa)).toEqual([160, 60, 80]);
  });
});

describe("the demonstration's magnetic orders", () => {
  it("answer with every order, its energy and its moments in the service's shape", async () => {
    const [mock, id] = await finishedMagneticOrders();
    const out = await mock.setComparison(id);
    expectValid(responseSchema("setComparison"), out, "setComparison of magnetic orders");
    expect((await mock.set(id)).set_kind).toBe("magnetic-orders");
    expect(out.periodic!.magnetic_orders!.rows.map((r) => [r.order, r.atom_moments])).toEqual([
      ["up and down", [0.8, -0.8]], ["ferromagnetic", [0.8, 0.8]], ["non-magnetic", [0, 0]]]);
  });
  it("give each job a result with the moments and the curves of each spin in the service's shape", async () => {
    const [mock, id] = await finishedMagneticOrders();
    const [, ferromagnetic] = (await mock.set(id)).jobs;
    const out = await mock.periodicResult(ferromagnetic!.job_id);
    expectValid(responseSchema("periodicResult"), out, "periodicResult of a magnetic job");
    expect(out.result.magnetism!.total_moment).toBe(2);
    expect(out.result.dos!.spin_up!.total).toHaveLength(out.result.dos!.total.length);
  });
});
