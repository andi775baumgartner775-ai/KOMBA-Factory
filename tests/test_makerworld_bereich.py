"""MakerWorld-Bereich: Radar, Wettbewerbe, Ideen, Aufträge (Warteschlange, Stopp/Fortsetzen, Blocker), Entwurf,
Meine Modelle (fehlende Werte, zwei Fenster), Rechte. Nur gekennzeichnete Testdaten, keine echten Konten."""
import datetime as dt
import json
import time
import warnings
from pathlib import Path

import pytest

warnings.simplefilter("ignore")
from fastapi.testclient import TestClient  # noqa: E402

from cadwb.service.app import State, create_app  # noqa: E402
from cadwb.service.project import create_project  # noqa: E402
from cadwb.service.worker import InProcessEngine  # noqa: E402

PORT = 18797
BASE = f"http://127.0.0.1:{PORT}"


@pytest.fixture
def svc(tmp_path, monkeypatch):
    monkeypatch.setenv("CADWB_MW_DIR", str(tmp_path / "mw"))
    monkeypatch.setenv("CADWB_NO_BROWSER", "1")
    root = create_project(tmp_path / "Start", "empty")
    st = State(InProcessEngine(), PORT)
    st.open_project(root)
    c = TestClient(create_app(st), base_url=BASE)
    assert c.get(f"/launch?k={st.launch_key}", follow_redirects=False).status_code == 303
    c.headers.update({"X-CAD-UI": "1"})
    agent = TestClient(c.app, base_url=BASE, headers={"X-CAD-Token": st.cli_token})
    yield st, c, agent
    r = getattr(st, "mw_runner", None)
    if r:
        r.stoppen()
        r.warten(120)
    st.project.close()


def ok(r):
    j = r.json()
    assert r.status_code == 200 and j["ok"], j
    return j["data"]


def warte(c, bis, timeout=900):
    t0 = time.time()
    while time.time() - t0 < timeout:
        z = ok(c.get("/api/mw/auftraege"))
        if bis(z):
            return z
        time.sleep(0.5)
    raise AssertionError(z)


def test_radar_trends_luecken_und_wettbewerbe(svc):
    st, c, agent = svc
    ok(c.post("/api/mw/demo"))
    u = ok(agent.get("/api/mw"))
    tr = {t["titel"]: t for t in u["trends"]}
    k = tr["TESTDATEN Klappbox"]["kennzahlen"]["downloads"]
    assert k["pro_tag"] == pytest.approx(60.0, abs=0.5) and tr["TESTDATEN Klappbox"]["testdaten"]
    einzel = tr["TESTDATEN Kabelbox"]["kennzahlen"]["downloads"]
    assert einzel["pro_tag"] is None and "kein Wachstum" in einzel["hinweis"]   # Gesamtzahl ist kein Wachstum
    lu = {l["text"]: l["anzahl"] for l in u["luecken"]}
    assert lu["Deckel fällt beim Entnehmen zu"] == 2 and lu["Box ohne Schrauben öffnen"] == 2
    st_ = {w["name"]: w["stand"]["status"] for w in u["wettbewerbe"]}
    assert st_["TESTDATEN Wettbewerb Ordnung"] == "machbar"
    assert st_["TESTDATEN Wettbewerb abgelaufen"] == "abgelaufen"
    assert st_["TESTDATEN Wettbewerb ohne Regeln"] == "unklar"
    assert [f["name"] for f in u["faellig"]] == ["TESTDATEN Trendseite"]   # Zeitplan 24 h, nie durchgesehen
    ok(c.post(f"/api/mw/quelle/{u['faellig'][0]['id']}/oeffnen"))   # öffnet nur den Browser, ruft nichts ab
    assert ok(c.get("/api/mw"))["faellig"] == []
    # Zeitpunkt ohne Datum, Quelle fehlt, Agent darf keine Beobachtung anlegen
    assert c.post("/api/mw/speichern/beobachtung", json={"quelle": "x", "zeitpunkt": "gestern"}).status_code == 400
    assert c.post("/api/mw/speichern/beobachtung", json={"zeitpunkt": "2026-12-01T10:00+01:00"}).status_code == 400
    assert agent.post("/api/mw/speichern/beobachtung", json={"quelle": "x", "zeitpunkt": "2026-12-01T10:00+01:00"}).status_code == 403
    assert agent.post("/api/mw/demo").status_code == 403


