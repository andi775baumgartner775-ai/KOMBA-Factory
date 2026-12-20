"""Etappe D: Baugruppen, Instanzen, Gelenke, Antrieb, Abstandsverlauf, Kollision über den Weg, Engstelle."""
from __future__ import annotations

import math

import numpy as np
import pytest

from cadwb.core.commands import apply_commands, parse_commands
from cadwb.core.errors import CadError
from cadwb.core.model import dump_model, parse_model
from cadwb.geometry.ops import op_build, op_kinematics, op_motion


def box(pid, size, at=(0, 0, 0), **kw):
    return {"id": pid, "label": pid, "features": [{"id": "b", "op": "box", "size": list(size), "at": list(at)}], **kw}


def M(parts, assembly=None, params=None):
    d = {"schema_version": 1, "units": "mm", "parameters": params or {}, "parts": parts}
    if assembly:
        d["assembly"] = assembly
    return d


def bbox(b, pid):
    m = b["parts"][pid]["assembly_metrics"]["bbox"]
    return [round(v, 6) for v in m["min"]], [round(v, 6) for v in m["max"]]


# ---------------------------------------------------------------- D-01 Instanzen, Unterbaugruppen, Bezugssysteme

def test_groups_and_instances_place_parts():
    d = M([box("a", (10, 10, 10)), box("b", (5, 5, 5))],
          {"groups": [{"id": "g", "label": "Modul", "members": ["b", "b2", "inner"], "pose": {"translation": [100, 0, 0]}},
                      {"id": "inner", "label": "Innen", "members": ["b3"], "pose": {"rotation": [0, 0, 90], "translation": [0, 50, 0]}}],
           "instances": [{"id": "b2", "part": "b", "pose": {"translation": [0, 0, 20]}},
                         {"id": "b3", "part": "b", "pose": {"translation": [10, 0, 0]}}]})
    b = op_build(d, mesh=False)
    assert bbox(b, "b") == ([100, 0, 0], [105, 5, 5])
    inst = b["instances"]
    m2 = np.array(inst["b2"]["matrices"]["assembly"])
    assert m2[:3, 3].tolist() == [100, 0, 20]
    m3 = np.array(inst["b3"]["matrices"]["assembly"])  # Gruppe g · Gruppe inner (Rz 90, +50 Y) · Instanz (+10 X)
    assert np.allclose(m3[:3, 3], [100, 60, 0]) and np.allclose(m3[:3, :3], [[0, -1, 0], [1, 0, 0], [0, 0, 1]])


def test_assembly_validation_errors():
    with pytest.raises(Exception, match="unbekanntes Teil"):
        parse_model(M([box("a", (1, 1, 1))], {"instances": [{"id": "i", "part": "x"}]}))
    with pytest.raises(Exception, match="schon zu Baugruppe"):
        parse_model(M([box("a", (1, 1, 1))], {"groups": [{"id": "g", "label": "G", "members": ["a"]}, {"id": "h", "label": "H", "members": ["a"]}]}))
    with pytest.raises(Exception, match="Elterngelenk"):
        parse_model(M([box("a", (1, 1, 1)), box("b", (1, 1, 1))], {"joints": [
            {"id": "j1", "type": "revolute", "child": "b"}, {"id": "j2", "type": "revolute", "parent": "a", "child": "b"}]}))
    with pytest.raises(Exception, match="geschlossenen Kreis"):
        parse_model(M([box("a", (1, 1, 1)), box("b", (1, 1, 1))], {"joints": [
            {"id": "j1", "type": "revolute", "parent": "a", "child": "b"}, {"id": "j2", "type": "revolute", "parent": "b", "child": "a"}]}))
    with pytest.raises(Exception, match="außerhalb der Anschläge"):
        parse_model(M([box("a", (1, 1, 1))], {"joints": [{"id": "j", "type": "revolute", "child": "a", "min": 0, "max": 90}],
                                              "motions": [{"id": "m", "joint": "j", "start": 0, "end": 120}]}))
    with pytest.raises(Exception, match="Feder nur"):
        parse_model(M([box("a", (1, 1, 1))], {"joints": [{"id": "j", "type": "revolute", "child": "a", "spring": {"k": 1}}]}))


# ---------------------------------------------------------------- D-02 Gelenke, Kopplung, Anschläge

