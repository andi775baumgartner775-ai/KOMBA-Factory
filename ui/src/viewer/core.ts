// Three.js-Viewer: Anzeige, Navigation (Fusion-ähnlich), Auswahl über Flächen-/Kantenzuordnung des Kernels.
// Die Kamera wird nie vom Kernel bewegt; Rebuilds lassen die Kamera unverändert.
import * as THREE from "three";

export type EntityKind = "face" | "edge" | "vertex";
export interface Pick {
  part: string;
  kind: EntityKind;
  index: number;
  point: [number, number, number]; // Welt
  localPoint: [number, number, number]; // lokales Teilkoordinatensystem (vor Pose)
  normal: [number, number, number]; // Welt
  localNormal: [number, number, number];
  approx: boolean; // freier Mesh-Treffer
}

export interface MeshData {
  positions: string; normals: string; indices: string;
  face_ranges: [number, number][]; face_meta: { type: string; normal?: number[] }[];
  edge_segments: string; edge_ranges: [number, number][]; edge_meta: { type: string; length: number; radius?: number }[];
  vertices: string;
}
export interface PartBuild {
  ok: boolean; errors: any[]; steps: any[]; key: string;
  matrices: { assembly: number[][]; print: number[][] };
  metrics?: any; assembly_metrics?: any; print_metrics?: any; mesh?: MeshData; sketches?: Record<string, any>;
  failed_step?: string; fallback_mesh?: MeshData; fallback_metrics?: any;
}
export interface BuildData { revision: string; parts: Record<string, PartBuild>; errors: any[]; parameters: Record<string, number>;
  instances?: Record<string, { part: string; matrices: { assembly: number[][] } }>; joints?: Record<string, number> }

export interface PartView { id: string; color: string; role: "print" | "reference"; of?: string; }
export interface PinView { id: string; part: string; point: number[]; stale: boolean; selected: boolean }

export interface ViewOptions {
  mode: "assembly" | "print";
  hidden: Set<string>;
  highlight: Set<string>;
  parts: PartView[];
}

/** Schnellprüfung je Teil: Kategorie -> Dreiecksindizes (base64 uint32) der Anzeige-Vernetzung. */
export type PrintOverlay = Record<string, Record<string, string>>;
export interface LayerData { index: number; z: number | null; height: number | null; segments: Record<string, string> }

export interface Section { enabled: boolean; axis: "X" | "Y" | "Z"; offset: number; flip: boolean }

interface PartObj {
  id: string; group: THREE.Group; mesh: THREE.Mesh; edges: THREE.LineSegments;
  data: MeshData; faceStarts: Int32Array; matrix: THREE.Matrix4; inv: THREE.Matrix4;
  edgeWorld: Float32Array; edgeOf: Int32Array; vertWorld: Float32Array; reference: boolean; key: string;
}

/** Farbe aus den Design-Tokens (styles.css), passend zu hell/dunkel. */
function token(name: string, fallback: number): THREE.Color {
  const v = getComputedStyle(document.documentElement).getPropertyValue(name).trim();
  try { return v ? new THREE.Color(v) : new THREE.Color(fallback); } catch { return new THREE.Color(fallback); }
}

function b64(s: string, T: any): any {
  const bin = atob(s);
  const buf = new ArrayBuffer(bin.length);
  const u8 = new Uint8Array(buf);
  for (let i = 0; i < bin.length; i++) u8[i] = bin.charCodeAt(i);
  return new T(buf);
}

function mat4(m: number[][]): THREE.Matrix4 {
  const r = new THREE.Matrix4();
  r.set(m[0][0], m[0][1], m[0][2], m[0][3], m[1][0], m[1][1], m[1][2], m[1][3], m[2][0], m[2][1], m[2][2], m[2][3], 0, 0, 0, 1);
  return r;
}

export interface ViewerCallbacks {
  onPick: (p: Pick | null, ev: PointerEvent) => void;
  onHover: (p: Pick | null) => void;
  onContext: (p: Pick | null, x: number, y: number) => void;
  onPinClick: (id: string) => void;
}

export class ViewerCore {
  renderer: THREE.WebGLRenderer;
  scene = new THREE.Scene();
  camera: THREE.PerspectiveCamera;
  container: HTMLElement;
  parts = new Map<string, PartObj>();
  pivot = new THREE.Vector3(40, 25, 10);
  private cb: ViewerCallbacks;
  private raycaster = new THREE.Raycaster();
  private drag: null | { mode: "pan" | "orbit"; x: number; y: number; pivot: THREE.Vector3; depth: number } = null;
  private lastMiddle = 0;
  private needsRender = true;
  private raf = 0;
  private selectionGroup = new THREE.Group();
  private hoverGroup = new THREE.Group();
  private pinGroup = new THREE.Group();
  // A-12: Ziehgriffe (nur Darstellung + Ziehweg; das Maß ändert die App per Vorschau/Befehl)
  private handleGroup = new THREE.Group();
  private handleDrag: { id: string; o: THREE.Vector3; u: THREE.Vector3; t0: number; delta: number; pointer: number } | null = null;
  private onHandle: ((id: string, delta: number | null, done: boolean, x: number, y: number) => void) | null = null;
  private clip = new THREE.Plane(new THREE.Vector3(0, 0, -1), 0);
  private section: Section = { enabled: false, axis: "Z", offset: 0, flip: false };
  private gizmoScene = new THREE.Scene();
  private cubeScene = new THREE.Scene();
  private cubeCam = new THREE.OrthographicCamera(-1.6, 1.6, 1.6, -1.6, 0.1, 10);
  private cubeMesh!: THREE.Mesh;
  static readonly CUBE = 96;
  private gizmoCam = new THREE.OrthographicCamera(-1.6, 1.6, 1.6, -1.6, 0.1, 10);
  private firstFit = true;
  private hoverPending: { x: number; y: number } | null = null;
  stats = { frames: 0, interacting: false, t0: 0, fps: 0, lastFrameMs: 0, partsAt: 0, partsRev: "" as string | undefined };
  private ro: ResizeObserver;

  constructor(container: HTMLElement, cb: ViewerCallbacks) {
    this.container = container;
    this.cb = cb;
    this.renderer = new THREE.WebGLRenderer({ antialias: true, preserveDrawingBuffer: true });
    this.renderer.setPixelRatio(Math.min(window.devicePixelRatio, 2));
    this.renderer.localClippingEnabled = true;
    container.appendChild(this.renderer.domElement);
    this.renderer.domElement.tabIndex = 0;
    this.camera = new THREE.PerspectiveCamera(35, 1, 0.1, 20000);
    this.camera.up.set(0, 0, 1);
    this.camera.position.set(180, -160, 140);
    this.camera.lookAt(this.pivot);
    this.scene.add(new THREE.HemisphereLight(0xe4f4ff, 0x14304c, 1.7));
    const d1 = new THREE.DirectionalLight(0xffffff, 1.4);
    d1.position.set(1, -2, 3);
    this.camera.add(d1);
    this.scene.add(this.camera);
    this.applyTheme();
    this.themeQuery.addEventListener("change", this.onTheme);
    const axes = new THREE.AxesHelper(20);
    this.scene.add(axes);
    this.scene.add(this.selectionGroup, this.hoverGroup, this.pinGroup, this.handleGroup);
    // Achsenanzeige
    const g = new THREE.AxesHelper(1.2);
    this.gizmoScene.add(g);
    for (const [txt, pos, col] of [["X", [1.45, 0, 0], "#d33"], ["Y", [0, 1.45, 0], "#2a2"], ["Z", [0, 0, 1.45], "#33d"]] as const) {
      const c = document.createElement("canvas");
      c.width = c.height = 64;
      const ctx = c.getContext("2d")!;
      ctx.fillStyle = col;
      ctx.font = "bold 44px sans-serif";
      ctx.textAlign = "center";
      ctx.textBaseline = "middle";
      ctx.fillText(txt, 32, 34);
      const s = new THREE.Sprite(new THREE.SpriteMaterial({ map: new THREE.CanvasTexture(c), depthTest: false }));
      s.position.set(pos[0], pos[1], pos[2]);
      s.scale.set(0.5, 0.5, 0.5);
      this.gizmoScene.add(s);
    }
    this.gizmoCam.up.set(0, 0, 1);
    // Ansichtswürfel oben rechts: Flächen, Kanten und Ecken anklickbar
    const labels = ["Rechts", "Links", "Hinten", "Vorne", "Oben", "Unten"];
    const mats = labels.map((t) => {
      const c = document.createElement("canvas");
      c.width = c.height = 128;
      const ctx = c.getContext("2d")!;
      ctx.fillStyle = "#0a1a2e"; ctx.fillRect(0, 0, 128, 128);
      ctx.strokeStyle = "#5fd4ff"; ctx.lineWidth = 4; ctx.strokeRect(4, 4, 120, 120);
      ctx.fillStyle = "#bfeeff"; ctx.font = "600 28px Bahnschrift, sans-serif"; ctx.textAlign = "center"; ctx.textBaseline = "middle";
      ctx.fillText(t, 64, 66);
      return new THREE.MeshBasicMaterial({ map: new THREE.CanvasTexture(c) });
    });
    this.cubeMesh = new THREE.Mesh(new THREE.BoxGeometry(1.6, 1.6, 1.6), mats);
    // ±Z-Flächen: Beschriftung lesbar ausrichten
    this.cubeScene.add(this.cubeMesh);
    this.cubeCam.up.set(0, 0, 1);
    this.bind();
    this.ro = new ResizeObserver(() => this.resize());
    this.ro.observe(container);
    this.resize();
    const loop = () => {
      this.raf = requestAnimationFrame(loop);
      if (this.hoverPending) {
        const h = this.hoverPending;
        this.hoverPending = null;
        this.cb.onHover(this.pick(h.x, h.y));
      }
      if (!this.needsRender) return;
      this.needsRender = false;
      const t = performance.now();
      this.render();
      this.stats.lastFrameMs = performance.now() - t;
      if (this.stats.interacting) this.stats.frames++;
    };
    loop();
  }

