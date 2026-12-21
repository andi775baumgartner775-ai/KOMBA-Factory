// Prüfstand: spielt die ausführbaren Prüfungen sichtbar in der 3D-Ansicht ab.
// Alle Messwerte und Urteile kommen vom Dienst (Prüfbericht, Kinematik). Hier wird nur dargestellt:
// Scan durch das Modell, geprüfte Teile leuchten, Gelenke fahren ihren Weg, Kollisionen blinken rot.
import { useEffect, useRef, useState } from "react";
import { api, ApiFailure } from "../api";
import type { ViewerCore as Viewer } from "../viewer/core";
import { fmt } from "../util";

const CYAN = 0x0b4a66, RED = 0x7a0f1e, GREEN = 0x0b5a3a;
const TYPE_TEXT: Record<string, string> = {
  abstand: "Abstand", kollisionsfrei: "Durchdringung", ueberstand: "Überstand", mass: "Maß", punkt: "Punktprobe", hub: "Hub", druck: "Druckfläche",
};

type Step = { id: string; label: string; type: string; status: string; value?: number | null; unit?: string; limit?: string; message?: string;
  parts: string[]; sweep?: { joint: string; from: number; to: number; hit?: number | null }; collision?: any; basis?: boolean;
  weg?: { lueckenlos: boolean; min_abstand?: number | null; q_min?: number | null; grund?: string; gleitkontakt?: string[][]; offen_bei?: number } };
type Phase = "aus" | "scan" | "pruefen" | "fertig";

const reduced = () => window.matchMedia?.("(prefers-reduced-motion: reduce)").matches;
const sleep = (ms: number) => new Promise((r) => setTimeout(r, reduced() ? Math.min(ms, 40) : ms));

/** Zahl, die sanft auf ihren Zielwert läuft (nur Anzeige). */
function Counter(props: { to: number | null | undefined; digits?: number; ms?: number }) {
  const [v, setV] = useState(0);
  useEffect(() => {
    if (props.to == null) return;
    const to = props.to, t0 = performance.now(), d = reduced() ? 1 : props.ms ?? 700;
    let raf = 0;
    const tick = (t: number) => {
      const k = Math.min(1, (t - t0) / d);
      setV(to * (1 - Math.pow(1 - k, 3)));
      if (k < 1) raf = requestAnimationFrame(tick);
    };
    raf = requestAnimationFrame(tick);
    return () => cancelAnimationFrame(raf);
  }, [props.to]);
  return <>{props.to == null ? "–" : fmt(v, props.digits ?? 3)}</>;
}

/** Ringanzeige: Anteil 0…1, Farbe nach Zustand. */
export function Ring(props: { frac: number; state: string; size?: number; children?: any }) {
  const s = props.size ?? 120, r = s / 2 - 8, c = 2 * Math.PI * r;
  return (
    <svg className={`hud-ring st-${props.state}`} width={s} height={s} viewBox={`0 0 ${s} ${s}`} aria-hidden="true">
      <circle cx={s / 2} cy={s / 2} r={r + 5} className="tickring" strokeDasharray={`1 ${(2 * Math.PI * (r + 5)) / 60 - 1}`} />
      <circle cx={s / 2} cy={s / 2} r={r} className="track" />
      <circle cx={s / 2} cy={s / 2} r={r} className="bar" strokeDasharray={c} strokeDashoffset={c * (1 - Math.max(0, Math.min(1, props.frac)))}
        transform={`rotate(-90 ${s / 2} ${s / 2})`} />
      {props.children}
    </svg>
  );
}

