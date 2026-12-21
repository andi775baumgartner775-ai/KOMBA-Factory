// Stufe 2 und 3: ausführbare Prüfungen (nur der Mensch legt sie fest) und Druckplan (rechnet nur; übernehmen und
// ausgeben löst der Mensch aus). Alle Zahlen kommen vom Dienst, hier wird nichts gerechnet.
import { useCallback, useEffect, useRef, useState } from "react";
import { api, ApiFailure, type ApiError } from "../api";
import { fmt } from "../util";
import { Errors } from "./Project";

function dur(s: number | null | undefined): string {
  if (s == null) return "–";
  const m = Math.round(s / 60);
  return m >= 60 ? `${Math.floor(m / 60)} h ${m % 60} min` : m >= 1 ? `${m} min` : `${Math.round(s)} s`;
}

const TYPES: Record<string, string> = {
  abstand: "Abstand zweier Teile", kollisionsfrei: "Keine Durchdringung", ueberstand: "Überstand entlang Achse", mass: "Maß eines Teils",
  punkt: "Punkt: Material oder frei", hub: "Hub eines Gelenks", druck: "Druck: Auflage / Überhang",
};
const URTEIL: Record<string, string> = { fest: "fest", mittel: "mittel", schwach: "schwach" };

type Commit = (cmds: any[], summary: string) => Promise<boolean> | void;

