"""Stufe 1: Konstruktionsbausteine werden zu gewöhnlichen Befehlen und ergeben gültige, geprüfte Geometrie."""
import pytest

from cadwb.core.bausteine import DOC, expand
from cadwb.core.commands import apply_commands, parse_commands
from cadwb.core.errors import CadError
from cadwb.core.model import dump_model, parse_model
from cadwb.geometry.ops import op_build, op_report

BASE = {"schema_version": 1, "units": "mm", "parameters": {}, "parts": [
    {"id": "wand", "label": "Wand", "features": [{"id": "k", "op": "box", "size": [40, 4, 30], "at": [0, 0, 0]}]}]}
RULES = {"spiel_press": 0.1, "spiel_gleit": 0.2, "spiel_lose": 0.3, "dehnung_zul": 2.0, "material": "PLA"}


def run(cmds, rules=RULES, tests=None, base=BASE):
    m = parse_model(base)
    out, notes = expand(cmds, m, rules)
    assert all(c["op"] != "baustein" for c in out)
    new = apply_commands(m, parse_commands(out), "agent")       # Agent darf alles, was Bausteine erzeugen
    md = dump_model(new)
    b = op_build(md, mesh=False)
    assert all(p["ok"] for p in b["parts"].values()), b["errors"]
    t = {c["test"]: c for c in op_report(md, tests=tests or [])["checks"] if c.get("test")}
    return md, b, notes, t


def test_passung_uses_rule_clearance_as_parameter():
    md, b, notes, t = run([
        {"op": "baustein", "typ": "passung", "part": "wand", "id": "loch", "art": "bohrung", "d": 6, "laenge": 4, "at": [10, 0, 15], "axis": "Y"},
        {"op": "add_part", "part": {"id": "stift", "label": "Stift", "features": [{"id": "k", "op": "cylinder", "diameter": 9, "height": 2, "at": [10, -2, 15], "axis": "Y"}]}},
        {"op": "baustein", "typ": "passung", "part": "stift", "id": "zapfen", "art": "zapfen", "d": 6, "laenge": 4, "at": [10, 0, 15], "axis": "Y"}],
        tests=[{"id": "spiel", "label": "Spiel 0,4 im Durchmesser", "type": "abstand", "a": "wand", "b": "stift", "min": 0, "max": 0.01},
               {"id": "frei", "label": "frei", "type": "kollisionsfrei"}])
    assert md["parameters"]["spiel_gleit"]["value"] == 0.2 and md["parameters"]["spiel_gleit"]["kind"] == "clearance"
    f = next(x for x in md["parts"][0]["features"] if x["id"] == "loch")
    assert f["diameter"] == {"add": [6, {"mul": [2, {"ref": "spiel_gleit"}]}]}
    assert t["frei"]["status"] == "pass" and any("Konstruktionsregeln" in n for n in notes)
    # Ohne Regel und ohne Angabe wird nichts angenommen
    with pytest.raises(CadError) as e:
        run([{"op": "baustein", "typ": "passung", "part": "wand", "id": "loch", "art": "bohrung", "d": 6, "laenge": 4}], rules={})
    assert e.value.code == "PROFILE_MISSING"


def test_schnapphaken_strain_and_load_case():
    cmd = {"op": "baustein", "typ": "schnapphaken", "part": "wand", "id": "haken", "at": [20, 4, 30], "richtung": "+Z", "nase": "+Y",
           "laenge": 14, "dicke": 1.6, "breite": 6, "hinterschnitt": 1.2}
    md, b, notes, t = run([cmd], tests=[
        {"id": "nase", "label": "Nase steht 1,2 vor", "type": "punkt", "teil": "wand", "punkt": [20, 5.0, 41.8], "material": True},
        {"id": "luft", "label": "unter der Nase frei", "type": "punkt", "teil": "wand", "punkt": [20, 5.0, 38], "material": False},
        {"id": "hoch", "label": "Höhe 44", "type": "mass", "teil": "wand", "was": "z", "min": 44, "max": 44}])
    assert all(x["status"] == "pass" for x in t.values()), t
    assert md["parts"][0]["loads"] == [{"axis": "Z", "note": "Schnapphaken haken: Balken biegt"}]
    assert any("ZU STEIF" in n for n in notes)                       # 1,5·1,2·1,6/11,6² = 2,1 % > 2 % (PLA)
    md, b, notes, t = run([{**cmd, "laenge": 20}])
    assert any("in Ordnung" in n for n in notes)
    with pytest.raises(CadError):
        run([{**cmd, "nase": "+Z"}])


