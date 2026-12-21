// MakerWorld-Bereich: Radar (Quellen, Beobachtungen, Trends, Lücken, Wettbewerbe), Ideenliste, Aufträge, Entwürfe,
// Meine Modelle und Einstellungen. Alles lokal; nichts wird hochgeladen oder veröffentlicht.
import { Fragment, useEffect, useState } from "react";
import { api, ApiFailure, type ApiError } from "../api";
import { Dialog } from "./Fields";
import { Errors } from "./Project";

type Fail = (e: unknown) => void;
const KRIT: [string, string][] = [["nutzen", "Nutzen"], ["eigenstaendigkeit", "Eigenständigkeit"], ["nachfrage", "Nachfrage"], ["druckbarkeit", "Druckbarkeit"]];
const KENN = ["ansichten", "downloads", "drucke", "likes", "boosts", "kommentare", "sammlungen"];
const jetzt = () => { const d = new Date(); const z = -d.getTimezoneOffset(); const p = (n: number) => String(Math.floor(Math.abs(n))).padStart(2, "0");
  return `${d.getFullYear()}-${p(d.getMonth() + 1)}-${p(d.getDate())}T${p(d.getHours())}:${p(d.getMinutes())}${z >= 0 ? "+" : "-"}${p(z / 60)}:${p(z % 60)}`; };
const zahl = (v: any) => (v === null || v === undefined ? "unbekannt" : typeof v === "number" ? v.toLocaleString("de-DE") : String(v));

export function kopieren(text: string) {
  navigator.clipboard?.writeText(text).catch(() => undefined);
}

function Kopie(props: { text: string; testid?: string; label?: string }) {
  const [ok, setOk] = useState(false);
  return <button className="mini" data-testid={props.testid} onClick={() => { kopieren(props.text); setOk(true); setTimeout(() => setOk(false), 1200); }}>{ok ? "kopiert" : props.label ?? "Kopieren"}</button>;
}

export function MakerWorldDialog(props: { onClose: () => void; start?: string; onOpened?: () => void }) {
  const [tab, setTab] = useState(props.start ?? "radar");
  const [errors, setErrors] = useState<ApiError[]>([]);
  const fail: Fail = (e) => { if (e instanceof ApiFailure) setErrors(e.errors); else throw e; };
  const tabs: [string, string][] = [["radar", "Radar"], ["ideen", "Ideenliste"], ["auftraege", "Aufträge"], ["entwuerfe", "Entwürfe"], ["modelle", "Meine Modelle"], ["einstellungen", "Einstellungen"]];
  return (
    <Dialog title="MakerWorld" onClose={props.onClose} testid="dlg-makerworld" wide footer={<button onClick={props.onClose}>Schließen</button>}>
      <div className="db mw">
        <div className="db-bar-top">
          <div className="tabs" role="tablist">
            {tabs.map(([k, l]) => <button key={k} role="tab" aria-selected={tab === k} className={tab === k ? "on" : ""} data-testid={`mw-tab-${k}`} onClick={() => { setErrors([]); setTab(k); }}>{l}</button>)}
          </div>
        </div>
        <Errors errors={errors} />
        {tab === "radar" && <Radar fail={fail} />}
        {tab === "ideen" && <Ideen fail={fail} weiter={() => setTab("auftraege")} />}
        {tab === "auftraege" && <Auftraege fail={fail} onOpened={props.onOpened} zumEntwurf={() => setTab("entwuerfe")} />}
        {tab === "entwuerfe" && <Entwuerfe fail={fail} />}
        {tab === "modelle" && <Modelle fail={fail} />}
        {tab === "einstellungen" && <Einstellungen fail={fail} />}
      </div>
    </Dialog>
  );
}