/** Prüfungen: Liste mit Ergebnis aus dem Prüfbericht, anlegen und entfernen. */
export function TestsPanel(props: { model: any; report: any; commit: Commit; readOnly: boolean }) {
  const tests: any[] = props.model.tests ?? [];
  const res: Record<string, any> = {};
  for (const c of props.report?.checks ?? []) if (c.test) res[c.test] = c;
  const ids: string[] = [...props.model.parts.map((p: any) => p.id), ...(props.model.assembly?.instances ?? []).map((i: any) => i.id)];
  const joints: any[] = (props.model.assembly?.joints ?? []).filter((j: any) => j.type !== "fixed" && !j.coupled);
  const blank = { id: "", label: "", type: "abstand", a: ids[0] ?? "", b: ids[1] ?? ids[0] ?? "", teil: ids[0] ?? "", gelenk: joints[0]?.id ?? "", achse: "Z", was: "x",
    min: "", max: "", von: "", bis: "", px: "0", py: "0", pz: "0", material: "frei", hard: true };
  const [f, setF] = useState<any>(blank);
  const [err, setErr] = useState("");
  const up = (k: string, v: any) => setF({ ...f, [k]: v });
  const num = (s: string) => (s === "" || s == null ? undefined : Number(String(s).replace(",", ".")));
  const add = async () => {
    const t: any = { id: f.id.trim(), label: f.label.trim() || f.id.trim(), type: f.type };
    if (!/^[a-z][a-z0-9_]*$/.test(t.id)) { setErr("Kennung: Kleinbuchstaben, Ziffern, Unterstrich; beginnt mit einem Buchstaben"); return; }
    if (tests.some((x) => x.id === t.id)) { setErr("Kennung ist schon vergeben"); return; }
    if (["abstand", "ueberstand"].includes(f.type)) { t.a = f.a; t.b = f.b; }
    if (f.type === "ueberstand") t.achse = f.achse;
    if (["mass", "punkt", "druck"].includes(f.type)) t.teil = f.teil;
    if (f.type === "mass") t.was = f.was;
    if (f.type === "druck") t.was = f.was === "ueberhang" ? "ueberhang" : "auflage";
    if (f.type === "punkt") { t.punkt = [num(f.px) ?? 0, num(f.py) ?? 0, num(f.pz) ?? 0]; t.material = f.material === "material"; }
    if (f.type === "hub") t.gelenk = f.gelenk;
    if (f.type === "kollisionsfrei" && f.gelenk && f.von !== "" && f.bis !== "") { t.gelenk = f.gelenk; t.von = num(f.von); t.bis = num(f.bis); }
    if (num(f.min) !== undefined) t.min = num(f.min);
    if (num(f.max) !== undefined) t.max = num(f.max);
    if (!f.hard) t.hard = false;
    if (["abstand", "ueberstand", "mass", "hub", "druck"].includes(f.type) && t.min === undefined && t.max === undefined) { setErr("Mindestens einen Grenzwert angeben (min oder max)"); return; }
    setErr("");
    const ok = await props.commit([{ op: "set_test", test: t }], `Prüfung ${t.label}`);
    if (ok !== false) setF({ ...blank, type: f.type });
  };
  const sel = (k: string, opts: string[], testid?: string) => <select data-testid={testid} value={f[k]} onChange={(e) => up(k, e.target.value)}>{opts.map((o) => <option key={o}>{o}</option>)}</select>;
  const inp = (k: string, ph: string, w = 64) => <input data-testid={`test-${k}`} style={{ width: w }} placeholder={ph} value={f[k]} onChange={(e) => up(k, e.target.value)} />;
  return (<div data-testid="tests-panel">
    <div className="panel-h">Prüfungen <span className="muted small">laufen nach jeder Änderung; nur Sie legen sie fest</span></div>
    <div className="pad small">
      {tests.length === 0 && <div className="muted" data-testid="tests-empty">Noch keine Prüfungen. Eine Prüfung hält eine Anforderung fest, zum Beispiel „Schieber läuft über den ganzen Weg frei“ oder „Spiel mindestens 0,2 mm“. Harte Prüfungen sperren Vorschläge und Export, wenn sie scheitern.</div>}
      {tests.length > 0 && <table data-testid="tests-table"><thead><tr><th>Status</th><th>Prüfung</th><th>Messwert</th><th>Grenze</th><th /></tr></thead><tbody>
        {tests.map((t) => { const r = res[t.id]; return (<tr key={t.id} data-testid={`test-row-${t.id}`}>
          <td><span className={`st ${r?.status ?? "unknown"}`} data-testid={`test-status-${t.id}`}>{r?.status ?? "offen"}</span></td>
          <td title={TYPES[t.type]}>{t.label}{t.hard === false ? <span className="muted"> (weich)</span> : ""}<div className="muted">{r?.message ?? TYPES[t.type]}{r?.remedy ? ` → ${r.remedy}` : ""}</div></td>
          <td>{r?.value != null ? `${fmt(r.value, 3)} ${r.unit ?? ""}` : ""}</td><td>{r?.limit ?? ""}</td>
          <td><button className="mini" data-testid={`test-remove-${t.id}`} disabled={props.readOnly} title="Prüfung entfernen" onClick={() => props.commit([{ op: "remove_test", id: t.id }], `Prüfung ${t.label} entfernt`)}>×</button></td>
        </tr>); })}</tbody></table>}
      <details data-testid="test-add"><summary>Neue Prüfung</summary>
        <div className="btnrow" style={{ padding: "4px 0", flexWrap: "wrap" }}>
          <select data-testid="test-type" value={f.type} onChange={(e) => up("type", e.target.value)}>{Object.entries(TYPES).map(([k, l]) => <option key={k} value={k}>{l}</option>)}</select>
          {inp("id", "kennung", 90)}{inp("label", "Bezeichnung", 150)}
        </div>
        <div className="btnrow" style={{ padding: "4px 0", flexWrap: "wrap" }}>
          {["abstand", "ueberstand"].includes(f.type) && <>{sel("a", ids, "test-a")}<span>gegen</span>{sel("b", ids, "test-b")}</>}
          {f.type === "ueberstand" && <>in {sel("achse", ["X", "Y", "Z", "-X", "-Y", "-Z"])}</>}
          {["mass", "punkt", "druck"].includes(f.type) && sel("teil", ids, "test-teil")}
          {f.type === "mass" && <select value={f.was} onChange={(e) => up("was", e.target.value)}><option value="x">Größe X</option><option value="y">Größe Y</option><option value="z">Größe Z</option><option value="volumen">Volumen</option></select>}
          {f.type === "druck" && <select value={f.was} onChange={(e) => up("was", e.target.value)}><option value="auflage">Auflage (mm²)</option><option value="ueberhang">Überhang (mm²)</option></select>}
          {f.type === "punkt" && <>{inp("px", "X")}{inp("py", "Y")}{inp("pz", "Z")}{sel("material", ["frei", "material"])}</>}
          {["hub", "kollisionsfrei"].includes(f.type) && joints.length > 0 && <select data-testid="test-gelenk" value={f.gelenk} onChange={(e) => up("gelenk", e.target.value)}>{f.type === "kollisionsfrei" && <option value="">in Montagelage</option>}{joints.map((j) => <option key={j.id} value={j.id}>{j.label ?? j.id}</option>)}</select>}
          {f.type === "kollisionsfrei" && f.gelenk && <>{inp("von", "von")}{inp("bis", "bis")}</>}
          {["abstand", "ueberstand", "mass", "hub", "druck"].includes(f.type) && <>{inp("min", "min")}{inp("max", "max")}</>}
          <label><input type="checkbox" checked={f.hard} onChange={(e) => up("hard", e.target.checked)} /> hart</label>
          <button className="primary mini" data-testid="test-save" disabled={props.readOnly} onClick={add}>Anlegen</button>
        </div>
        {err && <div className="bad" data-testid="test-error">{err}</div>}
      </details>
    </div>
  </div>);
}

