// The viewer's resources. jsdom has no WebGL, so the renderer is a stand-in; everything else is
// three.js itself.
import * as THREE from "three";
import { afterAll, beforeAll, describe, expect, it, vi } from "vitest";
import { dashes } from "./instanced";
import { MoleculeViewer, type Drawing, type ViewState } from "./viewer";

vi.mock("three", async (original) => {
  const three = await original<typeof import("three")>();
  class StandInRenderer {
    domElement = document.createElement("canvas");
    setPixelRatio() {}
    setClearColor() {}
    setSize() {}
    render() {}
    dispose() {}
  }
  return { ...three, WebGLRenderer: StandInRenderer };
});

const DRAWING: Drawing = {
  radius: new Map([["O", 0.63], ["H", 0.32]]),
  colour: new Map([["O", "#ff0d0d"], ["H", "#ffffff"]]),
  palette: { background: "#14171c", selection: "#ffd400", focus: "#4dd0ff", bond: "#9aa3ad", label: "#e8eaed" },
};
const WATER: ViewState = {
  structures: [{ elements: ["O", "H", "H"], coordinates_angstrom: [[0, 0, 0.1173], [0, 0.7572, -0.4692], [0, -0.7572, -0.4692]], bonds: [[0, 1, 1], [0, 2, 1]] }],
  active: 0,
  selection: [1],
};

beforeAll(() => {
  vi.stubGlobal("ResizeObserver", class { observe() {} disconnect() {} });
  vi.stubGlobal("requestAnimationFrame", () => 0);
  vi.stubGlobal("cancelAnimationFrame", () => undefined);
});
afterAll(() => vi.unstubAllGlobals());

function resources(viewer: MoleculeViewer) {
  const geometries = new Set<THREE.BufferGeometry>();
  const materials = new Set<THREE.Material>();
  (viewer as unknown as { scene: THREE.Scene }).scene.traverse((object) => {
    if (object instanceof THREE.Mesh) {
      geometries.add(object.geometry);
      materials.add(object.material as THREE.Material);
    }
  });
  return { geometries, materials };
}

function meshes(viewer: MoleculeViewer): THREE.Mesh[] {
  const out: THREE.Mesh[] = [];
  (viewer as unknown as { scene: THREE.Scene }).scene.traverse((object) => {
    if (object instanceof THREE.Mesh) out.push(object);
  });
  return out;
}

