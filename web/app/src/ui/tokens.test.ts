import { describe, expect, it } from "vitest";
import { COLOURS, labelClass, OTHER_ELEMENT } from "../structure/StructureSlot";
import { ACCENT_NAMES, ACCENTS, contrast, CVD, DARK, LIGHT, type Accent, type Theme } from "./tokens";

// WCAG 2.2: 4.5:1 for text (1.4.3); 3:1 for borders of controls, focus indicators and the
// graphics that carry a state (1.4.11). Every pair is checked in both themes with every accent.
type Palette = Theme & Accent;
type Key = keyof Palette;

const SURFACES: Key[] = ["background", "surface", "head", "accentTint"];
const TONES: [Key, Key][] = [["ok", "okBg"], ["busy", "busyBg"], ["idle", "idleBg"], ["warning", "warningBg"],
  ["error", "errorBg"], ["review", "reviewBg"], ["standin", "standinBg"]];

function failures(p: Palette): string[] {
  const text: [Key, Key][] = [
    ...(["text", "text2", "muted"] as Key[]).flatMap((fg) => SURFACES.map((bg) => [fg, bg] as [Key, Key])),
    ["headText", "head"], ["accent", "background"], ["accent", "surface"], ["accent", "accentTint"],
    ["accentOn", "accentSolid"],
    // A tone's text on its own fill (badges, markings), on the surface (notes) and on the
    // selected row's tint (a badge in the selected row).
    ...TONES.flatMap(([fg, bg]) => [[fg, bg], [fg, "surface"], [fg, "background"], [fg, "accentTint"]] as [Key, Key][]),
    // A marking's paragraphs, and the links in them, are in the foreground colour on the tone's fill.
    ...TONES.map(([, bg]) => ["text", bg] as [Key, Key]),
  ];
  const graphics: [Key, Key][] = [
    ...SURFACES.map((bg) => ["control", bg] as [Key, Key]),
    ...SURFACES.map((bg) => ["accent", bg] as [Key, Key]), // the selected row's bar and the current page
    ...SURFACES.map((bg) => ["focus", bg] as [Key, Key]), // focus rings
    ["accentSolid", "surface"], // the edge of a primary button
    ...(["dotOk", "dotBusy", "dotWarning", "dotError"] as Key[]).map((d) => [d, "surface"] as [Key, Key]),
  ];
  const weak = (pairs: [Key, Key][], min: number) => pairs.filter(([a, b]) => contrast(p[a], p[b]) < min)
    .map(([a, b]) => `${a} on ${b}: ${contrast(p[a], p[b]).toFixed(2)}`);
  return [...weak(text, 4.5), ...weak(graphics, 3)];
}

const COMBINATIONS = (["light", "dark"] as const).flatMap((mode) => ACCENT_NAMES.map((accent) => ({
  mode, accent, palette: { ...(mode === "light" ? LIGHT : DARK), ...ACCENTS[accent][mode] } as Palette,
})));

const CVD_COMBINATIONS = (["light", "dark"] as const).flatMap((mode) => ACCENT_NAMES.map((accent) => ({
  mode, accent, palette: { ...(mode === "light" ? LIGHT : DARK), ...ACCENTS[accent][mode], ...CVD[mode] } as Palette,
})));

/** The hue of a colour in degrees (0 red, 120 green, 240 blue). */
function hue(hex: string): number {
  const n = Number.parseInt(hex.slice(1), 16);
  const [r, g, b] = [(n >> 16) & 255, (n >> 8) & 255, n & 255].map((c) => c / 255) as [number, number, number];
  const max = Math.max(r, g, b);
  const d = max - Math.min(r, g, b);
  if (d === 0) return 0;
  const h = max === r ? ((g - b) / d) % 6 : max === g ? (b - r) / d + 2 : (r - g) / d + 4;
  return (h * 60 + 360) % 360;
}

describe("readable contrast", () => {
  it("computes the WCAG ratio of black on white as 21", () => {
    expect(contrast("#000000", "#ffffff")).toBeCloseTo(21, 5);
  });

  it("offers exactly the four accents teal, blue, violet and graphite", () => {
    expect(ACCENT_NAMES).toEqual(["teal", "blue", "violet", "graphite"]);
  });

  it.each(COMBINATIONS)("gives every text pair 4.5:1 and every control and focus pair 3:1 in the $mode theme with the $accent accent",
    ({ palette }) => {
      expect(failures(palette)).toEqual([]);
    });

  it.each(COMBINATIONS)("draws measured IR data at 3:1 on the surface and apart from the predicted curve by lightness in the $mode theme with the $accent accent",
    ({ palette }) => {
      // The predicted curve is the accent; measured peaks and traces are dashed in the measured
      // colour, which also differs in lightness, so the two never differ by hue alone.
      expect(contrast(palette.measured, palette.surface)).toBeGreaterThanOrEqual(3);
      expect(contrast(palette.measured, palette.accent)).toBeGreaterThanOrEqual(1.5);
    });

  it.each(CVD_COMBINATIONS)("keeps every text pair at 4.5:1 and every control and focus pair at 3:1 with colour-blind-safe colours in the $mode theme with the $accent accent",
    ({ palette }) => {
      expect(failures(palette)).toEqual([]);
    });

  it.each(["light", "dark"] as const)("draws every chart series at 3:1 on the surface with colour-blind-safe colours in the %s theme", (mode) => {
    const surface = (mode === "light" ? LIGHT : DARK).surface;
    for (const s of [CVD[mode].series0, CVD[mode].series1, CVD[mode].series2, CVD[mode].series3]) {
      expect(contrast(s, surface), s).toBeGreaterThanOrEqual(3);
    }
  });

  it.each(["light", "dark"] as const)("shows finished jobs in blue, not green, with colour-blind-safe colours in the %s theme", (mode) => {
    for (const c of [CVD[mode].ok, CVD[mode].dotOk]) expect(hue(c), c).toBeGreaterThanOrEqual(190);
    for (const c of [CVD[mode].ok, CVD[mode].dotOk]) expect(hue(c), c).toBeLessThanOrEqual(230);
  });

  it("gives the symbol on every atom of the structure view at least 4.5:1, with the label colours of both themes", () => {
    for (const theme of [LIGHT, DARK]) {
      for (const [element, fill] of [...Object.entries(COLOURS), ["other", OTHER_ELEMENT]] as [string, string][]) {
        const label = labelClass(fill) === "atom-label dark" ? theme.atomLabelDark : theme.atomLabel;
        expect(contrast(label, fill), `${element} ${fill}`).toBeGreaterThanOrEqual(4.5);
      }
    }
  });

  it("uses the dark label on light atoms and the light label on dark ones", () => {
    expect(["H", "F", "S", "P", "C", "N", "O"].map((e) => labelClass(COLOURS[e]!))).toEqual([
      "atom-label dark", "atom-label dark", "atom-label dark", "atom-label dark", "atom-label", "atom-label", "atom-label"]);
  });
});
