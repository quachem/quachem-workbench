// The IR chart's crosshair and tooltip (U18). The researcher moves the pointer over the chart, or
// focuses it and uses the arrow keys, and the workbench draws a vertical line at that wavenumber
// with the curve's intensity there, the predicted band near it and the nearest measured peak. The
// same text is written to a live region, so a screen reader announces it.
import { useEffect, useRef, useState, type KeyboardEvent, type PointerEvent, type ReactNode } from "react";
import { nearestAt, type MeasuredPeak, type Mode, type PointReading } from "../chem/spectrum";

/** The plot area in the chart's viewBox units: `left` is where `to` (the highest wavenumber) is drawn, `right` where `from` is. */
export interface PlotBox { left: number; right: number; top: number; bottom: number; width: number; height: number }

const STEP = 2;
/** The live region speaks the reading once the crosshair has rested this long, not at every step. */
export const ANNOUNCE_PAUSE_MS = 300;
const BIG_STEP = 20;

export const km = (v: number) => v >= 10 ? v.toFixed(0) : v.toFixed(1);

/** The tooltip's lines for one reading. */
export function hoverLines(r: PointReading): string[] {
  const lines = [`${Math.round(r.wavenumber)} cm⁻¹, ${km(r.intensity)} km/mol`];
  if (r.mode) lines.push(`Mode ${r.mode.number}: ${r.mode.scaled.toFixed(1)} cm⁻¹, ${r.mode.intensity.toFixed(1)} km/mol`);
  if (r.peak) {
    lines.push(`Measured: ${r.peak.wavenumber} cm⁻¹${r.peak.intensity ? ` (${r.peak.intensity})` : ""}${r.peak.label ? `, ${r.peak.label}` : ""}`);
  }
  return lines;
}

/**
 * The crosshair, tooltip, keyboard and live region of an IR chart whose x axis is wavenumber,
 * high on the left. `read` gives the tooltip's lines at a wavenumber, and `start` is where the
 * crosshair first goes when the chart is focused.
 */
export function WavenumberHover({ from, to, read, start, label, plot, children, tooltipTop }: {
  from: number; to: number; read: (wavenumber: number) => string[]; start: number; label: string;
  plot: PlotBox; children: ReactNode;
  /** Where the tooltip's top edge goes, in viewBox units: below the measured-peak labels. */
  tooltipTop?: number;
}) {
  const [cursor, setCursor] = useState<number | null>(null);
  const clamp = (v: number) => Math.min(to, Math.max(from, v));
  const toX = (v: number) => plot.left + ((to - v) / (to - from)) * (plot.right - plot.left);
  const lines = cursor === null ? [] : read(cursor);
  const spoken = lines.join(". ");
  const [announced, setAnnounced] = useState("");
  useEffect(() => {
    if (spoken === "") { setAnnounced(""); return; }
    const timer = setTimeout(() => setAnnounced(spoken), ANNOUNCE_PAUSE_MS);
    return () => clearTimeout(timer);
  }, [spoken]);
  // A focus that comes from a pointer press keeps the crosshair where the pointer is.
  const pressed = useRef(false);

  const pointer = (e: PointerEvent<HTMLDivElement>) => {
    const box = e.currentTarget.getBoundingClientRect();
    if (box.width === 0) return;
    const x = ((e.clientX - box.left) / box.width) * plot.width;
    if (x < plot.left || x > plot.right) { setCursor(null); return; }
    setCursor(clamp(to - ((x - plot.left) / (plot.right - plot.left)) * (to - from)));
  };
  const focus = () => {
    if (cursor !== null || pressed.current) { pressed.current = false; return; }
    setCursor(clamp(start));
  };
  const keys = (e: KeyboardEvent) => {
    const step = e.shiftKey ? BIG_STEP : STEP;
    // The axis runs from high wavenumbers on the left to low ones on the right.
    const moves: Record<string, (v: number) => number> = { ArrowLeft: (v) => v + step, ArrowRight: (v) => v - step,
      Home: () => to, End: () => from };
    const move = moves[e.key];
    if (!move) return;
    e.preventDefault();
    setCursor((v) => clamp(move(v ?? (from + to) / 2)));
  };

  const x = cursor === null ? 0 : toX(cursor);
  const flip = x > plot.width * 0.6;
  return (
    <div role="group" tabIndex={0} className="spectrum-chart"
      aria-label={label}
      onPointerMove={pointer} onPointerDown={(e) => { pressed.current = true; pointer(e); }} onFocus={focus} onKeyDown={keys} onBlur={() => setCursor(null)}
      // A keyboard user keeps the crosshair when the pointer passes over the chart and leaves it.
      onPointerLeave={(e) => { if (document.activeElement !== e.currentTarget) setCursor(null); }}>
      {children}
      {cursor !== null && (
        <>
          <svg className="crosshair-layer" viewBox={`0 0 ${plot.width} ${plot.height}`} aria-hidden="true">
            <line className="crosshair" x1={x} x2={x} y1={plot.top} y2={plot.bottom} />
          </svg>
          <div className="spectrum-tooltip" aria-hidden="true"
            style={{ top: `${((tooltipTop ?? plot.top) / plot.height) * 100}%`,
              ...(flip ? { right: `${100 - (x / plot.width) * 100}%` } : { left: `${(x / plot.width) * 100}%` }) }}>
            {lines.map((l, i) => <div key={`${i}-${l}`}>{l}</div>)}
          </div>
        </>
      )}
      <div role="status" className="sr-only">{announced}</div>
    </div>
  );
}

export function SpectrumHover({ from, to, modes, peaks, curve, plot, children, tooltipTop }: {
  from: number; to: number; modes: readonly Mode[]; peaks: readonly MeasuredPeak[];
  curve: { x: readonly number[]; y: readonly number[] }; plot: PlotBox; children: ReactNode;
  /** Where the tooltip's top edge goes, in viewBox units: below the measured-peak labels. */
  tooltipTop?: number;
}) {
  const real = modes.filter((m) => !m.imaginary && m.scaled >= from && m.scaled <= to);
  const strongest = real.reduce<Mode | null>((best, m) => (best === null || m.intensity > best.intensity ? m : best), null);
  return (
    <WavenumberHover from={from} to={to} plot={plot} tooltipTop={tooltipTop} start={strongest ? strongest.scaled : (from + to) / 2}
      read={(w) => hoverLines(nearestAt(w, modes, peaks, curve))}
      label="IR spectrum chart. Move the pointer over the chart, or use the Left and Right arrow keys (hold Shift for larger steps), to read the wavenumber and intensity; the Home and End keys go to the ends of the axis.">
      {children}
    </WavenumberHover>
  );
}