  private grid: THREE.GridHelper | null = null;
  private edgeColor = new THREE.Color(0x1d1d1f);
  private selColor = new THREE.Color(0xc2410c);
  private themeQuery = window.matchMedia("(prefers-color-scheme: dark)");
  private onTheme = () => { this.applyTheme(); this.requestRender(); };

  /** Hintergrund, Raster, Kanten- und Auswahlfarbe aus den Tokens; läuft bei Wechsel hell/dunkel erneut. */
  private applyTheme() {
    this.renderer.setClearColor(token("--view-bg", 0xeeeef1), 1);
    if (this.grid) { this.scene.remove(this.grid); this.grid.geometry.dispose(); (this.grid.material as THREE.Material).dispose(); }
    const grid = new THREE.GridHelper(400, 40, token("--view-grid", 0xc9c9d0), token("--view-grid-2", 0xdddde2));
    grid.rotation.x = Math.PI / 2;
    (grid.material as THREE.Material).depthWrite = false;
    grid.renderOrder = -1;
    this.scene.add(grid);
    this.grid = grid;
    this.edgeColor = token("--view-edge", 0x1d1d1f);
    this.selColor = token("--accent", 0xc2410c);
    this.scene.traverse((o) => {
      if ((o as any).userData?.kfEdge) ((o as THREE.LineSegments).material as THREE.LineBasicMaterial).color.copy(this.edgeColor);
    });
  }

  // ---------------------------------------------------------------- Prüfstand-HUD (nur Darstellung)
  private halo = new Map<string, number>();
  private scanMesh: THREE.Mesh | null = null;
  private scanEdge: THREE.LineLoop | null = null;

  /** Teile leuchten lassen (z. B. geprüftes Paar, Kollision); null = alles zurück. */
  setHalo(map: Record<string, number> | null) {
    this.halo = new Map(Object.entries(map ?? {}));
    for (const [id, po] of this.parts) {
      const mat = po.mesh.material as THREE.MeshStandardMaterial;
      const h = this.halo.get(id);
      if (h != null) mat.emissive.set(h);
      else mat.emissive.set(po.group.userData.kfFailed ? 0x400000 : 0x000000);
    }
    this.requestRender();
  }

  /** Scan-Ebene, die durch das Modell fährt (t 0…1 von unten nach oben); null blendet sie aus. */
  setScan(t: number | null, color = 0x5fd4ff) {
    if (t == null) {
      if (this.scanMesh) { this.scene.remove(this.scanMesh, this.scanEdge!); this.scanMesh.geometry.dispose(); this.scanEdge!.geometry.dispose();
        (this.scanMesh.material as THREE.Material).dispose(); (this.scanEdge!.material as THREE.Material).dispose(); this.scanMesh = null; this.scanEdge = null; }
      this.requestRender();
      return;
    }
    const b = this.bounds(true);
    if (b.isEmpty()) return;
    const size = b.getSize(new THREE.Vector3());
    const c = b.getCenter(new THREE.Vector3());
    const w = size.x * 1.25 + 6, h = size.y * 1.25 + 6;
    if (!this.scanMesh) {
      this.scanMesh = new THREE.Mesh(new THREE.PlaneGeometry(1, 1), new THREE.MeshBasicMaterial({ color, transparent: true, opacity: 0.16, depthWrite: false, side: THREE.DoubleSide, blending: THREE.AdditiveBlending }));
      const pts = [new THREE.Vector3(-.5, -.5, 0), new THREE.Vector3(.5, -.5, 0), new THREE.Vector3(.5, .5, 0), new THREE.Vector3(-.5, .5, 0)];
      this.scanEdge = new THREE.LineLoop(new THREE.BufferGeometry().setFromPoints(pts), new THREE.LineBasicMaterial({ color, transparent: true, opacity: 0.9 }));
      this.scanMesh.renderOrder = 5; this.scanEdge.renderOrder = 6;
      this.scene.add(this.scanMesh, this.scanEdge);
    }
    (this.scanMesh.material as THREE.MeshBasicMaterial).color.set(color);
    (this.scanEdge!.material as THREE.LineBasicMaterial).color.set(color);
    const z = b.min.z + size.z * Math.min(1, Math.max(0, t));
    for (const o of [this.scanMesh, this.scanEdge!]) { o.position.set(c.x, c.y, z); o.scale.set(w, h, 1); }
    this.requestRender();
  }

  dispose() {
    this.themeQuery.removeEventListener("change", this.onTheme);
    cancelAnimationFrame(this.raf);
    this.ro.disconnect();
    this.renderer.dispose();
    this.container.removeChild(this.renderer.domElement);
  }

  requestRender() { this.needsRender = true; }

  private resize() {
    if (this.rec) return;   // während einer Aufnahme bleibt die Videogröße fest
    const w = this.container.clientWidth || 1, h = this.container.clientHeight || 1;
    this.renderer.setSize(w, h, false);
    this.renderer.domElement.style.width = w + "px";
    this.renderer.domElement.style.height = h + "px";
    this.camera.aspect = w / h;
    // Seitenleiste über der Ansicht (Prüfstand): Bildmitte in den freien Bereich verschieben
    if (this.insetRight > 0 && this.insetRight < w * 0.8) this.camera.setViewOffset(w, h, this.insetRight / 2, 0, w, h);
    else this.camera.clearViewOffset();
    this.camera.updateProjectionMatrix();
    this.requestRender();
  }

  private insetRight = 0;
  /** Rechts verdeckte Breite in Pixeln (0 = keine); verschiebt nur die Darstellung, nicht das Modell. */
  /** Aufnahme (Funktionsvideo): ohne Bedienelemente, feste Auflösung, leichtes Drehen um die Hochachse. */
  private clean = false;
  private rec: { w: number; h: number } | null = null;
  private grid0: boolean | null = null;
  beginRecording(width: number, height: number) {
    this.clean = true;
    this.rec = { w: width, h: height };
    if (this.grid) { this.grid0 = this.grid.visible; this.grid.visible = false; }
    this.renderer.setPixelRatio(1);
    this.renderer.setSize(width, height, false);
    this.camera.aspect = width / height;
    this.camera.clearViewOffset();
    this.camera.updateProjectionMatrix();
    this.requestRender();
    return this.renderer.domElement;
  }
  endRecording() {
    this.clean = false;
    this.rec = null;
    if (this.grid && this.grid0 != null) this.grid.visible = this.grid0;
    this.renderer.setPixelRatio(Math.min(window.devicePixelRatio, 2));
    this.resize();
    this.requestRender();
  }
  spin(rad: number) { this.orbit(rad / 0.006, 0, this.pivot); }
  setInset(px: number) { if (Math.abs(px - this.insetRight) > 1) { this.insetRight = Math.max(0, px); this.resize(); } }

