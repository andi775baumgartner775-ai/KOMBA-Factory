"""Aufträge: freigegebene Ideen werden nacheinander konstruiert und als MakerWorld-Paket bereitgestellt.

- Genau ein Auftrag je freigegebener Idee. Jeder Auftrag bekommt einen eigenen, neuen Projektordner (nie überschrieben).
- Eine Warteschlange, ein Arbeiter-Thread mit eigener Engine. Stopp wirkt nach dem laufenden Schritt; „Fortsetzen“
  macht weiter. Ein beim Beenden der App unterbrochener Auftrag gilt beim nächsten Start als „wartend“.
- Ein blockierter Auftrag nennt seinen Blocker und hält die anderen nicht auf.
- Ideen mit Mechanismus aus der Bibliothek: Lösung einsetzen (Annahmen dokumentiert), prüfen, Paket bauen.
  Ideen ohne Mechanismus: AUFTRAG.md für Claude/Codex; der Agent konstruiert im Auftragsprojekt und meldet „fertig“.
- „gedruckt und geprüft“ und „veröffentlicht“ setzt nur der Mensch, mit Beleg.
"""
from __future__ import annotations

import os
import threading
import traceback
from pathlib import Path
from typing import Any, Callable

from ..core.errors import CadError
from .store import Store, jetzt

STATUS = ("wartend", "in_konstruktion", "wartet_auf_agent", "blockiert", "gestoppt", "paket_bereit", "gedruckt_geprueft", "veroeffentlicht")
STATUS_LABEL = {"wartend": "freigegeben, wartet", "in_konstruktion": "in Konstruktion", "wartet_auf_agent": "wartet auf Agent",
                "blockiert": "blockiert", "gestoppt": "gestoppt", "paket_bereit": "Paket bereit",
                "gedruckt_geprueft": "gedruckt und geprüft", "veroeffentlicht": "veröffentlicht"}
NUR_MENSCH = ("gedruckt_geprueft", "veroeffentlicht")


def basis_ordner(store: Store) -> Path:
    env = os.environ.get("CADWB_MW_DIR")
    if env:
        return Path(env)
    e = store.einstellungen().get("auftrag_ordner")
    if e:
        return Path(e)
    return Path.home() / "Documents" / "KOMBA Factory" / "MakerWorld"


def _name(titel: str) -> str:
    import re
    s = re.sub(r"[^\wäöüÄÖÜß \-]+", "", titel).strip()
    s = re.sub(r"\s+", " ", s)[:48].strip()
    return s or "Auftrag"


def briefing(idee: dict[str, Any], a: dict[str, Any]) -> str:
    z = [f"# Auftrag {a['id']}: {idee['titel']}", "",
         "Konstruiere dieses Produkt in diesem Factory-Projekt vollständig und druckfertig. Nur Vorschläge über die Agentenschnittstelle;",
         "der Mensch nimmt an. Keine Rückfragen ohne Not: Annahmen hier dokumentieren. Nur fragen, wenn ein fehlendes Maß die Funktion unmöglich macht.", "",
         "## Idee", "", f"- Problem: {idee.get('problem', '')}", f"- Zielgruppe: {idee.get('zielgruppe', '')}", f"- Nutzen: {idee.get('nutzen', '')}",
         f"- Abgrenzung: {idee.get('abgrenzung', '')}", f"- Kaufteile: {', '.join(idee.get('kaufteile') or []) or 'keine'}", "",
         "## Pflichten", "",
         "- Gesamte Baugruppe planen: Bezugssystem, Parametrik, Normteile, Montagefolge, Einführschrägen, Toleranzkette.",
         "- Druck: Ausrichtung, Überhänge, Brücken, Wandstärken, Lastrichtung; Drucker/Düse/Material laut Einstellung.",
         "- Mechanik: Hub, Anschläge, Eingriff, Rückstellung; Prüfungen (Hub, kollisionsfrei) anlegen. Bildzahl ist kein Kollisionsbeweis.",
         "- Keine Standard-Testcoupons; keine separaten Probedrucke.",
         "- CAD geprüft ≠ geslict ≠ gedruckt ≠ funktional geprüft. Nichts davon behaupten, was nicht belegt ist.", "",
         "## Fertig melden", "", f"`POST /api/mw/auftraege/{a['id']}/bericht` mit `{{\"art\": \"fertig\"}}` (oder `blocker` mit Grund).",
         "Danach baut Factory das MakerWorld-Paket der aktuellen Revision.", ""]
    if idee.get("loesung"):
        z[6:6] = [f"Ausgangspunkt: geprüfte Lösung `{idee['loesung']}` ist bereits eingesetzt.", ""]
    return "\n".join(z)


