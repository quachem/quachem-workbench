// The New job form's summary column: what the job will do, in plain words, one line per part.
import type { MethodsOut, TargetOut } from "../api/types";
import { TASK_LABEL } from "../format/labels";
import { emptyScript, propertySteps, scriptMolecules, type Draft } from "./draft";
import { defaultsLeftInPlace } from "./MethodPicker";
import { nmrBasisName, nmrDefaultsLeft } from "./NmrStep";
import { uvVisDefaultsLeft } from "./UvVisStep";

/** A target that writes stand-in values, whatever its kind, says so in the Target list. */
export function targetLabel(t: TargetOut): string {
  return t.config.engine === "stub" || t.config.kind === "stub" ? `${t.name} (stand-in values, no calculation)` : t.name;
}

/** The targets that compute, for jobs the stub engine writes no result for. */
export function realTargets(targets: TargetOut[] | undefined): TargetOut[] {
  return (targets ?? []).filter((t) => t.config.kind !== "stub" && t.config.engine !== "stub");
}

/** The target such a job runs on until the user picks one: this computer, or the first that computes. */
export function defaultRealTarget(targets: TargetOut[] | undefined): string {
  const real = realTargets(targets);
  return (real.find((t) => t.name === "local") ?? real[0])?.name ?? "local";
}

const SPIN_WORDS = { singlet: "singlet states", triplet: "triplet states", both: "singlet and triplet states" } as const;
const DEVICE_WORDS = { auto: "on the GPU when it can run the method, otherwise the CPU", cpu: "on the CPU", gpu: "on the GPU" } as const;

function moleculesLine(d: Draft): string {
  if (d.mode === "script") {
    const n = scriptMolecules(d.molecules).length;
    if (n === 0) return "No molecule: one job runs the script";
    if (n > 1) return d.setName.trim() ? `${n} molecules, one job each, as the job set ${d.setName.trim()}` : `${n} molecules, one job each, as a job set`;
  }
  const n = d.molecules.length;
  if (n > 1) return d.setName.trim() ? `${n} molecules, as the job set ${d.setName.trim()}` : `${n} molecules, as a job set`;
  const m = d.molecules[0];
  if (!m || (m.name.trim() === "" && m.text.trim() === "")) return "No molecule yet";
  return m.name.trim() || "1 molecule, not yet named";
}

/** A method by its display name, with the basis set when the researcher chose one the method does not fix. */
function methodText(name: string | null, basis: string | null, list: readonly { name: string; display: string; basis_fixed: boolean }[], bases: MethodsOut["bases"], fallback: string): string {
  const m = list.find((x) => x.name === name);
  if (!m) return fallback;
  if (basis === null || m.basis_fixed) return m.display;
  return `${m.display}/${bases.find((b) => b.name === basis)?.display ?? basis}`;
}

function uvVisLine(d: Draft, methods: MethodsOut | undefined): string | null {
  const v = propertySteps(d).uvVis;
  if (!v?.enabled) return null;
  if (!methods) return "then UV-Vis";
  const dv = methods.uv_vis_defaults;
  const method = methodText(v.method ?? String(dv.method?.value ?? ""), v.basis, methods.uv_vis_methods, methods.bases, v.method ?? "the default method");
  const spin = SPIN_WORDS[(v.spin ?? String(dv.spin?.value ?? "singlet")) as keyof typeof SPIN_WORDS] ?? "states";
  // A number the form cannot read is named among the form's problems, so the line leaves it out.
  const states = v.states === null ? Number(dv.states?.value) : v.states;
  const count = Number.isFinite(states) ? `${states} ${spin}` : spin;
  const nm = v.minWavelengthNm !== null && Number.isFinite(v.minWavelengthNm) ? `, down to ${v.minWavelengthNm} nm` : "";
  const where = v.solvent === null ? "in the gas phase" : `in ${v.solvent}`;
  return `then UV-Vis: ${method}, ${count}${nm}, ${where}`;
}

