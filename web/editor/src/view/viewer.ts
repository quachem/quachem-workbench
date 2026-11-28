// The three.js view of the editor's structures. It draws; it never changes a structure. Picking
// returns what is under the pointer, and the editor turns that into commands for the service.
// Radii and colours come from the service's vocabulary (GET /api/v1/editor/vocabulary), so the
// browser keeps no element table of its own.
import * as THREE from "three";
import { TrackballControls } from "three/addons/controls/TrackballControls.js";
import { CSS2DObject, CSS2DRenderer } from "three/addons/renderers/CSS2DRenderer.js";
import type { VocabularyOut } from "../api/types";

export type Vec3 = readonly [number, number, number];

/** The parts of a structure the viewer draws; StructureOut has this shape. */
export interface ViewStructure {
  readonly elements: readonly string[];
  readonly coordinates_angstrom: readonly Vec3[];
  readonly bonds: readonly (readonly [number, number, number])[];
}

export interface ViewState {
  readonly structures: readonly ViewStructure[];
  readonly active: number;
  readonly selection: readonly number[];
}

export interface ViewHighlights {
  /** The atom the keyboard cursor is on, drawn with a ring. */
  readonly focus: number | null;
  /** Coordinates of the active structure while a value or atoms are being dragged. */
  readonly preview?: readonly Vec3[] | null;
}

/** How atoms are drawn: balls and sticks, sticks only, or space-filling spheres. */
export type DisplayStyle = "ball" | "stick" | "sphere";

/** How the structure is drawn, set by the display commands (Plan 5b). */
export interface DisplaySettings {
  style: DisplayStyle;
  /** Colours for atoms of the active structure, by 0-based index. */
  colours: Map<number, string>;
  labels: boolean;
  hydrogens: boolean;
  /** Draw the scene's other structures, dimmed, beside the active one. */
  scene: boolean;
}

export type Pick =
  | { readonly kind: "atom"; readonly atom: number }
  | { readonly kind: "bond"; readonly a: number; readonly b: number }
  | { readonly kind: "empty"; readonly point: Vec3 };

/** What the viewer draws with, read once from the vocabulary. */
export interface Drawing {
  readonly radius: ReadonlyMap<string, number>;
  readonly colour: ReadonlyMap<string, string>;
  readonly palette: Readonly<Record<"background" | "selection" | "focus" | "bond" | "label", string>>;
}

export function drawingFrom(vocabulary: VocabularyOut): Drawing {
  const p = vocabulary.palette;
  return {
    radius: new Map(vocabulary.elements.map((e) => [e.symbol, e.covalent_radius_angstrom])),
    colour: new Map(vocabulary.elements.map((e) => [e.symbol, e.colour])),
    palette: { background: p.background!, selection: p.selection!, focus: p.focus!, bond: p.bond!, label: p.label! },
  };
}

const ATOM_SCALE: Record<DisplayStyle, (radius: number) => number> = {
  ball: (r) => r * 0.35 + 0.1,
  stick: () => 0.12,
  sphere: (r) => r * 1.6,
};
const BOND_RADIUS = 0.09;
const MULTIPLE_BOND_OFFSET = 0.14;
const DIMMED_OPACITY = 0.3;

export class MoleculeViewer {
  readonly renderer: THREE.WebGLRenderer;
  readonly display: DisplaySettings = { style: "ball", colours: new Map(), labels: false, hydrogens: true, scene: true };
  private readonly labelRenderer = new CSS2DRenderer();
  private readonly scene = new THREE.Scene();
  private readonly camera: THREE.PerspectiveCamera;
  private readonly controls: TrackballControls;
  private readonly content = new THREE.Group();
  private readonly raycaster = new THREE.Raycaster();
  // One geometry of each shape and one material of each colour, shared by every mesh and
  // scaled per atom or bond, so redrawing creates no GPU resources; dispose() frees them.
  private readonly sphere = new THREE.SphereGeometry(1, 32, 16);
  private readonly cylinder = new THREE.CylinderGeometry(BOND_RADIUS, BOND_RADIUS, 1, 16, 1);
  private readonly torus = new THREE.TorusGeometry(1, 0.09, 8, 48);
  private readonly materials = new Map<string, THREE.MeshStandardMaterial>();
  // The material keys the latest draw used; the others are freed after it.
  private readonly usedMaterials = new Set<string>();
  private readonly haloMaterial: THREE.MeshBasicMaterial;
  private readonly ringMaterial: THREE.MeshBasicMaterial;
  private coordinates: readonly Vec3[] = [];
  private frame = 0;
  private dirty = true;
  private readonly resizeObserver: ResizeObserver;

