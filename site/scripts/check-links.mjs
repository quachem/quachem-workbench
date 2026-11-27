// Checks the built site in the given folder (default dist): every internal link and asset
// reference resolves to a built file, every #fragment names an id on its page, and each page
// has a language, a title, unique ids and an alt attribute on every image. Links to other
// sites are not fetched. Exits 1 and lists each problem when any check fails.
import { readFileSync, readdirSync, statSync, existsSync } from "node:fs";
import { join, relative, dirname, posix } from "node:path";

const root = process.argv[2] ?? "dist";
const pages = [];
const walk = (dir) => {
  for (const name of readdirSync(dir)) {
    const p = join(dir, name);
    if (statSync(p).isDirectory()) walk(p);
    else if (name.endsWith(".html")) pages.push(p);
  }
};
walk(root);

const ids = new Map();
const idsOf = (file) => {
  if (!ids.has(file)) {
    const html = readFileSync(file, "utf8");
    ids.set(file, new Set([...html.matchAll(/\sid="([^"]+)"/g)].map((m) => m[1])));
  }
  return ids.get(file);
};

/** The built file a site path refers to, or null. */
const resolveFile = (sitePath) => {
  const clean = decodeURIComponent(sitePath).replace(/^\/+/, "");
  const base = join(root, clean);
  for (const c of [base, join(base, "index.html"), `${base}.html`]) {
    if (existsSync(c) && statSync(c).isFile()) return c;
  }
  return null;
};

const problems = [];
let links = 0;
for (const file of pages) {
  const html = readFileSync(file, "utf8");
  const rel = relative(root, file).replaceAll("\\", "/");
  const pagePath = "/" + rel.replace(/index\.html$/, "");

  if (!/<html[^>]*\slang="[^"]+"/.test(html)) problems.push(`${rel}: <html> has no lang attribute`);
  if (!/<title>[^<]+<\/title>/.test(html)) problems.push(`${rel}: no <title>`);
  const seen = new Map();
  for (const m of html.matchAll(/\sid="([^"]+)"/g)) seen.set(m[1], (seen.get(m[1]) ?? 0) + 1);
  for (const [id, n] of seen) if (n > 1) problems.push(`${rel}: id "${id}" appears ${n} times`);
  for (const m of html.matchAll(/<img\b[^>]*>/g)) if (!/\salt(=|\s|\/?>)/.test(m[0])) problems.push(`${rel}: <img> without alt: ${m[0].slice(0, 80)}`);

  const refs = [...html.matchAll(/\s(?:href|src)="([^"]*)"/g), ...html.matchAll(/\ssrcset="([^"]*)"/g)].flatMap((m) =>
    m[0].includes("srcset") ? m[1].split(",").map((s) => s.trim().split(/\s+/)[0]) : [m[1]]);
  for (const raw of refs) {
    const ref = raw.replaceAll("&amp;", "&");
    if (!ref || /^(https?:|mailto:|tel:|data:|javascript:)/i.test(ref) || ref.startsWith("//")) continue;
    links++;
    const [pathPart, fragment] = ref.split("#");
    const target = pathPart === "" ? pagePath : pathPart.startsWith("/") ? pathPart : posix.join(posix.dirname(pagePath.endsWith("/") ? pagePath + "x" : pagePath), pathPart);
    const resolved = pathPart === "" ? file : resolveFile(target.split("?")[0]);
    if (!resolved) { problems.push(`${rel}: link to ${ref} does not resolve`); continue; }
    if (fragment && resolved.endsWith(".html") && !idsOf(resolved).has(decodeURIComponent(fragment))) {
      problems.push(`${rel}: link to ${ref} names a missing id`);
    }
  }
}

if (problems.length) {
  console.error(problems.join("\n"));
  console.error(`\n${problems.length} problem(s) in ${pages.length} pages.`);
  process.exit(1);
}
console.log(`Checked ${links} internal links and references in ${pages.length} pages: all resolve.`);
