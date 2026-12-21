// Drucken: Profilwahl (nur Systemprofile der lokalen Engine), Schnellprüfung mit Overlay, echte Schichtberechnung.
// Herkunft jeder Zahl wird angezeigt; Fehlendes heißt „ungeprüft“ oder „fehlt“, nie geschätzt.
import { useCallback, useEffect, useRef, useState } from "react";
import { api, ApiFailure, type ApiError } from "../api";
import { fmt } from "../util";
import { Errors } from "./Project";
import { PrintPlan } from "./Druckplan";
import type { LayerData, PrintOverlay } from "../viewer/core";

export const CHECK_COLORS: Record<string, number> = { auflage: 0x2e9d5a, ueberhang: 0xd93025, grenzwertig: 0xf0a020, bruecke: 0x2f6fd6, zu_duenn: 0x8e24aa, duenn: 0xc77dd8 };
export const CHECK_LABEL: Record<string, string> = { auflage: "Auflage", ueberhang: "Überhang", grenzwertig: "Grenzwertig", bruecke: "Brücke", zu_duenn: "Wand < 1 Linie", duenn: "Wand < 2 Linien" };
export const FEATURE_COLORS: Record<string, number> = {
  "Outer wall": 0xef8c4c, "Inner wall": 0xf8c27a, "Overhang wall": 0x3b6fd8, "Sparse infill": 0xa8703c,
  "Internal solid infill": 0x9a4cc4, "Top surface": 0xd93025, "Bottom surface": 0x2e9d5a, "Bridge": 0x2aa6c9,
  "Internal Bridge": 0x6fb7c9, "Support": 0x8a8a92, "Support interface": 0x5a5a62, "Support transition": 0x707078,
  "Gap infill": 0xffffff, "Floating vertical shell": 0xc4642a, "Skirt": 0x777777, "Brim": 0x777777, "Custom": 0x444444,
  "Undefined": 0x444444, "Ironing": 0xdddd55,
};
const FEATURE_DE: Record<string, string> = {
  "Outer wall": "Außenwand", "Inner wall": "Innenwand", "Overhang wall": "Überhangwand", "Sparse infill": "Füllung",
  "Internal solid infill": "Massive Füllung", "Top surface": "Oberseite", "Bottom surface": "Unterseite", "Bridge": "Brücke",
  "Internal Bridge": "Innere Brücke", "Support": "Stütze", "Support interface": "Stützkontakt", "Support transition": "Stützübergang",
  "Gap infill": "Spaltfüllung", "Floating vertical shell": "Freie Außenhaut", "Skirt": "Schürze", "Brim": "Rand",
  "Custom": "Maschinencode", "Undefined": "Undefiniert", "Travel": "Leerfahrt", "Ironing": "Glätten", "Prime tower": "Reinigungsturm",
};
export const featureDe = (f: string) => FEATURE_DE[f] ?? f;
const hex = (n: number) => "#" + n.toString(16).padStart(6, "0");

function dur(s: number | null | undefined): string {
  if (s == null) return "–";
  const h = Math.floor(s / 3600), m = Math.floor((s % 3600) / 60), sec = Math.round(s % 60);
  return h ? `${h} h ${m} min` : m ? `${m} min ${sec} s` : `${sec} s`;
}

export interface PrintViewState {
  overlay: PrintOverlay | null; overlayCats: Set<string>;
  layer: LayerData | null; layerFeatures: Set<string>; bed: number[][] | null; fitLayer: boolean;
}

export type Finding = { part: string; label: string; z: number; layer: number | null; layer_source: string; area_mm2: number; print_point: number[]; local_point: number[];
  assembly_point: number[]; features: string[]; assignment: string; cause: string; certainty: string };
export type FindingActions = { show: (f: Finding) => void; edit: (part: string, feature: string) => void; pin: (f: Finding, text: string) => void };

