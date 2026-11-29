// @vitest-environment node
// The shadcn components are copied into src/components/ui with the shadcn CLI and adapted
// (docs/decisions.md, "Interface styles, components and bundle budgets"). These checks stop a later `shadcn add`
// from bringing back what the adaptation removed, and keep every Radix primitive the interface
// ships free of styles added at run time, which the page policy (style-src 'self') refuses.
import { existsSync, readdirSync, readFileSync } from "node:fs";
import { dirname, join } from "node:path";
import { describe, expect, it } from "vitest";
import { buttonVariants } from "@/components/ui/button";

const ui = join(process.cwd(), "src/components/ui");
const components = readdirSync(ui).filter((f) => f.endsWith(".tsx"));
const source = (f: string) => readFileSync(join(ui, f), "utf8");

/** Packages that create <style> elements or render one (read from their built code, 2026-11-25). */
const INJECTS = ["react-remove-scroll", "react-style-singleton", "@radix-ui/react-select", "@radix-ui/react-scroll-area"];

function manifest(dir: string): { dependencies?: Record<string, string> } {
  return JSON.parse(readFileSync(join(dir, "package.json"), "utf8"));
}

/** The folder npm installed `name` into for a package in `from`, searching up the node_modules folders. */
function installed(name: string, from: string): string {
  for (let dir = from; ; dir = dirname(dir)) {
    const candidate = join(dir, "node_modules", name);
    if (existsSync(join(candidate, "package.json"))) return candidate;
    if (dirname(dir) === dir) throw new Error(`${name} is not installed`);
  }
}

function closure(name: string, from: string, seen = new Set<string>()): Set<string> {
  if (seen.has(name)) return seen;
  seen.add(name);
  const dir = installed(name, from);
  for (const dep of Object.keys(manifest(dir).dependencies ?? {})) closure(dep, dir, seen);
  return seen;
}

describe("the copied shadcn components", () => {
  it("import cn from the workbench's own utils and nothing from the radix-ui bundle or the cn package", () => {
    expect(components.length).toBeGreaterThan(0);
    expect(components.filter((f) => /from "(cn|radix-ui)"/.test(source(f)))).toEqual([]);
  });

  it("use no animation class that needs tw-animate-css, no dark: variant and no half-transparent focus ring", () => {
    const banned = /\b(animate-in|animate-out|fade-in-0|zoom-in-95)\b| dark:|ring-ring\/50/;
    expect(components.filter((f) => banned.test(source(f)))).toEqual([]);
  });
});

describe("the focus outline of the copied components", () => {
  it("is drawn solid: a component that removes the outline (outline-none) sets it back to solid on keyboard focus", () => {
    // In Tailwind 4, outline-none sets the outline style to none through the same variable that
    // focus-visible:outline-2 reads, so the focus outline would never show without outline-solid.
    const broken = components.filter((f) => {
      const text = source(f);
      const drawn = /\b(focus|focus-visible|focus-within):outline-2\b/.exec(text)?.[1];
      return /\boutline-none\b/.test(text) && drawn !== undefined && !text.includes(`${drawn}:outline-solid`);
    });
    expect(broken).toEqual([]);
  });
});

describe("the native select", () => {
  it("draws its chevron at full strength in the muted colour, which reaches 3:1 as a graphic", () => {
    const chevron = /<ChevronDownIcon[^>]*className="([^"]*)"/.exec(source("native-select.tsx"))?.[1] ?? "";
    expect(chevron).toContain("text-muted-foreground");
    expect(chevron).not.toMatch(/\bopacity-/);
  });
});

describe("the Radix primitives the interface ships", () => {
  it("add no styles at run time, directly or through a dependency", () => {
    const app = process.cwd();
    const radix = Object.keys(manifest(app).dependencies ?? {}).filter((d) => d.startsWith("@radix-ui/"));
    expect(radix.sort()).toEqual(["@radix-ui/react-slot", "@radix-ui/react-tooltip"]);
    const reached = radix.flatMap((d) => [...closure(d, app)]);
    expect(reached.filter((d) => INJECTS.includes(d))).toEqual([]);
  });
});

describe("the button base", () => {
  it("gives every button the pointer cursor and a disabled button the not-allowed cursor", () => {
    for (const variant of ["default", "destructive", "outline", "secondary", "ghost", "link"] as const) {
      const classes = buttonVariants({ variant }).split(" ");
      expect([classes.includes("cursor-pointer"), classes.includes("disabled:cursor-not-allowed")]).toEqual([true, true]);
    }
  });

  it("lets the cursor show on a disabled button", () => {
    expect(buttonVariants({}).split(" ")).not.toContain("disabled:pointer-events-none");
  });

  it("shows a pressed state on the primary and secondary variants", () => {
    expect([buttonVariants({ variant: "default" }), buttonVariants({ variant: "outline" })].map((c) => c.includes("active:bg-"))).toEqual([true, true]);
  });
});
