// @vitest-environment node
// The licence check accepts exactly one LGPL-style component, the InChI library inside Indigo, and
// fails on any other (web/scripts/bundled.ts). The package rules run on lockfile fixtures; the
// bundle rules run on small built-dist fixtures, one of which holds the real Indigo WebAssembly the
// way the sketcher chunk does: as base64 text inside a base64 worker inside a script.
import { spawnSync } from "node:child_process";
import { mkdirSync, mkdtempSync, readFileSync, rmSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { afterAll, describe, expect, it } from "vitest";
import {
  copyleftHit, copyleftProblems, distProblems, loadRegistry, manifestProblems, registryFileProblems, REVIEWED_COPYLEFT,
  scanDist, shippedComponents, type BundledComponent,
} from "../../../scripts/bundled.ts";
import { checkLockfile } from "../../../scripts/licences.ts";

const WEB = join(process.cwd(), "..");
const registry = loadRegistry(WEB);
const KEY = "indigo-ketcher@1.49.0";
const NORENDER_SHA = "8b9576671f55823b2307300022094f089eb7c115a6d7304e898ba04c6f01fb7a";
const RENDER_SHA = "d27426af12cf4e3e27930fc55a085981d9796836232fbe1dd3217e65107f148b";
const LGPL = "This library is free software; you can redistribute it under the GNU Lesser General Public License 2.1.";
const pkg = (name: string, version: string, files: Record<string, string> = {}) => ({ name, version, licenceFiles: files });
const indigo = (file: string) => readFileSync(join(WEB, "node_modules", "indigo-ketcher", file));

const made: string[] = [];
afterAll(() => { for (const dir of made) rmSync(dir, { recursive: true, force: true }); });

/** A dist/ with a sketcher page whose script holds `wasm` as the sketcher chunk does: the module as
 * base64 inside worker code that is itself base64 inside the script. Extra files are added as given. */
function dist(options: { wasm?: Buffer | null; manifest?: boolean | "other-text"; script?: string; files?: Record<string, Buffer | string>; sketcher?: boolean } = {}): string {
  const dir = mkdtempSync(join(tmpdir(), "qcw-licence-"));
  made.push(dir);
  mkdirSync(join(dir, "assets"));
  writeFileSync(join(dir, "index.html"), "<!doctype html>");
  if (options.sketcher !== false) writeFileSync(join(dir, "sketcher.html"), "<!doctype html>");
  const wasm = options.wasm === undefined ? indigo("indigo-ketcher-norender-1.49.0.wasm") : options.wasm;
  const worker = wasm === null ? "var worker=1;" : `function findWasm(){return base64Decode("${wasm.toString("base64")}")}`;
  const script = `${options.script ?? ""};var w="${Buffer.from(worker).toString("base64")}";`;
  writeFileSync(join(dir, "assets", "sketcher-abc.js"), script);
  for (const [name, content] of Object.entries(options.files ?? {})) writeFileSync(join(dir, "assets", name), content);
  if (options.manifest !== false) {
    const components = shippedComponents(WEB, registry).map((c) => options.manifest === "other-text" ? { ...c, licenceText: "changed" } : c);
    writeFileSync(join(dir, "third-party-licences.json"), JSON.stringify({ packages: [], components }));
  }
  return dir;
}

describe("the package policy of the licence check", () => {
  it("passes a shipped package under the SIL Open Font License 1.1 and fails a shipped GPL one", () => {
    const lock = { lockfileVersion: 3, packages: {
      "node_modules/a-font": { version: "1.0.0", license: "OFL-1.1" },
      "node_modules/a-gpl-library": { version: "1.0.0", license: "GPL-3.0-only" },
    } };
    expect(checkLockfile(lock).map((f) => [f.name, f.ok])).toEqual([["a-font", true], ["a-gpl-library", false]]);
  });
});

describe("the copyleft policy of the licence check", () => {
  it("reviews exactly one component: InChI 1.06 inside indigo-ketcher 1.49.0, keyed to its module's SHA-256", () => {
    expect(REVIEWED_COPYLEFT).toEqual({ [KEY]: { component: "InChI", version: "1.06" } });
    expect(Object.keys(registry)).toEqual([KEY]);
    expect(registry[KEY]).toMatchObject({ component: "InChI", version: "1.06", wasmSha256: NORENDER_SHA,
      licenceFile: "licences/inchi-1.06-LICENCE.txt", evidence: "InChI version 1, Software v. 1.06" });
    expect(registryFileProblems(registry, WEB)).toEqual([]);
  });

  it("passes the shipped packages with the InChI licence in indigo-ketcher", () => {
    const shipped = [pkg("react", "19.3.1", { LICENSE: "MIT License" }), pkg("indigo-ketcher", "1.49.0", { LICENSE: "Apache License" })];
    expect(copyleftProblems(shipped, registry)).toEqual([]);
  });

  it("fails any other package whose licence file is LGPL-, GPL- or AGPL-style", () => {
    for (const text of [LGPL, "GNU General Public License version 3", "GNU Affero General Public License", "SPDX: LGPL-3.0-or-later",
      "IUPAC/InChI-Trust Licence for the International Chemical Identifier"]) {
      expect(copyleftProblems([pkg("some-lib", "2.0.0", { COPYING: text })], {}), text).toEqual([
        "some-lib@2.0.0: COPYING holds a GPL-, LGPL- or AGPL-style licence and the package is not a reviewed exception"]);
    }
  });

  it("fails the reviewed package in another version, a changed component version and a missing entry", () => {
    expect(copyleftProblems([pkg("indigo-ketcher", "1.50.0", { LICENSE: "Apache License" })], registry)).toEqual([
      `${KEY}: a reviewed exception for a package that is not shipped; remove it`]);
    const other: BundledComponent = { ...registry[KEY]!, version: "1.07" };
    expect(copyleftProblems([pkg("indigo-ketcher", "1.49.0")], { [KEY]: other })[0])
      .toBe("indigo-ketcher@1.49.0: InChI 1.07 is not a reviewed exception; only InChI 1.06 in indigo-ketcher@1.49.0 is");
    expect(copyleftProblems([pkg("indigo-ketcher", "1.49.0")], {})).toEqual([
      `${KEY}: its InChI 1.06 exception has no entry in bundled-components.json`]);
    expect(copyleftProblems([pkg("indigo-ketcher", "1.49.0")], { [KEY]: { ...registry[KEY]!, wasmSha256: "abc" } })).toEqual([
      `${KEY}: wasmSha256 is not a SHA-256`]);
  });

  it("puts the InChI licence text, version and source links in the shipped manifest", () => {
    const [c] = shippedComponents(WEB, registry);
    expect(c).toMatchObject({ component: "InChI", version: "1.06", package: KEY,
      licenceSource: "https://github.com/epam/Indigo/blob/indigo-1.49.0/third_party/inchi/LICENCE",
      source: "https://github.com/epam/Indigo/tree/indigo-1.49.0/third_party/inchi" });
    expect(c!.licenceText.length).toBe(16888);
  });

  it("passes the whole project today", () => {
    const r = spawnSync(process.execPath, [join(WEB, "scripts", "check-licences.ts")], { cwd: WEB, encoding: "utf8" });
    expect(r.stdout).toContain("bundled exception: InChI 1.06 in indigo-ketcher@1.49.0");
    expect([r.status, r.stderr]).toEqual([0, ""]);
  });
});

describe("the check of the built dist", () => {
  it("finds the module that ships as base64 inside a base64 worker inside the script, and passes it", () => {
    const d = dist();
    expect(scanDist(d).wasms.map((w) => [w.sha256, w.where])).toEqual([[NORENDER_SHA, "assets/sketcher-abc.js (inside base64) (inside base64)"]]);
    expect(distProblems(d, registry)).toEqual([]);
    expect(manifestProblems(d, registry, WEB)).toEqual([]);
  });

  it("fails when the image-rendering build is imported: its module is unknown and holds cairo, FreeType and pixman", () => {
    const problems = distProblems(dist({ wasm: indigo("indigo-ketcher-1.49.0.wasm") }), registry);
    expect(problems.filter((p) => p.includes("an unknown WebAssembly module"))).toEqual([
      `assets/sketcher-abc.js (inside base64) (inside base64): an unknown WebAssembly module (SHA-256 ${RENDER_SHA}, 11937927 bytes); review it and its licences before it ships`]);
    for (const marker of ["cairo", "FreeType", "pixman"]) expect(problems.some((p) => p.includes(`contains "${marker}"`)), marker).toBe(true);
    expect(problems.some((p) => p.includes("the sketcher no longer contains the reviewed WebAssembly"))).toBe(true);
  });

  it("fails on any unknown WebAssembly module, whether it is a file or embedded", () => {
    const tiny = Buffer.concat([Buffer.from([0, 0x61, 0x73, 0x6d, 1, 0, 0, 0]), Buffer.alloc(5000, 7)]);
    const sha = "ab6d5b04d3e3a4bb4cd0b8ea6a2ff3cfcc3aa4d09df4c2b6b4bd7b7c0e2d51a1";
    const embedded = distProblems(dist({ script: `var x="${tiny.toString("base64")}"` }), registry);
    expect(embedded.filter((p) => p.includes("an unknown WebAssembly module")).length).toBe(1);
    expect(embedded.find((p) => p.includes("an unknown WebAssembly module"))).toContain("assets/sketcher-abc.js (inside base64): an unknown WebAssembly module (SHA-256 ");
    const file = distProblems(dist({ files: { "extra.wasm": tiny } }), registry);
    expect(file.filter((p) => p.startsWith("assets/extra.wasm: an unknown WebAssembly module (SHA-256 "))).toHaveLength(1);
    expect(sha).toHaveLength(64);
  });

  it("fails when the sketcher no longer contains the reviewed module, so a new Indigo release is reviewed", () => {
    expect(distProblems(dist({ wasm: null }), registry)).toEqual([
      `${KEY}: the sketcher no longer contains the reviewed WebAssembly (SHA-256 ${NORENDER_SHA}); review the new build and update or remove the exception`]);
    expect(distProblems(dist({ wasm: null, sketcher: false }), registry)).toEqual([]);
  });

  it("fails copyleft text in a shipped script or style, and ignores letters that only look like a name", () => {
    expect(distProblems(dist({ script: "/* licensed under the GNU Lesser General Public License */" }), registry)).toEqual([
      'assets/sketcher-abc.js: holds copyleft text ("GNU Lesser General Public"); it ships and is not a reviewed exception']);
    expect(distProblems(dist({ files: { "style.css": "/* LGPL-2.1 */ a{color:red}" } }), registry)).toEqual([
      'assets/style.css: holds copyleft text ("LGPL-2"); it ships and is not a reviewed exception']);
    expect(distProblems(dist({ script: "var s='xagPLy aGpLz';" }), registry)).toEqual([]);
  });

  it("finds each short licence name with or without a version, and each long header in capitals", () => {
    expect([copyleftHit("/* GPLv3 */"), copyleftHit("/* LGPLv2.1 */"), copyleftHit("/* AGPLv3 */"), copyleftHit("license: GPL"),
      copyleftHit("(AGPL)"), copyleftHit("GPL-3.0-only"), copyleftHit("LGPL 2.1")]).toEqual(["GPLv3", "LGPLv2", "AGPLv3", "GPL", "AGPL", "GPL-3", "LGPL 2"]);
    expect([copyleftHit("GNU LESSER GENERAL PUBLIC LICENSE"), copyleftHit("GNU GENERAL PUBLIC LICENSE"),
      copyleftHit("GNU AFFERO GENERAL PUBLIC LICENSE"), copyleftHit("gnu lesser general public license")])
      .toEqual(["GNU LESSER GENERAL PUBLIC", "GNU GENERAL PUBLIC", "GNU AFFERO GENERAL PUBLIC", "gnu lesser general public"]);
    expect(distProblems(dist({ script: "/* GNU AFFERO GENERAL PUBLIC LICENSE */" }), registry)).toEqual([
      'assets/sketcher-abc.js: holds copyleft text ("GNU AFFERO GENERAL PUBLIC"); it ships and is not a reviewed exception']);
  });

  it("does not match the short names in random minified text", () => {
    const minified = "var a=function(e,t){return e.xgpl+t.agpl2+e.GPLx+t.lGPL1+e.aGPL+e.XLGPL3;};x.GPLE=1;q=\"ZAGPLb9\";n.LGPLy;";
    expect(copyleftHit(minified)).toBeNull();
    let seed = 12345;
    const random = Array.from({ length: 200000 }, () => { seed = (seed * 1103515245 + 12345) % 2147483648; return "abcdefghijklmnopqrstuvwxyz0123456789_$.,;(){}=+-*"[seed % 49]; }).join("");
    expect(copyleftHit(random)).toBeNull();
  });

  it("scans every file whatever its extension: a module and licence text in unnamed or unusual files are found", () => {
    const tiny = Buffer.concat([Buffer.from([0, 0x61, 0x73, 0x6d, 1, 0, 0, 0]), Buffer.alloc(5000, 7)]);
    const problems = distProblems(dist({ files: { "payload.bin": tiny, "notes.txt": "released under the GNU General Public License", "data.json": `{"x":"${tiny.toString("base64")}"}`, "licence": "LGPL-3.0" } }), registry);
    expect(problems.filter((p) => p.includes("an unknown WebAssembly module")).map((p) => p.split(":")[0]).sort())
      .toEqual(["assets/data.json (inside base64)", "assets/payload.bin"]);
    expect(problems.filter((p) => p.includes("copyleft text"))).toEqual([
      'assets/licence: holds copyleft text ("LGPL-3"); it ships and is not a reviewed exception',
      'assets/notes.txt: holds copyleft text ("GNU General Public"); it ships and is not a reviewed exception']);
  });

  it("does not report the licence manifest's own quotation of the reviewed licence", () => {
    const d = dist();
    expect(readFileSync(join(d, "third-party-licences.json"), "utf8")).toContain("GNU");
    expect(distProblems(d, registry)).toEqual([]);
  });

  it("requires the shipped manifest to carry the InChI notice with its licence text", () => {
    const missing = manifestProblems(dist({ manifest: false }), registry, WEB);
    expect(missing).toHaveLength(1);
    expect(missing[0]).toMatch(/third-party-licences\.json is missing; the sketcher ships without its licence notice: run `npm run build` in web\//);
    expect(manifestProblems(dist({ manifest: "other-text" }), registry, WEB)).toEqual([
      "third-party-licences.json holds a different licence text for InChI 1.06 than licences/inchi-1.06-LICENCE.txt: run `npm run build` in web/, which writes the manifest before the bundle is built"]);
    expect(manifestProblems(dist({ manifest: false, sketcher: false }), registry, WEB)).toEqual([]);
  });

  it("is enforced by the bundle check script: a dist without the manifest fails the build", () => {
    const d = dist({ manifest: false });
    const r = spawnSync(process.execPath, [join(process.cwd(), "scripts", "check-bundle.mjs"), d], { encoding: "utf8" });
    expect([r.status, r.stderr]).toEqual([1, expect.stringContaining("the sketcher ships without its licence notice")]);
  });
});
