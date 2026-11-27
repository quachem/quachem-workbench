# Plan 4c: Interface design pass implementation plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Give the browser interface the "Instrument" look the project lead chose (2026-11-25): Tailwind CSS 4 and shadcn components on the workbench's own theme, light and dark themes with a follow-the-system mode, four accent colours chosen in Settings, Inter and JetBrains Mono shipped with the bundle, and every screen of Plans 4a and 4b restyled, with no change to what the interface says or does.

**Architecture:** `web/app/src/ui/tokens.ts` stays the single source of the colours. A script writes them to `tokens.css` as CSS variables for each theme and accent, and Tailwind maps the variables to utility classes in `theme.css`, which Vite compiles to one static stylesheet. shadcn components are copied into `src/components/ui` with the shadcn CLI and adapted to the theme, the CSP and the approved dependencies. A classic script file loaded at the top of `<head>` puts the theme and accent classes on `<html>` before the first paint, from a cookie the Settings page writes.

**Tech Stack:** React 19.3.1, Vite 8.3.8, TypeScript 5.9.3, TanStack Router and Query (unchanged); Tailwind CSS 4.3.5 with `@tailwindcss/vite` 4.3.5; shadcn CLI 4.23.0 (run with npx, not installed); `@radix-ui/react-slot` 1.5.0 and `@radix-ui/react-tooltip` 1.4.1; class-variance-authority 0.7.1; clsx 2.1.1; tailwind-merge 3.7.1; lucide-react 1.80.0; Inter 4.1 and JetBrains Mono 2.304 as vendored woff2 files.

**Roadmap position:** runs after Plan 4b (branch `plan-4b`) merges into `main`, on a new branch `plan-4c` from that `main`. Plan 4b's screens (molecule sources, PubChem lookup, method picker, the sketcher dialog, project export, start mode, the licence list) are part of this pass. Plan 5b embeds the 3D editor later; the editor's panels already use the theme variables, and Task 10 restyles them.

**Verification of this plan:** written on 2026-11-25 against `main` as of 2026-11-25 (Plan 5a merged) and the Plan 4b worktree as of 2026-11-25. These facts were checked in a scratch project, not in the repository:
- Each approved package's version and declared licence came from the npm registry on 2026-11-25. The transitive packages and their licences came from a scratch install of all of them.
- The Radix packages that add styles at run time were found by reading their built code (see "Which Radix primitives the interface may use").
- `shadcn@4.23.0 add` was run in a scratch Vite project to see which files and packages it writes. It installs the npm packages `cn` (0.5.2) and `radix-ui` (1.8.1), and its components import from them.
- The bundle cost of the chosen primitives was measured with Vite 8.3.8 in a scratch build (see "Bundle budget").
- Every theme-by-accent colour pair was computed with the WCAG 2.2 formula from `tokens.ts`. Three mockup values failed and are changed (see "Colour values").
- The font archives were downloaded from the projects' GitHub releases, and their licence files and SHA-256 sums were recorded.

No code in this plan has run in the repository.

## Global Constraints

- Everything in Plan 4a's and Plan 4b's Global Constraints applies.
- The interface page keeps its Content-Security-Policy, `default-src 'none'; script-src 'self'; style-src 'self'; connect-src 'self'; img-src 'self'; frame-src 'self'; base-uri 'none'; form-action 'none'; frame-ancestors 'none'`. The one exception is `font-src 'self'`, which Task 12 adds (decided 2026-11-25 by Claude for the project lead, so the approved Inter and JetBrains Mono files can load; fonts from any other origin stay blocked). Without it the browser refuses every font file, because `font-src` falls back to `default-src 'none'`.
- No inline `<script>` or `<style>`, no created `<style>` element, no `insertRule`, and no `style` attribute in HTML. React `style` props are allowed, because React applies them through the CSSOM. `scripts/check-bundle.mjs` must pass.
- Tailwind compiles at build time to a static CSS file. Only the interface entry imports `theme.css`; the sketcher page (`sketcher.html`) never loads Tailwind.
- Runtime dependencies are only those approved: Tailwind CSS 4, Radix UI primitives, class-variance-authority, clsx, tailwind-merge, lucide-react, Inter and JetBrains Mono. Every other runtime package is a proposal for the project lead, and the plan uses none. The shadcn CLI installs `cn` and `radix-ui`; Task 1 removes both.
- Only Radix primitives that add no styles at run time are used: `@radix-ui/react-slot` and `@radix-ui/react-tooltip`. Dialog, AlertDialog, Popover, Select, DropdownMenu, ContextMenu, Menubar, Sheet and ScrollArea are never used.
- WCAG 2.2: 4.5:1 for text and 3:1 for control borders, focus indicators and meaningful graphics, in both themes with every accent. `tokens.test.ts` checks every combination.
- Every screen works from the keyboard. Existing keyboard behaviour (row navigation, tabs, `g` shortcuts, `?`, `/`, Alt+Up and Alt+Down, Escape) is unchanged.
- Behaviour and wording do not change. These must stay exactly as they are: the stand-in label "Stand-in data: no calculation was run..." in every view and export, the empty citation lists, "Provisional defaults (pending expert review): ...", "NOT A MINIMUM: imaginary frequencies present", "All results are gas-phase values.", the connection display (colour, icon, text label and tooltip for each connection; a dropped connection never shows a job as failed), and the session-key rule (only `api/http.ts` reads it). The contract test and the invariants suite are not edited.
- Existing tests keep passing. A test changes only when it asserts a class name, a CSS variable name or a DOM structure that this pass changes, and each such change is listed in its task with the reason.
- The working name stays "qchem-workbench" with "working name" beside it. The look imitates no commercial chemistry product.
- Commits carry the project lead's identity only: no co-author trailer and no "Generated with" footer. This plan's executor commits at each task's end under the project lead's standing go-ahead for milestone commits, and asks before pushing.

## The Instrument look

Values come from the mockup `Main.dc.html` (`renderVals()`), which the project lead chose on 2026-11-25. The look is a calm slate-neutral desktop with one accent colour, a compact table and pill-shaped status badges.

### Layout

- A 48 px header on the surface colour shows the brand mark and working name on the left, then the demonstration banner (in the mock only), then the connection chips and a theme button on the right. Its lower edge is a 2 px line in the worst connection tone, so a problem is visible from any page (Plan 4a behaviour).
- A 200 px side navigation on the surface colour holds 32 px items with 6 px radius. The current page's item uses the accent text on the accent tint at weight 600.
- The main area has 20 px by 24 px padding and 16 px gaps. Panels are bordered cards with an 8 px radius and 16 px padding.
- Tables have a 32 px header row (11 px uppercase text at weight 600 with 0.04 em letter spacing, `head` fill, `headText` colour) and 36 px rows with `rowLine` dividers. The selected row (the row with the keyboard focus, or the one last clicked) gets the accent tint and a 3 px inset accent bar on its left edge.
- Status badges are 22 px pills with a 6 px dot in the text colour, 12 px text at weight 500, and the tone's fill.
- Connection chips are 26 px high with a 6 px radius, a 1 px border, 12 px text, an icon in the tone's dot colour, the connection's name and its state label.
- Controls (buttons, inputs, selects) are 32 px high with a 6 px radius. The primary button uses the accent's solid colour with its `onSolid` text.
- Inter is the text face (13 px body, 18 px page titles, 15 px section titles, weight 600 for titles). JetBrains Mono is used for methods, numbers, identifiers and paths.

### Colour values

The light and dark neutrals and tones, as `tokens.ts` names them, with the mockup's own name in brackets:

| Token | Light | Dark | Use |
|---|---|---|---|
| background (bg) | #f8fafc | #0b0f14 | page |
| surface | #ffffff | #111820 | header, navigation, panels, tables |
| border | #e2e8f0 | #1f2a36 | dividers (decorative) |
| control | **#7b8aa0** (was #cbd5e1) | **#64748b** (was #334155) | borders of inputs, outline buttons, checkboxes |
| head | #f1f5f9 | #151e29 | table header rows, quiet fills |
| headText | #475569 | #a3b1c2 | table header text, legends |
| rowLine | #f1f5f9 | #18222d | row dividers (decorative) |
| text | #0f172a | #e5e9f0 | body text |
| text2 | #334155 | #c3ccd8 | table cells, navigation |
| muted | **#5e6e82** (was #64748b) | #94a3b8 | hints, times |
| ok / okBg (finished) | #166534 / #dcfce7 | #4ade80 / #0f2a1c | finished |
| busy / busyBg (running) | #1e40af / #dbeafe | #60a5fa / #10213b | running, submitted, connecting |
| idle / idleBg (queued) | #334155 / #f1f5f9 | #cbd5e1 / #1a232e | queued, cancelled |
| warning / warningBg (unknown) | #92400e / #fef3c7 | #fbbf24 / #33260a | last known state, provisional, cautions |
| error / errorBg (failed) | #991b1b / #fee2e2 | #f87171 / #3a1515 | failed, not a minimum, errors |
| review / reviewBg (approval) | #5b21b6 / #ede9fe | #c4b5fd / #251a3f | waiting for approval |
| standin / standinBg (banner) | #78350f / #fef3c7 | #fcd34d / #33260a | the stand-in data label |
| dotOk, dotBusy, dotWarning | #16a34a, #2563eb, #d97706 | #4ade80, #60a5fa, #fbbf24 | connection icons, header edge |
| dotError | **#dc2626** (new) | **#f87171** (new) | connection icon and header edge for an error |

