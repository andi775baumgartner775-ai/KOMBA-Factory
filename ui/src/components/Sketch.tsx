// 2D-Skizzeneditor: zeichnen, fangen, Bedingungen, Bemaßung, Freiheitsgrade, Extrusion/Rotation.
// Erzeugt ausschließlich normale Modellbefehle (add_part / add_feature / update_feature).
import { useCallback, useEffect, useMemo, useRef, useState, type MouseEvent as RMouseEvent, type ReactElement, type WheelEvent as RWheelEvent } from "react";
import { api, ApiFailure, type ApiError } from "../api";
import { ExprField, NumField, Row } from "./Fields";
import { cssMatrix3d, fmt, homography, mat3apply, mat3inv, mat3mul, newId, type Mat3 } from "../util";
import type { Pick } from "../viewer/core";

type Commit = (cmds: any[], summary: string) => Promise<boolean>;
type Ent = any;
type Con = { id: string; type: string; refs: string[]; value?: any; at?: [number, number] };
type Tool = "select" | "line" | "rect" | "circle" | "arc" | "point" | "project";
type Kind = "pt" | "ln" | "cv";
type P2 = [number, number];
type Snap = { p: P2; ref: string | null; kind: "punkt" | "mitte" | "ursprung" | "körper" | "raster"; line?: string };

export const SK_LABEL: Record<string, string> = {
  coincident: "Deckungsgleich", horizontal: "Horizontal", vertical: "Vertikal", parallel: "Parallel",
  perpendicular: "Senkrecht", equal: "Gleich", tangent: "Tangential", point_on: "Auf Kurve", midpoint: "Mittelpunkt",
  concentric: "Konzentrisch", symmetric: "Symmetrisch", fix: "Fixiert", distance: "Abstand", distance_x: "Abstand X",
  distance_y: "Abstand Y", point_line_distance: "Abstand Punkt–Linie", length: "Länge", radius: "Radius",
  diameter: "Durchmesser", angle: "Winkel",
};
const SIG: Record<string, Kind[][]> = {
  coincident: [["pt", "pt"]], horizontal: [["ln"], ["pt", "pt"]], vertical: [["ln"], ["pt", "pt"]],
  parallel: [["ln", "ln"]], perpendicular: [["ln", "ln"]], equal: [["ln", "ln"], ["cv", "cv"]],
  tangent: [["ln", "cv"], ["cv", "ln"], ["cv", "cv"]], point_on: [["pt", "ln"], ["pt", "cv"]], midpoint: [["pt", "ln"]],
  concentric: [["cv", "cv"]], symmetric: [["pt", "pt", "ln"]], fix: [["pt"]],
  distance: [["pt", "pt"]], distance_x: [["pt", "pt"]], distance_y: [["pt", "pt"]], point_line_distance: [["pt", "ln"]],
  length: [["ln"]], radius: [["cv"]], diameter: [["cv"]], angle: [["ln", "ln"]],
};
const GEOM_CONS = ["coincident", "horizontal", "vertical", "parallel", "perpendicular", "equal", "tangent", "point_on", "midpoint", "concentric", "symmetric", "fix"];
const DIM_CONS = ["length", "distance", "distance_x", "distance_y", "point_line_distance", "radius", "diameter", "angle"];
const SNAP_PX = 9;
const STATUS_CLASS: Record<string, string> = { "bestimmt": "ok", "unterbestimmt": "info", "überbestimmt": "warn", "widersprüchlich": "bad" };

// ------------------------------------------------------------------ Geometriehilfen
function pointOf(ents: Ent[], ref: string): P2 | null {
  if (ref === "origin") return [0, 0];
  const [id, sub] = ref.split(".");
  const e = ents.find((x) => x.id === id);
  if (!e) return null;
  if (!sub) return e.type === "point" ? e.at : null;
  return e[sub] ?? null;
}
function kindOf(ents: Ent[], ref: string): Kind | null {
  if (ref === "origin") return "pt";
  if (ref === "x_axis" || ref === "y_axis") return "ln";
  const [id, sub] = ref.split(".");
  const e = ents.find((x) => x.id === id);
  if (!e) return null;
  if (sub || e.type === "point") return "pt";
  return e.type === "line" ? "ln" : "cv";
}
function lineOf(ents: Ent[], ref: string): [P2, P2] | null {
  if (ref === "x_axis") return [[0, 0], [1, 0]];
  if (ref === "y_axis") return [[0, 0], [0, 1]];
  const e = ents.find((x) => x.id === ref);
  return e?.type === "line" ? [e.p1, e.p2] : null;
}
function arcAngles(e: Ent): [number, number, number] {
  const a0 = Math.atan2(e.start[1] - e.center[1], e.start[0] - e.center[0]);
  let a1 = Math.atan2(e.end[1] - e.center[1], e.end[0] - e.center[0]);
  while (a1 <= a0 + 1e-12) a1 += 2 * Math.PI;
  return [a0, a1, Math.hypot(e.start[0] - e.center[0], e.start[1] - e.center[1])];
}
const radiusOf = (e: Ent) => e.type === "circle" ? e.r : arcAngles(e)[2];
function segDist(p: P2, a: P2, b: P2): number {
  const vx = b[0] - a[0], vy = b[1] - a[1];
  const l2 = vx * vx + vy * vy || 1;
  const t = Math.max(0, Math.min(1, ((p[0] - a[0]) * vx + (p[1] - a[1]) * vy) / l2));
  return Math.hypot(a[0] + t * vx - p[0], a[1] + t * vy - p[1]);
}
function curveDist(e: Ent, p: P2): number {
  if (e.type === "line") return segDist(p, e.p1, e.p2);
  if (e.type === "circle") return Math.abs(Math.hypot(p[0] - e.center[0], p[1] - e.center[1]) - e.r);
  if (e.type === "arc") {
    const [a0, a1, r] = arcAngles(e);
    let a = Math.atan2(p[1] - e.center[1], p[0] - e.center[0]);
    while (a < a0) a += 2 * Math.PI;
    if (a <= a1) return Math.abs(Math.hypot(p[0] - e.center[0], p[1] - e.center[1]) - r);
    return Math.min(Math.hypot(p[0] - e.start[0], p[1] - e.start[1]), Math.hypot(p[0] - e.end[0], p[1] - e.end[1]));
  }
  return Infinity;
}
function pointRefs(e: Ent): string[] {
  if (e.type === "point") return [e.id];
  if (e.type === "line") return [`${e.id}.p1`, `${e.id}.p2`];
  if (e.type === "circle") return [`${e.id}.center`];
  return [`${e.id}.center`, `${e.id}.start`, `${e.id}.end`];
}
function permutations<T>(a: T[]): T[][] {
  if (a.length <= 1) return [a];
  return a.flatMap((x, i) => permutations([...a.slice(0, i), ...a.slice(i + 1)]).map((r) => [x, ...r]));
}
/** Reihenfolge der Auswahl so, dass sie zur Signatur passt (oder null). */
function matchRefs(ents: Ent[], type: string, sel: string[]): string[] | null {
  for (const sig of SIG[type]) {
    if (sig.length !== sel.length) continue;
    for (const perm of permutations(sel)) if (perm.every((r, i) => kindOf(ents, r) === sig[i])) return perm;
  }
  return null;
}
function measure(ents: Ent[], type: string, refs: string[]): number {
  if (type === "length") { const l = lineOf(ents, refs[0])!; return Math.hypot(l[1][0] - l[0][0], l[1][1] - l[0][1]); }
  if (type === "radius" || type === "diameter") { const e = ents.find((x) => x.id === refs[0]); return (type === "diameter" ? 2 : 1) * radiusOf(e); }
  if (type === "angle") {
    const a = lineOf(ents, refs[0])!, b = lineOf(ents, refs[1])!;
    const d1 = [a[1][0] - a[0][0], a[1][1] - a[0][1]], d2 = [b[1][0] - b[0][0], b[1][1] - b[0][1]];
    return Math.atan2(d1[0] * d2[1] - d1[1] * d2[0], d1[0] * d2[0] + d1[1] * d2[1]) * 180 / Math.PI;
  }
  if (type === "point_line_distance") {
    const p = pointOf(ents, refs[0])!, l = lineOf(ents, refs[1])!;
    const d = [l[1][0] - l[0][0], l[1][1] - l[0][1]], n = Math.hypot(d[0], d[1]) || 1;
    return Math.abs(d[0] * (p[1] - l[0][1]) - d[1] * (p[0] - l[0][0])) / n;
  }
  const p = pointOf(ents, refs[0])!, q = pointOf(ents, refs[1])!;
  if (type === "distance_x") return Math.abs(q[0] - p[0]);
  if (type === "distance_y") return Math.abs(q[1] - p[1]);
  return Math.hypot(q[0] - p[0], q[1] - p[1]);
}
const round = (v: number, d = 3) => Math.round(v * 10 ** d) / 10 ** d;
const rp = (p: P2): P2 => [round(p[0], 4), round(p[1], 4)];

