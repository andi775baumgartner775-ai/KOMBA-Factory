import { ArrowUpRight, FolderOpen, Plus, Clock3, HardDrive } from "lucide-react";
import { Brand, Drawing, Showcase } from "./Showcase";
import { useEffect, useMemo, useState } from "react";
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

export function ProjectDialog(props: { mode: "open" | "new"; template?: string; onClose: () => void; onDone: (library:boolean) => void }) {
  const [path, setPath] = useState("");
  const [template, setTemplate] = useState(props.template ?? "empty");
  const [errors, setErrors] = useState<ApiError[]>([]);
  const [saving,setSaving]=useState(false);
  const ok = async () => {
    if (!path.trim()||saving) return;
    setSaving(true);
    try {
      await api.post(props.mode === "open" ? "/api/project/open" : "/api/project/new", { path, template:template==="library"?"empty":template });
      props.onDone(template==="library");
    } catch (e) { if (e instanceof ApiFailure) setErrors(e.errors); }
    finally { setSaving(false); }
  };
  return (
    <Dialog title={props.mode === "open" ? "Projekt öffnen" : "Neues Projekt"} onClose={props.onClose} testid="dlg-project"
      footer={<><button onClick={props.onClose}>Abbrechen</button><button className="primary" disabled={!path.trim()||saving} data-testid="project-ok" onClick={ok}>{props.mode === "open" ? "Öffnen" : "Anlegen"}</button></>}>
      <Row label="Ordner"><FolderInput value={path} onChange={setPath} testid="project-path" /></Row>
      {props.mode === "new" && (
        <Row label="Vorlage">
          <select data-testid="project-template" value={template} onChange={(e) => setTemplate(e.target.value)}>
            <option value="empty">Leeres Projekt</option><option value="library">Leeres Projekt mit Bibliothek öffnen</option><option value="enclosure">Gehäuse mit Einsteckdeckel</option><option value="plate">Grundplatte</option>
          </select>
        </Row>
      )}
      <p className="muted small">{props.mode === "new" ? "Wähle einen neuen oder leeren Projektordner. Vorhandene Dateien bleiben erhalten." : "Ordner mit model.json."}</p>
      <Errors errors={errors} />
    </Dialog>
  );
}

export function StartScreen(props: { onPick: (mode: "open" | "new", template?: string) => void; loadError?: ApiError[] | null; restore?: () => void; reload?: () => void; onOpened?: () => void }) {
  const [recent, setRecent] = useState<{ path: string; name: string; opened: string }[]>([]);
  const [errors, setErrors] = useState<ApiError[]>([]);
  useEffect(() => { api.get("/api/project/recent").then((r) => setRecent(r.recent)).catch(() => undefined); }, []);
  const openRecent = async (path: string) => {
    setErrors([]);
    try { await api.post("/api/project/open", { path }); props.onOpened?.(); } catch (e) { if (e instanceof ApiFailure) setErrors(e.errors); }
  };
  return (
    <div className="start" data-testid="start">
      <header className="home-head"><Brand/><span><HardDrive size={16}/> Lokaler Arbeitsbereich</span></header>
      <main className="home-content">
      <section className="launch">
        <div className="launch-copy">
          <div className="eyebrow"><i/> CAD · 3D-DRUCK</div>
          <h1>Konstruktion starten</h1>
          <p>Erstelle ein neues Modell oder arbeite an einem lokalen Projekt weiter.</p>
          <div className="launch-buttons">
            <button className="primary" data-testid="start-empty" onClick={()=>props.onPick("new","empty")}><Plus/> Neues Projekt</button>
            <button data-testid="start-open" onClick={()=>props.onPick("open")}><FolderOpen/> Projekt öffnen</button>
          </div>
        </div>
        <Showcase/>
      </section>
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
      <h2>Mit Vorlage beginnen</h2>
      <div className="start-grid">
        {[
          ["enclosure","Gehäuse","Mit Einsteckdeckel · 80 × 50 × 25 mm"],
          ["plate","Grundplatte","Mit Bohrung · 80 × 50 × 3 mm"],
          ["library","Bibliothek","Mechanismen, Druck- und Kaufteile"]
        ].map(([id,title,sub])=><button key={id} className="template-card" data-testid={"start-"+id} onClick={()=>props.onPick("new",id)}>
          <Drawing type={id}/><span><b>{title}</b><small>{sub}</small></span><ArrowUpRight size={17}/>
        </button>)}
      </div>
      {recent.length > 0 && (
        <div className="recent" data-testid="recent">
          <h2>Zuletzt geöffnet</h2>
          {recent.map((r, i) => (
            <button key={r.path} className="recent-item" data-testid={`recent-${i}`} title={r.path} onClick={() => openRecent(r.path)}>
              <b><Clock3 size={15}/>{r.name}</b><span className="muted small">{r.path}</span><span className="muted small">{Number.isNaN(Date.parse(r.opened)) ? r.opened : new Date(r.opened).toLocaleString("de-DE",{dateStyle:"medium",timeStyle:"short"})}</span>
            </button>
          ))}
        </div>
      )}
      <Errors errors={errors} />
      </main>
    </div>
  );
}

