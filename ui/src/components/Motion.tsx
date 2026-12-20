// Etappe D: Baugruppen, Instanzen, Gelenke, Antrieb mit Wiedergabe und Abstandskurve.
// Alles Speichernde läuft über normale Modellbefehle (ein Undo-Schritt je Aktion); Analyse und Wiedergabe lesen nur.
import { useEffect, useMemo, useRef, useState } from "react";
import { api, ApiFailure, type ApiError } from "../api";
import { NumField, Row, Vec3Field } from "./Fields";
import { Errors } from "./Project";
import { newId } from "../util";
import type { ViewerCore } from "../viewer/core";

type Commit = (cmds: any[], summary: string) => Promise<boolean>;
const AXES = ["X", "Y", "Z", "-X", "-Y", "-Z"];
const TYPE_DE: Record<string, string> = { fixed: "starr", revolute: "Dreh", prismatic: "Linear" };

export function AssemblyPanel(props: { model: any; build: any; commit: Commit; viewer: ViewerCore | null; onAssemblyMode: () => void }) {
  const a = props.model.assembly ?? {};
  const joints: any[] = a.joints ?? [], motions: any[] = a.motions ?? [], instances: any[] = a.instances ?? [], groups: any[] = a.groups ?? [];
  const placeable = [...props.model.parts.map((p: any) => p.id), ...instances.map((i: any) => i.id)];
  const allIds = [...placeable, ...groups.map((g: any) => g.id), ...joints.map((j: any) => j.id), ...motions.map((m: any) => m.id)];
  const [errors, setErrors] = useState<ApiError[]>([]);
  const [drive, setDrive] = useState<Record<string, number>>({});
  const [stops, setStops] = useState<any[]>([]);
  const [form, setForm] = useState<null | "joint" | "instance" | "group" | "motion">(null);
  const [motion, setMotion] = useState<string>(motions[0]?.id ?? "");
  const [res, setRes] = useState<any>(null);
  const [busy, setBusy] = useState(false);
  const [frame, setFrame] = useState(0);
  const [playing, setPlaying] = useState(false);
  const [slow, setSlow] = useState(false);
  const [dir, setDir] = useState(1);
  const fail = (e: unknown) => { if (e instanceof ApiFailure) setErrors(e.errors); else throw e; };
  const kinTimer = useRef<number | null>(null);

  // Gelenkregler: Lagen live vom Dienst (gleiche Kinematik wie Prüfung und Export)
  useEffect(() => {
    if (!Object.keys(drive).length) return;
    if (kinTimer.current) window.clearTimeout(kinTimer.current);
    kinTimer.current = window.setTimeout(async () => {
      try {
        const k = await api.post("/api/kinematics", { drive });
        setStops(k.stops);
        props.onAssemblyMode();
        props.viewer?.setOverride(k.matrices);
      } catch (e) { fail(e); }
    }, 60);
  }, [drive]);
  useEffect(() => () => { props.viewer?.setOverride(null); props.viewer?.setMarker(null); }, []);
  useEffect(() => { setRes(null); setPlaying(false); }, [props.build?.revision]);

  // Wiedergabe
  const frames: any[] = res?.frames ?? [];
  useEffect(() => {
    const f = frames[frame];
    if (!f) return;
    props.viewer?.setOverride(f.matrices);
    props.viewer?.setMarker(f.p1, f.p2, f.collision);
  }, [frame, res]);
  useEffect(() => {
    if (!playing || !frames.length) return;
    const perHub = (res.duration || 2) * (slow ? 4 : 1);
    const hubFrames = frames.filter((f) => f.phase === "hin").length - 1 || 1;
    const t = window.setInterval(() => {
      setFrame((i) => {
        const n = i + dir;
        if (n < 0 || n >= frames.length) { setPlaying(false); return i; }
        return n;
      });
    }, (perHub * 1000) / hubFrames);
    return () => window.clearInterval(t);
  }, [playing, slow, dir, res]);

  const analyze = async () => {
    setErrors([]); setBusy(true); setPlaying(false);
    try { const r = await api.post("/api/motion", { motion }); setRes(r); setFrame(r.first_collision?.index ?? r.narrow?.index ?? 0); props.onAssemblyMode(); }
    catch (e) { fail(e); setRes(null); }
    finally { setBusy(false); }
  };
  const reset = () => { setDrive({}); setStops([]); setRes(null); setPlaying(false); props.viewer?.setOverride(null); props.viewer?.setMarker(null); };
  const remove = (kind: string, id: string) => props.commit([{ op: "remove_assembly_item", kind, id }], `${id} entfernt`);
  const f = frames[frame];

  return (
    <div className="props asm" data-testid="asm-panel">
      <div className="panel-h">Gelenke</div>
      {joints.length === 0 && <p className="muted small">Noch keine Gelenke. Ein Gelenk verbindet ein Kind-Teil mit einem Eltern-Teil (oder der Welt); Ursprung und Achse gelten in Montagelage.</p>}
      {joints.map((j) => {
        const drivable = j.type !== "fixed" && !j.coupled;
        const lo = j.min ?? (j.type === "revolute" ? -180 : -100), hi = j.max ?? (j.type === "revolute" ? 180 : 100);
        const cur = drive[j.id] ?? props.build?.joints?.[j.id] ?? 0;
        return (
          <div key={j.id} className="asm-item" data-testid={`joint-${j.id}`}>
            <div><b>{j.label ?? j.id}</b> <span className="muted">{TYPE_DE[j.type]} · {j.parent ?? "Welt"} → {j.child} · Achse {j.axis ?? "Z"}{j.min != null || j.max != null ? ` · Anschläge ${j.min ?? "–"} … ${j.max ?? "–"}` : ""}{j.coupled ? ` · gekoppelt an ${j.coupled.joint} ×${j.coupled.ratio ?? 1}` : ""}{j.spring ? ` · Feder ${j.spring.k} N/mm` : ""}</span>
              <button className="mini" onClick={() => remove("joint", j.id)} aria-label="Gelenk entfernen">✕</button></div>
            {drivable && <div className="asm-drive">
              <input type="range" min={lo} max={hi} step={(hi - lo) / 200} value={cur} data-testid={`joint-slider-${j.id}`} onChange={(e) => setDrive({ ...drive, [j.id]: Number(e.target.value) })} />
              <span data-testid={`joint-val-${j.id}`}>{Number(cur).toFixed(2)} {j.type === "revolute" ? "°" : "mm"}</span>
              <button className="mini" data-testid={`joint-save-${j.id}`} disabled={drive[j.id] == null} onClick={async () => { if (await props.commit([{ op: "set_joint_value", id: j.id, value: Math.round(drive[j.id] * 1e6) / 1e6 }], `Gelenk ${j.id} auf ${drive[j.id].toFixed(2)}`)) reset(); }}>Stellung speichern</button>
            </div>}
            {props.build?.joints?.[j.id] != null && !drivable && <div className="muted small">Wert {props.build.joints[j.id]}</div>}
          </div>
        );
      })}
      {stops.length > 0 && <div className="warnbox" data-testid="joint-stops">{stops.map((s) => s.message).join(" · ")}</div>}
      <div className="btnrow">
        <button data-testid="asm-add-joint" onClick={() => setForm("joint")} disabled={props.model.parts.length < 1}>+ Gelenk</button>
        <button data-testid="asm-add-instance" onClick={() => setForm("instance")}>+ Instanz</button>
        <button data-testid="asm-add-group" onClick={() => setForm("group")}>+ Baugruppe</button>
        <button data-testid="asm-add-motion" onClick={() => setForm("motion")} disabled={!joints.some((j) => j.type !== "fixed" && !j.coupled)}>+ Bewegung</button>
        {(Object.keys(drive).length > 0 || res) && <button onClick={reset}>Montagelage zeigen</button>}
      </div>
      {form && <AsmForm kind={form} model={props.model} placeable={placeable} allIds={allIds} commit={props.commit} onDone={(id) => { setForm(null); if (form === "motion" && id) setMotion(id); }} />}

      {(instances.length > 0 || groups.length > 0) && <>
        <div className="panel-h">Instanzen und Baugruppen</div>
        {instances.map((i) => <div key={i.id} className="asm-item" data-testid={`inst-${i.id}`}>{i.label ?? i.id} <span className="muted">Instanz von {i.part} bei {(i.pose?.translation ?? [0, 0, 0]).join(" / ")}</span> <button className="mini" onClick={() => remove("instance", i.id)} aria-label="Instanz entfernen">✕</button></div>)}
        {groups.map((g) => <div key={g.id} className="asm-item" data-testid={`group-${g.id}`}>{g.label} <span className="muted">{g.members.join(", ")} · Bezugssystem {(g.pose?.translation ?? [0, 0, 0]).join(" / ")}{g.pose?.rotation ? `, Drehung ${g.pose.rotation.join("/")}°` : ""}</span> <button className="mini" onClick={() => remove("group", g.id)} aria-label="Baugruppe entfernen">✕</button></div>)}
      </>}

      <div className="panel-h">Bewegung und Abstand</div>
      {motions.length === 0 ? <p className="muted small">Keine Bewegung angelegt.</p> : <>
        <Row label="Bewegung"><select data-testid="motion-select" value={motion} onChange={(e) => { setMotion(e.target.value); setRes(null); }}>
          {motions.map((m) => <option key={m.id} value={m.id}>{m.label ?? m.id}: {m.joint} {m.start} → {m.end}{m.return_stroke === false ? "" : " → zurück"}</option>)}</select>
          <button className="mini" onClick={() => remove("motion", motion)} aria-label="Bewegung entfernen">✕</button></Row>
        <div className="btnrow"><button className="primary" data-testid="motion-analyze" disabled={busy || !motion} onClick={analyze}>{busy ? "Prüfe Bewegungsweg…" : "Bewegungsweg prüfen"}</button></div>
      </>}
      {res && <div data-testid="motion-result">
        <DistanceChart res={res} frame={frame} onPick={(i) => { setPlaying(false); setFrame(i); }} />
        <div className="asm-player">
          <button data-testid="motion-start" onClick={() => { setPlaying(false); setFrame(0); }} title="Zum Anfang">⏮</button>
          <button data-testid="motion-back" onClick={() => { setPlaying(false); setFrame(Math.max(0, frame - 1)); }} title="Einzelschritt zurück">◀︎|</button>
          <button data-testid="motion-play" onClick={() => setPlaying(!playing)}>{playing ? "⏸ Pause" : "▶ Abspielen"}</button>
          <button data-testid="motion-step" onClick={() => { setPlaying(false); setFrame(Math.min(frames.length - 1, frame + 1)); }} title="Einzelschritt vor">|▶︎</button>
          <label><input type="checkbox" checked={slow} data-testid="motion-slow" onChange={(e) => setSlow(e.target.checked)} /> Zeitlupe ¼</label>
          <label><input type="checkbox" checked={dir < 0} data-testid="motion-reverse" onChange={(e) => setDir(e.target.checked ? -1 : 1)} /> Rücklauf</label>
        </div>
        {f && <div className="small" data-testid="motion-frame">Stellung {frame + 1}/{frames.length} · {f.phase} · {res.joint} = <b>{f.q} {res.unit}</b> · kleinster Abstand <b data-testid="motion-dist">{f.min_distance.toFixed(3)} mm</b> ({f.min_pair.join(" ↔ ")})
          {f.collision && <span className="bad" data-testid="motion-collision"> · Kollision {f.overlap != null ? `${f.overlap.toFixed(3)} mm³` : ""}</span>}
          {f.stops?.length > 0 && <span className="bad"> · {f.stops[0].message}</span>}
          {res.spring_force && <span> · Federkraft {res.spring_force[frame].force.toFixed(2)} N</span>}</div>}
        <div className="asm-summary small">
          {res.first_collision ? <div className="bad" data-testid="motion-first-collision">Erste Kollision bei {res.first_collision.q} {res.unit} ({res.first_collision.phase}): {res.first_collision.pair.join(" ↔ ")} – <button className="linkbtn" onClick={() => setFrame(res.first_collision.index)}>zeigen</button></div>
            : <div className="good" data-testid="motion-free">Keine Kollision über den ganzen Weg{res.frames.some((x: any) => x.phase === "zurück") ? " inkl. Rückhub" : ""}.</div>}
          <div>Kleinster Abstand {res.min.min_distance.toFixed(3)} mm bei {res.min.q} {res.unit} ({res.min.min_pair.join(" ↔ ")}).</div>
          {res.narrow && <div data-testid="motion-narrow">{res.narrow.message} – <button className="linkbtn" onClick={() => setFrame(res.narrow.index)}>zeigen</button></div>}
          {res.stop && <div className="bad">Anschlag: {res.stop.message}</div>}
          <div className="muted">Bewegt: {res.moving.join(", ")} · Paare: {res.pairs.map((p: string[]) => p.join("↔")).join(", ")}</div>
          {res.contact_pairs?.length > 0 && <div className="muted" data-testid="motion-contact">In Dauerberührung (Gleitkontakt, nicht in der Kurve): {res.contact_pairs.map((p: string[]) => p.join("↔")).join(", ")}</div>}
          <div className="muted">{res.method}. Gültig für die Geometrie dieser Revision.</div>
        </div>
      </div>}
      <Errors errors={errors} />
    </div>
  );
}

