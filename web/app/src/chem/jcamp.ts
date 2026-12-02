// A reader for infrared spectra in JCAMP-DX 4.24 (McDonald and Wilks, Appl. Spectrosc. 1988, 42,
// 151), the format of the NIST Chemistry WebBook's IR spectra and of many instruments' exports.
// It reads ##XYDATA=(X++(Y..Y)) tables in plain numbers (AFFN) and in the compressed ASDF forms
// (SQZ, DIF and DUP characters), and ##PEAK TABLE=(XY..XY) lists.
import type { TraceKind } from "./spectrum";

export type JcampAxis = "wavenumber" | "wavelength";
export type UvVisKind = "absorbance" | "epsilon";

export interface JcampSpectrum {
  title: string;
  x: number[]; // cm-1 for the "wavenumber" axis, nm for the "wavelength" axis
  y: number[];
  kind: TraceKind;
}

/** A UV-Vis spectrum in nm; a log epsilon table has been converted to epsilon. */
export interface JcampUvVisSpectrum {
  title: string;
  x: number[]; // nm
  y: number[];
  kind: UvVisKind;
}

const SQZ: Record<string, number> = { "@": 0, A: 1, B: 2, C: 3, D: 4, E: 5, F: 6, G: 7, H: 8, I: 9,
  a: -1, b: -2, c: -3, d: -4, e: -5, f: -6, g: -7, h: -8, i: -9 };
const DIF: Record<string, number> = { "%": 0, J: 1, K: 2, L: 3, M: 4, N: 5, O: 6, P: 7, Q: 8, R: 9,
  j: -1, k: -2, l: -3, m: -4, n: -5, o: -6, p: -7, q: -8, r: -9 };
const DUP: Record<string, number> = { S: 1, T: 2, U: 3, V: 4, W: 5, X: 6, Y: 7, Z: 8, s: 9 };

type Token = { kind: "abs" | "dif" | "dup"; value: number };

/** Split one line of an ASDF or AFFN table into tokens. */
export function tokenize(line: string): Token[] {
  const tokens: Token[] = [];
  const re = /([@A-Ia-i])(\d*)|([%J-Rj-r])(\d*)|([S-Zs])(\d*)|([+-]?\d+\.?\d*(?:[Ee][+-]?\d+)?)|([+-]?\.\d+)/g;
  for (const m of line.matchAll(re)) {
    if (m[1] !== undefined) tokens.push({ kind: "abs", value: Number(`${SQZ[m[1]]! < 0 ? "-" : ""}${Math.abs(SQZ[m[1]]!)}${m[2]}`) });
    else if (m[3] !== undefined) tokens.push({ kind: "dif", value: Number(`${DIF[m[3]]! < 0 ? "-" : ""}${Math.abs(DIF[m[3]]!)}${m[4]}`) });
    else if (m[5] !== undefined) tokens.push({ kind: "dup", value: Number(`${DUP[m[5]]}${m[6]}`) });
    else tokens.push({ kind: "abs", value: Number(m[7] ?? m[8]) });
  }
  return tokens;
}

/** The y values of one table line, after its leading x value; `last` carries a DIF line's start. */
function lineValues(tokens: Token[]): number[] {
  const values: number[] = [];
  let lastToken: Token | null = null;
  for (const t of tokens) {
    if (t.kind === "abs") values.push(t.value);
    else if (t.kind === "dif") values.push(values[values.length - 1]! + t.value);
    else {
      const repeat = lastToken?.kind === "dif" ? lastToken.value : null;
      for (let i = 1; i < t.value; i++) {
        values.push(repeat === null ? values[values.length - 1]! : values[values.length - 1]! + repeat);
      }
    }
    if (t.kind !== "dup") lastToken = t;
  }
  return values;
}

/**
 * What the y axis means, from ##YUNITS=. Transmittance runs down at an absorption; absorbance,
 * absorptivity and an intensity such as the workbench's own predicted IR intensities in km/mol
 * run up. A file that declares no y units is read as absorbance; units this reader does not know
 * are refused instead of guessed.
 */
function yKind(declared: string | undefined): TraceKind {
  const units = (declared ?? "").trim().toUpperCase();
  if (units === "") return "absorbance";
  if (/TRANSMITT|%T/.test(units) || units === "T") return "transmittance";
  if (/ABSORB|ABSORPT|KM\/MOL|ARBITRARY|INTENSITY/.test(units) || units === "A") return "absorbance";
  throw new Error(`the y axis is in ${declared!.trim()}, which the comparison cannot read; it reads transmittance, absorbance and intensity`);
}

/** What the y axis of a UV-Vis file means; a log epsilon table is reported as epsilon after conversion. */
function uvVisKind(declared: string | undefined): UvVisKind | "log-epsilon" {
  const units = (declared ?? "").trim().toUpperCase();
  if (units === "") return "absorbance";
  if (/^LOG(?:ARITHM)?\s*(?:\(\s*EPSILON\s*\)|EPSILON|Ε)$/.test(units)) return "log-epsilon";
  if (/MOLAR ABSORPTIVITY|L\/\(MOL\*CM\)|L\/MOL\/CM/.test(units)) return "epsilon";
  if (/ABSORB/.test(units) || units === "A") return "absorbance";
  throw new Error(`the y axis is in ${declared!.trim()}, which the comparison cannot read; it reads absorbance, molar absorptivity and log epsilon`);
}

const NM_PER_CM1 = 1e7;

const missing = (line: number) => new Error(`line ${line} has a missing value ("?"), which the comparison cannot read`);