// ------------------------------------------------------------------------------------------------ Radar
function Radar(props: { fail: Fail }) {
  const [d, setD] = useState<any>(null);
  const [q, setQ] = useState({ name: "", url: "", intervall_h: "" });
  const [b, setB] = useState<any>({ quelle: "", url: "", titel: "", zeitpunkt: jetzt(), erfassung: "manuell", werte: {}, luecken: "", notiz: "" });
  const [w, setW] = useState<any>({ name: "", thema: "", url: "", frist: "", bedingungen: "", preise: "", regeln_geprueft: "" });
  const laden = () => api.get("/api/mw").then(setD, props.fail);
  useEffect(() => { laden(); }, []);
  const speichern = async (art: string, data: any) => { try { await api.post(`/api/mw/speichern/${art}`, data); await laden(); return true; } catch (e) { props.fail(e); return false; } };
  if (!d) return <p className="muted">Lädt…</p>;
  return (
    <div className="mw-radar" data-testid="mw-radar">
      <p className="muted small">{d.hinweis} Abgerufen wird nichts automatisch: „Öffnen“ zeigt die Quelle im Browser, du überträgst, was du siehst.</p>
      {d.faellig.length > 0 && <div className="warnbox small" data-testid="mw-faellig">Fällig zur Durchsicht: {d.faellig.map((f: any) => f.name).join(", ")}</div>}
      <div className="mw-grid">
        <section>
          <h4>Trends <span className="muted small">(nur aus datierten Beobachtungen)</span></h4>
          {d.trends.length === 0 && <p className="muted small">Noch keine Beobachtungen.</p>}
          <table className="tbl small" data-testid="mw-trends"><tbody>
            {d.trends.map((t: any) => <tr key={t.seite}><td>{t.titel}{t.testdaten && <span className="chip warn">Testdaten</span>}</td>
              <td>{Object.entries(t.kennzahlen).map(([k, v]: any) => <div key={k}>{k}: {zahl(v.stand)} · {v.pro_tag === null ? <span className="muted">{v.hinweis}</span> : <b>{v.pro_tag > 0 ? "+" : ""}{zahl(v.pro_tag)}/Tag</b>} {v.pro_tag !== null && <span className="muted">({v.hinweis})</span>}</div>)}</td></tr>)}
          </tbody></table>
          <h4>Lücken und Wünsche</h4>
          <ul className="small" data-testid="mw-luecken">{d.luecken.map((l: any) => <li key={l.text}><b>{l.anzahl}×</b> {l.text} <span className="muted">({l.quellen.join(", ")})</span>{l.testdaten && <span className="chip warn">Testdaten</span>}</li>)}</ul>
          <h4>Wettbewerbe</h4>
          <table className="tbl small" data-testid="mw-wettbewerbe"><tbody>
            {d.wettbewerbe.map((x: any) => <tr key={x.id} data-testid={`mw-wb-${x.stand.status}`}>
              <td><b>{x.name}</b>{x.erfassung === "testdaten" && <span className="chip warn">Testdaten</span>}<div className="muted">{x.thema}</div></td>
              <td>{x.frist ? new Date(x.frist).toLocaleString("de-DE") : "Frist fehlt"}<div className="muted">{x.frist}</div></td>
              <td><span className={"chip " + ({ machbar: "ok", knapp: "warn", unklar: "warn", abgelaufen: "bad" } as any)[x.stand.status]}>{x.stand.status}</span>
                {x.stand.gruende.map((g: string, i: number) => <div key={i} className="muted">{g}</div>)}</td>
              <td><button className="mini" data-testid="mw-wb-geprueft" onClick={() => speichern("wettbewerb", { ...x, regeln_geprueft: jetzt() })}>Regeln jetzt geprüft</button>
                <button className="mini" onClick={() => api.post(`/api/mw/loeschen/wettbewerb/${x.id}`).then(laden, props.fail)}>Entfernen</button></td></tr>)}
          </tbody></table>
        </section>
        <section>
          <h4>Quellen</h4>
          <ul className="small" data-testid="mw-quellen">{d.quellen.map((x: any) => <li key={x.id}>{x.name} {x.intervall_h ? <span className="muted">alle {x.intervall_h} h, zuletzt {x.zuletzt || "nie"}</span> : <span className="muted">ohne Zeitplan</span>}
            {x.url && <button className="mini" onClick={() => api.post(`/api/mw/quelle/${x.id}/oeffnen`).then(laden, props.fail)}>Öffnen</button>}
            <button className="mini" onClick={() => api.post(`/api/mw/loeschen/quelle/${x.id}`).then(laden, props.fail)}>Entfernen</button></li>)}</ul>
          <div className="mw-form">
            <input placeholder="Name der Quelle" value={q.name} onChange={(e) => setQ({ ...q, name: e.target.value })} data-testid="mw-q-name" />
            <input placeholder="https://… (optional)" value={q.url} onChange={(e) => setQ({ ...q, url: e.target.value })} />
            <input placeholder="Zeitplan in h (optional)" value={q.intervall_h} onChange={(e) => setQ({ ...q, intervall_h: e.target.value })} />
            <button className="mini" data-testid="mw-q-add" onClick={async () => { if (await speichern("quelle", { ...q, intervall_h: q.intervall_h ? Number(q.intervall_h) : null })) setQ({ name: "", url: "", intervall_h: "" }); }}>Quelle hinzufügen</button>
          </div>
          <h4>Beobachtung erfassen</h4>
          <div className="mw-form">
            <input placeholder="Quelle" value={b.quelle} onChange={(e) => setB({ ...b, quelle: e.target.value })} data-testid="mw-b-quelle" list="mw-quellen-liste" />
            <datalist id="mw-quellen-liste">{d.quellen.map((x: any) => <option key={x.id} value={x.name} />)}</datalist>
            <input placeholder="Modellseite (URL)" value={b.url} onChange={(e) => setB({ ...b, url: e.target.value })} />
            <input placeholder="Titel" value={b.titel} onChange={(e) => setB({ ...b, titel: e.target.value })} data-testid="mw-b-titel" />
            <input placeholder="Zeitpunkt (ISO mit Zeitzone)" value={b.zeitpunkt} onChange={(e) => setB({ ...b, zeitpunkt: e.target.value })} />
            <select value={b.erfassung} onChange={(e) => setB({ ...b, erfassung: e.target.value })} aria-label="Erfassung">
              {["manuell", "link", "screenshot", "csv"].map((x) => <option key={x}>{x}</option>)}</select>
            <div className="mw-zahlen">{["ansichten", "downloads", "drucke", "likes"].map((k) => <label key={k}>{k}<input inputMode="numeric" value={b.werte[k] ?? ""} placeholder="leer = unbekannt"
              onChange={(e) => setB({ ...b, werte: { ...b.werte, [k]: e.target.value } })} /></label>)}</div>
            <textarea placeholder="Lücken/Wünsche, eine je Zeile (z. B. aus Kommentaren)" value={b.luecken} onChange={(e) => setB({ ...b, luecken: e.target.value })} />
            <textarea placeholder="Notiz oder übernommener Text (Beleg)" value={b.notiz} onChange={(e) => setB({ ...b, notiz: e.target.value })} />
            <button className="mini" data-testid="mw-b-add" onClick={async () => {
              const werte: any = {}; for (const [k, v] of Object.entries(b.werte)) if (v !== "" && v !== undefined) werte[k] = Number(String(v).replace(/\./g, "").replace(",", "."));
              if (await speichern("beobachtung", { ...b, werte, luecken: String(b.luecken).split("\n").map((x) => x.trim()).filter(Boolean) })) setB({ ...b, werte: {}, luecken: "", notiz: "", zeitpunkt: jetzt() });
            }}>Beobachtung speichern</button>
          </div>
          <h4>Wettbewerb erfassen</h4>
          <div className="mw-form">
            <input placeholder="Name" value={w.name} onChange={(e) => setW({ ...w, name: e.target.value })} data-testid="mw-w-name" />
            <input placeholder="Thema" value={w.thema} onChange={(e) => setW({ ...w, thema: e.target.value })} />
            <input placeholder="Quelle (URL)" value={w.url} onChange={(e) => setW({ ...w, url: e.target.value })} />
            <input placeholder="Frist mit Zeitzone, z. B. 2027-01-15T23:59+08:00" value={w.frist} onChange={(e) => setW({ ...w, frist: e.target.value })} data-testid="mw-w-frist" />
            <textarea placeholder="Teilnahmebedingungen (übernommener Text)" value={w.bedingungen} onChange={(e) => setW({ ...w, bedingungen: e.target.value })} />
            <input placeholder="Preise" value={w.preise} onChange={(e) => setW({ ...w, preise: e.target.value })} />
            <label className="small"><input type="checkbox" checked={!!w.regeln_geprueft} onChange={(e) => setW({ ...w, regeln_geprueft: e.target.checked ? jetzt() : "" })} /> Regeln gerade geprüft</label>
            <button className="mini" data-testid="mw-w-add" onClick={async () => { if (await speichern("wettbewerb", w)) setW({ name: "", thema: "", url: "", frist: "", bedingungen: "", preise: "", regeln_geprueft: "" }); }}>Wettbewerb speichern</button>
          </div>
          <div className="btnrow"><button className="mini" data-testid="mw-demo" onClick={() => api.post("/api/mw/demo").then(laden, props.fail)}>Testdaten laden (gekennzeichnet)</button></div>
        </section>
      </div>
    </div>
  );
}