// ------------------------------------------------------------------ Ebene aus Flächenauswahl
export function planeFromPick(pk: Pick, build: any): { plane: any; label: string } {
  const n = pk.localNormal;
  const ax = n.map(Math.abs).indexOf(Math.max(...n.map(Math.abs)));
  if (Math.abs(n[ax]) < 0.99999) {
    // A-03: geneigte ebene Fläche – Ebene folgt der Fläche (Normale + Punkt zur Auswahl)
    const len = Math.hypot(...n);
    return { plane: { tilted: { normal: n.map((x) => round(x / len, 9)), near: pk.localPoint.map((x) => round(x, 6)) } },
      label: `Schräge Fläche (Normale ${n.map((x) => fmt(x / len, 3)).join(" / ")})` };
  }
  const sign = n[ax] > 0 ? "+" : "-";
  const base = (["YZ", "XZ", "XY"] as const)[ax];
  const coord = pk.localPoint[ax];
  const bb = build?.parts?.[pk.part]?.metrics?.bbox;
  let at: any = round(coord, 6);
  if (bb && Math.abs(bb.max[ax] - coord) < 1e-4) at = "max";
  else if (bb && Math.abs(bb.min[ax] - coord) < 1e-4) at = "min";
  return { plane: { base, face: { normal: `${sign}${"XYZ"[ax]}`, at } }, label: `Fläche ${sign}${"XYZ"[ax]} bei ${at === "max" ? "Maximum" : at === "min" ? "Minimum" : fmt(at)}` };
}

