// Dialoge für Wandung, Muster, Spiegeln, Sweep und Loft. Erzeugen nur normale Modellbefehle.
import { useState } from "react";
import { Dialog, NumField, Row, Vec3Field } from "./Fields";
import { newId, OP_LABEL } from "../util";
import { SketchEditor } from "./Sketch";
import type { Pick } from "../viewer/core";

type Commit = (cmds: any[], summary: string) => Promise<boolean>;
const DIRS = ["+X", "-X", "+Y", "-Y", "+Z", "-Z"];
const TOOL_OPS = (op: string) => op.startsWith("add_") || op.startsWith("cut_") || op === "hole";

function featureIds(model: any, part: string): string[] {
  return model.parts.find((p: any) => p.id === part)?.features.map((f: any) => f.id) ?? [];
}
function PartSelect(props: { model: any; part: string; setPart: (p: string) => void }) {
  return <Row label="Teil"><select data-testid="feat-part" value={props.part} onChange={(e) => props.setPart(e.target.value)}>
    {props.model.parts.map((p: any) => <option key={p.id} value={p.id}>{p.label} ({p.id})</option>)}</select></Row>;
}
function faceSelFromPick(pk?: Pick | null): any | null {
  if (!pk || pk.kind !== "face") return null;
  const n = pk.localNormal;
  const ax = n.map(Math.abs).indexOf(Math.max(...n.map(Math.abs)));
  return { normal: (n[ax] > 0 ? "+" : "-") + "XYZ"[ax], at: Math.round(pk.localPoint[ax] * 1e6) / 1e6 };
}

// ------------------------------------------------------------------ Wandung
export function ShellDialog(props: { model: any; pick?: Pick | null; selectedPart?: string; commit: Commit; onClose: () => void }) {
  const [part, setPart] = useState(props.pick?.part ?? props.selectedPart ?? props.model.parts[0]?.id);
  const [t, setT] = useState(2);
  const [side, setSide] = useState<"inside" | "outside">("inside");
  const picked = faceSelFromPick(props.pick);
  const [open, setOpen] = useState<string[]>(picked ? [] : ["+Z"]);
  const ok = async () => {
    const faces: any[] = open.map((n) => ({ normal: n, at: n[0] === "+" ? "max" : "min" }));
    if (picked && usePicked) faces.push(picked);
    const feature = { id: newId("wandung", featureIds(props.model, part)), op: "shell", thickness: t, side, open: faces };
    if (await props.commit([{ op: "add_feature", part, feature }], `Wandung ${t} mm`)) props.onClose();
  };
  const [usePicked, setUsePicked] = useState(!!picked);
  return (
    <Dialog title="Wandung (aushöhlen)" onClose={props.onClose} testid="dlg-shell"
      footer={<><button onClick={props.onClose}>Abbrechen</button><button className="primary" data-testid="tool-ok" onClick={ok}>OK</button></>}>
      <PartSelect model={props.model} part={part} setPart={setPart} />
      <Row label="Wandstärke"><NumField value={t} onCommit={setT} min={0.01} unit="mm" testid="shell-t" autoFocus /></Row>
      <Row label="Richtung"><select data-testid="shell-side" value={side} onChange={(e) => setSide(e.target.value as any)}><option value="inside">nach innen (Außenmaß bleibt)</option><option value="outside">nach außen (Innenmaß bleibt)</option></select></Row>
      <Row label="Offene Seiten" hint="Äußerste ebene Fläche je Richtung; keine Auswahl = geschlossener Hohlkörper">
        <span className="chkgrid">{DIRS.map((d) => <label key={d}><input type="checkbox" data-testid={`shell-open-${d}`} checked={open.includes(d)} onChange={(e) => setOpen(e.target.checked ? [...open, d] : open.filter((x) => x !== d))} /> {d[0] === "+" ? "max" : "min"} {d}</label>)}</span>
      </Row>
      {picked && <Row label="Gewählte Fläche"><label><input type="checkbox" checked={usePicked} onChange={(e) => setUsePicked(e.target.checked)} /> öffnen ({picked.normal} bei {picked.at} mm)</label></Row>}
    </Dialog>
  );
}

