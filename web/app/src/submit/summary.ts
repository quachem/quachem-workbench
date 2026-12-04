// The New job form's summary column: what the job will do, in plain words, one line per part.
import type { MethodsOut, TargetOut } from "../api/types";
import { TASK_LABEL } from "../format/labels";
import type { Draft } from "./draft";
import { defaultsLeftInPlace } from "./MethodPicker";
import { uvVisDefaultsLeft } from "./UvVisStep";

/** A target that writes stand-in values, whatever its kind, says so in the Target list. */
export function targetLabel(t: TargetOut): string {
  return t.config.engine === "stub" || t.config.kind === "stub" ? `${t.name} (stand-in values, no calculation)` : t.name;
}

const SPIN_WORDS = { singlet: "singlet states", triplet: "triplet states", both: "singlet and triplet states" } as const;
const DEVICE_WORDS = { auto: "on the GPU when it can run the method, otherwise the CPU", cpu: "on the CPU", gpu: "on the GPU" } as const;

function moleculesLine(d: Draft): string {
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
  const v = d.uvVis;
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

/** The summary's lines: the molecules, the task and method, the UV-Vis step when it is on, and the
 *  target and device. `d` is the draft as it will be sent, with the project and target filled in. */
export function summaryLines(d: Draft, methods: MethodsOut | undefined, targets: readonly TargetOut[] | undefined): string[] {
  const method = methods
    ? methodText(d.method ?? methods.default_method, d.basis, methods.methods, methods.bases, d.method ?? "the default method")
    : d.method ?? "the default method";
  const target = targets?.find((t) => t.name === d.target);
  const uv = uvVisLine(d, methods);
  return [
    moleculesLine(d),
    `${TASK_LABEL[d.task]}, ${method}`,
    ...(uv ? [uv] : []),
    `Runs on ${target ? targetLabel(target) : d.target}, ${DEVICE_WORDS[d.device]}`,
  ];
}

/** How many settings the job leaves at provisional defaults: the calculation's, and the UV-Vis step's when it is on.
 *  The same lists as the form's provisional defaults panels. */
export function provisionalTotal(d: Draft, methods: MethodsOut): number {
  const chosen = methods.methods.find((m) => m.name === (d.method ?? methods.default_method));
  const ground = defaultsLeftInPlace(methods, chosen, d.method, d.basis, d.task).length;
  if (!d.uvVis?.enabled) return ground;
  const uvMethod = methods.uv_vis_methods.find((m) => m.name === (d.uvVis!.method ?? String(methods.uv_vis_defaults.method?.value ?? "")));
  return ground + uvVisDefaultsLeft(methods.uv_vis_defaults, d.uvVis, uvMethod?.basis_fixed ?? false).length;
}
