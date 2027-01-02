// An in-memory stand-in for the workbench service, for development and tests. It follows the
// service's rules where the interface depends on them: a job's state only moves forward,
// scheduled jobs wait for their start time, run window, dependencies, approval and a free slot
// on their target, and every change is pushed to subscribers as a job event. It computes
// nothing: a finished job returns one of the stored demonstration results in results.json.
import { ApiError, JOB_PAGE_SIZE, REASON_MESSAGE, ServiceUnreachable, SET_PAGE_SIZE } from "../port";
import type { EntryQuery, JobQuery, LinkState, LiveEvent, SetQuery, WorkbenchApi } from "../port";
import { demoChecks, demoHash, demoProposal, demoScript, NO_TEST } from "./clusterSetups";
import type { ClusterSettings, ClusterSetupIn, ClusterSetupOut, ClusterTestIn, ClusterTestOut, ClusterTestScriptOut, SetupProposalOut,
  ApprovalLimits, ApproveIn, ScriptSwitchesOut, EntryPage, HealthOut, HoldOut, JobEntry, SetSummaryOut, JobOut, JobPage, JobState, ArchiveLinkOut, PaperLinkOut, MethodsOut, BasisListOut, BasisCheckOut, NameLookupOut, NameMatch, FetchedFileOut, PrepareIn, PreparedOut, EditorSessionIn, EditorStateOut, CheckOut, DepictIn, DepictOut, SetPage,
  MoveIn, ProjectIn, ProjectOut, ProjectPatch, RebuildOut, RegisterIn, ResultOut, ScaleFactorOut, ScaleFactorsOut, IrAnnotations, IrAnnotationsIn, UvVisAnnotations, UvVisAnnotationsIn, StartMode, StartModeOut, ServiceOut, SetOut, ComparisonOut, SpectrumMatchIn, SpectrumMatchOut, Settings, SettingsPatch, SubmissionIn,
  ProgressOut, SubmissionOut, TargetConfig, TargetOut, TargetPatch, Task, AuthAnswerIn, AuthPromptOut, AutomationKeyIn,
  AutomationSetupOut, ConnectionOut, ImageBuildIn, ImageStateOut, RemoteConfig, SlurmConfig, UnvalidatedCapability,
  UnvalidatedCheckIn, UnvalidatedCheckOut, ScriptFilesOut, ScriptOut, ScriptResultOut, ScriptTemplateOut,
  EnvironmentOut, EnvironmentSetupOut, JobScriptOut, QmmmResultOut, PreparationResultOut, ProteinSystem, QmmmSetup,
  QmmmCheckIn, QmmmCheckOut, PeriodicCheckIn, PeriodicCheckOut, PeriodicResultOut, PeriodicSummaryOut,
  NmrShiftsMatchOut, NmrAnnotationsOut, NmrAnnotationsIn, NmrReferenceOut, NmrSetAverage, NmrSetAnnotationsOut,
  NmrSetAnnotationsIn, NmrSetIn, NmrSetSubmissionOut,
  BarrierTable, ReactionAnnotationsIn, ReactionAnnotationsOut, TsFromScanIn, TsOut, ScanOut, ReactionSetIn, ReactionFromJobsIn,
} from "../types";
import { CUSTOM_SCRIPT_NOTE, demoFinishedScript, demoRunningScript, type MockScript, readScriptTable, SCRIPT_TEMPLATES,
  scriptFromSubmission, scriptProgress, sha256Hex, standInScriptResult } from "./scripts";
import { mockUnvalidated, roughElements } from "./unvalidated";
import { checkPeriodic, elasticComparison, eosComparison, MAGNETIC_NOTE, ordersComparison, periodicComparison, periodicNotes, readPeriodicTable, standInCrystal, standInPeriodicResult, type PeriodicTable } from "./periodic";
import { checkSetup, METAL_NOTE, QMMM_NOTE, qmmmComparison, readProteinTable, standInPreparationResult, standInQmmmResult, standInSystem,
  type ProteinTable } from "./protein";
import { VOIGT } from "../../sets/voigt";
import { nextOpening, parseWindow, windowOpen } from "../../schedule/windows";
import basisJson from "./basis.json";
import methodsJson from "./methods.json";
import { methodDisplay, uvVisDisplay, type UvVisStep } from "./methodDisplay";
import depictionSvg from "./depiction.svg?raw";
import preparedJson from "./prepared.json";
import { zipFiles } from "./zip";
import { frequenciesCsv, moleculeXyz, resultSummaryText, setEnergiesCsv, setSpectraCsv, structuresXyz } from "../../chem/export";
import { scaleModes } from "../../chem/spectrum";
import { commonFactor, startingFactorFor } from "../../chem/startingFactor";
import { compareIsomers, hillFormula, type IsomerInput } from "./isomers";
import { BEST_MARGIN, bestMatch, COMMON_EXPLANATION, matchScore, PEAK_EXPLANATION, SPECTRUM_MATCH_NOTE, TRACE_EXPLANATION,
  type MeasuredInput } from "./spectrumMatch";
import resultsJson from "./results.json";
import { mockBarrierTable, readRoles, scanOut, tsOut, type MockMember, type ReadMember } from "./reactions";
import { EMPTY_NMR_RECORD, mockJobNmr, NMR_VIEWS } from "./nmr";
import { SEED_JOBS, SEED_PROJECTS, SEED_SETS, START } from "./seed";

export { hillFormula };

const RESULTS = resultsJson as unknown as Record<string, ResultOut>;
/** Why a job has no PySCF script, as saved_script/__init__.py words it. */
const STAND_IN_REFUSAL = "the demonstration target wrote stand-in values for this job, and no calculation ran";
const FAILED_REFUSAL = "the job did not complete, so it has no numbers for a script to repeat";
const OTHER_ENGINE_REFUSAL = "it combines OpenMM with the workbench's own code for proteins, which a plain PySCF script does not have";
const PERIODIC_REFUSAL = "it runs the workbench's own code for the forces, the k-points and the dispersion of a crystal, and nobody has written a script that repeats it";
const DEFAULT_REACTION_CHOICES: ReactionAnnotationsOut = { thermo: "rrho", standard_state: "1atm", wigner: false,
  unit: "kj", updated_at: null };
const METHODS = methodsJson as unknown as MethodsOut;
const BASIS_NAMES = basisJson as unknown as [string, string, string][];

const TIKHONOV = "D. S. Tikhonov et al., ChemPhysChem 2024, 25, e202400547, Table 1 (s_abs and s_rel), " +
  "https://doi.org/10.1002/cphc.202400547 (CC BY 4.0); fitted against CCCBDB experimental fundamentals; " +
  "computed with ORCA 5 (Tikhonov et al. 2024, Methods)";
/**
 * The published factors the service offers, keyed by method and basis set: a copy of the entries of
 * src/qchem_workbench/core/data/published_scale_factors.toml.
 */
export const PUBLISHED_FACTORS: Record<string, ScaleFactorOut[]> = {
  "r2scan-3c/def2-mtzvpp": [{ factor: 0.9688, label: "r2SCAN-3c", source: TIKHONOV,
    citation: "Tikhonov et al. 2024", provisional: true, kind: "published" }],
  "b3lyp-d3bj/def2-tzvp": [{ factor: 0.9671, label: "B3LYP, D3BJ, def2-TZVP", source: `${TIKHONOV} (ORCA B3LYP, VWN5 correlation)`,
    citation: "Tikhonov et al. 2024", provisional: true, kind: "published" }],
  "pbe0-d3bj/def2-tzvp": [{ factor: 0.9591, label: "PBE0, D3BJ, def2-TZVP", source: TIKHONOV,
    citation: "Tikhonov et al. 2024", provisional: true, kind: "published" }],
};
/** The service's loose name match (core/basis.py): no case, hyphens, underscores or spaces. */
const basisKey = (name: string) => name.toLowerCase().replace(/[-_ ]/g, "");
const rank = (key: string, wanted: string) => (key === wanted ? 0 : key.startsWith(wanted) ? 1 : 2);
/** The structures the service prepared for these SMILES strings (scripts/make_mock_molecules.py). */
const PREPARED = preparedJson as unknown as Record<string, PreparedOut>;


/** The service's methods text for stand-in results of a set (core/methods_text.py). */
function standInMethods(names: readonly string[]): string {
  const words = ["no", "one", "two", "three", "four", "five", "six", "seven", "eight", "nine", "ten", "eleven", "twelve"];
  const list = names.length === 1 ? names[0]! : `${names.slice(0, -1).join(", ")} and ${names.at(-1)}`;
  const subject = names.length === 1 ? `the molecule ${list}` : `the ${words[names.length] ?? names.length} molecules ${list}`;
  return `The values for ${subject} are stand-in values from the workbench's stub engine. No calculation was run, ` +
    "so they must not be reported as results.";
}

function readme(what: string, files: Record<string, string>): string {
  return [`This archive holds ${what} for a paper, from the demonstration.`, "", "All results are gas-phase values.", "",
    "Every result here holds stand-in values from the workbench's stub engine: no calculation was run, so they must " +
    "not be reported as results.", "", "Files:", "", ...Object.keys(files).sort(), "README.txt"].join("\n") + "\n";
}

/** A ZIP of `files` as a data: link, as the mock's project archive is. */
function paperLink(stem: string, files: Record<string, string>): PaperLinkOut {
  const zip = zipFiles(files);
  let binary = "";
  for (const byte of zip) binary += String.fromCharCode(byte);
  return { url: `data:application/zip;base64,${btoa(binary)}`, filename: `${stem}.zip`, expires_in_seconds: 60,
    files: Object.keys(files).length, bytes: zip.length };
}

/** What the service answers for the SMILES mistakes it explains (chem/smiles_help.py); the browser has no RDKit. */
const NO_FORMULA = { ok: false, formula: null, atoms: null, fragments: 0, looks_like_name: false } as const;
const MOCK_CHECKS: Record<string, CheckOut> = {
  "0": { ...NO_FORMULA, problems: [{ message: "0 is the digit zero, which SMILES reads as a ring number.",
    fix: "For oxygen, type the capital letter O; water is O.", position: 0 }] },
  o: { ...NO_FORMULA, problems: [{ message: "Lowercase o is an oxygen in an aromatic ring, and it has no ring here.",
    fix: "For water, type the capital letter O.", position: 0 }] },
  O2: { ...NO_FORMULA, problems: [{ message: "The 2 after O opens a ring that never closes.",
    fix: "Remove the 2, or add a second 2 where the ring closes, as in C1CCCCC1.", position: 1 }] },
  CCO: { ok: true, formula: "C2H6O", atoms: 9, fragments: 1, problems: [], looks_like_name: false },
  O: { ok: true, formula: "H2O", atoms: 3, fragments: 1, problems: [], looks_like_name: false },
  water: { ...NO_FORMULA, looks_like_name: true, problems: [{
    message: "water reads as a name, and a SMILES string is a line of element symbols.",
    fix: "Look the name up, or type the SMILES string; water is O.", position: 0 }] },
};

const VERSION = "0.12.0";
// The engine image's own version (ENGINE_VERSION in src/qchem_workbench/__init__.py).
const ENGINE_VERSION = "0.13.0";
/** The service's own wording for each start mode, as it gives it on Linux (api/admin.py). */
const START_MODE_HELP: Record<string, string> = {
  none: "The service starts when a command or the workbench window needs it, and stops when the computer restarts.",
  login: "The service starts when you log in. No administrator rights are needed.",
  boot: "Starting at boot needs administrator rights. With Docker Engine, which runs as a system service, " +
    "jobs also run before anyone logs in.",
};
const BOOT_COMMAND = "sudo qcw service install --at-boot";
/** Seconds a job spends in each phase, by task. */
const RUN_SECONDS: Record<Task, number> = { "single-point": 20, opt: 45, freq: 60, "opt-freq": 90, ts: 120, scan: 120 };
const SUBMIT_SECONDS = 3;
/** How long a mock script job runs before the stand-in engine's result is written. */
const SCRIPT_RUN_SECONDS = 120;
const LATE_SECONDS = 120;
const PROVISIONAL = ["device", "grid_level", "method", "opt_convergence", "opt_max_steps",
  "optimizer", "pressure_pa", "scf_conv_tol", "scf_max_cycle", "symmetry_tolerance_bohr",
  "temperature_k"];
/** The UV-Vis step's settings a real job lists as provisional when it leaves the step at its defaults (core/calculation.py,
 *  provisional_defaults): the shared ones, then the gas phase itself when no solvent is named, or the PCM settings when one is.
 *  mockApi.test.ts checks both lists against tests/fixtures/uvvis-provisional.json, made from the service. */
const UV_VIS_PROVISIONAL = ["uv_vis.approximation", "uv_vis.basis", "uv_vis.conv_tol", "uv_vis.density_fitting",
  "uv_vis.ecp", "uv_vis.extra_states", "uv_vis.grid_level", "uv_vis.max_cycle", "uv_vis.max_states", "uv_vis.method",
  "uv_vis.scf_conv_tol", "uv_vis.scf_max_cycle", "uv_vis.spin", "uv_vis.states"];
const UV_VIS_GAS_PROVISIONAL = ["uv_vis.solvent"];
const UV_VIS_PCM_PROVISIONAL = ["uv_vis.pcm_discretisation", "uv_vis.pcm_lebedev_order", "uv_vis.pcm_radii", "uv_vis.solvation",
  "uv_vis.solvent_model"];

/** The UV-Vis keys a job lists as provisional, from its step's one-line summary ("... in ethanol" names a solvent). */
export function uvVisProvisional(display: string | null | undefined): string[] {
  if (!display) return [];
  return [...UV_VIS_PROVISIONAL, ...(display.includes(" in ") ? UV_VIS_PCM_PROVISIONAL : UV_VIS_GAS_PROVISIONAL)];
}
const TERMINAL: JobState[] = ["finished", "failed", "cancelled"];
const ACTIVE: JobState[] = ["submitted", "running"];

export interface Clock {
  now(): number;
}

const DEMO_FINGERPRINT = "SHA256:demonstration-host-key-not-a-real-fingerprint";
const DEMO_KEY = "ssh-ed25519 AAAAC3NzaC1lZDI1NTE5AAAAIDemonstrationKeyNotARealKey00000000 " +
  "qchem-workbench automation";
/** The university cluster's device-code sign-in as the service relays it (docs/evidence/cluster-login-no-capacity-2026-11-26.txt). */
export const DEMO_DEVICE_URL = "https://cilogon.org/device/?user_code=AAA-BBB-CCC";
const DEMO_DEVICE_TEXT = "Authenticate at\n-----------------\n" + DEMO_DEVICE_URL +
  "\n-----------------\nWaiting for user authentication...";

/** How the mock's remote target logs in: a password and a Duo code, or the university cluster's CILogon
 *  device code followed by a login pod that Slurm starts when it has room. */
export type DemoLoginFlow = "password" | "cilogon";
/** For the CILogon flow: whether Slurm has room for the login pod. */
export type DemoPodCapacity = "granted" | "waiting" | "none";

interface MockRemote {
  interactive: ConnectionOut["interactive"];
  automation: ConnectionOut["automation"];
  steps: ("host_key" | "password" | "duo" | "device")[];
  prompt: AuthPromptOut | null;
  trusted: boolean;
  connectedSince: string | null;
  lastChecked: string | null;
  lastError: string | null;
  image: ImageStateOut;
  flow: DemoLoginFlow;
  capacity: DemoPodCapacity;
  pod: ConnectionOut["login_pod"];
  automationCheck: ConnectionOut["automation_check"];
  /** The cluster's own software (runtime cluster): checked once connected, ready after the setup. */
  // madeWith: how the demonstration ~/quachem/env was made, as the check reads it from its base Python.
  env: { checked: boolean; ready: boolean; madeWith: "cluster" | "uv" | null; setup: EnvironmentSetupOut };
}

/** The demonstration cluster's setup commands, as remote/environment.py proposes them on a cluster with a wheel collection. */
export const DEMO_SETUP_COMMANDS = [
  "module load python/3.12.4 scipy-stack",
  "python3 -m venv --clear /home/clg_demo/quachem/env",
  "source /home/clg_demo/quachem/env/bin/activate",
  "pip install --no-index pyscf geometric pyscf-dispersion pydantic basis-set-exchange dftd4",
];

/** The demonstration cluster's uv setup commands, as remote/environment.py proposes them on x86_64 with curl. */
export const DEMO_UV_SETUP_COMMANDS = [
  "mkdir -p /home/clg_demo/quachem/bin",
  "curl -fsSL -o /home/clg_demo/quachem/bin/uv-x86_64-unknown-linux-gnu.tar.gz https://github.com/astral-sh/uv/releases/download/0.13.15/uv-x86_64-unknown-linux-gnu.tar.gz",
  "echo '0bfe1e1319fcf977189b2cae1e39de6525f9412714a580b5c6d209d03e7dceab  /home/clg_demo/quachem/bin/uv-x86_64-unknown-linux-gnu.tar.gz' | sha256sum -c -",
  "tar -xzf /home/clg_demo/quachem/bin/uv-x86_64-unknown-linux-gnu.tar.gz -C /home/clg_demo/quachem/bin --strip-components=1",
  "rm /home/clg_demo/quachem/bin/uv-x86_64-unknown-linux-gnu.tar.gz",
  "export UV_PYTHON_INSTALL_DIR=/home/clg_demo/quachem/python UV_CACHE_DIR=/home/clg_demo/quachem/cache UV_NO_CONFIG=1",
  "/home/clg_demo/quachem/bin/uv venv --managed-python --python 3.12 --clear /home/clg_demo/quachem/env",
  "/home/clg_demo/quachem/bin/uv pip install --python /home/clg_demo/quachem/env --require-hashes --no-deps -r /home/clg_demo/quachem/runner/0.8.0/locks/build.lock",
  "/home/clg_demo/quachem/bin/uv pip install --python /home/clg_demo/quachem/env --require-hashes --no-deps --no-build-isolation -r /home/clg_demo/quachem/runner/0.8.0/locks/requirements.lock",
  "/home/clg_demo/quachem/bin/uv cache clean",
];

export function slurmSettings(): SlurmConfig {
  return { partition: "compute", account: null, time_limit: "24:00:00", mem_per_job: "16G",
    gpus_per_job: 0, gpu_type: null, mail: null, extra_directives: [], delayed_handover: "early" };
}

export function remoteSettings(host: string, username: string, slurm: SlurmConfig | null): RemoteConfig {
  return { connection: "ssh", host, port: 22, username, identity_file: null, use_agent: true, use_ssh_config: true,
    remote_root: `/home/${username}/scratch/qcw`, runtime: slurm ? "cluster" : "docker",
    image: null, image_variant: "auto", modules: [], environment: null, environment_kind: "venv", setup: "cluster", engine_module: null, isolate_network: true, auto_reconnect: false, poll_seconds: 120,
    max_poll_seconds: 600, command_timeout_seconds: 60, max_output_mb: 512, slurm, automation: null };
}

/** The service's own words for a login pod (remote/loginflow.py), for partition login and reason Resources. */
export function podMessage(host: string, state: "waiting" | "unavailable"): string {
  return state === "waiting"
    ? `Signed in. ${host} is waiting for login pod capacity in Slurm partition 'login' (Slurm reason: Resources). ` +
      "The login goes on by itself once Slurm starts the pod, which can take minutes; jobs already on the cluster keep running."
    : `Your sign-in to ${host} worked, but there is no login pod capacity now: no capacity is available in Slurm ` +
      "partition 'login' (Slurm reason: Resources). This is not a problem with your password or code. Connect again in a few minutes.";
}

interface MockJob {
  out: JobOut;
  result: string;
  atoms: number;
  phaseSince: number;
  /** The job's input has a [calculation.uv_vis] section, so it plans the excited_states stage. */
  uvVis: boolean;
  /** A script job's script, inputs, files, log and result. */
  script?: MockScript;
  /** The structure a script job reads, when it has a molecule. */
  structure?: { elements: string[]; coordinates_angstrom: [number, number, number][] } | null;
  /** A protein preparation or QM/MM job's table, its stand-in result once it finishes, and its system. */
  protein?: { table: ProteinTable; metal: boolean; prepared: boolean;
    result: QmmmResultOut | PreparationResultOut | null; system: ProteinSystem };
  /** A periodic job's crystal and settings, and its stand-in result once it finishes. */
  periodic?: { summary: PeriodicSummaryOut; result: PeriodicResultOut | null };
}

interface MockSet {
  set_id: string;
  project_id: string;
  name: string;
  created_at: string;
  route: "cli" | "interface";
  actor: string | null;
  job_ids: string[];
  set_kind?: "plain" | "nmr" | "reaction" | "equation-of-state" | "elastic-constants" | "magnetic-orders";
  /** A reaction set's saved choices, and its jobs with their roles. */
  reaction?: ReactionAnnotationsOut;
  members?: MockMember[];
}

export interface MockOptions {
  clock?: Clock;
  /** "demo" starts with the jobs in seed.ts; "empty" starts with one empty project. */
  seed?: "demo" | "empty";
}