// ------------------------------------------------------------------ Muster
export function PatternDialog(props: { model: any; selectedPart?: string; selectedFeature?: string; commit: Commit; onClose: () => void }) {
  const [part, setPart] = useState(props.selectedPart ?? props.model.parts[0]?.id);
  const feats = (props.model.parts.find((p: any) => p.id === part)?.features ?? []).filter((f: any) => TOOL_OPS(f.op) && !f.suppressed);
  const [sel, setSel] = useState<string[]>(props.selectedFeature && feats.some((f: any) => f.id === props.selectedFeature) ? [props.selectedFeature] : feats.slice(-1).map((f: any) => f.id));
  const [kind, setKind] = useState<"linear" | "circular">("linear");
  const [count, setCount] = useState(3);
  const [dir, setDir] = useState("+X");
  const [spacing, setSpacing] = useState(10);
  const [two, setTwo] = useState(false);
  const [dir2, setDir2] = useState("+Y");
  const [count2, setCount2] = useState(2);
  const [spacing2, setSpacing2] = useState(10);
  const [axis, setAxis] = useState("Z");
  const [center, setCenter] = useState([0, 0, 0]);
  const [angle, setAngle] = useState(360);
  const ok = async () => {
    const f: any = { id: newId("muster", featureIds(props.model, part)), op: "pattern", features: sel, kind, count };
    if (kind === "linear") { f.direction = dir; f.spacing = spacing; if (two) { f.direction2 = dir2; f.count2 = count2; f.spacing2 = spacing2; } }
    else { f.axis = axis; f.center = center; f.angle = angle; }
    if (await props.commit([{ op: "add_feature", part, feature: f }], `Muster ${kind === "linear" ? "linear" : "kreisförmig"} ×${count}`)) props.onClose();
  };
  return (
    <Dialog title="Muster" onClose={props.onClose} testid="dlg-pattern"
      footer={<><button onClick={props.onClose}>Abbrechen</button><button className="primary" data-testid="tool-ok" disabled={!sel.length} onClick={ok}>OK</button></>}>
      <PartSelect model={props.model} part={part} setPart={(p) => { setPart(p); setSel([]); }} />
      <Row label="Schritte" hint="Vereinigen, Abziehen und Bohrungen lassen sich wiederholen">
        <span className="chkgrid">{feats.length ? feats.map((f: any) => <label key={f.id}><input type="checkbox" data-testid={`pattern-src-${f.id}`} checked={sel.includes(f.id)} onChange={(e) => setSel(e.target.checked ? [...sel, f.id] : sel.filter((x) => x !== f.id))} /> {OP_LABEL[f.op] ?? f.op} {f.label ?? f.id}</label>) : <span className="muted">Keine wiederholbaren Schritte (Vereinigen, Abziehen, Bohrung)</span>}</span>
      </Row>
      <Row label="Art"><select data-testid="pattern-kind" value={kind} onChange={(e) => setKind(e.target.value as any)}><option value="linear">Linear</option><option value="circular">Kreisförmig</option></select></Row>
      <Row label="Anzahl (inkl. Original)"><NumField value={count} onCommit={(v) => setCount(Math.round(v))} min={2} max={200} testid="pattern-count" /></Row>
      {kind === "linear" ? <>
        <Row label="Richtung"><select data-testid="pattern-dir" value={dir} onChange={(e) => setDir(e.target.value)}>{DIRS.map((d) => <option key={d}>{d}</option>)}</select></Row>
        <Row label="Abstand"><NumField value={spacing} onCommit={setSpacing} min={0.001} unit="mm" testid="pattern-spacing" /></Row>
        <Row label="Zweite Richtung"><label><input type="checkbox" checked={two} onChange={(e) => setTwo(e.target.checked)} data-testid="pattern-two" /> verwenden</label></Row>
        {two && <>
          <Row label="Richtung 2"><select value={dir2} onChange={(e) => setDir2(e.target.value)}>{DIRS.filter((d) => d[1] !== dir[1]).map((d) => <option key={d}>{d}</option>)}</select></Row>
          <Row label="Anzahl 2"><NumField value={count2} onCommit={(v) => setCount2(Math.round(v))} min={1} max={200} /></Row>
          <Row label="Abstand 2"><NumField value={spacing2} onCommit={setSpacing2} min={0.001} unit="mm" /></Row>
        </>}
      </> : <>
        <Row label="Achse"><select data-testid="pattern-axis" value={axis} onChange={(e) => setAxis(e.target.value)}><option>X</option><option>Y</option><option>Z</option></select></Row>
        <Row label="Drehpunkt (lokal)"><Vec3Field value={center} onChange={setCenter} /></Row>
        <Row label="Winkel" hint="360° = gleichmäßig verteilt; sonst liegt das letzte Exemplar auf diesem Winkel"><NumField value={angle} onCommit={setAngle} min={0.001} max={360} unit="°" /></Row>
      </>}
    </Dialog>
  );
}

