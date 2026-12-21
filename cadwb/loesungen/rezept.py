"""Rezepte der Lösungsbibliothek (Vision §2 und §3).

Ein Rezept beschreibt eine vollständige, parametrische Lösung (Gelenk, Führung, Verschluss, Halter …) oder ein
Werkzeug, das eine KI selbst entwickelt hat. Es ist rein deklarativ: Eingaben mit Grenzen, Bedingungen, gewöhnliche
Befehle der App, ausführbare Prüfungen, Testfälle und die Einsatzgrenzen in Klartext. Es enthält keinen ausführbaren
Code. Darum kann auch ein Agent eines vorschlagen; dauerhaft verfügbar wird es erst nach bestandenem Selbsttest und
Freigabe durch den Menschen.

Platzhalter in Befehlen und Prüfungen:
- ``{p}`` wird durch das Präfix des Einsatzes ersetzt (z. B. ``sc1_``). Formeln wie ``"{p}breite/2"`` bleiben damit
  parametrisch im Projekt: die Eingaben werden Projektparameter ``<präfix><name>``.
- Ein Text, der mit ``=`` beginnt, wird beim Einsetzen berechnet (Zahl). Erlaubt: Eingaben, ``berechnet``, ``x``, ``y``,
  ``z`` (Einsatzpunkt), + − * / ** %, Klammern, sin cos tan asin acos atan atan2 sqrt min max abs floor ceil round
  radians degrees, pi.
"""
from __future__ import annotations

import ast
import copy
import math
import re
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, ValidationError, field_validator, model_validator

from ..core.errors import CadError
from ..core.jsonio import content_hash

ID = r"^[a-z][a-z0-9_]{0,40}$"
NAME = r"^[a-z][a-z0-9_]{0,20}$"
KATEGORIEN = {"gelenk": "Gelenke", "fuehrung": "Führungen", "getriebe": "Getriebe", "rastung": "Rastungen", "verschluss": "Verschlüsse",
              "gehaeuse": "Gehäuse", "halterung": "Halterungen", "befestigung": "Befestigungen", "werkzeug": "Werkzeuge"}
MAX_TEXT = 300


class _S(BaseModel):
    model_config = ConfigDict(extra="forbid")


class Eingabe(_S):
    label: str = Field(max_length=80)
    einheit: Literal["mm", "°", "Stück", "N", "Faktor"] = "mm"
    art: Literal["length", "wall", "clearance", "angle", "count", "factor"] = "length"
    standard: float
    min: float
    max: float
    hinweis: str = Field(default="", max_length=MAX_TEXT)

    @model_validator(mode="after")
    def _chk(self) -> "Eingabe":
        if not (math.isfinite(self.min) and math.isfinite(self.max) and math.isfinite(self.standard)):
            raise ValueError("Grenzen und Standard müssen endliche Zahlen sein")
        if not self.min <= self.standard <= self.max:
            raise ValueError(f"Standard {self.standard:g} liegt nicht in [{self.min:g} … {self.max:g}]")
        return self


class Bedingung(_S):
    """Zusammenhang zwischen Eingaben, als Formel über ``{p}<name>`` mit min/max. Wird beim Einsetzen geprüft und beim
    Einsetzen durch den Menschen zusätzlich als harte Anforderung ins Projekt übernommen."""
    expr: str = Field(max_length=200)
    min: float | None = None
    max: float | None = None
    meldung: str = Field(max_length=MAX_TEXT)


class Fremdteil(_S):
    text: str = Field(max_length=160)
    anzahl: int = Field(default=1, ge=1, le=100)
    bibliothek: str | None = Field(default=None, pattern=ID, description="Eintrag der Bauteilbibliothek, falls vorhanden")


class Grenzen(_S):
    """Einsatzgrenzen in Klartext (Vision §3). Leere Angaben werden als 'nicht angegeben' gezeigt, nie erfunden."""
    masse: str = Field(default="", max_length=MAX_TEXT)
    spiel: str = Field(default="", max_length=MAX_TEXT)
    bewegungsraum: str = Field(default="", max_length=MAX_TEXT)
    druckrichtung: str = Field(default="", max_length=MAX_TEXT)
    material: str = Field(default="", max_length=MAX_TEXT)
    montage: list[str] = Field(default_factory=list, max_length=20)
    fremdteile: list[Fremdteil] = Field(default_factory=list, max_length=20)
    fehlerbilder: list[str] = Field(default_factory=list, max_length=20)


