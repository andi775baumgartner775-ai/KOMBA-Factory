// Vision: Lösungsbibliothek mit Praxisnachweisen, Werkzeuge der KI (Freigabe durch den Menschen), Kennzahlen,
// und "mehr Platz": Auswirkung einer Maßänderung auf Teile, Nachbarabstände und Prüfungen. Alles ohne KI bedienbar.
import { useEffect, useMemo, useState } from "react";
import { api, ApiFailure, type ApiError } from "../api";
import { Dialog } from "./Fields";
import { Errors } from "./Project";

const STUFEN: [string, string][] = [["digital", "digital gebaut"], ["bewegung", "Bewegung geprüft"], ["gedruckt", "gedruckt"], ["dauertest", "Dauertest"]];
const fmt = (v: any, d = 2) => (typeof v === "number" ? (Math.round(v * 10 ** d) / 10 ** d).toLocaleString("de-DE") : v ?? "–");

/** Nachweisleiter: welche Stufen diese Version belegt hat; Fehlschläge bleiben sichtbar. */
export function Leiter(props: { n: any; klein?: boolean }) {
  const n = props.n ?? {};
  const best = STUFEN.findIndex(([k]) => k === n.stufe);
  return (
    <span className={"leiter" + (props.klein ? " klein" : "")} data-testid="leiter" title={`Nachweis: ${n.stufe_label ?? "ohne Nachweis"}${n.fehlgeschlagen ? ` · ${n.fehlgeschlagen} Fehlschlag/Fehlschläge` : ""}`}>
      {STUFEN.map(([k, l], i) => <span key={k} className={"sprosse" + (i <= best ? " an" : "") + ((n.stufen?.[k]?.fehlgeschlagen ?? 0) > 0 ? " fehl" : "")}>{!props.klein && l}</span>)}
      {n.fehlgeschlagen > 0 && <span className="leiter-fehl">{n.fehlgeschlagen} ✗</span>}
    </span>
  );
}

export function LoesungenDialog(props: { model: any; readOnly: boolean; commit: (cmds: any[], summary: string) => Promise<boolean>; onClose: () => void; start?: string }) {
  const [tab, setTab] = useState(props.start ?? "suchen");
  const [errors, setErrors] = useState<ApiError[]>([]);
  const fail = (e: unknown) => { if (e instanceof ApiFailure) setErrors(e.errors); else throw e; };
  return (
    <Dialog title="Lösungen" onClose={props.onClose} testid="dlg-loesungen" wide footer={<button onClick={props.onClose}>Schließen</button>}>
      <div className="db">
        <div className="db-bar-top">
          <div className="tabs" role="tablist">
            {([["suchen", "Suchen und einsetzen"], ["projekt", "Im Projekt"], ["werkzeuge", "Werkzeuge"], ["kennzahlen", "Kennzahlen"]] as const).map(([k, l]) =>
              <button key={k} role="tab" aria-selected={tab === k} className={tab === k ? "on" : ""} data-testid={`loe-tab-${k}`} onClick={() => { setErrors([]); setTab(k); }}>{l}</button>)}
          </div>
        </div>
        <Errors errors={errors} />
        {tab === "suchen" && <Suchen {...props} fail={fail} clear={() => setErrors([])} />}
        {tab === "projekt" && <ImProjekt readOnly={props.readOnly} fail={fail} clear={() => setErrors([])} />}
        {tab === "werkzeuge" && <Werkzeuge fail={fail} clear={() => setErrors([])} />}
        {tab === "kennzahlen" && <KennzahlenTab fail={fail} clear={() => setErrors([])} />}
      </div>
    </Dialog>
  );
}

