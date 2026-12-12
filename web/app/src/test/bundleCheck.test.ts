// scripts/check-bundle.mjs against small fixture bundles, so the rules are known to fail when broken.
import { spawnSync } from "node:child_process";
import { mkdirSync, mkdtempSync, readFileSync, rmSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { afterAll, describe, expect, it } from "vitest";
import { loadRegistry, shippedComponents } from "../../../scripts/bundled.ts";

const WEB = join(process.cwd(), "..");
// Every fixture folder is removed when the file is done, also after a failed test.
const made: string[] = [];
function tempDir(): string {
  const dir = mkdtempSync(join(tmpdir(), "qcw-bundle-"));
  made.push(dir);
  return dir;
}
afterAll(() => { for (const dir of made) rmSync(dir, { recursive: true, force: true }); });

const HTML = '<!doctype html><html><head><script type="module" src="./assets/a.js"></script></head><body></body></html>';

function check(js: string): { status: number | null; out: string } {
  const dir = tempDir();
  mkdirSync(join(dir, "assets"));
  writeFileSync(join(dir, "index.html"), HTML);
  writeFileSync(join(dir, "assets", "a.js"), js);
  const r = spawnSync(process.execPath, [join(process.cwd(), "scripts", "check-bundle.mjs"), dir], { encoding: "utf8" });
  return { status: r.status, out: r.stdout + r.stderr };
}

describe("the bundle check", () => {
  it("passes a bundle that adds no styles at run time", () => {
    expect(check('console.log("hello")').status).toBe(0);
  });
  it("fails a bundle that creates a style element with double quotes", () => {
    const r = check('const s=document.createElement("style");document.head.append(s)');
    expect([r.status, r.out]).toEqual([1, expect.stringContaining("a.js creates a <style> element")]);
  });
  it("passes React DOM's own style-resource code, which the interface never reaches", () => {
    const react = 'var a=T({},n,{"data-precedence":n.precedence});r=(e.ownerDocument||e).createElement(`style`);np(r,`style`,a)';
    expect(check(react).status).toBe(0);
  });
  it("fails a bundle that renders a style element from its own components", () => {
    expect(check('(0,Z.jsx)(`style`,{children:"a{color:red}"})').status).toBe(1);
  });
  it("fails a bundle that creates a style element with single quotes", () => {
    expect(check("document.createElement('style')").status).toBe(1);
  });
  it("fails a bundle that injects style rules with insertRule", () => {
    const r = check("sheet.insertRule('a{color:red}',0)");
    expect([r.status, r.out]).toEqual([1, expect.stringContaining("a.js injects styles with insertRule")]);
  });
});

// Two pages: the interface (strict) and the sketcher (its own wider policy).
function bundle(files: Record<string, string>, ...extra: string[]): { status: number | null; out: string } {
  const dir = tempDir();
  mkdirSync(join(dir, "assets"));
  for (const [name, text] of Object.entries(files)) {
    writeFileSync(join(dir, name.endsWith(".html") ? name : join("assets", name)), text);
  }
  if ("sketcher.html" in files) {
    // A sketcher ships with the reviewed WebAssembly (base64 inside base64, as in the real chunk) and
    // the licence manifest; these fixtures are about the style rules, so they carry both.
    const wasm = readFileSync(join(process.cwd(), "..", "node_modules", "indigo-ketcher", "indigo-ketcher-norender-1.49.0.wasm"));
    const worker = Buffer.from(`base64Decode("${wasm.toString("base64")}")`).toString("base64");
    writeFileSync(join(dir, "assets", "sketcher-data.js"), `var w="${worker}";`);
    writeFileSync(join(dir, "assets", "sketcher.js"), `${files["sketcher.js"] ?? ""};import"./sketcher-data.js";`);
    writeFileSync(join(dir, "third-party-licences.json"), JSON.stringify({ packages: [], components: shippedComponents(WEB, loadRegistry(WEB)) }));
  }
  const r = spawnSync(process.execPath, [join(process.cwd(), "scripts", "check-bundle.mjs"), dir, ...extra], { encoding: "utf8" });
  return { status: r.status, out: r.stdout + r.stderr };
}
const page = (script: string, extra = "") =>
  `<!doctype html><html><head><script type="module" src="./assets/${script}"></script>${extra}</head><body></body></html>`;
const preload = (name: string) => `<link rel="modulepreload" href="./assets/${name}">`;
const STYLE = 'const s=document.createElement("style");document.head.append(s);sheet.insertRule("a{}",0)';

describe("the bundle check with the sketcher page", () => {
  const base = { "index.html": page("main.js", preload("client.js")), "sketcher.html": page("sketcher.js", preload("client.js")),
    "main.js": 'import"./client.js";console.log(1)', "client.js": "export const react=1", "sketcher.js": 'import"./client.js";console.log(2)' };

  it("passes a sketcher whose own files create styles at run time, which its policy allows", () => {
    expect(bundle({ ...base, "sketcher.js": `import"./client.js";${STYLE}` }).status).toBe(0);
  });
  it("fails the same code in a file the interface page loads too", () => {
    const r = bundle({ ...base, "client.js": STYLE });
    expect([r.status, r.out]).toEqual([1, expect.stringContaining("client.js creates a <style> element")]);
  });
  it("fails the same code in the interface's own script", () => {
    expect(bundle({ ...base, "main.js": `import"./client.js";${STYLE}` }).status).toBe(1);
  });
  it("fails an interface page that loads the sketcher's script or WebAssembly", () => {
    const r = bundle({ ...base, "main.js": 'import"./sketcher.js";console.log(1)' });
    expect([r.status, r.out]).toEqual([1, expect.stringContaining("sketcher.js is the sketcher's file, loaded by the interface page")]);
    const w = bundle({ ...base, "main.js": 'new URL("./engine.wasm",import.meta.url)', "engine.wasm": "x" });
    expect([w.status, w.out]).toEqual([1, expect.stringContaining("engine.wasm: the interface page loads WebAssembly")]);
  });
  it("fails a page that sets its own policy in a meta tag, so the service's header stays each page's only policy", () => {
    const meta = '<meta http-equiv="Content-Security-Policy" content="font-src *">';
    for (const name of ["index.html", "sketcher.html"] as const) {
      const html = name === "index.html" ? page("main.js", preload("client.js") + meta) : page("sketcher.js", preload("client.js") + meta);
      const r = bundle({ ...base, [name]: html });
      expect([r.status, r.out]).toEqual([1, expect.stringContaining(`${name} sets its own Content-Security-Policy in a meta tag`)]);
    }
  });
  it("fails a sketcher page that loads the interface's Tailwind stylesheet or its typefaces", () => {
    const sketcher = page("sketcher.js", preload("client.js") + '<link rel="stylesheet" href="./assets/sketcher.css">');
    const tailwind = bundle({ ...base, "sketcher.html": sketcher, "sketcher.css": "/*! tailwindcss v4.3.5 | MIT License */a{b:c}" });
    expect([tailwind.status, tailwind.out]).toEqual([1, expect.stringContaining("sketcher.css: the sketcher page loads the interface's Tailwind stylesheet")]);
    const fonts = bundle({ ...base, "sketcher.html": sketcher, "sketcher.css": '@font-face{font-family:"Inter";src:url(./InterVariable-abc.woff2)}' });
    expect([fonts.status, fonts.out]).toEqual([1, expect.stringContaining("sketcher.css: the sketcher page loads the interface's typefaces")]);
    expect(bundle({ ...base, "sketcher.html": sketcher, "sketcher.css": ".ketcher{color:red}" }).status).toBe(0);
  });
  it("passes a sketcher that loads the reviewed WebAssembly and a worker that only it uses", () => {
    expect(bundle({ ...base, "sketcher.js": 'import"./client.js";import("./worker.js")', "worker.js": STYLE }).status).toBe(0);
  });
  it("fails a sketcher that ships a WebAssembly module nobody reviewed", () => {
    const r = bundle({ ...base, "sketcher.js": 'import"./client.js";new URL("./engine.wasm",import.meta.url)', "engine.wasm": "x" });
    expect([r.status, r.out]).toEqual([1, expect.stringContaining("assets/engine.wasm: an unknown WebAssembly module")]);
  });
  it("fails an interface page that is over its JavaScript budget of 580000 bytes", () => {
    const r = bundle({ ...base, "main.js": `import"./client.js";//${"x".repeat(580_001)}` });
    expect([r.status, r.out]).toEqual([1, expect.stringContaining("over its budget of 580000")]);
  });
  it("fails an interface page that loads a chunk the size of the sketcher's, whatever the chunk is called", () => {
    // The sketcher's chunk measured 21,041,310 bytes (vite build, 2026-11-26). Under another name
    // only the budget catches it.
    const r = bundle({ ...base, "main.js": 'import"./client.js";import("./chunk-x.js")', "chunk-x.js": "x".repeat(21_041_310) });
    expect([r.status, r.out]).toEqual([1, expect.stringMatching(/chunk-x\.js is \d+ bytes, over the budget of 580000 for one chunk/)]);
  });
  it("does not count a chunk that loads only when a screen opens in the budget of the initial JavaScript", () => {
    const lazy = `//${"x".repeat(300_000)}`;
    const r = bundle({ ...base, "main.js": 'import"./client.js";import("./Screen-a.js");import("./Screen-b.js")',
      "Screen-a.js": lazy, "Screen-b.js": lazy, "Screen-c.js": lazy });
    expect(r.status).toBe(0);
  });
  it("counts the same chunks in the budget when the page imports them statically", () => {
    const part = `//${"x".repeat(300_000)}`;
    const r = bundle({ ...base, "main.js": 'import"./client.js";import"./a.js";import"./b.js";import"./c.js"',
      "a.js": part, "b.js": part, "c.js": part });
    expect([r.status, r.out]).toEqual([1, expect.stringContaining("over its budget of 580000")]);
  });
  it("still checks a lazy chunk for styles added at run time", () => {
    const r = bundle({ ...base, "main.js": 'import"./client.js";import("./Screen-a.js")', "Screen-a.js": STYLE });
    expect([r.status, r.out]).toEqual([1, expect.stringContaining("Screen-a.js creates a <style> element")]);
  });
  it("fails the mock API in a sketcher-only file too", () => {
    expect(bundle({ ...base, "sketcher.js": 'import"./client.js";"job-acetaldehyde"' }).status).toBe(1);
  });
});

describe("the bundle check with the 3D editor page", () => {
  const base = { "index.html": page("main.js", preload("client.js")), "editor.html": page("editor.js", preload("client.js")),
    "main.js": 'import"./client.js";console.log(1)', "client.js": "export const react=1",
    "editor.js": 'import"./client.js";import"./three.js";console.log(3)', "three.js": "class WebGLRenderer{}" };

  it("passes an editor page that loads three.js and its own script, which the interface page does not load", () => {
    const r = bundle(base);
    expect([r.status, r.out]).toEqual([0, expect.stringContaining("editor page 74 bytes of its own")]);
  });
  it("fails a build whose interface page loads a file that only the editor page should load", () => {
    const entry = bundle({ ...base, "main.js": 'import"./client.js";import("./editor.js")' });
    expect([entry.status, entry.out]).toEqual([1, expect.stringContaining("editor.js is the editor's file, loaded by the interface page")]);
    const three = bundle({ ...base, "main.js": 'import"./client.js";import("./three.js")' });
    expect([three.status, three.out]).toEqual([1, expect.stringContaining("three.js carries three.js, which only the editor page may load")]);
  });
  it("fails an editor page over its budget of 900000 bytes, and applies the budget it is given", () => {
    const big = { ...base, "three.js": `class WebGLRenderer{}//${"x".repeat(900_000)}` };
    const r = bundle(big);
    expect([r.status, r.out]).toEqual([1, expect.stringMatching(/the editor page loads \d+ bytes of JavaScript of its own, over its budget of 900000/)]);
    expect(bundle(big, "--editor-budget", "1000000").status).toBe(0);
  });
  it("fails the same run-time styles in the editor page's own files as in the interface's", () => {
    const r = bundle({ ...base, "editor.js": `import"./client.js";${STYLE}` });
    expect([r.status, r.out]).toEqual([1, expect.stringContaining("editor.js creates a <style> element")]);
  });
  it("fails an editor page with an inline script or a policy in a meta tag", () => {
    const inline = bundle({ ...base, "editor.html": page("editor.js", "<script>1</script>") });
    expect([inline.status, inline.out]).toEqual([1, expect.stringContaining("editor.html has an inline <script>")]);
    const meta = bundle({ ...base, "editor.html": page("editor.js", '<meta http-equiv="Content-Security-Policy" content="x">') });
    expect([meta.status, meta.out]).toEqual([1, expect.stringContaining("editor.html sets its own Content-Security-Policy in a meta tag")]);
  });
});

describe("the bundle check for the editor demo", () => {
  const absolute = '<!doctype html><html><head><script type="module" src="/assets/a.js"></script></head><body></body></html>';
  function run(js: string, ...extra: string[]) {
    const dir = tempDir();
    mkdirSync(join(dir, "assets"));
    writeFileSync(join(dir, "index.html"), absolute);
    writeFileSync(join(dir, "assets", "a.js"), js);
    const r = spawnSync(process.execPath, [join(process.cwd(), "scripts", "check-bundle.mjs"), dir, ...extra], { encoding: "utf8" });
    return { status: r.status, out: r.stdout + r.stderr };
  }
  it("follows absolute /assets/ links, so the editor's script is checked and not skipped", () => {
    const r = run('document.createElement("style")');
    expect([r.status, r.out]).toEqual([1, expect.stringContaining("a.js creates a <style> element")]);
  });
  it("applies the budget it is given, and the default one without it", () => {
    const big = `//${"x".repeat(610_001)}`;
    expect(run(big).status).toBe(1);
    expect(run(big, "--budget", "900000").status).toBe(0);
    const r = run(big, "--budget", "500000");
    expect([r.status, r.out]).toEqual([1, expect.stringContaining("over its budget of 500000")]);
  });
});

function checkInterface(html: string): { status: number | null; out: string } {
  const dir = tempDir();
  mkdirSync(join(dir, "assets"));
  writeFileSync(join(dir, "index.html"), html);
  writeFileSync(join(dir, "assets", "a.js"), 'console.log("a")');
  writeFileSync(join(dir, "assets", "appearance-boot-Ab12.js"), "(function(){})()");
  const r = spawnSync(process.execPath, [join(process.cwd(), "scripts", "check-bundle.mjs"), dir, "--interface"], { encoding: "utf8" });
  return { status: r.status, out: r.stdout + r.stderr };
}

describe("the interface page's start-up script", () => {
  const BOOT = '<script src="./assets/appearance-boot-Ab12.js"></script>';
  const MODULE = '<script type="module" crossorigin src="./assets/a.js"></script>';
  it("passes a page that declares its charset first and loads the appearance script next, as a classic script", () => {
    expect(checkInterface(`<!doctype html><html><head><meta charset="utf-8" />${BOOT}${MODULE}</head><body></body></html>`).status).toBe(0);
  });
  it("fails a page without it, so the first paint would ignore the researcher's theme", () => {
    const r = checkInterface(`<!doctype html><html><head><meta charset="utf-8" />${MODULE}</head><body></body></html>`);
    expect([r.status, r.out]).toEqual([1, expect.stringContaining("does not load the appearance script first")]);
  });
  it("fails a page that puts the appearance script before the charset declaration", () => {
    const r = checkInterface(`<!doctype html><html><head>${BOOT}<meta charset="utf-8" />${MODULE}</head><body></body></html>`);
    expect([r.status, r.out]).toEqual([1, expect.stringContaining("does not declare its charset as the first element of <head>")]);
  });
  it("fails a page whose appearance script comes after the stylesheet", () => {
    const r = checkInterface(`<!doctype html><html><head><meta charset="utf-8" /><link rel="stylesheet" href="./assets/a.css">${BOOT}${MODULE}</head><body></body></html>`);
    expect([r.status, r.out]).toEqual([1, expect.stringContaining("does not load the appearance script first")]);
  });
});
