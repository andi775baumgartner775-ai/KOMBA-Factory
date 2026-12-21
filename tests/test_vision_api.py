"""Vision über den Dienst: Lösungen planen/einsetzen/vorschlagen, Werkzeug-Freigabe nur durch den Menschen, Nachweise,
Auswirkung einer Änderung ('2 mm mehr Platz'), gründlicher Bericht."""
from __future__ import annotations

import json

import warnings

import pytest

with warnings.catch_warnings():
    warnings.simplefilter("ignore")
    from fastapi.testclient import TestClient

from cadwb.service.app import State, create_app
from cadwb.service.project import create_project
from cadwb.service.worker import InProcessEngine

PORT = 18781
BASE = f"http://127.0.0.1:{PORT}"


@pytest.fixture
def svc(tmp_path):
    root = create_project(tmp_path / "Vision", "enclosure")
    st = State(InProcessEngine(), PORT)
    st.open_project(root)
    c = TestClient(create_app(st), base_url=BASE)
    assert c.get(f"/launch?k={st.launch_key}", follow_redirects=False).status_code == 303
    c.headers.update({"X-CAD-UI": "1"})
    agent = TestClient(c.app, base_url=BASE, headers={"X-CAD-Token": st.cli_token})
    yield st, c, agent
    st.project.close()


def ok(r):
    j = r.json()
    assert r.status_code == 200 and j["ok"], j
    return j["data"]


def test_suche_plan_und_einsetzen_durch_den_menschen(svc):
    st, c, agent = svc
    d = ok(agent.get("/api/loesungen", params={"q": "Deckel bei 110 Grad offen halten"}))
    assert d["items"][0]["id"] == "scharnier_offenhalter" and d["kennzahlen"]["loesungen"] >= 6
    plan = ok(agent.post("/api/loesungen/plan", json={"id": "scharnier_offenhalter", "aufgabe": "Deckel bei 110 Grad offen halten",
                                                       "at": [0, 80, 0]}))
    ann = {a["eingabe"]: a for a in plan["annahmen"]}
    assert ann["winkel"]["wert"] == 110 and ann["winkel"]["quelle"] == "Aufgabe" and ann["breite"]["quelle"] == "Standard"
    assert plan["grenzen"]["fehlerbilder"] and plan["versuche"] and plan["requirements"]
    assert all("locked" not in c_["parameter"] for c_ in plan["commands"] if c_["op"] == "add_parameter")   # Agent: keine Sperren
    rev0 = st.project.revision
    # Agent darf nicht direkt einsetzen
    r = agent.post("/api/loesungen/einsetzen", json={"id": "scharnier_offenhalter"})
    assert r.status_code == 403
    res = ok(c.post("/api/loesungen/einsetzen", json={"id": "scharnier_offenhalter", "eingaben": {"winkel": 110}, "at": [0, 80, 0],
                                                      "base_revision": rev0}))
    m = st.project.require_model()
    pre = res["praefix"]
    assert m.part(f"{pre}deckel").quelle.loesung == "scharnier_offenhalter"
    assert {t.id for t in m.tests} >= {f"{pre}weg", f"{pre}anschlag", f"{pre}lager"}
    assert any(q.id.startswith(pre) for q in m.requirements) and m.parameters[f"{pre}winkel"].locked
    proj = ok(agent.get("/api/loesungen/projekt"))
    e = proj["einsaetze"][0]
    assert e["praefix"] == pre and not e["veraendert"] and {t["zustand"] for t in e["teile"]} == {"unverändert"}
    # ein Schritt zurück entfernt den ganzen Einsatz
    ok(c.post("/api/undo"))
    assert st.project.revision == rev0 and ok(agent.get("/api/loesungen/projekt"))["einsaetze"] == []