The four accents, each with fg, tint, solid and onSolid (the mockup's order):

| Accent | Light | Dark |
|---|---|---|
| teal (default) | #0f766e, #f0fdfa, #0f766e, #ffffff | #2dd4bf, #0e2b29, #2dd4bf, #062421 |
| blue | #1d4ed8, #eff6ff, #1d4ed8, #ffffff | #60a5fa, #12233d, #60a5fa, #0b1a30 |
| violet | #6d28d9, #f5f3ff, #6d28d9, #ffffff | #a78bfa, #221a3d, #a78bfa, #1a1033 |
| graphite | #334155, #f1f5f9, #1e293b, #ffffff | #e2e8f0, #1b2531, #e2e8f0, #0b0f14 |

Changed from the mockup, because the values failed WCAG 2.2:
- Light `muted` #64748b gave 4.34:1 on the table header fill #f1f5f9 and on the blue, violet and graphite tints (selected rows). It is now #5e6e82, which gives 4.75:1 or more on each.
- Light `control` #cbd5e1 gave 1.48:1 on the surface. A control's border needs 3:1 (1.4.11). It is now #7b8aa0, which gives 3.20:1 on the header fill and 3.51:1 on the surface.
- Dark `control` #334155 gave 1.73:1 on the surface. It is now #64748b, which gives 3.16:1 on the teal tint and 3.75:1 on the surface.
- The mockup has no dot colour for an error; `dotError` is #dc2626 in light (4.83:1 on the surface) and #f87171 in dark.

Every other mockup value passes unchanged: each text pair is at least 4.5:1, and each control and focus pair is at least 3:1, on the page, the surface, the header fill and every accent tint, for both themes with each accent. Task 1's tests check this.

### Which Radix primitives the interface may use

The CSP refuses styles that a script adds at run time, so a primitive that creates `<style>` elements breaks the page. Reading the built code of each package (`dist/index.mjs`, versions above) showed:
- `react-style-singleton` 2.2.3 calls `document.createElement('style')` and writes CSS into it. `react-remove-scroll` 2.7.2 uses it. `@radix-ui/react-dialog`, `react-popover`, `react-select` and `react-menu` all import `react-remove-scroll`, so AlertDialog, DropdownMenu, ContextMenu and Menubar are affected too.
- `@radix-ui/react-select` and `@radix-ui/react-scroll-area` also render a `<style>` element from their components.
- `@radix-ui/react-tooltip` (through `react-popper` and `@floating-ui/dom`), `react-slot`, `react-tabs`, `react-checkbox`, `react-radio-group`, `react-label`, `react-separator`, `react-switch`, `react-toggle-group` and `react-collapsible` add no styles. They position elements through React style props and element style properties, which the CSP allows.

The interface uses only Slot (for `Button asChild` and `Badge`) and Tooltip (for the connection chips). The native `<dialog>` already serves the shortcut list and the sketcher. Checkboxes, radio buttons and selects stay native elements. That keeps `.checked`, implicit labels, form semantics and the existing tests, and it keeps the bundle small. The Tabs on the job page stay the workbench's own keyboard-tested component, with new styles.

### Bundle budget

Plan 4b's `check-bundle.mjs` limits the JavaScript the interface page loads to 480,000 bytes. Plan 4b's build loads 453,000 bytes (`client` 221,424 and `main` 231,767). A scratch Vite 8.3.8 build measured these costs, minified, on top of React:
- tailwind-merge, clsx and class-variance-authority: about 29 kB;
- `@radix-ui/react-tooltip` with its popper and floating-ui: about 53 kB;
- 19 lucide icons: about 7 kB;
- Slot: about 2 kB.

The page will load about 540 to 550 kB. Task 3 measures the real figure and sets the budget to it, rounded up to the next 10 kB plus 20 kB of headroom. That is a decision for the project lead (see "Decisions for the project lead"). The budget still catches what it was made for, which is the sketcher's 21 MB chunk reaching the interface page.

---

### Task 1: Tailwind CSS, the shadcn components and the Instrument theme

The app gets Tailwind and the copied shadcn components. The theme variables move to the Instrument values for both themes and all four accents, and the contrast tests cover every combination. The existing stylesheet is renamed to `workbench.css`, uses the new variable names and is imported into Tailwind's `components` layer, so every screen shows the new colours at the end of this task. The editor's stylesheet moves to the same variable names.

**Files:**
- Create: `web/app/components.json`, `web/app/src/lib/utils.ts`, `web/app/src/styles/theme.css`, `web/app/src/components/ui/{button,badge,input,textarea,native-select,table,tooltip,kbd}.tsx` (shadcn CLI, then adapted), `web/app/src/test/components.test.ts`
- Modify: `web/app/src/ui/tokens.ts`, `web/app/src/ui/tokens.test.ts`, `web/app/src/styles/tokens.css` (generated), `web/app/src/main.tsx`, `web/app/vite.config.ts`, `web/app/tsconfig.json`, `web/app/package.json`, `web/package-lock.json`, `web/app/src/test/setup.ts`, `web/editor/src/ui/editor.css`, `web/editor/src/ui/editorCss.test.ts`, `web/editor/demo/demo.css`, `docs/decisions.md`
- Rename: `web/app/src/styles/app.css` to `web/app/src/styles/workbench.css`

**Interfaces:**
- Consumes: Plan 4a's `tokens.ts` (`contrast`, `themeCss`), `scripts/write-tokens-css.mjs` (unchanged), `tokensCss.test.ts` (unchanged).
- Produces:
  - `Theme`, `Accent`, `AccentName`, `ACCENT_NAMES`, `LIGHT`, `DARK`, `ACCENTS`, `FONT_UI`, `FONT_CODE`, `contrast()` and `themeCss()` from `src/ui/tokens.ts`;
  - the CSS variables `--background`, `--surface`, `--border`, `--control`, `--head`, `--head-text`, `--row-line`, `--text`, `--text2`, `--muted`, `--ok`, `--ok-bg`, `--busy`, `--busy-bg`, `--idle`, `--idle-bg`, `--warning`, `--warning-bg`, `--error`, `--error-bg`, `--review`, `--review-bg`, `--standin`, `--standin-bg`, `--dot-ok`, `--dot-busy`, `--dot-warning`, `--dot-error`, `--accent`, `--accent-tint`, `--accent-solid`, `--accent-on`, `--font-ui` and `--font-code`;
  - the classes `.light`, `.dark` and `.accent-{teal,blue,violet,graphite}` on `<html>`;
  - Tailwind colour utilities `background`, `foreground`, `surface`, `card`, `popover`, `primary`, `primary-foreground`, `secondary`, `muted`, `muted-foreground`, `accent`, `accent-foreground`, `destructive`, `border`, `input`, `ring`, `head`, `head-foreground`, `row-line`, `text2`, `brand`, `brand-tint`, `ok`, `ok-bg`, `busy`, `busy-bg`, `idle`, `idle-bg`, `warning`, `warning-bg`, `error`, `error-bg`, `review`, `review-bg`, `standin`, `standin-bg`, `dot-ok`, `dot-busy`, `dot-warning` and `dot-error`;
  - `cn()` from `@/lib/utils`;
  - `Button` and `buttonVariants`, `Badge`, `Input`, `Textarea`, `NativeSelect` and `NativeSelectOption`, `Table` and its parts, `Tooltip`, `TooltipTrigger`, `TooltipContent` and `TooltipProvider`, and `Kbd`, all from `@/components/ui/*`;
  - the import alias `@` for `web/app/src`.

- [ ] **Step 1: Write the failing contrast test.** Replace `web/app/src/ui/tokens.test.ts`:

```ts
import { describe, expect, it } from "vitest";
import { ACCENT_NAMES, ACCENTS, contrast, DARK, LIGHT, type Accent, type Theme } from "./tokens";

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
  ];
  const graphics: [Key, Key][] = [
    ...SURFACES.map((bg) => ["control", bg] as [Key, Key]),
    ...SURFACES.map((bg) => ["accent", bg] as [Key, Key]), // focus rings and the selected row's bar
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
});
```

- [ ] **Step 2: Run it to see it fail.**

Run: `cd web/app && npx vitest run src/ui/tokens.test.ts`
Expected: FAIL. `ACCENT_NAMES` and `ACCENTS` are not exported.

- [ ] **Step 3: Replace `web/app/src/ui/tokens.ts`.**

```ts
// The workbench's own colours: the "Instrument" look (chosen 2026-11-25), in a light and a dark
// theme, each with four accent colours the researcher chooses in Settings. tokens.test.ts checks
// every text, control and focus pair of each theme with each accent against WCAG 2.2, so
// readable contrast is a tested property. Three values differ from the mockup because they failed
// (docs/decisions.md, "Interface design pass (Plan 4c)"): light muted #64748b -> #5e6e82, light
// control #cbd5e1 -> #7b8aa0, dark control #334155 -> #64748b. dotError is new.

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
}

export interface Accent {
  accent: string; // links, the current page in the navigation, the selected row, focus rings
  accentTint: string; // the fill behind the current page and the selected row
  accentSolid: string; // primary buttons
  accentOn: string; // text on accentSolid
}

export const ACCENT_NAMES = ["teal", "blue", "violet", "graphite"] as const;
export type AccentName = (typeof ACCENT_NAMES)[number];

export const LIGHT: Theme = {
  background: "#f8fafc", surface: "#ffffff", border: "#e2e8f0", control: "#7b8aa0", head: "#f1f5f9",
  headText: "#475569", rowLine: "#f1f5f9", text: "#0f172a", text2: "#334155", muted: "#5e6e82",
  okBg: "#dcfce7", ok: "#166534", busyBg: "#dbeafe", busy: "#1e40af", idleBg: "#f1f5f9", idle: "#334155",
  warningBg: "#fef3c7", warning: "#92400e", errorBg: "#fee2e2", error: "#991b1b",
  reviewBg: "#ede9fe", review: "#5b21b6", standinBg: "#fef3c7", standin: "#78350f",
  dotOk: "#16a34a", dotBusy: "#2563eb", dotWarning: "#d97706", dotError: "#dc2626",
};

export const DARK: Theme = {
  background: "#0b0f14", surface: "#111820", border: "#1f2a36", control: "#64748b", head: "#151e29",
  headText: "#a3b1c2", rowLine: "#18222d", text: "#e5e9f0", text2: "#c3ccd8", muted: "#94a3b8",
  okBg: "#0f2a1c", ok: "#4ade80", busyBg: "#10213b", busy: "#60a5fa", idleBg: "#1a232e", idle: "#cbd5e1",
  warningBg: "#33260a", warning: "#fbbf24", errorBg: "#3a1515", error: "#f87171",
  reviewBg: "#251a3f", review: "#c4b5fd", standinBg: "#33260a", standin: "#fcd34d",
  dotOk: "#4ade80", dotBusy: "#60a5fa", dotWarning: "#fbbf24", dotError: "#f87171",
};

function accent(fg: string, tint: string, solid: string, onSolid: string): Accent {
  return { accent: fg, accentTint: tint, accentSolid: solid, accentOn: onSolid };
}

export const ACCENTS: Record<AccentName, { light: Accent; dark: Accent }> = {
  teal: { light: accent("#0f766e", "#f0fdfa", "#0f766e", "#ffffff"), dark: accent("#2dd4bf", "#0e2b29", "#2dd4bf", "#062421") },
  blue: { light: accent("#1d4ed8", "#eff6ff", "#1d4ed8", "#ffffff"), dark: accent("#60a5fa", "#12233d", "#60a5fa", "#0b1a30") },
  violet: { light: accent("#6d28d9", "#f5f3ff", "#6d28d9", "#ffffff"), dark: accent("#a78bfa", "#221a3d", "#a78bfa", "#1a1033") },
  graphite: { light: accent("#334155", "#f1f5f9", "#1e293b", "#ffffff"), dark: accent("#e2e8f0", "#1b2531", "#e2e8f0", "#0b0f14") },
};

/** The text and code typefaces. Task 12 of Plan 4c puts Inter and JetBrains Mono first. */
export const FONT_UI = 'ui-sans-serif, system-ui, "Segoe UI", Roboto, "Helvetica Neue", Arial, sans-serif';
export const FONT_CODE = 'ui-monospace, "Cascadia Mono", Consolas, "Liberation Mono", monospace';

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
```

- [ ] **Step 4: Regenerate the stylesheet and run the theme tests.**

Run: `cd web/app && npm run tokens && npx vitest run src/ui/tokens.test.ts src/ui/tokensCss.test.ts`
Expected: PASS, 11 tests (1 ratio, 1 accent list, 8 combinations, 1 generated file).

- [ ] **Step 5: Install Tailwind and the approved packages.** Tailwind is a runtime dependency because its preflight and generated rules ship in the bundle's CSS; its Vite plugin is a build tool.

```bash
cd web
npm install -E -w @qcw/app tailwindcss@4.3.5 @radix-ui/react-slot@1.5.0 @radix-ui/react-tooltip@1.4.1 class-variance-authority@0.7.1 clsx@2.1.1 tailwind-merge@3.7.1 lucide-react@1.80.0
npm install -E -D -w @qcw/app @tailwindcss/vite@4.3.5
```

Expected: `web/app/package.json` lists the seven runtime packages under `dependencies` and `@tailwindcss/vite` under `devDependencies`, each at an exact version. The prebuilt binaries `@tailwindcss/oxide-win32-x64-msvc` and `lightningcss-win32-x64-msvc` install without a compiler.

- [ ] **Step 6: Configure the alias and the Tailwind plugin.** In `web/app/vite.config.ts` (as Plan 4b left it), add the imports and change `plugins` and `resolve`:

```ts
import tailwindcss from "@tailwindcss/vite";
import { fileURLToPath } from "node:url";
// ...
  plugins: [react(), tailwindcss()],
// ...
  // Ketcher uses Node's "events" module; "@" is the interface's own src folder (shadcn's alias).
  resolve: { alias: { events: "events/events.js", "@": fileURLToPath(new URL("./src", import.meta.url)) } },
```

In `web/app/tsconfig.json`, add to `compilerOptions`:

```json
    "paths": { "@/*": ["./src/*"] },
```

Create `web/app/components.json`:

```json
{
  "$schema": "https://ui.shadcn.com/schema.json",
  "style": "new-york",
  "rsc": false,
  "tsx": true,
  "tailwind": { "config": "", "css": "src/styles/theme.css", "baseColor": "neutral", "cssVariables": true, "prefix": "" },
  "iconLibrary": "lucide",
  "aliases": { "components": "@/components", "utils": "@/lib/utils", "ui": "@/components/ui", "lib": "@/lib", "hooks": "@/hooks" }
}
```

Create `web/app/src/lib/utils.ts`:

```ts
import { clsx, type ClassValue } from "clsx";
import { twMerge } from "tailwind-merge";

/** Joins class names, letting a later Tailwind class replace an earlier one of the same kind. */
export function cn(...inputs: ClassValue[]): string {
  return twMerge(clsx(inputs));
}
```

- [ ] **Step 7: Write the stylesheet entry.** Rename the old stylesheet with `git mv web/app/src/styles/app.css web/app/src/styles/workbench.css`, then create `web/app/src/styles/theme.css`:

```css
/* The interface's stylesheet. Vite compiles it with Tailwind CSS into one static file, because
   the page policy allows stylesheets from the service only (style-src 'self'). The colours are
   the variables in tokens.css (written from src/ui/tokens.ts); only those colours exist as
   utilities, so no stock palette colour can reach a screen. workbench.css holds the workbench's
   own classes for prose, figures and the tables that are not keyboard tables. */
@import "tailwindcss" source("../");
@import "./tokens.css";
@import "./workbench.css" layer(components);

@custom-variant dark (&:where(.dark, .dark *));

@theme {
  --color-*: initial;
  --radius-sm: 4px;
  --radius-md: 6px;
  --radius-lg: 8px;
  --radius-xl: 8px;
}

@theme inline {
  --font-sans: var(--font-ui);
  --font-mono: var(--font-code);
  --color-background: var(--background);
  --color-foreground: var(--text);
  --color-surface: var(--surface);
  --color-card: var(--surface);
  --color-card-foreground: var(--text);
  --color-popover: var(--surface);
  --color-popover-foreground: var(--text);
  --color-primary: var(--accent-solid);
  --color-primary-foreground: var(--accent-on);
  --color-secondary: var(--head);
  --color-secondary-foreground: var(--text);
  --color-muted: var(--head);
  --color-muted-foreground: var(--muted);
  --color-accent: var(--accent-tint);
  --color-accent-foreground: var(--accent);
  --color-destructive: var(--error);
  --color-border: var(--border);
  --color-input: var(--control);
  --color-ring: var(--accent);
  --color-head: var(--head);
  --color-head-foreground: var(--head-text);
  --color-row-line: var(--row-line);
  --color-text2: var(--text2);
  --color-brand: var(--accent);
  --color-brand-tint: var(--accent-tint);
  --color-ok: var(--ok);
  --color-ok-bg: var(--ok-bg);
  --color-busy: var(--busy);
  --color-busy-bg: var(--busy-bg);
  --color-idle: var(--idle);
  --color-idle-bg: var(--idle-bg);
  --color-warning: var(--warning);
  --color-warning-bg: var(--warning-bg);
  --color-error: var(--error);
  --color-error-bg: var(--error-bg);
  --color-review: var(--review);
  --color-review-bg: var(--review-bg);
  --color-standin: var(--standin);
  --color-standin-bg: var(--standin-bg);
  --color-dot-ok: var(--dot-ok);
  --color-dot-busy: var(--dot-busy);
  --color-dot-warning: var(--dot-warning);
  --color-dot-error: var(--dot-error);
}

@layer base {
  * { border-color: var(--border); }
  body { background: var(--background); color: var(--text); font-family: var(--font-ui); font-size: 13px; line-height: 1.45; }
  code, pre, kbd, samp { font-family: var(--font-code); }
  h1 { font-size: 18px; font-weight: 600; }
  h2 { font-size: 15px; font-weight: 600; }
  a { color: var(--accent); }
  :focus-visible { outline: 2px solid var(--accent); outline-offset: 2px; }
  input[type="checkbox"], input[type="radio"] { accent-color: var(--accent-solid); width: 1rem; height: 1rem; }
}

@media (prefers-reduced-motion: reduce) {
  *, ::before, ::after { animation-duration: 0.01ms !important; transition-duration: 0.01ms !important; }
}
```

In `web/app/src/main.tsx`, replace the two stylesheet imports with `import "./styles/theme.css";`.

- [ ] **Step 8: Move `workbench.css` to the new variables.** Plan 4a's rules keep their selectors, so every screen keeps working while later tasks replace them.

```bash
cd web/app/src/styles
sed -i -e 's/var(--panel-alt)/var(--head)/g' -e 's/var(--panel)/var(--surface)/g' -e 's/var(--bg)/var(--background)/g' \
  -e 's/var(--text-muted)/var(--muted)/g' -e 's/var(--accent-text)/var(--accent-on)/g' workbench.css
```

Then edit `workbench.css` by hand:
- Delete the rules for `* { box-sizing }`, `html, body`, `body`, `a`, `:focus-visible`, `h1` and `h2`, because `theme.css` now sets these.
- Replace the `code, pre, kbd, .mono` rule with `.mono { font-family: var(--font-code); font-size: 12px; }`.
- In `button.primary`, change both `var(--accent)` to `var(--accent-solid)`.
- Replace the opening comment with: `/* The workbench's own classes, in Tailwind's components layer (theme.css), so utility classes override them. Screens move to the shadcn components in Plan 4c Tasks 3 to 9; what stays here at the end is prose, figures and static tables. */`

Run `grep -n "var(--" workbench.css | grep -vE "var\(--(background|surface|border|control|head|head-text|row-line|text|text2|muted|ok|ok-bg|busy|busy-bg|idle|idle-bg|warning|warning-bg|error|error-bg|review|review-bg|standin|standin-bg|dot-[a-z]+|accent|accent-tint|accent-solid|accent-on|font-ui|font-code)\)"`.
Expected: no output.

- [ ] **Step 9: Copy the shadcn components with the CLI and adapt them.**

```bash
cd web/app
npx -y shadcn@4.23.0 add button badge input textarea native-select table tooltip kbd --yes
git status --short
```

Expected: eight new files in `src/components/ui/`, and changes to `package.json` and `../package-lock.json`. If the CLI changed `src/styles/theme.css`, restore it to the Step 7 text.

The CLI installs `cn` and `radix-ui`, which are not approved, and writes imports from them. Remove both and point the imports at the approved packages:

```bash
cd ..   # web/
npm uninstall -w @qcw/app cn radix-ui
cd app/src/components/ui
sed -i -e '/^"use client"$/d' -e 's#from "cn"#from "@/lib/utils"#' *.tsx
sed -i 's#import { Slot } from "radix-ui"#import * as Slot from "@radix-ui/react-slot"#' button.tsx badge.tsx
sed -i -E -e 's/ ?focus-visible:ring-\[3px\] focus-visible:ring-ring\/50/ focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-ring/g' \
  -e 's/ ?(aria-invalid:)?(dark:)?[a-z-]*:?ring-destructive\/[0-9]+//g' -e 's/ dark:[^ "]+//g' *.tsx
sed -i -E 's/\bh-9\b/h-8/g' input.tsx native-select.tsx
sed -i 's/group\/native-select relative w-fit/group\/native-select relative w-full/' native-select.tsx
```

Replace `button.tsx` with this text. It keeps the shadcn structure, with 32 px controls, the destructive variant as an outline in the error colour (white on the dark theme's error colour gives 2.8:1), and a solid focus outline:

```tsx
import * as React from "react";
import { cva, type VariantProps } from "class-variance-authority";
import * as Slot from "@radix-ui/react-slot";
import { cn } from "@/lib/utils";

const buttonVariants = cva(
  "inline-flex shrink-0 items-center justify-center gap-2 rounded-md text-[13px] font-medium whitespace-nowrap transition-colors outline-none focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-ring disabled:pointer-events-none disabled:opacity-50 [&_svg]:pointer-events-none [&_svg]:shrink-0 [&_svg:not([class*='size-'])]:size-4",
  {
    variants: {
      variant: {
        default: "bg-primary font-semibold text-primary-foreground hover:bg-primary/90",
        destructive: "border border-error bg-surface text-error hover:bg-error-bg",
        outline: "border border-input bg-surface text-foreground hover:bg-head",
        secondary: "bg-secondary text-secondary-foreground hover:bg-secondary/80",
        ghost: "text-text2 hover:bg-head hover:text-foreground",
        link: "text-brand underline-offset-4 hover:underline",
      },
      size: {
        default: "h-8 px-3.5 has-[>svg]:px-3",
        sm: "h-7 gap-1.5 px-2.5 text-xs has-[>svg]:px-2",
        icon: "size-8",
      },
    },
    defaultVariants: { variant: "default", size: "default" },
  },
);

function Button({ className, variant = "default", size = "default", asChild = false, ...props }:
  React.ComponentProps<"button"> & VariantProps<typeof buttonVariants> & { asChild?: boolean }) {
  const Comp = asChild ? Slot.Root : "button";
  return <Comp data-slot="button" data-variant={variant} data-size={size}
    className={cn(buttonVariants({ variant, size, className }))} {...props} />;
}

export { Button, buttonVariants };
```

Replace `tooltip.tsx` with this text. It drops the animation classes, which need tw-animate-css (not approved), and the arrow. The content uses the surface colour with a control-coloured border, so its text reaches 4.5:1 and its edge 3:1:

```tsx
import * as React from "react";
import * as TooltipPrimitive from "@radix-ui/react-tooltip";
import { cn } from "@/lib/utils";

function TooltipProvider({ delayDuration = 300, ...props }: React.ComponentProps<typeof TooltipPrimitive.Provider>) {
  return <TooltipPrimitive.Provider data-slot="tooltip-provider" delayDuration={delayDuration} {...props} />;
}

function Tooltip(props: React.ComponentProps<typeof TooltipPrimitive.Root>) {
  return <TooltipPrimitive.Root data-slot="tooltip" {...props} />;
}

function TooltipTrigger(props: React.ComponentProps<typeof TooltipPrimitive.Trigger>) {
  return <TooltipPrimitive.Trigger data-slot="tooltip-trigger" {...props} />;
}

function TooltipContent({ className, sideOffset = 6, collisionPadding = 8, children, ...props }:
  React.ComponentProps<typeof TooltipPrimitive.Content>) {
  return (
    <TooltipPrimitive.Portal>
      <TooltipPrimitive.Content data-slot="tooltip-content" sideOffset={sideOffset} collisionPadding={collisionPadding}
        className={cn("z-50 max-w-80 rounded-md border border-input bg-surface px-3 py-2 text-xs leading-snug text-foreground shadow-md", className)}
        {...props}>
        {children}
      </TooltipPrimitive.Content>
    </TooltipPrimitive.Portal>
  );
}

export { Tooltip, TooltipContent, TooltipProvider, TooltipTrigger };
```

- [ ] **Step 10: Write the guard tests for the copied components.** Create `web/app/src/test/components.test.ts`:

```ts
// @vitest-environment node
// The shadcn components are copied into src/components/ui with the shadcn CLI and adapted
// (docs/decisions.md, "Interface design pass (Plan 4c)"). These checks stop a later `shadcn add`
// from bringing back what the adaptation removed, and keep every Radix primitive the interface
// ships free of styles added at run time, which the page policy (style-src 'self') refuses.
import { existsSync, readdirSync, readFileSync } from "node:fs";
import { dirname, join } from "node:path";
import { describe, expect, it } from "vitest";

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

describe("the Radix primitives the interface ships", () => {
  it("add no styles at run time, directly or through a dependency", () => {
    const app = process.cwd();
    const radix = Object.keys(manifest(app).dependencies ?? {}).filter((d) => d.startsWith("@radix-ui/"));
    expect(radix.sort()).toEqual(["@radix-ui/react-slot", "@radix-ui/react-tooltip"]);
    const reached = radix.flatMap((d) => [...closure(d, app)]);
    expect(reached.filter((d) => INJECTS.includes(d))).toEqual([]);
  });
});
```

The tooltip needs `ResizeObserver`, which jsdom lacks. Add to the end of `web/app/src/test/setup.ts`:

```ts
// Radix's tooltip measures its content with ResizeObserver, which jsdom does not provide.
globalThis.ResizeObserver ??= class {
  observe() {}
  unobserve() {}
  disconnect() {}
};
```

Run: `cd web/app && npx vitest run src/test/components.test.ts && npm run typecheck`
Expected: PASS, 3 tests, and no type errors.

- [ ] **Step 11: Move the editor's stylesheet to the new variables.** In `web/editor/src/ui/editor.css` and `web/editor/demo/demo.css`:

```bash
cd web/editor
sed -i -e 's/var(--panel)/var(--surface)/g' -e 's/var(--bg)/var(--background)/g' -e 's/var(--text-muted)/var(--muted)/g' src/ui/editor.css demo/demo.css
sed -i -e 's#font: 14px/1.4 system-ui, sans-serif;#font: 13px/1.45 var(--font-ui);#' -e 's#font: 12px system-ui, sans-serif;#font: 12px var(--font-ui);#' \
  -e 's#font-family: ui-monospace, monospace;#font-family: var(--font-code);#' -e 's#font-family: system-ui, sans-serif;#font-family: var(--font-ui);#' src/ui/editor.css demo/demo.css
```

Change the first comment line of `editor.css` to name the new source: `/* The editor's panels use the interface's theme variables (web/app/src/ui/tokens.ts, the Instrument look; tokens.test.ts checks the themes and accents, editorCss.test.ts checks the pairs used here), so the editor follows the theme and accent the researcher chose. ...`

Replace `web/editor/src/ui/editorCss.test.ts`. The test names the CSS variables that the editor uses, and those names change, so the test changes with them:

```ts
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
  ["accent", "background"], // the input's focus outline
  ["accent", "surface"], // the 3D view's focus border, drawn on the panel around the view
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

  it("writes every colour as a theme variable, apart from the black shadow behind atom labels", () => {
    expect(css.match(/#[0-9a-f]{3,8}\b|rgba?\(|hsla?\(/gi)).toBeNull();
    expect(css.match(/:\s*[^;]*\bblack\b/g)).toEqual([": 0 0 3px black"]);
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
```

Run: `cd web/editor && npx vitest run src/ui/editorCss.test.ts`
Expected: PASS, 10 tests.

- [ ] **Step 12: Record the dependencies and their licences.** Read each package's LICENSE file in its repository at the installed version, and check what it bundles. Then run `cd web && npm run check-licences`.
Expected: "Every licence is within the policy." The shipped list adds the seven packages, Radix's own dependencies (all MIT, starting `@radix-ui/`), and `@floating-ui/core`, `@floating-ui/dom`, `@floating-ui/react-dom` and `@floating-ui/utils` (MIT). The development-only list adds `@tailwindcss/vite`, `@tailwindcss/node`, `@tailwindcss/oxide` with its platform binaries (MIT), and lightningcss with its binaries (MPL-2.0, already allowed for development tools).

Append to `docs/decisions.md`:

```markdown
## Interface design pass (Plan 4c)

Decided 2026-11-25 by the project lead (the look, the accents, Inter and JetBrains Mono) and by Claude for the project lead (the rest). Each licence below was read from the project's own repository on <date of the run>.

| Package (version) | Shipped | Licence | Source | Notes |
|---|---|---|---|---|
| tailwindcss (4.3.5) | yes | MIT | [LICENSE](https://github.com/tailwindlabs/tailwindcss/blob/main/LICENSE) | It has no dependencies. Its preflight and the generated rules ship in the bundle's CSS, with the `/*! tailwindcss ... MIT License */` banner, so it is a runtime dependency. |
| @tailwindcss/vite (4.3.5) | no | MIT | [LICENSE](https://github.com/tailwindlabs/tailwindcss/blob/main/LICENSE) | The build plugin. It brings @tailwindcss/node, @tailwindcss/oxide and prebuilt platform binaries (MIT) and lightningcss (MPL-2.0, development only). |
| @radix-ui/react-slot (1.5.0), @radix-ui/react-tooltip (1.4.1) | yes | MIT | [LICENSE](https://github.com/radix-ui/primitives/blob/main/LICENSE) | With their `@radix-ui/*` dependencies (MIT) and @floating-ui/core, dom, react-dom and utils (MIT, [LICENSE](https://github.com/floating-ui/floating-ui/blob/master/LICENSE)). |
| class-variance-authority (0.7.1) | yes | Apache-2.0 | [LICENSE](https://github.com/joe-bell/cva/blob/main/LICENSE) | Depends on clsx. |
| clsx (2.1.1) | yes | MIT | [license](https://github.com/lukeed/clsx/blob/master/license) | |
| tailwind-merge (3.7.1) | yes | MIT | [LICENSE.md](https://github.com/dcastil/tailwind-merge/blob/main/LICENSE.md) | |
| lucide-react (1.80.0) | yes | ISC | [LICENSE](https://github.com/lucide-icons/lucide/blob/main/LICENSE) | The licence file also states that some icons derive from Feather, under the MIT licence; both notices are in the package's LICENSE. |
| shadcn/ui components (CLI 4.23.0) | yes, as source | MIT | [LICENSE.md](https://github.com/shadcn-ui/ui/blob/main/LICENSE.md) | Copied into `web/app/src/components/ui` with `npx shadcn@4.23.0 add`, then adapted (below). The CLI is run with npx and is not a dependency. |

- **The Instrument look.** The project lead chose it from three mockups on 2026-11-25. Its values are in `web/app/src/ui/tokens.ts`. Three failed WCAG 2.2 and were changed: light muted #64748b to #5e6e82 (4.34:1 on the header fill and three accent tints), light control #cbd5e1 to #7b8aa0 (1.48:1 against the surface; a control border needs 3:1), and dark control #334155 to #64748b (1.73:1). `dotError` (#dc2626 light, #f87171 dark) was added because the mockup had none. `tokens.test.ts` checks every pair in both themes with each of the four accents.
- **Only the workbench's colours exist as Tailwind utilities.** `theme.css` clears Tailwind's stock palette (`--color-*: initial`), so a class such as `bg-red-500` does nothing. Every colour on a screen is a theme token and is covered by the contrast test.
- **Radix primitives.** Only Slot and Tooltip are used. The page policy refuses styles added at run time. `react-style-singleton` (through `react-remove-scroll`) creates `<style>` elements, and Dialog, AlertDialog, Popover, Select and the menus use it. Select and ScrollArea also render a `<style>` element. These were read from each package's built code on 2026-11-25. `src/test/components.test.ts` fails if a shipped Radix package reaches any of them. Native `<dialog>`, `<select>`, checkboxes and radio buttons stay in use. They are accessible as they are, they keep form semantics and the existing tests, and they keep the bundle small.
- **How the shadcn components were adapted.** shadcn 4.23.0's components import `cn` from the npm package `cn` and primitives from the `radix-ui` bundle, and the CLI installs both. Neither is approved, so both were uninstalled. The imports now name `@/lib/utils` (clsx and tailwind-merge) and the individual `@radix-ui/react-*` packages. Other changes: the animation classes that need tw-animate-css were removed; the `dark:` variants were removed, because the theme variables carry both themes; the half-transparent focus ring (`ring-ring/50`, below 3:1) was replaced by a solid 2 px outline in the accent colour; controls are 32 px high; and the destructive button is an outline in the error colour, because white text on the dark theme's error colour gives 2.8:1. `components.test.ts` checks the first three of these.
```

- [ ] **Step 13: Run everything and look at the app.**

Run: `cd web/app && npm run typecheck && npx vitest run && cd ../editor && npx vitest run && cd .. && npm run build`
Expected: every test passes; the build prints "bundle check passed". Then run `cd web/app && npm run dev`, open `http://127.0.0.1:5173/`, and check that every screen opens with the new neutral colours and the teal accent, in the light and the dark system setting.

- [ ] **Step 14: Commit.**

```bash
git add web/app web/editor web/package-lock.json docs/decisions.md
git commit -m "Build the interface's styles with Tailwind CSS 4 on the Instrument theme, copy the shadcn components and adapt them to the page policy, and check contrast for both themes with each accent"
```

---

### Task 2: Choosing the theme and the accent

The researcher chooses Light, Dark or Follow the system, and one of the four accents, in Settings. A cookie for this browser holds the choice. A classic script file at the top of `<head>` applies it before the stylesheet and the interface load, so the first paint already shows the chosen look. The page policy forbids inline scripts, so the script is a file of the bundle.

A cookie is used because the invariant "The session key is read in one place and never stored outside sessionStorage" fails on any source file that mentions `localStorage`. A cookie is also readable synchronously before the first paint. The service ignores it.

**Files:**
- Create: `web/app/src/boot/appearance-boot.js`, `web/app/src/app/appearance.ts`, `web/app/src/app/appearance.test.ts`, `web/app/vite.appearance.ts`, `web/app/src/screens/AppearanceSettings.tsx`, `web/app/src/screens/AppearanceSettings.test.tsx`
- Modify: `web/app/vite.config.ts`, `web/app/tsconfig.json` (`include`), `web/app/scripts/check-bundle.mjs`, `web/app/src/test/bundleCheck.test.ts`, `web/app/package.json` (`build`), `web/app/src/screens/SettingsScreen.tsx`

**Interfaces:**
- Consumes: `ACCENT_NAMES`, `AccentName` and `ACCENTS` (Task 1).
- Produces:
  - `type ThemeChoice = "light" | "dark" | "system"` and `interface Appearance { theme: ThemeChoice; accent: AccentName }`;
  - `DEFAULT_APPEARANCE`, `APPEARANCE_COOKIE = "qcw_appearance"`;
  - `readAppearance(cookie: string): Appearance`, `appearanceCookie(a: Appearance): string`, `resolvedTheme(choice, prefersDark): "light" | "dark"`, `themeClasses(a, prefersDark): string[]`, `applyAppearance(root, a, prefersDark): void`;
  - `useAppearance(): { appearance; resolved: "light" | "dark"; setAppearance(a: Appearance): void }`;
  - `<AppearanceSettings />`;
  - `check-bundle.mjs`'s `--interface` flag.

- [ ] **Step 1: Write the failing tests.** Create `web/app/src/app/appearance.test.ts`:

```ts
import { readFileSync } from "node:fs";
import { describe, expect, it, vi } from "vitest";
import { ACCENT_NAMES } from "../ui/tokens";
import { appearanceCookie, readAppearance, themeClasses, type ThemeChoice } from "./appearance";

const BOOT = readFileSync(new URL("../boot/appearance-boot.js", import.meta.url), "utf8");

/** Runs the start-up script as the page does, with this cookie and system setting. */
function boot(cookie: string, prefersDark: boolean): string[] {
  document.documentElement.className = "";
  vi.spyOn(Document.prototype, "cookie", "get").mockReturnValue(cookie);
  window.matchMedia = vi.fn().mockReturnValue({ matches: prefersDark, addEventListener: vi.fn() }) as never;
  new Function(BOOT)();
  return [...document.documentElement.classList].sort();
}

describe("the theme and accent choice", () => {
  it("reads a saved choice and falls back to following the system with the teal accent", () => {
    expect(readAppearance("a=1; qcw_appearance=dark.violet; b=2")).toEqual({ theme: "dark", accent: "violet" });
    expect(readAppearance("")).toEqual({ theme: "system", accent: "teal" });
    expect(readAppearance("qcw_appearance=purple.neon")).toEqual({ theme: "system", accent: "teal" });
    expect(readAppearance("qcw_appearance=light")).toEqual({ theme: "light", accent: "teal" });
  });

  it("saves the choice in a cookie for this site, kept for a year", () => {
    expect(appearanceCookie({ theme: "light", accent: "graphite" }))
      .toBe("qcw_appearance=light.graphite; Path=/; Max-Age=31536000; SameSite=Strict");
  });

  it("puts exactly one theme class and one accent class on the page, resolving the system setting", () => {
    expect(themeClasses({ theme: "system", accent: "blue" }, true)).toEqual(["dark", "accent-blue"]);
    expect(themeClasses({ theme: "system", accent: "blue" }, false)).toEqual(["light", "accent-blue"]);
    expect(themeClasses({ theme: "light", accent: "teal" }, true)).toEqual(["light", "accent-teal"]);
  });

  it("gives the start-up script the same classes as the interface for every choice", () => {
    for (const theme of ["light", "dark", "system"] as ThemeChoice[]) {
      for (const accent of ACCENT_NAMES) {
        for (const prefersDark of [false, true]) {
          expect(boot(`qcw_appearance=${theme}.${accent}`, prefersDark), `${theme} ${accent} ${prefersDark}`)
            .toEqual(themeClasses({ theme, accent }, prefersDark).sort());
        }
      }
    }
  });

  it("makes the start-up script follow the system with the teal accent when the cookie is missing or unknown", () => {
    expect(boot("", true)).toEqual(["accent-teal", "dark"]);
    expect(boot("qcw_appearance=x.y", false)).toEqual(["accent-teal", "light"]);
  });
});
```

Run: `cd web/app && npx vitest run src/app/appearance.test.ts`
Expected: FAIL, `./appearance` does not exist.

- [ ] **Step 2: Write the start-up script.** Create `web/app/src/boot/appearance-boot.js`:

```js
// Puts the researcher's theme and accent classes on <html> before the stylesheet applies, so the
// first paint has them. It is a classic script loaded from a file at the top of <head>, because the
// page policy (script-src 'self') forbids inline scripts. The choice is the cookie that Settings
// writes (src/app/appearance.ts, whose test runs this file and compares the classes).
(function () {
  var NAME = "qcw_appearance=";
  var THEMES = ["light", "dark", "system"];
  var ACCENTS = ["teal", "blue", "violet", "graphite"];
  var media = window.matchMedia ? window.matchMedia("(prefers-color-scheme: dark)") : null;
  function read() {
    var parts = document.cookie.split(/;\s*/);
    var raw = "";
    for (var i = 0; i < parts.length; i++) if (parts[i].indexOf(NAME) === 0) raw = parts[i].slice(NAME.length);
    var bits = raw.split(".");
    return {
      theme: THEMES.indexOf(bits[0]) >= 0 ? bits[0] : "system",
      accent: ACCENTS.indexOf(bits[1]) >= 0 ? bits[1] : "teal",
    };
  }
  function apply() {
    var a = read();
    var root = document.documentElement;
    var dark = a.theme === "dark" || (a.theme === "system" && !!media && media.matches);
    root.classList.remove("light", "dark", "accent-teal", "accent-blue", "accent-violet", "accent-graphite");
    root.classList.add(dark ? "dark" : "light", "accent-" + a.accent);
  }
  apply();
  // Following the system: a change of the system setting applies at once.
  if (media) media.addEventListener("change", apply);
})();
```

- [ ] **Step 3: Write the interface side.** Create `web/app/src/app/appearance.ts`:

```ts
// The theme (light, dark or the system's) and the accent the researcher chooses in Settings. The
// choice is a cookie for this browser, which src/boot/appearance-boot.js reads before the first
// paint; this module writes it and re-applies the classes when the researcher changes it.
import { useCallback, useEffect, useState } from "react";
import { ACCENT_NAMES, type AccentName } from "../ui/tokens";

export type ThemeChoice = "light" | "dark" | "system";
export interface Appearance { theme: ThemeChoice; accent: AccentName }

export const DEFAULT_APPEARANCE: Appearance = { theme: "system", accent: "teal" };
export const APPEARANCE_COOKIE = "qcw_appearance";
const THEMES: readonly ThemeChoice[] = ["light", "dark", "system"];
const CHANGED = "qcw:appearance";

export function readAppearance(cookie: string): Appearance {
  const entry = cookie.split(/;\s*/).find((c) => c.startsWith(`${APPEARANCE_COOKIE}=`));
  const [theme, accent] = (entry?.slice(APPEARANCE_COOKIE.length + 1) ?? "").split(".");
  return {
    theme: THEMES.includes(theme as ThemeChoice) ? theme as ThemeChoice : DEFAULT_APPEARANCE.theme,
    accent: (ACCENT_NAMES as readonly string[]).includes(accent ?? "") ? accent as AccentName : DEFAULT_APPEARANCE.accent,
  };
}

export function appearanceCookie(a: Appearance): string {
  return `${APPEARANCE_COOKIE}=${a.theme}.${a.accent}; Path=/; Max-Age=31536000; SameSite=Strict`;
}

export function resolvedTheme(choice: ThemeChoice, prefersDark: boolean): "light" | "dark" {
  return choice === "system" ? (prefersDark ? "dark" : "light") : choice;
}

export function themeClasses(a: Appearance, prefersDark: boolean): string[] {
  return [resolvedTheme(a.theme, prefersDark), `accent-${a.accent}`];
}

export function applyAppearance(root: HTMLElement, a: Appearance, prefersDark: boolean): void {
  root.classList.remove("light", "dark", ...ACCENT_NAMES.map((n) => `accent-${n}`));
  root.classList.add(...themeClasses(a, prefersDark));
}

function systemDark(): MediaQueryList | null {
  return typeof window.matchMedia === "function" ? window.matchMedia("(prefers-color-scheme: dark)") : null;
}

/** The current choice, the theme on screen, and a setter that saves and applies a new choice. */
export function useAppearance() {
  const [appearance, setState] = useState(() => readAppearance(document.cookie));
  const [prefersDark, setPrefersDark] = useState(() => systemDark()?.matches ?? false);
  useEffect(() => {
    const media = systemDark();
    const onMedia = () => setPrefersDark(media?.matches ?? false);
    const onChange = () => setState(readAppearance(document.cookie));
    media?.addEventListener("change", onMedia);
    window.addEventListener(CHANGED, onChange);
    return () => { media?.removeEventListener("change", onMedia); window.removeEventListener(CHANGED, onChange); };
  }, []);
  const setAppearance = useCallback((next: Appearance) => {
    document.cookie = appearanceCookie(next);
    applyAppearance(document.documentElement, next, systemDark()?.matches ?? false);
    window.dispatchEvent(new Event(CHANGED)); // the header's button and Settings stay in step
  }, []);
  return { appearance, resolved: resolvedTheme(appearance.theme, prefersDark), setAppearance };
}
```

Run: `cd web/app && npx vitest run src/app/appearance.test.ts`
Expected: PASS, 5 tests.

- [ ] **Step 4: Load the script from the bundle.** Create `web/app/vite.appearance.ts`:

```ts
// Puts src/boot/appearance-boot.js first in the interface page's <head> as a classic, blocking
// script loaded from a file of the bundle, so it runs before the stylesheet applies and the page
// policy (script-src 'self') allows it. The sketcher page does not get it.
import { readFileSync } from "node:fs";
import type { Plugin } from "vite";

const SOURCE = new URL("./src/boot/appearance-boot.js", import.meta.url);
const NAME = "appearance-boot.js";

export function appearanceBoot(): Plugin {
  let build = false;
  return {
    name: "qcw-appearance-boot",
    configResolved(config) { build = config.command === "build"; },
    buildStart() {
      if (build) this.emitFile({ type: "asset", name: NAME, source: readFileSync(SOURCE, "utf8") });
    },
    transformIndexHtml: {
      order: "post",
      handler(html, ctx) {
        if (ctx.filename.endsWith("sketcher.html")) return html;
        let src = "/src/boot/appearance-boot.js"; // the dev server serves the file itself
        if (ctx.bundle) {
          const asset = Object.values(ctx.bundle).find((f) => {
            const names = f as { names?: string[]; name?: string };
            return f.type === "asset" && (names.names ?? [names.name]).includes(NAME);
          });
          if (!asset) throw new Error(`${NAME} was not emitted`);
          src = `./${asset.fileName}`;
        }
        return { html, tags: [{ tag: "script", attrs: { src }, injectTo: "head-prepend" }] };
      },
    },
  };
}
```

In `web/app/vite.config.ts`, add `import { appearanceBoot } from "./vite.appearance";` and change the plugins to `plugins: [react(), tailwindcss(), appearanceBoot()]`. In `web/app/tsconfig.json`, add `"vite.appearance.ts"` to `include`.

- [ ] **Step 5: Make the bundle check require the script.** Add two tests to `web/app/src/test/bundleCheck.test.ts`. They use the file's existing imports:

```ts
function checkInterface(html: string): { status: number | null; out: string } {
  const dir = mkdtempSync(join(tmpdir(), "qcw-bundle-"));
  mkdirSync(join(dir, "assets"));
  writeFileSync(join(dir, "index.html"), html);
  writeFileSync(join(dir, "assets", "a.js"), 'console.log("a")');
  writeFileSync(join(dir, "assets", "appearance-boot-Ab12.js"), "(function(){})()");
  const r = spawnSync(process.execPath, [join(process.cwd(), "scripts", "check-bundle.mjs"), dir, "--interface"], { encoding: "utf8" });
  return { status: r.status, out: r.stdout + r.stderr };
}

describe("the interface page's start-up script", () => {
  it("passes a page that loads the appearance script first, as a classic script", () => {
    expect(checkInterface('<!doctype html><html><head><script src="./assets/appearance-boot-Ab12.js"></script>' +
      '<script type="module" crossorigin src="./assets/a.js"></script></head><body></body></html>').status).toBe(0);
  });
  it("fails a page without it, so the first paint would ignore the researcher's theme", () => {
    const r = checkInterface('<!doctype html><html><head><script type="module" src="./assets/a.js"></script></head><body></body></html>');
    expect([r.status, r.out]).toEqual([1, expect.stringContaining("does not load the appearance script first")]);
  });
});
```

In `web/app/scripts/check-bundle.mjs`, after the inline-style check for `index.html`, add:

```js
// The interface page (flag --interface) loads src/boot/appearance-boot.js first, as a classic
// script, so the researcher's theme and accent apply before the first paint (Plan 4c).
if (process.argv.includes("--interface")) {
  const first = html.match(/<script\b[^>]*>/i)?.[0] ?? "";
  const classic = /\bsrc="\.\/assets\/appearance-boot-[\w-]+\.js"/.test(first) && !/\btype="module"/.test(first);
  const sheet = html.search(/<link[^>]*rel="stylesheet"/i);
  if (!classic || (sheet !== -1 && html.indexOf(first) > sheet)) {
    problems.push("index.html does not load the appearance script first, as a classic script before the stylesheet");
  }
}
```

In `web/app/package.json`, change the build script to `"build": "tsc -p . && vite build && node scripts/check-bundle.mjs dist --interface"`. The editor's build runs the same check without the flag, because its demo page has no start-up script.

Run: `cd web/app && npx vitest run src/test/bundleCheck.test.ts && cd .. && npm run build && head -12 app/dist/index.html`
Expected: PASS, and the first element in `<head>` is `<script src="./assets/appearance-boot-<hash>.js"></script>`, followed by "bundle check passed".

- [ ] **Step 6: Write the failing Settings test.** Create `web/app/src/screens/AppearanceSettings.test.tsx`:

```tsx
import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it } from "vitest";
import { AppearanceSettings } from "./AppearanceSettings";

describe("the appearance settings", () => {
  it("applies the dark theme at once and saves it for this browser", async () => {
    document.cookie = "qcw_appearance=light.teal; Path=/";
    render(<AppearanceSettings />);
    await userEvent.setup().click(screen.getByRole("radio", { name: "Dark" }));
    expect(document.documentElement.classList.contains("dark")).toBe(true);
    expect(document.cookie).toContain("qcw_appearance=dark.teal");
  });

  it("applies an accent at once, from the keyboard", async () => {
    document.cookie = "qcw_appearance=light.teal; Path=/";
    render(<AppearanceSettings />);
    const user = userEvent.setup();
    screen.getByRole("radio", { name: "Teal" }).focus();
    await user.keyboard("{ArrowDown}");
    expect(screen.getByRole("radio", { name: "Blue" })).toHaveProperty("checked", true);
    expect(document.documentElement.classList.contains("accent-blue")).toBe(true);
  });
});
```

Run: `cd web/app && npx vitest run src/screens/AppearanceSettings.test.tsx`
Expected: FAIL, `./AppearanceSettings` does not exist.

- [ ] **Step 7: Write the Settings section.** Create `web/app/src/screens/AppearanceSettings.tsx`. It uses native radio buttons, so the arrow keys move between choices:

```tsx
// The theme and the accent colour (Plan 4c). Both apply at once and are kept in this browser, so
// each browser and computer keeps its own choice.
import { useAppearance, type ThemeChoice } from "../app/appearance";
import { ACCENT_NAMES, ACCENTS, type AccentName } from "../ui/tokens";

const THEME_LABEL: Record<ThemeChoice, string> = { light: "Light", dark: "Dark", system: "Follow the system setting" };
const ACCENT_LABEL: Record<AccentName, string> = { teal: "Teal", blue: "Blue", violet: "Violet", graphite: "Graphite" };

export function AppearanceSettings() {
  const { appearance, resolved, setAppearance } = useAppearance();
  return (
    <section className="mb-4 rounded-lg border border-border bg-surface p-4" aria-labelledby="appearance-title">
      <h2 id="appearance-title" className="mb-1">Appearance</h2>
      <p className="mb-3 text-xs text-muted-foreground">Changes apply at once and are kept in this browser.</p>
      <div className="flex flex-wrap gap-8">
        <fieldset>
          <legend className="mb-2 text-[11px] font-semibold tracking-[0.04em] text-head-foreground uppercase">Theme</legend>
          {(["light", "dark", "system"] as ThemeChoice[]).map((t) => (
            <label key={t} className="flex h-7 items-center gap-2">
              <input type="radio" name="appearance-theme" checked={appearance.theme === t}
                onChange={() => setAppearance({ ...appearance, theme: t })} />
              {THEME_LABEL[t]}
            </label>
          ))}
        </fieldset>
        <fieldset>
          <legend className="mb-2 text-[11px] font-semibold tracking-[0.04em] text-head-foreground uppercase">Accent colour</legend>
          {ACCENT_NAMES.map((a) => (
            <label key={a} className="flex h-7 items-center gap-2">
              <input type="radio" name="appearance-accent" checked={appearance.accent === a}
                onChange={() => setAppearance({ ...appearance, accent: a })} />
              {/* A swatch of the accent in the theme on screen; React sets it through the CSSOM. */}
              <span aria-hidden="true" className="size-3.5 rounded-sm border border-input"
                style={{ background: ACCENTS[a][resolved].accentSolid }} />
              {ACCENT_LABEL[a]}
            </label>
          ))}
        </fieldset>
      </div>
    </section>
  );
}
```

In `web/app/src/screens/SettingsScreen.tsx`, import it and render `<AppearanceSettings />` as the first child of the screen's fragment, above the settings form.

Run: `cd web/app && npx vitest run src/screens/AppearanceSettings.test.tsx src/screens/SettingsScreen.test.tsx`
Expected: PASS.

- [ ] **Step 8: Check the first paint by eye.** Run `npm run dev` in `web/app`, choose Dark and Violet in Settings, and reload with the cache disabled and the network throttled to "Slow 4G". The page shows the dark background from the first frame. Then choose Follow the system setting and switch the operating system's setting. The page follows it without a reload.

- [ ] **Step 9: Commit.**

```bash
git add web/app
git commit -m "Let the researcher choose light, dark or the system theme and one of four accents in Settings, kept in a cookie and applied before the first paint by a start-up script file"
```

---

### Task 3: The application shell

The header, side navigation, connection chips, shortcut dialog and signed-out panel take the Instrument layout. The connection chips use Radix's tooltip, which opens on hover and on keyboard focus and closes with Escape (WCAG 1.4.13), and which stays inside the window. The header gets a theme button. Lucide icons replace the hand-drawn icon set; each connection tone keeps its own icon shape.

**Files:**
- Create: `web/app/src/ui/icons.ts`, `web/app/src/ui/ConnectionBar.test.tsx`
- Modify: `web/app/src/app/Layout.tsx`, `web/app/src/ui/ConnectionBar.tsx`, `web/app/src/app/DemoControls.tsx`, `web/app/scripts/check-bundle.mjs` (`MAIN_JS_BUDGET`), `docs/decisions.md`
- Delete: `web/app/src/ui/Icon.tsx` (after Tasks 4 to 9 stop importing it; this task moves `Layout` and `ConnectionBar`, and Task 9 deletes the file)

**Interfaces:**
- Consumes: `worstTone`, `useConnectionViews` (Plan 4a); `useAppearance` (Task 2); `Button`, `Kbd`, `Tooltip*` (Task 1).
- Produces: `CONNECTION_ICON: Record<IconName, LucideIcon>` and `TONE_TEXT: Record<Tone, string>` from `src/ui/icons.ts`; the `ConnectionBar` contract is unchanged (`views` prop, `data-testid="connection-<key>"`).

- [ ] **Step 1: Write the failing tooltip test.** Create `web/app/src/ui/ConnectionBar.test.tsx`:

```tsx
import { createMemoryHistory, createRootRoute, createRouter, RouterProvider } from "@tanstack/react-router";
import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it } from "vitest";
import type { ConnectionView } from "../live/connection";
import { ConnectionBar } from "./ConnectionBar";