const iso = (ms: number) => new Date(ms).toISOString().replace(".000Z", "Z");

function slug(text: string): string {
  return text.toLowerCase().replace(/[^a-z0-9]+/g, "-").replace(/^-|-$/g, "") || "project";
}

/** The names and task of an input built by submit/jobInput.ts. */
export interface SubmittedMolecule { name: string; smiles: string | null; xyz: string | null; charge: number | null; atoms: number }

export function readSubmittedInput(text: string, script = false): { task: Task; method: string | null;
  basis: string | null; uvVis: boolean; uvVisStep: UvVisStep | null; uvVisDisplay: string | null; nmr: boolean;
  molecules: SubmittedMolecule[] } {
  const value = (line: string) => JSON.parse(line.slice(line.indexOf("=") + 1).trim()) as unknown;
  let task: Task = "single-point";
  let method: string | null = null;
  let basis: string | null = null;
  const molecules: SubmittedMolecule[] = [];
  let uvVis = false;
  let nmr = false;
  const step: UvVisStep = {};
  // The section a line belongs to, so that the UV-Vis step's method and basis are not read as
  // the ground state's.
  let section = "";
  for (const raw of text.split("\n")) {
    const line = raw.trim();
    if (line.startsWith("[")) section = line;
    if (line === "[calculation.uv_vis]") uvVis = true;
    if (line === "[calculation.nmr]") nmr = true;
    if (line === "[[molecule]]") molecules.push({ name: "", smiles: null, xyz: null, charge: null, atoms: 1 });
    const current = molecules[molecules.length - 1];
    const ground = section === "[calculation]" || section === "";
    if (section === "[calculation.uv_vis]") {
      for (const key of ["method", "basis", "approximation", "states", "spin", "solvent", "min_wavelength_nm"] as const) {
        if (line.startsWith(`${key} =`)) Object.assign(step, { [key]: value(line) });
      }
    }
    if (ground && line.startsWith("task =")) task = value(line) as Task;
    else if (ground && line.startsWith("method =")) method = value(line) as string;
    else if (ground && line.startsWith("basis =")) basis = value(line) as string;
    else if (current && line.startsWith("name =")) current.name = value(line) as string;
    else if (current && line.startsWith("smiles =")) current.smiles = value(line) as string;
    else if (current && line.startsWith("charge =")) current.charge = value(line) as number;
    else if (current && line.startsWith("xyz =")) {
      current.xyz = value(line) as string;
      current.atoms = current.xyz.split("\n").filter((l) => l.trim().split(/\s+/).length >= 4).length;
    }
  }
  if (molecules.length === 0 && !script) {
    throw new ApiError(422, "the job input needs at least one [[molecule]] entry");
  }
  return { task, method, basis, uvVis, uvVisStep: uvVis ? step : null, uvVisDisplay: uvVis ? uvVisDisplay(step) : null, nmr,
    molecules };
}

/** The notes a molecule of a submitted input would carry (mockUnvalidated). */
function inputNotes(input: ReturnType<typeof readSubmittedInput>, molecules: readonly SubmittedMolecule[]): UnvalidatedCapability[] {
  const read = molecules.map((m) => roughElements(m));
  return mockUnvalidated({ task: input.task, method: input.method, basis: input.basis, uvVis: input.uvVisStep, nmr: input.nmr,
    elements: read.flatMap((r) => r.elements), charges: read.map((r, i) => molecules[i]!.charge ?? r.charge),
    atomCounts: read.map((r) => r.elements.length) });
}

/** The fields of a script job's JobOut (api/models.py, job_out): no task, method or basis, the script's summary,
 *  the time limit among the provisional defaults when the input left it out, and the custom-script note. */
function scriptFields(script: MockScript): Partial<JobOut> {
  return { kind: "script", task: null, method: null, basis: null, method_display: null, uv_vis_display: null,
    script: { name: script.name, sha256: script.sha256, device: script.device, inputs: script.inputs.map((i) => i.name),
      time_limit_minutes: script.timeLimitMinutes },
    provisional_defaults: script.defaultLimit ? ["time_limit_minutes"] : [], unvalidated: [CUSTOM_SCRIPT_NOTE] };
}

/** The structure a script reads from a submitted molecule: its XYZ text, or none for a SMILES string the mock cannot build. */
function roughStructure(m: SubmittedMolecule): MockJob["structure"] {
  if (m.xyz === null) return null;
  const rows = m.xyz.split(/\r?\n/).map((l) => l.trim().split(/\s+/)).filter((p) => p.length >= 4);
  return { elements: rows.map((p) => p[0]!),
    coordinates_angstrom: rows.map((p) => [Number(p[1]), Number(p[2]), Number(p[3])] as [number, number, number]) };
}

/** Which stored result a submitted molecule finishes with. */
function resultFor(smiles: string | null): string {
  const known: Record<string, string> = { O: "job-water", "CC=O": "job-acetaldehyde",
    "C=CO": "job-vinyl-alcohol", C1CO1: "job-oxirane" };
  return (smiles !== null && known[smiles]) || "job-water";
}

/** A finished job's minimum marking, from its result's summary, as the service records it. */
const THRESHOLDS = { energy_hartree: 1e-6, rms_gradient_hartree_per_bohr: 3e-4, max_gradient_hartree_per_bohr: 4.5e-4,
  rms_displacement_angstrom: 1.2e-3, max_displacement_angstrom: 1.8e-3 };
const STAGE_SUMMARY: Record<ProgressOut["stage"], string> = { scf: "SCF on the starting structure",
  optimisation: "optimisation: SCF and gradient on the starting structure", final_scf: "SCF on the optimised structure",
  hessian: "frequencies (Hessian)", ir_intensities: "IR intensities", excited_states: "UV-Vis excited states",
  nmr: "NMR shieldings", script: "running your script", ts_hessian: "Hessian at the transition-state guess",
  ts_search: "transition-state search", irc: "reaction path (IRC) in both directions",
  irc_ends: "optimisation of the reaction path's ends", scan: "relaxed scan",
  relaxation: "relaxation: SCF, forces and stress on the starting structure", bands: "band structure",
  band_gap_step: "hybrid band-gap step" };
const OPT_STEPS = 6;

/** The stages each task runs, in the runner's order (core/progress.py, planned_stages). */
const PLANNED: Record<Task, ProgressOut["stage"][]> = { "single-point": ["scf"], opt: ["optimisation", "final_scf"],
  freq: ["scf", "hessian", "ir_intensities"], "opt-freq": ["optimisation", "final_scf", "hessian", "ir_intensities"],
  ts: ["ts_hessian", "ts_search", "final_scf", "hessian", "ir_intensities", "irc", "irc_ends"], scan: ["scan"] };

/** The stages a job runs: its task's, then "excited_states" when its input has a UV-Vis step. */
const planned = (task: Task, uvVis: boolean): ProgressOut["stage"][] =>
  uvVis ? [...PLANNED[task], "excited_states"] : PLANNED[task];

/** The progress a running job reports `elapsed` ms after it started running at `startedMs`, as
 *  the service's runner would: each stage of its task in turn, with six optimisation steps whose
 *  energy and gradient fall towards the stored result. The summary follows core/progress.py's
 *  wording, and the stage times and energies follow the trail the service keeps. */
function mockProgress(task: Task, elapsed: number, finalEnergy: number, startedMs: number,
                      uvVis = false): ProgressOut {
  const stages: { stage: ProgressOut["stage"]; step: number | null }[] = [];
  if (task === "opt" || task === "opt-freq") {
    stages.push({ stage: "optimisation", step: null }, ...Array.from({ length: OPT_STEPS }, (_, i) =>
      ({ stage: "optimisation" as const, step: i + 1 })), { stage: "final_scf", step: null });
  } else stages.push({ stage: "scf", step: null });
  if (task === "freq" || task === "opt-freq") stages.push({ stage: "hessian", step: null }, { stage: "ir_intensities", step: null });
  if (uvVis) stages.push({ stage: "excited_states", step: null });
  const slot = (RUN_SECONDS[task] * 1000) / stages.length;
  const index = Math.min(stages.length - 1, Math.floor(elapsed / slot));
  const { stage, step } = stages[index]!;
  const first = stages.findIndex((s) => s.stage === stage);
  const energyAt = (n: number) => finalEnergy + 0.02 * 0.25 ** (n - 1);
  const stepsDone = stages.slice(0, index + 1).filter((s) => s.step !== null).length;
  const trail = { stage_index: planned(task, uvVis).indexOf(stage) + 1, stage_count: planned(task, uvVis).length,
    stage_started_at: iso(startedMs + first * slot), job_started_at: iso(startedMs),
    measured_at: iso(startedMs + elapsed),
    energies_hartree: Array.from({ length: stepsDone }, (_, i) => energyAt(i + 1)) };
  const at = iso(startedMs + index * slot);
  const none = { step, energy_hartree: null, energy_change_hartree: null, max_gradient_hartree_per_bohr: null,
    rms_gradient_hartree_per_bohr: null, thresholds: null };
  if (step === null) return { stage, ...none, at, summary: STAGE_SUMMARY[stage], ...trail };
  const energy = energyAt(step);
  const change = step > 1 ? energy - energyAt(step - 1) : null;
  const gmax = 0.05 * 0.3 ** (step - 1);
  const sci = (x: number) => Math.abs(x).toExponential(1);
  const summary = `optimisation step ${step}: energy ${energy.toFixed(4)} hartree` +
    (change === null ? "" : `, ${change < 0 ? "down" : "up"} ${sci(change)}`) + `; max gradient ${sci(gmax)}`;
  return { stage, step, energy_hartree: energy, energy_change_hartree: change, max_gradient_hartree_per_bohr: gmax,
    rms_gradient_hartree_per_bohr: gmax * 0.6, thresholds: THRESHOLDS, at, summary, ...trail };
}

function minimumMarking(out: ResultOut): Pick<JobOut, "is_minimum" | "imaginary_count"> {
  return out.summary.status === "completed"
    ? { is_minimum: out.summary.is_minimum, imaginary_count: out.summary.imaginary_count }
    : { is_minimum: null, imaginary_count: null };
}

const pubchemMatch = (cid: number, title: string, smiles: string, formula: string): NameMatch => ({
  cid, title, smiles, formula, charge: 0, url: `https://pubchem.ncbi.nlm.nih.gov/compound/${cid}`,
  attribution: `Structure from PubChem (National Library of Medicine), compound ${cid}` });

/** What the demonstration's name lookup answers, in PubChem's order; "ethanol" has two compounds. */
const MOCK_COMPOUNDS: Record<string, NameMatch[]> = {
  acetaldehyde: [pubchemMatch(177, "Acetaldehyde", "CC=O", "C2H4O")],
  ethanol: [pubchemMatch(702, "Ethanol", "CCO", "C2H6O"), pubchemMatch(6432036, "Ethanol-d", "[2H]OCC", "C2H6O")],
};

export class MockWorkbench implements WorkbenchApi {
  readonly kind = "mock" as const;
  private readonly clock: Clock;
  private projectList: ProjectOut[] = [];
  private jobsById = new Map<string, MockJob>();
  /** The researcher's IR data saved with each job, as researcher/ir.json holds it in the service. */
  private irRecords = new Map<string, IrAnnotations>();
  private uvVisRecords = new Map<string, UvVisAnnotations>();
  private nmrRecords = new Map<string, NmrAnnotationsOut>();
  private nmrSetRecords = new Map<string, NmrSetAnnotationsOut>();
  private setsById = new Map<string, MockSet>();
  private targetConfigs = new Map<string, TargetConfig>();
  private unavailable = new Map<string, string>();
  private unchecked = new Set<string>();
  private rebuilding = false;
  private editorSessions = 0;
  /** When each target was last asked (ms), and which targets have a check under way. */
  private checkedAt = new Map<string, number>();
  private checking = new Set<string>();
  private currentSettings: Settings;
  /** True simulates an administrator's policy file that requires the approval of agent scripts. */
  policyForcesAgentApproval = false;
  /** True simulates an administrator's policy file that switches script jobs off. */
  policySwitchesScriptsOff = false;
  private listeners = new Set<(event: LiveEvent) => void>();
  private seq = 0;
  private counter = 0;
  private link: LinkState | "down" = "open";
  private remotes = new Map<string, MockRemote>();
  /** Clusters that are being set up from their address: known to the logins, and not targets. */
  private setups = new Map<string, { config: TargetConfig; checkedAt: string | null; test: ClusterTestOut }>();
  private startedAt: number;

  constructor(options: MockOptions = {}) {
    this.clock = options.clock ?? { now: () => Date.now() };
    this.startedAt = this.clock.now();
    for (const name of ["local", "stub"]) this.checkedAt.set(name, this.startedAt);
    this.targetConfigs.set("local", { name: "local", kind: "local-docker", max_concurrent: 1,
      cpus_per_job: null, gpu_devices: null, jobs_per_gpu: 1, gpu_memory_gb: null, run_windows: [], min_free_disk_mb: 1024,
      engine: "real", remote: null });
    // The service's demonstration target: the stub engine, which writes stand-in results.
    this.targetConfigs.set("stub", { name: "stub", kind: "stub", max_concurrent: 4,
      cpus_per_job: null, gpu_devices: null, jobs_per_gpu: 1, run_windows: [], min_free_disk_mb: 0,
      engine: "real", remote: null });
    this.currentSettings = {
      schema_version: 1, port: 8765, engine_image: `qcw-engine:${ENGINE_VERSION}`, projects_root: null,
      start_mode: "login", name_lookup: true, script_jobs: true, agent_script_approval: true,
      approval: { max_jobs_per_submission: 20, max_atoms: 50, targets_requiring_approval: [], scripts_from_cli: false },
      notifications: { desktop: true, email: null,
        kinds: ["job_finished", "job_failed", "job_cancelled", "set_ended", "approval_needed"] },
    };
    // A demonstration Slurm target on the stub engine: it logs in through a host-key prompt, a
    // password prompt and a Duo prompt, as a cluster with MFA does (spec section 3).
    this.targetConfigs.set("hpc", { name: "hpc", kind: "slurm", engine: "stub",
      max_concurrent: 4, cpus_per_job: 8, gpu_devices: null, jobs_per_gpu: 1, run_windows: [],
      min_free_disk_mb: 1024, remote: remoteSettings("hpc.example.org", "clg_demo", slurmSettings()) });
    this.remotes.set("hpc", this.newRemote(this.targetConfigs.get("hpc")!));
    this.checkedAt.set("hpc", this.startedAt);
    if ((options.seed ?? "demo") === "demo") this.seedDemo();
    else this.projectList.push({ ...SEED_PROJECTS[0]!, created_at: iso(this.clock.now()) });
  }

  // Controls for development and tests ----------------------------------------------------

  /** Make a remote target log in through the university cluster's CILogon device code and login pod, or through
   *  a password and Duo; capacity says whether Slurm has room for the login pod. */
  demoLoginFlow(name: string, flow: DemoLoginFlow, capacity: DemoPodCapacity = "granted"): void {
    Object.assign(this.remote(name), { flow, capacity });
  }

  /** Slurm finds room for a login pod that waits (granted), or gives up (none). */
  demoPodCapacity(name: string, capacity: "granted" | "none"): void {
    const r = this.remote(name);
    r.capacity = capacity;
    if (r.pod === "waiting") this.finishPod(name, r);
  }

  /** Run the scheduler once: start, advance and finish jobs whose time has come. */
  tick(): void {
    const now = this.clock.now();
    for (const job of this.sortedQueue()) {
      this.decide(job, now);
    }
    for (const job of this.jobsById.values()) {
      const o = job.out;
      if (this.unavailable.has(o.target) && ACTIVE.includes(o.state)) {
        if (o.confirmed_current) this.update(job, { confirmed_current: false, confirmation: "target_unreachable" });
        continue;
      }
      if (!o.confirmed_current && !TERMINAL.includes(o.state)) {
        this.update(job, { confirmed_current: true, confirmation: "current", last_confirmed_at: iso(now) });
      }
      if (job.script) {
        this.tickScript(job, now);
        continue;
      }
      if (job.protein) {
        this.tickProtein(job, now);
        continue;
      }
      if (job.periodic) {
        this.tickPeriodic(job, now);
        continue;
      }
      const task = o.task;
      if (task === null) continue;
      if (o.state === "submitted" && now - job.phaseSince >= SUBMIT_SECONDS * 1000) {
        this.moveTo(job, "running", now);
      } else if (o.state === "running" &&
                 now - job.phaseSince >= RUN_SECONDS[task] * 1000) {
        const result = RESULTS[job.result]!;
        this.moveTo(job, "finished", now, { outcome: result.result.status,
          result_available: true, ...minimumMarking(result) });
      } else if (o.state === "running") {
        // Like the service: new progress goes out as a progress event, with no job event.
        const progress = mockProgress(task, now - job.phaseSince,
          RESULTS[job.result]!.result.energy_hartree ?? -76.0, job.phaseSince, job.uvVis);
        if (progress.summary !== o.progress?.summary) {
          job.out = { ...o, progress };
          this.seq += 1;
          this.emit({ kind: "progress", id: `mock:${this.seq}`, jobId: o.job_id, progress: structuredClone(progress) });
        }
      }
    }
  }

  /** A script job runs for SCRIPT_RUN_SECONDS with one progress message, then finishes with the stand-in result. */
  private tickScript(job: MockJob, now: number): void {
    const o = job.out;
    const script = job.script!;
    if (o.state === "submitted" && now - job.phaseSince >= SUBMIT_SECONDS * 1000) {
      this.moveTo(job, "running", now);
      this.update(job, { progress: scriptProgress(iso(now), iso(now), script.message ?? null) });
    } else if (o.state === "running" && now - job.phaseSince >= SCRIPT_RUN_SECONDS * 1000) {
      const started = o.history.find((h) => h.state === "running")?.at ?? iso(job.phaseSince);
      script.result = standInScriptResult(o.job_id, script, o.target, o.route, o.actor, started, iso(now), job.structure ?? null);
      this.moveTo(job, "finished", now, { outcome: "completed", result_available: true });
    }
  }

  /** Simulate an agent submitting a script with `qcw run`: it waits for approval while the approval of agent scripts is on. */
  submitScriptFromCommandLine(actor: string, name = "agent_check.py", project = "prj-teaching"): SubmissionOut {
    const text = `import qcw_script as qcw\n\nqcw.report_value("Answer", 42)\n`;
    const script = scriptFromSubmission({ file: name, inputs: [], device: "cpu", timeLimitMinutes: null },
      { [name]: btoa(text) });
    const switches = this.scriptSwitches();
    const reasons = [
      ...(switches.agent_script_approval !== "off" ? [`a script submitted by '${actor}' always needs your approval`] : []),
      ...(this.currentSettings.approval.scripts_from_cli ? ["scripts from the command line always need approval"] : []),
    ];
    const out = this.create({ project_id: project, task: null, script,
      molecules: [{ name: name.replace(/\.py$/, ""), result: "", atoms: 0, structure: null }],
      route: "cli", actor, approval_reasons: [], submission_reasons: reasons, target: "stub",
      not_before: null, after: [], priority: 0, set_name: null,
      approval_skipped: reasons.length === 0 && switches.agent_script_approval === "off" ? "agent_script_approval_off" : null });
    this.tick();
    return out;
  }

  /** Simulate the command line (an agent) submitting jobs, held when they exceed the limits. */
  submitFromCommandLine(actor: string, molecules: { name: string; atoms: number }[],
                        project = "prj-teaching"): SubmissionOut {
    // As the service does (jobs/approval.py): each job names only its own reason, and the
    // submission's reason is given once for the submission.
    const limits = this.currentSettings.approval;
    const submission: string[] = molecules.length > limits.max_jobs_per_submission
      ? [`${molecules.length} jobs in one submission is above the limit of ${limits.max_jobs_per_submission}`] : [];
    const unit = limits.max_atoms === 1 ? "atom" : "atoms";
    const out = this.create({ project_id: project, molecules: molecules.map((m) => ({
      name: m.name, result: "job-water", atoms: m.atoms,
      reasons: m.atoms > limits.max_atoms ? [`a molecule with ${m.atoms} atoms is above the limit of ${limits.max_atoms} ${unit}`] : [] })),
      task: "opt", route: "cli", actor, approval_reasons: [], submission_reasons: submission, target: "local",
      not_before: null, after: [], priority: 0, set_name: null });
    this.tick();
    return out;
  }

  /** Start a check of a target: GET /targets keeps its last known state and says checking is true. */
  startTargetCheck(name: string): void {
    if (!this.targetConfigs.has(name)) throw new Error(`there is no compute target named '${name}'`);
    this.checking.add(name);
    this.emitTarget(name);
  }

  /** Mark a target unreachable (for example, Docker Desktop stopped) or reachable again. The
   *  answer ends any check under way, as the service's "target" event does. */
  /** The service has just started and has not yet checked this target (TargetOut.available is null). */
  setTargetUnchecked(name: string, unchecked = true): void {
    if (unchecked) this.unchecked.add(name);
    else this.unchecked.delete(name);
  }

