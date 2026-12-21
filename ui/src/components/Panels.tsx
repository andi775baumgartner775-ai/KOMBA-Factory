import { useState } from "react";
import { ExprField, NumField, Row } from "./Fields";
import type { Commit } from "./Tools";
import { affectedParts, derivedOf, exprText, fmt, KIND_UNIT, OP_LABEL } from "../util";
import type { BuildData } from "../viewer/core";
import { LoadsEditor } from "./Druckplan";

export interface Selection {
  part?: string; feature?: string; param?: string; pin?: string;
  entity?: { kind: "face" | "edge" | "vertex"; index: number; point: number[]; localPoint: number[]; approx: boolean; normal: number[]; localNormal: number[] };
  extra?: { part: string; kind: "face" | "edge" | "vertex"; index: number; localPoint: number[] }[];  // Mehrfachauswahl (Strg+Klick)
}

// ------------------------------------------------------------ Bauteilbaum
export function Tree(props: {
  model: any; build: BuildData | null; sel: Selection; setSel: (s: Selection) => void; hidden: Set<string>;
  toggleHidden: (id: string) => void; isolate: (id: string) => void; isolated: boolean;
}) {
  return (
    <div className="tree" data-testid="tree">
      <div className="panel-h">Bauteile</div>
      {props.model.parts.length === 0 && <div className="muted small pad">Noch keine Teile. Werkzeug „Quader“, „Zylinder“ oder „Extrusion“ verwenden.</div>}
      {props.model.parts.map((p: any) => {
        const b = props.build?.parts[p.id];
        return (
          <div key={p.id} className={"tree-item" + (props.sel.part === p.id && !props.sel.feature ? " sel" : "")} data-testid={`tree-${p.id}`}>
            <span className="swatch" style={{ background: p.color ?? "#8899aa", opacity: p.role === "reference" ? 0.4 : 1 }} />
            <span className="grow" onClick={() => props.setSel({ part: p.id })}>
              {p.label} {p.role === "reference" && <span className="badge">Referenz</span>}
              {b && !b.ok && <span className="badge bad" title={b.errors.map((e: any) => e.message).join("\n")}>Fehler</span>}
            </span>
            <button className="mini" title="Isolieren / Wiederherstellen" data-testid={`isolate-${p.id}`} onClick={() => props.isolate(p.id)}>{props.isolated ? "◎" : "◉"}</button>
            <button className="mini" title="Sichtbarkeit (V)" data-testid={`vis-${p.id}`} onClick={() => props.toggleHidden(p.id)}>{props.hidden.has(p.id) ? "◌" : "●"}</button>
          </div>
        );
      })}
    </div>
  );
}

// ------------------------------------------------------------ Parameter
export function ParamList(props: { model: any; build: BuildData | null; favorites: string[]; setFavorites: (f: string[]) => void; sel: Selection; setSel: (s: Selection) => void; commit: Commit; preview: (cmds: any[] | null) => void; onAdd: () => void }) {
  const [filter, setFilter] = useState<"fav" | "all">(props.favorites.length ? "fav" : "all");
  const entries = Object.entries(props.model.parameters as Record<string, any>);
  const shown = filter === "fav" ? entries.filter(([k]) => props.favorites.includes(k)) : entries;
  const vals = props.build?.parameters ?? {};
  return (
    <div className="params" data-testid="params">
      <div className="panel-h">
        Parameter
        <span className="tabs">
          <button data-testid="fav-filter" className={filter === "fav" ? "on" : ""} onClick={() => setFilter("fav")}>★ Favoriten</button>
          <button data-testid="all-filter" className={filter === "all" ? "on" : ""} onClick={() => setFilter("all")}>Alle</button>
          <button className="mini" title="Parameter anlegen" onClick={props.onAdd}>＋</button>
        </span>
      </div>
      {shown.length === 0 && <div className="muted small pad">{filter === "fav" ? "Keine Favoriten. Stern bei einem Parameter setzen." : "Keine Parameter."}</div>}
      {shown.map(([id, p]) => {
        const fav = props.favorites.includes(id);
        const deps = filter === "fav" ? derivedOf(props.model, id) : [];
        return (
          <div key={id}>
            <div className={"param" + (props.sel.param === id ? " sel" : "")} data-testid={`param-${id}`}>
              <button className="mini star" data-testid={`fav-${id}`} title="Als Favorit anheften" onClick={() => props.setFavorites(fav ? props.favorites.filter((x) => x !== id) : [...props.favorites, id])}>{fav ? "★" : "☆"}</button>
              <span className="pname" onClick={() => props.setSel({ param: id })} title={p.label ?? id}>{p.label ?? id}<small>{id}</small></span>
              {p.expr ? (
                <span className="muted" title={exprText(p.expr)} data-testid={`pval-${id}`}>{fmt(vals[id])}</span>
              ) : (
                <NumField value={p.value} min={p.min} max={p.max} disabled={p.locked} testid={`param-input-${id}`} label={`${p.label ?? id} (${id})`} width={64} unit={KIND_UNIT[p.kind ?? "length"]}
                  onPreview={(v) => props.preview(v == null ? null : [{ op: "set_parameter", id, value: v }])}
                  onCommit={(v) => { props.preview(null); return props.commit([{ op: "set_parameter", id, value: v }], `${id} = ${fmt(v)}`); }} />
              )}
              {p.locked && <span title="Gesperrt" className="lock">🔒</span>}
            </div>
            {deps.length > 0 && <div className="deps small muted" data-testid={`favdeps-${id}`}>{deps.map((d) => `${d} = ${fmt(vals[d])}`).join(" · ")}</div>}
          </div>
        );
      })}
    </div>
  );
}

