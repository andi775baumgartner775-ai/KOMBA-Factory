"""Aufträge für den autonomen Modus (B-03, B-11 bis B-14).

Ein Auftrag beschreibt, was ein Agent in seiner Arbeitskopie erreichen soll und was er nicht anfassen darf:
Ziel (Text), änderbare Teile, zusätzliche Sperren, harte Anforderungen (müssen gelten), weiche Anforderungen
(Ziele mit Gewicht), Prüfprofil und Grenzen (Iterationen, Zeit, Kernelaufbauten).

Grundsätze:
- Harte Anforderungen werden **vor** jeder Optimierung geprüft. Sind sie mit den Sperren unvereinbar, gibt es
  einen Konflikt mit Alternativen statt eines Laufs.
- Unbekanntes bleibt unbekannt: was nicht berechnet werden kann, heißt „nicht belegt“, nie „bestanden“.
- Der Auftrag ändert keine Projektdaten; er gilt nur für die Sitzung des Agenten.
"""
from __future__ import annotations

from typing import Any, Literal

from pydantic import Field

from ..core.errors import CadError
from ..core.model import Expr, Id, Model, Number, Strict
from ..core.validate import validate_semantics


class HartAnforderung(Strict):
    id: Id
    label: str = Field(max_length=200)
    expr: Expr
    min: Number | None = None
    max: Number | None = None


class WeichAnforderung(Strict):
    id: Id
    label: str = Field(max_length=200)
    expr: Expr
    ziel: Literal["min", "max"] = "min"
    gewicht: Number = Field(default=1.0, gt=0, le=100)


class Grenzen(Strict):
    iterationen: int = Field(default=8, ge=1, le=30, description="Prüfläufe der Arbeitskopie")
    minuten: Number = Field(default=5, gt=0, le=60)
    aufbauten: int = Field(default=20, ge=1, le=200, description="Kernelaufbauten (Ressourcengrenze)")
    varianten: int = Field(default=3, ge=1, le=4)


class Auftrag(Strict):
    ziel: str = Field(min_length=1, max_length=2000)
    teile: list[Id] | None = Field(default=None, description="Nur diese Teile dürfen sich ändern (None = alle)")
    sperren: list[Id] = Field(default_factory=list, max_length=100, description="Zusätzlich gesperrte Parameter")
    hart: list[HartAnforderung] = Field(default_factory=list, max_length=30)
    weich: list[WeichAnforderung] = Field(default_factory=list, max_length=30)
    pruefprofil: Literal["schnell", "voll"] = "voll"
    grenzen: Grenzen = Field(default_factory=Grenzen)


def parse_auftrag(raw: Any) -> Auftrag:
    from pydantic import ValidationError
    try:
        return Auftrag.model_validate(raw)
    except ValidationError as e:
        raise CadError("SCHEMA_INVALID", "Auftrag ungültig: " + "; ".join(
            f"{'/'.join(str(x) for x in err['loc'])}: {err['msg']}" for err in e.errors(include_url=False))) from None


def _refs(expr: Any) -> set[str]:
    out: set[str] = set()
    if isinstance(expr, dict):
        if "ref" in expr and isinstance(expr["ref"], str):
            out.add(expr["ref"])
        for v in expr.values():
            out |= _refs(v)
    elif isinstance(expr, list):
        for v in expr:
            out |= _refs(v)
    return out


def _closure(model: Model, ids: set[str]) -> set[str]:
    """Alle freien Parameter, von denen die Ausdrücke abhängen (abgeleitete aufgelöst)."""
    seen, todo = set(), list(ids)
    while todo:
        i = todo.pop()
        if i in seen:
            continue
        seen.add(i)
        p = model.parameters.get(i)
        if p is not None and p.expr is not None:
            todo.extend(_refs(p.expr.model_dump(mode="json") if hasattr(p.expr, "model_dump") else p.expr))
    return {i for i in seen if i in model.parameters and model.parameters[i].expr is None}


def locked(model: Model, a: Auftrag) -> set[str]:
    return {k for k, p in model.parameters.items() if p.locked} | set(a.sperren)


def evaluate(model: Model, a: Auftrag, report: dict[str, Any] | None = None) -> dict[str, Any]:
    """Harte/weiche Anforderungen am Modell auswerten; Prüfbericht nach Profil einordnen."""
    env = validate_semantics(model)
    hart, weich = [], []
    for r in a.hart:
        try:
            v = env.evaluate(r.expr, f"auftrag/hart/{r.id}")
        except CadError as e:
            hart.append({"id": r.id, "label": r.label, "status": "nicht belegt", "message": e.issues[0].message})
            continue
        ok = (r.min is None or v >= r.min - 1e-9) and (r.max is None or v <= r.max + 1e-9)
        hart.append({"id": r.id, "label": r.label, "value": round(v, 6), "min": r.min, "max": r.max, "status": "erfüllt" if ok else "verletzt"})
    score = 0.0
    for r in a.weich:
        try:
            v = env.evaluate(r.expr, f"auftrag/weich/{r.id}")
        except CadError as e:
            weich.append({"id": r.id, "label": r.label, "status": "nicht belegt", "message": e.issues[0].message})
            continue
        weich.append({"id": r.id, "label": r.label, "value": round(v, 6), "ziel": r.ziel, "gewicht": r.gewicht})
        score += (v if r.ziel == "min" else -v) * r.gewicht
    checks: dict[str, Any] = {"status": "nicht belegt", "offen": []}
    if report is not None:
        relevant = report.get("checks", [])
        if a.pruefprofil == "schnell":
            relevant = [c for c in relevant if c.get("hard") or str(c.get("id", "")).startswith(("geom.", "req."))]
        bad = [c.get("id") for c in relevant if c.get("status") in ("fail", "error")]
        unknown = [c.get("id") for c in relevant if c.get("status") in ("unknown", "unchecked")]
        checks = {"status": "verletzt" if bad or report.get("blocking") else ("teilweise belegt" if unknown else "bestanden"),
                  "fehler": bad, "offen": unknown, "blocking": report.get("blocking") or []}
    states = [h["status"] for h in hart]
    if "verletzt" in states or checks["status"] == "verletzt":
        gesamt = "nicht erfüllt"
    elif "nicht belegt" in states or checks["status"] in ("nicht belegt", "teilweise belegt"):
        gesamt = "nicht belegt"  # nie als Erfolg melden
    else:
        gesamt = "erfüllt"
    return {"hart": hart, "weich": weich, "weich_score": round(score, 6) if a.weich else None, "pruefung": checks, "gesamt": gesamt}