class Faehigkeit(_S):
    """Messbare Leistung für die Funktionssuche, z. B. Öffnungswinkel 95–135 °. Bereich aus einer Eingabe oder fest."""
    groesse: str = Field(max_length=60)
    einheit: Literal["mm", "°", "Stück", "N", "Zyklen"]
    eingabe: str | None = Field(default=None, pattern=NAME)
    min: float | None = None
    max: float | None = None
    text: str = Field(default="", max_length=160)


class Testfall(_S):
    name: str = Field(max_length=80)
    eingaben: dict[str, float] = Field(default_factory=dict)
    erwartet: Literal["gueltig", "ungueltig"] = "gueltig"
    meldung_enthaelt: str | None = Field(default=None, max_length=120)


class Versuch(_S):
    """Vorschlag für einen praktischen Versuch mit messbarem Erfolgskriterium (Vision §4)."""
    name: str = Field(max_length=120)
    messgroesse: str = Field(max_length=80)
    einheit: str = Field(max_length=20)
    ziel_min: float | None = None
    ziel_max: float | None = None
    methode: str = Field(max_length=MAX_TEXT)


class Dauertest(_S):
    groesse: str = Field(default="Zyklen", max_length=60)
    ziel: int = Field(ge=1, le=10_000_000)


class Rezept(_S):
    format: Literal["komba-loesung"]
    id: str = Field(pattern=ID)
    version: int = Field(ge=1, le=100_000)
    name: str = Field(max_length=120)
    kategorie: Literal["gelenk", "fuehrung", "getriebe", "rastung", "verschluss", "gehaeuse", "halterung", "befestigung", "werkzeug"]
    beschreibung: str = Field(max_length=1200)
    funktionen: list[str] = Field(min_length=1, max_length=20, description="Was die Lösung leistet, in Worten der Aufgabe")
    stichworte: list[str] = Field(default_factory=list, max_length=30)
    autor: Literal["eingebaut", "agent", "nutzer"] = "eingebaut"
    lizenz: str = Field(default="Teil von KOMBA Factory", max_length=120)
    eingaben: dict[str, Eingabe] = Field(min_length=1, max_length=30)
    berechnet: dict[str, str] = Field(default_factory=dict, max_length=80, description="Zwischenwerte beim Einsetzen (Formel)")
    bedingungen: list[Bedingung] = Field(default_factory=list, max_length=20)
    grenzen: Grenzen = Field(default_factory=Grenzen)
    faehigkeiten: list[Faehigkeit] = Field(default_factory=list, max_length=12)
    befehle: list[dict[str, Any]] = Field(min_length=1, max_length=120)
    pruefungen: list[dict[str, Any]] = Field(default_factory=list, max_length=30)
    testfaelle: list[Testfall] = Field(default_factory=list, max_length=30)
    versuche: list[Versuch] = Field(default_factory=list, max_length=10)
    dauertest: Dauertest | None = None
    doku: str = Field(default="", max_length=4000, description="Bedienung und Hinweise (Markdown)")

    @field_validator("eingaben", "berechnet")
    @classmethod
    def _names(cls, v: dict[str, Any]) -> dict[str, Any]:
        for k in v:
            if not re.fullmatch(NAME, k):
                raise ValueError(f"Ungültiger Name '{k}' (klein, a–z, 0–9, _; höchstens 21 Zeichen)")
            if k in ("x", "y", "z", "pi"):
                raise ValueError(f"Name '{k}' ist reserviert")
        return v

    @model_validator(mode="after")
    def _chk(self) -> "Rezept":
        both = set(self.eingaben) & set(self.berechnet)
        if both:
            raise ValueError(f"Name doppelt in eingaben und berechnet: {', '.join(sorted(both))}")
        for f in self.faehigkeiten:
            if f.eingabe is None and f.min is None and f.max is None:
                raise ValueError(f"Fähigkeit '{f.groesse}': Eingabe oder min/max angeben")
            if f.eingabe is not None and f.eingabe not in self.eingaben:
                raise ValueError(f"Fähigkeit '{f.groesse}': unbekannte Eingabe '{f.eingabe}'")
        for t in self.testfaelle:
            bad = set(t.eingaben) - set(self.eingaben)
            if bad:
                raise ValueError(f"Testfall '{t.name}': unbekannte Eingaben {', '.join(sorted(bad))}")
        return self

    @property
    def hash(self) -> str:
        return rezept_hash(self)


def rezept_hash(r: Rezept) -> str:
    return content_hash(r.model_dump(mode="json"))[:16]