  constructor(
    private readonly container: HTMLElement,
    private readonly drawing: Drawing,
  ) {
    this.haloMaterial = new THREE.MeshBasicMaterial({ color: drawing.palette.selection, transparent: true, opacity: 0.45, depthWrite: false });
    this.ringMaterial = new THREE.MeshBasicMaterial({ color: drawing.palette.focus });
    this.renderer = new THREE.WebGLRenderer({ antialias: true, preserveDrawingBuffer: true });
    this.renderer.setPixelRatio(window.devicePixelRatio);
    this.renderer.setClearColor(drawing.palette.background);
    container.appendChild(this.renderer.domElement);
    // Its position and the labels' type come from editor.css (.qcw-labels, .qcw-atom-label).
    this.labelRenderer.domElement.classList.add("qcw-labels");
    container.appendChild(this.labelRenderer.domElement);
    this.camera = new THREE.PerspectiveCamera(40, 1, 0.1, 1000);
    this.camera.position.set(0, 0, 12);
    this.scene.add(new THREE.AmbientLight(0xffffff, 0.9));
    const light = new THREE.DirectionalLight(0xffffff, 2.2);
    light.position.set(5, 8, 10);
    this.camera.add(light);
    this.scene.add(this.camera);
    this.scene.add(this.content);
    this.controls = new TrackballControls(this.camera, this.renderer.domElement);
    this.controls.rotateSpeed = 3;
    this.resizeObserver = new ResizeObserver(() => this.resize());
    this.resizeObserver.observe(container);
    this.resize();
    // The scene is drawn only after something changed: show(), a resize, or a camera move
    // (TrackballControls reports each one as a "change" from update()). An idle editor then
    // costs no drawing, which matters most where the browser renders WebGL in software.
    this.controls.addEventListener("change", () => this.invalidate());
    const loop = () => {
      this.controls.update();
      if (this.dirty) {
        this.dirty = false;
        this.renderer.render(this.scene, this.camera);
        this.labelRenderer.render(this.scene, this.camera);
      }
      this.frame = requestAnimationFrame(loop);
    };
    loop();
  }

  get canvas(): HTMLCanvasElement {
    return this.renderer.domElement;
  }

  /** Turns mouse rotation off while atoms or a value are being dragged. */
  set rotationEnabled(enabled: boolean) {
    this.controls.enabled = enabled;
  }

  /** Asks for the scene to be drawn on the next frame. */
  private invalidate(): void {
    this.dirty = true;
  }

  private resize(): void {
    this.invalidate();
    const width = Math.max(1, this.container.clientWidth);
    const height = Math.max(1, this.container.clientHeight);
    this.renderer.setSize(width, height, false);
    this.labelRenderer.setSize(width, height);
    this.camera.aspect = width / height;
    this.camera.updateProjectionMatrix();
    this.controls.handleResize();
  }

  private material(colour: string, opacity = 1): THREE.MeshStandardMaterial {
    const key = `${colour}/${opacity}`;
    this.usedMaterials.add(key);
    let material = this.materials.get(key);
    if (!material) {
      material = new THREE.MeshStandardMaterial({ color: colour, roughness: 0.45, metalness: 0.05, transparent: opacity < 1, opacity, depthWrite: opacity === 1 });
      this.materials.set(key, material);
    }
    return material;
  }

  /** Redraws every atom and bond. Structures in this editor are small, so a full redraw is fast. */
  show(state: ViewState, highlights: ViewHighlights): void {
    this.invalidate();
    const active = state.structures[state.active];
    if (active === undefined) return;
    const coordinates = highlights.preview ?? active.coordinates_angstrom;
    // The camera fits the structure when it first appears and when it grows from one atom, since
    // a single atom gives it no extent to fit.
    const fresh = this.coordinates.length <= 1 && coordinates.length > this.coordinates.length;
    this.coordinates = coordinates;
    this.content.clear();
    this.usedMaterials.clear();
    if (this.display.scene) {
      state.structures.forEach((s, i) => {
        if (i !== state.active) this.drawStructure(s, s.coordinates_angstrom, { opacity: DIMMED_OPACITY, pickable: false });
      });
    }
    this.drawStructure(active, coordinates, { opacity: 1, pickable: true, selection: new Set(state.selection), focus: highlights.focus });
    this.freeUnusedMaterials();
    if (fresh && coordinates.length > 0) this.fit();
  }

  /** Frees the materials of colours that the latest draw did not use, such as a colour that no
   * atom has any more, so changing colours does not collect GPU resources. */
  private freeUnusedMaterials(): void {
    for (const [key, material] of this.materials) {
      if (!this.usedMaterials.has(key)) {
        material.dispose();
        this.materials.delete(key);
      }
    }
  }