function Suchen(props: { model: any; readOnly: boolean; commit: (cmds: any[], summary: string) => Promise<boolean>; fail: (e: unknown) => void; clear: () => void }) {
  const [q, setQ] = useState("");
  const [kat, setKat] = useState("");
  const [data, setData] = useState<any>(null);
  const [sel, setSel] = useState<string | null>(null);
  const [det, setDet] = useState<any>(null);
  const [ein, setEin] = useState<Record<string, number>>({});
  const [at, setAt] = useState<[number, number, number]>([0, 0, 0]);
  const [plan, setPlan] = useState<any>(null);
  const [test, setTest] = useState<any>(null);
  const [busy, setBusy] = useState("");
  const [done, setDone] = useState("");
  useEffect(() => {
    const t = setTimeout(() => api.get(`/api/loesungen?q=${encodeURIComponent(q)}${kat ? `&kategorie=${kat}` : ""}`).then(setData, props.fail), 180);
    return () => clearTimeout(t);
  }, [q, kat]);
  const item = data?.items?.find((x: any) => x.id === sel);
  useEffect(() => {
    if (!sel) { setDet(null); return; }
    setPlan(null); setTest(null); setDone("");
    api.get(`/api/loesungen/detail?id=${encodeURIComponent(sel)}`).then((d) => {
      setDet(d);
      const v: Record<string, number> = {};
      for (const [k, e] of Object.entries<any>(d.rezept.eingaben)) v[k] = e.standard;
      for (const [k, e] of Object.entries<any>(d.erfahrungswerte ?? {})) v[k] = e.wert;
      for (const [k, w] of Object.entries<any>(item?.vorbelegung ?? {})) v[k] = w;
      setEin(v);
    }, props.fail);
  }, [sel]);
  const herkunft = (k: string) => (item?.vorbelegung?.[k] !== undefined && ein[k] === item.vorbelegung[k] ? "Aufgabe" : det?.erfahrungswerte?.[k] && ein[k] === det.erfahrungswerte[k].wert ? "Erfahrung" : det && ein[k] === det.rezept.eingaben[k].standard ? "Standard" : "Eingabe");
  const planen = async () => {
    props.clear(); setBusy("plan");
    try { setPlan(await api.post("/api/loesungen/plan", { id: sel, eingaben: ein, at, erfahrung: false })); } catch (e) { setPlan(null); props.fail(e); } finally { setBusy(""); }
  };
  const einsetzen = async () => {
    if (!plan) return;
    const cmds = [...plan.commands, ...plan.requirements, ...plan.tests.map((t: any) => ({ op: "set_test", test: t }))];
    if (await props.commit(cmds, `Lösung eingesetzt: ${plan.name} (${plan.praefix})`)) setDone(`${plan.name} eingesetzt (${plan.praefix}). Ein Schritt zurück nimmt alles wieder heraus.`);
  };
  const selbsttest = async () => {
    props.clear(); setBusy("test"); setTest(null);
    try { setTest(await api.post("/api/loesungen/pruefen", { id: sel })); api.get(`/api/loesungen/detail?id=${encodeURIComponent(sel!)}`).then(setDet); } catch (e) { props.fail(e); } finally { setBusy(""); }
  };
  const r = det?.rezept;
  const rueck = r ? Object.entries<any>(r.eingaben).filter(([k, e]) => e.hinweis && herkunft(k) === "Standard") : [];
  return (
    <>
      <div className="db-bar-top">
        <input data-testid="loe-q" autoFocus placeholder="Was soll es leisten? z. B. Deckel bei 110 Grad offen halten" value={q} onChange={(e) => setQ(e.target.value)} />
        <select value={kat} onChange={(e) => setKat(e.target.value)} aria-label="Kategorie"><option value="">alle Arten</option>{Object.entries<any>(data?.kategorien ?? {}).map(([k, v]) => <option key={k} value={k}>{v}</option>)}</select>
      </div>
      <div className="db-body">
        <div className="db-list">
          <table className="db-table" data-testid="loe-list"><thead><tr><th>Lösung</th><th>Nachweis</th><th>Passt zur Aufgabe</th></tr></thead><tbody>
            {(data?.items ?? []).map((x: any) => <tr key={x.id} className={x.id === sel ? "sel" : ""} onClick={() => setSel(x.id)} data-testid={`loe-item-${x.id}`}>
              <td><b>{x.name}</b><div className="muted small">{x.kategorie_label} · v{x.version}{x.autor !== "eingebaut" ? ` · ${x.autor === "agent" ? "von KI entwickelt" : "eigenes Werkzeug"}` : ""}</div></td>
              <td><Leiter n={x.nachweis} klein /></td>
              <td className="small">{x.treffer.erfuellt.map((f: any, i: number) => <span key={i} className="chip ok">{f.groesse} {fmt(f.wert)} {f.einheit} ✓</span>)}
                {x.treffer.verfehlt.map((f: any, i: number) => <span key={i} className="chip bad" title={`möglich: ${f.bereich}`}>{f.groesse} {fmt(f.wert)} {f.einheit}: nur {f.bereich}</span>)}</td>
            </tr>)}
          </tbody></table>
          {data && !data.items.length && <p className="muted small" style={{ padding: 8 }}>Keine Lösung für diese Aufgabe. Ohne passende Lösung konstruieren Sie selbst oder lassen Geisto ein Werkzeug entwickeln; es wird erst nach Ihrer Freigabe dauerhaft.</p>}
        </div>
        <div className="db-detail" data-testid="loe-detail">
          {!r && <p className="muted">Lösung wählen. Gesucht wird nach Funktion; Zahlen mit Einheit (110 Grad, 40 mm) werden mit den Einsatzgrenzen verglichen.</p>}
          {r && <>
            <h3>{r.name} <span className="muted small">v{r.version} · {det.hash}</span></h3>
            <Leiter n={det.nachweis} />
            <p className="small">{r.beschreibung}</p>
            <div className="db-sub">Eingaben und Annahmen</div>
            <table className="kv" data-testid="loe-eingaben"><tbody>
              {Object.entries<any>(r.eingaben).map(([k, e]) => <tr key={k}><th>{e.label}</th><td>
                <input type="number" step="any" data-testid={`loe-in-${k}`} value={ein[k] ?? ""} min={e.min} max={e.max} style={{ width: 80 }}
                  onChange={(ev) => { setPlan(null); setEin({ ...ein, [k]: ev.target.value === "" ? NaN : Number(ev.target.value) }); }} /> {e.einheit}
                <span className="muted small"> [{fmt(e.min)} … {fmt(e.max)}] · <span className={"herkunft h-" + herkunft(k)}>{herkunft(k)}</span></span>
                {det.erfahrungswerte?.[k] && <div className="small ok-ink">Erfahrung: {det.erfahrungswerte[k].text}</div>}
              </td></tr>)}
              <tr><th>Einsatzpunkt</th><td>{[0, 1, 2].map((i) => <input key={i} type="number" step="any" aria-label={"XYZ"[i]} value={at[i]} style={{ width: 64, marginRight: 4 }} onChange={(ev) => { setPlan(null); const a = [...at] as [number, number, number]; a[i] = Number(ev.target.value); setAt(a); }} />)} mm</td></tr>
            </tbody></table>
            {rueck.length > 0 && <div className="warnbox small" data-testid="loe-rueckfragen"><b>Rückfragen vor dem Einsetzen:</b>{rueck.map(([k, e]) => <div key={k}>{e.label}: {e.hinweis}</div>)}</div>}
            <div className="btnrow">
              <button data-testid="loe-plan" onClick={planen} disabled={busy !== "" || Object.values(ein).some((v) => Number.isNaN(v))}>{busy === "plan" ? "Prüfe…" : "Plan prüfen"}</button>
              <button className="primary" data-testid="loe-einsetzen" onClick={einsetzen} disabled={!plan || props.readOnly}>Einsetzen</button>
              <button data-testid="loe-selbsttest" onClick={selbsttest} disabled={busy !== ""} title="Alle Testfälle bauen und prüfen, Bewegung lückenlos">{busy === "test" ? "Selbsttest läuft…" : "Selbsttest"}</button>
            </div>
            {done && <div className="okbox small" data-testid="loe-done">{done}</div>}
            {plan && <div className="lib-swapplan small" data-testid="loe-planbox">
              <b>Plan:</b> {plan.commands.filter((c: any) => c.op === "add_part").length} Teile, {plan.commands.filter((c: any) => c.op === "add_parameter").length} gesperrte Parameter ({plan.praefix}…),
              {" "}{plan.tests.length} Prüfungen, {plan.requirements.length} harte Bedingungen.
              {plan.notes.slice(1).map((n: string, i: number) => <div key={i} className="muted">{n}</div>)}
            </div>}
            {test && <div className="lib-swapplan small" data-testid="loe-testbox">
              <b className={test.bestanden ? "ok-ink" : "bad-ink"}>Selbsttest {test.bestanden ? "bestanden" : "nicht bestanden"}</b> · {test.bewegung_text} · {fmt(test.dauer_s, 1)} s
              {test.faelle.map((f: any, i: number) => <div key={i}>{f.bestanden ? "✓" : "✗"} {f.name} <span className="muted">({f.erwartet === "gueltig" ? "gültig" : "ungültig"}){f.meldung ? ` – ${f.meldung}` : ""}</span></div>)}
              {test.maengel.map((m: string, i: number) => <div key={i} className="bad-ink">Mangel: {m}</div>)}
              {test.vorschau_png && <img className="loe-vorschau" alt="Vorschau" src={`data:image/png;base64,${test.vorschau_png}`} />}
            </div>}
            <Grenzen g={r.grenzen} />
            {r.versuche.length > 0 && <><div className="db-sub">Versuche mit messbarem Ziel</div><ul className="db-eig">{r.versuche.map((v: any, i: number) => <li key={i}><b>{v.name}</b>: {v.messgroesse}{zielText(v)}. <span className="muted">{v.methode}</span></li>)}</ul></>}
            <Nachweise list={det.nachweise} fruehere={det.fruehere} />
            {r.doku && <><div className="db-sub">Bedienung</div><p className="small">{r.doku}</p></>}
          </>}
        </div>
      </div>
    </>
  );
}

