"""HTTP-Schnittstelle des MakerWorld-Bereichs (/api/mw/...).

Rechte: Lesen dürfen Oberfläche und Agenten. Agenten dürfen zusätzlich Ideen vorschlagen (Status „idee“) und zu
Aufträgen Fortschritt, Blocker oder „fertig“ melden. Alles andere (Quellen, Beobachtungen, Wettbewerbe, Freigabe,
Stopp, Modelle, Messungen, Erträge, Bestätigungen „gedruckt“/„veröffentlicht“) nur die Oberfläche.
"""
from __future__ import annotations

import datetime as _dt
import os
import re
from pathlib import Path
from typing import Any, Callable

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse

from ..core.errors import CadError
from . import ideen as I
from . import modelle as M
from . import radar as R
from .auftraege import Runner
from .store import Store

CREATOR_CENTER = "https://makerworld.com/"
ARTEN_UI = {"quelle", "beobachtung", "wettbewerb", "modell", "messung", "ertrag"}


def _quelle(q: dict[str, Any]) -> dict[str, Any]:
    if not str(q.get("name", "")).strip():
        raise CadError("SCHEMA_INVALID", "Name der Quelle fehlt")
    url = str(q.get("url", ""))
    if url and not re.match(r"^https?://", url):
        raise CadError("SCHEMA_INVALID", "URL muss mit http(s):// beginnen")
    h = q.get("intervall_h")
    if h not in (None, "", 0) and not (1 <= float(h) <= 24 * 30):
        raise CadError("OUT_OF_RANGE", "Zeitplan 1 h bis 30 Tage")
    return {"name": str(q["name"])[:120], "url": url[:400], "intervall_h": float(h) if h else None, "zuletzt": q.get("zuletzt") or "",
            "art": str(q.get("art", "Seite"))[:40], "notiz": str(q.get("notiz", ""))[:1000], "testdaten": bool(q.get("testdaten"))}


PRUEFER: dict[str, Callable[[dict[str, Any]], dict[str, Any]]] = {
    "quelle": _quelle, "beobachtung": R.beobachtung_pruefen, "wettbewerb": R.wettbewerb_pruefen, "idee": I.pruefen,
    "modell": M.modell_pruefen, "messung": M.messung_pruefen, "ertrag": M.ertrag_pruefen}


def demo_daten(store: Store) -> dict[str, Any]:
    """Gekennzeichnete Testdaten (keine echten Konten, Modelle oder Wettbewerbe)."""
    now = _dt.datetime.now().astimezone()
    iso = lambda d: (now + d).isoformat(timespec="minutes")  # noqa: E731
    T = {"testdaten": True}
    q = store.speichern("quelle", _quelle({"name": "TESTDATEN Trendseite", "url": "https://example.org/trends", "intervall_h": 24, **T}))
    for tage, werte, lu in ((-6, {"downloads": 120, "drucke": 40}, ["Deckel fällt beim Entnehmen zu", "Box ohne Schrauben öffnen"]),
                            (-1, {"downloads": 420, "drucke": 150}, ["Deckel fällt beim Entnehmen zu", "Spule läuft schwer"])):
        store.speichern("beobachtung", R.beobachtung_pruefen({"quelle": "TESTDATEN Trendseite", "url": "https://example.org/m/1",
                                                              "titel": "TESTDATEN Klappbox", "zeitpunkt": iso(_dt.timedelta(days=tage)),
                                                              "erfassung": "testdaten", "werte": werte, "luecken": lu}))
    store.speichern("beobachtung", R.beobachtung_pruefen({"quelle": "TESTDATEN Trendseite", "url": "https://example.org/m/2", "titel": "TESTDATEN Kabelbox",
                                                          "zeitpunkt": iso(_dt.timedelta(days=-2)), "erfassung": "testdaten",
                                                          "werte": {"downloads": 900}, "luecken": ["Box ohne Schrauben öffnen"]}))
    for name, frist, geprueft in (("TESTDATEN Wettbewerb Ordnung", _dt.timedelta(days=20), True), ("TESTDATEN Wettbewerb abgelaufen", _dt.timedelta(days=-3), True),
                                  ("TESTDATEN Wettbewerb ohne Regeln", _dt.timedelta(days=9), False)):
        store.speichern("wettbewerb", {**R.wettbewerb_pruefen({"name": name, "thema": "Aufbewahrung, Haushalt", "url": "https://example.org/contest",
                                                              "frist": iso(frist), "regeln_geprueft": iso(_dt.timedelta(hours=-2)) if geprueft else "",
                                                              "erfassung": "testdaten"})})
    m = store.speichern("modell", M.modell_pruefen({"url": "https://example.org/models/123456", "titel": "TESTDATEN Scharnier",
                                                    "veroeffentlicht": iso(_dt.timedelta(days=-35)), "testdaten": True,
                                                    "ereignisse": [{"zeitpunkt": iso(_dt.timedelta(days=-30)), "text": "TESTDATEN Wettbewerbsteilnahme", "verzerrt": True}],
                                                    "rueckmeldungen": ["bitte breiter", "breiter wäre toll", "klemmt etwas", "klemmt beim Schließen"]}))
    for tage, w in ((-34, {"ansichten": 50, "downloads": 5, "drucke": None}), (-28, {"ansichten": 400, "downloads": 41, "drucke": 3}),
                    (-10, {"ansichten": 900, "downloads": 70, "drucke": None}), (-4, {"ansichten": 1200, "downloads": 95, "drucke": 9})):
        store.speichern("messung", M.messung_pruefen({"modell": m["id"], "zeitpunkt": iso(_dt.timedelta(days=tage)), "werte": w, "quelle": "testdaten"}))
    store.speichern("ertrag", M.ertrag_pruefen({"art": "punkte", "zeitpunkt": iso(_dt.timedelta(days=-3)), "betrag": 120, "modell": m["id"], "notiz": "TESTDATEN"}))
    store.speichern("ertrag", M.ertrag_pruefen({"art": "gutschein", "zeitpunkt": iso(_dt.timedelta(days=-2)), "betrag": 5, "einheit": "EUR", "notiz": "TESTDATEN"}))
    return {"quelle": q["id"], "modell": m["id"], "hinweis": "Testdaten angelegt; alles ist als TESTDATEN gekennzeichnet"}