  private drawStructure(
    s: ViewStructure,
    coordinates: readonly Vec3[],
    options: { opacity: number; pickable: boolean; selection?: Set<number>; focus?: number | null },
  ): void {
    const hidden = (i: number) => !this.display.hydrogens && s.elements[i] === "H";
    s.elements.forEach((symbol, i) => {
      const at = coordinates[i];
      if (hidden(i) || at === undefined) return;
      const radius = ATOM_SCALE[this.display.style](this.drawing.radius.get(symbol) ?? 0.75);
      const colour = (options.pickable && this.display.colours.get(i)) || (this.drawing.colour.get(symbol) ?? "#ff1493");
      const mesh = new THREE.Mesh(this.sphere, this.material(colour, options.opacity));
      mesh.position.set(...at);
      mesh.scale.setScalar(radius);
      if (options.pickable) mesh.userData = { atom: i };
      else mesh.raycast = () => undefined;
      this.content.add(mesh);
      if (options.selection?.has(i)) this.content.add(this.halo(at, Math.max(radius, 0.25) * 1.45));
      if (options.focus === i) this.content.add(this.ring(at, Math.max(radius, 0.25) * 1.8));
      if (options.pickable && this.display.labels) {
        const label = document.createElement("span");
        label.textContent = `${symbol}${i + 1}`;
        label.className = "qcw-atom-label";
        // The label colour and the background behind it are the service's palette, checked
        // against each other in tests/unit/editor/test_structure.py, so the text keeps its
        // contrast over any atom colour. A script may set a style property under the service's
        // style-src 'self'; three.js positions the labels the same way.
        label.style.color = this.drawing.palette.label;
        label.style.backgroundColor = this.drawing.palette.background;
        const object = new CSS2DObject(label);
        object.position.set(...at);
        this.content.add(object);
      }
    });
    if (this.display.style === "sphere") return;
    for (const [a, b, order] of s.bonds) {
      if (!hidden(a) && !hidden(b)) this.addBond(coordinates, a, b, order, options.opacity, options.pickable);
    }
  }

  private halo(at: Vec3, radius: number): THREE.Mesh {
    const mesh = new THREE.Mesh(this.sphere, this.haloMaterial);
    mesh.position.set(...at);
    mesh.scale.setScalar(radius);
    mesh.raycast = () => undefined;
    return mesh;
  }

  private ring(at: Vec3, radius: number): THREE.Mesh {
    const mesh = new THREE.Mesh(this.torus, this.ringMaterial);
    mesh.position.set(...at);
    mesh.scale.setScalar(radius);
    mesh.quaternion.copy(this.camera.quaternion);
    mesh.raycast = () => undefined;
    return mesh;
  }

  private addBond(coordinates: readonly Vec3[], a: number, b: number, order: number, opacity: number, pickable: boolean): void {
    const from = coordinates[a];
    const to = coordinates[b];
    if (from === undefined || to === undefined) return;
    const start = new THREE.Vector3(...from);
    const end = new THREE.Vector3(...to);
    const axis = end.clone().sub(start);
    const length = axis.length();
    if (length === 0) return;
    // Offset multiple bonds sideways, across the line of sight.
    const view = new THREE.Vector3(0, 0, 1).applyQuaternion(this.camera.quaternion);
    let side = axis.clone().cross(view);
    if (side.lengthSq() < 1e-9) side = axis.clone().cross(new THREE.Vector3(1, 0, 0));
    side.normalize();
    const lines = order === 1 ? [0] : order === 1.5 ? [0, 1] : order === 2 ? [-0.5, 0.5] : [-1, 0, 1];
    lines.forEach((offset, n) => {
      const shift = side.clone().multiplyScalar(offset * MULTIPLE_BOND_OFFSET);
      const mesh = new THREE.Mesh(this.cylinder, this.material(this.drawing.palette.bond, opacity));
      mesh.position.copy(start.clone().add(end).multiplyScalar(0.5).add(shift));
      mesh.quaternion.setFromUnitVectors(new THREE.Vector3(0, 1, 0), axis.clone().normalize());
      // An aromatic bond is drawn as one full line and one thin line.
      const thin = order === 1.5 && n === 1 ? 0.5 : 1;
      mesh.scale.set(thin, length, thin);
      if (pickable) mesh.userData = { bond: [a, b] };
      else mesh.raycast = () => undefined;
      this.content.add(mesh);
    });
  }

