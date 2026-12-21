"""Die Stufen sind allgemein, nicht für ein Beispiel gebaut: zwei andersartige Teile mit denselben Werkzeugen
(Bausteine, ausführbare Prüfungen, Drucklage nach Lastfall). Der Kugelschreiber liegt unter Nachweise/stufen."""
from cadwb.core.bausteine import expand
from cadwb.core.commands import apply_commands, parse_commands
from cadwb.core.model import dump_model, parse_model
from cadwb.geometry.ops import op_build, op_orient, op_report

RULES = {"spiel_press": 0.1, "spiel_gleit": 0.2, "spiel_lose": 0.3, "dehnung_zul": 4.0, "material": "PETG"}
EMPTY = {"schema_version": 1, "units": "mm", "parameters": {}, "parts": []}
LIMITS = {"area": [[0, 0], [256, 0], [256, 256], [0, 256]], "height": 256.0, "source": "Test"}


def build(cmds, tests):
    m = parse_model(EMPTY)
    out, notes = expand(cmds, m, RULES)
    md = dump_model(apply_commands(m, parse_commands(out), "agent"))
    b = op_build(md, mesh=False)
    assert all(p["ok"] for p in b["parts"].values()), b["errors"]
    rep = op_report(md, tests=tests)
    return md, notes, {c["test"]: c for c in rep["checks"] if c.get("test")}, rep


def test_schraubdose_mit_deckel():
    cmds = [
        {"op": "add_parameter", "id": "wand", "parameter": {"value": 2.4, "kind": "wall", "label": "Wand"}},
        {"op": "add_part", "part": {"id": "dose", "label": "Dose", "features": [
            {"id": "k", "op": "cylinder", "diameter": 40, "height": 30},
            {"id": "innen", "op": "cut_cylinder", "diameter": "30 - 2*3.5 - 2*wand + 2.2", "height": 38, "at": [0, 0, "wand"]}]}},
        {"op": "baustein", "typ": "gewinde", "part": "dose", "id": "hals", "art": "aussen", "d": 30, "laenge": 10.5, "at": [0, 0, 30]},
        {"op": "add_feature", "part": "dose", "feature": {"id": "hals_innen", "op": "cut_cylinder", "diameter": "30 - 2*3.5 - 2*wand + 2.2", "height": 12, "at": [0, 0, 29]}},
        {"op": "add_part", "part": {"id": "deckel", "label": "Deckel", "features": [
            {"id": "k", "op": "cylinder", "diameter": 40, "height": 13, "at": [0, 0, 30]}]}},
        {"op": "baustein", "typ": "gewinde", "part": "deckel", "id": "gew", "art": "innen", "d": 30, "laenge": 10.5, "at": [0, 0, 30]},
    ]
    tests = [{"id": "frei", "label": "Deckel schraubt ohne Durchdringung", "type": "kollisionsfrei"},
             {"id": "flanke", "label": "Flankenspiel", "type": "abstand", "a": "dose", "b": "deckel", "min": 0.0, "max": 0.3},
             {"id": "hoehe", "label": "Gesamthöhe Dose 40,5", "type": "mass", "teil": "dose", "was": "z", "min": 40.5, "max": 40.5},
             {"id": "hohl", "label": "Dose ist hohl", "type": "punkt", "teil": "dose", "punkt": [0, 0, 20], "material": False},
             {"id": "boden", "label": "Boden geschlossen", "type": "punkt", "teil": "dose", "punkt": [0, 0, 1], "material": True},
             {"id": "decke", "label": "Deckel oben geschlossen", "type": "punkt", "teil": "deckel", "punkt": [0, 0, 42], "material": True}]
    md, notes, t, rep = build(cmds, tests)
    assert all(c["status"] == "pass" for c in t.values()), {k: (v["status"], v.get("message")) for k, v in t.items()}
    assert rep["blocking"] == []
    f = next(x for x in md["parts"][0]["features"] if x["id"] == "hals")
    assert f["op"] == "add_thread" and f["pitch"] == 3.5 and f["clearance"] == 0.1


def test_kabelhalter_mit_clip_und_haken_wird_nach_last_ausgerichtet():
    cmds = [
        {"op": "add_part", "part": {"id": "halter", "label": "Kabelhalter", "features": [
            {"id": "platte", "op": "box", "size": [30, 20, 3], "at": [-15, -10, 0]}]}},
        {"op": "add_feature", "part": "halter", "feature": {"id": "steg", "op": "add_box", "size": [6, 20, 6], "at": [-3, -10, 3]}},
        {"op": "baustein", "typ": "clip", "part": "halter", "id": "clip", "d": 7, "wand": 1.8, "breite": 20, "at": [0, -10, 13.5], "axis": "Y", "seite": "+Z"},
        {"op": "baustein", "typ": "schnapphaken", "part": "halter", "id": "haken", "at": [15, 0, 3], "richtung": "+Z", "nase": "+X",
         "laenge": 16, "dicke": 1.6, "breite": 8, "hinterschnitt": 1.0},
        {"op": "add_feature", "part": "halter", "feature": {"id": "loch", "op": "hole", "diameter": 3.4, "at": [-10, 0, 3], "direction": "-Z", "through": True}},
    ]
    tests = [{"id": "kabel", "label": "Kabelraum frei", "type": "punkt", "teil": "halter", "punkt": [0, 0, 13.5], "material": False},
             {"id": "auf", "label": "Clip oben offen", "type": "punkt", "teil": "halter", "punkt": [0, 0, 18.5], "material": False},
             {"id": "nase", "label": "Hakennase steht vor", "type": "mass", "teil": "halter", "was": "x", "min": 30.9, "max": 31.1},
             {"id": "loch", "label": "Schraubenloch frei", "type": "punkt", "teil": "halter", "punkt": [-10, 0, 1.5], "material": False}]
    md, notes, t, rep = build(cmds, tests)
    assert all(c["status"] == "pass" for c in t.values()), {k: (v["status"], v.get("message")) for k, v in t.items()}
    assert any("in Ordnung" in n for n in notes) and any("federt beim Einschnappen" in n for n in notes)
    loads = md["parts"][0]["loads"]
    assert {(x.get("kind", "biegung"), x["axis"]) for x in loads} == {("biegung", "Z")}      # Clipflanken und Hakenbalken biegen entlang Z
    o = op_orient(md, "halter", threshold_deg=30.0, limits=LIMITS)
    best, cur = o["rows"][o["ranking"][0]], next(r for r in o["rows"] if r["current"])
    assert cur["festigkeit"]["rows"][0]["urteil"] == "schwach"        # stehend gedruckt brechen Haken und Clip an den Schichten
    assert best["festigkeit"]["rows"][0]["urteil"] == "fest" and not best["current"]