function zielText(v: any) {
  if (v.ziel_min != null && v.ziel_max != null) return ` (Ziel ${fmt(v.ziel_min)}–${fmt(v.ziel_max)} ${v.einheit})`;
  if (v.ziel_min != null) return ` (Ziel ≥ ${fmt(v.ziel_min)} ${v.einheit})`;
  if (v.ziel_max != null) return ` (Ziel ≤ ${fmt(v.ziel_max)} ${v.einheit})`;
  return "";
}

function Grenzen(props: { g: any }) {
  const g = props.g;
  const rows: [string, any][] = [["Maße", g.masse], ["Spiel", g.spiel], ["Bewegungsraum", g.bewegungsraum], ["Druckrichtung", g.druckrichtung], ["Material", g.material]];
  return (
    <>
      <div className="db-sub">Einsatzgrenzen</div>
      <table className="kv" data-testid="loe-grenzen"><tbody>
        {rows.map(([l, v]) => <tr key={l}><th>{l}</th><td>{v || <span className="muted">nicht angegeben</span>}</td></tr>)}
        {g.fremdteile.length > 0 && <tr><th>Zukaufteile</th><td>{g.fremdteile.map((f: any, i: number) => <div key={i}>{f.anzahl}× {f.text}</div>)}</td></tr>}
        {g.montage.length > 0 && <tr><th>Montage</th><td><ol className="db-eig">{g.montage.map((m: string, i: number) => <li key={i}>{m}</li>)}</ol></td></tr>}
        {g.fehlerbilder.length > 0 && <tr><th>Bekannte Fehlerbilder</th><td>{g.fehlerbilder.map((m: string, i: number) => <div key={i} className="warn-ink">{m}</div>)}</td></tr>}
      </tbody></table>
    </>
  );
}