// ------------------------------------------------------------ Eigenschaften
export function Properties(props: {
  model: any; build: BuildData | null; sel: Selection; setSel: (s: Selection) => void; commit: Commit; preview: (cmds: any[] | null) => void;
  actions: Record<string, () => void>; annotations: any; pinStatus: Record<string, any>; updatePin: (b: any) => void; copyTask: (pinId: string) => void;
}) {
  const { model, sel } = props;
  const vals = props.build?.parameters ?? {};
  const paramIds = Object.keys(model.parameters);
  if (sel.pin) {
    const pin = props.annotations.pins.find((x: any) => x.id === sel.pin);
    if (!pin) return <div className="props" />;
    const st = props.pinStatus[pin.id];
    return (
      <div className="props" data-testid="props-pin">
        <div className="panel-h">Pin {pin.id}</div>
        <Row label="Teil">{pin.part}{pin.feature ? ` / ${pin.feature}` : ""}</Row>
        <Row label="Punkt (lokal)">{pin.point.map((x: number) => fmt(x, 2)).join(" / ")}</Row>
        <Row label="Revision">{pin.revision}</Row>
        <Row label="Zustand">{st?.stale || pin.revision !== props.build?.revision ? <span className="badge warn" data-testid="pin-stale">veraltet</span> : <span className="badge ok">aktuell</span>}{st?.reason && <div className="small muted">{st.reason}</div>}</Row>
        <textarea data-testid="pin-comment" defaultValue={pin.comment} rows={4} onBlur={(e) => e.target.value !== pin.comment && props.updatePin({ action: "update_pin", id: pin.id, comment: e.target.value })} />
        <div className="btnrow">
          <button className="primary" data-testid="copy-task" onClick={() => props.copyTask(pin.id)}>Auftrag kopieren</button>
          <button onClick={() => props.updatePin({ action: "update_pin", id: pin.id, resolved: !pin.resolved })}>{pin.resolved ? "Wieder öffnen" : "Erledigt"}</button>
          <button onClick={() => { props.updatePin({ action: "remove_pin", id: pin.id }); props.setSel({}); }}>Löschen</button>
        </div>
        <p className="muted small">Ein Pin ist nur ein Hinweis. Er löst nie selbst eine Geometrieänderung aus.</p>
      </div>
    );
  }
  if (sel.param) {
    const id = sel.param;
    const p = model.parameters[id];
    if (!p) return <div className="props" />;
    const aff = affectedParts(model, id);
    return (
      <div className="props" data-testid="props-param">
        <div className="panel-h">Parameter {id}</div>
        <Row label="Bezeichnung"><input defaultValue={p.label ?? ""} onBlur={(e) => e.target.value !== (p.label ?? "") && props.commit([{ op: "set_parameter_meta", id, label: e.target.value }], `Bezeichnung ${id}`)} /></Row>
        {p.expr ? (
          <Row label="Abgeleitet"><span className="chip">{exprText(p.expr)}</span> = <b>{fmt(vals[id])}</b> mm <span className="muted small">(nur lesbar)</span></Row>
        ) : (
          <>
            <Row label="Wert"><NumField value={p.value} min={p.min} max={p.max} disabled={p.locked} testid="prop-param-value"
              onPreview={(v) => props.preview(v == null ? null : [{ op: "set_parameter", id, value: v }])}
              onCommit={(v) => { props.preview(null); return props.commit([{ op: "set_parameter", id, value: v }], `${id} = ${fmt(v)}`); }} unit={KIND_UNIT[p.kind ?? "length"]} /></Row>
            <Row label="Minimum"><NumField value={p.min} onCommit={(v) => props.commit([{ op: "set_parameter_meta", id, min: v }], `Grenze ${id}`)} /> <button className="mini" onClick={() => props.commit([{ op: "set_parameter_meta", id, clear_min: true }], `Grenze ${id}`)}>×</button></Row>
            <Row label="Maximum"><NumField value={p.max} onCommit={(v) => props.commit([{ op: "set_parameter_meta", id, max: v }], `Grenze ${id}`)} /> <button className="mini" onClick={() => props.commit([{ op: "set_parameter_meta", id, clear_max: true }], `Grenze ${id}`)}>×</button></Row>
            <Row label="Sperre"><label><input type="checkbox" data-testid="param-lock" checked={!!p.locked} onChange={(e) => props.commit([{ op: "set_parameter_meta", id, locked: e.target.checked }], `${e.target.checked ? "Sperre" : "Freigabe"} ${id}`)} /> gesperrt (Agenten dürfen nicht ändern)</label></Row>
          </>
        )}
        <Row label="Art"><select value={p.kind ?? "length"} onChange={(e) => props.commit([{ op: "set_parameter_meta", id, kind: e.target.value }], `Art ${id}`)}>{Object.entries({ length: "Länge (mm)", wall: "Wand (mm)", clearance: "Spiel (mm)", angle: "Winkel (°)", count: "Anzahl", factor: "Faktor" }).map(([k, l]) => <option key={k} value={k}>{l}</option>)}</select></Row>
        <Row label="Betrifft"><span data-testid="param-affects">{aff.length ? aff.map((a) => model.parts.find((x: any) => x.id === a)?.label ?? a).join(", ") : "keine Teile"}</span></Row>
        {derivedOf(model, id).length > 0 && <Row label="Abhängige Werte"><span className="small">{derivedOf(model, id).map((d) => `${d} = ${fmt(vals[d])}`).join(", ")}</span></Row>}
      </div>
    );
  }
  if (!sel.part) {
    return <div className="props muted small pad" data-testid="props-empty">Nichts ausgewählt. Teil im Baum oder im Modell anklicken. Mittlere Maustaste verschiebt, Umschalt + mittlere Maustaste dreht.</div>;
  }
  const part = model.parts.find((p: any) => p.id === sel.part);
  if (!part) return <div className="props" />;
  const b = props.build?.parts[part.id];
  if (sel.feature) {
    const f = part.features.find((x: any) => x.id === sel.feature);
    if (!f) return <div className="props" />;
    const set = (k: string, v: any) => props.commit([{ op: "update_feature", part: part.id, id: f.id, set: { [k]: v } }], `${f.id}.${k}`);
    const vec = (k: string, labels = ["X", "Y", "Z"]) => (
      <Row label={k === "size" ? "Größe" : k === "at" ? "Position" : k}>
        <div className="vecexpr">
          {labels.map((a, i) => (
            <div key={a}><small>{a}</small><ExprField value={(f[k] ?? [0, 0, 0])[i]} resolved={resolve((f[k] ?? [0, 0, 0])[i], vals)} params={paramIds} testid={`feat-${k}-${a.toLowerCase()}`}
              onChange={(v) => { const c = [...(f[k] ?? [0, 0, 0])]; c[i] = v; set(k, c); }} /></div>
          ))}
        </div>
      </Row>
    );
    const scalar = (k: string, label: string) => <Row label={label}><ExprField value={f[k]} resolved={resolve(f[k], vals)} params={paramIds} testid={`feat-${k}`} onChange={(v) => set(k, v)} /></Row>;
    const step = b?.steps.find((s: any) => s.id === f.id);
    return (
      <div className="props" data-testid="props-feature">
        <div className="panel-h">{OP_LABEL[f.op] ?? f.op} · {f.label ?? f.id}</div>
        {step && !step.ok && <div className="errbox">{step.errors.map((e: any, i: number) => <div key={i}><b>{e.code}</b> {e.message}{e.hint && <div className="small">{e.hint}</div>}</div>)}</div>}
        <Row label="Bezeichnung"><input defaultValue={f.label ?? ""} onBlur={(e) => e.target.value !== (f.label ?? "") && set("label", e.target.value || null)} /></Row>
        {["box", "add_box", "cut_box"].includes(f.op) && <>{vec("size")}{vec("at")}</>}
        {["cylinder", "add_cylinder", "cut_cylinder"].includes(f.op) && <>{scalar("diameter", "Durchmesser")}{scalar("height", "Höhe")}{vec("at")}
          <Row label="Achse"><select value={f.axis ?? "Z"} onChange={(e) => set("axis", e.target.value)}><option>X</option><option>Y</option><option>Z</option></select></Row></>}
        {["thread", "add_thread", "cut_thread"].includes(f.op) && <>{scalar("diameter", "Nenndurchmesser")}{scalar("pitch", "Steigung")}{scalar("length", "Länge")}{scalar("clearance", "Spiel radial")}{vec("at")}
          <Row label="Achse"><select value={f.axis ?? "Z"} onChange={(e) => set("axis", e.target.value)}><option>X</option><option>Y</option><option>Z</option></select></Row></>}
        {f.op === "hole" && <>{scalar("diameter", "Durchmesser")}{vec("at")}
          <Row label="Richtung"><select value={f.direction ?? "-Z"} onChange={(e) => set("direction", e.target.value)}>{["+X", "-X", "+Y", "-Y", "+Z", "-Z"].map((x) => <option key={x}>{x}</option>)}</select></Row>
          <Row label="Durchgehend"><input type="checkbox" checked={!!f.through} onChange={(e) => props.commit([{ op: "update_feature", part: part.id, id: f.id, set: e.target.checked ? { through: true, depth: null } : { through: null, depth: 5 } }], "Bohrungsart")} /></Row>
          {!f.through && scalar("depth", "Tiefe")}</>}
        {(f.op === "fillet" || f.op === "chamfer") && <>{scalar("size", f.op === "fillet" ? "Radius" : "Abstand")}
          <Row label="Kante parallel"><select value={f.edges.parallel} onChange={(e) => set("edges", { ...f.edges, parallel: e.target.value, at: {} })}><option>X</option><option>Y</option><option>Z</option></select></Row>
          {["x", "y", "z"].filter((a) => a !== f.edges.parallel.toLowerCase()).map((a) => (
            <Row key={a} label={`Lage ${a.toUpperCase()}`}>
              <select data-testid={`sel-at-${a}`} value={typeof f.edges.at[a] === "string" ? f.edges.at[a] : f.edges.at[a] == null ? "" : "value"}
                onChange={(e) => { const at = { ...f.edges.at }; if (e.target.value === "") delete at[a]; else at[a] = e.target.value === "value" ? 0 : e.target.value; set("edges", { ...f.edges, at }); }}>
                <option value="">beliebig</option><option value="min">Minimum</option><option value="max">Maximum</option><option value="value">Wert</option>
              </select>
              {typeof f.edges.at[a] === "number" && <NumField value={f.edges.at[a]} onCommit={(v) => set("edges", { ...f.edges, at: { ...f.edges.at, [a]: v } })} />}
            </Row>
          ))}
          <Row label="Trefferzahl"><NumField value={f.edges.count ?? 1} min={1} max={64} onCommit={(v) => set("edges", { ...f.edges, count: Math.round(v) })} /></Row></>}
        {f.sketch && <>
          {f.op.includes("extrude") && <>{scalar("distance", "Länge")}
            <Row label="Richtung"><select data-testid="feat-direction" value={f.direction ?? "normal"} onChange={(e) => set("direction", e.target.value)}><option value="normal">Normal</option><option value="reverse">Umgekehrt</option><option value="symmetric">Symmetrisch</option></select></Row></>}
          {f.op.includes("revolve") && <>{scalar("angle", "Winkel")}<Row label="Achse"><span>{f.axis}</span></Row></>}
          {(() => { const sk = b?.sketches?.[f.id]; return (
            <Row label="Skizze"><span data-testid="feat-sketch-info">{f.sketch.entities.length} Elemente · {f.sketch.constraints.length} Bedingungen
              {sk && <> · <b className={sk.status === "widersprüchlich" ? "bad" : ""}>{sk.status}</b>{sk.status === "unterbestimmt" ? ` (${sk.dof} FG)` : ""}</>}
              {f.sketch.plane?.face ? ` · auf Fläche ${f.sketch.plane.face.normal} ${f.sketch.plane.face.at}` : ` · Ebene ${f.sketch.plane?.base ?? "XY"}`}</span></Row>); })()}
        </>}
        {f.op === "shell" && <>{scalar("thickness", "Wandstärke")}
          <Row label="Richtung"><select value={f.side ?? "inside"} onChange={(e) => set("side", e.target.value)}><option value="inside">nach innen</option><option value="outside">nach außen</option></select></Row>
          <Row label="Offene Flächen"><span>{(f.open ?? []).map((o: any) => `${o.normal} ${o.at ?? "max"}`).join(", ") || "keine (geschlossen)"}</span></Row></>}
        {f.op === "pattern" && <>{scalar("count", "Anzahl")}
          {f.kind === "linear" ? <>{scalar("spacing", "Abstand")}<Row label="Richtung"><span>{f.direction}{f.direction2 ? ` und ${f.direction2}` : ""}</span></Row>{f.direction2 && <>{scalar("count2", "Anzahl 2")}{scalar("spacing2", "Abstand 2")}</>}</>
            : <>{scalar("angle", "Winkel")}<Row label="Achse"><span>{f.axis} durch {(f.center ?? [0, 0, 0]).join(" / ")}</span></Row></>}
          <Row label="Schritte"><span>{f.features.join(", ")}</span></Row></>}
        {f.op === "mirror" && <><Row label="Ebene"><span>{f.plane.base}</span></Row><Row label="Versatz"><ExprField value={f.plane.offset ?? 0} resolved={resolve(f.plane.offset ?? 0, vals)} params={paramIds} onChange={(v) => set("plane", { ...f.plane, offset: v })} /></Row>
          <Row label="Was"><span>{f.features?.length ? f.features.join(", ") : "ganzer Körper"}</span></Row></>}
        {f.op === "hole" && f.sink && f.sink !== "none" && <>{scalar("sink_diameter", "Senkdurchmesser")}{f.sink === "counterbore" ? scalar("sink_depth", "Senktiefe") : scalar("sink_angle", "Senkwinkel")}</>}
        {(f.op.includes("sweep") || f.op.includes("loft")) && <Row label="Skizzen"><span>{f.op.includes("sweep") ? "Profil + Pfad" : `${f.sections.length} Querschnitte${f.ruled ? ", regelflächig" : ""}`}</span></Row>}
        <div className="btnrow">
          {part.features[0].id !== f.id && <button data-testid="feat-suppress" onClick={() => props.commit([{ op: "update_feature", part: part.id, id: f.id, set: { suppressed: f.suppressed ? null : true } }], f.suppressed ? `${f.id} aktiviert` : `${f.id} unterdrückt`)}>{f.suppressed ? "Aktivieren" : "Unterdrücken"}</button>}
          <button data-testid="feat-branch" title="Alternative Fortsetzung ab diesem Schritt anlegen (Kopie der folgenden Schritte); umschalten in der Zeitachse"
            onClick={() => props.commit([{ op: "timeline_branch", part: part.id, action: "create", base: f.id, label: `Zweig ab ${f.label ?? f.id}` }], `Zweig ab ${f.id} angelegt`)}>Zweig ab hier</button>
          {(part.branches ?? []).filter((b: any) => b.base === f.id).map((b: any) => <span key={b.id} className="small" data-testid={`feat-branch-${b.id}`}>
            ⑂ {b.label} <button className="mini" data-testid={`feat-branch-switch-${b.id}`} onClick={() => props.commit([{ op: "timeline_branch", part: part.id, action: "switch", branch: b.id }], `Zweig „${b.label}“ aktiviert`)}>aktivieren</button>
            <button className="mini" onClick={() => props.commit([{ op: "timeline_branch", part: part.id, action: "remove", branch: b.id }], `Zweig „${b.label}“ entfernt`)}>entfernen</button></span>)}
          <button data-testid="feat-rollback" onClick={() => props.commit([{ op: "update_part", id: part.id, rollback: part.rollback === f.id ? "" : f.id }], part.rollback === f.id ? "Rücksprung aufgehoben" : `Rücksprung auf ${f.id}`)}>{part.rollback === f.id ? "Rücksprung aufheben" : "Rücksprung hierher"}</button>
          {f.sketch && <button data-testid="feat-edit-sketch" onClick={props.actions.editSketch}>Skizze bearbeiten</button>}
          {f.op !== "fillet" && f.op !== "chamfer" && !f.sketch && <button onClick={props.actions.move}>Verschieben (M)</button>}
          <button className="danger" data-testid="feat-delete" onClick={props.actions.deleteFeature}>Schritt löschen</button>
        </div>
      </div>
    );
  }
  const pose = (kind: "assembly" | "print") => {
    const k = kind === "assembly" ? "assembly_pose" : "print_pose";
    const ps = part[k] ?? { rotation: [0, 0, 0], translation: [0, 0, 0] };
    const rot = ps.rotation ?? [0, 0, 0], tr = ps.translation ?? [0, 0, 0];
    const setPose = (r: any[], t: any[]) => props.commit([{ op: "set_pose", part: part.id, kind, pose: { rotation: r, translation: t } }], `${kind === "assembly" ? "Montagelage" : "Drucklage"} ${part.id}`);
    return (
      <div className="pose" data-testid={`pose-${kind}`}>
        <div className="small"><b>{kind === "assembly" ? "Montagelage" : "Drucklage"}</b> <span className="muted">(Drehung lokal X → Y → Z in Grad, dann Verschiebung)</span>
          {part[k] && <button className="mini" title="Auf Identität zurücksetzen" onClick={() => props.commit([{ op: "set_pose", part: part.id, kind, pose: null }], "Lage zurücksetzen")}>↺</button>}</div>
        <div className="vecexpr">{["X", "Y", "Z"].map((a, i) => <div key={a}><small>R{a}</small><NumField value={rot[i]} width={52} testid={`${kind}-r${a.toLowerCase()}`} onCommit={(v) => { const r = [...rot]; r[i] = v; setPose(r, tr); }} /></div>)}</div>
        <div className="vecexpr">{["X", "Y", "Z"].map((a, i) => <div key={a}><small>T{a}</small><ExprField value={tr[i]} resolved={resolve(tr[i], vals)} params={paramIds} testid={`${kind}-t${a.toLowerCase()}`} onChange={(v) => { const t = [...tr]; t[i] = v; setPose(rot, t); }} /></div>)}</div>
        {kind === "print" && <div className="muted small">Unterkante wird automatisch auf Z = 0 gesetzt.</div>}
      </div>
    );
  };
  const ent = sel.entity;
  const em = ent && b?.mesh ? (ent.kind === "edge" ? b.mesh.edge_meta[ent.index] : ent.kind === "face" ? b.mesh.face_meta[ent.index] : null) : null;
  return (
    <div className="props" data-testid="props-part">
      <div className="panel-h">{part.label} <small className="muted">{part.id}</small></div>
      {ent && (
        <div className="entity" data-testid="props-entity">
          <b>{ent.kind === "face" ? "Fläche" : ent.kind === "edge" ? "Kante" : "Ecke"} #{ent.index}</b> <span className="muted small">{(em as any)?.type}{(em as any)?.radius ? ` · r = ${fmt((em as any).radius)} mm` : ""}{(em as any)?.length ? ` · L = ${fmt((em as any).length)} mm` : ""}</span>
          <div className="small muted">Punkt {ent.point.map((x) => fmt(x, 2)).join(" / ")}{ent.approx ? " (ca.)" : ""}</div>
          <div className="btnrow">
            {ent.kind === "edge" && <><button data-testid="act-chamfer" onClick={props.actions.chamfer}>Fase (C)</button><button data-testid="act-fillet" onClick={props.actions.fillet}>Rundung (F)</button></>}
            {ent.kind === "face" && <><button data-testid="act-extrude" onClick={props.actions.extrude}>Extrusion (E)</button><button data-testid="act-hole" onClick={props.actions.hole}>Bohrung</button>
              {(() => { const fs = fitSelOf(em, ent); return fs && !(part.fit_faces ?? []).some((x: any) => x.normal === fs.normal && x.at === fs.at) &&
                <button data-testid="act-fitface" title="Druckvarianten dürfen diese Fläche nicht verändern" onClick={() => props.commit([{ op: "update_part", id: part.id, fit_faces: [...(part.fit_faces ?? []), fs] }], `Passfläche ${fs.normal} ${part.id}`)}>Als Passfläche schützen</button>; })()}</>}
            <button onClick={props.actions.measure}>Messen (I)</button>
            <button onClick={props.actions.pin}>Pin (P)</button>
          </div>
        </div>
      )}
      <Row label="Bezeichnung"><input data-testid="part-label" defaultValue={part.label} key={part.label} onBlur={(e) => e.target.value && e.target.value !== part.label && props.commit([{ op: "update_part", id: part.id, label: e.target.value }], "Bezeichnung")} /></Row>
      <Row label="Rolle"><select data-testid="part-role" value={part.role ?? "print"} onChange={(e) => props.commit([{ op: "update_part", id: part.id, role: e.target.value }], `Rolle ${part.id}`)}><option value="print">Druckteil</option><option value="reference">Referenzkörper (nicht exportiert)</option></select></Row>
      <Row label="Farbe"><input type="color" value={part.color ?? "#8899aa"} onChange={(e) => props.commit([{ op: "update_part", id: part.id, color: e.target.value }], "Farbe")} /></Row>
      {(part.role ?? "print") === "print" && <Row label="Lastfälle" hint="Wie das Teil belastet wird. Daraus folgt, wie es für den Druck liegen soll: Zug und Biegung gehören in die Schichten, nicht quer dazu."><LoadsEditor part={part} commit={props.commit} /></Row>}
      <Row label="Material"><input defaultValue={part.material_label ?? ""} onBlur={(e) => e.target.value !== (part.material_label ?? "") && props.commit([{ op: "update_part", id: part.id, material_label: e.target.value }], "Material")} /></Row>
      {(part.fit_faces ?? []).length > 0 && <Row label="Passflächen"><span data-testid="part-fitfaces">{part.fit_faces.map((x: any, i: number) => <span key={i} className="chip">{x.normal} bei {typeof x.at === "number" ? fmt(x.at, 2) : x.at}
        <button className="mini" title="Schutz entfernen" onClick={() => props.commit([{ op: "update_part", id: part.id, fit_faces: part.fit_faces.filter((_: any, j: number) => j !== i) }], "Passfläche entfernt")}>×</button></span>)}</span></Row>}
      {b?.metrics && <Row label="Maße lokal"><span data-testid="part-size">{b.metrics.bbox.size.map((x: number) => fmt(x)).join(" × ")} mm</span> · <span data-testid="part-volume">{fmt(b.metrics.volume, 2)} mm³</span></Row>}
      {b?.assembly_metrics && <Row label="Montage Z">{fmt(b.assembly_metrics.bbox.min[2])} … {fmt(b.assembly_metrics.bbox.max[2])} mm</Row>}
      {b && !b.ok && <div className="errbox">{b.errors.map((e: any, i: number) => <div key={i}><b>{e.code}</b> {e.message}{e.hint && <div className="small">{e.hint}</div>}</div>)}</div>}
      {pose("assembly")}
      {pose("print")}
      <div className="btnrow">
        <button onClick={props.actions.move}>Verschieben (M)</button>
        <button onClick={props.actions.duplicate}>Duplizieren</button>
        <button className="danger" onClick={props.actions.deletePart}>Teil löschen</button>
      </div>
    </div>
  );
}

