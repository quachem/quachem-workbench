// What a researcher takes away for a paper (spec section 2, job 3): coordinates, the energy,
// the dipole moment, the frontier orbital energies, the methods paragraph and its citations.
// Every export states that the values are gas-phase values, names the provisional defaults the
// job used, and marks a structure that is not a minimum.
import type { IsomerGroup, JobOut, Molecule, ResultOut } from "../api/types";
import { notMinimumCause, notMinimumLabel, provisionalLine, type SettingLabels } from "../format/labels";
import { broadened, scaleModes, type Mode } from "./spectrum";
import { isStub, STUB_NOTICE } from "./stub";
import { dipoleMagnitude, formatHartree, fromHartree } from "./units";

/** The line that opens every export of a stand-in result, in plain text for files. */
export const STUB_EXPORT_LINE = "STAND-IN DATA: no calculation was run; these values must not be reported as results.";

export function moleculeXyz(molecule: Molecule, comment: string, stub = false): string {
  const rows = molecule.elements.map((e, i) => {
    const [x, y, z] = molecule.coordinates_angstrom[i]!;
    return `${e.padEnd(2)} ${x.toFixed(8).padStart(14)} ${y.toFixed(8).padStart(14)} ${z.toFixed(8).padStart(14)}`;
  });
  const line = (stub ? `${STUB_EXPORT_LINE} ` : "") + comment;
  return `${molecule.elements.length}\n${line.replace(/\s+/g, " ")}\n${rows.join("\n")}\n`;
}

/** "NOT A MINIMUM: 1 imaginary frequency (845i cm⁻¹)", as the Summary tab and the command line write it. */
export function notMinimumText(out: ResultOut, task?: string | null): string {
  const vib = out.result.vibrations;
  if (!vib) return notMinimumLabel(out.summary.imaginary_count, task);
  return notMinimumLabel(out.summary.imaginary_count, task, notMinimumCause({ imaginary: vib.frequencies_cm1.filter((f) => f < 0),
    gradientAbove: !vib.residual_gradient.is_stationary }));
}

export function resultSummaryText(job: JobOut, out: ResultOut, labels: SettingLabels = {}): string {
  const r = out.result;
  const s = out.summary;
  const lines = [`${job.name}: ${job.task}, ${job.method}/${job.basis}, job ${job.job_id}`];
  if (s.ground_state_kept && s.failure) {
    lines.push(`The UV-Vis step of this job failed: ${s.failure.message}`,
      "The ground-state results are complete.");
  }
  if (isStub(out)) lines.push(`STAND-IN DATA. ${STUB_NOTICE}`);
  lines.push("All results are gas-phase values.");
  if (s.energy_hartree !== null) lines.push(`Electronic energy: ${formatHartree(s.energy_hartree)}`);
  if (s.is_minimum === false) lines.push(notMinimumText(out, job.task));
  if (r.dipole_debye) {
    const [x, y, z] = r.dipole_debye;
    lines.push(`Dipole moment about the centre of mass: ${dipoleMagnitude(r.dipole_debye).toFixed(4)} D ` +
      `(x ${x.toFixed(4)}, y ${y.toFixed(4)}, z ${z.toFixed(4)} D)`);
  }
  if (r.orbitals) {
    const homo = r.orbitals.homo_hartree;
    const lumo = r.orbitals.lumo_hartree;
    lines.push(`HOMO: ${homo.toFixed(6)} hartree (${fromHartree(homo, "eV").toFixed(3)} eV)`);
    if (lumo !== null && lumo !== undefined) {
      lines.push(`LUMO: ${lumo.toFixed(6)} hartree (${fromHartree(lumo, "eV").toFixed(3)} eV)`);
      lines.push(`HOMO-LUMO gap: ${fromHartree(lumo - homo, "eV").toFixed(3)} eV`);
    }
  }
  const t = s.thermochemistry;
  if (t && r.vibrations?.is_minimum === true) {
    lines.push(`Thermochemistry at ${t.temperature_k} K and ${t.pressure_pa} Pa (point group ` +
      `${t.point_group}, symmetry number ${t.symmetry_number}):`,
    `  zero-point energy (a correction to E): ${formatHartree(t.zpe_hartree)}`,
    `  enthalpy H (absolute, includes E): ${formatHartree(t.enthalpy_hartree)}`,
    `  Gibbs energy G (absolute, includes E): ${formatHartree(t.gibbs_hartree)}`);
  }
  for (const w of s.warnings) lines.push(`Warning: ${w}`);
  if (job.provisional_defaults.length > 0) lines.push(provisionalLine(job.provisional_defaults, labels));
  if (s.methods_paragraph) lines.push("", "Methods", s.methods_paragraph);
  if (s.citations.length > 0 && !isStub(out)) lines.push("", "References", ...s.citations.map((c, i) => `${i + 1}. ${c.full}`));
  return lines.join("\n") + "\n";
}

/** source names where the factor comes from; without one the header says unscaled, or chosen by the researcher. */
export function frequenciesCsv(modes: readonly Mode[], factor: number, fwhm: number, stub = false, source?: string): string {
  return [
    ...(stub ? [`# ${STUB_EXPORT_LINE}`] : []),
    "# Harmonic frequencies and IR intensities; gas-phase values",
    `# Scale factor ${factor} (${source ?? (factor === 1 ? "unscaled" : "chosen by the researcher")}); ` +
      `Lorentzian line width ${fwhm} cm-1 for display only`,
    "mode,harmonic_cm1,scaled_cm1,intensity_km_mol,imaginary",
    ...modes.map((m) => `${m.number},${m.harmonic},${Number(m.scaled.toFixed(4))},${m.intensity},${m.imaginary}`),
  ].join("\n") + "\n";
}

