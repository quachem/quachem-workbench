// The three.js view of the editor's structures. It draws; it never changes a structure. Picking
// returns what is under the pointer, and the editor turns that into commands for the service.
// Radii and colours come from the service's vocabulary (GET /api/v1/editor/vocabulary), so the
// browser keeps no element table of its own.
import * as THREE from "three";
import { TrackballControls } from "three/addons/controls/TrackballControls.js";
import { CSS2DObject, CSS2DRenderer } from "three/addons/renderers/CSS2DRenderer.js";
import type { VocabularyOut } from "../api/types";
import { cartoonGeometry, type CartoonResidue } from "./cartoon";
import { bondHalves, cellEdges, imageShifts, translation } from "./cell";
import { cylinderMesh, dashes, sphereDetail, sphereMesh, targetOf, type CylinderInstance, type SphereInstance } from "./instanced";

export type { Vec3 } from "./instanced";
import type { Vec3 } from "./instanced";

/** A residue as the service sends it (core/annotations.py, Residue). */
export interface ViewResidue {
  readonly chain: string;
  readonly name: string;
  readonly number: number;
  readonly secondary?: "helix" | "strand" | "none";
  readonly hetero?: boolean;
}

/** The parts of a structure the viewer draws; StructureOut has this shape. */
export interface ViewStructure {
  readonly elements: readonly string[];
  readonly coordinates_angstrom: readonly Vec3[];
  readonly bonds: readonly (readonly [number, number, number])[];
  readonly atom_names?: readonly string[] | null;
  readonly residue_index?: readonly number[] | null;
  readonly residues?: readonly ViewResidue[] | null;
  readonly b_factors?: readonly number[] | null;
  readonly lattice?: readonly [Vec3, Vec3, Vec3] | null;
  readonly pbc?: readonly [boolean, boolean, boolean] | null;
  readonly bond_images?: readonly (readonly [number, number, number])[] | null;
}

export interface ViewState {
  readonly structures: readonly ViewStructure[];
  readonly active: number;
  readonly selection: readonly number[];
  /** What the active structure is, such as its session and scene entry. When it changes, the
   * viewer frames the new structure; edits keep the key, so they never move the camera. */
  readonly key?: string;
}

export interface ViewHighlights {
  /** The atom the keyboard cursor is on, drawn with a ring. */
  readonly focus: number | null;
  /** The atoms of the marked reaction coordinate, in order, which a dashed line joins. */
  readonly coordinate?: readonly number[] | null;
  /** Coordinates of the active structure while a value or atoms are being dragged. */
  readonly preview?: readonly Vec3[] | null;
}

/** How atoms are drawn: balls and sticks, sticks only, or space-filling spheres. */
export type DisplayStyle = "ball" | "stick" | "sphere";

/** PyMOL's representations, as bits of an atom's representation mask. ATOMS draws the atom in
 * the display style (ball, stick or sphere). */
export const REP = { atoms: 1, lines: 2, sticks: 4, spheres: 8, cartoon: 16 } as const;
export type Representation = "cartoon" | "lines" | "sticks" | "spheres" | "everything";
const REP_BITS: Record<Representation, number> = {
  cartoon: REP.cartoon, lines: REP.lines, sticks: REP.sticks, spheres: REP.spheres,
  everything: REP.atoms | REP.cartoon,
};

/** How the structure is drawn, set by the display commands (Plan 5b). */
export interface DisplaySettings {
  style: DisplayStyle;
  /** Colours for atoms of the active structure, by 0-based index. */
  colours: Map<number, string>;
  /** Representation masks for atoms of the active structure, by index; an atom without one
   * takes its default (defaultRepresentation). */
  representations: Map<number, number>;
  labels: boolean;
  hydrogens: boolean;
  /** Draw the scene's other structures, dimmed, beside the active one. */
  scene: boolean;
  /** Draw the unit cell of a structure with a lattice. */
  cell: boolean;
  /** How many neighbouring cells to draw each way along a, b and c, dimmed. */
  images: [number, number, number];
}