const VIEW: ConnectionView = { key: "service", name: "Workbench service", tone: "warning", icon: "sync",
  label: "Reconnecting", tooltip: "The window lost its link to the workbench service." } as ConnectionView;

function renderBar() {
  const root = createRootRoute({ component: () => <ConnectionBar views={[VIEW]} /> });
  const router = createRouter({ routeTree: root, history: createMemoryHistory() });
  render(<RouterProvider router={router} />);
}

describe("the connection chips", () => {
  it("show the name, the state label and an icon on every chip", async () => {
    renderBar();
    const chip = await screen.findByTestId("connection-service");
    expect(chip.textContent).toContain("Workbench service");
    expect(chip.textContent).toContain("Reconnecting");
    expect(chip.querySelector("svg")).not.toBeNull();
  });

  it("show the tooltip on keyboard focus and hide it again with Escape", async () => {
    renderBar();
    await screen.findByTestId("connection-service");
    const user = userEvent.setup();
    await user.tab();
    expect((await screen.findByRole("tooltip")).textContent).toBe(VIEW.tooltip);
    await user.keyboard("{Escape}");
    await waitFor(() => expect(screen.queryByRole("tooltip")).toBeNull());
  });
});
```

Run: `cd web/app && npx vitest run src/ui/ConnectionBar.test.tsx`
Expected: the second test FAILS, because the CSS tooltip has no `role="tooltip"` element that opens and closes.

- [ ] **Step 2: Write the icon map.** Create `web/app/src/ui/icons.ts`:

```ts
// The icons the workbench uses for connection states, from lucide-react. Each connection tone has
// its own shape, so the state reads without colour (spec section 3).
import { Check, KeyRound, RefreshCw, TriangleAlert, X, type LucideIcon } from "lucide-react";
import type { IconName, Tone } from "../live/connection";

