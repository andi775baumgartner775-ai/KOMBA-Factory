"""Etappe C: lokale Bauteilbibliothek mit Bestand.

Regeln: keine erfundenen Herstellerangaben. Jeder Wert trägt Status (bestätigt / unbekannt / gemessen) und Quelle.
Geometrie, die einen unbekannten Wert braucht, wird erst erzeugt, wenn der Benutzer ihn gemessen eingibt.
Startdaten werden beim ersten Öffnen eingespielt; spätere Versionen ersetzen vorhandene Einträge nie still.
"""
from __future__ import annotations

import json
import math
import sqlite3
import threading
from pathlib import Path
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

from ..core.errors import CadError

START_FILE = Path(__file__).with_name("start.json")
ITEM_ID = r"^[a-z][a-z0-9_]{0,40}$"
CATEGORIES = {"normteil": "Normteile", "elektronik": "Elektronik", "antrieb": "Antriebe", "lager": "Lager",
              "verbinder": "Verbinder", "mechanismus": "Mechanismen", "magnet": "Magnete", "energie": "Batterien und Akkus",
              "dichtung": "Dichtungen", "alltag": "Alltagsteile", "eigene": "Eigene"}


class _S(BaseModel):
    model_config = ConfigDict(extra="forbid")


class LibValue(_S):
    value: float | None = None
    status: Literal["bestätigt", "unbekannt", "gemessen"]
    source: str = Field(default="", max_length=300)

    @field_validator("value")
    @classmethod
    def _fin(cls, v: float | None) -> float | None:
        if v is not None and not math.isfinite(v):
            raise ValueError("Wert muss endlich sein")
        return v


class Variant(_S):
    label: str = Field(max_length=120)
    values: dict[str, float]


class Interface(_S):
    name: str = Field(pattern=r"^[a-z][a-z0-9_]{0,30}$")
    kind: Literal["lochbild", "welle", "anschluss", "aufnahme"]
    params: list[str]
    description: str = Field(default="", max_length=300)


class LibItem(_S):
    id: str = Field(pattern=ITEM_ID)
    category: Literal["normteil", "elektronik", "antrieb", "lager", "verbinder", "mechanismus", "magnet", "energie", "dichtung",
                      "alltag", "eigene"]
    name: str = Field(max_length=160)
    tags: list[str] = Field(default_factory=list)
    version: str = Field(max_length=40)
    source: str = Field(max_length=300)
    license: str = Field(max_length=300)
    template: Literal["screw", "nut", "washer", "bearing", "nema", "board", "rod", "pulley", "box"]
    values: dict[str, LibValue]
    variants: dict[str, Variant] = Field(default_factory=dict)
    interfaces: list[Interface] = Field(default_factory=list)
    clearances: dict[str, float] = Field(default_factory=dict)
    notes: str = Field(default="", max_length=600)
    warnings: list[str] = Field(default_factory=list)

    @field_validator("values")
    @classmethod
    def _keys(cls, v: dict[str, LibValue]) -> dict[str, LibValue]:
        import re
        for k in v:
            if not re.fullmatch(r"^[a-z][a-z0-9_]{0,20}$", k):
                raise ValueError(f"Ungültiger Wertname '{k}'")
        return v


class Pack(_S):
    format: Literal["komba-bibliothek"]
    version: str
    items: list[LibItem] = Field(max_length=5000)


# ---------------------------------------------------------------- Vorlagen: vereinfachte Geometrie

TEMPLATE_NEEDS = {
    "screw": ["d", "dk", "k", "l"], "nut": ["d", "s", "m"], "washer": ["d1", "d2", "h"], "bearing": ["d", "da", "b"],
    "nema": ["flansch", "lochabstand", "loch", "bund_d", "bund_h", "welle_d", "laenge", "welle_l"],
    "board": ["breite", "tiefe", "loch", "loch_x", "loch_y", "dicke"], "rod": ["d", "l"],
    "pulley": ["wirk_d", "bohrung", "breite"], "box": ["x", "y", "z"],
}


