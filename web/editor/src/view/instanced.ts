// Instanced drawing for the viewer: every atom of a structure is one instance of one sphere, and
// every bond line one instance of one cylinder, so a 20,000-atom protein is a few draw calls
// (docs/superpowers/specs/2026-12-08-editors-for-rd-design.md, "Large systems"). Each instance
// carries its own colour; picking reads the instance under the pointer and maps it back to the
// atom or bond it draws.
import * as THREE from "three";

export type Vec3 = readonly [number, number, number];

/** What an instance of a pickable mesh draws. */
export type InstanceTarget = { readonly atom: number } | { readonly bond: readonly [number, number] };

/** One sphere or cylinder to draw: where, how large, which colour, and what it stands for. */
export interface SphereInstance {
  readonly at: Vec3;
  readonly radius: number;
  readonly colour: string;
  readonly target?: InstanceTarget;
}

export interface CylinderInstance {
  readonly from: Vec3;
  readonly to: Vec3;
  /** Scale of the unit cylinder's radius. */
  readonly width: number;
  readonly colour: string;
  readonly target?: InstanceTarget;
}

const UP = new THREE.Vector3(0, 1, 0);
const matrix = new THREE.Matrix4();
const position = new THREE.Vector3();
const quaternion = new THREE.Quaternion();
const scale = new THREE.Vector3();
const colour = new THREE.Color();

/** An instanced mesh of spheres, or null for none. The targets ride in userData.targets. */
export function sphereMesh(geometry: THREE.BufferGeometry, material: THREE.Material, items: readonly SphereInstance[]): THREE.InstancedMesh | null {
  if (items.length === 0) return null;
  const mesh = new THREE.InstancedMesh(geometry, material, items.length);
  items.forEach((item, i) => {
    position.set(item.at[0], item.at[1], item.at[2]);
    scale.setScalar(item.radius);
    matrix.compose(position, quaternion.identity(), scale);
    mesh.setMatrixAt(i, matrix);
    mesh.setColorAt(i, colour.set(item.colour));
  });
  mesh.instanceMatrix.needsUpdate = true;
  if (mesh.instanceColor) mesh.instanceColor.needsUpdate = true;
  mesh.userData = { targets: items.map((item) => item.target ?? null) };
  mesh.computeBoundingSphere();
  return mesh;
}

/** An instanced mesh of cylinders from each instance's start to its end, or null for none. */
export function cylinderMesh(geometry: THREE.BufferGeometry, material: THREE.Material, items: readonly CylinderInstance[]): THREE.InstancedMesh | null {
  const drawn = items.filter((item) => item.from.some((v, k) => v !== item.to[k]));
  if (drawn.length === 0) return null;
  const mesh = new THREE.InstancedMesh(geometry, material, drawn.length);
  const start = new THREE.Vector3();
  const end = new THREE.Vector3();
  drawn.forEach((item, i) => {
    start.set(item.from[0], item.from[1], item.from[2]);
    end.set(item.to[0], item.to[1], item.to[2]);
    const axis = end.clone().sub(start);
    const length = axis.length();
    position.copy(start).add(end).multiplyScalar(0.5);
    quaternion.setFromUnitVectors(UP, axis.normalize());
    scale.set(item.width, length, item.width);
    matrix.compose(position, quaternion, scale);
    mesh.setMatrixAt(i, matrix);
    mesh.setColorAt(i, colour.set(item.colour));
  });
  mesh.instanceMatrix.needsUpdate = true;
  if (mesh.instanceColor) mesh.instanceColor.needsUpdate = true;
  mesh.userData = { targets: drawn.map((item) => item.target ?? null) };
  mesh.computeBoundingSphere();
  return mesh;
}

/** The dashes along a line through the points: each piece starts with a dash at its first point. */
export function dashes(points: readonly Vec3[], dash: number, gap: number): [Vec3, Vec3][] {
  const out: [Vec3, Vec3][] = [];
  for (let k = 1; k < points.length; k++) {
    const p = points[k - 1]!;
    const q = points[k]!;
    const length = Math.hypot(q[0] - p[0], q[1] - p[1], q[2] - p[2]);
    const at = (d: number): Vec3 => [0, 1, 2].map((i) => p[i]! + ((q[i]! - p[i]!) * d) / length) as unknown as Vec3;
    for (let d = 0; d < length; d += dash + gap) out.push([at(d), at(Math.min(d + dash, length))]);
  }
  return out;
}

/** What a ray hit on an instanced mesh stands for, or null. */
export function targetOf(hit: THREE.Intersection): InstanceTarget | null {
  const targets = (hit.object.userData as { targets?: (InstanceTarget | null)[] }).targets;
  if (!targets || hit.instanceId === undefined) return null;
  return targets[hit.instanceId] ?? null;
}

/** Sphere detail by atom count: 32 by 16 segments up to 5,000 atoms, 12 by 8 above. */
export function sphereDetail(atoms: number): readonly [number, number] {
  return atoms > 5000 ? [12, 8] : [32, 16];
}
