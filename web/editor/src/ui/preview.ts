// Drag previews. While a drag is in progress the browser moves atoms on screen by itself, so the
// view follows the pointer at the display's frame rate; only the committed edit goes to the
// service when the drag ends. A value drag applies the rigid motion the service sent with the
// value prompt (PreviewOut, from editor/geometry.py's Motion); an atom drag translates the
// dragged atoms. Neither changes a structure.
import type { PreviewOut } from "../api/types";
import type { Vec3 } from "../view/viewer";

const add = (a: Vec3, b: Vec3): Vec3 => [a[0] + b[0], a[1] + b[1], a[2] + b[2]];
const sub = (a: Vec3, b: Vec3): Vec3 => [a[0] - b[0], a[1] - b[1], a[2] - b[2]];
const scale = (a: Vec3, s: number): Vec3 => [a[0] * s, a[1] * s, a[2] * s];
const dot = (a: Vec3, b: Vec3) => a[0] * b[0] + a[1] * b[1] + a[2] * b[2];
const cross = (a: Vec3, b: Vec3): Vec3 => [a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0]];

/** Rodrigues' rotation of p about the line through origin along the unit vector k. */
function rotate(p: Vec3, origin: Vec3, k: Vec3, radians: number): Vec3 {
  const v = sub(p, origin);
  const c = Math.cos(radians);
  const s = Math.sin(radians);
  return add(origin, add(add(scale(v, c), scale(cross(k, v), s)), scale(k, dot(k, v) * (1 - c))));
}

/** Wraps an angle in degrees into (-180, 180], as the service does for dihedrals. */
function wrap(degrees: number): number {
  let x = degrees % 360;
  if (x <= -180) x += 360;
  if (x > 180) x -= 360;
  return x;
}

/** The coordinates a value drag shows for a new distance (Å), angle or dihedral (degrees). */
export function previewValue(coordinates: readonly Vec3[], motion: PreviewOut, value: number): Vec3[] {
  const delta = motion.kind === "dihedral" ? wrap(value - motion.current) : value - motion.current;
  const moving = new Set(motion.atoms);
  return coordinates.map((p, i) => {
    if (!moving.has(i)) return p;
    if (motion.kind === "distance") return add(p, scale(motion.axis, motion.sign * delta));
    return rotate(p, motion.origin, motion.axis, (motion.sign * delta * Math.PI) / 180);
  });
}

/** The value a vertical drag of dy pixels gives, starting from the measured value. */
export function valueFromDrag(motion: PreviewOut, dy: number): string {
  if (motion.kind === "distance") return Math.max(0.3, motion.current - dy * 0.01).toFixed(3);
  if (motion.kind === "angle") return Math.min(180, Math.max(1, motion.current - dy * 0.5)).toFixed(1);
  return (motion.current - dy * 0.5).toFixed(1);
}

/** The coordinates an atom drag shows: the dragged atoms moved by a displacement. */
export function previewMove(coordinates: readonly Vec3[], atoms: readonly number[], by: Vec3): Vec3[] {
  const moving = new Set(atoms);
  return coordinates.map((p, i) => (moving.has(i) ? add(p, by) : p));
}
