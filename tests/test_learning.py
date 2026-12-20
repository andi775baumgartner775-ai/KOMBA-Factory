"""Etappe F: Kalibrierkörper, Messreihen, Korrekturvorschläge (nie automatisch), getrennte Profile, Notizen mit Foto/Stelle."""
from __future__ import annotations

import base64
import json
import warnings

import pytest

from cadwb.core.errors import CadError
from cadwb.learning.store import Lernen, analyze


@pytest.fixture()
def lern(tmp_path):
    return Lernen(tmp_path / "lernen.sqlite")


CTX = {"maschine": "Bambu A1", "duese": "0.4", "profil": "0.20mm Standard", "material": "PLA Basic"}


def reihe(art="mass", ms=(), **kw):
    return {"name": "Test", "art": art, **CTX, **kw, "messungen": list(ms)}


# ---------------------------------------------------------------- F-01 Kalibrierkörper

def test_calibration_bodies_have_measured_targets(tmp_path):
    from cadwb.geometry.calibration import CAL_FILES, export_calibration
    m = export_calibration(tmp_path / "kal", "r0")
    assert [b["file"] for b in m["bodies"]] == CAL_FILES
    by = {b["file"]: b for b in m["bodies"]}
    assert by["kal_achsen.stl"]["size"] == [40, 40, 20] and by["kal_achsen.stl"]["volume"] == pytest.approx(8000)
    arts = {p["art"] for b in m["bodies"] for p in b["punkte"]}
    assert arts == {"mass", "presssitz", "ueberhang", "bruecke"}
    soll = {p["id"]: p["soll"] for b in m["bodies"] for p in b["punkte"]}
    assert soll["bohrung_8"] == 8 and soll["press_015"] == 0.15 and soll["ueberhang_60"] == 60 and soll["bruecke_50"] == 50
    for f in CAL_FILES:
        assert (tmp_path / "kal" / f).stat().st_size > 84
    assert json.loads((tmp_path / "kal" / "manifest.json").read_text(encoding="utf-8"))["kind"] == "kalibrierung"


# ---------------------------------------------------------------- F-03 Messreihen

def test_series_validation_and_context(lern):
    r = lern.save(reihe(ms=[{"soll": 20, "ist": 19.9, "richtung": "X", "anzahl": 2}], charge="L-0425"))
    assert r["id"].startswith("mr-") and r["datum"] and r["charge"] == "L-0425"
    with pytest.raises(CadError):
        lern.save(reihe(ms=[{"soll": 20, "richtung": "X"}]))  # Ist fehlt
    with pytest.raises(CadError):
        lern.save(reihe(ms=[{"soll": 20, "ist": 20}]))  # Richtung fehlt
    with pytest.raises(CadError):
        lern.save(reihe("passung", ms=[{"soll": 0.2, "ergebnis": "super"}]))
    with pytest.raises(CadError):
        lern.save({**reihe(), "maschine": ""})
    lern.save(reihe(ms=[{"soll": 20, "ist": 19.8, "richtung": "X"}]), r["id"])
    assert len(lern.list()) == 1 and lern.list()[0]["messungen"][0]["ist"] == 19.8
    lern.delete(r["id"])
    assert lern.list() == []


# ---------------------------------------------------------------- F-05 Korrekturvorschlag mit Datenbasis

def test_correction_proposal_with_basis_and_uncertainty(lern):
    # X schrumpft linear 0,5 %, Bohrungen 0,2 mm zu klein, Z passt
    ms = [{"soll": s, "ist": round(s * 0.995, 4), "richtung": "X"} for s in (10, 20, 40)]
    ms += [{"soll": d, "ist": d - 0.2, "richtung": "Bohrung", "anzahl": 2} for d in (3, 5, 8, 10)]
    ms += [{"soll": h, "ist": h + 0.004 * (-1) ** i, "richtung": "Z"} for i, h in enumerate((5, 10, 20))]
    ms += [{"soll": 40, "ist": 39.9, "richtung": "Y"}]
    a = lern.save(reihe(ms=ms))
    res = lern.analyze([a["id"]])
    g = res["gruppen"][0]
    assert g["kontext"] == CTX and g["basis"]["reihen"] == [a["id"]] and g["basis"]["messungen"] == 15
    e = {x["richtung"]: x for x in g["ergebnisse"]}
    assert e["X"]["vorschlag"]["skalierung"] == pytest.approx(1 / 0.995, abs=1e-5)
    assert e["Bohrung"]["vorschlag"]["wert"] == pytest.approx(0.2) and e["Bohrung"]["n"] == 8
    assert e["Z"]["vorschlag"] is None and "Messstreuung" in e["Z"]["grund"]
    assert e["Y"]["vorschlag"] is None and "Zu wenig" in e["Y"]["grund"]
    assert "ändern kein Profil" in res["hinweis"]
    # Passung, Überhang, Brücke
    p = lern.save(reihe("passung", ms=[{"soll": 0.15, "ergebnis": "klemmt"}, {"soll": 0.2, "ergebnis": "passt"},
                                       {"soll": 0.25, "ergebnis": "passt"}, {"soll": 0.3, "ergebnis": "locker"}]))
    u = lern.save(reihe("ueberhang", ms=[{"soll": a_, "ergebnis": r} for a_, r in ((30, "gut"), (40, "gut"), (50, "gut"), (60, "rau"), (70, "versagt"))]))
    b = lern.save(reihe("bruecke", ms=[{"soll": s, "ergebnis": r} for s, r in ((10, "gut"), (20, "gut"), (30, "durchhängend"), (30, "gut"))]))
    r2 = {g["art"]: g for g in lern.analyze([p["id"], u["id"], b["id"]])["gruppen"]}
    assert r2["passung"]["ergebnisse"][0]["vorschlag"]["wert"] == 0.2
    assert r2["ueberhang"]["ergebnisse"][0]["vorschlag"]["wert"] == 50
    assert r2["bruecke"]["ergebnisse"][0]["vorschlag"]["wert"] == 20 and r2["bruecke"]["ergebnisse"][0]["widerspruch"] == [30]
    assert any("Widersprüchlich" in h for h in r2["bruecke"]["hinweise"])


