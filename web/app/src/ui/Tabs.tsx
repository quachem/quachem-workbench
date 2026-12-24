// The folder tabs over a job's result, on the job page of a calculation and of a script job. The arrow
// keys move between them, as the WAI-ARIA tabs pattern asks.
import type { KeyboardEvent } from "react";

export function Tabs<T extends string>({ tabs, current, onChange }: { tabs: { id: T; label: string }[]; current: T;
  onChange: (t: T) => void }) {
  const keyDown = (e: KeyboardEvent, index: number) => {
    const next = e.key === "ArrowRight" ? index + 1 : e.key === "ArrowLeft" ? index - 1 : null;
    if (next === null) return;
    const tab = tabs[(next + tabs.length) % tabs.length]!;
    onChange(tab.id);
    document.getElementById(`tab-${tab.id}`)?.focus();
  };
  return (
    // Folder tabs on the result card's top edge, sticky so the views stay in reach while the researcher
    // scrolls through a long result. The row's bottom border is the card's top edge; the selected tab takes
    // the card's surface and covers that border, so it joins the card, and the others stay recessed. The page colour behind them keeps the
    // content from showing through, and its shadow in the page colour covers the scroll area's top padding.
    // The margin is as tall as the shadow, so the shadow leaves the bottom border of the card above visible.
    <div role="tablist" className="sticky top-0 z-10 mt-6 flex flex-wrap gap-1 border-b border-border bg-background pt-1 shadow-[0_-1.5rem_0_0_var(--background)]" aria-label="Result views">
      {tabs.map((t, i) => (
        <button key={t.id} id={`tab-${t.id}`} role="tab" type="button" aria-selected={t.id === current}
          aria-controls={`panel-${t.id}`} tabIndex={t.id === current ? 0 : -1}
          className="relative -mb-px h-9 shrink-0 rounded-t-lg rounded-b-none border border-border bg-head px-3.5 text-muted-foreground shadow-field hover:text-foreground aria-selected:border-b-surface aria-selected:bg-surface aria-selected:font-semibold aria-selected:text-foreground aria-selected:shadow-none"
          onClick={() => onChange(t.id)} onKeyDown={(e) => keyDown(e, i)}>{t.label}</button>
      ))}
    </div>
  );
}
