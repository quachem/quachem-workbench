import { describe, expect, it } from "vitest";
import type { LiveEvent } from "../port";
import { SEED_JOBS } from "./seed";
import serviceLists from "../../../../../tests/fixtures/uvvis-provisional.json";
import { hillFormula, MockWorkbench, PUBLISHED_FACTORS, readSubmittedInput, uvVisProvisional } from "./mockApi";

const NINE = Date.parse("2026-11-24T09:00:00Z");

function setup(seed: "demo" | "empty" = "demo") {
  const clock = { t: NINE, now() { return this.t; } };
  const api = new MockWorkbench({ clock, seed });
  const events: LiveEvent[] = [];
  api.subscribe((e) => events.push(e));
  const advance = (seconds: number) => {
    clock.t += seconds * 1000;
    api.tick();
  };
  return { api, clock, events, advance };
}

const WATER = '[calculation]\ntask = "single-point"\n\n[[molecule]]\nname = "w"\nsmiles = "O"\n';
const submission = (fields: Record<string, unknown> = {}) => ({ project: "prj-thesis",
  input_toml: WATER, files: {}, target: "local", device: null, not_before: null, after: [],
  priority: 0, set_name: null, ...fields });

describe("the mock API", () => {
  it("reads the molecules and task of an input built by the interface", () => {
    expect(readSubmittedInput('[calculation]\ntask = "opt"\nmethod = "hf"\n\n[[molecule]]\n' +
      'name = "a"\nsmiles = "CC=O"\n\n[[molecule]]\nname = "b"\nxyz = "O 0 0 0\\nH 0 0 1"\n'))
      .toEqual({ task: "opt", method: "hf", basis: null, uvVis: false, uvVisDisplay: null, solvent: null, nmr: false, molecules: [
        { name: "a", smiles: "CC=O", xyz: null, charge: null, atoms: 1 },
        { name: "b", smiles: null, xyz: "O 0 0 0\nH 0 0 1", charge: null, atoms: 2 }] });
  });

  it("lists the C2H4O isomers as one entry counting three finished jobs when grouped", async () => {
    const { api } = setup();
    const page = await api.jobEntries({ project: "prj-thesis" });
    const entry = page.items.find((e) => e.set?.name === "C2H4O isomers")!;
    expect([entry.set!.job_count, entry.set!.state_counts.finished]).toEqual([3, 3]);
  });

  it("leaves a grouped set's members out when no state filter or search is set", async () => {
    const { api } = setup();
    const page = await api.jobEntries({ project: "prj-thesis" });
    expect(page.items.find((e) => e.set?.name === "C2H4O isomers")!.set!.members).toBeNull();
  });

  it("keeps a set with only the matching member when a grouped search names one", async () => {
    const { api } = setup();
    const page = await api.jobEntries({ q: "oxirane" });
    expect(page.items.map((e) => [e.kind, e.set?.members?.map((m) => m.name)]))
      .toEqual([["set", ["oxirane"]]]);
  });

  it("plans the excited_states stage last for a job whose input has a UV-Vis step, and only for that job", async () => {
    const { api, advance } = setup("empty");
    const withStep = '[calculation]\ntask = "single-point"\n\n[calculation.uv_vis]\nmethod = "pbe0"\n\n' +
      '[[molecule]]\nname = "w"\nsmiles = "O"\n';
    expect(readSubmittedInput(withStep)).toMatchObject({ method: null, uvVis: true,
      uvVisDisplay: "UV-Vis, 10 singlet states, PBE0/def2-TZVP" });
    const [uv] = (await api.submit(submission({ project: "Thesis chapter 3", input_toml: withStep }))).jobs;
    advance(3);
    advance(15);
    const progress = (await api.job(uv!.job_id)).progress!;
    expect([progress.stage, progress.stage_index, progress.stage_count]).toEqual(["excited_states", 2, 2]);
    const other = setup("empty");
    const [plain] = (await other.api.submit(submission({ project: "Thesis chapter 3" }))).jobs;
    other.advance(3);
    other.advance(15);
    expect((await other.api.job(plain!.job_id)).progress).toMatchObject({ stage: "scf", stage_count: 1 });
  });

  it("describes the UV-Vis step of the demo job in ethanol and leaves it null for a job without one", async () => {
    const { api } = setup();
    expect((await api.job("job-acetophenone-uvvis")).uv_vis_display).toBe(
      "UV-Vis, 10 singlet states, CAM-B3LYP/def2-TZVP, in ethanol (IEF-PCM)");
    expect((await api.job("job-water")).uv_vis_display).toBeNull();
  });

  it("runs a submitted job through submitted and running to finished", async () => {
    const { api, advance } = setup("empty");
    const [job] = (await api.submit(submission({ project: "Thesis chapter 3" }))).jobs;
    expect(job!.state).toBe("submitted");
    advance(3);
    expect((await api.job(job!.job_id)).state).toBe("running");
    advance(20);
    const done = await api.job(job!.job_id);
    expect([done.state, done.outcome, done.result_available]).toEqual(["finished", "completed", true]);
    expect(done.history.map((h) => h.state)).toEqual(["queued", "submitted", "running", "finished"]);
  });

  it("holds a job until its start time, with the service's start_time reason", async () => {
    const { api, advance } = setup("empty");
    const [job] = (await api.submit(submission({ project: "Thesis chapter 3",
      not_before: "2026-11-24T10:00:00Z" }))).jobs;
    expect(job!.holds.map((h) => h.code)).toEqual(["start_time"]);
    advance(3599);
    expect((await api.job(job!.job_id)).state).toBe("queued");
    advance(1);
    expect((await api.job(job!.job_id)).state).toBe("submitted");
  });

  it("records why a job started more than two minutes late", async () => {
    const { api, clock } = setup("empty");
    const [job] = (await api.submit(submission({ project: "Thesis chapter 3",
      not_before: "2026-11-24T09:10:00Z" }))).jobs;
    clock.t = Date.parse("2026-11-24T09:30:00Z");
    api.tick();
    expect((await api.job(job!.job_id)).late_start).toEqual({ scheduled_for: "2026-11-24T09:10:00Z",
      reason: "the workbench service was not running at the scheduled start time, so the job " +
        "started when it resumed" });
  });

  it("fails a job whose dependency was cancelled, naming the dependency", async () => {
    const { api } = setup();
    await api.cancel("job-tonight");
    const dependent = await api.job("job-after-tonight");
    expect(dependent.state).toBe("failed");
    expect(dependent.failure).toEqual({ reason: "dependency_failed",
      message: "job job-tonight, which this job depends on, did not complete",
      dependency_id: "job-tonight" });
  });

  it("starts a held command-line job only after it is approved", async () => {
    const { api } = setup();
    expect((await api.job("job-awaiting")).holds[0]!.code).toBe("awaiting_approval");
    await api.cancel("job-running"); // frees the target's only slot
    expect((await api.approve("job-awaiting")).state).toBe("submitted");
  });

  it("cancels a rejected job", async () => {
    const { api } = setup();
    const rejected = await api.reject("job-awaiting");
    expect([rejected.state, rejected.approval]).toEqual(["cancelled", "rejected"]);
  });

  it("holds a command-line submission above the approval limits with each reason", () => {
    const { api } = setup();
    const out = api.submitFromCommandLine("claude-code", [{ name: "big", atoms: 64 }]);
    expect(out.approval_reasons).toEqual(["a molecule with 64 atoms is above the limit of 50 atoms"]);
    expect(out.jobs[0]!.approval).toBe("pending");
  });

  it("waits for a free slot when the target already runs its limit", async () => {
    const { api } = setup();
    const [job] = (await api.submit(submission())).jobs;
    expect(job!.holds.map((h) => h.code)).toEqual(["target_full"]);
  });

  it("keeps a running job's last known state when its target cannot be reached", async () => {
    const { api } = setup();
    api.setTargetAvailable("local", false);
    const running = await api.job("job-running");
    expect([running.state, running.confirmed_current]).toEqual(["running", false]);
    api.setTargetAvailable("local", true);
    expect((await api.job("job-running")).confirmed_current).toBe(true);
  });

  it("moves a queued job to the top of its queue", async () => {
    const { api } = setup();
    const moved = await api.move("job-after-tonight", { to: "top" });
    const queued = (await api.jobs({ state: ["queued"] })).items;
    expect(Math.min(...queued.map((j) => j.position))).toBe(moved.position);
  });

  it("pushes every change to subscribers as a job event", async () => {
    const { api, events } = setup();
    await api.setPriority("job-tonight", 3);
    const last = events.filter((e) => e.kind === "job").pop();
    expect(last?.kind === "job" && [last.job.job_id, last.job.priority]).toEqual(["job-tonight", 3]);
  });

  it("refuses the result of a job that has not finished", async () => {
    const { api } = setup();
    await expect(api.result("job-tonight")).rejects.toMatchObject({ status: 409,
      detail: "job job-tonight has no result (it is queued)" });
  });

  it("answers as signed out, and then as unreachable, when told to", async () => {
    const { api } = setup();
    api.setLink("signed-out");
    await expect(api.projects()).rejects.toMatchObject({ status: 401 });
    api.setLink("down");
    await expect(api.health()).rejects.toThrow("the workbench service is not answering");
  });
});

