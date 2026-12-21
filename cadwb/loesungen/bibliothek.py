"""Lösungsbibliothek mit Praxisnachweisen (Vision §2, §3, §7).

- Eingebaute Rezepte liegen im Paket (``rezepte/*.json``), eigene und von Agenten entwickelte im Zustandsordner.
- Ein Rezept ist an (id, version, hash) gebunden und unveränderlich. Änderungen ergeben eine neue Version; Projekte
  enthalten nur gewöhnliche Befehle und bauen daher unabhängig von der Bibliothek weiter (bestehende Projekte bleiben
  funktionsfähig).
- Von Agenten vorgeschlagene Werkzeuge werden selbst getestet (gültige und ungültige Eingaben, Bau, Prüfungen,
  Vorschaubild) und erst nach Freigabe durch den Menschen dauerhaft verfügbar.
- Nachweise (digital gebaut, Bewegung geprüft, gedruckt, Dauertest) hängen an der Rezeptversion (Hash) und an den
  Druckbedingungen. Fehlschläge bleiben sichtbar; Nachweise werden nie gelöscht. Eine geänderte Variante (neuer Hash
  oder im Projekt veränderte Schritte) muss ihre Eignung neu zeigen.
"""
from __future__ import annotations

import datetime as _dt
import json
import math
import re
import secrets
import sqlite3
import threading
import time
import unicodedata
from pathlib import Path
from typing import Any, Callable, Literal

from pydantic import BaseModel, ConfigDict, Field, ValidationError

from ..core.errors import CadError
from .rezept import KATEGORIEN, Rezept, aufloesen, parse_rezept, rezept_hash

STUFEN = {"digital": "digital gebaut", "bewegung": "Bewegung geprüft", "gedruckt": "gedruckt", "dauertest": "Dauertest"}
STUFEN_ORDNUNG = list(STUFEN)
EINGEBAUT_DIR = Path(__file__).parent / "rezepte"
EngineCall = Callable[..., dict[str, Any]]


# ---------------------------------------------------------------- Suche nach Funktion

_STOP = {"der", "die", "das", "ein", "eine", "einen", "einem", "einer", "und", "oder", "mit", "bei", "fuer", "von", "zu", "zum",
         "zur", "im", "in", "am", "an", "auf", "auch", "soll", "sollen", "muss", "ich", "will", "brauche", "moechte", "den", "dem",
         "des", "ohne", "als", "wie", "etwa", "ca", "grad", "mm", "deg"}
_UNITS = {"°": "°", "grad": "°", "deg": "°", "mm": "mm", "n": "N", "stueck": "Stück", "stk": "Stück", "zyklen": "Zyklen"}


def _fold(s: str) -> str:
    s = s.lower().replace("ä", "ae").replace("ö", "oe").replace("ü", "ue").replace("ß", "ss")
    return unicodedata.normalize("NFKD", s).encode("ascii", "ignore").decode()


def _stem(w: str) -> str:
    for suf in ("ungen", "ung", "en", "er", "es", "e", "n", "s"):
        if len(w) > len(suf) + 3 and w.endswith(suf):
            return w[: -len(suf)]
    return w


def _tokens(s: str) -> list[str]:
    return [_stem(w) for w in re.findall(r"[a-z]+", _fold(s)) if w not in _STOP and len(w) > 1]


def _numbers(q: str) -> list[tuple[float, str | None]]:
    out = []
    for m in re.finditer(r"(\d+(?:[.,]\d+)?)\s*(°|grad|deg|mm|n\b|stueck|stück|stk|zyklen)?", q.lower()):
        unit = m.group(2)
        u = _UNITS.get(_fold(unit)) if unit else None
        if unit == "°":
            u = "°"
        out.append((float(m.group(1).replace(",", ".")), u))
    return out


def _range(r: Rezept, f: Any) -> tuple[float | None, float | None]:
    if f.eingabe:
        e = r.eingaben[f.eingabe]
        return e.min, e.max
    return f.min, f.max


