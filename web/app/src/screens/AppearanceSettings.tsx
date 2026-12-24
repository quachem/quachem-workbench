// The theme and the accent colour (Plan 4c). Both apply at once and are kept in this browser, so
// each browser and computer keeps its own choice.
import { SegmentedControl } from "@/components/ui/segmented-control";
import { useAppearance, type ThemeChoice } from "../app/appearance";
import { ACCENT_NAMES, ACCENTS, type AccentName } from "../ui/tokens";

const THEME_LABEL: Record<ThemeChoice, string> = { light: "Light", dark: "Dark", system: "Follow the system setting" };
const ACCENT_LABEL: Record<AccentName, string> = { teal: "Teal", blue: "Blue", violet: "Violet", graphite: "Graphite" };

export function AppearanceSettings() {
  const { appearance, resolved, setAppearance } = useAppearance();
  return (
    <section className="mb-5 rounded-xl border border-border bg-surface p-5 shadow-card" aria-labelledby="appearance-title">
      <h2 id="appearance-title" className="mb-1">Appearance</h2>
      <p className="mb-3 text-xs text-muted-foreground">Changes apply at once and are kept in this browser.</p>
      <div className="flex flex-wrap gap-x-8 gap-y-4">
        <div>
          <p className="eyebrow mb-2">Theme</p>
          <SegmentedControl label="Theme" name="appearance-theme" value={appearance.theme}
            options={(["light", "dark", "system"] as ThemeChoice[]).map((t) => ({ value: t, label: THEME_LABEL[t] }))}
            onChange={(theme) => setAppearance({ ...appearance, theme })} />
        </div>
        <div>
          <p className="eyebrow mb-2">Accent colour</p>
          <SegmentedControl label="Accent colour" name="appearance-accent" value={appearance.accent}
            options={ACCENT_NAMES.map((a) => ({ value: a, label: <>
              {/* A swatch of the accent in the theme on screen; React sets it through the CSSOM. */}
              <span aria-hidden="true" className="mr-2 size-3 rounded-full" style={{ background: ACCENTS[a][resolved].accentSolid }} />
              {ACCENT_LABEL[a]}</> }))}
            onChange={(accent) => setAppearance({ ...appearance, accent })} />
        </div>
      </div>
    </section>
  );
}