export const CONNECTION_ICON: Record<IconName, LucideIcon> = {
  check: Check, sync: RefreshCw, alert: TriangleAlert, cross: X, key: KeyRound,
};

/** The text colour of each connection tone's icon and the header's lower edge. */
export const TONE_TEXT: Record<Tone, string> = {
  ok: "text-dot-ok", busy: "text-dot-busy", warning: "text-dot-warning", error: "text-dot-error",
};

export const TONE_EDGE: Record<Tone, string> = {
  ok: "border-b-dot-ok", busy: "border-b-dot-busy", warning: "border-b-dot-warning", error: "border-b-dot-error",
};
```

- [ ] **Step 3: Replace `web/app/src/ui/ConnectionBar.tsx`.**

```tsx
// The always-visible connection-state display (spec section 3): one chip for the link to the
// service and one for each compute target, each with colour, icon, text label and a tooltip that
// opens on hover and on keyboard focus and closes with Escape. The header's lower edge takes the
// colour of the worst state, so a problem is visible from anywhere on the page.
import { useQuery } from "@tanstack/react-query";
import { Link } from "@tanstack/react-router";
import { Tooltip, TooltipContent, TooltipProvider, TooltipTrigger } from "@/components/ui/tooltip";
import { cn } from "@/lib/utils";
import { useApi } from "../app/api-context";
import { serviceView, targetView, type ConnectionView, type Tone } from "../live/connection";
import { useLink } from "../live/LiveProvider";
import { CONNECTION_ICON, TONE_TEXT } from "./icons";

const RANK: Record<Tone, number> = { ok: 0, busy: 1, warning: 2, error: 3 };

export function worstTone(views: readonly ConnectionView[]): Tone {
  return views.reduce<Tone>((worst, v) => (RANK[v.tone] > RANK[worst] ? v.tone : worst), "ok");
}

function Chip({ view }: { view: ConnectionView }) {
  const Glyph = CONNECTION_ICON[view.icon];
  return (
    <Tooltip>
      <TooltipTrigger asChild>
        <Link to="/targets" data-testid={`connection-${view.key}`} data-tone={view.tone}
          className="inline-flex h-[26px] items-center gap-1.5 rounded-md border border-border bg-surface px-2.5 text-xs text-text2 no-underline hover:bg-head">
          <Glyph aria-hidden="true" className={cn("size-3.5", TONE_TEXT[view.tone])} strokeWidth={2.25} />
          <span className="text-foreground">{view.name}</span>
          <span aria-hidden="true">·</span>
          <span className="font-semibold">{view.label}</span>
        </Link>
      </TooltipTrigger>
      <TooltipContent side="bottom" align="end">{view.tooltip}</TooltipContent>
    </Tooltip>
  );
}

export function useConnectionViews(): ConnectionView[] {
  const api = useApi();
  const { link, lastHeard } = useLink();
  const targets = useQuery({ queryKey: ["targets"], queryFn: () => api.targets(), refetchInterval: 30_000 });
  return [serviceView(link, lastHeard), ...(targets.data ?? []).map((t) => targetView(t, link, lastHeard))];
}

export function ConnectionBar({ views }: { views: ConnectionView[] }) {
  return (
    <TooltipProvider>
      <nav className="flex flex-wrap items-center gap-1.5" aria-label="Connection state">
        {views.map((v) => <Chip key={v.key} view={v} />)}
      </nav>
    </TooltipProvider>
  );
}
```

If Plan 4b changed `useConnectionViews`, keep Plan 4b's body and change only the markup above.

Run: `cd web/app && npx vitest run src/ui/ConnectionBar.test.tsx src/invariants`
Expected: PASS.

- [ ] **Step 4: Replace the layout's markup.** In `web/app/src/app/Layout.tsx`, keep every hook, query, effect and handler as it is, and replace the imports of `Icon`, the `NAV` list, `Brand`, `ShortcutHelp`, `SignedOut` and the returned JSX with:

```tsx
import { FolderOpen, Keyboard, ListChecks, Moon, Plus, Server, Settings, ShieldCheck, Sun, type LucideIcon } from "lucide-react";
import { Button } from "@/components/ui/button";
import { Kbd } from "@/components/ui/kbd";
import { cn } from "@/lib/utils";
import { useAppearance } from "./appearance";
import { TONE_EDGE } from "../ui/icons";

/** The sections in the side navigation, in the order of the Instrument mockup. */
const NAV: { to: string; label: string; icon: LucideIcon }[] = [
  { to: "/jobs", label: "Jobs", icon: ListChecks },
  { to: "/projects", label: "Projects", icon: FolderOpen },
  { to: "/submit", label: "New job", icon: Plus },
  { to: "/targets", label: "Targets and queues", icon: Server },
  { to: "/approvals", label: "Approvals", icon: ShieldCheck },
  { to: "/settings", label: "Settings", icon: Settings },
];

function Brand() {
  return (
    <Link to="/jobs" aria-label={`${APP_NAME}, go to jobs`}
      className="flex items-center gap-2 text-sm font-semibold text-foreground no-underline">
      <svg viewBox="0 0 24 24" width="20" height="20" aria-hidden="true" fill="none" stroke="currentColor"
        strokeWidth="2" className="text-brand">
        <circle cx="12" cy="12" r="3" /><circle cx="5" cy="6" r="2" /><circle cx="19" cy="6" r="2" />
        <circle cx="12" cy="20" r="2" /><path d="M6.5 7.2 10 10.5M17.5 7.2 14 10.5M12 15v3" />
      </svg>
      <span>{APP_NAME}</span>
      <span className="text-xs font-normal text-muted-foreground">working name</span>
    </Link>
  );
}

function ThemeButton() {
  const { appearance, resolved, setAppearance } = useAppearance();
  const next = resolved === "dark" ? "light" : "dark";
  return (
    <Button variant="outline" size="icon" aria-label={`Switch to the ${next} theme`} title={`Switch to the ${next} theme`}
      onClick={() => setAppearance({ ...appearance, theme: next })}>
      {resolved === "dark" ? <Sun aria-hidden="true" /> : <Moon aria-hidden="true" />}
    </Button>
  );
}

function ShortcutHelp({ open, onClose }: { open: boolean; onClose: () => void }) {
  const ref = useRef<HTMLDialogElement>(null);
  useEffect(() => {
    if (open && !ref.current?.open) ref.current?.showModal();
    if (!open && ref.current?.open) ref.current.close();
  }, [open]);
  return (
    <dialog ref={ref} onClose={onClose} aria-labelledby="shortcut-title"
      className="m-auto w-[min(92vw,520px)] rounded-lg border border-input bg-surface p-5 text-foreground shadow-xl backdrop:bg-[rgb(0_0_0/0.45)]">
      <h2 id="shortcut-title" className="mb-3">Keyboard shortcuts</h2>
      <table className="rows">
        <tbody>
          {[...SHORTCUTS, ...TABLE_KEYS].map((s) => (
            <tr key={s.keys}><td><Kbd>{s.keys}</Kbd></td><td>{s.description}</td></tr>
          ))}
        </tbody>
      </table>
      <form method="dialog" className="mt-4 flex justify-end"><Button autoFocus variant="outline">Close</Button></form>
    </dialog>
  );
}

