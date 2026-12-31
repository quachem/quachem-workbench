// The slot where the interface shows a structure. Today it holds a light ball-and-stick view
// that the researcher turns by dragging or with the arrow keys. The 3D editor (Plan 5) renders
// into this slot instead: this file is the only one the interface changes to embed it, and
// every screen that shows or edits a structure goes through it.
import { useId, useMemo, useRef, useState, type KeyboardEvent, type PointerEvent } from "react";
import { RotateCcw } from "lucide-react";
import { Button } from "@/components/ui/button";
import type { Molecule } from "../api/types";
import { contrast, LIGHT } from "../ui/tokens";
import { CELL_EDGES, covalentRadius, guessBonds, project, rotate, withCell, type Vec3 } from "./geometry";

const SIZE = 360;
const FIRST_VIEW = { yaw: 0.6, pitch: 0.35 };

/**
 * The turn, in radians, for a drag of `pixels` across a viewer `extent` pixels wide (a horizontal
 * drag) or high (a vertical one): a drag across the whole viewer turns the structure once (2π), at
 * any size or zoom, because the extent is the viewer's rendered size.
 */
export function dragAngle(pixels: number, extent: number): number {
  return extent > 0 ? (pixels / extent) * 2 * Math.PI : 0;
}
// The workbench's own element colours; text-free shapes, so each atom also carries its symbol.
export const COLOURS: Record<string, string> = { H: "#e8ecef", C: "#4b5560", N: "#3d6fd6", O: "#cc3d36",
  F: "#4fb35a", Cl: "#3aa34a", Br: "#9b4a2c", I: "#7b3fa0", S: "#d1b02f", P: "#e08a2e" };
export const OTHER_ELEMENT = "#b07cc6";

/** The class of an atom's symbol: the dark label on a light atom, the light one on a dark atom, whichever reads better. */
export function labelClass(fill: string): "atom-label" | "atom-label dark" {
  return contrast(LIGHT.atomLabelDark, fill) > contrast(LIGHT.atomLabel, fill) ? "atom-label dark" : "atom-label";
}

/** An atom's name as the NMR view gives it: its element and 1-based number, such as "H7". */
export const atomName = (elements: readonly string[], i: number) => `${elements[i]}${i + 1}`;

/**
 * `size` is the drawn width and height in pixels, 360 by default. Below 240 pixels the view is a
 * thumbnail, in which the atoms keep their colours but not their symbols, which would be too small
 * to read; a screen that shows a thumbnail states the formula beside it. With `numbered`, each atom
 * shows its element and 1-based number; `highlight` rings the atoms it holds (0-based) and the
 * caption names them; with `onAtomClick`, each atom is a button that reports its 0-based index.
 * `fit` names the points the view is centred on and scaled to, for a structure that moves.
 */