  /** The service is rebuilding its job index after an unclean stop: it answers 503 not_ready. */
  setRebuildingIndex(on: boolean): void {
    this.rebuilding = on;
  }

  setTargetAvailable(name: string, available: boolean, reason = "Docker Desktop is not running"): void {
    if (available) this.unavailable.delete(name);
    else this.unavailable.set(name, reason);
    this.checking.delete(name);
    this.checkedAt.set(name, this.clock.now());
    this.emitTarget(name);
    this.tick();
    for (const job of this.jobsById.values()) {
      if (job.out.target === name) this.emitJob(job.out);
    }
  }

  /** Simulate the browser's link to the service: open, retrying, signed out or down. */
  setLink(state: LinkState | "down"): void {
    this.link = state;
    this.emit({ kind: "link", state: state === "down" ? "retrying" : state });
    if (state === "open") this.emit({ kind: "resync" });
  }

  // WorkbenchApi --------------------------------------------------------------------------

  async health(): Promise<HealthOut> {
    this.reachable();
    return { status: "ok", version: VERSION, instance: "mock-instance" };
  }

  async service(): Promise<ServiceOut> {
    this.ready(true);
    const busy = [...this.jobsById.values()].some((j) =>
      j.out.state === "queued" || ACTIVE.includes(j.out.state));
    return { version: VERSION, pid: 4242, port: 8765, url: "http://127.0.0.1:8765",
      started_at: iso(this.startedAt), code_dir: "/home/researcher/qchem-workbench-src/src/qchem_workbench",
      reconciled: true, rebuilding_index: this.rebuilding,
      sleep: busy ? "sleep is prevented while jobs are queued or running"
        : "sleep is allowed: no job is queued or running",
      notifications: "desktop notifications are on", storage_problem: null,
      unavailable_targets: Object.fromEntries(this.unavailable),
      default_projects_folder: "/home/researcher/qchem-workbench", scripts: this.scriptSwitches() };
  }

  private scriptSwitches(): ScriptSwitchesOut {
    const state = this.policyForcesAgentApproval ? "forced_by_policy"
      : this.currentSettings.agent_script_approval ? "on" : "off";
    const scripts = this.policySwitchesScriptsOff ? "off_by_policy"
      : this.currentSettings.script_jobs ? "on" : "off";
    return { script_jobs: scripts, agent_script_approval: state, policy_problem: null };
  }

  /** Check that the approval of agent scripts may be turned off, as the service does for this window. */
  private checkAgentApprovalOff(): void {
    if (this.policyForcesAgentApproval) {
      throw new ApiError(409, "The administrator of this computer requires the approval of scripts that agents " +
        "submit, so it cannot be turned off.", "agent_script_approval_forced_by_policy");
    }
  }

  async setScriptJobs(enabled: boolean): Promise<ScriptSwitchesOut> {
    this.ready();
    if (enabled && this.policySwitchesScriptsOff) {
      throw new ApiError(409, "The administrator of this computer switched script jobs off, so they cannot be " +
        "switched on.", "script_jobs_off_by_policy");
    }
    this.currentSettings = { ...this.currentSettings, script_jobs: enabled };
    return this.scriptSwitches();
  }

  async setAgentScriptApproval(enabled: boolean): Promise<ScriptSwitchesOut> {
    this.ready();
    if (!enabled) this.checkAgentApprovalOff();
    this.currentSettings = { ...this.currentSettings, agent_script_approval: enabled };
    return this.scriptSwitches();
  }

  async projects(): Promise<ProjectOut[]> {
    this.ready();
    return this.projectList.map((p) => this.withCounts(p));
  }

  async createProject(body: ProjectIn): Promise<ProjectOut> {
    this.ready();
    if (this.projectList.some((p) => p.name === body.name)) {
      throw new ApiError(409, `a project named ${body.name} already exists`);
    }
    const project: ProjectOut = { project_id: this.id("prj"), name: body.name,
      path: body.path ?? `/home/researcher/qchem-workbench/${slug(body.name)}`, created_at: iso(this.clock.now()),
      route: "interface", actor: null, available: true, job_count: 0, set_count: 0 };
    this.projectList.push(project);
    this.seq += 1;
    this.emit({ kind: "project", id: `mock:${this.seq}`, project: structuredClone(project) });
    return structuredClone(project);
  }

  async registerProject(body: RegisterIn): Promise<ProjectOut> {
    this.ready();
    const name = body.path.split(/[\\/]/).filter(Boolean).pop() ?? "project";
    return this.createProject({ name, path: body.path });
  }

  async project(project: string): Promise<ProjectOut> {
    this.ready();
    return this.withCounts(this.findProject(project));
  }

  async renameProject(project: string, body: ProjectPatch): Promise<ProjectOut> {
    this.ready();
    const found = this.findProject(project);
    if (this.projectList.some((p) => p.project_id !== found.project_id && p.name.toLowerCase() === body.name.toLowerCase())) {
      throw new ApiError(409, `a project named ${body.name} already exists`);
    }
    found.name = body.name;
    for (const job of this.jobsById.values()) {
      if (job.out.project_id === found.project_id) job.out = { ...job.out, project_name: body.name };
    }
    this.seq += 1;
    const out = this.withCounts(found);
    this.emit({ kind: "project", id: `mock:${this.seq}`, project: out });
    return out;
  }

  async submit(body: SubmissionIn): Promise<SubmissionOut> {
    this.ready();
    const project = this.findProject(body.project);
    const periodic = readPeriodicTable(body.input_toml, body.script_files ?? {});
    if (periodic !== null) return this.submitPeriodic(body, project.project_id, periodic);
    const protein = readProteinTable(body.input_toml);
    if (protein !== null) return this.submitProtein(body, project.project_id, protein);
    const table = readScriptTable(body.input_toml);
    if (table !== null) return this.submitScript(body, project.project_id, table);
    if (Object.keys(body.script_files ?? {}).length > 0) {
      throw new ApiError(422, "the job input: script_files were sent, but the job input has no [script] table");
    }
    const input = readSubmittedInput(body.input_toml);
    if (!this.targetConfigs.has(body.target ?? "local")) {
      throw new ApiError(404, `there is no compute target named '${body.target}'`);
    }
    for (const dep of body.after ?? []) {
      if (!this.jobsById.has(dep) && !this.setsById.has(dep)) {
        throw new ApiError(404, `there is no job or job set ${dep} in this project`);
      }
    }
    const out = this.create({ project_id: project.project_id, task: input.task,
      molecules: input.molecules.map((m) => ({ name: m.name, result: resultFor(m.smiles),
        atoms: m.atoms, unvalidated: inputNotes(input, [m]) })),
      route: "interface", actor: null, approval_reasons: [], target: body.target ?? "local",
      not_before: body.not_before ?? null, after: body.after ?? [],
      priority: body.priority ?? 0, set_name: body.set_name ?? null,
      method: input.method, basis: input.basis, uvVis: input.uvVis, uvVisDisplay: input.uvVisDisplay });
    this.tick();
    return { ...out, jobs: out.jobs.map((j) => structuredClone(this.jobsById.get(j.job_id)!.out)) };
  }

  /** A [periodic] submission: one job per crystal, or three for an adsorption energy. */
  private submitPeriodic(body: SubmissionIn, projectId: string, table: PeriodicTable): SubmissionOut {
    if (!this.targetConfigs.has(body.target ?? "local")) throw new ApiError(404, `there is no compute target named '${body.target}'`);
    const orders = table.jobs.length > 1 && table.jobs.every((p) => p.magnetism?.order);
    const out = this.create({ project_id: projectId, task: null, route: "interface", actor: null, approval_reasons: [],
      molecules: table.jobs.map((p) => ({ name: p.name ?? p.reduced_formula, result: "", atoms: p.atoms, unvalidated: p.magnetism ? [...periodicNotes, { key: "job-type:magnetic-crystal", note: MAGNETIC_NOTE }] : periodicNotes })),
      target: body.target ?? "local", not_before: body.not_before ?? null, after: body.after ?? [], priority: body.priority ?? 0, set_name: body.set_name
        ?? (table.equationOfState ? `${table.jobs[0]!.name!.replace(/, [^,]*$/, "")} equation of state` : table.elasticConstants ? `${table.jobs[0]!.name!.replace(/, [^,]*$/, "")} elastic constants` : orders ? `${table.jobs[0]!.name!.replace(/, [^,]*$/, "")} magnetic orders` : table.jobs[0]!.role ? `${table.jobs[0]!.name!.replace(/ with adsorbate$/, "")} adsorption` : table.jobs.length > 1 ? table.jobs[0]!.name : null) });
    if (table.equationOfState) this.setsById.get(out.set_id!)!.set_kind = "equation-of-state";
    if (table.elasticConstants) this.setsById.get(out.set_id!)!.set_kind = "elastic-constants";
    if (orders) this.setsById.get(out.set_id!)!.set_kind = "magnetic-orders";
    out.jobs.forEach((j, i) => {
      const job = this.jobsById.get(j.job_id)!;
      const p = table.jobs[i]!;
      job.out = { ...job.out, kind: "periodic", periodic: p, method: "pbe-d3bj", basis: "gth-dzvp-molopt-sr", method_display: p.method_display,
        provisional_defaults: ["periodic.method", "periodic.basis", "periodic.kpoint_density_angstrom"] };
      job.periodic = { summary: p, result: null };
      this.emitJob(job.out);
    });
    this.tick();
    return { ...out, jobs: out.jobs.map((j) => structuredClone(this.jobsById.get(j.job_id)!.out)) };
  }

  /** A periodic job runs like a script job, then finishes with its stand-in result. */
  private tickPeriodic(job: MockJob, now: number): void {
    const o = job.out;
    if (o.state === "submitted" && now - job.phaseSince >= SUBMIT_SECONDS * 1000) {
      this.moveTo(job, "running", now);
    } else if (o.state === "running" && now - job.phaseSince >= SCRIPT_RUN_SECONDS * 1000) {
      job.periodic!.result = standInPeriodicResult(o.job_id, job.periodic!.summary, iso(now), o.target);
      this.moveTo(job, "finished", now, { outcome: "completed", result_available: true });
    }
  }

  async periodicResult(jobId: string): Promise<PeriodicResultOut> {
    this.ready();
    const job = this.findJob(jobId);
    if (!job.periodic) throw new ApiError(409, `job ${jobId} is not a periodic job, so it has no crystal`);
    if (!job.periodic.result) throw new ApiError(409, `job ${jobId} has no result (it is ${job.out.state})`);
    return structuredClone(job.periodic.result);
  }

  async checkPeriodic(body: PeriodicCheckIn): Promise<PeriodicCheckOut> {
    this.ready();
    return structuredClone(checkPeriodic(body));
  }

  async jobCrystal(jobId: string, format: "cif" | "poscar" | "extxyz"): Promise<string> {
    await this.periodicResult(jobId);
    return standInCrystal(format);
  }

  async jobCurve(jobId: string, kind: "bands" | "dos"): Promise<string> {
    await this.periodicResult(jobId);
    return standInCrystal(kind);
  }

  /** A [prepare] or [qmmm] submission: one job per setup (several make a set), or one preparation. */
  private submitProtein(body: SubmissionIn, projectId: string, table: ProteinTable): SubmissionOut {
    if (!this.targetConfigs.has(body.target ?? "local")) {
      throw new ApiError(404, `there is no compute target named '${body.target}'`);
    }
    const files = body.script_files ?? {};
    const read = (name: string) => {
      if (!(name in files)) throw new ApiError(422, `the job input: the file ${name} was not sent with the job input`);
      return JSON.parse(atob(files[name]!)) as unknown;
    };
    const names = table.kind === "qmmm" ? table.setups.map((s) => s.replace(/\.json$/, "").replace(/\.qmmm$/, ""))
      : [`prepare ${table.structure.replace(/\.[^.]+$/, "")}`];
    let metals: boolean[] = [false];
    let prepared = false;
    if (table.kind === "qmmm") {
      const system = read(table.system) as ProteinSystem;
      prepared = system.origin.preparation_job !== null;
      metals = table.setups.map((name) => {
        const setup = read(name) as QmmmSetup;
        const check = checkSetup({ system, setup, movable_radius_angstrom: table.radius });
        if (check.problems.length > 0) throw new ApiError(422, `${name}: the QM/MM setup cannot run: ${check.problems.join(" ")}`);
        return check.metal_note !== null;
      });
    } else if (!(table.structure in files)) {
      throw new ApiError(422, `the job input: the structure ${table.structure} was not sent with the job input`);
    }
    const out = this.create({ project_id: projectId, task: null, route: "interface", actor: null, approval_reasons: [],
      molecules: names.map((name, i) => ({ name, result: "", atoms: 0,
        unvalidated: [{ key: "job-type:qmmm", note: QMMM_NOTE },
          ...(metals[i] ? [{ key: "elements:metals", note: METAL_NOTE }] : [])] })),
      target: body.target ?? "local", not_before: body.not_before ?? null, after: body.after ?? [],
      priority: body.priority ?? 0, set_name: body.set_name ?? null });
    out.jobs.forEach((j, i) => {
      const job = this.jobsById.get(j.job_id)!;
      const qmmm = table.kind === "qmmm";
      job.out = { ...job.out, kind: qmmm ? "qmmm" : "prepare-protein", task: qmmm ? table.task : null,
        method: qmmm ? table.method : null, basis: qmmm ? "grimme vdzp" : null,
        method_display: qmmm ? methodDisplay(table.method, "grimme vdzp") : null,
        provisional_defaults: qmmm ? ["qmmm.boundary_charges", "qmmm.movable_radius_angstrom"] : [] };
      job.protein = { table, metal: metals[i] ?? false, prepared, result: null,
        system: standInSystem(qmmm ? null : j.job_id) };
      this.emitJob(job.out);
    });
    this.tick();
    return { ...out, jobs: out.jobs.map((j) => structuredClone(this.jobsById.get(j.job_id)!.out)) };
  }

  /** A protein job runs like a script job, then finishes with its stand-in result. */
  private tickProtein(job: MockJob, now: number): void {
    const o = job.out;
    const protein = job.protein!;
    if (o.state === "submitted" && now - job.phaseSince >= SUBMIT_SECONDS * 1000) {
      this.moveTo(job, "running", now);
    } else if (o.state === "running" && now - job.phaseSince >= SCRIPT_RUN_SECONDS * 1000) {
      protein.result = protein.table.kind === "qmmm"
        ? standInQmmmResult(o.job_id, protein.table, protein.metal, protein.prepared, iso(now), o.target)
        : standInPreparationResult(o.job_id, protein.table.structure, protein.table.ph, iso(now), o.target);
      this.moveTo(job, "finished", now, { outcome: "completed", result_available: true });
    }
  }

  private finishedProtein(jobId: string, kind: "qmmm" | "prepare-protein") {
    this.ready();
    const job = this.findJob(jobId);
    if (job.out.kind !== kind || !job.protein) throw new ApiError(409, `job ${jobId} is not a ${kind} job`);
    if (job.out.state !== "finished" || !job.protein.result) {
      throw new ApiError(409, `job ${jobId} has no result (it is ${job.out.state})`);
    }
    return job.protein;
  }

  async qmmmResult(jobId: string): Promise<QmmmResultOut> {
    return structuredClone(this.finishedProtein(jobId, "qmmm").result as QmmmResultOut);
  }

  async preparationResult(jobId: string): Promise<PreparationResultOut> {
    return structuredClone(this.finishedProtein(jobId, "prepare-protein").result as PreparationResultOut);
  }

  async jobSystem(jobId: string): Promise<ProteinSystem> {
    this.ready();
    const job = this.findJob(jobId);
    if (!job.protein) throw new ApiError(409, `job ${jobId} is not a preparation or QM/MM job, so it has no protein system`);
    if (job.out.state !== "finished") throw new ApiError(409, `job ${jobId} has no result (it is ${job.out.state})`);
    return structuredClone(job.protein.system);
  }

  async checkQmmm(body: QmmmCheckIn): Promise<QmmmCheckOut> {
    this.ready();
    return checkSetup(body);
  }

  /** A [script] submission, as the service takes it: one job per molecule, or one job without a molecule. */
  private submitScript(body: SubmissionIn, projectId: string, table: NonNullable<ReturnType<typeof readScriptTable>>): SubmissionOut {
    if (this.scriptSwitches().script_jobs !== "on") {
      throw new ApiError(409, REASON_MESSAGE.script_jobs_off, "script_jobs_off");
    }
    if (!this.targetConfigs.has(body.target ?? "local")) {
      throw new ApiError(404, `there is no compute target named '${body.target}'`);
    }
    const script = scriptFromSubmission(table, body.script_files ?? {});
    const molecules = readSubmittedInput(body.input_toml, true).molecules;
    const entries = molecules.length > 0
      ? molecules.map((m) => ({ name: m.name, result: "", atoms: m.atoms, structure: roughStructure(m) }))
      : [{ name: script.name.replace(/\.py$/, ""), result: "", atoms: 0, structure: null }];
    const out = this.create({ project_id: projectId, task: null, script, molecules: entries,
      route: "interface", actor: null, approval_reasons: [], target: body.target ?? "local",
      not_before: body.not_before ?? null, after: body.after ?? [], priority: body.priority ?? 0,
      set_name: body.set_name ?? null });
    this.tick();
    return { ...out, jobs: out.jobs.map((j) => structuredClone(this.jobsById.get(j.job_id)!.out)) };
  }

  /**
   * Newest first by created_at (jobs created together keep their order of submission), or with
   * order "queue" in the scheduler's order. q matches the job name, the molecule name, the Hill
   * formula and the job ID, ignoring case; the mock holds one molecule per job, so its name is
   * the job's name.
   */
  async jobs(query: JobQuery = {}): Promise<JobPage> {
    this.ready();
    const projectId = query.project ? this.findProject(query.project).project_id : null;
    const rows = [...this.jobsById.values()].map((j) => j.out).filter((j) =>
      (projectId === null || j.project_id === projectId) &&
      (!query.state || query.state.includes(j.state)) &&
      (!query.set_id || j.set_id === query.set_id) &&
      (!query.target || j.target === query.target) &&
      (query.q === undefined || this.matchesText(j, query.q)));
    if (query.q !== undefined && (query.q.length < 1 || query.q.length > 200)) {
      throw new ApiError(422, "q: String should have at least 1 character and at most 200 characters");
    }
    if (query.order === "queue") {
      rows.sort((a, b) => b.priority - a.priority || a.position - b.position ||
        a.created_at.localeCompare(b.created_at) || a.job_id.localeCompare(b.job_id));
    } else {
      // Array.prototype.sort is stable and the map keeps submission order, so ties stay in that order.
      rows.sort((a, b) => b.created_at.localeCompare(a.created_at));
    }
    const limit = query.limit ?? JOB_PAGE_SIZE;
    const offset = query.offset ?? 0;
    return { items: structuredClone(rows.slice(offset, offset + limit)), total: rows.length, limit, offset };
  }

  /**
   * The job listing with each job set as one entry, as GET /job-entries groups it: newest first,
   * a set placed by its newest matching job, its members the matching jobs in submission order,
   * and its counts over every job of the set.
   */
  async jobEntries(query: EntryQuery = {}): Promise<EntryPage> {
    const { items: matching } = await this.jobs({ ...query, limit: Number.MAX_SAFE_INTEGER, offset: 0 });
    const entries: JobEntry[] = [];
    const seen = new Set<string>();
    for (const job of matching) {
      if (job.set_id === null) {
        entries.push({ kind: "job", job, set: null });
      } else if (!seen.has(job.set_id)) {
        seen.add(job.set_id);
        const set = this.findSet(job.set_id);
        const all = set.job_ids.map((id) => this.jobsById.get(id)!.out);
        const state_counts = { queued: 0, submitted: 0, running: 0, finished: 0, failed: 0, cancelled: 0 };
        for (const member of all) state_counts[member.state] += 1;
        const ids = new Set(matching.filter((j) => j.set_id === set.set_id).map((j) => j.job_id));
        const calculations: SetSummaryOut["calculations"] = [];
        for (const j of all) {
          if (j.task === null || j.method === null || j.basis === null || j.method_display === null) continue;
          if (!calculations.some((c) => c.task === j.task && c.method === j.method && c.basis === j.basis
            && c.uv_vis_display === j.uv_vis_display)) {
            calculations.push({ task: j.task, method: j.method, basis: j.basis, method_display: j.method_display,
              uv_vis_display: j.uv_vis_display });
          }
        }
        // As the service does: members only with a state filter or a search; GET /sets/{id} lists them otherwise.
        const filtered = (query.state?.length ?? 0) > 0 || query.q !== undefined;
        entries.push({ kind: "set", job: null, set: {
          set_id: set.set_id, project_id: set.project_id, name: set.name, created_at: set.created_at,
          route: set.route, actor: set.actor, kind: all.some((j) => j.kind === "script") ? "script" : all.some((j) => j.kind === "qmmm") ? "qmmm"
            : all.some((j) => j.kind === "periodic") ? "periodic" : "calculation",
          job_count: all.length, state_counts,
          not_minimum: all.filter((j) => j.state === "finished" && j.outcome === "completed" && j.is_minimum === false
            && !(j.task === "ts" && j.imaginary_count === 1)).length,
          targets: [...new Set(all.map((j) => j.target))], calculations,
          members: filtered ? structuredClone(all.filter((j) => ids.has(j.job_id))) : null } });
      }
    }
    const limit = query.limit ?? JOB_PAGE_SIZE;
    const offset = query.offset ?? 0;
    return { items: entries.slice(offset, offset + limit), total: entries.length, limit, offset };
  }

