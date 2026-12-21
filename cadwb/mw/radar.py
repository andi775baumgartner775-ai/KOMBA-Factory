"""Radar: Trends aus datierten Beobachtungen, Lücken, Wettbewerbe mit Frist, fällige Quellen.

Eine kumulierte Zahl ist kein Wachstum: ein Trend entsteht erst aus zwei datierten Beobachtungen derselben Seite und
Kennzahl. Jede Beobachtung trägt Quelle, Zeitpunkt und Art der Erfassung (manuell, CSV, Link mit übernommenem Text,
Screenshot-Beleg). Abgerufen wird nichts automatisch: die App öffnet höchstens die Quelle im Browser.
"""
from __future__ import annotations

import datetime as _dt
import re
from typing import Any

from ..core.errors import CadError

ERFASSUNG = ("manuell", "csv", "link", "screenshot", "testdaten")
KENNZAHLEN = ("ansichten", "downloads", "drucke", "likes", "boosts", "kommentare", "sammlungen")


def _zeit(s: str) -> _dt.datetime:
    try:
        t = _dt.datetime.fromisoformat(str(s).replace("Z", "+00:00"))
    except ValueError as e:
        raise CadError("SCHEMA_INVALID", f"Zeitpunkt '{s}' ist kein ISO-Datum (z. B. 2026-12-21T18:00+01:00)") from e
    return t if t.tzinfo else t.astimezone()


def beobachtung_pruefen(b: dict[str, Any]) -> dict[str, Any]:
    if not str(b.get("quelle", "")).strip():
        raise CadError("SCHEMA_INVALID", "Quelle fehlt", path="quelle", hint="Woher stammt der Befund? Link oder Beschreibung")
    _zeit(b.get("zeitpunkt", ""))
    if b.get("erfassung", "manuell") not in ERFASSUNG:
        raise CadError("SCHEMA_INVALID", f"Erfassung: {', '.join(ERFASSUNG)}")
    w = b.get("werte") or {}
    for k, v in w.items():
        if k not in KENNZAHLEN:
            raise CadError("SCHEMA_INVALID", f"Kennzahl '{k}' unbekannt ({', '.join(KENNZAHLEN)})")
        if v is not None and (not isinstance(v, (int, float)) or v < 0):
            raise CadError("SCHEMA_INVALID", f"{k}: Zahl ≥ 0 oder leer (unbekannt)")
    return {"quelle": str(b["quelle"]).strip()[:400], "url": str(b.get("url", ""))[:400], "titel": str(b.get("titel", ""))[:200],
            "zeitpunkt": _zeit(b["zeitpunkt"]).isoformat(timespec="minutes"), "erfassung": b.get("erfassung", "manuell"),
            "werte": {k: v for k, v in w.items()}, "luecken": [str(x)[:200] for x in (b.get("luecken") or []) if str(x).strip()][:20],
            "notiz": str(b.get("notiz", ""))[:2000], "beleg": b.get("beleg")}


