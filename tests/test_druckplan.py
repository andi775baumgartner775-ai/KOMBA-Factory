"""Stufe 3: Konstruktionsregeln, automatische Drucklage mit Festigkeit, Druckplan mit echter Schichtberechnung und 3MF."""
import json
import time
import zipfile

import numpy as np
import pytest

from cadwb.core.model import dump_model, parse_model
from cadwb.fab import bambu
from cadwb.fab.rules import design_rules
from cadwb.geometry.ops import op_orient
from cadwb.geometry.orient import euler_from_matrix, rot_matrix, rotation_to_down
from tests.test_slicing import BASE, F, M, P, TestClient, _svc, needs_engine, worker  # noqa: F401

# Fuß mit stehendem Zapfen; der Zapfen wird quer belastet (Biegung entlang Z = seiner Achse).
ZAPFEN = {"schema_version": 1, "units": "mm", "parameters": {}, "parts": [
    {"id": "halter", "label": "Halter", "loads": [{"kind": "biegung", "axis": "Z", "note": "Zapfen wird seitlich belastet"}], "features": [
        {"id": "fuss", "op": "box", "size": [30, 30, 4], "at": [0, 0, 0]},
        {"id": "zapfen", "op": "add_box", "size": [8, 8, 40], "at": [11, 11, 4]}]}]}
LIMITS = {"area": [[0, 0], [256, 0], [256, 256], [0, 256]], "height": 256.0, "source": "Test"}


def test_euler_roundtrip_matches_pose_convention():
    rng = np.random.default_rng(7)
    for i in range(300):
        n = rng.normal(size=3)
        m = rot_matrix(euler_from_matrix(rotation_to_down(n)))
        assert np.allclose(m @ (n / np.linalg.norm(n)), [0, 0, -1], atol=1e-6)


def test_orientation_strength_decides():
    r = op_orient(ZAPFEN, "halter", threshold_deg=30.0, limits=LIMITS)
    rows = r["rows"]
    cur = next(x for x in rows if x["current"])
    assert cur["festigkeit"]["rows"][0]["urteil"] == "schwach" and cur["ueberhang_mm2"] == 0    # stehend: ohne Stütze, aber schwach
    best = rows[r["ranking"][0]]
    assert best["festigkeit"]["rows"][0]["urteil"] == "fest" and not best["current"]            # liegend: Biegung in den Schichten
    assert abs(rot_matrix(best["rotation"])[2, 2]) < 1e-6
    assert len({tuple(x["rotation"]) for x in rows}) == len(rows) >= 6
    # ohne Lastfall gewinnt die stehende Lage (keine Stütze, große Auflage)
    free = json.loads(json.dumps(ZAPFEN))
    del free["parts"][0]["loads"]
    r2 = op_orient(free, "halter", threshold_deg=30.0, limits=LIMITS)
    assert r2["rows"][r2["ranking"][0]]["current"]


def test_design_rules_need_a_profile():
    assert design_rules({"profile_state": "ungewählt"})["ready"] is False
    st = {"profile_state": "aktuell", "nozzle": "0.4", "walls": {"line_width": 0.42}, "threshold_deg": 30.0,
          "process_values": {"layer_height": "0.2", "initial_layer_print_height": "0.2"}, "limits": LIMITS, "settings": {}}
    v = design_rules(st, "PETG")["values"]
    assert v["wand_empfohlen"] == 0.84 and v["spiel_gleit"] == 0.2 and v["ueberhang"] == 30.0 and v["material"] == "PETG"


def _wait(c, timeout=420):
    t0 = time.time()
    while time.time() - t0 < timeout:
        v = c.get("/api/print/plan").json()["data"]
        if v["status"]["state"] != "läuft":
            return v
        time.sleep(0.5)
    raise AssertionError("Druckplan hängt")