  async job(jobId: string): Promise<JobOut> {
    this.ready();
    return structuredClone(this.findJob(jobId).out);
  }

  /**
   * The service's scale factors (core/scale_factors.py). The demonstration results come from the
   * stand-in engine, for which the workbench has fitted no factor.
   */
  async scaleFactors(jobId: string): Promise<ScaleFactorsOut> {
    await this.result(jobId);
    const { method, basis } = this.findJob(jobId).out;
    const display = METHODS.methods.find((m) => m.name === method)?.display ?? method;
    return { fitted: null, fitted_note: `The workbench has not fitted a factor for ${display} yet.`,
      published: structuredClone(PUBLISHED_FACTORS[`${method}/${basis}`] ?? []) };
  }

  async irAnnotations(jobId: string): Promise<IrAnnotations> {
    this.ready();
    this.findJob(jobId);
    return structuredClone(this.irRecords.get(jobId) ?? { schema_version: 1, peaks: [], trace: null, scale_factor: null,
      fwhm: null, updated_at: null, route: null, actor: null });
  }

  /** A save time later than the last one, even when the mock's clock stands still. */
  private nextSaveTime(last: string | null): string {
    const now = this.clock.now();
    return iso(last !== null && Date.parse(last) >= now ? Date.parse(last) + 1 : now);
  }

  /** The service's limits (storage/annotations.py): 2,000 peaks and a trace of 20,000 points. */
  async saveIrAnnotations(jobId: string, body: IrAnnotationsIn): Promise<IrAnnotations> {
    this.ready();
    this.findJob(jobId);
    if (body.peaks.length > 2000) {
      throw new ApiError(413, `the record has ${body.peaks.length} measured peaks; a job may save at most 2000 peaks`);
    }
    const savedAt = this.irRecords.get(jobId)?.updated_at ?? null;
    if (savedAt !== (body.base_updated_at ?? null)) {
      throw new ApiError(409, "another window or the command line saved this job's IR data after it was read; " +
        "read it again and repeat the change");
    }
    if (body.trace && body.trace.x.length > 20000) {
      throw new ApiError(413, `the measured trace has ${body.trace.x.length} points; a job may save a trace of at most ` +
        "20000 points, so thin it or cut it to 400-4000 cm-1 first");
    }
    const record: IrAnnotations = { schema_version: 1, peaks: body.peaks.map((p) => ({ wavenumber: p.wavenumber, label: p.label ?? "",
      intensity: p.intensity ?? null })), trace: body.trace ?? null, scale_factor: body.scale_factor ?? null, fwhm: body.fwhm ?? null,
      updated_at: this.nextSaveTime(savedAt), route: "interface", actor: null };
    this.irRecords.set(jobId, record);
    return structuredClone(record);
  }

  async uvVisAnnotations(jobId: string): Promise<UvVisAnnotations> {
    this.ready();
    this.findJob(jobId);
    return structuredClone(this.uvVisRecords.get(jobId) ?? { schema_version: 1, bands: [], trace: null, fwhm_ev: 0.3,
      shift_ev: 0, axis: "nm", updated_at: null, route: null, actor: null });
  }

  /** The service's limits (storage/annotations.py): 2,000 bands, a trace of 20,000 points, a width of 0.01 to 2 eV
   *  and a shift of -3 to 3 eV. A save based on an older record is refused with 409. */
  async saveUvVisAnnotations(jobId: string, body: UvVisAnnotationsIn): Promise<UvVisAnnotations> {
    this.ready();
    this.findJob(jobId);
    if (body.bands.length > 2000) {
      throw new ApiError(413, `the record has ${body.bands.length} measured bands; a job may save at most 2000 bands`);
    }
    if (body.trace && body.trace.x_nm.length > 20000) {
      throw new ApiError(413, `the measured trace has ${body.trace.x_nm.length} points; a job may save a trace of at most ` +
        "20000 points, so thin it or cut it to 190-800 nm first");
    }
    const fwhm = body.fwhm_ev ?? 0.3;
    const shift = body.shift_ev ?? 0;
    if (!(fwhm >= 0.01 && fwhm <= 2)) {
      throw new ApiError(422, `fwhm_ev: Value error, the broadening width must be between 0.01 and 2 eV; ${fwhm} eV was given`);
    }
    if (!(shift >= -3 && shift <= 3)) {
      throw new ApiError(422, `shift_ev: Value error, the energy shift must be between -3 and 3 eV; ${shift} eV was given`);
    }
    const savedAt = this.uvVisRecords.get(jobId)?.updated_at ?? null;
    if (savedAt !== (body.base_updated_at ?? null)) {
      throw new ApiError(409, "another window or the command line saved this job's UV-Vis data after it was read; " +
        "read it again and repeat the change");
    }
    const record: UvVisAnnotations = { schema_version: 1, bands: body.bands.map((b) => ({ wavelength_nm: b.wavelength_nm,
      epsilon: b.epsilon ?? null, label: b.label ?? "" })), trace: body.trace ?? null, fwhm_ev: fwhm, shift_ev: shift,
      axis: body.axis ?? "nm", updated_at: this.nextSaveTime(savedAt), route: "interface", actor: null };
    this.uvVisRecords.set(jobId, record);
    return structuredClone(record);
  }

  async jobNmr(jobId: string, reference?: string): Promise<NmrShiftsMatchOut> {
    this.ready();
    const job = this.findJob(jobId);
    if (job.out.state !== "finished") throw new ApiError(409, `job ${jobId} has no result (it is ${job.out.state})`);
    const record = this.nmrRecords.get(jobId) ?? EMPTY_NMR_RECORD;
    const view = mockJobNmr(job.result, record, reference ?? record.reference);
    if (!view) {
      throw new ApiError(404, `job ${jobId} has no NMR shieldings: its input has no [calculation.nmr] step, or the step did not finish`);
    }
    return { ...view, job_id: jobId };
  }

  async submitNmrReference(jobId: string): Promise<NmrReferenceOut> {
    await this.jobNmr(jobId);
    return { reference_job_id: "job-tms-nmr" };
  }

  async jobNmrExport(jobId: string, nucleus: "H" | "C", format: "csv" | "jcamp"): Promise<string> {
    const view = await this.jobNmr(jobId);
    const name = this.findJob(jobId).out.name;
    const rows = view.groups.filter((g) => g.element === nucleus)
      .sort((a, b) => (b.shift_ppm ?? -1e9) - (a.shift_ppm ?? -1e9));
    const conversion = view.conversions[nucleus] ? `${nucleus === "H" ? "1H" : "13C"} shifts relative to tetramethylsilane optimised and computed at ${view.level}.`
      : `No ${nucleus === "H" ? "1H" : "13C"} shifts: only shieldings are given.`;
    if (format === "csv") {
      return [`# ${name}: computed NMR shifts`, `# ${conversion}`, "# Gas-phase values; measured shifts depend on the solvent.",
        "group,atoms,element,count,shielding_ppm,shift_ppm",
        ...rows.map((g) => `${g.key},${g.atoms.map((a) => a + 1).join(" ")},${g.element},${g.count},${g.shielding_ppm.toFixed(4)},${g.shift_ppm === null ? "" : g.shift_ppm.toFixed(4)}`)]
        .join("\n") + "\n";
    }
    return [`##TITLE=${name} computed NMR shifts`, "##JCAMP-DX=5.01", "##DATA TYPE=NMR PEAK TABLE",
      `##.OBSERVE NUCLEUS=^${nucleus === "H" ? "1H" : "13C"}`, "##XUNITS=PPM", "##YUNITS=ATOMS", `##$QCW CONVERSION=${conversion}`,
      "##$QCW PHASE=gas", "##PEAK TABLE=(XY..XY)", ...rows.filter((g) => g.shift_ppm !== null).map((g) => `${g.shift_ppm!.toFixed(4)},${g.count}`),
      "##END="].join("\n") + "\n";
  }

  async jobNmrAnnotations(jobId: string): Promise<NmrAnnotationsOut> {
    this.ready();
    this.findJob(jobId);
    return structuredClone(this.nmrRecords.get(jobId) ?? EMPTY_NMR_RECORD);
  }

  /** The service's limits (storage/annotations.py): at most 1,000 shifts per nucleus, each from -50 to 400 ppm. */
  async saveJobNmrAnnotations(jobId: string, body: NmrAnnotationsIn): Promise<NmrAnnotationsOut> {
    this.ready();
    this.findJob(jobId);
    const savedAt = this.nmrRecords.get(jobId)?.updated_at ?? null;
    if ((body.base_updated_at ?? null) !== savedAt) {
      throw new ApiError(409, "another window or the command line saved this job's NMR data after it was read; read it again and repeat the change");
    }
    const measured = { H: body.measured?.H ?? [], C: body.measured?.C ?? [] };
    for (const [nucleus, values] of Object.entries(measured)) {
      if (values.length > 1000) throw new ApiError(413, `${values.length} measured ${nucleus} shifts is more than 1000, the most a record holds`);
      for (const v of values) {
        if (!(v.value_ppm >= -50 && v.value_ppm <= 400)) {
          throw new ApiError(422, `measured.${nucleus}: Value error, a measured shift must be between -50 and 400 ppm, not ${v.value_ppm}`);
        }
      }
    }
    const record: NmrAnnotationsOut = { measured: { H: measured.H.map((v) => ({ value_ppm: v.value_ppm, atoms: v.atoms ?? [], label: v.label ?? "" })),
      C: measured.C.map((v) => ({ value_ppm: v.value_ppm, atoms: v.atoms ?? [], label: v.label ?? "" })) },
    merges: body.merges ?? [], splits: body.splits ?? [], reference: body.reference ?? "auto", nucleus_view: body.nucleus_view ?? "H",
    updated_at: this.nextSaveTime(savedAt) };
    this.nmrRecords.set(jobId, record);
    return structuredClone(record);
  }

  async submitNmrSet(body: NmrSetIn): Promise<NmrSetSubmissionOut> {
    if (!/\[calculation\.nmr\]/.test(body.input_toml)) {
      throw new ApiError(422, "An NMR set needs a [calculation.nmr] section in its job file.");
    }
    const out = await this.submit({ project: body.project, input_toml: body.input_toml, files: body.files ?? {},
      target: body.target ?? "local", after: body.after ?? [], priority: body.priority ?? 0, set_name: body.name });
    return { ...out, conformer_searches: [] };
  }

  async setNmr(setId: string): Promise<NmrSetAverage> {
    this.ready();
    const set = this.findSet(setId);
    const view = NMR_VIEWS.sets[setId];
    if (!view) throw new ApiError(404, `the job set ${set.name} is not an NMR set`);
    const { members: _members, ...average } = structuredClone(view);
    return average;
  }

  async setNmrAnnotations(setId: string): Promise<NmrSetAnnotationsOut> {
    await this.setNmr(setId);
    return structuredClone(this.nmrSetRecords.get(setId) ?? { measured: { H: [], C: [] }, reference: "auto", updated_at: null });
  }

  async saveSetNmrAnnotations(setId: string, body: NmrSetAnnotationsIn): Promise<NmrSetAnnotationsOut> {
    await this.setNmr(setId);
    const measured = { H: body.measured?.H ?? [], C: body.measured?.C ?? [] };
    if ([...measured.H, ...measured.C].some((v) => (v.atoms ?? []).length > 0)) {
      throw new ApiError(422, "Atom numbers differ between candidates, so measured shifts for a set cannot name atoms.");
    }
    const savedAt = this.nmrSetRecords.get(setId)?.updated_at ?? null;
    const record: NmrSetAnnotationsOut = { measured: { H: measured.H.map((v) => ({ value_ppm: v.value_ppm, atoms: [], label: v.label ?? "" })),
      C: measured.C.map((v) => ({ value_ppm: v.value_ppm, atoms: [], label: v.label ?? "" })) }, reference: body.reference ?? "auto",
    updated_at: this.nextSaveTime(savedAt) };
    this.nmrSetRecords.set(setId, record);
    return structuredClone(record);
  }

  async result(jobId: string): Promise<ResultOut> {
    this.ready();
    const job = this.findJob(jobId);
    if (job.out.state !== "finished") {
      throw new ApiError(409, `job ${jobId} has no result (it is ${job.out.state})`);
    }
    if (job.script) throw new ApiError(409, `job ${jobId} ran a script, so its result is a script result`);
    const stored = structuredClone(RESULTS[job.result]!);
    stored.job_id = jobId;
    stored.result.job_id = jobId;
    stored.result.result_id = `r-${jobId}`;
    // Every result here is a stand-in, which the service does not save as a script (saved_script/).
    stored.script_refusal = stored.result.status === "completed" ? STAND_IN_REFUSAL : FAILED_REFUSAL;
    // As the service does (api/summary.py): the notes of unvalidated capabilities come last among the warnings.
    stored.summary.warnings = [...stored.summary.warnings, ...job.out.unvalidated.map((u) => u.note)];
    return stored;
  }

  async scriptResult(jobId: string): Promise<ScriptResultOut> {
    return structuredClone(this.finishedScript(jobId).result!);
  }

  async jobFiles(jobId: string): Promise<ScriptFilesOut> {
    const script = this.finishedScript(jobId);
    const log = new TextEncoder().encode(script.log);
    return { job_id: jobId, trust_label: "Computed by your script", unvalidated_notes: [CUSTOM_SCRIPT_NOTE.note],
      files: [...script.result!.result.files.map((f) => ({ ...f })),
        { path: "script.log", bytes: log.length, sha256: sha256Hex(log) }] };
  }

  async jobFile(jobId: string, path: string): Promise<Blob> {
    const script = this.finishedScript(jobId);
    if (path === "script.log") return new Blob([script.log], { type: "application/octet-stream" });
    const bytes = script.result!.result.files.some((f) => f.path === path) ? script.files[path] : undefined;
    if (!bytes) throw new ApiError(404, `job ${jobId} has no output file '${path}'; GET /jobs/${jobId}/files lists its files`);
    return new Blob([bytes.slice()], { type: "application/octet-stream" });
  }

  async jobScript(jobId: string): Promise<ScriptOut> {
    this.ready();
    const job = this.findJob(jobId);
    const script = job.script;
    if (!script) {
      const refusal = job.out.kind === "calculation" ? (await this.result(jobId)).script_refusal
        : job.out.kind === "periodic" ? PERIODIC_REFUSAL : OTHER_ENGINE_REFUSAL;
      throw new ApiError(409, `the workbench cannot save job ${jobId} as a script: ${refusal}`);
    }
    return { job_id: jobId, origin: "submitted", name: script.name, text: script.text, sha256: script.sha256, device: script.device,
      time_limit_minutes: script.timeLimitMinutes, inputs: structuredClone(script.inputs) };
  }

  async scriptTemplates(): Promise<ScriptTemplateOut[]> {
    this.ready();
    return structuredClone(SCRIPT_TEMPLATES);
  }

  /** A script job that has finished with a result; 409 otherwise, as the service answers. */
  private finishedScript(jobId: string): MockScript {
    this.ready();
    const job = this.findJob(jobId);
    if (!job.script) throw new ApiError(409, `job ${jobId} runs a preset calculation, not a script`);
    if (job.out.state !== "finished" || !job.script.result) {
      throw new ApiError(409, `job ${jobId} has no result (it is ${job.out.state})`);
    }
    return job.script;
  }

  async cancel(jobId: string): Promise<JobOut> {
    this.ready();
    const job = this.findJob(jobId);
    if (TERMINAL.includes(job.out.state)) {
      throw new ApiError(409, `job ${jobId} has already ended (it is ${job.out.state})`);
    }
    this.update(job, { cancel_requested: true });
    this.moveTo(job, "cancelled", this.clock.now());
    this.tick(); // a job that depends on this one now fails, and the slot is free
    return structuredClone(job.out);
  }

  async setPriority(jobId: string, priority: number): Promise<JobOut> {
    this.ready();
    const job = this.queued(jobId);
    this.update(job, { priority });
    this.tick();
    return structuredClone(job.out);
  }

  async move(jobId: string, body: MoveIn): Promise<JobOut> {
    this.ready();
    const job = this.queued(jobId);
    const queue = this.sortedQueue().filter((j) => j.out.target === job.out.target && j !== job);
    const positions = queue.map((j) => j.out.position);
    let position: number;
    if (body.to === "top") position = Math.min(job.out.position, ...positions) - 1;
    else if (body.to === "bottom") position = Math.max(job.out.position, ...positions) + 1;
    else {
      const anchorId = body.before ?? body.after;
      const index = queue.findIndex((j) => j.out.job_id === anchorId);
      if (index < 0) throw new ApiError(409, `job ${anchorId} is not queued on target ${job.out.target}`);
      const anchor = queue[index]!.out.position;
      const neighbour = body.before ? queue[index - 1]?.out.position ?? anchor - 2
        : queue[index + 1]?.out.position ?? anchor + 2;
      position = (anchor + neighbour) / 2;
      if (queue[index]!.out.priority !== job.out.priority) {
        this.update(job, { priority: queue[index]!.out.priority });
      }
    }
    this.update(job, { position });
    this.tick();
    return structuredClone(job.out);
  }

  async reschedule(jobId: string, notBefore: string | null): Promise<JobOut> {
    this.ready();
    const job = this.queued(jobId);
    this.update(job, { not_before: notBefore });
    this.tick();
    return structuredClone(job.out);
  }

  async rerun(jobId: string, target?: string): Promise<SubmissionOut> {
    this.ready();
    const old = this.findJob(jobId);
    if (old.script) {
      if (this.scriptSwitches().script_jobs !== "on") throw new ApiError(409, REASON_MESSAGE.script_jobs_off, "script_jobs_off");
      const { result: _result, files: _files, log: _log, message: _message, ...kept } = old.script;
      const out = this.create({ project_id: old.out.project_id, task: null, script: { ...structuredClone(kept), files: {}, log: "" },
        molecules: [{ name: old.out.name, result: "", atoms: old.atoms, structure: old.structure ?? null }],
        route: "interface", actor: null, approval_reasons: [], target: target ?? old.out.target,
        not_before: null, after: [], priority: 0, set_name: null, rerun_of: jobId });
      this.tick();
      return out;
    }
    if (old.out.task === null || old.out.method === null || old.out.basis === null) {
      throw new ApiError(409, `job ${jobId} has no calculation to run again`);
    }
    const out = this.create({ project_id: old.out.project_id, task: old.out.task,
      molecules: [{ name: old.out.name, result: old.result, atoms: old.atoms, unvalidated: old.out.unvalidated }],
      route: "interface", actor: null, approval_reasons: [], target: target ?? old.out.target,
      not_before: null, after: [], priority: 0, set_name: null, rerun_of: jobId,
      method: old.out.method, basis: old.out.basis, uvVis: old.uvVis, uvVisDisplay: old.out.uv_vis_display });
    this.tick();
    return out;
  }

  async tsFromScan(jobId: string, body: TsFromScanIn): Promise<SubmissionOut> {
    this.ready();
    const scan = this.findJob(jobId);
    const stored = RESULTS[scan.result]?.result.scan;
    if (scan.out.task !== "scan" || !stored) throw new ApiError(404, `job ${jobId} is not a relaxed scan`);
    if (scan.out.state !== "finished") throw new ApiError(409, "The scan has not finished.");
    const index = body.point ?? stored.guess_point;
    const point = index === null || index === undefined ? undefined : stored.points[index];
    if (!point || !point.converged) {
      throw new ApiError(422, `Point ${(index ?? 0) + 1} of the scan did not converge, so it cannot be used as a guess.`);
    }
    const out = this.create({ project_id: scan.out.project_id, task: "ts",
      molecules: [{ name: `${scan.out.name}, transition-state search from point ${index! + 1}`, result: "job-hcn-ts",
        atoms: scan.atoms }],
      route: "interface", actor: null, approval_reasons: [], target: body.target ?? scan.out.target,
      not_before: null, after: [], priority: body.priority ?? 0, set_name: null,
      method: scan.out.method, basis: scan.out.basis });
    this.tick();
    return out;
  }

  private reactionSet(setId: string): MockSet {
    const set = this.findSet(setId);
    if (set.set_kind !== "reaction") throw new ApiError(404, `the job set ${set.name} is not a reaction set`);
    return set;
  }

