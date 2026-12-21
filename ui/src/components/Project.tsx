import { useEffect, useMemo, useRef, useState } from "react";
import { api, ApiFailure, type ApiError } from "../api";
import { Dialog, NumField, Row } from "./Fields";
import type { Commit } from "./Tools";
import { fmt } from "../util";

export function Errors(props: { errors: ApiError[] }) {
  if (!props.errors.length) return null;
  return (
    <div className="errbox" data-testid="errors">
      {props.errors.map((e, i) => (
        <div key={i}><b>{e.code}</b> {e.message}{e.path ? <span className="muted small"> [{e.path}]</span> : null}{e.hint && <div className="small">Abhilfe: {e.hint}</div>}</div>
      ))}
    </div>
  );
}

function FolderInput(props: { value: string; onChange: (s: string) => void; testid?: string }) {
  const [err, setErr] = useState<ApiError[]>([]);
  return (
    <div>
      <div className="flex">
        <input className="grow" data-testid={props.testid} value={props.value} placeholder="z. B. C:\Users\Name\CAD\Gehäuse" onChange={(e) => props.onChange(e.target.value)} />
        <button onClick={async () => { try { const r = await api.post("/api/project/pick-folder"); if (r.path) props.onChange(r.path); } catch (e) { if (e instanceof ApiFailure) setErr(e.errors); } }}>Ordner wählen…</button>
      </div>
      <Errors errors={err} />
    </div>
  );
}

export function ProjectDialog(props: { mode: "open" | "new"; template?: string; onClose: () => void; onDone: () => void }) {
  const [path, setPath] = useState("");
  const [template, setTemplate] = useState(props.template ?? "empty");
  const [errors, setErrors] = useState<ApiError[]>([]);
  const ok = async () => {
    try {
      await api.post(props.mode === "open" ? "/api/project/open" : "/api/project/new", { path, template });
      props.onDone();
    } catch (e) { if (e instanceof ApiFailure) setErrors(e.errors); }
  };
  return (
    <Dialog title={props.mode === "open" ? "Projekt öffnen" : "Neues Projekt"} onClose={props.onClose} testid="dlg-project"
      footer={<><button onClick={props.onClose}>Abbrechen</button><button className="primary" data-testid="project-ok" onClick={ok}>{props.mode === "open" ? "Öffnen" : "Anlegen"}</button></>}>
      <Row label="Ordner"><FolderInput value={path} onChange={setPath} testid="project-path" /></Row>
      {props.mode === "new" && (
        <Row label="Vorlage">
          <select data-testid="project-template" value={template} onChange={(e) => setTemplate(e.target.value)}>
            <option value="empty">Leeres Projekt</option><option value="enclosure">Gehäuse mit Einsteckdeckel</option><option value="plate">Grundplatte</option><option value="pruefkoerper">Druckprüfkörper</option>
          </select>
        </Row>
      )}
      <p className="muted small">{props.mode === "new" ? "Neuer oder leerer Ordner. Vorhandene Dateien werden nie überschrieben. Git wird nicht automatisch eingerichtet; eine .gitignore-Vorlage wird angelegt." : "Ordner mit model.json."}</p>
      <Errors errors={errors} />
    </Dialog>
  );
}

export function StartScreen(props: { onPick: (mode: "open" | "new", template?: string) => void; loadError?: ApiError[] | null; restore?: () => void; reload?: () => void; onOpened?: () => void; onMakerWorld?: () => void }) {
  const [recent, setRecent] = useState<{ path: string; name: string; opened: string }[]>([]);
  const [errors, setErrors] = useState<ApiError[]>([]);
  const [examples, setExamples] = useState<{ examples: { template: string; name: string }[]; folder: string } | null>(null);
  useEffect(() => { api.get("/api/project/recent").then((r) => setRecent(r.recent)).catch(() => undefined); }, []);
  useEffect(() => { api.get("/api/project/examples").then(setExamples).catch(() => undefined); }, []);
  const openExample = async (template: string) => {
    setErrors([]);
    try { await api.post("/api/project/example", { template }); props.onOpened?.(); } catch (e) { if (e instanceof ApiFailure) setErrors(e.errors); }
  };
  const openRecent = async (path: string) => {
    setErrors([]);
    try { await api.post("/api/project/open", { path }); props.onOpened?.(); } catch (e) { if (e instanceof ApiFailure) setErrors(e.errors); }
  };
  return (
    <div className="start" data-testid="start">
      <h1><img src="/favicon.svg" alt="" />KOMBA Factory</h1>
      <p className="muted">Lokale Konstruktion für FDM. Keine Anmeldung, keine KI für normale Bearbeitung nötig.</p>
      {props.loadError && (
        <div className="card">
          <b>Projekt konnte nicht geladen werden</b>
          <Errors errors={props.loadError} />
          <div className="btnrow">
            {props.restore && <button className="primary" data-testid="restore" onClick={props.restore}>Letzten bestätigten Stand wiederherstellen</button>}
            {props.reload && <button onClick={props.reload}>Externen Stand neu laden</button>}
          </div>
        </div>
      )}
      <div className="start-grid">
        <button className="card big" data-testid="start-empty" onClick={() => props.onPick("new", "empty")}><b>Leeres Projekt</b><span>Mit Grundkörpern selbst aufbauen</span></button>
        <button className="card big" data-testid="start-enclosure" onClick={() => props.onPick("new", "enclosure")}><b>Gehäusevorlage</b><span>80 × 50 × 25 mm mit Einsteckdeckel</span></button>
        <button className="card big" data-testid="start-plate" onClick={() => props.onPick("new", "plate")}><b>Grundplatte</b><span>Kleinstes Beispiel mit Bohrung</span></button>
        <button className="card big" data-testid="start-open" onClick={() => props.onPick("open")}><b>Öffnen…</b><span>Vorhandenen Projektordner</span></button>
        {props.onMakerWorld && <button className="card big" data-testid="start-makerworld" onClick={props.onMakerWorld}><b>MakerWorld</b><span>Ideen, Aufträge und Pakete für die Veröffentlichung</span></button>}
      </div>
      {examples && (
        <div className="recent" data-testid="examples">
          <h3>Beispiele</h3>
          <p className="muted small">Öffnet eine eigene Kopie in <span title={examples.folder}>{examples.folder}</span> – das Original bleibt unverändert.</p>
          <div className="start-grid">
            {examples.examples.map((x) => <button key={x.template} className="card big" data-testid={`example-${x.template}`} onClick={() => openExample(x.template)}>
              <b>{x.name}</b><span>{({ enclosure: "Parametrisches Gehäuse, Einsteckdeckel, Anforderungen", pruefkoerper: "Wand, Ausleger, Brücke, Insel, Steg, Kammer – für Drucken", plate: "Kleinstes Beispiel mit Bohrung" } as any)[x.template]}</span></button>)}
          </div>
        </div>
      )}
      {recent.length > 0 && (
        <div className="recent" data-testid="recent">
          <h3>Zuletzt geöffnet</h3>
          {recent.map((r, i) => (
            <button key={r.path} className="recent-item" data-testid={`recent-${i}`} title={r.path} onClick={() => openRecent(r.path)}>
              <b>{r.name}</b><span className="muted small">{r.path}</span><span className="muted small">{r.opened}</span>
            </button>
          ))}
        </div>
      )}
      <Errors errors={errors} />
    </div>
  );
}