def test_agent_schlaegt_loesung_vor_mensch_nimmt_an(svc):
    st, c, agent = svc
    d = ok(agent.post("/api/loesungen/vorschlag", json={"id": "platinenhalter", "at": [0, 0, 60]}))
    prop = d["proposal"]
    assert prop["status"] == "valid" and prop["tests"] and all(t["status"] == "pass" for t in prop["test_results"])
    assert not any(x["op"] in ("set_requirement", "set_test") for x in prop["commands"])
    ok(c.post(f"/api/proposals/{prop['id']}/accept", json={"content_hash": prop["content_hash"]}))
    # Prüfungen des Agenten übernimmt der Mensch bewusst (wie in der Oberfläche: "Prüfungen übernehmen")
    ok(c.post("/api/commands", json={"commands": [{"op": "set_test", "test": t} for t in prop["tests"]],
                                     "base_revision": st.project.revision}))
    m = st.project.require_model()
    assert m.part("p1_halter").quelle is not None and any(t.id == "p1_frei" for t in m.tests)


def test_werkzeug_freigabe_nur_durch_den_menschen(svc):
    from tests.test_loesungen import werkzeug
    st, c, agent = svc
    v = ok(agent.post("/api/loesungen/werkzeug", json={"rezept": werkzeug()}))
    assert v["status"] == "vorgeschlagen" and v["autor"] == "agent" and v["selbsttest"]["bestanden"]
    r = agent.post("/api/loesungen/entscheiden", json={"id": "kabelschelle", "version": 1, "hash": v["hash"], "annehmen": True})
    assert r.status_code == 403
    assert "kabelschelle" not in {x["id"] for x in ok(agent.get("/api/loesungen"))["items"]}
    ok(c.post("/api/loesungen/entscheiden", json={"id": "kabelschelle", "version": 1, "hash": v["hash"], "annehmen": True}))
    assert "kabelschelle" in {x["id"] for x in ok(agent.get("/api/loesungen", params={"q": "Kabel befestigen"}))["items"]}
    vs = ok(agent.get("/api/loesungen/vorschlaege"))["vorschlaege"]
    assert vs[0]["status"] == "freigegeben" and vs[0]["entschieden"]


def test_nachweis_nur_durch_den_menschen(svc):
    st, c, agent = svc
    ok(c.post("/api/loesungen/einsetzen", json={"id": "platinenhalter"}))
    body = {"teil": "p1_halter", "nachweis": {"stufe": "gedruckt", "ergebnis": "bestanden", "bedingungen": {"maschine": "A1"}}}
    assert agent.post("/api/loesungen/nachweis", json=body).status_code == 403
    ok(c.post("/api/loesungen/nachweis", json=body))
    det = ok(agent.get("/api/loesungen/detail", params={"id": "platinenhalter"}))
    assert det["nachweis"]["stufe"] == "gedruckt" and det["nachweise"][0]["projekt"] == "Vision"


def test_auswirkung_zwei_mm_mehr_platz(svc):
    st, c, agent = svc
    m = st.project.require_model()
    part = m.parts[0].id
    k = ok(agent.post("/api/auswirkung", json={"teil": part}))["kandidaten"]
    assert k and k[0]["direkt"]
    free = next(x for x in k if not x["abgeleitet"] and not x["gesperrt"])
    rev = st.project.revision
    a = ok(agent.post("/api/auswirkung", json={"parameter": free["id"], "delta": 2}))
    assert a["neu"] == pytest.approx(float(free["wert"]) + 2) and a["commands"] == [{"op": "set_parameter", "id": free["id"], "value": a["neu"]}]
    assert a["teile"] and all(t["change"] != "unchanged" for t in a["teile"])
    assert st.project.revision == rev          # nichts geändert
    r = agent.post("/api/auswirkung", json={"parameter": "gibt_es_nicht", "delta": 2})
    assert r.status_code >= 400


