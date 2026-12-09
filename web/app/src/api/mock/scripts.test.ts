// Script jobs in the mock API: the demonstration jobs, the files, script and template routes, and a
// submission's checks and run, as the service answers them (api/scripts.py, api/app.py, core/script.py).
import { readFileSync } from "node:fs";
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";
import { describe, expect, it } from "vitest";
import { MockWorkbench } from "./mockApi";
import { sha256Hex } from "./scripts";

const TEMPLATES_DIR = join(dirname(fileURLToPath(import.meta.url)), "../../../../../src/qchem_workbench/script_templates");
const NINE = Date.parse("2026-11-24T09:00:00Z");

function setup() {
  const clock = { t: NINE, now() { return this.t; } };
  const api = new MockWorkbench({ clock });
  const advance = (seconds: number) => {
    clock.t += seconds * 1000;
    api.tick();
  };
  return { api, advance };
}

const b64 = (text: string) => btoa(text);
const scriptSubmission = (toml: string, files: Record<string, string>, fields: Record<string, unknown> = {}) => ({
  project: "prj-teaching", input_toml: toml, script_files: files, target: "stub", priority: 0, ...fields });

describe("the mock's SHA-256", () => {
  it("gives the FIPS 180-4 digests of 'abc' and of the empty input", () => {
    expect(sha256Hex(new TextEncoder().encode("abc"))).toBe("ba7816bf8f01cfea414140de5dae2223b00361a396177a9cb410ff61f20015ad");
    expect(sha256Hex(new Uint8Array())).toBe("e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855");
  });
});

describe("the mock's demonstration script jobs", () => {
  it("hold a finished scan with two reported energies, one structure and two files, labelled Computed by your script", async () => {
    const { api } = setup();
    const out = await api.scriptResult("job-script-scan");
    expect(out.trust_label).toBe("Computed by your script");
    expect(out.result.reported.energies.map((e) => [e.label, e.energy_hartree])).toEqual([
      ["Angle 104.5 degrees", -75.9609839871], ["Angle 110 degrees", -75.9597112034]]);
    expect(out.result.reported.structures.map((s) => s.label)).toEqual(["Lowest-energy angle"]);
    expect(out.result.files.map((f) => f.path)).toEqual(["scan.csv", "notes/summary.txt"]);
    expect(out.unvalidated_notes).toEqual(["Your own scripts are unvalidated. Please check your work."]);
  });

  it("hold a running agent script whose progress carries the script's latest message", async () => {
    const { api } = setup();
    const job = await api.job("job-script-running");
    expect([job.kind, job.task, job.actor, job.script!.name]).toEqual(["script", null, "claude-code", "optimisation.py"]);
    expect([job.progress!.stage, job.progress!.summary]).toEqual(["script", "running your script: Optimisation step 3"]);
  });

  it("list a finished script's files with its log last, and serve bytes that match each recorded SHA-256", async () => {
    const { api } = setup();
    const listing = await api.jobFiles("job-script-scan");
    expect(listing.files.map((f) => f.path)).toEqual(["scan.csv", "notes/summary.txt", "script.log"]);
    for (const f of listing.files) {
      const bytes = new Uint8Array(await (await api.jobFile("job-script-scan", f.path)).arrayBuffer());
      expect([f.path, bytes.length, sha256Hex(bytes)]).toEqual([f.path, f.bytes, f.sha256]);
    }
  });

  it("refuse a file the result does not list with 404", async () => {
    const { api } = setup();
    await expect(api.jobFile("job-script-scan", "../job.json")).rejects.toMatchObject({ status: 404 });
  });

  it("serve the script with its hash, its input and its time limit", async () => {
    const { api } = setup();
    const script = await api.jobScript("job-script-scan");
    expect([script.name, script.inputs.map((i) => i.name), script.time_limit_minutes, script.device])
      .toEqual(["water_angle_scan.py", ["angles.csv"], 1440, "cpu"]);
    expect(script.sha256).toBe(sha256Hex(new TextEncoder().encode(script.text)));
  });

  it("refuse the calculation result route and the script routes for the other kind with 409", async () => {
    const { api } = setup();
    await expect(api.result("job-script-scan")).rejects.toMatchObject({ status: 409 });
    await expect(api.scriptResult("job-water")).rejects.toMatchObject({ status: 409 });
    await expect(api.jobScript("job-water")).rejects.toMatchObject({ status: 409 });
  });
});

describe("the mock's script templates", () => {
  it("are the four templates in the order of the presets", async () => {
    const { api } = setup();
    expect((await api.scriptTemplates()).map((t) => [t.id, t.file_name])).toEqual([["single-point", "single_point.py"],
      ["optimisation", "optimisation.py"], ["opt-freq", "opt_freq.py"], ["uv-vis", "uv_vis.py"]]);
  });

  it("carry the title and description each template file declares in its docstring", async () => {
    const { api } = setup();
    for (const t of await api.scriptTemplates()) {
      const file = join(TEMPLATES_DIR, t.file_name);
      const head = readFileSync(file, "utf8").replace(/\r\n/g, "\n").split("\n").slice(0, 4);
      expect(head, t.id).toEqual([`"""Title: ${t.title}`, `Description: ${t.description}`, `Device: ${t.device}`,
        `Needs a structure: ${t.needs_structure ? "yes" : "no"}`]);
    }
  });
});

