"""Erfolgskennzahlen (Vision §8), nur lokal im Zustandsordner.

Praxis: Zeit bis zum funktionierenden Teil, Erfolgsquote des ersten Drucks, Abweichungen, Eingriffe, Materialverlust,
Funktionstests – aus den Nachweisen, die der Mensch einträgt. Software: Rechenzeit der Prüfberichte, Wiederverwendung von
Lösungen und Werkzeugen, Regressionen – je App-Version, damit Versionen vergleichbar sind. Nichts verlässt den Rechner.
"""
from __future__ import annotations

import datetime as _dt
import json
import sqlite3
import statistics
import threading
import time
from pathlib import Path
from typing import Any, Callable

ARTEN = ("bericht", "einsatz", "benchmark")


def _version() -> str:
    from .. import __version__
    return __version__


class Kennzahlen:
    _default: "Kennzahlen | None" = None
    _lock = threading.Lock()

    def __init__(self, path: Path):
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with self._db() as db:
            db.execute("CREATE TABLE IF NOT EXISTS ereignisse (ts TEXT, version TEXT, art TEXT, data TEXT)")

    @classmethod
    def default(cls) -> "Kennzahlen":
        from ..service.paths import state_dir
        with cls._lock:
            p = state_dir() / "kennzahlen.sqlite"
            if cls._default is None or cls._default.path != p:
                cls._default = Kennzahlen(p)
            return cls._default

    def _db(self) -> sqlite3.Connection:
        return sqlite3.connect(str(self.path), timeout=10)

    def log(self, art: str, version: str | None = None, **data: Any) -> None:
        if art not in ARTEN:
            raise ValueError(art)
        with self._db() as db:
            db.execute("INSERT INTO ereignisse VALUES (?,?,?,?)", (_dt.datetime.now().isoformat(timespec="seconds"), version or _version(), art,
                                                                  json.dumps(data, ensure_ascii=False)))
            # begrenzen: höchstens 20 000 Berichtsereignisse
            db.execute("DELETE FROM ereignisse WHERE rowid IN (SELECT rowid FROM ereignisse WHERE art='bericht' ORDER BY ts DESC LIMIT -1 OFFSET 20000)")

    def ereignisse(self, art: str | None = None) -> list[dict[str, Any]]:
        with self._db() as db:
            rows = db.execute("SELECT ts, version, art, data FROM ereignisse" + (" WHERE art=?" if art else "") + " ORDER BY ts, rowid",
                              (art,) if art else ()).fetchall()
        return [{"ts": t, "version": v, "art": a, **json.loads(d)} for t, v, a, d in rows]

    def zusammenfassung(self, bib: Any) -> dict[str, Any]:
        return {"praxis": praxis(bib.nachweise()), "software": software(self.ereignisse()), "bibliothek": bib.kennzahlen()}


def praxis(nachweise: list[dict[str, Any]]) -> dict[str, Any]:
    """Aus den Praxisnachweisen des Menschen (Drucke, Dauertests)."""
    druck = [n for n in nachweise if n["quelle"] == "mensch" and n["stufe"] == "gedruckt"]
    erste: dict[tuple[str, str], dict[str, Any]] = {}
    for n in druck:
        erste.setdefault((n.get("projekt", ""), n.get("teil", "")), n)
    zeiten = [n["zeit_h"] for n in druck if n.get("zeit_h") is not None and n["ergebnis"] == "bestanden"]
    abw = [abs(n["abweichung_mm"]) for n in druck if n.get("abweichung_mm") is not None]
    return {
        "drucke": len(druck),
        "erfolgsquote_erstdruck": None if not erste else round(sum(1 for n in erste.values() if n["ergebnis"] == "bestanden") / len(erste), 3),
        "teile_mit_erstdruck": len(erste),
        "zeit_bis_funktion_h": None if not zeiten else round(statistics.median(zeiten), 2),
        "abweichung_mm": None if not abw else {"mittel": round(statistics.fmean(abw), 3), "max": round(max(abw), 3), "n": len(abw)},
        "eingriffe": sum(int(n.get("eingriffe") or 0) for n in druck),
        "materialverlust_g": round(sum(float(n.get("material_g") or 0) for n in druck if n["ergebnis"] == "fehlgeschlagen"), 1),
        "funktionstests": sum(len(n.get("messwerte") or []) for n in nachweise if n["quelle"] == "mensch"),
        "dauertests": sum(1 for n in nachweise if n["quelle"] == "mensch" and n["stufe"] == "dauertest"),
        "fehlschlaege": sum(1 for n in nachweise if n["ergebnis"] == "fehlgeschlagen"),
    }