export function setEnergiesCsv(groups: readonly IsomerGroup[], stub = false): string {
  return [
    ...(stub ? [`# ${STUB_EXPORT_LINE}`] : []),
    "# Relative energies; gas-phase values",
    "# dE_ZPE, dH and population are provisional until a chemist reviews how the workbench computes them",
    "level,level_display,rank,name,job_id,formula,E_hartree,dE_kJ_mol,dE_ZPE_kJ_mol,G_hartree,dG_kJ_mol,dH_kJ_mol,population,minimum_check,note",
    ...groups.flatMap((g) => g.rows.map((r) => [g.level, `"${g.level_display.replace(/"/g, '""')}"`, r.rank ?? "", `"${r.name.replace(/"/g, '""')}"`, r.job_id,
      r.formula ?? "", r.energy_hartree ?? "", r.delta_e_kj?.toFixed(4) ?? "", r.delta_e_zpe_kj?.toFixed(4) ?? "",
      r.gibbs_hartree ?? "", r.delta_g_kj?.toFixed(4) ?? "", r.delta_h_kj?.toFixed(4) ?? "",
      r.population === null ? "" : r.population.toPrecision(6), `"${r.minimum_check}"`, r.note ? `"${r.note}"` : ""].join(","))),
  ].join("\n") + "\n";
}

/**
 * The predicted frequencies as a JCAMP-DX 4.24 peak table (McDonald and Wilks, Appl. Spectrosc.
 * 1988, 42, 151): scaled wavenumbers in 1/cm against computed intensities in km/mol, imaginary
 * modes left out. A stand-in result's file says so in its title, in a comment line and in its
 * long date line, so no reader that skips comments loses the label.
 */
export function frequenciesJcamp(name: string, modes: readonly Mode[], factor: number, stub = false): string {
  const real = modes.filter((m) => !m.imaginary);
  const title = (stub ? "STAND-IN DATA - " : "") + name.replace(/[\r\n]+/g, " ");
  return [
    `##TITLE=${title}`,
    "##JCAMP-DX=4.24",
    "##DATA TYPE=INFRARED SPECTRUM",
    "##ORIGIN=Quachem Workbench (predicted harmonic frequencies)",
    // A peak table has no evenly spaced abscissa, so the file has no ##DELTAX.
    "##OWNER=",
    ...(stub ? [`$$ ${STUB_EXPORT_LINE}`, `##LONG DATE=${STUB_EXPORT_LINE}`] : []),
    "$$ Gas-phase values; harmonic frequencies; intensities are computed IR intensities in km/mol",
    `$$ Scale factor ${factor} (${factor === 1 ? "unscaled" : "chosen by the researcher"})`,
    "##XUNITS=1/CM",
    "##YUNITS=INTENSITY (KM/MOL)",
    "##XFACTOR=1",
    "##YFACTOR=1",
    `##NPOINTS=${real.length}`,
    "##PEAK TABLE=(XY..XY)",
    ...real.map((m) => `${Number(m.scaled.toFixed(4))}, ${m.intensity}`),
    "##END=",
  ].join("\n") + "\n";
}

/** Every final structure of a set's results in one XYZ file, one after another. */
export function structuresXyz(results: readonly { job: JobOut; out: ResultOut }[]): string {
  return results.flatMap(({ job, out }) => out.result.final_molecule
    ? [moleculeXyz(out.result.final_molecule, `${job.name} ${job.method}/${job.basis} job ${job.job_id} (gas phase)`, isStub(out))]
    : []).join("");
}

/**
 * The predicted IR spectrum of each molecule with frequencies, one column of broadened intensity
 * (km/mol) per molecule on a 2 cm⁻¹ grid from 400 to 4000 cm⁻¹, scaled by `factor` and broadened to
 * `fwhm` as the job set page draws them.
 */
export function setSpectraCsv(results: readonly { job: JobOut; out: ResultOut }[], factor: number, fwhm: number): string {
  const withModes = results.filter(({ out }) => out.result.vibrations);
  const curves = withModes.map(({ out }) => {
    const vib = out.result.vibrations!;
    return broadened(scaleModes(vib.frequencies_cm1, vib.ir_intensities_km_mol, factor), fwhm, 400, 4000, 2);
  });
  const quoted = (name: string) => `"${name.replace(/"/g, '""')}"`;
  return [
    ...(withModes.some(({ out }) => isStub(out)) ? [`# ${STUB_EXPORT_LINE}`] : []),
    "# Predicted IR spectra (Lorentzian bands, imaginary modes left out); gas-phase values; intensity in km/mol",
    `# Scale factor ${factor}; line width ${fwhm} cm-1`,
    `wavenumber_cm1,${withModes.map(({ job }) => quoted(job.name)).join(",")}`,
    ...(curves[0]?.x ?? []).map((x, i) => [x, ...curves.map((c) => Number(c.y[i]!.toPrecision(6)))].join(",")),
  ].join("\n") + "\n";
}
