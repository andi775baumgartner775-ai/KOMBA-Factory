// Werkzeugdialoge. Sie erzeugen ausschließlich die normalen Modellbefehle (kein zweiter Geometriepfad).
import { useState } from "react";
import { Dialog, NumField, Row, Vec3Field } from "./Fields";
import { newId, OP_LABEL } from "../util";
import type { Pick } from "../viewer/core";

export type Commit = (cmds: any[], summary: string) => Promise<boolean>;

function featureIds(model: any, part: string): string[] {
  return model.parts.find((p: any) => p.id === part)?.features.map((f: any) => f.id) ?? [];
}

type Mode = "new" | "add" | "cut";

function ModePicker(props: { mode: Mode; setMode: (m: Mode) => void; part?: string; parts: any[]; setPart: (p: string) => void }) {
  return (
    <>
      <Row label="Ergebnis">
        <select data-testid="tool-mode" value={props.mode} onChange={(e) => props.setMode(e.target.value as Mode)}>
          <option value="new">Neues Teil</option>
          <option value="add" disabled={!props.parts.length}>Vereinigen mit Teil</option>
          <option value="cut" disabled={!props.parts.length}>Abziehen von Teil</option>
        </select>
      </Row>
      {props.mode !== "new" && (
        <Row label="Teil">
          <select data-testid="tool-part" value={props.part} onChange={(e) => props.setPart(e.target.value)}>
            {props.parts.map((p: any) => <option key={p.id} value={p.id}>{p.label} ({p.id})</option>)}
          </select>
        </Row>
      )}
    </>
  );
}

function NewPartFields(props: { label: string; setLabel: (s: string) => void; id: string; setId: (s: string) => void }) {
  return (
    <>
      <Row label="Bezeichnung"><input data-testid="tool-label" value={props.label} onChange={(e) => props.setLabel(e.target.value)} /></Row>
      <Row label="Teil-ID" hint="Stabile ID, getrennt vom Anzeigenamen"><input data-testid="tool-id" value={props.id} onChange={(e) => props.setId(e.target.value)} /></Row>
    </>
  );
}

/** Quader oder Zylinder als Startkörper, Vereinigung oder Abzug. */
export function PrimitiveDialog(props: { kind: "box" | "cylinder"; model: any; selectedPart?: string; commit: Commit; onClose: () => void }) {
  const parts = props.model.parts;
  const [mode, setMode] = useState<Mode>(props.selectedPart ? "add" : "new");
  const [part, setPart] = useState(props.selectedPart ?? parts[0]?.id);
  const [size, setSize] = useState([20, 20, 10]);
  const [at, setAt] = useState([0, 0, 0]);
  const [d, setD] = useState(10);
  const [h, setH] = useState(10);
  const [axis, setAxis] = useState("Z");
  const [label, setLabel] = useState(props.kind === "box" ? "Quader" : "Zylinder");
  const [pid, setPid] = useState(newId(props.kind === "box" ? "quader" : "zylinder", parts.map((p: any) => p.id)));
  const ok = async () => {
    const op = (mode === "new" ? "" : mode === "add" ? "add_" : "cut_") + props.kind;
    const fid = mode === "new" ? "body" : newId(op, featureIds(props.model, part));
    const feature: any = props.kind === "box" ? { id: fid, op, size, at } : { id: fid, op, diameter: d, height: h, at, axis };
    const cmd = mode === "new" ? { op: "add_part", part: { id: pid, label, features: [feature] } } : { op: "add_feature", part, feature };
    if (await props.commit([cmd], `${OP_LABEL[op]} ${mode === "new" ? "als neues Teil" : "auf " + part}`)) props.onClose();
  };
  return (
    <Dialog title={props.kind === "box" ? "Quader" : "Zylinder"} onClose={props.onClose} testid="dlg-primitive"
      footer={<><button onClick={props.onClose}>Abbrechen</button><button className="primary" data-testid="tool-ok" onClick={ok}>OK</button></>}>
      <ModePicker mode={mode} setMode={setMode} part={part} parts={parts} setPart={setPart} />
      {mode === "new" && <NewPartFields label={label} setLabel={setLabel} id={pid} setId={setPid} />}
      {props.kind === "box" ? (
        <>
          <Row label="Größe (mm)"><Vec3Field value={size} onChange={setSize} testid="box-size" /></Row>
          <Row label="Ecke min (mm)" hint="Ursprung ist die Ecke mit minimalen Koordinaten"><Vec3Field value={at} onChange={setAt} testid="box-at" /></Row>
        </>
      ) : (
        <>
          <Row label="Durchmesser"><NumField value={d} onCommit={setD} min={0.001} unit="mm" testid="cyl-d" /></Row>
          <Row label="Höhe"><NumField value={h} onCommit={setH} min={0.001} unit="mm" testid="cyl-h" /></Row>
          <Row label="Achse"><select value={axis} onChange={(e) => setAxis(e.target.value)}><option>X</option><option>Y</option><option>Z</option></select></Row>
          <Row label="Mittelpunkt unten" hint="Mittelpunkt der unteren Kreisfläche, wächst entlang +Achse"><Vec3Field value={at} onChange={setAt} testid="cyl-at" /></Row>
        </>
      )}
    </Dialog>
  );
}

