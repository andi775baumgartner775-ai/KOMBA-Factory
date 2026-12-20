"""TEST-09: die drei Leitfälle vollständig vom leeren Projekt bis zum Export – über die echte Dienstschnittstelle.

Jeder Lauf: leeres Projekt -> Konstruktion per Befehlen (wie UI/Agent) -> Analyse des Leitfalls -> Änderung als
Vorschlag mit Vergleich -> Annahme durch den Menschen (UI-Rolle) -> Undo/Redo -> Export mit Dateiprüfung.
Der Ablauf wird als Protokoll in Nachweise/leitfaelle/ abgelegt.
"""
from __future__ import annotations

import json
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from cadwb.service.app import State, create_app
from cadwb.service.project import create_project
from cadwb.service.worker import WorkerEngine

PORT = 18767
BASE = f"http://127.0.0.1:{PORT}"
NACHWEIS = Path(__file__).resolve().parent.parent / "Nachweise" / "leitfaelle"


@pytest.fixture(scope="module")
def worker():
    w = WorkerEngine(timeout=60)
    yield w
    w.stop()


def _open(tmp_path, worker, name):
    root = create_project(tmp_path / name, "empty")
    st = State(worker, PORT)
    st.open_project(root)
    c = TestClient(create_app(st), base_url=BASE)
    assert c.get(f"/launch?k={st.launch_key}", follow_redirects=False).status_code == 303
    c.headers.update({"X-CAD-UI": "1"})
    agent = TestClient(c.app, base_url=BASE, headers={"X-CAD-Token": st.cli_token})
    return st, root, c, agent


def _ok(r):
    j = r.json()
    assert j["ok"], j
    return j


def _cmd(c, cmds):
    rev = c.get("/api/state").json()["revision"]
    return _ok(c.post("/api/commands", json={"base_revision": rev, "commands": cmds}))


def _export(c, root, formats):
    j = _ok(c.post("/api/export", json={"formats": formats, "confirm": True}))
    d = root / "exports" / j["data"]["manifest"]["dir"]
    files = sorted(x.name for x in d.iterdir())
    assert files and all((d / f).stat().st_size > 0 for f in files)
    return j["data"], files


def _log(name, steps):
    NACHWEIS.mkdir(parents=True, exist_ok=True)
    (NACHWEIS / f"{name}.json").write_text(json.dumps(steps, ensure_ascii=False, indent=1), encoding="utf-8")


def test_leitfall1_vom_druckfehler_zum_mass(tmp_path, worker, monkeypatch):
    monkeypatch.setenv("CADWB_DEBUG", "1")
    st, root, c, agent = _open(tmp_path, worker, "Leitfall 1")
    log = []
    feats = [{"id": "p", "op": "box", "size": [40, 20, 2]}, {"id": "s", "op": "add_box", "size": [4, 4, 14], "at": [2, 2, 0]},
             {"id": "a", "op": "add_box", "size": [20, 4, 2], "at": [2, 2, 12]},
             {"id": "n", "op": "add_box", "size": [3, 3, 4], "at": [15, 3, 8]}]
    _cmd(c, [{"op": "add_part", "part": {"id": "halter", "label": "Halter", "features": feats}}])
    log.append({"schritt": "Konstruktion aus leerem Projekt", "revision": c.get("/api/state").json()["revision"]})
    isl = _ok(c.get("/api/islands"))["data"]["findings"]
    assert len(isl) == 1 and isl[0]["z"] == pytest.approx(8) and isl[0]["features"] == ["n"] and isl[0]["assignment"] == "eindeutig"
    log.append({"schritt": "Druckanalyse: frei beginnende Schicht", "befund": {k: isl[0][k] for k in ("z", "area_mm2", "features", "assignment")}})
    # Pin mit Befund an die KI -> Agent legt eine Variante als Vorschlag an (kein Übernahmerecht)
    rev0 = c.get("/api/state").json()["revision"]
    pr = _ok(agent.post("/api/proposals", json={"base_revision": rev0, "summary": "Nase bis zur Grundplatte verlängern",
                                                  "commands": [{"op": "update_feature", "part": "halter", "id": "n",
                                                                "set": {"size": [3, 3, 10], "at": [15, 3, 2]}}]}))["data"]
    assert agent.post(f"/api/proposals/{pr['id']}/accept", json={"content_hash": pr["content_hash"]}).status_code == 403
    diff = _ok(c.get("/api/diff", params={"proposal": pr["id"]}))["data"]
    assert diff["parts"], "Vergleich vor Annahme"
    _ok(c.post(f"/api/proposals/{pr['id']}/accept", json={"content_hash": pr["content_hash"]}))
    assert _ok(c.get("/api/islands"))["data"]["findings"] == []
    log.append({"schritt": "Variante angenommen (Mensch)", "inseln_danach": 0, "diff_teile": sorted(diff["parts"]) if isinstance(diff["parts"], dict) else len(diff["parts"])})
    _ok(c.post("/api/undo"))
    assert c.get("/api/state").json()["revision"] == rev0 and len(_ok(c.get("/api/islands"))["data"]["findings"]) == 1
    _ok(c.post("/api/redo"))
    data, files = _export(c, root, ["stl", "3mf", "step"])
    assert any(f.endswith(".3mf") for f in files) and any(f.endswith(".stl") for f in files)
    log.append({"schritt": "Undo = Ausgang, Redo, Export", "dateien": files})
    _log("leitfall1", log)
    st.project.close()