def bewerten(r: Rezept, query: str) -> dict[str, Any]:
    """Treffer einer Funktionssuche: Wortübereinstimmung plus messbare Fähigkeiten (z. B. 110 ° im Bereich 95–135 °)."""
    q = _tokens(query)
    fields = {"name": (r.name, 4.0), "funktionen": (" ".join(r.funktionen), 3.0), "stichworte": (" ".join(r.stichworte), 3.0),
              "kategorie": (KATEGORIEN[r.kategorie], 2.0), "beschreibung": (r.beschreibung, 1.0)}
    toks = {k: set(_tokens(v)) for k, (v, _) in fields.items()}
    score = 0.0
    matched: set[str] = set()
    for t in q:
        best = 0.0
        for k, (_, w) in fields.items():
            if t in toks[k] or any(x.startswith(t) or t.startswith(x) for x in toks[k] if len(x) >= 4 and len(t) >= 4):
                best = max(best, w)
        if best:
            matched.add(t)
        score += best
    erfuellt, verfehlt = [], []
    for val, unit in _numbers(query):
        for f in r.faehigkeiten:
            if unit and f.einheit != unit:
                continue
            if not unit and f.einheit not in ("°", "mm"):
                continue
            lo, hi = _range(r, f)
            ok = (lo is None or val >= lo - 1e-9) and (hi is None or val <= hi + 1e-9)
            rng = f"{'' if lo is None else f'{lo:g}'}–{'' if hi is None else f'{hi:g}'} {f.einheit}"
            item = {"groesse": f.groesse, "wert": val, "einheit": f.einheit, "bereich": rng, "eingabe": f.eingabe}
            (erfuellt if ok else verfehlt).append(item)
    score += 6.0 * len(erfuellt) - 4.0 * len(verfehlt)
    if q and not matched and not erfuellt:
        score = 0.0
    return {"score": round(score, 2), "erfuellt": erfuellt, "verfehlt": verfehlt, "woerter": sorted(matched)}


def vorbelegung(r: Rezept, query: str) -> dict[str, float]:
    """Eingaben aus der Aufgabe übernehmen (z. B. 'bei 110 Grad offen' → winkel = 110), sichtbar als Annahme."""
    out: dict[str, float] = {}
    for item in bewerten(r, query)["erfuellt"]:
        if item["eingabe"] and item["eingabe"] not in out:
            out[item["eingabe"]] = item["wert"]
    return out


# ---------------------------------------------------------------- Nachweise

class Bedingungen(BaseModel):
    model_config = ConfigDict(extra="forbid")
    maschine: str = Field(default="", max_length=120)
    duese: str = Field(default="", max_length=20)
    profil: str = Field(default="", max_length=160)
    material: str = Field(default="", max_length=120)
    ausrichtung: str = Field(default="", max_length=120)


class Messwert(BaseModel):
    model_config = ConfigDict(extra="forbid")
    versuch: str = Field(max_length=120)
    wert: float | None = None
    text: str = Field(default="", max_length=200)


class NachweisEingabe(BaseModel):
    model_config = ConfigDict(extra="forbid")
    stufe: Literal["gedruckt", "dauertest"]
    ergebnis: Literal["bestanden", "fehlgeschlagen"]
    bedingungen: Bedingungen = Field(default_factory=Bedingungen)
    messwerte: list[Messwert] = Field(default_factory=list, max_length=30)
    zyklen: int | None = Field(default=None, ge=0, le=100_000_000)
    fehlerbild: str = Field(default="", max_length=400)
    notiz: str = Field(default="", max_length=1000)
    zeit_h: float | None = Field(default=None, ge=0, le=10000, description="Zeit von Aufgabe bis funktionierendem Teil (h)")
    abweichung_mm: float | None = Field(default=None, ge=-100, le=100, description="größte gemessene Maßabweichung")
    material_g: float | None = Field(default=None, ge=0, le=100000, description="Material des Drucks (bei Fehlschlag: Verlust)")
    eingriffe: int | None = Field(default=None, ge=0, le=1000, description="Nacharbeiten/Eingriffe bis zur Funktion")


