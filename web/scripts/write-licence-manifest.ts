// Writes the manifest of every shipped npm package with its licence, and of the vendored material
// that npm does not install (fonts and copied source, web/vendored.json) with its licence text, to
// app/public/third-party-licences.json, which the interface's build copies into the bundle
// (spec section 8). Run from web/ after the licence check: `node scripts/write-licence-manifest.ts`.
import { mkdirSync, readFileSync, writeFileSync } from "node:fs";
import { fileURLToPath } from "node:url";
import { loadRegistry, shippedComponents } from "./bundled.ts";
import { checkLockfile, distinctShipped, type Lockfile } from "./licences.ts";
import { loadVendored, vendoredManifest } from "./vendored.ts";

const web = new URL("../", import.meta.url);
const lock = JSON.parse(readFileSync(new URL("package-lock.json", web), "utf-8")) as Lockfile;
const exceptions = JSON.parse(readFileSync(new URL("licence-exceptions.json", web), "utf-8")) as Record<string, string>;
const shipped = distinctShipped(checkLockfile(lock, exceptions))
  .map(({ name, version, licence, reason }) => ({ name, version, licence, ...(reason ? { note: reason } : {}) }));
mkdirSync(new URL("app/public/", web), { recursive: true });
// Components compiled into a shipped package (InChI inside Indigo), with their licence texts.
const webDir = fileURLToPath(web);
const components = shippedComponents(webDir, loadRegistry(webDir));
const vendored = vendoredManifest(webDir, loadVendored(webDir));
writeFileSync(new URL("app/public/third-party-licences.json", web), JSON.stringify({ packages: shipped, components, vendored }, null, 2) + "\n");
console.log(`wrote ${shipped.length} shipped packages, ${components.length} bundled component and ${vendored.length} vendored entries to app/public/third-party-licences.json`);