  private render() {
    const r = this.renderer;
    const w = this.rec?.w ?? this.container.clientWidth, h = this.rec?.h ?? this.container.clientHeight;
    r.setScissorTest(false);
    r.setViewport(0, 0, w, h);
    r.render(this.scene, this.camera);
    if (this.clean) return;   // Aufnahme: nur das Modell, ohne Achsen und Würfel
    // Achsenanzeige unten links
    const s = 90;
    r.setScissorTest(true);
    r.setScissor(8, 8, s, s);
    r.setViewport(8, 8, s, s);
    const dir = new THREE.Vector3(0, 0, 1).applyQuaternion(this.camera.quaternion);
    this.gizmoCam.position.copy(dir.multiplyScalar(4));
    this.gizmoCam.quaternion.copy(this.camera.quaternion);
    r.autoClear = false;
    r.clearDepth();
    r.render(this.gizmoScene, this.gizmoCam);
    // Ansichtswürfel oben rechts
    const cs = ViewerCore.CUBE;
    r.setScissor(w - cs - 8, h - cs - 8, cs, cs);
    r.setViewport(w - cs - 8, h - cs - 8, cs, cs);
    this.cubeCam.position.copy(new THREE.Vector3(0, 0, 1).applyQuaternion(this.camera.quaternion).multiplyScalar(4));
    this.cubeCam.quaternion.copy(this.camera.quaternion);
    r.clearDepth();
    r.render(this.cubeScene, this.cubeCam);
    r.autoClear = true;
    r.setScissorTest(false);
  }

  // ------------------------------------------------------------ Daten
  /** Explosionsansicht: 0 = aus; Teile rücken um Faktor × Abstand ihres Mittelpunkts vom Gesamtmittelpunkt aus. */
  explode = 0;
  private lastParts: [BuildData | null, ViewOptions] | null = null;
  /** DES-08: Darstellung – Kanten ein/aus, neutraler Prüfmodus (einheitliches Grau), dezente Kontaktschatten. */
  display = { edges: true, neutral: false, shadows: true };
  private shadowGroup: THREE.Group | null = null;
  private shadowTex: THREE.Texture | null = null;
  setDisplay(d: Partial<{ edges: boolean; neutral: boolean; shadows: boolean }>) {
    this.display = { ...this.display, ...d };
    if (this.lastParts) this.setParts(...this.lastParts);
  }

  private shadowTexture(): THREE.Texture {
    if (this.shadowTex) return this.shadowTex;
    const c = document.createElement("canvas");
    c.width = c.height = 64;
    const g = c.getContext("2d")!;
    const gr = g.createRadialGradient(32, 32, 4, 32, 32, 32);
    gr.addColorStop(0, "rgba(0,0,0,0.55)");
    gr.addColorStop(0.6, "rgba(0,0,0,0.22)");
    gr.addColorStop(1, "rgba(0,0,0,0)");
    g.fillStyle = gr;
    g.fillRect(0, 0, 64, 64);
    this.shadowTex = new THREE.CanvasTexture(c);
    return this.shadowTex;
  }

  /** Weicher Schatten unter jedem Teil, das auf der tiefsten Ebene aufsteht (nur Darstellung, nie Geometrie). */
  private updateShadows() {
    if (this.shadowGroup) {
      this.scene.remove(this.shadowGroup);
      this.shadowGroup.traverse((o) => { if ((o as THREE.Mesh).isMesh) { (o as THREE.Mesh).geometry.dispose(); ((o as THREE.Mesh).material as THREE.Material).dispose(); } });
      this.shadowGroup = null;
    }
    if (!this.display.shadows || this.layerGroup) return;
    const boxes: THREE.Box3[] = [];
    for (const po of this.parts.values()) {
      if (!po.group.visible || po.reference) continue;
      po.mesh.geometry.computeBoundingBox();
      boxes.push(po.mesh.geometry.boundingBox!.clone().applyMatrix4(po.matrix));
    }
    if (!boxes.length) return;
    const ground = Math.min(...boxes.map((b) => b.min.z));
    const g = new THREE.Group();
    g.userData.kfShadow = true;
    for (const b of boxes) {
      if (b.min.z > ground + 0.5) continue;
      const w = (b.max.x - b.min.x) * 1.25 + 4, h = (b.max.y - b.min.y) * 1.25 + 4;
      const m = new THREE.Mesh(new THREE.PlaneGeometry(w, h), new THREE.MeshBasicMaterial({ map: this.shadowTexture(), transparent: true, depthWrite: false, opacity: 0.5 }));
      m.position.set((b.min.x + b.max.x) / 2, (b.min.y + b.max.y) / 2, ground - 0.02);
      m.renderOrder = -1;
      m.raycast = () => undefined;  // nie anwählbar, keine verdeckten Treffer
      g.add(m);
    }
    this.scene.add(g);
    this.shadowGroup = g;
  }

  setExplode(f: number) {
    this.explode = Math.max(0, Math.min(3, f));
    if (this.lastParts) this.setParts(...this.lastParts);
  }

  /** Bewegungslagen (Gelenkstellung/Wiedergabe) überschreiben die Montagelage einzelner Teile/Instanzen. */
  private override: Record<string, number[][]> | null = null;
  setOverride(m: Record<string, number[][]> | null) {
    this.override = m;
    if (this.lastParts) this.setParts(...this.lastParts);
  }
  private markerGroup = new THREE.Group();
  /** Abstandsmarker: Linie zwischen zwei nächstgelegenen Punkten (Welt), rot bei Kollision. */
  private ghostGroup = new THREE.Group();
  /** D-07: Hüllkörper halbtransparent (Weltlage); null entfernt ihn. */
  setGhost(mesh: { positions: string; normals: string; indices: string } | null, bad = false) {
    for (const c of [...this.ghostGroup.children]) { this.ghostGroup.remove(c); (c as THREE.Mesh).geometry.dispose(); ((c as THREE.Mesh).material as THREE.Material).dispose(); }
    if (!this.ghostGroup.parent) this.scene.add(this.ghostGroup);
    if (mesh) {
      const geo = new THREE.BufferGeometry();
      geo.setAttribute("position", new THREE.BufferAttribute(b64(mesh.positions, Float32Array), 3));
      geo.setAttribute("normal", new THREE.BufferAttribute(b64(mesh.normals, Float32Array), 3));
      geo.setIndex(new THREE.BufferAttribute(b64(mesh.indices, Uint32Array), 1));
      const m = new THREE.Mesh(geo, new THREE.MeshStandardMaterial({ color: bad ? 0xd9534f : 0x2f9e6e, transparent: true, opacity: 0.35, depthWrite: false }));
      m.userData.kfGhost = true;
      m.renderOrder = 5;
      this.ghostGroup.add(m);
    }
    this.requestRender();
  }

  setMarker(p1: number[] | null, p2?: number[], bad = false) {
    this.markerGroup.clear();
    if (!this.markerGroup.parent) this.scene.add(this.markerGroup);
    if (p1 && p2) {
      const col = bad ? 0xd9534f : 0xc9a227;
      const g = new THREE.BufferGeometry().setFromPoints([new THREE.Vector3(...p1), new THREE.Vector3(...p2)]);
      this.markerGroup.add(new THREE.Line(g, new THREE.LineBasicMaterial({ color: col, depthTest: false })));
      const r = Math.max(0.4, this.camera.position.distanceTo(this.pivot) / 250);
      for (const p of [p1, p2]) {
        const s = new THREE.Mesh(new THREE.SphereGeometry(r, 12, 8), new THREE.MeshBasicMaterial({ color: col, depthTest: false }));
        s.position.set(p[0], p[1], p[2]);
        s.renderOrder = 10;
        this.markerGroup.add(s);
      }
    }
    this.requestRender();
  }

