"""Etappe F: Messreihen (Soll/Ist mit Kontext) und Korrekturvorschläge aus der Datenbasis.

Vorschläge ändern nie ein Profil oder Modell: sie nennen Wert, Datenbasis und Unsicherheit. Übernahme
geschieht bewusst durch den Menschen (Parameteränderung oder Profil in Bambu Studio).
Messreihen verschiedener Maschinen/Düsen/Profile/Materialien werden nie gemittelt.
"""
from __future__ import annotations

import datetime as _dt
import json
import math
import secrets
import sqlite3
import threading
from pathlib import Path
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, ValidationError

from ..core.errors import CadError

ARTEN = {"mass": "Maßhaltigkeit", "passung": "Passung (Spiel)", "presssitz": "Presssitz (Übermaß)",
         "ueberhang": "Überhang (Winkel)", "bruecke": "Brücke (Spannweite)"}
ERGEBNISSE = {"passung": ("klemmt", "passt", "locker"), "presssitz": ("geht nicht", "fest", "locker"),
              "ueberhang": ("gut", "rau", "versagt"), "bruecke": ("gut", "durchhängend", "versagt")}
KEY = ("maschine", "duese", "profil", "material")
MIN_N = 3


class _S(BaseModel):
    model_config = ConfigDict(extra="forbid")


class Messung(_S):
    soll: float = Field(ge=0, le=10000)
    ist: float | None = Field(default=None, ge=0, le=10000)
    ergebnis: str | None = Field(default=None, max_length=40)
    richtung: Literal["X", "Y", "Z", "Bohrung", "Außen", ""] = ""
    anzahl: int = Field(default=1, ge=1, le=1000)
    stelle: str = Field(default="", max_length=120)


class Reihe(_S):
    name: str = Field(min_length=1, max_length=120)
    art: Literal["mass", "passung", "presssitz", "ueberhang", "bruecke"]
    maschine: str = Field(min_length=1, max_length=80)
    duese: str = Field(min_length=1, max_length=20)
    profil: str = Field(min_length=1, max_length=120)
    material: str = Field(min_length=1, max_length=80)
    charge: str = Field(default="", max_length=80)
    datum: str = Field(default="", max_length=20)
    projekt: str = Field(default="", max_length=200)
    revision: str = Field(default="", max_length=40)
    notiz: str = Field(default="", max_length=1000)
    messungen: list[Messung] = Field(default_factory=list, max_length=2000)


def _check(r: Reihe) -> None:
    for i, m in enumerate(r.messungen):
        if r.art == "mass":
            if m.ist is None:
                raise CadError("SCHEMA_INVALID", f"Messung {i + 1}: Ist-Wert fehlt", path=f"messungen/{i}/ist")
            if not m.richtung:
                raise CadError("SCHEMA_INVALID", f"Messung {i + 1}: Richtung fehlt (X, Y, Z, Bohrung, Außen)", path=f"messungen/{i}/richtung")
        elif m.ergebnis not in ERGEBNISSE[r.art]:
            raise CadError("SCHEMA_INVALID", f"Messung {i + 1}: Ergebnis muss {', '.join(ERGEBNISSE[r.art])} sein", path=f"messungen/{i}/ergebnis")


class Lernen:
    """Messreihen im Zustandsordner (projektübergreifend, an Maschine/Düse/Profil/Material gebunden)."""
    _default: "Lernen | None" = None
    _lock = threading.Lock()

    def __init__(self, path: Path):
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with self._db() as db:
            db.execute("CREATE TABLE IF NOT EXISTS reihen (id TEXT PRIMARY KEY, data TEXT NOT NULL, created TEXT NOT NULL)")

    @classmethod
    def default(cls) -> "Lernen":
        from ..service.paths import state_dir
        with cls._lock:
            p = state_dir() / "lernen.sqlite"
            if cls._default is None or cls._default.path != p:
                cls._default = Lernen(p)
            return cls._default

    def _db(self) -> sqlite3.Connection:
        return sqlite3.connect(str(self.path), timeout=10)

    def save(self, raw: Any, id: str | None = None) -> dict[str, Any]:
        try:
            r = Reihe.model_validate(raw)
        except ValidationError as e:
            raise CadError("SCHEMA_INVALID", "Messreihe ungültig: " + "; ".join(f"{'/'.join(map(str, x['loc']))}: {x['msg']}" for x in e.errors()[:5])) from None
        _check(r)
        if not r.datum:
            r.datum = _dt.date.today().isoformat()
        with self._db() as db:
            if id:
                if not db.execute("SELECT 1 FROM reihen WHERE id=?", (id,)).fetchone():
                    raise CadError("NOT_FOUND", f"Messreihe '{id}' nicht gefunden")
                db.execute("UPDATE reihen SET data=? WHERE id=?", (r.model_dump_json(), id))
            else:
                id = "mr-" + secrets.token_hex(4)
                db.execute("INSERT INTO reihen VALUES (?,?,?)", (id, r.model_dump_json(), _dt.datetime.now().isoformat(timespec="seconds")))
        return {"id": id, **r.model_dump()}

    def delete(self, id: str) -> None:
        with self._db() as db:
            if db.execute("DELETE FROM reihen WHERE id=?", (id,)).rowcount == 0:
                raise CadError("NOT_FOUND", f"Messreihe '{id}' nicht gefunden")

    def list(self) -> list[dict[str, Any]]:
        with self._db() as db:
            rows = db.execute("SELECT id, data, created FROM reihen ORDER BY created, id").fetchall()
        return [{"id": i, "created": c, **json.loads(d)} for i, d, c in rows]

    def analyze(self, ids: list[str] | None = None) -> dict[str, Any]:
        reihen = [r for r in self.list() if ids is None or r["id"] in ids]
        if ids is not None and len(reihen) != len(set(ids)):
            raise CadError("NOT_FOUND", "Unbekannte Messreihe", ids=sorted(set(ids) - {r["id"] for r in reihen}))
        return analyze(reihen)


