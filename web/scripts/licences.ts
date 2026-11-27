// The licence policy for npm packages, applied to every package in web/package-lock.json,
// including transitive ones. npm records each package's declared licence in the lockfile.
// Shipped packages (those not marked "dev") must have a permissive licence; development tools
// may also be MPL-2.0, which places no obligation on unmodified use. GPL, AGPL, LGPL and any
// licence not listed fail, unless licence-exceptions.json records a reviewed exception.
// OFL-1.1 (the SIL Open Font License) is the licence of the Inter and JetBrains Mono typefaces
// (docs/decisions.md, "Interface design pass (Plan 4c)"); it allows fonts to be bundled with
// software when the licence text goes with them.

export const SHIPPED_ALLOWED: ReadonlySet<string> = new Set([
  "MIT", "ISC", "BSD-2-Clause", "BSD-3-Clause", "Apache-2.0", "0BSD", "CC0-1.0", "Zlib", "BlueOak-1.0.0", "OFL-1.1",
]);
export const DEV_ALLOWED: ReadonlySet<string> = new Set([...SHIPPED_ALLOWED, "MPL-2.0", "CC-BY-4.0", "Python-2.0"]);

export interface LockPackage {
  readonly version?: string;
  readonly license?: string;
  readonly dev?: boolean;
  readonly link?: boolean;
}

export interface Lockfile {
  readonly lockfileVersion: number;
  readonly packages: Readonly<Record<string, LockPackage>>;
}

export interface Finding {
  readonly name: string;
  readonly version: string;
  readonly licence: string;
  readonly shipped: boolean;
  readonly ok: boolean;
  readonly reason?: string;
}

/** True when an SPDX expression is satisfied by the allowed identifiers. */
export function satisfies(expression: string, allowed: ReadonlySet<string>): boolean {
  const text = expression.trim().replace(/^\((.*)\)$/, "$1");
  if (/\bWITH\b/.test(text)) return false;
  return text
    .split(/\s+OR\s+/)
    .some((branch) => branch.replace(/[()]/g, "").split(/\s+AND\s+/).every((id) => allowed.has(id.trim())));
}

export function checkLockfile(lock: Lockfile, exceptions: Readonly<Record<string, string>> = {}): Finding[] {
  if (lock.lockfileVersion < 2) throw new Error("the lockfile must be version 2 or later, which records licences");
  const findings: Finding[] = [];
  for (const [path, entry] of Object.entries(lock.packages)) {
    // The root and the workspace folders are this project, and links point at them.
    if (!path.includes("node_modules/") || entry.link) continue;
    const name = path.slice(path.lastIndexOf("node_modules/") + "node_modules/".length);
    const version = entry.version ?? "?";
    const licence = entry.license ?? "UNKNOWN";
    const shipped = entry.dev !== true;
    const exception = exceptions[`${name}@${version}`];
    const ok = exception !== undefined || satisfies(licence, shipped ? SHIPPED_ALLOWED : DEV_ALLOWED);
    findings.push({ name, version, licence, shipped, ok, reason: exception });
  }
  return findings.sort((a, b) => a.name.localeCompare(b.name));
}

/** The shipped packages, one entry for each name and version. The lockfile lists a package once
 * for every folder it is installed in, and the manifest lists what ships, not where it sits. */
export function distinctShipped(findings: readonly Finding[]): Finding[] {
  const seen = new Set<string>();
  return findings.filter((f) => {
    const key = `${f.name}@${f.version}`;
    if (!f.shipped || seen.has(key)) return false;
    seen.add(key);
    return true;
  });
}