// ------------------------------------------------------------------ Editor
export function SketchEditor(props: {
  model: any; build: any; commit: Commit; onClose: () => void;
  /** bestehender Skizzenschritt zum Bearbeiten */
  edit?: { part: string; feature: string } | null;
  pick?: Pick | null; selectedPart?: string;
  /** Nur Skizze liefern (Querschnitt/Pfad für Sweep und Loft), kein eigener Körper */
  sketchOnly?: { purpose: "profile" | "path"; initial: any | null; title: string; onDone: (sketch: any) => void };
}) {
  const so = props.sketchOnly;
  const parts = props.model.parts;
  const editF = props.edit ? parts.find((p: any) => p.id === props.edit!.part)?.features.find((f: any) => f.id === props.edit!.feature) : null;
  const params = Object.keys(props.model.parameters ?? {});
  const initPlane = () => {
    if (so?.initial) return so.initial.plane ?? { base: "XY", offset: 0 };
    if (editF) return editF.sketch.plane ?? { base: "XY", offset: 0 };
    if (props.pick?.kind === "face") return planeFromPick(props.pick, props.build).plane;
    return { base: "XY", offset: 0 };
  };
  const [plane, setPlane] = useState<any>(initPlane);
  const [ents, setEnts] = useState<Ent[]>(() => so?.initial ? structuredClone(so.initial.entities) : editF ? structuredClone(editF.sketch.entities) : []);
  const [cons, setCons] = useState<Con[]>(() => so?.initial ? structuredClone(so.initial.constraints) : editF ? structuredClone(editF.sketch.constraints) : []);
  const [ver, setVer] = useState(0); // zählt Benutzeränderungen; Lösungen zählen nicht
  const [tool, setTool] = useState<Tool>("line");
  const [construction, setConstruction] = useState(false);
  const [sel, setSel] = useState<string[]>([]);
  const [pending, setPending] = useState<{ pts: P2[]; refs: (string | null)[] } | null>(null);
  const [chainFrom, setChainFrom] = useState<{ ref: string; p: P2 } | null>(null);
  const [cursor, setCursor] = useState<{ p: P2; snap: Snap | null } | null>(null);
  const [res, setRes] = useState<any>(null);
  const [solving, setSolving] = useState(false);
  const [errs, setErrs] = useState<ApiError[]>([]);
  const [refs, setRefs] = useState<any>(null);
  const [view, setView] = useState({ cx: 20, cy: 10, k: 6 });
  // Hintergrundbild (Zeichnung/Foto/Scan) zum Nachzeichnen: H bildet Bildpixel auf Skizzen-mm ab (C-09)
  const [bg, setBg] = useState<null | { src: string; w: number; h: number; H: Mat3; opacity: number; name: string }>(null);
  const [cal, setCal] = useState<null | { kind: "scale" | "persp"; pts: [number, number][] }>(null);
  const [calVals, setCalVals] = useState({ d: 50, w: 100, h: 50 });
  const bgFile = useRef<HTMLInputElement>(null);
  // Ansicht auf das Bild einpassen (unter der Kalibrierleiste)
  const fitBg = (b: { w: number; h: number; H: Mat3 }) => {
    const cs = [[0, 0], [b.w, 0], [b.w, b.h], [0, b.h]].map((c) => mat3apply(b.H, c as [number, number]));
    const xs = cs.map((c) => c[0]), ys = cs.map((c) => c[1]);
    const wm = Math.max(...xs) - Math.min(...xs), hm = Math.max(...ys) - Math.min(...ys);
    const k = Math.min(size.w / (wm * 1.2), (size.h - 90) / (hm * 1.2));
    setView({ cx: (Math.max(...xs) + Math.min(...xs)) / 2, cy: (Math.max(...ys) + Math.min(...ys)) / 2 + 35 / k, k });
  };
  const [size, setSize] = useState({ w: 800, h: 520 });
  const svgRef = useRef<SVGSVGElement | null>(null);
  const drag = useRef<null | { kind: "pan"; sx: number; sy: number; cx: number; cy: number } | { kind: "pt"; ref: string; moved: boolean }>(null);
  // Abschluss
  const [mode, setMode] = useState<"new" | "add" | "cut">(editF ? "add" : props.pick ? "add" : props.selectedPart ? "add" : "new");
  const [part, setPart] = useState<string>(props.edit?.part ?? props.pick?.part ?? props.selectedPart ?? parts[0]?.id ?? "");
  const [op, setOp] = useState<"extrude" | "revolve">(editF?.op?.includes("revolve") ? "revolve" : "extrude");
  const [distance, setDistance] = useState<any>(editF?.distance ?? 10);
  const [direction, setDirection] = useState<string>(editF?.direction ?? "normal");
  const [axis, setAxis] = useState<string>(editF?.axis ?? "");
  const [angle, setAngle] = useState<any>(editF?.angle ?? 360);
  const [label, setLabel] = useState("Skizzenteil");

  const bump = () => setVer((v) => v + 1);
  const idsInUse = () => new Set([...ents.map((e) => e.id), ...cons.map((c) => c.id), "origin", "x_axis", "y_axis"]);
  const freshId = (prefix: string, used: Set<string>) => { let i = 1; while (used.has(`${prefix}${i}`)) i++; const id = `${prefix}${i}`; used.add(id); return id; };

  // Größe der Zeichenfläche
  useEffect(() => {
    const el = svgRef.current?.parentElement;
    if (!el) return;
    const ro = new ResizeObserver(() => setSize({ w: el.clientWidth, h: el.clientHeight }));
    ro.observe(el);
    return () => ro.disconnect();
  }, []);

  // Körperkanten in der Ebene (Fangen, Orientierung). Schnappschuss: Projektion ist nicht assoziativ.
  const planePart = so ? (props.selectedPart ?? "") : mode === "new" && !editF ? "" : part;
  useEffect(() => {
    let alive = true;
    const b: any = { part: planePart, plane };
    if (editF) b.before = editF.id;
    api.post("/api/sketch/refs", b).then((r) => { if (alive) { setRefs(r); setErrs((e) => e.filter((x) => x.path !== "plane")); } },
      (e) => { if (alive) { setRefs(null); if (e instanceof ApiFailure) setErrs(e.errors.map((x) => ({ ...x, path: "plane" }))); } });
    return () => { alive = false; };
  }, [JSON.stringify(plane), planePart]);

  // Ansicht einmal passend setzen
  const fitted = useRef(false);
  useEffect(() => {
    if (fitted.current) return;
    const pts: P2[] = ents.flatMap((e) => pointRefs(e).map((r) => pointOf(ents, r)!)).filter(Boolean);
    if (refs?.extent) pts.push(refs.extent.min, refs.extent.max);
    if (!pts.length || size.w < 50) return;
    fitted.current = true;
    const xs = pts.map((p) => p[0]), ys = pts.map((p) => p[1]);
    const w = Math.max(...xs) - Math.min(...xs) || 20, h = Math.max(...ys) - Math.min(...ys) || 20;
    setView({ cx: (Math.max(...xs) + Math.min(...xs)) / 2, cy: (Math.max(...ys) + Math.min(...ys)) / 2, k: Math.min(size.w / (w * 1.4), size.h / (h * 1.4), 40) });
  }, [refs, size.w]);

  // Lösen nach jeder Benutzeränderung
  const solveSeq = useRef(0);
  useEffect(() => {
    const my = ++solveSeq.current;
    setSolving(ents.length > 0);
    if (!ents.length) { setRes(null); setErrs((e) => e.filter((x) => x.path === "plane")); return; }
    const t = window.setTimeout(() => {
      api.post("/api/sketch/solve", { sketch: { plane, entities: ents, constraints: cons } }).then((r: any) => {
        if (my !== solveSeq.current) return;
        setRes(r);
        setSolving(false);
        setErrs((e) => e.filter((x) => x.path === "plane"));
        if (r.status !== "widersprüchlich") {
          const by = new Map<string, any>(r.entities.map((e: any) => [e.id, e]));
          setEnts((cur) => cur.map((e) => { const s = by.get(e.id); return s ? { ...e, ...pickGeom(s) } : e; }));
        }
      }, (e) => { if (my === solveSeq.current) setSolving(false); if (my === solveSeq.current && e instanceof ApiFailure) { setRes(null); setErrs((x) => [...x.filter((y) => y.path === "plane"), ...e.errors]); } });
    }, 120);
    return () => window.clearTimeout(t);
  }, [ver]);

  // ---------------------------------------------------------------- Bildschirm <-> Skizze
  const toScreen = useCallback((p: P2): P2 => [size.w / 2 + (p[0] - view.cx) * view.k, size.h / 2 - (p[1] - view.cy) * view.k], [view, size]);
  const toSketch = (sx: number, sy: number): P2 => [view.cx + (sx - size.w / 2) / view.k, view.cy - (sy - size.h / 2) / view.k];
  // Prüfhilfe (wie window.__cad.viewer): Skizzenkoordinate -> Seitenkoordinate
  useEffect(() => {
    const w = window as any;
    if (!w.__cad) return;
    w.__cad.sketch = { screenOf: (p: P2) => { const r = svgRef.current!.getBoundingClientRect(); const q = toScreen(p); return { x: r.left + q[0], y: r.top + q[1] }; }, view,
      bgToMm: (px: [number, number]) => (bg ? mat3apply(bg.H, px) : null) };
    return () => { if (w.__cad) delete w.__cad.sketch; };
  }, [toScreen, view, bg]);
  const gridStep = useMemo(() => { for (const s of [0.1, 0.2, 0.5, 1, 2, 5, 10, 20, 50, 100, 200, 500]) if (s * view.k >= 12) return s; return 1000; }, [view.k]);

  const snapAt = (sx: number, sy: number, exclude: string[] = []): Snap => {
    const raw = toSketch(sx, sy);
    let best: Snap | null = null, bd = SNAP_PX;
    const consider = (p: P2, s: Omit<Snap, "p">) => {
      const q = toScreen(p);
      const d = Math.hypot(q[0] - sx, q[1] - sy);
      if (d < bd) { bd = d; best = { p, ...s }; }
    };
    consider([0, 0], { ref: "origin", kind: "ursprung" });
    for (const e of ents) {
      for (const r of pointRefs(e)) if (!exclude.includes(r)) consider(pointOf(ents, r)!, { ref: r, kind: "punkt" });
      if (e.type === "line" && !exclude.some((x) => x.startsWith(e.id + "."))) consider([(e.p1[0] + e.p2[0]) / 2, (e.p1[1] + e.p2[1]) / 2], { ref: null, kind: "mitte", line: e.id });
    }
    if (best) return best;
    bd = SNAP_PX;
    for (const p of refs?.points ?? []) consider(p, { ref: null, kind: "körper" });
    if (best) return best;
    const g = gridStep;
    return { p: [Math.round(raw[0] / g) * g, Math.round(raw[1] / g) * g], ref: null, kind: "raster" };
  };
  const hitTest = (sx: number, sy: number): string | null => {
    const p = toSketch(sx, sy);
    let best: string | null = null, bd = SNAP_PX;
    const o = toScreen([0, 0]);
    if (Math.hypot(o[0] - sx, o[1] - sy) < bd) { bd = Math.hypot(o[0] - sx, o[1] - sy); best = "origin"; }
    for (const e of ents) for (const r of pointRefs(e)) {
      const q = toScreen(pointOf(ents, r)!);
      const d = Math.hypot(q[0] - sx, q[1] - sy);
      if (d < bd) { bd = d; best = r; }
    }
    if (best) return best;
    bd = SNAP_PX / view.k;
    for (const e of ents) { const d = curveDist(e, p); if (d < bd) { bd = d; best = e.id; } }
    if (best) return best;
    if (Math.abs(p[1]) * view.k < 5) return "x_axis";
    if (Math.abs(p[0]) * view.k < 5) return "y_axis";
    return null;
  };

  // ---------------------------------------------------------------- Zeichnen
  /** Bedingungen für einen gefangenen Punkt: deckungsgleich mit Element/Ursprung, Mitte einer Linie. */
  const snapCons = (newRef: string, s: Snap | null, used: Set<string>): Con[] => {
    if (!s) return [];
    if (s.ref) return [{ id: freshId("k", used), type: "coincident", refs: [newRef, s.ref] }];
    if (s.kind === "mitte" && s.line) return [{ id: freshId("m", used), type: "midpoint", refs: [newRef, s.line] }];
    return [];
  };
  const autoAxis = (id: string, a: P2, b: P2, used: Set<string>): Con[] => {
    const ang = Math.abs(Math.atan2(b[1] - a[1], b[0] - a[0]) * 180 / Math.PI);
    if (Math.min(ang, 180 - ang) < 2) return [{ id: freshId("h", used), type: "horizontal", refs: [id] }];
    if (Math.abs(ang - 90) < 2) return [{ id: freshId("v", used), type: "vertical", refs: [id] }];
    return [];
  };
  const addGeometry = (newEnts: Ent[], newCons: Con[]) => {
    setEnts((e) => [...e, ...newEnts.map((x) => (construction ? { ...x, construction: true } : x))]);
    setCons((c) => [...c, ...newCons]);
    bump();
  };

  const click = (s: Snap) => {
    const used = idsInUse();
    const pts = [...(pending?.pts ?? []), s.p];
    const snaps = [...(pending?.refs ?? []), s.ref ?? (s.kind === "mitte" ? `@mid:${s.line}` : null)];
    const snapOf = (i: number): Snap | null => {
      const r = snaps[i];
      if (!r) return null;
      if (r.startsWith("@mid:")) return { p: pts[i], ref: null, kind: "mitte", line: r.slice(5) };
      return { p: pts[i], ref: r, kind: "punkt" };
    };
    if (tool === "point") {
      const id = freshId("p", used);
      addGeometry([{ id, type: "point", at: rp(s.p) }], snapCons(id, s, used));
      return;
    }
    if (tool === "line") {
      if (!pending) {
        if (chainFrom) { // Polylinie fortsetzen
          const id = freshId("l", used);
          if (Math.hypot(s.p[0] - chainFrom.p[0], s.p[1] - chainFrom.p[1]) < 1e-6) return;
          addGeometry([{ id, type: "line", p1: rp(chainFrom.p), p2: rp(s.p) }],
            [{ id: freshId("k", used), type: "coincident", refs: [`${id}.p1`, chainFrom.ref] }, ...autoAxis(id, chainFrom.p, s.p, used), ...snapCons(`${id}.p2`, s, used)]);
          setChainFrom(s.ref === chainFrom.ref ? null : { ref: `${id}.p2`, p: s.p });
          if (s.ref && s.ref !== `${id}.p2`) setChainFrom(null); // auf vorhandenen Punkt geschlossen
          return;
        }
        setPending({ pts, refs: snaps });
        return;
      }
      const id = freshId("l", used);
      if (Math.hypot(pts[1][0] - pts[0][0], pts[1][1] - pts[0][1]) < 1e-6) return;
      addGeometry([{ id, type: "line", p1: rp(pts[0]), p2: rp(pts[1]) }],
        [...snapCons(`${id}.p1`, snapOf(0), used), ...autoAxis(id, pts[0], pts[1], used), ...snapCons(`${id}.p2`, snapOf(1), used)]);
      setPending(null);
      setChainFrom(s.ref ? null : { ref: `${id}.p2`, p: pts[1] });
      return;
    }
    if (tool === "rect") {
      if (!pending) { setPending({ pts, refs: snaps }); return; }
      const [a, b] = pts;
      if (Math.abs(b[0] - a[0]) < 1e-6 || Math.abs(b[1] - a[1]) < 1e-6) return;
      const c: P2[] = [a, [b[0], a[1]], b, [a[0], b[1]]];
      const ids = [0, 1, 2, 3].map(() => freshId("l", used));
      const ne = ids.map((id, i) => ({ id, type: "line", p1: rp(c[i]), p2: rp(c[(i + 1) % 4]) }));
      const nc: Con[] = ids.map((id, i) => ({ id: freshId("k", used), type: "coincident", refs: [`${id}.p2`, `${ids[(i + 1) % 4]}.p1`] }));
      nc.push({ id: freshId("h", used), type: "horizontal", refs: [ids[0]] }, { id: freshId("h", used), type: "horizontal", refs: [ids[2]] },
        { id: freshId("v", used), type: "vertical", refs: [ids[1]] }, { id: freshId("v", used), type: "vertical", refs: [ids[3]] });
      nc.push(...snapCons(`${ids[0]}.p1`, snapOf(0), used), ...snapCons(`${ids[1]}.p2`, snapOf(1), used));
      addGeometry(ne, nc);
      setPending(null);
      return;
    }
    if (tool === "circle") {
      if (!pending) { setPending({ pts, refs: snaps }); return; }
      const r = Math.hypot(pts[1][0] - pts[0][0], pts[1][1] - pts[0][1]);
      if (r < 1e-6) return;
      const id = freshId("c", used);
      addGeometry([{ id, type: "circle", center: rp(pts[0]), r: round(r, 4) }], snapCons(`${id}.center`, snapOf(0), used));
      setPending(null);
      return;
    }
    if (tool === "arc") {
      if (pts.length < 3) { setPending({ pts, refs: snaps }); return; }
      const [c, st, en] = pts;
      const r = Math.hypot(st[0] - c[0], st[1] - c[1]);
      if (r < 1e-6) { setPending(null); return; }
      const a = Math.atan2(en[1] - c[1], en[0] - c[0]);
      const end: P2 = [c[0] + r * Math.cos(a), c[1] + r * Math.sin(a)]; // Endpunkt auf den Radius ziehen
      const id = freshId("b", used);
      addGeometry([{ id, type: "arc", center: rp(c), start: rp(st), end: rp(end) }],
        [...snapCons(`${id}.center`, snapOf(0), used), ...snapCons(`${id}.start`, snapOf(1), used), ...snapCons(`${id}.end`, snapOf(2), used)]);
      setPending(null);
    }
  };

  // ---------------------------------------------------------------- Maus
  const local = (e: RMouseEvent | RWheelEvent): [number, number] => {
    const r = svgRef.current!.getBoundingClientRect();
    return [e.clientX - r.left, e.clientY - r.top];
  };
  const onDown = (e: RMouseEvent) => {
    const [sx, sy] = local(e);
    if (cal && bg && e.button === 0) {
      const need = cal.kind === "scale" ? 2 : 4;
      if (cal.pts.length < need) setCal({ ...cal, pts: [...cal.pts, mat3apply(mat3inv(bg.H), toSketch(sx, sy))] });
      return;
    }
    if (e.button === 1 || (e.button === 0 && e.altKey)) {
      e.preventDefault();
      drag.current = { kind: "pan", sx, sy, cx: view.cx, cy: view.cy };
      return;
    }
    if (e.button === 2) { setPending(null); setChainFrom(null); return; }
    if (e.button !== 0) return;
    if (tool === "select") {
      const h = hitTest(sx, sy);
      if (!h) { setSel([]); return; }
      if (h.includes(".") || ents.find((x) => x.id === h)?.type === "point") drag.current = { kind: "pt", ref: h, moved: false };
      // Mehrfachauswahl ohne Umschalttaste: Bedingungen brauchen meist zwei Elemente
      setSel((s) => s.includes(h) ? s.filter((x) => x !== h) : [...s, h]);
      return;
    }
    click(snapAt(sx, sy));
  };
  const onMove = (e: RMouseEvent) => {
    const [sx, sy] = local(e);
    const d = drag.current;
    if (d?.kind === "pan") { setView((v) => ({ ...v, cx: d.cx - (sx - d.sx) / v.k, cy: d.cy + (sy - d.sy) / v.k })); return; }
    if (d?.kind === "pt") {
      const p = toSketch(sx, sy);
      d.moved = true;
      setEnts((cur) => movePoint(cur, d.ref, p));
      return;
    }
    const s = tool === "select" ? null : snapAt(sx, sy);
    setCursor({ p: s ? s.p : toSketch(sx, sy), snap: s });
  };
  const onUp = () => {
    const d = drag.current;
    drag.current = null;
    if (d?.kind === "pt" && d.moved) { setSel((s) => s.filter((x) => x !== d.ref)); bump(); }
  };
  const onWheel = (e: RWheelEvent) => {
    const [sx, sy] = local(e);
    const p = toSketch(sx, sy);
    const f = Math.exp(-e.deltaY * 0.0015);
    setView((v) => {
      const k = Math.min(400, Math.max(0.05, v.k * f));
      return { k, cx: p[0] - (sx - size.w / 2) / k, cy: p[1] + (sy - size.h / 2) / k };
    });
  };

  // ---------------------------------------------------------------- Bedingungen
  const addConstraint = (type: string) => {
    const refsOrdered = matchRefs(ents, type, sel);
    if (!refsOrdered) return;
    const used = idsInUse();
    const c: Con = { id: freshId(DIM_CONS.includes(type) ? "d" : "g", used), type, refs: refsOrdered };
    if (DIM_CONS.includes(type)) {
      const v = measure(ents, type, refsOrdered);
      c.value = type === "angle" ? round(v, 3) : Math.max(round(v, 3), 0.001);
    }
    if (type === "fix") c.at = rp(pointOf(ents, refsOrdered[0])!);
    setCons((x) => [...x, c]);
    setSel([]);
    bump();
  };
  const removeSelected = () => {
    const entIds = new Set(sel.filter((r) => !r.includes(".") && ents.some((e) => e.id === r)));
    if (!entIds.size) return;
    setEnts((e) => e.filter((x) => !entIds.has(x.id)));
    setCons((c) => c.filter((x) => !x.refs.some((r) => entIds.has(r.split(".")[0]))));
    if (entIds.has(axis)) setAxis("");
    setSel([]);
    bump();
  };
  const toggleConstruction = () => {
    const ids = new Set(sel.map((r) => r.split(".")[0]));
    setEnts((e) => e.map((x) => ids.has(x.id) ? { ...x, construction: !x.construction || undefined } : x));
    bump();
  };

  useEffect(() => {
    const h = (e: KeyboardEvent) => {
      if ((e.target as HTMLElement)?.tagName === "INPUT" || (e.target as HTMLElement)?.tagName === "SELECT") return;
      if (e.key === "Escape") { e.stopPropagation(); if (pending || chainFrom) { setPending(null); setChainFrom(null); } else if (sel.length) setSel([]); else if (tool !== "select") setTool("select"); }
      else if (e.key === "Delete" || e.key === "Backspace") removeSelected();
      else if (e.key === "l") setTool("line"); else if (e.key === "r") setTool("rect"); else if (e.key === "k") setTool("circle");
      else if (e.key === "b") setTool("arc"); else if (e.key === "a") setTool("select");
    };
    window.addEventListener("keydown", h, true);
    return () => window.removeEventListener("keydown", h, true);
  });

  // ---------------------------------------------------------------- Übernehmen
  const lines = ents.filter((e) => e.type === "line");
  const sketchData = () => ({ plane, entities: ents.map(cleanEnt), constraints: cons });
  const blocked = solving || !res || res.status === "widersprüchlich" || !res.profiles?.length || (op === "revolve" && !axis) || (mode !== "new" && !part) || (mode === "new" && !editF && !!(plane.face || plane.tilted));
  const finish = async () => {
    const sk = sketchData();
    const prefix = mode === "new" && !editF ? "" : mode === "add" ? "add_" : mode === "cut" ? "cut_" : "";
    const fop = editF ? (editF.op.replace(/extrude|revolve/, op)) : `${prefix}${op}`;
    const body: any = op === "extrude" ? { distance, direction } : { axis, angle };
    if (editF) {
      const set: any = { sketch: sk, ...body };
      if (await props.commit([{ op: "update_feature", part: props.edit!.part, id: editF.id, set }], `Skizze ${editF.id} geändert`)) props.onClose();
      return;
    }
    const fidBase = op === "extrude" ? "extrusion" : "rotation";
    if (mode === "new") {
      const pid = newId("skizzenteil", parts.map((p: any) => p.id));
      const cmd = { op: "add_part", part: { id: pid, label, features: [{ id: "body", op: fop, sketch: sk, ...body }] } };
      if (await props.commit([cmd], `${op === "extrude" ? "Extrusion" : "Rotation"} aus Skizze als neues Teil`)) props.onClose();
    } else {
      const fids = parts.find((p: any) => p.id === part)?.features.map((f: any) => f.id) ?? [];
      const cmd = { op: "add_feature", part, feature: { id: newId(fidBase, fids), op: fop, sketch: sk, ...body } };
      if (await props.commit([cmd], `${op === "extrude" ? "Extrusion" : "Rotation"} aus Skizze ${mode === "add" ? "vereinigt mit" : "abgezogen von"} ${part}`)) props.onClose();
    }
  };

  // ---------------------------------------------------------------- Darstellung
  const free = new Set<string>(res?.free ?? []);
  const conflictIds = new Set<string>(res?.status === "widersprüchlich" ? res.conflicting : []);
  const redundant = new Set<string>(res?.redundant ?? []);
  const conflictEnts = new Set(cons.filter((c) => conflictIds.has(c.id)).flatMap((c) => c.refs.map((r) => r.split(".")[0])));
  const colorOf = (e: Ent) => sel.includes(e.id) ? "var(--accent)" : conflictEnts.has(e.id) ? "var(--bad)" : free.has(e.id) ? "var(--info)" : "var(--text)";
  const path = (e: Ent): string => {
    const S = toScreen;
    if (e.type === "line") { const a = S(e.p1), b = S(e.p2); return `M${a[0]},${a[1]}L${b[0]},${b[1]}`; }
    if (e.type === "circle") { const c = S(e.center), r = e.r * view.k; return `M${c[0] - r},${c[1]}a${r},${r} 0 1,0 ${2 * r},0a${r},${r} 0 1,0 ${-2 * r},0`; }
    if (e.type === "arc") {
      const [a0, a1, r] = arcAngles(e);
      const s = S(e.start), t = S(e.end), large = a1 - a0 > Math.PI ? 1 : 0;
      return `M${s[0]},${s[1]}A${r * view.k},${r * view.k} 0 ${large},0 ${t[0]},${t[1]}`;
    }
    return "";
  };
  const polyPath = (poly: P2[]) => poly.map((p, i) => { const q = toScreen(p); return `${i ? "L" : "M"}${q[0]},${q[1]}`; }).join("") + "Z";
  const grid = useMemo(() => {
    const out: ReactElement[] = [];
    const [x0, y1] = toSketch(0, 0), [x1, y0] = toSketch(size.w, size.h);
    const g = gridStep;
    for (let x = Math.ceil(x0 / g) * g, i = 0; x <= x1 && i < 400; x += g, i++) { const s = toScreen([x, 0])[0]; out.push(<line key={`x${i}`} x1={s} x2={s} y1={0} y2={size.h} className={Math.abs(Math.round(x / g / 5) * 5 - x / g) < 1e-6 ? "g2" : "g1"} />); }
    for (let y = Math.ceil(y0 / g) * g, i = 0; y <= y1 && i < 400; y += g, i++) { const s = toScreen([0, y])[1]; out.push(<line key={`y${i}`} y1={s} y2={s} x1={0} x2={size.w} className={Math.abs(Math.round(y / g / 5) * 5 - y / g) < 1e-6 ? "g2" : "g1"} />); }
    return out;
  }, [view, size, gridStep]);
  const o = toScreen([0, 0]);
  const preview = (() => {
    if (!cursor || tool === "select") return null;
    const c = cursor.p;
    const st = pending?.pts ?? [];
    const S = toScreen;
    if (tool === "line" && (st.length || chainFrom)) { const a = S(st[0] ?? chainFrom!.p), b = S(c); return <path d={`M${a[0]},${a[1]}L${b[0]},${b[1]}`} />; }
    if (tool === "rect" && st.length) { const a = S(st[0]), b = S(c); return <path d={`M${a[0]},${a[1]}H${b[0]}V${b[1]}H${a[0]}Z`} />; }
    if (tool === "circle" && st.length) { const a = S(st[0]), r = Math.hypot(c[0] - st[0][0], c[1] - st[0][1]) * view.k; return <circle cx={a[0]} cy={a[1]} r={r} />; }
    if (tool === "arc" && st.length) { const a = S(st[0]), b = S(st.length > 1 ? st[1] : c); return <path d={`M${a[0]},${a[1]}L${b[0]},${b[1]}`} />; }
    return null;
  })();
  const toolHint: Record<Tool, string> = {
    project: "Violett markierte Körperkante anklicken: sie wird assoziativ in die Ebene projiziert (folgt späteren Änderungen, unbeweglich).",
    select: "Klick wählt Punkte, Kurven, Ursprung oder Achsen (mehrfach). Punkte ziehen. Entf löscht gewählte Elemente.",
    line: chainFrom ? "Nächsten Punkt setzen. Rechtsklick oder Esc beendet die Linienkette." : "Startpunkt und Endpunkt klicken. Fast waagerecht/senkrecht wird automatisch gerade gestellt.",
    rect: "Zwei gegenüberliegende Ecken klicken.", circle: "Mittelpunkt, dann Punkt auf dem Umfang klicken.",
    arc: "Mittelpunkt, Startpunkt und Endpunkt klicken (gegen den Uhrzeigersinn).", point: "Punkt setzen.",
  };
  const status = res?.status as string | undefined;
  const dims = cons.filter((c) => c.value !== undefined && c.value !== null);
  const geoms = cons.filter((c) => c.value === undefined || c.value === null);
  const canRevolve = lines.length > 0;

  return (
    <div className="modal-bg sketch-bg" data-testid="sketch-editor" role="dialog" aria-label="Skizze">
      <div className="sketch">
        <div className="sketch-top">
          <b>{so ? `Skizze · ${so.title}` : editF ? `Skizze bearbeiten · ${editF.label ?? editF.id}` : "Neue Skizze"}</b>
          <span className="sketch-tools">
            {([["select", "Auswahl", "A"], ["line", "Linie", "L"], ["rect", "Rechteck", "R"], ["circle", "Kreis", "K"], ["arc", "Bogen", "B"], ["point", "Punkt", ""], ["project", "Kante projizieren", ""]] as const).map(([t, l, k]) => (
              <button key={t} data-testid={`sk-tool-${t}`} className={tool === t ? "on" : ""} title={k ? `Taste ${k}` : undefined} onClick={() => { setTool(t); setPending(null); setChainFrom(null); }}>{l}</button>
            ))}
            <label className="chk"><input type="checkbox" data-testid="sk-construction" checked={construction} onChange={(e) => setConstruction(e.target.checked)} /> Hilfsgeometrie</label>
          </span>
          <input ref={bgFile} type="file" accept="image/png,image/jpeg,image/webp" style={{ display: "none" }} data-testid="sk-bg-file" onChange={(e) => {
            const f = e.target.files?.[0];
            if (!f) return;
            if (f.size > 30 * 1024 * 1024) { setErrs([{ code: "TOO_LARGE", path: "", message: "Bild größer als 30 MB" }]); return; }
            const rd = new FileReader();
            rd.onload = () => { const im = new Image(); im.onload = () => {
              const s0 = 100 / Math.max(im.width, im.height); // zunächst 100 mm breit, danach kalibrieren
              setBg({ src: String(rd.result), w: im.width, h: im.height, H: [s0, 0, 0, 0, -s0, im.height * s0, 0, 0, 1], opacity: 0.5, name: f.name });
              fitBg({ w: im.width, h: im.height, H: [s0, 0, 0, 0, -s0, im.height * s0, 0, 0, 1] });
            }; im.src = String(rd.result); };
            rd.readAsDataURL(f);
            e.target.value = "";
          }} />
          <button className="mini" data-testid="sk-bg-load" onClick={() => bgFile.current?.click()} title="Zeichnung, Foto oder Scan hinterlegen (nur lokal, wird nicht gespeichert)">Bild…</button>
          {bg && <>
            <button className="mini" data-testid="sk-bg-scale" onClick={() => { setCal({ kind: "scale", pts: [] }); fitBg(bg); }}>Maßstab</button>
            <button className="mini" data-testid="sk-bg-persp" onClick={() => { setCal({ kind: "persp", pts: [] }); fitBg(bg); }}>Perspektive</button>
            <input type="range" min={0.1} max={1} step={0.05} value={bg.opacity} onChange={(e) => setBg({ ...bg, opacity: Number(e.target.value) })} title="Deckkraft" style={{ width: 60 }} />
            <button className="mini" onClick={() => { setBg(null); setCal(null); }} aria-label="Bild entfernen">✕</button>
          </>}
          <span className="grow" />
          <span className="sketch-plane">
            Ebene{" "}
            {plane.tilted ? <span className="chip" data-testid="sk-plane-face" title="Folgt der geneigten Fläche, wenn sich der Körper ändert">Schräge Fläche ({plane.tilted.normal.map((x: number) => fmt(x, 3)).join(" / ")})<button className="mini" data-testid="sk-plane-base" onClick={() => setPlane({ base: "XY", offset: 0 })} title="Grundebene verwenden">×</button></span>
              : plane.face ? <span className="chip" data-testid="sk-plane-face" title="Folgt der Fläche, wenn sich der Körper ändert">Fläche {plane.face.normal} bei {plane.face.at === "max" ? "Maximum" : plane.face.at === "min" ? "Minimum" : fmt(plane.face.at)}<button className="mini" data-testid="sk-plane-base" onClick={() => setPlane({ base: plane.base, offset: 0 })} title="Grundebene verwenden">×</button></span>
              : <>
                <select data-testid="sk-plane" value={plane.base} onChange={(e) => setPlane({ ...plane, base: e.target.value })}><option value="XY">XY (oben)</option><option value="XZ">XZ (vorne)</option><option value="YZ">YZ (seitlich)</option></select>
                <span title={`Versatz entlang ${{ XY: "Z", XZ: "Y", YZ: "X" }[plane.base as "XY"]}`}><NumField value={plane.offset ?? 0} width={56} unit="mm" onCommit={(v) => setPlane({ ...plane, offset: v })} testid="sk-offset" /></span>
              </>}
          </span>
          <button className="mini" onClick={props.onClose} aria-label="Schließen">✕</button>
        </div>
        <div className="sketch-main">
          <div className="sketch-canvas" onContextMenu={(e) => e.preventDefault()}>
            {bg && <img src={bg.src} alt="" className="sk-bg" data-testid="sk-bg" style={{ opacity: bg.opacity,
              transform: cssMatrix3d(mat3mul([view.k, 0, size.w / 2 - view.cx * view.k, 0, -view.k, size.h / 2 + view.cy * view.k, 0, 0, 1], bg.H)) }} />}
            {cal && bg && <div className="sk-calbar" data-testid="sk-calbar">
              {cal.kind === "scale" ? <>Maßstab: zwei Punkte mit bekanntem Abstand anklicken ({cal.pts.length}/2).
                {cal.pts.length === 2 && <> Abstand <NumField value={calVals.d} width={64} unit="mm" min={0.001} onCommit={(v) => setCalVals({ ...calVals, d: v })} testid="sk-cal-d" /></>}</>
                : <>Perspektive: vier Ecken eines bekannten Rechtecks anklicken, Reihenfolge links unten, rechts unten, rechts oben, links oben ({cal.pts.length}/4).
                {cal.pts.length === 4 && <> Breite <NumField value={calVals.w} width={64} unit="mm" min={0.001} onCommit={(v) => setCalVals({ ...calVals, w: v })} testid="sk-cal-w" /> Höhe <NumField value={calVals.h} width={64} unit="mm" min={0.001} onCommit={(v) => setCalVals({ ...calVals, h: v })} testid="sk-cal-h" /></>}</>}
              <button className="primary mini" data-testid="sk-cal-apply" disabled={cal.pts.length < (cal.kind === "scale" ? 2 : 4)} onClick={() => {
                const H = bg.H;
                if (cal.kind === "scale") {
                  const a = mat3apply(H, cal.pts[0]), b = mat3apply(H, cal.pts[1]);
                  const dm = Math.hypot(b[0] - a[0], b[1] - a[1]);
                  if (dm < 1e-9) return;
                  const f = calVals.d / dm;
                  setBg({ ...bg, H: mat3mul([f, 0, a[0] * (1 - f), 0, f, a[1] * (1 - f), 0, 0, 1], H) });
                } else {
                  const o = mat3apply(H, cal.pts[0]);
                  try { setBg({ ...bg, H: homography(cal.pts, [[o[0], o[1]], [o[0] + calVals.w, o[1]], [o[0] + calVals.w, o[1] + calVals.h], [o[0], o[1] + calVals.h]]) }); }
                  catch { return; }
                }
                setCal(null);
              }}>Übernehmen</button>
              <button className="mini" onClick={() => setCal(null)}>Abbrechen</button>
            </div>}
            {cal && bg && cal.pts.map((p, i) => { const q = toScreen(mat3apply(bg.H, p)); return <span key={i} className="sk-calpt" style={{ left: q[0] - 5, top: q[1] - 5 }}>{i + 1}</span>; })}
            <svg ref={svgRef} width={size.w} height={size.h} data-testid="sk-canvas"
              onMouseDown={onDown} onMouseMove={onMove} onMouseUp={onUp} onMouseLeave={() => { setCursor(null); onUp(); }} onWheel={onWheel}>
              <g className="sk-grid">{grid}</g>
              <line className="sk-axis x" x1={0} x2={size.w} y1={o[1]} y2={o[1]} stroke={sel.includes("x_axis") ? "var(--accent)" : undefined} />
              <line className="sk-axis y" y1={0} y2={size.h} x1={o[0]} x2={o[0]} stroke={sel.includes("y_axis") ? "var(--accent)" : undefined} />
              <g className="sk-body">{(refs?.edges ?? []).map((ed: any, i: number) => <polyline key={i} points={ed.points.map((p: P2) => toScreen(p).join(",")).join(" ")} />)}</g>
              {tool === "project" && <g className="sk-proj" data-testid="sk-projectable">{(refs?.projectable ?? []).map((pe: any, i: number) => {
                const add = (ev: any) => {
                  ev.stopPropagation();
                  const id = freshId("pk", idsInUse());
                  const g = pe.type === "line" ? { id, type: "line", p1: rp(pe.p1), p2: rp(pe.p2) } : { id, type: "circle", center: rp(pe.center), r: round(pe.r, 6) };
                  addGeometry([{ ...g, fixed: true, ...(construction ? { construction: true } : {}), source: { near: pe.near } }], []);
                };
                if (pe.type === "line") { const a = toScreen(pe.p1), b = toScreen(pe.p2); return <line key={i} data-testid={`sk-proj-${i}`} x1={a[0]} y1={a[1]} x2={b[0]} y2={b[1]} className={pe.in_plane ? "in" : ""} onPointerDown={add}><title>Kante projizieren (assoziativ)</title></line>; }
                const c = toScreen(pe.center);
                return <circle key={i} data-testid={`sk-proj-${i}`} cx={c[0]} cy={c[1]} r={pe.r * view.k} className={pe.in_plane ? "in" : ""} onPointerDown={add}><title>Kreiskante projizieren (assoziativ)</title></circle>;
              })}</g>}
              <g className="sk-profile">{(res?.profiles ?? []).map((pr: any, i: number) => <path key={i} fillRule="evenodd" d={polyPath(pr.polygon) + pr.holes.map(polyPath).join("")} />)}</g>
              {ents.map((e) => e.type === "point" ? null : (
                <path key={e.id} d={path(e)} className={"sk-ent" + (e.construction ? " cons" : "")} stroke={colorOf(e)} data-testid={`sk-ent-${e.id}`} />
              ))}
              {ents.flatMap((e) => pointRefs(e).map((r) => {
                const q = toScreen(pointOf(ents, r)!);
                const on = sel.includes(r);
                return <circle key={r} cx={q[0]} cy={q[1]} r={on ? 4.5 : 3} className="sk-pt" fill={on ? "var(--accent)" : conflictEnts.has(e.id) ? "var(--bad)" : free.has(e.id) ? "var(--info)" : "var(--text)"} />;
              }))}
              <circle cx={o[0]} cy={o[1]} r={sel.includes("origin") ? 5 : 3.5} className="sk-origin" />
              {dims.map((c) => { const at = dimAnchor(ents, c); if (!at) return null; const q = toScreen(at);
                return <text key={c.id} x={q[0] + 6} y={q[1] - 6} className={"sk-dim" + (conflictIds.has(c.id) ? " bad" : redundant.has(c.id) ? " warn" : "")}>{c.type === "angle" ? `${fmt(res?.values?.[c.id] ?? c.value)}°` : `${c.type === "diameter" ? "⌀" : c.type === "radius" ? "R" : ""}${fmt(res?.values?.[c.id] ?? c.value)}`}</text>; })}
              <g className="sk-preview">{preview}</g>
              {cursor?.snap && cursor.snap.kind !== "raster" && (() => { const q = toScreen(cursor.snap!.p); return <g className="sk-snap"><rect x={q[0] - 5} y={q[1] - 5} width={10} height={10} /><text x={q[0] + 8} y={q[1] + 14}>{cursor.snap!.kind}</text></g>; })()}
            </svg>
            <div className="sketch-hint">{toolHint[tool]} · Mitte/Alt ziehen: verschieben · Rad: Zoom{cursor ? ` · ${fmt(cursor.p[0])}, ${fmt(cursor.p[1])} mm` : ""}</div>
          </div>
          <div className="sketch-side">
            <div className={"sk-status " + (status ? STATUS_CLASS[status] : "") + (solving ? " solving" : "")} data-testid="sk-status" data-busy={solving ? "1" : "0"}>
              {!ents.length ? "Noch keine Geometrie" : !res ? "Wird gelöst…" : <>
                <b data-testid="sk-status-text">{status === "bestimmt" ? "Vollständig bestimmt" : status === "unterbestimmt" ? `Unterbestimmt · ${res.dof} Freiheitsgrade` : status === "überbestimmt" ? "Überbestimmt (redundant)" : "Widersprüchlich"}</b>
                <div className="small" data-testid="sk-dof">Freiheitsgrade {res.dof} · Restfehler {res.residual < 1e-6 ? "< 0,000001" : fmt(res.residual, 6)}</div>
                {status === "unterbestimmt" && <div className="small">Frei: {res.free.join(", ")}</div>}
                {res.redundant?.length > 0 && <div className="small" data-testid="sk-redundant">Redundant: {res.redundant.map((id: string) => <button key={id} className="linkbtn" onClick={() => { setCons((c) => c.filter((x) => x.id !== id)); bump(); }} title="Entfernen">{labelOf(cons, id)} ✕</button>)}</div>}
                {status === "widersprüchlich" && <div className="small" data-testid="sk-conflict">Beteiligt: {res.conflicting.map((id: string) => <button key={id} className="linkbtn" onClick={() => { setCons((c) => c.filter((x) => x.id !== id)); bump(); }} title="Diese Bedingung entfernen">{labelOf(cons, id)} ✕</button>)}</div>}
                {res.profile_error && so?.purpose !== "path" && <div className="small" data-testid="sk-profile-error">Profil: {res.profile_error.message}</div>}
                {res.profiles?.length > 0 && <div className="small" data-testid="sk-profiles">{res.profiles.length} Profil{res.profiles.length > 1 ? "e" : ""} · Fläche {fmt(res.profiles.reduce((a: number, p: any) => a + p.area, 0))} mm²</div>}
              </>}
            </div>
            {errs.length > 0 && <div className="errbox" data-testid="sk-errors">{errs.map((e, i) => <div key={i}><b>{e.code}</b> {e.message}{e.hint && <div className="small">{e.hint}</div>}</div>)}</div>}
            <div className="panel-h">Auswahl {sel.length ? <span className="muted">({sel.join(", ")})</span> : <span className="muted">leer</span>}</div>
            <div className="sk-conbtns">
              {GEOM_CONS.map((t) => <button key={t} data-testid={`sk-con-${t}`} disabled={!matchRefs(ents, t, sel)} onClick={() => addConstraint(t)}>{SK_LABEL[t]}</button>)}
            </div>
            <div className="sk-conbtns dim">
              {DIM_CONS.map((t) => <button key={t} data-testid={`sk-dim-${t}`} disabled={!matchRefs(ents, t, sel)} onClick={() => addConstraint(t)}>{SK_LABEL[t]}</button>)}
            </div>
            <div className="sk-conbtns">
              <button disabled={!sel.some((r) => ents.some((e) => e.id === r.split(".")[0]))} onClick={toggleConstruction} data-testid="sk-toggle-construction">Hilfsgeometrie ein/aus</button>
              <button disabled={!sel.some((r) => !r.includes(".") && ents.some((e) => e.id === r))} onClick={removeSelected} data-testid="sk-delete">Löschen</button>
            </div>
            {dims.length > 0 && <><div className="panel-h">Maße</div>
              {dims.map((c) => (
                <Row key={c.id} label={`${SK_LABEL[c.type]} ${c.refs.join("–")}`}>
                  <span className={"sk-dimrow" + (conflictIds.has(c.id) ? " bad" : "")}>
                    <ExprField value={c.value} resolved={res?.values?.[c.id]} params={params} testid={`sk-val-${c.id}`}
                      onChange={(v) => { setCons((x) => x.map((y) => y.id === c.id ? { ...y, value: v } : y)); bump(); }} />
                    <button className="mini" title="Maß entfernen" onClick={() => { setCons((x) => x.filter((y) => y.id !== c.id)); bump(); }}>✕</button>
                  </span>
                </Row>
              ))}</>}
            {geoms.length > 0 && <><div className="panel-h">Bedingungen</div>
              <div className="sk-conlist">{geoms.map((c) => (
                <span key={c.id} className={"chip" + (conflictIds.has(c.id) ? " bad" : redundant.has(c.id) ? " warn" : "")} title={c.refs.join(", ")}>
                  {SK_LABEL[c.type]} <small>{c.refs.join("·")}</small>
                  <button className="mini" onClick={() => { setCons((x) => x.filter((y) => y.id !== c.id)); bump(); }} aria-label="Bedingung entfernen">✕</button>
                </span>))}</div></>}
            {so ? <div className="sk-finish">
              <button onClick={props.onClose}>Abbrechen</button>
              <button className="primary" data-testid="sk-take" disabled={solving || !res || res.status === "widersprüchlich" || (so.purpose === "profile" && !res.profiles?.length)}
                onClick={() => so.onDone(sketchData())}>Skizze übernehmen</button>
            </div> : <>
            <div className="panel-h">Körper aus Skizze</div>
            {!editF && <Row label="Ergebnis">
              <select data-testid="sk-mode" value={mode} onChange={(e) => setMode(e.target.value as any)}>
                <option value="new">Neues Teil</option>
                <option value="add" disabled={!parts.length}>Vereinigen mit Teil</option>
                <option value="cut" disabled={!parts.length}>Abziehen von Teil</option>
              </select>
            </Row>}
            {!editF && mode !== "new" && <Row label="Teil"><select data-testid="sk-part" value={part} onChange={(e) => setPart(e.target.value)}>{parts.map((p: any) => <option key={p.id} value={p.id}>{p.label} ({p.id})</option>)}</select></Row>}
            {!editF && mode === "new" && (plane.face || plane.tilted) && <div className="warnbox" data-testid="sk-face-new">Ein neues Teil hat noch keine Fläche: Grundebene wählen (× an der Fläche) oder mit einem Teil vereinigen.</div>}
            {!editF && mode === "new" && <Row label="Bezeichnung"><input value={label} onChange={(e) => setLabel(e.target.value)} data-testid="sk-label" /></Row>}
            <Row label="Art">
              <select data-testid="sk-op" value={op} disabled={!!editF} onChange={(e) => setOp(e.target.value as any)}>
                <option value="extrude">Extrusion</option><option value="revolve" disabled={!canRevolve}>Rotation um Linie</option>
              </select>
            </Row>
            {op === "extrude" ? <>
              <Row label="Länge"><ExprField value={distance} resolved={typeof distance === "number" ? distance : undefined} params={params} testid="sk-distance" onChange={setDistance} /></Row>
              <Row label="Richtung"><select data-testid="sk-direction" value={direction} onChange={(e) => setDirection(e.target.value)}>
                <option value="normal">{plane.face || plane.tilted ? "Aus der Fläche heraus" : "Entlang der Normalen"}</option><option value="reverse">{plane.face || plane.tilted ? "In den Körper hinein" : "Gegen die Normale"}</option><option value="symmetric">Symmetrisch (Gesamtlänge)</option>
              </select></Row>
            </> : <>
              <Row label="Achse"><select data-testid="sk-axis" value={axis} onChange={(e) => setAxis(e.target.value)}><option value="">– Linie wählen –</option>{lines.map((l) => <option key={l.id} value={l.id}>{l.id}{l.construction ? " (Hilfslinie)" : ""}</option>)}</select></Row>
              <Row label="Winkel"><ExprField value={angle} resolved={typeof angle === "number" ? angle : undefined} params={params} testid="sk-angle" onChange={setAngle} /></Row>
              {axis && !lines.find((l) => l.id === axis)?.construction && <div className="small muted" style={{ padding: "0 8px" }}>Tipp: Die Achse als Hilfsgeometrie markieren, wenn sie nicht zum Profil gehört.</div>}
            </>}
            <div className="sk-finish">
              <button onClick={props.onClose}>Abbrechen</button>
              <button className="primary" data-testid="sk-finish" disabled={blocked} onClick={finish}
                title={blocked ? (status === "widersprüchlich" ? "Skizze ist widersprüchlich" : !res?.profiles?.length ? "Kein geschlossenes Profil" : op === "revolve" && !axis ? "Drehachse wählen" : mode === "new" && (plane.face || plane.tilted) ? "Ein neues Teil braucht eine Grundebene (XY, XZ, YZ)" : "") : ""}>
                {editF ? "Änderung übernehmen" : "Körper erzeugen"}</button>
            </div>
            </>}
          </div>
        </div>
      </div>
    </div>
  );
}