export function ExportDialog(props: { model: any; report: any; onClose: () => void; onDone: () => void }) {
  const printParts = props.model.parts.filter((p: any) => p.role !== "reference");
  const [sel, setSel] = useState<string[]>(printParts.map((p: any) => p.id));
  const [stl, setStl] = useState(true);
  const [threeMF, setThreeMF] = useState(false);
  const [step, setStep] = useState(true);
  const [perPart, setPerPart] = useState(false);
  const [errors, setErrors] = useState<ApiError[]>([]);
  const [needConfirm, setNeedConfirm] = useState(false);
  const [result, setResult] = useState<any>(null);
  const [busy, setBusy] = useState(false);
  const run = async (confirm: boolean) => {
    setBusy(true); setErrors([]);
    try {
      const env = await api.postEnv("/api/export", { parts: sel, formats: [...(stl ? ["stl"] : []), ...(step ? ["step"] : []), ...(threeMF ? ["3mf"] : [])], step_per_part: perPart, confirm });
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
        <><button onClick={props.onClose}>Abbrechen</button>{needConfirm && <button className="danger" data-testid="export-confirm" onClick={() => run(true)}>Trotz Hinweisen exportieren</button>}<button className="primary" data-testid="export-run" disabled={busy || !sel.length || (!stl && !step && !threeMF)} onClick={() => run(false)}>{busy ? "Exportiere…" : "Exportieren"}</button></>}>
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
          <label className="block"><input type="checkbox" checked={threeMF} onChange={(e) => setThreeMF(e.target.checked)} /> 3MF je Teil in Drucklage</label>
          <label className="block"><input type="checkbox" checked={step} onChange={(e) => setStep(e.target.checked)} /> STEP-Baugruppe in Montagelage</label>
          <label className="block"><input type="checkbox" disabled={!step} checked={perPart} onChange={(e) => setPerPart(e.target.checked)} /> zusätzlich STEP je Teil</label>
        </Row>
        {unknown.length > 0 && <div className="small muted">Ungeprüft: {unknown.map((c: any) => c.label ?? c.id).join(", ")}</div>}
        <p className="muted small">Export erfolgt nach exports/&lt;revision&gt;/. Vorhandene Ausgaben werden nie ersetzt. Profil, Plattenanordnung, Support und Druckstart bleiben im Slicer.</p>
      </>}
      <Errors errors={errors} />
      {result && (
        <div data-testid="export-result">
          <p>Exportiert nach <b>exports/{result.manifest.dir}</b></p>
          <table><thead><tr><th>Teil</th><th>Datei</th><th>Maße (mm)</th><th>geschlossen</th><th>Prüfung</th></tr></thead>
            <tbody>
              {result.manifest.exported.filter((e:any)=>e.stl||e.step_file).map((e: any) => (
                <tr key={e.id}><td>{e.label}</td><td>{[e.stl?.file,e.step_file].filter(Boolean).join(", ")}</td><td>{e.stl?.bbox.size.map((x: number) => fmt(x)).join(" × ")}</td><td>{e.stl ? (e.stl.closed ? "ja" : "NEIN") : ""}</td><td>{e.stl ? (e.stl.ok ? "ok" : "Abweichung") : ""}</td></tr>
              ))}
              {result.manifest.exported.map((e:any)=>e["3mf"] && <tr key={"3mf-"+e.id}><td>{e.label}</td><td>{e["3mf"].file}</td><td>{e["3mf"].bbox.size.map((x:number)=>fmt(x)).join(" × ")}</td><td>ja</td><td>ok</td></tr>)}
              {result.manifest.assembly_step && <tr><td>Baugruppe</td><td>{result.manifest.assembly_step.file}</td><td>{result.manifest.assembly_step.bbox.size.map((x: number) => fmt(x)).join(" × ")}</td><td>{result.manifest.assembly_step.solids} Solids</td><td>{result.manifest.assembly_step.ok ? "ok" : "Abweichung"}</td></tr>}
            </tbody></table>
          {result.manifest.excluded.length > 0 && <p className="small muted">Ausgeschlossen: {result.manifest.excluded.map((x: any) => `${x.id} (${x.reason})`).join(", ")}</p>}
          {result.warnings?.length > 0 && <div className="warnbox">{result.warnings.map((w: string, i: number) => <div key={i}>{w}</div>)}</div>}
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

export function ProposalPanel(props: {
  proposals: any[]; active: string | null; setActive: (id: string | null) => void; diff: any; showAfter: boolean; setShowAfter: (b: boolean) => void;
  accept: (id: string, hash: string) => void; reject: (id: string) => void; errors: ApiError[];
}) {
  const open = props.proposals.filter((p) => p.status === "valid" || p.status === "invalid");
  const d = props.diff;
  return (
    <div className="proposals" data-testid="proposals">
      <div className="panel-h">Vorschläge <span className="badge">{open.length}</span></div>
      {open.length === 0 && <div className="muted small pad">Keine offenen Vorschläge. Agenten legen sie mit <code>cad-cli propose</code> an.</div>}
      {open.map((p) => (
        <div key={p.id} className={"prop-item" + (props.active === p.id ? " sel" : "")} data-testid={`proposal-${p.id}`} onClick={() => props.setActive(props.active === p.id ? null : p.id)}>
          <div><b>{p.summary}</b></div>
          <div className="small muted">{p.id} · {p.status === "valid" ? "gültig" : "ungültig"}{p.stale ? " · veraltet" : ""}{p.tampered ? " · verändert!" : ""}</div>
        </div>
      ))}
      {props.active && d && d.proposal?.id === props.active && (
        <div className="diff" data-testid="diff">
          <div className="btnrow">
            <button data-testid="toggle-before" className={!props.showAfter ? "on" : ""} onClick={() => props.setShowAfter(false)}>Vorher</button>
            <button data-testid="toggle-after" className={props.showAfter ? "on" : ""} onClick={() => props.setShowAfter(true)}>Nachher</button>
          </div>
          <div className="small">Ursprung: {d.proposal.origin} · Basis {d.proposal.base_revision} → {d.proposal.result_revision}</div>
          {d.parameters.length > 0 && <table className="small"><thead><tr><th>Parameter</th><th>alt</th><th>neu</th></tr></thead>
            <tbody>{d.parameters.map((p: any) => <tr key={p.id} data-testid={`diff-param-${p.id}`}><td>{p.id}{p.derived ? " (abgel.)" : ""}</td><td>{fmt(p.old)}</td><td><b>{fmt(p.new)}</b></td></tr>)}</tbody></table>}
          <table className="small"><thead><tr><th>Teil</th><th>Änderung</th><th>Außenmaß neu</th><th>ΔV mm³</th></tr></thead>
            <tbody>{d.parts.map((p: any) => <tr key={p.id} data-testid={`diff-part-${p.id}`}><td>{p.id}</td><td>{({ unchanged: "unverändert", geometry: "Geometrie", definition: "Definition", added: "neu", removed: "entfernt" } as any)[p.change]}</td><td>{p.size_new?.map((x: number) => fmt(x)).join(" × ")}</td><td>{p.volume_delta != null ? fmt(p.volume_delta, 2) : ""}</td></tr>)}</tbody></table>
          {d.features.length > 0 && <div className="small">Features: {d.features.map((f: any) => `${f.part}/${f.feature} (${f.change})`).join(", ")}</div>}
          <div className="small">{d.locks_unchanged && d.requirements_unchanged && d.settings_unchanged ? "Sperren, Anforderungen und Einstellungen unverändert" : <span className="bad">Sperren/Anforderungen verändert!</span>}{d.locked_parameters.length ? ` (gesperrt: ${d.locked_parameters.join(", ")})` : ""}</div>
          {d.new_warnings.length > 0 && <div className="warnbox">{d.new_warnings.map((w: any) => <div key={w.id}>{w.status}: {w.message || w.id}</div>)}</div>}
          {d.proposal.errors?.length > 0 && <Errors errors={d.proposal.errors} />}
          <details className="small"><summary>Befehle</summary><pre>{JSON.stringify(d.commands, null, 1)}</pre></details>
          <div className="btnrow">
            <button className="primary" data-testid="proposal-accept" disabled={d.proposal.status !== "valid" || d.proposal.stale || d.proposal.tampered}
              onClick={() => props.accept(d.proposal.id, d.proposal.content_hash)}>Uebernehmen</button>
            <button data-testid="proposal-reject" onClick={() => props.reject(d.proposal.id)}>Verwerfen</button>
          </div>
          {d.proposal.stale && <div className="small bad">Vorschlag basiert auf einem veralteten Stand und kann nicht übernommen werden.</div>}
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

export function NotesDialog(props: { annotations: any; revision: string; update: (b: any) => Promise<void>; onClose: () => void }) {
  const [n, setN] = useState({ test_value: "", printer: "", nozzle: "", material: "", layer_height: "", result: "" });
  const labels: Record<string, string> = { test_value: "Testwert", printer: "Drucker", nozzle: "Düse", material: "Material", layer_height: "Schichthöhe", result: "Ergebnis" };
  return (
    <Dialog title="Drucknotizen" onClose={props.onClose} testid="dlg-notes" wide footer={<button className="primary" onClick={props.onClose}>Schließen</button>}>
      <table className="small"><thead><tr><th>Revision</th>{Object.values(labels).map((l) => <th key={l}>{l}</th>)}<th /></tr></thead>
        <tbody>{props.annotations.print_notes.map((x: any) => (
          <tr key={x.id}><td>{x.revision}</td>{Object.keys(labels).map((k) => <td key={k}>{x[k]}</td>)}<td><button className="mini" onClick={() => props.update({ action: "remove_note", id: x.id })}>×</button></td></tr>
        ))}</tbody></table>
      <div className="notes-form">
        {Object.entries(labels).map(([k, l]) => <label key={k}>{l}<input data-testid={`note-${k}`} value={(n as any)[k]} onChange={(e) => setN({ ...n, [k]: e.target.value })} /></label>)}
        <button className="primary" data-testid="note-add" onClick={async () => { await props.update({ action: "add_note", note: n }); setN({ test_value: "", printer: "", nozzle: "", material: "", layer_height: "", result: "" }); }}>Notiz zu {props.revision} speichern</button>
      </div>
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
        <input autoFocus placeholder="Befehl suchen…" value={q} onChange={(e) => { setQ(e.target.value); setI(0); }}
          onKeyDown={(e) => {
            if (e.key === "ArrowDown") { setI(Math.min(i + 1, list.length - 1)); e.preventDefault(); }
            if (e.key === "ArrowUp") { setI(Math.max(i - 1, 0)); e.preventDefault(); }
            if (e.key === "Enter" && list[i]) { props.onClose(); list[i].run(); }
            if (e.key === "Escape") props.onClose();
          }} />
        {list.map((c, k) => <div key={c.id} className={"pal-item" + (k === i ? " sel" : "")} onMouseDown={() => { props.onClose(); c.run(); }}>{c.label}{c.key && <kbd>{c.key}</kbd>}</div>)}
      </div>
    </div>
  );
}