def trends(beob: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Je Seite (URL, sonst Titel) und Kennzahl: Zuwachs pro Tag zwischen erster und letzter datierter Beobachtung."""
    grp: dict[str, list[dict[str, Any]]] = {}
    for b in beob:
        key = b.get("url") or b.get("titel") or b["quelle"]
        grp.setdefault(key, []).append(b)
    out = []
    for key, bs in grp.items():
        bs = sorted(bs, key=lambda x: _zeit(x["zeitpunkt"]))
        row: dict[str, Any] = {"seite": key, "titel": bs[-1].get("titel") or key, "beobachtungen": len(bs), "kennzahlen": {},
                               "testdaten": any(b.get("erfassung") == "testdaten" for b in bs)}
        for k in KENNZAHLEN:
            pts = [(_zeit(b["zeitpunkt"]), b["werte"][k]) for b in bs if b.get("werte", {}).get(k) is not None]
            if not pts:
                continue
            if len(pts) < 2:
                row["kennzahlen"][k] = {"stand": pts[-1][1], "pro_tag": None, "hinweis": "nur ein Zeitpunkt: kein Wachstum ableitbar"}
                continue
            tage = (pts[-1][0] - pts[0][0]).total_seconds() / 86400
            if tage < 0.04:
                row["kennzahlen"][k] = {"stand": pts[-1][1], "pro_tag": None, "hinweis": "Zeitpunkte zu nah beieinander"}
                continue
            pro = (pts[-1][1] - pts[0][1]) / tage
            row["kennzahlen"][k] = {"stand": pts[-1][1], "pro_tag": round(pro, 2), "tage": round(tage, 1),
                                    "hinweis": "Zuwachs über " + f"{tage:.1f} Tage" + (" (unsicher: < 3 Tage)" if tage < 3 else "")}
        out.append(row)
    out.sort(key=lambda r: -max([v["pro_tag"] or 0 for v in r["kennzahlen"].values()] or [0]))
    return out


def _norm(t: str) -> str:
    return re.sub(r"\s+", " ", re.sub(r"[^\wäöüß ]", " ", t.lower())).strip()


def luecken(beob: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Wiederkehrende Wünsche/Lücken: gleiche Formulierung (normalisiert) über mehrere Beobachtungen gezählt."""
    m: dict[str, dict[str, Any]] = {}
    for b in beob:
        for l in b.get("luecken") or []:
            k = _norm(l)
            e = m.setdefault(k, {"text": l, "anzahl": 0, "quellen": [], "testdaten": False})
            e["anzahl"] += 1
            e["testdaten"] |= b.get("erfassung") == "testdaten"
            if b["quelle"] not in e["quellen"]:
                e["quellen"].append(b["quelle"])
    return sorted(m.values(), key=lambda e: (-e["anzahl"], e["text"]))


def wettbewerb_pruefen(w: dict[str, Any]) -> dict[str, Any]:
    if not str(w.get("name", "")).strip():
        raise CadError("SCHEMA_INVALID", "Name des Wettbewerbs fehlt", path="name")
    frist = w.get("frist")
    if frist:
        t = _zeit(frist)
        if t.tzinfo is None:
            raise CadError("SCHEMA_INVALID", "Frist braucht eine Zeitzone")
    return {"name": str(w["name"])[:200], "thema": str(w.get("thema", ""))[:400], "url": str(w.get("url", ""))[:400],
            "frist": frist or "", "bedingungen": str(w.get("bedingungen", ""))[:4000], "preise": str(w.get("preise", ""))[:2000],
            "regeln_geprueft": w.get("regeln_geprueft") or "", "erfassung": w.get("erfassung", "manuell"),
            "notiz": str(w.get("notiz", ""))[:2000]}


def wettbewerb_stand(w: dict[str, Any], einst: dict[str, Any], jetzt: _dt.datetime | None = None, aufwand_h: float = 8.0) -> dict[str, Any]:
    """Status für die Empfehlung: abgelaufen, unklar, knapp oder machbar, mit eingeplanter Zeit für Druck, Test, Fotos, Reserve."""
    jetzt = jetzt or _dt.datetime.now().astimezone()
    bedarf = aufwand_h + float(einst["test_h"]) + float(einst["fotos_h"]) + float(einst["reserve_h"])
    gruende = []
    if not w.get("frist"):
        return {"status": "unklar", "gruende": ["Frist fehlt"], "bedarf_h": bedarf}
    frist = _zeit(w["frist"])
    rest_h = (frist - jetzt).total_seconds() / 3600
    if rest_h <= 0:
        return {"status": "abgelaufen", "gruende": [f"Frist {frist.isoformat(timespec='minutes')} vorbei"], "rest_h": round(rest_h, 1), "bedarf_h": bedarf}
    if not w.get("regeln_geprueft"):
        gruende.append("Teilnahmebedingungen nicht geprüft")
    elif (jetzt - _zeit(w["regeln_geprueft"])).total_seconds() > 3 * 86400:
        gruende.append("Regeln vor mehr als 3 Tagen geprüft: vor dem Upload erneut prüfen")
    if not w.get("url"):
        gruende.append("Keine direkte Quelle")
    status = "unklar" if gruende and not w.get("regeln_geprueft") else ("knapp" if rest_h < bedarf else "machbar")
    if rest_h < bedarf:
        gruende.append(f"Restzeit {rest_h:.0f} h < Bedarf {bedarf:.0f} h (Konstruktion/Druck {aufwand_h:g} h, Test, Fotos, Reserve)")
    return {"status": status, "gruende": gruende, "rest_h": round(rest_h, 1), "bedarf_h": bedarf,
            "frist_lokal": frist.astimezone().isoformat(timespec="minutes")}


def faellige_quellen(quellen: list[dict[str, Any]], jetzt: _dt.datetime | None = None) -> list[dict[str, Any]]:
    """Quellen mit Zeitplan (Stunden), deren nächste Durchsicht fällig ist. Gilt nur, solange die App läuft."""
    jetzt = jetzt or _dt.datetime.now().astimezone()
    out = []
    for q in quellen:
        h = q.get("intervall_h")
        if not h:
            continue
        letzte = q.get("zuletzt")
        if not letzte or (jetzt - _zeit(letzte)).total_seconds() >= float(h) * 3600:
            out.append({"id": q["id"], "name": q.get("name"), "url": q.get("url"), "zuletzt": letzte or None})
    return out