def _now() -> str:
    return _dt.datetime.now().isoformat(timespec="seconds")


class Bibliothek:
    _default: "Bibliothek | None" = None
    _lock = threading.Lock()

    def __init__(self, path: Path, eingebaut: Path = EINGEBAUT_DIR):
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.eingebaut_dir = eingebaut
        with self._db() as db:
            db.execute("CREATE TABLE IF NOT EXISTS rezepte (id TEXT, version INTEGER, hash TEXT, status TEXT, autor TEXT, data TEXT,"
                       " selbsttest TEXT, created TEXT, entschieden TEXT, PRIMARY KEY (id, version))")
            db.execute("CREATE TABLE IF NOT EXISTS nachweise (nid TEXT PRIMARY KEY, rezept TEXT, version INTEGER, hash TEXT, stufe TEXT,"
                       " ergebnis TEXT, quelle TEXT, data TEXT, created TEXT)")
        self._builtin: dict[str, Rezept] | None = None

    @classmethod
    def default(cls) -> "Bibliothek":
        from ..service.paths import state_dir
        with cls._lock:
            p = state_dir() / "loesungen.sqlite"
            if cls._default is None or cls._default.path != p:
                cls._default = Bibliothek(p)
            return cls._default

    def _db(self) -> sqlite3.Connection:
        return sqlite3.connect(str(self.path), timeout=10)

    # ------------------------------------------------------------ Rezepte
    def eingebaut(self) -> dict[str, Rezept]:
        if self._builtin is None:
            out: dict[str, Rezept] = {}
            for f in sorted(self.eingebaut_dir.glob("*.json")):
                if f.name.startswith("_"):
                    continue
                r = parse_rezept(json.loads(f.read_text(encoding="utf-8")))
                out[r.id] = r
            self._builtin = out
        return self._builtin

    def _rows(self, status: tuple[str, ...] | None = None) -> list[dict[str, Any]]:
        with self._db() as db:
            rows = db.execute("SELECT id, version, hash, status, autor, data, selbsttest, created, entschieden FROM rezepte ORDER BY id, version").fetchall()
        out = []
        for i, v, h, st, a, d, s, c, e in rows:
            if status is None or st in status:
                out.append({"id": i, "version": v, "hash": h, "status": st, "autor": a, "rezept": parse_rezept(json.loads(d)),
                            "selbsttest": json.loads(s) if s else None, "created": c, "entschieden": e})
        return out

    def verfuegbar(self) -> dict[str, tuple[Rezept, str]]:
        """Neueste freigegebene Version je id (eingebaut oder freigegeben)."""
        out: dict[str, tuple[Rezept, str]] = {k: (r, "eingebaut") for k, r in self.eingebaut().items()}
        for row in self._rows(("freigegeben",)):
            cur = out.get(row["id"])
            if cur is None or row["version"] > cur[0].version:
                out[row["id"]] = (row["rezept"], "freigegeben")
        return out

    def hole(self, id: str, version: int | None = None, *, auch_vorschlag: bool = False) -> tuple[Rezept, str]:
        if version is None and not auch_vorschlag:
            r = self.verfuegbar().get(id)
            if r is None:
                raise CadError("NOT_FOUND", f"Lösung '{id}' nicht gefunden oder nicht freigegeben", path="id")
            return r
        b = self.eingebaut().get(id)
        if b is not None and (version is None or b.version == version):
            return b, "eingebaut"
        cands = [x for x in self._rows() if x["id"] == id and (version is None or x["version"] == version)]
        if not auch_vorschlag:
            cands = [x for x in cands if x["status"] == "freigegeben"]
        if not cands:
            raise CadError("NOT_FOUND", f"Lösung '{id}'{'' if version is None else f' v{version}'} nicht gefunden", path="id")
        x = cands[-1]
        return x["rezept"], x["status"]

    def suche(self, query: str = "", kategorie: str | None = None) -> list[dict[str, Any]]:
        out = []
        for id, (r, st) in self.verfuegbar().items():
            if kategorie and r.kategorie != kategorie:
                continue
            b = bewerten(r, query) if query.strip() else {"score": 0.0, "erfuellt": [], "verfehlt": [], "woerter": []}
            if query.strip() and b["score"] <= 0:
                continue
            out.append({**self.kurz(r, st), "treffer": b, "vorbelegung": vorbelegung(r, query) if query.strip() else {}})
        out.sort(key=lambda x: (-x["treffer"]["score"], x["name"]))
        return out

    def kurz(self, r: Rezept, status: str) -> dict[str, Any]:
        return {"id": r.id, "version": r.version, "hash": r.hash, "name": r.name, "kategorie": r.kategorie,
                "kategorie_label": KATEGORIEN[r.kategorie], "beschreibung": r.beschreibung, "funktionen": r.funktionen,
                "autor": r.autor, "status": status, "nachweis": self.nachweis_stand(r.id, r.hash)}

    def detail(self, id: str, version: int | None = None) -> dict[str, Any]:
        r, st = self.hole(id, version, auch_vorschlag=version is not None)
        versions = sorted({x["version"] for x in self._rows() if x["id"] == id} | ({r.version} if st == "eingebaut" else set()))
        return {**self.kurz(r, st), "rezept": r.model_dump(mode="json"), "versionen": versions,
                "nachweise": self.nachweise(id), "fruehere": self._fruehere(r)}

    def _fruehere(self, r: Rezept) -> list[dict[str, Any]]:
        """Nachweise anderer Versionen: nur zur Information, sie gelten nicht für diese Version."""
        out: dict[str, dict[str, Any]] = {}
        for n in self.nachweise(r.id):
            if n["hash"] == r.hash:
                continue
            k = f"v{n['version']}"
            e = out.setdefault(k, {"version": n["version"], "bestanden": 0, "fehlgeschlagen": 0})
            e[n["ergebnis"]] += 1
        return list(out.values())

    # ------------------------------------------------------------ Werkzeuge der KI: Vorschlag, Selbsttest, Freigabe
    def vorschlagen(self, raw: Any, autor: Literal["agent", "nutzer"], engine: EngineCall) -> dict[str, Any]:
        if isinstance(raw, dict):
            raw = {**raw, "autor": autor}
        r = parse_rezept(raw)
        h = r.hash
        builtin = self.eingebaut().get(r.id)
        if builtin is not None and r.version <= builtin.version:
            raise CadError("CONFLICT", f"'{r.id}' ist eingebaut (v{builtin.version}): neue Version > {builtin.version} wählen oder eigene id",
                           path="rezept/version")
        for row in self._rows():
            if row["id"] == r.id and row["version"] == r.version:
                if row["hash"] == h:
                    if row["status"] == "abgelehnt":
                        raise CadError("CONFLICT", f"'{r.id}' v{r.version} wurde abgelehnt: Version erhöhen und verbessern", path="rezept/version")
                    return self._vorschlag_info(row["id"], row["version"])
                raise CadError("CONFLICT", f"'{r.id}' v{r.version} gibt es schon mit anderem Inhalt: Versionen sind unveränderlich, "
                               "Version erhöhen", path="rezept/version")
            if row["id"] == r.id and row["version"] > r.version and row["status"] == "freigegeben":
                raise CadError("CONFLICT", f"'{r.id}' hat schon die freigegebene Version {row['version']}", path="rezept/version")
        test = selbsttest(r, engine)
        with self._db() as db:
            db.execute("INSERT INTO rezepte VALUES (?,?,?,?,?,?,?,?,?)", (r.id, r.version, h, "vorgeschlagen", autor,
                                                                        json.dumps(r.model_dump(mode="json"), ensure_ascii=False),
                                                                        json.dumps(_ohne_bild(test), ensure_ascii=False), _now(), None))
        if test["bestanden"]:
            self._auto_nachweise(r, test)
        return {**self._vorschlag_info(r.id, r.version), "vorschau_png": test.get("vorschau_png")}

    def _vorschlag_info(self, id: str, version: int) -> dict[str, Any]:
        row = next(x for x in self._rows() if x["id"] == id and x["version"] == version)
        return {"id": id, "version": version, "hash": row["hash"], "status": row["status"], "autor": row["autor"],
                "selbsttest": row["selbsttest"], "name": row["rezept"].name}

    def vorschlaege(self) -> list[dict[str, Any]]:
        return [{"id": x["id"], "version": x["version"], "hash": x["hash"], "status": x["status"], "autor": x["autor"],
                 "name": x["rezept"].name, "kategorie": x["rezept"].kategorie, "selbsttest": x["selbsttest"], "created": x["created"],
                 "entschieden": x["entschieden"], "rezept": x["rezept"].model_dump(mode="json")}
                for x in self._rows() if x["status"] in ("vorgeschlagen", "abgelehnt", "freigegeben")]

    def entscheiden(self, id: str, version: int, hash: str, annehmen: bool) -> dict[str, Any]:
        """Nur der Mensch (ui_only). Freigabe nur mit bestandenem Selbsttest und genau dem geprüften Inhalt."""
        rows = [x for x in self._rows() if x["id"] == id and x["version"] == version]
        if not rows:
            raise CadError("NOT_FOUND", f"Vorschlag '{id}' v{version} nicht gefunden")
        row = rows[0]
        if row["status"] != "vorgeschlagen":
            raise CadError("CONFLICT", f"'{id}' v{version} ist schon {row['status']}")
        if row["hash"] != hash:
            raise CadError("CONFLICT", "Inhalt weicht vom geprüften Stand ab: neu laden")
        if annehmen and not (row["selbsttest"] or {}).get("bestanden"):
            raise CadError("REQUIREMENT_VIOLATED", "Selbsttest nicht bestanden: Freigabe nicht möglich")
        with self._db() as db:
            db.execute("UPDATE rezepte SET status=?, entschieden=? WHERE id=? AND version=?",
                       ("freigegeben" if annehmen else "abgelehnt", _now(), id, version))
        return self._vorschlag_info(id, version)

    def pruefen(self, id: str, engine: EngineCall, version: int | None = None) -> dict[str, Any]:
        r, _ = self.hole(id, version, auch_vorschlag=True)
        test = selbsttest(r, engine)
        if test["bestanden"]:
            self._auto_nachweise(r, test)
        return test

    # ------------------------------------------------------------ Nachweise
    def _auto_nachweise(self, r: Rezept, test: dict[str, Any]) -> None:
        h = r.hash
        have = {(n["stufe"], n["ergebnis"]) for n in self.nachweise(r.id) if n["hash"] == h and n["quelle"] == "selbsttest"}
        for stufe in ("digital", "bewegung"):
            if stufe == "bewegung" and not test.get("bewegung_geprueft"):
                continue
            if (stufe, "bestanden") in have:
                continue
            self._add(r.id, r.version, h, stufe, "bestanden", "selbsttest",
                      {"testfaelle": len(test["faelle"]), "dauer_s": test["dauer_s"],
                       "weg": test.get("bewegung_text", "") if stufe == "bewegung" else ""})

    def _add(self, rid: str, version: int, h: str, stufe: str, ergebnis: str, quelle: str, data: dict[str, Any]) -> dict[str, Any]:
        nid = "nw-" + secrets.token_hex(5)
        with self._db() as db:
            db.execute("INSERT INTO nachweise VALUES (?,?,?,?,?,?,?,?,?)", (nid, rid, version, h, stufe, ergebnis, quelle,
                                                                          json.dumps(data, ensure_ascii=False), _now()))
        return {"id": nid}

    def nachweis_melden(self, model: Any, part_id: str, raw: Any, projekt: str, revision: str) -> dict[str, Any]:
        """Praxisnachweis für ein Teil aus der Bibliothek (nur der Mensch). Ist das Teil im Projekt verändert, gilt
        der Nachweis nur für diese Variante und nicht für die Bibliotheksversion."""
        from .rezept import teil_zustand
        try:
            n = NachweisEingabe.model_validate(raw)
        except ValidationError as e:
            raise CadError("SCHEMA_INVALID", "Nachweis ungültig: " + "; ".join(f"{'/'.join(map(str, x['loc']))}: {x['msg']}" for x in e.errors()[:5])) from None
        part = next((p for p in model.parts if p.id == part_id), None)
        if part is None:
            raise CadError("NOT_FOUND", f"Teil '{part_id}' nicht gefunden")
        if part.quelle is None:
            raise CadError("SCHEMA_INVALID", f"Teil '{part_id}' stammt nicht aus der Lösungsbibliothek")
        if n.stufe == "dauertest" and n.zyklen is None:
            raise CadError("SCHEMA_INVALID", "Dauertest: Anzahl Zyklen angeben", path="zyklen")
        if n.ergebnis == "fehlgeschlagen" and not n.fehlerbild.strip():
            raise CadError("SCHEMA_INVALID", "Fehlschlag: Fehlerbild beschreiben (bleibt sichtbar)", path="fehlerbild")
        zustand = teil_zustand(model, part)
        q = part.quelle
        data = {**n.model_dump(mode="json"), "teil": part_id, "projekt": projekt, "revision": revision, "eingaben": q.eingaben,
                "variante": zustand != "unverändert"}
        out = self._add(q.loesung, q.version, q.hash, n.stufe, n.ergebnis, "mensch", data)
        return {**out, "variante": data["variante"],
                "hinweis": "Teil ist verändert: Nachweis gilt nur für diese Variante, nicht für die Bibliotheksversion"
                if data["variante"] else f"Nachweis für {q.loesung} v{q.version} gespeichert"}

    def nachweise(self, rid: str | None = None) -> list[dict[str, Any]]:
        with self._db() as db:
            rows = db.execute("SELECT nid, rezept, version, hash, stufe, ergebnis, quelle, data, created FROM nachweise "
                              + ("WHERE rezept=? " if rid else "") + "ORDER BY created, rowid", (rid,) if rid else ()).fetchall()
        return [{"id": a, "rezept": b, "version": c, "hash": d, "stufe": e, "stufe_label": STUFEN[e], "ergebnis": f, "quelle": g,
                 **json.loads(h), "datum": i} for a, b, c, d, e, f, g, h, i in rows]

    def nachweis_stand(self, rid: str, h: str) -> dict[str, Any]:
        """Höchste bestandene Stufe dieser Version (ohne Varianten), Fehlschläge gezählt und sichtbar."""
        ns = [n for n in self.nachweise(rid) if n["hash"] == h and not n.get("variante")]
        best = None
        for s in STUFEN_ORDNUNG:
            if any(n["stufe"] == s and n["ergebnis"] == "bestanden" for n in ns):
                best = s
        bed = sorted({" / ".join(x for x in [n.get("bedingungen", {}).get("maschine", ""), n.get("bedingungen", {}).get("material", "")] if x)
                      for n in ns if n["stufe"] in ("gedruckt", "dauertest") and n["ergebnis"] == "bestanden"} - {""})
        return {"stufe": best, "stufe_label": STUFEN[best] if best else "ohne Nachweis",
                "bestanden": sum(1 for n in ns if n["ergebnis"] == "bestanden"),
                "fehlgeschlagen": sum(1 for n in ns if n["ergebnis"] == "fehlgeschlagen"),
                "fehlerbilder": [n.get("fehlerbild", "") for n in ns if n["ergebnis"] == "fehlgeschlagen"][-5:],
                "bedingungen": bed,
                "stufen": {s: {"bestanden": sum(1 for n in ns if n["stufe"] == s and n["ergebnis"] == "bestanden"),
                               "fehlgeschlagen": sum(1 for n in ns if n["stufe"] == s and n["ergebnis"] == "fehlgeschlagen")} for s in STUFEN}}

    def kennzahlen(self) -> dict[str, Any]:
        ns = self.nachweise()
        druck = [n for n in ns if n["stufe"] == "gedruckt"]
        vs = self._rows()
        return {"loesungen": len(self.verfuegbar()), "eigene_werkzeuge": sum(1 for x in vs if x["status"] == "freigegeben"),
                "vorschlaege_offen": sum(1 for x in vs if x["status"] == "vorgeschlagen"),
                "abgelehnt": sum(1 for x in vs if x["status"] == "abgelehnt"),
                "drucke": len(druck), "drucke_bestanden": sum(1 for n in druck if n["ergebnis"] == "bestanden"),
                "dauertests": sum(1 for n in ns if n["stufe"] == "dauertest")}


