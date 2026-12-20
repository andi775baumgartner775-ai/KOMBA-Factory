import { useEffect, useRef, useState, type ReactNode } from "react";
import { exprText, fmt, isNum, parseNum } from "../util";

/** Zahleneingabe: akzeptiert Komma oder Punkt, speichert Zahlen. Bestätigen mit Enter oder Verlassen. */
export function NumField(props: {
  /** Liefert onCommit `false` (auch als Promise), wurde nicht übernommen: das Feld zeigt wieder den Modellwert. */
  value: number | null | undefined; onCommit: (v: number) => void | boolean | Promise<boolean | void>; onPreview?: (v: number | null) => void;
  min?: number | null; max?: number | null; disabled?: boolean; width?: number; testid?: string; unit?: string; autoFocus?: boolean;
  /** Zugänglicher Name, wenn kein umgebendes Label das Feld benennt (z. B. Parameterliste). */
  label?: string;
}) {
  const [text, setText] = useState(props.value == null ? "" : fmt(props.value, 6));
  const [err, setErr] = useState<string | null>(null);
  const focused = useRef(false);
  const cancelled = useRef(false); // Esc: das folgende Verlassen des Feldes übernimmt nichts
  const timer = useRef<number | undefined>(undefined);
  const valueRef = useRef(props.value);
  valueRef.current = props.value;
  const showModel = () => setText(valueRef.current == null ? "" : fmt(valueRef.current, 6));
  useEffect(() => { if (!focused.current) showModel(); }, [props.value]);
  // ausstehende Vorschau nie nach Übernahme, Abbruch oder Abbau nachfeuern
  const cancelPending = () => { window.clearTimeout(timer.current); timer.current = undefined; };
  useEffect(() => cancelPending, []);
  const check = (t: string): number | null => {
    const v = parseNum(t, props.unit);
    if (v == null) { setErr(props.unit === "mm" ? "Zahl erwartet (Einheit mm, cm, m, in)" : props.unit === "°" ? "Zahl erwartet (Einheit °, rad)" : "Zahl erwartet"); return null; }
    if (props.min != null && v < props.min) { setErr(`Minimum ${fmt(props.min)}`); return null; }
    if (props.max != null && v > props.max) { setErr(`Maximum ${fmt(props.max)}`); return null; }
    setErr(null);
    return v;
  };
  const commit = () => {
    cancelPending();
    const v = check(text);
    if (v != null && v !== props.value) {
      // abgelehnte Übernahme (Konflikt, Worker-Neustart, Prüfung): keinen nicht übernommenen Wert stehen lassen
      Promise.resolve(props.onCommit(v)).then((ok) => { if (ok === false && !focused.current) showModel(); }, () => { if (!focused.current) showModel(); });
    } else if (v == null) {
      // ungültig: Modellwert wieder anzeigen, Grund kurz stehen lassen (nichts übernommen)
      setText(props.value == null ? "" : fmt(props.value, 6)); props.onPreview?.(null);
      setErr((e) => (e ? `${e} – nicht übernommen` : e));
      window.setTimeout(() => setErr(null), 4000);
    }
    else props.onPreview?.(null); // unverändert: Vorschau verwerfen
  };
  return (
    <span className="numfield">
      <input
        aria-label={props.label} aria-invalid={err ? true : undefined}
        data-testid={props.testid} type="text" inputMode="decimal" value={text} disabled={props.disabled} autoFocus={props.autoFocus}
        style={{ width: props.width ?? 72 }} className={err ? "invalid" : ""} title={err ?? ""}
        onFocus={(e) => { focused.current = true; cancelled.current = false; e.target.select(); }}
        onBlur={() => { focused.current = false; if (cancelled.current) { cancelled.current = false; return; } commit(); }}
        onChange={(e) => {
          setText(e.target.value);
          if (props.onPreview) {
            cancelPending();
            const t = e.target.value;
            const onPreview = props.onPreview;
            // Eingaben ~150 ms bündeln, nur den neuesten Folgeauftrag behalten
            timer.current = window.setTimeout(() => {
              timer.current = undefined;
              if (!focused.current) return; // inzwischen übernommen oder abgebrochen
              const v = parseNum(t, props.unit);
              onPreview(v != null && (props.min == null || v >= props.min) && (props.max == null || v <= props.max) ? v : null);
            }, 150);
          }
        }}
        onKeyDown={(e) => {
          if (e.key === "Enter") { cancelPending(); (e.target as HTMLInputElement).blur(); }
          if (e.key === "Escape") {
            cancelPending(); focused.current = false; cancelled.current = true;
            setText(props.value == null ? "" : fmt(props.value, 6)); setErr(null); props.onPreview?.(null);
            (e.target as HTMLInputElement).blur(); e.stopPropagation();
          }
        }}
      />
      {props.unit && <span className="unit">{props.unit}</span>}
      {err && <span className="err-inline" role="alert" data-testid={props.testid ? `${props.testid}-err` : undefined}>{err}</span>}
    </span>
  );
}