def test_gruendlicher_bericht(svc):
    st, c, agent = svc
    pre = ok(c.post("/api/loesungen/einsetzen", json={"id": "schiebefuehrung", "at": [0, 120, 0]}))["praefix"]
    rep = ok(agent.get("/api/report", params={"gruendlich": "true"}))
    weg = next(ch for ch in rep["checks"] if ch["id"] == f"test.{pre}weg")
    assert weg["status"] == "pass" and weg["weg"]["lueckenlos"] and "lückenlos" in weg["message"]
    normal = ok(agent.get("/api/report"))
    assert "weg" not in next(ch for ch in normal["checks"] if ch["id"] == f"test.{pre}weg")


def test_projektpaket_mit_montage_und_offenen_punkten(svc):
    st, c, agent = svc
    ok(c.post("/api/loesungen/einsetzen", json={"id": "lageraufnahme", "at": [0, 150, 0]}))
    res = ok(agent.post("/api/export", json={"formats": ["stl", "bom", "paket"], "confirm": True}))
    assert res["paket"] == ["MONTAGE.md", "PRUEFBERICHT.md"]
    out = st.project.root / "exports" / st.project.revision
    mo = (out / "MONTAGE.md").read_text(encoding="utf-8")
    pb = (out / "PRUEFBERICHT.md").read_text(encoding="utf-8")
    assert "Lager gerade aufsetzen" in mo and "Rillenkugellager" in mo and "Versuche nach dem Druck" in mo
    assert "## Offene Punkte" in pb and "Versuch nach dem Druck: Lageraufnahme" in pb and "Dauertest offen" in pb
    assert "| Lageraufnahme für Rillenkugellager (l1_) | v1 |" in pb


def test_kennzahlen_praxis_und_software(svc, monkeypatch):
    from cadwb.loesungen import kennzahlen as K
    st, c, agent = svc
    from cadwb.geometry import ops
    pre = ok(c.post("/api/loesungen/einsetzen", json={"id": "platinenhalter"}))["praefix"]
    ops._REPORTS.clear()   # im Gesamtlauf kann derselbe Bericht schon im Zwischenspeicher liegen
    ok(agent.get("/api/report"))
    teil = f"{pre}halter"
    ok(c.post("/api/loesungen/nachweis", json={"teil": teil, "nachweis": {"stufe": "gedruckt", "ergebnis": "fehlgeschlagen",
                                                                           "fehlerbild": "Bolzen gerissen", "material_g": 12.5, "eingriffe": 1}}))
    ok(c.post("/api/loesungen/nachweis", json={"teil": teil, "nachweis": {"stufe": "gedruckt", "ergebnis": "bestanden", "zeit_h": 3,
                                                                           "abweichung_mm": -0.12, "messwerte": [{"versuch": "Halt", "wert": 4}]}}))
    k = ok(agent.get("/api/kennzahlen"))
    pr = k["praxis"]
    assert pr["drucke"] == 2 and pr["erfolgsquote_erstdruck"] == 0 and pr["materialverlust_g"] == 12.5 and pr["eingriffe"] == 1
    assert pr["zeit_bis_funktion_h"] == 3 and pr["abweichung_mm"]["max"] == 0.12 and pr["funktionstests"] == 1
    v = k["software"]["versionen"][-1]
    assert v["berichte"] >= 1 and v["bericht_median_s"] is not None and v["wiederverwendung"] == {"platinenhalter": 1}
    # Regression im Versionsvergleich: früher bestanden, jetzt nicht
    kz = K.Kennzahlen.default()
    kz.log("benchmark", version="0.0.1", ergebnisse={"x": {"bestanden": True, "dauer_s": 1.0}}, dauer_s=1.0)
    kz.log("benchmark", version="0.0.2", ergebnisse={"x": {"bestanden": False, "dauer_s": 1.0}}, dauer_s=1.0)
    vs = {x["version"]: x for x in ok(agent.get("/api/kennzahlen"))["software"]["versionen"]}
    assert vs["0.0.2"]["regressionen"] == ["x"] and vs["0.0.1"]["regressionen"] == []