def _features(template: str, R: Any) -> list[dict[str, Any]]:
    """R(key) liefert {"ref": param}. Ursprung: Montagefläche bzw. Mitte, Z nach oben."""
    neg = lambda e: {"mul": [e, -1]}  # noqa: E731
    half = lambda e: {"div": [e, 2]}  # noqa: E731
    if template == "screw":  # Kopf auf Z 0..k, Schaft nach unten
        return [{"id": "kopf", "op": "cylinder", "diameter": R("dk"), "height": R("k")},
                {"id": "schaft", "op": "add_cylinder", "diameter": R("d"), "height": R("l"), "at": [0, 0, neg(R("l"))]}]
    if template == "nut":
        e = {"div": [R("s"), math.cos(math.radians(30))]}
        return [{"id": "koerper", "op": "cylinder", "diameter": e, "height": R("m")},
                {"id": "gewinde", "op": "hole", "diameter": R("d"), "at": [0, 0, R("m")], "through": True}]
    if template == "washer":
        return [{"id": "scheibe", "op": "cylinder", "diameter": R("d2"), "height": R("h")},
                {"id": "loch", "op": "hole", "diameter": R("d1"), "at": [0, 0, R("h")], "through": True}]
    if template == "bearing":
        return [{"id": "ring", "op": "cylinder", "diameter": R("da"), "height": R("b")},
                {"id": "bohrung", "op": "hole", "diameter": R("d"), "at": [0, 0, R("b")], "through": True}]
    if template == "nema":  # Flanschfläche bei Z 0, Körper darunter, Bund und Welle darüber
        f = R("flansch")
        a = half(R("lochabstand"))
        feats = [{"id": "koerper", "op": "box", "size": [f, f, R("laenge")], "at": [neg(half(f)), neg(half(f)), neg(R("laenge"))]},
                 {"id": "bund", "op": "add_cylinder", "diameter": R("bund_d"), "height": R("bund_h")},
                 {"id": "welle", "op": "add_cylinder", "diameter": R("welle_d"), "height": R("welle_l"), "at": [0, 0, R("bund_h")]}]
        for i, (sx, sy) in enumerate(((1, 1), (-1, 1), (-1, -1), (1, -1)), start=1):
            feats.append({"id": f"loch{i}", "op": "hole", "diameter": R("loch"), "depth": 4.5,
                          "at": [a if sx > 0 else neg(a), a if sy > 0 else neg(a), 0]})
        return feats
    if template == "board":
        w, t = R("breite"), R("tiefe")
        ax, ay = half(R("loch_x")), half(R("loch_y"))
        feats = [{"id": "platine", "op": "box", "size": [w, t, R("dicke")], "at": [neg(half(w)), neg(half(t)), 0]}]
        for i, (sx, sy) in enumerate(((1, 1), (-1, 1), (-1, -1), (1, -1)), start=1):
            feats.append({"id": f"loch{i}", "op": "hole", "diameter": R("loch"), "through": True,
                          "at": [ax if sx > 0 else neg(ax), ay if sy > 0 else neg(ay), R("dicke")]})
        return feats
    if template == "rod":
        return [{"id": "welle", "op": "cylinder", "diameter": R("d"), "height": R("l")}]
    if template == "pulley":
        return [{"id": "rad", "op": "cylinder", "diameter": R("wirk_d"), "height": R("breite")},
                {"id": "bohrung", "op": "hole", "diameter": R("bohrung"), "at": [0, 0, R("breite")], "through": True}]
    if template == "box":
        return [{"id": "koerper", "op": "box", "size": [R("x"), R("y"), R("z")]}]
    raise CadError("SCHEMA_INVALID", f"Unbekannte Vorlage '{template}'")


