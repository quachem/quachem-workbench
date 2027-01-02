// What the views of a periodic result derive from it: the band path's axis, the valence and
// conduction bands, energies relative to the valence-band maximum, and the text of a gap.
import type { BandEdges, BandPath, Dos, PeriodicResult } from "../api/types";

/** A special point's label as it is printed: ASE writes the zone centre as G. */
export const pointLabel = (label: string) => (label === "G" ? "Γ" : label);

/** A tick for each special point at its distance; two points at one distance, where the path
 *  jumps, share a tick, such as "K|U". */
export function pathTicks(bands: BandPath): { at: number; label: string }[] {
  const out: { at: number; label: string }[] = [];
  bands.labels.forEach((label, i) => {
    const at = bands.label_positions[i]!;
    const last = out[out.length - 1];
    if (last && Math.abs(last.at - at) < 1e-6) last.label = `${last.label}|${pointLabel(label)}`;
    else out.push({ at, label: pointLabel(label) });
  });
  return out;
}

/** The row, 0 or 1, of each tick label: a label that would touch the one before it goes one row down.
 *  A character of a label is taken as 7 pixels wide. */
export function labelRows(ticks: { x: number; label: string }[]): number[] {
  const ends = [-Infinity, -Infinity];
  return ticks.map(({ x, label }) => {
    const half = (label.length * 7) / 2;
    const row = x - half >= ends[0]! + 4 ? 0 : 1;
    ends[row] = x + half;
    return row;
  });
}

export interface BandLine { energies: number[]; occupied: boolean; spin: "up" | "down" | null }

/** Each band as its energies along the path in eV relative to the valence-band maximum, whether it
 *  is occupied, and its spin in a magnetic crystal. */
export function bandLines(bands: BandPath, vbm: number): BandLine[] {
  const down = bands.energies_down_ev;
  return down ? [...linesOf(bands.energies_ev, vbm, "up"), ...linesOf(down, vbm, "down")] : linesOf(bands.energies_ev, vbm, null);
}

function linesOf(rows: readonly (readonly number[])[], vbm: number, spin: BandLine["spin"]): BandLine[] {
  const count = Math.min(...rows.map((row) => row.length));
  return Array.from({ length: count }, (_, n) => {
    const energies = rows.map((row) => row[n]! - vbm);
    // The path can rise a little above the mesh's maximum, so a band counts by its middle.
    const middle = [...energies].sort((a, b) => a - b)[Math.floor(energies.length / 2)]!;
    return { energies, occupied: middle <= 0, spin };
  });
}

/** The density of states with energies in eV relative to the valence-band maximum. */
export function shiftedDos(dos: Dos, vbm: number): { energies: number[]; total: number[]; elements: { name: string; values: number[] }[] } {
  return { energies: dos.energies_ev.map((e) => e - vbm), total: [...dos.total],
    elements: Object.entries(dos.per_element).map(([name, values]) => ({ name, values: [...values] })) };
}

export function kpointText(k: readonly number[]): string {
  return k.every((x) => x === 0) ? "Γ" : `(${k.map((x) => Number(x.toPrecision(3))).join(", ")})`;
}

export function gapText(edges: BandEdges): string {
  const where = edges.direct ? `at ${kpointText(edges.vbm_kpoint)}` : `from ${kpointText(edges.vbm_kpoint)} to ${kpointText(edges.cbm_kpoint)}`;
  return `${edges.gap_ev.toFixed(2)} eV, ${edges.direct ? "direct" : "indirect"}, ${where}`;
}

/** The largest component of the stress in GPa, or null without a stress. */
export function largestStress(r: PeriodicResult): number | null {
  return r.stress_gpa ? Math.max(...r.stress_gpa.flat().map(Math.abs)) : null;
}

/** Below this an atom counts as without a moment (core/magnetism.py, NO_MOMENT). */
const NO_MOMENT = 0.1;
export const momentText = (m: number, places = 2) => m.toFixed(places).replace(/^-(?=[0.]*$)/, "").replace("-", "−");

/** The moments of the atoms that have one, such as "1 Ni 1.68, 2 Ni −1.68", or "none". */
export function momentsText(elements: readonly string[], moments: readonly number[]): string {
  const found = moments.flatMap((m, i) => (Math.abs(m) < NO_MOMENT ? [] : [`${i + 1} ${elements[i]} ${momentText(m)}`]));
  return found.length > 12 ? `${found.slice(0, 12).join(", ")} and ${found.length - 12} more` : found.join(", ") || "none";
}

export const meshText = (mesh: readonly number[]) => mesh.join(" × ");