def test_makerworld_paket_mit_profil_titelbild_und_50_tags(svc):
    import zipfile
    from cadwb.service.makerworld import lies_makerworld_3mf
    st, c, agent = svc
    r = c.post("/api/loesungen/einsetzen", json={"id": "scharnier_offenhalter", "at": [200, 0, 0]}).json()
    assert r["ok"], r["errors"]
    pre = r["data"]["praefix"]
    env = c.post("/api/export", json={"formats": ["makerworld"], "confirm": True}).json()
    assert env["ok"], env["errors"]
    mw = env["data"]["makerworld"]
    root = st.project.root / "exports" / mw["dir"]
    names = {p.name for p in root.iterdir()}
    assert {"geometrie_makerworld.3mf", "MakerWorld.txt", "CHECKLISTE.md", "manifest_makerworld.json", "factory-projekt.zip", "demo.gif", "MONTAGE.md"} <= names, names
    assert mw["zip"] in names and mw["konsistenz"]["ok"]
    data = (root / "geometrie_makerworld.3mf").read_bytes()
    back = lies_makerworld_3mf(data)
    assert back["meta"]["Title"] == mw["titel"] and len(mw["titel"]) <= 50
    assert back["anzahl"] == len(back["objekte"]) and all("layer_height" in o and "wall_loops" in o for o in back["objekte"])
    funk = [o for o in back["objekte"] if o["name"].startswith(("Scharnier", pre)) or o.get("wall_loops") == "3"]
    assert funk, back["objekte"]
    txt = (root / "MakerWorld.txt").read_text(encoding="utf-8")
    assert "TAG-KANDIDATEN (50" in txt and "TAGS AUSWAHL (10, Limit 10" in txt and f"Revision {st.project.revision}" in txt and "BESCHREIBUNG (EN)" in txt and "VOR DEM VERÖFFENTLICHEN" in txt
    tags = txt.split("TAGS (eine Zeile je Tag)\n----\n", 1)[1].split("\n\n", 1)[0].splitlines()
    assert len(tags) == 50 and len(set(tags)) == 50 and "hinge" in tags[:10]
    assert mw["funktion"] is True
    with zipfile.ZipFile(root / "geometrie_makerworld.3mf") as z:
        assert "Metadata/model_settings.config" in z.namelist()
    # Video: nur echte MP4/WebM, nie überschreiben, Agent darf nicht
    bad = c.post("/api/makerworld/video", content=b"kein video" * 4, headers={"Content-Type": "application/octet-stream"}).json()
    assert not bad["ok"]
    mp4 = b"\x00\x00\x00\x18ftypmp42" + b"\x00" * 64
    r1 = ok(c.post("/api/makerworld/video", content=mp4, headers={"Content-Type": "application/octet-stream"}))
    r2 = ok(c.post("/api/makerworld/video", content=mp4, headers={"Content-Type": "application/octet-stream"}))
    assert r1["file"] == "funktion.mp4" and r2["file"] == "funktion-2.mp4" and r1["dir"] == mw["dir"] and r1["paket"]
    man = json.loads((root / "manifest_makerworld.json").read_text(encoding="utf-8"))
    assert "funktion.mp4" in man["dateien"] and man["konsistenz"]["revisionen"]["video"] == man["revision"]
    with zipfile.ZipFile(root / mw["zip"]) as z:
        assert "funktion-2.mp4" in z.namelist() and "MakerWorld.txt" in z.namelist()
    # Druckprofil: echtes Slicer-Ergebnis oder ehrlich offen
    sl = mw["slice"]
    assert sl["status"] in ("geslict", "warnung", "offen")
    if sl["status"] != "offen":
        assert (root / sl["datei"]).exists() and sl["schaetzung"]["zeit_s"] > 0 and sl["gegenprobe"]["ok"]
    else:
        assert "Druckprofil/Slice offen" in txt
    assert agent.post("/api/makerworld/video", content=mp4).status_code == 403