// ------------------------------------------------------------------------------------------------ Ideen
function Ideen(props: { fail: Fail; weiter: () => void }) {
  const [d, setD] = useState<any>(null);
  const [sort, setSort] = useState("summe");
  const [sel, setSel] = useState<Set<string>>(new Set());
  const [offen, setOffen] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [msg, setMsg] = useState("");
  const [neu, setNeu] = useState({ titel: "", problem: "" });
  const laden = () => api.get(`/api/mw/ideen?sort=${sort}`).then(setD, props.fail);
  useEffect(() => { laden(); }, [sort]);
  const toggle = (id: string) => { const s = new Set(sel); if (s.has(id)) s.delete(id); else s.add(id); setSel(s); };
  const bewerten = async (i: any, k: string, wert: number) => {
    try { await api.post("/api/mw/speichern/idee", { ...i, bewertung: { ...i.bewertung, [k]: { wert, begruendung: (i.bewertung?.[k]?.begruendung ?? "") + (i.bewertung?.[k]?.begruendung?.includes("(angepasst)") ? "" : " (angepasst)") } } }); await laden(); } catch (e) { props.fail(e); }
  };
  if (!d) return <p className="muted">Lädt…</p>;
  const frei = d.ideen.filter((i: any) => sel.has(i.id) && !i.auftrag);
  return (
    <div data-testid="mw-ideen">
      <div className="btnrow">
        <button className="primary" disabled={busy} data-testid="mw-generieren" onClick={async () => {
          setBusy(true); setMsg("");
          try { const r = await api.post("/api/mw/ideen/generieren", { n: 10 }); setMsg(`${r.anzahl} Ideen. ${r.hinweis}`); await laden(); } catch (e) { props.fail(e); } finally { setBusy(false); }
        }}>10 Ideen vorschlagen</button>
        <label className="small">Sortieren <select value={sort} onChange={(e) => setSort(e.target.value)} aria-label="Sortierung" data-testid="mw-sort">
          <option value="summe">Gesamt</option>{KRIT.map(([k, l]) => <option key={k} value={k}>{l}</option>)}<option value="frist">Zeit bis Frist</option></select></label>
        <span className="grow" />
        <button className="primary" disabled={!frei.length || busy} data-testid="mw-freigeben" onClick={async () => {
          setBusy(true);
          try { const r = await api.post("/api/mw/ideen/freigeben", { ids: frei.map((i: any) => i.id) }); setMsg(`${r.auftraege.length} Aufträge angelegt.`); setSel(new Set()); props.weiter(); } catch (e) { props.fail(e); } finally { setBusy(false); }
        }}>Zur Konstruktion freigeben ({frei.length})</button>
      </div>
      {msg && <div className="okbox small" data-testid="mw-ideen-msg">{msg}</div>}
      {d.ideen.length === 0 && <p className="muted">Noch keine Ideen. „10 Ideen vorschlagen“ nutzt Lücken und Wettbewerbe aus dem Radar und die geprüften Mechanismen der Bibliothek.</p>}
      <table className="tbl small mw-ideen" data-testid="mw-ideen-tabelle">
        {d.ideen.length > 0 && <thead><tr><th /><th>Idee</th>{KRIT.map(([k, l]) => <th key={k} title="1–5, begründet; änderbar">{l}</th>)}<th>Summe</th><th>Frist</th><th /></tr></thead>}
        <tbody>
        {d.ideen.map((i: any) => <Fragment key={i.id}>
          <tr className={i.status === "verworfen" ? "muted" : ""} data-testid="mw-idee">
            <td><input type="checkbox" aria-label={`${i.titel} auswählen`} disabled={!!i.auftrag || i.status === "verworfen"} checked={sel.has(i.id)} onChange={() => toggle(i.id)} data-testid="mw-idee-wahl" /></td>
            <td><button className="link" onClick={() => setOffen(offen === i.id ? null : i.id)}><b>{i.titel}</b></button>
              {i.testdaten && <span className="chip warn">Testdaten</span>}{i.aehnlich.length > 0 && <span className="chip warn" title="Ähnliche Idee vorhanden: lieber als Variante führen">ähnlich</span>}
              <div className="muted">{i.problem}</div></td>
            {KRIT.map(([k, l]) => <td key={k} title={`${l}: ${i.bewertung?.[k]?.begruendung ?? ""}`}>
              <select value={i.bewertung?.[k]?.wert ?? ""} onChange={(e) => bewerten(i, k, Number(e.target.value))} aria-label={l}>{!i.bewertung?.[k] && <option value="">–</option>}{[1, 2, 3, 4, 5].map((n) => <option key={n}>{n}</option>)}</select></td>)}
            <td><b>{i.summe}</b></td>
            <td>{i.frist_tage !== null && i.frist_tage !== undefined ? `${i.frist_tage} Tage` : ""}</td>
            <td>{i.auftrag ? <span className="chip ok">Auftrag</span> : i.status === "verworfen" ? "verworfen" : <button className="mini" onClick={() => api.post("/api/mw/speichern/idee", { ...i, status: "verworfen" }).then(laden, props.fail)}>Verwerfen</button>}</td>
          </tr>
          {offen === i.id && <tr><td /><td colSpan={8} className="mw-idee-detail" data-testid="mw-idee-detail">
            <div><b>Zielgruppe:</b> {i.zielgruppe}</div><div><b>Nutzen:</b> {i.nutzen}</div><div><b>Abgrenzung:</b> {i.abgrenzung}</div>
            <div><b>FDM-Aufwand:</b> {i.fdm_aufwand ?? "?"} / 5 · <b>Kaufteile:</b> {(i.kaufteile ?? []).join(", ") || "keine"}</div>
            <div><b>Mechanismus:</b> {i.loesung ?? "keiner (Agent konstruiert nach Briefing)"} · <b>Herkunft:</b> {i.herkunft} · <b>Quellen:</b> {(i.quellen ?? []).join(", ")}</div>
            {KRIT.map(([k, l]) => <div key={k} className="muted">{l} {i.bewertung?.[k]?.wert}: {i.bewertung?.[k]?.begruendung}</div>)}
          </td></tr>}
        </Fragment>)}
      </tbody></table>
      <div className="mw-form row">
        <input placeholder="Eigene Idee: Titel" value={neu.titel} onChange={(e) => setNeu({ ...neu, titel: e.target.value })} data-testid="mw-idee-titel" />
        <input placeholder="Problem" value={neu.problem} onChange={(e) => setNeu({ ...neu, problem: e.target.value })} />
        <button className="mini" onClick={async () => { try { await api.post("/api/mw/speichern/idee", { ...neu, herkunft: "eigene Idee" }); setNeu({ titel: "", problem: "" }); await laden(); } catch (e) { props.fail(e); } }}>Idee hinzufügen</button>
      </div>
    </div>
  );
}

