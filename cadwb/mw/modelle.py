"""„Meine Modelle“: veröffentlichte Modelle, Zeitreihen, vergleichbare Fenster, Empfehlungen, Erträge.

- Ein Modell verknüpft Modellseite (ID/URL) mit Factory-Projekt und exakter Revision.
- Messungen sind datiert und tragen ihre Quelle. Fehlende Werte bleiben None (unbekannt), nie 0.
- Fenster zählen ab Veröffentlichung (7/30 Tage). Ein Fensterwert braucht eine Messung am oder nach dem Fensterende,
  sonst ist er „unvollständig“. Zwischen zwei Messungen wird linear interpoliert und das als Schätzung markiert.
- Empfehlungen nennen den Datengrund und sagen „Verdacht“, wo Daten keine Ursache belegen.
- Erträge sind nach Art getrennt (Punkte, Exclusive Points, Preis, Gutschein, Auszahlung). Es gibt kein Ertragsversprechen.
"""
from __future__ import annotations

import csv
import datetime as _dt
import io
import re
from typing import Any

from ..core.errors import CadError
from .radar import KENNZAHLEN, _zeit

ERTRAG_ARTEN = ("punkte", "exclusive_punkte", "wettbewerbspreis", "gutschein", "auszahlung")


def modell_pruefen(m: dict[str, Any]) -> dict[str, Any]:
    ref = str(m.get("url") or m.get("modell_id") or "").strip()
    if not ref:
        raise CadError("SCHEMA_INVALID", "Modell-ID oder URL fehlt", path="url")
    mid = m.get("modell_id") or (re.search(r"/models/(\d+)", ref).group(1) if re.search(r"/models/(\d+)", ref) else ref)
    if m.get("veroeffentlicht"):
        _zeit(m["veroeffentlicht"])
    return {"modell_id": str(mid)[:80], "url": str(m.get("url", ""))[:400], "titel": str(m.get("titel", ""))[:200],
            "projekt": str(m.get("projekt", ""))[:400], "revision": str(m.get("revision", ""))[:40],
            "auftrag": m.get("auftrag"), "veroeffentlicht": m.get("veroeffentlicht") or "",
            "ereignisse": [{"zeitpunkt": e["zeitpunkt"], "text": str(e.get("text", ""))[:300], "verzerrt": bool(e.get("verzerrt", True))}
                           for e in (m.get("ereignisse") or [])],
            "rueckmeldungen": [str(x)[:300] for x in (m.get("rueckmeldungen") or [])][:200],
            "druckbefunde": [str(x)[:300] for x in (m.get("druckbefunde") or [])][:200],
            "aufwand_h": m.get("aufwand_h"), "testdaten": bool(m.get("testdaten"))}


def messung_pruefen(x: dict[str, Any]) -> dict[str, Any]:
    if not x.get("modell"):
        raise CadError("SCHEMA_INVALID", "Modell fehlt", path="modell")
    _zeit(x.get("zeitpunkt", ""))
    w = x.get("werte") or {}
    for k, v in w.items():
        if k not in KENNZAHLEN:
            raise CadError("SCHEMA_INVALID", f"Kennzahl '{k}' unbekannt")
        if v is not None and (not isinstance(v, (int, float)) or v < 0):
            raise CadError("SCHEMA_INVALID", f"{k}: Zahl ≥ 0 oder leer")
    return {"modell": x["modell"], "zeitpunkt": _zeit(x["zeitpunkt"]).isoformat(timespec="minutes"), "werte": dict(w),
            "quelle": str(x.get("quelle", "manuell"))[:200], "beleg": x.get("beleg")}