const WATERS = new Set(["HOH", "WAT", "DOD", "H2O", "TIP3", "TIP", "SOL"]);
const AMINO_ACIDS = new Set(["ALA", "ARG", "ASN", "ASP", "CYS", "GLN", "GLU", "GLY", "HIS", "ILE", "LEU", "LYS", "MET", "PHE", "PRO", "SER",
  "THR", "TRP", "TYR", "VAL", "HID", "HIE", "HIP", "ASH", "GLH", "LYN", "CYX", "CYM", "MSE"]);
/** Above this many atoms, waters are hidden when a structure opens and labels show only for
 * selected atoms. */
export const WATERS_HIDDEN_ABOVE = 1000;
export const LABELS_ALL_UP_TO = 500;

const residueOf = (s: ViewStructure, i: number): ViewResidue | null => {
  const r = s.residue_index?.[i];
  return r === undefined || !s.residues ? null : s.residues[r] ?? null;
};

/** True when a structure opens with its waters hidden. */
export function hidesWaters(s: ViewStructure): boolean {
  return s.elements.length > WATERS_HIDDEN_ABOVE && Boolean(s.residues?.some((r) => WATERS.has(r.name)));
}

/** The representation an atom takes until a command changes it: protein residues as cartoon,
 * waters hidden in large structures, every other atom in the display style. */
export function defaultRepresentation(s: ViewStructure, i: number): number {
  const residue = residueOf(s, i);
  if (!residue) return REP.atoms;
  if (AMINO_ACIDS.has(residue.name)) return REP.cartoon;
  if (WATERS.has(residue.name) && hidesWaters(s)) return 0;
  return REP.atoms;
}

const CHAIN_COLOURS = ["#5b8cff", "#4dd970", "#ff9f40", "#ff5cf0", "#4de1ff", "#ffe14d", "#ff4d4d", "#a0a0a0"];
const SS_COLOURS = { helix: "#ff5c8a", strand: "#ffd23f", none: "#a8c0a0" } as const;

/** Colours of a scheme for atoms: by chain, by secondary structure, or a blue-white-red spectrum
 * of B-factors from the structure's lowest to highest. */