// ------------------------------------------------------------------------------------------------ Aufträge
function Auftraege(props: { fail: Fail; onOpened?: () => void; zumEntwurf: () => void }) {
  const [z, setZ] = useState<any>(null);
  const [offen, setOffen] = useState<string | null>(null);
  const [beleg, setBeleg] = useState("");
  const laden = () => api.get("/api/mw/auftraege").then(setZ, props.fail);
  useEffect(() => { laden(); const t = setInterval(laden, 1500); return () => clearInterval(t); }, []);
  if (!z) return <p className="muted">Lädt…</p>;
  return (
    <div data-testid="mw-auftraege">
      <div className="btnrow">
        <span className="small" data-testid="mw-lauf">{z.laeuft ? `Arbeitet${z.aktuell ? " an " + (z.auftraege.find((a: any) => a.id === z.aktuell)?.titel ?? "") : ""}…` : "Ruht."}</span>
        <span className="grow" />
        <button className="mini" disabled={!z.laeuft} data-testid="mw-stopp" onClick={() => api.post("/api/mw/auftraege/stoppen").then(setZ, props.fail)}>Stoppen</button>
        <button className="mini" data-testid="mw-fortsetzen" onClick={() => api.post("/api/mw/auftraege/fortsetzen", {}).then(setZ, props.fail)}>Fortsetzen</button>
      </div>
      <div className="mw-zaehler small">{Object.entries(z.zaehler).filter(([, n]: any) => n > 0).map(([k, n]: any) => <span key={k} className="chip">{z.labels[k]}: {n}</span>)}</div>
      {z.auftraege.length === 0 && <p className="muted">Noch keine Aufträge. In der Ideenliste auswählen und „Zur Konstruktion freigeben“.</p>}
      <table className="tbl small"><tbody>
        {z.auftraege.map((a: any) => <Fragment key={a.id}>
          <tr data-testid="mw-auftrag" data-status={a.status}>
            <td><button className="link" onClick={() => setOffen(offen === a.id ? null : a.id)}><b>{a.titel}</b></button>{a.testdaten && <span className="chip warn">Testdaten</span>}</td>
            <td><span className={"chip " + ({ paket_bereit: "ok", gedruckt_geprueft: "ok", veroeffentlicht: "ok", blockiert: "bad", gestoppt: "warn", wartet_auf_agent: "warn" } as any)[a.status]}>{z.labels[a.status]}</span>
              {a.blocker && <div className="bad-ink">{a.blocker}</div>}</td>
            <td><div className="mw-balken"><span style={{ width: `${a.fortschritt ?? 0}%` }} /></div></td>
            <td>{(a.revisionen ?? []).length > 0 && <span className="muted">Rev. {a.revisionen[a.revisionen.length - 1].revision}</span>}</td>
            <td className="btnrow">
              {a.projekt && <button className="mini" disabled={z.aktuell === a.id} data-testid="mw-auftrag-oeffnen" onClick={async () => { try { await api.post(`/api/mw/auftraege/${a.id}/oeffnen`); props.onOpened?.(); } catch (e) { props.fail(e); } }}>Projekt öffnen</button>}
              {(a.revisionen ?? []).length > 0 && <button className="mini" onClick={props.zumEntwurf}>Entwurf</button>}
              {(a.status === "blockiert" || a.status === "gestoppt") && <button className="mini" onClick={() => api.post("/api/mw/auftraege/fortsetzen", { id: a.id }).then(setZ, props.fail)}>Erneut versuchen</button>}
            </td>
          </tr>
          {offen === a.id && <tr><td colSpan={5} data-testid="mw-auftrag-detail">
            {a.projekt && <div className="muted">Projekt: {a.projekt}</div>}
            {(a.annahmen ?? []).length > 0 && <div><b>Annahmen:</b> {a.annahmen.join("; ")}</div>}
            <ol className="mw-schritte">{(a.schritte ?? []).map((s: any, i: number) => <li key={i}><span className="muted">{s.zeit.slice(11, 16)}</span> {s.text}</li>)}</ol>
            {(a.revisionen ?? []).map((r: any) => <div key={r.ordner} className="small">Revision {r.revision}: {r.stand} · {r.ordner}</div>)}
            {["paket_bereit", "gedruckt_geprueft"].includes(a.status) && <div className="mw-form row">
              <input placeholder="Beleg: Druckbefund, Foto-Pfad oder Modell-URL" value={beleg} onChange={(e) => setBeleg(e.target.value)} data-testid="mw-beleg" />
              {a.status === "paket_bereit" && <button className="mini" data-testid="mw-gedruckt" onClick={() => api.post(`/api/mw/auftraege/${a.id}/bestaetigen`, { status: "gedruckt_geprueft", beleg }).then(() => { setBeleg(""); laden(); }, props.fail)}>Gedruckt und geprüft</button>}
              <button className="mini" data-testid="mw-veroeffentlicht" onClick={() => api.post(`/api/mw/auftraege/${a.id}/bestaetigen`, { status: "veroeffentlicht", beleg }).then(() => { setBeleg(""); laden(); }, props.fail)}>Veröffentlicht (von mir)</button>
            </div>}
          </td></tr>}
        </Fragment>)}
      </tbody></table>
      <p className="muted small">Jeder Auftrag hat einen eigenen Projektordner; nichts wird überschrieben. Ideen ohne Mechanismus bekommen ein Briefing (AUFTRAG.md) für Claude/Codex, die über die Agentenschnittstelle Fortschritt, Blocker oder „fertig“ melden. „Gedruckt“ und „veröffentlicht“ bestätigst nur du.</p>
    </div>
  );
}

