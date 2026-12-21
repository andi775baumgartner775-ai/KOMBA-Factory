"""Fertigung (Etappe E): Profilauflösung, Skriptsperre, Schnellprüfung an bekannten Stellen, echte Schichtberechnung."""
import base64
import json
import time
import warnings
from pathlib import Path

import numpy as np
import pytest

with warnings.catch_warnings():
    warnings.simplefilter("ignore")
    from fastapi.testclient import TestClient

from cadwb.core.errors import CadError
from cadwb.core.model import dump_model, parse_model
from cadwb.core.templates import TEMPLATES
from cadwb.fab import bambu
from cadwb.service.app import State, create_app
from cadwb.service.project import create_project
from cadwb.service.worker import WorkerEngine

PORT = 18766
BASE = f"http://127.0.0.1:{PORT}"
ENGINE = bambu.find_engine()
needs_engine = pytest.mark.skipif(ENGINE is None, reason="Bambu Studio nicht installiert")
M, P, F = "Bambu Lab X2D 0.4 nozzle", "0.20mm Standard @BBL X2D", "Bambu PLA Basic @BBL X2D 0.4 nozzle"


def _fake_engine(tmp_path: Path, post_process: object = None) -> bambu.Engine:
    prof = tmp_path / "profiles"
    for kind in ("machine", "process", "filament"):
        (prof / kind).mkdir(parents=True)
    (prof / "process" / "basis.json").write_text(json.dumps({"name": "basis", "layer_height": "0.2",
                                                               "support_threshold_angle": "30"}), "utf-8")
    child = {"name": "kind", "inherits": "basis", "instantiation": "true", "layer_height": "0.16"}
    if post_process is not None:
        child["post_process"] = post_process
    (prof / "process" / "kind.json").write_text(json.dumps(child), "utf-8")
    return bambu.Engine(tmp_path / "x.exe", "00.00.00.00", prof)


def test_profile_inheritance_and_script_guard(tmp_path):
    e = _fake_engine(tmp_path)
    p = bambu.resolve_profile(e, "process", "kind")
    assert p.chain == ["kind", "basis"]
    assert p.data["layer_height"] == "0.16" and p.data["support_threshold_angle"] == "30"
    assert "inherits" not in p.data and len(p.fingerprint) == 16
    with pytest.raises(CadError) as ei:
        bambu.resolve_profile(e, "process", "basis")  # Basisvorlage, nicht auswählbar
    assert ei.value.to_list()[0]["code"] == "PROFILE_INVALID"
    with pytest.raises(CadError) as ei:
        bambu.resolve_profile(e, "process", "../kind")
    assert ei.value.to_list()[0]["code"] == "PROFILE_INVALID"
    e2 = _fake_engine(tmp_path / "b", post_process=["C:\\Windows\\System32\\cmd.exe /c calc"])
    with pytest.raises(CadError) as ei:
        bambu.resolve_profile(e2, "process", "kind")
    assert "Nachbearbeitungsskript" in ei.value.to_list()[0]["message"]
    e3 = _fake_engine(tmp_path / "c", post_process=[""])  # leere Liste ist erlaubt
    assert bambu.resolve_profile(e3, "process", "kind").name == "kind"
    with pytest.raises(CadError):
        bambu.apply_overrides(p, {"post_process": "x"})
    with pytest.raises(CadError):
        bambu.apply_overrides(p, {"enable_support": "2"})
    assert bambu.apply_overrides(p, {"enable_support": "1"}).data["enable_support"] == "1"


