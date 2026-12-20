// Geisto: optionaler lokaler Assistent. Ohne lokales Modell bleibt alles manuell bedienbar.
// Ergebnis sind ausschließlich Vorschläge; die Annahme bleibt beim Menschen (links unter Vorschläge).
import { useCallback, useEffect, useState } from "react";
import { api, ApiFailure, type ApiError } from "../api";
import { Errors } from "./Project";

export function GeistoPanel(props: { onShowProposal: (id: string) => void }) {
  const [info, setInfo] = useState<any>(null);
  const [prompt, setPrompt] = useState("");
  const [model, setModel] = useState("");
  const [errors, setErrors] = useState<ApiError[]>([]);

  const load = useCallback(async (probe = false) => {
    try {
      const d = await api.get(`/api/assistant${probe ? "?probe=1" : ""}`);
      setInfo((old: any) => ({ ...old, ...d }));
      if (probe && d.models?.length) setModel((m) => m || d.models[0].id);
    } catch (e) { if (e instanceof ApiFailure) setErrors(e.errors); }
  }, []);
  useEffect(() => { load(true); }, [load]);
  const running = info?.job?.state === "läuft";
  useEffect(() => {
    if (!running) return;
    const t = setInterval(() => load(false), 600);
    return () => clearInterval(t);
  }, [running, load]);

  const start = async () => {
    setErrors([]);
    try { await api.post("/api/assistant", { prompt, model: model || undefined }); await load(false); }
    catch (e) { if (e instanceof ApiFailure) setErrors(e.errors); }
  };
  const job = info?.job;
  return (
    <div className="props geisto" data-testid="geisto-panel">
      <div className="panel-h"><img src="/favicon.svg" alt="" width={16} height={16} style={{ imageRendering: "pixelated" }} /> Geisto</div>
      <div className="pad small">
        {info == null ? "prüfe lokales Modell…" : info.reachable ? (
          <div data-testid="geisto-ready">Lokales Modell erreichbar ({info.endpoint}).
            <div className="row" style={{ padding: "4px 0" }}><label>Modell</label>
              <select value={model} onChange={(e) => setModel(e.target.value)} data-testid="geisto-model">
                {info.models.map((m: any) => <option key={m.id} value={m.id}>{m.id}</option>)}</select></div>
          </div>
        ) : info.reachable === false ? (
          <div className="warnbox" data-testid="geisto-manual">
            <b>Modus Manuell.</b> Kein lokales Modell erreichbar – alle Funktionen bleiben ohne KI nutzbar.
            Für Geisto ein lokales Modell starten (z. B. LM Studio: <code>lms server start</code>, Modell laden) und neu prüfen.
            <div><button className="mini" onClick={() => load(true)}>neu prüfen</button></div>
          </div>
        ) : null}
        <p className="muted">Geisto arbeitet mit Agentenrechten: lesen, prüfen, Vorschläge anlegen. Übernehmen kannst nur du. Keine Cloud, kein Schlüssel.</p>
        <textarea rows={4} data-testid="geisto-prompt" placeholder="z. B. Mach das Gehäuse 90 mm breit und prüfe den Deckel." value={prompt}
          onChange={(e) => setPrompt(e.target.value)} disabled={running} />
        <div className="btnrow" style={{ padding: "6px 0" }}>
          <button className="primary" data-testid="geisto-start" disabled={!info?.reachable || running || !prompt.trim()} onClick={start}>Vorschlag erarbeiten</button>
          {running && <button data-testid="geisto-cancel" onClick={async () => { await api.post("/api/assistant/cancel"); load(false); }}>Abbrechen</button>}
        </div>
        <Errors errors={errors} />
        {job && job.state !== "bereit" && (
          <div data-testid="geisto-job">
            <div>Status: <b data-testid="geisto-state">{job.state}</b>{job.seconds != null ? ` · ${job.seconds} s` : ""}{job.model ? ` · ${job.model}` : ""}</div>
            <ol className="geisto-log">{(job.log ?? []).filter((e: any) => e.type !== "denkt").map((e: any, i: number) => (
              <li key={i} className={e.ok === false ? "bad" : ""}>{e.type === "nachfrage" ? "Nachfrage an das Modell" : <>{e.name}{e.ok === false ? `: ${e.errors.join("; ")}` : " ✓"}{e.proposal ? ` → ${e.proposal}` : ""}</>}</li>))}</ol>
            {job.state === "fehler" && <Errors errors={job.errors ?? []} />}
            {job.answer && <div className="geisto-answer" data-testid="geisto-answer">{String(job.answer).replace(/\*\*/g, "").replace(/`/g, "").replace(/\$\\rightarrow\$/g, "→")}</div>}
            {(job.proposals ?? []).map((id: string) => <button key={id} data-testid={`geisto-prop-${id}`} onClick={() => props.onShowProposal(id)}>Vorschlag {id} vergleichen</button>)}
          </div>
        )}
      </div>
    </div>
  );
}