/** The seeded jobs: those of seed.ts and the two script jobs the mock adds (seedScripts). */
const SEEDED = SEED_JOBS.length + 2;

describe("the mock API's list order and paging", () => {
  const many = (count: number) => Array.from({ length: count }, (_, i) => ({ name: `mol-${i + 1}`, atoms: 3 }));

  it("lists jobs newest first, and jobs submitted together in the order they were submitted", async () => {
    const { api } = setup();
    const page = await api.jobs();
    expect(page.items.map((j) => j.job_id)).toEqual(["job-running", "job-script-running", "job-awaiting", "job-after-tonight",
      "job-tonight", "job-hcn-scan", "job-hcn", "job-hcn-ts", "job-hnc", "job-script-scan",
      "job-menthol-1", "job-menthol-2", "job-menthol-3", "job-tms-nmr", "job-butanone-nmr", "job-acetophenone-uvvis", "job-uvvis-step-failed", "job-scf-failed", "job-not-minimum", "job-acetaldehyde", "job-vinyl-alcohol",
      "job-oxirane", "job-water"]);
    expect([page.total, page.limit, page.offset]).toEqual([SEEDED, 200, 0]);
  });

  it("puts a job submitted now at the top of the list", async () => {
    const { api, advance } = setup();
    advance(60);
    const [job] = (await api.submit(submission())).jobs;
    expect((await api.jobs()).items[0]!.job_id).toBe(job!.job_id);
  });

  it("returns 200 jobs on the first page, then the rest at offset 200", async () => {
    const { api } = setup();
    api.submitFromCommandLine("claude-code", many(240));
    const first = await api.jobs({ limit: 200 });
    expect([first.items.length, first.total, first.limit, first.offset]).toEqual([200, SEEDED + 240, 200, 0]);
    expect([first.items[0]!.name, first.items[1]!.name, first.items[199]!.name]).toEqual(["mol-1", "mol-2", "mol-200"]);
    const second = await api.jobs({ limit: 200, offset: 200 });
    expect([second.items.length, second.total, second.offset]).toEqual([SEEDED + 40, SEEDED + 240, 200]);
    expect([second.items[0]!.name, second.items[39]!.name, second.items[40]!.job_id])
      .toEqual(["mol-201", "mol-240", "job-running"]);
  });

  it("lists job sets newest first and pages them 50 at a time", async () => {
    const { api, advance } = setup();
    for (let i = 0; i < 59; i++) {
      advance(1);
      await api.submit(submission({ set_name: `set ${i + 1}` }));
    }
    const first = await api.sets("prj-thesis", { limit: 50 });
    expect([first.items.length, first.total, first.items[0]!.name, first.items[49]!.name])
      .toEqual([50, 63, "set 59", "set 10"]);
    const second = await api.sets("prj-thesis", { limit: 50, offset: 50 });
    expect([second.items.map((s) => s.name), second.offset])
      .toEqual([["set 9", "set 8", "set 7", "set 6", "set 5", "set 4", "set 3", "set 2", "set 1", "HCN isomerisation", "menthol, conformers", "C2H4O isomers",
        "Water, optimised and constrained"], 50]);
  });

  it("lists the jobs of a set in the order they were submitted", async () => {
    const { api } = setup();
    expect((await api.set("set-c2h4o")).jobs.map((j) => j.name)).toEqual(["acetaldehyde", "vinyl alcohol", "oxirane"]);
  });

  it("offers a job set whose second structure is not a minimum, for the set's NOT A MINIMUM note", async () => {
    const { api } = setup();
    const set = await api.set("set-water");
    expect([set.name, set.jobs.map((j) => j.job_id)]).toEqual(["Water, optimised and constrained", ["job-water", "job-not-minimum"]]);
    expect((await api.result("job-not-minimum")).summary.is_minimum).toBe(false);
  });

  it("lists approvals newest first", async () => {
    const { api, advance } = setup();
    advance(60);
    api.submitFromCommandLine("claude-code", [{ name: "big", atoms: 90 }]);
    expect((await api.approvals()).map((j) => j.name)).toEqual(["big", "large ester"]);
  });
});