def test_gcode_parser_layers_features_and_weight(tmp_path):
    g = tmp_path / "plate_1.gcode"
    g.write_text("; HEADER_BLOCK_START\n; BambuStudio 02.09.01.70\n; model printing time: 1m 5s; total estimated time: 2m 0s\n"
                 "; total layer number: 2\n; total filament length [mm] : 100.0\n; total filament weight [g] : 0.00\n"
                 "; max_z_height: 0.40\n; HEADER_BLOCK_END\nM83\n"
                 "; CHANGE_LAYER\n; Z_HEIGHT: 0.2\n; LAYER_HEIGHT: 0.2\n; FEATURE: Outer wall\nG1 X0 Y0\nG1 X10 Y0 E1\n"
                 "G1 X10 Y10 E1\n; FEATURE: Support\nG1 X20 Y20\nG1 X25 Y20 E0.5\n"
                 "; CHANGE_LAYER\n; Z_HEIGHT: 0.4\n; LAYER_HEIGHT: 0.2\n; FEATURE: Bridge\nG1 X0 Y5 E0.2\n", "utf-8")
    fil = bambu.Profile("filament", "Testfilament", {"filament_density": ["1.24"], "filament_diameter": ["1.75"]})
    r = bambu.parse_gcode(g, fil)
    assert r["layer_count"] == 2 == r["header_layer_count"]
    assert r["model_time_s"] == 65 and r["total_time_s"] == 120
    assert r["layers"][0]["segments"]["Outer wall"] == [0, 0, 10, 0, 10, 0, 10, 10]
    assert r["layers"][0]["segments"]["Support"] == [20, 20, 25, 20]
    assert r["layers"][1]["z"] == 0.4 and list(r["layers"][1]["segments"]) == ["Bridge"]
    # Engine meldet 0 g: Gewicht wird aus Länge, Querschnitt und Profil-Dichte berechnet und so gekennzeichnet
    assert r["weight_g"] == round(100 * np.pi * 0.875 ** 2 / 1000 * 1.24, 2)
    assert "Dichte 1.24" in r["weight_source"]
    assert bambu.first_layer_with(r["layers"], "Bridge") == {"index": 1, "z": 0.4}
    enc = bambu.encode_layer(r["layers"][0])
    assert np.frombuffer(base64.b64decode(enc["segments"]["Support"]), np.float32).tolist() == [20, 20, 25, 20]


def test_printcheck_known_locations():
    from cadwb.geometry.ops import dispatch
    md = dump_model(parse_model(TEMPLATES["pruefkoerper"]()))
    limits = {"area": [[0, 0], [256, 0], [256, 256], [0, 256]], "height": 261.0, "exclude": [], "source": "Test"}
    pc = dispatch("printcheck", {"model_data": md, "threshold_deg": 30.0, "limits": limits})
    k = pc["parts"]["koerper"]
    # Unterseiten 256 mm²: Nase 18 (Überhang, z = 12) + Brücken 238 (Ausleger zwischen Säule und Nase 66, Brücke 72,
    # Hohlraumdecke 100; tiefste z = 10). Die Engine weist an genau diesen Höhen „Bridge“ aus (VERGLEICH_BAMBU.md).
    assert k["area_mm2"]["ueberhang"] == pytest.approx(18.0, abs=1e-6)
    assert k["first_z"]["ueberhang"] == pytest.approx(12.0)
    assert k["area_mm2"]["bruecke"] == pytest.approx(238.0, abs=1e-6) and k["first_z"]["bruecke"] == pytest.approx(10.0)
    spans = sorted((b["z"], b["span"]) for b in k["bridges"])
    assert spans == [(10.0, 10.0), (14.0, 12.0), (17.0, 11.0)]
    assert k["area_mm2"]["auflage"] == pytest.approx(2400.0)
    assert k["fits"]["ok"]
    g = pc["parts"]["zu_gross"]
    assert not g["fits"]["ok"] and "300.0" in g["fits"]["reasons"][0]
    assert {u["id"] for u in pc["unchecked"]} == {"duenne_waende"} and "thin_walls" not in k  # ohne Linienbreite keine Annahme
    # Mit Linienbreite aus dem Profil: Steg 0,4 mm < 0,42 mm entfällt, Wand 1,2 mm ist ausreichend
    pcw = dispatch("printcheck", {"model_data": md, "threshold_deg": 30.0, "limits": limits, "walls": {"line_width": 0.42, "source": "Test"}})
    kw = pcw["parts"]["koerper"]
    assert pcw["unchecked"] == [] and kw["thin_walls"]["min_mm"] == pytest.approx(0.4, abs=1e-3)
    assert [w["status"] for w in kw["thin_walls"]["spots"]] == ["zu_duenn"] and kw["area_mm2"]["zu_duenn"] == pytest.approx(2 * 14 * 6, rel=1e-6)  # Steg ragt 2 mm in die Grundplatte
    assert kw["thin_walls"]["spots"][0]["point"][0] == pytest.approx(36.4, abs=0.01)
    pcw2 = dispatch("printcheck", {"model_data": md, "threshold_deg": 30.0, "limits": limits, "walls": {"line_width": 0.7, "source": "Test"}})
    st2 = {round(w["thickness"], 2): w["status"] for w in pcw2["parts"]["koerper"]["thin_walls"]["spots"]}
    assert st2 == {0.4: "zu_duenn", 1.2: "duenn"}  # 1,2 mm < 2 × 0,7 mm: nur eine Wandlinie
    # Ohne Profilschwelle wird kein Überhang behauptet
    pc0 = dispatch("printcheck", {"model_data": md, "threshold_deg": None, "limits": None})
    assert "ueberhang" not in pc0["parts"]["koerper"]["area_mm2"] and pc0["parts"]["koerper"]["fits"] is None
    # Gedreht (Drucklage 180° um X): andere Auflage, alte Werte gelten nicht
    m = parse_model(TEMPLATES["pruefkoerper"]())
    raw = dump_model(m)
    raw["parts"][0]["print_pose"] = {"rotation": [180, 0, 0], "translation": [0, 0, 0]}
    pc2 = dispatch("printcheck", {"model_data": raw, "threshold_deg": 30.0, "limits": limits})
    assert pc2["revision"] != pc["revision"]
    assert pc2["parts"]["koerper"]["area_mm2"]["auflage"] != pytest.approx(2400.0)


