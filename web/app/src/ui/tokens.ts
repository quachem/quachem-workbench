// The workbench's own colours: the "Instrument" look (chosen 2026-11-25), in a light and a dark
// theme, each with four accent colours the researcher chooses in Settings. tokens.test.ts checks
// every text, control and focus pair of each theme with each accent against WCAG 2.2, so
// readable contrast is a tested property (docs/decisions.md, "Interface styles, components and
// bundle budgets").

export interface Theme {
  background: string; // the page
  surface: string; // header, side navigation, panels and tables
  border: string; // dividers between panels (decorative)
  control: string; // borders of inputs, checkboxes and radios: 3:1 on every surface and on the field fill
  field: string; // the recessed fill of inputs, selects, textareas, checkboxes and segmented tracks
  button: string; // the soft fill of secondary buttons, which their text label identifies
  buttonHover: string; // the same, under the pointer and pressed
  head: string; // table header rows and quiet fills
  headText: string; // table header text and legends
  rowLine: string; // lines between table rows (decorative)
  text: string;
  text2: string; // table cells and navigation
  muted: string; // hints and times
  okBg: string; ok: string; // finished: blue, so no state depends on telling red from green
  busyBg: string; busy: string; // running, submitted, connecting: violet
  idleBg: string; idle: string; // queued, cancelled
  warningBg: string; warning: string; // last known state, provisional defaults, cautions
  errorBg: string; error: string; // failed, not a minimum, errors
  reviewBg: string; review: string; // waiting for approval: magenta, apart from running
  standinBg: string; standin: string; // the stand-in data label
  dotOk: string; dotBusy: string; dotWarning: string; dotError: string; // connection icons, header edge
  // A job set's chart series, in the Okabe–Ito palette (Okabe and Ito, "Color Universal Design",
  // 2008), which stays distinct with every common form of colour blindness; each keeps its dash.
  series0: string; series1: string; series2: string; series3: string;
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
  focus: string; // the focus ring: the accent itself, so a focused control never reads as an error
}

export const ACCENT_NAMES = ["teal", "blue", "violet", "graphite"] as const;
export type AccentName = (typeof ACCENT_NAMES)[number];

export const LIGHT: Theme = {
  background: "#f8fafc", surface: "#ffffff", border: "#e2e8f0", control: "#7b8aa0", head: "#f1f5f9",
  field: "#f8fafc", button: "#eef2f7", buttonHover: "#e2e8f0",
  headText: "#475569", rowLine: "#f1f5f9", text: "#0f172a", text2: "#334155", muted: "#5e6e82",
  okBg: "#e0ecf8", ok: "#0b4f8a", busyBg: "#f3e8ff", busy: "#6b21a8", idleBg: "#f1f5f9", idle: "#334155",
  warningBg: "#fef3c7", warning: "#92400e", errorBg: "#fee2e2", error: "#991b1b",
  reviewBg: "#fce7f3", review: "#9d174d", standinBg: "#fef3c7", standin: "#78350f",
  dotOk: "#0072b2", dotBusy: "#7c3aed", dotWarning: "#d97706", dotError: "#dc2626",
  series0: "#0072b2", series1: "#d55e00", series2: "#007a5a", series3: "#882255",
  measured: "#7b8aa0",
  atomLabel: "#ffffff", atomLabelDark: "#14202b",
};

export const DARK: Theme = {
  background: "#0b0f14", surface: "#111820", border: "#1f2a36", control: "#64748b", head: "#151e29",
  field: "#0d131a", button: "#1b2531", buttonHover: "#243140",
  headText: "#a3b1c2", rowLine: "#18222d", text: "#e5e9f0", text2: "#c3ccd8", muted: "#94a3b8",
  okBg: "#0f2238", ok: "#7cc4ff", busyBg: "#251a3f", busy: "#c4b5fd", idleBg: "#1a232e", idle: "#cbd5e1",
  warningBg: "#33260a", warning: "#fbbf24", errorBg: "#3a1515", error: "#f87171",
  reviewBg: "#3b1530", review: "#f9a8d4", standinBg: "#33260a", standin: "#fcd34d",
  dotOk: "#56b4e9", dotBusy: "#a78bfa", dotWarning: "#fbbf24", dotError: "#f87171",
  series0: "#56b4e9", series1: "#e69f00", series2: "#2bb58c", series3: "#cc79a7",
  measured: "#64748b",
  atomLabel: "#ffffff", atomLabelDark: "#14202b",
};

function accent(fg: string, tint: string, solid: string, onSolid: string, focus = fg): Accent {
  return { accent: fg, accentTint: tint, accentSolid: solid, accentOn: onSolid, focus };
}

/** The focus ring is the accent, so a focused control never looks like an error. */
export const ACCENTS: Record<AccentName, { light: Accent; dark: Accent }> = {
  teal: { light: accent("#0f766e", "#f0fdfa", "#0f766e", "#ffffff"), dark: accent("#2dd4bf", "#0e2b29", "#2dd4bf", "#062421") },
  blue: { light: accent("#1d4ed8", "#eff6ff", "#1d4ed8", "#ffffff"), dark: accent("#60a5fa", "#12233d", "#60a5fa", "#0b1a30") },
  violet: { light: accent("#6d28d9", "#f5f3ff", "#6d28d9", "#ffffff"), dark: accent("#a78bfa", "#221a3d", "#a78bfa", "#1a1033") },
  graphite: { light: accent("#334155", "#f1f5f9", "#1e293b", "#ffffff"), dark: accent("#e2e8f0", "#1b2531", "#e2e8f0", "#0b0f14") },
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
