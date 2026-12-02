// The theme, the accent colour (Plan 4c) and the colour vision. Both apply at once and are kept in this browser, so
// each browser and computer keeps its own choice.
import { useAppearance, type ThemeChoice, type VisionChoice } from "../app/appearance";
import { ACCENT_NAMES, ACCENTS, type AccentName } from "../ui/tokens";

const THEME_LABEL: Record<ThemeChoice, string> = { light: "Light", dark: "Dark", system: "Follow the system setting" };
const VISION_LABEL: Record<VisionChoice, string> = { standard: "Standard colours",
  cvd: "Colour-blind safe: finished jobs in blue, running in violet, and chart lines in colours that stay distinct" };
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
        <fieldset className="max-w-sm">
          <legend className="mb-2 text-[11px] font-semibold tracking-[0.04em] text-head-foreground uppercase">Colour vision</legend>
          {(["standard", "cvd"] as VisionChoice[]).map((v) => (
            <label key={v} className="flex min-h-7 items-start gap-2 py-1">
              <input type="radio" className="mt-1" name="appearance-vision" checked={appearance.vision === v}
                onChange={() => setAppearance({ ...appearance, vision: v })} />
              {VISION_LABEL[v]}
            </label>
          ))}
        </fieldset>
      </div>
    </section>
  );
}