function SignedOut() {
  return (
    <section className="max-w-2xl rounded-lg border border-border bg-surface p-4" aria-labelledby="signed-out-title">
      <h1 id="signed-out-title" className="mb-2">Sign this browser in</h1>
      <p>This browser is not signed in to the workbench running on this computer. Open a terminal and run:</p>
      <pre className="my-3 rounded-md bg-head px-3 py-2"><code>qcw open</code></pre>
      <p>Run qcw open in a terminal. It opens a new tab that is signed in. Each tab has its own session key, so this tab stays signed out. Jobs keep running while a window is signed out.</p>
    </section>
  );
}
```

The `backdrop:` colour is a literal: the dialog's backdrop is a dimming layer, not text or a control.

The returned JSX of `Layout`:

```tsx
  return (
    <div className="flex h-screen flex-col">
      <a href="#main" className="sr-only focus:not-sr-only focus:fixed focus:top-2 focus:left-2 focus:z-50 focus:rounded-md focus:bg-surface focus:px-3 focus:py-1.5">
        Skip to the main content</a>
      <header className={cn("flex min-h-12 shrink-0 flex-wrap items-center gap-4 border-b-2 bg-surface px-4 py-1.5", TONE_EDGE[worstTone(views)])}>
        <Brand />
        {api.kind === "mock" && (
          <p className="rounded-md bg-standin-bg px-2 py-0.5 text-xs font-medium text-standin" role="note">Demonstration data: the mock
            service returns stored example results, and nothing is computed.</p>
        )}
        <div className="flex-1" />
        <ConnectionBar views={views} />
        <ThemeButton />
      </header>
      <div className="flex min-h-0 flex-1">
        <nav className="flex w-50 shrink-0 flex-col gap-0.5 overflow-y-auto border-r border-border bg-surface px-2 py-3" aria-label="Sections">
          <ul className="flex flex-col gap-0.5">
            {NAV.map((n) => (
              <li key={n.to}>
                <Link to={n.to} activeProps={{ "aria-current": "page" }}
                  className="flex h-8 items-center gap-2 rounded-md px-2.5 text-text2 no-underline hover:bg-head data-[status=active]:bg-brand-tint data-[status=active]:font-semibold data-[status=active]:text-brand">
                  <n.icon aria-hidden="true" className="size-4" />
                  <span className="flex-1">{n.label}</span>
                  {n.to === "/approvals" && waiting > 0 && (
                    <span className="rounded-full bg-review-bg px-1.5 text-xs font-semibold text-review">
                      <span className="sr-only">(</span>{waiting}<span className="sr-only">)</span></span>
                  )}
                </Link>
              </li>
            ))}
          </ul>
          <Button variant="ghost" className="mt-2 justify-start px-2.5" onClick={() => setHelp(true)}>
            <Keyboard aria-hidden="true" /> Shortcuts <Kbd>?</Kbd>
          </Button>
          {api.kind === "mock" && <Suspense fallback={null}><DemoControls /></Suspense>}
        </nav>
        <main id="main" tabIndex={-1} className="min-w-0 flex-1 overflow-auto px-6 py-5 outline-none">
          {link === "signed-out" ? <SignedOut /> : <Outlet />}
        </main>
      </div>
      <ShortcutHelp open={help} onClose={() => setHelp(false)} />
    </div>
  );
```

The Approvals item's accessible name stays "Approvals (2)": the brackets are in screen-reader-only text. TanStack Router puts `data-status="active"` on the link of the current page, which the classes use. In `DemoControls.tsx`, change `<details className="demo-controls">` to `<details className="mt-4 px-2.5 text-xs text-muted-foreground">`, the summary to `<summary className="cursor-pointer">`, and each `<button type="button">` to `<Button type="button" variant="outline" size="sm" className="mt-1.5 w-full justify-start">` with `import { Button } from "@/components/ui/button";`.

- [ ] **Step 5: Set the bundle budget from the measured size.** Run `cd web && npm run build`. If it fails with "the interface page loads N bytes of JavaScript, over its budget of 480000", set `MAIN_JS_BUDGET` in `web/app/scripts/check-bundle.mjs` to N rounded up to the next 10,000, plus 20,000. Replace the comment above it with: `/** The most JavaScript, in bytes, the interface page may load. It was 434 kB before the sketcher was added; the shared React chunk added a few kB; Plan 4c's Tailwind helpers, Radix Tooltip and lucide icons measured <N> bytes in all (docs/decisions.md), and the budget keeps 20 kB above that. */`. Run the build again.
Expected: "bundle check passed (interface <N> bytes ...)".

Add to the Plan 4c section of `docs/decisions.md`: `- **Bundle budget.** The interface page loaded <N> bytes of JavaScript after the design pass (453,191 before). Radix Tooltip with floating-ui accounts for about 53 kB, the class helpers for 29 kB and the icons for 7 kB. The budget is <budget> bytes; it still fails a build that pulls the sketcher's chunk into the interface page.` (the project lead approves the new figure; see "Decisions for the project lead".)

- [ ] **Step 6: Run the tests and look at the shell.** Run `cd web/app && npx vitest run && npm run e2e:mock`.
Expected: PASS. In `npm run dev`, check from the keyboard: the skip link appears on the first Tab, Tab reaches each chip and its tooltip opens and closes with Escape, the theme button switches the theme, `g j` and `?` work, and the shortcut dialog closes with Escape.

- [ ] **Step 7: Commit.**

```bash
git add web/app docs/decisions.md
git commit -m "Give the interface the Instrument shell: a 48 px header with connection chips whose tooltips open on focus and close with Escape, a theme button, a 200 px side navigation and lucide icons"
```

---

### Task 4: Shared pieces: badges, markings, layout parts and the keyboard table

Job-state badges become tone pills. Markings (stand-in, not a minimum, errors, cautions) become tinted boxes in their tone. The keyboard table gets the compact header, 36 px rows and the selected-row tint with its inset bar. A small set of layout parts lets Tasks 5 to 9 restyle screens by substitution. Every label and text stays the same.

**Files:**
- Create: `web/app/src/components/app/layout.tsx`, `web/app/src/ui/Badges.test.tsx`
- Modify: `web/app/src/ui/Badges.tsx`, `web/app/src/ui/RowTable.tsx`, `web/app/src/ui/Pager.tsx`, `web/app/src/styles/workbench.css`, `web/app/e2e/demo-path.spec.ts`

**Interfaces:**
- Consumes: Task 1's components and tokens.
- Produces:
  - from `src/ui/Badges.tsx`: `toneVariants`, `type StatusTone = "ok" | "busy" | "idle" | "warning" | "error" | "review" | "standin"`, `jobTone(job): StatusTone`, `StatusBadge({ tone, title?, icon?, children })`, `Marking({ as?: "div" | "p" | "ul", tone, role?, className?, children, ...data attributes })`, and the existing `StateBadge`, `Confirmed`, `NotMinimum`, `ProvisionalNote`, `GasPhaseNote`, `HoldList`, `StubNotice` and `ErrorNote` with unchanged props;
  - from `@/components/app/layout`: `Panel` (section props), `PanelForm` (form props), `PanelHead`, `PanelActions`, `Field({ label, hint?, className?, htmlFor?, children })`, `Hint({ as?: "p" | "span", className?, id?, role?, children })`, `Fieldset({ legend, className?, children, ...fieldset props })` and `Facts`;
  - the substitution table below, which Tasks 5 to 9 apply.

- [ ] **Step 1: Write the failing tone test.** Create `web/app/src/ui/Badges.test.tsx`:

```tsx
import { describe, expect, it } from "vitest";
import type { JobOut } from "../api/types";
import { jobTone } from "./Badges";

const job = (state: JobOut["state"], extra: Partial<JobOut> = {}) => ({ state, outcome: null, holds: [], ...extra }) as unknown as JobOut;

describe("the job-state tone", () => {
  it("gives each state its tone, a failed outcome the failed tone and an approval wait the review tone", () => {
    expect(["queued", "submitted", "running", "finished", "failed", "cancelled"].map((s) => jobTone(job(s as JobOut["state"]))))
      .toEqual(["idle", "busy", "busy", "ok", "error", "idle"]);
    expect(jobTone(job("finished", { outcome: "failed" } as Partial<JobOut>))).toBe("error");
    expect(jobTone(job("queued", { holds: [{ code: "awaiting_approval", message: "x" }] } as Partial<JobOut>))).toBe("review");
  });
});
```

Run: `cd web/app && npx vitest run src/ui/Badges.test.tsx`
Expected: FAIL, `jobTone` is not exported.

- [ ] **Step 2: Replace the markup in `web/app/src/ui/Badges.tsx`.** Keep the imports of labels, time formatting, `useLink` and `STUB_NOTICE`. Replace the `Icon` import and every component with:

```tsx
import { cva } from "class-variance-authority";
import { FlaskConical, TriangleAlert } from "lucide-react";
import type { HTMLAttributes, ReactNode } from "react";
import { Badge } from "@/components/ui/badge";
import { cn } from "@/lib/utils";

export type StatusTone = "ok" | "busy" | "idle" | "warning" | "error" | "review" | "standin";

export const toneVariants = cva("", { variants: { tone: {
  ok: "bg-ok-bg text-ok", busy: "bg-busy-bg text-busy", idle: "bg-idle-bg text-idle",
  warning: "bg-warning-bg text-warning", error: "bg-error-bg text-error", review: "bg-review-bg text-review",
  standin: "bg-standin-bg text-standin",
} satisfies Record<StatusTone, string> } });

const STATE_TONE: Record<JobOut["state"], StatusTone> = { queued: "idle", submitted: "busy", running: "busy",
  finished: "ok", failed: "error", cancelled: "idle" };

export function jobTone(job: JobOut): StatusTone {
  if (job.state === "finished" && job.outcome === "failed") return "error";
  if (job.state === "queued" && job.holds.some((h) => h.code === "awaiting_approval")) return "review";
  return STATE_TONE[job.state];
}

export function StatusBadge({ tone, title, icon, children }: { tone: StatusTone; title?: string; icon?: ReactNode; children: ReactNode }) {
  return (
    <Badge data-tone={tone} title={title}
      className={cn("h-[22px] gap-1.5 rounded-full border-transparent px-2 text-xs font-medium", toneVariants({ tone }))}>
      {icon ?? <span aria-hidden="true" className="size-1.5 rounded-full bg-current" />}{children}
    </Badge>
  );
}

export function StateBadge({ job }: { job: JobOut }) {
  return <StatusBadge tone={jobTone(job)} title={STATE_HELP[job.state]}>{jobStatusText(job)}</StatusBadge>;
}

/** A tinted box for a marking the researcher must see: stand-in data, not a minimum, errors, cautions. */
export function Marking({ as: As = "div", tone, role, className, children, ...rest }: {
  as?: "div" | "p" | "ul"; tone: StatusTone; role?: "note" | "status" | "alert"; className?: string; children: ReactNode;
} & Omit<HTMLAttributes<HTMLElement>, "role">) {
  return (
    <As role={role} className={cn("my-2 rounded-md border border-current/25 px-3 py-2 [&_p]:mt-1 [&_p]:text-foreground", toneVariants({ tone }), className)}
      {...rest}>{children}</As>
  );
}

/** When the job's state was last confirmed; marked stale when it is not current. */
export function Confirmed({ job, now }: { job: JobOut; now: number }) {
  const { link } = useLink();
  const stale = !job.confirmed_current || (link !== "open" && !["finished", "failed", "cancelled"].includes(job.state));
  return (
    <span className={cn("inline-flex items-center gap-1 text-xs", stale ? "font-semibold text-warning" : "text-muted-foreground")}
      title={`Last confirmed ${formatLocal(job.last_confirmed_at)}`}>
      {stale && <TriangleAlert aria-hidden="true" className="size-3.5" />}{stale ? "last known, " : ""}{formatAgo(job.last_confirmed_at, now)}
    </span>
  );
}

export function NotMinimum({ count }: { count: number | null }) {
  return (
    <Marking tone="error" role="note">
      <strong>{notMinimumLabel(count)}</strong>
      <p>{NOT_MINIMUM_HELP}</p>
    </Marking>
  );
}

export function ProvisionalNote({ keys }: { keys: readonly string[] }) {
  if (keys.length === 0) return null;
  return <p className="my-1 text-xs text-warning">{provisionalLine(keys)}</p>;
}

export function GasPhaseNote() {
  return <p className="my-1 text-xs text-muted-foreground">{GAS_PHASE}</p>;
}

export function HoldList({ job }: { job: JobOut }) {
  if (job.holds.length === 0) return null;
  return (
    <ul className="my-2 list-disc pl-5" aria-label="Why the job waits">
      {job.holds.map((h) => (
        <li key={h.code}><strong>{HOLD_LABEL[h.code]}:</strong> {h.message}</li>
      ))}
    </ul>
  );
}

/** The label on every result from the stub engine (spec: stand-in data is never reported). */
export function StubNotice() {
  return (
    <Marking as="p" tone="standin" role="note" data-testid="stub-notice" className="flex items-center gap-2 font-medium">
      <FlaskConical aria-hidden="true" className="size-4 shrink-0" /><strong>{STUB_NOTICE}</strong>
    </Marking>
  );
}

export function ErrorNote({ error }: { error: unknown }) {
  if (!error) return null;
  return <Marking as="p" tone="error" role="alert">{(error as Error).message}</Marking>;
}
```

The awaiting-approval badge moves from the warning tone to the review tone (violet), as the mockup shows. Its text and title do not change.

- [ ] **Step 3: Write the layout parts.** Create `web/app/src/components/app/layout.tsx`:

```tsx
// The workbench's layout parts, so each screen gets the same panels, fields and hints (Plan 4c).
import type { ComponentProps, ReactNode } from "react";
import { cn } from "@/lib/utils";

const PANEL = "mb-4 rounded-lg border border-border bg-surface p-4";

export function Panel({ className, ...props }: ComponentProps<"section">) {
  return <section className={cn(PANEL, className)} {...props} />;
}

export function PanelForm({ className, ...props }: ComponentProps<"form">) {
  return <form className={cn(PANEL, className)} {...props} />;
}

export function PanelHead({ className, ...props }: ComponentProps<"div">) {
  return <div className={cn("mb-3 flex flex-wrap items-center gap-3", className)} {...props} />;
}

export function PanelActions({ className, ...props }: ComponentProps<"div">) {
  return <div className={cn("ml-auto flex flex-wrap items-center gap-2", className)} {...props} />;
}

/** A labelled control: the label's text, the control, and an optional hint inside the label. */
export function Field({ label, hint, className, htmlFor, children }: {
  label: ReactNode; hint?: ReactNode; className?: string; htmlFor?: string; children: ReactNode;
}) {
  return (
    <label htmlFor={htmlFor} className={cn("my-2 flex flex-col gap-1", className)}>
      <span className="font-medium text-foreground">{label}</span>
      {children}
      {hint && <span className="text-xs text-muted-foreground">{hint}</span>}
    </label>
  );
}

export function Hint({ as: As = "p", className, ...props }: { as?: "p" | "span" } & ComponentProps<"p">) {
  return <As className={cn("my-0.5 text-xs text-muted-foreground", className)} {...props} />;
}

export function Fieldset({ legend, className, children, ...props }: { legend: ReactNode } & ComponentProps<"fieldset">) {
  return (
    <fieldset className={cn("my-3 rounded-md border border-border px-3 pt-1 pb-3", className)} {...props}>
      <legend className="px-1 text-[11px] font-semibold tracking-[0.04em] text-head-foreground uppercase">{legend}</legend>
      {children}
    </fieldset>
  );
}

export function Facts({ className, ...props }: ComponentProps<"dl">) {
  return <dl className={cn("my-2 grid grid-cols-[max-content_1fr] gap-x-4 gap-y-1 [&_dt]:text-muted-foreground [&_dd]:m-0", className)} {...props} />;
}
```

**Substitution table for Tasks 5 to 9.** Apply each row to the screen files the task names. Keep every prop, `id`, `aria-*`, `role`, `data-testid`, handler and text as it is.

| Before | After |
|---|---|
| `<section className="panel" …>` | `<Panel …>` |
| `<form className="panel" …>` | `<PanelForm …>` |
| `<div className="panel-head">` | `<PanelHead>` |
| `<div className="actions">` in a panel head | `<PanelActions>` |
| `<label className="field"><span>X</span>CONTROL<span className="hint">H</span></label>` | `<Field label="X" hint="H">CONTROL</Field>` (keep `htmlFor` where the label has one) |
| `<label className="field"><span>X</span>CONTROL</label>` | `<Field label="X">CONTROL</Field>` |
| `<p className="hint">` / `<span className="hint">` | `<Hint>` / `<Hint as="span">` |
| `className="hint tone-error"` / `"hint tone-warning"` | `<Hint className="text-error">` / `<Hint className="text-warning">` |
| `<p className="note">` | `<Hint>` |
| `<p className="note provisional">` | `<p className="my-1 text-xs text-warning">` |
| `<p className="empty">` | `<p className="text-muted-foreground">` |
| `<fieldset><legend>L</legend>` | `<Fieldset legend="L">` |
| `<dl className="facts">` | `<Facts>` |
| `<p className="marking tone-warning" role=R>` (also `ul`, `div`) | `<Marking as="p" tone="warning" role=R>` |
| `<p className="marking tone-error" role=R>` | `<Marking as="p" tone="error" role=R>` |
| `<dd className="tone-error">` / `<td className="tone-error">` | `className="text-error"` |
| `<button className="primary" …>` | `<Button …>` |
| `<button type="button" …>` with no class | `<Button type="button" variant="outline" …>` |
| `<button type="button" className="danger" …>` | `<Button type="button" variant="destructive" …>` |
| `<Link … className="button-link">` | `<Button asChild variant="outline"><Link …>…</Link></Button>` |
| `<input>` for text, numbers or dates | `<Input>` (`className="mono"` becomes `className="font-mono"`) |
| `<input type="checkbox">` / `type="radio"` / `type="file"` | unchanged; the base styles colour them |
| `<textarea>` | `<Textarea>` |
| `<select>` without `multiple` | `<NativeSelect>`, with `<NativeSelectOption>` for each `<option>` |
| `<select multiple>` | unchanged, with `className="w-full rounded-md border border-input bg-surface p-1"` |
| `style={{ width: "6em" }}` | `className="w-24"` |
| `<label style={{ display: "flex" }}>` | `<label className="flex items-center gap-2">` |
| `<label className="field" style={{ flexDirection: "row", alignItems: "flex-start" }}>` | `<label className="my-2 flex items-start gap-2">` |
| `<span className={`badge tone-${view.tone}`}><Icon name={view.icon} /> {view.label}</span>` | `<StatusBadge tone={view.tone} icon={<Glyph aria-hidden="true" className="size-3.5" />}>{view.label}</StatusBadge>` with `const Glyph = CONNECTION_ICON[view.icon]` |
| `<div className="grid-2">` | `<div className="grid grid-cols-[repeat(auto-fit,minmax(340px,1fr))] gap-4">` |
| `<div className="filters">` | `<div className="flex flex-wrap items-center gap-3">` |

