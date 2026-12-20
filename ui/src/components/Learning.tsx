// Etappe F: Kalibrierkörper erzeugen, Messreihen erfassen, Korrekturvorschläge mit Datenbasis (nie automatisch übernommen).
import { useEffect, useState } from "react";
import { api, ApiFailure, type ApiError } from "../api";
import { Dialog, Row } from "./Fields";
import { Errors } from "./Project";

type M = { soll: number; ist?: number | null; ergebnis?: string | null; richtung: string; anzahl: number; stelle: string };
const EMPTY = { name: "", art: "mass", maschine: "", duese: "0.4", profil: "", material: "", charge: "", notiz: "" };

export function LearningDialog(props: { onClose: () => void }) {
  const [data, setData] = useState<any>(null);
  const [cal, setCal] = useState<any>(null);
  const [form, setForm] = useState<any>(null);
  const [ms, setMs] = useState<M[]>([]);
  const [res, setRes] = useState<any>(null);
  const [errors, setErrors] = useState<ApiError[]>([]);
  const fail = (e: unknown) => { if (e instanceof ApiFailure) setErrors(e.errors); else throw e; };
  const load = () => api.get("/api/learning").then(setData, fail);
  useEffect(() => { load(); }, []);
  const analyze = async () => { setErrors([]); try { setRes(await api.get("/api/learning/analyze")); } catch (e) { fail(e); } };
  const last = data?.reihen?.[data.reihen.length - 1];
  const newSeries = (art: string, pts?: any[]) => {
    setForm({ ...EMPTY, ...(last ? { maschine: last.maschine, duese: last.duese, profil: last.profil, material: last.material, charge: last.charge } : {}), art, name: pts ? `Kalibrierung ${ARTL(data, art)}` : "" });
    setMs(pts ? pts.map((p: any) => ({ soll: p.soll, ist: null, ergebnis: null, richtung: p.richtung ?? "", anzahl: 1, stelle: p.wo })) : [{ soll: 10, ist: null, ergebnis: null, richtung: art === "mass" ? "X" : "", anzahl: 1, stelle: "" }]);
  };
  const save = async () => {
    setErrors([]);
    try {
      await api.post("/api/learning/series", { reihe: { ...form, messungen: ms.map((m) => form.art === "mass" ? { soll: m.soll, ist: m.ist, richtung: m.richtung, anzahl: m.anzahl, stelle: m.stelle } : { soll: m.soll, ergebnis: m.ergebnis, anzahl: m.anzahl, stelle: m.stelle }) } });
      setForm(null); await load(); await analyze();
    } catch (e) { fail(e); }
  };
  const results = data?.ergebnisse?.[form?.art] as string[] | undefined;
  return (
    <Dialog title="Kalibrieren und Lernen" onClose={props.onClose} testid="dlg-learning" wide
      footer={<><button onClick={props.onClose}>Schließen</button>{form && <button className="primary" data-testid="lern-save" onClick={save}>Messreihe speichern</button>}</>}>
      {!form && <>
        <div className="btnrow">
          <button data-testid="lern-cal" onClick={async () => { setErrors([]); try { setCal(await api.post("/api/calibration", {})); } catch (e) { fail(e); } }}>Kalibrierkörper erzeugen</button>
          <select data-testid="lern-new" value="" onChange={(e) => e.target.value && newSeries(e.target.value)}><option value="">Neue Messreihe…</option>{Object.entries(data?.arten ?? {}).map(([k, v]: any) => <option key={k} value={k}>{v}</option>)}</select>
          <button data-testid="lern-analyze" onClick={analyze} disabled={!data?.reihen?.length}>Auswerten</button>
        </div>
        {cal && <div className="lib-stock" data-testid="lern-cal-done">
          <b>Kalibrierkörper in exports/{cal.dir}</b>: {cal.bodies.map((b: any) => b.label).join(", ")}.
          <div className="btnrow">{["mass", "presssitz", "ueberhang", "bruecke"].map((a) => <button key={a} className="mini" data-testid={`lern-from-cal-${a}`} onClick={() => newSeries(a, cal.bodies.flatMap((b: any) => b.punkte).filter((p: any) => p.art === a))}>Messreihe {ARTL(data, a)}</button>)}</div>
        </div>}
        <table className="tbl small" data-testid="lern-list"><thead><tr><th>Reihe</th><th>Art</th><th>Maschine · Düse · Profil · Material</th><th>Charge</th><th>Datum</th><th>n</th><th /></tr></thead><tbody>
          {(data?.reihen ?? []).map((r: any) => <tr key={r.id}><td>{r.name}</td><td>{ARTL(data, r.art)}</td><td>{r.maschine} · {r.duese} · {r.profil} · {r.material}</td><td>{r.charge}</td><td>{r.datum}</td>
            <td>{r.messungen.reduce((a: number, m: any) => a + (m.anzahl ?? 1), 0)}</td>
            <td><button className="mini" aria-label="Löschen" onClick={async () => { await api.post("/api/learning/delete", { id: r.id }).catch(fail); load(); setRes(null); }}>×</button></td></tr>)}
        </tbody></table>
        {!data?.reihen?.length && <p className="muted small">Noch keine Messreihen. Kalibrierkörper drucken, messen und hier eintragen.</p>}
        {res && <div data-testid="lern-result">
          {res.widersprueche.map((w: any, i: number) => <div key={i} className="warnbox" data-testid="lern-contra">{w.text}</div>)}
          {res.gruppen.map((g: any, i: number) => <div key={i} className="lib-swapplan">
            <b>{g.art_label}</b> <span className="muted small">{g.kontext.maschine} · {g.kontext.duese} · {g.kontext.profil} · {g.kontext.material} · {g.basis.messungen} Messungen aus {g.basis.reihen.length} Reihe(n){g.basis.chargen.length ? ` · Chargen ${g.basis.chargen.join(", ")}` : ""}</span>
            {g.ergebnisse.map((e: any, j: number) => <div key={j} className="small" data-testid="lern-proposal">
              {e.richtung && <b>{e.richtung}: </b>}{e.mittlere_abweichung !== undefined && <>Abweichung Ø {e.mittlere_abweichung.toFixed(3)} mm, Streuung {e.streuung.toFixed(3)} mm. </>}
              {e.vorschlag ? <span className={e.unsicher ? "warn" : ""}>{e.vorschlag.text}</span> : <span className="muted">{e.grund}</span>}
              {e.unsicher && <span className="warn"> ({e.grund})</span>}
            </div>)}
            {g.hinweise.map((h: string, k: number) => <div key={k} className="warnbox">{h}</div>)}
          </div>)}
          <p className="muted small">{res.hinweis}</p>
        </div>}
      </>}
      {form && <>
        <div className="grid2">
          {([["name", "Name"], ["maschine", "Maschine"], ["duese", "Düse"], ["profil", "Profil"], ["material", "Material"], ["charge", "Charge"]] as const).map(([k, l]) =>
            <Row key={k} label={l}><input data-testid={`lern-${k}`} value={form[k]} onChange={(e) => setForm({ ...form, [k]: e.target.value })} /></Row>)}
        </div>
        <table className="tbl small" data-testid="lern-ms"><thead><tr><th>Stelle</th><th>Soll</th>{form.art === "mass" ? <><th>Ist</th><th>Richtung</th></> : <th>Ergebnis</th>}<th>Anzahl</th><th /></tr></thead><tbody>
          {ms.map((m, i) => { const set = (p: Partial<M>) => setMs(ms.map((x, j) => j === i ? { ...x, ...p } : x)); return <tr key={i}>
            <td><input value={m.stelle} onChange={(e) => set({ stelle: e.target.value })} style={{ width: 150 }} /></td>
            <td><input type="number" step="any" value={m.soll} onChange={(e) => set({ soll: Number(e.target.value) })} style={{ width: 70 }} /></td>
            {form.art === "mass" ? <>
              <td><input type="number" step="any" data-testid={`lern-ist-${i}`} value={m.ist ?? ""} onChange={(e) => set({ ist: e.target.value === "" ? null : Number(e.target.value) })} style={{ width: 70 }} /></td>
              <td><select value={m.richtung} onChange={(e) => set({ richtung: e.target.value })}>{["X", "Y", "Z", "Bohrung", "Außen"].map((r) => <option key={r}>{r}</option>)}</select></td></>
              : <td><select data-testid={`lern-erg-${i}`} value={m.ergebnis ?? ""} onChange={(e) => set({ ergebnis: e.target.value || null })}><option value="">–</option>{(results ?? []).map((r) => <option key={r}>{r}</option>)}</select></td>}
            <td><input type="number" min={1} value={m.anzahl} onChange={(e) => set({ anzahl: Math.max(1, Math.round(Number(e.target.value))) })} style={{ width: 50 }} /></td>
            <td><button className="mini" onClick={() => setMs(ms.filter((_, j) => j !== i))} aria-label="Zeile entfernen">×</button></td></tr>; })}
        </tbody></table>
        <div className="btnrow"><button className="mini" data-testid="lern-addrow" onClick={() => setMs([...ms, { ...(ms[ms.length - 1] ?? { soll: 10, richtung: "X", anzahl: 1, stelle: "" }), ist: null, ergebnis: null }])}>+ Messung</button><button className="mini" onClick={() => setForm(null)}>Abbrechen</button></div>
        <p className="muted small">Datum, Projekt und Revision werden automatisch eingetragen. Messreihen verschiedener Maschinen, Düsen, Profile oder Materialien werden nie gemittelt.</p>
      </>}
      <Errors errors={errors} />
    </Dialog>
  );
}

function ARTL(data: any, a: string) { return data?.arten?.[a] ?? a; }
