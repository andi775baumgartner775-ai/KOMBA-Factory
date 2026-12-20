// Hilfsfunktionen: Zahleneingabe mit Komma oder Punkt, Ausdrucksanzeige, Abhängigkeiten.
export type Expr = number | { ref: string } | { add: [Expr, Expr] } | { sub: [Expr, Expr] } | { mul: [Expr, Expr] } | { div: [Expr, Expr] };

export function parseNum(s: string): number | null {
  const t = s.trim().replace(/\s/g, "").replace(",", ".");
  if (!/^[-+]?(\d+\.?\d*|\.\d+)([eE][-+]?\d+)?$/.test(t)) return null;
  const v = Number(t);
  return Number.isFinite(v) ? v : null;
}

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
  cut_cylinder: "− Zylinder", hole: "Bohrung", fillet: "Rundung", chamfer: "Fase",
  extrude: "Skizze · Extrusion", add_extrude: "+ Skizze · Extrusion", cut_extrude: "− Skizze · Extrusion",
  revolve: "Skizze · Rotation", add_revolve: "+ Skizze · Rotation", cut_revolve: "− Skizze · Rotation",
  shell: "Wandung", mirror: "Spiegeln", pattern: "Muster",
  sweep: "Sweep", add_sweep: "+ Sweep", cut_sweep: "− Sweep", loft: "Loft", add_loft: "+ Loft", cut_loft: "− Loft",
};
