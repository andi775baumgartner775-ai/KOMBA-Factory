// Druckdatenbank: Materialrichtwerte, Druckerspezifikationen, Filamente aller großen Hersteller.
// Nur lesen; „Profil anlegen“ ist eine bewusste Handlung des Menschen und legt ein eigenes Engine-Profil an.
import { useEffect, useMemo, useState } from "react";
import { api, ApiFailure, type ApiError } from "../api";
import { Dialog } from "./Fields";
import { Errors } from "./Project";
import { fmt } from "../util";

type Tab = "materialien" | "drucker" | "filamente";
const rng = (r: number[] | null | undefined) => (r ? `${r[0]}–${r[1]}` : "–");
const KAMMER: Record<string, string> = { nein: "offen geht", empfohlen: "Gehäuse empfohlen", "nötig": "Gehäuse nötig", beheizt: "beheizte Kammer" };

function Bar(props: { v: number | null | undefined; max: number; tone?: string }) {
  if (props.v == null) return <span className="muted">–</span>;
  return <span className="db-bar"><span className={`db-fill ${props.tone ?? ""}`} style={{ width: `${Math.min(100, (props.v / props.max) * 100)}%` }} /><span className="db-num">{fmt(props.v, 2)}</span></span>;
}

export function DatenbankDialog(props: { onClose: () => void }) {
  const [tab, setTab] = useState<Tab>("filamente");
  const [sum, setSum] = useState<any>(null);
  const [q, setQ] = useState("");
  const [hersteller, setHersteller] = useState("");
  const [material, setMaterial] = useState("");
  const [mats, setMats] = useState<any[]>([]);
  const [loaded, setLoaded] = useState<{ tab: Tab; items: any[] } | null>(null);
  // Liste gilt nur für den Reiter, für den sie geladen wurde (kein Aufblitzen fremder Zeilen beim Umschalten)
  const items = loaded && loaded.tab === tab ? loaded.items : null;
  const [machine, setMachine] = useState<string>("");
  const [machines, setMachines] = useState<string[]>([]);
  const [sel, setSel] = useState<any>(null);
  const [errors, setErrors] = useState<ApiError[]>([]);
  const [done, setDone] = useState<any>(null);
  const fail = (e: unknown) => { if (e instanceof ApiFailure) setErrors(e.errors); else throw e; };

  useEffect(() => {
    api.get("/api/datenbank").then(setSum).catch(fail);
    api.get("/api/datenbank/materialien").then((d) => setMats(d.items)).catch(fail);
    api.get("/api/fertigung").then((f) => { setMachine(f.settings?.machine ?? ""); setMachines((f.presets?.machine ?? []).map((m: any) => m.name)); }).catch(() => { /* ohne Engine */ });
  }, []);
  useEffect(() => {
    if (tab === "materialien") return;
    setLoaded(null);
    setSel(null); setDone(null);
    let alive = true;
    const t = window.setTimeout(async () => {
      const p = new URLSearchParams();
      if (q.trim()) p.set("q", q.trim());
      if (hersteller) p.set("hersteller", hersteller);
      if (tab === "filamente" && material) p.set("material", material);
      if (tab === "filamente" && machine) p.set("drucker", machine);
      try { const r = await api.get(`/api/datenbank/${tab}?${p}`); if (alive) setLoaded({ tab, items: r.items }); } catch (e) { if (alive) { fail(e); setLoaded({ tab, items: [] }); } }
    }, 160);
    return () => { alive = false; window.clearTimeout(t); };
  }, [tab, q, hersteller, material, machine]);
  const herst = useMemo(() => Array.from(new Set((items ?? []).map((x) => x.hersteller))).sort(), [items]);
  const matList = useMemo(() => mats.filter((m) => !q.trim() || (m.key + " " + m.name + " " + m.gruppe).toLowerCase().includes(q.trim().toLowerCase())), [mats, q]);

  const adopt = async (it: any, allow = false) => {
    setErrors([]); setDone(null);
    try { setDone({ id: it.id, ...(await api.post("/api/datenbank/filament-uebernehmen", { id: it.id, machine, allow_update: allow })) }); }
    catch (e) { fail(e); }
  };
  const mat = sel && tab === "materialien" ? sel : sel?.material ? mats.find((m) => m.key === sel.material) : null;

  return (
    <Dialog title="Druckdatenbank" onClose={props.onClose} testid="dlg-datenbank" wide footer={<button onClick={props.onClose}>Schließen</button>}>
      <div className="db">
        <div className="db-stats" data-testid="db-stats">
          {sum && <>
            <div><b>{sum.materialien}</b><span>Materialien</span></div>
            <div><b>{sum.drucker}</b><span>Drucker</span></div>
            <div><b>{sum.drucker_mit_schichtberechnung ?? "–"}</b><span>mit Slicer-Profil</span></div>
            <div><b>{sum.filamente}</b><span>Filamente</span></div>
            <div><b>{sum.filament_hersteller ?? "–"}</b><span>Filamenthersteller</span></div>
          </>}
        </div>
        <div className="db-bar-top">
          <span className="tabs" role="tablist" aria-label="Bereich">{(["filamente", "drucker", "materialien"] as Tab[]).map((t) => <button key={t} role="tab" aria-selected={tab === t} data-testid={`db-tab-${t}`} className={tab === t ? "on" : ""}
            onClick={() => { setTab(t); setSel(null); setHersteller(""); setDone(null); }}>{t === "filamente" ? "Filamente" : t === "drucker" ? "Drucker" : "Materialien"}</button>)}</span>
          <input data-testid="db-q" placeholder={tab === "materialien" ? "Material suchen: PETG, CF, TPU…" : tab === "drucker" ? "Drucker suchen: K1, MK4, Voron…" : "Filament suchen: Prusament, eSUN PLA+…"}
            value={q} onChange={(e) => setQ(e.target.value)} autoFocus />
          {tab !== "materialien" && <select data-testid="db-hersteller" value={hersteller} onChange={(e) => setHersteller(e.target.value)}><option value="">Alle Hersteller</option>{herst.map((h) => <option key={h}>{h}</option>)}</select>}
          {tab === "filamente" && <select data-testid="db-material" value={material} onChange={(e) => setMaterial(e.target.value)}><option value="">Alle Materialien</option>{mats.map((m) => <option key={m.key} value={m.key}>{m.name}</option>)}</select>}
          {tab === "filamente" && <select data-testid="db-machine" value={machine} onChange={(e) => setMachine(e.target.value)} title="Drucker, für den Eignung und Profilweg gezeigt werden">
            <option value="">ohne Drucker</option>{machines.map((m) => <option key={m}>{m}</option>)}</select>}
        </div>
        <Errors errors={errors} />
        <div className="db-body">
          <div className="db-list" data-testid="db-list">
            {tab === "materialien" ? <table className="db-table"><thead><tr><th>Material</th><th>Gruppe</th><th>Zug MPa</th><th>Wärme °C</th><th>Düse °C</th><th>Kammer</th></tr></thead><tbody>
              {matList.map((m) => <tr key={m.key} data-testid={`db-mat-${m.key}`} className={sel?.key === m.key ? "sel" : ""} tabIndex={0} onKeyDown={(e) => { if (e.key === "Enter" || e.key === " ") { e.preventDefault(); setSel(m); } }} onClick={() => { setSel(m); }}>
                <td><b>{m.name}</b></td><td className="muted">{m.gruppe}</td><td><Bar v={m.zug_mpa} max={120} /></td><td><Bar v={m.waerme_c} max={260} tone="warm" /></td>
                <td>{rng(m.duese_c)}</td><td className={m.kammer === "nötig" || m.kammer === "beheizt" ? "warn" : "muted"}>{KAMMER[m.kammer] ?? m.kammer}</td></tr>)}
            </tbody></table>
              : items == null ? <p className="muted pad">lädt…</p> : items.length === 0 ? <p className="muted pad">Nichts gefunden. Suchbegriff oder Filter lockern.</p>
              : tab === "drucker" ? <table className="db-table"><thead><tr><th>Drucker</th><th>Bauraum mm</th><th>Düse max</th><th>Gehäuse</th><th>Slicer</th></tr></thead><tbody>
                {items.slice(0, 300).map((d) => <tr key={d.id} data-testid={`db-dr-${d.id}`} className={sel?.id === d.id ? "sel" : ""} tabIndex={0} onKeyDown={(e) => { if (e.key === "Enter" || e.key === " ") { e.preventDefault(); setSel(d); } }} onClick={() => { setSel(d); }}>
                  <td><b>{d.hersteller}</b> {d.modell}</td><td>{d.bauraum ? d.bauraum.join(" × ") : "–"}</td><td>{d.duese_max_c ?? "–"}</td><td className="muted">{d.gehaeuse ?? "–"}</td>
                  <td>{d.engine?.length ? <span className="st pass">{d.engine.length} Profil{d.engine.length > 1 ? "e" : ""}</span> : <span className="st">nur Daten</span>}</td></tr>)}
              </tbody></table>
              : <table className="db-table"><thead><tr><th>Filament</th><th>Material</th><th>Düse °C</th><th>Bett °C</th>{machine && <th>für {machine.replace(/ 0\.\d nozzle$/, "")}</th>}</tr></thead><tbody>
                {items.slice(0, 400).map((f) => { const bad = f.eignung?.some((e: any) => e.level === "fehler"); const warn = f.eignung?.some((e: any) => e.level === "warnung");
                  return (<tr key={f.id} data-testid={`db-fil-${f.id}`} className={sel?.id === f.id ? "sel" : ""} tabIndex={0} onKeyDown={(e) => { if (e.key === "Enter" || e.key === " ") { e.preventDefault(); setSel(f); setDone(null); } }} onClick={() => { setSel(f); setDone(null); }}>
                    <td><b>{f.hersteller}</b> {f.produkt}{f.herkunft === "engine" && <span className="badge ok">Engine</span>}</td><td>{f.material ?? "–"}</td>
                    <td>{f.herkunft === "engine" ? "live" : rng(f.duese_c)}</td><td>{f.herkunft === "engine" ? "live" : rng(f.bett_c)}</td>
                    {machine && <td><span className={`st ${bad ? "fail" : warn ? "warn" : "pass"}`}>{bad ? "ungeeignet" : warn ? "mit Hinweis" : "geeignet"}</span> <span className="muted small">{f.weg}</span></td>}
                  </tr>); })}
              </tbody></table>}
          </div>
          <div className="db-detail" data-testid="db-detail">
            {!sel ? <p className="muted">Eintrag wählen. Richtwerte stammen aus Normen, Herstellerangaben oder der lokalen Engine; was nicht belegt ist, steht als „–“ und wird gemessen.</p> : <>
              <h3>{tab === "materialien" ? sel.name : tab === "drucker" ? `${sel.hersteller} ${sel.modell}` : `${sel.hersteller} ${sel.produkt}`}</h3>
              {tab === "drucker" && <table className="kv"><tbody>
                <tr><th>Bauraum</th><td>{sel.bauraum ? `${sel.bauraum.join(" × ")} mm` : "–"}</td></tr>
                <tr><th>Düse / Bett max</th><td>{sel.duese_max_c ?? "–"} °C / {sel.bett_max_c ?? "–"} °C</td></tr>
                <tr><th>Gehäuse</th><td>{sel.gehaeuse ?? "–"}{sel.kammer_beheizt_c ? `, Kammer bis ${sel.kammer_beheizt_c} °C` : ""}</td></tr>
                <tr><th>Kinematik</th><td>{sel.kinematik ?? "–"}</td></tr>
                <tr><th>Slicer-Profile</th><td>{sel.engine?.length ? sel.engine.join(", ") : "keine (nur Daten)"}</td></tr>
                {sel.hinweis && <tr><th>Hinweis</th><td>{sel.hinweis}</td></tr>}
                <tr><th>Quelle</th><td className="muted">{sel.quelle}</td></tr></tbody></table>}
              {tab === "filamente" && <>
                <table className="kv"><tbody>
                  <tr><th>Material</th><td>{sel.material ?? "–"}</td></tr>
                  {sel.herkunft !== "engine" && <><tr><th>Düse</th><td>{rng(sel.duese_c)} °C{sel.empfohlen_c ? ` (empfohlen ${sel.empfohlen_c} °C)` : ""}</td></tr>
                    <tr><th>Bett</th><td>{rng(sel.bett_c)} °C</td></tr><tr><th>Dichte</th><td>{sel.dichte ? `${fmt(sel.dichte, 2)} g/cm³` : "–"}</td></tr></>}
                  {sel.herkunft === "engine" && <tr><th>Profile</th><td>{sel.profile?.length} in der Engine{sel.profil ? ` · für diesen Drucker: ${sel.profil}` : ""}</td></tr>}
                  <tr><th>Quelle</th><td className="muted">{sel.quelle}</td></tr></tbody></table>
                {sel.eignung?.length > 0 && <ul className="db-eig">{sel.eignung.map((e: any, i: number) => <li key={i} className={e.level === "fehler" ? "bad" : e.level === "warnung" ? "warn" : "muted"}>{e.text}</li>)}</ul>}
                {sel.herkunft === "tabelle" && machine && <div className="db-adopt">
                  {sel.weg === "ableiten" ? <button className="primary" data-testid="db-adopt" onClick={() => adopt(sel)}>Profil für {machine} anlegen</button>
                    : <span className="muted">Kein passendes Basisprofil der Engine für {sel.material} auf diesem Drucker.</span>}
                  <div className="muted small">Erbt das passende Generic-Profil der Engine und setzt die Herstellerwerte. Ein eigenes Profil, der Druck selbst startet nie automatisch.</div>
                </div>}
                {done && done.id === sel.id && (done.state === "übersprungen"
                  ? <div className="warnbox" data-testid="db-adopt-skip">Ein Profil „{done.name}“ mit anderen Werten gibt es schon. Es wurde nichts geändert.
                    <div><button data-testid="db-adopt-update" onClick={() => adopt(sel, true)}>Vorhandenes Profil ersetzen</button></div></div>
                  : <div className="okbox" data-testid="db-adopt-ok">Profil „{done.name}“ {done.state === "unverändert" ? "ist schon vorhanden" : "angelegt"} (Basis {done.basis}). Unter Drucken als Filament wählbar.</div>)}
              </>}
              {mat && <div className="db-mat">
                {tab !== "materialien" && <div className="db-sub">Material {mat.name}</div>}
                <table className="kv"><tbody>
                  <tr><th>Zugfestigkeit</th><td>{mat.zug_mpa ?? "–"} MPa</td></tr><tr><th>E-Modul</th><td>{mat.e_modul_mpa ?? "–"} MPa</td></tr>
                  <tr><th>Bruchdehnung</th><td>{mat.bruchdehnung_pct ?? "–"} %</td></tr><tr><th>Schnapphaken-Dehnung</th><td>{mat.dehnung_pct ?? "–"} %</td></tr>
                  <tr><th>Wärmeformbeständig</th><td>{mat.waerme_c ?? "–"} °C (Tg {mat.tg_c ?? "–"} °C)</td></tr><tr><th>Schwindung</th><td>{mat.schwindung_pct ?? "–"} %</td></tr>
                  <tr><th>Dichte</th><td>{mat.dichte ?? "–"} g/cm³</td></tr><tr><th>Düse / Bett</th><td>{rng(mat.duese_c)} / {rng(mat.bett_c)} °C</td></tr>
                  <tr><th>Bauraum</th><td>{KAMMER[mat.kammer] ?? mat.kammer}</td></tr><tr><th>Trocknen</th><td>{mat.trocknen ? `${mat.trocknen[0]} °C, ${mat.trocknen[1]} h` : "–"}</td></tr>
                  <tr><th>Eigenschaften</th><td>{[mat.abrasiv && "abrasiv (gehärtete Düse)", mat.flexibel && "flexibel", mat.loeslich && "löslich", mat.uv_fest && "UV-fest", `Schichthaftung ${mat.schichthaftung}`].filter(Boolean).join(" · ")}</td></tr>
                  {mat.hinweis && <tr><th>Hinweis</th><td>{mat.hinweis}</td></tr>}
                  <tr><th>Quelle</th><td className="muted">{mat.quelle}</td></tr></tbody></table></div>}
            </>}
          </div>
        </div>
      </div>
    </Dialog>
  );
}
