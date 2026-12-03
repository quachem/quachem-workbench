// The workbench's own colours, taken from the Quachem brand (the Quacken logo's teal #0C7781 and
// coral #F97760, and the landing page's teal-tinted neutrals and ink-teal darks; adopted
// 2026-12-02, docs/decisions.md, "Interface styles, components and bundle budgets"). There is a
// light and a dark theme, each with four accent colours the researcher chooses in Settings; teal is
// the brand and the default. tokens.test.ts checks every text, control and focus pair of each theme
// with each accent against WCAG 2.2, so readable contrast is a tested property.

export interface Theme {
  background: string; // the page
  surface: string; // header, side navigation, panels and tables
  border: string; // dividers between panels (decorative)
  control: string; // borders of inputs, outline buttons and checkboxes: 3:1 on every surface
  head: string; // table header rows and quiet fills
  headText: string; // table header text and legends
  rowLine: string; // lines between table rows (decorative)
  text: string;
  text2: string; // table cells and navigation
  muted: string; // hints and times
  okBg: string; ok: string; // finished
  busyBg: string; busy: string; // running, submitted, connecting
  idleBg: string; idle: string; // queued, cancelled
  warningBg: string; warning: string; // last known state, provisional defaults, cautions
  errorBg: string; error: string; // failed, not a minimum, errors
  reviewBg: string; review: string; // waiting for approval
  standinBg: string; standin: string; // the stand-in data label
  dotOk: string; dotBusy: string; dotWarning: string; dotError: string; // connection icons, header edge
  // Measured IR peaks and traces, drawn dashed: 3:1 on the surface and at least 1.5:1 from every
  // accent, so measured and predicted (the accent) differ in lightness as well as dash.
  measured: string;
  atomLabel: string; // the symbol on an atom of the structure view, light, for the darker atoms
  atomLabelDark: string; // the same, dark, for the lighter atoms
}

export interface Accent {
  accent: string; // links, the current page in the navigation, the selected row, focus rings
  accentTint: string; // the fill behind the current page and the selected row
  accentSolid: string; // primary buttons
  accentOn: string; // text on accentSolid
  focus: string; // the focus ring: the brand's coral with the teal accent, the accent itself with the others
}

export const ACCENT_NAMES = ["teal", "blue", "violet", "graphite"] as const;
export type AccentName = (typeof ACCENT_NAMES)[number];

export const LIGHT: Theme = {
  background: "#eef2f2", surface: "#ffffff", border: "#d5dfdf", control: "#71878a", head: "#f3f6f6",
  headText: "#42585a", rowLine: "#e5ecec", text: "#0a1a1c", text2: "#263b3d", muted: "#52686a",
  okBg: "#dcf5e4", ok: "#166534", busyBg: "#dde9fb", busy: "#1e40af", idleBg: "#e7eeee", idle: "#2f4446",
  warningBg: "#fcf0cc", warning: "#8a3d0b", errorBg: "#fde3df", error: "#a32a17",
  reviewBg: "#ece8fb", review: "#5b21b6", standinBg: "#fcf0cc", standin: "#73340c",
  dotOk: "#16a34a", dotBusy: "#2563eb", dotWarning: "#d97706", dotError: "#dc2626",
  measured: "#7a8f91",
  atomLabel: "#ffffff", atomLabelDark: "#0a1a1c",
};

export const DARK: Theme = {
  background: "#0a1517", surface: "#0f1f22", border: "#203538", control: "#648286", head: "#13282b",
  headText: "#a2b5b6", rowLine: "#182d30", text: "#e8f0f0", text2: "#c3d2d3", muted: "#93a9aa",
  okBg: "#0f2a1f", ok: "#4ade80", busyBg: "#102339", busy: "#6fb0fb", idleBg: "#182b2e", idle: "#cbd9da",
  warningBg: "#30260c", warning: "#fbbf24", errorBg: "#3a1814", error: "#ff8f7f",
  reviewBg: "#241c3d", review: "#c4b5fd", standinBg: "#30260c", standin: "#fcd34d",
  dotOk: "#4ade80", dotBusy: "#60a5fa", dotWarning: "#fbbf24", dotError: "#f87171",
  measured: "#6a8588",
  atomLabel: "#ffffff", atomLabelDark: "#0a1a1c",
};

function accent(fg: string, tint: string, solid: string, onSolid: string, focus = fg): Accent {
  return { accent: fg, accentTint: tint, accentSolid: solid, accentOn: onSolid, focus };
}

/** Teal is the brand: the logo's teal #0C7781 fills primary buttons, and the logo's coral draws the
 *  focus ring, a shade darker in the light theme so that it keeps 3:1 on every surface. */
