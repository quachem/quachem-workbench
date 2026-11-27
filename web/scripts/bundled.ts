// Components that are compiled into a shipped npm package and so never appear in the lockfile.
//
// Indigo's WebAssembly (in indigo-ketcher, which Ketcher runs for the sketcher) contains the
// InChI library. InChI 1.06 is under the IUPAC/InChI-Trust InChI Licence No. 1.0, a modified GNU
// Lesser General Public Licence 2.1. The project lead decided on 2026-11-25 to ship the sketcher
// with that one component as a narrow, documented exception (docs/decisions.md, "The 2D sketcher
// (Ketcher)"), until an Indigo release uses InChI 1.07 or later (MIT).
//
// The policy is exact and is checked on what ships. The licence check (check-licences.ts) holds
// the reviewed key and the registry; the bundle check (app/scripts/check-bundle.mjs, run by every
// build) scans the built dist/: it decodes every WebAssembly module the build emits or embeds
// (including a module inside a base64 worker inside the JavaScript), requires each module's
// SHA-256 to be one the registry lists, fails on any other module, looks for the copyleft markers
// in every script and style file, and requires the shipped licence manifest to carry the reviewed
// component with its licence text. A new Indigo release, the image-rendering build, a second
// component, or any other LGPL-, GPL- or AGPL-style licence text fails until a person reviews it.
import { createHash } from "node:crypto";
import { existsSync, readdirSync, readFileSync, statSync } from "node:fs";
import { join } from "node:path";
import type { Lockfile } from "./licences.ts";

/** The only reviewed exception, as it is written in code: package@version -> component and version. */
export const REVIEWED_COPYLEFT: Readonly<Record<string, { component: string; version: string }>> = {
  "indigo-ketcher@1.49.0": { component: "InChI", version: "1.06" },
};

/** Text that marks a GPL-, LGPL- or AGPL-style licence, or the InChI Trust's modified LGPL. */
export const COPYLEFT_TEXT = /GNU (Lesser|Library) General Public|LGPL|GNU Affero|AGPL|GNU General Public|IUPAC\/InChI-Trust/i;
/** The same markers for built scripts and styles, which hold minified code and base64. The long
 * licence phrases are matched in any letter case, so an all-capitals licence header is found. The
 * short names (GPL, LGPL, AGPL, with or without a version such as "GPLv3" or "LGPL-2.1") are matched
 * in capitals only and as whole words, so that random letters do not match. */
export const COPYLEFT_DIST_PHRASES = /GNU (?:Lesser|Library) General Public|GNU Affero General Public|GNU General Public/i;
export const COPYLEFT_DIST_NAMES = /IUPAC\/InChI-Trust|\b[LA]?GPL(?:-?v?\s?[0-9]|\b)/;
/** The first copyleft marker in a built text, or null. */
export function copyleftHit(text: string): string | null {
  return COPYLEFT_DIST_PHRASES.exec(text)?.[0] ?? COPYLEFT_DIST_NAMES.exec(text)?.[0] ?? null;
}
/** The licence manifest quotes the reviewed licence on purpose; it is the notice, not a dependency. */
const MANIFEST = "third-party-licences.json";
/** Names of the image-rendering libraries of Indigo's rendering build (cairo is LGPL or MPL, FreeType FTL or GPL). */
export const RENDER_MARKERS = ["cairo", "FreeType", "pixman"] as const;
const LICENCE_FILE = /^(licen[sc]e|copying|notice|unlicense)/i;

export interface BundledComponent {
  readonly component: string;
  readonly version: string;
  readonly licence: string;
  readonly licenceFile: string;
  readonly licenceSource: string;
  readonly source: string;
  readonly upstream: string;
  /** SHA-256 of the one WebAssembly module that carries the component, as it ships. */
  readonly wasmSha256: string;
  /** A string the module's own code holds, which names the component's version. */
  readonly evidence: string;
  readonly review: string;
}

export interface ShippedComponent extends BundledComponent {
  readonly package: string; // name@version
  readonly licenceText: string;
}