def test_revolute_chain_and_coupled_joint():
    d = M([box("basis", (10, 10, 2)), box("arm", (40, 4, 2), at=(0, -2, 2)), box("finger", (10, 2, 2), at=(40, -1, 4))],
          {"joints": [{"id": "schulter", "type": "revolute", "parent": "basis", "child": "arm", "axis": "Z", "value": 90, "min": -180, "max": 180},
                      {"id": "ellbogen", "type": "revolute", "parent": "arm", "child": "finger", "origin": [40, 0, 0], "axis": "Z",
                       "coupled": {"joint": "schulter", "ratio": -1, "offset": 0}}]})
    b = op_build(d, mesh=False)
    lo, hi = bbox(b, "arm")
    assert lo == [-2, 0, 2] and hi == [2, 40, 4]
    lo, hi = bbox(b, "finger")  # Ellbogen dreht -90° zurück: Finger wieder parallel X, am Armende (0,40)
    assert lo == [0, 39, 4] and hi == [10, 41, 6]
    assert b["joints"] == {"schulter": 90, "ellbogen": -90}
    k = op_kinematics(d, {"schulter": 0})
    assert np.allclose(np.array(k["matrices"]["finger"]), np.eye(4))
    with pytest.raises(CadError):
        op_kinematics(d, {"ellbogen": 5})


def test_prismatic_limits_reported_and_value_out_of_range_rejected():
    from cadwb.core.validate import validate_semantics
    d = M([box("a", (5, 5, 5))], {"joints": [{"id": "s", "type": "prismatic", "child": "a", "axis": "X", "value": 30, "min": 0, "max": 20}]})
    with pytest.raises(CadError) as e:
        validate_semantics(parse_model(d))
    assert e.value.issues[0].code == "OUT_OF_RANGE"
    d["assembly"]["joints"][0]["value"] = 10
    k = op_kinematics(d, {"s": 25})
    assert k["stops"] and k["stops"][0]["joint"] == "s"
    assert np.allclose(np.array(k["matrices"]["a"])[:3, 3], [25, 0, 0])


# ---------------------------------------------------------------- D-03..D-06 Bewegung, Abstandskurve, Kollision, Engstelle

GUIDE = [box("fuehrung", (100, 20, 4)), box("anschlag", (4, 20, 10), at=(96, 0, 4)),
         box("buckel", (10, 4, 3), at=(45, 16, 4)), box("schlitten", (10, 10, 6), at=(0, 5, 4))]


def guide_model(end=86, pairs=None):
    mo = {"id": "hub", "joint": "lauf", "start": 0, "end": end, "steps": 43}
    if pairs:
        mo["pairs"] = pairs
    return M(GUIDE, {"joints": [{"id": "lauf", "type": "prismatic", "parent": "fuehrung", "child": "schlitten", "axis": "X",
                                 "min": 0, "max": 100, "spring": {"k": 0.5, "free": 0}}], "motions": [mo]})


def test_motion_distance_curve_narrow_point_and_return_stroke():
    r = op_motion(guide_model(), "hub")
    f = r["frames"]
    assert len(f) == 87 and f[0]["phase"] == "hin" and f[-1]["phase"] == "zurück" and f[-1]["q"] == 0
    # Paare: Schlitten gegen jedes feste Teil; Führung berührt (Abstand 0, kein Volumen) -> nur Teile mit Abstand > 0 betrachten
    assert ["schlitten", "fuehrung"] in r["pairs"] or ["fuehrung", "schlitten"] in r["pairs"]
    assert r["collisions"] == [], r["collisions"][:2]
    # Auflage in der Führung ist Dauerberührung und gehört nicht in die Abstandskurve
    assert r["contact_pairs"] == [["fuehrung", "schlitten"]]
    assert r["min"]["min_distance"] == pytest.approx(0, abs=1e-6) and r["min"]["min_pair"] == ["anschlag", "schlitten"]
    assert r["frames"][20]["min_pair"] == ["buckel", "schlitten"] and r["frames"][20]["min_distance"] == pytest.approx(1.0)
    # kleinster Abstand ist die Auflage auf der Führung (0); Buckel und Anschlag gezielt prüfen
    r2 = op_motion(guide_model(pairs=[["schlitten", "buckel"], ["schlitten", "anschlag"]]), "hub")
    d = [x["min_distance"] for x in r2["frames"][:44]]
    assert d[0] == pytest.approx(math.hypot(35, 1))  # Buckel X=45.., Y=16..20; Schlitten X=0..10, Y=5..15
    db = [next(p["distance"] for p in x["pairs"] if p["b"] == "buckel") for x in r2["frames"][:44]]
    assert min(db) == pytest.approx(1.0) and min(d) == pytest.approx(0, abs=1e-6)  # Anschlag wird am Ende berührt
    r3 = op_motion(guide_model(pairs=[["schlitten", "anschlag"]]), "hub")
    d3 = [x["min_distance"] for x in r3["frames"][:44]]
    assert d3[0] == pytest.approx(86) and d3[-1] == pytest.approx(0, abs=1e-6)
    assert r3["frames"][43]["collision"] is False   # Berührung am Anschlag ist keine Kollision
    # Federkraft als anwendbares Modell: F = 0.5 N/mm * Weg
    assert r["spring_force"][43]["force"] == pytest.approx(43.0)