/** Extrusion eines Rechtecks oder Kreises auf einer Ebene. Erzeugt Quader- oder Zylinderoperationen. */
export function ExtrudeDialog(props: { model: any; pick?: Pick | null; selectedPart?: string; commit: Commit; onClose: () => void }) {
  const parts = props.model.parts;
  const pk = props.pick;
  // Vorbelegung aus gewählter Planfläche
  let plane0: "XY" | "XZ" | "YZ" = "XY", offset0 = 0, dir0 = 1, u0 = 0, v0 = 0;
  if (pk && pk.kind === "face") {
    const n = pk.localNormal.map((x) => Math.round(x * 1e6) / 1e6);
    const ax = n.map(Math.abs).indexOf(Math.max(...n.map(Math.abs)));
    plane0 = (["YZ", "XZ", "XY"] as const)[ax];
    offset0 = Math.round(pk.localPoint[ax] * 1000) / 1000;
    dir0 = n[ax] > 0 ? 1 : -1;
    const [ui, vi] = ax === 0 ? [1, 2] : ax === 1 ? [0, 2] : [0, 1];
    u0 = Math.round(pk.localPoint[ui] * 100) / 100; v0 = Math.round(pk.localPoint[vi] * 100) / 100;
  }
  const [mode, setMode] = useState<Mode>(pk ? "add" : props.selectedPart ? "add" : "new");
  const [part, setPart] = useState(pk?.part ?? props.selectedPart ?? parts[0]?.id);
  const [profile, setProfile] = useState<"rect" | "circle">("rect");
  const [plane, setPlane] = useState(plane0);
  const [center, setCenter] = useState([u0, v0]);
  const [w, setW] = useState(20);
  const [h, setH] = useState(10);
  const [d, setD] = useState(10);
  const [offset, setOffset] = useState(offset0);
  const [dir, setDir] = useState(dir0);
  const [depth, setDepth] = useState(5);
  const [label, setLabel] = useState("Extrusion");
  const [pid, setPid] = useState(newId("extrusion", parts.map((p: any) => p.id)));
  const ok = async () => {
    const start = dir > 0 ? offset : offset - depth;
    const [cu, cv] = center;
    let feature: any;
    const kind = profile === "rect" ? "box" : "cylinder";
    const op = (mode === "new" ? "" : mode === "add" ? "add_" : "cut_") + kind;
    const fid = mode === "new" ? "body" : newId("extrude", featureIds(props.model, part));
    if (profile === "rect") {
      const map = { XY: { size: [w, h, depth], at: [cu - w / 2, cv - h / 2, start] }, XZ: { size: [w, depth, h], at: [cu - w / 2, start, cv - h / 2] }, YZ: { size: [depth, w, h], at: [start, cu - w / 2, cv - h / 2] } }[plane];
      feature = { id: fid, op, ...map };
    } else {
      const map = { XY: { at: [cu, cv, start], axis: "Z" }, XZ: { at: [cu, start, cv], axis: "Y" }, YZ: { at: [start, cu, cv], axis: "X" } }[plane];
      feature = { id: fid, op, diameter: d, height: depth, ...map };
    }
    const cmd = mode === "new" ? { op: "add_part", part: { id: pid, label, features: [feature] } } : { op: "add_feature", part, feature };
    if (await props.commit([cmd], `Extrusion ${profile === "rect" ? "Rechteck" : "Kreis"} ${plane}`)) props.onClose();
  };
  const [ul, vl] = plane === "XY" ? ["X", "Y"] : plane === "XZ" ? ["X", "Z"] : ["Y", "Z"];
  return (
    <Dialog title="Extrusion" onClose={props.onClose} testid="dlg-extrude"
      footer={<><button onClick={props.onClose}>Abbrechen</button><button className="primary" data-testid="tool-ok" onClick={ok}>OK</button></>}>
      <ModePicker mode={mode} setMode={setMode} part={part} parts={parts} setPart={setPart} />
      {mode === "new" && <NewPartFields label={label} setLabel={setLabel} id={pid} setId={setPid} />}
      <Row label="Profil"><select data-testid="ex-profile" value={profile} onChange={(e) => setProfile(e.target.value as any)}><option value="rect">Rechteck</option><option value="circle">Kreis</option></select></Row>
      <Row label="Ebene"><select data-testid="ex-plane" value={plane} onChange={(e) => setPlane(e.target.value as any)}><option>XY</option><option>XZ</option><option>YZ</option></select></Row>
      <Row label={`Mittelpunkt ${ul}/${vl}`}>
        <NumField value={center[0]} onCommit={(n) => setCenter([n, center[1]])} width={64} testid="ex-cu" />
        <NumField value={center[1]} onCommit={(n) => setCenter([center[0], n])} width={64} testid="ex-cv" />
      </Row>
      {profile === "rect" ? (
        <Row label={`Breite ${ul} × ${vl}`}>
          <NumField value={w} onCommit={setW} min={0.001} width={64} testid="ex-w" /> × <NumField value={h} onCommit={setH} min={0.001} width={64} testid="ex-h" />
        </Row>
      ) : <Row label="Durchmesser"><NumField value={d} onCommit={setD} min={0.001} unit="mm" testid="ex-d" /></Row>}
      <Row label="Ebenen-Offset"><NumField value={offset} onCommit={setOffset} unit="mm" testid="ex-offset" /></Row>
      <Row label="Richtung"><select value={dir} onChange={(e) => setDir(Number(e.target.value))}><option value={1}>positiv</option><option value={-1}>negativ</option></select></Row>
      <Row label="Tiefe"><NumField value={depth} onCommit={setDepth} min={0.001} unit="mm" testid="ex-depth" /></Row>
    </Dialog>
  );
}

