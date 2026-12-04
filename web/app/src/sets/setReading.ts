// What the set page's IR chart reads at a wavenumber: each shown spectrum's height there, and the
// scaled mode of that molecule nearest to it.
import { nearestAt, type Mode } from "../chem/spectrum";
import { km } from "../results/SpectrumHover";

export interface SeriesReading {
  name: string;
  modes: readonly Mode[];
  curve: { x: readonly number[]; y: readonly number[] };
}

/**
 * The tooltip's lines: the wavenumber, then for each spectrum its height in km/mol, or as a percent
 * of its strongest band on show when `asPercent` is set, and the mode within 15 cm-1 if there is one.
 */
export function setHoverLines(wavenumber: number, series: readonly SeriesReading[], asPercent: boolean): string[] {
  const lines = [`${Math.round(wavenumber)} cm⁻¹`];
  for (const s of series) {
    const at = nearestAt(wavenumber, s.modes, [], s.curve);
    const strongest = s.curve.y.reduce((m, v) => (v > m ? v : m), 0);
    const value = asPercent ? `${Math.round((at.intensity / Math.max(1e-9, strongest)) * 100)}% of its strongest band` : `${km(at.intensity)} km/mol`;
    lines.push(`${s.name}: ${value}`);
    if (at.mode) lines.push(`Mode ${at.mode.number}: ${at.mode.scaled.toFixed(1)} cm⁻¹, ${at.mode.intensity.toFixed(1)} km/mol`);
  }
  return lines;
}
