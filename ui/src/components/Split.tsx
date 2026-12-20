// D-09 / E-10: Teil an einer Ebene teilen, Passstiftbohrungen am echten Querschnitt, Kontrolle beider Hälften.
import { useState } from "react";
import { api, ApiFailure, type ApiError } from "../api";
import { Dialog, NumField, Row } from "./Fields";
import { Errors } from "./Project";
import { fmt } from "../util";

export function SplitDialog(props: { model: any; selectedPart?: string; commit: (cmds: any[], summary: string) => Promise<boolean>; onClose: () => void }) {
  const parts = props.model.parts.filter((p: any) => p.role !== "reference");
  const [part, setPart] = useState(props.selectedPart && parts.some((p: any) => p.id === props.selectedPart) ? props.selectedPart : parts[0]?.id);
  const [axis, setAxis] = useState("X");
  const [at, setAt] = useState<number | null>(null);
  const [pinD, setPinD] = useState(4);
  const [depth, setDepth] = useState(6);
  const [clr, setClr] = useState(0.15);
  const [pins, setPins] = useState(2);
  const [plan, setPlan] = useState<any>(null);
  const [warn, setWarn] = useState<string[]>([]);
  const [errors, setErrors] = useState<ApiError[]>([]);
  const [busy, setBusy] = useState(false);
  const reset = () => setPlan(null);
  const run = async () => {
    setBusy(true); setErrors([]);
    try {
      const env = await api.postEnv("/api/split/plan", { part, axis, at, pin_d: pinD, pin_depth: depth, clearance: clr, pins });
      setPlan(env.data); setWarn([...env.warnings, ...env.data.warnings]);
    } catch (e) { if (e instanceof ApiFailure) setErrors(e.errors); }
    finally { setBusy(false); }
  };
  const apply = async () => {
    if (await props.commit(plan.commands, `Teilung ${part} bei ${plan.axis} = ${fmt(plan.at, 2)} mm, ${plan.pins.length} Passstifte`)) props.onClose();
  };
  return (
    <Dialog title="Teil teilen (Druck)" onClose={props.onClose} testid="dlg-split"
      footer={<><button onClick={props.onClose}>Abbrechen</button><button data-testid="split-plan" disabled={busy} onClick={run}>{busy ? "plane…" : "Planen und prüfen"}</button>
        <button className="primary" data-testid="split-apply" disabled={!plan} onClick={apply}>Teilen</button></>}>
      <p className="small muted">Das Teil wird in zwei Teile geteilt (Hälfte B als neues Teil, gleiche Montagelage). Passstiftbohrungen werden nur dort gesetzt,
        wo in beiden Hälften genug Material ist. Beide Hälften werden vor der Übernahme gebaut und gegen den Bauraum geprüft.</p>
      <Row label="Teil"><select data-testid="split-part" value={part} onChange={(e) => { setPart(e.target.value); reset(); }}>{parts.map((p: any) => <option key={p.id} value={p.id}>{p.label}</option>)}</select></Row>
      <Row label="Schnitt senkrecht zu"><select data-testid="split-axis" value={axis} onChange={(e) => { setAxis(e.target.value); reset(); }}>{["X", "Y", "Z"].map((a) => <option key={a}>{a}</option>)}</select></Row>
      <Row label="Lage" hint="leer = Mitte des Teils"><NumField value={at} onCommit={(v) => { setAt(v); reset(); }} unit="mm" testid="split-at" /></Row>
      <Row label="Passstifte"><NumField value={pins} onCommit={(v) => { setPins(v ?? 0); reset(); }} min={0} max={4} unit="" width={50} testid="split-pins" /> × Ø <NumField value={pinD} onCommit={(v) => { setPinD(v ?? 4); reset(); }} min={0.5} unit="mm" width={60} testid="split-pin-d" /></Row>
      <Row label="Bohrtiefe / Spiel"><NumField value={depth} onCommit={(v) => { setDepth(v ?? 6); reset(); }} min={0.5} unit="mm" width={60} /> <NumField value={clr} onCommit={(v) => { setClr(v ?? 0); reset(); }} min={0} unit="mm" width={60} testid="split-clr" /></Row>
      <Errors errors={errors} />
      {plan && <div className="small" data-testid="split-result">
        <table><thead><tr><th>Teil</th><th>Größe</th><th>Volumen</th><th>Bauraum</th></tr></thead><tbody>
          {plan.halves.map((h: any) => <tr key={h.id}><td>{h.id}</td><td>{h.size.map((x: number) => fmt(x, 1)).join(" × ")} mm</td><td>{fmt(h.volume_mm3 / 1000, 1)} cm³</td>
            <td>{h.fits_some_orientation == null ? <span className="muted">ungeprüft</span> : h.fits_some_orientation ? "passt (in einer Achslage)" : <span className="bad">zu groß</span>}</td></tr>)}</tbody></table>
        <div data-testid="split-pins-result">Schnitt {plan.axis} = {fmt(plan.at, 2)} mm · Passstifte: {plan.pins.length ? plan.pins.map((p: number[]) => `(${p.map((x) => fmt(x, 1)).join(", ")})`).join(", ") : "keine"}</div>
        {plan.pins.length > 0 && <div className="muted">{plan.pin_note}</div>}
        {warn.map((w, i) => <div key={i} className="warnbox">{w}</div>)}
      </div>}
    </Dialog>
  );
}