  private readMembers(members: readonly MockMember[]): ReadMember[] {
    return members.map((m) => {
      const job = this.findJob(m.job_id);
      const done = job.out.state === "finished";
      return { ...m, name: job.out.name, state: job.out.state, result: done ? job.result : null,
        stored: done ? RESULTS[job.result]?.result ?? null : null };
    });
  }

  async reactionTable(setId: string, choices: Partial<ReactionAnnotationsIn> = {}): Promise<BarrierTable> {
    this.ready();
    const set = this.reactionSet(setId);
    return mockBarrierTable(setId, this.readMembers(set.members ?? []), set.reaction ?? DEFAULT_REACTION_CHOICES, choices);
  }

  async tsDetails(jobId: string): Promise<TsOut> {
    const { result } = await this.result(jobId);
    if (result.provenance.task !== "ts") throw new ApiError(404, `job ${jobId} is not a transition-state search`);
    return tsOut(result, [...this.setsById.values()].filter((s) => s.set_kind === "reaction" && s.job_ids.includes(jobId))
      .map((s) => ({ set_id: s.set_id, name: s.name })));
  }

  async scanDetails(jobId: string): Promise<ScanOut> {
    const { result } = await this.result(jobId);
    if (!result.scan) throw new ApiError(404, `job ${jobId} has no relaxed scan`);
    return scanOut(result.scan);
  }

  /** The files the service writes hold numbers; in the demonstration they hold only this note. */
  private noteFile(type: string): Blob {
    return new Blob(["# This is a demonstration. The workbench service writes this file for a real job.\n"], { type });
  }
  async modeFile(jobId: string, _index = 0): Promise<Blob> { await this.result(jobId); return this.noteFile("text/plain"); }
  async ircFile(jobId: string, format: "csv" | "xyz"): Promise<Blob> {
    await this.tsDetails(jobId);
    return this.noteFile(format === "csv" ? "text/csv" : "text/plain");
  }
  async scanFile(jobId: string): Promise<Blob> { await this.scanDetails(jobId); return this.noteFile("text/csv"); }

  async submitReactionSet(body: ReactionSetIn): Promise<SubmissionOut> {
    this.ready();
    const roles = readRoles(body.input_toml);
    if (roles.length === 0 || roles.some((m) => m.role === null)) {
      throw new ApiError(422, "Every molecule of a reaction set needs a role: reactant, product, ts, reactant-complex or product-complex.");
    }
    if (roles.filter((m) => m.role === "ts").length !== 1) throw new ApiError(422, 'A reaction set needs exactly one molecule with role = "ts".');
    if (!roles.some((m) => m.role === "reactant")) throw new ApiError(422, 'A reaction set needs at least one molecule with role = "reactant".');
    const input = readSubmittedInput(body.input_toml);
    const project = this.findProject(body.project);
    const out = this.create({ project_id: project.project_id, task: "opt-freq",
      molecules: input.molecules.map((m, i) => {
        const task: Task = roles[i]!.role === "ts" ? "ts" : "opt-freq";
        return { name: `${body.name}: ${m.name}`, task, atoms: m.atoms, unvalidated: inputNotes({ ...input, task }, [m]),
          result: { ts: "job-hcn-ts", reactant: "job-hcn", product: "job-hnc" }[roles[i]!.role as string] ?? "job-hcn" };
      }),
      route: "interface", actor: null, approval_reasons: [], target: body.target ?? "local", not_before: body.not_before ?? null,
      after: body.after ?? [], priority: body.priority ?? 0, set_name: body.name, method: input.method, basis: input.basis });
    Object.assign(this.setsById.get(out.set_id!)!, { set_kind: "reaction",
      members: out.jobs.map((j, i) => ({ job_id: j.job_id, role: roles[i]!.role!, count: roles[i]!.count })) });
    this.tick();
    return out;
  }

  async reactionSetFromJobs(body: ReactionFromJobsIn): Promise<SetOut> {
    this.ready();
    const project = this.findProject(body.project);
    const members = body.members.map((m) => ({ job_id: m.job_id, role: m.role, count: m.count ?? 1 }));
    if (members.filter((m) => m.role === "ts").length !== 1) throw new ApiError(422, "A reaction set needs exactly one transition state.");
    if (!members.some((m) => m.role === "reactant")) throw new ApiError(422, "A reaction set needs at least one reactant.");
    const read = this.readMembers(members);
    const open = read.find((m) => m.stored === null);
    if (open) throw new ApiError(409, `${open.name} has not finished with a result, so it cannot be added yet.`);
    const set: MockSet = { set_id: this.id("set"), project_id: project.project_id, name: body.name, created_at: iso(this.clock.now()),
      route: "interface", actor: null, job_ids: members.map((m) => m.job_id), set_kind: "reaction", members };
    const { refusal } = mockBarrierTable(set.set_id, read, DEFAULT_REACTION_CHOICES, {});
    if (refusal) throw new ApiError(409, refusal);
    this.setsById.set(set.set_id, set);
    return this.setOut(set);
  }

  async reactionAnnotations(setId: string): Promise<ReactionAnnotationsOut> {
    this.ready();
    return structuredClone(this.reactionSet(setId).reaction ?? DEFAULT_REACTION_CHOICES);
  }

  async saveReactionAnnotations(setId: string, body: ReactionAnnotationsIn): Promise<ReactionAnnotationsOut> {
    this.ready();
    const set = this.reactionSet(setId);
    set.reaction = { thermo: body.thermo ?? "rrho", standard_state: body.standard_state ?? "1atm",
      wigner: body.wigner ?? false, unit: body.unit ?? "kj", updated_at: iso(this.clock.now()) };
    return structuredClone(set.reaction);
  }

  /** Newest first by created_at; sets created together keep their order of submission. */
  async sets(project: string, query: SetQuery = {}): Promise<SetPage> {
    this.ready();
    const id = this.findProject(project).project_id;
    const rows = [...this.setsById.values()].filter((s) => s.project_id === id)
      .sort((a, b) => b.created_at.localeCompare(a.created_at));
    const limit = query.limit ?? SET_PAGE_SIZE;
    const offset = query.offset ?? 0;
    return { items: rows.slice(offset, offset + limit).map((s) => this.setOut(s)), total: rows.length,
      limit, offset };
  }

  async set(setId: string): Promise<SetOut> {
    this.ready();
    return this.setOut(this.findSet(setId));
  }

  /** The service's comparison (core/isomers.py) through its TypeScript copy, mock/isomers.ts. */
  async setComparison(setId: string): Promise<ComparisonOut> {
    this.ready();
    const set = this.findSet(setId);
    if (set.job_ids.some((id) => this.jobsById.get(id)!.out.kind === "script")) {
      throw new ApiError(409, `the job set ${set.name} holds script jobs, whose results have no energy comparison`);
    }
    const proteins = set.job_ids.map((id) => this.jobsById.get(id)!);
    if (set.set_kind === "elastic-constants") return elasticComparison(proteins.map((j) => ({ name: j.out.name, finished: j.periodic!.result !== null })));
    if (set.set_kind === "magnetic-orders") return ordersComparison(proteins.map((j) => ({ name: j.out.name, start: j.periodic!.summary.magnetism!, finished: j.periodic!.result !== null })));
    if (set.set_kind === "equation-of-state") return eosComparison(proteins.map((j) => ({ name: j.out.name,
      volume: j.periodic!.summary.lattice.volume_angstrom3, finished: j.periodic!.result !== null })));
    if (proteins.some((j) => j.periodic)) return periodicComparison(proteins.map((j) => ({ name: j.out.name,
      role: j.periodic?.summary.role ?? null, result: j.periodic?.result ?? null })));
    if (proteins.some((j) => j.out.kind === "qmmm")) return qmmmComparison(proteins.map((j) => ({ name: j.out.name,
      result: j.protein?.result?.kind === "qmmm" ? j.protein.result : null })));
    const results = set.job_ids.map((id) => {
      const job = this.jobsById.get(id)!;
      return { job, result: job.out.state === "finished" ? RESULTS[job.result] : undefined };
    });
    const inputs = results.map(({ job, result }): IsomerInput => {
      const done = result?.summary.status === "completed";
      const r = result?.result;
      const t = done ? r!.thermochemistry ?? null : null;
      const grid = done ? r!.provenance.settings.grid_level?.value : undefined;
      return { job_id: job.out.job_id, name: job.out.name, method: job.out.method ?? "", basis: job.out.basis ?? "",
        elements: done ? [...(r!.final_molecule?.elements ?? [])] : null,
        energy_hartree: done ? r!.energy_hartree ?? null : null,
        charge: done ? r!.final_molecule?.charge ?? 0 : 0,
        multiplicity: done ? r!.final_molecule?.multiplicity ?? 1 : 1,
        pending: !TERMINAL.includes(job.out.state),
        step_failed: result?.summary.ground_state_kept === true,
        grid_level: typeof grid === "number" ? grid : null,
        ecp: done ? r!.provenance.ecp ?? null : null,
        stand_in: done && result!.summary.stand_in,
        gibbs_hartree: t?.gibbs_hartree ?? null, zpe_hartree: t?.zpe_hartree ?? null,
        enthalpy_hartree: t?.enthalpy_hartree ?? null,
        conditions: t ? { temperature_k: t.temperature_k, pressure_pa: t.pressure_pa } : null,
        is_minimum: done ? r!.vibrations?.is_minimum ?? null : null,
        imaginary_frequencies_cm1: done ? (r!.vibrations?.frequencies_cm1 ?? []).filter((f) => f < 0) : [] };
    });
    // Every mock result comes from the stub engine, so the methods text is the service's stand-in
    // notice for the set (core/methods_text.py, set_methods_paragraph).
    const done = results.filter(({ result }) => result?.summary.status === "completed").map(({ job }) => job.out.name);
    return { groups: compareIsomers(inputs), gas_phase: "All results are gas-phase values.",
      stand_in: results.some(({ result }) => result?.summary.stand_in === true),
      methods_paragraph: done.length ? standInMethods(done) : null, citations: [] };
  }

  /** The job's ZIP for a paper, built from the stored result as the service builds it (storage/paper.py). */
  async jobPaper(jobId: string): Promise<PaperLinkOut> {
    if (this.findJob(jobId).script) return this.scriptPaper(jobId);
    const out = await this.result(jobId);
    if (out.summary.status !== "completed" && !out.summary.ground_state_kept) {
      throw new ApiError(409, `the calculation of job ${jobId} failed, so there is nothing to download for a paper`);
    }
    const job = this.findJob(jobId).out;
    const files = await this.paperFiles(job, out, "");
    files["METHODS.md"] = `# Methods: ${job.name}\n\nAll results are gas-phase values.\n\n${out.summary.methods_paragraph}\n`;
    files["README.txt"] = readme(`the job ${job.name}`, files);
    return paperLink(`${job.name}-for-paper`, files);
  }

  /** A script job's ZIP for a paper, laid out as the service lays it out (storage/paper.py): the script, its
   *  inputs' names, the listed files, the log and the result. The mock keeps no input bytes, so it lists their hashes. */
  private async scriptPaper(jobId: string): Promise<PaperLinkOut> {
    const out = await this.scriptResult(jobId);
    if (out.result.status !== "completed") {
      throw new ApiError(409, `the script of job ${jobId} failed, so there is nothing to download for a paper`);
    }
    const job = this.findJob(jobId);
    const script = job.script!;
    const stem = job.out.name;
    const files: Record<string, string> = { [`${stem}/script/${script.name}`]: script.text,
      [`${stem}/script.log`]: script.log, [`${stem}/result.json`]: JSON.stringify(out.result, null, 1) + "\n" };
    for (const input of script.inputs) files[`${stem}/inputs/${input.name}.sha256`] = `${input.sha256}  ${input.name}\n`;
    const dec = new TextDecoder();
    for (const f of out.result.files) files[`${stem}/files/${f.path}`] = dec.decode(script.files[f.path]);
    files["README.txt"] = readme(`the job ${stem}`, files);
    return paperLink(`${stem}-for-paper`, files);
  }

  async setEquationOfState(setId: string): Promise<string> {
    const set = this.findSet(setId);
    if (set.set_kind !== "equation-of-state") throw new ApiError(409, `the job set ${set.name} is not an equation of state`);
    const eos = (await this.setComparison(setId)).periodic!.equation_of_state;
    if (!eos) throw new ApiError(409, `the equation of state ${set.name} has no energies to give`);
    return ["# stand-in values: the demonstration target runs no calculation", "job,volume_percent,volume_angstrom3,energy_hartree,energy_mev_per_atom,residual_mev_per_atom",
      ...eos.points.map((p) => [JSON.stringify(p.name), (p.volume_fraction * 100).toFixed(2), p.volume_angstrom3.toFixed(6), p.energy_hartree.toFixed(10),
        p.relative_mev_per_atom.toFixed(6), p.residual_mev_per_atom?.toFixed(6) ?? ""].join(","))].join("\n") + "\n";
  }

  async setElasticConstants(setId: string): Promise<string> {
    const set = this.findSet(setId);
    if (set.set_kind !== "elastic-constants") throw new ApiError(409, `the job set ${set.name} is not a set of elastic constants`);
    const found = (await this.setComparison(setId)).periodic!.elastic_constants;
    if (!found) throw new ApiError(409, `the elastic constants ${set.name} have no stresses to give`);
    return ["# stand-in values: the demonstration target runs no calculation", "job,component,strain_percent,stress_xx_gpa,stress_yy_gpa,stress_zz_gpa,stress_yz_gpa,stress_xz_gpa,stress_xy_gpa",
      ...found.points.map((p) => [JSON.stringify(p.name), VOIGT[p.component - 1]!, Number((p.strain * 100).toFixed(3)), ...p.stress_gpa.map((s) => s.toFixed(6))].join(","))].join("\n") + "\n";
  }

  async setMagneticOrders(setId: string): Promise<string> {
    const set = this.findSet(setId);
    if (set.set_kind !== "magnetic-orders") throw new ApiError(409, `the job set ${set.name} is not a comparison of magnetic orders`);
    const found = (await this.setComparison(setId)).periodic!;
    if (!found.magnetic_orders) throw new ApiError(409, `the magnetic orders ${set.name} have no comparison to give: ${found.reason}`);
    const { elements, rows } = found.magnetic_orders;
    return ["# stand-in values: the demonstration target runs no calculation",
      ["job", "started_as", "ended_as", "energy_hartree", "relative_mev_per_formula_unit", "total_moment", ...elements.map((e, i) => `moment_${i + 1}_${e}`)].join(","),
      ...rows.map((r) => [JSON.stringify(r.name), JSON.stringify(r.order), JSON.stringify(r.ended_as), r.energy_hartree.toFixed(10), r.relative_mev_per_formula_unit.toFixed(6),
        r.total_moment.toFixed(4), ...r.atom_moments.map((m) => m.toFixed(4))].join(","))].join("\n") + "\n";
  }

  async setPaper(setId: string): Promise<PaperLinkOut> {
    const set = this.findSet(setId);
    if (set.set_kind === "magnetic-orders") {
      const files: Record<string, string> = { "magnetic-orders.csv": await this.setMagneticOrders(setId) };
      files["README.txt"] = readme(`the magnetic orders ${set.name}`, files);
      return paperLink(`${set.name}-for-paper`, files);
    }
    if (set.set_kind === "elastic-constants") {
      const files: Record<string, string> = { "elastic-constants.csv": await this.setElasticConstants(setId) };
      files["README.txt"] = readme(`the elastic constants ${set.name}`, files);
      return paperLink(`${set.name}-for-paper`, files);
    }
    if (set.set_kind === "equation-of-state") {
      const files: Record<string, string> = { "equation-of-state.csv": await this.setEquationOfState(setId) };
      files["README.txt"] = readme(`the equation of state ${set.name}`, files);
      return paperLink(`${set.name}-for-paper`, files);
    }
    if (set.job_ids.some((id) => this.findJob(id).script)) {
      throw new ApiError(409, `the job set ${set.name} holds script jobs, which have no download for a paper as a set`);
    }
    const comparison = await this.setComparison(setId);
    const results: { job: JobOut; out: ResultOut }[] = [];
    for (const id of set.job_ids) {
      const job = this.findJob(id).out;
      if (job.state !== "finished") continue;
      const out = await this.result(id);
      if (out.summary.status === "completed") results.push({ job, out });
    }
    if (results.length === 0) {
      throw new ApiError(409, `no job of the job set ${set.name} has a completed result, so there is nothing to download for a paper`);
    }
    const files: Record<string, string> = {};
    for (const { job, out } of results) Object.assign(files, await this.paperFiles(job, out, `${job.name}/`));
    files["structures.xyz"] = structuresXyz(results);
    files["comparison.csv"] = setEnergiesCsv(comparison.groups, comparison.stand_in);
    // One factor for the set's spectra when every job starts with the same one, as the set page and
    // the service (storage/paper.py, level_spectra) choose it; the mock's sets have one level of theory.
    const starts = await Promise.all(results.map(async ({ job }) =>
      startingFactorFor(this.irRecords.get(job.job_id)?.scale_factor, await this.scaleFactors(job.job_id))));
    files["spectra.csv"] = setSpectraCsv(results, commonFactor(starts) ?? 1, 10);
    files["METHODS.md"] = `# Methods: ${set.name}\n\nAll results are gas-phase values.\n\n${comparison.methods_paragraph}\n`;
    files["README.txt"] = readme(`the job set ${set.name}`, files);
    return paperLink(`${set.name}-for-paper`, files);
  }

  private async paperFiles(job: JobOut, out: ResultOut, prefix: string): Promise<Record<string, string>> {
    const stem = prefix + job.name;
    const stub = out.summary.stand_in;
    const files: Record<string, string> = {};
    const m = out.result.final_molecule;
    if (m) files[`${stem}.xyz`] = moleculeXyz(m, `${job.name} ${job.method}/${job.basis} job ${job.job_id} (gas phase)`, stub);
    files[`${stem}-summary.txt`] = resultSummaryText(job, out);
    files[`${stem}-result.json`] = JSON.stringify(out.result, null, 1) + "\n";
    const vib = out.result.vibrations;
    const saved = this.irRecords.get(job.job_id);
    if (vib) {
      // The factor the IR tab starts with, as the service chooses it (storage/paper.py, job_factor).
      const start = startingFactorFor(saved?.scale_factor, await this.scaleFactors(job.job_id));
      files[`${stem}-frequencies.csv`] = frequenciesCsv(scaleModes(vib.frequencies_cm1, vib.ir_intensities_km_mol, start.factor),
        start.factor, saved?.fwhm ?? 10, stub, start.source);
    }
    if (saved?.peaks?.length) files[`${stem}-measured-peaks.json`] = JSON.stringify(saved, null, 1) + "\n";
    return files;
  }

  /** The service's spectrum match (core/spectrum_match.py) through its copy, mock/spectrumMatch.ts. */
  async spectrumMatch(setId: string, body: SpectrumMatchIn): Promise<SpectrumMatchOut> {
    this.ready();
    if ((body.trace == null) === (body.peaks == null)) throw new ApiError(422, "give exactly one of trace and peaks");
    const measured: MeasuredInput = body.trace ? { trace: body.trace } : { peaks: body.peaks! };
    const rows = this.findSet(setId).job_ids.map((id) => {
      const job = this.jobsById.get(id)!;
      const result = job.out.state === "finished" ? RESULTS[job.result] : undefined;
      const vib = result ? result.result.vibrations : null;
      if (!vib) {
        return { job_id: id, name: job.out.name, score: null, reason: result ? "no frequencies" : "no result yet" };
      }
      const modes = vib.frequencies_cm1.map((f, i) => [f, vib.ir_intensities_km_mol[i]!] as [number, number]);
      try {
        return { job_id: id, name: job.out.name, score: matchScore(modes, body.factor, body.fwhm, measured), reason: null };
      } catch (error) {
        throw new ApiError(422, (error as Error).message);
      }
    });
    const order = rows.map((r, i) => [r, i] as const).sort(([a, i], [b, j]) =>
      (a.score === null ? 1 : 0) - (b.score === null ? 1 : 0) || (b.score ?? 0) - (a.score ?? 0) || i - j);
    const sorted = order.map(([r]) => r);
    const best = bestMatch(sorted.map((r) => [r.job_id, r.score]));
    const kind = body.trace ? "trace" as const : "peaks" as const;
    return { rows: sorted, kind, best_job_id: best, note: SPECTRUM_MATCH_NOTE,
      best_note: best !== null ? null : sorted.some((r) => r.score)
        ? `No molecule's score leads the next by ${BEST_MARGIN.toFixed(2)} or more, so the workbench names no best match.`
        : "Every score is 0, so no molecule matches the measured spectrum.",
      explanation: `${kind === "trace" ? TRACE_EXPLANATION : PEAK_EXPLANATION} ${COMMON_EXPLANATION}` };
  }

