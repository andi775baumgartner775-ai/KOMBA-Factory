"""Ideen: begründete Vorschläge aus Lücken, Wettbewerben und bewährten Mechanismen; Bewertung editierbar.

Der Generator braucht keine KI. Er verbindet beobachtete Lücken und Wettbewerbsthemen mit den geprüften Lösungen
der Bibliothek, sodass jede Idee einen konstruierbaren Kern hat. Ideen ohne passenden Mechanismus kommen von Mensch
oder Agent und werden im Auftrag an Claude/Codex übergeben. Nahezu gleiche Ideen werden zusammengelegt
(Ähnlichkeit der Wörter), Varianten gehören auf eine Modellseite.
"""
from __future__ import annotations

import datetime as _dt
import re
from typing import Any

from ..core.errors import CadError

KRITERIEN = ("nutzen", "eigenstaendigkeit", "nachfrage", "druckbarkeit")
STATUS = ("idee", "verworfen", "freigegeben")

# Eigene Anwendungen je bewährtem Mechanismus (keine Nachbauten fremder Designs). Eingaben belegen die Lösung vor.
ANWENDUNGEN: dict[str, list[dict[str, Any]]] = {
    "scharnier_offenhalter": [
        {"titel": "Klappbox für Speicherkarten mit stehendem Deckel", "titel_en": "SD Card Box with Stay-Open Lid", "problem": "Bei kleinen Boxen fällt der Deckel beim Entnehmen zu",
         "zielgruppe": "Fotografen, Bastler", "nutzen": "Deckel bleibt bei 110° offen, beide Hände frei", "eingaben": {"winkel": 110}},
        {"titel": "Werkbank-Klappe mit Offenhalter", "titel_en": "Workbench Flap with Stay-Open Hinge", "problem": "Klappen an Werkzeugkästen brauchen Stütze oder Magnet",
         "zielgruppe": "Werkstatt", "nutzen": "Offenhalten ohne Feder und Magnet, nur ein Stift als Kaufteil", "eingaben": {"winkel": 120}},
    ],
    "schnappverschluss": [
        {"titel": "Kabelbox mit Schnappdeckel ohne Schrauben", "titel_en": "Screwless Cable Box with Snap Lid", "problem": "Kabelboxen mit Schrauben sind umständlich zu öffnen",
         "zielgruppe": "Schreibtisch, Haushalt", "nutzen": "Werkzeuglos öffnen und schließen, hält trotzdem fest", "eingaben": {}},
        {"titel": "Tablettendose mit hörbarem Schnappverschluss", "titel_en": "Pill Box with Audible Snap Lock", "problem": "Dosen öffnen sich in der Tasche",
         "zielgruppe": "Unterwegs", "nutzen": "Schnapphaken mit Dehnungsnachweis statt Gewinde", "eingaben": {}},
    ],
    "stirnradpaar": [
        {"titel": "Lehrmodell Zahnradübersetzung zum Drehen", "titel_en": "Gear Ratio Teaching Model", "problem": "Übersetzung ist im Unterricht schwer greifbar",
         "zielgruppe": "Schule, Maker-Kurse", "nutzen": "Evolventenverzahnung mit geprüftem Eingriff, Übersetzung ablesbar", "eingaben": {}},
    ],
    "schiebefuehrung": [
        {"titel": "Schiebedeckel-Box mit Endanschlag", "titel_en": "Sliding Lid Box with End Stop", "problem": "Schiebedeckel klemmen oder fallen heraus",
         "zielgruppe": "Organizer, Spiele", "nutzen": "Führung mit Spiel aus Testreihe, Hub geprüft", "eingaben": {}},
        {"titel": "Schublade unter der Werkbankplatte", "titel_en": "Under-Bench Drawer", "problem": "Kleinteile liegen lose auf der Platte",
         "zielgruppe": "Werkstatt", "nutzen": "Schiebeführung mit Anschlag, ohne Metallauszug", "eingaben": {}},
    ],
    "lageraufnahme": [
        {"titel": "Drehteller mit 608-Kugellager für Lackier- und Bastelarbeiten", "titel_en": "608 Bearing Turntable for Painting", "problem": "Teile beim Lackieren ständig anfassen",
         "zielgruppe": "Modellbau", "nutzen": "Leichtgängig dank Normlager, Presssitz nach Norm-Nennmaß", "eingaben": {}},
        {"titel": "Spulenhalter mit Kugellager", "titel_en": "Spool Holder with Ball Bearing", "problem": "Filamentspulen laufen auf Dornen schwer",
         "zielgruppe": "3D-Druck", "nutzen": "Gleichmäßiger Abzug, Lager als Kaufteil mit Maß", "eingaben": {}},
    ],
    "platinenhalter": [
        {"titel": "Wandhalter für Mikrocontroller-Platinen mit Abstandsbolzen", "titel_en": "Wall Mount for Microcontroller Boards", "problem": "Platinen liegen lose oder werden geklebt",
         "zielgruppe": "Elektronik, Smart Home", "nutzen": "Bohrbild als Eingabe, Abstand für Lötpunkte", "eingaben": {}},
    ],
}