describe("the mock API list features", () => {
  it("lists queued jobs in the scheduler's order when order is queue", async () => {
    const { api } = setup();
    await api.setPriority("job-after-tonight", 5);
    const queued = { state: ["queued" as const], target: "local" };
    expect((await api.jobs({ ...queued, order: "queue" })).items.map((j) => j.job_id))
      .toEqual(["job-after-tonight", "job-tonight", "job-awaiting"]);
    expect((await api.jobs(queued)).items.map((j) => j.job_id))
      .toEqual(["job-awaiting", "job-after-tonight", "job-tonight"]);
  });

  it("orders jobs of equal priority by queue position", async () => {
    const { api } = setup();
    await api.move("job-awaiting", { to: "top" });
    expect((await api.jobs({ state: ["queued"], target: "local", order: "queue" })).items.map((j) => j.job_id))
      .toEqual(["job-awaiting", "job-tonight", "job-after-tonight"]);
  });

  it("searches job names, Hill formulas and job IDs ignoring case, and counts every match", async () => {
    const { api } = setup();
    const ids = async (q: string, extra = {}) => (await api.jobs({ q, ...extra })).items.map((j) => j.job_id);
    expect((await ids("C2H4O")).sort()).toEqual(["job-acetaldehyde", "job-oxirane", "job-vinyl-alcohol"]);
    expect(await ids("c2h4o", { limit: 2 })).toHaveLength(2);
    expect((await api.jobs({ q: "c2h4o", limit: 2 })).total).toBe(3);
    expect(await ids("JOB-OXIRANE")).toEqual(["job-oxirane"]);
    expect((await ids("overnight")).sort()).toEqual(["job-after-tonight", "job-tonight"]);
    expect((await api.jobs({ q: "overnight", limit: 1, offset: 1 })).total).toBe(2);
  });

  it("matches the percent sign and the underscore as themselves", async () => {
    const { api } = setup();
    expect((await api.jobs({ q: "%" })).total).toBe(0);
    expect((await api.jobs({ q: "_" })).total).toBe(0);
    expect((await api.jobs({ q: "job_water" })).total).toBe(0);
    expect((await api.jobs({ q: "job-water" })).total).toBe(1);
  });

  it("refuses a search of 201 characters", async () => {
    const { api } = setup();
    await expect(api.jobs({ q: "a".repeat(201) })).rejects.toMatchObject({ status: 422 });
  });

  it("writes the Hill formula with carbon first, then hydrogen, then the rest alphabetically", () => {
    expect(hillFormula(["H", "O", "H", "C"])).toBe("CH2O");
    expect(hillFormula(["O", "C", "H", "H", "H", "H"])).toBe("CH4O");
    expect(hillFormula(["O", "H", "H"])).toBe("H2O");
    expect(hillFormula(["Cl", "Na"])).toBe("ClNa");
  });
});

