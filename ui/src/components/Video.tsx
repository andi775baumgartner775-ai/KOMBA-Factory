// Funktionsvideo (MakerWorld): die vorhandene Bewegungswiedergabe aufnehmen, mit leichtem Drehen der Ansicht.
// Rein lokal: MediaRecorder des Browsers auf die 3D-Ansicht; das Video landet neben dem Export der Revision.
import { useState } from "react";
import type { ViewerCore } from "../viewer/core";

const TYPEN = ["video/mp4;codecs=avc1.640028", "video/mp4;codecs=avc1", "video/mp4", "video/webm;codecs=vp9", "video/webm"];

function lerp(a: number[][], b: number[][], t: number) { return a.map((row, i) => row.map((v, j) => v + (b[i][j] - v) * t)); }
function mischen(a: Record<string, number[][]>, b: Record<string, number[][]>, t: number) {
  const o: Record<string, number[][]> = {};
  for (const k of Object.keys(a)) o[k] = b[k] ? lerp(a[k], b[k], t) : a[k];
  return o;
}

export async function aufnehmen(viewer: ViewerCore, frames: any[], ids: string[], opt: { sekunden: number; zyklen: number; drehGrad: number; breite: number; hoehe: number }, fortschritt: (x: number) => void): Promise<Blob> {
  const hin = frames.filter((f) => f.phase !== "zurück");
  const weg = hin.length > 1 ? hin : frames;
  const typ = TYPEN.find((t) => (window as any).MediaRecorder?.isTypeSupported?.(t));
  if (!typ) throw new Error("Dieser Browser kann die Ansicht nicht aufnehmen (MediaRecorder fehlt)");
  viewer.setMarker(null);
  const cam = viewer.cameraState();
  const canvas = viewer.beginRecording(opt.breite, opt.hoehe);
  // Bildausschnitt: der Mechanismus über den ganzen Weg (alle Lagen), leicht schräg von vorn oben
  viewer.setView("iso");
  let box: any = null;
  for (let k = 0; k < weg.length; k += Math.max(1, Math.floor(weg.length / 12))) {
    viewer.setOverride(weg[k].matrices);
    const b = viewer.partBounds(ids);
    if (!b.isEmpty()) box = box ? box.union(b) : b.clone();
  }
  viewer.setOverride(weg[weg.length - 1].matrices);
  const b = viewer.partBounds(ids);
  if (!b.isEmpty()) box = box ? box.union(b) : b.clone();
  if (box) viewer.fitBox(box, 1.1);
  viewer.setOverride(weg[0].matrices);
  await new Promise((r) => requestAnimationFrame(() => requestAnimationFrame(r)));
  const stream = (canvas as any).captureStream(30) as MediaStream;
  const rec = new MediaRecorder(stream, { mimeType: typ, videoBitsPerSecond: 12_000_000 });
  const teile: Blob[] = [];
  rec.ondataavailable = (e) => { if (e.data.size) teile.push(e.data); };
  const fertig = new Promise<void>((r) => { rec.onstop = () => r(); });
  const dauer = opt.sekunden * 1000;
  const drehen = (opt.drehGrad * Math.PI) / 180;
  viewer.spin(-drehen / 2);
  let gedreht = 0;
  try {
    rec.start(250);
    const t0 = performance.now();
    await new Promise<void>((resolve) => {
      const tick = () => {
        const t = Math.min(1, (performance.now() - t0) / dauer);
        // Weg hin und zurück mit sanftem Anfahren/Abbremsen, mehrfach
        const ph = (1 - Math.cos(2 * Math.PI * opt.zyklen * t)) / 2;
        const x = ph * (weg.length - 1);
        const i = Math.min(weg.length - 2, Math.floor(x));
        viewer.setOverride(weg.length > 1 ? mischen(weg[i].matrices, weg[i + 1].matrices, x - i) : weg[0].matrices);
        const soll = drehen * (0.5 - 0.5 * Math.cos(Math.PI * t));
        viewer.spin(soll - gedreht);
        gedreht = soll;
        fortschritt(t);
        if (t < 1) requestAnimationFrame(tick); else resolve();
      };
      requestAnimationFrame(tick);
    });
    await new Promise((r) => setTimeout(r, 300));
    rec.stop();
    await fertig;
  } finally {
    stream.getTracks().forEach((t) => t.stop());
    viewer.endRecording();
    viewer.setCameraState(cam);
  }
  return new Blob(teile, { type: typ.split(";")[0] });
}

export function VideoButton(props: { viewer: ViewerCore | null; frames: any[]; ids: string[]; onDone: (msg: string) => void; onError: (msg: string) => void }) {
  const [p, setP] = useState<number | null>(null);
  const [sek, setSek] = useState(10);
  const start = async () => {
    if (!props.viewer) return;
    setP(0);
    try {
      const blob = await aufnehmen(props.viewer, props.frames, props.ids, { sekunden: sek, zyklen: Math.max(1, Math.round(sek / 5)), drehGrad: 40, breite: 1920, hoehe: 1080 }, setP);
      const r = await fetch("/api/makerworld/video", { method: "POST", headers: { "X-CAD-UI": "1", "Content-Type": "application/octet-stream" }, credentials: "same-origin", body: blob }).then((x) => x.json());
      if (!r.ok) throw new Error(r.errors?.[0]?.message ?? "Speichern fehlgeschlagen");
      props.onDone(`Video gespeichert: exports/${r.data.dir}/${r.data.file} (${(r.data.bytes / 1e6).toFixed(1)} MB)`);
    } catch (e) { props.onError(String((e as Error).message ?? e)); } finally { setP(null); }
  };
  return (
    <span className="video-rec">
      <button data-testid="motion-video" onClick={start} disabled={p !== null || !props.frames.length} title="Funktionsvideo für MakerWorld: Mechanismus wird betätigt, die Ansicht dreht sich leicht">
        {p === null ? "● Video aufnehmen" : `Aufnahme ${Math.round(p * 100)} %`}</button>
      <select aria-label="Videolänge" value={sek} onChange={(e) => setSek(Number(e.target.value))} disabled={p !== null}>
        {[6, 10, 15, 20].map((s) => <option key={s} value={s}>{s} s</option>)}</select>
    </span>
  );
}