export function resolve(e: any, vals: Record<string, number>): number | undefined {
  if (typeof e === "number") return e;
  if (!e || typeof e !== "object") return undefined;
  const k = Object.keys(e)[0];
  if (k === "ref") return vals[e.ref];
  const a = resolve(e[k][0], vals), b = resolve(e[k][1], vals);
  if (a == null || b == null) return undefined;
  return k === "add" ? a + b : k === "sub" ? a - b : k === "mul" ? a * b : b === 0 ? undefined : a / b;
}

// ------------------------------------------------------------ Feature-Leiste (Timeline)
export function Timeline(props: { model: any; build: BuildData | null; sel: Selection; setSel: (s: Selection) => void; commit?: (c: any[], label: string) => void }) {
  const part = props.model.parts.find((p: any) => p.id === props.sel.part) ?? props.model.parts[0];
  if (!part) return <div className="timeline muted small">Keine Teile</div>;
  const b = props.build?.parts[part.id];
  return (
    <div className="timeline" data-testid="timeline">
      <span className="tl-part">{part.label}:</span>
      {(part.branches?.length > 0) && <span className="tl-branches" data-testid="tl-branches">
        <select data-testid="tl-branch-select" value="" title="Zweige der Zeitachse: Alternative aktivieren"
          onChange={(e) => { const b = part.branches.find((x: any) => x.id === e.target.value); if (b && props.commit) props.commit([{ op: "timeline_branch", part: part.id, action: "switch", branch: b.id }], `Zweig „${b.label}“ aktiviert`); }}>
          <option value="">⑂ {part.branch_label ?? "Hauptzweig"}</option>
          {part.branches.map((b: any) => <option key={b.id} value={b.id}>→ {b.label} (ab {b.base}, {b.features?.length ?? 0} Schritte)</option>)}
        </select>
        <button className="mini" data-testid="tl-branch-rename" title="Aktiven Zweig umbenennen" onClick={() => { const l = window.prompt("Name des aktiven Zweigs", part.branch_label ?? "Hauptzweig"); if (l && props.commit) props.commit([{ op: "timeline_branch", part: part.id, action: "rename", label: l }], "Zweig umbenannt"); }}>✎</button>
      </span>}
      {part.features.map((f: any, i: number) => {
        const st = b?.steps.find((s: any) => s.id === f.id);
        const bad = st && !st.ok;
        return (<span key={f.id} className="tl-wrap">
          <button data-testid={`tl-${f.id}`} className={"tl-step" + (props.sel.feature === f.id && props.sel.part === part.id ? " sel" : "") + (bad ? " bad" : "") + (!st && b && !b.ok ? " skipped" : "") + (f.suppressed ? " suppressed" : "") + (st?.rolled_back ? " rolled" : "")}
            title={bad ? st.errors.map((e: any) => e.message).join("\n") : f.suppressed ? `${f.id} (unterdrückt)` : st?.rolled_back ? `${f.id} (nach dem Rücksprung, nicht aufgebaut)` : f.id} onClick={() => props.setSel({ part: part.id, feature: f.id })}>
            <small>{i + 1}</small> {OP_LABEL[f.op] ?? f.op}<span className="muted"> {f.label ?? f.id}</span>{f.print_variant && <span className="badge" title="Druckvariante: darf Passflächen nicht verändern">Druck</span>}
          </button>
          {part.rollback === f.id && <span className="tl-marker" data-testid="tl-rollback" title="Rücksprung: spätere Schritte werden nicht aufgebaut">▌</span>}
        </span>);
      })}
    </div>
  );
}