export function HoleDialog(props: { model: any; pick?: Pick | null; selectedPart?: string; commit: Commit; onClose: () => void }) {
  const pk = props.pick?.kind === "face" ? props.pick : null;
  let dir0 = "-Z", at0 = [10, 10, 0];
  if (pk) {
    const n = pk.localNormal;
    const ax = n.map(Math.abs).indexOf(Math.max(...n.map(Math.abs)));
    dir0 = (n[ax] > 0 ? "-" : "+") + "XYZ"[ax];
    at0 = pk.localPoint.map((x) => Math.round(x * 100) / 100);
  }
  const parts = props.model.parts;
  const [part, setPart] = useState(pk?.part ?? props.selectedPart ?? parts[0]?.id);
  const [d, setD] = useState(3);
  const [at, setAt] = useState(at0);
  const [dir, setDir] = useState(dir0);
  const [through, setThrough] = useState(true);
  const [depth, setDepth] = useState(5);
  const [sink, setSink] = useState<"none" | "counterbore" | "countersink">("none");
  const [sd, setSd] = useState(6);
  const [sdep, setSdep] = useState(3);
  const [sang, setSang] = useState(90);
  const [tear, setTear] = useState(false);
  const [tearUp, setTearUp] = useState("+Z");
  const ok = async () => {
    const feature: any = { id: newId("hole", featureIds(props.model, part)), op: "hole", diameter: d, at, direction: dir };
    if (tear && sink === "none") { feature.teardrop = true; feature.teardrop_up = tearUp; feature.print_variant = true; }
    if (through) feature.through = true; else feature.depth = depth;
    if (sink !== "none") { feature.sink = sink; feature.sink_diameter = sd; if (sink === "counterbore") feature.sink_depth = sdep; else feature.sink_angle = sang; }
    if (await props.commit([{ op: "add_feature", part, feature }], `Bohrung ${d} mm`)) props.onClose();
  };
  return (
    <Dialog title="Bohrung" onClose={props.onClose} testid="dlg-hole"
      footer={<><button onClick={props.onClose}>Abbrechen</button><button className="primary" data-testid="tool-ok" onClick={ok}>OK</button></>}>
      <Row label="Teil"><select value={part} onChange={(e) => setPart(e.target.value)}>{parts.map((p: any) => <option key={p.id} value={p.id}>{p.label}</option>)}</select></Row>
      <Row label="Durchmesser"><NumField value={d} onCommit={setD} min={0.001} unit="mm" testid="hole-d" /></Row>
      <Row label="Startpunkt (lokal)" hint="Bei durchgehender Bohrung zählen nur die Koordinaten quer zur Achse"><Vec3Field value={at} onChange={setAt} testid="hole-at" /></Row>
      <Row label="Richtung"><select value={dir} onChange={(e) => setDir(e.target.value)}>{["+X", "-X", "+Y", "-Y", "+Z", "-Z"].map((x) => <option key={x}>{x}</option>)}</select></Row>
      <Row label="Art"><label><input type="checkbox" data-testid="hole-through" checked={through} onChange={(e) => setThrough(e.target.checked)} /> durchgehend</label></Row>
      {!through && <Row label="Tiefe"><NumField value={depth} onCommit={setDepth} min={0.001} unit="mm" /></Row>}
      <Row label="Senkung"><select data-testid="hole-sink" value={sink} onChange={(e) => setSink(e.target.value as any)}><option value="none">keine</option><option value="counterbore">Senkbohrung (zylindrisch)</option><option value="countersink">Kegelsenkung</option></select></Row>
      {sink !== "none" && <Row label="Senkdurchmesser"><NumField value={sd} onCommit={setSd} min={0.001} unit="mm" testid="hole-sink-d" /></Row>}
      {sink === "counterbore" && <Row label="Senktiefe"><NumField value={sdep} onCommit={setSdep} min={0.001} unit="mm" testid="hole-sink-depth" /></Row>}
      {sink === "none" && dir[1] !== "Z" && <Row label="Druckform" hint="Liegende Bohrung ohne Stütze: 45°-Dach zur Druck-Oberseite. Wird als Druckvariante markiert.">
        <label><input type="checkbox" data-testid="hole-teardrop" checked={tear} onChange={(e) => setTear(e.target.checked)} /> Tropfenbohrung</label>
        {tear && <select data-testid="hole-teardrop-up" value={tearUp} onChange={(e) => setTearUp(e.target.value)}>{["+X", "-X", "+Y", "-Y", "+Z", "-Z"].filter((x) => x[1] !== dir[1]).map((x) => <option key={x} value={x}>Spitze {x}</option>)}</select>}</Row>}
      {sink === "countersink" && <Row label="Senkwinkel"><NumField value={sang} onCommit={setSang} min={30} max={150} unit="°" testid="hole-sink-angle" /></Row>}
    </Dialog>
  );
}