/** Feld für Länge: Zahl direkt editierbar; Parameterbezug oder Ausdruck sichtbar, umbindbar oder lösbar. */
export function ExprField(props: {
  value: any; resolved?: number; params: string[]; onChange: (v: any) => void; testid?: string; label?: string;
}) {
  const v = props.value;
  if (isNum(v)) {
    return (
      <span className="exprfield">
        <NumField value={v} onCommit={(n) => props.onChange(n)} testid={props.testid} />
        <select className="bind" value="" title="An Parameter binden" aria-label="An Parameter binden" data-testid={props.testid ? `${props.testid}-bind` : undefined} onChange={(e) => e.target.value && props.onChange({ ref: e.target.value })}>
          <option value="">⛓</option>
          {props.params.map((p) => <option key={p} value={p}>{p}</option>)}
        </select>
      </span>
    );
  }
  return (
    <span className="exprfield">
      <span className="chip" title={`= ${fmt(props.resolved)} mm`} data-testid={props.testid}>{exprText(v)}</span>
      <span className="muted"> = {fmt(props.resolved)}</span>
      <button className="mini" title="Bezug lösen und als Zahl festlegen" onClick={() => props.resolved != null && props.onChange(props.resolved)}>×</button>
    </span>
  );
}

export function Dialog(props: { title: string; onClose: () => void; children: ReactNode; footer?: ReactNode; testid?: string; wide?: boolean }) {
  useEffect(() => {
    const h = (e: KeyboardEvent) => { if (e.key === "Escape") props.onClose(); };
    window.addEventListener("keydown", h);
    return () => window.removeEventListener("keydown", h);
  }, [props.onClose]);
  return (
    <div className="modal-bg" onMouseDown={(e) => e.target === e.currentTarget && props.onClose()}>
      <div className={"modal" + (props.wide ? " wide" : "")} data-testid={props.testid} role="dialog" aria-label={props.title}>
        <div className="modal-h"><b>{props.title}</b><button className="mini" onClick={props.onClose} aria-label="Schließen">✕</button></div>
        <div className="modal-b">{props.children}</div>
        {props.footer && <div className="modal-f">{props.footer}</div>}
      </div>
    </div>
  );
}

export function Row(props: { label: string; children: ReactNode; hint?: string }) {
  return <div className="row"><label title={props.hint}>{props.label}</label><div>{props.children}</div></div>;
}

export function Vec3Field(props: { value: number[]; onChange: (v: number[]) => void; testid?: string }) {
  return (
    <span className="vec3">
      {["X", "Y", "Z"].map((a, i) => (
        <span key={a}><small>{a}</small><NumField value={props.value[i]} width={58} testid={props.testid ? `${props.testid}-${a.toLowerCase()}` : undefined}
          onCommit={(n) => { const c = [...props.value]; c[i] = n; props.onChange(c); }} /></span>
      ))}
    </span>
  );
}