def test_collision_found_on_path_and_resolution_visible():
    r = op_motion(guide_model(end=95, pairs=[["schlitten", "anschlag"]]), "hub")
    fc = r["first_collision"]
    assert fc and fc["phase"] == "hin" and fc["pair"] == ["schlitten", "anschlag"]
    assert 86 < fc["q"] <= 95 and fc["overlap"] > 0
    hit = r["frames"][fc["index"]]
    assert hit["collision"] and hit["matrices"]["schlitten"][0][3] == pytest.approx(fc["q"])
    # Rückhub enthält dieselbe Kollision (gleiche Stellung, aus Cache)
    assert any(c["phase"] == "zurück" for c in r["collisions"])


def test_narrow_point_between_two_free_end_positions():
    # Durchgang: zwei Pfosten verengen den Weg in der Mitte; Endlagen frei
    parts = [box("boden", (100, 40, 2)), box("pfosten_l", (6, 6, 10), at=(47, 4, 2)), box("pfosten_r", (6, 6, 10), at=(47, 30, 2)),
             box("wagen", (8, 12, 6), at=(0, 14, 4))]
    d = M(parts, {"joints": [{"id": "x", "type": "prismatic", "child": "wagen", "axis": "X"}],
                  "motions": [{"id": "fahrt", "joint": "x", "start": 0, "end": 90, "steps": 45, "return_stroke": False,
                               "pairs": [["wagen", "pfosten_l"], ["wagen", "pfosten_r"]]}]})
    r = op_motion(d, "fahrt")
    n = r["narrow"]
    assert n is not None and n["distance"] == pytest.approx(4.0)  # Wagen Y=14..26, Pfosten bis Y=10 bzw. ab Y=30
    assert 40 <= n["q"] <= 52 and "Engstelle" in n["message"]
    assert r["collisions"] == [] and len(r["frames"]) == 46


def test_motion_errors():
    d = M([box("a", (5, 5, 5))], {"joints": [{"id": "j", "type": "revolute", "child": "a"}],
                                   "motions": [{"id": "m", "joint": "j", "start": 0, "end": 10}]})
    with pytest.raises(CadError) as e:
        op_motion(d, "m")
    assert e.value.issues[0].code == "NO_PAIRS"
    with pytest.raises(CadError):
        op_motion(d, "gibtsnicht")


# ---------------------------------------------------------------- Befehle, Abhängigkeiten, Agent

def test_assembly_commands_dependencies_and_agent():
    m = parse_model(M([box("a", (10, 10, 10)), box("b", (5, 5, 5), at=(20, 0, 0))]))
    cmds = parse_commands([
        {"op": "set_assembly_item", "kind": "joint", "item": {"id": "j", "type": "revolute", "parent": "a", "child": "b", "axis": "Z", "min": -90, "max": 90}},
        {"op": "set_assembly_item", "kind": "instance", "item": {"id": "b_2", "part": "b", "pose": {"translation": [0, 30, 0]}}},
        {"op": "set_assembly_item", "kind": "motion", "item": {"id": "schwenk", "joint": "j", "start": -90, "end": 90}},
        {"op": "set_joint_value", "id": "j", "value": 45}])
    m2 = apply_commands(m, cmds, origin="agent")
    d = dump_model(m2)
    assert d["assembly"]["joints"][0]["value"] == 45 and d["assembly"]["motions"][0]["joint"] == "j"
    assert parse_model(d) == m2
    with pytest.raises(CadError) as e:
        apply_commands(m2, parse_commands([{"op": "remove_part", "id": "b"}]))
    assert e.value.issues[0].code == "HAS_DEPENDENTS"
    with pytest.raises(CadError) as e:
        apply_commands(m2, parse_commands([{"op": "remove_assembly_item", "kind": "joint", "id": "j"}]))
    assert "schwenk" in e.value.issues[0].message
    m3 = apply_commands(m2, parse_commands([{"op": "remove_assembly_item", "kind": "motion", "id": "schwenk"},
                                            {"op": "remove_assembly_item", "kind": "joint", "id": "j"},
                                            {"op": "remove_assembly_item", "kind": "instance", "id": "b_2"}]))
    assert dump_model(m3).get("assembly") in (None, {}) and m3.assembly.joints == []
    with pytest.raises(CadError):
        apply_commands(m2, parse_commands([{"op": "set_joint_value", "id": "j", "value": 120}]))


