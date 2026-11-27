// A workbench service and the editor's development server for the browser test and the demo.
// The service runs on a data folder of its own (QCW_HOME), so the test never touches the
// researcher's projects or settings.
import { execFileSync, spawn, type ChildProcess } from "node:child_process";
import { existsSync, mkdtempSync, readFileSync, rmSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { fileURLToPath } from "node:url";

export const REPO = fileURLToPath(new URL("../../../", import.meta.url));
export const DEV_PORT = 5174;
export const DEV_ORIGIN = `http://localhost:${DEV_PORT}`;

/** Runs a qcw command from the repository's environment and returns its standard output. */
export function qcw(home: string, ...args: string[]): string {
  return execFileSync("python", ["-m", "uv", "run", "--extra", "app", "qcw", ...args], {
    cwd: REPO,
    env: { ...process.env, QCW_HOME: home },
    encoding: "utf-8",
  });
}

async function waitFor(check: () => Promise<boolean> | boolean, what: string, ms = 60_000) {
  const until = Date.now() + ms;
  while (Date.now() < until) {
    if (await check()) return;
    await new Promise((r) => setTimeout(r, 250));
  }
  throw new Error(`timed out waiting for ${what}`);
}

export interface Running {
  readonly home: string;
  readonly serviceUrl: string;
  /** Stops the service and the development server and deletes the data folder and the
   * service's sign-in folder for it, so a run leaves nothing behind. */
  stop(): Promise<void>;
}

/** The folder where the service writes sign-in pages for a data folder, as Python computes it
 * (service/signin.py, default_signin_folder). */
function signInFolder(home: string): string {
  return execFileSync("python", ["-m", "uv", "run", "--extra", "app", "python", "-c",
    "import sys; from pathlib import Path; from qchem_workbench.service.signin import default_signin_folder; print(default_signin_folder(Path(sys.argv[1])))", home],
    { cwd: REPO, encoding: "utf-8" }).trim();
}

function exited(child: ChildProcess, ms: number): Promise<boolean> {
  if (child.exitCode !== null || child.signalCode !== null) return Promise.resolve(true);
  return new Promise((resolve) => {
    const timer = setTimeout(() => resolve(false), ms);
    child.once("exit", () => {
      clearTimeout(timer);
      resolve(true);
    });
  });
}

/** Ends a process and its children: uv starts the service as a child of its own. */
function killTree(child: ChildProcess): void {
  if (child.pid === undefined || child.exitCode !== null) return;
  if (process.platform === "win32") {
    try {
      execFileSync("taskkill", ["/pid", String(child.pid), "/T", "/F"], { stdio: "ignore" });
    } catch {
      // It ended between the check and the kill.
    }
  } else child.kill("SIGKILL");
}

/** Starts the service on a new data folder, then Vite with its proxy pointed at the service. */
export async function startServiceAndDevServer(): Promise<Running> {
  const home = mkdtempSync(join(tmpdir(), "qcw-editor-e2e-"));
  const service: ChildProcess = spawn("python", ["-m", "uv", "run", "--extra", "app", "python", "-m", "qchem_workbench.service", "run", "--home", home], { cwd: REPO, stdio: "ignore" });
  let vite: ChildProcess | null = null;
  let stopped = false;

  const stop = async () => {
    if (stopped) return;
    stopped = true;
    try {
      qcw(home, "service", "stop");
    } catch {
      // Not answering: it is ended below.
    }
    if (!(await exited(service, 30_000))) killTree(service);
    await exited(service, 10_000);
    if (vite) {
      vite.kill();
      if (!(await exited(vite, 10_000))) killTree(vite);
    }
    const folders = [home];
    try {
      folders.push(signInFolder(home));
    } catch {
      // Without Python the sign-in folder cannot be named; it holds no file once codes are used.
    }
    for (const folder of folders) rmSync(folder, { recursive: true, force: true, maxRetries: 10, retryDelay: 200 });
  };

  try {
    const serviceFile = join(home, "service.json");
    await waitFor(() => existsSync(serviceFile), "the workbench service");
    const serviceUrl = JSON.parse(readFileSync(serviceFile, "utf-8")).url as string;
    await waitFor(async () => (await fetch(`${serviceUrl}/api/v1/health`).catch(() => null))?.ok === true, "the service's health check");
    // Vite's own script, run by this Node, so the server is one process that kill() ends.
    vite = spawn(process.execPath, [join(REPO, "web", "node_modules", "vite", "bin", "vite.js"), "--port", String(DEV_PORT), "--strictPort"], {
      cwd: fileURLToPath(new URL("../", import.meta.url)),
      env: { ...process.env, QCW_SERVICE_URL: serviceUrl },
      stdio: "ignore",
    });
    await waitFor(async () => (await fetch(DEV_ORIGIN).catch(() => null))?.ok === true, "the development server");
    return { home, serviceUrl, stop };
  } catch (error) {
    await stop();
    throw error;
  }
}

/**
 * A fresh one-time sign-in code. `qcw open --print-url` makes the service write its private
 * sign-in file and prints that file's URL; the code is read from the file, so it never appears
 * on a command line. It is valid once, for 60 seconds.
 */
export function signInCode(home: string): string {
  const { url } = JSON.parse(qcw(home, "open", "--print-url", "--json")) as { url: string };
  const page = readFileSync(fileURLToPath(url), "utf-8");
  const code = /code=([^&"]+)/.exec(page)?.[1];
  if (!code) throw new Error("the sign-in file holds no code");
  return decodeURIComponent(code);
}

/** The development server's sign-in address: the proxy passes it to the service, which sets the
 * session cookie and stores the session key for this origin, then loads the demo. */
export const signInUrl = (code: string) => `${DEV_ORIGIN}/auth/browser?code=${encodeURIComponent(code)}&next=/`;