describe("MoleculeViewer", () => {
  it("test_draw_uses_one_mesh_per_material", () => {
    const viewer = new MoleculeViewer(document.createElement("div"), DRAWING);
    viewer.show(WATER, { focus: null });
    // Atoms, bonds and the selected atom's halo: one instanced mesh each.
    const instanced = meshes(viewer).filter((m) => m instanceof THREE.InstancedMesh) as THREE.InstancedMesh[];
    expect(instanced.map((m) => m.count)).toEqual([3, 1, 2]);
    viewer.dispose();
  });

  it("draws 50 frames with a focused, selected atom from the same shared geometries and materials", () => {
    const viewer = new MoleculeViewer(document.createElement("div"), DRAWING);
    const geometries = new Set<THREE.BufferGeometry>();
    const materials = new Set<THREE.Material>();
    for (let i = 0; i < 50; i++) {
      viewer.show(WATER, { focus: i % 3 });
      const now = resources(viewer);
      now.geometries.forEach((g) => geometries.add(g));
      now.materials.forEach((m) => materials.add(m));
    }
    // A sphere, a cylinder and a torus; the atom and bond material, the halo and the ring.
    expect([geometries.size, materials.size]).toEqual([3, 3]);
    viewer.dispose();
  });

  it("draws a dashed line through the marked atoms, and none without a mark", () => {
    const viewer = new MoleculeViewer(document.createElement("div"), DRAWING);
    // Water has one mesh of bonds in the shared cylinder; the dashes are a second one.
    const cylinders = () => meshes(viewer).filter((m): m is THREE.InstancedMesh => m instanceof THREE.InstancedMesh && m.geometry instanceof THREE.CylinderGeometry).map((m) => m.count);
    viewer.show(WATER, { focus: null, coordinate: [1, 0, 2] });
    // Each O-H is 0.9578 Å long: five dashes of 0.12 Å, one every 0.2 Å.
    expect(cylinders()).toEqual([2, 10]);
    viewer.show(WATER, { focus: null, coordinate: null });
    expect(cylinders()).toEqual([2]);
    viewer.dispose();
  });

  it("places the dashes from the first point and ends the last one at the second", () => {
    expect(dashes([[0, 0, 0], [0, 0, 1]], 0.5, 0.25)).toEqual([[[0, 0, 0], [0, 0, 0.5]], [[0, 0, 0.75], [0, 0, 1]]]);
  });

  it("test_pick_returns_atom_from_instance_id", () => {
    const viewer = new MoleculeViewer(document.createElement("div"), DRAWING);
    viewer.show(WATER, { focus: null });
    const atoms = meshes(viewer).find((m) => m instanceof THREE.InstancedMesh && m.count === 3)!;
    const hits: THREE.Intersection[] = [];
    atoms.raycast(new THREE.Raycaster(new THREE.Vector3(0, 0.7572, 10), new THREE.Vector3(0, 0, -1)), hits);
    const first = hits.sort((a, b) => a.distance - b.distance)[0]!;
    expect(first.instanceId).toBe(1);
    expect((atoms.userData as { targets: unknown[] }).targets[first.instanceId!]).toEqual({ atom: 1 });
    viewer.dispose();
  });

  it("frees every geometry and material it created when it is disposed", () => {
    const viewer = new MoleculeViewer(document.createElement("div"), DRAWING);
    viewer.show(WATER, { focus: 0 });
    const { geometries, materials } = resources(viewer);
    const freed: unknown[] = [];
    for (const item of [...geometries, ...materials]) item.addEventListener("dispose", () => freed.push(item));
    viewer.dispose();
    expect(freed.length).toBe(geometries.size + materials.size);
    expect(resources(viewer).geometries.size).toBe(0);
  });

  it("gives each atom label the view's background and an offset, so the label text keeps its contrast over any atom colour", () => {
    const host = document.createElement("div");
    const viewer = new MoleculeViewer(host, DRAWING);
    viewer.display.labels = true;
    viewer.show(WATER, { focus: null });
    const objects: HTMLElement[] = [];
    (viewer as unknown as { scene: THREE.Scene }).scene.traverse((o) => {
      const element = (o as unknown as { element?: HTMLElement }).element;
      if (element) objects.push(element);
    });
    expect(objects.map((e) => [e.textContent, e.style.color, e.style.backgroundColor])).toEqual([
      ["O1", "rgb(232, 234, 237)", "rgb(20, 23, 28)"],
      ["H2", "rgb(232, 234, 237)", "rgb(20, 23, 28)"],
      ["H3", "rgb(232, 234, 237)", "rgb(20, 23, 28)"],
    ]);
    viewer.dispose();
  });

  it("labels only the selected atoms above 500 atoms", () => {
    const viewer = new MoleculeViewer(document.createElement("div"), DRAWING);
    viewer.display.labels = true;
    const n = 600;
    viewer.show({ structures: [{ elements: Array(n).fill("H"), coordinates_angstrom: Array.from({ length: n }, (_, i) => [i, 0, 0] as [number, number, number]), bonds: [] }],
      active: 0, selection: [4, 9] }, { focus: null });
    const texts: string[] = [];
    (viewer as unknown as { scene: THREE.Scene }).scene.traverse((o) => {
      const element = (o as unknown as { element?: HTMLElement }).element;
      if (element) texts.push(element.textContent ?? "");
    });
    expect(texts).toEqual(["H5", "H10"]);
    viewer.dispose();
  });

  it("fits the camera again when a structure grows from one atom to two, but not from two to three", () => {
    const viewer = new MoleculeViewer(document.createElement("div"), DRAWING);
    const fits: unknown[] = [];
    const original = viewer.fit.bind(viewer);
    viewer.fit = (atoms?: readonly number[] | null) => {
      fits.push(atoms ?? null);
      original(atoms);
    };
    const grow = (n: number): ViewState => ({
      structures: [{ elements: Array(n).fill("H"), coordinates_angstrom: Array.from({ length: n }, (_, i) => [i, 0, 0] as [number, number, number]), bonds: [] }],
      active: 0,
      selection: [],
    });
    viewer.show(grow(1), { focus: null });
    viewer.show(grow(2), { focus: null });
    viewer.show(grow(3), { focus: null });
    expect(fits.length).toBe(2);
    viewer.dispose();
  });

  it("draws the twelve cell edges and the images it is asked for", () => {
    const viewer = new MoleculeViewer(document.createElement("div"), DRAWING);
    const crystal: ViewState = { structures: [{ elements: ["O"], coordinates_angstrom: [[0, 0, 0]], bonds: [],
      lattice: [[3, 0, 0], [0, 3, 0], [0, 0, 3]], pbc: [true, true, false] }], active: 0, selection: [] };
    viewer.display.images = [1, 1, 1];
    viewer.show(crystal, { focus: null });
    const lines: THREE.LineSegments[] = [];
    (viewer as unknown as { scene: THREE.Scene }).scene.traverse((o) => { if (o instanceof THREE.LineSegments) lines.push(o); });
    expect(lines[0]!.geometry.getAttribute("position").count).toBe(24);
    // The home cell and 8 images in the periodic a-b plane: nine atom meshes.
    expect(meshes(viewer).filter((m) => m instanceof THREE.InstancedMesh).length).toBe(9);
    viewer.dispose();
  });

  it("frames every atom of a structure opened over another, and keeps the camera for an edit of it", () => {
    const viewer = new MoleculeViewer(document.createElement("div"), DRAWING);
    const camera = (viewer as unknown as { camera: THREE.PerspectiveCamera }).camera;
    const inView = (coordinates: readonly (readonly [number, number, number])[]) => coordinates.every(([x, y, z]) => {
      camera.updateMatrixWorld();
      const p = new THREE.Vector3(x, y, z).project(camera);
      return Math.abs(p.x) <= 1 && Math.abs(p.y) <= 1 && p.z < 1;
    });
    viewer.show({ ...WATER, key: "session-1:m1" }, { focus: null });
    // A 30 Å chain far from the water, as a protein file opened over it is.
    const chain = Array.from({ length: 20 }, (_, i) => [40 + 1.5 * i, -20, 10] as [number, number, number]);
    const protein: ViewState = { structures: [{ elements: Array(20).fill("O"), coordinates_angstrom: chain, bonds: [] }], active: 0, selection: [], key: "session-2:m1" };
    viewer.show(protein, { focus: null });
    expect(inView(chain)).toBe(true);
    const before = camera.position.clone();
    viewer.show({ ...protein, structures: [{ ...protein.structures[0]!, coordinates_angstrom: [[200, 0, 0], ...chain.slice(1)] }] }, { focus: null });
    expect(camera.position.equals(before)).toBe(true);
    viewer.dispose();
  });

  it("frames a crystal's unit cell and the images drawn around it", () => {
    const viewer = new MoleculeViewer(document.createElement("div"), DRAWING);
    const camera = (viewer as unknown as { camera: THREE.PerspectiveCamera }).camera;
    const lattice = [[5.64, 0, 0], [0, 5.64, 0], [0, 0, 5.64]] as const;
    const crystal: ViewState = { structures: [{ elements: ["O"], coordinates_angstrom: [[0, 0, 0]], bonds: [], lattice, pbc: [true, true, true] }], active: 0, selection: [], key: "s:m1" };
    viewer.display.images = [1, 1, 1];
    viewer.show(crystal, { focus: null });
    camera.updateMatrixWorld();
    for (const corner of [[-5.64, -5.64, -5.64], [11.28, 11.28, 11.28], [-5.64, 11.28, -5.64]] as const) {
      const p = new THREE.Vector3(...corner).project(camera);
      expect(Math.max(Math.abs(p.x), Math.abs(p.y))).toBeLessThanOrEqual(1);
    }
    viewer.dispose();
  });
});