def resolved_values(item: LibItem, variant: str | None, measured: dict[str, float] | None) -> dict[str, dict[str, Any]]:
    """Werte inkl. Variante und gemessener Eingaben, je mit Status und Quelle."""
    out = {k: v.model_dump() for k, v in item.values.items()}
    if variant:
        if variant not in item.variants:
            raise CadError("NOT_FOUND", f"Variante '{variant}' gibt es für '{item.id}' nicht", ids=[item.id],
                           hint="Varianten: " + ", ".join(item.variants) if item.variants else None)
        for k, x in item.variants[variant].values.items():
            out[k] = {"value": float(x), "status": "bestätigt", "source": f"Variante {item.variants[variant].label}"}
    for k, x in (measured or {}).items():
        if k not in TEMPLATE_NEEDS[item.template] and k not in out:
            raise CadError("SCHEMA_INVALID", f"'{k}' ist kein Wert von '{item.id}'")
        if not isinstance(x, (int, float)) or isinstance(x, bool) or not math.isfinite(x) or x <= 0:
            raise CadError("OUT_OF_RANGE", f"Gemessener Wert '{k}' muss eine positive Zahl sein")
        out[k] = {"value": float(x), "status": "gemessen", "source": "vom Benutzer gemessen"}
    return out


def missing_values(item: LibItem, vals: dict[str, dict[str, Any]]) -> list[dict[str, str]]:
    miss = []
    for k in TEMPLATE_NEEDS[item.template]:
        e = vals.get(k)
        if e is None or e.get("value") is None:
            miss.append({"key": k, "note": (e or {}).get("source") or ("Variante wählen" if item.variants else "Wert fehlt")})
    return miss


def insert_plan(item: LibItem, part_id: str, variant: str | None, measured: dict[str, float] | None,
                existing_params: set[str], existing_parts: set[str]) -> dict[str, Any]:
    """Befehle: Parameter je Geometriewert (Präfix Teil-ID) + Referenzteil mit Bibliotheksbezug."""
    from ..core.model import ID_RE
    if not ID_RE.fullmatch(part_id):
        raise CadError("SCHEMA_INVALID", f"Ungültige Teil-ID '{part_id}'")
    if part_id in existing_parts:
        raise CadError("ID_EXISTS", f"Teil '{part_id}' existiert bereits", ids=[part_id])
    vals = resolved_values(item, variant, measured)
    miss = missing_values(item, vals)
    if miss:
        raise CadError.many([_issue("VALUE_UNKNOWN", f"'{m['key']}' von {item.name} ist unbekannt: {m['note']}", [item.id])
                             for m in miss])
    needs = TEMPLATE_NEEDS[item.template]
    pid = {k: f"{part_id}_{k}" for k in needs}
    clash = [p for p in pid.values() if p in existing_params]
    if clash:
        raise CadError("ID_EXISTS", f"Parameter existieren bereits: {', '.join(clash)}", ids=clash, hint="Andere Teil-ID wählen")
    iface = {p for i in item.interfaces for p in i.params}
    cmds: list[dict[str, Any]] = []
    for k in needs:
        e = vals[k]
        lbl = f"{item.name}: {k}" + (" (Schnittstelle)" if k in iface else "") + (" · gemessen" if e["status"] == "gemessen" else "")
        cmds.append({"op": "add_parameter", "id": pid[k], "parameter": {"value": e["value"], "label": lbl[:120]}})
    feats = _features(item.template, lambda k: {"ref": pid[k]})
    ref = {"item": item.id, "version": item.version, "name": item.name, "category": item.category}
    if variant:
        ref["variant"] = variant
    measured_keys = sorted(k for k in needs if vals[k]["status"] == "gemessen")
    if measured_keys:
        ref["measured"] = measured_keys
    label = item.name + (f" {item.variants[variant].label}" if variant else "")
    cmds.append({"op": "add_part", "part": {"id": part_id, "label": label[:120], "role": "reference", "color": "#9aa3ad",
                                            "features": feats, "library": ref}})
    return {"item": item.id, "part": part_id, "commands": cmds, "values": {k: vals[k] for k in needs},
            "interfaces": [i.model_dump() | {"parameters": [pid[p] for p in i.params if p in pid]} for i in item.interfaces],
            "warnings": list(item.warnings)}