def test_ideen_auftraege_stopp_fortsetzen_blocker_und_entwurf(svc, tmp_path):
    st, c, agent = svc
    ok(c.post("/api/mw/demo"))
    g = ok(c.post("/api/mw/ideen/generieren", json={"n": 10, "testdaten": True}))
    assert g["anzahl"] == 10
    il = ok(c.get("/api/mw/ideen"))["ideen"]
    assert len({i["titel"] for i in il}) == 10 and all(i["testdaten"] for i in il)
    assert all(set(i["bewertung"]) == {"nutzen", "eigenstaendigkeit", "nachfrage", "druckbarkeit"} for i in il)
    assert all(i["bewertung"]["nachfrage"]["begruendung"] for i in il)
    assert any(i["herkunft"] == "Lücke aus Radar" for i in il)
    # Bewertung ändern, Sortierung folgt
    erste = il[-1]
    erste["bewertung"]["nutzen"] = {"wert": 5, "begruendung": "selbst eingeschätzt"}
    erste["bewertung"]["nachfrage"] = {"wert": 5, "begruendung": "selbst eingeschätzt"}
    ok(c.post("/api/mw/speichern/idee", json=erste))
    assert ok(c.get("/api/mw/ideen?sort=nachfrage"))["ideen"][0]["id"] == erste["id"]
    # Agent schlägt eine Idee vor (ohne Mechanismus), darf aber keine Ideen erzeugen oder freigeben
    vor = ok(agent.post("/api/mw/idee", json={"titel": "Stifthalter mit Drehteller", "problem": "Stifte liegen herum",
                                                        "status": "freigegeben"}))
    assert vor["status"] == "idee" and vor["herkunft"] == "Agent-Vorschlag"
    assert agent.post("/api/mw/ideen/generieren", json={}).status_code == 403
    assert agent.post("/api/mw/ideen/freigeben", json={"ids": [vor["id"]]}).status_code == 403

    # 5 auswählen: 4 Mechanismus-Ideen + die Agent-Idee -> genau 5 Aufträge
    mech = [i["id"] for i in il if i.get("loesung")][:4]
    a = ok(c.post("/api/mw/ideen/freigeben", json={"ids": mech + [vor["id"]]}))["auftraege"]
    assert len(a) == 5 and len({x["idee"] for x in a}) == 5
    # erneute Freigabe erzeugt keine Doppelten
    assert ok(c.post("/api/mw/ideen/freigeben", json={"ids": mech[:1]}))["auftraege"] == []
    # Stopp nach dem laufenden Schritt
    ok(c.post("/api/mw/auftraege/stoppen"))
    z = warte(c, lambda z: not z["laeuft"])
    gest = [x for x in z["auftraege"] if x["status"] == "gestoppt"]
    assert gest, z["zaehler"]
    # Fortsetzen: alle laufen durch; die Agent-Idee wartet auf den Agenten
    ok(c.post("/api/mw/auftraege/fortsetzen", json={}))
    z = warte(c, lambda z: not z["laeuft"] and z["zaehler"]["wartend"] == 0 and z["zaehler"]["gestoppt"] == 0)
    by = {x["idee"]: x for x in z["auftraege"]}
    assert by[vor["id"]]["status"] == "wartet_auf_agent"
    proj = Path(by[vor["id"]]["projekt"])
    assert "Auftrag" in (proj / "AUFTRAG.md").read_text(encoding="utf-8")
    fertig = [by[i] for i in mech]
    assert all(x["status"] == "paket_bereit" for x in fertig), [(x["status"], x.get("blocker")) for x in fertig]
    ordner = {Path(x["projekt"]) for x in fertig}
    assert len(ordner) == 4 and all(o.parent == tmp_path / "mw" for o in ordner)   # eigene, neue Projektordner
    for x in fertig:
        assert x["revisionen"] and x["annahmen"]
        man = json.loads((Path(x["revisionen"][-1]["ordner"]) / "manifest_makerworld.json").read_text(encoding="utf-8"))
        assert man["konsistenz"]["ok"] and man["revision"] == x["revisionen"][-1]["revision"]

    # Blocker: Agent meldet ein Problem; andere Aufträge bleiben unberührt
    ok(agent.post(f"/api/mw/auftraege/{by[vor['id']]['id']}/bericht", json={"art": "blocker", "text": "Maß der Stifte fehlt"}))
    z = ok(c.get("/api/mw/auftraege"))
    assert z["zaehler"]["blockiert"] == 1 and z["zaehler"]["paket_bereit"] == 4

    # Entwurf: Felder zum Kopieren, Dateizuordnung, Konsistenz, Creator-Center-Link; kein Upload
    e = ok(agent.get(f"/api/mw/entwurf/{fertig[0]['id']}"))
    felder = {f["feld"]: f["wert"] for f in e["felder"]}
    assert felder["Titel"] and len(felder["Titel"]) <= 50 and "Tag-Kandidaten (50)" in felder
    assert len(felder["Tag-Kandidaten (50)"].split(", ")) == 50
    assert e["konsistenz"]["ok"] and any(d["datei"] == "MakerWorld.txt" for d in e["dateien"])
    assert e["creator_center"].startswith("https://makerworld.com")
    # "gedruckt" / "veröffentlicht" nur vom Menschen mit Beleg
    aid = fertig[0]["id"]
    assert agent.post(f"/api/mw/auftraege/{aid}/bestaetigen", json={"status": "gedruckt_geprueft", "beleg": "x"}).status_code == 403
    assert c.post(f"/api/mw/auftraege/{aid}/bestaetigen", json={"status": "gedruckt_geprueft", "beleg": ""}).status_code == 400
    warte(c, lambda z: not z["laeuft"])
    r = ok(c.post(f"/api/mw/auftraege/{aid}/bestaetigen", json={"status": "gedruckt_geprueft", "beleg": "Druck 21.12., Deckel hält bei 110°"}))
    assert r["status"] == "gedruckt_geprueft"


