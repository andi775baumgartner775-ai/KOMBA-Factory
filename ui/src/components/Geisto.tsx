// Geisto: optionaler lokaler Assistent. Ohne lokales Modell bleibt alles manuell bedienbar.
// Modi: Manuell (keine KI), Assistiert (Bitte mit Auswahl, Pins und Stelle unter dem Mauszeiger),
// Autonom (Auftrag in eigener Arbeitskopie mit Grenzen, Pause, Abbruch, Varianten).
// Ergebnis sind ausschließlich Vorschläge; die Annahme bleibt beim Menschen.
import { SpeechInput } from "./Speech";
import { useCallback, useEffect, useRef, useState } from "react";
import { Markdown } from "./Markdown";
import { api, ApiFailure, type ApiError } from "../api";
import { Errors } from "./Project";
import { NumField } from "./Fields";
import { fmt } from "../util";

export type GeistoMode = "manuell" | "assistiert" | "autonom";
export type GeistoContext = { part?: string; feature?: string; entity?: string; extra: number; pin?: string };

type Req = { id: string; label: string; ref: string; min: number | null; max: number | null };
type Soft = { id: string; label: string; ref: string; ziel: "min" | "max"; gewicht: number };

function AuftragForm(props: { model: any; onStart: (a: any) => void; disabled: boolean }) {
  const params = Object.keys(props.model.parameters ?? {});
  const free = params.filter((k) => props.model.parameters[k].expr == null);
  const [ziel, setZiel] = useState("");
  const [teile, setTeile] = useState<string[]>(props.model.parts.map((p: any) => p.id));
  const [sperren, setSperren] = useState<string[]>([]);
  const [hart, setHart] = useState<Req[]>([]);
  const [weich, setWeich] = useState<Soft[]>([]);
  const [profil, setProfil] = useState<"schnell" | "voll">("voll");
  const [it, setIt] = useState(8);
  const [min, setMin] = useState(5);
  const [aufb, setAufb] = useState(20);
  const [vars, setVars] = useState(2);
  const [pre, setPre] = useState<any>(null);
  const [errors, setErrors] = useState<ApiError[]>([]);
  const auftrag = () => ({
    ziel: ziel.trim(), teile, sperren, pruefprofil: profil,
    hart: hart.map((h) => ({ id: h.id, label: h.label || h.ref, expr: { ref: h.ref }, ...(h.min != null ? { min: h.min } : {}), ...(h.max != null ? { max: h.max } : {}) })),
    weich: weich.map((w) => ({ id: w.id, label: w.label || w.ref, expr: { ref: w.ref }, ziel: w.ziel, gewicht: w.gewicht })),
    grenzen: { iterationen: it, minuten: min, aufbauten: aufb, varianten: vars },
  });
  const check = async () => {
    setErrors([]);
    try { setPre(await api.post("/api/auftrag/precheck", { auftrag: auftrag() })); } catch (e) { if (e instanceof ApiFailure) setErrors(e.errors); }
  };
  const toggle = (l: string[], set: (x: string[]) => void, v: string) => set(l.includes(v) ? l.filter((x) => x !== v) : [...l, v]);
  return (
    <div className="auftrag small" data-testid="auftrag">
      <label>Ziel<textarea rows={2} data-testid="auftrag-ziel" value={ziel} onChange={(e) => { setZiel(e.target.value); setPre(null); }} placeholder="z. B. Innenraum mindestens 80 mm breit, Gehäuse möglichst schmal" /></label>
      <div><b>Änderbare Teile</b> {props.model.parts.map((p: any) => <label key={p.id} className="chip"><input type="checkbox" data-testid={`auftrag-teil-${p.id}`} checked={teile.includes(p.id)} onChange={() => { toggle(teile, setTeile, p.id); setPre(null); }} /> {p.label}</label>)}</div>
      <div><b>Zusätzlich gesperrt</b> {free.map((k) => <label key={k} className="chip"><input type="checkbox" data-testid={`auftrag-sperre-${k}`} checked={sperren.includes(k)} onChange={() => { toggle(sperren, setSperren, k); setPre(null); }} /> {k}</label>)}</div>
      <div><b>Harte Anforderungen</b> <button className="mini" data-testid="auftrag-hart-add" onClick={() => setHart([...hart, { id: `h${hart.length + 1}`, label: "", ref: params[0], min: null, max: null }])}>＋</button>
        {hart.map((h, i) => <div key={h.id} className="auftrag-row">
          <select data-testid={`auftrag-hart-ref-${i}`} value={h.ref} onChange={(e) => { const n = [...hart]; n[i] = { ...h, ref: e.target.value }; setHart(n); setPre(null); }}>{params.map((k) => <option key={k}>{k}</option>)}</select>
          ≥ <NumField value={h.min} width={60} testid={`auftrag-hart-min-${i}`} onCommit={(v) => { const n = [...hart]; n[i] = { ...h, min: v }; setHart(n); setPre(null); }} />
          ≤ <NumField value={h.max} width={60} testid={`auftrag-hart-max-${i}`} onCommit={(v) => { const n = [...hart]; n[i] = { ...h, max: v }; setHart(n); setPre(null); }} />
          <button className="mini" onClick={() => setHart(hart.filter((_, j) => j !== i))}>×</button></div>)}</div>
      <div><b>Weiche Anforderungen</b> <button className="mini" data-testid="auftrag-weich-add" onClick={() => setWeich([...weich, { id: `w${weich.length + 1}`, label: "", ref: params[0], ziel: "min", gewicht: 1 }])}>＋</button>
        {weich.map((w, i) => <div key={w.id} className="auftrag-row">
          <select value={w.ziel} onChange={(e) => { const n = [...weich]; n[i] = { ...w, ziel: e.target.value as any }; setWeich(n); }}><option value="min">möglichst klein</option><option value="max">möglichst groß</option></select>
          <select data-testid={`auftrag-weich-ref-${i}`} value={w.ref} onChange={(e) => { const n = [...weich]; n[i] = { ...w, ref: e.target.value }; setWeich(n); }}>{params.map((k) => <option key={k}>{k}</option>)}</select>
          Gewicht <NumField value={w.gewicht} width={44} min={0.1} onCommit={(v) => { const n = [...weich]; n[i] = { ...w, gewicht: v ?? 1 }; setWeich(n); }} />
          <button className="mini" onClick={() => setWeich(weich.filter((_, j) => j !== i))}>×</button></div>)}</div>
      <div className="auftrag-row"><b>Prüfprofil</b> <select data-testid="auftrag-profil" value={profil} onChange={(e) => setProfil(e.target.value as any)}><option value="voll">voll (alle Prüfungen)</option><option value="schnell">schnell (Geometrie + Anforderungen)</option></select></div>
      <div className="auftrag-row"><b>Grenzen</b> Iterationen <NumField value={it} width={44} min={1} max={30} testid="auftrag-it" onCommit={(v) => setIt(v ?? 8)} />
        Minuten <NumField value={min} width={44} min={1} max={60} onCommit={(v) => setMin(v ?? 5)} /> Aufbauten <NumField value={aufb} width={44} min={1} max={200} onCommit={(v) => setAufb(v ?? 20)} />
        Varianten <NumField value={vars} width={36} min={1} max={4} testid="auftrag-var" onCommit={(v) => setVars(v ?? 2)} /></div>
      <div className="btnrow" style={{ padding: 0 }}>
        <button data-testid="auftrag-check" disabled={!ziel.trim()} onClick={check}>Vorab prüfen</button>
        <button className="primary" data-testid="auftrag-start" disabled={!ziel.trim() || props.disabled} onClick={() => props.onStart(auftrag())}>Auftrag starten</button>
      </div>
      <Errors errors={errors} />
      {pre && <Precheck pre={pre} />}
    </div>
  );
}