function Nachweise(props: { list: any[]; fruehere?: any[] }) {
  return (
    <>
      <div className="db-sub">Nachweise dieser Version</div>
      {!props.list?.length && <p className="muted small">Noch keine. Selbsttest belegt „digital gebaut“ und „Bewegung geprüft“; Druck und Dauertest tragen Sie nach dem Versuch ein.</p>}
      {props.list?.length > 0 && <table className="db-table" data-testid="loe-nachweise"><thead><tr><th>Datum</th><th>Stufe</th><th>Ergebnis</th><th>Bedingungen</th><th>Version</th></tr></thead><tbody>
        {props.list.map((n: any) => <tr key={n.id} className={n.ergebnis === "fehlgeschlagen" ? "fehlzeile" : ""}>
          <td>{n.datum.slice(0, 10)}</td><td>{n.stufe_label}{n.variante ? " (Variante)" : ""}</td>
          <td>{n.ergebnis === "bestanden" ? "bestanden" : <span className="bad-ink">fehlgeschlagen: {n.fehlerbild}</span>}</td>
          <td className="small">{[n.bedingungen?.maschine, n.bedingungen?.material, n.bedingungen?.profil].filter(Boolean).join(" · ") || (n.quelle === "selbsttest" ? "Selbsttest" : "–")}</td>
          <td className="small">v{n.version}</td></tr>)}
      </tbody></table>}
      {props.fruehere?.length ? <p className="muted small">Frühere Versionen: {props.fruehere.map((f: any) => `v${f.version}: ${f.bestanden} bestanden, ${f.fehlgeschlagen} fehlgeschlagen`).join(" · ")} – gelten nicht für diese Version.</p> : null}
    </>
  );
}