  setParts(build: BuildData | null, opt: ViewOptions) {
    this.stats.partsAt = performance.now(); this.stats.partsRev = (build as any)?.revision;  // Messpunkt: neue Geometrie übernommen
    this.lastParts = [build, opt];
    const keep = new Set<string>();
    // Mittelpunkte (Welt) für die Explosionsansicht
    const centers = new Map<string, THREE.Vector3>();
    if (build && this.explode > 0) {
      for (const pv of opt.parts) {
        const pb = build.parts[pv.of ?? pv.id];
        const bb = pb?.ok ? pb.metrics?.bbox : pb?.fallback_metrics?.bbox;
        const mm = this.matOf(build, pv, opt.mode);
        if (!bb || !mm || opt.hidden.has(pv.id)) continue;
        const c = new THREE.Vector3((bb.min[0] + bb.max[0]) / 2, (bb.min[1] + bb.max[1]) / 2, (bb.min[2] + bb.max[2]) / 2);
        centers.set(pv.id, c.applyMatrix4(mm));
      }
    }
    const all = new THREE.Vector3();
    centers.forEach((c) => all.add(c));
    if (centers.size) all.divideScalar(centers.size);
    if (build) {
      for (const pv of opt.parts) {
        const raw = build.parts[pv.of ?? pv.id];
        if (!raw) continue;
        const mm = this.matOf(build, pv, opt.mode);
        if (!mm) continue;
        // Fehlgeschlagenes Teil: Zustand vor dem fehlerhaften Schritt als markierte Geometrie (A-13)
        const failed = !raw.ok && !!raw.fallback_mesh;
        const pb: PartBuild = failed ? { ...raw, mesh: raw.fallback_mesh, key: raw.key + ":vor:" + raw.failed_step } : raw;
        if (!pb.mesh || (!pb.ok && !failed)) continue;
        keep.add(pv.id);
        const m = mm;
        const cc = centers.get(pv.id);
        if (cc && centers.size > 1) m.premultiply(new THREE.Matrix4().makeTranslation(cc.clone().sub(all).multiplyScalar(this.explode)));
        let po = this.parts.get(pv.id);
        const reference = pv.role === "reference";
        if (!po || po.key !== pb.key || po.reference !== reference) {
          if (po) this.removePart(po);
          po = this.createPart(pv.id, pb, reference);
          if (pv.of) po.mesh.userData.part = pv.of; // Klick auf Instanz wählt das Teil
          this.parts.set(pv.id, po);
        }
        po.group.matrix.copy(m);
        po.group.matrixWorldNeedsUpdate = true;
        po.matrix.copy(m);
        po.inv.copy(m).invert();
        this.computeWorld(po);
        const mat = po.mesh.material as THREE.MeshStandardMaterial;
        mat.color.set(failed ? "#d9534f" : this.display.neutral ? "#b9bdc3" : pv.color);
        po.edges.visible = this.display.edges || reference;
        const halo = this.halo.get(pv.id);
        mat.emissive.set(failed ? 0x400000 : halo != null ? halo : opt.highlight.has(pv.id) ? 0x7a5500 : 0x000000);
        po.group.userData.kfFailed = failed;
        po.group.userData.kfHidden = opt.hidden.has(pv.id);
        po.group.visible = !opt.hidden.has(pv.id) && !this.layerGroup;
      }
    }
    for (const [id, po] of [...this.parts]) if (!keep.has(id)) { this.removePart(po); this.parts.delete(id); }
    this.updateShadows();
    this.applySection();
    if (this.firstFit && this.parts.size) { this.firstFit = false; this.fitAll(); this.setView("iso"); }
    this.requestRender();
  }

  private matOf(build: BuildData, pv: PartView, mode: string): THREE.Matrix4 | null {
    if (mode !== "print" && this.override?.[pv.id]) return mat4(this.override[pv.id]);
    if (pv.of) return mode === "print" ? null : build.instances?.[pv.id] ? mat4(build.instances[pv.id].matrices.assembly) : null;
    const pb = build.parts[pv.id];
    return mat4(mode === "print" ? pb.matrices.print : pb.matrices.assembly);
  }

  private createPart(id: string, pb: PartBuild, reference: boolean): PartObj {
    const d = pb.mesh!;
    const geo = new THREE.BufferGeometry();
    geo.setAttribute("position", new THREE.BufferAttribute(b64(d.positions, Float32Array), 3));
    geo.setAttribute("normal", new THREE.BufferAttribute(b64(d.normals, Float32Array), 3));
    geo.setIndex(new THREE.BufferAttribute(b64(d.indices, Uint32Array), 1));
    geo.computeBoundingSphere();
    const mat = new THREE.MeshStandardMaterial({
      color: 0x8899aa, metalness: 0.05, roughness: 0.65, polygonOffset: true, polygonOffsetFactor: 1, polygonOffsetUnits: 1,
      transparent: reference, opacity: reference ? 0.35 : 1, depthWrite: !reference, side: THREE.DoubleSide,
    });
    const mesh = new THREE.Mesh(geo, mat);
    mesh.userData.part = id;
    const eg = new THREE.BufferGeometry();
    eg.setAttribute("position", new THREE.BufferAttribute(b64(d.edge_segments, Float32Array), 3));
    const edges = new THREE.LineSegments(eg, new THREE.LineBasicMaterial({ color: reference ? 0x667788 : this.edgeColor, transparent: reference, opacity: reference ? 0.6 : 1 }));
    if (!reference) edges.userData.kfEdge = true;
    const group = new THREE.Group();
    group.matrixAutoUpdate = false;
    group.add(mesh, edges);
    this.scene.add(group);
    const faceStarts = new Int32Array(d.face_ranges.map((r) => r[0]));
    const edgeOf = new Int32Array(d.edge_ranges.reduce((a, r) => a + r[1], 0));
    d.edge_ranges.forEach((r, i) => { for (let k = 0; k < r[1]; k++) edgeOf[r[0] + k] = i; });
    return { id, group, mesh, edges, data: d, faceStarts, matrix: new THREE.Matrix4(), inv: new THREE.Matrix4(),
      edgeWorld: new Float32Array(0), edgeOf, vertWorld: new Float32Array(0), reference, key: pb.key };
  }

  private computeWorld(po: PartObj) {
    const src = (po.edges.geometry.getAttribute("position") as THREE.BufferAttribute).array as Float32Array;
    const out = new Float32Array(src.length);
    const v = new THREE.Vector3();
    for (let i = 0; i < src.length; i += 3) { v.set(src[i], src[i + 1], src[i + 2]).applyMatrix4(po.matrix); out[i] = v.x; out[i + 1] = v.y; out[i + 2] = v.z; }
    po.edgeWorld = out;
    const vs = b64(po.data.vertices, Float32Array) as Float32Array;
    const vo = new Float32Array(vs.length);
    for (let i = 0; i < vs.length; i += 3) { v.set(vs[i], vs[i + 1], vs[i + 2]).applyMatrix4(po.matrix); vo[i] = v.x; vo[i + 1] = v.y; vo[i + 2] = v.z; }
    po.vertWorld = vo;
  }