describe("the mock API targets", () => {
  it("reports when each target was last checked and that no check is under way", async () => {
    const { api } = setup();
    expect((await api.targets()).map((t) => [t.name, t.checked_at, t.checking]))
      .toEqual([["hpc", "2026-11-24T09:00:00Z", false], ["local", "2026-11-24T09:00:00Z", false],
        ["stub", "2026-11-24T09:00:00Z", false]]);
  });

  it("keeps the last known state and sends a target event while a check runs", async () => {
    const { api, events, clock } = setup();
    api.startTargetCheck("local");
    const local = (await api.targets()).find((t) => t.name === "local");
    expect([local!.available, local!.checked_at, local!.checking]).toEqual([true, "2026-11-24T09:00:00Z", true]);
    expect(events.filter((e) => e.kind === "target")).toHaveLength(1);
    clock.t += 60_000;
    api.setTargetAvailable("local", false, "Docker Desktop is not running");
    const after = (await api.targets()).find((t) => t.name === "local");
    expect([after!.available, after!.checked_at, after!.checking]).toEqual([false, "2026-11-24T09:01:00Z", false]);
    expect(events.filter((e) => e.kind === "target")).toHaveLength(2);
  });
});

describe("the demonstration's molecule services", () => {
  it("prepares a known SMILES string under the name it is given", async () => {
    const { api } = setup();
    const prepared = await api.prepareMolecule({ format: "smiles", text: "CC=O", name: "my aldehyde" });
    expect([prepared.formula, prepared.molecule?.name, prepared.xyz?.split("\n")[1]]).toEqual(
      ["C2H4O", "my aldehyde", "my aldehyde"]);
  });

  it("says which SMILES strings it can prepare when it is given another one", async () => {
    const { api } = setup();
    await expect(api.prepareMolecule({ format: "smiles", text: "CCCCCC" })).rejects.toMatchObject({
      status: 422, detail: expect.stringContaining("only these SMILES strings") });
    await expect(api.prepareMolecule({ format: "mol", text: "x" })).rejects.toMatchObject({ status: 422 });
  });

  it("refuses a charge that contradicts the structure, as the service does", async () => {
    const { api } = setup();
    await expect(api.prepareMolecule({ format: "smiles", text: "O", charge: 1 })).rejects.toMatchObject({
      status: 422, detail: "charge 1 contradicts the SMILES formal charge 0" });
  });

  it("gives an archive link whose address holds a real ZIP, under the project folder's name", async () => {
    const { api } = setup();
    const link = await api.projectArchive("prj-thesis");
    expect([link.filename, link.files, link.skipped, link.expires_in_seconds]).toEqual(["thesis-chapter-3.zip", 1, 0, 60]);
    const bytes = Uint8Array.from(atob(link.url.replace("data:application/zip;base64,", "")), (c) => c.charCodeAt(0));
    expect(String.fromCharCode(...bytes.slice(0, 4))).toBe("PK" + String.fromCharCode(3, 4));
    expect(new TextDecoder().decode(bytes)).toContain("thesis-chapter-3/README.txt");
  });

  it("leaves two files out of the teaching project's archive and lists them in its METHODS.md", async () => {
    const { api } = setup();
    const link = await api.projectArchive("prj-teaching");
    expect([link.filename, link.files, link.skipped]).toEqual(["teaching-examples.zip", 2, 2]);
    const text = new TextDecoder().decode(Uint8Array.from(atob(link.url.replace("data:application/zip;base64,", "")), (c) => c.charCodeAt(0)));
    expect(text).toContain("teaching-examples/METHODS.md");
    expect(text).toContain("Files left out of this archive");
  });

  it("lists the service's methods with their notes, and refuses an archive of an unknown project", async () => {
    const { api } = setup();
    const methods = await api.methods();
    expect(methods.default_method).toBe("r2scan-3c");
    expect(methods.methods.every((m) => m.notes.length > 0)).toBe(true);
    await expect(api.projectArchive("no such project")).rejects.toMatchObject({ status: 404 });
  });
});