function ImProjekt(props: { readOnly: boolean; fail: (e: unknown) => void; clear: () => void }) {
  const [data, setData] = useState<any>(null);
  const [form, setForm] = useState<any>(null);
  const [msg, setMsg] = useState("");
  const load = () => api.get("/api/loesungen/projekt").then(setData, props.fail);
  useEffect(() => { load(); }, []);
  const melden = async () => {
    props.clear(); setMsg("");
    const n: any = { stufe: form.stufe, ergebnis: form.ergebnis, fehlerbild: form.fehlerbild ?? "", notiz: form.notiz ?? "",
      messwerte: Object.entries<any>(form.mess ?? {}).filter(([, v]) => v !== "" && v != null).map(([k, v]) => ({ versuch: k, wert: Number(v) })) };
    for (const k of ["zyklen", "zeit_h", "material_g", "eingriffe", "abweichung_mm"]) if (form[k] !== undefined && form[k] !== "") n[k] = k === "zyklen" || k === "eingriffe" ? Math.round(Number(form[k])) : Number(form[k]);
    try { const r = await api.post("/api/loesungen/nachweis", { teil: form.teil, nachweis: n }); setMsg(r.hinweis); setForm(null); load(); } catch (e) { props.fail(e); }
  };
  return (
    <div data-testid="loe-projekt">
      {data && !data.einsaetze.length && <p className="muted">Im Projekt ist noch keine Lösung aus der Bibliothek eingesetzt.</p>}
      {msg && <div className="okbox small">{msg}</div>}
      {(data?.einsaetze ?? []).map((e: any) => <div key={e.praefix} className="lib-swapplan" data-testid={`loe-einsatz-${e.praefix}`}>
        <b>{e.name}</b> <span className="muted small">v{e.version} · {e.praefix} · {e.bibliothek}{e.neuere_version ? ` · neuere Version v${e.neuere_version} verfügbar` : ""}</span>
        <div><Leiter n={e.nachweis} /></div>
        <div className="small">{e.teile.map((t: any) => <span key={t.id} className={"chip " + (t.zustand === "unverändert" ? "ok" : "warn")}>{t.label}: {t.zustand}</span>)}</div>
        {e.hinweis && <div className="warnbox small">{e.hinweis}</div>}
        {!props.readOnly && <button className="mini" data-testid={`loe-melden-${e.praefix}`} onClick={() => setForm({ teil: e.teile[0].id, stufe: "gedruckt", ergebnis: "bestanden", versuche: e.versuche, mess: {} })}>Nachweis eintragen</button>}
        {form && form.teil && e.teile.some((t: any) => t.id === form.teil) && <div className="lib-stock small" data-testid="loe-nachweis-form">
          <div className="btnrow">
            <select value={form.teil} onChange={(ev) => setForm({ ...form, teil: ev.target.value })}>{e.teile.map((t: any) => <option key={t.id} value={t.id}>{t.label}</option>)}</select>
            <select data-testid="nw-stufe" value={form.stufe} onChange={(ev) => setForm({ ...form, stufe: ev.target.value })}><option value="gedruckt">gedruckt</option><option value="dauertest">Dauertest</option></select>
            <select data-testid="nw-ergebnis" value={form.ergebnis} onChange={(ev) => setForm({ ...form, ergebnis: ev.target.value })}><option value="bestanden">bestanden</option><option value="fehlgeschlagen">fehlgeschlagen</option></select>
          </div>
          {form.versuche.map((v: any) => <div key={v.name}>{v.name}: <input type="number" step="any" style={{ width: 80 }} value={form.mess[v.name] ?? ""} onChange={(ev) => setForm({ ...form, mess: { ...form.mess, [v.name]: ev.target.value } })} /> {v.einheit}<span className="muted">{zielText(v)}</span></div>)}
          {form.ergebnis === "fehlgeschlagen" && <div>Fehlerbild: <input data-testid="nw-fehlerbild" style={{ width: "70%" }} value={form.fehlerbild ?? ""} onChange={(ev) => setForm({ ...form, fehlerbild: ev.target.value })} /></div>}
          {form.stufe === "dauertest" && <div>Zyklen: <input type="number" value={form.zyklen ?? ""} onChange={(ev) => setForm({ ...form, zyklen: ev.target.value })} /></div>}
          <div className="btnrow">
            {([["zeit_h", "Zeit bis Funktion (h)"], ["material_g", "Material (g)"], ["eingriffe", "Eingriffe"], ["abweichung_mm", "größte Abweichung (mm)"]] as const).map(([k, l]) =>
              <label key={k}>{l} <input type="number" step="any" style={{ width: 60 }} value={form[k] ?? ""} onChange={(ev) => setForm({ ...form, [k]: ev.target.value })} /></label>)}
          </div>
          <div className="btnrow"><button onClick={() => setForm(null)}>Abbrechen</button><button className="primary" data-testid="nw-speichern" onClick={melden}>Nachweis speichern</button></div>
          <p className="muted">Nachweise werden nie gelöscht. Fehlschläge bleiben sichtbar und zählen in den Kennzahlen. Druckbedingungen kommen aus dem gewählten Druckauftrag.</p>
        </div>}
      </div>)}
    </div>
  );
}