  async cancelSet(setId: string): Promise<SetOut> {
    this.ready();
    const set = this.findSet(setId);
    for (const id of set.job_ids) {
      const job = this.jobsById.get(id)!;
      if (!TERMINAL.includes(job.out.state)) this.moveTo(job, "cancelled", this.clock.now());
    }
    this.tick();
    return this.setOut(set);
  }

  async rescheduleSet(setId: string, notBefore: string | null): Promise<SetOut> {
    this.ready();
    const set = this.findSet(setId);
    for (const id of set.job_ids) {
      const job = this.jobsById.get(id)!;
      if (job.out.state === "queued") this.update(job, { not_before: notBefore });
    }
    this.tick();
    return this.setOut(set);
  }

  async targets(): Promise<TargetOut[]> {
    this.ready();
    return [...this.targetConfigs.keys()].sort().map((name) => this.targetOut(name));
  }

  async patchTarget(name: string, body: TargetPatch): Promise<TargetOut> {
    this.ready();
    const current = this.targetConfigs.get(name);
    if (!current) throw new ApiError(404, `there is no compute target named '${name}'`);
    for (const text of body.run_windows ?? []) {
      try {
        parseWindow(text);
      } catch (error) {
        throw new ApiError(422, `run_windows: Value error, ${(error as Error).message}`);
      }
    }
    const next: TargetConfig = { ...current };
    if (body.max_concurrent != null) next.max_concurrent = body.max_concurrent;
    if (body.cpus_per_job != null) next.cpus_per_job = body.cpus_per_job;
    if (body.gpu_devices != null) next.gpu_devices = body.gpu_devices;
    if (body.jobs_per_gpu != null) next.jobs_per_gpu = body.jobs_per_gpu;
    if (body.run_windows != null) next.run_windows = body.run_windows;
    if (body.min_free_disk_mb != null) next.min_free_disk_mb = body.min_free_disk_mb;
    if (body.gpu_memory_gb != null) {
      if (body.gpu_memory_gb < 0.25 || body.gpu_memory_gb > 1024) {
        throw new ApiError(422, "gpu_memory_gb: Input should be from 0.25 to 1024");
      }
      next.gpu_memory_gb = body.gpu_memory_gb;
    }
    if (body.remote != null && current.remote) next.remote = body.remote;
    for (const key of body.clear ?? []) next[key] = null;
    this.targetConfigs.set(name, next);
    this.tick();
    return this.targetOut(name);
  }

  async createTarget(body: TargetConfig): Promise<TargetOut> {
    this.ready();
    if (this.targetConfigs.has(body.name)) throw new ApiError(409, `a target named '${body.name}' already exists`);
    this.targetConfigs.set(body.name, structuredClone(body));
    this.checkedAt.set(body.name, this.clock.now());
    if (body.remote) this.remotes.set(body.name, this.newRemote(body));
    if (body.kind === "slurm") {
      const limits = this.currentSettings.approval;
      if (!limits.targets_requiring_approval.includes(body.name)) limits.targets_requiring_approval.push(body.name);
    }
    this.emitTarget(body.name);
    return this.targetOut(body.name);
  }

  async deleteTarget(name: string): Promise<void> {
    this.ready();
    this.config(name);
    if (name === "local") throw new ApiError(409, "the local target cannot be removed");
    const open = [...this.jobsById.values()].filter((j) => j.out.target === name && !TERMINAL.includes(j.out.state));
    if (open.length) {
      throw new ApiError(409, `target ${name} has ${open.length} queued or running job(s); cancel them or let them finish first`);
    }
    this.targetConfigs.delete(name);
    this.remotes.delete(name);
  }

  async connectTarget(name: string): Promise<TargetOut> {
    this.startLogin(name);
    return this.targetOut(name);
  }

  private startLogin(name: string): void {
    const r = this.remote(name);
    if (r.interactive === "closed") {
      r.interactive = "connecting";
      r.lastError = null;
      r.pod = null;
      const login: MockRemote["steps"] = r.flow === "cilogon" ? ["device"] : ["password", "duo"];
      r.steps = r.trusted ? login : ["host_key", ...login];
      this.nextPrompt(name, r);
    }
  }

  async clusterSetups(): Promise<ClusterSetupOut[]> {
    this.ready();
    return [...this.setups.keys()].sort().map((name) => this.setupOut(name));
  }

  async startClusterSetup(body: ClusterSetupIn): Promise<ClusterSetupOut> {
    this.ready();
    const { name, portal_url = null, port = 22, username, identity_file = null } = body;
    const host = portal_url ? new URL(portal_url).hostname : body.host!;
    if (this.targetConfigs.has(name)) throw new ApiError(409, `a target named '${name}' already exists`);
    if (this.setups.has(name)) throw new ApiError(409, `a cluster named '${name}' is already being set up`);
    const config = structuredClone(this.targetConfigs.get("hpc")!);
    Object.assign(config, { name, engine: "real" });
    Object.assign(config.remote!, { connection: portal_url ? "portal" : "ssh", portal_url, host, port, username, identity_file, runtime: "cluster", modules: [], automation: null });
    this.setups.set(name, { config, checkedAt: null, test: NO_TEST });
    this.remotes.set(name, this.newRemote(config));
    this.startLogin(name);
    return this.setupOut(name);
  }

  async cancelClusterSetup(name: string): Promise<void> {
    this.setup(name);
    this.setups.delete(name);
    this.remotes.delete(name);
  }

  async connectClusterSetup(name: string): Promise<ClusterSetupOut> {
    this.setup(name);
    this.startLogin(name);
    return this.setupOut(name);
  }

  async checkClusterSetup(name: string): Promise<ClusterSetupOut> {
    const setup = this.setup(name);
    if (this.remote(name).interactive !== "open") throw new ApiError(503, `Connect to ${setup.config.remote!.host} first; the checks run over your login.`);
    setup.checkedAt = iso(this.clock.now());
    return this.setupOut(name);
  }

  async proposeClusterSettings(name: string, settings: ClusterSettings): Promise<SetupProposalOut> {
    return demoProposal(this.setup(name).config.remote!.username, settings);
  }

  async clusterTestScript(name: string, settings: ClusterSettings): Promise<ClusterTestScriptOut> {
    const user = this.setup(name).config.remote!.username;
    this.chosen(settings);
    const script = demoScript(user, settings);
    return { script, sha256: demoHash(script), folder: `/home/${user}/scratch/qcw/setup-test` };
  }

  async submitClusterTest(name: string, body: ClusterTestIn): Promise<ClusterSetupOut> {
    const setup = this.setup(name);
    const shown = await this.clusterTestScript(name, body.settings ?? {});
    if (shown.sha256 !== body.script_sha256) throw new ApiError(409, "The settings changed after the script was shown. Look at the script again, then submit it.");
    const now = this.clock.now();
    setup.test = { ...NO_TEST, state: "waiting", message: "Slurm accepted the test job, and it waits to start.", slurm_id: "4243",
      submitted_at: iso(now), next_check_at: iso(now + 20_000) };
    this.emitTarget(name);
    return this.setupOut(name);
  }

  /** The demonstration's test job ends as `test` says. */
  endClusterTest(name: string, test: Partial<ClusterTestOut>): void {
    const setup = this.setup(name);
    setup.test = { ...setup.test, next_check_at: null, ...test };
    this.emitTarget(name);
  }

  async acceptClusterSetup(name: string, settings: ClusterSettings): Promise<TargetOut> {
    const { config } = this.setup(name);
    this.chosen(settings);
    const proposed = Object.fromEntries(demoProposal(config.remote!.username, settings).settings.map((s) => [s.key, s.value]));
    const v = { ...proposed, ...settings } as Required<ClusterSettings>;
    Object.assign(config, { cpus_per_job: v.cpus_per_job, max_concurrent: v.max_concurrent });
    Object.assign(config.remote!, { remote_root: v.remote_root, setup: v.setup });
    Object.assign(config.remote!.slurm!, { account: v.account, partition: v.partition, time_limit: v.time_limit,
      mem_per_job: v.mem_per_job, gpus_per_job: v.gpus_per_job, gpu_type: v.gpu_type });
    this.setups.delete(name);
    this.targetConfigs.set(name, config);
    this.checkedAt.set(name, this.clock.now());
    this.emitTarget(name);
    return this.targetOut(name);
  }

  private chosen(settings: ClusterSettings): void {
    if (settings.account == null) throw new ApiError(422, "Choose first: Account to charge.");
  }

  private setup(name: string) {
    this.ready();
    const setup = this.setups.get(name);
    if (!setup) throw new ApiError(404, `there is no cluster setup named '${name}'`);
    return setup;
  }

  private setupOut(name: string): ClusterSetupOut {
    const { config, checkedAt, test } = this.setups.get(name)!;
    const { host, port, username, portal_url = null } = config.remote!;
    return structuredClone({ name, host, portal_url, port, username, connection: this.connectionOut(name)!, checking: false,
      checked_at: checkedAt, checks: demoChecks(checkedAt !== null),
      proposal: checkedAt === null ? null : demoProposal(username, {}), test,
      report: test.state === "refused" || test.missing.length ? `Hello,\n\nWhat is missing:\n- ${test.missing[0] ?? test.slurm_message}\n` : null });
  }

  async disconnectTarget(name: string): Promise<TargetOut> {
    const r = this.remote(name);
    Object.assign(r, { interactive: "closed", prompt: null, steps: [], connectedSince: null, pod: null });
    this.emitTarget(name);
    return this.targetOut(name);
  }

  async authPrompts(): Promise<AuthPromptOut[]> {
    this.ready();
    return [...this.remotes.values()].flatMap((r) => (r.prompt ? [structuredClone(r.prompt)] : []));
  }

  async answerPrompt(promptId: string, body: AuthAnswerIn): Promise<void> {
    this.ready();
    const [name, r] = this.promptOwner(promptId);
    const prompt = r.prompt!;
    if (prompt.kind === "host_key") {
      if (body.accept_host_key == null) throw new ApiError(422, "a host-key prompt is answered with accept_host_key alone");
      if (!body.accept_host_key) {
        const host = this.config(name).remote!.host;
        Object.assign(r, { interactive: "closed", prompt: null, steps: [],
          lastError: `You did not trust the host key of ${host}, so the workbench did not connect.` });
        this.emitTarget(name);
        return;
      }
      r.trusted = true;
    } else if ((body.responses ?? []).length !== prompt.fields.length) {
      throw new ApiError(422, `this prompt needs ${prompt.fields.length} answer(s), not ${(body.responses ?? []).length}`);
    }
    const step = r.steps.shift();
    if (r.steps.length) {
      this.nextPrompt(name, r);
      return;
    }
    r.prompt = null;
    if (step === "device") {
      // Signed in at CILogon; Slurm now starts a login pod when it has room.
      r.pod = "waiting";
      if (r.capacity !== "waiting") this.finishPod(name, r);
      else this.emitTarget(name);
      return;
    }
    this.open(name, r);
  }

  async cancelPrompt(promptId: string): Promise<void> {
    this.ready();
    const [name, r] = this.promptOwner(promptId);
    Object.assign(r, { interactive: "closed", prompt: null, steps: [],
      lastError: "You cancelled the login in the workbench window." });
    this.emitTarget(name);
  }

  async forgetHostKey(name: string): Promise<TargetOut> {
    this.remote(name).trusted = false;
    this.emitTarget(name);
    return this.targetOut(name);
  }

  async automationKey(name: string, body: AutomationKeyIn): Promise<AutomationSetupOut> {
    const config = this.config(name);
    this.remote(name);
    if (config.kind !== "slurm") throw new ApiError(409, "only a Slurm target can have an automation host");
    config.remote!.automation = { host: body.host, port: body.port ?? 22, username: body.username ?? null,
      identity_file: `~/.local/share/qchem-workbench/remote/targets/${name}/automation_ed25519`,
      source_addresses: body.source_addresses, address_family: body.address_family ?? "any" };
    this.emitTarget(name);
    return this.automationOut(name, false);
  }

  async installGuard(name: string): Promise<AutomationSetupOut> {
    const r = this.remote(name);
    if (!this.config(name).remote!.automation) throw new ApiError(409, `target ${name} has no automation host; create its key first`);
    if (r.interactive !== "open") {
      throw new ApiError(503, `Installing the guard needs your interactive login to ${this.config(name).remote!.host}. Connect from the workbench window.`);
    }
    return this.automationOut(name, true);
  }

  async checkAutomation(name: string): Promise<TargetOut> {
    const r = this.remote(name);
    if (!this.config(name).remote!.automation) throw new ApiError(409, `target ${name} has no automation host; create its key first`);
    // The demonstration host answers at once; the service's check ends after the login and one squeue.
    const now = iso(this.clock.now());
    r.automation = "open";
    r.automationCheck = { started_at: now, finished_at: now, ok: true, error: null };
    this.emitTarget(name);
    return this.targetOut(name);
  }

  async buildImage(name: string, body: ImageBuildIn): Promise<TargetOut> {
    const r = this.remote(name);
    if (this.config(name).engine === "stub") throw new ApiError(409, `target ${name} runs the stub engine, which needs no image`);
    if (r.image.state === "uploading" || r.image.state === "building") {
      throw new ApiError(409, `The engine image of target ${name} is ${r.image.state}. Wait for that build to end, or cancel it first with: qcw targets image cancel ${name}`);
    }
    const sif = `${this.config(name).remote!.remote_root}/images/qcw-engine-demo.sif`;
    r.image = { state: "building", reference: sif, digest: "sha256:" + "0".repeat(64), build_job: "4242",
      message: `Demonstration: building ${body.image ?? "the engine image"} as ${sif} in Slurm job 4242; nothing is uploaded.`,
      updated_at: iso(this.clock.now()) };
    this.emitTarget(name);
    return this.targetOut(name);
  }

  async cancelImageBuild(name: string): Promise<TargetOut> {
    const r = this.remote(name);
    if (r.image.state !== "uploading" && r.image.state !== "building") {
      throw new ApiError(409, `No image build runs for target ${name}; its engine image is ${r.image.state}.`);
    }
    const host = this.config(name).remote!.host;
    r.image = { ...r.image, state: "cancelled", updated_at: iso(this.clock.now()),
      message: `You cancelled the image build (Slurm job ${r.image.build_job}) on ${host}.` };
    this.emitTarget(name);
    return this.targetOut(name);
  }

  async settings(): Promise<Settings> {
    this.ready();
    return structuredClone(this.currentSettings);
  }

  async patchSettings(body: SettingsPatch): Promise<Settings> {
    this.ready();
    const s = this.currentSettings;
    this.currentSettings = { ...s, port: body.port ?? s.port,
      engine_image: body.engine_image ?? s.engine_image,
      projects_root: body.projects_root !== undefined ? body.projects_root : s.projects_root,
      notifications: body.notifications ?? s.notifications,
      name_lookup: body.name_lookup ?? s.name_lookup,
      start_mode: body.start_mode ?? s.start_mode };
    return structuredClone(this.currentSettings);
  }

  async setApprovalLimits(body: ApprovalLimits): Promise<Settings> {
    this.ready();
    this.currentSettings = { ...this.currentSettings, approval: structuredClone(body) };
    return structuredClone(this.currentSettings);
  }

  async approvals(): Promise<JobOut[]> {
    this.ready();
    return [...this.jobsById.values()].map((j) => j.out)
      .filter((j) => j.state === "queued" && j.approval === "pending" && !j.cancel_requested)
      .sort((a, b) => b.created_at.localeCompare(a.created_at))
      .map((j) => structuredClone(j));
  }

  async approve(jobId: string, body?: ApproveIn): Promise<JobOut> {
    this.ready();
    if (body?.stop_asking_for_agent_scripts) this.checkAgentApprovalOff();
    const job = this.pending(jobId);
    if (body?.stop_asking_for_agent_scripts) {
      this.currentSettings = { ...this.currentSettings, agent_script_approval: false };
    }
    this.update(job, { approval: "approved" });
    this.tick();
    return structuredClone(job.out);
  }

  /** Approve every job of the submission that still waits, as POST /approvals/submissions/{id}/approve does. */
  async approveSubmission(submissionId: string, body?: ApproveIn): Promise<JobOut[]> {
    this.ready();
    if (body?.stop_asking_for_agent_scripts) this.checkAgentApprovalOff();
    const waiting = [...this.jobsById.values()].filter((j) => j.out.submission_id === submissionId &&
      j.out.state === "queued" && j.out.approval === "pending" && !j.out.cancel_requested);
    if (waiting.length === 0) throw new ApiError(404, `no job of submission ${submissionId} waits for approval`);
    if (body?.stop_asking_for_agent_scripts) {
      this.currentSettings = { ...this.currentSettings, agent_script_approval: false };
    }
    for (const job of waiting) this.update(job, { approval: "approved" });
    this.tick();
    return waiting.map((j) => structuredClone(j.out));
  }

  async reject(jobId: string): Promise<JobOut> {
    this.ready();
    const job = this.pending(jobId);
    this.update(job, { approval: "rejected" });
    this.moveTo(job, "cancelled", this.clock.now());
    this.tick();
    return structuredClone(job.out);
  }

  async rebuildIndex(): Promise<RebuildOut> {
    this.ready();
    return { projects: this.projectList.length, jobs: this.jobsById.size,
      sets: this.setsById.size, problems: [] };
  }

  async methods(): Promise<MethodsOut> {
    this.ready();
    return structuredClone(METHODS);
  }

  /** The mock searches the same names as the service, from basis.json (name, display, elements). */
  async basisSets(q: string, limit = 20): Promise<BasisListOut> {
    this.ready();
    const wanted = basisKey(q);
    const hits = wanted === "" ? [] : BASIS_NAMES.filter(([, display]) => basisKey(display).includes(wanted))
      .sort(([, a], [, b]) => rank(basisKey(a), wanted) - rank(basisKey(b), wanted) || basisKey(a).length - basisKey(b).length
        || basisKey(a).localeCompare(basisKey(b)));
    return { curated: structuredClone(METHODS.bases), matches: hits.slice(0, limit).map(([name, display]) => ({ name, display })) };
  }

  async checkBasis(name: string, elements: string[]): Promise<BasisCheckOut> {
    this.ready();
    const entry = BASIS_NAMES.find(([, display]) => basisKey(display) === basisKey(name));
    if (entry === undefined) {
      const close = BASIS_NAMES.filter(([, display]) => basisKey(display).includes(basisKey(name))).slice(0, 3).map(([, d]) => d);
      return { ok: false, message: `unknown basis set '${name}'${close.length ? `; close matches: ${close.join(", ")}` : ""}`, suggestions: close };
    }
    const covered = new Set(entry[2].split(" ").filter(Boolean));
    const missing = covered.size === 0 ? [] : [...new Set(elements)].filter((e) => !covered.has(e)).sort();
    if (missing.length > 0) {
      return { ok: false, suggestions: [], message: `${entry[1]} does not cover ${missing.join(", ")}; choose a basis set that defines every element in the molecule` };
    }
    return { ok: true, message: `${entry[1]} covers ${elements.join(", ") || "every element"}.`, suggestions: [] };
  }

  /** The browser has no RDKit, so the mock prepares only the SMILES strings in prepared.json. */
  async prepareMolecule(body: PrepareIn): Promise<PreparedOut> {
    this.ready();
    const known = body.format === "smiles" ? PREPARED[body.text.trim()] : undefined;
    if (known === undefined) {
      throw new ApiError(422, "the demonstration can prepare only these SMILES strings: " +
        `${Object.keys(PREPARED).join(", ")}; the real service prepares any structure`);
    }
    const prepared = structuredClone(known);
    if (body.charge !== undefined && body.charge !== null && prepared.molecule !== null && body.charge !== prepared.molecule.charge) {
      throw new ApiError(422, `charge ${body.charge} contradicts the SMILES formal charge ${prepared.molecule?.charge}`);
    }
    if (body.name && prepared.molecule !== null && prepared.xyz !== null) {
      prepared.molecule.name = body.name;
      prepared.xyz = prepared.xyz.split("\n").map((line, i) => (i === 1 ? body.name : line)).join("\n");
    }
    return prepared;
  }

  /** The notes the jobs of an input would carry, read roughly: the browser has no RDKit. */
  async checkUnvalidated(body: UnvalidatedCheckIn): Promise<UnvalidatedCheckOut> {
    this.ready();
    // A script job carries the custom-script note, whatever it runs.
    if (readScriptTable(body.input_toml) !== null) return { unvalidated: [CUSTOM_SCRIPT_NOTE] };
    const input = readSubmittedInput(body.input_toml);
    return { unvalidated: inputNotes(input, input.molecules) };
  }

  /**
   * The browser has no RDKit, so the mock explains only the mistakes the service's explanations
   * were written for (chem/smiles_help.py) and reads the strings in prepared.json.
   */
  async checkSmiles(text: string, signal?: AbortSignal): Promise<CheckOut> {
    this.ready();
    signal?.throwIfAborted();
    const t = text.trim();
    const explained = MOCK_CHECKS[t];
    if (explained !== undefined) return structuredClone(explained);
    const known = PREPARED[t];
    const fragments = t.split(".").length;
    return { ok: true, formula: known?.formula ?? null, atoms: known?.molecule?.elements.length ?? null,
      fragments, problems: [], looks_like_name: false };
  }