def _issue(code: str, msg: str, ids: list[str]) -> Any:
    from ..core.errors import Issue
    return Issue(code, msg, "", ids, None)


def swap_plan(model: Any, part_id: str, item: LibItem, variant: str | None, measured: dict[str, float] | None) -> dict[str, Any]:
    """Leitfall 2: Bauteil tauschen über benannte Schnittstellen (gleiche Vorlage).

    Liefert set_parameter-Befehle, betroffene Teile (verwenden die Parameter), Konflikte (Sperren, Grenzen).
    """
    from ..core.validate import collect_refs
    part = next((p for p in model.parts if p.id == part_id), None)
    if part is None or part.library is None:
        raise CadError("NOT_FOUND", f"'{part_id}' ist kein Bibliotheksteil", ids=[part_id])
    vals = resolved_values(item, variant, measured)
    needs = TEMPLATE_NEEDS[item.template]
    old_keys = {k for k in TEMPLATE_NEEDS.get(_template_of(model, part), [])}
    if set(needs) != old_keys:
        raise CadError("INCOMPATIBLE", f"'{item.name}' hat eine andere Bauform als '{part.label}' – Tausch nur innerhalb derselben Vorlage",
                       ids=[part_id, item.id], hint="Teil löschen und neu einfügen")
    miss = missing_values(item, vals)
    if miss:
        raise CadError.many([_issue("VALUE_UNKNOWN", f"'{m['key']}' von {item.name} ist unbekannt: {m['note']}", [item.id]) for m in miss])
    cmds, changes, conflicts = [], [], []
    for k in needs:
        pid = f"{part_id}_{k}"
        p = model.parameters.get(pid)
        if p is None:
            conflicts.append({"parameter": pid, "reason": "Parameter fehlt im Modell (Teil wurde verändert)"})
            continue
        new = vals[k]["value"]
        if p.value is None:
            conflicts.append({"parameter": pid, "reason": "Parameter ist abgeleitet und kann nicht gesetzt werden"})
            continue
        if abs(float(p.value) - new) < 1e-12:
            continue
        changes.append({"parameter": pid, "key": k, "old": p.value, "new": new, "status": vals[k]["status"]})
        if p.locked:
            conflicts.append({"parameter": pid, "reason": f"gesperrt ({p.value:g} → {new:g} nicht erlaubt)"})
        elif (p.min is not None and new < p.min) or (p.max is not None and new > p.max):
            conflicts.append({"parameter": pid, "reason": f"{new:g} außerhalb der Grenzen [{p.min} … {p.max}]"})
        else:
            cmds.append({"op": "set_parameter", "id": pid, "value": new})
    changed = {c["parameter"] for c in changes}
    affected = []
    for p in model.parts:
        if p.id == part_id:
            continue
        refs: set[str] = set()
        collect_refs(p.model_dump(mode="json"), refs)
        # indirekt über abgeleitete Parameter
        hit = refs & changed or {r for r in refs if _depends(model, r, changed)}
        if hit:
            affected.append({"part": p.id, "label": p.label, "via": sorted(hit)})
    ref = {"item": item.id, "version": item.version, "name": item.name, "category": item.category}
    if variant:
        ref["variant"] = variant
    label = item.name + (f" {item.variants[variant].label}" if variant else "")
    cmds.append({"op": "update_part", "id": part_id, "label": label[:120], "library": ref})
    return {"part": part_id, "from": part.library.model_dump(exclude_none=True), "to": ref, "changes": changes,
            "affected": affected, "conflicts": conflicts, "commands": cmds if not conflicts else [],
            "interfaces": [i.model_dump() for i in item.interfaces]}