Imports for a substituted file: `import { Button } from "@/components/ui/button";`, `import { Input } from "@/components/ui/input";`, `import { Textarea } from "@/components/ui/textarea";`, `import { NativeSelect, NativeSelectOption } from "@/components/ui/native-select";`, `import { Facts, Field, Fieldset, Hint, Panel, PanelActions, PanelForm, PanelHead } from "@/components/app/layout";` and `Marking`/`StatusBadge` from `../ui/Badges`. Import only what the file uses (`noUnusedLocals`).

- [ ] **Step 4: Replace the keyboard table's markup.** In `web/app/src/ui/RowTable.tsx`, keep the `Column` type, the props, `focusRow`, `keyDown` and the empty case, and replace the returned table:

```tsx
import { cn } from "@/lib/utils";
// ...
  return (
    <div className="overflow-x-auto rounded-lg border border-border bg-surface">
      <table className="w-full border-collapse text-[13px]" aria-label={label}>
        <thead>
          <tr className="h-8 bg-head">
            {columns.map((c) => (
              <th key={c.header} scope="col"
                className={cn("px-3 text-left text-[11px] font-semibold tracking-[0.04em] whitespace-nowrap text-head-foreground uppercase", c.className)}>
                {c.header}</th>
            ))}
          </tr>
        </thead>
        <tbody ref={body}>
          {rows.map((row, index) => (
            <tr key={rowKey(row)} tabIndex={index === current ? 0 : -1}
              className={cn("h-9 border-t border-row-line text-text2 outline-none hover:bg-head/60",
                "focus:bg-brand-tint focus:shadow-[inset_3px_0_0_var(--accent)]", onOpen && "cursor-pointer")}
              onFocus={() => setActive(index)} onKeyDown={(e) => keyDown(row, index, e)}
              onDoubleClick={onOpen ? () => onOpen(row) : undefined}>
              {columns.map((c, i) => (
                <td key={c.header} className={cn("px-3 py-1 align-middle", i === 0 && "font-medium text-foreground", c.className)}>{c.cell(row)}</td>
              ))}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
```

The focused row carries the tint and the 3 px accent bar, which is its focus indicator: the accent reaches 4.5:1 on the tint. A click focuses the row, so the last row clicked is the selected row.

In `web/app/src/ui/Pager.tsx`, change the two buttons to `<Button type="button" variant="outline" size="sm" …>`, the status span to `<span role="status" className="text-xs text-muted-foreground">`, and the nav to `<nav className="my-2 flex flex-wrap items-center gap-3" aria-label={label}>`.

- [ ] **Step 5: Restyle the remaining shared classes.** In `web/app/src/styles/workbench.css`, delete the rules for `.app`, `.app-header` and its `edge-*` variants, `.brand`, `.brand-mark`, `.working-name`, `.demo-banner`, `.connection-bar`, `.chip`, `.chip-name`, `.chip-label`, `.tooltip`, `.tone-*`, `.app-body`, `.sidebar`, `.link-button`, `.demo-controls`, `main`, `.badge`, `.confirmed`, `.marking`, `.note`, `.holds` and `.skip`. Replace the `table.rows` rules with the compact look, for the static tables of results:

```css
table.rows { border-collapse: collapse; width: 100%; font-size: 13px; }
table.rows th { height: 32px; padding: 0 12px; text-align: left; background: var(--head); color: var(--head-text);
  font-size: 11px; font-weight: 600; letter-spacing: 0.04em; text-transform: uppercase; white-space: nowrap; }
table.rows td { height: 36px; padding: 4px 12px; border-top: 1px solid var(--row-line); color: var(--text2); vertical-align: middle; }
td.num, th.num { text-align: right; font-variant-numeric: tabular-nums; }
td.num { font-family: var(--font-code); font-size: 12px; }
```

- [ ] **Step 6: Change the one browser-test locator that names a class.** In `web/app/e2e/demo-path.spec.ts`, the state badge no longer has the class `badge`; it is the shadcn Badge, which carries `data-slot="badge"`. Change the line to:

```ts
  await expect(page.locator('[data-slot="badge"]', { hasText: "Finished" })).toBeVisible({ timeout: 30_000 });
```

- [ ] **Step 7: Run the tests.**

Run: `cd web/app && npx vitest run && npm run typecheck && npm run e2e:mock`
Expected: PASS. The invariants pass unchanged, including "A dropped connection never marks a job as failed" (it finds "Running" and "last known, ").

- [ ] **Step 8: Commit.**

```bash
git add web/app
git commit -m "Show job states as tone pills, markings as tinted boxes in their tone and tables with the compact header and a tinted selected row, and add the shared layout parts"
```

---

### Task 5: The job list and the job page

**Files:**
- Modify: `web/app/src/screens/JobsScreen.tsx`, `web/app/src/screens/JobScreen.tsx`, `web/app/src/styles/workbench.css`

**Interfaces:**
- Consumes: Task 4's parts and substitution table; `pageSummary` from `../ui/Pager`.
- Produces: no new names.

- [ ] **Step 1: Lay out the job list as in the mockup.** In `JobsScreen`, replace the returned JSX. The page title, the summary, the search field and the New job button form one row, and the table follows in its own card:

```tsx
import { Link } from "@tanstack/react-router";
import { Search } from "lucide-react";
import { Button } from "@/components/ui/button";
import { Pager, pageSummary } from "../ui/Pager";
// ...
  return (
    <section aria-labelledby="jobs-title" className="flex flex-col gap-4">
      <div className="flex flex-wrap items-center gap-3">
        <h1 id="jobs-title">Jobs</h1>
        {jobs.data && <span className="text-muted-foreground">{pageSummary({ total: jobs.data.total,
          offset: jobs.data.offset, count: jobs.data.items.length }, "jobs")}</span>}
        <div className="flex-1" />
        <label className="flex h-8 w-72 items-center gap-1.5 rounded-md border border-input bg-surface px-2.5 text-muted-foreground focus-within:outline-2 focus-within:outline-offset-2 focus-within:outline-ring">
          <Search aria-hidden="true" className="size-3.5 shrink-0" />
          <span className="sr-only">Search</span>
          <input id="job-search" type="search" value={text} onChange={(e) => setText(e.target.value)}
            placeholder="molecule, formula such as CH4O, or job ID"
            className="w-full min-w-0 bg-transparent text-foreground outline-none placeholder:text-muted-foreground" />
        </label>
        <Button asChild><Link to="/submit">New job</Link></Button>
      </div>
      <fieldset className="flex flex-wrap items-center gap-2">
        <legend className="float-left mr-2 text-[11px] font-semibold tracking-[0.04em] text-head-foreground uppercase">Show states</legend>
        {STATES.map((s) => (
          <label key={s} className="inline-flex h-7 cursor-pointer items-center gap-1.5 rounded-full border border-input bg-surface px-2.5 text-xs text-text2 has-[:checked]:border-brand has-[:checked]:bg-brand-tint has-[:checked]:text-brand">
            <input type="checkbox" className="size-3.5" checked={states.includes(s)} onChange={() => toggle(s)} /> {STATE_LABEL[s]}
          </label>
        ))}
      </fieldset>
      <ErrorNote error={jobs.error} />
      <JobTable jobs={jobs.data?.items ?? []} label="Jobs" />
      <Pager page={jobs.data} noun="jobs" label="Pages of jobs" onOffset={setOffset} />
    </section>
  );
```

The search field keeps its accessible name "Search" in screen-reader text, so `getByRole("searchbox")` and the `/` shortcut (which focuses `#job-search`) work as before; the focus indicator is drawn on the field's frame. The New job button is a second route to `/submit`, beside the navigation item and the `n` shortcut.

In `JobTable`, give the calculation column a monospace method: change its cell to `(j) => <>{TASK_LABEL[j.task]}, <span className="font-mono text-xs">{j.method}/{j.basis}</span></>`, and the submitted column's span to `className="text-muted-foreground"`.

- [ ] **Step 2: Restyle the job page.** Apply the substitution table to `JobScreen.tsx`. Then:
- In `Tabs`, change the tab list to `<div role="tablist" className="mt-1 mb-3 flex gap-1 border-b border-border" aria-label="Result views">`. Give each tab button `className="relative -mb-px h-9 border-b-2 border-transparent px-3 text-text2 hover:text-foreground aria-selected:border-brand aria-selected:font-semibold aria-selected:text-foreground"`. The keyboard handler stays as it is.
- Give the page head's title row `<h1 id="job-title" className="mr-1">`.
- Wrap the job folder in `<dd className="mono break-all">`.
- In `Schedule`, put the two rows of controls in `<div className="flex flex-wrap items-end gap-2">` and the priority field in `<Input type="number" className="w-24" …>`.

- [ ] **Step 3: Remove the rules the two screens no longer use.** In `workbench.css`, delete `.panel`, `.panel-head`, `.grid-2`, `.filters`, `.pager`, `.tabs` and the `button`, `input`, `select`, `textarea`, `label`, `.field`, `.hint` and `fieldset` rules only after Tasks 6 to 9 have stopped using them. In this task, delete only `.tabs` and `.search`.

- [ ] **Step 4: Run the tests and check by eye.**

Run: `cd web/app && npx vitest run src/screens && npm run e2e:mock`
Expected: PASS. In `npm run dev`, open the jobs list. Tab reaches the search field, the New job button and the state filters, then enters the table. In the table the arrow keys move the tinted row, and Enter opens a job. On the job page, the arrow keys move between the result tabs.

- [ ] **Step 5: Commit.**

```bash
git add web/app
git commit -m "Lay out the job list and the job page in the Instrument style, with the search beside the page title and the result views as line tabs"
```

---

### Task 6: The result views

**Files:**
- Modify: `web/app/src/results/ResultPanels.tsx`, `web/app/src/results/SpectrumView.tsx`, `web/app/src/structure/StructureSlot.tsx`, `web/app/src/styles/workbench.css`

**Interfaces:**
- Consumes: Task 4's parts and substitution table.
- Produces: no new names.

- [ ] **Step 1: Show the result summary as figures.** In `ResultSummaryPanel`, replace `<dl className="facts">` with `<dl className="my-3 grid grid-cols-[repeat(auto-fill,minmax(13rem,1fr))] gap-x-4 gap-y-3">`. Wrap each `<dt>…</dt><dd>…</dd>` pair, including the pairs inside fragments, in a `<div>`. Give each `dt` `className="text-[11px] text-muted-foreground"` and each `dd` that has `className="mono"` `className="m-0 font-mono text-[15px] font-medium text-foreground"`. Where a `dd` carries a note after the value, such as " (a correction to E)" or " (absolute, includes E)", put the note in `<span className="block font-sans text-xs font-normal text-muted-foreground">`. The text stays the same, so "Gibbs energy G" and "Electronic energy" are found as before.

Apply the substitution table to the rest of `ResultPanels.tsx`. The methods paragraph keeps `data-testid="methods-paragraph"` and gets `className="methods rounded-md bg-head px-3 py-2 leading-relaxed"`. The export buttons in `<p className="actions">` become `<div className="flex flex-wrap gap-2">` with outline buttons.

- [ ] **Step 2: Restyle the spectrum and the structure.** Apply the substitution table to `SpectrumView.tsx` (its controls, its two tables of modes and matches, and the download buttons). In `workbench.css`, replace the `.spectrum`, `.legend` and `.structure` rules with:

```css
.spectrum svg { width: 100%; height: auto; background: var(--surface); border: 1px solid var(--border); border-radius: 8px; }
.spectrum .axis { stroke: var(--control); }
.spectrum .tick { fill: var(--muted); font-size: 11px; font-family: var(--font-ui); }
.spectrum .curve { stroke: var(--accent); fill: none; stroke-width: 2; }
.spectrum .stick { stroke: var(--accent); stroke-width: 2; }
.spectrum .measured { stroke: var(--error); stroke-width: 1.5; stroke-dasharray: 4 3; }
.spectrum .trace { stroke: var(--ok); fill: none; stroke-width: 1.2; }
.legend { display: flex; gap: 14px; font-size: 12px; color: var(--muted); margin: 6px 0; flex-wrap: wrap; }
.structure svg { background: var(--surface); border: 1px solid var(--border); border-radius: 8px; touch-action: none; cursor: grab; max-width: 100%; height: auto; }
.structure .bond { stroke: var(--muted); stroke-width: 5; stroke-linecap: round; }
.structure .atom { stroke: var(--text); stroke-width: 1; }
.structure .atom-label { font-size: 11px; fill: #ffffff; font-weight: 600; pointer-events: none; font-family: var(--font-ui); }
.structure .atom-label.dark { fill: #0f172a; }
```

The axis is `control`, which reaches 3:1, and the curve is the accent colour, as in the mockup. The atom labels keep their fixed colours, because they are drawn on the element colours, whatever the theme. In `StructureSlot.tsx`, apply the substitution table to the caption (`<figcaption … className="hint">` becomes `className="mt-1 text-xs text-muted-foreground"`).

- [ ] **Step 3: Run the tests and check by eye.**

Run: `cd web/app && npx vitest run && npm run e2e:mock`
Expected: PASS, including the invariants "Every export of a stand-in result carries the stand-in label", "A structure that is not a minimum is never presented as a minimum" and "Thermochemistry is shown only for a result that is a minimum". In `npm run dev`, open the water result and its four views in both themes. The stand-in label shows above the tabs in every view; turn the structure with the arrow keys.

- [ ] **Step 4: Commit.**

```bash
git add web/app
git commit -m "Show result figures in monospace tiles, draw the IR spectrum in the accent colour and restyle the structure, export and provenance views"
```

---

### Task 7: The new-job form

The form includes Plan 4b's molecule sources, PubChem lookup, method picker and sketcher dialog.

**Files:**
- Modify: `web/app/src/screens/SubmitScreen.tsx`, `web/app/src/submit/MoleculeSources.tsx`, `web/app/src/submit/MethodPicker.tsx`, `web/app/src/submit/SketchDialog.tsx`, `web/app/src/styles/workbench.css`

**Interfaces:**
- Consumes: Task 4's parts and substitution table.
- Produces: no new names.

- [ ] **Step 1: Restyle the form.** Apply the substitution table to the four files. Then:
- In `SubmitScreen`, give each `MoleculeRow` fieldset `<Fieldset legend={`Molecule ${index + 1}`} className="bg-background/40">`. Show the input-kind radios as a segmented row: `<div className="my-2 inline-flex rounded-md border border-input p-0.5" role="radiogroup" aria-label=…>` with each `label` as `className="flex h-7 items-center gap-1.5 rounded px-2.5 has-[:checked]:bg-brand-tint has-[:checked]:font-medium has-[:checked]:text-brand"`. The native radio inside each label stays, so the arrow keys and the existing tests work.
- Show each calculation choice as a selectable card: `<label key={t} className="my-1.5 flex items-start gap-2 rounded-md border border-border p-2.5 has-[:checked]:border-brand has-[:checked]:bg-brand-tint">` with the radio first, then `<span><strong>{TASK_LABEL[t]}</strong><br /><Hint as="span">{TASK_HELP[t]}</Hint></span>`.
- Put the problems list in `<Marking as="ul" tone="error" role="alert" className="list-disc pl-8">`.
- Put the Submit button in a footer: `<div className="mt-4 flex items-center gap-3 border-t border-border pt-4"><Button disabled={submit.isPending}>Submit</Button></div>`. Its accessible name stays "Submit".
- In `MoleculeSources`, lay out the file input, the Draw it button and the lookup as `<div className="my-2 flex flex-wrap items-center gap-2">` rows. The lookup notice stays a `role="note"` paragraph with its id, now `<Hint id={`${ids.name}-notice`} role="note">`. The lookup button is `<Button type="button" variant="outline" …>`, with its `aria-busy` and its text unchanged.
- In `MethodPicker`, the method select becomes `<NativeSelect id={ids.method} …>` inside its `Field`. The basis input with its datalist becomes `<Input id={ids.basis} list={ids.bases} className="font-mono" …>`. The caveat stays a `Marking` in the warning tone with `role="note"`.
- In `SketchDialog`, change the dialog's class to `className="m-auto w-[min(96vw,940px)] rounded-lg border border-input bg-surface p-5 text-foreground shadow-xl backdrop:bg-[rgb(0_0_0/0.45)]"` and the iframe's to `className="block h-[60vh] w-full rounded-md border border-input bg-surface"`. The buttons become `<Button>` (Use this structure) and `<Button variant="outline">` (Cancel). The iframe's `sandbox="allow-scripts"`, `src` and `title` do not change. The sketcher page keeps its own stylesheet, so Ketcher's look inside the frame does not change.
- In `workbench.css`, delete `.sources`, `.sources .lookup`, `.dialog`, `.dialog::backdrop`, `.dialog.sketch` and `.dialog.sketch iframe`.

- [ ] **Step 2: Run the tests.**

Run: `cd web/app && npx vitest run src/submit src/screens src/invariants && npm run e2e:mock`
Expected: PASS. `MethodPicker.test.tsx` and `MoleculeSources.test.tsx` find the method select by its label "Method" and the lookup by its text, which are unchanged. The browser path finds "Name", "SMILES", the "Target" combobox with the value `stub`, and "Submit".

- [ ] **Step 3: Check by eye and from the keyboard.** Fill the form from the keyboard alone. Tab moves through the project, the molecule fields, the sources, the calculation cards (the arrow keys move between them), the method, the target, the device, the start time and Submit. Open the sketcher: focus moves into the dialog, and Escape closes it.

- [ ] **Step 4: Commit.**

```bash
git add web/app
git commit -m "Restyle the new-job form with segmented input choices, calculation cards, the method picker and the sketcher dialog in the Instrument style"
```

---

### Task 8: Projects, a project and a job set

**Files:**
- Modify: `web/app/src/screens/ProjectsScreen.tsx`, `web/app/src/screens/ProjectScreen.tsx`, `web/app/src/screens/SetScreen.tsx`

**Interfaces:**
- Consumes: Task 4's parts and substitution table.
- Produces: no new names.

- [ ] **Step 1: Restyle the three screens.** Apply the substitution table. Then:
- In `ProjectsScreen`, the folder column's cell is `<span className="font-mono text-xs">{p.path}</span>`. The "Create the project" and "Add an existing project" forms are two `PanelForm`s in the two-column grid, each with its submit `Button` at the end.
- In `ProjectScreen`, the head's actions are `<Button asChild variant="outline"><Link to="/submit" search={{ project: projectId }}>New job in this project</Link></Button>` and `<Button type="button" variant="outline" onClick={() => archive.mutate()} disabled={archive.isPending}>Export the project (ZIP)</Button>`. The path is `<Hint className="font-mono">{p.path}</Hint>`. The demonstration note keeps `role="note"` as a `<Hint role="note">`.
- In `SetScreen`, the units select becomes a `NativeSelect` inside `<label className="flex items-center gap-2">Units …</label>`. The energy tables keep `className="rows"`. The note cells keep the error colour for "NOT A MINIMUM" with `className="text-error"`. The cancel button is `<Button type="button" variant="destructive">Cancel the set</Button>`.