  /** Prüf-Overlay: markierte Dreiecke je Kategorie, deckungsgleich auf der Teilvernetzung (gleiches Netz). */
  setPrintOverlay(data: PrintOverlay | null, colors: Record<string, number>, visible: Set<string>) {
    for (const po of this.parts.values()) {
      for (const o of [...po.group.children]) if (o.userData.kfOverlay) { po.group.remove(o); (o as THREE.Mesh).geometry.dispose(); ((o as THREE.Mesh).material as THREE.Material).dispose(); }
    }
    if (data) {
      for (const [pid, cats] of Object.entries(data)) {
        const po = this.parts.get(pid);
        if (!po) continue;
        const base = po.mesh.geometry.getIndex()!.array as Uint32Array;
        const pos = (po.mesh.geometry.getAttribute("position") as THREE.BufferAttribute).array as Float32Array;
        for (const [cat, b] of Object.entries(cats)) {
          if (!visible.has(cat) || colors[cat] == null) continue;
          const tris = b64(b, Uint32Array) as Uint32Array;
          if (!tris.length) continue;
          const idx = new Uint32Array(tris.length * 3);
          for (let i = 0; i < tris.length; i++) { const t = tris[i] * 3; idx[i * 3] = base[t]; idx[i * 3 + 1] = base[t + 1]; idx[i * 3 + 2] = base[t + 2]; }
          const g = new THREE.BufferGeometry();
          g.setAttribute("position", new THREE.BufferAttribute(pos.slice(), 3));
          g.setIndex(new THREE.BufferAttribute(idx, 1));
          const m = new THREE.Mesh(g, new THREE.MeshBasicMaterial({ color: colors[cat], transparent: true, opacity: 0.6, side: THREE.DoubleSide,
            polygonOffset: true, polygonOffsetFactor: -2, polygonOffsetUnits: -2, depthWrite: false }));
          m.userData.kfOverlay = cat;
          m.raycast = () => undefined; // Overlay ist nicht auswählbar
          po.group.add(m);
        }
      }
    }
    this.requestRender();
  }

  private layerGroup: THREE.Group | null = null;
  private layerBox: THREE.Box3 | null = null;

  /** Schichtansicht: Bahnen einer Engine-Schicht in Plattenkoordinaten, Teile ausgeblendet. null beendet. */
  setLayerView(layer: LayerData | null, colors: Record<string, number>, visible: Set<string>, bed: number[][] | null, fit = false) {
    if (this.layerGroup) {
      this.scene.remove(this.layerGroup);
      this.layerGroup.traverse((o) => { const l = o as THREE.LineSegments; if (l.geometry) { l.geometry.dispose(); (l.material as THREE.Material).dispose(); } });
      this.layerGroup = null;
    }
    for (const po of this.parts.values()) po.group.visible = po.group.userData.kfHidden ? false : !layer;
    if (!layer) { this.layerBox = null; this.requestRender(); return; }
    const g = new THREE.Group();
    const z = layer.z ?? 0;
    const box = new THREE.Box3();
    for (const [feat, b] of Object.entries(layer.segments)) {
      if (!visible.has(feat)) continue;
      const xy = b64(b, Float32Array) as Float32Array;
      const p = new Float32Array((xy.length / 2) * 3);
      for (let i = 0, j = 0; i < xy.length; i += 2, j += 3) { p[j] = xy[i]; p[j + 1] = xy[i + 1]; p[j + 2] = z; }
      const geo = new THREE.BufferGeometry();
      geo.setAttribute("position", new THREE.BufferAttribute(p, 3));
      geo.computeBoundingBox();
      box.union(geo.boundingBox!);
      g.add(new THREE.LineSegments(geo, new THREE.LineBasicMaterial({ color: colors[feat] ?? 0x888888 })));
    }
    if (bed && bed.length >= 3) {
      const pts: number[] = [];
      for (let i = 0; i < bed.length; i++) { const a = bed[i], c = bed[(i + 1) % bed.length]; pts.push(a[0], a[1], 0, c[0], c[1], 0); }
      const geo = new THREE.BufferGeometry();
      geo.setAttribute("position", new THREE.BufferAttribute(new Float32Array(pts), 3));
      g.add(new THREE.LineSegments(geo, new THREE.LineBasicMaterial({ color: this.selColor })));
      if (box.isEmpty()) { geo.computeBoundingBox(); box.union(geo.boundingBox!); }
    }
    this.scene.add(g);
    this.layerGroup = g;
    this.layerBox = box.isEmpty() ? null : box;
    if (fit) { this.fitAll(); }
    this.requestRender();
  }

  private removePart(po: PartObj) {
    for (const o of [...po.group.children]) if (o.userData.kfOverlay) { (o as THREE.Mesh).geometry.dispose(); ((o as THREE.Mesh).material as THREE.Material).dispose(); }
    this.scene.remove(po.group);
    po.mesh.geometry.dispose();
    (po.mesh.material as THREE.Material).dispose();
    po.edges.geometry.dispose();
    (po.edges.material as THREE.Material).dispose();
  }

  bounds(onlyVisible = true): THREE.Box3 {
    if (this.layerBox) return this.layerBox.clone();
    const b = new THREE.Box3();
    for (const po of this.parts.values()) {
      if (onlyVisible && !po.group.visible) continue;
      po.mesh.geometry.computeBoundingBox();
      const bb = po.mesh.geometry.boundingBox!.clone().applyMatrix4(po.matrix);
      b.union(bb);
    }
    if (b.isEmpty()) b.set(new THREE.Vector3(0, 0, 0), new THREE.Vector3(80, 50, 25));
    return b;
  }

  // ------------------------------------------------------------ Kamera
  /** Begrenzung ausgewählter Teile/Instanzen in der aktuellen Lage (inkl. Bewegungslage). */
  partBounds(ids: string[]): THREE.Box3 {
    const b = new THREE.Box3();
    for (const po of this.parts.values()) {
      if (!ids.includes(po.id) && !ids.includes(po.key)) continue;
      po.mesh.geometry.computeBoundingBox();
      b.union(po.mesh.geometry.boundingBox!.clone().applyMatrix4(po.matrix));
    }
    return b;
  }

  fitAll() { this.fitBox(this.bounds()); }

  /** Kamera auf eine Begrenzung einpassen (Blickrichtung bleibt). */
  fitBox(b: THREE.Box3, rand = 1.05) {
    const c = b.getCenter(new THREE.Vector3());
    const r = b.getSize(new THREE.Vector3()).length() / 2 || 50;
    const dist = r / Math.sin(THREE.MathUtils.degToRad(this.camera.fov / 2)) * rand;
    const dir = new THREE.Vector3(0, 0, 1).applyQuaternion(this.camera.quaternion);
    this.camera.position.copy(c).addScaledVector(dir, dist);
    this.pivot.copy(c);
    this.camera.near = Math.max(0.05, dist / 1000);
    this.camera.far = dist * 50;
    this.camera.updateProjectionMatrix();
    this.requestRender();
  }

  /** Klick auf den Ansichtswürfel (Container-Koordinaten): liefert true, wenn getroffen. */
  cubeClick(x: number, y: number): boolean {
    const w = this.container.clientWidth, cs = ViewerCore.CUBE;
    const x0 = w - cs - 8, y0 = 8;
    if (x < x0 || x > x0 + cs || y < y0 || y > y0 + cs) return false;
    const ndc = new THREE.Vector2(((x - x0) / cs) * 2 - 1, -(((y - y0) / cs) * 2 - 1));
    this.cubeCam.position.copy(new THREE.Vector3(0, 0, 1).applyQuaternion(this.camera.quaternion).multiplyScalar(4));
    this.cubeCam.quaternion.copy(this.camera.quaternion);
    this.cubeCam.updateMatrixWorld(true);
    const rc = new THREE.Raycaster();
    rc.setFromCamera(ndc, this.cubeCam);
    const hit = rc.intersectObject(this.cubeMesh)[0];
    if (!hit) return true;
    const p = hit.point.clone().divideScalar(0.8); // -1..1 je Achse
    const d = new THREE.Vector3(...p.toArray().map((v) => (Math.abs(v) > 0.999 ? Math.sign(v) : Math.abs(v) > 0.55 ? Math.sign(v) : 0)) as [number, number, number]);
    if (d.lengthSq() === 0) return true;
    this.setViewDir(d.normalize());
    return true;
  }

  /** Blickrichtung zur Kamera hin (Einheitsvektor), für Tests und Anzeige */
  viewDir(): number[] { return new THREE.Vector3(0, 0, 1).applyQuaternion(this.camera.quaternion).toArray(); }

  setViewDir(d: THREE.Vector3) {
    const c = this.bounds().getCenter(new THREE.Vector3());
    const up = Math.abs(d.z) > 0.999 ? new THREE.Vector3(0, d.z > 0 ? 1 : -1, 0) : new THREE.Vector3(0, 0, 1);
    const dist = this.camera.position.distanceTo(this.pivot) || 200;
    this.camera.position.copy(c).addScaledVector(d, dist);
    this.camera.quaternion.setFromRotationMatrix(new THREE.Matrix4().lookAt(this.camera.position, c, up));
    this.pivot.copy(c);
    this.fitAll();
  }