// ------------------------------------------------------------------ Spiegeln
export function MirrorDialog(props: { model: any; selectedPart?: string; commit: Commit; onClose: () => void }) {
  const [part, setPart] = useState(props.selectedPart ?? props.model.parts[0]?.id);
  const feats = (props.model.parts.find((p: any) => p.id === part)?.features ?? []).filter((f: any) => TOOL_OPS(f.op) && !f.suppressed);
  const [whole, setWhole] = useState(true);
  const [sel, setSel] = useState<string[]>([]);
  const [base, setBase] = useState("YZ");
  const [offset, setOffset] = useState(0);
  const ok = async () => {
    const f: any = { id: newId("spiegeln", featureIds(props.model, part)), op: "mirror", plane: { base, offset } };
    if (!whole) f.features = sel;
    if (await props.commit([{ op: "add_feature", part, feature: f }], `Spiegeln an ${base}`)) props.onClose();
  };
  return (
    <Dialog title="Spiegeln" onClose={props.onClose} testid="dlg-mirror"
      footer={<><button onClick={props.onClose}>Abbrechen</button><button className="primary" data-testid="tool-ok" disabled={!whole && !sel.length} onClick={ok}>OK</button></>}>
      <PartSelect model={props.model} part={part} setPart={setPart} />
      <Row label="Ebene"><select data-testid="mirror-base" value={base} onChange={(e) => setBase(e.target.value)}><option value="YZ">YZ (X = Versatz)</option><option value="XZ">XZ (Y = Versatz)</option><option value="XY">XY (Z = Versatz)</option></select></Row>
      <Row label="Versatz"><NumField value={offset} onCommit={setOffset} unit="mm" testid="mirror-offset" /></Row>
      <Row label="Was"><select data-testid="mirror-what" value={whole ? "body" : "feat"} onChange={(e) => setWhole(e.target.value === "body")}><option value="body">ganzer Körper (vereinigt)</option><option value="feat">ausgewählte Schritte</option></select></Row>
      {!whole && <Row label="Schritte"><span className="chkgrid">{feats.map((f: any) => <label key={f.id}><input type="checkbox" checked={sel.includes(f.id)} onChange={(e) => setSel(e.target.checked ? [...sel, f.id] : sel.filter((x) => x !== f.id))} /> {OP_LABEL[f.op] ?? f.op} {f.label ?? f.id}</label>)}</span></Row>}
      <p className="muted small">Berührt der gespiegelte Körper das Original nicht, entstehen zwei Körper. Das wird als Fehler gemeldet, denn je Teil ist genau ein Körper erlaubt.</p>
    </Dialog>
  );
}