/** Lastfälle eines Teils: bestimmen die Bewertung der Drucklage (Schichten gegen Last). */
export function LoadsEditor(props: { part: any; commit: Commit }) {
  const loads: any[] = props.part.loads ?? [];
  const [kind, setKind] = useState("biegung");
  const [axis, setAxis] = useState("Z");
  const set = (l: any[]) => props.commit([{ op: "update_part", id: props.part.id, loads: l }], `Lastfälle ${props.part.label ?? props.part.id}`);
  return (<div data-testid="loads">
    {loads.length === 0 && <span className="muted small">keine – die Drucklage wird dann nur nach Stütze, Stand und Höhe gewählt</span>}
    {loads.map((l, i) => <div key={i} className="small" data-testid={`load-${i}`}>{({ zug: "Zug", biegung: "Biegung", schub: "Schub", druck: "Druck" } as any)[l.kind ?? "biegung"]} entlang {l.axis}{l.note ? ` – ${l.note}` : ""} <button className="mini" title="Lastfall entfernen" onClick={() => set(loads.filter((_, k) => k !== i))}>×</button></div>)}
    <div className="btnrow" style={{ padding: "2px 0" }}>
      <select data-testid="load-kind" value={kind} onChange={(e) => setKind(e.target.value)}><option value="biegung">Biegung</option><option value="zug">Zug</option><option value="schub">Schub</option><option value="druck">Druck</option></select>
      <select data-testid="load-axis" value={axis} onChange={(e) => setAxis(e.target.value)}><option>X</option><option>Y</option><option>Z</option></select>
      <button className="mini" data-testid="load-add" disabled={loads.length >= 6} onClick={() => set([...loads, { kind, axis }])}>＋ Lastfall</button>
    </div>
  </div>);
}