@needs_engine
def test_print_plan_real_slices_apply_and_export(tmp_path, worker):  # noqa: F811
    st, c = _svc(tmp_path, worker, "empty")
    try:
        cli = TestClient(c.app, base_url=BASE, headers={"X-CAD-Token": st.cli_token})
        assert cli.get("/api/print/rules").json()["data"]["ready"] is False
        assert c.post("/api/print/plan", json={}).json()["errors"][0]["code"] == "PROFILE_MISSING"
        p = st.project
        cmds = [{"op": "add_part", "part": {k: v for k, v in ZAPFEN["parts"][0].items() if k != "loads"}},
                {"op": "update_part", "id": "halter", "loads": ZAPFEN["parts"][0]["loads"]}]
        r = c.post("/api/commands", json={"base_revision": p.revision, "summary": "Halter", "commands": cmds})
        assert r.status_code == 200, r.text
        assert c.post("/api/fertigung", json={"machine": M, "process": P, "filament": F}).json()["ok"]
        rules = cli.get("/api/print/rules").json()["data"]
        assert rules["ready"] and rules["material"] == "PLA" and rules["values"]["duese"] == 0.4
        o = cli.get("/api/print/orient", params={"part": "halter"}).json()["data"]
        assert o["rows"][o["ranking"][0]]["festigkeit"]["ok"]
        rev0 = p.revision
        assert cli.post("/api/print/plan", json={}).json()["ok"]          # Agent darf rechnen lassen …
        v = _wait(c)
        assert v["status"]["state"] == "fertig", v["status"]
        res = v["result"]
        part = res["parts"]["halter"]
        assert len(part["candidates"]) == 3 and all(k["sliced"] and k["sliced"]["time_s"] > 0 for k in part["candidates"])
        best = part["best"]
        assert best["festigkeit"]["rows"][0]["urteil"] == "fest" and part["pose_changed"]
        keys = {s["key"]: s for s in res["settings"]}
        assert keys["wall_loops"]["value"] == "4" and keys["sparse_infill_pattern"]["value"] == "gyroid" and "halter" in keys["wall_loops"]["parts"]
        assert res["final"]["time_s"] > 0 and res["final"]["weight_g"] > 0
        assert p.revision == rev0 and not res["applied"] and res["stale"] == ""    # Plan ändert nichts
        # … aber nicht übernehmen oder ausgeben
        assert cli.post("/api/print/plan/apply").status_code == 403 and cli.post("/api/print/plan/export").status_code == 403
        assert c.post("/api/print/plan/export").json()["errors"][0]["code"] == "REVISION_CONFLICT"
        a = c.post("/api/print/plan/apply").json()
        assert a["ok"] and a["data"]["matches_plan"], a
        assert p.revision == res["result_revision"] != rev0
        assert c.get("/api/fertigung").json()["data"]["settings"]["overrides"]["wall_loops"] == "4"
        assert c.get("/api/print/plan").json()["data"]["result"]["applied"]
        e = c.post("/api/print/plan/export").json()
        assert e["ok"], e
        out = p.root / e["data"]["dir"]
        man = json.loads((out / "manifest.json").read_text("utf-8"))
        assert man["revision"] == p.revision and man["overrides"]["wall_loops"] == "4" and man["parts"]["halter"]["rotation"] == best["rotation"]
        with zipfile.ZipFile(out / e["data"]["file"]) as z:
            names = z.namelist()
            assert any(n.endswith(".gcode") for n in names) and "Metadata/project_settings.config" in names
            cfg = json.loads(z.read("Metadata/project_settings.config"))
            assert str(cfg["wall_loops"]) == "4" and cfg["sparse_infill_pattern"] == "gyroid"
            assert cfg["printer_settings_id"] == M or M in json.dumps(cfg.get("printer_settings_id"))
        # Ändert sich der Stand, gilt die Datei nicht mehr
        c.post("/api/commands", json={"base_revision": p.revision, "summary": "x", "commands": [
            {"op": "update_feature", "part": "halter", "id": "zapfen", "set": {"size": [8, 8, 45]}}]})
        assert c.get("/api/print/plan").json()["data"]["result"]["stale"] == "Stand geändert"
        assert c.post("/api/print/plan/export").json()["errors"][0]["code"] == "REVISION_CONFLICT"
    finally:
        st.project.close()