export function ExportDialog(props: { model: any; report: any; onClose: () => void; onDone: () => void }) {
  const printParts = props.model.parts.filter((p: any) => p.role !== "reference");
  const [sel, setSel] = useState<string[]>(printParts.map((p: any) => p.id));
  const [stl, setStl] = useState(true);
  const [step, setStep] = useState(true);
  const [perPart, setPerPart] = useState(false);
  const [mf, setMf] = useState(false);
  const [bom, setBom] = useState(false);
  const [paket, setPaket] = useState(false);
  const [mw, setMw] = useState(false);
  const [errors, setErrors] = useState<ApiError[]>([]);
  const [needConfirm, setNeedConfirm] = useState(false);
  const [result, setResult] = useState<any>(null);
  const [busy, setBusy] = useState(false);
  const run = async (confirm: boolean) => {
    setBusy(true); setErrors([]);
    try {
      const env = await api.postEnv("/api/export", { parts: sel, formats: [...(stl ? ["stl"] : []), ...(step ? ["step"] : []), ...(mf ? ["3mf"] : []), ...(bom ? ["bom"] : []), ...(paket ? ["paket"] : []), ...(mw ? ["makerworld"] : [])], step_per_part: perPart, confirm });
      setResult({ ...env.data, warnings: env.warnings });
      setNeedConfirm(false);
      props.onDone();
    } catch (e) {
      if (e instanceof ApiFailure) { setErrors(e.errors); setNeedConfirm(e.errors.some((x) => x.code === "CHECK_FAILED" && x.hint?.includes("confirm"))); }
    } finally { setBusy(false); }
  };
  const openFolder = () => api.post("/api/open-folder", { dir: result?.manifest?.dir ?? "" }).catch(() => undefined);
  const unknown = (props.report?.checks ?? []).filter((c: any) => c.status === "unknown");
  return (
    <Dialog title="Export für den Slicer" onClose={props.onClose} testid="dlg-export" wide
      footer={result ? <><button onClick={openFolder} data-testid="open-export">Exportordner öffnen</button><button className="primary" onClick={props.onClose}>Schließen</button></> :
        <><button onClick={props.onClose}>Abbrechen</button>{needConfirm && <button className="danger" data-testid="export-confirm" onClick={() => run(true)}>Trotz Hinweisen exportieren</button>}<button className="primary" data-testid="export-run" disabled={busy || !sel.length || (!stl && !step && !mf && !bom && !paket && !mw)} onClick={() => run(false)}>{busy ? "Exportiere…" : "Exportieren"}</button></>}>
      {!result && <>
        <Row label="Teile">
          <div>{props.model.parts.map((p: any) => (
            <label key={p.id} className="block">
              <input type="checkbox" disabled={p.role === "reference"} checked={sel.includes(p.id)} onChange={(e) => setSel(e.target.checked ? [...sel, p.id] : sel.filter((x) => x !== p.id))} />
              {p.label} {p.role === "reference" && <span className="muted small">(Referenz, nie gefertigt)</span>}
            </label>
          ))}</div>
        </Row>
        <Row label="Formate">
          <label className="block"><input type="checkbox" checked={stl} onChange={(e) => setStl(e.target.checked)} /> STL je Teil in Drucklage (binär, mm)</label>
          <label className="block"><input type="checkbox" checked={step} onChange={(e) => setStep(e.target.checked)} /> STEP-Baugruppe in Montagelage</label>
          <label className="block"><input type="checkbox" checked={perPart} onChange={(e) => setPerPart(e.target.checked)} /> zusätzlich STEP je Teil</label>
          <label className="block"><input type="checkbox" data-testid="export-3mf" checked={mf} onChange={(e) => setMf(e.target.checked)} /> 3MF mit allen Druckteilen in Drucklage (für Bambu Studio)</label>
          <label className="block"><input type="checkbox" data-testid="export-bom" checked={bom} onChange={(e) => setBom(e.target.checked)} /> Stückliste (CSV; Druckteile und Referenzkörper, keine Bestellung)</label>
          <label className="block"><input type="checkbox" data-testid="export-paket" checked={paket} onChange={(e) => { setPaket(e.target.checked); if (e.target.checked) setBom(true); }} /> Projektpaket: Montageanleitung und Prüfbericht mit offenen Punkten (Markdown)</label>
          <label className="block"><input type="checkbox" data-testid="export-makerworld" checked={mw} onChange={(e) => setMw(e.target.checked)} /> MakerWorld-Paket: geslicte Bambu-Studio-3MF mit generischem Profil, Texte und Tags (MakerWorld.txt), CAD-Demo, Checkliste, ZIP</label>
        </Row>
        {unknown.length > 0 && <div className="small muted" data-testid="export-unknown">Noch ungeprüft ({unknown.length}): {Array.from(new Set(unknown.map((c: any) => String(c.label ?? c.message ?? c.id).replace(/[.\s]+$/, "")))).join(" · ")}</div>}
        <p className="muted small">Export erfolgt nach exports/&lt;revision&gt;/. Vorhandene Ausgaben werden nie ersetzt. Profil, Plattenanordnung, Support und Druckstart bleiben im Slicer.</p>
      </>}
      <Errors errors={errors} />
      {result && (
        <div data-testid="export-result">
          <p>Exportiert nach <b>exports/{result.manifest.dir}</b></p>
          <table><thead><tr><th>Teil</th><th>Datei</th><th>Maße (mm)</th><th>geschlossen</th><th>Prüfung</th></tr></thead>
            <tbody>
              {result.manifest.exported.map((e: any) => (
                <tr key={e.id}><td>{e.label}</td><td>{e.stl?.file ?? "–"}</td><td>{e.stl?.bbox.size.map((x: number) => fmt(x)).join(" × ")}</td><td>{e.stl ? (e.stl.closed ? "ja" : "NEIN") : ""}</td><td>{e.stl ? (e.stl.ok ? "ok" : "Abweichung") : ""}</td></tr>
              ))}
              {result.manifest.threemf && <tr data-testid="export-3mf-row"><td>3MF ({result.manifest.threemf.objects.length} Objekte)</td><td>{result.manifest.threemf.file}</td><td>{result.manifest.threemf.unit}</td><td>{result.manifest.threemf.objects.every((o: any) => o.closed) ? "ja" : "NEIN"}</td><td>{result.manifest.threemf.ok ? "ok (zurückgelesen)" : "Abweichung"}</td></tr>}
              {result.makerworld && <tr data-testid="export-mw-row"><td>MakerWorld</td><td>{result.makerworld.dateien.join(", ")}</td><td>„{result.makerworld.titel}“ · {result.makerworld.tags.length} Tag-Kandidaten</td><td></td><td>{result.makerworld.stand}{result.makerworld.slice?.schaetzung?.zeit_s ? ` · ${(result.makerworld.slice.schaetzung.zeit_s / 3600).toFixed(1)} h, ${Math.round(result.makerworld.slice.schaetzung.gewicht_g)} g (Slicer)` : ""}</td></tr>}
              {result.paket && <tr data-testid="export-paket-row"><td>Projektpaket</td><td>{result.paket.join(", ")}</td><td>Montage, offene Punkte</td><td></td><td>geschrieben</td></tr>}
              {result.manifest.bom && <tr data-testid="export-bom-row"><td>Stückliste</td><td>{result.manifest.bom.file}</td><td>{result.manifest.bom.rows} Positionen</td><td></td><td>{result.manifest.bom.ok ? "ok (zurückgelesen)" : "Abweichung"}</td></tr>}
              {result.manifest.assembly_step && <tr><td>Baugruppe</td><td>{result.manifest.assembly_step.file}</td><td>{result.manifest.assembly_step.bbox.size.map((x: number) => fmt(x)).join(" × ")}</td><td>{result.manifest.assembly_step.solids} Solids</td><td>{result.manifest.assembly_step.ok ? "ok" : "Abweichung"}</td></tr>}
            </tbody></table>
          {result.manifest.excluded.length > 0 && <p className="small muted">Ausgeschlossen: {result.manifest.excluded.map((x: any) => `${x.id} (${x.reason})`).join(", ")}</p>}
          {result.warnings?.length > 0 && <div className="warnbox">{result.warnings.map((w: string, i: number) => <div key={i}>{w}</div>)}</div>}
          {result.makerworld && <div className="lib-swapplan small" data-testid="export-mw">
            <b>MakerWorld</b>: Titel, Beschreibung und Tags stehen in MakerWorld.txt zum Einfügen; alles zusammen in {result.makerworld.zip}.
            {result.makerworld.slice?.datei ? <> Druckprofil: {result.makerworld.slice.datei} ({result.makerworld.slice.profile.machine}, {result.makerworld.slice.profile.filament}).</> : <> Druckprofil/Slice offen: {result.makerworld.slice?.grund}</>}
            {result.makerworld.funktion && <> Funktionsvideo: im Bereich Bewegung den Weg prüfen und „Video aufnehmen“ klicken.</>}
            {result.makerworld.offen.length > 0 && <ul>{result.makerworld.offen.map((o: string, i: number) => <li key={i}>{o}</li>)}</ul>}
            <div className="btnrow"><button className="mini" data-testid="export-mw-open" onClick={() => api.post("/api/makerworld/oeffnen").catch(() => undefined)}>MakerWorld im Browser öffnen</button></div>
            <span className="muted">Hochladen und Anmelden machen Sie selbst; die App sendet nichts.</span>
          </div>}
        </div>
      )}
    </Dialog>
  );
}