function Findings(props: { revision: string | null; profile: string | null; profileKey: string | null; actions?: FindingActions; onOrient: (part: string) => void; sliceKey: string | null }) {
  const [res, setRes] = useState<any>(null);
  const [warn, setWarn] = useState<string[]>([]);
  const [errors, setErrors] = useState<ApiError[]>([]);
  const seq = useRef(0);
  useEffect(() => {
    const my = ++seq.current;
    api.getEnv("/api/islands").then((env) => { if (my === seq.current) { setRes(env.data); setWarn(env.warnings); } },
      (e) => { if (e instanceof ApiFailure && my === seq.current) setErrors(e.errors); });
  }, [props.revision, props.profileKey, props.sliceKey]);
  const text = (f: Finding) => `Druckbefund ${f.label}: frei beginnende Schicht ${f.layer ?? "?"} (z = ${fmt(f.z, 2)} mm, ${fmt(f.area_mm2, 1)} mm²) bei lokal (${f.local_point.map((x) => fmt(x, 1)).join(", ")}), Profil ${props.profile ?? "?"}. Bitte eine Formänderung vorschlagen, die ohne Stütze druckbar ist (z. B. 45°-Anschrägung nach unten); Funktionsmaße erhalten.`;
  return (<>
    <div className="panel-h">Druckbefunde <span className="muted small">frei beginnende Schichten</span></div>
    <div className="pad small" data-testid="findings">
      <Errors errors={errors} />
      {!res ? <span className="muted">suche…</span> : res.findings.length === 0 ? <span data-testid="findings-none">Keine frei beginnende Schicht in Drucklage.</span> :
        res.findings.map((f: Finding, i: number) => <div key={i} className="finding" data-testid={`finding-${i}`}>
          <div><b>{f.label}</b> · Schicht <b data-testid={`finding-layer-${i}`}>{f.layer ?? "?"}</b> <span className="muted">({f.layer_source})</span> · z = {fmt(f.z, 2)} mm · {fmt(f.area_mm2, 1)} mm²</div>
          <div>Ursache: {f.cause}</div>
          <div className="muted">Profil: {props.profile ?? "keins"} · Sicherheit: {f.certainty}</div>
          <div>Zuordnung: {f.assignment}{f.features.length > 0 && <> – {f.features.map((fid) => <button key={fid} className="mini" data-testid={`finding-edit-${i}-${fid}`} disabled={!props.actions} onClick={() => props.actions!.edit(f.part, fid)}>Schritt {fid} bearbeiten</button>)}</>}</div>
          <div className="btnrow" style={{ padding: 0 }}>
            <button className="primary mini" data-testid={`finding-show-${i}`} disabled={!props.actions} onClick={() => props.actions!.show(f)}>Stelle zeigen (Schnitt)</button>
            <button className="mini" data-testid={`finding-orient-${i}`} onClick={() => props.onOrient(f.part)}>Andere Drucklage prüfen</button>
            <button className="mini" data-testid={`finding-pin-${i}`} disabled={!props.actions} onClick={() => props.actions!.pin(f, text(f))}>Pin an KI</button>
          </div>
        </div>)}
      {warn.map((w, i) => <div key={i} className="muted">{w}</div>)}
    </div>
  </>);
}