def _depends(model: Any, pid: str, changed: set[str], depth: int = 0) -> bool:
    from ..core.validate import collect_refs
    p = model.parameters.get(pid)
    if p is None or p.expr is None or depth > 20:
        return False
    refs: set[str] = set()
    collect_refs(p.expr, refs)
    return bool(refs & changed) or any(_depends(model, r, changed, depth + 1) for r in refs)


def _template_of(model: Any, part: Any) -> str:
    lib = Library.default_or_none()
    if lib is not None:
        it = lib.get_or_none(part.library.item)
        if it is not None:
            return it.template
    # Rückfall: aus den Parameternamen ableiten
    keys = {pid[len(part.id) + 1:] for pid in model.parameters if pid.startswith(part.id + "_")}
    for t, needs in TEMPLATE_NEEDS.items():
        if set(needs) == keys:
            return t
    return ""


# ---------------------------------------------------------------- Datenbank (SQLite, lokal)

class Library:
    _default: "Library | None" = None

    def __init__(self, path: Path):
        self.path = path
        self._lock = threading.Lock()
        path.parent.mkdir(parents=True, exist_ok=True)
        with self._db() as c:
            c.execute("CREATE TABLE IF NOT EXISTS items (id TEXT PRIMARY KEY, version TEXT NOT NULL, origin TEXT NOT NULL, data TEXT NOT NULL)")
            c.execute("CREATE TABLE IF NOT EXISTS inventory (item TEXT NOT NULL, variant TEXT NOT NULL DEFAULT '', location TEXT NOT NULL DEFAULT '', "
                      "qty INTEGER NOT NULL CHECK (qty >= 0), PRIMARY KEY (item, variant, location))")
            c.execute("CREATE TABLE IF NOT EXISTS meta (k TEXT PRIMARY KEY, v TEXT)")
        self.seed()

    @classmethod
    def default(cls) -> "Library":
        if cls._default is None:
            from ..service.paths import state_dir
            cls._default = Library(state_dir() / "bibliothek.sqlite")
        return cls._default

    @classmethod
    def default_or_none(cls) -> "Library | None":
        return cls._default

    def _db(self) -> sqlite3.Connection:
        c = sqlite3.connect(self.path, timeout=10)
        c.execute("PRAGMA journal_mode=WAL")
        return c

    def seed(self) -> dict[str, Any]:
        pack = Pack.model_validate(json.loads(START_FILE.read_text(encoding="utf-8")))
        return self._import(pack, origin="start", allow_update=False, silent=True)

    def _import(self, pack: Pack, origin: str, allow_update: bool, silent: bool = False) -> dict[str, Any]:
        added, updated, skipped = [], [], []
        with self._lock, self._db() as c:
            for it in pack.items:
                row = c.execute("SELECT version, origin FROM items WHERE id=?", (it.id,)).fetchone()
                data = it.model_dump_json()
                if row is None:
                    c.execute("INSERT INTO items VALUES (?,?,?,?)", (it.id, it.version, origin, data))
                    added.append(it.id)
                elif row[0] == it.version:
                    continue
                elif allow_update:
                    c.execute("UPDATE items SET version=?, origin=?, data=? WHERE id=?", (it.version, origin, data, it.id))
                    updated.append({"id": it.id, "from": row[0], "to": it.version})
                else:
                    skipped.append({"id": it.id, "installed": row[0], "offered": it.version})
        return {"added": added, "updated": updated, "skipped": skipped, "pack_version": pack.version}

    def import_pack(self, raw: Any, allow_update: bool = False) -> dict[str, Any]:
        """Bewusster Import (nur Oberfläche). Versionswechsel vorhandener Einträge nur mit allow_update."""
        try:
            pack = Pack.model_validate(raw)
        except Exception as e:  # noqa: BLE001
            raise CadError("SCHEMA_INVALID", f"Bibliotheksdatei ungültig: {str(e)[:400]}") from None
        return self._import(pack, origin="import", allow_update=allow_update)

    def save_own(self, raw: Any) -> LibItem:
        try:
            it = LibItem.model_validate(raw)
        except Exception as e:  # noqa: BLE001
            raise CadError("SCHEMA_INVALID", f"Eintrag ungültig: {str(e)[:400]}") from None
        if it.category != "eigene":
            raise CadError("SCHEMA_INVALID", "Eigene Einträge haben die Kategorie 'eigene'")
        with self._lock, self._db() as c:
            row = c.execute("SELECT origin FROM items WHERE id=?", (it.id,)).fetchone()
            if row is not None and row[0] != "eigene":
                raise CadError("ID_EXISTS", f"'{it.id}' ist ein Start-/Importeintrag und wird nicht überschrieben")
            c.execute("INSERT OR REPLACE INTO items VALUES (?,?,?,?)", (it.id, it.version, "eigene", it.model_dump_json()))
        return it

    def get(self, item_id: str) -> LibItem:
        it = self.get_or_none(item_id)
        if it is None:
            raise CadError("NOT_FOUND", f"Bibliothekseintrag '{item_id}' existiert nicht", ids=[item_id])
        return it

    def get_or_none(self, item_id: str) -> LibItem | None:
        with self._db() as c:
            row = c.execute("SELECT data FROM items WHERE id=?", (item_id,)).fetchone()
        return LibItem.model_validate_json(row[0]) if row else None

    def origin(self, item_id: str) -> str | None:
        with self._db() as c:
            row = c.execute("SELECT origin FROM items WHERE id=?", (item_id,)).fetchone()
        return row[0] if row else None

    def search(self, q: str = "", category: str | None = None, limit: int = 200) -> list[dict[str, Any]]:
        words = [w for w in q.lower().split() if w]
        out = []
        with self._db() as c:
            rows = c.execute("SELECT id, origin, data FROM items ORDER BY id").fetchall()
        stock = self.stock()
        for iid, origin, data in rows:
            it = LibItem.model_validate_json(data)
            if category and it.category != category:
                continue
            hay = " ".join([it.id, it.name, it.category, *it.tags]).lower()
            if all(w in hay for w in words):
                unknown = sorted(k for k, v in it.values.items() if v.status == "unbekannt")
                out.append({"id": it.id, "name": it.name, "category": it.category, "version": it.version, "origin": origin,
                            "unknown": unknown, "variants": len(it.variants), "stock": sum(v for k, v in stock.items() if k.split("|")[0] == it.id)})
            if len(out) >= limit:
                break
        return out

    # ------------------------------------------------------------ Bestand
    def inventory(self) -> list[dict[str, Any]]:
        with self._db() as c:
            rows = c.execute("SELECT item, variant, location, qty FROM inventory ORDER BY item, variant, location").fetchall()
        return [{"item": a, "variant": b, "location": l, "qty": q} for a, b, l, q in rows]

    def set_stock(self, item: str, variant: str, location: str, qty: int) -> None:
        self.get(item)
        if not isinstance(qty, int) or isinstance(qty, bool) or qty < 0 or qty > 10**7:
            raise CadError("OUT_OF_RANGE", "Stückzahl muss eine ganze Zahl ≥ 0 sein")
        if variant and variant not in self.get(item).variants:
            raise CadError("NOT_FOUND", f"Variante '{variant}' unbekannt", ids=[item])
        if len(location) > 120:
            raise CadError("OUT_OF_RANGE", "Lagerort zu lang")
        with self._lock, self._db() as c:
            if qty == 0:
                c.execute("DELETE FROM inventory WHERE item=? AND variant=? AND location=?", (item, variant, location))
            else:
                c.execute("INSERT OR REPLACE INTO inventory VALUES (?,?,?,?)", (item, variant, location, qty))

    def stock(self) -> dict[str, int]:
        """Summe je 'item|variant' über alle Lagerorte."""
        out: dict[str, int] = {}
        for r in self.inventory():
            k = f"{r['item']}|{r['variant']}"
            out[k] = out.get(k, 0) + r["qty"]
        return out