// ------------------------------------------------------------------------------------------------ Entwürfe
function Entwuerfe(props: { fail: Fail }) {
  const [z, setZ] = useState<any>(null);
  const [aid, setAid] = useState<string>("");
  const [e, setE] = useState<any>(null);
  useEffect(() => { api.get("/api/mw/auftraege").then((r) => { setZ(r); const f = r.auftraege.find((a: any) => (a.revisionen ?? []).length > 0); if (f) setAid(f.id); }, props.fail); }, []);
  useEffect(() => { setE(null); if (aid) api.get(`/api/mw/entwurf/${aid}`).then(setE, props.fail); }, [aid]);
  if (!z) return <p className="muted">Lädt…</p>;
  const mit = z.auftraege.filter((a: any) => (a.revisionen ?? []).length > 0);
  if (!mit.length) return <p className="muted" data-testid="mw-entwurf-leer">Noch kein Paket. Sobald ein Auftrag „Paket bereit“ ist, steht hier der lokale Entwurf zum Übertragen ins Creator Center.</p>;
  return (
    <div data-testid="mw-entwurf">
      <div className="btnrow">
        <select value={aid} onChange={(ev) => setAid(ev.target.value)} aria-label="Auftrag" data-testid="mw-entwurf-wahl">{mit.map((a: any) => <option key={a.id} value={a.id}>{a.titel}</option>)}</select>
        <span className="grow" />
        {e && <button className="mini" onClick={() => api.post(`/api/mw/auftraege/${aid}/ordner`).catch(props.fail)}>Ordner öffnen</button>}
        {e && <button className="mini primary" data-testid="mw-creator" onClick={() => api.post("/api/makerworld/oeffnen").catch(props.fail)}>Creator Center im Browser öffnen</button>}
      </div>
      {e && <>
        <div className={e.konsistenz.ok ? "okbox small" : "warnbox small"} data-testid="mw-konsistenz">
          Revision {e.revision}: {e.konsistenz.ok ? "Text, Druckdatei, Demo und CAD stammen aus derselben Revision." : `abweichend: ${JSON.stringify(e.konsistenz.abweichend)}`} · {e.stand}
        </div>
        {e.wettbewerb && <div className={"small " + (e.wettbewerb.stand.status === "machbar" ? "okbox" : "warnbox")}>Wettbewerb {e.wettbewerb.name}: {e.wettbewerb.stand.status}. {e.wettbewerb.stand.gruende.join(" · ")} Vor dem Upload die Regeln erneut prüfen.</div>}
        <table className="tbl small mw-felder"><tbody>
          {e.felder.map((f: any) => <tr key={f.feld} data-testid="mw-feld"><td><b>{f.feld}</b></td><td><pre className="mw-wert">{f.wert}</pre></td><td><Kopie text={f.wert} testid="mw-kopie" /></td></tr>)}
        </tbody></table>
        <h4>Dateien</h4>
        <table className="tbl small"><tbody>{e.dateien.map((f: any) => <tr key={f.datei}><td>{f.datei}</td><td>{f.zweck}</td><td className="muted">{(f.bytes / 1024).toFixed(0)} KB</td></tr>)}</tbody></table>
        <h4>Upload von Hand</h4>
        <ol className="small">{e.schritte.map((s: string, i: number) => <li key={i}>{s}</li>)}</ol>
        <p className="muted small">Es gibt keine offiziell bestätigte Upload-Schnittstelle: Factory meldet sich nirgends an und lädt nichts hoch. Paket liegt in {e.ordner}.</p>
      </>}
    </div>
  );
}