  setView(name: string) {
    const b = this.bounds();
    const c = b.getCenter(new THREE.Vector3());
    const dirs: Record<string, [THREE.Vector3, THREE.Vector3]> = {
      front: [new THREE.Vector3(0, -1, 0), new THREE.Vector3(0, 0, 1)],
      back: [new THREE.Vector3(0, 1, 0), new THREE.Vector3(0, 0, 1)],
      left: [new THREE.Vector3(-1, 0, 0), new THREE.Vector3(0, 0, 1)],
      right: [new THREE.Vector3(1, 0, 0), new THREE.Vector3(0, 0, 1)],
      top: [new THREE.Vector3(0, 0, 1), new THREE.Vector3(0, 1, 0)],
      bottom: [new THREE.Vector3(0, 0, -1), new THREE.Vector3(0, -1, 0)],
      iso: [new THREE.Vector3(1, -1, 0.8).normalize(), new THREE.Vector3(0, 0, 1)],
    };
    const [d, up] = dirs[name] ?? dirs.iso;
    const dist = this.camera.position.distanceTo(this.pivot) || 200;
    this.camera.position.copy(c).addScaledVector(d, dist);
    const m = new THREE.Matrix4().lookAt(this.camera.position, c, up);
    this.camera.quaternion.setFromRotationMatrix(m);
    this.pivot.copy(c);
    this.fitAll();
  }

  cameraState() {
    return { position: this.camera.position.toArray(), quaternion: this.camera.quaternion.toArray(), pivot: this.pivot.toArray() };
  }

  setCameraState(s: any) {
    if (!s) return;
    this.camera.position.fromArray(s.position);
    this.camera.quaternion.fromArray(s.quaternion);
    this.pivot.fromArray(s.pivot);
    this.requestRender();
  }

  private ndc(x: number, y: number): THREE.Vector2 {
    const r = this.renderer.domElement.getBoundingClientRect();
    return new THREE.Vector2(((x - r.left) / r.width) * 2 - 1, -((y - r.top) / r.height) * 2 + 1);
  }

  private bind() {
    const el = this.renderer.domElement;
    el.addEventListener("contextmenu", (e) => e.preventDefault());
    el.addEventListener("pointerdown", (e) => {
      el.focus();
      if (e.button === 1) {
        e.preventDefault();
        const now = performance.now();
        if (now - this.lastMiddle < 320) { this.lastMiddle = 0; this.fitAll(); return; }
        this.lastMiddle = now;
        const hit = this.pick(e.clientX, e.clientY);
        if (hit) this.pivot.set(...hit.point);
        const depth = this.camera.position.distanceTo(this.pivot);
        this.drag = { mode: e.shiftKey ? "orbit" : "pan", x: e.clientX, y: e.clientY, pivot: this.pivot.clone(), depth };
        this.stats.interacting = true; this.stats.frames = 0; this.stats.t0 = performance.now();
        el.setPointerCapture(e.pointerId);
      } else if (e.button === 0) {
        const rect = el.getBoundingClientRect();
        if (this.cubeClick(e.clientX - rect.left, e.clientY - rect.top)) return;
        if (this.onHandle && this.handleGroup.children.length) {
          this.raycaster.setFromCamera(this.ndc(e.clientX, e.clientY), this.camera);
          const hh = this.raycaster.intersectObjects(this.handleGroup.children, true)[0];
          if (hh) {
            const ud = hh.object.userData;
            const o = new THREE.Vector3(...ud.handleO), u = new THREE.Vector3(...ud.handleU);
            this.handleDrag = { id: ud.handle, o, u, t0: this.axisParam(o, u, e.clientX, e.clientY), delta: 0, pointer: e.pointerId };
            el.setPointerCapture(e.pointerId);
            return;
          }
        }
        const pinHit = this.pickPin(e.clientX, e.clientY);
        if (pinHit) { this.cb.onPinClick(pinHit); return; }
        this.cb.onPick(this.pick(e.clientX, e.clientY), e);
      } else if (e.button === 2) {
        this.cb.onContext(this.pick(e.clientX, e.clientY), e.clientX, e.clientY);
      }
    });
    el.addEventListener("pointermove", (e) => {
      if (this.handleDrag) {
        const hd = this.handleDrag;
        const raw = this.axisParam(hd.o, hd.u, e.clientX, e.clientY) - hd.t0;
        const step = e.shiftKey ? 0.1 : 0.5;
        const d = Math.round(raw / step) * step;
        if (d !== hd.delta) { hd.delta = Number(d.toFixed(3)); this.onHandle?.(hd.id, hd.delta, false, e.clientX, e.clientY); }
        return;
      }
      if (!this.drag) { this.hoverPending = { x: e.clientX, y: e.clientY }; return; }
      const dx = e.clientX - this.drag.x, dy = e.clientY - this.drag.y;
      this.drag.x = e.clientX; this.drag.y = e.clientY;
      if (e.shiftKey && this.drag.mode === "pan") this.drag.mode = "orbit";
      if (this.drag.mode === "pan") this.pan(dx, dy, this.drag.depth);
      else this.orbit(dx, dy, this.drag.pivot);
    });
    const end = (e: PointerEvent) => {
      if (this.handleDrag) {
        const hd = this.handleDrag; this.handleDrag = null;
        try { el.releasePointerCapture(e.pointerId); } catch { /* */ }
        this.onHandle?.(hd.id, e.type === "pointercancel" ? null : hd.delta, true, e.clientX, e.clientY);
        return;
      }
      if (this.drag) {
        const dt = (performance.now() - this.stats.t0) / 1000;
        if (dt > 0.2) this.stats.fps = this.stats.frames / dt;
        this.stats.interacting = false;
        this.drag = null;
        try { el.releasePointerCapture(e.pointerId); } catch { /* */ }
      }
    };
    el.addEventListener("pointerup", end);
    el.addEventListener("pointercancel", end);
    el.addEventListener("keydown", (e) => {
      if (e.key === "Escape" && this.handleDrag) {  // Ziehen abbrechen: nichts übernehmen
        const hd = this.handleDrag; this.handleDrag = null;
        try { el.releasePointerCapture(hd.pointer); } catch { /* */ }
        e.stopPropagation();
        this.onHandle?.(hd.id, null, true, 0, 0);
      }
    });
    el.addEventListener("wheel", (e) => { e.preventDefault(); this.zoom(e.clientX, e.clientY, e.deltaY); }, { passive: false });
    el.addEventListener("auxclick", (e) => e.preventDefault());
  }

  pan(dx: number, dy: number, depth: number) {
    const h = this.container.clientHeight || 1;
    const s = (2 * depth * Math.tan(THREE.MathUtils.degToRad(this.camera.fov / 2))) / h;
    const right = new THREE.Vector3(1, 0, 0).applyQuaternion(this.camera.quaternion);
    const up = new THREE.Vector3(0, 1, 0).applyQuaternion(this.camera.quaternion);
    const off = right.multiplyScalar(-dx * s).add(up.multiplyScalar(dy * s));
    this.camera.position.add(off);
    this.requestRender();
  }

  orbit(dx: number, dy: number, pivot: THREE.Vector3) {
    const qYaw = new THREE.Quaternion().setFromAxisAngle(new THREE.Vector3(0, 0, 1), -dx * 0.006);
    const right = new THREE.Vector3(1, 0, 0).applyQuaternion(this.camera.quaternion);
    const qPitch = new THREE.Quaternion().setFromAxisAngle(right, -dy * 0.006);
    const q = qYaw.multiply(qPitch);
    const off = this.camera.position.clone().sub(pivot).applyQuaternion(q);
    this.camera.position.copy(pivot).add(off);
    this.camera.quaternion.premultiply(q);
    this.requestRender();
  }