  /** The mock draws one fixed picture; the service draws the structure it is given. */
  async depict(body: DepictIn, signal?: AbortSignal): Promise<Blob> {
    this.ready();
    signal?.throwIfAborted();
    if (body.text.trim() === "") throw new ApiError(422, "RDKit could not read this structure");
    return new Blob([depictionSvg], { type: "image/svg+xml" });
  }

  async depictMolblock(body: DepictIn): Promise<DepictOut> {
    this.ready();
    if (body.text.trim() === "") throw new ApiError(422, "RDKit could not read this structure");
    return { molblock: ["", "     Mock          2D", "", "  2  1  0  0  0  0  0  0  0  0999 V2000",
      "    0.0000    0.0000    0.0000 C   0  0", "    1.2500    0.0000    0.0000 O   0  0",
      "  1  2  1  0", "M  END", ""].join("\n") };
  }

  /**
   * The mock knows two names, the ones PubChem answered for when this was written (2026-11-25);
   * it sends nothing anywhere. Like the service, it answers 409 while name lookup is off.
   */
  /** The demonstration answers one entry, 1L2Y (a trimmed Trp-cage header), and says it has no other. */
  async fetchPdbEntry(pdbId: string): Promise<FetchedFileOut> {
    this.ready();
    if (!this.currentSettings.name_lookup) {
      throw new ApiError(409, "lookups are turned off in the settings, so nothing is sent to the RCSB; turn them on, " +
        "or download the file and open it");
    }
    const id = pdbId.trim();
    // The service's rule (structio/rcsb.py, PDB_ID).
    if (!/^([0-9][A-Za-z0-9]{3}|pdb_[0-9][A-Za-z0-9]{7})$/i.test(id)) {
      throw new ApiError(422, `"${id.slice(0, 20)}" is not a PDB ID: four characters starting with a digit, such as 1L2Y, or pdb_ and eight characters`);
    }
    const upper = id.length === 4 ? id.toUpperCase() : id.toLowerCase();
    if (upper !== "1L2Y") throw new ApiError(422, `the RCSB has no entry ${upper}`);
    return { file_name: "1L2Y.cif", text: "data_1L2Y\n#\n" };
  }

  async lookupName(name: string): Promise<NameLookupOut> {
    this.ready();
    if (!this.currentSettings.name_lookup) {
      throw new ApiError(409, "name lookup is turned off in the settings, so no name is sent to PubChem; " +
        "turn it on in the settings to look names up");
    }
    // The service refuses text that cannot be a name before it sends anything (chem/pubchem.py).
    if (/[\u0000-\u001f\u007f-\u009f]/.test(name)) {
      throw new ApiError(422, "a molecule name is text without control characters");
    }
    const query = name.trim().replace(/\s+/g, " ");
    if (query.length === 0) throw new ApiError(422, "type a molecule name to look up");
    if (query.length > 200) throw new ApiError(422, "a molecule name has at most 200 characters");
    const matches = MOCK_COMPOUNDS[query.toLowerCase()];
    if (matches === undefined) {
      throw new ApiError(404, `the demonstration knows only the names ${Object.keys(MOCK_COMPOUNDS).join(" and ")}; the real service asks PubChem for ${JSON.stringify(query)}`);
    }
    return { query, matches, ...matches[0]! };
  }

  async startMode(): Promise<StartModeOut> {
    this.ready();
    return { mode: this.currentSettings.start_mode, help: { ...START_MODE_HELP },
      boot_can_be_set_here: false, boot_command: BOOT_COMMAND };
  }

  /** Like the service on Linux: none and login change at once, and the boot mode is refused with its command. */
  async setStartMode(mode: StartMode): Promise<Settings> {
    this.ready();
    const current = this.currentSettings.start_mode;
    if (mode === current) return structuredClone(this.currentSettings);
    if (mode === "boot" || current === "boot") {
      const command = mode === "boot" ? BOOT_COMMAND : "sudo qcw service uninstall --at-boot";
      throw new ApiError(409, "Changing the boot start needs administrator rights, which the workbench service " +
        "does not have. Run this in your own terminal, where it asks for your password itself (this window never " +
        `asks for a password): ${command}`);
    }
    this.currentSettings = { ...this.currentSettings, start_mode: mode };
    return structuredClone(this.currentSettings);
  }

  /** The mock holds no job files, so its archive is a real ZIP holding only a note about that, as a data: link.
   *  The teaching project's archive also shows the files-left-out case: it says two files were left out and
   *  lists them in its METHODS.md, as the service's archive does. */
  async projectArchive(project: string): Promise<ArchiveLinkOut> {
    this.ready();
    const found = this.findProject(project);
    const folder = found.path.split(/[\\/]/).pop() || slug(found.name);
    const files: Record<string, string> = {
      [`${folder}/README.txt`]: "A demonstration archive from the mock API: it holds no job files. " +
        "The service's archive holds the project's records, results and raw output.\n",
    };
    const skipped = found.project_id === "prj-teaching"
      ? ["jobs/job-scf-failed/scratch (a symbolic link, not a plain file)",
        "jobs/job-scf-failed/output/pyscf.log.1 (hard-linked under a second name)"] : [];
    if (skipped.length > 0) {
      files[`${folder}/METHODS.md`] = "# Methods\n\nA demonstration archive from the mock API.\n\n" +
        "## Files left out of this archive\n\n" + skipped.map((f) => `- ${f}`).join("\n") + "\n";
    }
    const zip = zipFiles(files);
    let binary = "";
    for (const byte of zip) binary += String.fromCharCode(byte);
    return { url: `data:application/zip;base64,${btoa(binary)}`, filename: `${folder}.zip`, expires_in_seconds: 60,
      files: Object.keys(files).length, skipped: skipped.length };
  }

  /** The mock has no editor service: a session it opens holds no structure, and its editor page
   *  shows the sign-in message. Closing a session changes nothing. */
  async openEditorSession(_body: EditorSessionIn): Promise<EditorStateOut> {
    this.ready();
    this.editorSessions += 1;
    return { session_id: `mock-editor-${this.editorSessions}`, revision: 0, structures: [], active: 0, selection: [],
      can_undo: false, can_redo: false, log_lines: 0 };
  }

  async closeEditorSession(_sessionId: string): Promise<void> {
    this.ready();
  }

  async setEmailPassword(password: string): Promise<void> {
    this.ready();
    if (this.currentSettings.notifications.email === null) {
      throw new ApiError(409, "set up email notifications before their password");
    }
    if (password.length === 0) throw new ApiError(422, "password: the password cannot be empty");
  }

  subscribe(listener: (event: LiveEvent) => void): () => void {
    this.listeners.add(listener);
    queueMicrotask(() => listener({ kind: "link", state: this.link === "down" ? "retrying" : this.link }));
    return () => this.listeners.delete(listener);
  }

  // Internals ------------------------------------------------------------------------------

  private reachable(): void {
    if (this.link === "down") {
      throw new ServiceUnreachable("the workbench service is not answering at http://127.0.0.1:8765");
    }
  }

  private ready(whileRebuilding = false): void {
    this.reachable();
    if (this.link === "signed-out") {
      throw new ApiError(401, "this request carries no valid credential; the command line reads " +
        "the token from the workbench's data folder, and the browser signs in through qcw open");
    }
    if (this.rebuilding && !whileRebuilding) {
      throw new ApiError(503, REASON_MESSAGE.not_ready, "not_ready");
    }
  }

  private id(prefix: string): string {
    this.counter += 1;
    return `${prefix}-${this.counter.toString().padStart(4, "0")}`;
  }

  private emit(event: LiveEvent): void {
    for (const listener of this.listeners) listener(event);
  }

  private emitTarget(name: string): void {
    this.seq += 1;
    if (this.setups.has(name)) {
      this.emit({ kind: "cluster-setup", id: `mock:${this.seq}`, setup: this.setupOut(name) });
      return;
    }
    this.emit({ kind: "target", id: `mock:${this.seq}`, target: this.targetOut(name) });
  }

  private emitJob(out: JobOut): void {
    this.seq += 1;
    this.emit({ kind: "job", id: `mock:${this.seq}`, job: structuredClone(out) });
  }

  private update(job: MockJob, changes: Partial<JobOut>): void {
    job.out = { ...job.out, ...changes };
    this.emitJob(job.out);
  }

  private moveTo(job: MockJob, state: JobState, now: number, extra: Partial<JobOut> = {}): void {
    const order: JobState[] = ["queued", "submitted", "running", "finished"];
    const from = order.indexOf(job.out.state);
    if (TERMINAL.includes(job.out.state) || (order.includes(state) && order.indexOf(state) <= from)) {
      throw new Error(`a job's state only moves forward: ${job.out.state} to ${state}`);
    }
    job.phaseSince = now;
    // As the service records it when the job is handed over: <remote_root>/jobs/<job id> on the
    // host of a remote target, kept from then on whatever happens to the target.
    const remote = this.targetConfigs.get(job.out.target)?.remote;
    if (state === "submitted" && remote) extra = { ...extra, remote_folder: `${remote.remote_root}/jobs/${job.out.job_id}` };
    // An ended job's result says how it ended, so its progress is cleared, as the service does.
    this.update(job, { ...extra, state, holds: [], ...(TERMINAL.includes(state) ? { progress: null } : {}),
      history: [...job.out.history, { state, at: iso(now) }],
      last_confirmed_at: iso(now), confirmed_current: true, confirmation: "current" });
  }

  private sortedQueue(): MockJob[] {
    return [...this.jobsById.values()].filter((j) => j.out.state === "queued")
      .sort((a, b) => b.out.priority - a.out.priority || a.out.position - b.out.position);
  }

  private holdsFor(job: MockJob, now: number, running: Map<string, number>): HoldOut[] {
    const o = job.out;
    const config = this.targetConfigs.get(o.target)!;
    const holds: HoldOut[] = [];
    if (o.approval === "pending") {
      holds.push({ code: "awaiting_approval",
        message: "waiting for the researcher's approval in the workbench window" });
    }
    const pending = o.depends_on.filter((d) => {
      const deps = this.setsById.get(d)?.job_ids ?? [d];
      return !deps.every((id) => this.jobsById.get(id)?.out.outcome === "completed");
    });
    if (pending.length > 0) {
      holds.push({ code: "dependency", message: `waiting for ${pending.length} job(s) it depends ` +
        `on to finish: ${pending.join(", ")}` });
    }
    if (o.not_before !== null && now < Date.parse(o.not_before)) {
      holds.push({ code: "start_time", message: `scheduled to start at ${formatLocal(Date.parse(o.not_before))}` });
    }
    const windows = config.run_windows.map(parseWindow);
    if (!windowOpen(windows, new Date(now))) {
      const opening = nextOpening(windows, new Date(now));
      holds.push({ code: "run_window", message: `outside the run windows of target ${o.target} ` +
        `(${config.run_windows.join(", ")})` +
        (opening ? `; the next window opens at ${formatLocal(opening.getTime())}` : "") });
    }
    if (this.unavailable.has(o.target)) {
      holds.push({ code: "target_unavailable", message: this.unavailable.get(o.target)! });
    }
    if (holds.length === 0 && (running.get(o.target) ?? 0) >= config.max_concurrent) {
      holds.push({ code: "target_full", message: `target ${o.target} runs at most ` +
        `${config.max_concurrent} job(s) at once, and that many are running` });
    }
    return holds;
  }

  private dependencyNames(ids: string[]): string[] {
    return ids.map((id) => this.jobsById.get(id)?.out.name ?? SEED_JOBS.find((j) => j.job_id === id)?.name ?? id);
  }

  private decide(job: MockJob, now: number): void {
    const failedDep = job.out.depends_on.flatMap((d) => this.setsById.get(d)?.job_ids ?? [d])
      .map((id) => this.jobsById.get(id)?.out)
      .find((d) => d && (d.state === "failed" || d.state === "cancelled" || d.outcome === "failed"));
    if (failedDep) {
      this.moveTo(job, "failed", now, { failure: { reason: "dependency_failed",
        message: `job ${failedDep.job_id}, which this job depends on, did not complete`,
        dependency_id: failedDep.job_id } });
      return;
    }
    const running = new Map<string, number>();
    for (const j of this.jobsById.values()) {
      if (ACTIVE.includes(j.out.state)) running.set(j.out.target, (running.get(j.out.target) ?? 0) + 1);
    }
    const holds = this.holdsFor(job, now, running);
    if (holds.length > 0) {
      if (JSON.stringify(holds) !== JSON.stringify(job.out.holds)) this.update(job, { holds });
      return;
    }
    const scheduled = job.out.not_before ? Date.parse(job.out.not_before) : null;
    const late = scheduled !== null && now - scheduled > LATE_SECONDS * 1000
      ? { scheduled_for: iso(scheduled), reason: "the workbench service was not running at the " +
          "scheduled start time, so the job started when it resumed" }
      : null;
    this.moveTo(job, "submitted", now, late ? { late_start: late } : {});
  }

  private create(spec: { project_id: string; task: Task | null; route: "cli" | "interface";
    actor: string | null; molecules: { name: string; result: string; atoms: number; task?: Task; reasons?: string[];
      unvalidated?: UnvalidatedCapability[]; structure?: MockJob["structure"] }[];
    approval_reasons: string[]; submission_reasons?: string[]; target: string; not_before: string | null; after: string[];
    priority: number; set_name: string | null; rerun_of?: string; method?: string | null;
    basis?: string | null; uvVis?: boolean; uvVisDisplay?: string | null;
    /** A script job's script; each job gets its own copy. */
    script?: MockScript; approval_skipped?: JobOut["approval_skipped"] }): SubmissionOut {
    const now = this.clock.now();
    const setId = spec.molecules.length > 1 || spec.set_name ? this.id("set") : null;
    const projectName = this.findProject(spec.project_id).name;
    const setName = setId === null ? null : spec.set_name ?? `${spec.molecules.length} molecules`;
    const lastPosition = Math.max(0, ...[...this.jobsById.values()].map((j) => j.out.position));
    // As the service does, a job set in `after` stands for each of its jobs.
    const after = [...new Set(spec.after.flatMap((a) => this.setsById.get(a)?.job_ids ?? [a]))];
    const submissionId = this.id("sub");
    const submissionReasons = spec.submission_reasons ?? [];
    const jobs = spec.molecules.map((m, i) => {
      const method = spec.method ?? "r2scan-3c";
      const own = [...spec.approval_reasons, ...(m.reasons ?? [])];
      const out: JobOut = {
        job_id: this.id("job"), project_id: spec.project_id, project_name: projectName, set_id: setId,
        set_name: setName, name: m.name, kind: "calculation", script: null, periodic: null,
        target: spec.target, task: m.task ?? spec.task, method,
        basis: spec.basis ?? (method === "r2scan-3c" ? "def2-mtzvpp" : "def2-tzvp"),
        method_display: methodDisplay(method, spec.basis ?? (method === "r2scan-3c" ? "def2-mtzvpp" : "def2-tzvp")),
        uv_vis_display: spec.uvVisDisplay ?? null,
        route: spec.route, actor: spec.actor, created_at: iso(now), state: "queued",
        outcome: null, failure: null, priority: spec.priority, position: lastPosition + i + 1,
        not_before: spec.not_before, approval: own.length || submissionReasons.length ? "pending" : "not_required",
        approval_reasons: own, submission_id: submissionId, submission_reasons: submissionReasons,
        cancel_requested: false, depends_on: after,
        depends_on_names: this.dependencyNames(after),
        rerun_of: spec.rerun_of ?? null, holds: [], late_start: null, remote_folder: null,
        history: [{ state: "queued", at: iso(now) }], confirmed_current: true, confirmation: "current",
        last_confirmed_at: iso(now),
        provisional_defaults: [...(spec.method ? PROVISIONAL.filter((k) => k !== "method") : PROVISIONAL),
          ...uvVisProvisional(spec.uvVisDisplay)].sort(),
        bundle_dir: `/home/researcher/qchem-workbench/jobs/${spec.project_id}`, begin_at: null, unconfirmed_reason: null, result_available: false,
        is_minimum: null, imaginary_count: null, progress: null,
        unvalidated: m.unvalidated ?? mockUnvalidated({ task: spec.task ?? "single-point", method, basis: spec.basis ?? null,
          uvVis: spec.uvVis ? {} : null, elements: [], charges: [] }),
      };
      if (spec.script) Object.assign(out, scriptFields(spec.script), { approval_skipped: spec.approval_skipped ?? null });
      const job: MockJob = { out, result: m.result, atoms: m.atoms, phaseSince: now,
        uvVis: spec.uvVis ?? false, ...(spec.script ? { script: structuredClone(spec.script), structure: m.structure ?? null } : {}) };
      this.jobsById.set(out.job_id, job);
      this.emitJob(out);
      return out;
    });
    if (setId) {
      this.setsById.set(setId, { set_id: setId, project_id: spec.project_id,
        name: setName!, created_at: iso(now),
        route: spec.route, actor: spec.actor, job_ids: jobs.map((j) => j.job_id) });
    }
    // As the service does (api/app.py, _submit): a job waits for its own reasons or for the
    // submission's, and the answer names the waiting jobs and their reasons.
    const waiting = jobs.filter((j) => j.approval === "pending");
    const all = [...new Set(waiting.flatMap((j) => [...j.submission_reasons, ...j.approval_reasons]))];
    return { jobs: structuredClone(jobs), set_id: setId, submission_id: submissionId,
      approval_required: waiting.length > 0, waiting_job_ids: waiting.map((j) => j.job_id), approval_reasons: all };
  }

  private seedDemo(): void {
    this.projectList = structuredClone(SEED_PROJECTS);
    const base = this.clock.now() - START;
    const at = (minutes: number) => iso(START + base + minutes * 60_000);
    for (const s of SEED_SETS) {
      this.setsById.set(s.set_id, { set_id: s.set_id, project_id: s.project_id, name: s.name,
        created_at: at(s.created), route: s.route, actor: s.actor,
        job_ids: SEED_JOBS.filter((j) => j.set_id === s.set_id).map((j) => j.job_id),
        ...("set_kind" in s ? { set_kind: s.set_kind, members: s.members } : { set_kind: "plain" as const }) });
    }
    SEED_JOBS.forEach((seed, index) => {
      const stored = RESULTS[seed.result]!;
      const created = at(seed.created);
      const history: JobOut["history"] = [{ state: "queued", at: created }];
      if (seed.state !== "queued") {
        history.push({ state: "submitted", at: at(seed.created + 0.1) },
          { state: "running", at: at(seed.created + 0.2) });
      }
      if (seed.state === "finished") history.push({ state: "finished", at: at(seed.created + 3) });
      const out: JobOut = {
        job_id: seed.job_id, project_id: seed.project_id, project_name: this.findProject(seed.project_id).name,
        set_id: seed.set_id, set_name: seed.set_id === null ? null : this.setsById.get(seed.set_id)!.name,
        name: seed.name, kind: "calculation", script: null, periodic: null,
        target: seed.target, task: seed.task, method: "r2scan-3c", basis: "def2-mtzvpp", method_display: "r2SCAN-3c",
        uv_vis_display: seed.uv_vis_display ?? null,
        route: seed.route, actor: seed.actor, created_at: created, state: seed.state,
        outcome: seed.state === "finished" ? stored.result.status : null, failure: null,
        priority: 0, position: index + 1,
        not_before: seed.not_before !== undefined ? at(seed.not_before) : null,
        approval: seed.approval_reasons ? "pending" : "not_required",
        approval_reasons: seed.approval_reasons ?? [], submission_id: `sub-${seed.job_id}`, submission_reasons: [],
        cancel_requested: false,
        depends_on: seed.depends_on ?? [], depends_on_names: this.dependencyNames(seed.depends_on ?? []), rerun_of: null, holds: [], late_start: null, remote_folder: null, history,
        confirmed_current: true, confirmation: "current", last_confirmed_at: history[history.length - 1]!.at,
        provisional_defaults: seed.uv_vis_display ? [...PROVISIONAL, ...uvVisProvisional(seed.uv_vis_display)].sort() : PROVISIONAL,
        bundle_dir: `/home/researcher/qchem-workbench/jobs/${seed.job_id}`,
        begin_at: null, unconfirmed_reason: null, result_available: seed.state === "finished",
        ...(seed.state === "finished" ? minimumMarking(stored) : { is_minimum: null, imaginary_count: null }),
        progress: null,
        unvalidated: mockUnvalidated({ task: seed.task, method: "r2scan-3c", basis: null, uvVis: seed.uv_vis_display ? {} : null, nmr: !!seed.nmr,
          elements: [], charges: [] }),
      };
      this.jobsById.set(seed.job_id, { out, result: seed.result, atoms: seed.atoms,
        phaseSince: Date.parse(history[history.length - 1]!.at), uvVis: false });
      if (seed.uv_vis_saved) {
        // Saved when the job finished, so a later save has to carry this time as its base_updated_at.
        this.uvVisRecords.set(seed.job_id, { schema_version: 1, ...structuredClone(seed.uv_vis_saved), trace: null,
          axis: "nm", updated_at: at(seed.created + 4), route: "interface", actor: null });
      }
    });
    this.seedScripts(at);
    this.counter = 100;
    this.tick();
  }