// ------------------------------------------------------------------ Sweep und Loft
export function SweepLoftDialog(props: { kind: "sweep" | "loft"; model: any; build: any; selectedPart?: string; commit: Commit; onClose: () => void }) {
  const parts = props.model.parts;
  const [mode, setMode] = useState<"new" | "add" | "cut">(props.selectedPart ? "add" : "new");
  const [part, setPart] = useState(props.selectedPart ?? parts[0]?.id ?? "");
  const [sketches, setSketches] = useState<any[]>([]); // sweep: [Profil, Pfad]; loft: Querschnitte
  const [editing, setEditing] = useState<number | null>(null);
  const [ruled, setRuled] = useState(false);
  const [label, setLabel] = useState(props.kind === "sweep" ? "Sweep" : "Loft");
  const slots = props.kind === "sweep" ? ["Profil (geschlossen)", "Pfad (Linien/Bögen)"] : [...sketches.map((_, i) => `Querschnitt ${i + 1}`), "Querschnitt hinzufügen"];
  const ready = props.kind === "sweep" ? !!(sketches[0] && sketches[1]) : sketches.filter(Boolean).length >= 2;
  const ok = async () => {
    const prefix = mode === "new" ? "" : mode === "add" ? "add_" : "cut_";
    const body: any = props.kind === "sweep" ? { sketch: sketches[0], path: sketches[1] } : { sections: sketches.filter(Boolean), ruled };
    if (mode === "new") {
      const pid = newId(props.kind, parts.map((p: any) => p.id));
      if (await props.commit([{ op: "add_part", part: { id: pid, label, features: [{ id: "body", op: props.kind, ...body }] } }], `${label} als neues Teil`)) props.onClose();
    } else {
      const f = { id: newId(props.kind, featureIds(props.model, part)), op: prefix + props.kind, ...body };
      if (await props.commit([{ op: "add_feature", part, feature: f }], `${label} ${mode === "add" ? "vereinigt" : "abgezogen"}`)) props.onClose();
    }
  };
  if (editing != null) {
    return <SketchEditor model={props.model} build={props.build} commit={props.commit} selectedPart={mode === "new" ? undefined : part}
      sketchOnly={{ purpose: props.kind === "sweep" && editing === 1 ? "path" : "profile", initial: sketches[editing] ?? null,
        title: slots[editing] ?? `Querschnitt ${editing + 1}`,
        onDone: (sk) => { const n = [...sketches]; n[editing] = sk; setSketches(n); setEditing(null); } }}
      onClose={() => setEditing(null)} />;
  }
  return (
    <Dialog title={props.kind === "sweep" ? "Sweep (Profil entlang Pfad)" : "Loft (Übergang durch Querschnitte)"} onClose={props.onClose} testid={`dlg-${props.kind}`}
      footer={<><button onClick={props.onClose}>Abbrechen</button><button className="primary" data-testid="tool-ok" disabled={!ready} onClick={ok}>OK</button></>}>
      <Row label="Ergebnis"><select data-testid="sl-mode" value={mode} onChange={(e) => setMode(e.target.value as any)}><option value="new">Neues Teil</option><option value="add" disabled={!parts.length}>Vereinigen mit Teil</option><option value="cut" disabled={!parts.length}>Abziehen von Teil</option></select></Row>
      {mode !== "new" ? <Row label="Teil"><select value={part} onChange={(e) => setPart(e.target.value)}>{parts.map((p: any) => <option key={p.id} value={p.id}>{p.label}</option>)}</select></Row>
        : <Row label="Bezeichnung"><input value={label} onChange={(e) => setLabel(e.target.value)} /></Row>}
      {slots.map((s, i) => (
        <Row key={i} label={s}>
          <span>{sketches[i] ? <span className="chip">{sketches[i].plane?.face ? `Fläche ${sketches[i].plane.face.normal}` : `${sketches[i].plane?.base ?? "XY"} ${sketches[i].plane?.offset ?? 0} mm`} · {sketches[i].entities.length} Elemente</span> : <span className="muted">leer</span>}{" "}
            <button data-testid={`sl-edit-${i}`} onClick={() => setEditing(i)}>{sketches[i] ? "Bearbeiten" : "Skizzieren"}</button>
            {props.kind === "loft" && sketches[i] && <button className="mini" onClick={() => setSketches(sketches.filter((_, k) => k !== i))} aria-label="Querschnitt entfernen">✕</button>}</span>
        </Row>
      ))}
      {props.kind === "loft" && <Row label="Übergang"><label><input type="checkbox" checked={ruled} onChange={(e) => setRuled(e.target.checked)} data-testid="sl-ruled" /> gerade Flächen (regelflächig)</label></Row>}
      <p className="muted small">{props.kind === "sweep" ? "Das Profil sollte am Pfadanfang liegen und senkrecht zum Pfad stehen (z. B. Profil auf YZ, Pfad auf XY ab dem Ursprung)." : "Querschnitte auf verschiedenen Ebenen, je eine geschlossene Kontur ohne Loch, in Reihenfolge."}</p>
    </Dialog>
  );
}