def register(app: FastAPI, state: Any, handle: Callable[..., JSONResponse], safe_body: Callable[..., Any]) -> None:
    def store() -> Store:
        return Store.default()

    def runner() -> Runner:
        r = getattr(state, "mw_runner", None)
        if r is None or r.store.path != store().path:
            from ..loesungen.bibliothek import Bibliothek
            r = Runner(store(), lambda: type(state.engine)(), Bibliothek.default)
            state.mw_runner = r
        return r

    def is_ui(request: Request) -> bool:
        return getattr(request.state, "role", None) == "ui"

    def uebersicht() -> dict[str, Any]:
        s = store()
        einst = s.einstellungen()
        beob = s.liste("beobachtung")
        wb = [{**w, "stand": R.wettbewerb_stand(w, einst)} for w in s.liste("wettbewerb")]
        quellen = s.liste("quelle")
        return {"einstellungen": einst, "quellen": quellen, "faellig": R.faellige_quellen(quellen), "beobachtungen": beob[-200:],
                "trends": R.trends(beob), "luecken": R.luecken(beob), "wettbewerbe": wb, "auftraege": runner().zustand()["zaehler"],
                "creator_center": CREATOR_CENTER,
                "hinweis": "Keine Plattformschnittstelle: Daten kommen aus deiner Eingabe, CSV, Links mit übernommenem Text oder Screenshot-Beleg."}

    @app.get("/api/mw")
    async def get_mw(request: Request) -> JSONResponse:
        return handle(request, uebersicht)

    @app.post("/api/mw/einstellungen")
    async def post_einst(request: Request) -> JSONResponse:
        b = await safe_body(request)
        if isinstance(b, JSONResponse):
            return b
        return handle(request, lambda: store().einstellen(b), ui_only=True)

    @app.get("/api/mw/liste/{art}")
    async def get_liste(request: Request, art: str) -> JSONResponse:
        return handle(request, lambda: store().liste(art))

    @app.post("/api/mw/idee")
    async def post_idee(request: Request) -> JSONResponse:
        """Idee vorschlagen (Agent) oder anlegen (Oberfläche); gleiche Regeln wie /api/mw/speichern/idee."""
        return await post_speichern(request, "idee")

    @app.post("/api/mw/speichern/{art}")
    async def post_speichern(request: Request, art: str) -> JSONResponse:
        b = await safe_body(request, limit=2 * 1024 * 1024)
        if isinstance(b, JSONResponse):
            return b

        def fn() -> Any:
            if art not in PRUEFER:
                raise CadError("SCHEMA_INVALID", f"Unbekannte Art '{art}'")
            did = b.get("id")
            data = PRUEFER[art](b)
            if art == "idee" and not is_ui(request):
                if did:
                    raise CadError("FORBIDDEN_FOR_AGENT", "Agenten schlagen nur neue Ideen vor")
                data.update({"status": "idee", "herkunft": "Agent-Vorschlag"})
            elif art == "idee" and did:
                alt = store().hole("idee", did)
                if alt.get("status") == "freigegeben" and data.get("status") != "freigegeben":
                    raise CadError("CONFLICT", "Freigegebene Idee hat einen Auftrag")
            if art == "beobachtung" or art == "messung":   # Quelle als durchgesehen markieren
                for q in store().liste("quelle"):
                    if q["name"] == data.get("quelle"):
                        store().aendern("quelle", q["id"], zuletzt=data["zeitpunkt"])
            return store().speichern(art, data, did)
        if art in ARTEN_UI:
            return handle(request, fn, ui_only=True)
        return handle(request, fn)

    @app.post("/api/mw/loeschen/{art}/{did}")
    async def post_loeschen(request: Request, art: str, did: str) -> JSONResponse:
        def fn() -> Any:
            if art == "idee" and store().hole("idee", did).get("status") == "freigegeben":
                raise CadError("CONFLICT", "Freigegebene Idee hat einen Auftrag und bleibt erhalten")
            if art == "auftrag":
                raise CadError("CONFLICT", "Aufträge bleiben als Verlauf erhalten")
            store().loeschen(art, did)
            return {"geloescht": did}
        return handle(request, fn, ui_only=True)

    @app.post("/api/mw/quelle/{qid}/oeffnen")
    async def post_quelle_oeffnen(request: Request, qid: str) -> JSONResponse:
        def fn() -> Any:
            import webbrowser
            q = store().hole("quelle", qid)
            if not q.get("url"):
                raise CadError("NOT_FOUND", "Quelle ohne URL")
            if os.environ.get("CADWB_NO_BROWSER") != "1":
                webbrowser.open(q["url"])
            return store().aendern("quelle", qid, zuletzt=_dt.datetime.now().astimezone().isoformat(timespec="minutes"))
        return handle(request, fn, ui_only=True)

    @app.post("/api/mw/demo")
    async def post_demo(request: Request) -> JSONResponse:
        return handle(request, lambda: demo_daten(store()), ui_only=True)

    # ---------------------------------------------------------------- Ideen
    @app.get("/api/mw/ideen")
    async def get_ideen(request: Request) -> JSONResponse:
        nach = request.query_params.get("sort", "summe")

        def fn() -> Any:
            s = store()
            wb = {w["id"]: w for w in s.liste("wettbewerb")}
            il = [i for i in s.liste("idee")]
            al = {a["idee"]: a for a in s.liste("auftrag")}
            aeh = I.hinweise_aehnlich(il)
            out = [{**i, "summe": I.summe(i), "frist_tage": I.frist_tage(i, wb), "aehnlich": aeh.get(i["id"], []),
                    "auftrag": (al.get(i["id"]) or {}).get("id"), "auftrag_status": (al.get(i["id"]) or {}).get("status")}
                   for i in I.sortieren(il, nach, wb)]
            return {"ideen": out, "kriterien": list(I.KRITERIEN)}
        return handle(request, fn)

    @app.post("/api/mw/ideen/generieren")
    async def post_generieren(request: Request) -> JSONResponse:
        b = await safe_body(request)
        if isinstance(b, JSONResponse):
            return b

        def fn() -> Any:
            from ..loesungen.bibliothek import Bibliothek
            n = int(b.get("n") or 10)
            if not 1 <= n <= 30:
                raise CadError("OUT_OF_RANGE", "1–30 Ideen")
            neu = I.generieren(store(), Bibliothek.default(), n, bool(b.get("testdaten")))
            gespeichert = [store().speichern("idee", I.pruefen(x)) for x in neu]
            return {"ideen": gespeichert, "anzahl": len(gespeichert),
                    "hinweis": "Begründete Vorschläge ohne KI; Bewertung ist änderbar." + (" Weniger als gewünscht: es gibt nicht genug unterschiedliche Kandidaten." if len(neu) < n else "")}
        return handle(request, fn, ui_only=True)

    @app.post("/api/mw/ideen/freigeben")
    async def post_freigeben(request: Request) -> JSONResponse:
        b = await safe_body(request)
        if isinstance(b, JSONResponse):
            return b
        return handle(request, lambda: {"auftraege": runner().anlegen([str(x) for x in (b.get("ids") or [])][:50], b.get("wahl") or None)}, ui_only=True)

    # ---------------------------------------------------------------- Aufträge
    @app.get("/api/mw/auftraege")
    async def get_auftraege(request: Request) -> JSONResponse:
        return handle(request, lambda: runner().zustand())

    @app.post("/api/mw/auftraege/stoppen")
    async def post_stoppen(request: Request) -> JSONResponse:
        return handle(request, lambda: runner().stoppen(), ui_only=True)

    @app.post("/api/mw/auftraege/fortsetzen")
    async def post_fortsetzen(request: Request) -> JSONResponse:
        b = await safe_body(request)
        if isinstance(b, JSONResponse):
            return b
        return handle(request, lambda: runner().fortsetzen(b.get("id")), ui_only=True)

    @app.post("/api/mw/auftraege/{aid}/bericht")
    async def post_bericht(request: Request, aid: str) -> JSONResponse:
        b = await safe_body(request)
        if isinstance(b, JSONResponse):
            return b
        return handle(request, lambda: runner().agent_bericht(aid, str(b.get("art", "")), str(b.get("text", ""))[:600], b.get("fortschritt")))

    @app.post("/api/mw/auftraege/{aid}/bestaetigen")
    async def post_bestaetigen(request: Request, aid: str) -> JSONResponse:
        b = await safe_body(request)
        if isinstance(b, JSONResponse):
            return b
        return handle(request, lambda: runner().mensch_status(aid, str(b.get("status", "")), str(b.get("beleg", ""))), ui_only=True)

    @app.post("/api/mw/auftraege/{aid}/oeffnen")
    async def post_auftrag_oeffnen(request: Request, aid: str) -> JSONResponse:
        def fn() -> Any:
            a = store().hole("auftrag", aid)
            if not a.get("projekt") or not Path(a["projekt"]).is_dir():
                raise CadError("NOT_FOUND", "Auftrag hat noch kein Projekt")
            if runner().laeuft_id == aid:
                raise CadError("CONFLICT", "Auftrag wird gerade bearbeitet")
            state.open_project(Path(a["projekt"]))
            return {"projekt": a["projekt"]}
        return handle(request, fn, ui_only=True)

    @app.get("/api/mw/entwurf/{aid}")
    async def get_entwurf(request: Request, aid: str) -> JSONResponse:
        def fn() -> Any:
            import json
            a = store().hole("auftrag", aid)
            revs = a.get("revisionen") or []
            if not revs:
                raise CadError("NOT_FOUND", "Noch kein Paket")
            ordner = Path(revs[-1]["ordner"])
            man = json.loads((ordner / "manifest_makerworld.json").read_text(encoding="utf-8"))
            txt = (ordner / "MakerWorld.txt").read_text(encoding="utf-8")
            pk = a.get("paket") or {}
            idee = store().hole("idee", a["idee"])
            wb = None
            if idee.get("wettbewerb"):
                try:
                    w = store().hole("wettbewerb", idee["wettbewerb"])
                    wb = {"name": w["name"], "stand": R.wettbewerb_stand(w, store().einstellungen())}
                except CadError:
                    wb = {"name": idee["wettbewerb"], "stand": {"status": "unklar", "gruende": ["Wettbewerb gelöscht"]}}
            felder = [
                {"feld": "Titel", "wert": pk.get("titel", "")}, {"feld": "Titel (DE)", "wert": pk.get("titel_de", "")},
                {"feld": "Beschreibung", "wert": pk.get("beschreibung_en", "")}, {"feld": "Beschreibung (DE)", "wert": pk.get("beschreibung_de", "")},
                {"feld": f"Tags (Auswahl, Limit {pk.get('tag_limit', 10)})", "wert": ", ".join(pk.get("tags_auswahl") or [])},
                {"feld": "Tag-Kandidaten (50)", "wert": ", ".join(pk.get("tags") or [])},
                {"feld": "Kategorie (Vorschlag prüfen)", "wert": pk.get("kategorie", "")},
                {"feld": "Lizenz (selbst wählen)", "wert": pk.get("lizenz_vorschlag", "")}]
            dateien = [{"datei": f, "zweck": _zweck(f), "bytes": v["bytes"]} for f, v in man["dateien"].items()]
            return {"auftrag": aid, "ordner": str(ordner), "revision": man["revision"], "konsistenz": man["konsistenz"], "felder": felder,
                    "dateien": dateien, "text": txt, "wettbewerb": wb, "creator_center": CREATOR_CENTER, "stand": pk.get("stand"),
                    "schritte": ["Creator Center öffnen und anmelden (selbst)", "Modelldateien und Druckprofil-3MF hochladen",
                                 "Titel, Beschreibung, Tags aus den Feldern kopieren", "Eigene Fotos vom echten Druck hinzufügen",
                                 "Lizenz und Kategorie selbst wählen", "Wettbewerb: Teilnahmebedingungen erneut prüfen",
                                 "Als Entwurf speichern oder selbst veröffentlichen", "Modell-URL hier unter Meine Modelle verknüpfen"]}
        return handle(request, fn)

    @app.post("/api/mw/auftraege/{aid}/ordner")
    async def post_ordner(request: Request, aid: str) -> JSONResponse:
        def fn() -> Any:
            a = store().hole("auftrag", aid)
            revs = a.get("revisionen") or []
            p = Path(revs[-1]["ordner"]) if revs else Path(a.get("projekt") or "")
            if not p.is_dir():
                raise CadError("NOT_FOUND", "Ordner fehlt")
            if os.environ.get("CADWB_NO_BROWSER") != "1" and hasattr(os, "startfile"):
                os.startfile(str(p))  # type: ignore[attr-defined]
            return {"ordner": str(p)}
        return handle(request, fn, ui_only=True)

    # ---------------------------------------------------------------- Meine Modelle
    @app.get("/api/mw/modelle")
    async def get_modelle(request: Request) -> JSONResponse:
        def fn() -> Any:
            s = store()
            mess = s.liste("messung")
            out = []
            for m in s.liste("modell"):
                ms = [x for x in mess if x["modell"] == m["id"]]
                aus = M.auswerten(m, ms)
                out.append({**m, "messungen": ms, "auswertung": aus, "empfehlungen": M.empfehlungen(m, aus)})
            er = s.liste("ertrag")
            return {"modelle": out, "ertraege": er, "summe": M.ertraege_summe(er), "arten": list(M.ERTRAG_ARTEN),
                    "hinweis": "Erträge getrennt nach Art; keine Prognose. Fehlende Werte sind unbekannt, nicht null."}
        return handle(request, fn)

    @app.post("/api/mw/messungen/csv")
    async def post_csv(request: Request) -> JSONResponse:
        b = await safe_body(request, limit=6 * 1024 * 1024)
        if isinstance(b, JSONResponse):
            return b

        def fn() -> Any:
            rows = M.csv_lesen(str(b.get("text", "")), store().liste("modell"))
            for r in rows:
                store().speichern("messung", r)
            return {"importiert": len(rows), "unbekannt": sum(1 for r in rows for v in r["werte"].values() if v is None)}
        return handle(request, fn, ui_only=True)


def _zweck(f: str) -> str:
    if f.endswith("_makerworld.zip"):
        return "alles in einem ZIP"
    if f.endswith(".3mf") and f.startswith("geometrie"):
        return "Geometrie mit Teil-Einstellungen (ohne Slice)"
    if f.endswith(".3mf") and f != "teile.3mf":
        return "Druckprofil: geslicte Bambu-Studio-Projektdatei"
    return {"MakerWorld.txt": "Titel, Beschreibung, Tags", "CHECKLISTE.md": "erster Druck, Funktion, Fotos, Upload-Zuordnung",
            "MONTAGE.md": "Montageanleitung", "PRUEFBERICHT.md": "Prüfbericht", "demo.gif": "CAD-Demo (Bild/GIF)",
            "titelbild_cad.png": "CAD-Vorschau (eigene Fotos bevorzugen)", "factory-projekt.zip": "editierbares Factory-Projekt",
            "manifest.json": "Exportmanifest", "teile.3mf": "Teile (3MF)"}.get(f, "Modelldatei" if f.endswith((".stl", ".step")) else
                                                                              ("Funktionsvideo (CAD-Demo)" if f.startswith("funktion") else ""))