def _ohne_bild(t: dict[str, Any]) -> dict[str, Any]:
    return {k: v for k, v in t.items() if k != "vorschau_png"}


# ---------------------------------------------------------------- Selbsttest

def _leer() -> Any:
    from ..core.model import parse_model
    return parse_model({"schema_version": 1, "units": "mm"})


def einsatz_modell(r: Rezept, eingaben: dict[str, Any] | None, model: Any = None) -> tuple[Any, dict[str, Any]]:
    """Rezept in ein (leeres) Modell einsetzen, mit Prüfungen und Anforderungen (für Selbsttest und Vorschau)."""
    from ..core.commands import apply_commands, parse_commands
    m0 = model if model is not None else _leer()
    res = aufloesen(r, eingaben, m0)
    cmds = res["commands"] + res["requirements"] + [{"op": "set_test", "test": t} for t in res["tests"]]
    return apply_commands(m0, parse_commands(cmds), "user"), res


def _fall(r: Rezept, eingaben: dict[str, Any], engine: EngineCall, gruendlich: bool) -> dict[str, Any]:
    from ..core.model import dump_model
    try:
        m, _ = einsatz_modell(r, eingaben)
    except CadError as e:
        return {"gueltig": False, "meldung": "; ".join(i.message for i in e.issues), "phase": "einsetzen"}
    rep = engine("report", model_data=dump_model(m), gruendlich=gruendlich)
    bad = [c for c in rep["checks"] if c["status"] in ("fail", "error") and (c.get("severity") == "error" or c["id"].startswith(("test.", "build", "body.")))]
    tests = [c for c in rep["checks"] if c["id"].startswith("test.")]
    weg = [c.get("weg") for c in tests if c.get("weg")]
    return {"gueltig": not bad, "meldung": "; ".join(f"{c['id']}: {c.get('message', '')}" for c in bad)[:600],
            "phase": "prüfen", "tests": [{"id": c["id"][5:], "status": c["status"], "message": c.get("message", "")} for c in tests],
            "weg": weg, "zusammenfassung": rep["summary"]}