# ---------------------------------------------------------------- Auswertung

def _fit(pts: list[tuple[float, float, int]]) -> dict[str, Any]:
    """Gewichtete Gerade ist = a·soll + b; bei nur einem Sollwert reiner Versatz."""
    n = sum(w for _, _, w in pts)
    mx = sum(s * w for s, _, w in pts) / n
    my = sum(i * w for _, i, w in pts) / n
    sxx = sum(w * (s - mx) ** 2 for s, _, w in pts)
    if len({s for s, _, _ in pts}) >= 2 and sxx > 1e-9:
        a = sum(w * (s - mx) * (i - my) for s, i, w in pts) / sxx
        b = my - a * mx
    else:
        a, b = 1.0, my - mx
    res = [i - (a * s + b) for s, i, _ in pts]
    dev = [i - s for s, i, _ in pts]
    std = math.sqrt(sum(r * r * w for r, (_, _, w) in zip(res, pts)) / max(n - (2 if a != 1.0 else 1), 1))
    return {"n": n, "a": a, "b": b, "mean_dev": sum(d * w for d, (_, _, w) in zip(dev, pts)) / n, "std": std,
            "min_dev": min(dev), "max_dev": max(dev)}


def _threshold(ms: list[dict[str, Any]], good: str, order: tuple[str, ...], ascending_good: bool) -> dict[str, Any]:
    """Für Passung/Überhang/Brücke: Grenze zwischen 'gut' und 'nicht gut' und Widersprüche."""
    by: dict[float, dict[str, int]] = {}
    for m in ms:
        by.setdefault(m["soll"], {}).setdefault(m["ergebnis"], 0)
        by[m["soll"]][m["ergebnis"]] += m.get("anzahl", 1)
    vals = sorted(by)
    goods = [v for v in vals if by[v].get(good, 0) > 0 and len(by[v]) == 1]
    mixed = [v for v in vals if len(by[v]) > 1]
    return {"werte": {str(v): by[v] for v in vals}, "gut": goods, "gemischt": mixed}