export function TestfitDialog(props: { onClose: () => void }) {
  const [res, setRes] = useState<any>(null);
  const [errors, setErrors] = useState<ApiError[]>([]);
  useEffect(() => { api.post("/api/testfit").then(setRes).catch((e) => e instanceof ApiFailure && setErrors(e.errors)); }, []);
  return (
    <Dialog title="Spiel testen" onClose={props.onClose} testid="dlg-testfit" wide
      footer={<>{res && <button onClick={() => api.post("/api/open-folder", { dir: res.dir }).catch(() => undefined)}>Exportordner öffnen</button>}<button className="primary" onClick={props.onClose}>Schließen</button></>}>
      {!res && !errors.length && <p>Erzeuge Prüfsatz…</p>}
      <Errors errors={errors} />
      {res && <>
        <p>Prüfsatz in <b>exports/{res.dir}</b>: ein Steckstück 10 × 6 × 5 mm und vier offene Prüfringe (2 mm Wand, 4 mm Höhe), fünf Einzeldateien, gleiche Druckrichtung. Das Konstruktionsmodell bleibt unverändert.</p>
        <table data-testid="testfit-table"><thead><tr><th>Datei</th><th>Spiel pro Seite</th><th>Innenmaß X × Y (gemessen)</th><th>Außenmaß</th></tr></thead>
          <tbody>{res.parts.map((p: any) => (
            <tr key={p.id}><td>{p.file}</td><td>{p.clearance_per_side != null ? `${fmt(p.clearance_per_side, 2)} mm` : "Steckstück"}</td><td>{p.inner_measured ? p.inner_measured.map((x: number) => fmt(x, 2)).join(" × ") + " mm" : "–"}</td><td>{p.outer.map((x: number) => fmt(x, 2)).join(" × ")}</td></tr>
          ))}</tbody></table>
        <p className="muted small">{res.note} Ein bewährtes Spiel übernehmen Sie bewusst als Parameteränderung (z. B. clearance).</p>
      </>}
    </Dialog>
  );
}