/** Druckplan: Regeln, beste Lagen (echt geschnitten), empfohlene Einstellungen, 3MF. */
export function PrintPlan(props: { revision: string | null; readOnly: boolean; ready: boolean; profileKey: string; onApplied: () => void }) {
  const [view, setView] = useState<any>(null);
  const [rules, setRules] = useState<any>(null);
  const [errors, setErrors] = useState<ApiError[]>([]);
  const [busy, setBusy] = useState(false);
  const [out, setOut] = useState<any>(null);
  const timer = useRef<number | null>(null);
  const load = useCallback(async () => { try { setView(await api.get("/api/print/plan")); } catch (e) { if (e instanceof ApiFailure) setErrors(e.errors); } }, []);
  useEffect(() => { load(); setOut(null); api.get("/api/print/rules").then(setRules).catch(() => setRules(null)); }, [props.revision, props.profileKey, load]);
  const running = view?.status?.state === "läuft";
  useEffect(() => {
    if (!running) return;
    timer.current = window.setInterval(load, 700);
    return () => { if (timer.current) window.clearInterval(timer.current); };
  }, [running, load]);
  const act = async (path: string, after?: (d: any) => void) => {
    setBusy(true); setErrors([]);
    try { const d = await api.post(path, {}); after?.(d); await load(); } catch (e) { if (e instanceof ApiFailure) setErrors(e.errors); } finally { setBusy(false); }
  };
  const st = view?.status ?? { state: "leer" };
  const r = view?.result;
  return (<>
    <div className="panel-h">Druckplan <span className="muted small">beste Lage, Einstellungen, Druckdatei</span></div>
    <div className="pad small" data-testid="plan">
      {rules?.ready && <details data-testid="plan-rules"><summary>Konstruktionsregeln für diesen Druckauftrag</summary>
        <table><tbody>{rules.rules.map((x: any) => <tr key={x.key}><th>{x.label}</th><td>{Array.isArray(x.value) ? x.value.join(" × ") : x.value} {x.unit}</td><td className="muted">{x.source}{x.note ? ` – ${x.note}` : ""}</td></tr>)}</tbody></table>
        <div className="muted">{rules.note}</div></details>}
      <div className="btnrow" style={{ padding: "4px 0" }}>
        <button className="primary" data-testid="plan-start" disabled={!props.ready || running || busy} title={props.ready ? "" : "Zuerst Maschine, Prozess und Filament wählen"} onClick={() => act("/api/print/plan")}>Druckplan berechnen</button>
        {running && <button data-testid="plan-cancel" onClick={() => act("/api/print/plan/cancel")}>Abbrechen</button>}
      </div>
      {!props.ready && <div className="muted">Der Druckplan braucht einen Druckauftrag: oben Maschine, Prozess und Filament wählen.</div>}
      <div data-testid="plan-state">Status: <b>{st.state}</b>{running ? ` · ${st.step ?? ""} (${st.done ?? 0}/${st.total ?? "?"})` : ""}</div>
      {st.state === "fehler" && <Errors errors={st.errors ?? []} />}
      <Errors errors={errors} />
      {r && r.stale && <div className="warnbox" data-testid="plan-stale">Plan veraltet ({r.stale}). Neu berechnen.</div>}
      {r && !r.stale && <div data-testid="plan-result">
        {Object.entries(r.parts).map(([pid, p]: any) => <div key={pid} className="finding" data-testid={`plan-part-${pid}`}>
          <b>{p.label ?? pid}</b>
          {!p.best ? <div className="bad">{p.error}</div> : <>
            <div>Beste Lage: <b data-testid={`plan-best-${pid}`}>{p.best.label}</b> {p.pose_changed ? <span className="badge warn">neu</span> : <span className="badge ok">wie bisher</span>}</div>
            <div className="muted">{p.best.decision}</div>
            {p.best.festigkeit.rows.map((x: any, i: number) => <div key={i} className={x.urteil === "schwach" ? "bad" : ""}>Festigkeit: {x.text}</div>)}
            <table><thead><tr><th>Lage</th><th>Zeit</th><th>Material</th><th>Stützanteil</th><th>Festigkeit</th><th>Auflage</th></tr></thead><tbody>
              {p.candidates.map((c: any, i: number) => <tr key={i} className={c.chosen ? "cur" : ""}>
                <td>{c.label}{c.chosen ? " ✓" : ""}</td>
                {c.sliced ? <><td>{dur(c.sliced.time_s)}</td><td>{fmt(c.sliced.weight_g, 2)} g</td><td>{fmt(c.sliced.support_share * 100, 0)} %</td></> : <td colSpan={3} className="bad">{c.slice_error}</td>}
                <td>{c.festigkeit.rows.length ? c.festigkeit.rows.map((x: any) => URTEIL[x.urteil]).join(", ") : <span className="muted">kein Lastfall</span>}</td>
                <td>{fmt(c.auflage_mm2, 0)} mm²</td></tr>)}</tbody></table>
          </>}
        </div>)}
        <table data-testid="plan-settings"><thead><tr><th>Einstellung</th><th>jetzt</th><th>empfohlen</th><th>Grund</th></tr></thead><tbody>
          {r.settings.map((s: any) => <tr key={s.key} data-testid={`plan-set-${s.key}`}><td>{s.label}</td><td>{s.current ?? "–"}</td><td>{s.changed ? <b>{s.value}</b> : s.value} {s.unit}</td>
            <td className="muted">{s.reason} ({s.parts.join(", ")})</td></tr>)}</tbody></table>
        <div data-testid="plan-final">Ganzer Auftrag mit Empfehlung: <b>{dur(r.final.time_s)}</b> · <b>{fmt(r.final.weight_g, 2)} g</b> · {r.final.layers} Schichten · Stütze: {r.final.support_actual ? "ja" : "keine"} <span className="muted">({r.final.time_source})</span></div>
        <div className="muted">{r.note}</div>
        <div className="btnrow" style={{ padding: "6px 0" }}>
          <button className="primary" data-testid="plan-apply" disabled={props.readOnly || busy || r.applied} onClick={() => act("/api/print/plan/apply", () => props.onApplied())}>{r.applied ? "Übernommen" : "Lagen und Einstellungen übernehmen"}</button>
          <button data-testid="plan-export" disabled={busy || !r.applied} title={r.applied ? "" : "Zuerst übernehmen: die Druckdatei gilt nur für den übernommenen Stand"} onClick={() => act("/api/print/plan/export", setOut)}>Druckdatei (3MF) ausgeben</button>
        </div>
        {out && <div className="okbox" data-testid="plan-exported">Gespeichert: <b>{out.dir}/{out.file}</b> ({fmt(out.bytes / 1024, 0)} KiB). In Bambu Studio öffnen und dort drucken – der Druck wird nie von hier gestartet.</div>}
      </div>}
    </div>
  </>);
}