- [ ] **Step 2: Run the tests.**

Run: `cd web/app && npx vitest run src/screens && npm run e2e:mock`
Expected: PASS. The browser path creates a project with "Create the project" and opens "New job in this project".

- [ ] **Step 3: Commit.**

```bash
git add web/app
git commit -m "Restyle the project list, the project page with its export and the job-set energy tables"
```

---

### Task 9: Approvals, targets and queues, and settings

**Files:**
- Modify: `web/app/src/screens/ApprovalsScreen.tsx`, `web/app/src/screens/TargetsScreen.tsx`, `web/app/src/screens/SettingsScreen.tsx`, `web/app/src/screens/StartMode.tsx`, `web/app/src/screens/Licences.tsx`, `web/app/src/styles/workbench.css`
- Delete: `web/app/src/ui/Icon.tsx`

**Interfaces:**
- Consumes: Task 4's parts and substitution table; `CONNECTION_ICON` (Task 3).
- Produces: no new names.

- [ ] **Step 1: Restyle the screens.** Apply the substitution table. Then:
- In `ApprovalsScreen`, the waiting table keeps `className="rows"`. Each row's Approve is `<Button size="sm">` and Reject is `<Button size="sm" variant="destructive">`, with their `autoFocus` and handlers unchanged.
- In `TargetsScreen`, each target's head shows `<h2>` with the target's name and its `StatusBadge` from the substitution table. The run-window textarea is `<Textarea className="font-mono" rows={3} …>`.
- In `SettingsScreen`, the notification checkboxes are `<label className="flex items-center gap-2">` rows, and the email fields use the two-column grid. The lookup notice keeps `data-testid="lookup-notice"` as `<Hint data-testid="lookup-notice">`. The rebuilding marking keeps `data-testid="rebuilding-index"` and `role="status"` as a `Marking` in the warning tone.
- In `StartMode`, each choice is a selectable card like the calculation cards in Task 7. The boot-command box keeps `data-testid="boot-command"`, `role="note"` and its `id` as `<Marking tone="warning" role="note" id={note} data-testid="boot-command">`, with the command in `<code className="mono rounded bg-surface px-1.5 py-0.5">`.
- In `Licences`, the bundled-component box keeps `data-testid="bundled-component"` as a `Marking` in the warning tone with `role="note"`. The licence text and the list keep their contents, with `className="mono max-h-96 overflow-auto text-xs whitespace-pre-wrap"` and `className="mono max-h-96 overflow-auto pl-5 text-xs"`.

- [ ] **Step 2: Remove what no screen uses.** Run `grep -rn "Icon\b\|from \"../ui/Icon\"\|from \"./Icon\"" web/app/src --include=*.tsx`. Expected: no import of `ui/Icon`. Delete `web/app/src/ui/Icon.tsx`. Then, for each selector left in `workbench.css`, run `grep -rn "<class name>" web/app/src --include=*.tsx`, and delete every rule whose class no file uses. The file should then hold only `.mono`, `table.rows`, `td.num`/`th.num`, `.methods`, `.licence-text`, `.licence-list`, `.stub-notice` (if still used), `.spectrum`, `.legend` and `.structure`. Change its opening comment to say so.

- [ ] **Step 3: Run the tests.**

Run: `cd web/app && npx vitest run && npm run typecheck && npm run e2e:mock`
Expected: PASS, including `ApprovalsScreen.test.tsx`, `TargetsScreen.test.tsx`, `SettingsScreen.test.tsx` (the start-mode radios and the lookup checkbox's `.checked`) and `Licences.test.tsx`.

- [ ] **Step 4: Commit.**

```bash
git add web/app
git commit -m "Restyle approvals, targets and queues, and settings with its start mode and licence list, and remove the old icon set and the unused rules"
```

---

### Task 10: The 3D editor's panels

The editor (`web/editor`) already uses the theme variables (Task 1). This task matches its panels to the Instrument controls. Its class names, its keyboard behaviour and its 3D view's colours (the service's palette) do not change, so `MoleculeEditor.test.tsx`'s check of `className` `qcw-error` still holds.

**Files:**
- Modify: `web/editor/src/ui/editor.css`, `web/editor/demo/demo.css`

**Interfaces:**
- Consumes: the Task 1 variables.
- Produces: no new names.

- [ ] **Step 1: Restyle the panels.** In `editor.css`, make these changes:
- `.qcw-status`: set `font-size: 12px` and `padding: 6px 12px`.
- `.qcw-output`: set `font-size: 12px` and `padding: 6px 12px`.
- `.qcw-commandline`: set `padding: 8px 12px`.
- `.qcw-commandline input`: set `height: 32px; border-radius: 6px; padding: 0 10px; background: var(--background);`.
- `.qcw-keys`: set `border-radius: 8px; padding: 16px; box-shadow: 0 8px 24px rgb(0 0 0 / 0.25);`.
- `.qcw-keys h2`: set `font-size: 15px; font-weight: 600;`.
- `.qcw-keys td`: set `padding: 3px 12px 3px 0; font-family: var(--font-code); font-size: 12px;`.

`rgb(0 0 0 / 0.25)` is a shadow, which is not a colour pair, so allow it in `editorCss.test.ts`. Change the second test to `expect(css.match(/#[0-9a-f]{3,8}\b|hsla?\(/gi)).toBeNull();` and `expect(css.match(/rgba?\([^)]*\)/g)).toEqual(["rgb(0 0 0 / 0.25)"]);`, and rename it "writes every colour as a theme variable, apart from the black shadows behind atom labels and the hotkey list". This changes a test that lists the stylesheet's literal colours, because this task adds one.

In `demo.css`, set the header to `height: 48px; padding: 0 16px; border-bottom: 1px solid var(--border); background: var(--surface);`.

- [ ] **Step 2: Run the editor's tests and look.**