function PrintCompare(props: { proposal: string }) {
  const [res, setRes] = useState<any>(null);
  const [busy, setBusy] = useState(false);
  const [errors, setErrors] = useState<ApiError[]>([]);
  const run = async (slice: boolean) => {
    setBusy(true); setErrors([]);
    try { setRes(await api.post("/api/print/compare", { proposal: props.proposal, slice })); } catch (e) { if (e instanceof ApiFailure) setErrors(e.errors); }
    finally { setBusy(false); }
  };
  const a = res?.states?.ausgang, b = res?.states?.variante;
  const row = (label: string, k: string, f: (v: any) => string) => <tr key={k} data-testid={`pc-${k}`}><td>{label}</td><td>{a?.[k] == null ? "–" : f(a[k])}</td><td><b>{b?.[k] == null ? "–" : f(b[k])}</b></td>
    <td>{res?.delta?.[k] == null ? "" : `${res.delta[k] > 0 ? "+" : ""}${f(res.delta[k])}`}</td></tr>;
  return (
    <div className="small" data-testid="print-compare">
      <div className="btnrow" style={{ padding: 0 }}>
        <button data-testid="pc-run" disabled={busy} onClick={() => run(true)}>{busy ? "berechne beide Stände…" : "Druck vergleichen (gleiches Profil, mit Schichten)"}</button>
        <button className="mini" disabled={busy} onClick={() => run(false)}>nur Schnellprüfung</button>
      </div>
      <Errors errors={errors} />
      {res && <>
        <table><thead><tr><th>gleiches Profil</th><th>Ausgang</th><th>Variante</th><th>Δ</th></tr></thead><tbody>
          {row("Überhang (Prognose)", "ueberhang_mm2", (v) => `${fmt(v, 0)} mm²`)}
          {row("frei beginnende Schichten", "inseln", (v) => String(v))}
          {row("Druckzeit (Engine)", "time_s", (v) => `${fmt(v / 60, 1)} min`)}
          {row("Material", "weight_g", (v) => `${fmt(v, 2)} g`)}
          {row("Filament", "filament_mm", (v) => `${fmt(v / 1000, 2)} m`)}
          <tr data-testid="pc-support"><td>Stütze (tatsächlich)</td><td>{a?.support_actual == null ? "–" : a.support_actual ? "ja" : "nein"}</td><td><b>{b?.support_actual == null ? "–" : b.support_actual ? "ja" : "nein"}</b></td><td /></tr>
        </tbody></table>
        <div className="muted">Profile: {Object.values(res.profiles).join(" · ")} · {res.engine?.name ?? "Engine"} {res.engine?.version ?? ""} · Fingerabdruck {String(res.fingerprint).slice(0, 10)}</div>
      </>}
    </div>
  );
}