function nmrLine(d: Draft, methods: MethodsOut | undefined): string | null {
  const v = propertySteps(d).nmr;
  if (!v?.enabled) return null;
  if (!methods) return "then NMR shifts";
  const name = v.method ?? String(methods.nmr_defaults.method?.value ?? "");
  const method = methods.nmr_methods.find((m) => m.name === name)?.display ?? name;
  return `then NMR shifts: ${method}/${nmrBasisName(methods)}, ${v.conformerSearch ? "averaged over the conformers of each molecule" : "at this structure"}`;
}

/** A script's time limit in words; null is the service's provisional default of one day. */
export function stopAfterText(minutes: number | null): string {
  const m = minutes ?? 1440;
  if (m % 1440 === 0) return m === 1440 ? "1 day" : `${m / 1440} days`;
  if (m % 60 === 0) return m === 60 ? "1 hour" : `${m / 60} hours`;
  const h = Math.floor(m / 60);
  const rest = `${m % 60} ${m % 60 === 1 ? "minute" : "minutes"}`;
  return h === 0 ? rest : `${h} ${h === 1 ? "hour" : "hours"} ${rest}`;
}

/** The summary's lines: the molecules, the task and method, the UV-Vis step when it is on, and the
 *  target and device; for a script, the script, its device and its time limit in place of the calculation.
 *  `d` is the draft as it will be sent, with the project and target filled in. */
export function summaryLines(d: Draft, methods: MethodsOut | undefined, targets: readonly TargetOut[] | undefined): string[] {
  if (d.mode === "script") {
    const script = d.script ?? emptyScript();
    const where = targets?.find((t) => t.name === d.target);
    return [moleculesLine(d),
      `Your script ${script.fileName}, ${script.device === "gpu" ? "on the GPU" : "on the CPU"}, stops after ${stopAfterText(script.timeLimitMinutes)}`,
      `Runs on ${where ? targetLabel(where) : d.target}`];
  }
  const method = methods
    ? methodText(d.method ?? methods.default_method, d.basis, methods.methods, methods.bases, d.method ?? "the default method")
    : d.method ?? "the default method";
  const target = targets?.find((t) => t.name === d.target);
  const uv = uvVisLine(d, methods);
  const nmr = nmrLine(d, methods);
  return [
    moleculesLine(d),
    d.mode === "reaction" ? `Reaction barrier: a transition-state search, and an optimisation then frequencies for each other molecule, ${method}`
      : `${TASK_LABEL[d.task]}, ${method}`,
    ...(uv ? [uv] : []),
    ...(nmr ? [nmr] : []),
    `Runs on ${target ? targetLabel(target) : d.target}, ${DEVICE_WORDS[d.device]}`,
  ];
}

/** How many settings the job leaves at provisional defaults: the calculation's, and those of the UV-Vis and NMR steps when they are on.
 *  The same lists as the form's provisional defaults panels. */
export function provisionalTotal(d: Draft, methods: MethodsOut): number {
  // A script job's only provisional default is its time limit, left empty for one day.
  if (d.mode === "script") return (d.script ?? emptyScript()).timeLimitMinutes === null ? 1 : 0;
  const chosen = methods.methods.find((m) => m.name === (d.method ?? methods.default_method));
  const ground = defaultsLeftInPlace(methods, chosen, d.method, d.basis, d.task).length;
  const { uvVis, nmr } = propertySteps(d);
  const nmrCount = nmr?.enabled ? nmrDefaultsLeft(methods.nmr_defaults, nmr).length : 0;
  if (!uvVis?.enabled) return ground + nmrCount;
  const uvMethod = methods.uv_vis_methods.find((m) => m.name === (uvVis.method ?? String(methods.uv_vis_defaults.method?.value ?? "")));
  return ground + nmrCount + uvVisDefaultsLeft(methods.uv_vis_defaults, uvVis, uvMethod?.basis_fixed ?? false).length;
}