@pytest.fixture(scope="module")
def worker():
    w = WorkerEngine(timeout=60)
    yield w
    w.stop()


def _svc(tmp_path, worker, template="pruefkoerper"):
    root = create_project(tmp_path / "Prüfkörper Projekt", template)
    st = State(worker, PORT)
    st.open_project(root)
    c = TestClient(create_app(st), base_url=BASE)
    assert c.get(f"/launch?k={st.launch_key}", follow_redirects=False).status_code == 303
    c.headers.update({"X-CAD-UI": "1"})
    return st, c


def _wait(c, timeout=180):
    t0 = time.time()
    while time.time() - t0 < timeout:
        v = c.get("/api/slice").json()["data"]
        if v["status"]["state"] not in ("läuft",):
            return v
        time.sleep(0.3)
    raise AssertionError("Schichtberechnung hängt")


def test_settings_are_ui_only(tmp_path, worker):
    st, c = _svc(tmp_path, worker, "plate")
    try:
        cli = TestClient(c.app, base_url=BASE, headers={"X-CAD-Token": st.cli_token})
        r = cli.post("/api/fertigung", json={"machine": M, "process": P, "filament": F})
        assert r.status_code == 403 and r.json()["errors"][0]["code"] == "FORBIDDEN_FOR_AGENT"
        assert not (st.project.root / "fertigung.json").exists()
        r = cli.post("/api/slice", json={"confirm_version": "99"})
        assert r.json()["errors"][0]["code"] in ("FORBIDDEN_FOR_AGENT", "PROFILE_MISSING", "ENGINE_MISSING")
        # Ohne Profil: Schnellprüfung meldet Überhang und Bauraum ausdrücklich als ungeprüft
        r = c.get("/api/printcheck").json()
        assert r["ok"] and any("ungeprüft" in w for w in r["warnings"])
    finally:
        st.project.close()


