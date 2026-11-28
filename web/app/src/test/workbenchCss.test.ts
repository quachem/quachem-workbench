// @vitest-environment node
// workbench.css holds only the workbench's own classes that some screen still uses (Plan 4c): prose,
// figures and the static tables of results. Everything else is a Tailwind utility on the screen or a
// shadcn component, so a rule whose class no screen uses is dead and is removed.
import { readdirSync, readFileSync, statSync } from "node:fs";
import { join } from "node:path";
import { describe, expect, it } from "vitest";

const css = readFileSync(join(process.cwd(), "src/styles/workbench.css"), "utf8").replace(/\/\*[\s\S]*?\*\//g, "");

function sources(dir: string): string[] {
  return readdirSync(dir).flatMap((name) => {
    const path = join(dir, name);
    if (statSync(path).isDirectory()) return sources(path);
    return /\.tsx?$/.test(name) && !/\.test\.tsx?$/.test(name) ? [readFileSync(path, "utf8")] : [];
  });
}

const code = sources(join(process.cwd(), "src")).join("\n");
const classes = [...new Set([...css.matchAll(/\.([a-z][a-z0-9-]*)/g)].map((m) => m[1]!))];

describe("the workbench's own stylesheet", () => {
  it("styles only classes that a screen still uses", () => {
    const used = (name: string) => new RegExp(`["'\` ]${name}["'\` ]|className="${name}"`).test(code);
    expect(classes.filter((name) => !used(name))).toEqual([]);
  });

  it("holds no tone, badge, marking or note rules, which the StatusBadge and Marking components replace", () => {
    expect(classes.filter((name) => /^(tone-|badge$|marking$|note$)/.test(name))).toEqual([]);
  });
});

describe("the base styles' cursors", () => {
  it("gives tabs, summaries, radio and checkbox labels and file buttons the pointer cursor", () => {
    const theme = readFileSync(join(process.cwd(), "src/styles/theme.css"), "utf8");
    for (const s of ['[role="tab"]', "summary", 'label:has(> input[type="radio"])', 'label:has(> input[type="checkbox"])', "::file-selector-button"]) {
      expect(theme).toContain(s);
    }
  });
});
