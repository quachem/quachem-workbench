// After vite build: node scripts/check-bundle.mjs dist
//
// The bundle has two pages with two policies (src/qchem_workbench/api/webapp.py):
// - index.html, the interface, is served with "script-src 'self'; style-src 'self'", so neither
//   it nor any file it loads may contain the mock API or code that creates <style> elements or
//   inserts style rules, and its scripts may not be inline.
// - sketcher.html, the 2D sketcher (Ketcher), is served with a wider policy that allows inline
//   styles ('unsafe-inline') and runs in a sandboxed frame. Ketcher's CSS-in-JS creates <style>
//   elements and inserts rules, so the files that only the sketcher page loads are allowed to;
//   that is the one allowance, recorded in docs/decisions.md. A file that the interface page
//   also loads gets no allowance, and the interface page must not load the sketcher's files at
//   all: the sketcher's code and its WebAssembly load only when the sketcher is opened.
// - editor.html, the 3D editor, is served with the interface's own policy (only frame-ancestors
//   'self' differs, so the interface can frame it), so its files pass the same style checks. It
//   carries three.js and has a budget of its own (--editor-budget, 900,000 bytes by default) for
//   what only it loads; the interface page must not load the editor's files, as it must not load
//   the sketcher's.
//
// The files each page loads are found by following its script, preload and stylesheet links and
// every import in the JavaScript it reaches (static or dynamic, and new URL(..., import.meta.url)
// references such as the WebAssembly file).
import { existsSync, readdirSync, readFileSync, statSync } from "node:fs";
import { dirname, join, resolve } from "node:path";
import { fileURLToPath } from "node:url";
import { distProblems, loadRegistry, manifestProblems } from "../../scripts/bundled.ts";

const args = process.argv.slice(2);
const budgetAt = args.indexOf("--budget");
const editorBudgetAt = args.indexOf("--editor-budget");
const valueAt = new Set([budgetAt + 1, editorBudgetAt + 1].filter((i) => i > 0));
const dist = args.filter((a, i) => !a.startsWith("--") && !valueAt.has(i))[0] ?? "dist";
const assets = join(dist, "assets");
/** The most JavaScript, in bytes, the interface page may load. It was 434 kB before the sketcher
 * was added; the shared React chunk added a few kB; Plan 4c's Tailwind helpers, Radix Tooltip and
 * lucide icons measured 554,751 bytes in all (docs/decisions.md), and the budget kept 20 kB above
 * that. Plan 3's targets screen and login prompts brought it to 587,476 bytes, and the budget is
 * that rounded up to the next 10 kB plus 20 kB. It still fails a build that pulls the sketcher's
 * 21 MB chunk into the interface page. The Radix Popover, which the select and the notification bell
 * use, brought the page to 528,081 bytes, and the budget is again that rounded up plus 20 kB. The cluster-software
 * routes of the shared API client brought it to 550,181 bytes, and the budget is 580,000. The budget counts the JavaScript the page loads before any
 * screen is opened: all screens except the Jobs list are lazy chunks (src/app/router.tsx) that do
 * not count, so a later screen adds to its own chunk (docs/decisions.md, "Interface
 * styles, components and bundle budgets"). Files the page may load later, such as those chunks, still pass every policy check. The 3D editor demo (web/editor) carries three.js and passes
 * its own budget with --budget. */
const MAIN_JS_BUDGET = budgetAt >= 0 ? Number(args[budgetAt + 1]) : 580_000;
/** The most JavaScript, in bytes, that only the 3D editor page (editor.html) may load: the editor
 * and three.js. It is the budget the editor's development demo has had since Plan 5a, which the
 * demo meets with React included; the served page shares React with the interface. */
const EDITOR_JS_BUDGET = editorBudgetAt >= 0 ? Number(args[editorBudgetAt + 1]) : 900_000;

const problems = [];
const read = (path) => readFileSync(path, "utf8");

function linkedFiles(html) {
  // Links are relative (the interface, base "./") or absolute (the editor demo, "/assets/...").
  return [...html.matchAll(/(?:src|href)="(?:\.)?\/(assets\/[^"]+)"/g)].map((m) => m[1].replace(/^assets\//, ""));
}

/** The files a script loads. With `dynamic` false only what it imports statically (and the
 * WebAssembly it names with new URL), which is what the page loads before anything is opened;
 * with `dynamic` true also what it imports with import() and what Vite lists for preloading,
 * which load when a screen or the sketcher is first opened. */
