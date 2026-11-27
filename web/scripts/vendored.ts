// Third-party material that npm does not install: font files and copied component source. Each
// entry names its licence file, which must start with the expected copyright line, and its files,
// each with the SHA-256 of the reviewed file or "adapted" for source the workbench changed on
// purpose. check-licences.ts runs this; write-licence-manifest.ts lists each entry with its text.
import { createHash } from "node:crypto";
import { existsSync, readFileSync } from "node:fs";
import { join } from "node:path";

export interface VendoredEntry {
  name: string; version: string; licence: string; licenceFile: string; firstLine: string;
  licenceSource: string; source: string; files: Record<string, string>; note: string;
}

export function loadVendored(webDir: string): VendoredEntry[] {
  return JSON.parse(readFileSync(join(webDir, "vendored.json"), "utf-8")) as VendoredEntry[];
}

export function vendoredProblems(webDir: string, entries: readonly VendoredEntry[]): string[] {
  const problems: string[] = [];
  for (const e of entries) {
    const licence = join(webDir, e.licenceFile);
    if (!existsSync(licence)) problems.push(`${e.name}: the licence file ${e.licenceFile} is missing`);
    else if (!readFileSync(licence, "utf-8").startsWith(e.firstLine)) problems.push(`${e.name}: ${e.licenceFile} does not start with "${e.firstLine}"`);
    for (const [file, expected] of Object.entries(e.files)) {
      const path = join(webDir, file);
      if (!existsSync(path)) { problems.push(`${e.name}: ${file} is missing`); continue; }
      if (expected === "adapted") continue;
      const actual = createHash("sha256").update(readFileSync(path)).digest("hex");
      if (actual !== expected) problems.push(`${e.name}: ${file} differs from the reviewed file (sha256 ${actual})`);
    }
  }
  return problems;
}

export function vendoredManifest(webDir: string, entries: readonly VendoredEntry[]) {
  return entries.map(({ name, version, licence, source, licenceSource, note, licenceFile }) =>
    ({ name, version, licence, source, licenceSource, note, licenceText: readFileSync(join(webDir, licenceFile), "utf-8") }));
}