export function schemeColours(s: ViewStructure, atoms: readonly number[], scheme: "chain" | "ss" | "bfactor"): Map<number, string> {
  const out = new Map<number, string>();
  if (scheme === "bfactor") {
    const b = s.b_factors;
    if (!b || b.length === 0) return out;
    const lo = Math.min(...b);
    const hi = Math.max(...b);
    const c = new THREE.Color();
    for (const i of atoms) {
      const f = hi > lo ? ((b[i] ?? lo) - lo) / (hi - lo) : 0.5;
      c.setRGB(f < 0.5 ? 2 * f : 1, f < 0.5 ? 2 * f : 2 * (1 - f), f < 0.5 ? 1 : 2 * (1 - f));
      out.set(i, `#${c.getHexString()}`);
    }
    return out;
  }
  const chains = [...new Set((s.residues ?? []).map((r) => r.chain))];
  for (const i of atoms) {
    const residue = residueOf(s, i);
    if (!residue) continue;
    out.set(i, scheme === "chain" ? CHAIN_COLOURS[chains.indexOf(residue.chain) % CHAIN_COLOURS.length]! : SS_COLOURS[residue.secondary ?? "none"]);
  }
  return out;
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
/** The marked reaction coordinate's dashes and gaps in Å, and their width as a share of a bond's. */
const MARK_DASH = 0.12;
const MARK_GAP = 0.08;
const MARK_WIDTH = 0.4;
const LINE_WIDTH = 0.25; // a line is a thin cylinder, a quarter of a stick's radius
const MULTIPLE_BOND_OFFSET = 0.14;
const DIMMED_OPACITY = 0.3;

interface DrawOptions {
  readonly opacity: number;
  readonly pickable: boolean;
  readonly selection?: Set<number>;
  readonly focus?: number | null;
  /** A whole-cell shift for a periodic image. */
  readonly shift?: Vec3;
  readonly representations?: Map<number, number>;
  readonly colours?: Map<number, string>;
}

export class MoleculeViewer {
  readonly renderer: THREE.WebGLRenderer;
  readonly display: DisplaySettings = { style: "ball", colours: new Map(), representations: new Map(), labels: false, hydrogens: true, scene: true, cell: true, images: [0, 0, 0] };
  private readonly labelRenderer = new CSS2DRenderer();
  private readonly scene = new THREE.Scene();
  private readonly camera: THREE.PerspectiveCamera;
  private readonly controls: TrackballControls;
  private readonly content = new THREE.Group();
  private readonly raycaster = new THREE.Raycaster();
  // One geometry of each shape, shared by every instanced mesh; dispose() frees them. The coarse
  // sphere draws structures above 5,000 atoms.
  private readonly sphere = new THREE.SphereGeometry(1, 32, 16);
  private readonly coarseSphere = new THREE.SphereGeometry(1, ...sphereDetail(5001));
  private readonly cylinder = new THREE.CylinderGeometry(BOND_RADIUS, BOND_RADIUS, 1, 16, 1);
  private readonly torus = new THREE.TorusGeometry(1, 0.09, 8, 48);
  // Instances carry their colours, so one material of each opacity draws every atom and bond.
  private readonly solid = new THREE.MeshStandardMaterial({ color: "#ffffff", roughness: 0.45, metalness: 0.05 });
  private readonly dimmed = new THREE.MeshStandardMaterial({ color: "#ffffff", roughness: 0.45, metalness: 0.05, transparent: true, opacity: DIMMED_OPACITY, depthWrite: false });
  private readonly ribbon = new THREE.MeshStandardMaterial({ vertexColors: true, roughness: 0.5, metalness: 0.05, side: THREE.DoubleSide });
  private readonly haloMaterial: THREE.MeshBasicMaterial;
  private readonly ringMaterial: THREE.MeshBasicMaterial;
  private readonly cellMaterial: THREE.LineBasicMaterial;
  private readonly markMaterial: THREE.MeshBasicMaterial;
  private readonly materials = new Map<string, THREE.Material>();
  // Geometries and instance buffers made for one draw (instanced meshes, the cartoon, the cell),
  // freed when the next draw replaces them.
  private drawn: { dispose(): void }[] = [];
  private coordinates: readonly Vec3[] = [];
  private activeStructure: ViewStructure | null = null;
  private shownKey: string | undefined = undefined;
  private frame = 0;
  private dirty = true;
  private readonly resizeObserver: ResizeObserver;

  constructor(
    private readonly container: HTMLElement,
    private readonly drawing: Drawing,
  ) {
    this.haloMaterial = new THREE.MeshBasicMaterial({ color: drawing.palette.selection, transparent: true, opacity: 0.45, depthWrite: false });
    this.ringMaterial = new THREE.MeshBasicMaterial({ color: drawing.palette.focus });
    this.cellMaterial = new THREE.LineBasicMaterial({ color: drawing.palette.label });
    // Drawn over the atoms and bonds, so a mark along a bond stays visible.
    this.markMaterial = new THREE.MeshBasicMaterial({ color: "#ffffff", depthTest: false, transparent: true });
    for (const [key, material] of [["solid", this.solid], ["dimmed", this.dimmed], ["ribbon", this.ribbon], ["halo", this.haloMaterial], ["ring", this.ringMaterial], ["cell", this.cellMaterial], ["mark", this.markMaterial]] as const) {
      this.materials.set(key, material);
    }
    this.renderer = new THREE.WebGLRenderer({ antialias: true, preserveDrawingBuffer: true });
    this.renderer.setPixelRatio(window.devicePixelRatio);
    this.renderer.setClearColor(drawing.palette.background);
    container.appendChild(this.renderer.domElement);
    // Its position and the labels' type come from editor.css (.qcw-labels, .qcw-atom-label).
    this.labelRenderer.domElement.classList.add("qcw-labels");
    container.appendChild(this.labelRenderer.domElement);
    this.camera = new THREE.PerspectiveCamera(40, 1, 0.1, 5000);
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

  /** Shows or hides a representation for atoms of the active structure (all of them for null). */
  represent(representation: Representation, atoms: readonly number[] | null, shown: boolean): void {
    const s = this.activeStructure;
    if (!s) return;
    const bits = REP_BITS[representation];
    const targets = atoms ?? s.elements.map((_, i) => i);
    for (const i of targets) {
      const current = this.display.representations.get(i) ?? defaultRepresentation(s, i);
      this.display.representations.set(i, shown ? current | bits : current & ~bits);
    }
    this.invalidate();
  }

  /** Colours atoms of the active structure by chain, secondary structure or B-factor. */
  colourScheme(atoms: readonly number[], scheme: "chain" | "ss" | "bfactor"): void {
    const s = this.activeStructure;
    if (!s) return;
    for (const [i, c] of schemeColours(s, atoms, scheme)) this.display.colours.set(i, c);
    this.invalidate();
  }

  /** Redraws the scene: each structure as a few instanced meshes and, for proteins, a cartoon. */
  show(state: ViewState, highlights: ViewHighlights): void {
    this.invalidate();
    const active = state.structures[state.active];
    if (active === undefined) return;
    const coordinates = highlights.preview ?? active.coordinates_angstrom;
    // The camera fits the structure when it first appears and when it grows from one atom, since
    // a single atom gives it no extent to fit.
    const fresh = (this.coordinates.length <= 1 && coordinates.length > this.coordinates.length)
      || (state.key !== undefined && state.key !== this.shownKey);
    this.shownKey = state.key;
    this.coordinates = coordinates;
    this.activeStructure = active;
    this.content.clear();
    for (const item of this.drawn) item.dispose();
    this.drawn = [];
    if (this.display.scene) {
      state.structures.forEach((s, i) => {
        if (i !== state.active) this.drawStructure(s, s.coordinates_angstrom, { opacity: DIMMED_OPACITY, pickable: false });
      });
    }
    const own = { representations: this.display.representations, colours: this.display.colours };
    this.drawStructure(active, coordinates, { opacity: 1, pickable: true, selection: new Set(state.selection), focus: highlights.focus, ...own });
    if (highlights.coordinate) this.drawCoordinate(highlights.coordinate, coordinates);
    if (active.lattice) {
      const pbc = active.pbc ?? [true, true, true];
      for (const image of imageShifts(this.display.images, pbc)) {
        this.drawStructure(active, coordinates, { opacity: DIMMED_OPACITY, pickable: false, shift: translation(active.lattice, image), ...own });
      }
      if (this.display.cell) this.drawCell(active.lattice);
    }
    if (fresh && coordinates.length > 0) this.fit();
  }

  private add(object: THREE.Object3D | null, resource?: { dispose(): void }): void {
    if (!object) return;
    this.content.add(object);
    if (resource) this.drawn.push(resource);
  }

  private drawStructure(s: ViewStructure, coordinates: readonly Vec3[], options: DrawOptions): void {
    const shift = options.shift ?? [0, 0, 0];
    const at = (i: number): Vec3 | undefined => {
      const p = coordinates[i];
      return p ? [p[0] + shift[0], p[1] + shift[1], p[2] + shift[2]] : undefined;
    };
    const many = s.elements.length > LABELS_ALL_UP_TO;
    const mask = (i: number) => options.representations?.get(i) ?? defaultRepresentation(s, i);
    const hidden = (i: number) => !this.display.hydrogens && s.elements[i] === "H";
    const colourOf = (i: number) => options.colours?.get(i) || (this.drawing.colour.get(s.elements[i]!) ?? "#ff1493");
    const spheres: SphereInstance[] = [];
    const halos: SphereInstance[] = [];
    s.elements.forEach((symbol, i) => {
      const p = at(i);
      if (p === undefined || hidden(i)) return;
      const bits = mask(i);
      const r = this.drawing.radius.get(symbol) ?? 0.75;
      let radius = 0;
      if (bits & REP.spheres) radius = ATOM_SCALE.sphere(r);
      else if (bits & REP.atoms) radius = ATOM_SCALE[this.display.style](r);
      else if (bits & REP.sticks) radius = ATOM_SCALE.stick(r);
      if (radius > 0) spheres.push({ at: p, radius, colour: colourOf(i), target: options.pickable ? { atom: i } : undefined });
      if (options.selection?.has(i)) halos.push({ at: p, radius: Math.max(radius, 0.25) * 1.45, colour: this.drawing.palette.selection });
      if (options.focus === i) this.add(this.ring(p, Math.max(radius, 0.25) * 1.8));
      const labelled = this.display.labels && options.pickable && (!many || options.selection?.has(i));
      if (labelled) this.add(this.label(`${symbol}${i + 1}`, p));
    });
    const material = options.opacity < 1 ? this.dimmed : this.solid;
    const sphere = s.elements.length > 5000 ? this.coarseSphere : this.sphere;
    const atoms = sphereMesh(sphere, material, spheres);
    if (atoms && !options.pickable) atoms.raycast = () => undefined;
    this.add(atoms, atoms ?? undefined);
    const halo = sphereMesh(this.sphere, this.haloMaterial, halos);
    if (halo) halo.raycast = () => undefined;
    this.add(halo, halo ?? undefined);
    if (this.display.style !== "sphere" || [...(options.representations?.values() ?? [])].some((b) => b & (REP.sticks | REP.lines))) {
      this.add(...this.bonds(s, at, mask, hidden, options));
    }
    this.drawCartoon(s, at, mask, options);
  }

  private bonds(s: ViewStructure, at: (i: number) => Vec3 | undefined, mask: (i: number) => number, hidden: (i: number) => boolean,
    options: DrawOptions): [THREE.InstancedMesh | null, THREE.InstancedMesh | undefined] {
    const view = new THREE.Vector3(0, 0, 1).applyQuaternion(this.camera.quaternion);
    const items: CylinderInstance[] = [];
    const lattice = s.lattice ?? null;
    s.bonds.forEach(([a, b, order], k) => {
      if (hidden(a) || hidden(b)) return;
      const ma = mask(a);
      const mb = mask(b);
      const drawsBond = (m: number) => m & (REP.atoms | REP.sticks | REP.lines);
      if (!drawsBond(ma) || !drawsBond(mb)) return;
      if (this.display.style === "sphere" && !((ma | mb) & (REP.sticks | REP.lines))) return;
      const width = (ma & REP.lines) && (mb & REP.lines) && !((ma | mb) & (REP.atoms | REP.sticks)) ? LINE_WIDTH : 1;
      const from = at(a);
      const to = at(b);
      if (!from || !to) return;
      const image = s.bond_images?.[k] ?? null;
      const halves = bondHalves(from, to, lattice, image);
      const colour = this.drawing.palette.bond;
      for (const [p, q] of halves) {
        const axis = new THREE.Vector3(q[0] - p[0], q[1] - p[1], q[2] - p[2]);
        if (axis.lengthSq() === 0) continue;
        // Offset multiple bonds sideways, across the line of sight.
        let side = axis.clone().cross(view);
        if (side.lengthSq() < 1e-9) side = axis.clone().cross(new THREE.Vector3(1, 0, 0));
        side.normalize();
        const lines = order === 1 || halves.length > 1 ? [0] : order === 1.5 ? [0, 1] : order === 2 ? [-0.5, 0.5] : [-1, 0, 1];
        lines.forEach((offset, n) => {
          const d = side.clone().multiplyScalar(offset * MULTIPLE_BOND_OFFSET);
          // An aromatic bond is drawn as one full line and one thin line.
          const thin = order === 1.5 && n === 1 ? 0.5 : 1;
          items.push({ from: [p[0] + d.x, p[1] + d.y, p[2] + d.z], to: [q[0] + d.x, q[1] + d.y, q[2] + d.z], width: width * thin, colour,
            target: options.pickable && halves.length === 1 ? { bond: [a, b] } : undefined });
        });
      }
    });
    const mesh = cylinderMesh(this.cylinder, options.opacity < 1 ? this.dimmed : this.solid, items);
    if (mesh && !options.pickable) mesh.raycast = () => undefined;
    return [mesh, mesh ?? undefined];
  }

  private drawCartoon(s: ViewStructure, at: (i: number) => Vec3 | undefined, mask: (i: number) => number,
    options: DrawOptions): void {
    if (!s.residues || !s.residue_index || !s.atom_names) return;
    const ca = new Map<number, number>();
    const o = new Map<number, number>();
    s.residue_index.forEach((r, i) => {
      const name = s.atom_names![i];
      if (name === "CA" && s.elements[i] === "C") ca.set(r, i);
      else if (name === "O") o.set(r, i);
    });
    const residues: CartoonResidue[] = [];
    s.residues.forEach((residue, r) => {
      const i = ca.get(r);
      if (i === undefined || !(mask(i) & REP.cartoon)) return;
      const p = at(i);
      if (!p) return;
      const oi = o.get(r);
      // A residue the color command left alone takes its secondary structure's colour, so a
      // helix and a strand read as such at a glance.
      const colour = options.colours?.get(i) ?? SS_COLOURS[residue.secondary ?? "none"];
      residues.push({ ca: p, o: oi === undefined ? null : at(oi) ?? null, chain: residue.chain, secondary: residue.secondary ?? "none", colour });
    });
    if (residues.length < 2) return;
    const geometry = cartoonGeometry(residues);
    const material = options.opacity < 1 ? this.dimmed : this.ribbon;
    const mesh = new THREE.Mesh(geometry, material);
    mesh.raycast = () => undefined;
    this.add(mesh, geometry);
  }

  private drawCoordinate(atoms: readonly number[], coordinates: readonly Vec3[]): void {
    const points = atoms.flatMap((i) => (coordinates[i] ? [coordinates[i]!] : []));
    if (points.length !== atoms.length) return;
    const mesh = cylinderMesh(this.cylinder, this.markMaterial,
      dashes(points, MARK_DASH, MARK_GAP).map(([from, to]) => ({ from, to, width: MARK_WIDTH, colour: this.drawing.palette.focus })));
    if (!mesh) return;
    mesh.renderOrder = 1;
    mesh.raycast = () => undefined;
    this.add(mesh, mesh);
  }

  private drawCell(lattice: readonly [Vec3, Vec3, Vec3]): void {
    const points = cellEdges(lattice).flatMap(([p, q]) => [new THREE.Vector3(...p), new THREE.Vector3(...q)]);
    const geometry = new THREE.BufferGeometry().setFromPoints(points);
    const lines = new THREE.LineSegments(geometry, this.cellMaterial);
    lines.raycast = () => undefined;
    this.add(lines, geometry);
    (["a", "b", "c"] as const).forEach((axis, k) => {
      const v = lattice[k]!;
      this.add(this.label(axis, [v[0] * 1.05, v[1] * 1.05, v[2] * 1.05]));
    });
  }

  private label(text: string, at: Vec3): CSS2DObject {
    const element = document.createElement("span");
    element.textContent = text;
    element.className = "qcw-atom-label";
    // The label colour and the background behind it are the service's palette, checked
    // against each other in tests/unit/editor/test_structure.py, so the text keeps its
    // contrast over any atom colour. A script may set a style property under the service's
    // style-src 'self'; three.js positions the labels the same way.
    element.style.color = this.drawing.palette.label;
    element.style.backgroundColor = this.drawing.palette.background;
    const object = new CSS2DObject(element);
    object.position.set(...at);
    return object;
  }

  private ring(at: Vec3, radius: number): THREE.Mesh {
    const mesh = new THREE.Mesh(this.torus, this.ringMaterial);
    mesh.position.set(...at);
    mesh.scale.setScalar(radius);
    mesh.quaternion.copy(this.camera.quaternion);
    mesh.raycast = () => undefined;
    return mesh;
  }

  private points(atoms?: readonly number[] | null): THREE.Vector3[] {
    const indices = atoms ?? this.coordinates.map((_, i) => i);
    return indices.flatMap((i) => { const at = this.coordinates[i]; return at ? [new THREE.Vector3(...at)] : []; });
  }

  /** Points the camera at the given atoms, or at the whole active structure. */
  fit(atoms?: readonly number[] | null): void {
    this.invalidate();
    const points = this.points(atoms);
    // The whole structure includes its unit cell and the periodic images drawn around it.
    const s = this.activeStructure;
    if (!atoms && s?.lattice) {
      const pbc = s.pbc ?? [true, true, true];
      const n = this.display.images.map((c, k) => (pbc[k] ? c : 0));
      for (const i of [-n[0]!, n[0]! + 1]) {
        for (const j of [-n[1]!, n[1]! + 1]) {
          for (const k of [-n[2]!, n[2]! + 1]) points.push(new THREE.Vector3(...translation(s.lattice, [i, j, k])));
        }
      }
      if (this.display.images.some((c) => c > 0)) {
        for (const shift of imageShifts(this.display.images, pbc)) {
          const d = translation(s.lattice, shift);
          for (const p of this.points(null)) points.push(p.clone().add(new THREE.Vector3(...d)));
        }
      }
    }
    if (points.length === 0) return;
    // The camera keeps its direction and moves back until every point, padded by an atom's
    // reach of about 1.5 Å, lies inside both the vertical and the horizontal field of view.
    const pad = 1.5;
    const toCamera = this.camera.position.clone().sub(this.controls.target).normalize();
    const up = this.camera.up.clone().sub(toCamera.clone().multiplyScalar(this.camera.up.dot(toCamera))).normalize();
    const right = up.clone().cross(toCamera).normalize();
    const box = new THREE.Box3().setFromPoints(points);
    const centre = box.getCenter(new THREE.Vector3());
    const tanV = Math.tan(THREE.MathUtils.degToRad(this.camera.fov / 2)) / 1.08;
    const tanH = tanV * this.camera.aspect;
    let distance = 4;
    let radius = 1;
    for (const p of points) {
      const d = p.clone().sub(centre);
      const x = Math.abs(d.dot(right)) + pad;
      const y = Math.abs(d.dot(up)) + pad;
      const z = d.dot(toCamera);
      distance = Math.max(distance, z + x / tanH, z + y / tanV);
      radius = Math.max(radius, d.length() + pad);
    }
    this.controls.target.copy(centre);
    this.camera.position.copy(centre.clone().add(toCamera.multiplyScalar(distance)));
    this.camera.far = Math.max(5000, distance + radius * 4);
    this.camera.updateProjectionMatrix();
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

  /** A screen axis (x right, y up, z towards the viewer) in world coordinates. */
  screenAxis(axis: "x" | "y" | "z"): Vec3 {
    const screen = { x: new THREE.Vector3(1, 0, 0), y: new THREE.Vector3(0, 1, 0), z: new THREE.Vector3(0, 0, 1) }[axis];
    const world = screen.applyQuaternion(this.camera.quaternion).normalize();
    return [world.x, world.y, world.z];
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
      const target = targetOf(hit);
      if (target && "atom" in target) return { kind: "atom", atom: target.atom };
      if (target && "bond" in target) return { kind: "bond", a: target.bond[0], b: target.bond[1] };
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
    for (const item of this.drawn) item.dispose();
    this.drawn = [];
    for (const geometry of [this.sphere, this.coarseSphere, this.cylinder, this.torus]) geometry.dispose();
    for (const material of this.materials.values()) material.dispose();
    this.materials.clear();
    this.renderer.dispose();
    this.canvas.remove();
    this.labelRenderer.domElement.remove();
  }
}