export function EdgeOpDialog(props: { op: "fillet" | "chamfer"; part: string; selector: any; model: any; commit: Commit; onClose: () => void }) {
  const [size, setSize] = useState(1);
  const [variant, setVariant] = useState(false);
  const s = props.selector;
  const desc = (s.type === "circle" ? `Kreiskante R ${s.radius} mm, Achse ${s.parallel}, Mitte` : `gerade, parallel ${s.parallel}`) + Object.entries(s.at).map(([k, v]) => `, ${k.toUpperCase()} = ${v === "min" ? "Minimum" : v === "max" ? "Maximum" : v}`).join("") + `, genau ${s.count} Treffer`;
  const ok = async () => {
    const feature: any = { id: newId(props.op, featureIds(props.model, props.part)), op: props.op, size, edges: s };
    if (variant) feature.print_variant = true;
    if (await props.commit([{ op: "add_feature", part: props.part, feature }], `${props.op === "fillet" ? "Rundung" : "Fase"} ${size} mm`)) props.onClose();
  };
  return (
    <Dialog title={props.op === "fillet" ? "Rundung" : "Fase"} onClose={props.onClose} testid="dlg-edgeop"
      footer={<><button onClick={props.onClose}>Abbrechen</button><button className="primary" data-testid="tool-ok" onClick={ok}>OK</button></>}>
      <Row label="Kante"><span className="muted" data-testid="edge-selector">{desc}</span></Row>
      <Row label={props.op === "fillet" ? "Radius" : "Abstand"}><NumField value={size} onCommit={setSize} min={0.001} unit="mm" testid="edge-size" autoFocus /></Row>
      <Row label="Druckvariante" hint="z. B. Fase gegen Elefantenfuß an der Bettkante. Darf Passflächen nicht verändern (wird geprüft)."><label><input type="checkbox" data-testid="edge-variant" checked={variant} onChange={(e) => setVariant(e.target.checked)} /> nur Druckanpassung</label></Row>
      <p className="muted small">Der Selektor wird am Körper unmittelbar vor der Operation gespeichert. Trifft er nach einer Änderung null oder mehrere Kanten, wird die Operation blockiert.</p>
    </Dialog>
  );
}

