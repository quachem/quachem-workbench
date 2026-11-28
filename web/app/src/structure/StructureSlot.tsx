// The slot where the interface shows a structure. Today it holds a light ball-and-stick view
// that the researcher turns by dragging or with the arrow keys. The 3D editor (Plan 5) renders
// into this slot instead: this file is the only one the interface changes to embed it, and
// every screen that shows or edits a structure goes through it.
import { useId, useMemo, useRef, useState, type KeyboardEvent, type PointerEvent } from "react";
import type { Molecule } from "../api/types";
import { contrast, LIGHT } from "../ui/tokens";
import { covalentRadius, guessBonds, project, rotate, type Vec3 } from "./geometry";

const SIZE = 360;
// The workbench's own element colours; text-free shapes, so each atom also carries its symbol.
export const COLOURS: Record<string, string> = { H: "#e8ecef", C: "#4b5560", N: "#3d6fd6", O: "#cc3d36",
  F: "#4fb35a", Cl: "#3aa34a", Br: "#9b4a2c", I: "#7b3fa0", S: "#d1b02f", P: "#e08a2e" };
export const OTHER_ELEMENT = "#b07cc6";

/** The class of an atom's symbol: the dark label on a light atom, the light one on a dark atom, whichever reads better. */
export function labelClass(fill: string): "atom-label" | "atom-label dark" {
  return contrast(LIGHT.atomLabelDark, fill) > contrast(LIGHT.atomLabel, fill) ? "atom-label dark" : "atom-label";
}

/**
 * `size` is the drawn width and height in pixels, 360 by default. Below 240 pixels the view is a
 * thumbnail, in which the atoms keep their colours but not their symbols, which would be too small
 * to read; a screen that shows a thumbnail states the formula beside it.
 */
export function StructureSlot({ molecule, label, size = SIZE }: { molecule: Molecule; label: string; size?: number }) {
  const thumbnail = size < 240;
  const [view, setView] = useState({ yaw: 0.6, pitch: 0.35 });
  const drag = useRef<{ x: number; y: number } | null>(null);
  const help = useId();
  const xyz = molecule.coordinates_angstrom as unknown as Vec3[];
  const bonds = useMemo(() => (molecule.bonds && molecule.bonds.length > 0
    ? molecule.bonds.map((b) => [b[0], b[1]] as [number, number])
    : guessBonds(molecule.elements, xyz)), [molecule, xyz]);
  const points = project(rotate(xyz, view.yaw, view.pitch), SIZE);
  const order = points.map((_, i) => i).sort((a, b) => points[a]!.depth - points[b]!.depth);
  const turn = (dyaw: number, dpitch: number) => setView((v) => ({ yaw: v.yaw + dyaw, pitch: v.pitch + dpitch }));
  const keys = (e: KeyboardEvent) => {
    const step = e.shiftKey ? 0.5 : 0.15;
    const moves: Record<string, [number, number]> = { ArrowLeft: [-step, 0], ArrowRight: [step, 0],
      ArrowUp: [0, -step], ArrowDown: [0, step] };
    if (moves[e.key]) { e.preventDefault(); turn(...moves[e.key]!); }
    if (e.key === "Home") { e.preventDefault(); setView({ yaw: 0.6, pitch: 0.35 }); }
  };
  const down = (e: PointerEvent) => { drag.current = { x: e.clientX, y: e.clientY }; (e.target as Element).setPointerCapture?.(e.pointerId); };
  const move = (e: PointerEvent) => {
    if (!drag.current) return;
    turn((e.clientX - drag.current.x) / 120, (e.clientY - drag.current.y) / 120);
    drag.current = { x: e.clientX, y: e.clientY };
  };
  return (
    <figure className="structure">
      <svg viewBox={`0 0 ${SIZE} ${SIZE}`} width={size} height={size} tabIndex={0} role="img"
        aria-label={`${label}: ${molecule.elements.length} atoms`} aria-describedby={help}
        onKeyDown={keys} onPointerDown={down} onPointerMove={move} onPointerUp={() => { drag.current = null; }}>
        {bonds.map(([a, b]) => (
          <line key={`${a}-${b}`} className="bond" x1={points[a]!.x} y1={points[a]!.y} x2={points[b]!.x} y2={points[b]!.y} />
        ))}
        {order.map((i) => {
          const e = molecule.elements[i]!;
          const r = 6 + 10 * covalentRadius(e);
          return (
            <g key={i}>
              <circle cx={points[i]!.x} cy={points[i]!.y} r={r} fill={COLOURS[e] ?? OTHER_ELEMENT} className="atom" />
              {!thumbnail && <text x={points[i]!.x} y={points[i]!.y + 4} textAnchor="middle" className={labelClass(COLOURS[e] ?? OTHER_ELEMENT)}>{e}</text>}
            </g>
          );
        })}
      </svg>
      <figcaption id={help} className="mt-1 text-xs text-muted-foreground">{thumbnail
        ? "Drag, or use the arrow keys, to turn the structure."
        : "Drag, or use the arrow keys (Shift for larger steps), to turn the structure; Home resets the view."}</figcaption>
    </figure>
  );
}
