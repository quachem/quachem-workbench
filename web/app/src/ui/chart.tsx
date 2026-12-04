// What the spectrum charts share: round axis ticks, a chart drawn at the width it is shown at (so
// its text keeps one size and its lines stay sharp on a wide screen), and moving and zooming along
// the x axis by dragging or scrolling over the chart, with typed limits, a zoom-out step and a reset.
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

/** True when `view` already shows all of `full`. */
const showsAll = (view: Range, full: Range) => view.from <= full.from && view.to >= full.to;

/** `view` moved so it stays inside `full`, keeping its width. */
function within(from: number, width: number, full: Range): Range {
  const start = Math.min(Math.max(from, full.from), full.to - width);
  return { from: round(start), to: round(start + width) };
}

/**
 * The view after a drag that moves the content by `deltaFraction` of the plot width (positive is
 * to the right). The width stays the same and the view stays inside `full`.
 */
export function pannedRange(view: Range, full: Range, deltaFraction: number, reversed: boolean): Range {
  if (showsAll(view, full)) return view;
  const width = view.to - view.from;
  // Content that moves right brings in what lies to the left: lower values, or higher ones on a reversed axis.
  const shift = deltaFraction * width * (reversed ? 1 : -1);
  return within(view.from + shift, width, full);
}

/**
 * The view after a wheel zoom: `factor` times as wide (above 1 zooms out), with the value at
 * `atFraction` of the plot width staying under the pointer. The width stays between 1% of `full`
 * and all of it.
 */
export function wheelZoom(view: Range, full: Range, atFraction: number, factor: number, reversed: boolean): Range {
  const fullWidth = full.to - full.from;
  const width = Math.min(fullWidth, Math.max(fullWidth * 0.01, (view.to - view.from) * factor));
  const f = Math.min(1, Math.max(0, atFraction));
  const anchor = reversed ? view.to - f * (view.to - view.from) : view.from + f * (view.to - view.from);
  const from = reversed ? anchor - (1 - f) * width : anchor - f * width;
  return within(from, width, full);
}

/** How strongly a wheel step zooms: this much of a factor-e change per pixel of wheel travel. */
const WHEEL_RATE = 0.002;

type Gesture = { kind: "pan"; start: number; view: Range } | { kind: "select"; a: number; b: number };

/**
 * Drag across the plot to move along the x axis, Shift-drag to select a range to zoom to, and
 * Ctrl-scroll (a trackpad pinch sends the same) to zoom about the pointer; a double click resets.
 * The plot area runs from `left` to `right` in a chart `width` wide (all in the chart's units,
 * which are pixels when the chart is drawn at its measured width).
 */