def parse_rezept(raw: Any) -> Rezept:
    if not isinstance(raw, dict):
        raise CadError("SCHEMA_INVALID", "Rezept muss ein JSON-Objekt sein", path="rezept")
    try:
        return Rezept.model_validate(raw)
    except ValidationError as e:
        errs = [{"code": "SCHEMA_INVALID", "path": "rezept/" + "/".join(str(x) for x in er["loc"]), "message": er["msg"]}
                for er in e.errors()[:20]]
        raise CadError.from_dicts(errs) from None


# ---------------------------------------------------------------- sichere Formeln beim Einsetzen

_FUNCS: dict[str, Any] = {"sin": lambda a: math.sin(math.radians(a)), "cos": lambda a: math.cos(math.radians(a)),
                          "tan": lambda a: math.tan(math.radians(a)), "asin": lambda a: math.degrees(math.asin(a)),
                          "acos": lambda a: math.degrees(math.acos(a)), "atan": lambda a: math.degrees(math.atan(a)),
                          "atan2": lambda a, b: math.degrees(math.atan2(a, b)), "sqrt": math.sqrt, "min": min, "max": max,
                          "abs": abs, "floor": math.floor, "ceil": math.ceil, "round": round, "radians": math.radians,
                          "degrees": math.degrees}
_BIN = {ast.Add: lambda a, b: a + b, ast.Sub: lambda a, b: a - b, ast.Mult: lambda a, b: a * b, ast.Div: lambda a, b: a / b,
        ast.Pow: lambda a, b: a ** b, ast.Mod: lambda a, b: a % b}
_CMP = {ast.Lt: lambda a, b: a < b, ast.LtE: lambda a, b: a <= b, ast.Gt: lambda a, b: a > b, ast.GtE: lambda a, b: a >= b,
        ast.Eq: lambda a, b: a == b, ast.NotEq: lambda a, b: a != b}


def formel(text: str, env: dict[str, float], path: str = "") -> float:
    """Rechnet eine Formel des Rezepts aus. Winkelfunktionen arbeiten in Grad. Nur Zahlen, Namen aus env und erlaubte
    Funktionen; alles andere ist ein Fehler (kein eval)."""
    if not isinstance(text, str) or len(text) > 300:
        raise CadError("SCHEMA_INVALID", "Formel fehlt oder ist zu lang", path=path)
    try:
        tree = ast.parse(text.strip(), mode="eval")
    except SyntaxError:
        raise CadError("SCHEMA_INVALID", f"Formel '{text}' ist nicht lesbar", path=path) from None
    depth = [0]

    def ev(n: ast.AST) -> Any:
        depth[0] += 1
        if depth[0] > 400:
            raise CadError("EXPR_TOO_DEEP", "Formel zu verschachtelt", path=path)
        if isinstance(n, ast.Expression):
            return ev(n.body)
        if isinstance(n, ast.Constant) and isinstance(n.value, (int, float)) and not isinstance(n.value, bool):
            return float(n.value)
        if isinstance(n, ast.Name):
            if n.id == "pi":
                return math.pi
            if n.id not in env:
                raise CadError("REF_MISSING", f"Formel '{text}': unbekannter Name '{n.id}'", path=path)
            return float(env[n.id])
        if isinstance(n, ast.UnaryOp) and isinstance(n.op, (ast.USub, ast.UAdd)):
            v = ev(n.operand)
            return -v if isinstance(n.op, ast.USub) else v
        if isinstance(n, ast.BinOp) and type(n.op) in _BIN:
            a, b = ev(n.left), ev(n.right)
            if isinstance(n.op, (ast.Div, ast.Mod)) and b == 0:
                raise CadError("DIV_ZERO", f"Formel '{text}': Division durch 0", path=path)
            if isinstance(n.op, ast.Pow) and abs(b) > 16:
                raise CadError("OUT_OF_RANGE", f"Formel '{text}': Exponent zu groß", path=path)
            return _BIN[type(n.op)](a, b)
        if isinstance(n, ast.Compare) and len(n.ops) == 1 and type(n.ops[0]) in _CMP:
            return 1.0 if _CMP[type(n.ops[0])](ev(n.left), ev(n.comparators[0])) else 0.0
        if isinstance(n, ast.BoolOp):
            vals = [ev(v) for v in n.values]
            return 1.0 if (all(vals) if isinstance(n.op, ast.And) else any(vals)) else 0.0
        if isinstance(n, ast.IfExp):
            return ev(n.body) if ev(n.test) else ev(n.orelse)
        if isinstance(n, ast.Call) and isinstance(n.func, ast.Name) and n.func.id in _FUNCS and not n.keywords and len(n.args) <= 4:
            try:
                return float(_FUNCS[n.func.id](*[ev(a) for a in n.args]))
            except (ValueError, TypeError, OverflowError):
                raise CadError("OUT_OF_RANGE", f"Formel '{text}': {n.func.id}() außerhalb des Definitionsbereichs", path=path) from None
        raise CadError("SCHEMA_INVALID", f"Formel '{text}': nicht erlaubter Ausdruck", path=path)

    v = ev(tree)
    if not math.isfinite(v):
        raise CadError("NOT_FINITE", f"Formel '{text}' ergibt keine endliche Zahl", path=path)
    return v