# ---------------------------------------------------------------- F-06 Widersprüchliche Profile getrennt

def test_contradicting_profiles_are_never_averaged(lern):
    up = [{"soll": s, "ist": s + 0.2, "richtung": "X"} for s in (10, 20, 40)]
    down = [{"soll": s, "ist": s - 0.15, "richtung": "X"} for s in (10, 20, 40)]
    a = lern.save(reihe(ms=up))
    b = lern.save({**reihe(ms=down), "profil": "0.12mm Fein"})
    res = lern.analyze()
    assert len(res["gruppen"]) == 2
    dev = {g["kontext"]["profil"]: g["ergebnisse"][0]["mittlere_abweichung"] for g in res["gruppen"]}
    assert dev == {"0.20mm Standard": pytest.approx(0.2), "0.12mm Fein": pytest.approx(-0.15)}
    assert len(res["widersprueche"]) == 1 and "nicht gemittelt" in res["widersprueche"][0]["text"]
    assert {tuple(g["basis"]["reihen"]) for g in res["gruppen"]} == {(a["id"],), (b["id"],)}
    with pytest.raises(CadError):
        lern.analyze(["mr-gibtsnicht"])


# ---------------------------------------------------------------- Dienst: Rechte, Foto/Stelle an Notiz

PNG = base64.b64decode("iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mNk+M9QDwADhgGAWjR9awAAAABJRU5ErkJggg==")


def test_service_learning_rights_and_note_photo(tmp_path, monkeypatch):
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        from fastapi.testclient import TestClient
    from cadwb.service.app import State, create_app
    from cadwb.service.project import create_project
    from cadwb.service.worker import InProcessEngine
    Lernen._default = None
    root = create_project(tmp_path / "Lernen", "empty")
    st = State(InProcessEngine(), 18769)
    st.open_project(root)
    base = "http://127.0.0.1:18769"
    c = TestClient(create_app(st), base_url=base)
    assert c.get(f"/launch?k={st.launch_key}", follow_redirects=False).status_code == 303
    c.headers.update({"X-CAD-UI": "1"})
    agent = TestClient(c.app, base_url=base, headers={"X-CAD-Token": st.cli_token})
    try:
        cal = c.post("/api/calibration").json()
        assert cal["ok"] and (root / "exports" / "kalibrierung" / "kal_achsen.stl").is_file()
        r = c.post("/api/learning/series", json={"reihe": reihe(ms=[{"soll": 10, "ist": 9.9, "richtung": "X"}])}).json()
        assert r["ok"] and r["data"]["projekt"] == "Lernen" and r["data"]["revision"].startswith("r")
        assert agent.post("/api/learning/series", json={"reihe": reihe()}).status_code == 403
        assert agent.get("/api/learning").json()["data"]["reihen"][0]["id"] == r["data"]["id"]
        assert agent.get("/api/learning/analyze").json()["ok"]
        assert agent.post("/api/learning/delete", json={"id": r["data"]["id"]}).status_code == 403
        # Notiz mit Stelle und Fehlschlag, dann Foto
        cmd = [{"op": "add_part", "part": {"id": "teil", "label": "Teil", "features": [{"id": "b", "op": "box", "size": [10, 10, 10]}]}}]
        assert c.post("/api/commands", json={"base_revision": st.project.revision, "summary": "t", "commands": cmd}).json()["ok"]
        a = c.post("/api/annotations", json={"action": "add_note", "note": {"result": "Ecke gelöst", "failed": True,
                                                                             "at": {"part": "teil", "point": [10, 10, 0]}}}).json()
        assert a["ok"], a["errors"]
        note = st.project.annotations()["print_notes"][-1]
        assert note["failed"] and note["at"]["part"] == "teil"
        ph = c.post("/api/notes/photo", json={"note": note["id"], "name": "ecke.png", "data": base64.b64encode(PNG).decode()}).json()
        assert ph["ok"] and ph["data"]["file"] == f"notizen/{note['id']}-1.png"
        assert st.project.annotations()["print_notes"][-1]["photos"] == [ph["data"]["file"]]
        g = c.get("/api/notes/photo", params={"file": ph["data"]["file"]})
        assert g.status_code == 200 and g.content == PNG
        assert c.get("/api/notes/photo", params={"file": "../model.json"}).status_code == 404
        assert c.post("/api/notes/photo", json={"note": note["id"], "name": "x.png", "data": base64.b64encode(b"<svg/>").decode()}).json()["errors"][0]["code"] == "IMPORT_FORMAT"
        assert agent.post("/api/notes/photo", json={"note": note["id"], "data": ""}).status_code == 403
        assert agent.get("/api/notes/photo", params={"file": ph["data"]["file"]}).status_code == 403
    finally:
        st.project.close()
        Lernen._default = None
