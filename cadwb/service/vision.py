"""Vision: Auswirkungen einer Änderung ('2 mm mehr Platz'), eingesetzte Lösungen eines Projekts und ihre Nachweise."""
from __future__ import annotations

import math
from typing import Any

from ..core.commands import apply_commands, parse_commands
from ..core.errors import CadError
from ..core.model import Model, dump_model

MAX_NACHBARN = 24


def projekt_loesungen(model: Model, bib: Any) -> dict[str, Any]:
    """Je Einsatz (Präfix): Lösung, Version, Zustand der Teile, Nachweisstand, Einsatzgrenzen, Montage, Versuche."""
    from ..loesungen.rezept import teil_zustand
    verf = bib.verfuegbar()
    einsaetze: dict[str, dict[str, Any]] = {}
    for part in model.parts:
        q = part.quelle
        if q is None:
            continue
        e = einsaetze.get(q.praefix)
        if e is None:
            try:
                r, st = bib.hole(q.loesung, q.version, auch_vorschlag=True)
                bekannt = r.hash == q.hash
            except CadError:
                r, st, bekannt = None, "unbekannt", False
            neu = verf.get(q.loesung)
            e = einsaetze[q.praefix] = {
                "praefix": q.praefix, "loesung": q.loesung, "version": q.version, "hash": q.hash, "eingaben": q.eingaben,
                "name": r.name if r is not None else q.loesung, "bibliothek": st if bekannt else "nicht in dieser Bibliothek",
                "teile": [], "nachweis": bib.nachweis_stand(q.loesung, q.hash),
                "grenzen": r.grenzen.model_dump(mode="json") if r is not None and bekannt else None,
                "versuche": [v.model_dump(mode="json") for v in r.versuche] if r is not None and bekannt else [],
                "dauertest": r.dauertest.model_dump(mode="json") if r is not None and bekannt and r.dauertest else None,
                "neuere_version": neu[0].version if neu is not None and neu[0].version > q.version else None,
                "masse_text": _masse_text(r, q.eingaben) if r is not None and bekannt else ""}
        z = teil_zustand(model, part)
        e["teile"].append({"id": part.id, "label": part.label or part.id, "zustand": z})
    out = list(einsaetze.values())
    for e in out:
        e["veraendert"] = any(t["zustand"] != "unverändert" for t in e["teile"])
        if e["veraendert"]:
            e["hinweis"] = "Teile verändert: Nachweise der Bibliothek gelten nicht, die Variante muss ihre Eignung neu zeigen"
    return {"einsaetze": out}


def _masse_text(r: Any, eingaben: dict[str, Any]) -> str:
    """Eingaben dieses Einsatzes lesbar, z. B. 'Stiftdurchmesser 3 mm, Scharnierlänge 40 mm'."""
    out = []
    for k, e in r.eingaben.items():
        if k in eingaben:
            v = eingaben[k]
            out.append(f"{e.label} {v:g} {e.einheit}" if isinstance(v, (int, float)) else f"{e.label} {v}")
    return ", ".join(out)


def _teile_ids(model: Model) -> list[str]:
    return [p.id for p in model.parts] + [i.id for i in model.assembly.instances]