class Runner:
    def __init__(self, store: Store, engine_factory: Callable[[], Any], bib_factory: Callable[[], Any]):
        self.store = store
        self.engine_factory = engine_factory
        self.bib_factory = bib_factory
        self._t: threading.Thread | None = None
        self._stop = threading.Event()
        self._lock = threading.Lock()
        self.laeuft_id: str | None = None
        for a in store.liste("auftrag"):   # beim Start unterbrochene Aufträge wieder einreihen
            if a.get("status") == "in_konstruktion":
                self._log(a["id"], "Beim Beenden unterbrochen: wieder eingereiht", status="wartend")

    # -------------------------------------------------------------- Verwaltung
    def anlegen(self, ideen_ids: list[str], wahl: dict[str, Any] | None = None) -> list[dict[str, Any]]:
        if not ideen_ids:
            raise CadError("SCHEMA_INVALID", "Keine Idee ausgewählt")
        vorhanden = {a.get("idee") for a in self.store.liste("auftrag")}
        out = []
        for iid in dict.fromkeys(ideen_ids):
            idee = self.store.hole("idee", iid)
            if iid in vorhanden:
                continue   # genau ein Auftrag je Idee
            a = self.store.speichern("auftrag", {"idee": iid, "titel": idee["titel"], "status": "wartend", "schritte": [],
                                                 "revisionen": [], "fortschritt": 0, "blocker": None, "wahl": wahl or {},
                                                 "testdaten": bool(idee.get("testdaten")), "projekt": None})
            self.store.aendern("idee", iid, status="freigegeben")
            self._log(a["id"], "Zur Konstruktion freigegeben")
            out.append(self.store.hole("auftrag", a["id"]))
        self.start()
        return out

    def _log(self, aid: str, text: str, **kw: Any) -> dict[str, Any]:
        with self._lock:
            a = self.store.hole("auftrag", aid)
            a["schritte"] = (a.get("schritte") or []) + [{"zeit": jetzt(), "text": text[:600]}]
            a.update(kw)
            return self.store.speichern("auftrag", a, aid)

    def stoppen(self) -> dict[str, Any]:
        self._stop.set()
        for a in self.store.liste("auftrag"):
            if a["status"] == "wartend":
                self._log(a["id"], "Gestoppt", status="gestoppt")
        return self.zustand()

    def fortsetzen(self, aid: str | None = None) -> dict[str, Any]:
        for a in self.store.liste("auftrag"):
            if (aid is None or a["id"] == aid) and a["status"] in ("gestoppt", "blockiert"):
                self._log(a["id"], "Fortgesetzt", status="wartend", blocker=None)
        self._stop.clear()
        self.start()
        return self.zustand()

    def mensch_status(self, aid: str, status: str, beleg: str) -> dict[str, Any]:
        if status not in NUR_MENSCH:
            raise CadError("SCHEMA_INVALID", f"Nur {', '.join(NUR_MENSCH)}")
        if len(beleg.strip()) < 3:
            raise CadError("SCHEMA_INVALID", "Beleg fehlt", hint="Druckbefund, Foto-Pfad oder Modell-URL")
        a = self.store.hole("auftrag", aid)
        if status == "veroeffentlicht" and a["status"] not in ("paket_bereit", "gedruckt_geprueft"):
            raise CadError("CONFLICT", "Erst ein Paket bauen")
        return self._log(aid, f"Vom Menschen bestätigt: {STATUS_LABEL[status]} – {beleg.strip()[:300]}", status=status,
                         **{"beleg_" + status: beleg.strip()[:600]})

    def agent_bericht(self, aid: str, art: str, text: str = "", fortschritt: int | None = None) -> dict[str, Any]:
        a = self.store.hole("auftrag", aid)
        if a["status"] in NUR_MENSCH:
            raise CadError("CONFLICT", "Auftrag ist abgeschlossen")
        if art == "fortschritt":
            return self._log(aid, f"Agent: {text}", fortschritt=max(0, min(95, int(fortschritt or a.get("fortschritt", 0)))))
        if art == "blocker":
            if not text.strip():
                raise CadError("SCHEMA_INVALID", "Blocker braucht einen Grund")
            return self._log(aid, f"Agent meldet Blocker: {text}", status="blockiert", blocker=text[:600])
        if art == "fertig":
            r = self._log(aid, f"Agent meldet fertig: {text}" if text else "Agent meldet fertig", status="wartend", agent_fertig=True)
            self.start()
            return r
        raise CadError("SCHEMA_INVALID", "art: fortschritt, blocker oder fertig")

    def zustand(self) -> dict[str, Any]:
        al = self.store.liste("auftrag")
        return {"laeuft": bool(self._t and self._t.is_alive()), "aktuell": self.laeuft_id, "gestoppt": self._stop.is_set(),
                "auftraege": al, "zaehler": {s: sum(1 for a in al if a["status"] == s) for s in STATUS}, "labels": STATUS_LABEL}

    # -------------------------------------------------------------- Arbeiter
    def start(self) -> None:
        with self._lock:
            if self._t and self._t.is_alive():
                return
            self._stop.clear()
            self._t = threading.Thread(target=self._schleife, name="mw-auftraege", daemon=True)
            self._t.start()

    def warten(self, timeout: float = 600) -> None:
        t = self._t
        if t:
            t.join(timeout)

    def _schleife(self) -> None:
        engine = None
        try:
            while not self._stop.is_set():
                nxt = next((a for a in self.store.liste("auftrag") if a["status"] == "wartend"), None)
                if nxt is None:
                    break
                if engine is None:
                    engine = self.engine_factory()
                self.laeuft_id = nxt["id"]
                try:
                    self._bearbeiten(nxt, engine)
                except CadError as e:
                    self._log(nxt["id"], f"Blockiert: {e.message}" + (f" ({e.hint})" if e.hint else ""), status="blockiert", blocker=e.message)
                except Exception as e:  # noqa: BLE001 – ein Fehler blockiert nur diesen Auftrag
                    self._log(nxt["id"], f"Blockiert (unerwartet): {type(e).__name__}: {e}", status="blockiert",
                              blocker=f"{type(e).__name__}: {e}", trace=traceback.format_exc()[-2000:])
                finally:
                    self.laeuft_id = None
        finally:
            if engine is not None:
                try:
                    engine.stop()
                except Exception:  # noqa: BLE001
                    pass

    def _bearbeiten(self, a: dict[str, Any], engine: Any) -> None:
        from ..core.model import dump_model
        from ..service.paths import unique_dir
        from ..service.project import Project, create_project
        aid = a["id"]
        idee = self.store.hole("idee", a["idee"])
        self._log(aid, "Konstruktion gestartet", status="in_konstruktion", fortschritt=5)
        if a.get("projekt") and Path(a["projekt"]).is_dir():
            root = Path(a["projekt"])
        else:
            base = basis_ordner(self.store)
            base.mkdir(parents=True, exist_ok=True)
            root = create_project(unique_dir(base / _name(idee["titel"])), "empty")
            self._log(aid, f"Neues Projekt: {root}", projekt=str(root), fortschritt=10)
        p = Project(root, engine)
        try:
            if p.model is None:
                raise CadError("NO_PROJECT", "Projekt lässt sich nicht laden")
            braucht_einsatz = idee.get("loesung") and not any(x.quelle for x in p.model.parts)
            if braucht_einsatz:
                self._einsetzen(aid, p, idee)
            elif not idee.get("loesung") and not self.store.hole("auftrag", aid).get("agent_fertig"):
                (root / "AUFTRAG.md").write_text(briefing(idee, self.store.hole("auftrag", aid)), encoding="utf-8")
                self._log(aid, "Kein Mechanismus aus der Bibliothek: Briefing AUFTRAG.md für Claude/Codex liegt im Projekt",
                          status="wartet_auf_agent", fortschritt=20)
                return
            if self._stop.is_set():
                self._log(aid, "Nach dem Einsetzen gestoppt", status="gestoppt")
                return
            if not (root / "AUFTRAG.md").exists():
                (root / "AUFTRAG.md").write_text(briefing(idee, self.store.hole("auftrag", aid)), encoding="utf-8")
            self._log(aid, "Prüfen und Paket bauen", fortschritt=60)
            rep = engine.call("report", model_data=dump_model(p.require_model()))
            if rep["blocking"]:
                raise CadError("CHECK_FAILED", "Ungültige Geometrie oder verletzte harte Anforderungen: " + ", ".join(rep["blocking"]))
            wahl = dict(self.store.hole("auftrag", aid).get("wahl") or {})
            wahl["titel"] = {"de": idee["titel"], **({"en": idee["titel_en"]} if idee.get("titel_en") else {})}
            res = p.export(None, ["makerworld"], False, True, makerworld=wahl)
            mw = res["makerworld"]
            revs = (self.store.hole("auftrag", aid).get("revisionen") or [])
            revs.append({"revision": mw["revision"], "ordner": str(root / "exports" / mw["dir"]), "zeit": jetzt(), "stand": mw["stand"],
                         "slice": (mw.get("slice") or {}).get("status"), "zip": mw["zip"]})
            self._log(aid, f"Paket bereit: Revision {mw['revision']} ({mw['stand']})", status="paket_bereit", fortschritt=100,
                      revisionen=revs, paket=mw)
            self.store.aendern("idee", idee["id"], status="freigegeben")
        finally:
            p.close()

    def _einsetzen(self, aid: str, p: Any, idee: dict[str, Any]) -> None:
        from ..loesungen.bibliothek import erfahrungswerte, vorbelegung
        from ..loesungen.rezept import aufloesen
        bib = self.bib_factory()
        r, st = bib.hole(idee["loesung"], None, auch_vorschlag=False)
        ein = dict(idee.get("eingaben") or {})
        quelle = {k: "Idee" for k in ein}
        for k, v in vorbelegung(r, f"{idee['titel']} {idee.get('problem', '')}").items():
            if k not in ein:
                ein[k], quelle[k] = v, "Aufgabe"
        for k, e in erfahrungswerte(r, {}).items():
            if k not in ein:
                ein[k], quelle[k] = e["wert"], "Erfahrung"
        m = p.require_model()
        pl = aufloesen(r, ein, m, None, (0.0, 0.0, 0.0), sperren=True)
        cmds = pl["commands"] + pl["requirements"] + [{"op": "set_test", "test": t} for t in pl["tests"]]
        p.apply(cmds, p.revision, f"Auftrag {aid}: Lösung {r.name} eingesetzt", "user")
        ann = [f"{e.label} = {pl['eingaben'][k]} {e.einheit} ({quelle.get(k, 'Standard')})" for k, e in r.eingaben.items()]
        self._log(aid, f"Lösung „{r.name}“ eingesetzt. Annahmen: " + "; ".join(ann), fortschritt=40, annahmen=ann)