function OrientationCompare(props: { parts: { id: string; label: string }[]; readOnly: boolean; commit?: (cmds: any[], summary: string) => Promise<boolean>; revision: string | null; focus?: { part: string; n: number } | null }) {
  const [part, setPart] = useState(props.parts[0]?.id ?? "");
  useEffect(() => { if (props.focus && props.parts.some((p) => p.id === props.focus!.part)) { setPart(props.focus.part); setRes(null); document.querySelector("[data-testid=orient]")?.scrollIntoView({ block: "center" }); } }, [props.focus?.n]);
  const [load, setLoad] = useState("");
  const [res, setRes] = useState<any>(null);
  const [warn, setWarn] = useState<string[]>([]);
  const [errors, setErrors] = useState<ApiError[]>([]);
  const [busy, setBusy] = useState(false);
  useEffect(() => { setRes(null); }, [props.revision]);
  const run = async () => {
    setBusy(true); setErrors([]);
    try { const env = await api.getEnv(`/api/orientations?part=${encodeURIComponent(part)}${load ? `&load_axis=${load}` : ""}`); setRes(env.data); setWarn(env.warnings); }
    catch (e) { if (e instanceof ApiFailure) setErrors(e.errors); }
    finally { setBusy(false); }
  };
  const goalsOf = (i: number) => Object.entries(res.best as Record<string, number[]>).filter(([, v]) => v.includes(i)).map(([k]) => k);
  const SHORT: Record<string, string> = { stuetze: "wenig Stütze", hoehe: "niedrig", auflage: "große Auflage", festigkeit: "Last längs Schichten" };
  return (<>
    <div className="panel-h">Drucklage vergleichen <span className="muted small">Prognose, Übernahme nur bewusst</span></div>
    <div className="pad small" data-testid="orient">
      <div className="btnrow" style={{ padding: 0 }}>
        <select data-testid="orient-part" value={part} onChange={(e) => { setPart(e.target.value); setRes(null); }}>{props.parts.map((p) => <option key={p.id} value={p.id}>{p.label}</option>)}</select>
        <select data-testid="orient-load" value={load} title="Hauptlastrichtung im Modell (optional)" onChange={(e) => { setLoad(e.target.value); setRes(null); }}>
          <option value="">Last: keine Angabe</option><option value="X">Last entlang X</option><option value="Y">Last entlang Y</option><option value="Z">Last entlang Z</option></select>
        <button data-testid="orient-run" disabled={!part || busy} onClick={run}>{busy ? "vergleiche…" : "Vergleichen"}</button>
      </div>
      <Errors errors={errors} />
      {res && <>
        <div style={{ overflowX: "auto" }}><table data-testid="orient-table"><thead><tr><th>Lage</th><th>Überhang</th><th>Höhe</th><th>Auflage</th>{load && <th>Last</th>}<th>Bauraum</th><th>Gut für</th><th /></tr></thead><tbody>
          {res.rows.map((r: any, i: number) => <tr key={i} data-testid={`orient-row-${i}`} className={r.current ? "cur" : ""}>
            <td>{r.label}{r.current && <span className="badge"> aktuell</span>}</td>
            <td>{fmt(r.ueberhang_mm2, 0)} mm²</td><td>{fmt(r.hoehe_mm, 1)} mm</td><td>{fmt(r.auflage_mm2, 0)} mm²</td>
            {load && <td>{r.last_quer_zu_schichten ? <span className="bad">quer zu Schichten</span> : "längs"}</td>}
            <td>{r.fits == null ? <span className="muted">ungeprüft</span> : r.fits.ok ? "passt" : <span className="bad" title={r.fits.reasons.join("; ")}>zu groß</span>}</td>
            <td>{goalsOf(i).map((g) => SHORT[g]).join(", ")}</td>
            <td>{!r.current && <button className="mini" data-testid={`orient-apply-${i}`} disabled={props.readOnly || !props.commit}
              onClick={() => props.commit!([{ op: "set_pose", part, kind: "print", pose: { rotation: r.rotation, translation: [0, 0, 0] } }], `Drucklage ${part}: ${r.label}`)}>übernehmen</button>}</td>
          </tr>)}</tbody></table></div>
        {res.conflicts.length > 0 ? <div className="warnbox" data-testid="orient-conflicts"><b>Zielkonflikt</b>{res.conflicts.map((c: any, i: number) => <div key={i}>{c.text}</div>)}<div className="muted">Keine Lage erfüllt alle Ziele; entscheiden Sie bewusst.</div></div>
          : <div data-testid="orient-conflicts" className="muted">Kein Zielkonflikt: {res.all_goals.map((i: number) => res.rows[i].label).join(", ")} erfüllt alle Ziele.</div>}
        {warn.map((w, i) => <div key={i} className="muted">{w}</div>)}
        <div className="muted">{res.note}</div>
      </>}
    </div>
  </>);
}