/** The reasons a shipped package fails the copyleft policy; empty when it passes. */
export function copyleftProblems(
  shipped: readonly { name: string; version: string; licenceFiles: Readonly<Record<string, string>> }[],
  registry: Readonly<Record<string, BundledComponent>>,
  reviewed: Readonly<Record<string, { component: string; version: string }>> = REVIEWED_COPYLEFT,
): string[] {
  const problems: string[] = [];
  const present = new Set(shipped.map((p) => `${p.name}@${p.version}`));
  for (const [key, entry] of Object.entries(registry)) {
    const allowed = reviewed[key];
    if (allowed === undefined || allowed.component !== entry.component || allowed.version !== entry.version) {
      problems.push(`${key}: ${entry.component} ${entry.version} is not a reviewed exception; only ${Object.entries(reviewed)
        .map(([k, v]) => `${v.component} ${v.version} in ${k}`).join(", ")} is`);
    }
    if (!present.has(key)) problems.push(`${key}: a reviewed exception for a package that is not shipped; remove it`);
    if (!/^[0-9a-f]{64}$/.test(entry.wasmSha256)) problems.push(`${key}: wasmSha256 is not a SHA-256`);
  }
  for (const [key, allowed] of Object.entries(reviewed)) {
    if (present.has(key) && registry[key] === undefined) problems.push(`${key}: its ${allowed.component} ${allowed.version} exception has no entry in bundled-components.json`);
  }
  for (const p of shipped) {
    const key = `${p.name}@${p.version}`;
    for (const [file, text] of Object.entries(p.licenceFiles)) {
      if (COPYLEFT_TEXT.test(text) && registry[key] === undefined) {
        problems.push(`${key}: ${file} holds a GPL-, LGPL- or AGPL-style licence and the package is not a reviewed exception`);
      }
    }
  }
  return problems;
}

/** The registry entry's licence file is present and is the InChI licence. */
export function registryFileProblems(registry: Readonly<Record<string, BundledComponent>>, web: string): string[] {
  const problems: string[] = [];
  for (const [key, entry] of Object.entries(registry)) {
    const licence = join(web, entry.licenceFile);
    if (!existsSync(licence)) problems.push(`${key}: the licence text ${entry.licenceFile} is missing`);
    else if (!/^IUPAC\/InChI-Trust Licence/.test(readFileSync(licence, "utf8"))) problems.push(`${key}: ${entry.licenceFile} is not the InChI licence`);
  }
  return problems;
}

// What the built dist/ holds ------------------------------------------------------------------

export interface FoundWasm {
  readonly sha256: string;
  readonly bytes: number;
  readonly where: string; // the file, with " (inside base64)" for an embedded module
  readonly text: string; // the module's bytes as latin1 text, to look for strings
}

const MIN_RUN = 4000;

/** Runs of at least MIN_RUN base64 characters (a loop, because a regular expression over a 20 MB
 * file overflows the stack). */
function* base64Runs(text: string): Generator<string> {
  let start = -1;
  for (let i = 0; i <= text.length; i++) {
    const c = i < text.length ? text.charCodeAt(i) : 0;
    const ok = (c >= 48 && c <= 57) || (c >= 65 && c <= 90) || (c >= 97 && c <= 122) || c === 43 || c === 47;
    if (ok) { if (start < 0) start = i; continue; }
    if (start >= 0 && i - start >= MIN_RUN) {
      let end = i;
      while (end < text.length && end < i + 2 && text.charCodeAt(end) === 61) end++;
      yield text.slice(start, end);
    }
    start = -1;
  }
}
const MAX_DEPTH = 4;

function wasmsIn(text: string, where: string, depth: number, out: FoundWasm[], texts: string[]): void {
  for (const run of base64Runs(text)) {
    const decoded = Buffer.from(run, "base64");
    const embedded = `${where} (inside base64)`;
    if (decoded.length > 4 && decoded[0] === 0 && decoded.subarray(1, 4).toString("latin1") === "asm") {
      out.push({ sha256: createHash("sha256").update(decoded).digest("hex"), bytes: decoded.length, where: embedded, text: decoded.toString("latin1") });
    } else if (depth < MAX_DEPTH) {
      // Code that carries code: a worker held as base64 text, which may hold a module as base64.
      const inner = decoded.toString("latin1");
      texts.push(inner);
      wasmsIn(inner, embedded, depth + 1, out, texts);
    }
  }
}

function walk(dir: string): string[] {
  return readdirSync(dir).flatMap((name) => {
    const path = join(dir, name);
    return statSync(path).isDirectory() ? walk(path) : [path];
  });
}

/** Every file in dist/, whatever its name: every WebAssembly module, whether a file or held (at any depth) as base64 text, and the
 * decoded text of every embedded script, for the copyleft search. */
export function scanDist(dist: string): { wasms: FoundWasm[]; texts: { where: string; text: string }[] } {
  const wasms: FoundWasm[] = [];
  const texts: { where: string; text: string }[] = [];
  for (const path of walk(dist)) {
    const where = path.slice(dist.length + 1).replaceAll("\\", "/");
    const bytes = readFileSync(path);
    if (/\.wasm$/.test(path) || (bytes.length > 4 && bytes[0] === 0 && bytes.subarray(1, 4).toString("latin1") === "asm")) {
      // WebAssembly by its first bytes or its name, whatever else the file is called.
      wasms.push({ sha256: createHash("sha256").update(bytes).digest("hex"), bytes: bytes.length, where, text: bytes.toString("latin1") });
      continue;
    }
    const text = bytes.toString("latin1");
    if (where !== MANIFEST) texts.push({ where, text });
    const inner: string[] = [];
    wasmsIn(text, where, 0, wasms, inner);
    for (const t of inner) texts.push({ where: `${where} (inside base64)`, text: t });
  }
  return { wasms, texts };
}