// ------------------------------------------------------------ Prüfbericht
export function Report(props: { report: any; stale: boolean; open: boolean; toggle: () => void; onRun: () => void }) {
  const r = props.report;
  const s = r?.summary ?? {};
  return (
    <div className={"report" + (props.open ? " open" : "")} data-testid="report">
      <div className="report-h" onClick={props.toggle}>
        <b>Prüfbericht</b>
        {r ? <span className="sumline">
          <span className="st pass">{s.pass ?? 0} pass</span><span className="st warn">{s.warn ?? 0} warn</span><span className="st fail">{s.fail ?? 0} fail</span>
          <span className="st unknown">{s.unknown ?? 0} ungeprüft</span><span className="st error">{s.error ?? 0} error</span>
        </span> : <span className="muted">noch nicht geprüft</span>}
        {props.stale && <span className="badge warn" data-testid="report-stale">veraltet</span>}
        <span className="grow" />
        <button className="mini" onClick={(e) => { e.stopPropagation(); props.onRun(); }}>Prüfen</button>
        <span>{props.open ? "▾" : "▴"}</span>
      </div>
      {props.open && r && (
        <div className="report-b">
          <table>
            <thead><tr><th>Status</th><th>Prüfung</th><th>Verfahren</th><th>Teile</th><th>Messwert</th><th>Grenzwert</th><th>Hinweis / Abhilfe</th></tr></thead>
            <tbody>
              {r.checks.map((c: any) => (
                <tr key={c.id} data-testid={`check-${c.id}`} className={props.stale ? "stale" : ""}>
                  <td><span className={`st ${c.status}`}>{c.status}</span></td>
                  <td>{c.label ?? c.id}</td><td className="small muted">{c.method}</td><td className="small">{(c.parts ?? []).join(", ")}</td>
                  <td>{c.value != null ? (Array.isArray(c.value) ? c.value.map((x: number) => fmt(x)).join(" × ") : fmt(c.value, 4)) : ""} {c.unit ?? ""}</td>
                  <td className="small">{c.limit ?? ""}</td><td className="small">{c.message}{c.remedy ? ` → ${c.remedy}` : ""}{c.note ? <div className="muted">{c.note}</div> : null}</td>
                </tr>
              ))}
            </tbody>
          </table>
          <div className="muted small pad">Revision {r.revision}. Eine erfolgreiche Softwareprüfung ist kein Nachweis einer physischen Passung.</div>
        </div>
      )}
    </div>
  );
}

function fitSelOf(em: any, ent: any): { normal: string; at: number } | null {
  const n = em?.normal ?? ent?.localNormal;
  const pt = ent?.localPoint ?? ent?.point;
  if (!n || !pt) return null;
  const ax = n.map(Math.abs).indexOf(Math.max(...n.map(Math.abs)));
  if (Math.abs(Math.abs(n[ax]) - 1) > 1e-6) return null;
  return { normal: (n[ax] > 0 ? "+" : "-") + "XYZ"[ax], at: Math.round(pt[ax] * 1e6) / 1e6 };
}