function Werkzeuge(props: { fail: (e: unknown) => void; clear: () => void }) {
  const [data, setData] = useState<any>(null);
  const [bild, setBild] = useState<Record<string, string>>({});
  const [busy, setBusy] = useState("");
  const load = () => api.get("/api/loesungen/vorschlaege").then(setData, props.fail);
  useEffect(() => { load(); }, []);
  const entscheiden = async (v: any, annehmen: boolean) => { props.clear(); try { await api.post("/api/loesungen/entscheiden", { id: v.id, version: v.version, hash: v.hash, annehmen }); load(); } catch (e) { props.fail(e); } };
  const vorschau = async (v: any) => {
    props.clear(); setBusy(v.id);
    try { const t = await api.post("/api/loesungen/pruefen", { id: v.id, version: v.version }); if (t.vorschau_png) setBild({ ...bild, [`${v.id}@${v.version}`]: t.vorschau_png }); load(); } catch (e) { props.fail(e); } finally { setBusy(""); }
  };
  return (
    <div data-testid="loe-werkzeuge">
      <p className="muted small">Werkzeuge entwickelt die KI nur, wenn keine Lösung und keine Kombination vorhandener Befehle passt. Jedes hat Eingaben mit Grenzen, Testfälle für gültige und ungültige Eingaben, Doku und Vorschau. Dauerhaft wird es erst mit Ihrer Freigabe; Versionen sind unveränderlich, eingesetzte Teile in Projekten bleiben gültig.</p>
      {data && !data.vorschlaege.length && <p className="muted">Keine vorgeschlagenen Werkzeuge.</p>}
      {(data?.vorschlaege ?? []).slice().reverse().map((v: any) => {
        const key = `${v.id}@${v.version}`;
        return <div key={key} className="lib-swapplan" data-testid={`wz-${v.id}`}>
          <b>{v.name}</b> <span className="muted small">{v.id} v{v.version} · {v.autor === "agent" ? "von KI vorgeschlagen" : "eigenes"} · {v.created?.slice(0, 16).replace("T", " ")}</span>
          <span className={"chip " + (v.status === "freigegeben" ? "ok" : v.status === "abgelehnt" ? "bad" : "warn")}>{v.status}</span>
          <div className="small">{v.rezept.beschreibung}</div>
          {v.selbsttest && <div className="small">
            <b className={v.selbsttest.bestanden ? "ok-ink" : "bad-ink"}>Selbsttest {v.selbsttest.bestanden ? "bestanden" : "nicht bestanden"}</b> · {v.selbsttest.bewegung_text}
            {v.selbsttest.faelle.map((f: any, i: number) => <div key={i}>{f.bestanden ? "✓" : "✗"} {f.name} <span className="muted">({f.erwartet === "gueltig" ? "gültig" : "ungültig"}){f.meldung ? ` – ${f.meldung}` : ""}</span></div>)}
            {v.selbsttest.maengel.map((m: string, i: number) => <div key={i} className="bad-ink">Mangel: {m}</div>)}
          </div>}
          {bild[key] && <img className="loe-vorschau" alt="Vorschau" src={`data:image/png;base64,${bild[key]}`} />}
          <details className="small"><summary>Eingaben, Befehle und Doku ansehen</summary>
            <table className="kv"><tbody>{Object.entries<any>(v.rezept.eingaben).map(([k, e]) => <tr key={k}><th>{e.label}</th><td>{fmt(e.standard)} {e.einheit} [{fmt(e.min)} … {fmt(e.max)}]</td></tr>)}</tbody></table>
            <p>{v.rezept.doku}</p>
            <pre className="loe-json">{JSON.stringify(v.rezept.befehle, null, 1).slice(0, 4000)}</pre>
          </details>
          <div className="btnrow">
            <button className="mini" onClick={() => vorschau(v)} disabled={busy !== ""}>{busy === v.id ? "Prüfe…" : "Erneut prüfen + Vorschau"}</button>
            {v.status === "vorgeschlagen" && <>
              <button className="mini primary" data-testid={`wz-frei-${v.id}`} disabled={!v.selbsttest?.bestanden} onClick={() => entscheiden(v, true)}>Freigeben</button>
              <button className="mini danger" data-testid={`wz-ab-${v.id}`} onClick={() => entscheiden(v, false)}>Ablehnen</button></>}
          </div>
        </div>;
      })}
    </div>
  );
}

