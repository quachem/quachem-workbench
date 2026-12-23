/**
 * Readers for measured NMR shifts: a typed list, a JCAMP-DX NMR peak table, a TopSpin
 * peaklist.xml (named only for file-format interoperability) and a CSV or two-column text file.
 */
import type { MeasuredShift } from "./nmr";

export type Nucleus = "H" | "C";

export interface ShiftListResult {
  shifts: MeasuredShift[];
  problems: string[];
}

export interface PeakFileResult extends ShiftListResult {
  source: string;
}

const NUCLEUS_NAME: Record<Nucleus, string> = { H: "1H", C: "13C" };

/** Split a line at top-level semicolons, and at commas followed by a space, outside parentheses,
 * so "5,6,7" and "(d, J = 8.1 Hz)" stay whole. */
function entries(line: string): string[] {
  const out: string[] = [];
  let depth = 0;
  let start = 0;
  for (let i = 0; i < line.length; i++) {
    const ch = line[i];
    if (ch === "(") depth++;
    else if (ch === ")") depth = Math.max(0, depth - 1);
    else if (depth === 0 && (ch === ";" || (ch === "," && /\s/.test(line[i + 1] ?? "")))) {
      out.push(line.slice(start, i));
      start = i + 1;
    }
  }
  out.push(line.slice(start));
  return out.map((e) => e.trim()).filter((e) => e.length > 0);
}

/** 1-based atom numbers at the start of `tokens`: "5,6,7", "5-7", or "H5 H6 H7" / "C2". */
function atomsAt(tokens: string[]): { atoms: number[]; used: number } {
  const first = tokens[0];
  if (first === undefined) return { atoms: [], used: 0 };
  if (/^\d+(,\d+)*$/.test(first)) return { atoms: first.split(",").map((n) => Number(n) - 1), used: 1 };
  const range = /^(\d+)-(\d+)$/.exec(first);
  if (range) {
    const lo = Number(range[1]);
    const hi = Number(range[2]);
    if (hi >= lo) return { atoms: Array.from({ length: hi - lo + 1 }, (_, i) => lo + i - 1), used: 1 };
  }
  const atoms: number[] = [];
  let used = 0;
  for (const t of tokens) {
    const m = /^[A-Z][a-z]?(\d+)$/.exec(t);
    if (!m) break;
    atoms.push(Number(m[1]) - 1);
    used++;
  }
  return { atoms, used };
}

export function parseShiftList(text: string): ShiftListResult {
  const shifts: MeasuredShift[] = [];
  const problems: string[] = [];
  text.split(/\r?\n/).forEach((raw, index) => {
    const line = raw.trim();
    if (!line || line.startsWith("#")) return;
    for (const entry of entries(line)) {
      const m = /^([-+]?\d+(?:\.\d+)?)(?:\s+(.*))?$/.exec(entry);
      if (!m) {
        problems.push(`Line ${index + 1}: “${entry}” is not a shift in ppm.`);
        continue;
      }
      const rest = (m[2] ?? "").trim();
      const tokens = rest ? rest.split(/\s+/) : [];
      const { atoms, used } = rest.startsWith("(") ? { atoms: [], used: 0 } : atomsAt(tokens);
      if (atoms.some((a) => a < 0)) {
        problems.push(`Line ${index + 1}: atom numbers start at 1.`);
        continue;
      }
      shifts.push({ valuePpm: Number(m[1]), atoms, label: tokens.slice(used).join(" ") });
    }
  });
  return { shifts, problems };
}

