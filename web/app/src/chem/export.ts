// What a researcher takes away for a paper (spec section 2, job 3): coordinates, the energy,
// the dipole moment, the frontier orbital energies, the methods paragraph and its citations.
// Every export states that the values are gas-phase values, names the provisional defaults the
// job used, and marks a structure that is not a minimum.
import type { IsomerGroup, JobOut, Molecule, ResultOut } from "../api/types";
import { notMinimumCause, notMinimumLabel, provisionalLine, type SettingLabels } from "../format/labels";
import type { Mode } from "./spectrum";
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
export function notMinimumText(out: ResultOut): string {
  const vib = out.result.vibrations;
  if (!vib) return notMinimumLabel(out.summary.imaginary_count);
  return `NOT A MINIMUM: ${notMinimumCause({ imaginary: vib.frequencies_cm1.filter((f) => f < 0),
    gradientAbove: !vib.residual_gradient.is_stationary })}`;
}

export function resultSummaryText(job: JobOut, out: ResultOut, labels: SettingLabels = {}): string {
  const r = out.result;
  const s = out.summary;
  const lines = [`${job.name}: ${job.task}, ${job.method}/${job.basis}, job ${job.job_id}`];
  if (isStub(out)) lines.push(`STAND-IN DATA. ${STUB_NOTICE}`);
  lines.push("All results are gas-phase values.");
  if (s.energy_hartree !== null) lines.push(`Electronic energy: ${formatHartree(s.energy_hartree)}`);
  if (s.is_minimum === false) lines.push(notMinimumText(out));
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

export function frequenciesCsv(modes: readonly Mode[], factor: number, fwhm: number, stub = false): string {
  return [
    ...(stub ? [`# ${STUB_EXPORT_LINE}`] : []),
    "# Harmonic frequencies and IR intensities; gas-phase values",
    `# Scale factor ${factor} (${factor === 1 ? "unscaled" : "chosen by the researcher"}); ` +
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
    "level,rank,name,job_id,formula,E_hartree,dE_kJ_mol,dE_ZPE_kJ_mol,G_hartree,dG_kJ_mol,dH_kJ_mol,population,minimum_check,note",
    ...groups.flatMap((g) => g.rows.map((r) => [g.level, r.rank ?? "", `"${r.name.replace(/"/g, '""')}"`, r.job_id,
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
    "##ORIGIN=qchem-workbench (predicted harmonic frequencies)",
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
