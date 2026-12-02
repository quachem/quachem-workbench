// The UV-Vis chart's crosshair and tooltip, as the IR chart has them (SpectrumHover.tsx). The
// researcher moves the pointer over the chart, or focuses it and uses the arrow keys, and the
// workbench draws a vertical line with the axis value, the curve's ε there and the nearest state.
// The axis runs from low to high values on every unit. The same text goes to a live region.
import { useEffect, useRef, useState, type KeyboardEvent, type PointerEvent, type ReactNode } from "react";
import type { PlotBox } from "./SpectrumHover";
import { ANNOUNCE_PAUSE_MS } from "./SpectrumHover";

export interface UvVisReading { lines: string[]; state: number | null }

export function UvVisHover({ from, to, step, read, start, plot, tooltipTop, onState, children }: {
  from: number; to: number;
  /** How far an arrow key moves the cursor on this axis; Shift moves ten times as far. */
  step: number;
  /** The tooltip's lines for the axis value, and the number of the state whose stick the cursor is on, if any. */
  read: (value: number) => UvVisReading;
  /** Where the crosshair starts when the chart gets the keyboard focus. */
  start: number;
  plot: PlotBox; tooltipTop?: number; children: ReactNode;
  onState: (state: number | null) => void;
}) {
  const [cursor, setCursor] = useState<number | null>(null);
  const clamp = (v: number) => Math.min(to, Math.max(from, v));
  const toX = (v: number) => plot.left + ((v - from) / (to - from)) * (plot.right - plot.left);
  const reading = cursor === null ? null : read(cursor);
  const spoken = reading ? reading.lines.join(". ") : "";
  const [announced, setAnnounced] = useState("");
  useEffect(() => {
    if (spoken === "") { setAnnounced(""); return; }
    const timer = setTimeout(() => setAnnounced(spoken), ANNOUNCE_PAUSE_MS);
    return () => clearTimeout(timer);
  }, [spoken]);
  const state = reading ? reading.state : null;
  useEffect(() => { onState(state); }, [state, onState]);
  // A focus that comes from a pointer press keeps the crosshair where the pointer is.
  const pressed = useRef(false);

  const pointer = (e: PointerEvent<HTMLDivElement>) => {
    const box = e.currentTarget.getBoundingClientRect();
    if (box.width === 0) return;
    const x = ((e.clientX - box.left) / box.width) * plot.width;
    if (x < plot.left || x > plot.right) { setCursor(null); return; }
    setCursor(clamp(from + ((x - plot.left) / (plot.right - plot.left)) * (to - from)));
  };
  const focus = () => {
    if (cursor !== null || pressed.current) { pressed.current = false; return; }
    setCursor(clamp(start));
  };
  const keys = (e: KeyboardEvent) => {
    const d = e.shiftKey ? step * 10 : step;
    const moves: Record<string, (v: number) => number> = { ArrowLeft: (v) => v - d, ArrowRight: (v) => v + d,
      Home: () => from, End: () => to };
    const move = moves[e.key];
    if (!move) return;
    e.preventDefault();
    setCursor((v) => clamp(move(v ?? start)));
  };

  const x = cursor === null ? 0 : toX(cursor);
  const flip = x > plot.width * 0.6;
  return (
    <div role="group" tabIndex={0} className="spectrum-chart"
      aria-label="UV-Vis spectrum chart. Move the pointer over the chart, or use the Left and Right arrow keys (hold Shift for larger steps), to read the position, ε and the nearest state; the Home and End keys go to the ends of the axis."
      onPointerMove={pointer} onPointerDown={(e) => { pressed.current = true; pointer(e); }} onFocus={focus} onKeyDown={keys} onBlur={() => setCursor(null)}
      onPointerLeave={(e) => { if (document.activeElement !== e.currentTarget) setCursor(null); }}>
      {children}
      {reading !== null && (
        <>
          <svg className="crosshair-layer" viewBox={`0 0 ${plot.width} ${plot.height}`} aria-hidden="true">
            <line className="crosshair" x1={x} x2={x} y1={plot.top} y2={plot.bottom} />
          </svg>
          <div className="spectrum-tooltip" aria-hidden="true"
            style={{ top: `${((tooltipTop ?? plot.top) / plot.height) * 100}%`,
              ...(flip ? { right: `${100 - (x / plot.width) * 100}%` } : { left: `${(x / plot.width) * 100}%` }) }}>
            {reading.lines.map((l) => <div key={l}>{l}</div>)}
          </div>
        </>
      )}
      <div role="status" className="sr-only">{announced}</div>
    </div>
  );
}