def test_meine_modelle_fenster_unbekannt_und_empfehlungen(svc):
    st, c, agent = svc
    ok(c.post("/api/mw/demo"))
    d = ok(agent.get("/api/mw/modelle"))
    m = d["modelle"][0]
    f7, f30 = m["auswertung"]["fenster"]["7"], m["auswertung"]["fenster"]["30"]
    assert f7["ansichten"]["wert"] == 400 and f7["ansichten"]["stand"] == "gemessen"
    assert f30["ansichten"]["wert"] == pytest.approx(1150, abs=1) and "interpoliert" in f30["ansichten"]["stand"]
    assert f7["boosts"]["wert"] is None and f7["boosts"]["stand"] == "unbekannt"   # unbekannt ist nicht null
    assert m["auswertung"]["unsicher"] and any("Verzerrender" in h for h in m["auswertung"]["hinweise"])
    arten = {e["art"] for e in m["empfehlungen"]}
    assert "Gefragte Variante ergänzen" in arten and "Konstruktion prüfen (neue Revision)" in arten
    assert d["summe"]["punkte"]["Punkte"] == 120 and d["summe"]["gutschein"]["EUR"] == 5
    # CSV-Import mit fehlenden Werten; unbekanntes Modell wird abgelehnt
    heute = dt.datetime.now().astimezone().isoformat(timespec="minutes")
    csv = f"zeitpunkt;modell;ansichten;downloads;drucke\n{heute};https://example.org/models/123456;1300;;12\n"
    r = ok(c.post("/api/mw/messungen/csv", json={"text": csv}))
    assert r == {"importiert": 1, "unbekannt": 1}
    assert c.post("/api/mw/messungen/csv", json={"text": "zeitpunkt;modell;ansichten\n2026-12-01;unbekannt;1\n"}).status_code == 400
    assert agent.post("/api/mw/messungen/csv", json={"text": csv}).status_code == 403
    # Modell ohne Veröffentlichungsdatum: keine Fenster, klar gesagt
    m2 = ok(c.post("/api/mw/speichern/modell", json={"modell_id": "999", "titel": "TESTDATEN ohne Datum"}))
    d = ok(c.get("/api/mw/modelle"))
    assert next(x for x in d["modelle"] if x["id"] == m2["id"])["auswertung"]["fenster"] == {}


def test_einstellungen_tag_limit(svc):
    st, c, agent = svc
    e = ok(c.get("/api/mw"))["einstellungen"]
    assert e["tag_limit"] == 10 and "unbestätigt" in e["tag_limit_stand"]
    assert ok(c.post("/api/mw/einstellungen", json={"tag_limit": 20}))["tag_limit"] == 20
    assert c.post("/api/mw/einstellungen", json={"tag_limit": 99}).status_code == 400
    assert c.post("/api/mw/einstellungen", json={"geheim": 1}).status_code == 400
    assert agent.post("/api/mw/einstellungen", json={"tag_limit": 5}).status_code == 403