export function ProposalPanel(props: {
  proposals: any[]; active: string | null; setActive: (id: string | null) => void; diff: any; showAfter: boolean; setShowAfter: (b: boolean) => void;
  accept: (id: string, hash: string) => void; reject: (id: string) => void; errors: ApiError[]; rebuild?: (id: string) => void; adoptTests?: (tests: any[]) => void;
}) {
  const open = props.proposals.filter((p) => p.status === "valid" || p.status === "invalid");
  const d = props.diff;
  const diffBox = useRef<HTMLDivElement | null>(null);
  // Vergleich und Übernehmen-Knopf liegen unter der Liste: nach der Auswahl in den sichtbaren Bereich holen
  useEffect(() => { if (props.active && d?.proposal?.id === props.active) diffBox.current?.scrollIntoView({ block: "nearest", behavior: "smooth" }); }, [props.active, d?.proposal?.id]);
  return (
    <div className="proposals" data-testid="proposals">
      <div className="panel-h">Vorschläge <span className="badge">{open.length}</span></div>
      {open.length === 0 && <div className="muted small pad">Keine offenen Vorschläge. Agenten legen sie mit <code>cad-cli propose</code> an.</div>}
      {open.map((p) => (
        <div key={p.id} className={"prop-item" + (props.active === p.id ? " sel" : "")} data-testid={`proposal-${p.id}`} role="button" tabIndex={0} aria-pressed={props.active === p.id}
          onKeyDown={(e) => { if (e.key === "Enter" || e.key === " ") { e.preventDefault(); props.setActive(props.active === p.id ? null : p.id); } }}
          onClick={() => props.setActive(props.active === p.id ? null : p.id)}>
          <div><b>{p.summary}</b></div>
          <div className="small muted">{p.id} · {p.status === "valid" ? "gültig" : "ungültig"}{p.stale ? " · veraltet" : ""}{p.tampered ? " · verändert!" : ""}</div>
        </div>
      ))}
      {props.active && d && d.proposal?.id === props.active && (
        <div className="diff" data-testid="diff" ref={diffBox}>
          <div className="btnrow">
            <button data-testid="toggle-before" className={!props.showAfter ? "on" : ""} onClick={() => props.setShowAfter(false)}>Vorher</button>
            <button data-testid="toggle-after" className={props.showAfter ? "on" : ""} onClick={() => props.setShowAfter(true)}>Nachher</button>
          </div>
          <div className="small">Ursprung: {d.proposal.origin} · Basis {d.proposal.base_revision} → {d.proposal.result_revision}</div>
          {d.parameters.length > 0 && <table className="small"><thead><tr><th>Parameter</th><th>alt</th><th>neu</th></tr></thead>
            <tbody>{d.parameters.map((p: any) => <tr key={p.id} data-testid={`diff-param-${p.id}`}><td>{p.id}{p.derived ? " (abgel.)" : ""}</td><td>{fmt(p.old)}</td><td><b>{fmt(p.new)}</b></td></tr>)}</tbody></table>}
          <table className="small"><thead><tr><th>Teil</th><th>Änderung</th><th>Außenmaß neu (Δ)</th><th>ΔV mm³</th></tr></thead>
            <tbody>{d.parts.map((p: any) => <tr key={p.id} data-testid={`diff-part-${p.id}`} className={p.change === "added" ? "ok" : p.change === "removed" ? "bad" : ""}>
              <td>{p.change === "added" ? "＋ " : p.change === "removed" ? "− " : ""}{p.id}</td>
              <td>{({ unchanged: "unverändert", geometry: "Geometrie", definition: "Definition", added: "neu", removed: "entfernt" } as any)[p.change]}</td>
              <td>{(p.size_new ?? p.size_old)?.map((x: number, i: number) => <span key={i}>{i ? " × " : ""}{fmt(x)}{p.size_delta && Math.abs(p.size_delta[i]) > 1e-6 ? <b className="delta"> ({p.size_delta[i] > 0 ? "+" : ""}{fmt(p.size_delta[i])})</b> : null}</span>)}</td>
              <td>{p.volume_delta != null ? fmt(p.volume_delta, 2) : ""}</td></tr>)}</tbody></table>
          {d.requirements?.length > 0 && <table className="small" data-testid="diff-reqs"><thead><tr><th>Anforderung</th><th>vorher</th><th>nachher</th></tr></thead>
            <tbody>{d.requirements.map((r: any) => <tr key={r.id} data-testid={`diff-req-${r.id}`}><td title={r.limit}>{r.label}{r.hard ? "" : " (weich)"}</td>
              <td className={r.old_status === "pass" ? "" : "bad"}>{r.old_value != null ? fmt(r.old_value) : "–"} {r.old_status === "pass" ? "✓" : r.old_status ?? ""}</td>
              <td className={r.new_status === "pass" ? "" : "bad"}><b>{r.new_value != null ? fmt(r.new_value) : "–"}</b> {r.new_status === "pass" ? "✓" : r.new_status ?? ""}</td></tr>)}</tbody></table>}
          {d.checks_available ? <div className="small" data-testid="diff-checks">Prüfstatus: {d.check_summary_old?.pass ?? 0} → {d.check_summary_new?.pass ?? 0} bestanden
            {d.checks_changed?.length ? <ul>{d.checks_changed.map((c: any) => <li key={c.id} className={c.trend === "verschlechtert" || (c.trend === "neu" && c.new !== "pass") ? "bad" : ""} data-testid={`diff-check-${c.id}`}>{c.label}: {c.old ?? "–"} → {c.new ?? "–"} ({c.trend})</li>)}</ul> : " · keine Statusänderung"}</div>
            : <div className="small muted">Prüfstatus vorher/nachher nicht belegt (Bericht nicht verfügbar).</div>}
          {d.features.length > 0 && <div className="small">Features: {d.features.map((f: any) => `${f.part}/${f.feature} (${f.change})`).join(", ")}</div>}
          <div className="small">{d.locks_unchanged && d.requirements_unchanged && d.settings_unchanged ? "Sperren, Anforderungen und Einstellungen unverändert" : <span className="bad">Sperren/Anforderungen verändert!</span>}{d.locked_parameters.length ? ` (gesperrt: ${d.locked_parameters.join(", ")})` : ""}</div>
          {d.new_warnings.length > 0 && <div className="warnbox">{d.new_warnings.map((w: any) => <div key={w.id}>{w.status}: {w.message || w.id}</div>)}</div>}
          {d.proposal.errors?.length > 0 && <Errors errors={d.proposal.errors} />}
          {d.proposal.test_results?.length > 0 && <div className="small" data-testid="proposal-tests"><b>Prüfungen des Agenten</b> <span className="muted">(mit dem Vorschlag gerechnet)</span>
            <table><tbody>{d.proposal.test_results.map((t: any) => <tr key={t.test} data-testid={`proposal-test-${t.test}`}><td><span className={`st ${t.status}`}>{t.status}</span></td><td>{t.label}</td>
              <td>{t.value != null ? `${fmt(t.value, 3)} ${t.unit ?? ""}` : ""}</td><td className="muted">{t.limit ?? ""}</td></tr>)}</tbody></table>
            {props.adoptTests && <button className="mini" data-testid="proposal-tests-adopt" title="Legt diese Prüfungen dauerhaft im Projekt an; sie laufen dann nach jeder Änderung" onClick={() => props.adoptTests!(d.proposal.tests)}>Prüfungen dauerhaft ins Projekt übernehmen</button>}</div>}
          <PrintCompare key={d.proposal.id} proposal={d.proposal.id} />
          <details className="small"><summary>Befehle</summary><pre>{JSON.stringify(d.commands, null, 1)}</pre></details>
          <div className="btnrow">
            <button className="primary" data-testid="proposal-accept" disabled={d.proposal.status !== "valid" || d.proposal.stale || d.proposal.tampered}
              onClick={() => props.accept(d.proposal.id, d.proposal.content_hash)}>Übernehmen</button>
            <button data-testid="proposal-reject" onClick={() => props.reject(d.proposal.id)}>Verwerfen</button>
          </div>
          {d.proposal.stale && <div className="small bad" data-testid="proposal-stale">Vorschlag basiert auf einem veralteten Stand und kann nicht übernommen werden. Deine Änderungen bleiben erhalten.
            {props.rebuild && !d.proposal.tampered && <div><button className="mini" data-testid="proposal-rebuild" onClick={() => props.rebuild!(d.proposal.id)}>Auf aktuellem Stand neu aufbauen</button> (neuer Vorschlag, gleiche Befehle; erst prüfen, dann übernehmen)</div>}</div>}
          <Errors errors={props.errors} />
        </div>
      )}
    </div>
  );
}