// ------------------------------------------------------------------------------------------------ Meine Modelle
function Modelle(props: { fail: Fail }) {
  const [d, setD] = useState<any>(null);
  const [m, setM] = useState({ url: "", titel: "", veroeffentlicht: "", projekt: "", revision: "" });
  const [mess, setMess] = useState<any>({ modell: "", zeitpunkt: jetzt(), werte: {} });
  const [csv, setCsv] = useState("");
  const [er, setEr] = useState<any>({ art: "punkte", betrag: "", zeitpunkt: jetzt(), einheit: "", notiz: "" });
  const [msg, setMsg] = useState("");
  const laden = () => api.get("/api/mw/modelle").then(setD, props.fail);
  useEffect(() => { laden(); }, []);
  const speichern = async (art: string, data: any) => { try { await api.post(`/api/mw/speichern/${art}`, data); await laden(); return true; } catch (e) { props.fail(e); return false; } };
  if (!d) return <p className="muted">Lädt…</p>;
  return (
    <div data-testid="mw-modelle">
      <p className="muted small">{d.hinweis} Statistiken bleiben lokal.</p>
      {d.modelle.map((x: any) => <div key={x.id} className="card mw-modell" data-testid="mw-modell">
        <div><b>{x.titel || x.modell_id}</b> {x.testdaten && <span className="chip warn">Testdaten</span>} <span className="muted">{x.url} · veröffentlicht {x.veroeffentlicht || "?"}{x.revision && ` · Revision ${x.revision}`}</span></div>
        {Object.keys(x.auswertung.fenster).length > 0 ? <table className="tbl small"><thead><tr><th />{Object.keys(x.auswertung.fenster).map((f) => <th key={f}>{f} Tage</th>)}</tr></thead><tbody>
          {KENN.map((k) => <tr key={k}><td>{k}</td>{Object.entries(x.auswertung.fenster).map(([f, v]: any) => <td key={f} data-testid={`mw-fenster-${f}-${k}`} title={v[k].stand}>{v[k].wert === null ? <span className="muted">{v[k].stand.startsWith("unvollständig") ? "unvollständig" : "unbekannt"}</span> : <>{zahl(v[k].wert)}{v[k].stand !== "gemessen" && <span className="muted"> *</span>}</>}</td>)}</tr>)}
        </tbody></table> : null}
        {x.auswertung.hinweise.map((h: string, i: number) => <div key={i} className="warn-ink small">{h}</div>)}
        <div className="small muted">* geschätzt (interpoliert oder Messung nach Fensterende)</div>
        {x.empfehlungen.length > 0 && <><b className="small">Empfehlungen (Vorschläge, keine Ursache belegt)</b><ul className="small" data-testid="mw-empfehlungen">{x.empfehlungen.map((r: any, i: number) => <li key={i}><b>{r.art}</b> – {r.grund} <span className="muted">({r.sicherheit})</span></li>)}</ul></>}
        <div className="btnrow"><button className="mini" onClick={() => api.post(`/api/mw/loeschen/modell/${x.id}`).then(laden, props.fail)}>Entfernen</button></div>
      </div>)}
      <div className="mw-grid">
        <section>
          <h4>Modell verknüpfen</h4>
          <div className="mw-form">
            <input placeholder="Modell-URL oder ID" value={m.url} onChange={(e) => setM({ ...m, url: e.target.value })} data-testid="mw-m-url" />
            <input placeholder="Titel" value={m.titel} onChange={(e) => setM({ ...m, titel: e.target.value })} />
            <input placeholder="Veröffentlicht (ISO mit Zeitzone)" value={m.veroeffentlicht} onChange={(e) => setM({ ...m, veroeffentlicht: e.target.value })} />
            <input placeholder="Factory-Projektordner" value={m.projekt} onChange={(e) => setM({ ...m, projekt: e.target.value })} />
            <input placeholder="Revision (z. B. r48aa…)" value={m.revision} onChange={(e) => setM({ ...m, revision: e.target.value })} />
            <button className="mini" data-testid="mw-m-add" onClick={async () => { if (await speichern("modell", m)) setM({ url: "", titel: "", veroeffentlicht: "", projekt: "", revision: "" }); }}>Verknüpfen</button>
          </div>
          <h4>Messung eintragen</h4>
          <div className="mw-form">
            <select value={mess.modell} onChange={(e) => setMess({ ...mess, modell: e.target.value })} aria-label="Modell"><option value="">Modell wählen</option>{d.modelle.map((x: any) => <option key={x.id} value={x.id}>{x.titel || x.modell_id}</option>)}</select>
            <input value={mess.zeitpunkt} onChange={(e) => setMess({ ...mess, zeitpunkt: e.target.value })} aria-label="Zeitpunkt" />
            <div className="mw-zahlen">{KENN.map((k) => <label key={k}>{k}<input inputMode="numeric" placeholder="leer = unbekannt" value={mess.werte[k] ?? ""} onChange={(e) => setMess({ ...mess, werte: { ...mess.werte, [k]: e.target.value } })} /></label>)}</div>
            <button className="mini" onClick={async () => { const w: any = {}; for (const [k, v] of Object.entries(mess.werte)) if (v !== "") w[k] = Number(v); if (await speichern("messung", { ...mess, werte: w, quelle: "manuell" })) setMess({ ...mess, werte: {}, zeitpunkt: jetzt() }); }}>Messung speichern</button>
          </div>
        </section>
        <section>
          <h4>CSV-Import</h4>
          <p className="muted small">Kopfzeile: zeitpunkt;modell;ansichten;downloads;drucke;… – leere Zellen bleiben unbekannt.</p>
          <textarea value={csv} onChange={(e) => setCsv(e.target.value)} rows={5} data-testid="mw-csv" />
          <div className="btnrow"><button className="mini" data-testid="mw-csv-import" onClick={async () => { try { const r = await api.post("/api/mw/messungen/csv", { text: csv }); setMsg(`${r.importiert} Messungen importiert, ${r.unbekannt} Werte unbekannt.`); setCsv(""); await laden(); } catch (e) { props.fail(e); } }}>Importieren</button></div>
          {msg && <div className="okbox small">{msg}</div>}
          <h4>Erträge (getrennt nach Art)</h4>
          <table className="tbl small" data-testid="mw-ertraege"><tbody>{Object.entries(d.summe).map(([art, e]: any) => <tr key={art}><td>{art}</td><td>{Object.entries(e).map(([u, v]: any) => `${zahl(v)} ${u}`).join(", ")}</td></tr>)}</tbody></table>
          <div className="mw-form">
            <select value={er.art} onChange={(e) => setEr({ ...er, art: e.target.value })} aria-label="Ertragsart">{d.arten.map((a: string) => <option key={a}>{a}</option>)}</select>
            <input placeholder="Betrag" value={er.betrag} onChange={(e) => setEr({ ...er, betrag: e.target.value })} />
            <input placeholder="Einheit (Punkte, EUR …)" value={er.einheit} onChange={(e) => setEr({ ...er, einheit: e.target.value })} />
            <input value={er.zeitpunkt} onChange={(e) => setEr({ ...er, zeitpunkt: e.target.value })} aria-label="Zeitpunkt" />
            <button className="mini" onClick={async () => { if (await speichern("ertrag", { ...er, betrag: Number(er.betrag), einheit: er.einheit || undefined })) setEr({ ...er, betrag: "", notiz: "" }); }}>Ertrag eintragen</button>
          </div>
          <p className="muted small">Keine Ertragsprognose. Auszahlungen laufen nur über MakerWorld selbst.</p>
        </section>
      </div>
    </div>
  );
}