describe("a script submission to the mock", () => {
  const TWO = '[script]\nfile = "scan.py"\ninputs = ["angles.csv"]\ndevice = "cpu"\n\n' +
    '[[molecule]]\nname = "water"\nxyz = "O 0 0 0\\nH 0 0 0.96\\nH 0.93 0 -0.24"\n\n[[molecule]]\nname = "ammonia"\nsmiles = "N"\n';

  it("makes one job per molecule, each with the script's name, hash, input and the provisional time limit", async () => {
    const { api } = setup();
    const out = await api.submit(scriptSubmission(TWO, { "scan.py": b64("print(1)\n"), "angles.csv": b64("104.5\n") }));
    expect(out.jobs.map((j) => [j.name, j.kind, j.script!.name, j.script!.inputs, j.provisional_defaults])).toEqual([
      ["water", "script", "scan.py", ["angles.csv"], ["time_limit_minutes"]],
      ["ammonia", "script", "scan.py", ["angles.csv"], ["time_limit_minutes"]]]);
    expect(out.jobs[0]!.script!.sha256).toBe(sha256Hex(new TextEncoder().encode("print(1)\n")));
    expect(out.jobs[0]!.unvalidated).toEqual([{ key: "job-type:custom-script",
      note: "Your own scripts are unvalidated. Please check your work." }]);
  });

  it("makes one job named after the script when the input has no molecule", async () => {
    const { api } = setup();
    const out = await api.submit(scriptSubmission('[script]\nfile = "h2.py"\ntime_limit_minutes = 60\n', { "h2.py": b64("x = 1\n") }));
    expect(out.jobs.map((j) => [j.name, j.script!.time_limit_minutes, j.provisional_defaults])).toEqual([["h2", 60, []]]);
  });

  it("refuses a script above 256 KiB with the service's words", async () => {
    const { api } = setup();
    const big = "#".repeat(256 * 1024 + 1);
    await expect(api.submit(scriptSubmission('[script]\nfile = "big.py"\n', { "big.py": b64(big) }))).rejects.toMatchObject({
      status: 422, detail: "the script big.py is 262145 bytes, and a script holds at most 256 KiB (262144 bytes)" });
  });

  it("refuses 21 input files with the service's words", async () => {
    const { api } = setup();
    const names = Array.from({ length: 21 }, (_, i) => `in${i + 1}.txt`);
    const files = Object.fromEntries([["run.py", b64("x = 1\n")], ...names.map((n) => [n, b64("1\n")])]);
    const toml = `[script]\nfile = "run.py"\ninputs = ${JSON.stringify(names)}\n`;
    await expect(api.submit(scriptSubmission(toml, files))).rejects.toMatchObject({ status: 422,
      detail: "the [script] table names 21 input files, and a script job takes at most 20 input files" });
  });

  it("refuses a file the [script] table does not name", async () => {
    const { api } = setup();
    await expect(api.submit(scriptSubmission('[script]\nfile = "run.py"\n', { "run.py": b64("x = 1\n"), "extra.txt": b64("1") })))
      .rejects.toMatchObject({ status: 422,
        detail: "the job input: the file extra.txt was sent, but the [script] table does not name it as the script or an input" });
  });

  it("is refused with 409 and reason script_jobs_off while script jobs are switched off", async () => {
    const { api } = setup();
    await api.setScriptJobs(false);
    await expect(api.submit(scriptSubmission('[script]\nfile = "run.py"\n', { "run.py": b64("x = 1\n") })))
      .rejects.toMatchObject({ status: 409, reason: "script_jobs_off" });
  });

  it("runs on the demonstration target to a stand-in result that lists stand-in.txt", async () => {
    const { api, advance } = setup();
    const out = await api.submit(scriptSubmission('[script]\nfile = "run.py"\n', { "run.py": b64("x = 1\n") }));
    const id = out.jobs[0]!.job_id;
    advance(5);
    expect((await api.job(id)).state).toBe("running");
    advance(120);
    const result = await api.scriptResult(id);
    expect([result.stand_in, result.result.status, result.result.files.map((f) => f.path)]).toEqual([true, "completed", ["stand-in.txt"]]);
    expect(await (await api.jobFile(id, "stand-in.txt")).text()).toBe("stand-in values; no calculation was run");
  });

  it("gives the custom-script note in the New job form's check, whatever the script runs", async () => {
    const { api } = setup();
    expect(await api.checkUnvalidated({ input_toml: '[script]\nfile = "run.py"\n', files: {} })).toEqual({
      unvalidated: [{ key: "job-type:custom-script", note: "Your own scripts are unvalidated. Please check your work." }] });
  });

  it("keeps an agent's script waiting for approval, then runs it once approved", async () => {
    const { api, advance } = setup();
    const held = api.submitScriptFromCommandLine("claude-code");
    expect([held.approval_required, held.approval_reasons]).toEqual([true,
      ["a script submitted by 'claude-code' always needs your approval"]]);
    const id = held.jobs[0]!.job_id;
    await api.approve(id);
    advance(5);
    expect((await api.job(id)).state).toBe("running");
  });

  it("runs a script job again with the same script when it is re-run", async () => {
    const { api } = setup();
    const again = await api.rerun("job-script-scan");
    const job = again.jobs[0]!;
    expect([job.kind, job.rerun_of, job.script!.name, job.script!.inputs]).toEqual(["script", "job-script-scan",
      "water_angle_scan.py", ["angles.csv"]]);
  });
});
