// The UV-Vis spectrum and the table of excited states as files, written in the browser from the
// result and the width and shift on the screen. The files follow the service's own
// (src/qchem_workbench/core/spectrum_files.py): the broadened spectrum from 190 to 800 nm in 1 nm
// steps as CSV or JCAMP-DX, with the width and the shift in the header, and the computed states
// as CSV. A stand-in result's files say so in their first line.
import type { ExcitedStates } from "../api/types";
import { STUB_EXPORT_LINE } from "./export";
import { curveOn, nmToEv, type Stick } from "./uvvis";

type Block = ExcitedStates;

/** A number as Python's "g" format writes it, with `digits` significant digits: plain notation for
 * exponents from -4 up to `digits` - 1, otherwise d.ddde+XX with at least two exponent digits. */
function g(x: number, digits = 10): string {
  if (x === 0) return "0";
  const [mantissa, exp] = x.toExponential(digits - 1).split("e") as [string, string];
  const e = Number(exp);
  const trim = (t: string) => (t.includes(".") ? t.replace(/\.?0+$/, "") : t);
  if (e < -4 || e >= digits) return `${trim(mantissa)}e${e < 0 ? "-" : "+"}${String(Math.abs(e)).padStart(2, "0")}`;
  return trim(x.toFixed(Math.max(0, digits - 1 - e)));
}

const flat = (text: string) => text.split(/\s+/).filter(Boolean).join(" ");

export function sticksOf(block: Block): Stick[] {
  return block.states.filter((s) => s.converged).map((s) => ({ energyEv: s.energy_ev, f: s.oscillator_strength }));
}

/** Gas phase, or the continuum model, with what the model leaves out. */
export function phaseLabel(block: Block): string {
  return block.solvation === null
    ? "gas phase; solvent effects and vibronic structure, which move measured band maxima, are not modelled"
    : `IEF-PCM (${block.solvation.solvent}); vibronic structure and specific interactions with the solvent, such as hydrogen bonds, are not modelled`;
}

/** The sentence the UV-Vis tab and the methods paragraph give for the phase of the excitations. */
export function phaseSentence(block: Block): string {
  return block.solvation === null
    ? "These are gas-phase vertical excitations. Solvent effects and vibronic structure, which move measured band maxima, are not modelled."
    : `These are vertical excitations in a continuum model of ${block.solvation.solvent}. Vibronic structure and specific interactions with the solvent, such as hydrogen bonds, are not modelled.`;
}

/** The step's method and basis set as researchers write them, such as "CAM-B3LYP/def2-TZVP"
 * (uv_vis_level in the service). `basisDisplay` is the basis set's display name from the service's
 * list of basis sets; a basis set the list does not know keeps its own name, as in the service. */
export function uvVisLevel(method: { display: string; basis_fixed: boolean }, basisDisplay: string): string {
  return method.basis_fixed ? method.display : `${method.display}/${basisDisplay}`;
}

const shiftLine = (shiftEv: number, comment: string) =>
  shiftEv ? `${comment} Uniform energy shift ${g(shiftEv)} eV (an empirical adjustment)` : `${comment} No energy shift`;

/** `level` is the method and basis set as the tab names them, such as "CAM-B3LYP/def2-TZVP". */
export function uvVisCsv(name: string, block: Block, level: string, fwhmEv: number, shiftEv: number, stub = false): string {
  const { x, y } = curveOn("nm", sticksOf(block), fwhmEv, shiftEv, 190, 800, 611);
  const lines = [...(stub ? [`# ${STUB_EXPORT_LINE}`] : []),
    `# ${flat(name)}: computed UV-Vis spectrum, ${level}, ${phaseLabel(block)}; epsilon in L mol-1 cm-1`,
    `# Gaussian broadening, FWHM ${g(fwhmEv)} eV, on the energy axis`,
    shiftLine(shiftEv, "#"),
    "wavelength_nm,energy_ev,epsilon_l_per_mol_cm",
    ...x.map((w, i) => `${w.toFixed(1)},${nmToEv(w).toFixed(6)},${g(y[i]!, 6)}`)];
  return lines.join("\n") + "\n";
}

export function uvVisJcamp(name: string, block: Block, level: string, fwhmEv: number, shiftEv: number, stub = false): string {
  const { x, y } = curveOn("nm", sticksOf(block), fwhmEv, shiftEv, 190, 800, 611);
  const title = (stub ? "STAND-IN DATA - " : "") + flat(name);
  return [
    `##TITLE=${title}`,
    "##JCAMP-DX=4.24",
    "##DATA TYPE=UV/VIS SPECTRUM",
    "##ORIGIN=Quachem Workbench (computed vertical excitations, broadened)",
    "##OWNER=",
    ...(stub ? [`$$ ${STUB_EXPORT_LINE}`] : []),
    `$$ Computed UV-Vis spectrum, ${level}, ${phaseLabel(block)}`,
    "$$ Y values are molar absorption coefficients in L mol-1 cm-1",
    `$$ Gaussian broadening, FWHM ${g(fwhmEv)} eV, on the energy axis`,
    shiftLine(shiftEv, "$$"),
    `##$QCW BROADENING=${g(fwhmEv)} eV`,
    `##$QCW SHIFT=${g(shiftEv)} eV`,
    "##XUNITS=NANOMETERS",
    "##YUNITS=MOLAR ABSORPTIVITY",
    "##XFACTOR=1",
    "##YFACTOR=1",
    `##FIRSTX=${x[0]!.toFixed(1)}`, `##LASTX=${x[x.length - 1]!.toFixed(1)}`,
    `##DELTAX=${(x[1]! - x[0]!).toFixed(1)}`, `##NPOINTS=${x.length}`,
    `##FIRSTY=${g(y[0]!, 6)}`, "##XYDATA=(X++(Y..Y))",
    ...x.map((w, i) => `${w.toFixed(1)} ${g(y[i]!, 6)}`),
    "##END=",
  ].join("\n") + "\n";
}

/** Each computed state with its energy and wavelength without any display shift. */
export function uvVisStatesCsv(name: string, block: Block, level: string, stub = false): string {
  const quoted = (t: string) => `"${t.replace(/"/g, '""')}"`;
  const lines = [...(stub ? [`# ${STUB_EXPORT_LINE}`] : []),
    `# ${flat(name)}: computed vertical excitations, ${level}, ${phaseLabel(block)}`,
    "# Energies are the computed ones, without any display shift; oscillator strengths in the length gauge",
    "state,spin,energy_ev,wavelength_nm,oscillator_strength,lambda,converged,pairs",
    ...block.states.map((s) => `${s.index},${s.spin},${s.energy_ev.toFixed(6)},${s.wavelength_nm.toFixed(2)},` +
      `${g(s.oscillator_strength, 6)},${s.overlap_lambda == null ? "" : s.overlap_lambda.toFixed(4)},` +
      `${s.converged},${quoted(s.pairs.map((p) => `${p.label} (${p.weight.toFixed(2)})`).join("; "))}`)];
  return lines.join("\n") + "\n";
}