def selbsttest(r: Rezept, engine: EngineCall, bild: bool = True) -> dict[str, Any]:
    """Standardeingaben und alle Testfälle bauen und prüfen. Bestanden nur, wenn jeder gültige Fall baut und seine
    Prüfungen besteht und jeder ungültige Fall mit der erwarteten Meldung abgewiesen wird."""
    t0 = time.monotonic()
    faelle = [{"name": "Standardeingaben", "eingaben": {}, "erwartet": "gueltig", "meldung_enthaelt": None}] + \
        [t.model_dump() for t in r.testfaelle]
    out = []
    for f in faelle:
        res = _fall(r, f["eingaben"], engine, gruendlich=f["erwartet"] == "gueltig")
        if f["erwartet"] == "gueltig":
            ok = res["gueltig"]
        else:
            ok = not res["gueltig"] and (not f["meldung_enthaelt"] or f["meldung_enthaelt"].lower() in res["meldung"].lower())
        out.append({**f, **res, "bestanden": ok})
    has_valid = sum(1 for f in faelle if f["erwartet"] == "gueltig") >= 2
    has_invalid = any(f["erwartet"] == "ungueltig" for f in faelle)
    maengel = []
    if not has_valid:
        maengel.append("mindestens ein gültiger Testfall außer den Standardeingaben fehlt")
    if not has_invalid:
        maengel.append("mindestens ein ungültiger Testfall fehlt")
    if not r.doku.strip():
        maengel.append("Dokumentation fehlt")
    if not r.pruefungen:
        maengel.append("keine ausführbaren Prüfungen")
    weg_all = [w for f in out for w in f.get("weg", [])]
    has_joint = any(c.get("op") == "set_assembly_item" and c.get("kind") == "joint" for c in r.befehle)
    bewegung = has_joint and bool(weg_all) and all(w.get("lueckenlos") for w in weg_all) and all(f["bestanden"] for f in out)
    res: dict[str, Any] = {"loesung": r.id, "version": r.version, "hash": r.hash, "faelle": out, "maengel": maengel,
                           "bestanden": all(f["bestanden"] for f in out) and not maengel,
                           "bewegung_geprueft": bewegung,
                           "bewegung_text": "Bewegungsweg lückenlos belegt" if bewegung else
                           ("Bewegung nur an Stellungen belegt" if has_joint else "ohne Bewegung"),
                           "dauer_s": round(time.monotonic() - t0, 2)}
    if bild:
        try:
            from ..core.model import dump_model
            m, _ = einsatz_modell(r, {})
            d = dump_model(m)
            img = engine("render", model_data=d, views=["iso"], width=640, height=420)
            res["vorschau_png"] = img.get("png_b64")
        except CadError:
            res["vorschau_png"] = None
    return res