def test_clip_rastnase_federsitz():
    md, b, notes, t = run([
        {"op": "add_part", "part": {"id": "clip", "label": "Clip", "features": []}} if False else
        {"op": "add_part", "part": {"id": "clip", "label": "Clip", "features": [{"id": "fuss", "op": "box", "size": [16, 3, 10], "at": [-8, -9, 0]}]}},
        {"op": "baustein", "typ": "clip", "part": "clip", "id": "c", "d": 8, "wand": 2, "breite": 10, "at": [0, 0, 0], "axis": "Z", "seite": "+Y"},
        {"op": "baustein", "typ": "rastnase", "part": "wand", "id": "rast", "at": [30, 4, 15], "nase": "+Y", "gleit": "Z", "hoehe": 0.8, "laenge": 4, "breite": 5},
        {"op": "baustein", "typ": "federsitz", "part": "wand", "id": "fs", "feder_aussen": 5, "feder_innen": 3.6, "tiefe": 3, "at": [8, 0, 8], "axis": "Y"}],
        tests=[{"id": "stab", "label": "Stabmitte frei", "type": "punkt", "teil": "clip", "punkt": [0, 0, 5], "material": False},
               {"id": "offen", "label": "Öffnung frei", "type": "punkt", "teil": "clip", "punkt": [0, 5.5, 5], "material": False},
               {"id": "flanke", "label": "Flanke massiv", "type": "punkt", "teil": "clip", "punkt": [5.2, 0, 5], "material": True},
               {"id": "rast", "label": "Rastnase 0,8 hoch", "type": "mass", "teil": "wand", "was": "y", "min": 4.8, "max": 4.8},
               {"id": "tasche", "label": "Tasche frei", "type": "punkt", "teil": "wand", "punkt": [10.5, 1, 8], "material": False},
               {"id": "dorn", "label": "Dorn steht", "type": "punkt", "teil": "wand", "punkt": [8, 2.5, 8], "material": True}])
    assert all(x["status"] == "pass" for x in t.values()), t
    assert any("federt beim Einschnappen" in n for n in notes)


def test_gewinde_pair_and_docs():
    md, b, notes, t = run([
        {"op": "add_part", "part": {"id": "kappe", "label": "Kappe", "features": [{"id": "k", "op": "cylinder", "diameter": 18, "height": 8, "at": [0, 0, 0]}]}},
        {"op": "baustein", "typ": "gewinde", "part": "kappe", "id": "g", "art": "innen", "d": 12, "laenge": 6, "at": [0, 0, 0]},
        {"op": "add_part", "part": {"id": "stutzen", "label": "Stutzen", "features": [{"id": "k", "op": "cylinder", "diameter": 18, "height": 3, "at": [0, 0, -3]}]}},
        {"op": "baustein", "typ": "gewinde", "part": "stutzen", "id": "g", "art": "aussen", "d": 12, "laenge": 6, "at": [0, 0, 0]}],
        tests=[{"id": "frei", "label": "Gewinde greift frei", "type": "kollisionsfrei", "a": "kappe", "b": "stutzen"},
               {"id": "eng", "label": "Flanken nah", "type": "abstand", "a": "kappe", "b": "stutzen", "min": 0, "max": 0.3}])
    assert t["frei"]["status"] == "pass" and t["eng"]["status"] == "pass", t
    f = next(x for x in md["parts"][1]["features"] if x["id"] == "g")
    assert f["op"] == "cut_thread" and f["pitch"] == 1.75 and f["clearance"] == 0.1
    with pytest.raises(CadError):
        run([{"op": "baustein", "typ": "gewinde", "part": "wand", "id": "g", "art": "aussen", "d": 7, "laenge": 6}])
    assert set(DOC) == {"passung", "federsitz", "clip", "schnapphaken", "rastnase", "gewinde"}