def auswirkung(project: Any, engine: Any, b: dict[str, Any]) -> dict[str, Any]:
    from . import insight
    m = project.require_model()
    teil = b.get("teil")
    pid = b.get("parameter")
    if not pid:
        if not teil:
            raise CadError("SCHEMA_INVALID", "parameter oder teil angeben", path="parameter")
        dep = insight.dependencies(m, str(teil))
        cands = []
        for k in dep["parameters"] + dep["parameters_indirect"]:
            p = m.parameters.get(k)
            if p is None:
                continue
            cands.append({"id": k, "label": p.label or k, "wert": p.value, "kind": p.kind, "abgeleitet": p.expr is not None,
                          "gesperrt": bool(p.locked), "direkt": k in dep["parameters"]})
        cands.sort(key=lambda c: (c["abgeleitet"], not c["direkt"], c["id"]))
        return {"teil": teil, "kandidaten": cands}
    pid = str(pid)
    p = m.parameters.get(pid)
    if p is None:
        raise CadError("NOT_FOUND", f"Parameter '{pid}' nicht gefunden", path="parameter")
    if p.expr is not None:
        dep = insight.dependencies(m, pid)
        raise CadError("SCHEMA_INVALID", f"'{pid}' ist abgeleitet", path="parameter",
                       hint="Einen der Ausgangswerte ändern: " + ", ".join(dep["depends_on"]) if dep["depends_on"] else "Formel ändern")
    delta = b.get("delta")
    wert = b.get("wert")
    if wert is None:
        if isinstance(delta, bool) or not isinstance(delta, (int, float)) or not math.isfinite(float(delta)):
            raise CadError("SCHEMA_INVALID", "delta (Zahl) oder wert angeben", path="delta")
        wert = float(p.value or 0) + float(delta)
    if isinstance(wert, bool) or not isinstance(wert, (int, float)) or not math.isfinite(float(wert)):
        raise CadError("SCHEMA_INVALID", "wert muss eine Zahl sein", path="wert")
    wert = float(wert)
    hinweise = []
    if p.locked:
        hinweise.append(f"'{pid}' ist gesperrt: übernehmen erst nach bewusstem Entsperren")
    if (p.min is not None and wert < p.min) or (p.max is not None and wert > p.max):
        hinweise.append(f"{wert:g} liegt außerhalb der Grenzen [{p.min if p.min is not None else '…'} … {p.max if p.max is not None else '…'}]")
    cmd = {"op": "set_parameter", "id": pid, "value": wert}
    # Gesperrte Parameter: Auswirkung trotzdem zeigen (Was-wäre-wenn), ohne Sperre im Plan aufzuheben
    data = dump_model(m)
    data["parameters"][pid] = {**data["parameters"][pid], "value": wert}
    data["parameters"][pid].pop("locked", None)
    data["parameters"][pid].pop("min", None)
    data["parameters"][pid].pop("max", None)
    from ..core.model import parse_model
    try:
        new = parse_model(data)
        new = apply_commands(new, parse_commands([]), "user")
    except CadError as e:
        return {"parameter": pid, "alt": p.value, "neu": wert, "hinweise": hinweise, "fehler": e.to_list(), "commands": []}
    bo = engine.call("build", model_data=dump_model(m), mesh=False)
    bn = engine.call("build", model_data=dump_model(new), mesh=False)
    d = insight.diff(m, new, bo, bn, None, None)
    changed = [x["id"] for x in d["parts"] if x.get("change") not in ("unchanged", None)]
    ids = _teile_ids(m)
    pairs = []
    for a in changed:
        for c in ids:
            if c != a and (c, a) not in pairs and (a, c) not in pairs:
                pairs.append((a, c))
    pairs = pairs[:MAX_NACHBARN]
    tests = [{"id": f"nb_{i}", "label": f"Abstand {a}–{c}", "type": "abstand", "a": a, "b": c, "min": 0, "hard": False}
             for i, (a, c) in enumerate(pairs)]
    ro = engine.call("report", model_data=dump_model(m), tests=tests or None)
    rn = engine.call("report", model_data=dump_model(new), tests=tests or None)
    dd = insight.diff(m, new, bo, bn, ro, rn)
    vo = {c["id"]: c for c in ro["checks"]}
    vn = {c["id"]: c for c in rn["checks"]}
    nachbarn = []
    for i, (a, c) in enumerate(pairs):
        x, y = vo.get(f"test.nb_{i}", {}), vn.get(f"test.nb_{i}", {})
        va, vb = x.get("value"), y.get("value")
        if va is None and vb is None:
            continue
        e = {"a": a, "b": c, "alt": va, "neu": vb, "delta": None if va is None or vb is None else round(vb - va, 4)}
        if vb is not None and vb < 1e-3 and (va is None or va >= 1e-3):
            e["folge"] = "berührt oder durchdringt jetzt"
        elif e["delta"] is not None and abs(e["delta"]) > 1e-4:
            e["folge"] = "Spalt kleiner" if e["delta"] < 0 else "Spalt größer"
        nachbarn.append(e)
    nachbarn.sort(key=lambda e: (e.get("folge") != "berührt oder durchdringt jetzt", -(abs(e["delta"]) if e["delta"] is not None else 0)))
    checks = [c for c in dd["checks_changed"] if not c["id"].startswith("test.nb_")]
    return {"parameter": pid, "label": p.label or pid, "alt": p.value, "neu": wert, "hinweise": hinweise,
            "parameter_geaendert": d["parameters"], "teile": [x for x in d["parts"] if x["id"] in changed],
            "nachbarn": [e for e in nachbarn if e.get("folge")] or nachbarn[:6], "pruefungen": checks,
            "anforderungen": [r for r in dd["requirements"] if r["old_status"] != r["new_status"] or r["old_value"] != r["new_value"]],
            "commands": [] if p.locked else [cmd], "base_revision": project.revision}