export function SettingsDialog(props: { model: any; commit: Commit; onClose: () => void }) {
  const s = props.model.settings ?? {};
  const [bed, setBed] = useState<(number | null)[]>(s.bed ?? [null, null, null]);
  const [minWall, setMinWall] = useState<number | null>(s.min_wall ?? null);
  const ok = async () => {
    const settings: any = {};
    if (minWall != null) settings.min_wall = minWall;
    if (bed.every((x) => x != null)) settings.bed = bed;
    if (await props.commit([{ op: "set_settings", settings }], "Einstellungen")) props.onClose();
  };
  return (
    <Dialog title="Druckraum und FDM-Hinweise" onClose={props.onClose} testid="dlg-settings"
      footer={<><button onClick={props.onClose}>Abbrechen</button><button className="primary" data-testid="tool-ok" onClick={ok}>OK</button></>}>
      <Row label="Nutzbarer Druckraum B × T × H">{[0, 1, 2].map((i) => <NumField key={i} value={bed[i]} width={60} min={1} testid={`bed-${i}`} onCommit={(v) => { const b = [...bed]; b[i] = v; setBed(b); }} />)} mm</Row>
      <Row label="Mindestwandstärke"><NumField value={minWall} min={0.1} onCommit={setMinWall} unit="mm" /></Row>
      <p className="muted small">Geprüft wird die Bounding-Box jeder Drucklage. Keine Zusage zu Sperrzonen oder Werkzeugwegen. Ohne Druckraum meldet die Prüfung „ungeprüft“.</p>
    </Dialog>
  );
}

