import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { api, ApiFailure, type ApiError } from "./api";
import { ViewerCore, type BuildData, type Pick, type Section } from "./viewer/core";
import { ParamList, Properties, Report, Timeline, Tree, type Selection } from "./components/Panels";
import { AddParamDialog, DuplicateDialog, EdgeOpDialog, ExtrudeDialog, HoleDialog, MoveDialog, PrimitiveDialog } from "./components/Tools";
import { ImportDialog, LibraryDialog } from "./components/Library";
import { LearningDialog } from "./components/Learning";
import { AuswirkungDialog, LoesungenDialog } from "./components/Loesungen";
import { MakerWorldDialog } from "./components/MakerWorld";
import { RefRepairDialog, type Pending } from "./components/RefRepair";
import { SplitDialog } from "./components/Split";
import { loadSm, SpaceMouseDialog, useSpaceMouse } from "./components/SpaceMouse";
import type { GeistoMode } from "./components/Geisto";
import { Errors, ExportDialog, NotesDialog, Palette, PinDialog, ProjectDialog, ProposalPanel, SettingsDialog, StartScreen, TestfitDialog, VariantDialog, VersionsDialog } from "./components/Project";
import { fmt } from "./util";
import { SketchEditor } from "./components/Sketch";
import { AssemblyPanel } from "./components/Motion";
import { MirrorDialog, PatternDialog, ShellDialog, SweepLoftDialog } from "./components/Features";
import { GeistoPanel } from "./components/Geisto";
import { CHECK_COLORS, FEATURE_COLORS, PrintPanel, type PrintViewState } from "./components/Print";
import { TestsPanel } from "./components/Druckplan";
import { Pruefstand } from "./components/Pruefstand";
import { DatenbankDialog } from "./components/Datenbank";

type DialogState =
  | null | { t: "project"; mode: "open" | "new"; template?: string } | { t: "primitive"; kind: "box" | "cylinder" }
  | { t: "extrude" } | { t: "hole" } | { t: "edgeop"; op: "fillet" | "chamfer"; part: string; selector: any } | { t: "move" }
  | { t: "dup" } | { t: "param" } | { t: "export" } | { t: "testfit" } | { t: "settings" } | { t: "notes"; pick?: Pick } | { t: "learning" } | { t: "refrepair" } | { t: "split" } | { t: "variant" } | { t: "versions" } | { t: "library" } | { t: "datenbank" } | { t: "import" } | { t: "loesungen"; start?: string } | { t: "auswirkung" } | { t: "makerworld"; start?: string }
  | { t: "pin"; pick: Pick } | { t: "palette" } | { t: "help" }
  | { t: "sketch"; edit?: { part: string; feature: string } | null; pick?: Pick | null }
  | { t: "shell"; pick?: Pick | null } | { t: "pattern" } | { t: "mirror" } | { t: "sweep" } | { t: "loft" };

declare global { interface Window { __cad?: any } }

/** Abfrageabstand für externe Änderungen im aktiven Fenster (Ziel: neue Vorschläge nach höchstens 5 s). */
const POLL_MS = 1500;