  private points(atoms?: readonly number[] | null): THREE.Vector3[] {
    const indices = atoms ?? this.coordinates.map((_, i) => i);
    return indices.flatMap((i) => { const at = this.coordinates[i]; return at ? [new THREE.Vector3(...at)] : []; });
  }

  /** Points the camera at the given atoms, or at the whole active structure. */
  fit(atoms?: readonly number[] | null): void {
    this.invalidate();
    const points = this.points(atoms);
    if (points.length === 0) return;
    const box = new THREE.Box3().setFromPoints(points);
    const centre = box.getCenter(new THREE.Vector3());
    const size = Math.max(box.getSize(new THREE.Vector3()).length(), 2);
    const direction = this.camera.position.clone().sub(this.controls.target).normalize();
    this.controls.target.copy(centre);
    this.camera.position.copy(centre.clone().add(direction.multiplyScalar(size * 1.6 + 2)));
  }

  /** Turns about the centre of the given atoms without changing the distance. */
  center(atoms: readonly number[]): void {
    this.invalidate();
    const points = this.points(atoms);
    if (points.length === 0) return;
    const centre = new THREE.Box3().setFromPoints(points).getCenter(new THREE.Vector3());
    this.camera.position.add(centre.clone().sub(this.controls.target));
    this.controls.target.copy(centre);
  }

  /** Turns the view about a screen axis (x right, y up, z towards the viewer) by degrees. */
  turn(axis: "x" | "y" | "z", degrees: number): void {
    this.invalidate();
    const screen = { x: new THREE.Vector3(1, 0, 0), y: new THREE.Vector3(0, 1, 0), z: new THREE.Vector3(0, 0, 1) }[axis];
    const world = screen.applyQuaternion(this.camera.quaternion).normalize();
    const q = new THREE.Quaternion().setFromAxisAngle(world, THREE.MathUtils.degToRad(-degrees));
    const offset = this.camera.position.clone().sub(this.controls.target).applyQuaternion(q);
    this.camera.up.applyQuaternion(q);
    this.camera.position.copy(this.controls.target.clone().add(offset));
    this.camera.lookAt(this.controls.target);
  }

  /** Rotates the camera about the target by angles in degrees, for the arrow keys. */
  orbit(right: number, up: number): void {
    if (right !== 0) this.turn("y", right);
    if (up !== 0) this.turn("x", -up);
  }

  zoom(factor: number): void {
    this.invalidate();
    const offset = this.camera.position.clone().sub(this.controls.target).multiplyScalar(factor);
    this.camera.position.copy(this.controls.target.clone().add(offset));
  }

  private ndc(clientX: number, clientY: number): THREE.Vector2 {
    const rect = this.canvas.getBoundingClientRect();
    return new THREE.Vector2(((clientX - rect.left) / rect.width) * 2 - 1, -((clientY - rect.top) / rect.height) * 2 + 1);
  }

  /** What is under a pointer position: an atom, a bond, or empty space at the target's depth. */
  pick(clientX: number, clientY: number): Pick {
    this.raycaster.setFromCamera(this.ndc(clientX, clientY), this.camera);
    for (const hit of this.raycaster.intersectObjects(this.content.children, false)) {
      const data = hit.object.userData as { atom?: number; bond?: [number, number] };
      if (data.atom !== undefined) return { kind: "atom", atom: data.atom };
      if (data.bond) return { kind: "bond", a: data.bond[0], b: data.bond[1] };
    }
    return { kind: "empty", point: this.pointOnViewPlane(clientX, clientY, this.controls.target) };
  }

  /** The point under the pointer on the plane through `through` that faces the camera. */
  pointOnViewPlane(clientX: number, clientY: number, through: THREE.Vector3 | Vec3): Vec3 {
    const anchor = through instanceof THREE.Vector3 ? through : new THREE.Vector3(...through);
    this.raycaster.setFromCamera(this.ndc(clientX, clientY), this.camera);
    const normal = new THREE.Vector3(0, 0, 1).applyQuaternion(this.camera.quaternion);
    const plane = new THREE.Plane().setFromNormalAndCoplanarPoint(normal, anchor);
    const point = new THREE.Vector3();
    this.raycaster.ray.intersectPlane(plane, point);
    return [point.x, point.y, point.z];
  }

  dispose(): void {
    cancelAnimationFrame(this.frame);
    this.resizeObserver.disconnect();
    this.controls.dispose();
    this.content.clear();
    for (const geometry of [this.sphere, this.cylinder, this.torus]) geometry.dispose();
    for (const material of [...this.materials.values(), this.haloMaterial, this.ringMaterial]) material.dispose();
    this.materials.clear();
    this.renderer.dispose();
    this.canvas.remove();
    this.labelRenderer.domElement.remove();
  }
}