export function NotesDialog(props: { annotations: any; revision: string; update: (b: any) => Promise<void>; onClose: () => void; at?: { part: string; point: number[] }; refresh?: () => Promise<void> | void }) {
  const [n, setN] = useState({ test_value: "", printer: "", nozzle: "", material: "", layer_height: "", result: "" });
  const [failed, setFailed] = useState(false);
  const [errors, setErrors] = useState<ApiError[]>([]);
  const [big, setBig] = useState<string | null>(null);
  const photo = (note: string, f: File) => {
    const rd = new FileReader();
    rd.onload = async () => {
      setErrors([]);
      try { await api.post("/api/notes/photo", { note, name: f.name, data: String(rd.result).split(",")[1] ?? "" }); await props.refresh?.(); }
      catch (e) { if (e instanceof ApiFailure) setErrors(e.errors); }
    };
    rd.readAsDataURL(f);
  };
  const labels: Record<string, string> = { test_value: "Testwert", printer: "Drucker", nozzle: "Düse", material: "Material", layer_height: "Schichthöhe", result: "Ergebnis" };
  return (
    <Dialog title="Drucknotizen" onClose={props.onClose} testid="dlg-notes" wide footer={<button className="primary" onClick={props.onClose}>Schließen</button>}>
      <table className="small"><thead><tr><th>Revision</th>{Object.values(labels).map((l) => <th key={l}>{l}</th>)}<th>Fotos</th><th /></tr></thead>
        <tbody>{props.annotations.print_notes.map((x: any) => (
          <tr key={x.id} className={x.failed ? "note-failed" : ""} data-testid={`note-row-${x.id}`}><td>{x.revision}{x.failed && <span className="chip bad" title="Fehlschlag bleibt dokumentiert">Fehlschlag</span>}{x.at && <div className="muted small" data-testid="note-at">{x.at.part} @ {x.at.point.map((v: number) => v.toFixed(1)).join(", ")}</div>}</td>{Object.keys(labels).map((k) => <td key={k}>{x[k]}</td>)}
            <td>{(x.photos ?? []).map((f: string) => <img key={f} src={`/api/notes/photo?file=${encodeURIComponent(f)}`} className="note-thumb" alt="Foto" data-testid="note-photo" onClick={() => setBig(f)} />)}
              <label className="mini btn-like" title="Foto anhängen">📷<input type="file" accept="image/png,image/jpeg,image/webp" style={{ display: "none" }} data-testid={`note-photo-${x.id}`} onChange={(e) => { const f = e.target.files?.[0]; if (f) photo(x.id, f); e.target.value = ""; }} /></label></td>
            <td><button className="mini" onClick={() => props.update({ action: "remove_note", id: x.id })}>×</button></td></tr>
        ))}</tbody></table>
      <div className="notes-form">
        {Object.entries(labels).map(([k, l]) => <label key={k}>{l}<input data-testid={`note-${k}`} value={(n as any)[k]} onChange={(e) => setN({ ...n, [k]: e.target.value })} /></label>)}
        <label><input type="checkbox" data-testid="note-failed" checked={failed} onChange={(e) => setFailed(e.target.checked)} /> Fehlschlag</label>
        {props.at && <span className="muted small" data-testid="note-at-new">Stelle: {props.at.part} @ {props.at.point.map((v) => v.toFixed(1)).join(", ")}</span>}
        <button className="primary" data-testid="note-add" onClick={async () => { await props.update({ action: "add_note", note: { ...n, failed, at: props.at } }); setN({ test_value: "", printer: "", nozzle: "", material: "", layer_height: "", result: "" }); setFailed(false); }}>Notiz zu {props.revision} speichern</button>
      </div>
      {big && <div className="note-big" onClick={() => setBig(null)}><img src={`/api/notes/photo?file=${encodeURIComponent(big)}`} alt="Foto groß" /></div>}
      <Errors errors={errors} />
      <p className="muted small">Notizen ändern das Modell nicht. Ein bewährtes Spiel übernehmen Sie nur als explizite Parameteränderung.</p>
    </Dialog>
  );
}

export function VariantDialog(props: { onClose: () => void }) {
  const [name, setName] = useState("");
  const [errors, setErrors] = useState<ApiError[]>([]);
  const [done, setDone] = useState<any>(null);
  return (
    <Dialog title="Als Variante speichern" onClose={props.onClose} testid="dlg-variant"
      footer={done ? <button className="primary" onClick={props.onClose}>Schließen</button> : <><button onClick={props.onClose}>Abbrechen</button><button className="primary" data-testid="variant-ok" onClick={async () => { try { setDone(await api.post("/api/variant", { name })); } catch (e) { if (e instanceof ApiFailure) setErrors(e.errors); } }}>Speichern</button></>}>
      {!done && <Row label="Neuer Ordnername"><input data-testid="variant-name" value={name} onChange={(e) => setName(e.target.value)} /></Row>}
      <p className="muted small">Kopiert das validierte Modell in einen neuen Ordner neben diesem Projekt. Die Quelle bleibt unberührt, bestehende Ziele werden nie überschrieben.</p>
      {done && <p data-testid="variant-done">Variante angelegt: <b>{done.path}</b></p>}
      <Errors errors={errors} />
    </Dialog>
  );
}

export function PinDialog(props: { onSave: (comment: string) => void; onClose: () => void }) {
  const [c, setC] = useState("");
  return (
    <Dialog title="Pin setzen" onClose={props.onClose} testid="dlg-pin"
      footer={<><button onClick={props.onClose}>Abbrechen</button><button className="primary" data-testid="pin-save" onClick={() => props.onSave(c)}>Speichern</button></>}>
      <textarea data-testid="pin-text" autoFocus rows={4} value={c} onChange={(e) => setC(e.target.value)} placeholder="Hinweis an Claude oder Codex, z. B. „Spiel auf 0,25 mm pro Seite erhöhen“" />
      <p className="muted small">Der Pin speichert Teil, lokale Koordinate, Normale, Kamera und Revision. Er löst selbst keine Änderung aus.</p>
    </Dialog>
  );
}

export function Palette(props: { commands: { id: string; label: string; key?: string; run: () => void; enabled?: boolean }[]; onClose: () => void }) {
  const [q, setQ] = useState("");
  const [i, setI] = useState(0);
  const list = useMemo(() => props.commands.filter((c) => c.enabled !== false && c.label.toLowerCase().includes(q.toLowerCase())), [q, props.commands]);
  return (
    <div className="modal-bg" onMouseDown={(e) => e.target === e.currentTarget && props.onClose()}>
      <div className="palette" data-testid="palette">
        <input autoFocus data-testid="palette-input" aria-label="Befehl suchen" role="combobox" aria-expanded="true" aria-controls="pal-list" aria-activedescendant={list[i] ? `pal-${list[i].id}` : undefined} placeholder="Befehl suchen…" value={q} onChange={(e) => { setQ(e.target.value); setI(0); }}
          onKeyDown={(e) => {
            if (e.key === "ArrowDown") { setI(Math.min(i + 1, list.length - 1)); e.preventDefault(); }
            if (e.key === "ArrowUp") { setI(Math.max(i - 1, 0)); e.preventDefault(); }
            if (e.key === "Enter" && list[i]) { props.onClose(); list[i].run(); }
            if (e.key === "Escape") props.onClose();
          }} />
        <div id="pal-list" role="listbox" aria-label="Befehle">
        {list.map((c, k) => <div key={c.id} id={`pal-${c.id}`} role="option" aria-selected={k === i} className={"pal-item" + (k === i ? " sel" : "")} onMouseDown={() => { props.onClose(); c.run(); }}>{c.label}{c.key && <kbd>{c.key}</kbd>}</div>)}
        </div>
      </div>
    </div>
  );
}

