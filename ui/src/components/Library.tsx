// Etappe C: Bibliothek (Suche, Werte mit Status/Quelle, Varianten, Bestand), Tausch über Schnittstellen, Datei-Import.
import { useEffect, useState } from "react";
import { api, ApiFailure, type ApiError } from "../api";
import { Dialog, NumField, Row } from "./Fields";
import { Errors } from "./Project";
import { fmt, newId } from "../util";

type Commit = (cmds: any[], summary: string) => Promise<boolean>;
const STATUS_CLS: Record<string, string> = { "bestätigt": "ok", "unbekannt": "unk", "gemessen": "meas" };

export function LibraryDialog(props: { model: any; selectedPart?: string; commit: Commit; onClose: () => void }) {
  const [q, setQ] = useState("");
  const [cat, setCat] = useState("");
  const [list, setList] = useState<any>(null);
  const [cur, setCur] = useState<any>(null);
  const [variant, setVariant] = useState("");
  const [measured, setMeasured] = useState<Record<string, number>>({});
  const [pid, setPid] = useState("");
  const [errors, setErrors] = useState<ApiError[]>([]);
  const [swap, setSwap] = useState<any>(null);
  const [loc, setLoc] = useState("");
  const [qty, setQty] = useState(1);
  const fail = (e: unknown) => { if (e instanceof ApiFailure) setErrors(e.errors); else throw e; };
  const selLib = props.model.parts.find((p: any) => p.id === props.selectedPart && p.library);
  const search = () => api.get(`/api/library?q=${encodeURIComponent(q)}${cat ? `&category=${cat}` : ""}`).then(setList, fail);
  useEffect(() => { const t = window.setTimeout(search, 150); return () => window.clearTimeout(t); }, [q, cat]);
  const open = async (id: string, keep = false) => {
    setErrors([]);
    if (!keep) { setSwap(null); setMeasured({}); }
    try {
      const d = await api.get(`/api/library/item?id=${encodeURIComponent(id)}`);
      setCur(d);
      if (keep) return;
      setVariant(Object.keys(d.item.variants ?? {})[0] ?? "");
      const base = id.split("_")[0].replace(/[^a-z]/g, "") || "teil";
      setPid(newId(base, [...props.model.parts.map((p: any) => p.id), ...(props.model.assembly?.instances ?? []).map((i: any) => i.id)]));
    } catch (e) { fail(e); }
  };
  const it = cur?.item;
  const unknown = it ? Object.entries(it.values).filter(([, v]: any) => v.status === "unbekannt").map(([k]) => k) : [];
  const insert = async () => {
    setErrors([]);
    try {
      const plan = await api.post("/api/library/insert", { item: it.id, part: pid, variant: variant || null, measured });
      if (await props.commit(plan.commands, `${it.name} eingefügt`)) props.onClose();
    } catch (e) { fail(e); }
  };
  const planSwap = async () => {
    setErrors([]);
    try { setSwap(await api.post("/api/library/swap", { part: selLib.id, item: it.id, variant: variant || null, measured })); } catch (e) { fail(e); }
  };
  const setStock = async () => {
    setErrors([]);
    try { await api.post("/api/library/inventory", { item: it.id, variant: variant || "", location: loc, qty }); open(it.id, true); search(); } catch (e) { fail(e); }
  };
  return (
    <Dialog title="Bibliothek" onClose={props.onClose} testid="dlg-library" wide
      footer={<><button onClick={props.onClose}>Schließen</button>
        {it && selLib && <button data-testid="lib-swap" onClick={planSwap}>„{selLib.label}“ hierdurch ersetzen…</button>}
        {it && <button className="primary" data-testid="lib-insert" onClick={insert}>Als Teil einfügen</button>}</>}>
      <div className="lib">
        <div className="lib-list">
          <div className="lib-search">
            <input data-testid="lib-q" placeholder="Suchen: M3, 608, Motor, Pico…" value={q} onChange={(e) => setQ(e.target.value)} autoFocus />
            <select data-testid="lib-cat" value={cat} onChange={(e) => setCat(e.target.value)}><option value="">Alle Kategorien</option>{Object.entries(list?.categories ?? {}).map(([k, v]: any) => <option key={k} value={k}>{v}</option>)}</select>
          </div>
          {(list?.items ?? []).map((x: any) => (
            <div key={x.id} className={"lib-row" + (cur?.item?.id === x.id ? " sel" : "")} data-testid={`lib-item-${x.id}`} onClick={() => open(x.id)}>
              <b>{x.name}</b><span className="muted small"> {list.categories[x.category]} · v{x.version}{x.origin !== "start" ? ` · ${x.origin}` : ""}{x.unknown.length ? ` · ${x.unknown.length} unbekannt` : ""}{x.stock ? ` · Bestand ${x.stock}` : ""}</span>
            </div>))}
          {list && !list.items.length && <p className="muted small">Nichts gefunden.</p>}
        </div>
        <div className="lib-detail">
          {!it ? <p className="muted">Eintrag wählen. Werte zeigen ihren Status: bestätigt (Norm/Datenblatt), unbekannt (selbst messen), gemessen.</p> : <>
            <h3>{it.name}</h3>
            <p className="small muted">Quelle: {it.source} · Lizenz: {it.license} · Version {it.version}</p>
            {it.notes && <p className="small">{it.notes}</p>}
            {(it.warnings ?? []).map((w: string, i: number) => <div key={i} className="warnbox">{w}</div>)}
            <table className="tbl" data-testid="lib-values"><thead><tr><th>Wert</th><th>mm</th><th>Status</th><th>Quelle</th></tr></thead><tbody>
              {Object.entries(it.values).map(([k, v]: any) => <tr key={k} data-testid={`lib-val-${k}`}><td>{k}</td>
                <td>{v.status === "unbekannt" ? <NumField value={measured[k] ?? 0} width={70} min={0} onCommit={(x) => setMeasured({ ...measured, [k]: x })} testid={`lib-measure-${k}`} /> : v.value}</td>
                <td><span className={"lib-st " + STATUS_CLS[measured[k] ? "gemessen" : v.status]}>{measured[k] ? "gemessen" : v.status}</span></td><td className="small muted">{v.source}</td></tr>)}
            </tbody></table>
            {unknown.length > 0 && <p className="small">Unbekannte Werte werden nie geschätzt. Zum Einfügen selbst messen und oben eintragen.</p>}
            {Object.keys(it.variants ?? {}).length > 0 && <Row label="Variante"><select data-testid="lib-variant" value={variant} onChange={(e) => setVariant(e.target.value)}>{Object.entries(it.variants).map(([k, v]: any) => <option key={k} value={k}>{v.label}</option>)}</select></Row>}
            {it.interfaces?.length > 0 && <p className="small">Schnittstellen: {it.interfaces.map((i: any) => `${i.name} (${i.params.join(", ")})`).join(" · ")}</p>}
            <Row label="Teil-ID"><input data-testid="lib-pid" value={pid} onChange={(e) => setPid(e.target.value)} /></Row>
            <div className="lib-stock">
              <b>Bestand</b> {cur.inventory.length ? cur.inventory.map((r: any) => `${r.qty}× ${r.variant ? it.variants[r.variant]?.label ?? r.variant : ""} ${r.location ? "in " + r.location : ""}`).join(" · ") : <span className="muted">keiner</span>}
              <div className="btnrow"><NumField value={qty} width={56} min={0} onCommit={(v) => setQty(Math.round(v))} testid="lib-qty" /><input placeholder="Lagerort" value={loc} onChange={(e) => setLoc(e.target.value)} data-testid="lib-loc" style={{ width: 110 }} /><button className="mini" data-testid="lib-stock-set" onClick={setStock}>Bestand setzen</button></div>
            </div>
            {swap && <div className="lib-swapplan" data-testid="lib-swapplan">
              <b>Tausch {swap.from.name} → {swap.to.name}</b>
              <table className="tbl"><thead><tr><th>Wert</th><th>alt</th><th>neu</th></tr></thead><tbody>{swap.changes.map((c: any) => <tr key={c.parameter}><td>{c.key}</td><td>{c.old}</td><td>{c.new}</td></tr>)}</tbody></table>
              <p className="small" data-testid="lib-affected">Betroffene Teile: {swap.affected.length ? swap.affected.map((a: any) => `${a.label} (über ${a.via.join(", ")})`).join(" · ") : "keine"}</p>
              {swap.conflicts.map((c: any, i: number) => <div key={i} className="warnbox" data-testid="lib-conflict">{c.parameter ? `${c.parameter}: ` : ""}{c.reason}</div>)}
              <button className="primary" data-testid="lib-swap-ok" disabled={!swap.commands.length} onClick={async () => { if (await props.commit(swap.commands, `${swap.from.name} durch ${swap.to.name} ersetzt`)) props.onClose(); }}>Tausch übernehmen</button>
            </div>}
          </>}
        </div>
      </div>
      <Errors errors={errors} />
    </Dialog>
  );
}

