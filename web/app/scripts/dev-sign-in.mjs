// Sign the development server's own origin in to a running service, for `VITE_QCW_API=real
// npm run dev`. The session key is per origin, so the dev server (http://127.0.0.1:5173) needs
// its own sign-in: this script asks the service for a sign-in file with the command line's
// token, reads the one-time link out of it, and prints the same link on the dev server's
// address, whose proxy passes /auth and /static to the service.
//   node scripts/dev-sign-in.mjs [service URL]   (QCW_HOME names the data folder, if not default)
import { readFileSync } from "node:fs";
import { homedir, platform } from "node:os";
import { join } from "node:path";

const service = process.argv[2] ?? process.env.QCW_SERVICE_URL ?? "http://127.0.0.1:8765";
const home = process.env.QCW_HOME ?? (platform() === "win32"
  ? join(process.env.LOCALAPPDATA ?? join(homedir(), "AppData", "Local"), "qchem-workbench")
  : platform() === "darwin" ? join(homedir(), "Library", "Application Support", "qchem-workbench")
    : join(homedir(), ".local", "share", "qchem-workbench"));
const token = readFileSync(join(home, "token"), "utf8").trim();
const response = await fetch(`${service}/api/v1/auth/browser-code?next=/`, {
  method: "POST", headers: { Authorization: `Bearer ${token}` } });
if (!response.ok) {
  console.error(`the service answered ${response.status}: ${await response.text()}`);
  process.exit(1);
}
const { path } = await response.json();
const link = /https?:\/\/[^"'\s<>]+\/auth\/browser\?[^"'\s<>]+/.exec(readFileSync(path, "utf8"))?.[0];
if (!link) {
  console.error(`no sign-in link found in ${path}`);
  process.exit(1);
}
const url = new URL(link.replaceAll("&amp;", "&"));
console.log(`Open within 60 seconds: http://127.0.0.1:5173${url.pathname}${url.search}`);
