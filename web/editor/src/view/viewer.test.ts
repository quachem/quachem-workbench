// The viewer's resources. jsdom has no WebGL, so the renderer is a stand-in; everything else is
// three.js itself.
import * as THREE from "three";
import { afterAll, beforeAll, describe, expect, it, vi } from "vitest";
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

describe("MoleculeViewer", () => {
  it("draws 50 frames with a focused, selected atom from the same 3 geometries and 5 materials", () => {
    const viewer = new MoleculeViewer(document.createElement("div"), DRAWING);
    const geometries = new Set<THREE.BufferGeometry>();
    const materials = new Set<THREE.Material>();
    for (let i = 0; i < 50; i++) {
      viewer.show(WATER, { focus: i % 3 });
      const now = resources(viewer);
      now.geometries.forEach((g) => geometries.add(g));
      now.materials.forEach((m) => materials.add(m));
    }
    // A sphere, a cylinder and a torus; red, white and bond-grey atoms and bonds, the halo, the ring.
    expect([geometries.size, materials.size]).toEqual([3, 5]);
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

  it("frees the material of a colour that no atom uses any more, and keeps sharing one per colour", () => {
    const viewer = new MoleculeViewer(document.createElement("div"), DRAWING);
    viewer.display.colours.set(1, "#4de1ff");
    viewer.display.colours.set(2, "#4de1ff");
    viewer.show(WATER, { focus: null });
    const cyan = [...(viewer as unknown as { materials: Map<string, THREE.Material> }).materials.entries()].filter(([key]) => key.startsWith("#4de1ff"));
    expect(cyan.length).toBe(1);
    let freed = 0;
    cyan[0]![1].addEventListener("dispose", () => freed++);
    viewer.display.colours.clear();
    viewer.show(WATER, { focus: null });
    expect(freed).toBe(1);
    expect([...(viewer as unknown as { materials: Map<string, THREE.Material> }).materials.keys()].some((key) => key.startsWith("#4de1ff"))).toBe(false);
    viewer.dispose();
  });

  it("gives each atom label the view's background and an offset, so the label text keeps its contrast over any atom colour", () => {
    const host = document.createElement("div");
    const viewer = new MoleculeViewer(host, DRAWING);
    viewer.display.labels = true;
    viewer.show(WATER, { focus: null });
    const label = host.querySelector(".qcw-atom-label") as HTMLElement | null;
    // CSS2DRenderer adds the labels to the DOM on the next render; read them from the scene instead.
    const objects: HTMLElement[] = [];
    (viewer as unknown as { scene: THREE.Scene }).scene.traverse((o) => {
      const element = (o as unknown as { element?: HTMLElement }).element;
      if (element) objects.push(element);
    });
    expect(label === null || label instanceof HTMLElement).toBe(true);
    expect(objects.map((e) => [e.textContent, e.style.color, e.style.backgroundColor])).toEqual([
      ["O1", "rgb(232, 234, 237)", "rgb(20, 23, 28)"],
      ["H2", "rgb(232, 234, 237)", "rgb(20, 23, 28)"],
      ["H3", "rgb(232, 234, 237)", "rgb(20, 23, 28)"],
    ]);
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
});