/**
 * A JCAMP-DX spectrum. A file whose table does not hold ##NPOINTS values, an ##XYDATA table
 * without ##FIRSTX and ##LASTX, a missing value ("?") and a peak-table entry that is not a
 * number are refused with the line they are on. The command line's reader
 * (src/qchem_workbench/chem/measured.py) follows the same rules; tests/fixtures/jcamp/ holds the
 * files both are tested with.
 */
export function parseJcamp(text: string, axis: "wavenumber"): JcampSpectrum;
export function parseJcamp(text: string, axis: "wavelength"): JcampUvVisSpectrum;
export function parseJcamp(text: string, axis: JcampAxis): JcampSpectrum | JcampUvVisSpectrum {
  const labels = new Map<string, string>();
  const tableLines: [number, string][] = []; // [line number from 1, text]
  let table: "xydata" | "peaks" | null = null;
  text.split(/\r?\n/).forEach((raw, index) => {
    const line = raw.replace(/\$\$.*$/, "").trim();
    const label = /^##([^=]+)=(.*)$/.exec(line);
    if (label) {
      const key = label[1]!.toUpperCase().replace(/[\s\-/_]/g, "");
      table = key === "XYDATA" ? "xydata" : key === "PEAKTABLE" || key === "XYPOINTS" ? "peaks" : null;
      if (!labels.has(key)) labels.set(key, label[2]!.trim());
      return;
    }
    if (table !== null && line !== "") {
      if (line.includes("?")) throw missing(index + 1);
      tableLines.push([index + 1, line]);
    }
  });
  if (tableLines.length === 0) throw new Error("the file has no ##XYDATA or ##PEAK TABLE data");
  const num = (key: string): number | null => {
    const v = Number(labels.get(key));
    return labels.has(key) && labels.get(key) !== "" && Number.isFinite(v) ? v : null;
  };
  const xFactor = num("XFACTOR") ?? 1;
  const yFactor = num("YFACTOR") ?? 1;
  let x: number[] = [];
  let y: number[] = [];
  const form = (labels.get("XYDATA") ?? "").replace(/\s/g, "").toUpperCase();
  if (form.startsWith("(X++(Y..Y))")) {
    const firstX = num("FIRSTX");
    const lastX = num("LASTX");
    const points = num("NPOINTS");
    if (firstX === null || lastX === null) {
      throw new Error("the file has no ##FIRSTX or ##LASTX, so the wavenumbers of its table cannot be worked out");
    }
    const raw: number[] = [];
    let previousLast: number | null = null;
    for (const [, line] of tableLines) {
      const tokens = tokenize(line);
      const values = lineValues(tokens.slice(1));
      // A DIF line repeats the previous line's last value as its first, as a check.
      if (previousLast !== null && tokens[1]?.kind === "abs" && values[0] === previousLast &&
          tableLines.length > 1 && /[%J-Rj-r]/.test(line)) {
        values.shift();
      }
      raw.push(...values);
      previousLast = values[values.length - 1] ?? previousLast;
    }
    if (points !== null && Math.trunc(points) !== raw.length) {
      throw new Error(`the file declares ${Math.trunc(points)} points (##NPOINTS) but its table holds ${raw.length} values`);
    }
    const n = raw.length;
    const step = n > 1 ? (lastX - firstX) / (n - 1) : 0;
    x = Array.from({ length: n }, (_, i) => firstX + i * step);
    y = raw.map((v) => v * yFactor);
  } else {
    for (const [number, line] of tableLines) {
      const values = line.split(/[\s,;]+/).filter(Boolean).map((token) => {
        const v = Number(token);
        if (!Number.isFinite(v)) throw new Error(`line ${number}: "${token}" is not a number`);
        return v;
      });
      if (values.length % 2 !== 0) throw new Error(`line ${number} has a wavenumber without a value`);
      for (let i = 0; i < values.length; i += 2) {
        x.push(values[i]! * xFactor);
        y.push(values[i + 1]! * yFactor);
      }
    }
  }
  const xUnits = (labels.get("XUNITS") ?? (axis === "wavenumber" ? "1/CM" : "NANOMETERS")).toUpperCase();
  if (axis === "wavenumber") {
    if (!/1\/CM|CM-1|WAVENUMBER/.test(xUnits)) {
      throw new Error(`the x axis is in ${labels.get("XUNITS")}, and the comparison needs wavenumbers in 1/cm`);
    }
    return { title: labels.get("TITLE") ?? "", x, y, kind: yKind(labels.get("YUNITS")) };
  }
  let xNm: number[];
  if (/NANOMETER|^NM$/.test(xUnits)) xNm = x;
  else if (/MICROMETER|MICRON|^UM$/.test(xUnits)) xNm = x.map((v) => v * 1000);
  else if (/1\/CM|CM-1|WAVENUMBER/.test(xUnits)) {
    if (x.some((v) => !(v > 0))) throw new Error("a wavenumber in the file is not positive, so it has no wavelength");
    // Wavenumber falls as wavelength rises, so the pairs are sorted to ascending nm, as parseUvVisTrace sorts.
    const pairs = x.map((v, i) => [NM_PER_CM1 / v, y[i]!] as const).sort((p, q) => p[0] - q[0]);
    xNm = pairs.map((p) => p[0]);
    y = pairs.map((p) => p[1]);
  } else {
    throw new Error(`the x axis is in ${labels.get("XUNITS")}, and the UV-Vis comparison needs nanometres`);
  }
  const kind = uvVisKind(labels.get("YUNITS"));
  const yOut = kind === "log-epsilon" ? y.map((v) => 10 ** v) : y;
  return { title: labels.get("TITLE") ?? "", x: xNm, y: yOut, kind: kind === "log-epsilon" ? "epsilon" : kind };
}