def software(ev: list[dict[str, Any]]) -> dict[str, Any]:
    """Je Version: Rechenzeit der Berichte, Wiederverwendung, Benchmark (Selbsttest aller Lösungen) und Regressionen."""
    versionen: dict[str, dict[str, Any]] = {}
    for e in ev:
        v = versionen.setdefault(e["version"], {"version": e["version"], "berichte": 0, "_d": [], "_dg": [], "einsaetze": 0, "_l": {},
                                                "benchmark": None})
        if e["art"] == "bericht":
            v["berichte"] += 1
            (v["_dg"] if e.get("gruendlich") else v["_d"]).append(float(e.get("dauer_s", 0)))
        elif e["art"] == "einsatz":
            v["einsaetze"] += 1
            v["_l"][e.get("loesung", "?")] = v["_l"].get(e.get("loesung", "?"), 0) + 1
        elif e["art"] == "benchmark":
            v["benchmark"] = {"ts": e["ts"], "ergebnisse": e.get("ergebnisse", {}), "dauer_s": e.get("dauer_s")}
    out = []
    prev_bench: dict[str, Any] | None = None
    for key in sorted(versionen, key=_vkey):
        v = versionen[key]
        b = v["benchmark"]
        reg = []
        if b and prev_bench:
            for rid, r in b["ergebnisse"].items():
                p = prev_bench.get(rid)
                if p and p.get("bestanden") and not r.get("bestanden"):
                    reg.append(rid)
                elif p and p.get("dauer_s") and r.get("dauer_s") and r["dauer_s"] > 1.5 * p["dauer_s"] + 1:
                    reg.append(f"{rid} (langsamer: {p['dauer_s']:.1f} → {r['dauer_s']:.1f} s)")
        out.append({"version": key, "berichte": v["berichte"],
                    "bericht_median_s": round(statistics.median(v["_d"]), 3) if v["_d"] else None,
                    "gruendlich_median_s": round(statistics.median(v["_dg"]), 2) if v["_dg"] else None,
                    "einsaetze": v["einsaetze"], "wiederverwendung": dict(sorted(v["_l"].items(), key=lambda x: -x[1])),
                    "benchmark": None if not b else {"bestanden": sum(1 for r in b["ergebnisse"].values() if r.get("bestanden")),
                                                     "gesamt": len(b["ergebnisse"]), "dauer_s": b["dauer_s"], "ts": b["ts"]},
                    "regressionen": reg})
        if b:
            prev_bench = b["ergebnisse"]
    return {"versionen": out}


def _vkey(v: str) -> tuple[int, ...]:
    try:
        return tuple(int(x) for x in v.split("."))
    except ValueError:
        return (0,)


def benchmark(bib: Any, engine: Callable[..., dict[str, Any]], kz: Kennzahlen) -> dict[str, Any]:
    """Selbsttest aller verfügbaren Lösungen (ohne Bild) als Software-Kennzahl dieser Version."""
    from .bibliothek import selbsttest
    t0 = time.monotonic()
    erg: dict[str, Any] = {}
    for rid, (r, _) in sorted(bib.verfuegbar().items()):
        t = selbsttest(r, engine, bild=False)
        erg[rid] = {"bestanden": t["bestanden"], "dauer_s": t["dauer_s"], "bewegung": t["bewegung_geprueft"], "hash": r.hash}
    dauer = round(time.monotonic() - t0, 1)
    kz.log("benchmark", ergebnisse=erg, dauer_s=dauer)
    return {"ergebnisse": erg, "dauer_s": dauer}
