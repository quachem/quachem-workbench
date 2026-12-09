// Script jobs in the mock: the service's checks of a script and its input files (core/script.py and
// core/inputfile.py, script_payload), the stand-in result the demonstration target writes
// (executors/stub.py, stub_script_result), the starter templates (script_templates/, copied into
// scriptTemplates.json) and the demonstration script job's script, files and log.
import { ApiError } from "../port";
import type { ProgressOut, ScriptInput, ScriptResultOut, ScriptTemplateOut, UnvalidatedCapability } from "../types";
import templatesJson from "./scriptTemplates.json";

/** The four starter templates as GET /script-templates gives them, copied from src/qchem_workbench/script_templates. */
export const SCRIPT_TEMPLATES = templatesJson as ScriptTemplateOut[];

/** The note every script job carries (core/validation_status.py, custom_script_capabilities). */
export const CUSTOM_SCRIPT_NOTE: UnvalidatedCapability = { key: "job-type:custom-script",
  note: "Your own scripts are unvalidated. Please check your work." };

export const SCRIPT_MAX_BYTES = 256 * 1024;
export const INPUTS_MAX_FILES = 20;
export const INPUTS_MAX_BYTES = 10 * 1024 * 1024;
export const DEFAULT_TIME_LIMIT_MINUTES = 1440;
const FILE_NAME = /^[A-Za-z0-9][A-Za-z0-9._-]{0,99}$/;
const NAME_RULE = "1 to 100 letters, digits, '.', '_' or '-', starting with a letter or digit";
const STUB_NOTICE = "stand-in values; no calculation was run";
const STUB_IMAGE = { reference: "qcw-stub-engine",
  digest: "sha256:cd245e732bdec088ac0fe5aea49ec368cf3688fa704cf0f59210bc0645c25422" };

/** A script job as the mock keeps it: what the job record and the job folder hold in the service. */
export interface MockScript {
  name: string;
  text: string;
  sha256: string;
  inputs: ScriptInput[];
  device: "cpu" | "gpu";
  timeLimitMinutes: number;
  /** True when the job input left the time limit to the provisional default. */
  defaultLimit: boolean;
  /** The result once the job has finished, its listed files' bytes and its log. */
  result?: ScriptResultOut;
  files: Record<string, Uint8Array>;
  log: string;
  /** The latest message the running script sent with qcw_script.progress. */
  message?: string;
}

/** The [script] table of a job input built by submit/jobInput.ts (or written by hand in the same form). */
export interface ScriptTable { file: string; inputs: string[]; device: "cpu" | "gpu"; timeLimitMinutes: number | null }

export function readScriptTable(text: string): ScriptTable | null {
  let section = "";
  let table: Partial<ScriptTable> | null = null;
  for (const raw of text.split("\n")) {
    const line = raw.trim();
    if (line.startsWith("[")) section = line;
    if (line === "[script]") table = {};
    if (section !== "[script]" || table === null || !line.includes("=")) continue;
    const key = line.slice(0, line.indexOf("=")).trim();
    const value = JSON.parse(line.slice(line.indexOf("=") + 1).trim()) as unknown;
    if (key === "file") table.file = value as string;
    else if (key === "inputs") table.inputs = value as string[];
    else if (key === "device") table.device = value as "cpu" | "gpu";
    else if (key === "time_limit_minutes") table.timeLimitMinutes = value as number;
  }
  if (table === null) return null;
  if (table.file === undefined) throw new ApiError(422, "the job input: the [script] table needs file, the script's name");
  return { file: table.file, inputs: table.inputs ?? [], device: table.device ?? "cpu",
    timeLimitMinutes: table.timeLimitMinutes ?? null };
}

function decode(name: string, base64: string): Uint8Array {
  try {
    return Uint8Array.from(atob(base64), (c) => c.charCodeAt(0));
  } catch {
    throw new ApiError(422, `body.script_files.${name}: the file is not base64 text`);
  }
}