function jcampPeaks(text: string, nucleus: Nucleus): ShiftListResult {
  const labels = new Map<string, string>();
  const data: string[] = [];
  let inTable = false;
  for (const raw of text.split(/\r?\n/)) {
    const line = raw.trim();
    const label = /^##([^=]+)=(.*)$/.exec(line);
    if (label) {
      const key = label[1]!.trim().toUpperCase();
      labels.set(key, label[2]!.trim());
      inTable = key === "PEAK TABLE";
      continue;
    }
    if (inTable && line) data.push(line);
  }
  const observed = (labels.get(".OBSERVE NUCLEUS") ?? "").replace("^", "").toUpperCase();
  if (observed) {
    const file: Nucleus | null = observed === "1H" ? "H" : observed === "13C" ? "C" : null;
    if (file === null) return { shifts: [], problems: [`This file holds ${observed} peaks, which the workbench gives no shifts for.`] };
    if (file !== nucleus) return { shifts: [], problems: [`This file holds ${NUCLEUS_NAME[file]} peaks; choose the ${NUCLEUS_NAME[file]} list.`] };
  }
  if (!labels.has("PEAK TABLE")) return { shifts: [], problems: ["This JCAMP-DX file has no ##PEAK TABLE=."] };
  const units = (labels.get("XUNITS") ?? "PPM").toUpperCase();
  let scale = 1;
  if (units === "HZ") {
    const mhz = Number(labels.get(".OBSERVE FREQUENCY"));
    if (!(mhz > 0)) return { shifts: [], problems: ["The peaks are in hertz, and the file gives no ##.OBSERVE FREQUENCY= to convert them."] };
    scale = 1 / mhz;
  } else if (units !== "PPM") {
    return { shifts: [], problems: [`The x axis is in ${labels.get("XUNITS")}, and the workbench reads ppm or hertz.`] };
  }
  const shifts: MeasuredShift[] = [];
  const problems: string[] = [];
  for (const line of data) {
    for (const group of line.split(/[\s;]+/).filter(Boolean)) {
      const x = Number(group.split(",")[0]);
      if (Number.isFinite(x)) shifts.push({ valuePpm: Math.round(x * scale * 1e6) / 1e6, atoms: [], label: "" });
      else problems.push(`“${group}” is not a peak.`);
    }
  }
  return { shifts, problems };
}

function topSpinPeaks(text: string): ShiftListResult {
  const shifts = [...text.matchAll(/<Peak1D\b[^>]*\bF1="([^"]+)"/g)].map((m) => ({ valuePpm: Number(m[1]), atoms: [], label: "" }));
  const bad = shifts.filter((s) => !Number.isFinite(s.valuePpm)).length;
  return { shifts: shifts.filter((s) => Number.isFinite(s.valuePpm)), problems: bad ? [`${bad} peaks have no shift in ppm.`] : [] };
}

function tablePeaks(text: string): ShiftListResult {
  const lines = text.split(/\r?\n/).map((l) => l.trim()).filter((l) => l && !l.startsWith("#"));
  const split = (l: string) => l.split(/[,\t;]|\s+/).map((c) => c.trim()).filter((c) => c.length > 0);
  let column = 0;
  let start = 0;
  if (lines.length && /[A-Za-zδ]/.test(lines[0]!)) {
    const header = split(lines[0]!);
    const found = header.findIndex((h) => /ppm|shift|δ/i.test(h));
    column = found >= 0 ? found : 0;
    start = 1;
  }
  const shifts: MeasuredShift[] = [];
  const problems: string[] = [];
  lines.slice(start).forEach((line, i) => {
    const value = Number(split(line)[column]);
    if (Number.isFinite(value)) shifts.push({ valuePpm: value, atoms: [], label: "" });
    else problems.push(`Line ${i + start + 1}: “${line}” has no shift in ppm.`);
  });
  return { shifts, problems };
}

export function parsePeakFile(name: string, text: string, nucleus: Nucleus): PeakFileResult {
  if (/<Peak1D\b/.test(text)) return { ...topSpinPeaks(text), source: `${name} (TopSpin peak list)` };
  if (/^\s*##/m.test(text)) return { ...jcampPeaks(text, nucleus), source: `${name} (JCAMP-DX peak table)` };
  return { ...tablePeaks(text), source: name };
}
