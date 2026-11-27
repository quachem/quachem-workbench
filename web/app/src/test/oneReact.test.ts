// @vitest-environment node
// Ketcher's packages list React 18 among their peers. Without the workspace override npm gives
// them their own copy, two Reacts run on the sketcher page, and hooks fail. These tests keep the
// override and the lockfile at one copy of React and React DOM.
import { existsSync, readdirSync, readFileSync } from "node:fs";
import { join } from "node:path";
import { describe, expect, it } from "vitest";

const WEB = join(process.cwd(), "..");
const app = JSON.parse(readFileSync(join(process.cwd(), "package.json"), "utf8")) as { dependencies: Record<string, string> };
const web = JSON.parse(readFileSync(join(WEB, "package.json"), "utf8")) as { overrides?: Record<string, string> };
const lock = JSON.parse(readFileSync(join(WEB, "package-lock.json"), "utf8")) as { packages: Record<string, { version?: string }> };

describe("one copy of React", () => {
  it("is pinned for every package by the workspace override, at the version the interface uses", () => {
    expect(web.overrides).toEqual({ react: app.dependencies.react, "react-dom": app.dependencies["react-dom"] });
    expect(app.dependencies.react).toBe("19.3.1");
  });

  it("appears once in the lockfile, at that version", () => {
    const copies = Object.entries(lock.packages).filter(([path]) => /(^|\/)node_modules\/(react|react-dom)$/.test(path));
    expect(copies.map(([path, p]) => `${path} ${p.version}`).sort()).toEqual([
      "node_modules/react 19.3.1", "node_modules/react-dom 19.3.1"]);
  });

  it("is installed once: no package carries a copy of its own", () => {
    const nested: string[] = [];
    const walk = (dir: string, depth: number) => {
      if (!existsSync(dir) || depth > 3) return;
      for (const name of readdirSync(dir)) {
        const sub = join(dir, name, "node_modules");
        if (existsSync(join(sub, "react", "package.json")) || existsSync(join(sub, "react-dom", "package.json"))) nested.push(join(dir, name));
        if (name.startsWith("@")) walk(join(dir, name), depth + 1);
      }
    };
    walk(join(WEB, "node_modules"), 0);
    expect(nested).toEqual([]);
  });
});