def _num_out(v: float) -> float | int:
    r = round(v, 6)
    return int(round(r)) if abs(r - round(r)) < 1e-9 and abs(r) < 1e12 else r


def _fill(obj: Any, pre: str, env: dict[str, float], path: str) -> Any:
    if isinstance(obj, dict):
        return {k.replace("{p}", pre): _fill(v, pre, env, f"{path}/{k}") for k, v in obj.items()}
    if isinstance(obj, list):
        return [_fill(v, pre, env, f"{path}/{i}") for i, v in enumerate(obj)]
    if isinstance(obj, str):
        s = obj.replace("{p}", pre)
        if s.startswith("="):
            return _num_out(formel(s[1:], env, path))
        return s
    return obj


# ---------------------------------------------------------------- Einsetzen

def werte(r: Rezept, eingaben: dict[str, Any] | None) -> dict[str, float]:
    """Eingaben mit Standardwerten ergänzen und gegen die Grenzen prüfen."""
    eingaben = dict(eingaben or {})
    bad = set(eingaben) - set(r.eingaben)
    if bad:
        raise CadError("SCHEMA_INVALID", f"Unbekannte Eingaben: {', '.join(sorted(bad))}", path="eingaben",
                       hint="Eingaben: " + ", ".join(r.eingaben))
    out: dict[str, float] = {}
    for k, e in r.eingaben.items():
        v = eingaben.get(k, e.standard)
        if isinstance(v, bool) or not isinstance(v, (int, float)) or not math.isfinite(float(v)):
            raise CadError("SCHEMA_INVALID", f"Eingabe '{k}' muss eine Zahl sein", path=f"eingaben/{k}")
        v = float(v)
        if v < e.min - 1e-9 or v > e.max + 1e-9:
            raise CadError("OUT_OF_RANGE", f"{e.label} = {v:g} {e.einheit} liegt außerhalb der Einsatzgrenzen [{e.min:g} … {e.max:g}]",
                           path=f"eingaben/{k}", hint=e.hinweis or "Wert innerhalb der Grenzen wählen oder eine andere Lösung suchen")
        if e.einheit == "Stück" and abs(v - round(v)) > 1e-9:
            raise CadError("SCHEMA_INVALID", f"{e.label} muss ganzzahlig sein", path=f"eingaben/{k}")
        out[k] = v
    return out


def _env(r: Rezept, vals: dict[str, float], at: tuple[float, float, float]) -> dict[str, float]:
    env = {**vals, "x": float(at[0]), "y": float(at[1]), "z": float(at[2])}
    for k, f in r.berechnet.items():
        env[k] = formel(f, env, f"berechnet/{k}")
    return env


def bedingungen_pruefen(r: Rezept, vals: dict[str, float], pre: str = "p_") -> None:
    envp = {pre + k: v for k, v in vals.items()}
    for i, b in enumerate(r.bedingungen):
        v = formel(b.expr.replace("{p}", pre), envp, f"bedingungen/{i}")
        if (b.min is not None and v < b.min - 1e-9) or (b.max is not None and v > b.max + 1e-9):
            raise CadError("REQUIREMENT_VIOLATED", b.meldung, path=f"bedingungen/{i}",
                           hint=f"{b.expr.replace('{p}', '')} = {v:g}, erlaubt "
                                + " und ".join(x for x in [f">= {b.min:g}" if b.min is not None else "", f"<= {b.max:g}" if b.max is not None else ""] if x))


def freies_praefix(r: Rezept, model: Any) -> str:
    base = "".join(w[0] for w in r.id.split("_") if w)[:6] or "l"
    if not base[0].isalpha():
        base = "l" + base
    used = set(model.parameters) | {p.id for p in model.parts} | {x.id for x in model.assembly.joints} | \
        {x.id for x in model.assembly.instances} | {x.id for x in model.assembly.motions} | {t.id for t in model.tests}
    n = 1
    while any(u.startswith(f"{base}{n}_") for u in used):
        n += 1
    return f"{base}{n}_"