// ------------------------------------------------------------------------------------------------ Einstellungen
function Einstellungen(props: { fail: Fail }) {
  const [e, setE] = useState<any>(null);
  const [ok, setOk] = useState(false);
  useEffect(() => { api.get("/api/mw").then((d) => setE(d.einstellungen), props.fail); }, []);
  if (!e) return <p className="muted">Lädt…</p>;
  const feld = (k: string, l: string, num = false) => <label key={k}>{l}<input value={e[k] ?? ""} onChange={(ev) => setE({ ...e, [k]: num ? Number(ev.target.value) : ev.target.value })} data-testid={`mw-e-${k}`} /></label>;
  return (
    <div className="mw-form" data-testid="mw-einstellungen">
      {feld("drucker", "Drucker (Bambu-Systemprofil, z. B. Bambu Lab X2D)")}
      <label>Düse<select value={e.duese} onChange={(ev) => setE({ ...e, duese: ev.target.value })}>{["0.2", "0.4", "0.6", "0.8"].map((x) => <option key={x}>{x}</option>)}</select></label>
      <label>Material (generisches Profil)<select value={e.material} onChange={(ev) => setE({ ...e, material: ev.target.value })}>{["PLA", "PETG", "ABS", "ASA", "TPU", "PA", "PC"].map((x) => <option key={x}>{x}</option>)}</select></label>
      {feld("tag_limit", "Tag-Limit der Plattform", true)}
      <div className="muted small">{e.tag_limit_stand}</div>
      {feld("reserve_h", "Reserve vor Wettbewerbsfrist (h)", true)}
      {feld("test_h", "Zeit für Funktionstest (h)", true)}
      {feld("fotos_h", "Zeit für Fotos (h)", true)}
      {feld("auftrag_ordner", "Ordner für Auftragsprojekte (leer = Dokumente\\KOMBA Factory\\MakerWorld)")}
      <label className="small"><input type="checkbox" checked={!!e.benachrichtigen} onChange={(ev) => setE({ ...e, benachrichtigen: ev.target.checked })} /> Hinweis, wenn Quellen laut Zeitplan fällig sind (nur solange die App läuft)</label>
      <div className="btnrow"><button className="primary" data-testid="mw-e-speichern" onClick={async () => {
        try { const { tag_limit_stand, ...rest } = e; void tag_limit_stand; setE({ ...(await api.post("/api/mw/einstellungen", rest)) }); setOk(true); setTimeout(() => setOk(false), 1500); } catch (x) { props.fail(x); }
      }}>Speichern</button>{ok && <span className="ok-ink small">gespeichert</span>}</div>
    </div>
  );
}
