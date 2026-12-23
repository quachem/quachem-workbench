// The cartoon of protein chains: a smooth Catmull-Rom curve through the CA atoms of each chain
// segment, drawn as a round tube for loops, a flat ribbon for helices and a flat arrow for strands,
// from the secondary structure the file gave (docs/superpowers/specs/2026-12-08-editors-for-rd-
// design.md, "Biochemistry"). The ribbon's flat side follows the carbonyl oxygens, as in PyMOL and
// Mol*. A gap of more than 4.2 Å between consecutive CA atoms breaks the chain into segments.
import * as THREE from "three";
import type { Vec3 } from "./instanced";

export type Secondary = "helix" | "strand" | "none";

/** One residue on the cartoon: its CA position, the carbonyl oxygen that orients the ribbon
 * (when the residue has one), its chain, secondary structure and colour. */
export interface CartoonResidue {
  readonly ca: Vec3;
  readonly o: Vec3 | null;
  readonly chain: string;
  readonly secondary: Secondary;
  readonly colour: string;
}

export const MAX_CA_GAP = 4.2;
/** Curve samples between two residues, and the points of a cross-section. */
export const SAMPLES_PER_RESIDUE = 6;
export const SIDES = 8;

const distance = (a: Vec3, b: Vec3) => Math.hypot(a[0] - b[0], a[1] - b[1], a[2] - b[2]);

/** The residues split into runs that the cartoon draws as one curve: same chain, consecutive CA
 * atoms at most MAX_CA_GAP apart. Runs of one residue are left out. */
export function segments(residues: readonly CartoonResidue[]): CartoonResidue[][] {
  const out: CartoonResidue[][] = [];
  let run: CartoonResidue[] = [];
  for (const r of residues) {
    const last = run[run.length - 1];
    if (last && (last.chain !== r.chain || distance(last.ca, r.ca) > MAX_CA_GAP)) {
      if (run.length > 1) out.push(run);
      run = [];
    }
    run.push(r);
  }
  if (run.length > 1) out.push(run);
  return out;
}

/** The half-width and half-thickness of the cross-section at a point of a residue: `along` runs
 * from 0 at the residue to 1 at the next. A strand's last residue narrows to a point, the
 * arrowhead. */
export function crossSection(kind: Secondary, along: number, lastOfStrand: boolean): readonly [number, number] {
  if (kind === "helix") return [0.75, 0.18];
  if (kind === "strand") return lastOfStrand ? [1.1 * (1 - along), 0.18] : [0.6, 0.18];
  return [0.22, 0.22];
}

/** The vertices one segment adds: one ring of SIDES points for each sample. */
export function vertexCount(residues: number): number {
  return ((residues - 1) * SAMPLES_PER_RESIDUE + 1) * SIDES;
}

/** A mesh of every segment's tube, ribbon and arrows with per-vertex colours. */
export function cartoonGeometry(residues: readonly CartoonResidue[]): THREE.BufferGeometry {
  const positions: number[] = [];
  const colours: number[] = [];
  const indices: number[] = [];
  const colour = new THREE.Color();
  for (const run of segments(residues)) {
    const curve = new THREE.CatmullRomCurve3(run.map((r) => new THREE.Vector3(...r.ca)), false, "centripetal");
    const samples = (run.length - 1) * SAMPLES_PER_RESIDUE;
    let previousNormal: THREE.Vector3 | null = null;
    const base = positions.length / 3;
    for (let k = 0; k <= samples; k++) {
      const t = k / samples;
      const point = curve.getPointAt(t);
      const tangent = curve.getTangentAt(t).normalize();
      const index = Math.min(run.length - 1, Math.floor(k / SAMPLES_PER_RESIDUE));
      const along = (k % SAMPLES_PER_RESIDUE) / SAMPLES_PER_RESIDUE;
      const residue = run[index]!;
      // The ribbon's width lies along the CA-to-O direction, made perpendicular to the curve.
      // Without a carbonyl oxygen (a CA-only trace) the ribbon lies along the curve's bend: from
      // the CA towards the middle of its two neighbours.
      const prev = run[index - 1] ?? residue;
      const after = run[index + 1] ?? residue;
      let normal = residue.o
        ? new THREE.Vector3(residue.o[0] - residue.ca[0], residue.o[1] - residue.ca[1], residue.o[2] - residue.ca[2])
        : new THREE.Vector3((prev.ca[0] + after.ca[0]) / 2 - residue.ca[0], (prev.ca[1] + after.ca[1]) / 2 - residue.ca[1],
          (prev.ca[2] + after.ca[2]) / 2 - residue.ca[2]);
      if (normal.lengthSq() < 1e-6 && previousNormal) normal = previousNormal.clone();
      normal.sub(tangent.clone().multiplyScalar(normal.dot(tangent)));
      if (normal.lengthSq() < 1e-8) normal = new THREE.Vector3(1, 0, 0).cross(tangent);
      if (normal.lengthSq() < 1e-8) normal = new THREE.Vector3(0, 1, 0).cross(tangent);
      normal.normalize();
      if (previousNormal && normal.dot(previousNormal) < 0) normal.negate();
      previousNormal = normal;
      const binormal = tangent.clone().cross(normal).normalize();
      const next = run[index + 1];
      const lastOfStrand = residue.secondary === "strand" && (!next || next.secondary !== "strand");
      const [width, thickness] = crossSection(residue.secondary, along, lastOfStrand);
      colour.set(residue.colour);
      for (let side = 0; side < SIDES; side++) {
        const angle = (side / SIDES) * Math.PI * 2;
        const offset = normal.clone().multiplyScalar(Math.cos(angle) * width).add(binormal.clone().multiplyScalar(Math.sin(angle) * thickness));
        positions.push(point.x + offset.x, point.y + offset.y, point.z + offset.z);
        colours.push(colour.r, colour.g, colour.b);
      }
      if (k > 0) {
        const ring = base + k * SIDES;
        const before = ring - SIDES;
        for (let side = 0; side < SIDES; side++) {
          const nextSide = (side + 1) % SIDES;
          indices.push(before + side, ring + side, ring + nextSide, before + side, ring + nextSide, before + nextSide);
        }
      }
    }
  }
  const geometry = new THREE.BufferGeometry();
  geometry.setAttribute("position", new THREE.Float32BufferAttribute(positions, 3));
  geometry.setAttribute("color", new THREE.Float32BufferAttribute(colours, 3));
  geometry.setIndex(indices);
  geometry.computeVertexNormals();
  return geometry;
}