  /** A-23: 3D-Maus, Objektmodus. t = Verschiebung (rechts, vor, hoch), r = Drehung (kippen vor, kippen seitlich, drehen),
   *  Werte bereits skaliert (−1…1 je Sekunde × Empfindlichkeit), dt in Sekunden. */
  navigate6(t: number[], r: number[], dt: number) {
    const dist = this.camera.position.distanceTo(this.pivot) || 100;
    const right = new THREE.Vector3(1, 0, 0).applyQuaternion(this.camera.quaternion);
    const up = new THREE.Vector3(0, 1, 0).applyQuaternion(this.camera.quaternion);
    const fwd = new THREE.Vector3(0, 0, -1).applyQuaternion(this.camera.quaternion);
    const k = dist * dt;
    const move = right.clone().multiplyScalar(-t[0] * k).add(up.clone().multiplyScalar(-t[2] * k));
    this.camera.position.add(move);
    this.pivot.add(move);
    // Vor/Zurück = Zoom zum Drehpunkt (nicht hindurch)
    const z = Math.max(-0.9, Math.min(0.9, t[1] * dt * 1.5));
    const newDist = Math.max(0.5, dist * (1 - z));
    this.camera.position.add(fwd.clone().multiplyScalar(dist - newDist));
    const a = 1.6 * dt;
    const q = new THREE.Quaternion().setFromAxisAngle(new THREE.Vector3(0, 0, 1), -r[2] * a)
      .multiply(new THREE.Quaternion().setFromAxisAngle(right, -r[0] * a))
      .multiply(new THREE.Quaternion().setFromAxisAngle(fwd, r[1] * a));
    const off = this.camera.position.clone().sub(this.pivot).applyQuaternion(q);
    this.camera.position.copy(this.pivot).add(off);
    this.camera.quaternion.premultiply(q);
    this.camera.near = Math.max(0.05, newDist / 1000);
    this.camera.updateProjectionMatrix();
    this.requestRender();
  }

  zoom(x: number, y: number, delta: number) {
    const hit = this.pick(x, y);
    let target: THREE.Vector3;
    if (hit) target = new THREE.Vector3(...hit.point);
    else {
      this.raycaster.setFromCamera(this.ndc(x, y), this.camera);
      const dir = new THREE.Vector3(0, 0, -1).applyQuaternion(this.camera.quaternion);
      const plane = new THREE.Plane().setFromNormalAndCoplanarPoint(dir, this.pivot);
      target = new THREE.Vector3();
      if (!this.raycaster.ray.intersectPlane(plane, target)) target.copy(this.pivot);
    }
    const k = Math.min(3, Math.abs(delta) / 100 || 1);
    const t = (delta < 0 ? 1 : -1) * (1 - Math.pow(0.85, k));
    const newPos = this.camera.position.clone().lerp(target, t);
    if (newPos.distanceTo(target) < 0.5) return;
    this.camera.position.copy(newPos);
    this.camera.near = Math.max(0.05, newPos.distanceTo(target) / 1000);
    this.camera.updateProjectionMatrix();
    this.requestRender();
  }

  // ------------------------------------------------------------ Schnitt
  setSection(s: Section) {
    this.section = s;
    this.applySection();
  }

  private applySection() {
    const s = this.section;
    const n = new THREE.Vector3(s.axis === "X" ? 1 : 0, s.axis === "Y" ? 1 : 0, s.axis === "Z" ? 1 : 0);
    // Sichtbar bleibt die Seite mit Koordinate <= offset (bzw. >= bei umgekehrter Blickseite)
    if (s.flip) this.clip.set(n, -s.offset); else this.clip.set(n.negate(), s.offset);
    const planes = s.enabled ? [this.clip] : [];
    for (const po of this.parts.values()) {
      (po.mesh.material as THREE.Material).clippingPlanes = planes;
      (po.edges.material as THREE.Material).clippingPlanes = planes;
    }
    this.requestRender();
  }

  private clipped(p: THREE.Vector3): boolean {
    return this.section.enabled && this.clip.distanceToPoint(p) < 0;
  }

  // ------------------------------------------------------------ Auswahl
  pick(x: number, y: number): Pick | null {
    const rect = this.renderer.domElement.getBoundingClientRect();
    const sx = x - rect.left, sy = y - rect.top;
    this.raycaster.setFromCamera(this.ndc(x, y), this.camera);
    const meshes = [...this.parts.values()].filter((p) => p.group.visible).map((p) => p.mesh);
    const hits = this.raycaster.intersectObjects(meshes, false).filter((h) => !this.clipped(h.point));
    const face = hits[0];
    const faceDist = face ? face.distance : Infinity;
    const camPos = this.camera.position;
    const proj = (vx: number, vy: number, vz: number) => {
      const v = new THREE.Vector3(vx, vy, vz).project(this.camera);
      return [(v.x + 1) / 2 * rect.width, (1 - v.y) / 2 * rect.height, v.z] as const;
    };
    const tol = Math.max(1, faceDist) * 0.004 + 0.05;
    // Ecken (8 px)
    let best: { po: PartObj; kind: EntityKind; index: number; p: THREE.Vector3; d: number } | null = null;
    for (const po of this.parts.values()) {
      if (!po.group.visible) continue;
      const vw = po.vertWorld;
      for (let i = 0; i < vw.length; i += 3) {
        const [px, py, pz] = proj(vw[i], vw[i + 1], vw[i + 2]);
        if (pz > 1) continue;
        const d = Math.hypot(px - sx, py - sy);
        if (d < 8 && (!best || d < best.d)) {
          const wp = new THREE.Vector3(vw[i], vw[i + 1], vw[i + 2]);
          if (this.clipped(wp) || wp.distanceTo(camPos) > faceDist + tol) continue;
          best = { po, kind: "vertex", index: i / 3, p: wp, d };
        }
      }
    }
    if (!best) {
      for (const po of this.parts.values()) {
        if (!po.group.visible) continue;
        const ew = po.edgeWorld;
        for (let s = 0; s < ew.length / 6; s++) {
          const o = s * 6;
          const a = proj(ew[o], ew[o + 1], ew[o + 2]), b = proj(ew[o + 3], ew[o + 4], ew[o + 5]);
          if (a[2] > 1 || b[2] > 1) continue;
          const vx = b[0] - a[0], vy = b[1] - a[1];
          const l2 = vx * vx + vy * vy || 1;
          const t = Math.max(0, Math.min(1, ((sx - a[0]) * vx + (sy - a[1]) * vy) / l2));
          const d = Math.hypot(a[0] + t * vx - sx, a[1] + t * vy - sy);
          if (d < 6 && (!best || d < best.d)) {
            // perspektivisch korrekt: nächster Punkt zwischen Pickstrahl und Segment (nicht t aus dem Bildraum)
            const wp = new THREE.Vector3();
            this.raycaster.ray.distanceSqToSegment(new THREE.Vector3(ew[o], ew[o + 1], ew[o + 2]), new THREE.Vector3(ew[o + 3], ew[o + 4], ew[o + 5]), undefined, wp);
            if (this.clipped(wp) || wp.distanceTo(camPos) > faceDist + tol) continue;
            best = { po, kind: "edge", index: po.edgeOf[s], p: wp, d };
          }
        }
      }
    }
    const mk = (po: PartObj, kind: EntityKind, index: number, p: THREE.Vector3, n: THREE.Vector3, approx: boolean): Pick => {
      const lp = p.clone().applyMatrix4(po.inv);
      const nm = new THREE.Matrix3().getNormalMatrix(po.inv);
      const ln = n.clone().applyMatrix3(nm).normalize();
      return { part: po.id, kind, index, point: p.toArray() as any, localPoint: lp.toArray() as any, normal: n.toArray() as any, localNormal: ln.toArray() as any, approx };
    };
    if (best) return mk(best.po, best.kind, best.index, best.p, face?.face ? face.face.normal.clone().transformDirection(best.po.mesh.matrixWorld) : new THREE.Vector3(0, 0, 1), false);
    if (!face || face.faceIndex == null) return null;
    const po = this.parts.get(face.object.userData.part)!;
    const fi = this.faceOf(po, face.faceIndex);
    const n = face.face!.normal.clone().transformDirection(po.mesh.matrixWorld);
    return mk(po, "face", fi, face.point, n, true);
  }