/** A-17: Stand aus Verlauf oder Nachbarprojekt vergleichen und einzelne Teile übernehmen (ein Undo-Schritt). */
export function VersionsDialog(props: { commit: (cmds: any[], summary: string) => Promise<boolean>; onClose: () => void }) {
  const [vers, setVers] = useState<any>(null);
  const [source, setSource] = useState("");
  const [diff, setDiff] = useState<any>(null);
  const [plan, setPlan] = useState<any>(null);
  const [errors, setErrors] = useState<ApiError[]>([]);
  const fail = (e: unknown) => { if (e instanceof ApiFailure) setErrors(e.errors); };
  useEffect(() => { api.get("/api/versions").then(setVers, fail); }, []);
  const compare = async (s: string) => {
    setSource(s); setDiff(null); setPlan(null); setErrors([]);
    if (s) try { setDiff(await api.get(`/api/compare?source=${encodeURIComponent(s)}`)); } catch (e) { fail(e); }
  };
  const prepare = async (part: string) => {
    setErrors([]);
    try { setPlan(await api.get(`/api/adopt?source=${encodeURIComponent(source)}&part=${encodeURIComponent(part)}`)); } catch (e) { fail(e); }
  };
  const label = (h: any) => `${h.revision}${h.summary ? " · " + h.summary : ""}${h.time ? " · " + String(h.time).slice(0, 16).replace("T", " ") : ""}`;
  const CH: Record<string, string> = { added: "nur aktuell", removed: "nur in Version", unchanged: "gleich", geometry: "Geometrie anders", definition: "Definition anders" };
  return (
    <Dialog title="Versionen vergleichen" onClose={props.onClose} testid="dlg-versions" wide
      footer={plan ? <><button onClick={() => setPlan(null)}>Zurück</button><button className="primary" data-testid="adopt-ok" disabled={plan.unchanged}
        onClick={async () => { if (await props.commit(plan.commands, `Teil ${plan.part} aus ${source} übernommen`)) { setPlan(null); compare(source); } }}>Übernehmen</button></>
        : <button onClick={props.onClose}>Schließen</button>}>
      <Row label="Vergleichen mit">
        <select data-testid="versions-source" value={source} onChange={(e) => compare(e.target.value)}>
          <option value="">— Stand wählen —</option>
          {vers?.history?.length > 0 && <optgroup label="Verlauf dieses Projekts">{vers.history.map((h: any) => <option key={h.revision} value={h.revision}>{label(h)}</option>)}</optgroup>}
          {vers?.siblings?.length > 0 && <optgroup label="Projekte daneben (Varianten)">{vers.siblings.map((s: string) => <option key={s} value={s}>{s}</option>)}</optgroup>}
        </select>
      </Row>
      {diff && !plan && <>
        <table className="tbl" data-testid="versions-table"><thead><tr><th>Teil</th><th>Unterschied</th><th>Volumen Version → aktuell</th><th></th></tr></thead><tbody>
          {diff.parts.map((p: any) => <tr key={p.id} data-testid={`ver-row-${p.id}`}><td>{p.id}</td><td>{CH[p.change] ?? p.change}</td>
            <td>{p.volume_old != null ? p.volume_old.toFixed(1) : "–"} → {p.volume_new != null ? p.volume_new.toFixed(1) : "–"}{p.volume_delta ? ` (${p.volume_delta > 0 ? "+" : ""}${p.volume_delta.toFixed(1)})` : ""} mm³</td>
            <td>{p.change !== "added" && p.change !== "unchanged" && <button className="mini" data-testid={`ver-adopt-${p.id}`} onClick={() => prepare(p.id)}>Übernehmen…</button>}</td></tr>)}
        </tbody></table>
        {diff.parameters.length > 0 && <p className="small">Parameter: {diff.parameters.map((x: any) => `${x.id} ${x.old ?? "–"} → ${x.new ?? "–"}`).join(" · ")}</p>}
        {diff.features.length > 0 && <p className="small muted">Schritte: {diff.features.map((x: any) => `${x.part}/${x.feature} (${x.change === "added" ? "neu" : x.change === "removed" ? "entfernt" : "geändert"})`).join(" · ")}</p>}
      </>}
      {plan && <div data-testid="adopt-plan">
        <p>Teil <b>{plan.part}</b> wird {plan.replaces ? "durch den Stand aus der Version ersetzt" : "neu angelegt"}. Ein Schritt, rückgängig machbar.</p>
        {plan.unchanged && <p className="muted">Das Teil ist bereits identisch.</p>}
        {plan.dependencies.length > 0 && <table className="tbl"><thead><tr><th>Parameter</th><th>Prüfung</th><th>Aktion</th></tr></thead><tbody>
          {plan.dependencies.map((d: any) => <tr key={d.parameter} data-testid={`adopt-dep-${d.parameter}`}><td>{d.parameter}</td><td>{d.status}</td><td>{d.action}</td></tr>)}</tbody></table>}
        {plan.warnings.map((w: string, i: number) => <div key={i} className="warnbox">{w}</div>)}
      </div>}
      <Errors errors={errors} />
    </Dialog>
  );
}