function Precheck(props: { pre: any }) {
  const p = props.pre;
  return (<div data-testid="auftrag-pre" className={p.ok ? "" : "warnbox"}>
    {p.ok ? <span>Vorprüfung: keine Konflikte. Ausgang: <b>{p.ausgang.gesamt}</b>{p.gesperrt.length ? ` · gesperrt: ${p.gesperrt.join(", ")}` : ""}</span> : <>
      <b>Konflikt vor der Optimierung</b> – der Auftrag wird so nicht gestartet.
      {p.fehler.map((f: string, i: number) => <div key={i}>{f}</div>)}
      {p.konflikte.map((k: any, i: number) => <div key={i} data-testid={`auftrag-konflikt-${i}`}>{k.text}<ul>{k.alternativen.map((a: string, j: number) => <li key={j}>{a}</li>)}</ul></div>)}</>}
  </div>);
}

function VariantCompare(props: { ids: string[]; onShow: (id: string) => void; variants: any[] }) {
  const [d, setD] = useState<any>(null);
  useEffect(() => { if (props.ids.length) api.get(`/api/variants/compare?ids=${props.ids.join(",")}`).then(setD).catch(() => setD(null)); }, [props.ids.join(",")]);
  if (!d) return null;
  const pids = Array.from(new Set(d.variants.flatMap((v: any) => v.parameters.map((p: any) => p.id)))) as string[];
  const ev = (id: string) => props.variants.find((v) => v.proposal === id)?.bewertung;
  return (
    <table className="small" data-testid="variant-table"><thead><tr><th /> {d.variants.map((v: any) => <th key={v.id}>{v.summary.replace(/^\[[^\]]+\] /, "")}</th>)}</tr></thead><tbody>
      {pids.map((p) => <tr key={p}><td>{p}</td>{d.variants.map((v: any) => { const x = v.parameters.find((q: any) => q.id === p); return <td key={v.id}>{x ? `${fmt(x.old)} → ${fmt(x.new)}` : "–"}</td>; })}</tr>)}
      <tr><td>Teile</td>{d.variants.map((v: any) => <td key={v.id}>{v.parts.filter((x: any) => x.change !== "unchanged").map((x: any) => `${x.id}: ${x.size_new?.map((s: number) => fmt(s)).join("×")}`).join("; ")}</td>)}</tr>
      <tr><td>Auftrag</td>{d.variants.map((v: any) => <td key={v.id} data-testid={`variant-eval-${v.id}`}>{ev(v.id)?.gesamt ?? "–"}{ev(v.id)?.weich_score != null ? ` · Ziel ${fmt(ev(v.id).weich_score)}` : ""}</td>)}</tr>
      <tr><td>Prüfung</td>{d.variants.map((v: any) => <td key={v.id}>{v.report ? (v.report.blocking?.length ? <span className="bad">blockiert</span> : `${v.report.summary?.pass ?? 0} ok · ${v.report.summary?.unknown ?? 0} offen`) : "nicht belegt"}</td>)}</tr>
      <tr><td /> {d.variants.map((v: any) => <td key={v.id}><button className="mini" data-testid={`variant-show-${v.id}`} onClick={() => props.onShow(v.id)}>vergleichen / annehmen</button></td>)}</tr>
    </tbody></table>
  );
}