def analyze(reihen: list[dict[str, Any]]) -> dict[str, Any]:
    groups: dict[tuple[str, ...], list[dict[str, Any]]] = {}
    for r in reihen:
        groups.setdefault((r["art"],) + tuple(r[k] for k in KEY), []).append(r)
    out = []
    for key, rs in groups.items():
        art = key[0]
        ctx = dict(zip(KEY, key[1:]))
        ms = [m for r in rs for m in r["messungen"]]
        basis = {"reihen": [r["id"] for r in rs], "messungen": sum(m.get("anzahl", 1) for m in ms),
                 "chargen": sorted({r["charge"] for r in rs if r["charge"]}), "zeitraum": [min(r["datum"] for r in rs), max(r["datum"] for r in rs)]}
        props: list[dict[str, Any]] = []
        notes: list[str] = []
        if art == "mass":
            for rich in ("X", "Y", "Z", "Bohrung", "Außen"):
                pts = [(m["soll"], m["ist"], m.get("anzahl", 1)) for m in ms if m["richtung"] == rich]
                if not pts:
                    continue
                f = _fit(pts)
                p: dict[str, Any] = {"richtung": rich, "n": f["n"], "mittlere_abweichung": round(f["mean_dev"], 4),
                                     "streuung": round(f["std"], 4), "spanne": [round(f["min_dev"], 4), round(f["max_dev"], 4)]}
                if f["n"] < MIN_N:
                    p["vorschlag"] = None
                    p["grund"] = f"Zu wenig Messungen ({f['n']} < {MIN_N}): kein Vorschlag"
                elif abs(f["mean_dev"]) < max(2 * f["std"] / math.sqrt(f["n"]), 0.02):
                    p["vorschlag"] = None
                    p["grund"] = "Abweichung liegt innerhalb der Messstreuung: keine Korrektur nötig"
                elif rich == "Bohrung":
                    p["vorschlag"] = {"was": "Bohrungen im Modell aufmaßen", "wert": round(-f["mean_dev"], 3), "einheit": "mm im Durchmesser",
                                      "text": f"Bohrungen werden im Mittel {abs(f['mean_dev']):.3f} mm {'zu klein' if f['mean_dev'] < 0 else 'zu groß'}: "
                                              f"Durchmesser im Modell um {-f['mean_dev']:+.3f} mm anpassen (oder Lochkompensation im Profil)."}
                else:
                    scale = 1 / f["a"] if abs(f["a"]) > 1e-9 else 1.0
                    p["vorschlag"] = {"was": f"Maßkorrektur {rich}", "skalierung": round(scale, 5), "versatz": round(-f["b"] / f["a"] if f["a"] else -f["b"], 4),
                                      "text": f"Ist ≈ {f['a']:.4f} · Soll {f['b']:+.3f} mm. Für Sollmaß im Modell Skalierung {scale:.5f} "
                                              f"bzw. Versatz {-f['mean_dev']:+.3f} mm in {rich} prüfen (Schrumpfung/Kompensation im Profil)."}
                if p.get("vorschlag") and f["std"] > max(abs(f["mean_dev"]), 0.05):
                    p["unsicher"] = True
                    p["grund"] = "Streuung größer als die Korrektur: zuerst Ursache klären (Messmittel, Verzug)"
                props.append(p)
        else:
            good = ERGEBNISSE[art][0] if art in ("ueberhang", "bruecke") else ("passt" if art == "passung" else "fest")
            t = _threshold(ms, good, ERGEBNISSE[art], art in ("passung",))
            n = basis["messungen"]
            p = {"n": n, "werte": t["werte"], "widerspruch": t["gemischt"]}
            if n < MIN_N or not t["gut"]:
                p["vorschlag"] = None
                p["grund"] = f"Zu wenig Messungen ({n} < {MIN_N})" if n < MIN_N else "Kein Wert mit eindeutig gutem Ergebnis"
            elif art == "passung":
                v = min(t["gut"])
                p["vorschlag"] = {"was": "Spiel pro Seite", "wert": v, "text": f"Kleinstes eindeutig passendes Spiel: {v:g} mm pro Seite (als Parameter bewusst übernehmen)."}
            elif art == "presssitz":
                v = max(t["gut"])
                p["vorschlag"] = {"was": "Übermaß im Durchmesser", "wert": v, "text": f"Größtes eindeutig festes Übermaß ohne Bruch: {v:g} mm."}
            elif art == "ueberhang":
                v = max(t["gut"])
                p["vorschlag"] = {"was": "Grenzwinkel Überhang", "wert": v, "text": f"Bis {v:g}° zur Senkrechten sauber; darüber Stütze oder Fase vorsehen."}
            else:
                v = max(t["gut"])
                p["vorschlag"] = {"was": "Brückenlänge", "wert": v, "text": f"Brücken bis {v:g} mm sauber; längere teilen oder stützen."}
            if t["gemischt"]:
                notes.append("Widersprüchliche Ergebnisse bei " + ", ".join(f"{v:g}" for v in t["gemischt"]) + ": mehr Messungen empfohlen")
            props.append(p)
        out.append({"art": art, "art_label": ARTEN[art], "kontext": ctx, "basis": basis, "ergebnisse": props, "hinweise": notes})
    # Widerspruch zwischen Profilen derselben Maschine/Material sichtbar machen (nie mitteln)
    contra = []
    for i, a in enumerate(out):
        for b in out[i + 1:]:
            if a["art"] == b["art"] == "mass" and a["kontext"]["maschine"] == b["kontext"]["maschine"] and a["kontext"] != b["kontext"]:
                for pa in a["ergebnisse"]:
                    for pb in b["ergebnisse"]:
                        if pa["richtung"] == pb["richtung"] and pa.get("vorschlag") and pb.get("vorschlag") and \
                                pa["mittlere_abweichung"] * pb["mittlere_abweichung"] < 0:
                            contra.append({"richtung": pa["richtung"], "a": a["kontext"], "b": b["kontext"],
                                           "text": f"{pa['richtung']}: {a['kontext']['profil']} {pa['mittlere_abweichung']:+.3f} mm, "
                                                   f"{b['kontext']['profil']} {pb['mittlere_abweichung']:+.3f} mm – getrennt behandelt, nicht gemittelt"})
    return {"gruppen": out, "widersprueche": contra,
            "hinweis": "Vorschläge ändern kein Profil und kein Modell. Übernahme nur bewusst durch Sie."}
