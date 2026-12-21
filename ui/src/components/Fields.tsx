import { useEffect, useRef, useState, type ReactNode } from "react";
import { exprText, fmt, isNum, parseNum } from "../util";

/** Zahleneingabe: akzeptiert Komma oder Punkt, speichert Zahlen. Bestätigen mit Enter oder Verlassen. */
export function NumField(props: {
  value: number | null | undefined; onCommit: (v: number) => void; onPreview?: (v: number | null) => void;
  min?: number | null; max?: number | null; disabled?: boolean; width?: number; testid?: string; unit?: string; autoFocus?: boolean;
}) {
  const [text, setText] = useState(props.value == null ? "" : fmt(props.value, 6));
  const [err, setErr] = useState<string | null>(null);
  const focused = useRef(false);
  const timer = useRef<number | undefined>(undefined);
  useEffect(() => { if (!focused.current) setText(props.value == null ? "" : fmt(props.value, 6)); }, [props.value]);
  const check = (t: string): number | null => {
    const v = parseNum(t);
    if (v == null) { setErr("Zahl erwartet"); return null; }
    if (props.min != null && v < props.min) { setErr(`Minimum ${fmt(props.min)}`); return null; }
    if (props.max != null && v > props.max) { setErr(`Maximum ${fmt(props.max)}`); return null; }
    setErr(null);
    return v;
  };
  const commit = () => {
    const v = check(text);
    if (v != null && v !== props.value) props.onCommit(v);
    else if (v == null) { setText(props.value == null ? "" : fmt(props.value, 6)); setErr(null); props.onPreview?.(null); }
  };
  return (
    <span className="numfield">
      <input
        data-testid={props.testid} type="text" inputMode="decimal" value={text} disabled={props.disabled} autoFocus={props.autoFocus}
        style={{ width: props.width ?? 72 }} className={err ? "invalid" : ""} title={err ?? ""}
        onFocus={(e) => { focused.current = true; e.target.select(); }}
        onBlur={() => { focused.current = false; commit(); }}
        onChange={(e) => {
          setText(e.target.value);
          if (props.onPreview) {
            window.clearTimeout(timer.current);
            const t = e.target.value;
            // Eingaben ~150 ms bündeln, nur den neuesten Folgeauftrag behalten
            timer.current = window.setTimeout(() => { const v = parseNum(t); props.onPreview!(v != null && (props.min == null || v >= props.min) && (props.max == null || v <= props.max) ? v : null); }, 150);
          }
        }}
        onKeyDown={(e) => {
          if (e.key === "Enter") { (e.target as HTMLInputElement).blur(); }
          if (e.key === "Escape") { setText(props.value == null ? "" : fmt(props.value, 6)); setErr(null); props.onPreview?.(null); (e.target as HTMLInputElement).blur(); e.stopPropagation(); }
        }}
      />
      {props.unit && <span className="unit">{props.unit}</span>}
      {err && <span className="err-inline">{err}</span>}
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
        <select className="bind" value="" title="An Parameter binden" onChange={(e) => e.target.value && props.onChange({ ref: e.target.value })}>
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
  const dialog=useRef<HTMLDivElement>(null);
  const close=useRef(props.onClose);
  close.current=props.onClose;
  useEffect(()=>{
    const panel=dialog.current!;
    const previous=document.activeElement as HTMLElement|null;
    if(!panel.contains(previous)) panel.focus();
    const h=(e:KeyboardEvent)=>{
      if(e.key==="Escape"){e.preventDefault();close.current();return;}
      if(e.key!=="Tab")return;
      const fields=Array.from(panel.querySelectorAll<HTMLElement>("input,button,select,textarea,summary,a[href]"))
        .filter(el=>el.tabIndex>=0&&!el.matches(":disabled")&&el.getClientRects().length);
      const first=fields[0],last=fields.at(-1);
      if(e.shiftKey && (document.activeElement===first||document.activeElement===panel)){e.preventDefault();last?.focus();}
      else if(!e.shiftKey&&document.activeElement===last){e.preventDefault();first?.focus();}
    };
    document.addEventListener("keydown",h);
    return ()=>{document.removeEventListener("keydown",h);if(previous?.isConnected)previous.focus({preventScroll:true});};
  },[]);
  return (
    <div className="modal-bg" onMouseDown={(e) => e.target === e.currentTarget && props.onClose()}>
      <div ref={dialog} tabIndex={-1} aria-modal="true" className={"modal" + (props.wide ? " wide" : "")} data-testid={props.testid} role="dialog" aria-label={props.title}>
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
