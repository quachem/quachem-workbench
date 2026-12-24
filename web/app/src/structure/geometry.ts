// The geometry behind the structure view: bonds from covalent radii when a structure carries
// none, rotation, and an orthographic projection that fits the structure in the view.

export type Vec3 = readonly [number, number, number];

// Covalent radii in ångström (Cordero et al., Dalton Trans. 2008, 2832, Table 2), for the
// elements version 1 accepts most often; others use 1.5 Å.
const RADII: Record<string, number> = { H: 0.31, B: 0.84, C: 0.76, N: 0.71, O: 0.66, F: 0.57,
  Si: 1.11, P: 1.07, S: 1.05, Cl: 1.02, Br: 1.2, I: 1.39, Li: 1.28, Na: 1.66, Mg: 1.41, Al: 1.21,
  K: 2.03, Ca: 1.76, Se: 1.2, As: 1.19, Ge: 1.2 };

export function covalentRadius(element: string): number {
  return RADII[element] ?? 1.5;
}

/** Pairs of atoms closer than 1.2 times the sum of their covalent radii, a common bonding rule. */
export function guessBonds(elements: readonly string[], xyz: readonly Vec3[]): [number, number][] {
  const out: [number, number][] = [];
  for (let i = 0; i < xyz.length; i++) {
    for (let j = i + 1; j < xyz.length; j++) {
      const d = Math.hypot(xyz[i]![0] - xyz[j]![0], xyz[i]![1] - xyz[j]![1], xyz[i]![2] - xyz[j]![2]);
      if (d > 0.1 && d < 1.2 * (covalentRadius(elements[i]!) + covalentRadius(elements[j]!))) out.push([i, j]);
    }
  }
  return out;
}

/** The unit cell's twelve edges, as pairs of the corners withCell adds. */
export const CELL_EDGES: readonly (readonly [number, number])[] = [[0, 1], [0, 2], [0, 4], [1, 3], [1, 5], [2, 3], [2, 6], [3, 7], [4, 5], [4, 6], [5, 7], [6, 7]];

/** The atoms followed by the eight corners of the unit cell, corner n at a·bit0 + b·bit1 + c·bit2. */
export function withCell(xyz: readonly Vec3[], lattice?: readonly (readonly number[])[] | null): readonly Vec3[] {
  if (!lattice) return xyz;
  const corners = Array.from({ length: 8 }, (_, n) => [0, 1, 2].map((k) =>
    lattice.reduce((sum, v, axis) => sum + ((n >> axis) & 1) * v[k]!, 0)) as unknown as Vec3);
  return [...xyz, ...corners];
}

/** Rotate points about the view's y axis by `yaw` and then its x axis by `pitch` (radians),
 * about the centroid of `about`, by default their own. */
export function rotate(xyz: readonly Vec3[], yaw: number, pitch: number, about: readonly Vec3[] = xyz): Vec3[] {
  const n = about.length || 1;
  const c = about.reduce((a, p) => [a[0] + p[0] / n, a[1] + p[1] / n, a[2] + p[2] / n], [0, 0, 0]);
  const [cy, sy, cp, sp] = [Math.cos(yaw), Math.sin(yaw), Math.cos(pitch), Math.sin(pitch)];
  return xyz.map(([x0, y0, z0]) => {
    const [x, y, z] = [x0 - c[0]!, y0 - c[1]!, z0 - c[2]!];
    const x1 = cy * x + sy * z;
    const z1 = -sy * x + cy * z;
    return [x1, cp * y - sp * z1, sp * y + cp * z1] as Vec3;
  });
}

/** Screen positions for points, fitted with a margin into a square of `size` pixels;
 * the screen's y axis points down. `fit` names other points to fit, so that a moving structure
 * keeps one scale. */
export function project(xyz: readonly Vec3[], size: number, margin = 40, fit: readonly Vec3[] = xyz): { x: number; y: number; depth: number }[] {
  const extent = Math.max(1, ...fit.map(([x, y]) => Math.max(Math.abs(x), Math.abs(y))));
  const scale = (size / 2 - margin) / extent;
  return xyz.map(([x, y, z]) => ({ x: size / 2 + x * scale, y: size / 2 - y * scale, depth: z }));
}