def _w(t: str) -> set[str]:
    return {w for w in re.sub(r"[^\wäöüß ]", " ", t.lower()).split() if len(w) > 3}


def aehnlich(a: dict[str, Any], b: dict[str, Any]) -> float:
    if _w(a.get("titel", "")) == _w(b.get("titel", "")):
        return 1.0
    wa, wb = _w(f"{a.get('titel', '')} {a.get('problem', '')}"), _w(f"{b.get('titel', '')} {b.get('problem', '')}")
    if not wa or not wb:
        return 0.0
    j = len(wa & wb) / len(wa | wb)
    return 1.0 if a.get("loesung") and a.get("loesung") == b.get("loesung") and j > 0.35 else j


def pruefen(i: dict[str, Any]) -> dict[str, Any]:
    if not str(i.get("titel", "")).strip():
        raise CadError("SCHEMA_INVALID", "Titel fehlt", path="titel")
    bew = i.get("bewertung") or {}
    for k, v in bew.items():
        if k not in KRITERIEN:
            raise CadError("SCHEMA_INVALID", f"Kriterium '{k}' unbekannt ({', '.join(KRITERIEN)})")
        if not isinstance(v, dict) or not (1 <= int(v.get("wert", 0)) <= 5):
            raise CadError("SCHEMA_INVALID", f"{k}: wert 1–5 mit begruendung")
    st = i.get("status", "idee")
    if st not in STATUS:
        raise CadError("SCHEMA_INVALID", f"Status: {', '.join(STATUS)}")
    keep = ("titel", "titel_en", "problem", "zielgruppe", "nutzen", "abgrenzung", "fdm_aufwand", "kaufteile", "quellen", "wettbewerb",
            "loesung", "eingaben", "bewertung", "status", "testdaten", "familie", "herkunft", "briefing", "aufwand_h")
    out = {k: i[k] for k in keep if k in i}
    out["status"] = st
    return out


