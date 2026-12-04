// The editor's panels use only the interface's theme variables, and every colour pair they draw
// is readable in both themes with every accent (WCAG 2.2: 4.5:1 for text, 3:1 for control borders
// and focus indicators). web/app/src/ui/tokens.test.ts checks the themes; this checks the pairs the
// editor's stylesheet uses.
import { readFileSync } from "node:fs";
import { join } from "node:path";
import { describe, expect, it } from "vitest";
import { ACCENT_NAMES, ACCENTS, contrast, DARK, LIGHT, type Accent, type Theme } from "../../../app/src/ui/tokens";

type Palette = Theme & Accent;
const css = readFileSync(join(process.cwd(), "src/ui/editor.css"), "utf-8");
const camel = (name: string) => name.replace(/-([a-z0-9])/g, (_, c: string) => c.toUpperCase()) as keyof Palette;

const TEXT: [string, string][] = [
  ["text", "surface"], // the editor's panels and the hotkey list
  ["muted", "surface"], // the status line, echoed lines, the mode
  ["error", "surface"], // errors and issues
  ["accent", "surface"], // the prompt
  ["warning", "surface"], // the Draw mode
  ["text", "background"], // the command line's input
];
const GRAPHICS: [string, string][] = [
  ["control", "background"], // the input's border
  ["control", "surface"], // the hotkey list's border
  ["accent", "surface"], // the pressed toolbar button's border
  ["focus", "background"], // the input's focus outline
  ["focus", "surface"], // focus outlines on the panels and the 3D view's focus border
];
const DECORATIVE = ["border"]; // dividers; WCAG does not require contrast for them
const FONTS = ["font-ui", "font-code"];

const PALETTES = (["light", "dark"] as const).flatMap((mode) => ACCENT_NAMES.map((name) =>
  [`${mode} theme with the ${name} accent`, { ...(mode === "light" ? LIGHT : DARK), ...ACCENTS[name][mode] } as Palette] as const));

describe("the editor's stylesheet", () => {
  it("uses only the interface's theme variables, each in a checked pair, as a divider or as a typeface", () => {
    const used = new Set([...css.matchAll(/var\(--([a-z0-9-]+)\)/g)].map((m) => m[1]!));
    const checked = new Set([...TEXT, ...GRAPHICS].flat().concat(DECORATIVE, FONTS));
    expect([...used].filter((name) => !checked.has(name))).toEqual([]);
    expect([...used].filter((name) => !FONTS.includes(name) && !(camel(name) in PALETTES[0]![1]))).toEqual([]);
  });

  it("writes every colour as a theme variable, apart from the shadow behind the hotkey list", () => {
    expect(css.match(/#[0-9a-f]{3,8}\b|hsla?\(/gi)).toBeNull();
    expect(css.match(/rgba?\([^)]*\)/g)).toEqual(["rgb(0 0 0 / 0.25)"]);
    expect(css.match(/:\s*[^;]*\b(black|white)\b/g)).toBeNull();
  });

  it("leaves the atom labels' colours to the service's palette, which draws each label on a chip of the view's background", () => {
    const label = css.slice(css.indexOf(".qcw-atom-label {"), css.indexOf("}", css.indexOf(".qcw-atom-label {")));
    expect(label).not.toMatch(/(^|[\s;{])(color|background)/);
    expect(label).toMatch(/padding:/);
  });

  for (const [name, palette] of PALETTES) {
    it(`gives every text pair 4.5:1 and every border and focus pair 3:1 in the ${name}`, () => {
      const weak = [
        ...TEXT.filter(([f, b]) => contrast(palette[camel(f)], palette[camel(b)]) < 4.5),
        ...GRAPHICS.filter(([f, b]) => contrast(palette[camel(f)], palette[camel(b)]) < 3),
      ];
      expect(weak).toEqual([]);
    });
  }
});
