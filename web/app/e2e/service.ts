// A real workbench service for the browser tests that run against one (playwright.service.config.ts).
//
// The global setup starts `qcw service start --demo` on a new temporary data folder, with the folder
// for new projects inside it, and the global teardown stops it and removes everything the run made:
// the service process (stopped through its own command, and killed by its process ID if that fails),
// the data folder (with retries, because Windows keeps a stopped service's log file open for a
// moment) and the sign-in folder the service keeps under the user's home folder. Playwright runs
// the teardown after a failed run too; the setup cleans up after itself if it fails half way.
import { execFileSync } from "node:child_process";
import { createHash } from "node:crypto";
import { existsSync, mkdirSync, mkdtempSync, readdirSync, readFileSync, realpathSync, rmdirSync, rmSync } from "node:fs";
import { homedir, tmpdir } from "node:os";
import { dirname, join, resolve } from "node:path";
import { fileURLToPath } from "node:url";

export const ROOT = resolve(dirname(fileURLToPath(import.meta.url)), "..", "..", "..");

/** Run `qcw ...` through uv in the repository, against the run's data folder. */
export function qcw(...args: string[]): string {
  return execFileSync("python", ["-m", "uv", "run", "--extra", "app", "qcw", ...args], {
    cwd: ROOT, env: process.env, encoding: "utf8", windowsHide: true });
}

/** The one-time sign-in link that `qcw open` put in its sign-in file, for the page `next`. */
export function signInLink(next: string): string {
  const out = JSON.parse(qcw("open", "--print-url", "--json", "--page", next)) as { url: string };
  const file = decodeURIComponent(out.url.replace(/^file:\/\/\//, ""));
  const link = /https?:\/\/[^"'\s<>]+\/auth\/browser\?[^"'\s<>]+/.exec(readFileSync(file, "utf8"))?.[0];
  if (!link) throw new Error(`no sign-in link in ${file}`);
  return link.replaceAll("&amp;", "&");
}

/** The address of the running service, from the environment the global setup filled in. */
export function serviceUrl(): string {
  const url = process.env.QCW_SERVICE_URL;
  if (!url) throw new Error("no service is running: run this spec with playwright.service.config.ts");
  return url;
}

function sleep(ms: number): void {
  Atomics.wait(new Int32Array(new SharedArrayBuffer(4)), 0, 0, ms);
}

function removeWithRetries(path: string): void {
  for (let attempt = 0; attempt < 30 && existsSync(path); attempt++) {
    try { rmSync(path, { recursive: true, force: true }); } catch { sleep(300); }
  }
}

/** The folder where the service keeps sign-in files for this data folder (service/signin.py). */
function signInFolder(home: string): string {
  const digest = createHash("sha256").update(realpathSync.native(home), "utf8").digest("hex").slice(0, 12);
  return join(homedir(), "qchem-workbench-signin", digest);
}

/** Stop the service, kill it if it will not stop, and delete the run's folders. Safe to call twice. */
export function cleanUp(home: string | undefined): void {
  if (!home || !existsSync(home)) return;
  const signIn = (() => { try { return signInFolder(home); } catch { return null; } })();
  let pid: number | null = null;
  try { pid = (JSON.parse(readFileSync(join(home, "service.json"), "utf8")) as { pid: number }).pid; } catch { /* not running */ }
  try { qcw("service", "stop"); } catch { /* the service may be stopped already */ }
  if (pid !== null) {
    for (let i = 0; i < 20; i++) {
      try { process.kill(pid, 0); sleep(300); } catch { pid = null; break; }
    }
    if (pid !== null) { try { process.kill(pid, "SIGKILL"); } catch { /* gone */ } }
  }
  removeWithRetries(home);
  // The service's sign-in folder holds nothing after a stop; remove it, and only if it is empty.
  if (signIn && existsSync(signIn) && readdirSync(signIn).length === 0) { try { rmdirSync(signIn); } catch { /* in use */ } }
}

/** Playwright's global setup: a fresh data folder, a service with the demonstration target. */
export async function startService(): Promise<void> {
  if (!existsSync(join(ROOT, "web", "app", "dist", "sketcher.html"))) {
    throw new Error("run `npm run build` in web/ first: the service serves web/app/dist");
  }
  const home = mkdtempSync(join(tmpdir(), "qcw-e2e-"));
  process.env.QCW_HOME = home;
  process.env.QCW_E2E_HOME = home;
  try {
    const projects = join(home, "projects");
    mkdirSync(projects);
    const started = JSON.parse(qcw("service", "start", "--demo", "--json")) as { service: { url: string } };
    process.env.QCW_SERVICE_URL = started.service.url;
    // Desktop notifications are off before any job runs, so a test run shows no banners.
    qcw("settings", "set", "--projects-root", projects, "--desktop", "off");
  } catch (error) {
    cleanUp(home);
    throw error;
  }
}

/** Playwright's global teardown. */
export function stopService(): void {
  cleanUp(process.env.QCW_E2E_HOME);
}