def precheck(model: Model, a: Auftrag) -> dict[str, Any]:
    """Vor der Optimierung: Teile vorhanden, harte Anforderungen mit Sperren vereinbar, Grenzen widerspruchsfrei."""
    issues, conflicts = [], []
    ids = {p.id for p in model.parts}
    for t in a.teile or []:
        if t not in ids:
            issues.append(f"Teil '{t}' existiert nicht")
    for s in a.sperren:
        if s not in model.parameters:
            issues.append(f"Gesperrter Parameter '{s}' existiert nicht")
    lk = locked(model, a)
    ev = evaluate(model, a)
    for r, res in zip(a.hart, ev["hart"]):
        if r.min is not None and r.max is not None and r.min > r.max:
            conflicts.append({"id": r.id, "text": f"{r.label}: Mindestwert {r.min:g} > Höchstwert {r.max:g}",
                              "alternativen": ["Grenzen der Anforderung korrigieren"]})
            continue
        if res["status"] != "verletzt":
            continue
        free = _closure(model, _refs(r.model_dump(mode="json")["expr"]))
        changeable = sorted(free - lk)
        if not changeable:
            conflicts.append({"id": r.id, "text": f"{r.label} ist verletzt ({res['value']:g}) und hängt nur von gesperrten oder festen Werten ab"
                              + (f" ({', '.join(sorted(free))})" if free else ""),
                              "alternativen": [f"Sperre von '{x}' für diesen Auftrag lösen" for x in sorted(free & lk)]
                              + [f"Grenze von „{r.label}“ lockern", "Auftrag ohne diese harte Anforderung starten"]})
    # zwei harte Anforderungen auf demselben Ausdruck mit disjunkten Bereichen
    seen: dict[str, HartAnforderung] = {}
    for r in a.hart:
        k = str(r.model_dump(mode="json")["expr"])
        if k in seen:
            o = seen[k]
            lo = max(x for x in (r.min, o.min, float("-inf")) if x is not None)
            hi = min(x for x in (r.max, o.max, float("inf")) if x is not None)
            if lo > hi:
                conflicts.append({"id": f"{o.id}+{r.id}", "text": f"„{o.label}“ und „{r.label}“ verlangen unvereinbare Bereiche für denselben Wert",
                                  "alternativen": [f"„{o.label}“ als weiche Anforderung führen", f"„{r.label}“ als weiche Anforderung führen"]})
        seen[k] = r
    return {"ok": not issues and not conflicts, "fehler": issues, "konflikte": conflicts, "ausgang": ev, "gesperrt": sorted(lk)}


def scope_errors(base: Model, new: Model, a: Auftrag) -> list[str]:
    """Änderungen außerhalb des Auftrags: fremde Teile, gesperrte Parameter."""
    out = []
    if a.teile is not None:
        bo = {p.id: p.model_dump(mode="json") for p in base.parts}
        for p in new.parts:
            if p.id not in a.teile and bo.get(p.id) != p.model_dump(mode="json"):
                out.append(f"Teil '{p.id}' liegt außerhalb des Auftrags")
        for pid in bo:
            if pid not in a.teile and pid not in {p.id for p in new.parts}:
                out.append(f"Teil '{pid}' liegt außerhalb des Auftrags (entfernt)")
        changed = {k for k in set(base.parameters) | set(new.parameters)
                   if (base.parameters.get(k) and base.parameters[k].model_dump(mode="json")) != (new.parameters.get(k) and new.parameters[k].model_dump(mode="json"))}
        if changed:
            for p in base.parts:
                if p.id in a.teile:
                    continue
                deps = _closure(base, _refs(p.model_dump(mode="json")))
                hit = sorted(changed & (deps | _refs(p.model_dump(mode="json"))))
                if hit:
                    out.append(f"Parameter {', '.join(hit)} wirkt auf Teil '{p.id}' außerhalb des Auftrags")
    for s in a.sperren:
        o, n = base.parameters.get(s), new.parameters.get(s)
        if (o and o.model_dump(mode="json")) != (n and n.model_dump(mode="json")):
            out.append(f"Parameter '{s}' ist im Auftrag gesperrt")
    return out