def generieren(store: Any, bib: Any, n: int = 10, testdaten: bool = False) -> list[dict[str, Any]]:
    """n begründete, unterschiedliche Ideen. Quellen: Lücken (Radar), Wettbewerbe mit offener Frist, Mechanismen."""
    from .radar import luecken, wettbewerb_stand
    einst = store.einstellungen()
    beob = store.liste("beobachtung")
    lu = luecken(beob)
    wb = [w for w in store.liste("wettbewerb") if wettbewerb_stand(w, einst)["status"] in ("machbar", "knapp", "unklar")]
    verf = bib.verfuegbar()
    vorhanden = [i for i in store.liste("idee") if i.get("status") != "verworfen"]
    kand: list[dict[str, Any]] = []

    def basis(rid: str, app: dict[str, Any], herkunft: str, quellen: list[str], nachfrage: tuple[int, str], wid: str | None = None,
              td: bool = False) -> dict[str, Any]:
        r, _ = verf[rid]
        stand = bib.nachweis_stand(rid, r.hash)
        fremd = [f"{f.anzahl}× {f.text}" for f in r.grenzen.fremdteile]
        druck = 4 if stand["stufe"] in ("bewegung", "gedruckt", "dauertest") else 3
        return {
            "titel": app["titel"], "titel_en": app.get("titel_en", ""), "problem": app["problem"], "zielgruppe": app["zielgruppe"], "nutzen": app["nutzen"],
            "abgrenzung": f"Eigene Konstruktion auf Basis der geprüften Lösung „{r.name}“; vor Upload mit vorhandenen Modellen vergleichen.",
            "fdm_aufwand": 2 if len(r.grenzen.montage) <= 2 else 3, "kaufteile": fremd, "quellen": quellen, "wettbewerb": wid,
            "loesung": rid, "eingaben": app.get("eingaben", {}), "herkunft": herkunft, "testdaten": td, "status": "idee",
            "familie": r.name, "aufwand_h": 6.0,
            "bewertung": {
                "nutzen": {"wert": 4, "begruendung": app["nutzen"]},
                "eigenstaendigkeit": {"wert": 3, "begruendung": "Eigener Entwurf, Mechanismus aus der Bibliothek; Abgrenzung zu Bestehendem prüfen"},
                "nachfrage": {"wert": nachfrage[0], "begruendung": nachfrage[1]},
                "druckbarkeit": {"wert": druck, "begruendung": f"Nachweis der Lösung: {stand['stufe_label']}; Druckrichtung: {r.grenzen.druckrichtung or 'siehe Lösung'}"},
            }}

    # 1) Lücken aus dem Radar mit passendem Mechanismus
    for l in lu:
        hits = bib.suche(l["text"])[:1]
        if not hits or hits[0]["id"] not in ANWENDUNGEN:
            continue
        rid = hits[0]["id"]
        app = dict(ANWENDUNGEN[rid][0])
        app["problem"] = f"{l['text']} (Lücke, {l['anzahl']}× beobachtet)"
        kand.append(basis(rid, app, "Lücke aus Radar", l["quellen"], (min(5, 2 + l["anzahl"]), f"{l['anzahl']}× als Wunsch/Lücke beobachtet"),
                          td=l["testdaten"] or testdaten))
    # 2) Wettbewerbsthemen
    for w in wb:
        hits = bib.suche(f"{w.get('thema', '')} {w['name']}")[:1]
        if hits and hits[0]["id"] in ANWENDUNGEN:
            rid = hits[0]["id"]
            app = dict(ANWENDUNGEN[rid][-1])
            app["titel"] = f"{app['titel']} (Wettbewerb: {w['name']})"   # titel_en bleibt der Produktname
            kand.append(basis(rid, app, "Wettbewerb", [w.get("url") or w["name"]], (3, "Wettbewerbsthema, Nachfrage sonst nicht belegt"),
                              wid=w["id"], td=w.get("erfassung") == "testdaten" or testdaten))
    # 3) Zeitlose Anwendungen bewährter Mechanismen
    for rid, apps in ANWENDUNGEN.items():
        if rid not in verf:
            continue
        for app in apps:
            kand.append(basis(rid, app, "Bewährter Mechanismus", [f"Bibliothek: {rid}"], (2, "Keine Nachfrage beobachtet (unbekannt, nicht null)"),
                              td=testdaten))
    out: list[dict[str, Any]] = []
    je_loesung: dict[str, int] = {}
    for k in kand:
        if any(aehnlich(k, x) > 0.6 for x in out + vorhanden):
            continue
        if je_loesung.get(k["loesung"], 0) >= 2:
            continue
        je_loesung[k["loesung"]] = je_loesung.get(k["loesung"], 0) + 1
        out.append(k)
        if len(out) >= n:
            break
    return out


def summe(i: dict[str, Any]) -> int:
    return sum(int((i.get("bewertung") or {}).get(k, {}).get("wert", 0)) for k in KRITERIEN)


def frist_tage(i: dict[str, Any], wettbewerbe: dict[str, dict[str, Any]]) -> float | None:
    w = wettbewerbe.get(i.get("wettbewerb") or "")
    if not w or not w.get("frist"):
        return None
    from .radar import _zeit
    return round((_zeit(w["frist"]) - _dt.datetime.now().astimezone()).total_seconds() / 86400, 1)


def sortieren(ideen: list[dict[str, Any]], nach: str, wettbewerbe: dict[str, dict[str, Any]]) -> list[dict[str, Any]]:
    if nach == "frist":
        return sorted(ideen, key=lambda i: (frist_tage(i, wettbewerbe) is None, frist_tage(i, wettbewerbe) or 0))
    if nach in KRITERIEN:
        return sorted(ideen, key=lambda i: -int((i.get("bewertung") or {}).get(nach, {}).get("wert", 0)))
    return sorted(ideen, key=lambda i: -summe(i))


def hinweise_aehnlich(ideen: list[dict[str, Any]]) -> dict[str, list[str]]:
    out: dict[str, list[str]] = {}
    for a in ideen:
        for b in ideen:
            if a["id"] < b["id"] and aehnlich(a, b) > 0.6:
                out.setdefault(a["id"], []).append(b["id"])
                out.setdefault(b["id"], []).append(a["id"])
    return out