function DistanceChart(props: { res: any; frame: number; onPick: (i: number) => void }) {
  const fr: any[] = props.res.frames;
  const W = 300, H = 110, pad = 22;
  const max = Math.max(1e-6, ...fr.map((f) => f.min_distance));
  const x = (i: number) => pad + (i / Math.max(1, fr.length - 1)) * (W - pad - 6);
  const y = (d: number) => H - 14 - (d / max) * (H - 26);
  const pts = useMemo(() => fr.map((f, i) => `${x(i).toFixed(1)},${y(f.min_distance).toFixed(1)}`).join(" "), [props.res]);
  const turn = fr.findIndex((f) => f.phase === "zurück");
  return (
    <svg className="distchart" viewBox={`0 0 ${W} ${H}`} data-testid="motion-chart" role="img" aria-label="Kleinster Abstand über den Bewegungsweg"
      onClick={(e) => { const r = (e.currentTarget as SVGSVGElement).getBoundingClientRect(); const px = ((e.clientX - r.left) / r.width) * W; props.onPick(Math.max(0, Math.min(fr.length - 1, Math.round(((px - pad) / (W - pad - 6)) * (fr.length - 1))))); }}>
      <line x1={pad} y1={H - 14} x2={W - 6} y2={H - 14} className="axis" />
      <line x1={pad} y1={8} x2={pad} y2={H - 14} className="axis" />
      <text x={2} y={12} className="lbl">{max.toFixed(1)}</text><text x={8} y={H - 14} className="lbl">0</text>
      <text x={pad} y={H - 2} className="lbl">mm · Stellung →</text>
      {turn > 0 && <line x1={x(turn - 0.5)} y1={8} x2={x(turn - 0.5)} y2={H - 14} className="turn" />}
      <polyline points={pts} className="curve" />
      {fr.map((f, i) => f.collision ? <circle key={i} cx={x(i)} cy={y(f.min_distance)} r={2.6} className="coll" /> : null)}
      {props.res.narrow && <circle cx={x(props.res.narrow.index)} cy={y(props.res.narrow.distance)} r={3.5} className="narrow" />}
      <line x1={x(props.frame)} y1={8} x2={x(props.frame)} y2={H - 14} className="cursor" />
    </svg>
  );
}

