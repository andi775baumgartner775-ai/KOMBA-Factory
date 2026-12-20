"""Stufe 2: ausführbare Prüfungen an Geometrie, Bewegung und Druck."""
import pytest

from cadwb.core.commands import apply_commands, parse_commands
from cadwb.core.errors import CadError
from cadwb.core.model import dump_model, parse_model
from cadwb.geometry.ops import op_report

BASE = {"schema_version": 1, "units": "mm", "parameters": {"spiel": {"value": 0.3}}, "parts": [
    {"id": "fuehrung", "label": "Führung", "features": [
        {"id": "k", "op": "box", "size": [40, 20, 10], "at": [0, 0, 0]},
        {"id": "nut", "op": "cut_box", "size": [40, {"add": [10, {"mul": [2, {"ref": "spiel"}]}]}, 6],
         "at": [0, {"sub": [5, {"ref": "spiel"}]}, 4]}]},
    {"id": "schieber", "label": "Schieber", "features": [{"id": "k", "op": "box", "size": [12, 10, 5], "at": [2, 5, 4.2]}]},
    {"id": "anschlag", "label": "Anschlag", "features": [{"id": "k", "op": "box", "size": [3, 20, 8], "at": [37, 0, 10]}]}],
    "assembly": {"joints": [{"id": "schub", "type": "prismatic", "child": "schieber", "axis": "X", "min": 0, "max": 24}]}}


def rep(tests, data=BASE):
    r = op_report(data, tests=tests)
    return {c["test"]: c for c in r["checks"] if c["id"].startswith("test.")}, r


def test_distance_overhang_measure_point():
    t, _ = rep([
        {"id": "spiel_seite", "label": "Seitenspiel", "type": "abstand", "a": "fuehrung", "b": "schieber", "min": 0.15, "max": 0.35},
        {"id": "zu_eng", "label": "zu enges Spiel verlangt", "type": "abstand", "a": "fuehrung", "b": "schieber", "max": 0.1},
        {"id": "ragt", "label": "Schieber ragt nach oben heraus", "type": "ueberstand", "a": "schieber", "b": "fuehrung", "achse": "Z", "max": 0},
        {"id": "ende", "label": "Schieber am Ende 2 mm vor Kante", "type": "ueberstand", "a": "schieber", "b": "fuehrung", "achse": "X",
         "bei": {"schub": 24}, "min": -2.01, "max": -1.99},
        {"id": "breite", "label": "Führung 40 lang", "type": "mass", "teil": "fuehrung", "was": "x", "min": 40, "max": 40},
        {"id": "nut_frei", "label": "Nut ist frei", "type": "punkt", "teil": "fuehrung", "punkt": [20, 10, 8], "material": False},
        {"id": "boden", "label": "Boden massiv", "type": "punkt", "teil": "fuehrung", "punkt": [20, 10, 2], "material": True},
    ])
    assert t["spiel_seite"]["status"] == "pass" and abs(t["spiel_seite"]["value"] - 0.2) < 1e-6    # 4,2 − 4,0 unten
    assert t["zu_eng"]["status"] == "fail" and t["zu_eng"]["blocking"]
    assert t["ragt"]["status"] == "pass" and abs(t["ragt"]["value"] + 0.8) < 1e-6
    assert t["ende"]["status"] == "pass"
    assert t["breite"]["status"] == "pass" and t["nut_frei"]["status"] == "pass" and t["boden"]["status"] == "pass"


def test_motion_collision_and_stroke():
    t, r = rep([
        {"id": "weg", "label": "Schieber läuft frei", "type": "kollisionsfrei", "gelenk": "schub", "von": 0, "bis": 24},
        {"id": "hub", "label": "Hub mindestens 20", "type": "hub", "gelenk": "schub", "min": 20},
        {"id": "hub_gross", "label": "Hub mindestens 30 (weich)", "type": "hub", "gelenk": "schub", "min": 30, "hard": False},
    ])
    assert t["weg"]["status"] == "pass" and t["hub"]["status"] == "pass" and t["hub"]["value"] == 24
    assert t["hub_gross"]["status"] == "warn" and "blocking" not in t["hub_gross"]
    assert r["blocking"] == []
    # Schieber höher: stößt am Ende gegen den Anschlag -> Kollision mit Stellung
    hi = parse_model(BASE)
    hi = apply_commands(hi, parse_commands([{"op": "update_feature", "part": "schieber", "id": "k", "set": {"size": [12, 10, 9]}}]))
    t, r = rep([{"id": "weg", "label": "frei", "type": "kollisionsfrei", "gelenk": "schub", "von": 0, "bis": 24, "schritte": 24}], dump_model(hi))
    assert t["weg"]["status"] == "fail" and t["weg"]["collision"]["b"] == "anschlag" and 22 < t["weg"]["collision"]["q"] <= 24
    assert r["blocking"] == ["test.weg"]


def test_stored_tests_run_in_report_and_agents_cannot_change_them():
    m = parse_model(BASE)
    cmd = [{"op": "set_test", "test": {"id": "spiel", "label": "Seitenspiel", "type": "abstand", "a": "fuehrung", "b": "schieber", "min": 0.15}}]
    with pytest.raises(CadError) as e:
        apply_commands(m, parse_commands(cmd), "agent")
    assert e.value.code == "FORBIDDEN_FOR_AGENT"
    m2 = apply_commands(m, parse_commands(cmd))
    t, _ = rep(None, dump_model(m2))
    assert t["spiel"]["status"] == "pass"
    # Parameteränderung bricht die gespeicherte Prüfung -> blockiert
    m3 = apply_commands(m2, parse_commands([{"op": "update_feature", "part": "schieber", "id": "k", "set": {"at": [2, 5, 4.05]}}]))
    t, r = rep(None, dump_model(m3))
    assert t["spiel"]["status"] == "fail" and "test.spiel" in r["blocking"]
    m4 = apply_commands(m2, parse_commands([{"op": "remove_test", "id": "spiel"}]))
    assert dump_model(m4).get("tests") in (None, [])


def test_errors_are_reported_not_raised():
    t, _ = rep([{"id": "x", "label": "unbekanntes Teil", "type": "abstand", "a": "fuehrung", "b": "gibtsnicht", "min": 1},
                {"id": "d", "label": "Überhang ohne Profil", "type": "druck", "teil": "fuehrung", "was": "ueberhang", "max": 10},
                {"id": "a", "label": "Auflage", "type": "druck", "teil": "fuehrung", "was": "auflage", "min": 700}])
    assert t["x"]["status"] == "error" and t["d"]["status"] == "unknown"
    assert t["a"]["status"] == "pass" and abs(t["a"]["value"] - 800) < 1
    with pytest.raises(CadError):
        rep([{"id": "x", "label": "ohne Grenzwert", "type": "abstand", "a": "fuehrung", "b": "schieber"}])