@needs_engine
def test_real_slice_support_rotation_profile_and_staleness(tmp_path, worker):
    st, c = _svc(tmp_path, worker)
    try:
        r = c.post("/api/fertigung", json={"machine": M, "process": P, "filament": F, "overrides": {"enable_support": "0"}})
        assert r.status_code == 200, r.text
        fert = r.json()["data"]
        assert fert["profile_state"] == "aktuell" and fert["threshold_deg"] == 30
        assert fert["limits"]["area"][2] == [256.0, 256.0] and fert["limits"]["height"] == 261.0
        assert c.post("/api/slice", json={}).json()["ok"]
        v = _wait(c)
        assert v["status"]["state"] == "fertig", v["status"]
        res = v["result"]
        assert res["engine"]["version"] in bambu.PINNED_VERSIONS
        assert [e["id"] for e in res["excluded"]] == ["zu_gross"] and res["parts"] == ["koerper"]
        s = res["summary"]
        assert s["layer_count"] == s["header_layer_count"] and s["layer_count"] > 50
        assert s["max_z"] == pytest.approx(20.0, abs=0.01)
        assert s["weight_g"] and s["weight_g"] > 0 and s["total_time_s"] > 0
        assert not res["support"]["actual"]  # Stütze im Profil aus -> Engine erzeugt keine
        assert res["support"]["predicted"]["koerper"]["ueberhang_mm2"] == pytest.approx(18.0)  # Brücken brauchen keine Stütze
        assert "Bridge" in s["features"]
        n0 = s["layer_count"]
        lay = c.get(f"/api/slice/layer/{n0 // 2}").json()["data"]
        assert lay["segments"] and lay["z"] > 0
        # Stütze an: tatsächliche Stützen erscheinen, erste Stützschicht unter dem Hohlraum/Ausleger
        assert c.post("/api/fertigung", json={"machine": M, "process": P, "filament": F,
                                              "overrides": {"enable_support": "1"}}).json()["ok"]
        v1 = c.get("/api/slice").json()["data"]
        assert v1["result_state"] == "veraltet" and "result" not in v1 and "Profil" in v1["stale"]["reason"]
        assert c.get("/api/slice/layer/0").json()["errors"][0]["code"] == "STALE"
        c.post("/api/slice", json={})
        v2 = _wait(c)
        assert v2["status"]["state"] == "fertig"
        assert v2["result"]["support"]["actual"] and "Support" in v2["result"]["first_layers"]
        assert v2["result"]["first_layers"]["Support"]["z"] <= 10.0
        # Drehen: Modellrevision ändert sich, Ergebnis ist sofort veraltet und erscheint nicht wieder
        rev = st.project.revision
        cmd = [{"op": "set_pose", "part": "koerper", "kind": "print", "pose": {"rotation": [0, 0, 90], "translation": [0, 0, 0]}}]
        assert c.post("/api/commands", json={"base_revision": rev, "commands": cmd}).json()["ok"]
        v3 = c.get("/api/slice").json()["data"]
        assert v3["result_state"] == "veraltet" and "Drucklage" in v3["stale"]["reason"]
        # Düse wechseln: anderes Maschinenprofil, inkompatibler Prozess wird abgewiesen
        r = c.post("/api/fertigung", json={"machine": "Bambu Lab X2D 0.6 nozzle", "process": P, "filament": F})
        assert r.json()["errors"][0]["code"] == "PROFILE_INVALID"
        # Notiz ändert nichts am Fertigungsschlüssel
        c.post("/api/slice", json={})
        v4 = _wait(c)
        assert v4["status"]["state"] == "fertig"
        k4 = v4["result"]["key"]
        r = c.post("/api/annotations", json={"action": "add_note", "note": {"result": "Notiz zum Druck"}})
        assert r.status_code == 200, r.text
        v5 = c.get("/api/slice").json()["data"]
        assert v5["result_state"] == "aktuell" and v5["result"]["key"] == k4
    finally:
        st.slices.cancel()
        st.project.close()