export default function App() {
  const [srv, setSrv] = useState<any>(null);
  const [build, setBuild] = useState<BuildData | null>(null);
  const [previewBuild, setPreviewBuild] = useState<BuildData | null>(null);
  const [previewErr, setPreviewErr] = useState<ApiError[]>([]);
  const [report, setReport] = useState<any>(null);
  const [reportStale, setReportStale] = useState(true);
  const [reportOpen, setReportOpen] = useState(false);
  const [standOpen, setStandOpen] = useState(false);
  const [pinStatus, setPinStatus] = useState<Record<string, any>>({});
  const [sel, setSel] = useState<Selection>({});
  const [failedRef, setFailedRef] = useState<Pending | null>(null);
  const [layout, setLayoutState] = useState<Layout>(() => loadLayout());
  const setLayout = (l: Layout) => { setLayoutState(l); try { localStorage.setItem("kf.layout", JSON.stringify(l)); } catch { /* privat */ } };
  const dragSplit = (side: "left" | "right") => (e: React.MouseEvent) => {
    e.preventDefault();
    const x0 = e.clientX, w0 = layout[side];
    const mv = (ev: MouseEvent) => setLayoutState((l) => ({ ...l, [side]: Math.max(180, Math.min(620, w0 + (side === "left" ? ev.clientX - x0 : x0 - ev.clientX))) }));
    const up = () => { window.removeEventListener("mousemove", mv); window.removeEventListener("mouseup", up); setLayoutState((l) => { try { localStorage.setItem("kf.layout", JSON.stringify(l)); } catch { /* privat */ } return l; }); };
    window.addEventListener("mousemove", mv); window.addEventListener("mouseup", up);
  };
  const [keymap, setKeymapState] = useState<Record<string, string>>(() => loadKeymap());
  const setKeymap = (m: Record<string, string>) => { setKeymapState(m); try { localStorage.setItem("kf.keymap", JSON.stringify(m)); } catch { /* privat */ } };
  const [hidden, setHidden] = useState<Set<string>>(new Set());
  const [isolatePrev, setIsolatePrev] = useState<Set<string> | null>(null);
  const [mode, setMode] = useState<"assembly" | "print">("assembly");
  const [smSettings, setSmSettings] = useState(loadSm);
  const [smOpen, setSmOpen] = useState(false);
  const [section, setSection] = useState<Section>({ enabled: false, axis: "Z", offset: 12, flip: false });
  const [tool, setTool] = useState<null | "measure" | "pin">(null);
  const [locDismissed, setLocDismissed] = useState<string | null>(null);
  const [measure, setMeasure] = useState<{ picks: Pick[]; result?: any; error?: ApiError[] }>({ picks: [] });
  const [dialog, setDialog] = useState<DialogState>(null);
  const [errors, setErrors] = useState<ApiError[]>([]);
  const [info, setInfo] = useState<string>("");
  // MakerWorld-Radar: fällige Quellen laut eigenem Zeitplan melden (nur solange die App läuft; es wird nichts abgerufen)
  useEffect(() => {
    let gemeldet = "";
    const pruefe = () => api.get("/api/mw").then((d: any) => {
      const f = (d.faellig ?? []).map((x: any) => x.name).join(", ");
      if (d.einstellungen?.benachrichtigen && f && f !== gemeldet) { gemeldet = f; setInfo(`MakerWorld-Radar: fällig zur Durchsicht – ${f}`); }
    }).catch(() => undefined);
    const t0 = setTimeout(pruefe, 4000);
    const t = setInterval(pruefe, 10 * 60 * 1000);
    return () => { clearTimeout(t0); clearInterval(t); };
  }, []);
  const [busy, setBusy] = useState(false);
  const [lastMs, setLastMs] = useState<number | null>(null);
  const [activeProp, setActiveProp] = useState<string | null>(null);
  const [diff, setDiff] = useState<any>(null);
  const [showAfter, setShowAfter] = useState(false);
  const [propBuild, setPropBuild] = useState<BuildData | null>(null);
  const [propErrors, setPropErrors] = useState<ApiError[]>([]);
  const [ctx, setCtx] = useState<null | { x: number; y: number; pick: Pick | null }>(null);
  const [hover, setHover] = useState<Pick | null>(null);
  const [rightTab, setRightTab] = useState<"props" | "print" | "geisto" | "asm" | "tests">("props");
  const [printView, setPrintView] = useState<PrintViewState | null>(null);
  const viewerEl = useRef<HTMLDivElement>(null);
  const [tasks, setTasks] = useState<any>(null);
  const [printStat, setPrintStat] = useState<any>(null);
  const [display, setDisplay] = useState<{ edges: boolean; shadows: boolean; neutral: boolean }>(() => {
    try { return { edges: true, shadows: true, neutral: false, ...JSON.parse(localStorage.getItem("kf.display") ?? "{}") }; } catch { return { edges: true, shadows: true, neutral: false }; }
  });
  const mouse = useRef<{ x: number; y: number; over: boolean }>({ x: 0, y: 0, over: false });
  const [quickAsk, setQuickAsk] = useState<{ x: number; y: number; pick: Pick | null } | null>(null);
  const [quick, setQuick] = useState<{ prompt: string; cursor: any; n: number } | null>(null);
  const [geistoMode, setGeistoModeState] = useState<GeistoMode>(() => { try { return (localStorage.getItem("kf.geisto") as GeistoMode) || "assistiert"; } catch { return "assistiert"; } });
  const setGeistoMode = (m: GeistoMode) => { setGeistoModeState(m); try { localStorage.setItem("kf.geisto", m); } catch { /* privat */ } };
  useEffect(() => {
    const mv = (e: MouseEvent) => { mouse.current = { x: e.clientX, y: e.clientY, over: !!viewerEl.current?.contains(e.target as Node) }; };
    window.addEventListener("mousemove", mv);
    return () => window.removeEventListener("mousemove", mv);
  }, []);
  const viewer = useRef<ViewerCore | null>(null);
  const sm = useSpaceMouse(() => viewer.current, smSettings);
  const seq = useRef({ build: 0, preview: 0, report: 0, diff: 0 });

  const model = srv?.model ?? null;
  const revision: string | null = model ? srv?.revision ?? build?.revision ?? null : null;
  // immer die aktuelle Revision, auch für verzögerte Aufrufe (Timer, späte Antworten)
  const revisionRef = useRef<string | null>(null);
  revisionRef.current = revision;
  const changesRef = useRef<{ revision?: string; proposals?: string; annotations?: string } | null>(null);
  const activity = useRef(0); // laufende eigene Übernahme/Neuladen: Abfrage setzt aus (kein doppelter Neuaufbau)

  // ------------------------------------------------------------ Laden
  const loadReport = useCallback(async () => {
    const my = ++seq.current.report;
    setReportStale(true);
    try { const r = await api.get("/api/report"); if (my === seq.current.report) { setReport(r); setReportStale(false); } }
    catch (e) { if (e instanceof ApiFailure && my === seq.current.report) setReport({ checks: [], summary: {}, error: e.errors }); }
  }, []);

  const [buildFail, setBuildFail] = useState<{ revision: string; codes: string[]; message: string } | null>(null);
  const refresh = useCallback(async () => {
    activity.current++;
    try {
      const env = await fetch("/api/state", { credentials: "same-origin" }).then((r) => r.json());
      if (!env.ok) { setErrors(env.errors); return; }
      changesRef.current = env.data.changes ?? null;
      revisionRef.current = env.data.model ? env.revision ?? null : null;
      setSrv({ ...env.data, revision: env.revision });
      if (!env.data.model) { setBuild(null); return; }
      const my = ++seq.current.build;
      const t0 = performance.now();
      let b: BuildData;
      try {
        b = await api.get<BuildData>("/api/build");
      } catch (e) {
        // ARCH-04: Neuaufbau gescheitert (Zeitlimit, Absturz, Speicher) – die letzte gültige Ansicht bleibt stehen, mit Hinweis
        if (my === seq.current.build && e instanceof ApiFailure) setBuildFail({ revision: env.revision, codes: e.errors.map((x) => x.code), message: e.errors[0]?.message ?? "" });
        throw e;
      }
      if (my !== seq.current.build) return; // veraltetes Ergebnis ersetzt nie das neueste
      setLastMs(Math.round(performance.now() - t0));
      setBuildFail(null);
      setBuild(b);
      loadReport();
      api.get("/api/pins/status").then((r) => setPinStatus(r.pins ?? {})).catch(() => undefined);
    } catch (e) {
      if (e instanceof ApiFailure) setErrors(e.errors);
    } finally { activity.current--; }
  }, [loadReport]);

  useEffect(() => { refresh(); }, [refresh]);

  // Jede Übernahme und jeder Abbruch macht laufende Vorschauen ungültig: eine späte Antwort (auch ein Fehler)
  // darf danach nicht mehr erscheinen.
  const dropPreview = useCallback(() => {
    ++seq.current.preview;
    setPreviewBuild(null);
    setPreviewErr([]);
  }, []);

  const commit = useCallback(async (cmds: any[], summary: string): Promise<boolean> => {
    const base = revisionRef.current;
    if (!base) return false;
    dropPreview();
    setBusy(true);
    setErrors([]);
    activity.current++;
    try {
      await api.post("/api/commands", { base_revision: base, commands: cmds, summary });
      dropPreview();
      setFailedRef(null);
      await refresh();
      return true;
    } catch (e) {
      if (e instanceof ApiFailure) {
        setErrors(e.errors);
        const ref = e.errors.find((x) => x.code === "REFERENCE_UNRESOLVED" && (x.ids?.length ?? 0) >= 2);
        setFailedRef(ref ? { cmds, summary, part: ref.ids![0], feature: ref.ids![1] } : null);
      }
      return false;
    } finally { activity.current--; setBusy(false); }
  }, [refresh, dropPreview]);

  const preview = useCallback(async (cmds: any[] | null) => {
    const my = ++seq.current.preview;
    const base = revisionRef.current;
    if (!cmds || !base) { setPreviewBuild(null); setPreviewErr([]); return; }
    // nur das Ergebnis des neuesten Auftrags auf der noch aktuellen Revision zählt
    const current = () => my === seq.current.preview && base === revisionRef.current;
    try {
      const b = await api.post<BuildData>("/api/preview", { base_revision: base, commands: cmds, quality: "preview" });
      if (current()) { setPreviewBuild(b); setPreviewErr([]); }
    } catch (e) {
      if (!(e instanceof ApiFailure) || !current()) return;
      if (e.errors.some((x) => x.code === "SUPERSEDED" || x.code === "REVISION_CONFLICT")) return; // überholt, kein aktueller Fehler
      setPreviewBuild(null); setPreviewErr(e.errors);
    }
  }, []);

  // ------------------------------------------------------------ Externe Änderungen (cad-cli) ohne F5
  // Schlanke Abfrage im aktiven Fenster: nur Dateistempel. Neue Vorschläge/Pins -> nur diese Listen laden
  // (keine Geometrie). Andere Revision (z. B. zweiter Tab) -> normaler Neuaufbau. Nichts wird angenommen.
  const pollChanges = useCallback(async () => {
    if (document.visibilityState !== "visible" || !changesRef.current || activity.current > 0) return;
    let c: any;
    try { c = await api.get("/api/changes"); } catch { return; }
    if (c && c.project !== null) { setTasks(c.tasks ?? null); setPrintStat(c.print ?? null); }
    const known = changesRef.current;
    if (!known || !c || c.project === null || activity.current > 0) return;
    if (c.revision !== known.revision) { changesRef.current = c; await refresh(); return; }
    if (c.proposals === known.proposals && c.annotations === known.annotations) return;
    try {
      const env = await fetch("/api/state", { credentials: "same-origin" }).then((r) => r.json());
      if (!env.ok || env.revision !== revisionRef.current) { await refresh(); return; }
      changesRef.current = env.data.changes ?? c;
      setSrv((s: any) => (s ? { ...s, proposals: env.data.proposals, annotations: env.data.annotations, history: env.data.history } : s));
    } catch { /* nächste Abfrage versucht es erneut */ }
  }, [refresh]);

  useEffect(() => {
    if (!model) return;
    const id = window.setInterval(pollChanges, POLL_MS);
    const now = () => { if (document.visibilityState === "visible") pollChanges(); };
    document.addEventListener("visibilitychange", now);
    window.addEventListener("focus", now);
    return () => { window.clearInterval(id); document.removeEventListener("visibilitychange", now); window.removeEventListener("focus", now); };
  }, [model != null, pollChanges]);

  // Vorschlag prüfen
  useEffect(() => {
    if (!activeProp) { setDiff(null); setPropBuild(null); setShowAfter(false); return; }
    const my = ++seq.current.diff;
    setPropErrors([]);
    api.get(`/api/diff?proposal=${encodeURIComponent(activeProp)}`).then((d) => { if (my === seq.current.diff) setDiff(d); }).catch((e) => e instanceof ApiFailure && setPropErrors(e.errors));
    api.get<BuildData>(`/api/build?proposal=${encodeURIComponent(activeProp)}`).then((b) => { if (my === seq.current.diff) setPropBuild(b); }).catch(() => setPropBuild(null));
  }, [activeProp, revision]);

  const shown: BuildData | null = activeProp && showAfter && propBuild ? propBuild : previewBuild ?? build;
  const shownModel = useMemo(() => model, [model]);
  const [explode, setExplode] = useState(0);
  const highlight = useMemo(() => {
    if (activeProp && showAfter && diff) return new Set<string>(diff.parts.filter((p: any) => p.change !== "unchanged").map((p: any) => p.id));
    return new Set<string>();
  }, [activeProp, showAfter, diff]);

  // ------------------------------------------------------------ Viewer
  const onPick = useRef<(p: Pick | null, ev: PointerEvent) => void>(() => undefined);
  const onContext = useRef<(p: Pick | null, x: number, y: number) => void>(() => undefined);
  const onPinClick = useRef<(id: string) => void>(() => undefined);
  useEffect(() => {
    if (!viewerEl.current || viewer.current) return;
    const v = new ViewerCore(viewerEl.current, {
      onPick: (p, ev) => onPick.current(p, ev), onHover: (p) => setHover(p),
      onContext: (p, x, y) => onContext.current(p, x, y), onPinClick: (id) => onPinClick.current(id),
    });
    viewer.current = v;
    window.__cad = { viewer: v, stats: v.stats };
    v.setDisplay(display);
    return () => { v.dispose(); viewer.current = null; };
  }, [model != null]);

  useEffect(() => {
    if (!viewer.current || !shownModel) return;
    viewer.current.setParts(shown, {
      mode, hidden, highlight,
      parts: shownModel.parts.map((p: any) => ({ id: p.id, color: p.color ?? "#8899aa", role: p.role ?? "print" }))
        .concat((shownModel.assembly?.instances ?? []).filter((i: any) => !hidden.has(i.part)).map((i: any) => { const bp = shownModel.parts.find((p: any) => p.id === i.part); return { id: i.id, of: i.part, color: bp?.color ?? "#8899aa", role: bp?.role ?? "print" }; }))
        .concat(activeProp && showAfter && propBuild ? Object.keys(propBuild.parts).filter((k) => !shownModel.parts.some((p: any) => p.id === k)).map((k) => ({ id: k, color: "#c9a227", role: "print" as const })) : []),
    });
  }, [shown, mode, hidden, highlight, shownModel, activeProp, showAfter, propBuild]);

  useEffect(() => { viewer.current?.setSection(section); }, [section]);

  // A-12: Ziehgriffe am Quader des gewählten Teils. Ziehen = Live-Vorschau, Loslassen = ein Undo-Schritt, Esc = nichts.
  // Ist das Maß an einen Parameter gebunden, ändert der Griff den Parameter (alle abhängigen Maße folgen).
  const [handleTip, setHandleTip] = useState<{ x: number; y: number; text: string } | null>(null);
  useEffect(() => {
    const v = viewer.current;
    if (!v) return;
    const clear = () => v.setHandles(null, [], 0, null);
    const part = model?.parts.find((p: any) => p.id === sel.part);
    if (!part || srv?.project?.read_only || tool || activeProp || previewBuild && !handleTip) { if (!handleTip) clear(); return; }
    const feat = (sel.feature && part.features.find((f: any) => f.id === sel.feature)) || part.features[0];
    if (!feat || !["box", "add_box"].includes(feat.op) || feat.suppressed) { clear(); return; }
    const vals = build?.parameters ?? {};
    const num = (e: any): { v: number; ref: string | null } | null => typeof e === "number" ? { v: e, ref: null }
      : e && typeof e === "object" && typeof e.ref === "string" && typeof vals[e.ref] === "number" ? { v: vals[e.ref], ref: e.ref } : null;
    const size = (feat.size ?? []).map(num), at = (feat.at ?? [0, 0, 0]).map(num);
    if (size.length !== 3 || size.some((x: any) => !x) || at.some((x: any) => !x)) { clear(); return; }
    const S = size.map((x: any) => x.v), A = at.map((x: any) => x.v);
    const names = ["X", "Y", "Z"];
    const handles = [0, 1, 2].map((i) => {
      const pos = [A[0] + S[0] / 2, A[1] + S[1] / 2, A[2] + S[2] / 2]; pos[i] = A[i] + S[i];
      const dir = [0, 0, 0]; dir[i] = 1;
      return { id: String(i), pos, dir };
    });
    const cmdsFor = (i: number, d: number) => {
      const nv = Math.max(0.1, Number((S[i] + d).toFixed(3)));
      if (size[i].ref) return { cmds: [{ op: "set_parameter", id: size[i].ref, value: nv }], label: `${size[i].ref} = ${fmt(nv)} mm` };
      const ns = feat.size.map((x: any, k: number) => (k === i ? nv : x));
      return { cmds: [{ op: "update_feature", part: part.id, id: feat.id, set: { size: ns } }], label: `${part.label ?? part.id} ${names[i]} = ${fmt(nv)} mm` };
    };
    v.setHandles(part.id, handles, Math.max(2, Math.min(12, Math.hypot(S[0], S[1], S[2]) * 0.08)), (id, d, done, x, y) => {
      const i = Number(id);
      if (!done) { const r = cmdsFor(i, d ?? 0); preview(r.cmds); setHandleTip({ x, y, text: `${r.label} (${(d ?? 0) >= 0 ? "+" : ""}${fmt(d ?? 0)})` }); return; }
      setHandleTip(null);
      preview(null);
      if (d == null || d === 0) { setInfo(d == null ? "Ziehen abgebrochen – nichts übernommen" : ""); return; }
      const r = cmdsFor(i, d);
      commit(r.cmds, r.label);
    });
  }, [model, sel.part, sel.feature, build, tool, activeProp, srv?.project?.read_only, shown]);

  // Drucken: Prüf-Overlay auf den angezeigten Teilen (nach jedem Neuaufbau erneut), Schichtansicht
  useEffect(() => {
    const v = viewer.current;
    if (!v) return;
    const pv = rightTab === "print" ? printView : null;
    v.setPrintOverlay(pv?.overlay && mode === "print" && !previewBuild && !(activeProp && showAfter) ? pv.overlay : null, CHECK_COLORS, pv?.overlayCats ?? new Set());
    v.setLayerView(pv?.layer ?? null, FEATURE_COLORS, pv?.layerFeatures ?? new Set(), pv?.bed ?? null, !!pv?.fitLayer);
  }, [printView, rightTab, shown, mode, previewBuild, activeProp, showAfter]);

  useEffect(() => {
    const v = viewer.current;
    if (!v) return;
    const items: any[] = [];
    if (sel.part && sel.entity) items.push({ part: sel.part, kind: sel.entity.kind, index: sel.entity.index });
    for (const x of sel.extra ?? []) items.push({ part: x.part, kind: x.kind, index: x.index });
    for (const p of measure.picks) items.push({ part: p.part, kind: p.kind, index: p.index });
    v.setSelection(items);
  }, [sel, measure, shown]);

  // Auswahl für lokale Agenten lesbar machen (nur lesen; Agenten ändern sie nicht)
  const postSelection = () => api.post("/api/ui/selection", { part: sel.part, feature: sel.feature, param: sel.param, pin: sel.pin,
    entity: sel.entity ? { kind: sel.entity.kind, index: sel.entity.index, local_point: sel.entity.localPoint.map((x) => Math.round(x * 100) / 100) } : undefined,
    extra: sel.extra?.length ? sel.extra.map((x) => ({ part: x.part, kind: x.kind, index: x.index, local_point: x.localPoint.map((v) => Math.round(v * 100) / 100) })) : undefined }).catch(() => undefined);
  useEffect(() => {
    if (!model) return;
    const t = setTimeout(postSelection, 250);
    return () => clearTimeout(t);
  }, [sel, model != null]);

  useEffect(() => { viewer.current?.setHover(hover ? { part: hover.part, kind: hover.kind, index: hover.index } : null); }, [hover]);

  useEffect(() => {
    const pins = (srv?.annotations?.pins ?? []).filter((p: any) => !p.resolved);
    viewer.current?.setPins(pins.map((p: any) => ({ id: p.id, part: p.part, point: p.point, stale: !!pinStatus[p.id]?.stale || p.revision !== build?.revision, selected: sel.pin === p.id })));
  }, [srv, pinStatus, sel.pin, shown, build]);

  // ------------------------------------------------------------ Aktionen
  const selectedEdgeOp = async (op: "fillet" | "chamfer") => {
    if (!sel.part || sel.entity?.kind !== "edge") { setErrors([{ code: "NO_SELECTION", path: "", message: "Zuerst eine gerade Kante auswählen" }]); return; }
    try {
      const r = await api.post("/api/selector", { part: sel.part, edge: sel.entity.index });
      setDialog({ t: "edgeop", op, part: sel.part, selector: r.selector });
    } catch (e) { if (e instanceof ApiFailure) setErrors(e.errors); }
  };

  const updateAnn = async (b: any) => {
    try { await api.post("/api/annotations", b); await refresh(); } catch (e) { if (e instanceof ApiFailure) setErrors(e.errors); }
  };

  const copyTask = async (pinId: string) => {
    const pin = srv.annotations.pins.find((p: any) => p.id === pinId);
    const part = model.parts.find((p: any) => p.id === pin.part);
    const text = `Auftrag zu Pin ${pin.id} (Revision ${pin.revision}):\n${pin.comment}\n\nTeil: ${part?.label ?? pin.part} (${pin.part})${pin.feature ? `, Feature ${pin.feature}` : ""}\n` +
      `Lokaler Punkt: (${pin.point.map((x: number) => x.toFixed(3)).join(", ")}) mm, Normale (${pin.normal.map((x: number) => x.toFixed(3)).join(", ")})\n\n` +
      `Bitte zuerst \`cad-cli context --json\` im Projektordner lesen und die Änderung nur als Vorschlag über \`cad-cli propose --file change.json --json\` einreichen. Annahme erfolgt in der Oberfläche.`;
    try { await navigator.clipboard.writeText(text); setInfo("Auftrag in die Zwischenablage kopiert"); }
    catch { window.prompt("Auftrag kopieren:", text); }
    (window as any).__lastTask = text;
  };

  const saveScreenshot = () => {
    const url = viewer.current?.screenshot();
    if (!url) return;
    const a = document.createElement("a");
    a.href = url; a.download = `ansicht-${revision}.png`; a.click();
    setInfo("Screenshot lokal gespeichert. Weitergabe nur durch Sie selbst.");
  };

  const runMeasure = async (picks: Pick[]) => {
    const ref = (p: Pick) => ({ part: p.part, kind: p.kind, index: p.index });
    try {
      const r = await api.post("/api/measure", { a: ref(picks[0]), b: picks[1] ? ref(picks[1]) : null, mode });
      let approx: number | null = null;
      if (picks.length === 2 && (picks[0].approx || picks[1].approx)) {
        const [a, b] = picks;
        approx = Math.hypot(a.point[0] - b.point[0], a.point[1] - b.point[1], a.point[2] - b.point[2]);
      }
      setMeasure({ picks, result: { ...r, approx } });
    } catch (e) { if (e instanceof ApiFailure) setMeasure({ picks, error: e.errors }); }
  };

  onPick.current = (p, ev) => {
    setCtx(null);
    if (tool === "measure") {
      if (!p) return;
      const picks = measure.picks.length >= 2 ? [p] : [...measure.picks, p];
      setMeasure({ picks });
      runMeasure(picks);
      return;
    }
    if (tool === "pin") {
      if (p) setDialog({ t: "pin", pick: p });
      return;
    }
    if (!p) { if (!ev.ctrlKey) setSel({}); return; }
    if ((ev.ctrlKey || ev.shiftKey) && sel.part && sel.entity) {
      // Mehrfachauswahl: weitere Elemente als Kontext (z. B. für Geisto), Hauptauswahl bleibt
      const ex = sel.extra ?? [];
      const same = (x: any) => x.part === p.part && x.kind === p.kind && x.index === p.index;
      if (same({ part: sel.part, ...sel.entity })) return;
      setSel({ ...sel, extra: ex.some(same) ? ex.filter((x) => !same(x)) : [...ex, { part: p.part, kind: p.kind, index: p.index, localPoint: p.localPoint }].slice(-12) });
      return;
    }
    setSel({ part: p.part, entity: { kind: p.kind, index: p.index, point: p.point, localPoint: p.localPoint, approx: p.approx, normal: p.normal, localNormal: p.localNormal } });
  };
  onContext.current = (p, x, y) => {
    if (p) setSel({ part: p.part, entity: { kind: p.kind, index: p.index, point: p.point, localPoint: p.localPoint, approx: p.approx, normal: p.normal, localNormal: p.localNormal } });
    setCtx({ x, y, pick: p });
  };
  onPinClick.current = (id) => setSel({ pin: id });

  const pickFromSel = (): Pick | null => sel.part && sel.entity ? { part: sel.part, ...sel.entity } as any : null;

  const deleteFeature = async () => {
    if (!sel.part || !sel.feature || !revision) return;
    const cmds = [{ op: "remove_feature", part: sel.part, id: sel.feature }];
    // Abhängigkeiten prüfen: Probelauf, ob spätere Schritte danach scheitern
    try {
      const b = await api.post<BuildData>("/api/preview", { base_revision: revision, commands: cmds, quality: "preview" });
      const bad = b.parts[sel.part]?.steps.filter((s: any) => !s.ok) ?? [];
      if (bad.length) {
        setErrors([{ code: "HAS_DEPENDENTS", path: `parts/${sel.part}`, message: `Löschen blockiert: abhängige Schritte scheitern danach: ${bad.map((s: any) => s.id).join(", ")}`, hint: bad.flatMap((s: any) => s.errors.map((e: any) => e.message)).join("; ") }]);
        return;
      }
    } catch (e) { if (e instanceof ApiFailure) { setErrors(e.errors); return; } }
    if (await commit(cmds, `Schritt ${sel.feature} löschen`)) setSel({ part: sel.part });
  };

  const isolate = (id: string) => {
    if (isolatePrev) { setHidden(isolatePrev); setIsolatePrev(null); return; }
    setIsolatePrev(new Set(hidden));
    setHidden(new Set(model.parts.map((p: any) => p.id).filter((x: string) => x !== id)));
  };
  const findingActions = {
    show: (f: any) => {
      const pt = mode === "print" ? f.print_point : f.assembly_point;
      setHidden(new Set(model.parts.map((p: any) => p.id).filter((x: string) => x !== f.part)));
      setSection({ enabled: true, axis: "Z", offset: pt[2] + 0.1, flip: false });
      setSel(f.features.length === 1 ? { part: f.part, feature: f.features[0] } : { part: f.part });
      setTimeout(() => { viewer.current?.setMarker(pt, pt, true); viewer.current?.fitAll(); }, 50);
      setInfo(`Befund ${f.label}: Schicht ${f.layer ?? "?"}, z = ${f.z} mm – Schnitt und Markierung gesetzt, andere Teile ausgeblendet`);
    },
    edit: (part: string, feature: string) => { setSel({ part, feature }); setRightTab("props"); },
    pin: async (f: any, text: string) => {
      await updateAnn({ action: "add_pin", pin: { part: f.part, point: f.local_point, normal: [0, 0, -1], comment: text, camera: viewer.current?.cameraState() } });
      setInfo("Pin mit Befund gesetzt: lokale Agenten sehen ihn als Bitte (Vorschläge nur mit Annahme durch Sie)");
    },
  };
  const toggleHidden = (id: string) => { const h = new Set(hidden); if (h.has(id)) h.delete(id); else h.add(id); setHidden(h); };

  const undo = async () => { try { await api.post("/api/undo"); setPreviewBuild(null); await refresh(); } catch (e) { if (e instanceof ApiFailure) setErrors(e.errors); } };
  const redo = async () => { try { await api.post("/api/redo"); await refresh(); } catch (e) { if (e instanceof ApiFailure) setErrors(e.errors); } };

  const actions: Record<string, () => void> = {
    chamfer: () => selectedEdgeOp("chamfer"), fillet: () => selectedEdgeOp("fillet"),
    extrude: () => setDialog({ t: "extrude" }), hole: () => setDialog({ t: "hole" }),
    sketch: () => setDialog({ t: "sketch", pick: pickFromSel() }),
    shell: () => model?.parts.length && setDialog({ t: "shell", pick: pickFromSel() }),
    pattern: () => model?.parts.length && setDialog({ t: "pattern" }),
    mirror: () => model?.parts.length && setDialog({ t: "mirror" }),
    sweep: () => setDialog({ t: "sweep" }), loft: () => setDialog({ t: "loft" }),
    editSketch: () => sel.part && sel.feature && setDialog({ t: "sketch", edit: { part: sel.part, feature: sel.feature } }),
    move: () => sel.part && setDialog({ t: "move" }), duplicate: () => sel.part && setDialog({ t: "dup" }),
    measure: () => { setTool(tool === "measure" ? null : "measure"); setMeasure({ picks: [] }); },
    pin: () => setTool(tool === "pin" ? null : "pin"),
    deleteFeature,
    deletePart: () => sel.part && window.confirm(`Teil „${sel.part}“ löschen? (Rückgängig mit Strg+Z)`) && commit([{ op: "remove_part", id: sel.part }], `Teil ${sel.part} löschen`).then(() => setSel({})),
  };

  const commands = [
    { id: "new", label: "Neues Projekt", run: () => setDialog({ t: "project", mode: "new" }) },
    { id: "open", label: "Projekt öffnen", run: () => setDialog({ t: "project", mode: "open" }) },
    { id: "box", label: "Quader", run: () => setDialog({ t: "primitive", kind: "box" }), enabled: !!model },
    { id: "cyl", label: "Zylinder", run: () => setDialog({ t: "primitive", kind: "cylinder" }), enabled: !!model },
    { id: "sketch", label: "Skizze (Extrusion/Rotation)", run: actions.sketch, enabled: !!model },
    { id: "shell", label: "Wandung (aushöhlen)", run: actions.shell, enabled: !!model?.parts.length },
    { id: "pattern", label: "Muster (linear/kreisförmig)", run: actions.pattern, enabled: !!model?.parts.length },
    { id: "mirror", label: "Spiegeln", run: actions.mirror, enabled: !!model?.parts.length },
    { id: "sweep", label: "Sweep (Profil entlang Pfad)", run: actions.sweep, enabled: !!model },
    { id: "loft", label: "Loft (Übergang durch Querschnitte)", run: actions.loft, enabled: !!model },
    { id: "extrude", label: "Extrusion", key: keymap.extrude.toUpperCase(), run: actions.extrude, enabled: !!model },
    { id: "hole", label: "Bohrung", run: actions.hole, enabled: !!model?.parts.length },
    { id: "fillet", label: "Rundung", key: keymap.fillet.toUpperCase(), run: actions.fillet, enabled: !!model },
    { id: "chamfer", label: "Fase", key: keymap.chamfer.toUpperCase(), run: actions.chamfer, enabled: !!model },
    { id: "move", label: "Verschieben", key: keymap.move.toUpperCase(), run: actions.move, enabled: !!sel.part },
    { id: "dup", label: "Duplizieren", run: actions.duplicate, enabled: !!sel.part },
    { id: "measure", label: "Messen", key: keymap.measure.toUpperCase(), run: actions.measure, enabled: !!model },
    { id: "pin", label: "Pin setzen", key: keymap.pin.toUpperCase(), run: actions.pin, enabled: !!model },
    { id: "vis", label: "Sichtbarkeit umschalten", key: keymap.vis.toUpperCase(), run: () => sel.part && toggleHidden(sel.part), enabled: !!sel.part },
    { id: "section", label: "Schnittebene ein/aus", run: () => setSection({ ...section, enabled: !section.enabled }), enabled: !!model },
    { id: "param", label: "Parameter anlegen", run: () => setDialog({ t: "param" }), enabled: !!model },
    { id: "check", label: "Prüfen", run: () => { setReportOpen(true); loadReport(); }, enabled: !!model },
    { id: "export", label: "Export", run: () => setDialog({ t: "export" }), enabled: !!model },
    { id: "testfit", label: "Spiel testen (Prüfsatz)", run: () => setDialog({ t: "testfit" }), enabled: !!model },
    { id: "settings", label: "Druckraum und Mindestwand", run: () => setDialog({ t: "settings" }), enabled: !!model },
    { id: "notes", label: "Drucknotizen", run: () => setDialog({ t: "notes" }), enabled: !!model },
    { id: "split", label: "Teil teilen (Druck): Schnittebene, Passstifte, Bauraumprüfung", run: () => setDialog({ t: "split" }), enabled: !!model && !srv?.project?.read_only },
    { id: "learning", label: "Kalibrieren und Lernen: Kalibrierkörper, Messreihen, Korrekturvorschläge", run: () => setDialog({ t: "learning" }), enabled: !!model },
    { id: "variant", label: "Als Variante speichern", run: () => setDialog({ t: "variant" }), enabled: !!model },
    { id: "versions", label: "Versionen vergleichen / Teil übernehmen", run: () => setDialog({ t: "versions" }), enabled: !!model },
    { id: "library", label: "Bibliothek: Normteil/Kaufteil einfügen, Bestand, Tausch", run: () => setDialog({ t: "library" }), enabled: !!model },
    { id: "loesungen", label: "Lösungen: geprüfte Mechanismen nach Funktion suchen und einsetzen (Scharnier, Führung, Zahnräder …)", run: () => setDialog({ t: "loesungen" }), enabled: !!model },
    { id: "werkzeuge", label: "Werkzeuge der KI prüfen und freigeben", run: () => setDialog({ t: "loesungen", start: "werkzeuge" }), enabled: !!model },
    { id: "kennzahlen", label: "Kennzahlen: Erstdruck-Erfolg, Materialverlust, Rechenzeit, Regressionen", run: () => setDialog({ t: "loesungen", start: "kennzahlen" }), enabled: !!model },
    { id: "auswirkung", label: "Mehr Platz: Auswirkung einer Maßänderung auf Teile und Nachbarn zeigen", run: () => setDialog({ t: "auswirkung" }), enabled: !!model?.parts.length },
    { id: "makerworld", label: "MakerWorld: Radar, Ideen, Aufträge, Entwürfe, Meine Modelle", run: () => setDialog({ t: "makerworld" }) },
    { id: "datenbank", label: "Druckdatenbank: Materialien, Drucker, Filamente aller Hersteller", run: () => setDialog({ t: "datenbank" }) },
    { id: "pruefstand", label: "Prüfstand: alle Prüfungen sichtbar in der 3D-Ansicht abspielen", run: () => setStandOpen(true), enabled: !!model },
    { id: "import", label: "Datei importieren (STEP, STL, 3MF, DXF)", run: () => setDialog({ t: "import" }), enabled: !!model },
    { id: "reload", label: "Externen Stand neu laden", run: async () => { try { const r = await api.post("/api/reload"); setInfo(r.changed ? "Externer Stand übernommen" : "Keine externe Änderung"); refresh(); } catch (e) { if (e instanceof ApiFailure) setErrors(e.errors); } } },
    { id: "screenshot", label: "Screenshot lokal speichern", run: saveScreenshot, enabled: !!model },
    { id: "fit", label: "Alles einpassen", run: () => viewer.current?.fitAll() },
    { id: "print", label: "Ansicht: Drucklage", run: () => setMode("print") },
    { id: "asm", label: "Ansicht: Montagelage", run: () => setMode("assembly") },
    { id: "worker", label: "CAD-Worker neu starten", run: async () => { await api.post("/api/worker/restart").catch(() => undefined); refresh(); } },
    { id: "help", label: "Tastenkürzel anzeigen und ändern", run: () => setDialog({ t: "help" }) },
    { id: "layout-reset", label: "Layout zurücksetzen", run: () => setLayout({ ...DEFAULT_LAYOUT }) },
    { id: "layout-left", label: "Linken Bereich ein-/ausklappen", run: () => setLayout({ ...layout, leftOpen: !layout.leftOpen }) },
    { id: "layout-right", label: "Rechten Bereich ein-/ausklappen", run: () => setLayout({ ...layout, rightOpen: !layout.rightOpen }) },
    { id: "quit", label: "Beenden", run: async () => { await api.post("/api/shutdown").catch(() => undefined); setInfo("Beendet. Fenster kann geschlossen werden."); } },
  ];

  // DES-09: laufende Aufgaben (ehrlich, ohne Prozentwerte) und kontextabhängiger Bereich
  const openProps: any[] = (srv?.proposals ?? []).filter((p: any) => p.status === "valid" || p.status === "invalid");
  const runningTasks: string[] = [
    ...(busy ? ["Berechne…"] : []),
    ...(tasks?.slice === "läuft" ? [`Schichten: ${tasks.slice_step ?? "läuft"}`] : []),
    ...(tasks?.geisto === "läuft" ? [`Geisto arbeitet${tasks.geisto_mode === "autonom" ? " (autonom)" : ""}`] : tasks?.geisto === "pausiert" ? ["Geisto pausiert"] : []),
  ];
  const area = dialog?.t === "sketch" || dialog?.t === "extrude" ? "skizze" : rightTab === "print" ? "drucken" : rightTab === "asm" ? "baugruppe"
    : reportOpen || tool === "measure" || section.enabled ? "pruefen" : "modell";

  // ------------------------------------------------------------ Tastatur
  useEffect(() => {
    const h = (e: KeyboardEvent) => {
      const t = e.target as HTMLElement;
      if (t && (t.tagName === "INPUT" || t.tagName === "TEXTAREA" || t.tagName === "SELECT" || t.isContentEditable)) return;
      if (dialog) return;
      const k = e.key.toLowerCase();
      if ((e.ctrlKey || e.metaKey) && k === "z") { e.preventDefault(); undo(); return; }
      if ((e.ctrlKey || e.metaKey) && k === "y") { e.preventDefault(); redo(); return; }
      if (e.ctrlKey || e.metaKey || e.altKey) return;
      if (e.key === "Escape") { setTool(null); setMeasure({ picks: [] }); setCtx(null); preview(null); setSel({}); return; }
      if (!model) return;
      const views: Record<string, string> = { "1": "front", "2": "back", "3": "left", "4": "right", "5": "top", "6": "bottom", "0": "iso" };
      if (views[e.key]) { viewer.current?.setView(views[e.key]); return; }
      if (e.key === " " && mouse.current.over && geistoMode !== "manuell") {
        // B-02: Leertaste am Mauszeiger -> Bitte an Geisto mit genau dieser Stelle
        e.preventDefault();
        setQuickAsk({ x: mouse.current.x, y: mouse.current.y, pick: viewer.current?.pick(mouse.current.x, mouse.current.y) ?? null });
        return;
      }
      const run: Record<string, () => void> = {
        extrude: actions.extrude, sketch: actions.sketch, fillet: actions.fillet, chamfer: actions.chamfer, move: actions.move, measure: actions.measure,
        pin: actions.pin, vis: () => { if (sel.part) toggleHidden(sel.part); }, palette: () => setDialog({ t: "palette" }),
      };
      const act = Object.keys(keymap).find((a) => keymap[a] === k);
      if (act && run[act]) { e.preventDefault(); run[act](); }
    };
    window.addEventListener("keydown", h);
    return () => window.removeEventListener("keydown", h);
  });

  // ------------------------------------------------------------ Darstellung
  if (srv && !srv.project) {
    return (
      <div className="app">
        <StartScreen onPick={(m, tpl) => setDialog({ t: "project", mode: m, template: tpl })} onOpened={refresh} onMakerWorld={() => setDialog({ t: "makerworld" })} />
        {dialog?.t === "makerworld" && <MakerWorldDialog start={dialog.start} onClose={() => setDialog(null)} onOpened={() => { setDialog(null); refresh(); }} />}
        {dialog?.t === "project" && <ProjectDialog mode={dialog.mode} template={dialog.template} onClose={() => setDialog(null)} onDone={() => { setDialog(null); refresh(); }} />}
        <Errors errors={errors} />
      </div>
    );
  }
  if (srv && srv.project && !model) {
    return (
      <div className="app">
        <StartScreen onPick={(m, tpl) => setDialog({ t: "project", mode: m, template: tpl })} loadError={srv.project.load_error ?? [{ code: "READ_ONLY", path: "", message: srv.project.read_only_reason }]}
          restore={srv.project.read_only ? undefined : async () => { try { const r = await api.post("/api/restore"); await refresh(); setInfo(`Wiederhergestellt: letzter bestätigter Stand ${r.revision ?? ""}. Die beschädigte Datei liegt als Kopie im Projektordner.`); } catch (e) { if (e instanceof ApiFailure) setErrors(e.errors); } }}
          reload={async () => { try { await api.post("/api/reload"); refresh(); } catch (e) { if (e instanceof ApiFailure) setErrors(e.errors); } }} />
        {dialog?.t === "project" && <ProjectDialog mode={dialog.mode} template={dialog.template} onClose={() => setDialog(null)} onDone={() => { setDialog(null); refresh(); }} />}
        <Errors errors={errors} />
      </div>
    );
  }
  const hist = srv?.history;
  const favorites: string[] = srv?.annotations?.favorites ?? [];
  return (
    <div className="app">
      <div className="topbar" data-testid="topbar">
        <div className="projbar" data-testid="projbar">
          <b className="brand"><img src="/favicon.svg" alt="" />KOMBA Factory</b>
          <span className="proj" title={srv?.project?.path}>{srv?.project?.name}</span>
          <button onClick={() => setDialog({ t: "project", mode: "new" })}>Neu</button>
          <button onClick={() => setDialog({ t: "project", mode: "open" })}>Öffnen</button>
          <button data-testid="tb-makerworld" onClick={() => setDialog({ t: "makerworld" })} title="Radar, Ideen, Aufträge, Entwürfe und Meine Modelle">MakerWorld</button>
          <span className={"chip-state" + (srv?.project?.read_only ? " warn" : "")} data-testid="save-state"
            title={srv?.project?.read_only ? srv?.project?.read_only_reason : "Jede übernommene Änderung wird sofort im Projektordner gespeichert (eine Revision je Schritt)."}>
            {srv?.project?.read_only ? "schreibgeschützt" : busy ? "speichert…" : "✓ gespeichert"}</span>
          <span className="sep" />
          <button data-testid="undo" disabled={!hist?.can_undo || busy} onClick={undo} title="Strg+Z">↶ Rückgängig</button>
          <button data-testid="redo" disabled={!hist?.can_redo || busy} onClick={redo} title="Strg+Y">↷ Wiederholen</button>
          <span className="sep" />
          <span className={"chip-state" + (runningTasks.length ? " busy" : "")} data-testid="tasks" aria-live="polite">{runningTasks.length ? runningTasks.join(" · ") : "keine laufenden Aufgaben"}</span>
          {openProps.length > 0 && <button className="chip-prop" data-testid="prop-chip" title="Ein Agent hat einen Vorschlag eingereicht. Ansehen und selbst entscheiden."
            onClick={() => { setLayout({ ...layout, leftOpen: true }); if (openProps.length === 1) { setActiveProp(openProps[0].id); setShowAfter(true); }
              window.setTimeout(() => document.querySelector("[data-testid=proposals]")?.scrollIntoView({ block: "nearest", behavior: "smooth" }), 60); }}>
            {openProps.length} {openProps.length === 1 ? "Vorschlag" : "Vorschläge"} offen</button>}
          <span className="grow" />
          <select data-testid="view-mode" aria-label="Lage" value={mode} onChange={(e) => setMode(e.target.value as any)}><option value="assembly">Montagelage</option><option value="print">Drucklage</option></select>
          <button onClick={() => setDialog({ t: "palette" })} title="S">⌘ Befehle</button>
          <button data-testid="export" className="primary" onClick={() => setDialog({ t: "export" })}>Export</button>
        </div>
        <div className="areas" data-testid="areas">
          <div className={"area" + (area === "skizze" ? " active" : "")} data-testid="area-skizze" role="group" aria-label="Skizze">
            <span className="area-l">Skizze</span>
            <button data-testid="tool-sketch" onClick={actions.sketch} title="K">Skizze</button>
            <button data-testid="tool-extrude" onClick={actions.extrude} title="E">Extrusion</button>
            <button data-testid="tool-sweep" onClick={actions.sweep}>Sweep</button>
            <button data-testid="tool-loft" onClick={actions.loft}>Loft</button>
          </div>
          <div className={"area" + (area === "modell" ? " active" : "")} data-testid="area-modell" role="group" aria-label="Modell">
            <span className="area-l">Modell</span>
            <button data-testid="tool-box" onClick={() => setDialog({ t: "primitive", kind: "box" })}>Quader</button>
            <button data-testid="tool-cylinder" onClick={() => setDialog({ t: "primitive", kind: "cylinder" })}>Zylinder</button>
            <button data-testid="tool-hole" onClick={actions.hole} disabled={!model?.parts.length}>Bohrung</button>
            <button data-testid="tool-shell" onClick={actions.shell} disabled={!model?.parts.length}>Wandung</button>
            <button data-testid="tool-pattern" onClick={actions.pattern} disabled={!model?.parts.length}>Muster</button>
            <button data-testid="tool-mirror" onClick={actions.mirror} disabled={!model?.parts.length}>Spiegeln</button>
            <button data-testid="tool-chamfer" onClick={actions.chamfer} title="C">Fase</button>
            <button data-testid="tool-fillet" onClick={actions.fillet} title="F">Rundung</button>
          </div>
          <div className={"area" + (area === "baugruppe" ? " active" : "")} data-testid="area-baugruppe" role="group" aria-label="Baugruppe">
            <span className="area-l">Baugruppe</span>
            <button data-testid="tool-loesungen" onClick={() => setDialog({ t: "loesungen" })} title="Geprüfte Lösungen nach Funktion: Scharnier, Führung, Zahnräder, Lager, Halter, Verschluss">Lösungen</button>
            <button data-testid="tool-library" onClick={() => setDialog({ t: "library" })} title="Normteile, Elektronik, Antriebe, Lager">Bibliothek</button>
            <button data-testid="tool-import" onClick={() => setDialog({ t: "import" })} title="STEP, STL, 3MF oder DXF importieren">Import</button>
            <button data-testid="tool-motion" className={rightTab === "asm" ? "on" : ""} onClick={() => setRightTab(rightTab === "asm" ? "props" : "asm")}>Bewegung</button>
          </div>
          <div className={"area" + (area === "pruefen" ? " active" : "")} data-testid="area-pruefen" role="group" aria-label="Prüfen">
            <span className="area-l">Prüfen</span>
            <button data-testid="check" onClick={() => { setReportOpen(true); loadReport(); }}>Prüfen</button>
            <button data-testid="tool-measure" className={tool === "measure" ? "on" : ""} onClick={actions.measure} title={keymap.measure.toUpperCase()}>Messen</button>
            <button data-testid="tool-section" className={section.enabled ? "on" : ""} onClick={() => setSection({ ...section, enabled: !section.enabled })}>Schnitt</button>
            <button data-testid="tool-pin" className={tool === "pin" ? "on" : ""} onClick={actions.pin} title="P">Pin</button>
            <button data-testid="tool-auswirkung" onClick={() => setDialog({ t: "auswirkung" })} disabled={!model?.parts.length} title="Was passiert, wenn hier 2 mm mehr Platz gebraucht werden?">Mehr Platz</button>
          </div>
          <div className={"area" + (area === "drucken" ? " active" : "")} data-testid="area-drucken" role="group" aria-label="Drucken">
            <span className="area-l">Drucken</span>
            <button data-testid="print" className={rightTab === "print" ? "on" : ""} onClick={() => { const on = rightTab !== "print"; setRightTab(on ? "print" : "props"); if (on) setMode("print"); }}>Drucken</button>
            <button data-testid="testfit" onClick={() => setDialog({ t: "testfit" })}>Spiel testen</button>
            <button data-testid="datenbank" onClick={() => setDialog({ t: "datenbank" })} title="Materialien, Drucker und Filamente">Datenbank</button>
          </div>
        </div>
      </div>
      <div className="main">
        {!layout.leftOpen && <button className="side-open sol" data-testid="left-open" onClick={() => setLayout({ ...layout, leftOpen: true })} title="Baum und Parameter einblenden" aria-label="Linken Bereich einblenden">›</button>}
        <div className="left" style={{ width: layout.left, display: layout.leftOpen ? undefined : "none" }} data-testid="left-pane">
          <button className="side-close" data-testid="left-close" onClick={() => setLayout({ ...layout, leftOpen: false })} title="Bereich einklappen" aria-label="Linken Bereich einklappen">‹</button>
          {model && <Tree model={model} build={build} sel={sel} setSel={setSel} hidden={hidden} toggleHidden={toggleHidden} isolate={isolate} isolated={!!isolatePrev} />}
          {model && <ParamList model={model} build={shown} favorites={favorites} setFavorites={(f) => updateAnn({ action: "set_favorites", favorites: f })} sel={sel} setSel={setSel} commit={commit} preview={preview} onAdd={() => setDialog({ t: "param" })} />}
          {srv && <ProposalPanel proposals={srv.proposals ?? []} active={activeProp} setActive={setActiveProp} diff={diff} showAfter={showAfter} setShowAfter={setShowAfter} errors={propErrors}
            adoptTests={srv?.project?.read_only ? undefined : (tests) => { commit(tests.map((t: any) => ({ op: "set_test", test: t })), `${tests.length} Prüfungen übernommen`); }}
            accept={async (id, hash) => { try { await api.post(`/api/proposals/${id}/accept`, { content_hash: hash }); setActiveProp(null); await refresh(); setInfo("Vorschlag übernommen (ein Undo-Schritt)"); } catch (e) { if (e instanceof ApiFailure) setPropErrors(e.errors); } }}
            rebuild={async (id) => { try { const n = await api.post(`/api/proposals/${id}/rebuild`); setPropErrors([]); setActiveProp(n.id); await refresh(); } catch (e) { if (e instanceof ApiFailure) setPropErrors(e.errors); } }}
            reject={async (id) => { try { await api.post(`/api/proposals/${id}/reject`); setActiveProp(null); await refresh(); } catch (e) { if (e instanceof ApiFailure) setPropErrors(e.errors); } }} />}
        </div>
        <div className="center">
          <div className="viewer" ref={viewerEl} data-testid="viewer" />
          <div className="hud-frame" aria-hidden="true"><i className="c tl" /><i className="c tr" /><i className="c bl" /><i className="c br" /></div>
          {model && !standOpen && <button className="hud-launch" data-testid="pruefstand-open" onClick={() => setStandOpen(true)} title="Alle Prüfungen sichtbar abspielen">
            <span className="hl-ring" aria-hidden="true" />Prüfstand<small>{(model.tests ?? []).length ? `${(model.tests ?? []).length} eigene Prüfung${(model.tests ?? []).length === 1 ? "" : "en"}` : "abspielen"}</small></button>}
          {model && <Pruefstand open={standOpen} onClose={() => setStandOpen(false)} model={model} viewer={viewer.current} onAssemblyMode={() => setMode("assembly")}
            onReport={(r) => { setReport(r); setReportStale(false); }} />}
          {buildFail && build && <div className="view-stale" data-testid="view-stale" role="status">
            <b>Ansicht zeigt den letzten gültigen Stand</b> ({build.revision}) – die Berechnung von {buildFail.revision} ist gescheitert: {buildFail.message}
            <button data-testid="view-retry" onClick={() => refresh()}>Erneut berechnen</button>
          </div>}
          {handleTip && <div className="handle-tip" data-testid="handle-tip" style={{ left: handleTip.x + 14, top: handleTip.y - 28 }}>{handleTip.text} · Esc bricht ab</div>}
          <div className="viewbtns" data-testid="viewbtns">
            {[["1", "front", "Vorne"], ["2", "back", "Hinten"], ["3", "left", "Links"], ["4", "right", "Rechts"], ["5", "top", "Oben"], ["6", "bottom", "Unten"], ["0", "iso", "Iso"]].map(([k, v, l]) =>
              <button key={v} data-testid={`view-${v}`} title={`Taste ${k}`} onClick={() => viewer.current?.setView(v)}>{l}</button>)}
            <button onClick={() => viewer.current?.fitAll()} title="Doppelklick mittlere Maustaste">Einpassen</button>
            <span className="sep" />
            {([["edges", "Kanten", "Kanten ein-/ausblenden"], ["shadows", "Schatten", "Dezente Kontaktschatten unter aufstehenden Teilen"], ["neutral", "Prüfmodus", "Technisch neutrale Darstellung: alle Teile einheitlich grau"]] as const).map(([k, l, t]) =>
              <button key={k} data-testid={`disp-${k}`} className={display[k] ? "on" : ""} aria-pressed={display[k]} title={t}
                onClick={() => { const d = { ...display, [k]: !display[k] }; setDisplay(d); viewer.current?.setDisplay(d); try { localStorage.setItem("kf.display", JSON.stringify(d)); } catch { /* privat */ } }}>{l}</button>)}
            <label className="explode" title="Explosionsansicht: nur Darstellung, Maße zwischen Teilen gelten nicht">Explosion
              <input type="range" min={0} max={2} step={0.05} value={explode} data-testid="explode"
                onChange={(e) => { const f = Number(e.target.value); setExplode(f); viewer.current?.setExplode(f); }} /></label>
          </div>
          {explode > 0 && <div className="explodehint" data-testid="explode-hint">Explosionsansicht {Math.round(explode * 100)} %: Abstände zwischen Teilen sind hier nicht maßgeblich.</div>}
          {section.enabled && (
            <div className="sectionbar" data-testid="sectionbar">
              Schnitt <select value={section.axis} onChange={(e) => setSection({ ...section, axis: e.target.value as any })}><option>X</option><option>Y</option><option>Z</option></select>
              <input type="range" min={-50} max={250} step={0.5} value={section.offset} onChange={(e) => setSection({ ...section, offset: Number(e.target.value) })} />
              <span>{fmt(section.offset, 1)} mm</span>
              <button onClick={() => setSection({ ...section, flip: !section.flip })}>Blickseite umkehren</button>
            </div>
          )}
          {(previewBuild || previewErr.length > 0) && <div className="previewbadge" data-testid="preview-badge">{previewErr.length ? <>Vorschau ungültig: {previewErr[0].message}</> : "Vorschau (noch nicht übernommen) · Enter übernimmt, Esc verwirft"}</div>}
          {activeProp && <div className="previewbadge prop">{showAfter ? "Vorschlag: Nachher (geänderte Teile hervorgehoben)" : "Vorschlag: Vorher"}</div>}
          {tool && <div className="toolhint" data-testid="tool-hint">{tool === "measure" ? "Messen: Ecke, Kante oder Fläche anklicken, dann zweites Element. Esc beendet." : "Pin: Stelle am Modell anklicken. Esc beendet."}</div>}
          {tool === "measure" && measure.picks.length > 0 && (
            <div className="measure" data-testid="measure-result">
              {measure.error ? <Errors errors={measure.error} /> : measure.result ? (
                <>
                  {measure.result.diameter != null && <div>Durchmesser <b>{fmt(measure.result.diameter, 4)} mm</b> (Kernel)</div>}
                  {measure.result.distance != null && <div>{measure.result.kind === "parallel_planes" ? "Abstand paralleler Ebenen" : measure.result.kind === "point_distance" ? "Punktabstand" : "Kleinster Abstand"} <b data-testid="measure-distance">{fmt(measure.result.distance, 4)} mm</b> (Kernel)</div>}
                  {measure.result.delta && <div className="small">ΔX {fmt(measure.result.delta[0])} · ΔY {fmt(measure.result.delta[1])} · ΔZ {fmt(measure.result.delta[2])}</div>}
                  {measure.result.length != null && measure.result.diameter == null && <div>Kantenlänge <b>{fmt(measure.result.length, 4)} mm</b></div>}
                  {measure.result.area != null && <div>Fläche {fmt(measure.result.area, 2)} mm²</div>}
                  {measure.result.approx != null && <div className="small muted">Freie Trefferpunkte: ca. {fmt(measure.result.approx, 2)} mm</div>}
                </>
              ) : "…"}
            </div>
          )}
          {ctx && (
            <div className="ctxmenu" style={{ left: ctx.x, top: ctx.y }} data-testid="ctxmenu" onMouseLeave={() => setCtx(null)}>
              {ctx.pick?.kind === "edge" && <><div onClick={() => { setCtx(null); actions.chamfer(); }}>Fase</div><div onClick={() => { setCtx(null); actions.fillet(); }}>Rundung</div></>}
              {ctx.pick?.kind === "face" && <><div data-testid="ctx-sketch" onClick={() => { const pk = ctx.pick; setCtx(null); setDialog({ t: "sketch", pick: pk }); }}>Skizze auf dieser Fläche</div><div data-testid="ctx-shell" onClick={() => { const pk = ctx.pick; setCtx(null); setDialog({ t: "shell", pick: pk }); }}>Wandung, diese Fläche offen</div><div onClick={() => { setCtx(null); actions.extrude(); }}>Extrusion von dieser Fläche</div><div onClick={() => { setCtx(null); actions.hole(); }}>Bohrung hier</div><div onClick={() => { setCtx(null); setDialog({ t: "pin", pick: ctx.pick! }); }}>Pin hier setzen</div><div data-testid="ctx-note" onClick={() => { const pk = ctx.pick!; setCtx(null); setDialog({ t: "notes", pick: pk }); }}>Drucknotiz zu dieser Stelle</div></>}
              {ctx.pick && <><div onClick={() => { setCtx(null); setSel({ part: ctx.pick!.part }); setDialog({ t: "move" }); }}>Teil verschieben</div><div onClick={() => { setCtx(null); isolate(ctx.pick!.part); }}>Isolieren</div><div onClick={() => { setCtx(null); toggleHidden(ctx.pick!.part); }}>Ausblenden</div></>}
              <div onClick={() => { setCtx(null); viewer.current?.fitAll(); }}>Alles einpassen</div>
              <div onClick={() => { setCtx(null); setDialog({ t: "palette" }); }}>Befehle… (S)</div>
            </div>
          )}
          {srv?.project?.location_warnings?.length > 0 && locDismissed !== srv.project.path && (
            <div className="locwarn" data-testid="location-warning">
              {srv.project.location_warnings.map((w: string, i: number) => <div key={i}>{w}</div>)}
              <button className="mini" onClick={() => setLocDismissed(srv.project.path)}>ausblenden</button>
            </div>
          )}
          {shown && Object.entries(shown.parts).some(([, pb]: any) => !pb.ok) && (
            <div className="failbanner" data-testid="fail-banner">
              {Object.entries(shown.parts).filter(([, pb]: any) => !pb.ok).map(([pid, pb]: any) => {
                const lbl = shownModel?.parts.find((p: any) => p.id === pid)?.label ?? pid;
                const e = pb.errors?.[0];
                return <div key={pid}><b>{lbl}</b>: Schritt <button className="linkbtn" data-testid={`fail-step-${pid}`} onClick={() => setSel({ part: pid, feature: pb.failed_step })}>{pb.failed_step ?? "?"}</button> fehlgeschlagen{e ? ` (${e.code}: ${e.message})` : ""}.
                  {pb.fallback_mesh ? <span className="muted"> Rot dargestellt: Zustand unmittelbar vor diesem Schritt.</span> : <span className="muted"> Kein Zwischenstand (Startkörper).</span>}</div>;
              })}
            </div>
          )}
          {quickAsk && <QuickAsk at={quickAsk} onClose={() => setQuickAsk(null)} onAsk={async (text) => {
            const pk = quickAsk.pick;
            await postSelection();  // aktuelle Auswahl sicher beim Dienst, bevor Geisto startet
            setQuick({ prompt: text, n: (quick?.n ?? 0) + 1, cursor: pk ? { part: pk.part, kind: pk.kind, index: pk.index, local_point: pk.localPoint.map((x) => Math.round(x * 100) / 100), local_normal: pk.localNormal.map((x) => Math.round(x * 1000) / 1000) } : { leer: true } });
            setGeistoMode("assistiert"); setRightTab("geisto"); setQuickAsk(null);
          }} />}
          {(errors.length > 0 || info) && (
            <div className="toast" data-testid="toast">
              {info && <div className="info" role="status" data-testid="info" onClick={() => setInfo("")}>{info}</div>}
              {errors.length > 0 && <><Errors errors={errors} />
                {failedRef && <button className="primary mini" data-testid="ref-repair" onClick={() => { setErrors([]); setDialog({ t: "refrepair" }); }}>Bezug neu zuordnen…</button>}
                <button className="mini" data-testid="toast-close" onClick={() => { setErrors([]); setFailedRef(null); }}>schließen</button></>}
            </div>
          )}
        </div>
        {layout.leftOpen && <div className="splitter" data-testid="split-left" onMouseDown={dragSplit("left")} onDoubleClick={() => setLayout({ ...layout, left: DEFAULT_LAYOUT.left })} title="Breite ziehen, Doppelklick: Standard" />}
        {layout.rightOpen && <div className="splitter" data-testid="split-right" onMouseDown={dragSplit("right")} onDoubleClick={() => setLayout({ ...layout, right: DEFAULT_LAYOUT.right })} title="Breite ziehen, Doppelklick: Standard" />}
        {!layout.rightOpen && <button className="side-open sor" data-testid="right-open" onClick={() => setLayout({ ...layout, rightOpen: true })} title="Eigenschaften einblenden" aria-label="Rechten Bereich einblenden">‹</button>}
        <div className="right" style={{ width: layout.right, display: layout.rightOpen ? undefined : "none" }} data-testid="right-pane">
          <div className="panel-h tabsbar"><span className="tabs" style={{ marginLeft: 0 }}>
            <button data-testid="tab-props" className={rightTab === "props" ? "on" : ""} onClick={() => setRightTab("props")}>Eigenschaften</button>
            <button data-testid="tab-print" className={rightTab === "print" ? "on" : ""} onClick={() => { setRightTab("print"); setMode("print"); }}>Drucken</button>
            <button data-testid="tab-asm" className={rightTab === "asm" ? "on" : ""} onClick={() => { setRightTab("asm"); setMode("assembly"); }}>Bewegung</button>
            <button data-testid="tab-tests" className={rightTab === "tests" ? "on" : ""} title="Ausführbare Prüfungen: Anforderungen, die nach jeder Änderung laufen" onClick={() => { setRightTab("tests"); if (reportStale) loadReport(); }}>Prüfungen</button>
            <button data-testid="tab-geisto" className={rightTab === "geisto" ? "on" : ""} onClick={() => setRightTab("geisto")}>Geisto</button>
          </span></div>
          {model && rightTab === "asm" && <AssemblyPanel model={model} build={shown} commit={commit} viewer={viewer.current} onAssemblyMode={() => setMode("assembly")}
            pick={mode === "assembly" && sel.part && sel.entity?.point && sel.entity?.normal ? { part: sel.part, point: sel.entity.point, normal: sel.entity.normal } : null} readOnly={!!srv?.project?.read_only} />}
          {model && rightTab === "geisto" && <GeistoPanel model={model} mode={geistoMode} setMode={setGeistoMode} quick={quick} onQuickDone={() => setQuick((q) => (q ? { ...q, prompt: "" } : q))} proposals={srv?.proposals ?? []}
            context={{ part: sel.part, feature: sel.feature, entity: sel.entity ? `${sel.entity.kind === "face" ? "Fläche" : sel.entity.kind === "edge" ? "Kante" : "Ecke"} #${sel.entity.index}` : undefined, extra: sel.extra?.length ?? 0, pin: sel.pin }}
            onShowProposal={(id) => { setActiveProp(id); setShowAfter(true); refresh(); }} />}
          {model && rightTab === "tests" && <>{reportStale && <div className="pad small muted" data-testid="tests-stale">Ergebnisse veraltet <button className="mini" onClick={loadReport}>Prüfen</button></div>}
            <TestsPanel model={model} report={report} commit={commit} readOnly={!!srv?.project?.read_only} /></>}
          {model && rightTab === "print" && <PrintPanel revision={revision} readOnly={!!srv?.project?.read_only} active onView={setPrintView} commit={commit} findingActions={findingActions} />}
          {model && rightTab === "props" && <Properties model={model} build={shown} sel={sel} setSel={setSel} commit={commit} preview={preview} actions={actions}
            annotations={srv.annotations} pinStatus={pinStatus} updatePin={updateAnn} copyTask={copyTask} />}
          {srv?.project?.read_only && (srv.project.legacy
            ? <LegacyBox reason={srv.project.read_only_reason} onDone={async (msg) => { setSel({}); setActiveProp(null); await refresh(); setInfo(msg); }} />
            : <div className="warnbox">Schreibgeschützt: {srv.project.read_only_reason}</div>)}
        </div>
      </div>
      {model && <Timeline model={model} build={shown} sel={sel} setSel={setSel} commit={commit} />}
      <Report report={report} stale={reportStale} open={reportOpen} toggle={() => setReportOpen(!reportOpen)} onRun={loadReport} />
      {smOpen && <SpaceMouseDialog state={sm} settings={smSettings} onChange={setSmSettings} onClose={() => setSmOpen(false)} />}
      <div className="statusbar" data-testid="statusbar">
        <span>Revision <b data-testid="revision">{revision}</b></span>
        <span>Worker {srv?.worker?.alive === false ? <b className="bad">neu zu starten</b> : "bereit"}{srv?.worker?.restarts ? ` (${srv.worker.restarts} Neustarts)` : ""}</span>
        {lastMs != null && <span>Build {lastMs} ms</span>}
        <button className="linkbtn" data-testid="print-status" title="Druckstatus – öffnet Drucken" onClick={() => { setRightTab("print"); setMode("print"); }}>
          Druck: {tasks?.slice === "läuft" ? <b>Schichten werden berechnet…</b>
            : printStat ? <>{printStat.current ? "" : <span className="bad">veraltet · </span>}{printStat.time_s != null ? `${fmt(printStat.time_s / 60, 1)} min` : ""}{printStat.weight_g != null ? ` · ${fmt(printStat.weight_g, 1)} g` : ""}{printStat.layers ? ` · ${printStat.layers} Schichten` : ""}{printStat.profile ? ` · ${printStat.profile}` : ""}</>
            : <span className="muted">noch keine Schichtberechnung</span>}
        </button>
        {hover && <span className="muted">{hover.part} · {hover.kind} #{hover.index}{hover.approx ? "" : ""}</span>}
        {sm?.connected && <button className="linkbtn" data-testid="sm-chip" title="3D-Maus – Einstellungen" onClick={() => setSmOpen(true)}>3D-Maus{smSettings.enabled ? "" : " (aus)"}</button>}
        <span className="grow" />
        {busy && <span>Berechne…</span>}
        <span className="muted">Mittlere Maustaste: Verschieben · Umschalt+Mitte: Orbit · Rad: Zoom · S: Befehle</span>
      </div>

      {dialog?.t === "project" && <ProjectDialog mode={dialog.mode} template={dialog.template} onClose={() => setDialog(null)} onDone={() => { setDialog(null); setSel({}); setActiveProp(null); refresh(); }} />}
      {dialog?.t === "primitive" && <PrimitiveDialog kind={dialog.kind} model={model} selectedPart={sel.part} commit={commit} onClose={() => setDialog(null)} />}
      {dialog?.t === "extrude" && <ExtrudeDialog model={model} pick={pickFromSel()} selectedPart={sel.part} commit={commit} onClose={() => setDialog(null)} />}
      {dialog?.t === "hole" && <HoleDialog model={model} pick={pickFromSel()} selectedPart={sel.part} commit={commit} onClose={() => setDialog(null)} />}
      {dialog?.t === "edgeop" && <EdgeOpDialog op={dialog.op} part={dialog.part} selector={dialog.selector} model={model} commit={commit} onClose={() => setDialog(null)} />}
      {dialog?.t === "move" && sel.part && <MoveDialog model={model} part={sel.part} feature={sel.feature} build={build} commit={commit} onClose={() => setDialog(null)} />}
      {dialog?.t === "dup" && sel.part && <DuplicateDialog model={model} part={sel.part} commit={commit} onClose={() => setDialog(null)} />}
      {dialog?.t === "param" && <AddParamDialog model={model} commit={commit} onClose={() => setDialog(null)} />}
      {dialog?.t === "export" && <ExportDialog model={model} report={report} onClose={() => setDialog(null)} onDone={() => undefined} />}
      {dialog?.t === "testfit" && <TestfitDialog onClose={() => setDialog(null)} />}
      {dialog?.t === "settings" && <SettingsDialog model={model} commit={commit} onClose={() => setDialog(null)} />}
      {dialog?.t === "notes" && <NotesDialog annotations={srv.annotations} revision={revision ?? ""} update={updateAnn} onClose={() => setDialog(null)} refresh={refresh}
        at={dialog.pick ? { part: dialog.pick.part, point: dialog.pick.localPoint } : undefined} />}
      {dialog?.t === "learning" && <LearningDialog onClose={() => setDialog(null)} />}
      {dialog?.t === "split" && model && <SplitDialog model={model} selectedPart={sel.part} commit={commit} onClose={() => setDialog(null)} />}
      {dialog?.t === "refrepair" && failedRef && <RefRepairDialog pending={failedRef} commit={commit} onClose={() => setDialog(null)}
        onMark={(pt) => viewer.current?.setMarker(pt as any, pt as any, false)} />}
      {dialog?.t === "variant" && <VariantDialog onClose={() => setDialog(null)} />}
      {dialog?.t === "versions" && <VersionsDialog commit={commit} onClose={() => setDialog(null)} />}
      {dialog?.t === "datenbank" && <DatenbankDialog onClose={() => setDialog(null)} />}
      {dialog?.t === "library" && model && <LibraryDialog model={model} selectedPart={sel.part} commit={commit} onClose={() => setDialog(null)} />}
      {dialog?.t === "makerworld" && <MakerWorldDialog start={dialog.start} onClose={() => setDialog(null)} onOpened={() => { setDialog(null); refresh(); }} />}
      {dialog?.t === "loesungen" && model && <LoesungenDialog model={model} readOnly={!!srv?.project?.read_only} start={dialog.start} commit={commit} onClose={() => setDialog(null)} />}
      {dialog?.t === "auswirkung" && model && <AuswirkungDialog model={model} selectedPart={sel.part} readOnly={!!srv?.project?.read_only} commit={commit} onClose={() => setDialog(null)} />}
      {dialog?.t === "import" && model && <ImportDialog model={model} commit={commit} onClose={() => setDialog(null)} />}
      {dialog?.t === "pin" && <PinDialog onClose={() => setDialog(null)} onSave={async (c) => {
        const pk = dialog.pick;
        await updateAnn({ action: "add_pin", pin: { part: pk.part, point: pk.localPoint, normal: pk.localNormal, comment: c, camera: viewer.current?.cameraState() } });
        setDialog(null); setTool(null);
      }} />}
      {dialog?.t === "palette" && <Palette commands={commands} onClose={() => setDialog(null)} />}
      {dialog?.t === "help" && <HelpDialog keymap={keymap} setKeymap={setKeymap} onClose={() => setDialog(null)} />}
      {dialog?.t === "shell" && <ShellDialog model={model} pick={dialog.pick} selectedPart={sel.part} commit={commit} onClose={() => setDialog(null)} />}
      {dialog?.t === "pattern" && <PatternDialog model={model} selectedPart={sel.part} selectedFeature={sel.feature} commit={commit} onClose={() => setDialog(null)} />}
      {dialog?.t === "mirror" && <MirrorDialog model={model} selectedPart={sel.part} commit={commit} onClose={() => setDialog(null)} />}
      {(dialog?.t === "sweep" || dialog?.t === "loft") && <SweepLoftDialog kind={dialog.t} model={model} build={build} selectedPart={sel.part} commit={commit} onClose={() => setDialog(null)} />}
      {dialog?.t === "sketch" && <SketchEditor model={model} build={build} commit={commit} edit={dialog.edit} pick={dialog.pick} selectedPart={sel.part} onClose={() => setDialog(null)} />}
    </div>
  );
}

type Layout = { left: number; right: number; leftOpen: boolean; rightOpen: boolean };
const DEFAULT_LAYOUT: Layout = { left: 270, right: 320, leftOpen: true, rightOpen: true };
function loadLayout(): Layout {
  try {
    const l = JSON.parse(localStorage.getItem("kf.layout") ?? "null");
    if (l && typeof l.left === "number" && typeof l.right === "number") return { ...DEFAULT_LAYOUT, ...l, left: Math.max(180, Math.min(620, l.left)), right: Math.max(180, Math.min(620, l.right)) };
  } catch { /* Standard */ }
  return { ...DEFAULT_LAYOUT };
}

export const DEFAULT_KEYS: Record<string, string> = { palette: "s", extrude: "e", sketch: "k", fillet: "f", chamfer: "c", move: "m", measure: "i", pin: "p", vis: "v" };
const KEY_LABEL: Record<string, string> = { palette: "Befehle durchsuchen", extrude: "Extrusion", sketch: "Skizze", fillet: "Rundung", chamfer: "Fase", move: "Verschieben", measure: "Messen", pin: "Pin setzen", vis: "Sichtbarkeit" };
const RESERVED = new Set(["0", "1", "2", "3", "4", "5", "6", "escape", " "]);
function loadKeymap(): Record<string, string> {
  try {
    const m = JSON.parse(localStorage.getItem("kf.keymap") ?? "null");
    if (m && typeof m === "object" && Object.keys(DEFAULT_KEYS).every((k) => typeof m[k] === "string" && m[k].length === 1)) return m;
  } catch { /* Standard */ }
  return { ...DEFAULT_KEYS };
}

function HelpDialog(props: { onClose: () => void; keymap: Record<string, string>; setKeymap: (m: Record<string, string>) => void }) {
  const [err, setErr] = useState<string | null>(null);
  const rows = [
    ["Mittlere Maustaste ziehen", "Verschieben"], ["Umschalt + mittlere Maustaste", "Orbit um Trefferpunkt"], ["Mausrad", "Zoom zum Cursor"],
    ["Doppelklick mittlere Maustaste", "Alles einpassen"], ["Rechtsklick", "Kontextmenü"], ["In der Skizze", "L Linie, R Rechteck, K Kreis, B Bogen, A Auswahl"],
    ["1–6, 0", "Vorne, Hinten, Links, Rechts, Oben, Unten, Iso"], ["Strg+Z / Strg+Y / Esc", "Rückgängig / Wiederholen / Abbrechen"],
  ];
  const set = (a: string, v: string) => {
    const k = v.slice(-1).toLowerCase();
    if (!k) return;
    if (!/^[a-zäöüß]$/.test(k) || RESERVED.has(k)) { setErr(`„${k}“ ist nicht erlaubt (nur Buchstaben; Ziffern sind Ansichten)`); return; }
    const other = Object.keys(props.keymap).find((x) => x !== a && props.keymap[x] === k);
    if (other) { setErr(`„${k.toUpperCase()}“ ist schon ${KEY_LABEL[other]} zugeordnet`); return; }
    setErr(null);
    props.setKeymap({ ...props.keymap, [a]: k });
  };
  return (
    <div className="modal-bg" onMouseDown={(e) => e.target === e.currentTarget && props.onClose()}>
      <div className="modal" data-testid="dlg-help"><div className="modal-h"><b>Tastenkürzel</b><button className="mini" onClick={props.onClose} aria-label="Schließen">✕</button></div>
        <div className="modal-b">
          <table><tbody>{Object.keys(DEFAULT_KEYS).map((a) => <tr key={a}><td><input aria-label={`Taste für ${KEY_LABEL[a]}`} data-testid={`key-${a}`} className="keyin" value={props.keymap[a].toUpperCase()} onChange={(e) => set(a, e.target.value)} onFocus={(e) => e.target.select()} /></td><td>{KEY_LABEL[a]}</td></tr>)}
            {rows.map(([a, b]) => <tr key={a}><td><kbd>{a}</kbd></td><td>{b}</td></tr>)}</tbody></table>
          {err && <div className="warnbox" data-testid="key-err">{err}</div>}
          <div className="btnrow"><button className="mini" data-testid="key-reset" onClick={() => { props.setKeymap({ ...DEFAULT_KEYS }); setErr(null); }}>Standard wiederherstellen</button>
            <span className="muted small">Kürzel wirken nicht beim Tippen in Feldern.</span></div>
        </div></div>
    </div>
  );
}

function QuickAsk(props: { at: { x: number; y: number; pick: Pick | null }; onAsk: (t: string) => void; onClose: () => void }) {
  const [t, setT] = useState("");
  const pk = props.at.pick;
  return (
    <div className="quickask" data-testid="geisto-quick" style={{ left: Math.min(props.at.x + 8, window.innerWidth - 340), top: Math.min(props.at.y + 8, window.innerHeight - 110) }}>
      <div className="small muted">{pk ? `Geisto, hier: ${pk.part} · ${pk.kind === "face" ? "Fläche" : pk.kind === "edge" ? "Kante" : "Ecke"} #${pk.index} bei (${pk.localPoint.map((x) => x.toFixed(1)).join(", ")})` : "Geisto: keine Geometrie unter dem Mauszeiger"}</div>
      <input autoFocus data-testid="geisto-quick-input" value={t} placeholder="Bitte an dieser Stelle … (Enter, Esc)" onChange={(e) => setT(e.target.value)}
        onKeyDown={(e) => { if (e.key === "Enter" && t.trim()) props.onAsk(t.trim()); if (e.key === "Escape") props.onClose(); }} />
    </div>
  );
}

/** ARCH-07: v1-Projekt – Vorprüfung, Übernahme als Kopie (Original bleibt) oder ausdrückliche Freigabe am Ort. */
function LegacyBox(props: { reason: string; onDone: (msg: string) => void }) {
  const [pre, setPre] = useState<any>(null);
  const [errors, setErrors] = useState<ApiError[]>([]);
  const [confirmAdopt, setConfirmAdopt] = useState(false);
  const [busy, setBusy] = useState(false);
  const run = async (f: () => Promise<void>) => { setBusy(true); setErrors([]); try { await f(); } catch (e) { if (e instanceof ApiFailure) setErrors(e.errors); } finally { setBusy(false); } };
  return (
    <div className="warnbox" data-testid="legacy-box">
      <b>v1-Projekt</b> – {props.reason}
      <div className="btnrow">
        <button data-testid="legacy-check" disabled={busy} onClick={() => run(async () => setPre(await api.post("/api/project/migrate/check", {})))}>Vorprüfen</button>
        <button className="primary" data-testid="legacy-migrate" disabled={busy || (pre && !pre.ok)}
          onClick={() => run(async () => { const r = await api.post("/api/project/migrate", {}); props.onDone(`Übernommen als Kopie „${r.name}“. Original unverändert: ${r.source}`); })}>Als Kopie übernehmen</button>
        {!confirmAdopt ? <button data-testid="legacy-adopt" disabled={busy} onClick={() => setConfirmAdopt(true)}>Hier freigeben…</button>
          : <button data-testid="legacy-adopt-confirm" disabled={busy} onClick={() => run(async () => { const r = await api.post("/api/project/adopt"); props.onDone(`Original freigegeben. Sicherung der v1-Dateien: ${r.backup}`); })}>Ja, Original hier bearbeiten (mit Sicherung)</button>}
      </div>
      {pre && <div className="small" data-testid="legacy-pre">{pre.ok ? "✓ Vorprüfung bestanden" : "✗ Vorprüfung"}: {Object.keys(pre.parts ?? {}).length} Teile gebaut · Ziel {pre.target}
        {pre.errors?.map((e: ApiError, i: number) => <div key={i} className="bad">{e.message}</div>)}{pre.warnings?.map((w: any, i: number) => <div key={"w" + i} className="muted">{w.message}</div>)}</div>}
      <Errors errors={errors} />
    </div>
  );
}
