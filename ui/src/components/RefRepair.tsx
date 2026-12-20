// A-15: verlorener Kanten-/Flächenbezug. Kandidaten am Körper vor dem Schritt, bewusste Neuzuordnung durch den Menschen.
import { useEffect, useState } from "react";
import { api, ApiFailure, type ApiError } from "../api";
import { Dialog } from "./Fields";
import { Errors } from "./Project";

export type Pending = { cmds: any[]; summary: string; part: string; feature: string };

export function RefRepairDialog(props: { pending: Pending; commit: (cmds: any[], summary: string) => Promise<boolean>; onMark: (p: number[] | null) => void; onClose: () => void }) {
  const { pending } = props;
  const [data, setData] = useState<any>(null);
  const [pick, setPick] = useState<number[]>([]);
  const [errors, setErrors] = useState<ApiError[]>([]);
  useEffect(() => {
    api.post("/api/reference/candidates", { commands: pending.cmds, part: pending.part, feature: pending.feature })
      .then((d) => { setData(d); }, (e) => { if (e instanceof ApiFailure) setErrors(e.errors); });
    return () => props.onMark(null);
  }, []);
  const multi = data?.kind === "faces";
  const toggle = (i: number) => {
    const n = multi ? (pick.includes(i) ? pick.filter((x) => x !== i) : [...pick, i]) : [i];
    setPick(n);
    props.onMark(data.candidates[i].center);
  };
  const apply = async () => {
    const sel = pick.map((i) => data.candidates[i].selector);
    let set: any;
    if (data.kind === "edge") set = { edges: sel[0] };
    else if (data.kind === "faces") set = { open: sel };
    else {
      const m = await api.get("/api/state").then((s: any) => s.model);
      const f = m.parts.find((p: any) => p.id === pending.part).features.find((x: any) => x.id === pending.feature);
      set = { sketch: { ...f.sketch, plane: { ...f.sketch.plane, face: sel[0] } } };
    }
    const ok = await props.commit([...pending.cmds, { op: "update_feature", part: pending.part, id: pending.feature, set }],
      `${pending.summary} · Bezug ${pending.feature} neu zugeordnet`);
    if (ok) props.onClose();
  };
  return (
    <Dialog title={`Bezug neu zuordnen: ${pending.feature}`} onClose={props.onClose} testid="dlg-refrepair"
      footer={<><button onClick={props.onClose}>Abbrechen</button><button className="primary" data-testid="ref-apply" disabled={!pick.length} onClick={apply}>Zuordnen und Änderung übernehmen</button></>}>
      <p className="small">Die Änderung „{pending.summary}“ lässt den Bezug von <b>{pending.feature}</b> ins Leere laufen. Es wird nichts automatisch ersetzt:
        wählen Sie {multi ? "die Flächen" : data?.kind === "edge" ? "die Kante" : "die Fläche"} am geänderten Körper. Die Auswahl wird im Modell markiert.</p>
      {data && <p className="small muted" data-testid="ref-current">Bisher: {(Array.isArray(data.current) ? data.current : [data.current]).map(selText).join("; ") || "keine"}</p>}
      <div className="ref-list" data-testid="ref-list">
        {(data?.candidates ?? []).map((c: any, i: number) => (
          <label key={i} className={"ref-row" + (pick.includes(i) ? " sel" : "") + (c.same_type === false ? " other" : "")} data-testid={`ref-cand-${i}`}>
            <input type={multi ? "checkbox" : "radio"} name="refcand" checked={pick.includes(i)} onChange={() => toggle(i)} /> {c.label}
          </label>))}
      </div>
      <Errors errors={errors} />
    </Dialog>
  );
}

function at(v: any, k: string) { return `${k.toUpperCase()}=${v === "min" ? "Minimum" : v === "max" ? "Maximum" : typeof v === "number" ? v.toLocaleString("de-DE") : JSON.stringify(v)}`; }
export function selText(s: any): string {
  if (!s) return "";
  if (s.normal) return `Fläche Normale ${s.normal}, ${at(s.at, s.normal[1].toLowerCase())}`;
  const pos = Object.entries(s.at ?? {}).map(([k, v]) => at(v, k)).join(", ");
  return s.type === "circle" ? `Kreiskante Achse ${s.parallel}${s.radius != null ? `, R${s.radius}` : ""}${pos ? `, ${pos}` : ""}` : `Kante parallel ${s.parallel}${pos ? `, ${pos}` : ""}${(s.count ?? 1) > 1 ? `, ${s.count} Kanten` : ""}`;
}
