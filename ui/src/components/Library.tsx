import { Preview } from "./Preview";
import { useEffect, useState } from "react";
import { api } from "../api";
import { Dialog, Row } from "./Fields";

type Props = { revision: string; model: any; close: () => void; review: (id: string) => void };
type Template = {
  kind: string; id: string; label: string; group: string; note: string; parts: string[];
  parameters: Record<string, {value: number; label?: string; min?: number; max?: number}>;
  source_checks: string[]; motion?: {axis: string; end: number}; trials?: any[]; passed: number; failed: number;
};

export function Library({ revision, model, close, review }: Props) {
  const [items, setItems] = useState<Template[]>([]);
  const [edited,edit]=useState({key:"",values:"{}"});
  const [query, search] = useState("");
  const [key, select] = useState("hinge");
  const [mode, change] = useState("Einfügen");
  const [busy, setBusy] = useState(false);
  const [error, fail] = useState("");
  const [result, show] = useState<any>(null);
  const [physical, setPhysical] = useState(false);
  const [kind, setKind] = useState("");
  const [group, setGroup] = useState("");
  const types = [["","Alle"],["mechanism","Mechanismen"],["part","Druckteile"],["reference","Kaufteile"]];
  const filtered = items.filter(t=>!kind || t.kind===kind);
  const groups = [...new Set(filtered.map(t=>t.group))].sort((a,b)=>a.localeCompare(b,"de"));
  const words = query.trim().toLowerCase().split(/\s+/);
  const visible = filtered.filter(t => {
    const text = [t.label,t.id,t.group,t.parts.join(" "),t.note,JSON.stringify(t.trials)].join(" ").toLowerCase();
    return (!group || t.group===group) && words.every(word=>text.includes(word));
  });
  const item = visible.find(t => t.id === key) ?? visible[0];
  useEffect(()=>edit({key:"",values:"{}"}),[item?.id,mode]);
  const inputs = Object.keys(model.parameters).filter(k => model.parameters[k].value != null && !model.parameters[k].locked);
  const refresh = () => api.get<Template[]>("/api/library").then(setItems).catch(e=>fail(e.message));
  useEffect(() => { void refresh(); }, []);
  const clear = () => { fail(""); show(null); };
  async function run(form: HTMLFormElement, propose: boolean) {
    const data = Object.fromEntries(new FormData(form)) as Record<string,string>;
    clear(); setBusy(true);
    try {
      const base = { base_revision: revision };
      if (mode === "Druckanalyse") {
        show(await api.get("/api/analysis"));
        return;
      }
      if (mode === "Import") {
        const file = (form.elements.namedItem("source") as HTMLInputElement).files?.[0];
        if (!file || file.size > 1050000) throw new Error("Einzeldatei bis 1.050.000 Bytes wählen");
        const encoded = await new Promise<string>((resolve,reject)=>{
          const reader = new FileReader();
          reader.onerror = ()=>reject(new Error("Datei nicht lesbar"));
          reader.onload = ()=>resolve(String(reader.result).split(",")[1]);
          reader.readAsDataURL(file);
        });
        const response = await api.post("/api/proposals", {...base, summary:"Import "+file.name, commands:[
          {op:"add_part",part:{id:data.id,label:file.name,role:data.role,features:[
            {id:"source",op:file.name.toLowerCase().endsWith(".stl")?"stl":"step",data:encoded,solid:data.solid ? Number(data.solid) : null}
          ]}}
        ]});
        review(response.id);
        return;
      }
      if (mode === "Projekt speichern") {
        const saved = await api.post("/api/library/capture", {...base, ...data, ...(physical ? {
          nozzle: Number(data.nozzle), layer: Number(data.layer), cycles: Number(data.cycles)
        } : {})});
        await refresh(); select(saved.id); search(""); setKind(""); setGroup(""); change("Einfügen"); setPhysical(false);
        show({saved:true});
        return;
      }
      const compare = mode === "Varianten";
      const r = compare ? await api.post("/api/library/compare", {...base, propose, parameter:data.parameter,
        values:data.options.trim().split(/[;\s]+/).map(x=>Number(x.replace(",",".")))})
        : await api.post("/api/library/generate", {...base, propose, key:item.id, prefix:data.prefix,
          values:Object.fromEntries(Object.keys(item.parameters).map(k=>[k, Number(data["param_"+k])])),
          offset:["X","Y","Z"].map(k=>Number(data[k]))});
      if (r.proposal) review(r.proposal);
      else show(r);
    } catch (e) { fail((e as Error).message); }
    finally { setBusy(false); }
  }
  return <Dialog wide title="Mechanismen & Vorlagen" onClose={close} testid="library">
    <div style={{padding:"0 12px"}}>
      {["Einfügen","Varianten","Druckanalyse","Import","Projekt speichern"].map(tab=>
        <button key={tab} type="button" disabled={busy} className={tab===mode?"primary":""}
          onClick={()=>{change(tab);clear();setPhysical(false);}}>{tab}</button>)}
      <form key={mode} className={mode==="Einfügen"&&item?"browse":""} onChange={e=>{
        clear();
        const field=e.target;
        if(field.name.startsWith("param_")&&item){
          const values=Object.fromEntries(Array.from(e.currentTarget.querySelectorAll<HTMLInputElement>("input[name^=param_]")).map(input=>[input.name.slice(6),input.valueAsNumber]));
          edit({key:item.id,values:JSON.stringify(values)});
        }
      }} onSubmit={e=>{e.preventDefault(); void run(e.currentTarget,
        (e.nativeEvent as SubmitEvent).submitter?.getAttribute("value")==="propose");}}>
        {mode==="Einfügen" && item && <Preview key={item.id} id={item.id} moving={!!item.motion} values={edited.key===item.id?edited.values:"{}"}/>}
        <fieldset disabled={busy} style={{border:0,padding:"12px 0"}}>
        {mode==="Druckanalyse" ? <p>Wandstärken und Überhänge im aktuellen Projekt untersuchen.</p>
         : mode==="Import" ? <>
          <p>Lokale STEP-Datei oder binäre STL mit bis zu 2.000 Dreiecken (mm) als Teil einbetten. Bei STEP mit mehreren Körpern den Index ab 0 angeben. Nur vertrauenswürdige Dateien öffnen.</p>
          <Row label="Datei"><input name="source" type="file" accept=".stp,.step,.stl" required/></Row>
          <Row label="Teil-ID"><input name="id" defaultValue={"step"+(model.parts.length+1)} pattern="[a-z][a-z0-9_]{0,47}" required/></Row>
          <Row label="Körperindex"><input name="solid" type="number" min={0}/></Row>
          <Row label="Rolle"><select name="role"><option value="reference">Referenz</option><option value="print">Druckteil</option></select></Row>
        </> : mode==="Einfügen" ? <>
          <Row label="Typ"><select aria-label="Typ" value={kind} onChange={e=>{setKind(e.target.value); setGroup("");}}>
            {types.map(([value,name])=><option key={value} value={value}>{name} ({items.filter(t=>!value||t.kind===value).length})</option>)}
          </select>
          <select aria-label="Gruppe" value={group} onChange={e=>setGroup(e.target.value)}>
            <option value="">Alle Gruppen</option>
            {groups.map(name=><option key={name}>{name}</option>)}
          </select></Row>
          <Row label="Suchen"><input type="search" aria-label="Bibliothek durchsuchen" value={query} placeholder="Name, Gruppe, Drucker …" onChange={e=>search(e.target.value)}/> {visible.length} Treffer</Row>
          {!item ? <p>Keine passende Vorlage.</p> : <>
            <Row label="Vorlage"><select style={{maxWidth:"100%"}} name="recipe" value={item.id} onChange={e=>select(e.target.value)}>
              {visible.map(t=><option key={t.id} value={t.id}>{t.group} · {t.label} ({t.id})</option>)}
            </select></Row>
            {item.kind==="reference" && <p><b>Kaufteil</b> · Wird als Referenz eingefügt und beim Druckexport ausgelassen.</p>}
            <p><b>{item.parts.join(" · ")}</b><br/> {item.note}</p>
            <p>{item.motion ? "Kollisionsprüfung in neun Stellungen · "+(item.motion.axis==="bayonet"?"10 mm Hub und 90° Drehung":item.motion.end+(["X","Y","Z","wedge"].includes(item.motion.axis)?" mm":"°")) : "Statische Prüfung"}
              {" · "}{item.passed} erfolgreiche und {item.failed} fehlgeschlagene Druckberichte zur Ausgangsvorlage.</p>
            {item.trials?.map((t,i)=><details key={i}><summary>{t.created} · {t.outcome} · {t.material} {t.printer}</summary>
              {t.note} {t.evidence} {t.nozzle && <span> · Düse {t.nozzle} mm · Schicht {t.layer} mm · {t.cycles} Zyklen</span>}</details>)}
            <p className="muted">Nur Geometrie und Parameter werden eingefügt. Druckberichte gelten ausschließlich für die gespeicherte Variante. Einbau und Passung separat prüfen.</p>
            {item.source_checks.length>0 && <p>Vorgaben der Vorlage bleiben beim Ursprungsprojekt. Im Ziel erneut prüfen und bei Bedarf anlegen. {item.source_checks.join(" · ")}</p>}
            <Row label="ID-Präfix"><input name="prefix" defaultValue={"m"+(model.parts.length+1)} pattern="[a-z][a-z0-9_]{0,11}" required/></Row>
            <Row label="Versatz (mm)">{["X","Y","Z"].map(k=><label key={k}>{k} <input name={k} type="number" step="any" defaultValue={0} required style={{width:75}}/></label>)}</Row>
            <div key={item.id}>{Object.entries(item.parameters).map(([k,p])=><Row key={k} label={p.label??k}>
              <input name={"param_"+k} type="number" defaultValue={p.value} step="any" min={p.min} max={p.max} required/>
              <span className="muted">{p.min} … {p.max}</span></Row>)}</div>
          </>}
        </> : mode==="Varianten" ? <>
          <p>Vergleicht 2 bis 12 Werte. Weniger Warnungen haben Vorrang, danach zählt das kleinste Druckvolumen. Festigkeit und Funktion separat bewerten.</p>
          <Row label="Parameter"><select name="parameter" required>{inputs.map(k=><option key={k}>{k}</option>)}</select></Row>
          <Row label="Werte"><input name="options" placeholder="0,15 0,2 0,25" required/></Row>
        </> : <>
          <p>Aktuelles Gesamtmodell lokal als Vorlage ablegen. Ein weiterer Bericht zur selben Revision wird angehängt. Nur eigene oder freigegebene Geometrie verwenden.</p>
          <Row label="Name"><input name="label" required maxLength={80}/></Row>
          <Row label="Prüfung"><select name="outcome" onChange={e=>setPhysical(e.target.value!=="digital")}>
            <option value="digital">Nur digital</option><option value="pass">Gedruckt und funktionsfähig</option><option value="fail">Druckversuch fehlgeschlagen</option>
          </select></Row>
          {physical && <>
            <Row label="Drucker & Profil"><input name="printer" required/></Row>
            <Row label="Material"><input name="material" required/></Row>
            <Row label="Düse (mm)"><input name="nozzle" type="number" step="any" required/></Row>
            <Row label="Schichthöhe (mm)"><input name="layer" type="number" step="any" required/></Row>
            <Row label="Zyklen"><input name="cycles" type="number" min={0} defaultValue={0} required/></Row>
            <Row label="Nachweis"><input name="evidence" placeholder="Foto- oder Prüfbericht-Referenz" required/></Row>
          </>}
          <Row label="Beobachtung"><textarea name="note" maxLength={1000} required={physical}/></Row>
        </>}
        {mode==="Druckanalyse" ? <button className="primary">Drucklage prüfen</button> :
         mode==="Import" ? <button className="primary">Import vorschlagen</button> :
         mode==="Projekt speichern" ? <button className="primary">Lokal speichern</button> :
          (mode==="Einfügen"?!!item:!!inputs.length) && <>
          <button data-testid="library-check">Prüfen</button>{" "}
          <button value="propose" className="primary" data-testid="library-propose">Als Vorschlag prüfen</button></>}
        </fieldset>
      </form>
      {busy && <p>Geometrie wird geprüft …</p>}
      {error && <div className="errbox">{error}</div>}
      {result?.parts && <><p>{result.note}</p>
        {Object.keys(result.parts).map(id=>{
          const p=result.parts[id];
          return <details key={id} open>
            <summary><b>{id}</b> · {p.samples} Messungen · dünnste Stichprobe {p.min_sample_mm ?? "–"} mm {p.below_limit && " · unter Mindestwert"}</summary>
            <table><thead><tr><th>Drehung X/Y/Z</th><th>Überhang mm²</th><th>Kontakt mm²</th><th>Höhe mm</th></tr></thead>
              <tbody>{p.orientations.map((o:any)=><tr key={o.rotation_delta.join()}>
                <td>{o.rotation_delta.join("° / ")}°</td><td>{o.overhang_mm2}</td><td>{o.contact_mm2}</td><td>{o.height_mm}</td>
              </tr>)}</tbody></table>
          </details>;
        })}</>}
      {result?.saved && <p>In der lokalen Bibliothek gespeichert.</p>}
      {result?.validation && <p data-testid="library-result">{result.validation} · {result.volume_mm3} mm³ · {result.summary.warn} Hinweise · {result.summary.unknown} ungeprüft</p>}
      {result?.warnings?.map((w:any)=><p key={w.id}>{w.message}</p>)}
      {result?.trials?.map((t:any)=><p key={t.value}>{t.value} → {t.errors?.[0].message ?? t.volume_mm3+" mm³ · "+t.warnings.length+" Hinweise · "+(t.overhang_mm2??"–")+" mm² Überhang"} {result.best?.value===t.value && "✓"}</p>)}
    </div>
  </Dialog>;
}