def aufloesen(r: Rezept, eingaben: dict[str, Any] | None, model: Any, praefix: str | None = None,
              at: tuple[float, float, float] = (0.0, 0.0, 0.0), sperren: bool = True,
              regeln: dict[str, Any] | None = None) -> dict[str, Any]:
    """Rezept in gewöhnliche Befehle auflösen.

    Ergebnis: commands (Parameter, Teile, Baugruppe), tests (ausführbare Prüfungen), requirements (Bedingungen als harte
    Anforderungen), notes, quelle. Prüfungen und Anforderungen setzt nur der Mensch ins Projekt (Agentenregel)."""
    from ..core.commands import apply_commands, parse_commands
    from ..core.model import dump_model

    pre = praefix or freies_praefix(r, model)
    if not re.fullmatch(r"^[a-z][a-z0-9]{0,11}_$", pre):
        raise CadError("SCHEMA_INVALID", "Präfix: Kleinbuchstabe, dann bis zu 11 Zeichen a–z/0–9, am Ende '_'", path="praefix")
    vals = werte(r, eingaben)
    bedingungen_pruefen(r, vals, pre)
    env = _env(r, vals, at)
    cmds: list[dict[str, Any]] = []
    for k, e in r.eingaben.items():
        cmds.append({"op": "add_parameter", "id": pre + k, "parameter": {
            "value": _num_out(vals[k]), "min": e.min, "max": e.max, "kind": e.art, **({"locked": True} if sperren else {}),
            "label": f"{e.label} ({r.name})"[:120]}})
    body = _fill(copy.deepcopy(r.befehle), pre, env, "befehle")
    cmds += body
    from ..core.bausteine import expand, has_macros
    bnotes: list[str] = []
    if has_macros(cmds):   # Bausteine (Schnapphaken, Gewinde …) zu gewöhnlichen, sichtbaren Schritten auflösen
        cmds, bnotes = expand(cmds, model, regeln or {})
    tests = _fill(copy.deepcopy(r.pruefungen), pre, env, "pruefungen")
    reqs = []
    for i, b in enumerate(r.bedingungen):
        reqs.append({"op": "set_requirement", "requirement": {
            "id": f"{pre}b{i + 1}", "label": b.meldung[:200], "expr": b.expr.replace("{p}", pre),
            **({"min": b.min} if b.min is not None else {}), **({"max": b.max} if b.max is not None else {}), "hard": True}})
    # Herkunft je Teil: Hash der normalisierten Schritte, damit spätere Änderungen erkennbar sind
    try:
        trial = apply_commands(model, parse_commands(cmds), "user")
    except CadError as e:
        for it in e.issues:
            it.message = f"Rezept '{r.id}' v{r.version}: {it.message}"
        raise
    from ..core.jsonio import content_hash as _h
    h = r.hash
    new_ids = {p.id for p in trial.parts} - {p.id for p in model.parts}
    for c in cmds:
        if c.get("op") == "add_part" and isinstance(c.get("part"), dict) and c["part"].get("id") in new_ids:
            part = trial.part(c["part"]["id"])
            c["part"]["quelle"] = {"loesung": r.id, "version": r.version, "hash": h, "praefix": pre,
                                   "eingaben": {k: _num_out(v) for k, v in vals.items()},
                                   "teil_hash": _h(dump_model(trial)["parts"][[p.id for p in trial.parts].index(part.id)]["features"])[:16]}
    notes = [f"{r.name} v{r.version} eingesetzt mit Präfix {pre}"] + bnotes
    if r.grenzen.fremdteile:
        notes.append("Zukaufteile: " + "; ".join(f"{f.anzahl}× {f.text}" for f in r.grenzen.fremdteile))
    return {"praefix": pre, "eingaben": vals, "commands": cmds, "tests": tests, "requirements": reqs, "notes": notes,
            "quelle": {"loesung": r.id, "version": r.version, "hash": h}}


def teil_zustand(model: Any, part: Any) -> str:
    """'unverändert' wenn Schritte und Eingabeparameter noch der Herkunft entsprechen, sonst 'verändert'."""
    from ..core.model import dump_model
    q = part.quelle
    if q is None:
        return "ohne Herkunft"
    data = dump_model(model)
    pd = next(p for p in data["parts"] if p["id"] == part.id)
    cur = content_hash(pd["features"])[:16]
    if cur != q.teil_hash:
        return "verändert"
    for k, v in q.eingaben.items():
        prm = model.parameters.get(q.praefix + k)
        if prm is None or prm.value is None or abs(float(prm.value) - float(v)) > 1e-9:
            return "verändert"
    return "unverändert"
