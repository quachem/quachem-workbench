// Checks every npm package in web/package-lock.json against the licence policy in licences.ts.
// Run from web/: `npm run check-licences` (Node 23.6 or later runs TypeScript directly).
import { readFileSync } from "node:fs";
import { fileURLToPath } from "node:url";
import { copyleftProblems, loadRegistry, readLicenceFiles, registryFileProblems } from "./bundled.ts";
import { checkLockfile, type Lockfile } from "./licences.ts";
import { loadVendored, vendoredProblems } from "./vendored.ts";

const web = new URL("../", import.meta.url);
const lock = JSON.parse(readFileSync(new URL("package-lock.json", web), "utf-8")) as Lockfile;
const exceptions = JSON.parse(readFileSync(new URL("licence-exceptions.json", web), "utf-8")) as Record<string, string>;
const findings = checkLockfile(lock, exceptions);
const failures = findings.filter((f) => !f.ok);
// Copyleft text inside shipped packages, and the one reviewed component compiled into one of them.
const webDir = fileURLToPath(web);
const registry = loadRegistry(webDir);
const copyleft = [
  ...copyleftProblems(readLicenceFiles(webDir, lock), registry),
  ...registryFileProblems(registry, webDir),
];
const shipped = findings.filter((f) => f.shipped);
console.log(`${findings.length} packages checked; ${shipped.length} shipped, ${findings.length - shipped.length} development only.`);
for (const f of shipped) console.log(`  shipped: ${f.name}@${f.version} ${f.licence}`);
for (const f of findings.filter((x) => x.reason)) console.log(`  exception: ${f.name}@${f.version} ${f.licence}: ${f.reason}`);
for (const [key, entry] of Object.entries(registry)) {
  console.log(`  bundled exception: ${entry.component} ${entry.version} in ${key}: ${entry.licence}`);
}
const vendored = loadVendored(webDir);
for (const e of vendored) console.log(`  vendored: ${e.name} ${e.version}: ${e.licence}`);
const vendoredFailures = vendoredProblems(webDir, vendored);
if (vendoredFailures.length > 0) {
  console.error("Vendored material that does not match its review:");
  for (const p of vendoredFailures) console.error(`  ${p}`);
  process.exit(1);
}
if (copyleft.length > 0) {
  console.error("Copyleft components outside the policy:");
  for (const p of copyleft) console.error(`  ${p}`);
  process.exit(1);
}
if (failures.length > 0) {
  console.error("Licences outside the policy:");
  for (const f of failures) console.error(`  ${f.name}@${f.version}: ${f.licence} (${f.shipped ? "shipped" : "development only"})`);
  process.exit(1);
}
console.log("Every licence is within the policy.");