function pickGeom(s: any): any {
  const out: any = {};
  for (const k of ["at", "p1", "p2", "center", "start", "end", "r"]) if (s[k] !== undefined) out[k] = s[k];
  return out;
}
function cleanEnt(e: Ent): Ent {
  const out: any = { ...e };
  for (const k of ["at", "p1", "p2", "center", "start", "end"]) if (out[k]) out[k] = rp(out[k]);
  if (out.r !== undefined) out.r = round(out.r, 6);
  if (!out.construction) delete out.construction;
  if (!out.fixed) delete out.fixed;
  return out;
}
function movePoint(ents: Ent[], ref: string, p: P2): Ent[] {
  const [id, sub] = ref.split(".");
  return ents.map((e) => {
    if (e.id !== id) return e;
    if (!sub) return { ...e, at: p };
    if (e.type === "circle" && sub === "center") return { ...e, center: p };
    return { ...e, [sub]: p };
  });
}
function dimAnchor(ents: Ent[], c: Con): P2 | null {
  const pts = c.refs.map((r) => {
    const p = pointOf(ents, r);
    if (p) return p;
    const l = lineOf(ents, r);
    if (l) return [(l[0][0] + l[1][0]) / 2, (l[0][1] + l[1][1]) / 2] as P2;
    const e = ents.find((x) => x.id === r);
    if (e?.type === "circle") return [e.center[0] + e.r * 0.707, e.center[1] + e.r * 0.707] as P2;
    if (e?.type === "arc") { const [a0, a1, rr] = arcAngles(e); const m = (a0 + a1) / 2; return [e.center[0] + rr * Math.cos(m), e.center[1] + rr * Math.sin(m)] as P2; }
    return null;
  }).filter(Boolean) as P2[];
  if (!pts.length) return null;
  return [pts.reduce((a, p) => a + p[0], 0) / pts.length, pts.reduce((a, p) => a + p[1], 0) / pts.length];
}
function labelOf(cons: Con[], id: string): string {
  const c = cons.find((x) => x.id === id);
  return c ? `${SK_LABEL[c.type]} ${id}` : id;
}