export const ACCENTS: Record<AccentName, { light: Accent; dark: Accent }> = {
  teal: { light: accent("#0a6c75", "#e2f0f0", "#0c7781", "#ffffff", "#d4553c"),
    dark: accent("#82d5db", "#113539", "#5cc3ca", "#061416", "#f97760") },
  blue: { light: accent("#1d4ed8", "#e8f0fc", "#1d4ed8", "#ffffff"), dark: accent("#7cb4fb", "#13263f", "#7cb4fb", "#0a1517") },
  violet: { light: accent("#6d28d9", "#f1edfc", "#6d28d9", "#ffffff"), dark: accent("#b4a0fb", "#221c3f", "#b4a0fb", "#0a1517") },
  graphite: { light: accent("#263b3d", "#e7eeee", "#1b2c2e", "#ffffff"), dark: accent("#e8f0f0", "#1a2e31", "#e8f0f0", "#0a1517") },
};

/**
 * The colour-blind-safe colours (Settings, Colour vision). Finished turns blue and running turns
 * violet, so no state depends on telling red from green, and waiting for approval turns magenta to
 * stay apart from running. The chart series use the Okabe–Ito palette (Okabe and Ito, "Color
 * Universal Design", 2008), which stays distinct with every common form of colour blindness, and
 * keep their dash patterns.
 */
export interface Vision {
  okBg: string; ok: string; busyBg: string; busy: string; reviewBg: string; review: string;
  dotOk: string; dotBusy: string;
  series0: string; series1: string; series2: string; series3: string;
}

export const CVD: { light: Vision; dark: Vision } = {
  light: { okBg: "#e0ecf8", ok: "#0b4f8a", busyBg: "#f3e8ff", busy: "#6b21a8", reviewBg: "#fce7f3", review: "#9d174d",
    dotOk: "#0072b2", dotBusy: "#7c3aed", series0: "#0072b2", series1: "#d55e00", series2: "#007a5a", series3: "#882255" },
  dark: { okBg: "#0f2238", ok: "#7cc4ff", busyBg: "#251a3f", busy: "#c4b5fd", reviewBg: "#3b1530", review: "#f9a8d4",
    dotOk: "#56b4e9", dotBusy: "#a78bfa", series0: "#56b4e9", series1: "#e69f00", series2: "#2bb58c", series3: "#cc79a7" },
};

/** Inter and JetBrains Mono ship with the bundle (docs/decisions.md); the system faces follow. */
export const FONT_UI = '"Inter", ui-sans-serif, system-ui, "Segoe UI", Roboto, "Helvetica Neue", Arial, sans-serif';
export const FONT_CODE = '"JetBrains Mono", ui-monospace, "Cascadia Mono", Consolas, "Liberation Mono", monospace';

function vars(values: object): string {
  return Object.entries(values).map(([k, v]) => `--${k.replace(/[A-Z]/g, (c) => `-${c.toLowerCase()}`)}: ${v};`).join(" ");
}

/**
 * The CSS custom properties of both themes and every accent. The start-up script puts exactly one
 * of .light and .dark and one .accent-* class on <html>; a page without it (the editor's demo)
 * follows the system setting with the teal accent.
 */
export function themeCss(): string {
  const fonts = `--font-ui: ${FONT_UI}; --font-code: ${FONT_CODE};`;
  return [
    `:root { ${fonts} ${vars(LIGHT)} ${vars(ACCENTS.teal.light)} color-scheme: light; }`,
    `@media (prefers-color-scheme: dark) { :root:not(.light) { ${vars(DARK)} ${vars(ACCENTS.teal.dark)} color-scheme: dark; } }`,
    `:root.dark { ${vars(DARK)} ${vars(ACCENTS.teal.dark)} color-scheme: dark; }`,
    ...ACCENT_NAMES.flatMap((name) => [
      `:root.light.accent-${name} { ${vars(ACCENTS[name].light)} }`,
      `:root.dark.accent-${name} { ${vars(ACCENTS[name].dark)} }`,
    ]),
    `:root.light.cvd { ${vars(CVD.light)} }`,
    `:root.dark.cvd { ${vars(CVD.dark)} }`,
  ].join("\n") + "\n";
}

function channel(c: number): number {
  const s = c / 255;
  return s <= 0.04045 ? s / 12.92 : ((s + 0.055) / 1.055) ** 2.4;
}

function luminance(hex: string): number {
  const n = Number.parseInt(hex.slice(1), 16);
  return 0.2126 * channel((n >> 16) & 255) + 0.7152 * channel((n >> 8) & 255) + 0.0722 * channel(n & 255);
}

/** The WCAG 2.2 contrast ratio of two colours. */
export function contrast(a: string, b: string): number {
  const [hi, lo] = [luminance(a), luminance(b)].sort((x, y) => y - x) as [number, number];
  return (hi + 0.05) / (lo + 0.05);
}
