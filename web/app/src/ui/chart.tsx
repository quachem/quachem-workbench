// What the spectrum charts share: round axis ticks, a chart drawn at the width it is shown at (so
// its text keeps one size and its lines stay sharp on a wide screen), and zooming along the x axis
// by dragging across the chart, with typed limits, a zoom-out step and a reset.
import { RotateCcw, ZoomOut } from "lucide-react";
import { useEffect, useId, useRef, useState, type PointerEvent, type ReactNode } from "react";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";

export interface Range { from: number; to: number }

/** A round step (1, 2 or 5 times a power of ten) that splits `span` into about `count` parts. */
export function niceStep(span: number, count: number): number {
  const raw = span / Math.max(1, count);
  const power = 10 ** Math.floor(Math.log10(raw));
  const unit = [1, 2, 5, 10].find((m) => m * power >= raw)!;
  return unit * power;
}

/** Round tick values from `from` to `to`, about `count` of them. */
export function niceTicks(from: number, to: number, count: number): number[] {
  if (!(to > from)) return [];
  const step = niceStep(to - from, count);
  const out: number[] = [];
  for (let v = Math.ceil(from / step - 1e-9) * step; v <= to + 1e-9; v += step) out.push(Number(v.toPrecision(12)));
  return out;
}

/** The top of a 0-based axis: the first round value from the ticks at or above `max`. */
export function niceTop(max: number, count: number): number {
  if (!(max > 0)) return 1;
  const step = niceStep(max, count);
  return Math.ceil(max / step - 1e-9) * step;
}

/** A tick label: whole numbers for large values, and up to three significant digits for small ones. */
export function tickLabel(v: number): string {
  if (v === 0) return "0";
  if (Math.abs(v) >= 100) return String(Math.round(v));
  return String(Number(v.toPrecision(3)));
}

/** The range a drag selects, from two positions across the plot (0 at its left edge, 1 at its
 * right edge). `reversed` charts draw `to` on the left, as IR spectra do. Null when the drag is
 * too short to mean a zoom. */
export function dragRange(view: Range, a: number, b: number, reversed: boolean, minFraction = 0.01): Range | null {
  const lo = Math.max(0, Math.min(a, b));
  const hi = Math.min(1, Math.max(a, b));
  if (hi - lo < minFraction) return null;
  const at = (f: number) => reversed ? view.to - f * (view.to - view.from) : view.from + f * (view.to - view.from);
  const ends = [at(lo), at(hi)].sort((p, q) => p - q) as [number, number];
  return { from: round(ends[0]), to: round(ends[1]) };
}

/** The view after one zoom-out step: twice as wide about its centre, kept inside the full range. */
export function zoomedOut(view: Range, full: Range): Range {
  const half = view.to - view.from;
  const centre = (view.from + view.to) / 2;
  let from = centre - half;
  let to = centre + half;
  if (from < full.from) { to += full.from - from; from = full.from; }
  if (to > full.to) { from -= to - full.to; to = full.to; }
  return { from: round(Math.max(full.from, from)), to: round(Math.min(full.to, to)) };
}

const round = (v: number) => Number(v.toPrecision(6));

/** The width, in CSS pixels, that `ref`'s element is shown at; `fallback` until it is measured. */
export function useMeasuredWidth(fallback = 760, min = 360): [React.RefObject<HTMLDivElement | null>, number] {
  const ref = useRef<HTMLDivElement | null>(null);
  const [width, setWidth] = useState(fallback);
  useEffect(() => {
    const el = ref.current;
    if (!el || typeof ResizeObserver === "undefined") return;
    const observer = new ResizeObserver(([entry]) => {
      const w = Math.round(entry?.contentRect.width ?? 0);
      if (w > 0) setWidth(Math.max(min, w));
    });
    observer.observe(el);
    return () => observer.disconnect();
  }, [min]);
  return [ref, width];
}

/**
 * Drag across the plot to zoom to that part of the x axis; a double click resets the zoom. The
 * plot area runs from `left` to `right` in a chart `width` wide (all in the chart's units, which
 * are pixels when the chart is drawn at its measured width).
 */
export function ZoomSurface({ view, reversed, plot, onZoom, onReset, children }: {
  view: Range; reversed: boolean; plot: { left: number; right: number; width: number };
  onZoom: (range: Range) => void; onReset: () => void; children: ReactNode;
}) {
  const [drag, setDrag] = useState<{ a: number; b: number } | null>(null);
  const fraction = (e: PointerEvent<HTMLDivElement>) => {
    const box = e.currentTarget.getBoundingClientRect();
    if (box.width === 0) return null;
    const x = ((e.clientX - box.left) / box.width) * plot.width;
    return (x - plot.left) / (plot.right - plot.left);
  };
  const down = (e: PointerEvent<HTMLDivElement>) => {
    if (e.button !== 0) return;
    const f = fraction(e);
    if (f === null || f < 0 || f > 1) return;
    e.currentTarget.setPointerCapture?.(e.pointerId);
    setDrag({ a: f, b: f });
  };
  const move = (e: PointerEvent<HTMLDivElement>) => {
    if (!drag) return;
    const f = fraction(e);
    if (f !== null) setDrag({ ...drag, b: Math.min(1, Math.max(0, f)) });
  };
  const up = () => {
    if (!drag) return;
    const range = dragRange(view, drag.a, drag.b, reversed);
    setDrag(null);
    if (range) onZoom(range);
  };
  const left = drag ? plot.left + Math.min(drag.a, drag.b) * (plot.right - plot.left) : 0;
  const right = drag ? plot.left + Math.max(drag.a, drag.b) * (plot.right - plot.left) : 0;
  return (
    <div className="zoom-surface" onPointerDown={down} onPointerMove={move} onPointerUp={up}
      onPointerCancel={() => setDrag(null)} onDoubleClick={onReset}>
      {children}
      {drag && right > left && (
        <div className="zoom-selection" aria-hidden="true"
          style={{ left: `${(left / plot.width) * 100}%`, width: `${((right - left) / plot.width) * 100}%` }} />
      )}
    </div>
  );
}

/** The x-axis limits as typed fields, with Zoom out and Reset zoom buttons. */
export function RangeControls({ view, full, unit, step, onChange, disabled }: {
  view: Range; full: Range; unit: string; step: number; onChange: (range: Range) => void; disabled?: boolean;
}) {
  const ids = { from: useId(), to: useId() };
  const whole = view.from <= full.from && view.to >= full.to;
  return (
    <div className="my-2 flex flex-wrap items-center gap-3">
      <label htmlFor={ids.from} className="flex items-center gap-2">From <Input id={ids.from} aria-label={`From (${unit})`} type="number" className="w-28" value={view.from}
        step={step} disabled={disabled} onChange={(e) => onChange({ ...view, from: Number(e.target.value) })} /></label>
      <label htmlFor={ids.to} className="flex items-center gap-2">to <Input id={ids.to} aria-label={`To (${unit})`} type="number" className="w-28" value={view.to}
        step={step} disabled={disabled} onChange={(e) => onChange({ ...view, to: Number(e.target.value) })} /> {unit}</label>
      <Button type="button" variant="outline" size="sm" disabled={disabled || whole} onClick={() => onChange(zoomedOut(view, full))}>
        <ZoomOut />Zoom out</Button>
      <Button type="button" variant="outline" size="sm" disabled={disabled || whole} onClick={() => onChange(full)}>
        <RotateCcw />Reset zoom</Button>
      <span className="text-xs text-muted-foreground">Drag across the chart to zoom in; double-click it to reset.</span>
    </div>
  );
}