def kontext_bedingungen(root: Path | None) -> dict[str, str]:
    """Aktuelle Druckbedingungen des Projekts (für Nachweise und Erfahrungswerte); leer, wenn kein Profil gewählt."""
    if root is None:
        return {}
    f = Path(root) / "fertigung.json"
    if not f.exists():
        return {}
    try:
        d = json.loads(f.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    s = d.get("settings") if isinstance(d.get("settings"), dict) else d
    return {"maschine": str(s.get("machine") or ""), "profil": str(s.get("process") or ""), "material": str(s.get("filament") or "")}


def erfahrungswerte(r: Rezept, bed: dict[str, str]) -> dict[str, dict[str, Any]]:
    """Bestes Spiel aus eigenen Spieltest-Reihen unter vergleichbaren Bedingungen (gleiche Maschine und gleiches Material)
    als Vorschlag für Spiel-Eingaben. Nie automatisch übernommen."""
    if not any(e.art == "clearance" for e in r.eingaben.values()):
        return {}
    try:
        from ..learning.store import Lernen
        an = Lernen.default().analyze()
    except CadError:
        return {}
    best = None
    for g in an["gruppen"]:
        if g["art"] != "passung":
            continue
        k = g["kontext"]
        if bed.get("maschine") and not _gleich(k.get("maschine", ""), bed["maschine"]):
            continue
        if bed.get("material") and not _gleich(k.get("material", ""), bed["material"]):
            continue
        for e in g["ergebnisse"]:
            v = (e.get("vorschlag") or {}).get("wert")
            if v is not None and (best is None or e["n"] > best["n"]):
                best = {"wert": v, "n": e["n"], "kontext": k, "reihen": g["basis"]["reihen"]}
    if best is None:
        return {}
    out = {}
    for k, e in r.eingaben.items():
        if e.art == "clearance" and e.min <= best["wert"] <= e.max:
            out[k] = {**best, "text": f"{best['wert']:g} mm aus {best['n']} Messungen ({best['kontext'].get('maschine')}, "
                                      f"{best['kontext'].get('material')})"}
    return out


def _gleich(a: str, b: str) -> bool:
    return _fold(a).strip() == _fold(b).strip() or (len(_fold(a)) > 3 and (_fold(a) in _fold(b) or _fold(b) in _fold(a)))


def runden(v: float) -> float:
    return float(f"{v:.6g}") if math.isfinite(v) else v


__all__ = ["Bibliothek", "STUFEN", "bewerten", "vorbelegung", "selbsttest", "einsatz_modell", "rezept_hash", "erfahrungswerte",
           "kontext_bedingungen"]