/** Verschieben: Feature-Position (lokal) oder Montagelage des ganzen Teils, klar getrennt. */
export function MoveDialog(props: { model: any; part: string; feature?: string; build: any; commit: Commit; onClose: () => void }) {
  const part = props.model.parts.find((p: any) => p.id === props.part);
  const f = props.feature ? part.features.find((x: any) => x.id === props.feature) : null;
  const target = f && f.op !== "fillet" && f.op !== "chamfer" ? "feature" : "part";
  const [delta, setDelta] = useState([0, 0, 0]);
  const ok = async () => {
    let cmd: any;
    const add = (e: any, dv: number) => (dv === 0 ? e : typeof e === "number" ? Math.round((e + dv) * 1e6) / 1e6 : { add: [e, dv] });
    if (target === "feature") {
      const at = f.at ?? [0, 0, 0];
      cmd = { op: "update_feature", part: props.part, id: f.id, set: { at: at.map((e: any, i: number) => add(e, delta[i])) } };
    } else {
      const pose = part.assembly_pose ?? {};
      const t = pose.translation ?? [0, 0, 0];
      cmd = { op: "set_pose", part: props.part, kind: "assembly", pose: { rotation: pose.rotation ?? [0, 0, 0], translation: t.map((e: any, i: number) => add(e, delta[i])) } };
    }
    if (await props.commit([cmd], target === "feature" ? `Feature ${f.id} verschieben` : `Teil ${props.part} in Montage verschieben`)) props.onClose();
  };
  return (
    <Dialog title="Verschieben" onClose={props.onClose} testid="dlg-move"
      footer={<><button onClick={props.onClose}>Abbrechen</button><button className="primary" data-testid="tool-ok" onClick={ok}>OK</button></>}>
      <p data-testid="move-target"><b>{target === "feature" ? `Lokale Position des Features „${f.label ?? f.id}“` : `Montagelage des ganzen Teils „${part.label}“`}</b></p>
      <p className="muted small">{target === "feature" ? "Ändert nur diesen Konstruktionsschritt im Teil." : "Ändert nur die Montagelage. Drucklage und Geometrie bleiben gleich."}</p>
      <Row label="Verschiebung (mm)"><Vec3Field value={delta} onChange={setDelta} testid="move-delta" /></Row>
    </Dialog>
  );
}