@needs_engine
def test_cancel_and_supersede(tmp_path, worker):
    st, c = _svc(tmp_path, worker, "enclosure")
    try:
        assert c.post("/api/fertigung", json={"machine": M, "process": P, "filament": F}).json()["ok"]
        c.post("/api/slice", json={})
        c.post("/api/slice/cancel")
        v = c.get("/api/slice").json()["data"]
        assert v["status"]["state"] in ("abgebrochen", "fertig")
        time.sleep(3)
        v = c.get("/api/slice").json()["data"]
        assert v["status"]["state"] in ("abgebrochen", "fertig")
        if v["status"]["state"] == "abgebrochen":
            assert "result" not in v  # abgebrochener Lauf liefert kein Ergebnis nach
    finally:
        st.slices.cancel()
        st.project.close()


@needs_engine
def test_profile_values_editable_checked_and_reach_engine(tmp_path, worker):
    """E-01: Schicht, Wände, Füllung, Material, Kühlung, Brücken, Support überschreibbar und geprüft; Maschine/Bauraum/Düse nie."""
    st, c = _svc(tmp_path, worker)
    try:
        base = {"machine": M, "process": P, "filament": F}
        f0 = c.post("/api/fertigung", json=base).json()["data"]
        vals = {v["key"]: v for v in f0["values"]}
        assert {v["group"] for v in f0["values"]} == {"Schicht", "Wände", "Füllung", "Material", "Kühlung", "Brücken", "Support", "Haftung"}
        assert vals["layer_height"]["effective"] == "0.2" and vals["nozzle_temperature"]["profile"] == "220"
        assert f0["machine_values"]["Düse"] == "0.4" and f0["machine_values"]["Bauraum"]["height"] == 261.0
        # ungültig: zu dick für die Düse, außerhalb Bereich, nicht überschreibbar (Maschine), Unsinn
        for ov, code in (({"layer_height": 0.4}, "OUT_OF_RANGE"), ({"nozzle_temperature": 500}, "OUT_OF_RANGE"),
                         ({"printable_height": 400}, "SCHEMA_INVALID"), ({"nozzle_diameter": "0.6"}, "SCHEMA_INVALID"),
                         ({"wall_loops": 2.5}, "SCHEMA_INVALID"), ({"post_process": "cmd"}, "SCHEMA_INVALID")):
            r = c.post("/api/fertigung", json={**base, "overrides": ov}).json()
            assert not r["ok"] and r["errors"][0]["code"] == code, (ov, r)
        # Agenten dürfen Profile nie ändern
        agent = TestClient(c.app, base_url=BASE, headers={"X-CAD-Token": st.cli_token})
        assert agent.post("/api/fertigung", json={**base, "overrides": {"wall_loops": 4}}).status_code == 403
        fp0 = f0["fingerprint"]
        ov = {"layer_height": "0,28", "wall_loops": 3, "sparse_infill_density": 25, "nozzle_temperature": 215, "fan_max_speed": 80}
        f1 = c.post("/api/fertigung", json={**base, "overrides": ov}).json()["data"]
        assert f1["settings"]["overrides"] == {"layer_height": "0.28", "wall_loops": "3", "sparse_infill_density": "25%",
                                               "nozzle_temperature": "215", "fan_max_speed": "80"}
        v1 = {v["key"]: v for v in f1["values"]}
        assert v1["layer_height"]["effective"] == "0.28" and v1["layer_height"]["profile"] == "0.2"
        assert v1["nozzle_temperature"]["effective"] == "215" and f1["fingerprint"] != fp0
        assert c.post("/api/slice", json={}).json()["ok"]
        v = _wait(c)
        assert v["status"]["state"] == "fertig", v["status"]
        s = v["result"]["summary"]
        assert s["layer_count"] == pytest.approx(20 / 0.28, abs=2), s["layer_count"]  # 0,28-mm-Schichten statt 0,2
        assert v["result"]["fingerprint"] == f1["fingerprint"]
        job = list(Path(st.project.root).rglob("Bambu PLA Basic*.json"))
        fil = json.loads(job[-1].read_text(encoding="utf-8"))
        assert set(fil["nozzle_temperature"]) == {"215"} and set(fil["fan_max_speed"]) == {"80"}
        # Überschreibung entfernen: zurück auf Profilwert
        f2 = c.post("/api/fertigung", json={**base, "overrides": {}}).json()["data"]
        assert f2["fingerprint"] == fp0
    finally:
        st.slices.cancel()
        st.project.close()