function AsmForm(props: { kind: "joint" | "instance" | "group" | "motion"; model: any; placeable: string[]; allIds: string[]; commit: Commit; onDone: (id?: string) => void }) {
  const parts = props.model.parts;
  const joints: any[] = props.model.assembly?.joints ?? [];
  const [id, setId] = useState(newId(props.kind === "joint" ? "gelenk" : props.kind === "instance" ? "instanz" : props.kind === "group" ? "gruppe" : "bewegung", props.allIds));
  const [type, setType] = useState("revolute");
  const [parent, setParent] = useState("");
  const [child, setChild] = useState(props.placeable[1] ?? props.placeable[0] ?? "");
  const [axis, setAxis] = useState("Z");
  const [origin, setOrigin] = useState([0, 0, 0]);
  const [lim, setLim] = useState(false);
  const [mn, setMn] = useState(-90), [mx, setMx] = useState(90);
  const [cpl, setCpl] = useState(""), [ratio, setRatio] = useState(1);
  const [k, setK] = useState(0);
  const [part, setPart] = useState(parts[0]?.id ?? "");
  const [tr, setTr] = useState([0, 0, 0]);
  const [rot, setRot] = useState([0, 0, 0]);
  const [label, setLabel] = useState("Baugruppe");
  const [members, setMembers] = useState<string[]>([]);
  const drivable = joints.filter((j) => j.type !== "fixed" && !j.coupled);
  const [mj, setMj] = useState(drivable[0]?.id ?? "");
  const [ms, setMs] = useState(0), [me, setMe] = useState(90), [steps, setSteps] = useState(40), [ret, setRet] = useState(true);
  const ok = async () => {
    let item: any, kind = props.kind;
    if (kind === "joint") {
      item = { id, type, child, axis, origin };
      if (parent) item.parent = parent;
      if (lim && type !== "fixed") { item.min = mn; item.max = mx; }
      if (cpl && type !== "fixed") item.coupled = { joint: cpl, ratio };
      if (k > 0 && type === "prismatic") item.spring = { k, free: 0 };
    } else if (kind === "instance") item = { id, part, pose: { translation: tr, rotation: rot } };
    else if (kind === "group") item = { id, label, members, pose: { translation: tr, rotation: rot } };
    else item = { id, joint: mj, start: ms, end: me, steps, return_stroke: ret };
    if (await props.commit([{ op: "set_assembly_item", kind, item }], `${kind === "joint" ? "Gelenk" : kind === "instance" ? "Instanz" : kind === "group" ? "Baugruppe" : "Bewegung"} ${id} angelegt`)) props.onDone(id);
  };
  return (
    <div className="asm-form" data-testid={`asm-form-${props.kind}`}>
      <Row label="ID"><input value={id} onChange={(e) => setId(e.target.value)} data-testid="asm-id" /></Row>
      {props.kind === "joint" && <>
        <Row label="Art"><select value={type} onChange={(e) => setType(e.target.value)} data-testid="asm-joint-type"><option value="revolute">Drehgelenk</option><option value="prismatic">Lineargelenk</option><option value="fixed">starr</option></select></Row>
        <Row label="Eltern"><select value={parent} onChange={(e) => setParent(e.target.value)} data-testid="asm-parent"><option value="">Welt (fest)</option>{props.placeable.map((x) => <option key={x}>{x}</option>)}</select></Row>
        <Row label="Kind (bewegt)"><select value={child} onChange={(e) => setChild(e.target.value)} data-testid="asm-child">{props.placeable.map((x) => <option key={x}>{x}</option>)}</select></Row>
        {type !== "fixed" && <>
          <Row label="Achse"><select value={axis} onChange={(e) => setAxis(e.target.value)} data-testid="asm-axis">{AXES.map((x) => <option key={x}>{x}</option>)}</select></Row>
          {type === "revolute" && <Row label="Drehpunkt" hint="In Montagelage (Welt)"><Vec3Field value={origin} onChange={setOrigin} testid="asm-origin" /></Row>}
          <Row label="Anschläge"><label><input type="checkbox" checked={lim} onChange={(e) => setLim(e.target.checked)} data-testid="asm-limits" /> verwenden</label></Row>
          {lim && <><Row label="min"><NumField value={mn} onCommit={setMn} testid="asm-min" /></Row><Row label="max"><NumField value={mx} onCommit={setMx} testid="asm-max" /></Row></>}
          <Row label="Gekoppelt an"><select value={cpl} onChange={(e) => setCpl(e.target.value)}><option value="">— nicht gekoppelt —</option>{joints.filter((j) => j.type !== "fixed").map((j) => <option key={j.id}>{j.id}</option>)}</select></Row>
          {cpl && <Row label="Übersetzung" hint="Wert = Übersetzung × Wert des anderen Gelenks"><NumField value={ratio} onCommit={setRatio} /></Row>}
          {type === "prismatic" && <Row label="Federrate" hint="0 = keine Feder; F = k · Weg"><NumField value={k} onCommit={setK} min={0} unit="N/mm" /></Row>}
        </>}
      </>}
      {props.kind === "instance" && <Row label="Teil"><select value={part} onChange={(e) => setPart(e.target.value)} data-testid="asm-inst-part">{parts.map((p: any) => <option key={p.id} value={p.id}>{p.label}</option>)}</select></Row>}
      {props.kind === "group" && <>
        <Row label="Bezeichnung"><input value={label} onChange={(e) => setLabel(e.target.value)} /></Row>
        <Row label="Mitglieder"><span className="chkgrid">{props.placeable.map((x) => <label key={x}><input type="checkbox" checked={members.includes(x)} onChange={(e) => setMembers(e.target.checked ? [...members, x] : members.filter((y) => y !== x))} /> {x}</label>)}</span></Row>
      </>}
      {(props.kind === "instance" || props.kind === "group") && <>
        <Row label="Verschiebung"><Vec3Field value={tr} onChange={setTr} testid="asm-tr" /></Row>
        <Row label="Drehung (°)"><Vec3Field value={rot} onChange={setRot} /></Row>
      </>}
      {props.kind === "motion" && <>
        <Row label="Gelenk"><select value={mj} onChange={(e) => setMj(e.target.value)} data-testid="asm-motion-joint">{drivable.map((j) => <option key={j.id}>{j.id}</option>)}</select></Row>
        <Row label="Start"><NumField value={ms} onCommit={setMs} testid="asm-start" /></Row>
        <Row label="Ende"><NumField value={me} onCommit={setMe} testid="asm-end" /></Row>
        <Row label="Stellungen"><NumField value={steps} onCommit={(v) => setSteps(Math.round(v))} min={2} max={400} /></Row>
        <Row label="Rückhub"><label><input type="checkbox" checked={ret} onChange={(e) => setRet(e.target.checked)} /> mitprüfen</label></Row>
      </>}
      <div className="btnrow"><button onClick={() => props.onDone()}>Abbrechen</button><button className="primary" data-testid="asm-ok" onClick={ok}>Anlegen</button></div>
    </div>
  );
}