Run: `cd web/editor && npx vitest run && npm run build`
Expected: PASS and "bundle check passed". Then run the editor demo (`npm run demo`, as Plan 5a's README describes) in the light and the dark system setting. The panels use the theme's surface, control and accent colours.

- [ ] **Step 3: Commit.**

```bash
git add web/editor
git commit -m "Match the 3D editor's panels to the Instrument controls"
```

---

### Task 11: Vendored third-party material in the licence manifest

The bundle will carry three kinds of third-party material that npm does not install: the Inter and JetBrains Mono font files (SIL Open Font License 1.1) and the shadcn component source (MIT). This task records them in a registry, checks them with the licence check, and lists them with their licence texts in the manifest and on the Settings page.

**Files:**
- Create: `web/vendored.json`, `web/scripts/vendored.ts`, `web/licences/inter-4.1-OFL.txt`, `web/licences/jetbrains-mono-2.304-OFL.txt`, `web/licences/shadcn-ui-LICENSE.md`, `web/app/src/fonts/InterVariable.woff2`, `web/app/src/fonts/JetBrainsMono-Regular.woff2`, `web/app/src/fonts/JetBrainsMono-Medium.woff2`, `web/app/src/test/vendored.test.ts`
- Modify: `web/scripts/check-licences.ts`, `web/scripts/write-licence-manifest.ts`, `web/app/src/screens/Licences.tsx`, `web/app/src/screens/Licences.test.tsx`, `docs/decisions.md`

**Interfaces:**
- Consumes: Plan 4b's manifest writer and `Licences` screen.
- Produces: `VendoredEntry`, `loadVendored(webDir)`, `vendoredProblems(webDir, entries)` and `vendoredManifest(webDir, entries)` from `web/scripts/vendored.ts`; the manifest field `vendored: { name, version, licence, source, licenceSource, note, licenceText }[]`.

- [ ] **Step 1: Fetch the fonts and their licences.** Download into a new empty folder in the scratchpad, check the archives, and copy only the files the bundle needs:

```bash
D="$(mktemp -d)"
curl -sLo "$D/inter.zip" https://github.com/rsms/inter/releases/download/v4.1/Inter-4.1.zip
curl -sLo "$D/jbm.zip" https://github.com/JetBrains/JetBrainsMono/releases/download/v2.304/JetBrainsMono-2.304.zip
sha256sum "$D/inter.zip" "$D/jbm.zip"
unzip -q -o "$D/inter.zip" web/InterVariable.woff2 LICENSE.txt -d "$D/inter"
unzip -q -o "$D/jbm.zip" fonts/webfonts/JetBrainsMono-Regular.woff2 fonts/webfonts/JetBrainsMono-Medium.woff2 OFL.txt -d "$D/jbm"
mkdir -p web/app/src/fonts
cp "$D/inter/web/InterVariable.woff2" "$D/jbm/fonts/webfonts/JetBrainsMono-Regular.woff2" "$D/jbm/fonts/webfonts/JetBrainsMono-Medium.woff2" web/app/src/fonts/
cp "$D/inter/LICENSE.txt" web/licences/inter-4.1-OFL.txt
cp "$D/jbm/OFL.txt" web/licences/jetbrains-mono-2.304-OFL.txt
curl -sLo web/licences/shadcn-ui-LICENSE.md https://raw.githubusercontent.com/shadcn-ui/ui/main/LICENSE.md
sha256sum web/app/src/fonts/*.woff2
```

Expected archive sums: `9883fdd4a49d4fb66bd8177ba6625ef9a64aa45899767dde3d36aa425756b11e` (Inter-4.1.zip) and `6f6376c6ed2960ea8a963cd7387ec9d76e3f629125bc33d1fdcd7eb7012f7bbf` (JetBrainsMono-2.304.zip). Expected file sums: `693b77d4f32ee9b8bfc995589b5fad5e99adf2832738661f5402f9978429a8e3` (InterVariable.woff2, 352,240 bytes), `a9cb1cd82332b23a47e3a1239d25d13c86d16c4220695e34b243effa999f45f2` (JetBrainsMono-Regular.woff2) and `086c48dfbea9ddaff1320f7e09399b8e2924e88ce67453721255db3bdbb5a353` (JetBrainsMono-Medium.woff2). Stop if any differs.

Read both licence files in full. Each starts with its copyright line, names no Reserved Font Name, and is the SIL Open Font License 1.1. Confirm the same text at `https://github.com/rsms/inter/blob/v4.1/LICENSE.txt` and `https://github.com/JetBrains/JetBrainsMono/blob/v2.304/OFL.txt`. The OFL allows bundling the fonts with software (condition 1) if the licence travels with them (condition 2). It allows subsetting, which makes a Modified Version. Because neither font names a Reserved Font Name, a subset could keep its name. The workbench ships the files unmodified, because the host has no font subsetting tool and the three files add 538 kB to the package, which the service serves from this computer.

- [ ] **Step 2: Write the registry.** Create `web/vendored.json`:

```json
[
  {
    "name": "Inter",
    "version": "4.1",
    "licence": "SIL Open Font License 1.1",
    "licenceFile": "licences/inter-4.1-OFL.txt",
    "firstLine": "Copyright (c) 2016 The Inter Project Authors (https://github.com/rsms/inter)",
    "licenceSource": "https://github.com/rsms/inter/blob/v4.1/LICENSE.txt",
    "source": "https://github.com/rsms/inter/releases/tag/v4.1",
    "files": { "app/src/fonts/InterVariable.woff2": "693b77d4f32ee9b8bfc995589b5fad5e99adf2832738661f5402f9978429a8e3" },
    "note": "The interface's text typeface, shipped unmodified from the release archive Inter-4.1.zip (web/InterVariable.woff2)."
  },
  {
    "name": "JetBrains Mono",
    "version": "2.304",
    "licence": "SIL Open Font License 1.1",
    "licenceFile": "licences/jetbrains-mono-2.304-OFL.txt",
    "firstLine": "Copyright 2020 The JetBrains Mono Project Authors (https://github.com/JetBrains/JetBrainsMono)",
    "licenceSource": "https://github.com/JetBrains/JetBrainsMono/blob/v2.304/OFL.txt",
    "source": "https://github.com/JetBrains/JetBrainsMono/releases/tag/v2.304",
    "files": {
      "app/src/fonts/JetBrainsMono-Regular.woff2": "a9cb1cd82332b23a47e3a1239d25d13c86d16c4220695e34b243effa999f45f2",
      "app/src/fonts/JetBrainsMono-Medium.woff2": "086c48dfbea9ddaff1320f7e09399b8e2924e88ce67453721255db3bdbb5a353"
    },
    "note": "The typeface for methods, numbers and paths, shipped unmodified from the release archive JetBrainsMono-2.304.zip (fonts/webfonts)."
  },
  {
    "name": "shadcn/ui components",
    "version": "CLI 4.23.0",
    "licence": "MIT",
    "licenceFile": "licences/shadcn-ui-LICENSE.md",
    "firstLine": "MIT License",
    "licenceSource": "https://github.com/shadcn-ui/ui/blob/main/LICENSE.md",
    "source": "https://ui.shadcn.com",
    "files": {
      "app/src/components/ui/button.tsx": "adapted", "app/src/components/ui/badge.tsx": "adapted",
      "app/src/components/ui/input.tsx": "adapted", "app/src/components/ui/textarea.tsx": "adapted",
      "app/src/components/ui/native-select.tsx": "adapted", "app/src/components/ui/table.tsx": "adapted",
      "app/src/components/ui/tooltip.tsx": "adapted", "app/src/components/ui/kbd.tsx": "adapted"
    },
    "note": "Component source copied with the shadcn CLI and adapted to the workbench's theme and page policy (docs/decisions.md)."
  }
]
```

A file listed as `"adapted"` is checked for presence only, because the workbench changed it on purpose.

- [ ] **Step 3: Write the failing test.** Create `web/app/src/test/vendored.test.ts`:

```ts
// @vitest-environment node
import { readdirSync } from "node:fs";
import { join } from "node:path";
import { describe, expect, it } from "vitest";
import { loadVendored, vendoredProblems } from "../../../scripts/vendored.ts";

const web = join(process.cwd(), "..");

describe("vendored third-party material", () => {
  it("matches the reviewed files and carries each licence text", () => {
    expect(vendoredProblems(web, loadVendored(web))).toEqual([]);
  });

  it("lists every font file the interface ships", () => {
    const listed = loadVendored(web).flatMap((e) => Object.keys(e.files));
    const fonts = readdirSync(join(web, "app/src/fonts")).map((f) => `app/src/fonts/${f}`);
    expect(fonts.filter((f) => !listed.includes(f))).toEqual([]);
  });

  it("reports a font file that differs from the reviewed one", () => {
    const [inter] = loadVendored(web);
    const changed = { ...inter!, files: { "app/src/fonts/InterVariable.woff2": "0".repeat(64) } };
    expect(vendoredProblems(web, [changed])).toEqual([expect.stringContaining("differs from the reviewed file")]);
  });
});
```

Run: `cd web/app && npx vitest run src/test/vendored.test.ts`
Expected: FAIL, `scripts/vendored.ts` does not exist.

- [ ] **Step 4: Write the checker.** Create `web/scripts/vendored.ts`:

```ts
// Third-party material that npm does not install: font files and copied component source. Each
// entry names its licence file, which must start with the expected copyright line, and its files,
// each with the SHA-256 of the reviewed file or "adapted" for source the workbench changed on
// purpose. check-licences.ts runs this; write-licence-manifest.ts lists each entry with its text.
import { createHash } from "node:crypto";
import { existsSync, readFileSync } from "node:fs";
import { join } from "node:path";

export interface VendoredEntry {
  name: string; version: string; licence: string; licenceFile: string; firstLine: string;
  licenceSource: string; source: string; files: Record<string, string>; note: string;
}

export function loadVendored(webDir: string): VendoredEntry[] {
  return JSON.parse(readFileSync(join(webDir, "vendored.json"), "utf-8")) as VendoredEntry[];
}

export function vendoredProblems(webDir: string, entries: readonly VendoredEntry[]): string[] {
  const problems: string[] = [];
  for (const e of entries) {
    const licence = join(webDir, e.licenceFile);
    if (!existsSync(licence)) problems.push(`${e.name}: the licence file ${e.licenceFile} is missing`);
    else if (!readFileSync(licence, "utf-8").startsWith(e.firstLine)) problems.push(`${e.name}: ${e.licenceFile} does not start with "${e.firstLine}"`);
    for (const [file, expected] of Object.entries(e.files)) {
      const path = join(webDir, file);
      if (!existsSync(path)) { problems.push(`${e.name}: ${file} is missing`); continue; }
      if (expected === "adapted") continue;
      const actual = createHash("sha256").update(readFileSync(path)).digest("hex");
      if (actual !== expected) problems.push(`${e.name}: ${file} differs from the reviewed file (sha256 ${actual})`);
    }
  }
  return problems;
}

export function vendoredManifest(webDir: string, entries: readonly VendoredEntry[]) {
  return entries.map(({ name, version, licence, source, licenceSource, note, licenceFile }) =>
    ({ name, version, licence, source, licenceSource, note, licenceText: readFileSync(join(webDir, licenceFile), "utf-8") }));
}
```

In `web/scripts/check-licences.ts`, add `import { loadVendored, vendoredProblems } from "./vendored.ts";`. Before the copyleft report, add:

```ts
const vendored = loadVendored(webDir);
for (const e of vendored) console.log(`  vendored: ${e.name} ${e.version}: ${e.licence}`);
const vendoredFailures = vendoredProblems(webDir, vendored);
if (vendoredFailures.length > 0) {
  console.error("Vendored material that does not match its review:");
  for (const p of vendoredFailures) console.error(`  ${p}`);
  process.exit(1);
}
```

In `web/scripts/write-licence-manifest.ts`, import `loadVendored` and `vendoredManifest`, and write `{ packages: shipped, components, vendored: vendoredManifest(webDir, loadVendored(webDir)) }`.

Run: `cd web/app && npx vitest run src/test/vendored.test.ts && cd .. && npm run check-licences`
Expected: PASS, 3 tests, and the licence check lists the three vendored entries and ends with "Every licence is within the policy."

- [ ] **Step 5: List them on the Settings page.** In `web/app/src/screens/Licences.tsx`, add `vendored?: { name: string; version: string; licence: string; source: string; licenceSource: string; note: string; licenceText: string }[]` to `Manifest`. After the packages' `<details>`, render:

```tsx
          {(manifest.data.vendored ?? []).length > 0 && (
            <>
              <h3 className="mt-4 mb-1 font-semibold">Typefaces and copied source</h3>
              <ul className="flex flex-col gap-2" data-testid="vendored">
                {manifest.data.vendored!.map((v) => (
                  <li key={v.name}>
                    <strong>{v.name} {v.version}</strong>, {v.licence}. {v.note} Source: <Link href={v.source}>{v.source}</Link>.
                    <details>
                      <summary>The licence text of {v.name}</summary>
                      <pre className="mono licence-text">{v.licenceText}</pre>
                    </details>
                  </li>
                ))}
              </ul>
            </>
          )}
```

Add a test to `Licences.test.tsx`, using its existing helper for the fetched manifest: "lists each typeface with its licence and its full licence text". Give the manifest `vendored: [{ name: "Inter", version: "4.1", licence: "SIL Open Font License 1.1", source: "https://github.com/rsms/inter/releases/tag/v4.1", licenceSource: "https://github.com/rsms/inter/blob/v4.1/LICENSE.txt", note: "The interface's text typeface.", licenceText: "Copyright (c) 2016 The Inter Project Authors" }]`. Expect `screen.findByTestId("vendored")` to contain "Inter 4.1" and "SIL Open Font License 1.1", and the text "Copyright (c) 2016 The Inter Project Authors" to be in the document.

Run: `cd web/app && npx vitest run src/screens/Licences.test.tsx`
Expected: PASS.

- [ ] **Step 6: Record the decision.** Add to the Plan 4c section of `docs/decisions.md`:

```markdown
- **Inter and JetBrains Mono.** Approved by the project lead on 2026-11-25. Inter 4.1 ([LICENSE.txt](https://github.com/rsms/inter/blob/v4.1/LICENSE.txt)) and JetBrains Mono 2.304 ([OFL.txt](https://github.com/JetBrains/JetBrainsMono/blob/v2.304/OFL.txt)) are under the SIL Open Font License 1.1, read on <date>. Neither names a Reserved Font Name. The OFL allows bundling the fonts with software when the licence goes with them, and the manifest and the Settings page carry both licence texts. The files come unmodified from the GitHub release archives (SHA-256 in `web/vendored.json`). Subsetting is allowed but not done: the host has no subsetting tool, and the three files (InterVariable.woff2, JetBrains Mono Regular and Medium, 538 kB together) are served from this computer. They are not npm packages, so `web/vendored.json` records them; `npm run check-licences` checks each file against its reviewed sum and each licence file's first line.
- **The shadcn component source** is MIT. Its licence text is `web/licences/shadcn-ui-LICENSE.md`, and `web/vendored.json` lists the copied files.
```

- [ ] **Step 7: Commit.**

```bash
git add web/vendored.json web/scripts web/licences web/app/src/fonts web/app/src/test/vendored.test.ts web/app/src/screens docs/decisions.md
git commit -m "Vendor Inter 4.1 and JetBrains Mono 2.304 with their OFL texts, record them and the shadcn source in a checked registry, and list them with their licences in the manifest and on the Settings page"
```

---

### Task 12: Inter and JetBrains Mono in the interface

**Decided 2026-11-25:** `font-src 'self'` is added to the interface page's policy only, so the approved fonts load from the bundle.

**Files:**
- Create: `web/app/e2e/fonts.spec.ts`
- Modify: `src/qchem_workbench/api/webapp.py` (`INTERFACE_CSP`), `tests/unit/test_webapp.py`, `web/app/src/styles/theme.css`, `web/app/src/ui/tokens.ts` (`FONT_UI`, `FONT_CODE`), `web/app/src/styles/tokens.css` (generated), `web/app/playwright.service.config.ts`, `docs/decisions.md`

**Interfaces:**
- Consumes: the font files (Task 11); Plan 4b's `INTERFACE_CSP`.
- Produces: `INTERFACE_CSP` with `font-src 'self'`.

- [ ] **Step 1: Write the failing policy test.** In `tests/unit/test_webapp.py`, change `STRICT_POLICY` to:

```python
STRICT_POLICY = ("default-src 'none'; script-src 'self'; style-src 'self'; font-src 'self'; connect-src 'self'; "
                 "img-src 'self'; frame-src 'self'; base-uri 'none'; form-action 'none'; "
                 "frame-ancestors 'none'")
```

and add:

```python
def test_the_interface_policy_allows_fonts_from_the_service_only_and_the_sketcher_none():
    assert "font-src 'self'" in INTERFACE_CSP.split("; ")
    assert "font-src" not in SKETCHER_CSP
```

Run: `uv run pytest tests/unit/test_webapp.py -q` (or the project's Python test command from the README).
Expected: FAIL in `test_the_interface_page_carries_the_services_strict_policy` and in the new test.

- [ ] **Step 2: Allow the bundle's fonts.** In `src/qchem_workbench/api/webapp.py`:

```python
INTERFACE_CSP = ("default-src 'none'; script-src 'self'; style-src 'self'; font-src 'self'; connect-src 'self'; "
                 "img-src 'self'; frame-src 'self'; base-uri 'none'; form-action 'none'; "
                 "frame-ancestors 'none'")
```

The service already serves `.woff2` from `/assets/` as `font/woff2`.

Run: `uv run pytest tests/unit/test_webapp.py -q`
Expected: PASS.

- [ ] **Step 3: Load the fonts.** At the top of `web/app/src/styles/theme.css`, after the `@import` lines, add:

```css
@font-face { font-family: "Inter"; src: url("../fonts/InterVariable.woff2") format("woff2"); font-weight: 100 900; font-style: normal; font-display: swap; }
@font-face { font-family: "JetBrains Mono"; src: url("../fonts/JetBrainsMono-Regular.woff2") format("woff2"); font-weight: 400; font-style: normal; font-display: swap; }
@font-face { font-family: "JetBrains Mono"; src: url("../fonts/JetBrainsMono-Medium.woff2") format("woff2"); font-weight: 500 700; font-style: normal; font-display: swap; }
```

In `web/app/src/ui/tokens.ts`:

```ts
/** Inter and JetBrains Mono ship with the bundle (docs/decisions.md); the system faces follow. */
export const FONT_UI = '"Inter", ui-sans-serif, system-ui, "Segoe UI", Roboto, "Helvetica Neue", Arial, sans-serif';
export const FONT_CODE = '"JetBrains Mono", ui-monospace, "Cascadia Mono", Consolas, "Liberation Mono", monospace';
```

Run `cd web/app && npm run tokens && npx vitest run src/ui && cd .. && npm run build && ls app/dist/assets/*.woff2`.
Expected: PASS; three `.woff2` files with hashed names; "bundle check passed". The fonts are larger than Vite's 4 kB inline limit, so they are files, never `data:` addresses.

The editor's demo does not import `theme.css`, so it keeps the system faces until Plan 5b embeds the editor in the interface, whose stylesheet then supplies the fonts.

- [ ] **Step 4: Check the fonts under the service's policy.** Create `web/app/e2e/fonts.spec.ts`:

```ts
// The interface page loads its own typefaces under the service's page policy (font-src 'self').
import { expect, test } from "@playwright/test";
import { signInLink } from "./service";

test("the interface page loads Inter and JetBrains Mono from the service with no policy violation", async ({ page }) => {
  const violations: string[] = [];
  page.on("console", (m) => { if (/Content.Security.Policy/i.test(m.text())) violations.push(m.text()); });
  await page.goto(signInLink("/#/jobs"));
  await page.getByRole("heading", { name: "Jobs" }).waitFor();
  const loaded = await page.evaluate(async () => {
    await document.fonts.ready;
    return [document.fonts.check('13px "Inter"'), document.fonts.check('500 12px "JetBrains Mono"')];
  });
  expect(loaded).toEqual([true, true]);
  expect(violations).toEqual([]);
});
```

Add `"fonts.spec.ts"` to `testMatch` in `web/app/playwright.service.config.ts`.

Run: `cd web && npm run build && cd app && npm run e2e:service`
Expected: PASS, the demonstration path, the sketcher and the fonts.

- [ ] **Step 5: Record the decision.** Add to the Plan 4c section of `docs/decisions.md`: `- **The interface page's policy allows fonts from the service** (font-src 'self'), approved by the project lead on <date>. Without it, default-src 'none' refuses the bundle's font files. The sketcher page's policy stays without font-src.`

- [ ] **Step 6: Commit.**

```bash
git add src/qchem_workbench/api/webapp.py tests/unit/test_webapp.py web/app docs/decisions.md
git commit -m "Load Inter and JetBrains Mono from the bundle, with font-src 'self' on the interface page's policy, and check them under the service's policy"
```

---

### Task 13: Light and dark screenshots for the project lead, and the final check

**Files:**
- Create: `web/app/e2e/screens.spec.ts`, `web/app/playwright.screens.config.ts`
- Modify: `web/app/package.json` (`screens` script), `.gitignore`

**Interfaces:**
- Consumes: everything above; the mock's seed (`prj-thesis`, `set-c2h4o`, `job-water`, `job-running`).
- Produces: `npm run screens`, which writes `web/app/screenshots/<theme>-<accent>/<screen>.png`.

- [ ] **Step 1: Write the screenshot run.** Create `web/app/playwright.screens.config.ts`:

```ts
import { defineConfig, devices } from "@playwright/test";

// Screenshots of each main screen in the light and dark themes, for checking the layout by eye
// (spec section 7: page layout is checked by eye). Against the mock, served by the dev server.
export default defineConfig({
  testDir: "e2e",
  testMatch: "screens.spec.ts",
  timeout: 120_000,
  workers: 1,
  reporter: "list",
  use: { baseURL: "http://127.0.0.1:5175", viewport: { width: 1440, height: 900 } },
  projects: [{ name: "chromium", use: { ...devices["Desktop Chrome"], viewport: { width: 1440, height: 900 } } }],
  webServer: { command: "npx vite --port 5175 --strictPort --host 127.0.0.1", url: "http://127.0.0.1:5175", reuseExistingServer: false },
});
```

Create `web/app/e2e/screens.spec.ts`:

```ts
// One screenshot of each main screen per theme, and the job list with every accent.
import { test, type Page } from "@playwright/test";

const SCREENS: [string, string, (page: Page) => Promise<void>][] = [
  ["jobs", "#/jobs", async (p) => { await p.getByRole("table", { name: "Jobs" }).waitFor(); }],
  ["job-summary", "#/jobs/job-water", async (p) => { await p.getByTestId("stub-notice").waitFor(); }],
  ["job-spectrum", "#/jobs/job-water", async (p) => { await p.getByRole("tab", { name: "IR spectrum" }).click(); }],
  ["job-running", "#/jobs/job-running", async (p) => { await p.getByRole("heading").first().waitFor(); }],
  ["new-job", "#/submit", async (p) => { await p.getByRole("button", { name: "Submit" }).waitFor(); }],
  ["projects", "#/projects", async (p) => { await p.getByRole("table", { name: "Projects" }).waitFor(); }],
  ["project", "#/projects/prj-thesis", async (p) => { await p.getByRole("heading", { name: "Thesis chapter 3" }).waitFor(); }],
  ["job-set", "#/sets/set-c2h4o", async (p) => { await p.getByRole("heading").first().waitFor(); }],
  ["approvals", "#/approvals", async (p) => { await p.getByRole("heading", { name: /Approvals|waiting/i }).first().waitFor(); }],
  ["targets", "#/targets", async (p) => { await p.getByRole("heading").first().waitFor(); }],
  ["settings", "#/settings", async (p) => { await p.getByRole("heading", { name: "Appearance" }).waitFor(); }],
];

async function setAppearance(page: Page, theme: string, accent: string) {
  await page.context().addCookies([{ name: "qcw_appearance", value: `${theme}.${accent}`, url: "http://127.0.0.1:5175" }]);
}

for (const theme of ["light", "dark"]) {
  test(`every main screen in the ${theme} theme`, async ({ page }) => {
    await setAppearance(page, theme, "teal");
    for (const [name, hash, ready] of SCREENS) {
      await page.goto(`/${hash}`);
      await ready(page);
      await page.screenshot({ path: `screenshots/${theme}-teal/${name}.png`, fullPage: true });
    }
  });
}

test("the job list with each accent in both themes", async ({ page }) => {
  for (const theme of ["light", "dark"]) {
    for (const accent of ["teal", "blue", "violet", "graphite"]) {
      await setAppearance(page, theme, accent);
      await page.goto("/#/jobs");
      await page.getByRole("table", { name: "Jobs" }).waitFor();
      await page.getByRole("table", { name: "Jobs" }).getByRole("row").nth(1).focus(); // shows the selected row
      await page.screenshot({ path: `screenshots/${theme}-${accent}/jobs-selected.png` });
    }
  }
});
```

In `web/app/package.json`, add `"screens": "playwright test --config playwright.screens.config.ts"`. In the repository's `.gitignore`, add `web/app/screenshots/`.

- [ ] **Step 2: Take the screenshots.**

Run: `cd web/app && npm run screens`
Expected: 3 passed; 22 full-page screenshots in `screenshots/light-teal/` and `screenshots/dark-teal/`, and 8 of the selected job row in `screenshots/<theme>-<accent>/`. Give the project lead the folder path. Look through every image before sending: check the header, the navigation, the tables and the markings in both themes, and that no text is clipped at 1440 by 900.

- [ ] **Step 3: Run the full check.**

```bash
cd web && npm run check-licences && npm run build
cd app && npm run typecheck && npx vitest run && npm run e2e:mock && npm run e2e:service
cd ../editor && npm run typecheck && npx vitest run && npm run build
cd ../.. && uv run pytest tests/unit/test_webapp.py -q
```

Expected: every command passes. `check-licences` lists the shipped packages and the three vendored entries; both bundle checks pass; the interface page's JavaScript is within the budget Task 3 set.

- [ ] **Step 4: Check from the keyboard alone.** With the mouse untouched, use the shortcuts (`g j`, `g p`, `n`, `/`, `?`) and Tab to visit each screen in the light and the dark theme. Open a job with Enter and its result views with the arrow keys. Submit the water job. Change the accent in Settings with the arrow keys. Every focused element shows the 2 px accent outline or the selected-row bar.

- [ ] **Step 5: Commit.**

```bash
git add web/app/e2e/screens.spec.ts web/app/playwright.screens.config.ts web/app/package.json .gitignore
git commit -m "Take light and dark screenshots of every main screen, and of the job list with each accent, for checking the design pass by eye"
```

---

## Decisions for the project lead

1. **`font-src 'self'` on the interface page's policy.** The approved fonts cannot load under the policy as it stands, because `font-src` falls back to `default-src 'none'`. Adding `font-src 'self'` allows only font files that the service itself serves. Task 12 waits for this. Without it the interface uses the system typefaces (Segoe UI and Cascadia Mono on Windows), and everything else in the plan works.
2. **The JavaScript budget.** The interface page will load about 540 to 550 kB of JavaScript against Plan 4b's 480 kB limit. Radix Tooltip accounts for about 53 kB, tailwind-merge with the class helpers for 29 kB, and the icons for 7 kB. Task 3 sets the budget to the measured size plus 20 kB. The other option is to keep the hand-made CSS tooltip and add Escape handling to it. That saves about 53 kB, but it gives up Radix's positioning within the window and its hover rules for WCAG 1.4.13.
3. **The theme choice is kept per browser in a cookie.** A cookie is readable before the first paint. The invariant suite fails on any use of `localStorage`, and a service setting would need a contract change and could not be read before the first paint. As a result, each browser and computer keeps its own theme and accent.
4. **The shadcn CLI installs two unapproved packages.** shadcn 4.23.0 installs `cn` (0.5.2, MIT, a combined replacement for clsx and tailwind-merge) and `radix-ui` (1.8.1, MIT, the bundle of every primitive). Task 1 removes both and uses the approved clsx, tailwind-merge and individual Radix packages. Each later `shadcn add` needs the same clean-up, and `components.test.ts` fails until it is done. If you would rather follow shadcn's defaults, approving both packages would drop the clean-up. `radix-ui` would then put Dialog, Select and the other style-injecting primitives in `node_modules`, though unused code would not reach the bundle.
5. **Changes from the mockup.** Three colours were darkened to pass WCAG 2.2, and an error dot colour was added; the list is under "Colour values". The navigation follows the mockup's order (Jobs first), and the jobs page gains a New job button, as in the mockup. Connection chips show a tone-coloured icon where the mockup has a plain dot, because the spec requires an icon for each state.
6. **Native form controls.** Checkboxes, radio buttons and selects stay native elements, coloured by the theme, and are not Radix components. This keeps the existing tests and form behaviour, and it saves about 34 kB. The look of a native control differs slightly between browsers.

## Self-review

- **Brief coverage.**
  - Tailwind with static CSS: Task 1, and the bundle check in every task.
  - shadcn components through the CLI: Task 1.
  - Radix primitives checked for style injection: "Which Radix primitives the interface may use" and `components.test.ts`.
  - Licences recorded: Tasks 1 and 11; the licence check passes in Tasks 1, 11 and 13.
  - The Instrument look with exact tokens and contrast for every theme and accent: Task 1.
  - Theme and accent persistence before first paint without an inline script: Task 2.
  - Settings: Task 2.
  - The header theme button: Task 3.
  - Fonts: Tasks 11 and 12.
  - Keyboard use: Tasks 3, 5, 7 and 13.
  - Plan 4b's screens: Tasks 6, 7, 8 and 9.
  - The editor's panels: Tasks 1 and 10.
  - The behaviour rules: the invariants run unchanged in Tasks 4, 6 and 13.
  - Screenshots: Task 13.
- **Tests changed and why.**
  - `tokens.test.ts` is carried over to the new variables and every combination.
  - `editorCss.test.ts` names the variables, which were renamed, and lists literal colours, to which Task 10 adds one shadow.
  - `bundleCheck.test.ts` gains tests for the new rule.
  - `demo-path.spec.ts` changes one locator from the class `.badge` to `[data-slot="badge"]`.
  - No other test changes.
- **Names used across tasks.**
  - `cn`, `Button`, `Input`, `Textarea`, `NativeSelect`/`NativeSelectOption`, `Kbd` and `Tooltip*` (Task 1);
  - `useAppearance`, `readAppearance`, `appearanceCookie`, `themeClasses` and `applyAppearance` (Task 2);
  - `CONNECTION_ICON`, `TONE_TEXT` and `TONE_EDGE` (Task 3);
  - `StatusBadge`, `StatusTone`, `jobTone`, `toneVariants`, `Marking`, `Panel`, `PanelForm`, `PanelHead`, `PanelActions`, `Field`, `Hint`, `Fieldset` and `Facts` (Task 4);
  - `loadVendored`, `vendoredProblems` and `vendoredManifest` (Task 11).