export function PrintPanel(props: { revision: string | null; readOnly: boolean; onView: (v: PrintViewState) => void; active: boolean; commit?: (cmds: any[], summary: string) => Promise<boolean>; findingActions?: FindingActions }) {
  const [orientFocus, setOrientFocus] = useState<{ part: string; n: number } | null>(null);
  const [fert, setFert] = useState<any>(null);
  const [errors, setErrors] = useState<ApiError[]>([]);
  const [check, setCheck] = useState<any>(null);
  const [checkWarn, setCheckWarn] = useState<string[]>([]);
  const [cats, setCats] = useState<Set<string>>(new Set(["ueberhang", "grenzwertig", "auflage", "bruecke", "zu_duenn", "duenn"]));
  const [showOverlay, setShowOverlay] = useState(true);
  const [slice, setSlice] = useState<any>(null);
  const [layerIdx, setLayerIdx] = useState(0);
  const [layer, setLayer] = useState<LayerData | null>(null);
  const [layerOn, setLayerOn] = useState(false);
  const [feats, setFeats] = useState<Set<string> | null>(null);
  const [busy, setBusy] = useState(false);
  const fitNext = useRef(true);
  const seq = useRef(0);

  const loadFert = useCallback(async () => {
    try { setFert(await api.get("/api/fertigung")); } catch (e) { if (e instanceof ApiFailure) setErrors(e.errors); }
  }, []);
  const loadSlice = useCallback(async () => {
    try { setSlice(await api.get("/api/slice")); } catch (e) { if (e instanceof ApiFailure) setErrors(e.errors); }
  }, []);
  const runCheck = useCallback(async () => {
    const my = ++seq.current;
    try {
      const env = await api.getEnv("/api/printcheck");
      if (my !== seq.current) return; // verspätete Antwort verwerfen
      setCheck(env.data); setCheckWarn(env.warnings);
    } catch (e) { if (e instanceof ApiFailure) setErrors(e.errors); }
  }, []);

  useEffect(() => { if (props.active) { loadFert(); loadSlice(); } }, [props.active, loadFert, loadSlice]);
  // Modell/Drucklage geändert: alte Prüfung sofort verwerfen, neu prüfen
  useEffect(() => { setCheck(null); if (props.active) { runCheck(); loadSlice(); } }, [props.revision, props.active, fert?.fingerprint, runCheck, loadSlice]);

  // Laufender Auftrag: Status abfragen, bis er endet
  const running = slice?.status?.state === "läuft";
  useEffect(() => {
    if (!running) return;
    const t = setInterval(loadSlice, 500);
    return () => clearInterval(t);
  }, [running, loadSlice]);

  const result = slice?.result_state === "aktuell" ? slice.result : null;
  const nLayers: number = result?.summary?.layer_count ?? 0;
  useEffect(() => { if (result) setFeats((f) => f ?? new Set(result.summary.features)); }, [result?.key]);
  useEffect(() => {
    if (!result || !layerOn) { setLayer(null); return; }
    let cancelled = false;
    const i = Math.min(layerIdx, nLayers - 1);
    api.get(`/api/slice/layer/${i}`).then((d) => { if (!cancelled) setLayer(d); }).catch((e) => { if (!cancelled && e instanceof ApiFailure) setErrors(e.errors); });
    return () => { cancelled = true; };
  }, [result?.key, layerIdx, layerOn, nLayers]);

  // Ansicht melden: Overlay nur für die aktuelle Revision, Schichten nur für ein aktuelles Ergebnis
  useEffect(() => {
    const overlay = props.active && showOverlay && check && check.revision === props.revision && !layerOn
      ? Object.fromEntries(Object.entries(check.parts).filter(([, v]: any) => v.ok).map(([k, v]: any) => [k, v.triangles])) : null;
    const fit = fitNext.current && !!layer;
    if (fit) fitNext.current = false;
    props.onView({ overlay, overlayCats: cats, layer: props.active && layerOn && result ? layer : null,
      layerFeatures: feats ?? new Set(), bed: fert?.limits?.area ?? null, fitLayer: fit });
  }, [props.active, showOverlay, check, cats, layer, layerOn, feats, result?.key, fert?.limits, props.revision]);

  // Schnelle Folgeauswahlen bauen auf der zuletzt *gewählten* Einstellung auf, nicht auf dem zuletzt geladenen
  // Stand (sonst setzt z. B. die Filamentwahl einen eben gewählten Prozess zurück). Speichern läuft nacheinander.
  const pendingSettings = useRef<any>(null);
  const saveChain = useRef<Promise<void>>(Promise.resolve());
  const save = (patch: any) => {
    setErrors([]);
    const s = pendingSettings.current ?? fert?.settings ?? {};
    const body = { machine: s.machine, process: s.process, filament: s.filament, overrides: s.overrides ?? {}, ...patch };
    if (patch.machine !== undefined && patch.machine !== s.machine) { body.process = null; body.filament = null; }
    pendingSettings.current = body;
    // Auswahl sofort zeigen; bei Maschinenwechsel nicht, denn die passenden Profile kommen erst vom Dienst
    if (patch.machine === undefined) setFert((f: any) => f ? { ...f, settings: { ...f.settings, ...body } } : f);
    const run = async () => {
      try { await api.post("/api/fertigung", body); } catch (e) { if (e instanceof ApiFailure) setErrors(e.errors); }
      if (pendingSettings.current === body) { pendingSettings.current = null; await loadFert(); }
    };
    saveChain.current = saveChain.current.then(run, run);
    return saveChain.current;
  };
  const start = async () => {
    setErrors([]); setBusy(true);
    try { await api.post("/api/slice", {}); fitNext.current = true; await loadSlice(); } catch (e) { if (e instanceof ApiFailure) setErrors(e.errors); }
    setBusy(false);
  };
  const cancel = async () => { try { await api.post("/api/slice/cancel"); } finally { await loadSlice(); } };

  if (!fert) return <div className="props pad muted small">Lade Fertigungsstand…</div>;
  const s = fert.settings ?? {};
  const pr = fert.presets ?? { machine: [], process: [], filament: [] };
  const eng = fert.engine;
  const sup = (s.overrides?.enable_support ?? fert.process_values?.enable_support ?? "0") === "1";
  const st = slice?.status ?? { state: "leer" };

  return (
    <div className="props print" data-testid="print-panel">
      <div className="panel-h">Drucken</div>
      <div className="pad small">
        {eng ? <div data-testid="engine-info">Engine <b>{eng.name} {eng.version}</b> {eng.pinned ? <span className="badge ok">geprüfte Version</span> : <span className="badge warn">abweichende Version</span>}
          <div className="muted">Lokal installiert, nicht mitgeliefert ({eng.license}). Kein Druckstart aus KOMBA Factory.</div></div>
          : <div className="warnbox" data-testid="engine-missing">Keine lokale Slicing-Engine gefunden. Schnellprüfung und Export funktionieren weiter; Schichtberechnung braucht Bambu Studio.</div>}
      </div>
      {eng && <>
        <div className="row"><label>Maschine</label>
          <select data-testid="sel-machine" disabled={props.readOnly} value={s.machine ?? ""} onChange={(e) => save({ machine: e.target.value || null })}>
            <option value="">– wählen –</option>{pr.machine.map((m: any) => <option key={m.name} value={m.name}>{m.name}{m.origin === "eigene" ? " (eigen)" : ""}</option>)}
          </select></div>
        <div className="row"><label>Prozess</label>
          <select data-testid="sel-process" disabled={props.readOnly || !s.machine} value={s.process ?? ""} onChange={(e) => save({ process: e.target.value || null })}>
            <option value="">– wählen –</option>{pr.process.map((m: any) => <option key={m.name} value={m.name}>{m.name}{m.origin === "eigene" ? " (eigen)" : ""}</option>)}
          </select></div>
        <div className="row"><label>Filament</label>
          <select data-testid="sel-filament" disabled={props.readOnly || !s.machine} value={s.filament ?? ""} onChange={(e) => save({ filament: e.target.value || null })}>
            <option value="">– wählen –</option>{pr.filament.map((m: any) => <option key={m.name} value={m.name}>{m.name}{m.origin === "eigene" ? " (eigen)" : ""}</option>)}
          </select></div>
        <div className="row"><label>Stütze</label>
          <label><input type="checkbox" data-testid="opt-support" disabled={props.readOnly || fert.profile_state === "ungewählt"} checked={sup}
            onChange={(e) => save({ overrides: { ...(s.overrides ?? {}), enable_support: e.target.checked ? "1" : "0" } })} /> erzeugen (Profilwert überschrieben)</label></div>
        <div className="pad small" data-testid="profile-state">
          Profilstand: <b>{fert.profile_state}</b>{fert.changed?.length ? ` (geändert: ${fert.changed.join(", ")})` : ""}
          {fert.profile_state === "abweichend" && <div className="warnbox">Installierte Profile oder Engine haben sich geändert. Profil erneut wählen, um den neuen Stand bewusst zu übernehmen.</div>}
          {fert.profile_error && <Errors errors={fert.profile_error} />}
          {fert.process_values && <div className="muted">Schicht {fert.process_values.layer_height} mm · Wände {fert.process_values.wall_loops} · Düse {fert.nozzle} mm ·
            Überhangschwelle {fert.threshold_deg != null ? `${fert.threshold_deg}°` : "Engine-Automatik (ungeprüft)"} · Bauraum {fert.limits?.area?.[2]?.join(" × ")} × {fert.limits?.height ?? "?"} mm</div>}
        </div>
        {!props.readOnly && <ProfileImport onDone={loadFert} />}
        {fert.values && <ProfileValues values={fert.values} readOnly={!!props.readOnly}
          set={(k, v) => { const o = { ...(s.overrides ?? {}) }; if (v == null) delete o[k]; else o[k] = v; return save({ overrides: o }); }} />}
      </>}
      <Errors errors={errors} />

      <div className="panel-h">Schnellprüfung <span className="muted small">Prognose ohne Engine</span>
        <span className="tabs"><button className={showOverlay ? "on" : ""} data-testid="overlay-toggle" onClick={() => setShowOverlay(!showOverlay)}>Overlay</button></span></div>
      <div className="pad small" data-testid="quickcheck">
        {!check ? <span className="muted">prüfe…</span> : <>
          <div className="legend">{Object.keys(CHECK_COLORS).filter((c) => (c !== "ueberhang" && c !== "grenzwertig" || fert.threshold_deg != null) && (c !== "zu_duenn" && c !== "duenn" || check.walls)).map((c) => (
            <label key={c}><input type="checkbox" checked={cats.has(c)} onChange={() => { const n = new Set(cats); n.has(c) ? n.delete(c) : n.add(c); setCats(n); }} />
              <span className="swatch" style={{ background: hex(CHECK_COLORS[c]) }} /> {CHECK_LABEL[c]}</label>))}</div>
          {Object.entries(check.parts).map(([id, v]: any) => <div key={id} className="qc-part" data-testid={`qc-${id}`}>
            <b>{v.label ?? id}</b>
            {v.ok ? <dl>
              <dt>Auflage</dt><dd>{fmt(v.area_mm2.auflage, 0)} mm²</dd>
              <dt>Überhang</dt><dd>{v.area_mm2.ueberhang == null ? <span className="muted">ungeprüft</span> : <>{fmt(v.area_mm2.ueberhang, 0)} mm²{v.first_z?.ueberhang != null && <span className="muted"> ab z = {fmt(v.first_z.ueberhang, 1)} mm</span>}</>}</dd>
              <dt>Brücken</dt><dd data-testid={`qc-bridges-${id}`}>{v.bridges?.length ? `${v.bridges.length}, Spannweite bis ${fmt(Math.max(...v.bridges.map((b: any) => b.span)), 1)} mm` : "keine"}</dd>
              <dt>Wand min.</dt><dd data-testid={`qc-walls-${id}`}>{v.thin_walls == null ? <span className="muted">ungeprüft</span> : v.thin_walls.spots.length ? <span className={v.thin_walls.spots.some((x: any) => x.status === "zu_duenn") ? "bad" : ""}>{fmt(v.thin_walls.min_mm, 2)} mm</span> : `≥ ${fmt(2 * v.thin_walls.line_width, 2)} mm`}</dd>
              <dt>Bauraum</dt><dd>{v.fits == null ? <span className="muted">ungeprüft</span> : v.fits.ok ? <span className="badge ok">passt</span> : <span className="badge bad" title={v.fits.reasons.join("; ")}>zu groß</span>}</dd>
            </dl> : <div className="bad">{v.reason}</div>}
          </div>)}
          {Object.values(check.parts).some((v: any) => v.fits && !v.fits.ok) && <div className="warnbox">{Object.values(check.parts).filter((v: any) => v.fits && !v.fits.ok).map((v: any) => <div key={v.label}>{v.label}: {v.fits.reasons.join("; ")}</div>)}</div>}
          {Object.entries(check.parts).flatMap(([id, v]: any) => (v.bridges ?? []).map((b: any, i: number) => <div key={`b${id}${i}`} className="small" data-testid={`qc-bridge-${id}-${i}`}>Brücke {v.label ?? id}: Spannweite {fmt(b.span, 1)} mm bei z = {fmt(b.z, 2)} mm ({b.art})</div>))}
          {Object.entries(check.parts).flatMap(([id, v]: any) => (v.thin_walls?.spots ?? []).slice(0, 5).map((w: any, i: number) => <div key={`w${id}${i}`} className={w.status === "zu_duenn" ? "small bad" : "small"} data-testid={`qc-wall-${id}-${i}`}>Wand {v.label ?? id}: {fmt(w.thickness, 2)} mm {w.status === "zu_duenn" ? `< Linienbreite ${fmt(v.thin_walls.line_width, 2)} mm – entfällt im Druck` : `< 2 Linien – nur eine Wandlinie`}</div>))}
          {check.walls && <div className="muted">Wanddicken gegen {check.walls.source} = {fmt(check.walls.line_width, 2)} mm.</div>}
          {checkWarn.map((w, i) => <div key={i} className="muted">{w}</div>)}
          {check.unchecked.length > 0 && <div className="muted">Ungeprüft in der Schnellprüfung: {check.unchecked.map((u: any) => `${u.label} (${u.reason})`).join(", ")}.</div>}
          <div className="muted">Freie Inseln: siehe Befunde unten (exakt in Drucklage).</div>
          {check.threshold_deg != null && <div className="muted">Schwelle {check.threshold_deg}° aus {check.threshold_source}.</div>}
        </>}
      </div>

      {check && fert?.threshold_deg != null && <OrientationCompare parts={Object.entries(check.parts).filter(([, v]: any) => v.ok && !v.instance).map(([id, v]: any) => ({ id, label: v.label ?? id }))}
        readOnly={props.readOnly} commit={props.commit} revision={props.revision} focus={orientFocus} />}
      {check && <Findings revision={props.revision} profile={fert?.settings?.process ?? null} profileKey={`${fert?.profile_state}:${fert?.fingerprint ?? ""}`} actions={props.findingActions} sliceKey={slice?.result?.key ?? null}
        onOrient={(part) => setOrientFocus({ part, n: (orientFocus?.n ?? 0) + 1 })} />}

      <PrintPlan revision={props.revision} readOnly={props.readOnly} ready={!!eng && fert?.profile_state === "aktuell"} profileKey={`${fert?.profile_state}:${fert?.fingerprint ?? ""}`} onApplied={loadFert} />

      <div className="panel-h">Schichten <span className="muted small">echte Engine-Berechnung</span></div>
      <div className="pad small" data-testid="slice-section">
        <div className="btnrow" style={{ padding: 0 }}>
          <button className="primary" data-testid="slice-start" disabled={!eng || fert.profile_state !== "aktuell" || running || busy} onClick={start}>Schichten berechnen</button>
          {running && <button data-testid="slice-cancel" onClick={cancel}>Abbrechen</button>}
        </div>
        <div data-testid="slice-state">Status: <b>{st.state}</b>{st.step && running ? ` · ${st.step}` : ""}{st.seconds != null && st.state === "fertig" ? ` · ${fmt(st.seconds, 1)} s` : ""}</div>
        {st.state === "fehler" && <Errors errors={st.errors ?? []} />}
        {slice?.result_state === "veraltet" && <div className="warnbox" data-testid="slice-stale">Ergebnis veraltet ({slice.stale.reason}). Neu berechnen.</div>}
        {result && <div data-testid="slice-result">
          <table><tbody>
            <tr><th>Schichten</th><td data-testid="slice-layers">{result.summary.layer_count}</td></tr>
            <tr><th>Druckzeit</th><td>{dur(result.summary.total_time_s)} <span className="muted">({result.time_source})</span></td></tr>
            <tr><th>Material</th><td>{result.summary.weight_g != null ? `${fmt(result.summary.weight_g, 2)} g` : "fehlt"} · {fmt((result.summary.filament_length_mm ?? 0) / 1000, 2)} m <div className="muted">{result.summary.weight_source}</div></td></tr>
            <tr><th>Stütze</th><td data-testid="slice-support">Prognose: {Object.values(result.support.predicted).some((p: any) => (p.ueberhang_mm2 ?? 0) > 0) ? "nötig laut Schnellprüfung" : "keine"} · Tatsächlich: <b>{result.support.actual ? "erzeugt" : "keine"}</b>
              {result.first_layers.Support && <> ab z = {fmt(result.first_layers.Support.z, 2)} mm</>}</td></tr>
            {result.first_layers.Bridge && <tr><th>Brücken</th><td>ab z = {fmt(result.first_layers.Bridge.z, 2)} mm (Schicht {result.first_layers.Bridge.index + 1})</td></tr>}
            {result.excluded.length > 0 && <tr><th>Nicht berechnet</th><td className="bad">{result.excluded.map((x: any) => `${x.id}: ${x.reason}`).join("; ")}</td></tr>}
            <tr><th>Profile</th><td className="muted">{result.profiles.machine.name} · {result.profiles.process.name} · {result.profiles.filament.name}</td></tr>
          </tbody></table>
          <details><summary>Zeit nach Bahntyp</summary><table><tbody>
            {Object.entries(result.feature_times_s).sort((a: any, b: any) => b[1] - a[1]).map(([k, v]: any) => <tr key={k}><td>{featureDe(k)}</td><td>{dur(v)}</td></tr>)}
          </tbody></table></details>
          <div className="btnrow" style={{ padding: "6px 0" }}>
            <button data-testid="layer-toggle" className={layerOn ? "on" : ""} onClick={() => { setLayerOn(!layerOn); fitNext.current = true; }}>Schichtansicht</button>
          </div>
          {layerOn && <div data-testid="layer-view">
            <input type="range" data-testid="layer-slider" min={0} max={Math.max(0, nLayers - 1)} value={Math.min(layerIdx, nLayers - 1)} onChange={(e) => setLayerIdx(Number(e.target.value))} style={{ width: "100%" }} />
            <div>Schicht <b data-testid="layer-index">{Math.min(layerIdx, nLayers - 1) + 1}</b> / {nLayers} · z = {fmt(layer?.z, 2)} mm</div>
            <div className="legend">{(result.summary.features as string[]).map((f) => (
              <label key={f}><input type="checkbox" checked={feats?.has(f) ?? true} onChange={() => { const n = new Set(feats ?? []); n.has(f) ? n.delete(f) : n.add(f); setFeats(n); }} />
                <span className="swatch" style={{ background: hex(FEATURE_COLORS[f] ?? 0x888888) }} /> {featureDe(f)}{layer && !layer.segments[f] ? <span className="muted"> (hier nicht)</span> : ""}</label>))}</div>
          </div>}
        </div>}
      </div>
    </div>
  );
}