function KennzahlenTab(props: { fail: (e: unknown) => void; clear: () => void }) {
  const [k, setK] = useState<any>(null);
  const [busy, setBusy] = useState(false);
  const load = () => api.get("/api/kennzahlen").then(setK, props.fail);
  useEffect(() => { load(); }, []);
  const bench = async () => { props.clear(); setBusy(true); try { await api.post("/api/kennzahlen/benchmark"); await load(); } catch (e) { props.fail(e); } finally { setBusy(false); } };
  const p = k?.praxis;
  const pct = (v: any) => (v == null ? "–" : `${Math.round(v * 100)} %`);
  return (
    <div data-testid="loe-kennzahlen">
      {p && <div className="db-stats">
        <div><b>{pct(p.erfolgsquote_erstdruck)}</b><span>Erstdruck erfolgreich ({p.teile_mit_erstdruck} Teile)</span></div>
        <div><b>{p.zeit_bis_funktion_h == null ? "–" : `${fmt(p.zeit_bis_funktion_h, 1)} h`}</b><span>bis zum funktionierenden Teil (Median)</span></div>
        <div><b>{p.abweichung_mm ? `${fmt(p.abweichung_mm.mittel, 2)} mm` : "–"}</b><span>Abweichung Ø{p.abweichung_mm ? ` · max ${fmt(p.abweichung_mm.max, 2)}` : ""}</span></div>
        <div><b>{p.eingriffe}</b><span>Eingriffe / Nacharbeit</span></div>
        <div><b>{fmt(p.materialverlust_g, 0)} g</b><span>Materialverlust ({p.fehlschlaege} Fehlschläge)</span></div>
      </div>}
      {p && <p className="small muted">{p.drucke} Drucke · {p.funktionstests} Funktionstests · {p.dauertests} Dauertests · {k.bibliothek.loesungen} Lösungen · {k.bibliothek.eigene_werkzeuge} eigene Werkzeuge ({k.bibliothek.vorschlaege_offen} offen)</p>}
      <div className="db-sub">Software je Version</div>
      <table className="db-table" data-testid="kz-versionen"><thead><tr><th>Version</th><th>Prüfberichte</th><th>Rechenzeit (Median)</th><th>gründlich</th><th>Lösungen eingesetzt</th><th>Benchmark</th><th>Regressionen</th></tr></thead><tbody>
        {(k?.software?.versionen ?? []).map((v: any) => <tr key={v.version}><td>{v.version}</td><td>{v.berichte}</td><td>{v.bericht_median_s == null ? "–" : `${fmt(v.bericht_median_s, 2)} s`}</td>
          <td>{v.gruendlich_median_s == null ? "–" : `${fmt(v.gruendlich_median_s, 1)} s`}</td>
          <td title={Object.entries(v.wiederverwendung).map(([a, b]) => `${a}: ${b}`).join(", ")}>{v.einsaetze}</td>
          <td>{v.benchmark ? `${v.benchmark.bestanden}/${v.benchmark.gesamt} in ${fmt(v.benchmark.dauer_s, 0)} s` : "–"}</td>
          <td className={v.regressionen.length ? "bad-ink" : ""}>{v.regressionen.length ? v.regressionen.join(", ") : "keine"}</td></tr>)}
      </tbody></table>
      <div className="btnrow"><button data-testid="kz-bench" onClick={bench} disabled={busy}>{busy ? "Benchmark läuft (einige Minuten)…" : "Benchmark dieser Version ausführen"}</button></div>
      <p className="muted small">Alle Kennzahlen bleiben auf diesem Rechner. Praxiswerte entstehen aus Ihren Nachweisen; ohne Drucke bleiben sie leer, statt geschätzt zu werden.</p>
    </div>
  );
}

