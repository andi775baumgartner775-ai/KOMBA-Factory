import { useEffect, useRef, useState } from "react";
import { api } from "../api";
import type { ViewerCore } from "../viewer/core";
import { Dialog, Row } from "./Fields";

/** A-23: 3D-Maus (SpaceMouse). Einstellungen sind Benutzereinstellungen (lokal im Programm), nicht Teil des Projekts. */
export type SmSettings = { enabled: boolean; sensitivity: number; deadzone: number; invert: boolean[]; rotation: boolean; translation: boolean };
const KEY = "kf.spacemouse";
export const SM_DEFAULT: SmSettings = { enabled: true, sensitivity: 1, deadzone: 15, invert: [false, false, false, false, false, false], rotation: true, translation: true };
const AXES = ["Verschieben X (rechts)", "Vor/Zurück (Zoom)", "Heben/Senken", "Kippen vor/zurück", "Kippen seitlich", "Drehen"];

export function loadSm(): SmSettings {
  try { return { ...SM_DEFAULT, ...JSON.parse(localStorage.getItem(KEY) ?? "{}") }; } catch { return SM_DEFAULT; }
}

/** Totzone, Normierung, Invertierung, Empfindlichkeit – rein, damit sie prüfbar bleibt. */
export function smApply(axes: number[], s: SmSettings, max = 350): { t: number[]; r: number[] } {
  const v = axes.map((a, i) => {
    const m = Math.abs(a) <= s.deadzone ? 0 : (Math.sign(a) * (Math.abs(a) - s.deadzone)) / Math.max(1, max - s.deadzone);
    return Math.max(-1, Math.min(1, m)) * (s.invert[i] ? -1 : 1) * s.sensitivity;
  });
  return { t: s.translation ? v.slice(0, 3) : [0, 0, 0], r: s.rotation ? v.slice(3, 6) : [0, 0, 0] };
}

export function useSpaceMouse(viewer: () => ViewerCore | null, settings: SmSettings) {
  const [st, setSt] = useState<any>(null);
  const ref = useRef({ settings, viewer });
  ref.current = { settings, viewer };
  useEffect(() => {
    let stop = false, inflight = false, last = performance.now(), slow = 0;
    let state: any = null;
    const tick = async () => {
      if (stop) return;
      const now = performance.now();
      const dt = Math.min(0.1, (now - last) / 1000);
      last = now;
      const focused = document.hasFocus() && !document.hidden;
      // Fokus: nur das aktive Fenster reagiert; ohne Gerät selten nachsehen (Wiederverbinden)
      const fast = focused && ref.current.settings.enabled && state?.connected;
      if (!inflight && (fast || now - slow > 1500)) {
        inflight = true; slow = now;
        try { state = await api.get<any>("/api/spacemouse"); setSt(state); } catch { state = null; } finally { inflight = false; }
      }
      const vw = ref.current.viewer();
      if (fast && state && vw) {
        const { t, r } = smApply(state.axes, ref.current.settings, state.axis_max);
        if (t.some((x) => x !== 0) || r.some((x) => x !== 0)) vw.navigate6(t, r, dt);
      }
      window.setTimeout(tick, fast ? 16 : 250);
    };
    tick();
    return () => { stop = true; };
  }, []);
  return st;
}

export function SpaceMouseDialog(props: { state: any; settings: SmSettings; onChange: (s: SmSettings) => void; onClose: () => void }) {
  const s = props.settings;
  const set = (p: Partial<SmSettings>) => { const n = { ...s, ...p }; localStorage.setItem(KEY, JSON.stringify(n)); props.onChange(n); };
  const st = props.state;
  return (
    <Dialog title="3D-Maus" onClose={props.onClose} testid="dlg-spacemouse"
      footer={<><button onClick={() => set(SM_DEFAULT)} data-testid="sm-reset">Standard</button><button className="primary" onClick={props.onClose}>Schließen</button></>}>
      <p data-testid="sm-status">{!st ? "Dienst wird gefragt…" : st.connected ? <>Verbunden: <b>{st.device?.name}</b> (VID {st.device?.vid}, PID {st.device?.pid}){st.reconnects ? ` · ${st.reconnects}× neu verbunden` : ""}
          {st.battery != null && <> · <span data-testid="sm-battery" className={st.battery < 15 ? "sm-low" : undefined}>Akku {st.battery} %{st.battery < 15 ? " – bitte laden, Werte werden unzuverlässig" : ""}</span></>}
          {st.clipped ? <> · <span data-testid="sm-clipped">{st.clipped} Ausreißer begrenzt</span></> : null}</>
        : !st.supported ? "3D-Maus wird auf diesem System nicht unterstützt (nur Windows) oder ist abgeschaltet."
        : <>Kein Gerät erkannt – wird alle 2 s neu gesucht. {st.error ?? ""}</>}</p>
      <Row label="Aktiv"><input type="checkbox" checked={s.enabled} onChange={(e) => set({ enabled: e.target.checked })} data-testid="sm-enabled" /></Row>
      <Row label="Empfindlichkeit" hint="0,1 … 5"><input type="range" min={0.1} max={5} step={0.1} value={s.sensitivity} onChange={(e) => set({ sensitivity: Number(e.target.value) })} data-testid="sm-sens" /> {s.sensitivity.toFixed(1).replace(".", ",")}</Row>
      <Row label="Totzone" hint="Ausschläge darunter werden ignoriert (Geräteeinheiten, max. 350)"><input type="range" min={0} max={120} step={1} value={s.deadzone} onChange={(e) => set({ deadzone: Number(e.target.value) })} data-testid="sm-dead" /> {s.deadzone}</Row>
      <Row label="Achsen"><span><label><input type="checkbox" checked={s.translation} onChange={(e) => set({ translation: e.target.checked })} data-testid="sm-trans" /> Verschieben</label>{" "}
        <label><input type="checkbox" checked={s.rotation} onChange={(e) => set({ rotation: e.target.checked })} data-testid="sm-rot" /> Drehen</label></span></Row>
      <table className="small" data-testid="sm-axes"><tbody>{AXES.map((a, i) => <tr key={a}><td>{a}</td>
        <td><label><input type="checkbox" checked={s.invert[i]} data-testid={`sm-inv-${i}`} onChange={(e) => { const inv = [...s.invert]; inv[i] = e.target.checked; set({ invert: inv }); }} /> umkehren</label></td>
        <td style={{ width: 120 }}><div className="sm-bar"><div style={{ left: `${50 + Math.max(-50, Math.min(50, ((st?.axes?.[i] ?? 0) / 350) * 50))}%` }} /></div></td>
        <td data-testid={`sm-val-${i}`}>{st?.axes?.[i] ?? 0}</td></tr>)}</tbody></table>
      <p className="muted small">Wirkt nur, solange dieses Fenster den Fokus hat. Tasten: {st?.buttons?.length ? st.buttons.map((b: number) => b + 1).join(", ") : "–"}. Gelesen wird direkt über die HID-Schnittstelle (nur lesend); der 3Dconnexion-Treiber bleibt unverändert.</p>
    </Dialog>
  );
}