function importsOf(file, dynamic) {
  const text = read(join(assets, file));
  const names = new Set();
  const pattern = dynamic ? /(?:from\s*|import\s*\(?\s*)["'`]\.\/([^"'`]+\.(?:js|css|wasm))["'`]/g
    : /(?:from\s*|import\s*)["'`]\.\/([^"'`]+\.(?:js|css|wasm))["'`]/g;
  for (const m of text.matchAll(pattern)) names.add(m[1]);
  for (const m of text.matchAll(/new URL\(\s*["'`](?:\.\/)?(?:assets\/)?([^"'`/]+\.(?:js|wasm))["'`]/g)) names.add(m[1]);
  // Vite lists a chunk's dependencies in a map of paths such as "assets/x.js".
  if (dynamic) for (const m of text.matchAll(/["'`]assets\/([^"'`/]+\.(?:js|css|wasm))["'`]/g)) names.add(m[1]);
  return [...names].filter((n) => existsSync(join(assets, n)));
}

function reachable(htmlName, dynamic = true) {
  const html = read(join(dist, htmlName));
  const seen = new Set();
  const queue = linkedFiles(html);
  while (queue.length > 0) {
    const file = queue.pop();
    if (seen.has(file) || !existsSync(join(assets, file))) continue;
    seen.add(file);
    if (file.endsWith(".js")) queue.push(...importsOf(file, dynamic));
  }
  return seen;
}

const html = read(join(dist, "index.html"));
if (/<script(?![^>]*\bsrc=)[^>]*>/i.test(html)) problems.push("index.html has an inline <script>");
if (/<style[\s>]/i.test(html) || /\sstyle="/i.test(html)) problems.push("index.html has inline styles");
// The interface page (flag --interface) loads src/boot/appearance-boot.js first, as a classic
// script, so the researcher's theme and accent apply before the first paint (Plan 4c). The charset
// declaration stays the first element of <head>, ahead of the script.
if (process.argv.includes("--interface")) {
  if (!/<head\b[^>]*>\s*<meta\s+charset=/i.test(html)) {
    problems.push("index.html does not declare its charset as the first element of <head>");
  }
  const first = html.match(/<script\b[^>]*>/i)?.[0] ?? "";
  const classic = /\bsrc="\.\/assets\/appearance-boot-[\w-]+\.js"/.test(first) && !/\btype="module"/.test(first);
  const sheet = html.search(/<link[^>]*rel="stylesheet"/i);
  if (!classic || (sheet !== -1 && html.indexOf(first) > sheet)) {
    problems.push("index.html does not load the appearance script first, as a classic script before the stylesheet");
  }
}

// `main` is everything the interface page can ever load, for the policy checks and for telling the
// sketcher's own files apart; `initial` is what it loads before any screen is opened, which the
// budget measures (screens other than the Jobs list are chunks of their own).
const main = reachable("index.html");
const initial = reachable("index.html", false);
const sketcherPage = existsSync(join(dist, "sketcher.html"));
const sketcherHtml = sketcherPage ? read(join(dist, "sketcher.html")) : "";
if (/<script(?![^>]*\bsrc=)[^>]*>/i.test(sketcherHtml)) problems.push("sketcher.html has an inline <script>");
const sketcher = sketcherPage ? reachable("sketcher.html") : new Set();
// What only the sketcher loads.
const sketcherOnly = new Set([...sketcher].filter((f) => !main.has(f)));
const editorPage = existsSync(join(dist, "editor.html"));
const editorHtml = editorPage ? read(join(dist, "editor.html")) : "";
if (/<script(?![^>]*\bsrc=)[^>]*>/i.test(editorHtml)) problems.push("editor.html has an inline <script>");
if (/<style[\s>]/i.test(editorHtml) || /\sstyle="/i.test(editorHtml)) problems.push("editor.html has inline styles");
// What only the editor loads.
const editorOnly = editorPage ? new Set([...reachable("editor.html")].filter((f) => !main.has(f))) : new Set();

// Each page's policy is the header the service sends (webapp.py); a policy in a meta tag would be
// a second one that could disagree with it.
for (const [name, text] of [["index.html", html], ["sketcher.html", sketcherHtml], ["editor.html", editorHtml]]) {
  if (/<meta\b[^>]*http-equiv\s*=\s*["']?content-security-policy/i.test(text)) {
    problems.push(`${name} sets its own Content-Security-Policy in a meta tag; the service's header is the page's only policy`);
  }
}
// Only the interface page imports theme.css: the sketcher page carries neither Tailwind's output nor
// the interface's typefaces (Plan 4c).
for (const file of sketcherOnly) {
  if (!/\.(css|js)$/.test(file)) continue;
  const text = read(join(assets, file));
  if (/tailwindcss v\d/.test(text)) problems.push(`${file}: the sketcher page loads the interface's Tailwind stylesheet`);
  // Ketcher's own stylesheet names Inter in its font stacks (a system font, if installed); what loads
  // a typeface is a font file or an @font-face rule for it.
  if (/InterVariable|JetBrainsMono-|@font-face\s*\{[^}]*font-family:\s*["']?(Inter|JetBrains Mono)\b/.test(text)) {
    problems.push(`${file}: the sketcher page loads the interface's typefaces`);
  }
}

for (const file of readdirSync(assets)) {
  if (main.has(file) && /\.(wasm)$/.test(file)) problems.push(`${file}: the interface page loads WebAssembly`);
  if (!file.endsWith(".js")) continue;
  const text = read(join(assets, file));
  if (text.includes("job-acetaldehyde") || text.includes("submitFromCommandLine")) {
    problems.push(`${file} contains the mock API`);
  }
  if (sketcherOnly.has(file)) continue; // the sketcher page's policy allows run-time styles
  // The service's style-src 'self' also blocks styles that a script adds at run time.
  // React DOM itself contains one createElement("style"), in the code for <style precedence>
  // resources, which this interface never renders; that one occurrence is allowed, and any
  // other is a problem.
  for (const m of text.matchAll(/createElement\(\s*["'`]style["'`]\s*\)/g)) {
    const around = text.slice(Math.max(0, m.index - 400), m.index + 400);
    if (!around.includes("data-precedence")) problems.push(`${file} creates a <style> element`);
  }
  if (/jsxs?\)?\(\s*["'`]style["'`]/.test(text)) problems.push(`${file} renders a <style> element`);
  if (/\.insertRule\s*\(/.test(text)) problems.push(`${file} injects styles with insertRule`);
}

if (sketcherPage) {
  // The sketcher's own entry and its libraries must never be part of the interface page.
  const entry = linkedFiles(sketcherHtml).find((f) => f.endsWith(".js") && !main.has(f));
  if (entry === undefined) problems.push("sketcher.html loads no script of its own");
  for (const file of main) {
    if (/^sketcher[-.]/.test(file) || /indigo/i.test(file)) problems.push(`${file} is the sketcher's file, loaded by the interface page`);
  }
}
if (editorPage) {
  // The editor's own entry and three.js must never be part of the interface page. three.js names
  // its renderer class WebGLRenderer, a string that survives minification.
  const entry = linkedFiles(editorHtml).find((f) => f.endsWith(".js") && !main.has(f));
  if (entry === undefined) problems.push("editor.html loads no script of its own");
  for (const file of main) {
    if (/^editor[-.]/.test(file)) problems.push(`${file} is the editor's file, loaded by the interface page`);
    else if (file.endsWith(".js") && read(join(assets, file)).includes("WebGLRenderer")) {
      problems.push(`${file} carries three.js, which only the editor page may load, and the interface page loads it`);
    }
  }
}
const editorJs = [...editorOnly].filter((f) => f.endsWith(".js")).reduce((n, f) => n + statSync(join(assets, f)).size, 0);
if (editorJs > EDITOR_JS_BUDGET) problems.push(`the editor page loads ${editorJs} bytes of JavaScript of its own, over its budget of ${EDITOR_JS_BUDGET}`);
const mainJs = [...initial].filter((f) => f.endsWith(".js")).reduce((n, f) => n + statSync(join(assets, f)).size, 0);
// A chunk the page loads later is not in the initial total, so no single chunk may be larger than
// the whole budget: a sketcher-sized chunk under any name still fails.
for (const file of main) {
  if (!file.endsWith(".js")) continue;
  const size = statSync(join(assets, file)).size;
  if (size > MAIN_JS_BUDGET) problems.push(`${file} is ${size} bytes, over the budget of ${MAIN_JS_BUDGET} for one chunk the interface page can load`);
}
if (mainJs > MAIN_JS_BUDGET) problems.push(`the interface page loads ${mainJs} bytes of JavaScript, over its budget of ${MAIN_JS_BUDGET}`);

// What ships must also pass the copyleft policy (web/scripts/bundled.ts): every WebAssembly module
// is a reviewed one, no script or style holds copyleft text, and a sketcher page comes with the
// licence manifest that carries the InChI notice.
const webDir = resolve(dirname(fileURLToPath(import.meta.url)), "..", "..");
const registry = loadRegistry(webDir);
problems.push(...distProblems(dist, registry), ...manifestProblems(dist, registry, webDir));

for (const p of problems) console.error(p);
console.log(problems.length === 0
  ? `bundle check passed (interface ${mainJs} bytes of JavaScript; ${editorPage ? `editor page ${editorJs} bytes of its own; ` : ""}${sketcherOnly.size} files only for the sketcher)`
  : `${problems.length} bundle problems`);
process.exit(problems.length === 0 ? 0 : 1);