/** Check a script submission as the service does, and record the script and its inputs. */
export function scriptFromSubmission(table: ScriptTable, sent: Record<string, string>): MockScript {
  const source = "the job input";
  if (!FILE_NAME.test(table.file) || !table.file.endsWith(".py")) {
    throw new ApiError(422, `${source}: the script name '${table.file}' must be ${NAME_RULE}, and end in .py`);
  }
  const named = new Set([table.file, ...table.inputs]);
  for (const name of Object.keys(sent).sort()) {
    if (!named.has(name)) {
      throw new ApiError(422, `${source}: the file ${name} was sent, but the [script] table does not name it as the script or an input`);
    }
  }
  if (!(table.file in sent)) throw new ApiError(422, `${source}: the script ${table.file} was not sent with the job input`);
  if (table.inputs.length > INPUTS_MAX_FILES) {
    throw new ApiError(422, `the [script] table names ${table.inputs.length} input files, and a script job takes at most ${INPUTS_MAX_FILES} input files`);
  }
  const scriptBytes = decode(table.file, sent[table.file]!);
  if (scriptBytes.length > SCRIPT_MAX_BYTES) {
    throw new ApiError(422, `the script ${table.file} is ${scriptBytes.length} bytes, and a script holds at most 256 KiB (262144 bytes)`);
  }
  let text: string;
  try {
    text = new TextDecoder("utf-8", { fatal: true }).decode(scriptBytes);
  } catch {
    throw new ApiError(422, `${source}: the script ${table.file} is not UTF-8 text`);
  }
  const inputs: ScriptInput[] = [];
  let total = 0;
  for (const name of table.inputs) {
    if (!FILE_NAME.test(name)) throw new ApiError(422, `the input file name '${name}' must be ${NAME_RULE}`);
    if (name === "structure.xyz" || name === "structure.json") {
      throw new ApiError(422, `an input file cannot be called ${name}, because the job folder holds the molecule under that name`);
    }
    if (inputs.some((i) => i.name === name)) throw new ApiError(422, `the input file ${name} is named twice in the [script] table`);
    if (!(name in sent)) throw new ApiError(422, `${source}: the input file ${name} was not sent with the job input`);
    const bytes = decode(name, sent[name]!);
    total += bytes.length;
    inputs.push({ name, bytes: bytes.length, sha256: sha256Hex(bytes) });
  }
  if (total > INPUTS_MAX_BYTES) {
    throw new ApiError(422, `the input files come to ${total} bytes together, and a script job takes at most 10 MiB (10485760 bytes) of inputs`);
  }
  return { name: table.file, text, sha256: sha256Hex(scriptBytes), inputs, device: table.device,
    timeLimitMinutes: table.timeLimitMinutes ?? DEFAULT_TIME_LIMIT_MINUTES, defaultLimit: table.timeLimitMinutes === null,
    files: {}, log: "" };
}

/** The progress of a running script: one "script" stage, with the latest message the script sent. */
export function scriptProgress(startedAt: string, now: string, message: string | null): ProgressOut {
  return { stage: "script", stage_index: 1, stage_count: 1, step: null, energy_hartree: null, energy_change_hartree: null,
    energies_hartree: [], rms_gradient_hartree_per_bohr: null, max_gradient_hartree_per_bohr: null, thresholds: null,
    message, summary: message ? `running your script: ${message}` : "running your script",
    at: now, measured_at: now, job_started_at: startedAt, stage_started_at: startedAt };
}

/** The stand-in result the demonstration target writes for a script job (executors/stub.py): one energy, the job's
 *  structure when it has one, and the file stand-in.txt. The script itself never runs. */
export function standInScriptResult(jobId: string, script: MockScript, target: string,
  route: "cli" | "interface", actor: string | null, startedAt: string, finishedAt: string,
  structure: { elements: string[]; coordinates_angstrom: [number, number, number][] } | null): ScriptResultOut {
  const notice = new TextEncoder().encode(STUB_NOTICE);
  script.files = { "stand-in.txt": notice };
  script.log = "";
  return { job_id: jobId, kind: "script", trust_label: "Computed by your script", stand_in: true,
    unvalidated_notes: [CUSTOM_SCRIPT_NOTE.note],
    result: { result_id: `r-${jobId}`, job_id: jobId, kind: "script", schema_version: 1, status: "completed", exit_code: 0,
      failure: null, warnings: [],
      reported: { energies: [{ label: "Stand-in energy", energy_hartree: structure ? -76.02 : -1.17, method: null }],
        structures: structure ? [{ label: "Stand-in structure", ...structure, charge: 0, multiplicity: 1 }] : [], values: [] },
      files: [{ path: "stand-in.txt", bytes: notice.length, sha256: sha256Hex(notice) }],
      provenance: { workbench_version: "0.5.0", engine_versions: { "stub-engine": STUB_NOTICE }, python_packages: {},
        python_version: "", image: STUB_IMAGE, device: script.device, gpu: null, gpu_mode: null, memory: null,
        script: { name: script.name, bytes: new TextEncoder().encode(script.text).length, sha256: script.sha256 },
        inputs: script.inputs, molecule_hash: null, time_limit_minutes: script.timeLimitMinutes, target, route, actor,
        network: "none", engine_patches: [], started_at: startedAt, finished_at: finishedAt } } };
}

// The demonstration script job ---------------------------------------------------------------
// A scan of water's bond angle at two angles. Its energies and files are illustrative values for the
// mock's demonstration, written by hand; no calculation produced them.