  /** Two script jobs: a finished angle scan with two energies, a structure, two files and a log, and an agent's
   *  optimisation script that is running and has sent a progress message. */
  private seedScripts(at: (minutes: number) => string): void {
    const base = (jobId: string, name: string, target: string, created: number, script: MockScript,
      route: "cli" | "interface", actor: string | null, history: JobOut["history"]): JobOut => ({
      job_id: jobId, project_id: "prj-teaching", project_name: this.findProject("prj-teaching").name, set_id: null, set_name: null,
      name, target, route, actor, created_at: at(created), state: history[history.length - 1]!.state,
      outcome: null, failure: null, priority: 0, position: this.jobsById.size + 1, not_before: null,
      approval: actor ? "approved" : "not_required", approval_reasons: [], submission_id: `sub-${jobId}`,
      submission_reasons: actor ? [`a script submitted by '${actor}' always needs your approval`] : [],
      approval_skipped: null, cancel_requested: false, depends_on: [], depends_on_names: [], rerun_of: null, holds: [],
      late_start: null, remote_folder: null, history, confirmed_current: true, confirmation: "current",
      last_confirmed_at: history[history.length - 1]!.at, bundle_dir: `/home/researcher/qchem-workbench/jobs/${jobId}`,
      begin_at: null, unconfirmed_reason: null, result_available: false, is_minimum: null, imaginary_count: null,
      progress: null, ...scriptFields(script) } as JobOut);
    const finishedHistory: JobOut["history"] = [{ state: "queued", at: at(-200) }, { state: "submitted", at: at(-199.9) },
      { state: "running", at: at(-199.8) }, { state: "finished", at: at(-196) }];
    const scan = demoFinishedScript("job-script-scan", "local", at(-199.8), at(-196));
    this.jobsById.set("job-script-scan", { out: { ...base("job-script-scan", "water angle scan", "local", -200, scan,
      "interface", null, finishedHistory), outcome: "completed", result_available: true },
      result: "", atoms: 0, phaseSince: Date.parse(at(-196)), uvVis: false, script: scan, structure: null });
    const running = demoRunningScript();
    const runningHistory: JobOut["history"] = [{ state: "queued", at: at(-1.5) }, { state: "submitted", at: at(-1.4) },
      { state: "running", at: at(-1.3) }];
    const water: MockJob["structure"] = { elements: ["O", "H", "H"],
      coordinates_angstrom: [[0, 0, 0.1173], [0, 0.7572, -0.4692], [0, -0.7572, -0.4692]] };
    this.jobsById.set("job-script-running", { out: { ...base("job-script-running", "water, agent's optimisation", "stub", -1.5,
      running, "cli", "claude-code", runningHistory), progress: scriptProgress(at(-1.3), at(-0.5), running.message ?? null) },
      result: "", atoms: 3, phaseSince: Date.parse(at(-1.3)), uvVis: false, script: running, structure: water });
  }

  private withCounts(project: ProjectOut): ProjectOut {
    return { ...structuredClone(project),
      job_count: [...this.jobsById.values()].filter((j) => j.out.project_id === project.project_id).length,
      set_count: [...this.setsById.values()].filter((s) => s.project_id === project.project_id).length };
  }

  private findProject(project: string): ProjectOut {
    const found = this.projectList.find((p) => p.project_id === project || p.name === project);
    if (!found) throw new ApiError(404, `there is no project named or with ID ${project}`);
    return found;
  }

  private findJob(jobId: string): MockJob {
    const job = this.jobsById.get(jobId);
    if (!job) throw new ApiError(404, `there is no job ${jobId}`);
    return job;
  }

  private findSet(setId: string): MockSet {
    const set = this.setsById.get(setId);
    if (!set) throw new ApiError(404, `there is no job set ${setId}`);
    return set;
  }

  private queued(jobId: string): MockJob {
    const job = this.findJob(jobId);
    if (job.out.state !== "queued") {
      throw new ApiError(409, `job ${jobId} is ${job.out.state}, and only a queued job can be ` +
        "reordered or rescheduled");
    }
    return job;
  }

  private pending(jobId: string): MockJob {
    const job = this.findJob(jobId);
    if (job.out.approval !== "pending" || job.out.state !== "queued") {
      throw new ApiError(409, `job ${jobId} is not waiting for approval`);
    }
    return job;
  }

  private setOut(set: MockSet): SetOut {
    return { set_id: set.set_id, project_id: set.project_id, name: set.name,
      created_at: set.created_at, route: set.route, actor: set.actor,
      kind: set.job_ids.some((id) => this.jobsById.get(id)!.out.kind === "script") ? "script"
        : set.job_ids.some((id) => this.jobsById.get(id)!.out.kind === "qmmm") ? "qmmm"
        : set.job_ids.some((id) => this.jobsById.get(id)!.out.kind === "periodic") ? "periodic" : "calculation",
      set_kind: set.set_kind ?? "plain",
      jobs: set.job_ids.map((id) => structuredClone(this.jobsById.get(id)!.out)) };
  }

  private matchesText(job: JobOut, text: string): boolean {
    const needle = text.toLowerCase();
    const elements = RESULTS[this.jobsById.get(job.job_id)!.result]?.result.final_molecule?.elements ?? [];
    return [job.name, job.job_id, hillFormula(elements)].some((f) => f.toLowerCase().includes(needle));
  }

  // The image a new remote target reports, as the service does: "stand_in" for the stub engine
  // (api/app.py, _image_out); otherwise the target's image setting, or no image yet
  // (remote/images.py, build_state).
  private newImage(config: TargetConfig): ImageStateOut {
    const none = { digest: null, build_job: null, updated_at: null };
    if (config.engine === "stub") {
      return { ...none, state: "stand_in", reference: null,
        message: "This target runs the stand-in engine, so it needs no engine image. Its jobs get labelled stand-in results; no calculation is run." };
    }
    const image = config.remote?.image ?? null;
    if (image !== null) {
      return { ...none, state: "unknown", reference: image,
        message: `The target runs ${image}; the workbench checks it when you connect.` };
    }
    return { ...none, state: "missing", reference: null,
      message: `No engine image yet. Build one with: qcw targets image build ${config.name}` };
  }

  // The variant the target's image_variant setting chooses (remote/images.py, target_variant):
  // with auto, gpu where the jobs ask for GPUs on the demonstration's x86-64 hosts, once connected.
  private imageOut(name: string): ImageStateOut {
    const r = this.remotes.get(name)!;
    const remote = this.config(name).remote!;
    const image = structuredClone(r.image);
    if (this.config(name).engine === "stub") return image;
    const auto = r.interactive === "open" ? ((remote.slurm?.gpus_per_job ?? 0) > 0 ? "gpu" : "cpu") : null;
    return { ...image, variant: remote.image_variant === "auto" ? auto : remote.image_variant, variant_note: null,
      built_variant: null };
  }

  private newRemote(config: TargetConfig): MockRemote {
    return { interactive: "closed", automation: "not_configured", steps: [], prompt: null,
      trusted: false, connectedSince: null, lastChecked: null, lastError: null,
      image: this.newImage(config),
      flow: "password", capacity: "granted", pod: null, automationCheck: null,
      env: { checked: false, ready: false, madeWith: null, setup: { state: "idle", commands: [], output: [], started_at: null,
        finished_at: null, exit_status: null, message: "" } } };
  }

  /** The quachem-engine modules of the demonstration's clusters, oldest first. A test sets them. */
  engineModules: string[] = [];

  private environmentOut(name: string): EnvironmentOut | null {
    const config = this.config(name);
    const r = this.remotes.get(name);
    if (!r || !config.remote || config.remote.runtime !== "cluster" || config.engine !== "real") return null;
    const home = `/home/${config.remote.username}`;
    const environment = config.remote.environment ?? `${home}/quachem/env`;
    const own = config.remote.environment !== null;
    const uv = !own && config.remote.setup === "uv";
    const modules = r.env.checked ? this.engineModules : [];
    if (!own && config.remote.setup === "module") {
      const module = config.remote.engine_module!;
      return { state: r.env.checked ? "ready" : "unchecked",
        message: r.env.checked ? `Ready: ${module}, Python 3.12.16, PySCF 2.15.1.` : `The workbench has not checked the module ${module} yet.`,
        checked_at: r.env.checked ? iso(this.clock.now()) : null, home: r.env.checked ? home : null,
        environment: r.env.checked ? `/apps/${module}` : null, engine_modules: modules, module_system: r.env.checked ? "lmod" : null,
        python_modules: [], wheelhouse: false, python_version: r.env.checked ? "3.12.16" : null,
        packages: r.env.checked ? { pyscf: "2.15.1", geometric: "1.1.1", pydantic: "2.14.4" } : {}, made_with: null,
        machine: r.env.checked ? "x86_64" : null, reaches_github: null, reaches_pypi: null, setup_commands: [], setup_modules: [],
        setup_problem: null, limits: [], setup: structuredClone(r.env.setup) };
    }
    const mismatch = !own && r.env.ready && r.env.madeWith !== null && r.env.madeWith !== config.remote.setup;
    const state = !r.env.checked ? "unchecked" : r.env.ready && !mismatch ? "ready" : "not_set_up";
    const message = state === "unchecked" ? "The workbench checks the cluster's Python and PySCF when you connect."
      : state === "ready" ? (uv ? "Ready: uv environment, Python 3.12.16, PySCF 2.15.1." : "Ready: cluster software, PySCF 2.14.0.")
      : mismatch ? `${environment} was made ${uv ? "from the cluster's packages" : "with uv"}. Set it up again to use ${uv ? "uv" : "the cluster's packages"}.`
      : `${environment} does not exist yet.`;
    const ready = state === "ready";
    return { state, message, checked_at: r.env.checked ? iso(this.clock.now()) : null, home: r.env.checked ? home : null,
      environment: r.env.checked || own ? environment : null, engine_modules: modules, module_system: r.env.checked ? "lmod" : null,
      python_modules: r.env.checked ? ["python/3.10.13", "python/3.11.5", "python/3.12.4"] : [],
      wheelhouse: r.env.checked, python_version: r.env.ready ? (r.env.madeWith === "uv" ? "3.12.16" : "3.12.4") : null,
      packages: r.env.ready ? (r.env.madeWith === "uv" ? { pyscf: "2.15.1", geometric: "1.1.1", pydantic: "2.14.4" }
        : { pyscf: "2.14.0", geometric: "1.1", pydantic: "2.14.4" }) : {},
      made_with: r.env.ready && !own ? r.env.madeWith : null, machine: r.env.checked ? "x86_64" : null,
      reaches_github: r.env.checked ? true : null, reaches_pypi: r.env.checked ? true : null,
      setup_commands: r.env.checked && !own ? [...(uv ? DEMO_UV_SETUP_COMMANDS : DEMO_SETUP_COMMANDS)] : [],
      setup_modules: r.env.checked && !own && !uv ? ["python/3.12.4", "scipy-stack"] : [], setup_problem: null,
      limits: ready && !uv ? ["UV-Vis spectra with a solvent need PySCF 2.15 or later, which sets the solvent's dielectric constants by name and has the optical one that non-equilibrium excitations use; this environment has pyscf 2.14.0."] : [],
      setup: structuredClone(r.env.setup) };
  }

  private requireLogin(name: string): MockRemote {
    const r = this.remote(name);
    if (r.interactive !== "open") {
      throw new ApiError(503, `This operation needs your interactive login to ${this.config(name).remote!.host}. Connect from the workbench window.`);
    }
    return r;
  }

  async checkEnvironment(name: string): Promise<TargetOut> {
    const r = this.requireLogin(name);
    if (this.config(name).remote!.runtime !== "cluster" || this.config(name).engine !== "real") throw new ApiError(409, `target ${name} does not run the cluster's own software (runtime cluster)`);
    r.env.checked = true;
    this.emitTarget(name);
    return this.targetOut(name);
  }

  async setupEnvironment(name: string): Promise<TargetOut> {
    const r = this.requireLogin(name);
    const config = this.config(name);
    if (config.remote!.runtime !== "cluster" || config.engine !== "real") throw new ApiError(409, `target ${name} does not run the cluster's own software (runtime cluster)`);
    if (config.remote!.environment !== null) throw new ApiError(409, `target ${name} uses its own environment ${config.remote!.environment}; the workbench sets up only ~/quachem/env`);
    const now = iso(this.clock.now());
    r.env.checked = true;
    const uv = config.remote!.setup === "uv";
    const commands = uv ? DEMO_UV_SETUP_COMMANDS : DEMO_SETUP_COMMANDS;
    r.env.ready = true;
    r.env.madeWith = uv ? "uv" : "cluster";
    r.env.setup = { state: "succeeded", commands: [...commands],
      output: commands.flatMap((c) => [`$ ${c}`]).concat(["Demonstration: nothing was installed."]),
      started_at: now, finished_at: now, exit_status: 0,
      message: uv ? "Ready: uv environment, Python 3.12.16, PySCF 2.15.1." : "Ready: cluster software, PySCF 2.14.0." };
    this.targetConfigs.set(name, { ...config, remote: { ...config.remote!, modules: uv ? [] : ["python/3.12.4", "scipy-stack"] } });
    this.emitTarget(name);
    return this.targetOut(name);
  }

  async remoteJobScript(jobId: string): Promise<JobScriptOut> {
    this.ready();
    const job = this.findJob(jobId);
    const config = this.targetConfigs.get(job.out.target);
    if (!config?.remote) throw new ApiError(404, `job ${jobId} has no job script; only jobs sent to an SSH or Slurm target have one`);
    const folder = `${config.remote.remote_root}/jobs/${jobId}`;
    const text = ["#!/bin/bash", `#SBATCH --job-name=qcw-${jobId}`, `#SBATCH --chdir=${folder}`,
      `# Written by Quachem Workbench ${VERSION} for job ${jobId} (demonstration).`, `JOB=${folder}`,
      "module load python/3.12.4 scipy-stack", "source /home/clg_demo/quachem/env/bin/activate",
      'python -m qchem_workbench.runner "$JOB"', ""].join("\n");
    return { job_id: jobId, text };
  }

  private config(name: string): TargetConfig {
    const config = this.targetConfigs.get(name) ?? this.setups.get(name)?.config;
    if (!config) throw new ApiError(404, `there is no compute target named '${name}'`);
    return config;
  }

  private remote(name: string): MockRemote {
    this.ready();
    const config = this.config(name);
    const r = this.remotes.get(name);
    if (!config.remote || !r) throw new ApiError(409, `target ${name} runs on this computer; it has no connection`);
    return r;
  }

  private promptOwner(promptId: string): [string, MockRemote] {
    for (const [name, r] of this.remotes) if (r.prompt?.prompt_id === promptId) return [name, r];
    throw new ApiError(404, "this login prompt was answered, cancelled or has expired");
  }

  private open(name: string, r: MockRemote): void {
    const now = iso(this.clock.now());
    Object.assign(r, { interactive: "open", prompt: null, pod: null, connectedSince: now, lastChecked: now });
    const setup = this.setups.get(name);
    if (setup) setup.checkedAt = now;
    this.emitTarget(name);
  }

  private finishPod(name: string, r: MockRemote): void {
    if (r.capacity === "granted") {
      this.open(name, r);
      return;
    }
    const host = this.config(name).remote!.host;
    Object.assign(r, { interactive: "closed", pod: "unavailable", lastError: podMessage(host, "unavailable") });
    this.emitTarget(name);
  }

  private nextPrompt(name: string, r: MockRemote): void {
    const now = this.clock.now();
    const remote = this.config(name).remote!;
    const step = r.steps[0]!;
    const base = { prompt_id: this.id("prompt"), target: name, requested_by: "interface" as const,
      created_at: iso(now), expires_at: iso(now + 300_000), host_key: null, name: "", instructions: "",
      device_url: null };
    r.prompt = step === "host_key"
      ? { ...base, kind: "host_key", fields: [],
          host_key: { host: remote.host, port: remote.port, algorithm: "ssh-ed25519", fingerprint: DEMO_FINGERPRINT } }
      : step === "password"
        ? { ...base, kind: "keyboard_interactive", fields: [{ text: "Password: ", echo: false }] }
        : step === "duo"
          ? { ...base, kind: "keyboard_interactive", name: "Duo two-factor login (demonstration)",
              instructions: "1. Duo Push to XXX-XXX-1234", fields: [{ text: "Passcode or option (1-1): ", echo: true }] }
          : { ...base, kind: "keyboard_interactive", instructions: DEMO_DEVICE_TEXT, fields: [],
              device_url: DEMO_DEVICE_URL };
    this.emitTarget(name);
  }

  private connectionOut(name: string): ConnectionOut | null {
    const config = this.config(name);
    const r = this.remotes.get(name);
    if (!config.remote || !r) return null;
    const host = config.remote.host;
    const waiting = r.prompt ? 1 : 0;
    const interactive = r.interactive === "connecting" && waiting ? "waiting_for_answer" : r.interactive;
    const summary: ConnectionOut["summary"] = interactive === "open" ? "connected"
      : interactive === "waiting_for_answer" ? "waiting_for_you"
        : interactive === "connecting" && r.pod === "waiting" ? "waiting_for_capacity"
          : interactive === "connecting" ? "connecting" : r.automation === "open" ? "automation_only" : "disconnected";
    const message = {
      connected: `Connected to ${host} as ${config.remote.username} since ${r.connectedSince ? formatLocal(Date.parse(r.connectedSince)) : "now"}. The workbench checks this target's jobs no more often than every 2 minutes.`,
      waiting_for_you: `The login to ${host} waits for your answer in the workbench window. Jobs keep running on the host meanwhile.`,
      waiting_for_capacity: podMessage(host, "waiting"),
      connecting: `Connecting to ${host}.`,
      automation_only: `Your login to ${host} is closed. The workbench submits and checks jobs without an actor label through the automation host ${config.remote.automation?.host ?? ""}. Jobs with an actor label, such as jobs from an agent, wait until you connect.`,
      disconnected: `Not connected to ${host}. Jobs keep running there and show their last known state; connect to update them.`,
    }[summary];
    return { interactive, automation: config.remote.automation ? r.automation === "not_configured" ? "idle" : r.automation : "not_configured",
      summary, message, connected_since: r.connectedSince, last_error: r.lastError, automation_error: null,
      last_checked_at: r.lastChecked, next_check_at: r.lastChecked ? iso(Date.parse(r.lastChecked) + 120_000) : null,
      waiting_prompts: waiting,
      facts: r.interactive === "open" ? { user: config.remote.username, cpus: 32,
        tools: ["apptainer", "sacct", "sbatch", "scancel", "scontrol", "squeue", "srun", "tar"], gpus: [],
        arch: "x86_64", registry_reachable: true } : null,
      host_key_fingerprints: r.trusted ? [DEMO_FINGERPRINT] : [], login_pod: r.pod,
      automation_check: r.automationCheck ?? null };
  }

  private automationOut(name: string, installed: boolean): AutomationSetupOut {
    const remote = this.config(name).remote!;
    const auto = remote.automation!;
    return { key_path: auto.identity_file, public_key: DEMO_KEY, fingerprint: "SHA256:demonstration-key",
      authorized_keys_line: `restrict,from="${auto.source_addresses.join(",")}",command="${remote.remote_root}/bin/qcw-remote-guard ${remote.remote_root} ${auto.username ?? remote.username}" ${DEMO_KEY}`,
      guard_path: `${remote.remote_root}/bin/qcw-remote-guard`, guard_installed: installed,
      guard_version: installed ? 3 : null };
  }

  private targetOut(name: string): TargetOut {
    const jobs = [...this.jobsById.values()].filter((j) => j.out.target === name);
    return { name, config: structuredClone(this.targetConfigs.get(name)!),
      available: this.unchecked.has(name) ? null : !this.unavailable.has(name), unavailable_reason: this.unavailable.get(name) ?? null,
      running: jobs.filter((j) => ACTIVE.includes(j.out.state)).length,
      queued: jobs.filter((j) => j.out.state === "queued").length,
      checked_at: iso(this.checkedAt.get(name) ?? this.startedAt), checking: this.checking.has(name),
      connection: this.connectionOut(name), automation_guard: null,
      image: this.remotes.has(name) ? this.imageOut(name) : null,
      environment: this.remotes.has(name) ? this.environmentOut(name) : null };
  }
}

/** The service's own form for local times in hold messages, for example "2026-11-24 20:00". */
function formatLocal(ms: number): string {
  const d = new Date(ms);
  const pad = (n: number) => n.toString().padStart(2, "0");
  return `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())} ` +
    `${pad(d.getHours())}:${pad(d.getMinutes())}`;
}
