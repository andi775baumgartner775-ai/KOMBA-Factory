import { useEffect, useRef, useState } from "react";
import { api, ApiFailure, type ApiError } from "../api";
import { Errors } from "./Project";

/** B-07: optionale lokale Spracheingabe. Aufnahme nur nach Klick, sichtbar mit Zeit und Pegel; Erkennung offline im Dienst;
 *  der erkannte Text ist ein Vorschlag, den der Mensch korrigiert und erst dann übernimmt. */
let availCache: any = null;

function encodeWav(chunks: Float32Array[], rate: number, target = 16000): Uint8Array {
  const n = chunks.reduce((a, c) => a + c.length, 0);
  const all = new Float32Array(n);
  let o = 0;
  for (const c of chunks) { all.set(c, o); o += c.length; }
  const ratio = rate / target;
  const len = Math.floor(n / ratio);
  const pcm = new Int16Array(len);
  for (let i = 0; i < len; i++) {
    const a = Math.floor(i * ratio), b = Math.min(n, Math.floor((i + 1) * ratio));
    let s = 0;
    for (let k = a; k < b; k++) s += all[k];
    const v = b > a ? s / (b - a) : all[a] ?? 0;
    pcm[i] = Math.max(-32768, Math.min(32767, Math.round(v * 32767)));
  }
  const buf = new ArrayBuffer(44 + pcm.byteLength);
  const dv = new DataView(buf);
  const w = (off: number, s: string) => { for (let i = 0; i < s.length; i++) dv.setUint8(off + i, s.charCodeAt(i)); };
  w(0, "RIFF"); dv.setUint32(4, 36 + pcm.byteLength, true); w(8, "WAVE"); w(12, "fmt ");
  dv.setUint32(16, 16, true); dv.setUint16(20, 1, true); dv.setUint16(22, 1, true); dv.setUint32(24, target, true);
  dv.setUint32(28, target * 2, true); dv.setUint16(32, 2, true); dv.setUint16(34, 16, true); w(36, "data"); dv.setUint32(40, pcm.byteLength, true);
  new Uint8Array(buf, 44).set(new Uint8Array(pcm.buffer));
  return new Uint8Array(buf);
}

function b64(u: Uint8Array): string {
  let s = "";
  for (let i = 0; i < u.length; i += 0x8000) s += String.fromCharCode(...u.subarray(i, i + 0x8000));
  return btoa(s);
}

export function SpeechInput(props: { onAccept: (text: string) => void; disabled?: boolean }) {
  const [avail, setAvail] = useState<any>(availCache);
  const [phase, setPhase] = useState<"idle" | "rec" | "busy" | "check">("idle");
  const [secs, setSecs] = useState(0);
  const [level, setLevel] = useState(0);
  const [text, setText] = useState("");
  const [meta, setMeta] = useState<any>(null);
  const [errors, setErrors] = useState<ApiError[]>([]);
  const rec = useRef<{ stream: MediaStream; ctx: AudioContext; chunks: Float32Array[]; t0: number; timer: number } | null>(null);
  useEffect(() => {
    if (!availCache) api.get<any>("/api/speech").then((d) => { availCache = d; setAvail(d); }).catch(() => setAvail({ available: false }));
    return () => { stopTracks(); };
  }, []);
  const stopTracks = () => {
    const r = rec.current;
    if (!r) return;
    window.clearInterval(r.timer);
    r.stream.getTracks().forEach((t) => t.stop());
    r.ctx.close().catch(() => undefined);
    rec.current = null;
  };
  if (!avail?.available) return null;
  const start = async () => {
    setErrors([]); setText(""); setMeta(null);
    try {
      const stream = await navigator.mediaDevices.getUserMedia({ audio: { channelCount: 1, echoCancellation: true, noiseSuppression: true } });
      const ctx = new AudioContext();
      const src = ctx.createMediaStreamSource(stream);
      const proc = ctx.createScriptProcessor(4096, 1, 1);
      const chunks: Float32Array[] = [];
      proc.onaudioprocess = (e) => {
        const d = e.inputBuffer.getChannelData(0);
        chunks.push(new Float32Array(d));
        let m = 0; for (let i = 0; i < d.length; i += 16) m = Math.max(m, Math.abs(d[i]));
        setLevel(m);
      };
      src.connect(proc); proc.connect(ctx.destination);
      const t0 = performance.now();
      const timer = window.setInterval(() => {
        const s = (performance.now() - t0) / 1000;
        setSecs(s);
        if (s > 120) stop();  // Grenze: 2 Minuten je Aufnahme
      }, 200);
      rec.current = { stream, ctx, chunks, t0, timer };
      setPhase("rec");
    } catch (e) {
      setErrors([{ code: "SERVICE_UNAVAILABLE", path: "", message: `Mikrofon nicht verfügbar: ${(e as Error).name}`, hint: "Mikrofon anschließen bzw. Zugriff erlauben" }]);
    }
  };
  const stop = async () => {
    const r = rec.current;
    if (!r) return;
    const rate = r.ctx.sampleRate, chunks = r.chunks;
    stopTracks();
    setPhase("busy");
    try {
      const d = await api.post<any>("/api/speech/transcribe", { data: b64(encodeWav(chunks, rate)) });
      setText(d.text ?? ""); setMeta(d); setPhase("check");
    } catch (e) { if (e instanceof ApiFailure) setErrors(e.errors); setPhase("idle"); }
  };
  return (
    <div className="speech" data-testid="speech">
      {phase === "idle" && <button className="mini" data-testid="speech-start" disabled={props.disabled} title={`${avail.engine}. ${avail.privacy}`} onClick={start}>🎤 Sprechen</button>}
      {phase === "rec" && <span className="speech-rec" data-testid="speech-recording">
        <span className="rec-dot" /> Aufnahme läuft {secs.toFixed(0)} s <span className="speech-level"><span style={{ width: `${Math.min(100, level * 300)}%` }} /></span>
        <button className="mini primary" data-testid="speech-stop" onClick={stop}>Stopp</button>
        <button className="mini" onClick={() => { stopTracks(); setPhase("idle"); }}>Abbrechen</button></span>}
      {phase === "busy" && <span className="muted" data-testid="speech-busy">erkenne Sprache (offline)…</span>}
      {phase === "check" && <div data-testid="speech-check">
        <div className="small muted">Erkannt ({meta?.recognizer}, Sicherheit {Math.round((meta?.confidence ?? 0) * 100)} %, {meta?.seconds} s) – bitte prüfen und korrigieren:</div>
        <textarea rows={2} data-testid="speech-text" value={text} onChange={(e) => setText(e.target.value)} />
        <button className="mini primary" data-testid="speech-accept" disabled={!text.trim()} onClick={() => { props.onAccept(text.trim()); setPhase("idle"); setText(""); }}>Übernehmen</button>{" "}
        <button className="mini" data-testid="speech-discard" onClick={() => { setPhase("idle"); setText(""); }}>Verwerfen</button>
      </div>}
      <Errors errors={errors} />
    </div>
  );
}