/** "2 mm mehr Platz": Auswirkung einer Maßänderung vor dem Übernehmen. */
export function AuswirkungDialog(props: { model: any; selectedPart?: string | null; readOnly: boolean; commit: (cmds: any[], summary: string) => Promise<boolean>; onClose: () => void }) {
  const parts = useMemo(() => props.model.parts.map((p: any) => p.id), [props.model]);
  const [teil, setTeil] = useState<string>(props.selectedPart && parts.includes(props.selectedPart) ? props.selectedPart : parts[0] ?? "");
  const [kand, setKand] = useState<any[] | null>(null);
  const [param, setParam] = useState("");
  const [delta, setDelta] = useState(2);
  const [res, setRes] = useState<any>(null);
  const [busy, setBusy] = useState(false);
  const [done, setDone] = useState("");
  const [errors, setErrors] = useState<ApiError[]>([]);
  const fail = (e: unknown) => { if (e instanceof ApiFailure) setErrors(e.errors); else throw e; };
  useEffect(() => {
    if (!teil) return;
    setKand(null); setRes(null); setErrors([]);
    api.post("/api/auswirkung", { teil }).then((d) => { setKand(d.kandidaten); const f = d.kandidaten.find((k: any) => !k.abgeleitet && !k.gesperrt) ?? d.kandidaten[0]; setParam(f?.id ?? ""); }, fail);
  }, [teil]);
  const zeigen = async () => { setErrors([]); setBusy(true); setDone(""); try { setRes(await api.post("/api/auswirkung", { parameter: param, delta })); } catch (e) { setRes(null); fail(e); } finally { setBusy(false); } };
  const uebernehmen = async () => { if (res?.commands?.length && await props.commit(res.commands, `${res.label}: ${fmt(res.alt)} → ${fmt(res.neu)}`)) { setDone("Übernommen. Ein Schritt zurück stellt den alten Wert wieder her."); setRes(null); } };
  return (
    <Dialog title="Mehr Platz: Auswirkung prüfen" onClose={props.onClose} testid="dlg-auswirkung" wide
      footer={<><button onClick={props.onClose}>Schließen</button><button className="primary" data-testid="aw-uebernehmen" disabled={!res?.commands?.length || props.readOnly} onClick={uebernehmen}>Übernehmen</button></>}>
      <div className="btnrow">
        <label>Teil <select data-testid="aw-teil" value={teil} onChange={(e) => setTeil(e.target.value)}>{parts.map((p: string) => <option key={p}>{p}</option>)}</select></label>
        <label>Maß <select data-testid="aw-param" value={param} onChange={(e) => { setParam(e.target.value); setRes(null); }}>
          {(kand ?? []).map((k: any) => <option key={k.id} value={k.id} disabled={k.abgeleitet}>{k.label} = {fmt(k.wert)}{k.abgeleitet ? " (abgeleitet)" : k.gesperrt ? " (gesperrt)" : ""}{k.direkt ? "" : " · indirekt"}</option>)}</select></label>
        <label>ändern um <input data-testid="aw-delta" type="number" step="any" value={delta} style={{ width: 64 }} onChange={(e) => { setDelta(Number(e.target.value)); setRes(null); }} /> mm</label>
        <button data-testid="aw-zeigen" onClick={zeigen} disabled={!param || busy}>{busy ? "Rechne…" : "Auswirkung zeigen"}</button>
      </div>
      <Errors errors={errors} />
      {done && <div className="okbox small">{done}</div>}
      {res && <div data-testid="aw-ergebnis">
        <p><b>{res.label}</b>: {fmt(res.alt)} → <b>{fmt(res.neu)}</b>. Nichts ist geändert, bis Sie übernehmen.</p>
        {res.hinweise.map((h: string, i: number) => <div key={i} className="warnbox small">{h}</div>)}
        {res.parameter_geaendert?.length > 1 && <><div className="db-sub">Mitbetroffene Maße</div>
          <table className="db-table"><tbody>{res.parameter_geaendert.map((p: any) => <tr key={p.id}><td>{p.id}{p.derived ? " (Formel)" : ""}</td><td>{fmt(p.old)} → {fmt(p.new)}</td><td>{p.delta > 0 ? "+" : ""}{fmt(p.delta)}</td></tr>)}</tbody></table></>}
        <div className="db-sub">Betroffene Teile</div>
        <table className="db-table" data-testid="aw-teile"><thead><tr><th>Teil</th><th>Außenmaß vorher</th><th>nachher</th><th>Volumen</th></tr></thead><tbody>
          {res.teile.map((t: any) => <tr key={t.id}><td>{t.id}</td><td>{t.size_old?.map((x: number) => fmt(x, 1)).join(" × ")}</td><td>{t.size_new?.map((x: number) => fmt(x, 1)).join(" × ")}</td><td>{t.volume_delta == null ? "" : `${t.volume_delta > 0 ? "+" : ""}${fmt(t.volume_delta, 0)} mm³`}</td></tr>)}
        </tbody></table>
        <div className="db-sub">Folgen für Nachbarteile</div>
        {!res.nachbarn.length && <p className="muted small">Kein Nachbarabstand ändert sich.</p>}
        {res.nachbarn.length > 0 && <table className="db-table" data-testid="aw-nachbarn"><thead><tr><th>Paar</th><th>Abstand vorher</th><th>nachher</th><th>Folge</th></tr></thead><tbody>
          {res.nachbarn.map((n: any, i: number) => <tr key={i} className={n.folge?.startsWith("berührt") ? "fehlzeile" : ""}><td>{n.a} – {n.b}</td><td>{fmt(n.alt, 3)} mm</td><td>{fmt(n.neu, 3)} mm</td><td>{n.folge ?? "gleich"}</td></tr>)}
        </tbody></table>}
        {(res.pruefungen.length > 0 || res.anforderungen.length > 0) && <><div className="db-sub">Prüfungen und Anforderungen</div>
          {res.pruefungen.map((c: any) => <div key={c.id} className={"small " + (c.trend === "verschlechtert" || c.trend === "neu" && c.new !== "pass" ? "bad-ink" : c.trend === "verbessert" ? "ok-ink" : "")}>{c.label}: {c.old ?? "–"} → {c.new ?? "–"} ({c.trend}) {c.message}</div>)}
          {res.anforderungen.map((r: any) => <div key={r.id} className="small">{r.label}: {fmt(r.old_value)} → {fmt(r.new_value)} ({r.old_status} → {r.new_status})</div>)}</>}
      </div>}
      {!res && !errors.length && <p className="muted small">Teil wählen (oder vorher im Modell anklicken), das Maß, das mehr Platz geben soll, und um wie viel. Gezeigt werden abhängige Maße, Teile, Abstände zu Nachbarteilen und Prüfungen vorher/nachher.</p>}
    </Dialog>
  );
}