describe("the demonstration's name lookup", () => {
  it("knows the one name PubChem was asked for, and says so for any other", async () => {
    const { api } = setup();
    expect(await api.lookupName("  Acetaldehyde ")).toMatchObject({ cid: 177, smiles: "CC=O" });
    await expect(api.lookupName("benzene")).rejects.toMatchObject({ status: 404 });
  });

  it("answers 422 for text that cannot be a name, as the service does", async () => {
    const { api } = setup();
    const nul = String.fromCharCode(0);
    for (const bad of [`a${nul}b`, "line" + String.fromCharCode(10) + "break", "tab" + String.fromCharCode(9) + "x",
      "   ", "x".repeat(201)]) {
      await expect(api.lookupName(bad), JSON.stringify(bad)).rejects.toMatchObject({ status: 422 });
    }
    await expect(api.lookupName(`a${nul}b`)).rejects.toMatchObject({
      detail: "a molecule name is text without control characters" });
  });

  it("answers 409 while name lookup is turned off, as the service does", async () => {
    const { api } = setup();
    await api.patchSettings({ name_lookup: false });
    expect((await api.settings()).name_lookup).toBe(false);
    await expect(api.lookupName("acetaldehyde")).rejects.toMatchObject({ status: 409 });
  });
});

describe("the demonstration's start mode", () => {
  it("changes between none and login, and refuses the boot mode with the command to run", async () => {
    const { api } = setup();
    expect((await api.startMode()).mode).toBe("login");
    expect((await api.setStartMode("none")).start_mode).toBe("none");
    expect((await api.startMode()).mode).toBe("none");
    await expect(api.setStartMode("boot")).rejects.toMatchObject({
      status: 409, detail: expect.stringContaining("sudo qcw service install --at-boot") });
  });

  it("leaves the boot mode only through the command line, as the service does on Linux", async () => {
    const { api } = setup();
    await api.patchSettings({ start_mode: "boot" });
    await expect(api.setStartMode("login")).rejects.toMatchObject({
      status: 409, detail: expect.stringContaining("sudo qcw service uninstall --at-boot") });
  });
});