export function ImportDialog(props: { model: any; commit: Commit; onClose: () => void }) {
  const [file, setFile] = useState<{ name: string; data: string } | null>(null);
  const [probe, setProbe] = useState<any>(null);
  const [busy, setBusy] = useState(false);
  const [role, setRole] = useState("reference");
  const [pid, setPid] = useState("import");
  const [thick, setThick] = useState(3);
  const [scale, setScale] = useState(1);
  const [errors, setErrors] = useState<ApiError[]>([]);
  const [recon, setRecon] = useState<any>(null);
  const [keepMesh, setKeepMesh] = useState(true);
  const fail = (e: unknown) => { if (e instanceof ApiFailure) setErrors(e.errors); else throw e; };
  const reconstruct = async () => {
    if (!file) return;
    setErrors([]); setBusy(true); setRecon(null);
    try { setRecon(await api.post("/api/import/reconstruct", { name: file.name, data: file.data, part: pid })); } catch (e) { fail(e); } finally { setBusy(false); }
  };
  const takeRecon = async () => {
    if (!file || !recon) return;
    setErrors([]); setBusy(true);
    try {
      const cmds: any[] = [{ op: "add_part", part: { ...recon.part, id: pid, role: role === "print" ? undefined : "reference" } }];
      if (keepMesh) {
        const ids = props.model.parts.map((p: any) => p.id).concat([pid]);
        const r = await api.post<any>("/api/import", { name: file.name, data: file.data, part: newId(`${pid}_netz`.slice(0, 40), ids), role: "reference", thickness: thick, scale: 1 });
        cmds.push(...r.commands);
      }
      if (await props.commit(cmds, `Rekonstruktion ${file.name}`)) props.onClose();
    } catch (e) { fail(e); } finally { setBusy(false); }
  };
  const pick = (f: File) => {
    setErrors([]); setProbe(null); setRecon(null);
    if (f.size > 64 * 1024 * 1024) { setErrors([{ code: "TOO_LARGE", path: "", message: "Datei größer als 64 MB" }]); return; }
    const rd = new FileReader();
    rd.onload = async () => {
      const data = String(rd.result).split(",")[1] ?? "";
      setFile({ name: f.name, data });
      const stem = f.name.replace(/\.[^.]+$/, "").toLowerCase().replace(/[^a-z0-9_]/g, "_").replace(/^[^a-z]+/, "") || "import";
      setPid(newId(stem.slice(0, 30), props.model.parts.map((p: any) => p.id)));
      setBusy(true);
      try { setProbe(await api.post("/api/import/probe", { name: f.name, data })); } catch (e) { fail(e); } finally { setBusy(false); }
    };
    rd.readAsDataURL(f);
  };
  const ok = async () => {
    if (!file) return;
    setErrors([]); setBusy(true);
    try {
      const r = await api.post("/api/import", { name: file.name, data: file.data, part: pid, role, thickness: thick, scale });
      if (await props.commit(r.commands, `Import ${file.name}`)) props.onClose();
    } catch (e) { fail(e); } finally { setBusy(false); }
  };
  const isDxf = probe?.format === "dxf";
  return (
    <Dialog title="Datei importieren" onClose={props.onClose} testid="dlg-import"
      footer={<><button onClick={props.onClose}>Abbrechen</button><button className="primary" data-testid="import-ok" disabled={!probe || busy} onClick={ok}>Importieren</button></>}>
      <Row label="Datei" hint="STEP, STL, 3MF (Körper) oder DXF (Kontur → Extrusion). Wird geprüft und unter imports/ im Projekt abgelegt.">
        <input type="file" accept=".step,.stp,.stl,.3mf,.dxf" data-testid="import-file" onChange={(e) => { const f = e.target.files?.[0]; if (f) pick(f); }} />
      </Row>
      {busy && <p className="muted">Prüfe Datei…</p>}
      {probe && <div data-testid="import-probe" className="small">
        {isDxf ? <p>Kontur {probe.size.map((x: number) => x.toFixed(2)).join(" × ")} mm, {probe.elements} Elemente{probe.hole_patterns.length ? `; Bohrbilder: ${probe.hole_patterns.map((h: any) => `${h.count}× ⌀${h.diameter}`).join(", ")}` : ""}</p>
          : <p>Körper {probe.bbox.size.map((x: number) => x.toFixed(2)).join(" × ")} mm, Volumen {probe.volume.toFixed(2)} mm³{probe.triangles ? `, ${probe.triangles} Dreiecke` : ""}{probe.solids ? `, ${probe.solids} Körper` : ""}</p>}
        {probe.notes.map((n: string, i: number) => <div key={i} className="warnbox">{n}</div>)}
      </div>}
      {probe && !isDxf && <div className="pad small" data-testid="import-recon">
        <button data-testid="import-recon-run" disabled={busy} onClick={reconstruct}>Parametrisch rekonstruieren</button>{" "}
        <span className="muted">2,5D-Körper → Skizzen-Extrusionen; Rest bleibt als Restnetz ausgewiesen</span>
        {recon && <div data-testid="import-recon-result">
          <p><b data-testid="import-recon-status" className={recon.status === "teilweise" ? "bad" : "good"}>{recon.status === "exakt" ? "Exakt rekonstruiert" : recon.status === "angenähert" ? "Angenähert rekonstruiert" : "Teilweise rekonstruiert"}</b>:
            Achse {recon.axis}, {recon.features} Stufen ({recon.levels.map((z: number) => fmt(z, 2)).join(" / ")} mm), {recon.entities} Skizzenelemente
            {recon.hole_patterns.length ? `; Bohrbilder: ${recon.hole_patterns.map((h: any) => `${h.count}× ⌀${fmt(h.diameter, 2)}`).join(", ")}` : ""}</p>
          <p data-testid="import-recon-dev">Abweichung max. {fmt(recon.deviation.max, 4)} mm, mittel {fmt(recon.deviation.mean, 4)} mm ({recon.deviation.samples} Stichproben);
            Restnetz {fmt(recon.residual.missing ?? 0, 2)} mm³ fehlen, {fmt(recon.residual.excess ?? 0, 2)} mm³ zu viel ({fmt(100 * (recon.residual.share ?? 0), 3)} %) · {recon.residual.basis}</p>
          {recon.notes.map((n: string, i: number) => <div key={i} className="warnbox">{n}</div>)}
          <label><input type="checkbox" checked={keepMesh} onChange={(e) => setKeepMesh(e.target.checked)} data-testid="import-recon-keep" /> Netz zusätzlich als Referenz behalten (Vergleich, Restnetz)</label>
          <details><summary>Modellgrenzen</summary><ul>{recon.limits.map((l: string) => <li key={l}>{l}</li>)}</ul><div className="muted">{recon.method}</div></details>
          <button className="primary" data-testid="import-recon-ok" disabled={busy} onClick={takeRecon}>Rekonstruktion übernehmen</button>
        </div>}
      </div>}
      {probe && <>
        <Row label="Teil-ID"><input data-testid="import-pid" value={pid} onChange={(e) => setPid(e.target.value)} /></Row>
        <Row label="Rolle"><select data-testid="import-role" value={role} onChange={(e) => setRole(e.target.value)}><option value="reference">Referenz (nicht gedruckt)</option><option value="print">Druckteil</option></select></Row>
        {isDxf ? <Row label="Dicke"><NumField value={thick} onCommit={setThick} min={0.01} unit="mm" testid="import-thick" /></Row>
          : <Row label="Skalierung" hint="z. B. 25,4 für Zoll, 1000 für Meter"><NumField value={scale} onCommit={setScale} min={0.000001} testid="import-scale" /></Row>}
      </>}
      <Errors errors={errors} />
    </Dialog>
  );
}