def test_leitfall2_motortausch(tmp_path, worker, monkeypatch):
    monkeypatch.setenv("CADWB_DEBUG", "1")
    st, root, c, agent = _open(tmp_path, worker, "Leitfall 2")
    log = []
    plan = _ok(c.post("/api/library/insert", json={"item": "nema17", "part": "motor", "measured": {"laenge": 40, "welle_l": 24}}))["data"]
    _cmd(c, plan["commands"])
    R = lambda k: {"ref": f"motor_{k}"}  # noqa: E731
    half = lambda e: {"div": [e, 2]}  # noqa: E731
    _cmd(c, [{"op": "add_part", "part": {"id": "halter", "label": "Motorhalter", "features": [
        {"id": "platte", "op": "box", "size": [70, 70, 5], "at": [-35, -35, 0]},
        {"id": "zentrierung", "op": "hole", "diameter": {"add": [R("bund_d"), 0.4]}, "at": [0, 0, 5], "through": True},
        {"id": "l1", "op": "hole", "diameter": 3.4, "at": [half(R("lochabstand")), half(R("lochabstand")), 5], "through": True},
        {"id": "l2", "op": "pattern", "features": ["l1"], "kind": "circular", "count": 4, "axis": "Z"}]}},
        {"op": "add_part", "part": {"id": "deckel", "label": "Deckel", "features": [
            {"id": "b", "op": "box", "size": [20, 20, 2], "at": [100, 0, 0]}, {"id": "loch", "op": "hole", "diameter": 3, "at": [110, 10, 2], "through": True}]}}])
    log.append({"schritt": "Motor aus Bibliothek, Halter an benannten Schnittstellen", "revision": c.get("/api/state").json()["revision"]})
    sw = _ok(c.post("/api/library/swap", json={"part": "motor", "item": "nema23",
                                                 "measured": {"loch": 5.0, "bund_h": 1.6, "laenge": 56, "welle_l": 21}}))["data"]
    assert [a["part"] for a in sw["affected"]] == ["halter"] and sw["conflicts"] == [] and sw["commands"]
    assert "deckel" not in json.dumps(sw["commands"]), "fremde Bohrung wird nicht umgehängt"
    log.append({"schritt": "Tausch NEMA17 -> NEMA23 vorab", "betroffen": [a["part"] for a in sw["affected"]],
                "aenderungen": {x["key"]: [x["old"], x["new"]] for x in sw["changes"]}})
    deckel_before = _ok(c.get("/api/inspect", params={"part": "deckel"}))["data"]["metrics"]
    _cmd(c, sw["commands"])
    s = c.get("/api/state").json()["data"]["model"]
    assert s["parameters"]["motor_lochabstand"]["value"] == pytest.approx(47.14)
    assert _ok(c.get("/api/inspect", params={"part": "deckel"}))["data"]["metrics"] == deckel_before
    # gesperrtes Außenmaß -> Konflikt statt Befehle
    _ok(c.post("/api/undo"))
    _cmd(c, [{"op": "set_parameter_meta", "id": "motor_lochabstand", "locked": True}])
    sw2 = _ok(c.post("/api/library/swap", json={"part": "motor", "item": "nema23",
                                                  "measured": {"loch": 5.0, "bund_h": 1.6, "laenge": 56, "welle_l": 21}}))["data"]
    assert sw2["commands"] == [] and "gesperrt" in sw2["conflicts"][0]["reason"]
    _cmd(c, [{"op": "set_parameter_meta", "id": "motor_lochabstand", "locked": False}])
    _cmd(c, _ok(c.post("/api/library/swap", json={"part": "motor", "item": "nema23",
                                                    "measured": {"loch": 5.0, "bund_h": 1.6, "laenge": 56, "welle_l": 21}}))["data"]["commands"])
    log.append({"schritt": "gesperrt = Konflikt ohne Befehle; entsperrt getauscht"})
    data, files = _export(c, root, ["stl", "step", "bom"])
    log.append({"schritt": "Export", "dateien": files})
    _log("leitfall2", log)
    st.project.close()


