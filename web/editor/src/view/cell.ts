// The unit cell and the periodic images of a structure with a lattice: the twelve edges of the
// cell with its a, b and c axes labelled, the translations of the neighbouring cells the images
// command asks for, and where each half of a bond that crosses a cell face ends.
import type { Vec3 } from "./instanced";

export type Lattice = readonly [Vec3, Vec3, Vec3];

const add = (a: Vec3, b: Vec3): Vec3 => [a[0] + b[0], a[1] + b[1], a[2] + b[2]];
const scale = (a: Vec3, s: number): Vec3 => [a[0] * s, a[1] * s, a[2] * s];

/** A lattice translation n_a a + n_b b + n_c c. */
export function translation(lattice: Lattice, image: readonly [number, number, number]): Vec3 {
  return add(add(scale(lattice[0], image[0]), scale(lattice[1], image[1])), scale(lattice[2], image[2]));
}

/** The twelve edges of the cell at the origin, as pairs of corners. */
export function cellEdges(lattice: Lattice): [Vec3, Vec3][] {
  const corner = (i: number, j: number, k: number) => translation(lattice, [i, j, k]);
  const edges: [Vec3, Vec3][] = [];
  for (const [i, j] of [[0, 0], [1, 0], [0, 1], [1, 1]] as const) {
    edges.push([corner(0, i, j), corner(1, i, j)]);
    edges.push([corner(i, 0, j), corner(i, 1, j)]);
    edges.push([corner(i, j, 0), corner(i, j, 1)]);
  }
  return edges;
}

/** Every neighbouring-cell translation within the counts along a, b and c, the home cell left out,
 * and only along periodic directions. */
export function imageShifts(counts: readonly [number, number, number], pbc: readonly [boolean, boolean, boolean]): [number, number, number][] {
  const range = (n: number, periodic: boolean) => (periodic ? Array.from({ length: 2 * n + 1 }, (_, i) => i - n) : [0]);
  const out: [number, number, number][] = [];
  for (const i of range(counts[0], pbc[0])) {
    for (const j of range(counts[1], pbc[1])) {
      for (const k of range(counts[2], pbc[2])) {
        if (i !== 0 || j !== 0 || k !== 0) out.push([i, j, k]);
      }
    }
  }
  return out;
}

/** The two half-bonds of a bond from a to the image of b in the cell `image`: from a to the
 * middle of a and that image, and from b to the middle of b and the image of a in the opposite
 * cell. A bond within one cell (image 0 0 0) is one line from a to b. */
export function bondHalves(a: Vec3, b: Vec3, lattice: Lattice | null, image: readonly [number, number, number] | null): [Vec3, Vec3][] {
  if (!lattice || !image || (image[0] === 0 && image[1] === 0 && image[2] === 0)) return [[a, b]];
  const shift = translation(lattice, image);
  const bImage = add(b, shift);
  const aImage = add(a, scale(shift, -1));
  const mid = (p: Vec3, q: Vec3): Vec3 => [(p[0] + q[0]) / 2, (p[1] + q[1]) / 2, (p[2] + q[2]) / 2];
  return [[a, mid(a, bImage)], [b, mid(b, aImage)]];
}