/** The reasons the built dist/ fails the copyleft policy; empty when it passes. */
export function distProblems(dist: string, registry: Readonly<Record<string, BundledComponent>>): string[] {
  const problems: string[] = [];
  const known = new Map(Object.values(registry).map((e) => [e.wasmSha256, e]));
  const { wasms, texts } = scanDist(dist);
  for (const w of wasms) {
    const entry = known.get(w.sha256);
    if (entry === undefined) {
      problems.push(`${w.where}: an unknown WebAssembly module (SHA-256 ${w.sha256}, ${w.bytes} bytes); review it and its licences before it ships`);
    } else if (!w.text.includes(entry.evidence)) {
      problems.push(`${w.where}: the module no longer names ${entry.component} ${entry.version} (${JSON.stringify(entry.evidence)})`);
    }
    for (const marker of RENDER_MARKERS) {
      if (w.text.includes(marker)) problems.push(`${w.where}: the module contains "${marker}", a library of the image-rendering build (LGPL- or GPL-style)`);
    }
  }
  if (existsSync(join(dist, "sketcher.html"))) {
    for (const [key, entry] of Object.entries(registry)) {
      if (!wasms.some((w) => w.sha256 === entry.wasmSha256)) {
        problems.push(`${key}: the sketcher no longer contains the reviewed WebAssembly (SHA-256 ${entry.wasmSha256}); review the new build and update or remove the exception`);
      }
    }
  }
  for (const t of texts) {
    const hit = copyleftHit(t.text);
    if (hit !== null) problems.push(`${t.where}: holds copyleft text (${JSON.stringify(hit)}); it ships and is not a reviewed exception`);
  }
  return problems;
}

/** The reasons the shipped licence manifest does not carry what the build requires. With a sketcher
 * page in dist/, third-party-licences.json must hold each reviewed component with its full licence text. */
export function manifestProblems(dist: string, registry: Readonly<Record<string, BundledComponent>>, web: string): string[] {
  if (!existsSync(join(dist, "sketcher.html"))) return [];
  const path = join(dist, "third-party-licences.json");
  const how = "run `npm run build` in web/, which writes the manifest before the bundle is built";
  if (!existsSync(path)) return [`${path.replaceAll("\\", "/")} is missing; the sketcher ships without its licence notice: ${how}`];
  let manifest: { components?: { package: string; component: string; version: string; licenceText: string }[] };
  try { manifest = JSON.parse(readFileSync(path, "utf8")); } catch { return [`third-party-licences.json is not valid JSON: ${how}`]; }
  const problems: string[] = [];
  for (const [key, entry] of Object.entries(registry)) {
    const found = (manifest.components ?? []).find((c) => c.package === key && c.component === entry.component && c.version === entry.version);
    const text = existsSync(join(web, entry.licenceFile)) ? readFileSync(join(web, entry.licenceFile), "utf8") : null;
    if (found === undefined) problems.push(`third-party-licences.json has no entry for ${entry.component} ${entry.version} in ${key}: ${how}`);
    else if (text !== null && found.licenceText !== text) problems.push(`third-party-licences.json holds a different licence text for ${entry.component} ${entry.version} than ${entry.licenceFile}: ${how}`);
  }
  return problems;
}

/** The licence-like files at the root of each shipped package, read from node_modules. */
export function readLicenceFiles(web: string, lock: Lockfile): { name: string; version: string; licenceFiles: Record<string, string> }[] {
  const out = [];
  for (const [path, entry] of Object.entries(lock.packages)) {
    if (!path.includes("node_modules/") || entry.link || entry.dev === true) continue;
    const dir = join(web, path);
    if (!existsSync(dir)) continue;
    const licenceFiles: Record<string, string> = {};
    for (const f of readdirSync(dir)) if (LICENCE_FILE.test(f)) licenceFiles[f] = readFileSync(join(dir, f), "utf8");
    out.push({ name: path.slice(path.lastIndexOf("node_modules/") + "node_modules/".length), version: entry.version ?? "?", licenceFiles });
  }
  return out;
}

export function loadRegistry(web: string): Record<string, BundledComponent> {
  return JSON.parse(readFileSync(join(web, "bundled-components.json"), "utf8")) as Record<string, BundledComponent>;
}

/** The components for the manifest, with their licence texts. */
export function shippedComponents(web: string, registry: Record<string, BundledComponent>): ShippedComponent[] {
  return Object.entries(registry).map(([key, entry]) => ({ ...entry, package: key, licenceText: readFileSync(join(web, entry.licenceFile), "utf8") }));
}