def test_leitfall3_klemmende_fuehrung(tmp_path, worker, monkeypatch):
    monkeypatch.setenv("CADWB_DEBUG", "1")
    st, root, c, agent = _open(tmp_path, worker, "Leitfall 3")
    log = []
    box = lambda pid, size, at: {"id": pid, "label": pid, "features": [{"id": "b", "op": "box", "size": size, "at": at}]}  # noqa: E731
    _cmd(c, [{"op": "add_part", "part": box("bett", [100, 30, 3], [0, 0, 0])}, {"op": "add_part", "part": box("wange_l", [100, 3, 8], [0, 2, 3])},
             {"op": "add_part", "part": box("wange_r", [100, 3, 8], [0, 15.5, 3])}, {"op": "add_part", "part": box("grat", [10, 0.4, 8], [40, 15.1, 3])},
             {"op": "add_part", "part": box("schlitten", [10, 10, 6], [0, 5, 3])}])
    _cmd(c, [{"op": "set_assembly_item", "kind": "joint", "item": {"id": "lauf", "type": "prismatic", "parent": "bett", "child": "schlitten",
                                                                   "axis": "X", "min": 0, "max": 80}},
             {"op": "set_assembly_item", "kind": "motion", "item": {"id": "hub", "joint": "lauf", "start": 0, "end": 80, "steps": 40,
                                                                    "pairs": [["schlitten", "wange_r"], ["schlitten", "grat"]]}}])
    log.append({"schritt": "Führung und Bewegung aus leerem Projekt", "revision": c.get("/api/state").json()["revision"]})
    f = _ok(c.post("/api/findings", json={"part": "schlitten", "motion": "hub", "q": 44, "phase": "zurück",
                                          "observation": "klemmt beim Rückhub"}))["data"]
    assert f["hypotheses"][0]["kind"] == "berechnet" and f["analysis"]["clearance_mm"] == pytest.approx(0.1, abs=1e-6)
    f = _ok(c.post(f"/api/findings/{f['id']}", json={"action": "probe"}))["data"]
    f = _ok(c.post(f"/api/findings/{f['id']}", json={"action": "measure", "what": "Spiel am Grat", "value": 0.02}))["data"]
    log.append({"schritt": "Befund, Probekörper, Messung", "befund": {k: f[k] for k in ("id", "revision", "position", "status")},
                "probekoerper": f["probes"][0]["files"]})
    rev0 = c.get("/api/state").json()["revision"]
    pr = _ok(agent.post("/api/proposals", json={"base_revision": rev0, "summary": "Grat an die Wange",
                                                  "commands": [{"op": "update_feature", "part": "grat", "id": "b",
                                                                "set": {"size": [10, 0.1, 8], "at": [40, 15.4, 3]}}]}))["data"]
    f = _ok(c.post(f"/api/findings/{f['id']}", json={"action": "compare", "proposal": pr["id"]}))["data"]
    cmp_ = f["comparisons"][-1]
    assert cmp_["after"]["clearance_mm"] == pytest.approx(0.4, abs=1e-6) and cmp_["same_conditions"]
    f = _ok(c.post(f"/api/findings/{f['id']}", json={"action": "confirm", "cause": "Grat verengt den Kanal",
                                                       "evidence": [f["measurements"][0]["id"], cmp_["id"]]}))["data"]
    assert f["status"] == "bestaetigt"
    _ok(c.post(f"/api/proposals/{pr['id']}/accept", json={"content_hash": pr["content_hash"]}))
    m = _ok(c.post("/api/motion", json={"motion": "hub"}))["data"]
    assert m["collisions"] == [] and min(x["min_distance"] for x in m["frames"]) >= 0.4 - 1e-6
    log.append({"schritt": "Variante verglichen, Ursache bestätigt, angenommen", "spiel_vorher": 0.1, "spiel_nachher": 0.4})
    data, files = _export(c, root, ["stl", "3mf"])
    log.append({"schritt": "Export", "dateien": files})
    _log("leitfall3", log)
    st.project.close()