export function DuplicateDialog(props: { model: any; part: string; commit: Commit; onClose: () => void }) {
  const src = props.model.parts.find((p: any) => p.id === props.part);
  const [id, setId] = useState(newId(props.part + "_kopie", props.model.parts.map((p: any) => p.id)));
  const [offset, setOffset] = useState([0, 0, 0]);
  const ok = async () => {
    if (await props.commit([{ op: "duplicate_part", id: props.part, new_id: id, label: `${src.label} (Kopie)`, offset }], `Teil ${props.part} duplizieren`)) props.onClose();
  };
  return (
    <Dialog title="Duplizieren" onClose={props.onClose} testid="dlg-dup"
      footer={<><button onClick={props.onClose}>Abbrechen</button><button className="primary" data-testid="tool-ok" onClick={ok}>OK</button></>}>
      <Row label="Neue Teil-ID"><input value={id} onChange={(e) => setId(e.target.value)} /></Row>
      <Row label="Versatz Montage"><Vec3Field value={offset} onChange={setOffset} /></Row>
      <p className="muted small">Die Kopie behält gemeinsame Parameterbezüge.</p>
    </Dialog>
  );
}

export function AddParamDialog(props: { model: any; commit: Commit; onClose: () => void }) {
  const [id, setId] = useState(newId("param", Object.keys(props.model.parameters)));
  const [value, setValue] = useState(10);
  const [min, setMin] = useState<number | null>(null);
  const [max, setMax] = useState<number | null>(null);
  const [kind, setKind] = useState("length");
  const [label, setLabel] = useState("");
  const ok = async () => {
    const parameter: any = { value, kind };
    if (min != null) parameter.min = min;
    if (max != null) parameter.max = max;
    if (label) parameter.label = label;
    if (await props.commit([{ op: "add_parameter", id, parameter }], `Parameter ${id}`)) props.onClose();
  };
  return (
    <Dialog title="Parameter anlegen" onClose={props.onClose} testid="dlg-param"
      footer={<><button onClick={props.onClose}>Abbrechen</button><button className="primary" data-testid="tool-ok" onClick={ok}>OK</button></>}>
      <Row label="ID"><input data-testid="param-id" value={id} onChange={(e) => setId(e.target.value)} /></Row>
      <Row label="Bezeichnung"><input value={label} onChange={(e) => setLabel(e.target.value)} /></Row>
      <Row label="Wert"><NumField value={value} onCommit={setValue} testid="param-value" /></Row>
      <Row label="Min / Max"><NumField value={min} onCommit={setMin} width={60} /> <NumField value={max} onCommit={setMax} width={60} /></Row>
      <Row label="Art"><select value={kind} onChange={(e) => setKind(e.target.value)}>{["length", "wall", "clearance", "angle", "count", "factor"].map((k) => <option key={k}>{k}</option>)}</select></Row>
    </Dialog>
  );
}