/** E-01: einstellbare Profilwerte je Gruppe. Leer = Profilwert; jede Überschreibung ist sichtbar und einzeln zurücksetzbar. */
function ProfileValues(props: { values: any[]; readOnly: boolean; set: (k: string, v: string | null) => Promise<void> }) {
  const groups = [...new Set(props.values.map((v) => v.group))];
  const n = props.values.filter((v) => v.override != null).length;
  const show = (x: any) => (Array.isArray(x) ? x.join(" / ") : x ?? "–");
  return (
    <details className="pad small profile-values" data-testid="profile-values" open={n > 0}>
      <summary>Profilwerte {n ? <b>({n} überschrieben)</b> : <span className="muted">(alle aus dem Profil)</span>}</summary>
      {groups.map((g) => <div key={g} className="pv-group"><div className="pv-gh">{g}</div>
        {props.values.filter((v) => v.group === g).map((v) => <div key={v.key} className={v.override != null ? "pv-row over" : "pv-row"}>
          <label htmlFor={`pv-${v.key}`} title={v.key}>{v.label}</label>
          {v.type === "enum"
            ? <select id={`pv-${v.key}`} data-testid={`pv-${v.key}`} disabled={props.readOnly} value={String(v.effective ?? "")}
                onChange={(e) => props.set(v.key, e.target.value === String(v.profile) ? null : e.target.value)}>
                {v.effective == null && <option value="">–</option>}
                {v.range.map((o: string) => <option key={o} value={o}>{o === "1" ? "ja" : o === "0" ? "nein" : o}</option>)}</select>
            : <input id={`pv-${v.key}`} data-testid={`pv-${v.key}`} disabled={props.readOnly} defaultValue={String(show(v.effective)).replace("%", "")}
                key={`${v.key}:${v.effective}`} inputMode="decimal" aria-describedby={`pv-h-${v.key}`}
                onKeyDown={(e) => { if (e.key === "Enter") (e.target as HTMLInputElement).blur(); if (e.key === "Escape") { (e.target as HTMLInputElement).value = String(show(v.effective)).replace("%", ""); (e.target as HTMLInputElement).blur(); } }}
                onBlur={(e) => { const t = e.target.value.trim(); if (t === String(show(v.effective)).replace("%", "")) return; props.set(v.key, t === "" ? null : t); }} />}
          <span className="pv-unit">{v.unit}</span>
          <span id={`pv-h-${v.key}`} className="muted pv-prof">{v.override != null ? `Profil: ${show(v.profile)}` : v.type === "enum" ? "" : `${v.range[0]}–${v.range[1]}`}</span>
          {v.override != null && !props.readOnly && <button className="mini" data-testid={`pv-reset-${v.key}`} title="Profilwert verwenden" onClick={() => props.set(v.key, null)}>↺</button>}
        </div>)}
      </div>)}
      <div className="muted">Maschine, Bauraum und Düse kommen nur aus dem Maschinenprofil. Jede Änderung ändert den Profil-Fingerabdruck und macht Schichtergebnisse veraltet.</div>
    </details>
  );
}