const DEMO_SCRIPT = `"""Scan water's H-O-H angle at the angles in angles.csv with HF/def2-SVP."""

import math

from pyscf import gto, scf

import qcw_script as qcw

R = 0.96  # O-H bond length in angstrom
angles = [float(line) for line in open(qcw.input_path("angles.csv")) if line.strip()]
rows = []
best = None
for i, angle in enumerate(angles, start=1):
    qcw.progress(f"Angle {i} of {len(angles)}")
    half = math.radians(angle) / 2
    atom = [("O", (0, 0, 0)), ("H", (R * math.sin(half), 0, R * math.cos(half))),
            ("H", (-R * math.sin(half), 0, R * math.cos(half)))]
    mol = gto.M(atom=atom, basis="def2-svp", unit="Angstrom")
    energy = scf.RHF(mol).run().e_tot
    qcw.report_energy(f"Angle {angle:g} degrees", energy, method="HF/def2-SVP")
    rows.append(f"{angle:g},{energy:.10f}")
    if best is None or energy < best[0]:
        best = (energy, atom)

qcw.report_structure("Lowest-energy angle", [a for a, _ in best[1]], [c for _, c in best[1]])
with open("scan.csv", "w") as out:
    out.write("angle_degrees,energy_hartree\\n" + "\\n".join(rows) + "\\n")
with open("notes/summary.txt", "w") as out:
    out.write(f"{len(rows)} angles scanned with HF/def2-SVP.\\n")
`;
const DEMO_INPUT = "104.5\n110.0\n";
const DEMO_FILES: Record<string, string> = {
  "scan.csv": "angle_degrees,energy_hartree\n104.5,-75.9609839871\n110,-75.9597112034\n",
  "notes/summary.txt": "2 angles scanned with HF/def2-SVP.\n",
};
const DEMO_LOG = "converged SCF energy = -75.9609839871\nconverged SCF energy = -75.9597112034\n";
const half = (104.5 * Math.PI) / 360;
const r = (x: number) => Math.round(x * 1e6) / 1e6;

/** The finished demonstration script job's script, files, log and result. */
export function demoFinishedScript(jobId: string, target: string, startedAt: string, finishedAt: string): MockScript {
  const enc = new TextEncoder();
  const input = enc.encode(DEMO_INPUT);
  const files = Object.fromEntries(Object.entries(DEMO_FILES).map(([p, t]) => [p, enc.encode(t)]));
  const script: MockScript = { name: "water_angle_scan.py", text: DEMO_SCRIPT, sha256: sha256Hex(enc.encode(DEMO_SCRIPT)),
    inputs: [{ name: "angles.csv", bytes: input.length, sha256: sha256Hex(input) }], device: "cpu",
    timeLimitMinutes: DEFAULT_TIME_LIMIT_MINUTES, defaultLimit: true, files, log: DEMO_LOG };
  script.result = { job_id: jobId, kind: "script", trust_label: "Computed by your script", stand_in: false,
    unvalidated_notes: [CUSTOM_SCRIPT_NOTE.note],
    result: { result_id: `r-${jobId}`, job_id: jobId, kind: "script", schema_version: 1, status: "completed", exit_code: 0,
      failure: null, warnings: [],
      reported: {
        energies: [{ label: "Angle 104.5 degrees", energy_hartree: -75.9609839871, method: "HF/def2-SVP" },
          { label: "Angle 110 degrees", energy_hartree: -75.9597112034, method: "HF/def2-SVP" }],
        structures: [{ label: "Lowest-energy angle", elements: ["O", "H", "H"], charge: 0, multiplicity: 1,
          coordinates_angstrom: [[0, 0, 0], [r(0.96 * Math.sin(half)), 0, r(0.96 * Math.cos(half))],
            [r(-0.96 * Math.sin(half)), 0, r(0.96 * Math.cos(half))]] }],
        values: [] },
      files: Object.entries(files).map(([path, bytes]) => ({ path, bytes: bytes.length, sha256: sha256Hex(bytes) })),
      provenance: { workbench_version: "0.5.0", engine_versions: { pyscf: "2.15.1" }, python_packages: { pyscf: "2.15.1" },
        python_version: "3.12.8", image: { reference: "qcw-engine:0.5.0",
          digest: "sha256:0000000000000000000000000000000000000000000000000000000000000000" },
        device: "cpu", gpu: null, gpu_mode: null, memory: null,
        script: { name: script.name, bytes: enc.encode(DEMO_SCRIPT).length, sha256: script.sha256 }, inputs: script.inputs,
        molecule_hash: null, time_limit_minutes: DEFAULT_TIME_LIMIT_MINUTES, target, route: "interface", actor: null,
        network: "none", engine_patches: [], started_at: startedAt, finished_at: finishedAt } } };
  return script;
}