def test_static_collision_includes_instances():
    from cadwb.geometry.ops import op_report
    d = M([box("a", (10, 10, 10)), box("b", (5, 5, 5), at=(20, 0, 0))],
          {"instances": [{"id": "b_2", "part": "b", "pose": {"translation": [-18, 0, 0]}}]})
    rep = op_report(d)
    ids = {c["id"]: c["status"] for c in rep["checks"] if c["id"].startswith("collision")}
    assert ids.get("collision.a.b_2") == "fail"


# ------------------------------------------------------------ Leitfall 3: klemmende Führung (D-10)
def rail_model(gap=0.1, print_rot=None):
    """Schlitten 10 breit in einem Kanal; rechte Wange mit Spiel `gap`, ab X=40 eine Verengung (Grat) auf 0,1 mm."""
    parts = [box("bett", (100, 30, 3)), box("wange_l", (100, 3, 8), at=(0, 2, 3)),
             box("wange_r", (100, 3, 8), at=(0, 15 + gap, 3)), box("grat", (10, 0.4, 8), at=(40, 15 + gap - 0.4, 3)),
             box("schlitten", (10, 10, 6), at=(0, 5, 3), **({"print_pose": {"rotation": print_rot}} if print_rot else {}))]
    return M(parts, {"joints": [{"id": "lauf", "type": "prismatic", "parent": "bett", "child": "schlitten", "axis": "X", "min": 0, "max": 80}],
                     "motions": [{"id": "hub", "joint": "lauf", "start": 0, "end": 80, "steps": 40,
                                  "pairs": [["schlitten", "wange_r"], ["schlitten", "grat"]]}]})


def test_finding_separates_computed_cause_from_suspected_friction_and_layer_direction():
    from cadwb.geometry.ops import op_finding
    # Rückhub bei X=44: Grat lässt nur 0,1 mm -> berechnete Ursache (unter Toleranzgrenze)
    r = op_finding(rail_model(gap=0.5), "hub", "schlitten", 44, "zurück")
    assert r["position"]["phase"] == "zurück" and r["position"]["q"] == pytest.approx(44)
    assert r["cause_kind"] == "berechnet" and r["pair"] == ["schlitten", "grat"] and r["clearance_mm"] == pytest.approx(0.1, abs=1e-6)
    assert r["tolerance"]["min_mm"] == pytest.approx(0.2) and "Toleranzgrenze" in r["cause"]
    assert r["stroke_min"]["clearance_mm"] == pytest.approx(0.1, abs=1e-6)
    assert r["layer"]["verdict"] == "eben" and r["layer"]["part"] == "schlitten"   # liegend gedruckt: Gleiten in der Schichtebene
    # Stellung X=10: geometrisch frei (0,5 mm) -> nur Vermutung (Reibung), Engstelle des Hubs bleibt sichtbar
    r2 = op_finding(rail_model(gap=0.5), "hub", "schlitten", 10, "zurück")
    assert r2["cause_kind"] == "vermutet" and r2["clearance_mm"] == pytest.approx(0.5, abs=1e-6) and "Messung" in r2["cause"]
    assert r2["stroke_min"]["clearance_mm"] == pytest.approx(0.1, abs=1e-6) and r2["stroke_min"]["pair"] == ["schlitten", "grat"]
    # Schlitten stehend gedruckt (X wird zu Z): Gleiten quer über die Schichtkanten
    r3 = op_finding(rail_model(gap=0.5, print_rot=[0, -90, 0]), "hub", "schlitten", 10, "zurück")
    assert r3["layer"]["verdict"] == "quer", r3["layer"]
    # Eigene Toleranzgrenze aus dem Spieltest: 0,05 mm -> Grat gilt nicht mehr als berechnete Ursache
    r4 = op_finding(rail_model(gap=0.5), "hub", "schlitten", 44, "zurück", tol_min=0.05, tol_source="Spieltest 2026-12")
    assert r4["cause_kind"] == "vermutet" and r4["tolerance"]["source"] == "Spieltest 2026-12"