export type GeistoState = "bereit" | "beschaeftigt" | "rueckfrage" | "erfolg" | "problem" | "aus";
const STATE_TEXT: Record<GeistoState, string> = { bereit: "bereit", beschaeftigt: "beschäftigt", rueckfrage: "Rückfrage", erfolg: "Erfolg", problem: "Problem", aus: "Manuell" };

/** DES-07: Zustand mit zurückhaltender Bewegung; bei reduzierter Bewegung statisch (CSS), Zustand immer auch als Text und Zeichen. */
export function GeistoMark(props: { state: GeistoState }) {
  const sign = { bereit: "", beschaeftigt: "…", rueckfrage: "?", erfolg: "✓", problem: "!", aus: "" }[props.state];
  return (
    <span className={`geisto-mark st-${props.state}`} data-testid="geisto-mark" data-state={props.state} role="img" aria-label={`Geisto: ${STATE_TEXT[props.state]}`}>
      <img src="/favicon.svg" alt="" width={18} height={18} />
      {sign && <span className="geisto-badge" aria-hidden="true">{sign}</span>}
    </span>
  );
}

export function GeistoPanel(props: { onShowProposal: (id: string) => void; model: any; context: GeistoContext; mode: GeistoMode; setMode: (m: GeistoMode) => void; quick?: { prompt: string; cursor: any; n: number } | null; onQuickDone?: () => void; proposals?: any[] }) {
  const [info, setInfo] = useState<any>(null);
  const [prompt, setPrompt] = useState("");
  const [model, setModel] = useState("");
  const [errors, setErrors] = useState<ApiError[]>([]);
  const [probing, setProbing] = useState(false);

  const load = useCallback(async (probe = false) => {
    try {
      const d = await api.get(`/api/assistant${probe ? "?probe=1" : ""}`);
      setInfo((old: any) => ({ ...old, ...d }));
      if (probe && d.models?.length) setModel((m) => m || d.models[0].id);
    } catch (e) { if (e instanceof ApiFailure) setErrors(e.errors); }
  }, []);
  useEffect(() => { load(true); }, [load]);
  const running = info?.job?.state === "läuft" || info?.job?.state === "pausiert";
  useEffect(() => {
    if (!running) return;
    const t = setInterval(() => load(false), 600);
    return () => clearInterval(t);
  }, [running, load]);

  const start = async (body: any) => {
    setErrors([]);
    try { await api.post("/api/assistant", { ...body, model: model || undefined }); await load(false); }
    catch (e) { if (e instanceof ApiFailure) setErrors(e.errors); }
  };
  useEffect(() => {
    if (!props.quick || !props.quick.prompt.trim()) return;
    const q = props.quick;
    props.onQuickDone?.();  // genau einmal senden, auch wenn der Reiter später neu geöffnet wird
    start({ prompt: q.prompt, cursor: q.cursor, chat: true });
  }, [props.quick?.n]);
  const act = async (path: string, body?: any) => {
    try { await api.post(path, body ?? {}); } catch (e) { if (e instanceof ApiFailure) setErrors(e.errors); } finally { load(false); }
  };
  const job = info?.job;
  const ctx = props.context;
  const gstate: GeistoState = props.mode === "manuell" ? "aus" : job?.state === "läuft" ? "beschaeftigt"
    : job?.state === "pausiert" || job?.state === "konflikt" ? "rueckfrage"
    : job?.state === "fehler" || info?.reachable === false || errors.length ? "problem"
    : job?.state === "fertig" && (job.proposals?.length ?? 0) > 0 ? "erfolg" : "bereit";
  return (
    <div className="props geisto" data-testid="geisto-panel">
      <div className="panel-h"><GeistoMark state={gstate} /> Geisto <span className="muted small" data-testid="geisto-statetext">{STATE_TEXT[gstate]}</span>
        <span className="tabs">{(["manuell", "assistiert", "autonom"] as GeistoMode[]).map((m) => <button key={m} data-testid={`geisto-mode-${m}`} className={props.mode === m ? "on" : ""} onClick={() => props.setMode(m)}>{m[0].toUpperCase() + m.slice(1)}</button>)}</span></div>
      <div className="pad small">
        {props.mode === "manuell" ? <div data-testid="geisto-manual-mode">Modus <b>Manuell</b>: keine KI aktiv. Alle Funktionen sind über Werkzeuge, Befehle (S) und Dialoge bedienbar.</div> : <>
          <ConnBar info={info} model={model} setModel={setModel} reload={load} setInfo={setInfo} setErrors={setErrors} probing={probing} setProbing={setProbing} />
          <p className="muted">Geisto arbeitet mit Agentenrechten: lesen, prüfen, Vorschläge anlegen. Übernehmen kannst nur du. Keine Cloud, kein Schlüssel.</p>
          {props.mode === "assistiert" && <ChatWindow job={job} running={running} ctx={ctx} prompt={prompt} setPrompt={setPrompt} reachable={!!info?.reachable}
            send={(t) => start({ prompt: t, chat: true })} onShowProposal={props.onShowProposal} proposals={props.proposals ?? []}
            clear={async () => { try { await api.post("/api/assistant/chat/clear"); await load(false); } catch (e) { if (e instanceof ApiFailure) setErrors(e.errors); } }} />}
          {props.mode === "autonom" && <AuftragForm model={props.model} disabled={running} onStart={(a) => start({ prompt: "", auftrag: a })} />}
          {running && <div className="btnrow" style={{ padding: "4px 0" }}>
            {job.state === "läuft" ? <button data-testid="geisto-pause" onClick={() => act("/api/assistant/pause", { pause: true })}>Pause</button>
              : <button data-testid="geisto-resume" onClick={() => act("/api/assistant/pause", { pause: false })}>Fortsetzen</button>}
            <button data-testid="geisto-cancel" onClick={() => act("/api/assistant/cancel")}>Abbrechen</button></div>}
          <Errors errors={errors} />
          {job && job.state !== "bereit" && !(job.mode === "chat" && props.mode === "assistiert") && (
            <div data-testid="geisto-job">
              <div>Status: <b data-testid="geisto-state">{job.state}</b>{job.mode ? ` · ${job.mode}` : ""}{job.session ? ` · Sitzung ${job.session}` : ""}{job.seconds != null ? ` · ${job.seconds} s` : ""}{job.model ? ` · ${job.model}` : ""}</div>
              {job.state === "konflikt" && job.precheck && <Precheck pre={job.precheck} />}
              {job.iterations != null && <div data-testid="geisto-limits">Iterationen {job.iterations} · Aufbauten {job.builds}{job.stop_reason ? ` · gestoppt: ${job.stop_reason}` : ""}</div>}
              <ol className="geisto-log">{(job.log ?? []).filter((e: any) => e.type !== "denkt").map((e: any, i: number) => (
                <li key={i} className={e.ok === false ? "bad" : ""}>{e.type === "nachfrage" ? "Nachfrage an das Modell" : e.type === "pause" ? "pausiert" : e.type === "weiter" ? "fortgesetzt"
                  : e.type === "iteration" ? <>Arbeitskopie geprüft #{e.n}: {e.gesamt ?? "Fehler"}{e.scope?.length ? ` – ${e.scope.join("; ")}` : ""}{e.errors?.length ? ` – ${e.errors.join("; ")}` : ""}</>
                  : e.type === "variante" ? <>Variante {e.name} → {e.proposal} ({e.gesamt})</>
                  : <>{e.name}{e.ok === false ? `: ${e.errors.join("; ")}` : " ✓"}{e.proposal ? ` → ${e.proposal}` : ""}</>}</li>))}</ol>
              {job.state === "fehler" && <Errors errors={job.errors ?? []} />}
              {job.ergebnis && <div data-testid="geisto-ergebnis">Ergebnis (Bewertung der App, nicht des Modells): <b>{job.ergebnis}</b></div>}
              {job.answer && <div className="geisto-answer" data-testid="geisto-answer">{String(job.answer).replace(/\*\*/g, "").replace(/`/g, "").replace(/\$\\rightarrow\$/g, "→")}</div>}
              {job.variants?.length > 1 ? <VariantCompare ids={job.proposals} variants={job.variants} onShow={props.onShowProposal} />
                : (job.proposals ?? []).map((id: string) => <button key={id} data-testid={`geisto-prop-${id}`} onClick={() => props.onShowProposal(id)}>Vorschlag {id} vergleichen</button>)}
            </div>
          )}
        </>}
      </div>
    </div>
  );
}

function fmtS(x: number | undefined): string { return x == null ? "?" : x.toFixed(1).replace(".", ","); }

const KNOWN_HINT = "LM Studio 1234 · Ollama 11434 · llama.cpp 8080 · Jan 1337 · KoboldCpp 5001 · vLLM 8000";

/** Verbindung zum lokalen Modell: erkannte Server, freier Endpunkt (nur 127.0.0.1/localhost), Modellname mit Vorschlägen. */
function ConnBar(props: { info: any; model: string; setModel: (m: string) => void; reload: (probe?: boolean) => Promise<void>; setInfo: (f: any) => void;
  setErrors: (e: ApiError[]) => void; probing: boolean; setProbing: (b: boolean) => void }) {
  const { info, model } = props;
  const [servers, setServers] = useState<any[] | null>(null);
  const [scanning, setScanning] = useState(false);
  const [ep, setEp] = useState("");
  useEffect(() => { if (info?.endpoint && !ep) setEp(info.endpoint); }, [info?.endpoint]);
  const scan = async () => {
    setScanning(true);
    try { const d = await api.get<any>("/api/assistant/servers"); setServers(d.servers); } catch (e) { if (e instanceof ApiFailure) props.setErrors(e.errors); }
    finally { setScanning(false); }
  };
  useEffect(() => { scan(); }, []);
  const use = async (endpoint: string, first?: string) => {
    props.setErrors([]);
    try { await api.post("/api/assistant/endpoint", { endpoint }); setEp(endpoint); if (first) props.setModel(first); else props.setModel(""); await props.reload(true); }
    catch (e) { if (e instanceof ApiFailure) props.setErrors(e.errors); }
  };
  const live = (servers ?? []).filter((x) => x.reachable);
  return (
    <div className="conn" data-testid="geisto-conn">
      <div className="conn-row">
        <span className={`conn-dot ${info?.reachable ? "on" : info?.reachable === false ? "off" : ""}`} aria-hidden="true" />
        <b>Lokales Modell</b>
        <span className="muted" data-testid={info == null ? undefined : info.reachable ? "geisto-ready" : "geisto-manual"}>{info == null ? "prüfe…" : info.reachable ? `verbunden · ${info.models.length} Modell${info.models.length === 1 ? "" : "e"}` : "nicht erreichbar – ohne KI bleibt alles manuell bedienbar"}</span>
        <span className="grow" />
        <button className="mini" data-testid="geisto-scan" disabled={scanning} onClick={scan}>{scanning ? "suche…" : "Server suchen"}</button>
      </div>
      {servers && <div className="conn-servers" data-testid="geisto-servers">
        {live.length === 0 && <span className="muted">Kein lokaler Server gefunden ({KNOWN_HINT}). Ohne KI bleibt alles manuell bedienbar.</span>}
        {live.map((x) => <button key={x.endpoint} className={`srv ${x.endpoint === info?.endpoint ? "on" : ""}`} data-testid={`geisto-srv-${x.label}`} title={x.endpoint}
          onClick={() => use(x.endpoint, x.models[0])}><span className="conn-dot on" />{x.label}<small>{x.models.length} Modell{x.models.length === 1 ? "" : "e"}</small></button>)}
      </div>}
      <div className="conn-row">
        <label className="muted" htmlFor="geisto-ep">Endpunkt</label>
        <input id="geisto-ep" data-testid="geisto-endpoint" className="grow" value={ep} spellCheck={false} onChange={(e) => setEp(e.target.value)}
          onKeyDown={(e) => { if (e.key === "Enter") use(ep.trim()); }} placeholder="http://127.0.0.1:1234/v1" />
        <button className="mini" data-testid="geisto-connect" disabled={!ep.trim()} onClick={() => use(ep.trim())}>verbinden</button>
      </div>
      {info?.reachable && <div className="conn-row">
        <label className="muted" htmlFor="geisto-model">Modell</label>
        <input id="geisto-model" data-testid="geisto-model" className="grow" list="geisto-models" value={model} spellCheck={false}
          onChange={(e) => props.setModel(e.target.value)} placeholder="Modellname" />
        <datalist id="geisto-models">{info.models.map((m: any) => <option key={m.id} value={m.id}>{info.tool_probes?.[m.id]?.verdict ?? ""}</option>)}</datalist>
        <button className="mini" data-testid="geisto-toolprobe" disabled={props.probing || !model} title="Prüft, ob das Modell Werkzeuge richtig aufruft" onClick={async () => {
          props.setProbing(true); props.setErrors([]);
          try { const d = await api.get<any>(`/api/assistant?probe=1&tools=1&model=${encodeURIComponent(model)}`); props.setInfo((old: any) => ({ ...old, ...d })); }
          catch (e) { if (e instanceof ApiFailure) props.setErrors(e.errors); } finally { props.setProbing(false); }
        }}>{props.probing ? "teste…" : "Werkzeugtest"}</button>
      </div>}
      {info?.tool_probes?.[model] && <div data-testid="geisto-toolprobe-result" className={`conn-probe ${info.tool_probes[model].correct ? "good" : "bad"}`}>
        {info.tool_probes[model].verdict} ({fmtS(info.tool_probes[model].seconds)} s){info.tool_probes[model].correct ? "" : " – für Geisto ungeeignet"}</div>}
    </div>
  );
}

const TOOL_TEXT: Record<string, string> = { kontext: "Projekt gelesen", teil: "Teil untersucht", befehle: "Befehle gelesen", pruefen: "Prüfbericht gelesen",
  vorschlag_anlegen: "Vorschlag angelegt", vorschlag_vergleich: "Vorschlag verglichen", bauen: "gebaut und geprüft", druckregeln: "Druckregeln gelesen",
  bibliothek: "Bibliothek durchsucht", datenbank: "Datenbank gelesen" };

/** Chatfenster: Verlauf mit dem lokalen Modell. Jede Runde arbeitet mit Agentenrechten und endet höchstens in Vorschlägen. */
function ChatWindow(props: { job: any; running: boolean; ctx: GeistoContext; prompt: string; setPrompt: (s: string) => void; reachable: boolean;
  send: (t: string) => void; clear: () => void; onShowProposal: (id: string) => void; proposals: any[] }) {
  const propState = (id: string) => { const p = props.proposals.find((x) => x.id === id); return !p ? "erledigt" : p.stale ? "veraltet" : p.status !== "valid" ? "ungültig" : ""; };
  const chat: any[] = props.job?.chat ?? [];
  const end = useRef<HTMLDivElement | null>(null);
  const live = props.running && props.job?.mode === "chat" ? (props.job.log ?? []).filter((e: any) => e.type === "werkzeug") : [];
  useEffect(() => { end.current?.scrollIntoView({ block: "end", behavior: "smooth" }); }, [chat.length, live.length, props.running]);
  const go = () => { const t = props.prompt.trim(); if (t && props.reachable && !props.running) { props.send(t); props.setPrompt(""); } };
  const ctx = props.ctx;
  return (
    <div className="chat" data-testid="geisto-chat">
      <div className="chat-log" role="log" aria-live="polite">
        {chat.length === 0 && !props.running && <div className="chat-empty">
          <b>Sag Geisto, was entstehen soll.</b>
          <div>Zum Beispiel: „Bau einen Halter für ein 18650-Akku mit Schnapphaken“ oder „Prüfe, ob der Deckel noch 0,2 mm Spiel hat“.</div>
          <div className="muted">Geisto baut und prüft in einer Arbeitskopie und legt höchstens Vorschläge an. Übernehmen kannst nur du.</div>
        </div>}
        {chat.map((t, i) => <div key={i} className={`msg ${t.role} ${t.state === "fehler" ? "err" : ""}`} data-testid={`chat-msg-${i}`}>
          {t.role === "user" ? <div className="msg-b">{t.content}</div> : <div className="msg-b" data-testid={i === chat.length - 1 ? "geisto-answer" : undefined}>
            <Markdown text={t.content || (t.proposals?.length ? "Vorschlag angelegt." : "(keine Antwort)")} />
            {(t.tools?.length > 0 || t.seconds != null) && <div className="msg-meta">{Array.from(new Set<string>(t.tools ?? [])).map((x) => <span key={x} className="tool">{TOOL_TEXT[x] ?? x}</span>)}
              {t.seconds != null && <span className="muted">{fmtS(t.seconds)} s{t.model ? ` · ${t.model}` : ""}</span>}</div>}
            {(t.proposals ?? []).map((id: string) => { const st = propState(id); return st === ""
              ? <button key={id} className="primary prop-btn" data-testid={`geisto-prop-${id}`} onClick={() => props.onShowProposal(id)}>Vorschlag {id} ansehen</button>
              : st === "erledigt" ? <div key={id} className="muted prop-old">Vorschlag {id}: erledigt (übernommen oder verworfen)</div>
              : <button key={id} className="prop-btn" data-testid={`geisto-oldprop-${id}`} onClick={() => props.onShowProposal(id)}>Vorschlag {id} ({st}) ansehen</button>; })}
          </div>}
        </div>)}
        {props.running && props.job?.mode === "chat" && <div className="msg assistant working" data-testid="geisto-working">
          <div className="msg-b"><span className="think" aria-hidden="true"><i /><i /><i /></span> Geisto arbeitet
            {live.length > 0 && <ol className="chat-tools">{live.map((e: any, i: number) => <li key={i} className={e.ok ? "" : "bad"}>{TOOL_TEXT[e.name] ?? e.name}{e.ok ? "" : `: ${(e.errors ?? []).join("; ")}`}</li>)}</ol>}</div>
        </div>}
        {props.job?.state === "fehler" && props.job?.mode === "chat" && <Errors errors={props.job.errors ?? []} />}
        <div ref={end} />
      </div>
      {props.job?.mode === "chat" && props.job.state !== "bereit" && <div className="chat-status muted" data-testid="geisto-job">Status: <b data-testid="geisto-state">{props.job.state}</b>
        {props.job.state === "fehler" ? ` – ${(props.job.errors ?? []).map((e: any) => e.message).join("; ")}` : ""}</div>}
      <div className="chat-ctx muted" data-testid="geisto-context">{ctx.part ? <>Bezug: Teil <b>{ctx.part}</b>{ctx.feature ? `, Schritt ${ctx.feature}` : ""}{ctx.entity ? `, ${ctx.entity}` : ""}{ctx.extra ? ` + ${ctx.extra} weitere` : ""}</> : ctx.pin ? <>Bezug: Pin {ctx.pin}</> : "Kein Bezug gewählt"} · Leertaste über dem Modell fragt genau dort</div>
      <div className="chat-in">
        <textarea rows={3} data-testid="geisto-prompt" aria-label="Nachricht an Geisto" placeholder={props.reachable ? "Nachricht an Geisto (Enter sendet, Umschalt+Enter neue Zeile)" : "Erst ein lokales Modell verbinden"}
          value={props.prompt} readOnly={props.running} aria-busy={props.running} onChange={(e) => props.setPrompt(e.target.value)}
          onKeyDown={(e) => { if (e.key === "Enter" && !e.shiftKey) { e.preventDefault(); go(); } }} />
        <div className="chat-btns">
          <SpeechInput disabled={props.running} onAccept={(t) => props.setPrompt((props.prompt.trim() ? props.prompt.trimEnd() + " " : "") + t)} />
          <span className="grow" />
          {chat.length > 0 && <button className="mini" data-testid="geisto-clear" disabled={props.running} onClick={props.clear}>Verlauf leeren</button>}
          <button className="primary" data-testid="geisto-start" disabled={!props.reachable || props.running || !props.prompt.trim()} onClick={go}>Senden</button>
        </div>
      </div>
    </div>
  );
}
