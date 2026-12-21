// Hilfsfunktionen: Zahleneingabe mit Komma oder Punkt, Ausdrucksanzeige, Abhängigkeiten.
export type Expr = number | { ref: string } | { add: [Expr, Expr] } | { sub: [Expr, Expr] } | { mul: [Expr, Expr] } | { div: [Expr, Expr] };

// Einheiten bei der Eingabe: intern immer mm bzw. Grad
const LEN: Record<string, number> = { mm: 1, cm: 10, m: 1000, in: 25.4, "\"": 25.4, zoll: 25.4, um: 0.001, "µm": 0.001 };
const ANG: Record<string, number> = { "°": 1, deg: 1, grad: 1, rad: 180 / Math.PI };
export function unitFactor(unit: string | undefined, suffix: string): number | null {
  if (!suffix) return 1;
  const u = suffix.toLowerCase();
  if (unit === "mm") return LEN[u] ?? null;
  if (unit === "°") return ANG[u] ?? null;
  return null; // ohne Einheit (Anzahl, Faktor) keine Umrechnung
}
export function parseNum(s: string, unit?: string): number | null {
  const t = s.trim().replace(/\s/g, "").replace(",", ".");
  const m = /^([-+]?(?:\d+\.?\d*|\.\d+)(?:[eE][-+]?\d+)?)([a-zA-Zµ°"]*)$/.exec(t);
  if (!m) return null;
  const f = unitFactor(unit, m[2]);
  if (f == null) return null;
  const v = Number(m[1]) * f;
  return Number.isFinite(v) ? Math.round(v * 1e9) / 1e9 : null;
}
export const KIND_UNIT: Record<string, string | undefined> = { length: "mm", wall: "mm", clearance: "mm", angle: "°", count: undefined, factor: undefined };

export function fmt(v: number | null | undefined, digits = 3): string {
  if (v == null || !Number.isFinite(v)) return "–";
  const r = Math.round(v * 10 ** digits) / 10 ** digits;
  return r.toLocaleString("de-DE", { maximumFractionDigits: digits });
}

export function exprText(e: any): string {
  if (typeof e === "number") return fmt(e, 4);
  if (e && typeof e === "object") {
    const k = Object.keys(e)[0];
    if (k === "ref") return e.ref;
    const sym: Record<string, string> = { add: "+", sub: "−", mul: "×", div: "÷" };
    return `(${exprText(e[k][0])} ${sym[k]} ${exprText(e[k][1])})`;
  }
  return "?";
}

export function isNum(e: any): e is number { return typeof e === "number"; }

export function collectRefs(o: any, out = new Set<string>()): Set<string> {
  if (Array.isArray(o)) o.forEach((x) => collectRefs(x, out));
  else if (o && typeof o === "object") {
    const ks = Object.keys(o);
    if (ks.length === 1 && ks[0] === "ref" && typeof o.ref === "string") out.add(o.ref);
    else ks.forEach((k) => collectRefs(o[k], out));
  }
  return out;
}

/** Welche Teile hängen (direkt oder über abgeleitete Parameter) von einem Parameter ab? */
export function affectedParts(model: any, pid: string): string[] {
  const params = model.parameters as Record<string, any>;
  const dependsOn = (q: string, seen = new Set<string>()): boolean => {
    if (q === pid) return true;
    if (seen.has(q)) return false;
    seen.add(q);
    const p = params[q];
    if (!p?.expr) return false;
    return [...collectRefs(p.expr)].some((r) => dependsOn(r, seen));
  };
  return model.parts.filter((part: any) => [...collectRefs(part)].some((r) => dependsOn(r))).map((p: any) => p.id);
}

export function derivedOf(model: any, pid: string): string[] {
  const params = model.parameters as Record<string, any>;
  const out: string[] = [];
  const visit = (q: string) => {
    for (const [k, p] of Object.entries(params)) if (p.expr && collectRefs(p.expr).has(q) && !out.includes(k)) { out.push(k); visit(k); }
  };
  visit(pid);
  return out;
}

export function newId(base: string, existing: Iterable<string>): string {
  const s = new Set(existing);
  const b = base.toLowerCase().replace(/[^a-z0-9_]/g, "_").replace(/^[^a-z]+/, "") || "id";
  if (!s.has(b)) return b;
  let i = 2;
  while (s.has(`${b}_${i}`)) i++;
  return `${b}_${i}`;
}

export const OP_LABEL: Record<string, string> = {
  box: "Quader", cylinder: "Zylinder", add_box: "+ Quader", add_cylinder: "+ Zylinder", cut_box: "− Quader",
  cut_cylinder: "− Zylinder", thread: "Gewindebolzen", add_thread: "+ Außengewinde", cut_thread: "− Innengewinde", hole: "Bohrung", fillet: "Rundung", chamfer: "Fase",
  extrude: "Skizze · Extrusion", add_extrude: "+ Skizze · Extrusion", cut_extrude: "− Skizze · Extrusion",
  revolve: "Skizze · Rotation", add_revolve: "+ Skizze · Rotation", cut_revolve: "− Skizze · Rotation",
  shell: "Wandung", mirror: "Spiegeln", pattern: "Muster",
  sweep: "Sweep", add_sweep: "+ Sweep", cut_sweep: "− Sweep", loft: "Loft", add_loft: "+ Loft", cut_loft: "− Loft",
};

// ---------------------------------------------------------------- Projektive Abbildung (Bildkalibrierung, C-09)
export type Mat3 = number[]; // zeilenweise 3×3
export function mat3mul(a: Mat3, b: Mat3): Mat3 {
  const r = new Array(9).fill(0);
  for (let i = 0; i < 3; i++) for (let j = 0; j < 3; j++) for (let k = 0; k < 3; k++) r[i * 3 + j] += a[i * 3 + k] * b[k * 3 + j];
  return r;
}
export function mat3apply(m: Mat3, p: [number, number]): [number, number] {
  const w = m[6] * p[0] + m[7] * p[1] + m[8];
  return [(m[0] * p[0] + m[1] * p[1] + m[2]) / w, (m[3] * p[0] + m[4] * p[1] + m[5]) / w];
}
export function mat3inv(m: Mat3): Mat3 {
  const [a, b, c, d, e, f, g, h, i] = m;
  const A = e * i - f * h, B = -(d * i - f * g), C = d * h - e * g;
  const det = a * A + b * B + c * C;
  if (Math.abs(det) < 1e-18) throw new Error("singulär");
  return [A / det, -(b * i - c * h) / det, (b * f - c * e) / det, B / det, (a * i - c * g) / det, -(a * f - c * d) / det, C / det, -(a * h - b * g) / det, (a * e - b * d) / det];
}
/** Homographie aus vier Punktpaaren src -> dst (Gauß-Elimination, 8 Unbekannte). */
export function homography(src: [number, number][], dst: [number, number][]): Mat3 {
  const A: number[][] = [];
  for (let k = 0; k < 4; k++) {
    const [x, y] = src[k], [u, v] = dst[k];
    A.push([x, y, 1, 0, 0, 0, -u * x, -u * y, u]);
    A.push([0, 0, 0, x, y, 1, -v * x, -v * y, v]);
  }
  for (let c = 0; c < 8; c++) {
    let p = c;
    for (let r = c + 1; r < 8; r++) if (Math.abs(A[r][c]) > Math.abs(A[p][c])) p = r;
    if (Math.abs(A[p][c]) < 1e-12) throw new Error("Punkte liegen auf einer Linie");
    [A[c], A[p]] = [A[p], A[c]];
    for (let r = 0; r < 8; r++) if (r !== c) { const f = A[r][c] / A[c][c]; for (let k = c; k < 9; k++) A[r][k] -= f * A[c][k]; }
  }
  const h = A.map((row, i) => row[8] / row[i]);
  return [...h, 1];
}
export function cssMatrix3d(m: Mat3): string {
  return `matrix3d(${m[0]},${m[3]},0,${m[6]},${m[1]},${m[4]},0,${m[7]},0,0,1,0,${m[2]},${m[5]},0,${m[8]})`;
}