export function Pruefstand(props: { model: any; viewer: Viewer | null; onAssemblyMode: () => void; onReport: (r: any) => void; open: boolean; onClose: () => void }) {
  const [phase, setPhase] = useState<Phase>("aus");
  const [steps, setSteps] = useState<Step[]>([]);
  const [cur, setCur] = useState(-1);
  const [q, setQ] = useState<number | null>(null);
  const [err, setErr] = useState("");
  const [summary, setSummary] = useState<any>(null);
  const [deep, setDeep] = useState(false);
  const run = useRef(0);
  const box = useRef<HTMLDivElement | null>(null);
  useEffect(() => {
    if (!props.open || !box.current) return;
    const el = box.current;
    const upd = () => props.viewer?.setInset(window.innerWidth > 900 ? el.offsetWidth + 24 : 0);
    upd();
    const ro = new ResizeObserver(upd);
    ro.observe(el);
    return () => { ro.disconnect(); props.viewer?.setInset(0); };
  }, [props.open, props.viewer]);

  // laufende Prüfung in der Liste sichtbar halten
  useEffect(() => { box.current?.querySelector(".ps-list li.now")?.scrollIntoView({ block: "nearest" }); }, [cur]);
  const vref = useRef(props.viewer);
  vref.current = props.viewer;
  const cleanup = () => { const v = vref.current; v?.setScan(null); v?.setHalo(null); v?.setOverride(null); v?.setMarker(null); };
  useEffect(() => () => { run.current++; cleanup(); }, []);
  useEffect(() => { if (props.open) start(); else { run.current++; cleanup(); setPhase("aus"); } }, [props.open]);

  async function sweep(gen: number, st: Step) {
    const v = props.viewer;
    if (!v || !st.sweep) return;
    const { joint, from, to } = st.sweep;
    const end = st.sweep.hit != null ? st.sweep.hit : to;
    const n = 28;
    const qs = Array.from({ length: n + 1 }, (_, i) => from + ((end - from) * i) / n);
    const frames = await Promise.all(qs.map((x) => api.post("/api/kinematics", { drive: { [joint]: x } }).catch(() => null)));
    if (run.current !== gen) return;
    props.onAssemblyMode();
    for (let i = 0; i < frames.length; i++) {
      if (run.current !== gen) return;
      const f = frames[i];
      if (f) v.setOverride(f.matrices);
      setQ(qs[i]);
      const last = i === frames.length - 1;
      if (last && st.sweep.hit != null) v.setHalo(Object.fromEntries(st.parts.map((p) => [p, RED])));
      await sleep(1700 / n);
    }
    if (st.sweep.hit != null) {
      for (let k = 0; k < 3 && run.current === gen; k++) {
        v.setHalo(null); await sleep(120);
        if (run.current !== gen) return;
        v.setHalo(Object.fromEntries(st.parts.map((p) => [p, RED]))); await sleep(160);
      }
    }
    await sleep(250);
    if (run.current !== gen) return;
    // Rückfahrt in die Ausgangslage
    const back = frames[0];
    if (back && run.current === gen) v.setOverride(back.matrices);
  }

  async function start() {
    const gen = ++run.current;
    const v = props.viewer;
    setErr(""); setSummary(null); setCur(-1); setQ(null); setSteps([]);
    setPhase("scan");
    cleanup();
    const thorough = (props.model.tests ?? []).some((t: any) => t.gelenk);
    setDeep(thorough);
    const repP = api.get(thorough ? "/api/report?gruendlich=true" : "/api/report").catch((e) => { if (e instanceof ApiFailure) setErr(e.errors.map((x) => x.message).join("; ")); return null; });
    // Scan: eine Ebene fährt durch das Modell, während der Dienst prüft
    const t0 = performance.now();
    let rep: any = null;
    let done = false;
    repP.then((r) => { rep = r; done = true; });
    while (run.current === gen) {
      const k = ((performance.now() - t0) / 1300) % 1;
      if (!reduced()) v?.setScan(k);
      await sleep(16);
      if (done && performance.now() - t0 > (reduced() ? 0 : 1300)) break;
    }
    v?.setScan(null);
    if (run.current !== gen) return;
    if (!rep) { setPhase("fertig"); return; }
    props.onReport(rep);
    const res: Record<string, any> = {};
    for (const c of rep.checks ?? []) if (c.test) res[c.test] = c;
    const joints: Record<string, any> = Object.fromEntries((props.model.assembly?.joints ?? []).map((j: any) => [j.id, j]));
    const list: Step[] = (props.model.tests ?? []).map((t: any) => {
      const r = res[t.id] ?? {};
      const st: Step = { id: t.id, label: t.label || t.id, type: t.type, status: r.status ?? "unknown", value: r.value, unit: r.unit, limit: r.limit,
        message: r.message, parts: [t.a, t.b, t.teil].filter(Boolean), collision: r.collision, weg: r.weg };
      const j = t.gelenk ? joints[t.gelenk] : null;
      if (j && t.type === "hub" && j.min != null && j.max != null) st.sweep = { joint: j.id, from: j.min, to: j.max };
      if (j && t.type === "kollisionsfrei" && t.von != null && t.bis != null) st.sweep = { joint: j.id, from: t.von, to: t.bis };
      if (st.sweep && r.collision?.q != null) st.sweep.hit = r.collision.q;
      if (st.sweep && !st.parts.length && j?.child) st.parts = [j.child];  // bewegtes Teil hervorheben
      if (r.collision) st.parts = [r.collision.a, r.collision.b];
      return st;
    });
    // Grundprüfungen des Berichts (Körper, Anforderungen, Kollision, Wandstärken …) gehören mit auf den Prüfstand
    const names: Record<string, string> = Object.fromEntries((props.model.parts ?? []).map((p: any) => [p.id, p.label || p.id]));
    for (const c of rep.checks ?? []) {
      if (c.test) continue;
      const parts: string[] = c.parts ?? [];
      const kurz = String(c.method ?? "Prüfung").split(" (")[0];
      list.push({ id: c.id, label: c.label || (parts.length ? `${kurz}: ${parts.map((x) => names[x] ?? x).join(" ↔ ")}` : c.message || kurz), type: kurz,
        status: c.status ?? "unknown", value: c.value, unit: String(c.unit ?? "").replace("mm3", "mm³").replace("mm2", "mm²"), limit: c.limit, message: c.message, parts, basis: true });
    }
    setSteps(list);
    setSummary(rep.summary);
    setPhase("pruefen");
    for (let i = 0; i < list.length; i++) {
      if (run.current !== gen) return;
      const st = list[i];
      setCur(i); setQ(null);
      v?.setHalo(Object.fromEntries(st.parts.map((p) => [p, CYAN])));
      await sleep(st.basis ? 90 : 260);
      if (st.sweep) { try { await sweep(gen, st); } catch { /* Anzeige ist optional */ } }
      else await sleep(st.basis ? 230 : 650);
      if (run.current !== gen) return;
      v?.setHalo(Object.fromEntries(st.parts.map((p) => [p, st.status === "pass" ? GREEN : st.status === "fail" || st.status === "error" ? RED : CYAN])));
      await sleep(st.basis ? 140 : 420);
    }
    v?.setHalo(null); v?.setOverride(null);
    setCur(list.length);
    setPhase("fertig");
  }

  if (!props.open) return null;
  const done = steps.filter((s, i) => i < cur || phase === "fertig");
  const pass = done.filter((s) => s.status === "pass").length;
  const fail = done.filter((s) => s.status === "fail" || s.status === "error").length;
  const active = phase === "pruefen" ? steps[cur] : null;
  const open = done.filter((s) => s.status === "unknown").length;
  const warn = done.filter((s) => s.status === "warn").length;
  // offene (manuelle/ungeprüfte) Punkte sind kein Fehler: grün, wenn nichts fehlschlägt und etwas bestanden ist
  const overall = phase !== "fertig" ? "run" : fail ? "fail" : pass > 0 ? "pass" : "unknown";
  return (
    <div ref={box} className={`pruefstand ph-${phase}`} data-testid="pruefstand" role="region" aria-label="Prüfstand">
      <div className="ps-head">
        <Ring frac={phase === "scan" ? 0.08 : steps.length ? (phase === "fertig" ? 1 : Math.max(0, cur) / steps.length) : 1} state={overall} size={92}>
          <text x="46" y="44" className="ring-num">{phase === "scan" ? "…" : `${pass}/${steps.length}`}</text>
          <text x="46" y="60" className="ring-lbl">{phase === "scan" ? "Scan" : "bestanden"}</text>
        </Ring>
        <div className="ps-title">
          <div className="ps-name">Prüfstand</div>
          <div className="ps-state" data-testid="pruefstand-state" role="status" aria-live="polite">{phase === "scan" ? (deep ? "Geometrie wird erfasst, Bewegungswege werden lückenlos geprüft" : "Geometrie wird erfasst und geprüft") : phase === "pruefen" ? `Prüfung ${cur + 1} von ${steps.length}`
            : steps.length === 0 ? "Keine Prüfungen vorhanden" : fail ? `${fail} Prüfung${fail > 1 ? "en" : ""} nicht bestanden` : pass === steps.length ? "Alle Prüfungen bestanden"
            : `${pass} bestanden${warn ? `, ${warn} Hinweis${warn > 1 ? "e" : ""}` : ""}${open ? `, ${open} noch offen` : ""}`}</div>
          {summary && phase === "fertig" && open > 0 && <div className="ps-sum">Offen heißt: nicht automatisch prüfbar oder Angabe fehlt (z. B. Druckraum).</div>}
        </div>
        <div className="ps-actions">
          <button className="mini" data-testid="pruefstand-again" disabled={phase === "scan" || phase === "pruefen"} onClick={start} title="Erneut abspielen" aria-label="Erneut abspielen">↻</button>
          <button className="mini" data-testid="pruefstand-close" onClick={props.onClose} aria-label="Prüfstand schließen">×</button>
        </div>
      </div>
      {err && <div className="errbox">{err}</div>}
      {active && <div className={`ps-focus st-${active.status}`} key={active.id} data-testid="pruefstand-focus">
        <div className="pf-type">{TYPE_TEXT[active.type] ?? active.type}{active.parts.length ? ` · ${active.parts.join(" ↔ ")}` : ""}</div>
        <div className="pf-label">{active.label}</div>
        <div className="pf-value"><Counter to={active.value} /> <span className="pf-unit">{active.unit ?? ""}</span></div>
        {active.limit && <div className="pf-limit">Grenze {active.limit}</div>}
        {active.sweep && <div className="pf-sweep">
          <div className="pf-track"><div className="pf-fill" style={{ width: `${q == null ? 0 : ((q - active.sweep.from) / ((active.sweep.to - active.sweep.from) || 1)) * 100}%` }} />
            {active.sweep.hit != null && <div className="pf-hit" style={{ left: `${((active.sweep.hit - active.sweep.from) / ((active.sweep.to - active.sweep.from) || 1)) * 100}%` }} />}</div>
          <div className="pf-q">{active.sweep.joint} = {q == null ? "–" : fmt(q, 2)} · Weg {fmt(active.sweep.from, 2)} … {fmt(active.sweep.to, 2)}</div>
        </div>}
      </div>}
      <ol className="ps-list">
        {steps.map((s, i) => {
          const shown = i < cur || phase === "fertig";
          return (<li key={s.id} data-testid={`ps-step-${s.id}`} className={`${i === cur && phase === "pruefen" ? "now" : ""} ${shown ? `st-${s.status}` : "wait"}`}>
            <span className="ps-dot" aria-hidden="true" />
            <span className="ps-l">{s.label}</span>
            <span className="ps-v">{shown ? (s.value != null ? `${fmt(s.value, 3)} ${s.unit ?? ""}` : s.status === "pass" ? "frei" : "") : ""}</span>
            <span className="ps-s">{shown ? (s.status === "pass" ? "bestanden" : s.status === "fail" ? "nicht bestanden" : s.status === "error" ? "Fehler" : s.status === "warn" ? "Hinweis" : "offen") : i === cur ? "läuft" : ""}</span>
            {shown && s.status !== "pass" && s.message && !s.label.includes(s.message) && !s.message.includes(s.label) && <span className="ps-m">{s.message}</span>}
            {shown && s.weg && <span className={"ps-weg" + (s.weg.lueckenlos ? " ok" : "")} data-testid={`ps-weg-${s.id}`}
              title="Lückenlos: zwischen den geprüften Stellungen ist eine Berührung rechnerisch ausgeschlossen (Wegschranke der bewegten Körper).">
              {s.weg.lueckenlos ? "Weg lückenlos belegt" : `Weg nur an Stellungen belegt: ${s.weg.grund ?? ""}`}
              {s.weg.min_abstand != null && ` · kleinster Spalt ${String(s.weg.min_abstand.toFixed(2)).replace(".", ",")} mm`}
              {s.weg.gleitkontakt?.length ? ` · Gleitkontakt ${s.weg.gleitkontakt.map((p) => p.join("–")).join(", ")}` : ""}</span>}
          </li>);
        })}
      </ol>
    </div>
  );
}