def csv_lesen(text: str, modelle: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """CSV mit Kopfzeile: zeitpunkt (oder datum), modell (ID/URL/Titel), dann Kennzahlen. Leere Zellen = unbekannt."""
    if len(text) > 5_000_000:
        raise CadError("INPUT_TOO_LARGE", "CSV größer als 5 MB")
    sample = text[:2000]
    try:
        dialect = csv.Sniffer().sniff(sample, delimiters=",;\t")
    except csv.Error:
        dialect = csv.excel
    rows = list(csv.DictReader(io.StringIO(text), dialect=dialect))
    if not rows:
        raise CadError("SCHEMA_INVALID", "CSV ohne Daten")
    by = {}
    for m in modelle:
        for k in (m["id"], m.get("modell_id"), m.get("url"), m.get("titel")):
            if k:
                by[str(k).strip().lower()] = m["id"]
    out = []
    for n, r in enumerate(rows, start=2):
        r = {str(k).strip().lower(): (v or "").strip() for k, v in r.items() if k}
        mid = by.get((r.get("modell") or r.get("modell_id") or r.get("url") or "").lower())
        if not mid:
            raise CadError("NOT_FOUND", f"Zeile {n}: Modell '{r.get('modell', '')}' ist nicht verknüpft", hint="Erst unter Meine Modelle anlegen")
        werte: dict[str, Any] = {}
        for k in KENNZAHLEN:
            if k in r:
                v = r[k].replace(".", "").replace(" ", "") if re.fullmatch(r"[\d .]+", r[k] or "") else r[k]
                werte[k] = None if v == "" else float(str(v).replace(",", "."))
        out.append(messung_pruefen({"modell": mid, "zeitpunkt": r.get("zeitpunkt") or r.get("datum"), "werte": werte, "quelle": "csv"}))
    return out


def fensterwert(mess: list[dict[str, Any]], start: _dt.datetime, tage: int, k: str) -> dict[str, Any]:
    ende = start + _dt.timedelta(days=tage)
    pts = sorted(((_zeit(m["zeitpunkt"]), m["werte"].get(k)) for m in mess if m["werte"].get(k) is not None), key=lambda p: p[0])
    if not pts:
        return {"wert": None, "stand": "unbekannt"}
    nach = [p for p in pts if p[0] >= ende]
    vor = [p for p in pts if p[0] <= ende]
    if not nach:
        return {"wert": None, "stand": f"unvollständig: letzte Messung nach {(pts[-1][0] - start).days} Tagen", "bisher": pts[-1][1]}
    a = nach[0]
    if a[0] == ende or not vor:
        return {"wert": a[1], "stand": "gemessen" if a[0] == ende or (a[0] - ende).total_seconds() < 6 * 3600 else "Messung nach Fensterende (obere Schranke)"}
    b = vor[-1]
    t = (ende - b[0]).total_seconds() / max(1.0, (a[0] - b[0]).total_seconds())
    return {"wert": round(b[1] + (a[1] - b[1]) * t, 1), "stand": "interpoliert (Schätzung)"}


def auswerten(m: dict[str, Any], mess: list[dict[str, Any]], fenster: tuple[int, ...] = (7, 30)) -> dict[str, Any]:
    if not m.get("veroeffentlicht"):
        return {"fenster": {}, "hinweise": ["Veröffentlichungsdatum fehlt: keine vergleichbaren Fenster"], "unsicher": True}
    start = _zeit(m["veroeffentlicht"])
    out: dict[str, Any] = {}
    for t in fenster:
        out[str(t)] = {k: fensterwert(mess, start, t, k) for k in KENNZAHLEN}
    hinweise = []
    n = len(mess)
    if n < 3:
        hinweise.append(f"Nur {n} Messung(en): Aussagen unsicher")
    for e in m.get("ereignisse") or []:
        if e.get("verzerrt"):
            hinweise.append(f"Verzerrender Effekt: {e['text']} ({e['zeitpunkt'][:10]})")
    return {"fenster": out, "hinweise": hinweise, "unsicher": n < 3 or any(e.get("verzerrt") for e in m.get("ereignisse") or [])}


def empfehlungen(m: dict[str, Any], aus: dict[str, Any], fenster: str = "30") -> list[dict[str, str]]:
    f = aus.get("fenster", {}).get(fenster) or aus.get("fenster", {}).get("7") or {}
    def w(k: str) -> float | None:
        return (f.get(k) or {}).get("wert")
    out = []
    v, d, p = w("ansichten"), w("downloads"), w("drucke")
    unsicher = " (unsichere Datenlage)" if aus.get("unsicher") else ""
    if v is not None and p is not None and v >= 200 and p / max(v, 1) < 0.02:
        out.append({"art": "Profil und Anleitung prüfen", "grund": f"{v:.0f} Ansichten, aber {p:.0f} Drucke ({p / max(v, 1):.1%}) im {fenster}-Tage-Fenster{unsicher}",
                    "sicherheit": "Verdacht: Daten zeigen geringe Druckquote, nicht die Ursache"})
    if d is not None and p is not None and d >= 30 and p / max(d, 1) < 0.15:
        out.append({"art": "Druckprofil nachreichen oder verbessern", "grund": f"{d:.0f} Downloads, {p:.0f} Drucke{unsicher}",
                    "sicherheit": "Verdacht"})
    wuensche: dict[str, int] = {}
    for r in m.get("rueckmeldungen") or []:
        for kw in re.findall(r"\b(breiter|größer|kleiner|länger|kürzer|variante|wider|bigger|smaller|longer)\b", r.lower()):
            wuensche[kw] = wuensche.get(kw, 0) + 1
    for kw, c in wuensche.items():
        if c >= 2:
            out.append({"art": "Gefragte Variante ergänzen", "grund": f"{c}× nach „{kw}“ gefragt", "sicherheit": "belegt durch Rückmeldungen"})
    probleme: dict[str, int] = {}
    for r in (m.get("rueckmeldungen") or []) + (m.get("druckbefunde") or []):
        for kw in re.findall(r"\b(bricht|gebrochen|klemmt|zu eng|zu locker|passt nicht|warping|stützen|support|broke|tight|loose)\b", r.lower()):
            probleme[kw] = probleme.get(kw, 0) + 1
    for kw, c in probleme.items():
        if c >= 2:
            out.append({"art": "Konstruktion prüfen (neue Revision)", "grund": f"{c}× „{kw}“ in Rückmeldungen/Druckbefunden",
                        "sicherheit": "wiederkehrend, Ursache in Konstruktion prüfen"})
    if p is not None and p >= 50:
        out.append({"art": "Mechanismus in neuer Anwendung nutzen", "grund": f"{p:.0f} Drucke im Fenster: der Mechanismus kommt an{unsicher}",
                    "sicherheit": "Hinweis, keine Ertragsprognose"})
    return out


def ertrag_pruefen(e: dict[str, Any]) -> dict[str, Any]:
    if e.get("art") not in ERTRAG_ARTEN:
        raise CadError("SCHEMA_INVALID", f"Art: {', '.join(ERTRAG_ARTEN)}")
    _zeit(e.get("zeitpunkt", ""))
    if not isinstance(e.get("betrag"), (int, float)):
        raise CadError("SCHEMA_INVALID", "Betrag als Zahl")
    return {"art": e["art"], "zeitpunkt": _zeit(e["zeitpunkt"]).isoformat(timespec="minutes"), "betrag": e["betrag"],
            "einheit": str(e.get("einheit", "Punkte" if "punkte" in e["art"] else "EUR"))[:20], "modell": e.get("modell"),
            "notiz": str(e.get("notiz", ""))[:500]}


def ertraege_summe(es: list[dict[str, Any]]) -> dict[str, dict[str, float]]:
    out: dict[str, dict[str, float]] = {}
    for e in es:
        out.setdefault(e["art"], {}).setdefault(e["einheit"], 0.0)
        out[e["art"]][e["einheit"]] += float(e["betrag"])
    return out