export function ZoomSurface({ view, full, reversed, plot, onZoom, onReset, children }: {
  view: Range; full: Range; reversed: boolean; plot: { left: number; right: number; width: number };
  onZoom: (range: Range) => void; onReset: () => void; children: ReactNode;
}) {
  const [gesture, setGesture] = useState<Gesture | null>(null);
  const surface = useRef<HTMLDivElement | null>(null);
  const fractionAt = (el: HTMLElement, clientX: number) => {
    const box = el.getBoundingClientRect();
    if (box.width === 0) return null;
    const x = ((clientX - box.left) / box.width) * plot.width;
    return (x - plot.left) / (plot.right - plot.left);
  };
  const fraction = (e: PointerEvent<HTMLDivElement>) => fractionAt(e.currentTarget, e.clientX);
  const zoomable = !showsAll(view, full);
  const down = (e: PointerEvent<HTMLDivElement>) => {
    if (e.button !== 0) return;
    const f = fraction(e);
    if (f === null || f < 0 || f > 1) return;
    if (e.shiftKey) setGesture({ kind: "select", a: f, b: f });
    else if (zoomable) setGesture({ kind: "pan", start: f, view });
    else return;
    e.currentTarget.setPointerCapture?.(e.pointerId);
  };
  const move = (e: PointerEvent<HTMLDivElement>) => {
    if (!gesture) return;
    const f = fraction(e);
    if (f === null) return;
    if (gesture.kind === "select") setGesture({ ...gesture, b: Math.min(1, Math.max(0, f)) });
    else onZoom(pannedRange(gesture.view, full, f - gesture.start, reversed));
  };
  const up = () => {
    if (gesture?.kind === "select") {
      const range = dragRange(view, gesture.a, gesture.b, reversed);
      if (range) onZoom(range);
    }
    setGesture(null);
  };

  // React's onWheel is passive and cannot stop the page scrolling, so Ctrl-scroll is a native listener.
  const latest = useRef({ view, full, reversed, onZoom, fractionAt });
  latest.current = { view, full, reversed, onZoom, fractionAt };
  useEffect(() => {
    const el = surface.current;
    if (!el) return;
    const wheel = (e: WheelEvent) => {
      if (!e.ctrlKey) return;
      e.preventDefault();
      const now = latest.current;
      const f = now.fractionAt(el, e.clientX);
      if (f === null) return;
      now.onZoom(wheelZoom(now.view, now.full, f, Math.exp(e.deltaY * WHEEL_RATE), now.reversed));
    };
    el.addEventListener("wheel", wheel, { passive: false });
    return () => el.removeEventListener("wheel", wheel);
  }, []);

  const select = gesture?.kind === "select" ? gesture : null;
  const left = select ? plot.left + Math.min(select.a, select.b) * (plot.right - plot.left) : 0;
  const right = select ? plot.left + Math.max(select.a, select.b) * (plot.right - plot.left) : 0;
  const cursor = gesture?.kind === "pan" ? "panning" : zoomable ? "zoomed" : "";
  return (
    <div ref={surface} className={`zoom-surface ${cursor}`} onPointerDown={down} onPointerMove={move} onPointerUp={up}
      onPointerCancel={() => setGesture(null)} onDoubleClick={onReset}>
      {children}
      {select && right > left && (
        <div className="zoom-selection" aria-hidden="true"
          style={{ left: `${(left / plot.width) * 100}%`, width: `${((right - left) / plot.width) * 100}%` }} />
      )}
    </div>
  );
}

/** The x-axis limits as typed fields, with Zoom out and Reset zoom buttons. */
export function RangeControls({ view, full, unit, step, digits = 0, onChange, disabled }: {
  view: Range; full: Range; unit: string; step: number;
  /** Decimal places the fields show; a drag or scroll leaves fractional limits. */
  digits?: number; onChange: (range: Range) => void; disabled?: boolean;
}) {
  const shown = (v: number) => Number(v.toFixed(digits));
  const ids = { from: useId(), to: useId() };
  const whole = view.from <= full.from && view.to >= full.to;
  return (
    <div className="my-2 flex flex-wrap items-center gap-3">
      <label htmlFor={ids.from} className="flex items-center gap-2">From <Input id={ids.from} aria-label={`From (${unit})`} type="number" className="w-28" value={shown(view.from)}
        step={step} disabled={disabled} onChange={(e) => onChange({ ...view, from: Number(e.target.value) })} /></label>
      <label htmlFor={ids.to} className="flex items-center gap-2">to <Input id={ids.to} aria-label={`To (${unit})`} type="number" className="w-28" value={shown(view.to)}
        step={step} disabled={disabled} onChange={(e) => onChange({ ...view, to: Number(e.target.value) })} /> {unit}</label>
      <Button type="button" variant="outline" size="sm" disabled={disabled || whole} onClick={() => onChange(zoomedOut(view, full))}>
        <ZoomOut />Zoom out</Button>
      <Button type="button" variant="outline" size="sm" disabled={disabled || whole} onClick={() => onChange(full)}>
        <RotateCcw />Reset zoom</Button>
      <span className="text-xs text-muted-foreground">Drag to move along the chart, Shift-drag to zoom to a range, Ctrl-scroll or pinch to zoom, double-click to reset.</span>
    </div>
  );
}