  private faceOf(po: PartObj, tri: number): number {
    const a = po.faceStarts;
    let lo = 0, hi = a.length - 1;
    while (lo < hi) { const mid = (lo + hi + 1) >> 1; if (a[mid] <= tri) lo = mid; else hi = mid - 1; }
    // leere Flächen überspringen
    while (lo < a.length - 1 && po.data.face_ranges[lo][1] === 0) lo++;
    return lo;
  }

  private entityObject(p: { part: string; kind: EntityKind; index: number }, color: number): THREE.Object3D | null {
    const po = this.parts.get(p.part);
    if (!po) return null;
    const grp = new THREE.Group();
    grp.matrixAutoUpdate = false;
    grp.matrix.copy(po.matrix);
    if (p.kind === "face") {
      const [start, count] = po.data.face_ranges[p.index] ?? [0, 0];
      const idx = (po.mesh.geometry.getIndex()!.array as Uint32Array).slice(start * 3, (start + count) * 3);
      const g = new THREE.BufferGeometry();
      g.setAttribute("position", po.mesh.geometry.getAttribute("position"));
      g.setIndex(new THREE.BufferAttribute(idx, 1));
      const m = new THREE.MeshBasicMaterial({ color, transparent: true, opacity: 0.55, side: THREE.DoubleSide, depthTest: true, polygonOffset: true, polygonOffsetFactor: -1, polygonOffsetUnits: -1 });
      grp.add(new THREE.Mesh(g, m));
    } else if (p.kind === "edge") {
      const [start, count] = po.data.edge_ranges[p.index] ?? [0, 0];
      const src = (po.edges.geometry.getAttribute("position") as THREE.BufferAttribute).array as Float32Array;
      const g = new THREE.BufferGeometry();
      g.setAttribute("position", new THREE.BufferAttribute(src.slice(start * 6, (start + count) * 6), 3));
      const line = new THREE.LineSegments(g, new THREE.LineBasicMaterial({ color, depthTest: false }));
      line.renderOrder = 10;
      grp.add(line);
    } else {
      const vs = b64(po.data.vertices, Float32Array) as Float32Array;
      const s = new THREE.Mesh(new THREE.SphereGeometry(this.markerSize(), 12, 8), new THREE.MeshBasicMaterial({ color, depthTest: false }));
      s.position.set(vs[p.index * 3], vs[p.index * 3 + 1], vs[p.index * 3 + 2]);
      s.renderOrder = 10;
      grp.add(s);
    }
    grp.updateMatrixWorld(true);
    return grp;
  }

  private markerSize() { return Math.max(0.3, this.camera.position.distanceTo(this.pivot) * 0.006); }

  private clearGroup(g: THREE.Group) {
    for (const c of [...g.children]) {
      g.remove(c);
      c.traverse((o: any) => { if (o.geometry && o.geometry !== undefined) o.geometry.dispose?.(); if (o.material) o.material.dispose?.(); });
    }
  }

  setSelection(items: { part: string; kind: EntityKind; index: number }[]) {
    this.clearGroup(this.selectionGroup);
    for (const it of items) { const o = this.entityObject(it, this.selColor.getHex()); if (o) this.selectionGroup.add(o); }
    this.requestRender();
  }

  setHover(it: { part: string; kind: EntityKind; index: number } | null) {
    this.clearGroup(this.hoverGroup);
    if (it) { const o = this.entityObject(it, 0x48c774); if (o) this.hoverGroup.add(o); }
    this.requestRender();
  }

  setPins(pins: PinView[]) {
    this.clearGroup(this.pinGroup);
    for (const p of pins) {
      const po = this.parts.get(p.part);
      const s = new THREE.Mesh(new THREE.SphereGeometry(this.markerSize() * 1.4, 14, 10),
        new THREE.MeshBasicMaterial({ color: p.stale ? 0x9099a6 : p.selected ? 0xff2d55 : 0xff8c00, depthTest: false }));
      const v = new THREE.Vector3(p.point[0], p.point[1], p.point[2]);
      if (po) v.applyMatrix4(po.matrix);
      s.position.copy(v);
      s.renderOrder = 20;
      s.userData.pin = p.id;
      this.pinGroup.add(s);
    }
    this.requestRender();
  }

  private pickPin(x: number, y: number): string | null {
    this.raycaster.setFromCamera(this.ndc(x, y), this.camera);
    const h = this.raycaster.intersectObjects(this.pinGroup.children, false)[0];
    return h ? (h.object.userData.pin as string) : null;
  }

  /** Ziehgriffe in Teilkoordinaten setzen; Lage folgt der Teilmatrix. Leere Liste entfernt alle. */
  setHandles(part: string | null, hs: { id: string; pos: number[]; dir: number[] }[], size: number,
             cb: ((id: string, delta: number | null, done: boolean, x: number, y: number) => void) | null) {
    this.clearGroup(this.handleGroup);
    this.onHandle = cb;
    const po = part ? this.parts.get(part) : undefined;
    if (!po || !hs.length) { this.requestRender(); return; }
    const col = token("--accent", 0xc2410c);
    for (const h of hs) {
      const dirL = new THREE.Vector3(...(h.dir as [number, number, number])).normalize();
      const pos = new THREE.Vector3(...(h.pos as [number, number, number])).applyMatrix4(po.matrix);
      const dir = dirL.clone().transformDirection(po.matrix);
      const g = new THREE.Group();
      const mat = new THREE.MeshBasicMaterial({ color: col, depthTest: false, transparent: true, opacity: 0.9 });
      const stem = new THREE.Mesh(new THREE.CylinderGeometry(size * 0.08, size * 0.08, size, 10), mat);
      stem.position.y = size / 2;
      const tip = new THREE.Mesh(new THREE.ConeGeometry(size * 0.28, size * 0.6, 16), mat);
      tip.position.y = size * 1.25;
      const knob = new THREE.Mesh(new THREE.SphereGeometry(size * 0.22, 12, 8), mat);
      g.add(stem, tip, knob);
      g.quaternion.setFromUnitVectors(new THREE.Vector3(0, 1, 0), dir);
      g.position.copy(pos);
      g.renderOrder = 10;
      g.traverse((o) => { o.userData.handle = h.id; o.userData.handleO = pos.toArray(); o.userData.handleU = dir.toArray(); (o as THREE.Mesh).renderOrder = 10; });
      this.handleGroup.add(g);
    }
    this.requestRender();
  }

  /** Weltlage der Griffspitze und Achsrichtung (für Tests). */
  handleWorld(id: string): { tip: number[]; dir: number[] } | null {
    for (const g of this.handleGroup.children) {
      if (g.children[0]?.userData.handle === id) {
        const tip = new THREE.Vector3(); (g.children[1] as THREE.Object3D).getWorldPosition(tip);
        return { tip: tip.toArray(), dir: g.children[0].userData.handleU };
      }
    }
    return null;
  }

  /** Bildschirmpunkt eines Griffs (für Tests). */
  handleScreen(id: string): { x: number; y: number } | null {
    for (const g of this.handleGroup.children) {
      if (g.children[0]?.userData.handle === id) {
        const tip = new THREE.Vector3(); (g.children[1] as THREE.Object3D).getWorldPosition(tip);
        return this.screenOf(tip.toArray());
      }
    }
    return null;
  }

  /** Parameter t auf der Griffachse, der dem Mausstrahl am nächsten liegt. */
  private axisParam(o: THREE.Vector3, u: THREE.Vector3, x: number, y: number): number {
    this.raycaster.setFromCamera(this.ndc(x, y), this.camera);
    const r = this.raycaster.ray, w0 = o.clone().sub(r.origin);
    const b = u.dot(r.direction), d = u.dot(w0), e = r.direction.dot(w0);
    const den = 1 - b * b;
    return den < 1e-6 ? 0 : (b * e - d) / den;
  }

  /** Bildschirmkoordinaten eines Weltpunkts (für Tests und Overlays). */
  screenOf(p: number[]): { x: number; y: number } {
    const r = this.renderer.domElement.getBoundingClientRect();
    const v = new THREE.Vector3(p[0], p[1], p[2]).project(this.camera);
    return { x: r.left + (v.x + 1) / 2 * r.width, y: r.top + (1 - v.y) / 2 * r.height };
  }

  screenshot(): string { this.render(); return this.renderer.domElement.toDataURL("image/png"); }
}