export function StructureSlot({ molecule, label, size = SIZE, numbered = false, highlight, onAtomClick, lattice, fit }: {
  fit?: readonly Vec3[];
  molecule: Molecule; label: string; size?: number; numbered?: boolean; highlight?: ReadonlySet<number>;
  onAtomClick?: (atom: number) => void;
  /** The lattice vectors in ångström: the unit cell is drawn as an outline about the atoms. */
  lattice?: readonly (readonly number[])[] | null;
}) {
  const thumbnail = size < 240;
  const [view, setView] = useState(FIRST_VIEW);
  const drag = useRef<{ x: number; y: number } | null>(null);
  const help = useId();
  const xyz = molecule.coordinates_angstrom as unknown as Vec3[];
  const bonds = useMemo(() => (molecule.bonds && molecule.bonds.length > 0
    ? molecule.bonds.map((b) => [b[0], b[1]] as [number, number])
    : guessBonds(molecule.elements, xyz)), [molecule, xyz]);
  // The atoms and the cell's corners share one frame, centred on all of them, or on the points of `fit`.
  const framed = useMemo(() => withCell(xyz, lattice), [xyz, lattice]);
  const placed = project(rotate(framed, view.yaw, view.pitch, fit), SIZE, undefined, fit && rotate(fit, view.yaw, view.pitch));
  const points = placed.slice(0, xyz.length);
  const corners = placed.slice(xyz.length);
  const order = points.map((_, i) => i).sort((a, b) => points[a]!.depth - points[b]!.depth);
  const turn = (dyaw: number, dpitch: number) => setView((v) => ({ yaw: v.yaw + dyaw, pitch: v.pitch + dpitch }));
  const keys = (e: KeyboardEvent) => {
    const step = e.shiftKey ? 0.5 : 0.15;
    const moves: Record<string, [number, number]> = { ArrowLeft: [-step, 0], ArrowRight: [step, 0],
      ArrowUp: [0, -step], ArrowDown: [0, step] };
    if (moves[e.key]) { e.preventDefault(); turn(...moves[e.key]!); }
    if (e.key === "Home") { e.preventDefault(); setView(FIRST_VIEW); }
  };
  const down = (e: PointerEvent) => { drag.current = { x: e.clientX, y: e.clientY }; (e.target as Element).setPointerCapture?.(e.pointerId); };
  // A drag ends when the button is released, or when the browser cancels it or takes the pointer away.
  const end = () => { drag.current = null; };
  const move = (e: PointerEvent<SVGSVGElement>) => {
    if (!drag.current) return;
    const box = e.currentTarget.getBoundingClientRect();
    turn(dragAngle(e.clientX - drag.current.x, box.width), dragAngle(e.clientY - drag.current.y, box.height));
    drag.current = { x: e.clientX, y: e.clientY };
  };
  return (
    <figure className="structure">
      <svg viewBox={`0 0 ${SIZE} ${SIZE}`} width={size} height={size} tabIndex={0} role="img"
        aria-label={`${label}: ${molecule.elements.length} atoms`} aria-describedby={help}
        onKeyDown={keys} onPointerDown={down} onPointerMove={move} onPointerUp={end}
        onPointerCancel={end} onLostPointerCapture={end}>
        {corners.length === 8 && CELL_EDGES.map(([a, b]) => (
          <line key={`cell-${a}-${b}`} className="cell-edge" data-testid="cell-edge" x1={corners[a]!.x} y1={corners[a]!.y} x2={corners[b]!.x} y2={corners[b]!.y} />
        ))}
        {bonds.map(([a, b]) => (
          <line key={`${a}-${b}`} className="bond" x1={points[a]!.x} y1={points[a]!.y} x2={points[b]!.x} y2={points[b]!.y} />
        ))}
        {order.map((i) => {
          const e = molecule.elements[i]!;
          const r = 6 + 10 * covalentRadius(e);
          const name = atomName(molecule.elements, i);
          const activate = (ev: KeyboardEvent) => {
            if (ev.key === "Enter" || ev.key === " ") { ev.preventDefault(); ev.stopPropagation(); onAtomClick!(i); }
          };
          const clickable = onAtomClick ? { role: "button", tabIndex: 0, "aria-label": `Atom ${name}`,
            onClick: () => onAtomClick(i), onKeyDown: activate, onPointerDown: (ev: PointerEvent) => ev.stopPropagation() } : {};
          return (
            <g key={i} {...clickable}>
              <circle cx={points[i]!.x} cy={points[i]!.y} r={r} fill={COLOURS[e] ?? OTHER_ELEMENT}
                className={highlight?.has(i) ? "atom highlighted" : "atom"} />
              {!thumbnail && <text x={points[i]!.x} y={points[i]!.y + 4} textAnchor="middle" className={labelClass(COLOURS[e] ?? OTHER_ELEMENT)}>{e}</text>}
              {numbered && <text x={points[i]!.x + r + 2} y={points[i]!.y - r + 2} className="atom-number">{name}</text>}
            </g>
          );
        })}
      </svg>
      <figcaption id={help} className="mt-1 text-xs text-muted-foreground">{thumbnail
        ? "Drag, or use the arrow keys, to turn the structure."
        : "Drag to turn the structure, or use the arrow keys (hold Shift for larger steps). The Home key or Reset view returns to the first view."}</figcaption>
      {highlight && highlight.size > 0 && (
        <p className="mt-1 text-xs">{`Highlighted: ${[...highlight].sort((a, b) => a - b).map((i) => atomName(molecule.elements, i)).join(", ")}`}</p>
      )}
      {!thumbnail && (
        <Button type="button" size="sm" variant="outline" className="mt-1" onClick={() => setView(FIRST_VIEW)}>
          <RotateCcw />Reset view</Button>
      )}
    </figure>
  );
}