describe("the mock's published scale factors", () => {
  it("are the factors of the service's published_scale_factors.toml, with their citations", async () => {
    const { readFileSync } = await import("node:fs");
    const { join } = await import("node:path");
    // Vitest runs in web/app.
    const toml = readFileSync(join(process.cwd(), "../../src/qchem_workbench/core/data/published_scale_factors.toml"), "utf8");
    const field = (block: string, name: string) => new RegExp(`^${name} = "?([^"\r\n]*)"?\r?$`, "m").exec(block)?.[1];
    const offered = toml.split("[[factor]]").slice(1)
      .map((b) => [`${field(b, "method")}/${field(b, "basis")}`, Number(field(b, "factor")), field(b, "label"), field(b, "citation")]);
    const mock = Object.entries(PUBLISHED_FACTORS).flatMap(([key, list]) => list.map((f) => [key, f.factor, f.label, f.citation]));
    expect(mock).toEqual(offered);
  });
});

describe("the mock's download for a paper", () => {
  // The mock writes stored ZIP entries, so each file's text appears in the archive as it is.
  const zipText = (url: string) => atob(url.slice(url.indexOf(",") + 1));

  it("scales a job's frequencies by the published factor when none is saved, and names it", async () => {
    const api = new MockWorkbench();
    const link = await api.jobPaper("job-acetaldehyde");
    expect(zipText(link.url)).toContain("# Scale factor 0.9688 (published by Tikhonov et al. 2024 for r2SCAN-3c, provisional); ");
  });

  it("draws the set's spectra with the factor every job starts with", async () => {
    const api = new MockWorkbench();
    const link = await api.setPaper("set-c2h4o");
    expect(zipText(link.url)).toContain("# Scale factor 0.9688; line width 10 cm-1");
  });
});

describe("the seeded UV-Vis job", () => {
  it("finishes with stand-in excited states in ethanol, the stand-in notice and the solvent warning", async () => {
    const { api } = setup();
    const out = await api.result("job-acetophenone-uvvis");
    expect(out.summary.stand_in).toBe(true);
    expect(out.summary.methods_paragraph).toContain("No calculation was run");
    expect(out.summary.warnings).toEqual(["These are vertical excitations in a continuum model of ethanol. " +
      "Vibronic structure and specific interactions with the solvent, such as hydrogen bonds, are not modelled.",
      "Thermochemistry is unvalidated. Please check your work.", "IR intensities are unvalidated. Please check your work.",
      "UV-Vis spectra are unvalidated. Please check your work.", "Solvent models are unvalidated. Please check your work."]);
    const block = out.result.excited_states!;
    expect([block.solvation!.solvent, block.states.length, block.states[0]!.energy_ev]).toEqual(["ethanol", 10, 4]);
  });

  it("holds the saved bands and refuses a save that does not carry their time as base_updated_at", async () => {
    const { api } = setup();
    const saved = await api.uvVisAnnotations("job-acetophenone-uvvis");
    expect(saved.bands!.map((b) => b.wavelength_nm)).toEqual([244, 280]);
    expect(saved.updated_at).not.toBeNull();
    const body = { bands: [], fwhm_ev: 0.3, shift_ev: 0, axis: "nm" as const };
    await expect(api.saveUvVisAnnotations("job-acetophenone-uvvis", { ...body, base_updated_at: null })).rejects.toMatchObject({ status: 409 });
    const again = await api.saveUvVisAnnotations("job-acetophenone-uvvis", { ...body, base_updated_at: saved.updated_at! });
    expect(again.bands).toEqual([]);
  });
});

describe("the mock's UV-Vis provisional settings", () => {
  it("are the settings the service lists for a UV-Vis step left at its defaults, in the gas phase and in a solvent", () => {
    expect([...uvVisProvisional("UV-Vis, 10 singlet states, CAM-B3LYP/def2-TZVP")].sort()).toEqual(serviceLists.gas);
    expect([...uvVisProvisional("UV-Vis, 10 singlet states, CAM-B3LYP/def2-TZVP, in ethanol (IEF-PCM)")].sort())
      .toEqual(serviceLists.solvent);
  });
});