/** The running demonstration script job, which an agent submitted: it reads the job's structure. */
export function demoRunningScript(): MockScript {
  const text = SCRIPT_TEMPLATES.find((t) => t.id === "optimisation")!.text;
  return { name: "optimisation.py", text, sha256: sha256Hex(new TextEncoder().encode(text)), inputs: [], device: "cpu",
    timeLimitMinutes: 120, defaultLimit: false, files: {}, log: "", message: "Optimisation step 3" };
}

// SHA-256 (FIPS 180-4), for the hashes the mock records; the browser's crypto.subtle is asynchronous only.
const K = new Uint32Array([
  0x428a2f98, 0x71374491, 0xb5c0fbcf, 0xe9b5dba5, 0x3956c25b, 0x59f111f1, 0x923f82a4, 0xab1c5ed5, 0xd807aa98, 0x12835b01,
  0x243185be, 0x550c7dc3, 0x72be5d74, 0x80deb1fe, 0x9bdc06a7, 0xc19bf174, 0xe49b69c1, 0xefbe4786, 0x0fc19dc6, 0x240ca1cc,
  0x2de92c6f, 0x4a7484aa, 0x5cb0a9dc, 0x76f988da, 0x983e5152, 0xa831c66d, 0xb00327c8, 0xbf597fc7, 0xc6e00bf3, 0xd5a79147,
  0x06ca6351, 0x14292967, 0x27b70a85, 0x2e1b2138, 0x4d2c6dfc, 0x53380d13, 0x650a7354, 0x766a0abb, 0x81c2c92e, 0x92722c85,
  0xa2bfe8a1, 0xa81a664b, 0xc24b8b70, 0xc76c51a3, 0xd192e819, 0xd6990624, 0xf40e3585, 0x106aa070, 0x19a4c116, 0x1e376c08,
  0x2748774c, 0x34b0bcb5, 0x391c0cb3, 0x4ed8aa4a, 0x5b9cca4f, 0x682e6ff3, 0x748f82ee, 0x78a5636f, 0x84c87814, 0x8cc70208,
  0x90befffa, 0xa4506ceb, 0xbef9a3f7, 0xc67178f2]);

export function sha256Hex(data: Uint8Array): string {
  const h = new Uint32Array([0x6a09e667, 0xbb67ae85, 0x3c6ef372, 0xa54ff53a, 0x510e527f, 0x9b05688c, 0x1f83d9ab, 0x5be0cd19]);
  const padded = new Uint8Array(Math.ceil((data.length + 9) / 64) * 64);
  padded.set(data);
  padded[data.length] = 0x80;
  const view = new DataView(padded.buffer);
  view.setUint32(padded.length - 8, Math.floor(data.length / 0x20000000));
  view.setUint32(padded.length - 4, (data.length * 8) >>> 0);
  const w = new Uint32Array(64);
  const rotr = (x: number, n: number) => (x >>> n) | (x << (32 - n));
  for (let off = 0; off < padded.length; off += 64) {
    for (let i = 0; i < 16; i++) w[i] = view.getUint32(off + i * 4);
    for (let i = 16; i < 64; i++) {
      const s0 = rotr(w[i - 15]!, 7) ^ rotr(w[i - 15]!, 18) ^ (w[i - 15]! >>> 3);
      const s1 = rotr(w[i - 2]!, 17) ^ rotr(w[i - 2]!, 19) ^ (w[i - 2]! >>> 10);
      w[i] = (w[i - 16]! + s0 + w[i - 7]! + s1) >>> 0;
    }
    let [a, b, c, d, e, f, g, hh] = h as unknown as number[];
    for (let i = 0; i < 64; i++) {
      const t1 = (hh! + (rotr(e!, 6) ^ rotr(e!, 11) ^ rotr(e!, 25)) + ((e! & f!) ^ (~e! & g!)) + K[i]! + w[i]!) >>> 0;
      const t2 = ((rotr(a!, 2) ^ rotr(a!, 13) ^ rotr(a!, 22)) + ((a! & b!) ^ (a! & c!) ^ (b! & c!))) >>> 0;
      hh = g; g = f; f = e; e = (d! + t1) >>> 0; d = c; c = b; b = a; a = (t1 + t2) >>> 0;
    }
    const add = [a, b, c, d, e, f, g, hh];
    for (let i = 0; i < 8; i++) h[i] = (h[i]! + add[i]!) >>> 0;
  }
  return [...h].map((x) => x.toString(16).padStart(8, "0")).join("");
}