# ---------------------------------------------------------------- Projektpaket: Montageanleitung und Prüfbericht mit offenen Punkten

_ST = {"pass": "bestanden", "warn": "Hinweis", "fail": "nicht bestanden", "error": "Fehler", "unknown": "ungeprüft"}


def _md(s: Any) -> str:
    return str(s if s is not None else "").replace("|", "/").replace("\n", " ").strip()


def paket_texte(name: str, revision: str, model: Model, rep: dict[str, Any], einsaetze: list[dict[str, Any]], version: str,
                datum: str) -> dict[str, str]:
    """Liefert {'MONTAGE.md': …, 'PRUEFBERICHT.md': …}. Beschreibt nur, was im Modell und in den Prüfungen steht."""
    druck = [p for p in model.parts if p.role == "print"]
    bezug = [p for p in model.parts if p.role != "print"]
    offen: list[str] = []
    for c in rep["checks"]:
        if c["status"] in ("fail", "error", "warn", "unknown"):
            offen.append(f"{_ST[c['status']].capitalize()}: {_md(c.get('label') or c['id'])} – {_md(c.get('message'))}")
    for mc in model.manual_checks:
        offen.append(f"Von Hand prüfen: {_md(mc.text)}")
    for e in einsaetze:
        if e["veraendert"]:
            offen.append(f"{_md(e['name'])} ({e['praefix']}): Teile verändert – Eignung der Variante durch Versuch zeigen")
        if e["nachweis"]["stufe"] not in ("gedruckt", "dauertest") or e["veraendert"]:
            for v in e["versuche"]:
                offen.append(f"Versuch nach dem Druck: {_md(e['name'])} – {_md(v['name'])}: {_md(v['messgroesse'])}"
                             + _ziel(v))
        if e.get("dauertest") and e["nachweis"]["stufe"] != "dauertest":
            offen.append(f"Dauertest offen: {_md(e['name'])} – {e['dauertest']['ziel']} {_md(e['dauertest']['groesse'])}")
        if e["nachweis"]["fehlgeschlagen"]:
            offen.append(f"Bekannte Fehlschläge dieser Lösung ({e['nachweis']['fehlgeschlagen']}): "
                         + "; ".join(_md(x) for x in e["nachweis"]["fehlerbilder"]))
    s = rep["summary"]
    pb = [f"# Prüfbericht – {name}", "", f"Revision {revision} · KOMBA Factory {version} · {datum}", "",
          f"Ergebnis: {s.get('pass', 0)} bestanden, {s.get('warn', 0)} Hinweise, {s.get('fail', 0)} nicht bestanden, "
          f"{s.get('unknown', 0)} ungeprüft." + (" Blockierend: " + ", ".join(rep["blocking"]) if rep.get("blocking") else ""), "",
          "Bewegungswege sind an den angegebenen Stellungen geprüft; ein lückenloser Nachweis zwischen den Stellungen steht im Prüfstand "
          "(gründliche Prüfung) und in den Nachweisen der Lösungen.", "", "## Offene Punkte", ""]
    pb += [f"- [ ] {x}" for x in offen] or ["- keine"]
    pb += ["", "## Prüfungen", "", "| Prüfung | Ergebnis | Meldung |", "|---|---|---|"]
    pb += [f"| {_md(c.get('label') or c['id'])} | {_ST.get(c['status'], c['status'])} | {_md(c.get('message'))} |" for c in rep["checks"]]
    if einsaetze:
        pb += ["", "## Eingesetzte Lösungen und Nachweise", "", "| Lösung | Version | Teile | Nachweis | Fehlschläge |", "|---|---|---|---|---|"]
        for e in einsaetze:
            pb.append(f"| {_md(e['name'])} ({e['praefix']}) | v{e['version']} | "
                      + ", ".join(f"{t['id']} ({t['zustand']})" for t in e["teile"])
                      + f" | {e['nachweis']['stufe_label']} | {e['nachweis']['fehlgeschlagen']} |")
    mo = [f"# Montageanleitung – {name}", "", f"Revision {revision} · {datum}", "", "## Teile", "", "| Teil | Art | Material |", "|---|---|---|"]
    mo += [f"| {_md(p.label or p.id)} | Druckteil | {_md(p.material_label)} |" for p in druck]
    mo += [f"| {_md(p.label or p.id)} | Bezug/Zukauf | {_md(p.material_label)} |" for p in bezug]
    zukauf = [(e["name"], f, e.get("masse_text", "")) for e in einsaetze if e.get("grenzen") for f in e["grenzen"]["fremdteile"]]
    if zukauf:
        mo += ["", "## Zukaufteile", ""] + [f"- {f['anzahl']}× {_md(f['text'])} ({_md(n)}{'; ' + _md(mt) if mt else ''})"
                                            for n, f, mt in zukauf]
    mo += ["", "## Schritte", ""]
    n = 1
    for e in einsaetze:
        if e.get("grenzen") and e["grenzen"]["montage"]:
            mo.append(f"### {_md(e['name'])} ({e['praefix']})")
            mo.append("")
            for st in e["grenzen"]["montage"]:
                mo.append(f"{n}. {_md(st)}")
                n += 1
            mo.append("")
    js = model.assembly.joints
    if js:
        mo += ["### Bewegliche Verbindungen", ""]
        for j in js:
            art = {"revolute": "dreht", "prismatic": "schiebt", "fixed": "fest"}[j.type]
            rng = "" if j.min is None or j.max is None else f" von {j.min:g} bis {j.max:g} {'°' if j.type == 'revolute' else 'mm'}"
            mo.append(f"{n}. {_md(j.label or j.id)}: {_md(j.child)} {art} gegenüber {_md(j.parent or 'Grundlage')} um {j.axis}{rng}; "
                      "nach dem Zusammenbau von Hand über den ganzen Weg bewegen.")
            n += 1
        mo.append("")
    if n == 1:
        mo += ["Keine Montageschritte hinterlegt: Teile nach Modell zusammensetzen und mit dem Prüfbericht abgleichen.", ""]
    vs = [(e["name"], v) for e in einsaetze for v in e["versuche"]]
    if vs:
        mo += ["## Versuche nach dem Druck", "", "Ergebnisse in der App als Nachweis eintragen (Lösungen → Nachweis); Fehlschläge bleiben sichtbar.", ""]
        mo += [f"- {_md(nm)} – {_md(v['name'])}: {_md(v['messgroesse'])}{_ziel(v)}. {_md(v['methode'])}" for nm, v in vs]
    return {"MONTAGE.md": "\n".join(mo) + "\n", "PRUEFBERICHT.md": "\n".join(pb) + "\n"}


def _ziel(v: dict[str, Any]) -> str:
    lo, hi, u = v.get("ziel_min"), v.get("ziel_max"), v.get("einheit", "")
    if lo is not None and hi is not None:
        return f" (Ziel {lo:g}–{hi:g} {u})"
    if lo is not None:
        return f" (Ziel ≥ {lo:g} {u})"
    if hi is not None:
        return f" (Ziel ≤ {hi:g} {u})"
    return ""