def test_probe_cuts_only_the_region_in_print_pose(tmp_path):
    from cadwb.geometry.ops import op_probe
    m = rail_model(gap=0.5)
    f = __import__("cadwb.geometry.ops", fromlist=["op_finding"]).op_finding(m, "hub", "schlitten", 44, "zurück")
    c = [(a + b) / 2 for a, b in zip(f["p1"], f["p2"])]
    r = op_probe(m, "hub", 44, "zurück", ["schlitten", "grat"], c, 16, str(tmp_path / "probe"), "r1", {"finding": "f1"})
    files = {b["part"]: b for b in r["bodies"]}
    assert set(files) == {"schlitten", "grat"} and r["finding"] == "f1"
    assert all((tmp_path / "probe" / b["file"]).stat().st_size > 84 for b in r["bodies"])
    # Ausschnitt kleiner als die Teile: Schlitten 10x10x6 -> höchstens 10 x 10 x 6, Grat 10 x 0,4 x 8 -> Länge auf 16 begrenzt
    assert max(files["schlitten"]["size"]) <= 10 + 1e-6 and files["grat"]["size"][0] <= 10 + 1e-6
    assert files["schlitten"]["volume"] < 600 and files["schlitten"]["volume"] > 0
    with pytest.raises(Exception):
        op_probe(m, "hub", 44, "zurück", ["wange_l"], c, 6, str(tmp_path / "leer"), "r1", {})


def test_instance_has_own_print_pose_independent_of_assembly(tmp_path):
    """E-02: Drucklage je Instanz; Montagelage bleibt, Export legt die Instanz in ihrer Drucklage ab."""
    from cadwb.geometry.export import read_binary_stl
    from cadwb.geometry.ops import op_build, op_export
    d = M([box("lasche", (30, 10, 2))], {"instances": [
        {"id": "i1", "part": "lasche", "pose": {"translation": [0, 40, 0]}, "print_pose": {"rotation": [90, 0, 0]}},
        {"id": "i2", "part": "lasche", "pose": {"translation": [0, 80, 0]}}]})
    b = op_build(d, mesh=False)
    lo, hi = bbox(b, "lasche")
    assert lo == [0, 0, 0] and hi == [30, 10, 2]
    r = op_export(d, str(tmp_path / "out"), None, ["stl", "3mf", "bom"])["manifest"]
    files = set(r["files"])
    assert {"lasche.stl", "lasche__i1.stl", "teile.3mf"} <= files and not any("i2" in f for f in files)
    _, v = read_binary_stl(tmp_path / "out" / "lasche__i1.stl")
    pts = v.reshape(-1, 3)
    size = pts.max(axis=0) - pts.min(axis=0)
    assert size == pytest.approx([30, 2, 10], abs=1e-4) and pts[:, 2].min() == pytest.approx(0, abs=1e-6)
    _, v0 = read_binary_stl(tmp_path / "out" / "lasche.stl")
    assert (v0.reshape(-1, 3).max(axis=0) - v0.reshape(-1, 3).min(axis=0)) == pytest.approx([30, 10, 2], abs=1e-4)
    assert len(r["threemf"]["objects"]) == 2
    bom = next(f for f in r["files"] if "stueckliste" in f.lower() or f.endswith(".csv"))
    txt = (tmp_path / "out" / bom).read_text(encoding="utf-8-sig")
    assert any(";3;" in ln or ",3," in ln for ln in txt.splitlines() if "lasche" in ln.lower()), txt  # Anzahl 3 (Teil + 2 Instanzen)


def test_print_analyses_carry_instance_and_print_transform():
    """ARCH-11: Schnellprüfung und Engine-Eingabe führen Instanzen mit eigener Drucklage samt Drucktransformation."""
    from cadwb.geometry.ops import op_printcheck, op_print_stl
    d = M([box("lasche", (30, 10, 2))], {"instances": [
        {"id": "i1", "part": "lasche", "pose": {"translation": [0, 40, 0]}, "print_pose": {"rotation": [90, 0, 0]}},
        {"id": "i2", "part": "lasche", "pose": {"translation": [0, 80, 0]}}]})
    pc = op_printcheck(d, threshold_deg=45)
    assert set(pc["parts"]) == {"lasche", "i1"} and pc["revision"]
    a, b = pc["parts"]["lasche"], pc["parts"]["i1"]
    assert a["instance"] is None and b["instance"] == "i1" and b["part"] == "lasche"
    assert a["print_matrix"] != b["print_matrix"]
    assert b["print_size"] == pytest.approx([30, 2, 10], abs=1e-3) and a["print_size"] == pytest.approx([30, 10, 2], abs=1e-3)
    import tempfile
    with tempfile.TemporaryDirectory() as t:
        r = op_print_stl(d, out_dir=t, parts=["lasche"])
        assert [f["id"] for f in r["files"]] == ["lasche"]
        r = op_print_stl(d, out_dir=t, parts=None)
        assert {f["id"]: f["instance"] for f in r["files"]} == {"lasche": None, "i1": "i1"} and r["revision"]