/** C-06: eigenes Drucker-/Prozess-/Filamentprofil bewusst übernehmen (z. B. aus Bambu Studio exportiert). */
function ProfileImport(props: { onDone: () => Promise<void> | void }) {
  const [kind, setKind] = useState("filament");
  const [res, setRes] = useState<any>(null);
  const [errs, setErrs] = useState<any[]>([]);
  const [pending, setPending] = useState<string | null>(null);
  const send = async (content: string, allow_update = false) => {
    setErrs([]);
    try {
      const r = await api.post<any>("/api/fertigung/import", { kind, content, allow_update });
      setRes(r); setPending(r.state === "übersprungen" ? content : null);
      await props.onDone();
    } catch (e) { if (e instanceof ApiFailure) { setErrs(e.errors); setRes(null); } }
  };
  return (
    <details className="pad small" data-testid="profile-import">
      <summary>Eigenes Profil importieren…</summary>
      <div className="row"><label>Art</label>
        <select data-testid="profile-import-kind" value={kind} onChange={(e) => setKind(e.target.value)}>
          <option value="machine">Drucker</option><option value="process">Prozess</option><option value="filament">Filament</option></select></div>
      <input type="file" accept=".json,application/json" data-testid="profile-import-file"
        onChange={async (e) => { const f = e.target.files?.[0]; if (f) await send(await f.text()); e.target.value = ""; }} />
      <div className="muted">Muss von einem installierten Profil erben. Skripte werden abgewiesen, Systemprofile nie überschrieben. Gespeichert im lokalen Zustandsordner.</div>
      {res && <div data-testid="profile-import-result" className={res.state === "übersprungen" ? "warnbox" : "info"}>
        „{res.name}“: {res.state}{res.chain ? ` (erbt: ${res.chain.slice(1, 3).join(" → ")})` : ""}{res.hint ? ` – ${res.hint}` : ""}
        {pending && <button className="mini" data-testid="profile-import-replace" onClick={() => send(pending, true)}>Bewusst ersetzen</button>}</div>}
      {errs.length > 0 && <Errors errors={errs} />}
    </details>
  );
}