@needs_engine
def test_import_own_printer_and_filament_profiles_deliberately(tmp_path, worker):
    """C-06: eigene Drucker-/Filamentprofile importieren – erbt von Systemprofil, keine Skripte, kein Überschreiben von
    Systemprofilen, Versionswechsel nur bewusst; gewählter Stand wird bei Änderung als „abweichend“ markiert."""
    st, c = _svc(tmp_path, worker)
    try:
        agent = TestClient(c.app, base_url=BASE, headers={"X-CAD-Token": st.cli_token})
        fil = {"name": "Mein PLA rot", "inherits": F, "nozzle_temperature": ["210"] * 6, "filament_vendor": ["Eigen"]}
        assert agent.post("/api/fertigung/import", json={"kind": "filament", "content": fil}).status_code == 403
        r = c.post("/api/fertigung/import", json={"kind": "filament", "content": json.dumps(fil)}).json()
        assert r["ok"] and r["data"]["state"] == "neu" and r["data"]["chain"][:2] == ["Mein PLA rot", F], r
        mach = {"name": "Meine X2D", "inherits": M, "printable_height": "250"}
        assert c.post("/api/fertigung/import", json={"kind": "machine", "content": mach}).json()["data"]["state"] == "neu"
        # abgewiesen: kein Erbe, Skript, Systemname, Pfadzeichen, verschachtelte Werte
        for kind, bad, code in (("filament", {"name": "X", "nozzle_temperature": ["200"]}, "SCHEMA_INVALID"),
                                ("process", {"name": "Y", "inherits": P, "post_process": ["cmd /c calc"]}, "PROFILE_INVALID"),
                                ("filament", {"name": F, "inherits": F}, "TARGET_EXISTS"),
                                ("filament", {"name": "..\\\\böse", "inherits": F}, "SCHEMA_INVALID"),
                                ("filament", {"name": "Z", "inherits": F, "x": {"a": 1}}, "SCHEMA_INVALID"),
                                ("filament", {"name": "W", "inherits": "gibt es nicht"}, "NOT_FOUND")):
            r = c.post("/api/fertigung/import", json={"kind": kind, "content": bad}).json()
            assert not r["ok"] and r["errors"][0]["code"] == code, (bad, r)
        assert not list((tmp_path / "_state" / "druckprofile").rglob("Y.json")), "abgewiesenes Profil nicht gespeichert"
        f = c.post("/api/fertigung", json={"machine": "Meine X2D", "process": P, "filament": "Mein PLA rot"})
        assert f.status_code == 200, f.text
        fd = f.json()["data"]
        assert fd["profile_state"] == "aktuell" and fd["limits"]["height"] == 250.0 and fd["chain"]["machine"][0] == "Meine X2D"
        vals = {v["key"]: v for v in fd["values"]}
        assert vals["nozzle_temperature"]["profile"] == "210"
        pres = c.get("/api/fertigung").json()["data"]["presets"]
        assert any(x["name"] == "Mein PLA rot" and x["origin"] == "eigene" for x in pres["filament"])
        # gleicher Name, anderer Inhalt: nur bewusst
        fil2 = {**fil, "nozzle_temperature": ["205"] * 6}
        r = c.post("/api/fertigung/import", json={"kind": "filament", "content": fil2}).json()["data"]
        assert r["state"] == "übersprungen"
        assert c.get("/api/fertigung").json()["data"]["profile_state"] == "aktuell"
        r = c.post("/api/fertigung/import", json={"kind": "filament", "content": fil2, "allow_update": True}).json()["data"]
        assert r["state"] == "ersetzt"
        g = c.get("/api/fertigung").json()["data"]
        assert g["profile_state"] == "abweichend" and "filament" in g["changed"]  # gewählter Stand ist sichtbar überholt
    finally:
        st.project.close()
