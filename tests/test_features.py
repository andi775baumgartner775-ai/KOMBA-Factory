"""A-07 bis A-11, A-16: Senkung, gekrümmte Kanten, Wandung, Muster, Spiegeln, Sweep, Loft, Unterdrücken, Rücksprung."""
import math

import numpy as np

import pytest

from cadwb.core.errors import CadError
from cadwb.core.model import dump_model, parse_model
from cadwb.core.validate import validate_semantics
from cadwb.geometry.build import build_model, selector_for_edge

BOX = {"id": "b", "op": "box", "size": [40, 30, 20]}
V_BOX = 40 * 30 * 20


def build(features, params=None):
    m = parse_model({"schema_version": 1, "units": "mm", "parameters": params or {},
                     "parts": [{"id": "t", "label": "Teil", "features": features}]})
    # Rundlauf durch die Dateiform: nichts geht verloren
    m2 = parse_model(dump_model(m))
    assert dump_model(m2) == dump_model(m)
    env = validate_semantics(m2)
    return build_model(m2, "r", env).parts["t"]


def vol(features, params=None):
    pb = build(features, params)
    assert pb.solid is not None, pb.error
    return pb.solid.volume


def L(i, a, b, **k):
    return {"id": i, "type": "line", "p1": list(a), "p2": list(b), **k}


# ---------------------------------------------------------------- A-09 Senkung

def test_counterbore_and_countersink_exact():
    cb = {"id": "h", "op": "hole", "diameter": 4, "at": [20, 15, 20], "through": True,
          "sink": "counterbore", "sink_diameter": 8, "sink_depth": 3}
    assert vol([BOX, cb]) == pytest.approx(V_BOX - math.pi * 4 * 20 - math.pi * 12 * 3, rel=1e-9)
    cs = {"id": "h", "op": "hole", "diameter": 4, "at": [20, 15, 20], "through": True, "sink": "countersink", "sink_diameter": 8}
    h = 2.0  # 90°: Tiefe = (8 - 4) / 2
    frustum = math.pi * h / 3 * (16 + 8 + 4)
    assert vol([BOX, cs]) == pytest.approx(V_BOX - math.pi * 4 * 20 - (frustum - math.pi * 4 * h), rel=1e-9)
    # Blindbohrung von unten nach oben mit Senkbohrung an der Unterseite
    up = {"id": "h", "op": "hole", "diameter": 4, "at": [20, 15, 0], "direction": "+Z", "depth": 10,
          "sink": "counterbore", "sink_diameter": 8, "sink_depth": 3}
    assert vol([BOX, up]) == pytest.approx(V_BOX - math.pi * 4 * 10 - math.pi * 12 * 3, rel=1e-9)


@pytest.mark.parametrize("bad,needle", [
    ({"sink": "counterbore", "sink_diameter": 3, "sink_depth": 3}, "größer als die Bohrung"),
    ({"sink": "counterbore", "sink_diameter": 8, "sink_depth": 25}, "kleiner als die Bohrtiefe"),
    ({"sink": "countersink", "sink_diameter": 8, "sink_angle": 170}, "Senkwinkel"),
])
def test_sink_errors(bad, needle):
    pb = build([BOX, {"id": "h", "op": "hole", "diameter": 4, "at": [20, 15, 20], "through": True, **bad}])
    assert pb.solid is None and needle in pb.error[0]["message"]


def test_sink_schema_rules():
    with pytest.raises(CadError):
        parse_model({"schema_version": 1, "units": "mm", "parameters": {}, "parts": [{"id": "t", "label": "T", "features": [
            BOX, {"id": "h", "op": "hole", "diameter": 4, "at": [1, 1, 20], "through": True, "sink_diameter": 8}]}]})


# ---------------------------------------------------------------- A-10 gekrümmte Kanten

def test_fillet_and_chamfer_on_circular_edge():
    cyl = {"id": "c", "op": "cylinder", "diameter": 20, "height": 10}
    f = {"id": "f", "op": "fillet", "size": 2, "edges": {"type": "circle", "parallel": "Z", "at": {"z": "max"}}}
    # Guldin: Querschnitt f²(1 − π/4), Schwerpunkt im Abstand (10 − 3π)/(12 − 3π)·f von der Kante
    a = 4 * (1 - math.pi / 4)
    xc = (10 - 3 * math.pi) / (12 - 3 * math.pi) * 2
    assert vol([cyl, f]) == pytest.approx(math.pi * 100 * 10 - 2 * math.pi * (10 - xc) * a, rel=1e-6)
    ch = {"id": "f", "op": "chamfer", "size": 1, "edges": {"type": "circle", "parallel": "Z", "at": {"z": "min"}, "radius": 10}}
    assert vol([cyl, ch]) == pytest.approx(math.pi * 100 * 10 - 2 * math.pi * (10 - 1 / 3) * 0.5, rel=1e-6)


def test_circle_edge_of_hole_selected_from_viewer_and_ambiguity():
    feats = [BOX, {"id": "h", "op": "hole", "diameter": 6, "at": [20, 15, 20], "through": True}]
    pb = build(feats)
    idx = next(i for i, e in enumerate(pb.solid.edges()) if e.geom_type.name == "CIRCLE" and e.arc_center.Z > 19)
    sel = selector_for_edge(pb.solid, idx)
    assert sel["type"] == "circle" and sel["parallel"] == "Z" and sel["radius"] == 3 and sel["at"]["z"] == "max"
    v = vol(feats + [{"id": "f", "op": "chamfer", "size": 1, "edges": sel}])
    assert v < V_BOX - math.pi * 9 * 20
    # ohne Höhe ist die Auswahl mehrdeutig (oben und unten): klarer Fehler statt Raten
    pb = build(feats + [{"id": "f", "op": "chamfer", "size": 1, "edges": {"type": "circle", "parallel": "Z", "radius": 3}}])
    assert pb.error[0]["code"] == "REFERENCE_UNRESOLVED" and "trifft 2" in pb.error[0]["message"]


# ---------------------------------------------------------------- A-08 Wandung

def test_shell_open_top_inside_and_outside():
    assert vol([BOX, {"id": "s", "op": "shell", "thickness": 2, "open": [{"normal": "+Z", "at": "max"}]}]) == \
        pytest.approx(V_BOX - 36 * 26 * 18, rel=1e-9)
    # geschlossener Hohlkörper
    assert vol([BOX, {"id": "s", "op": "shell", "thickness": 2}]) == pytest.approx(V_BOX - 36 * 26 * 16, rel=1e-9)
    # nach außen: Volumen wächst, Innenraum bleibt der alte Quader
    pb = build([BOX, {"id": "s", "op": "shell", "thickness": 2, "side": "outside", "open": [{"normal": "+Z"}]}])
    bb = pb.solid.bounding_box()
    assert round(bb.size.X, 6) == 44 and round(bb.size.Z, 6) == 22


def test_shell_errors_and_parameter():
    pb = build([BOX, {"id": "s", "op": "shell", "thickness": 2, "open": [{"normal": "+Z", "at": 5}]}])
    assert pb.error[0]["code"] == "REFERENCE_UNRESOLVED"
    assert vol([BOX, {"id": "s", "op": "shell", "thickness": {"ref": "wand"}, "open": [{"normal": "+Z"}]}],
               {"wand": {"value": 1.5}}) == pytest.approx(V_BOX - 37 * 27 * 18.5, rel=1e-9)


# ---------------------------------------------------------------- A-11 Muster und Spiegeln

def test_linear_pattern_two_directions():
    h = {"id": "h", "op": "hole", "diameter": 3, "at": [5, 5, 20], "through": True}
    p = {"id": "p", "op": "pattern", "features": ["h"], "kind": "linear", "count": 4, "direction": "+X", "spacing": 10,
         "direction2": "+Y", "count2": 2, "spacing2": 20}
    assert vol([BOX, h, p]) == pytest.approx(V_BOX - 8 * math.pi * 2.25 * 20, rel=1e-9)


def test_circular_pattern_full_and_partial():
    c = {"id": "c", "op": "cylinder", "diameter": 40, "height": 5}
    h = {"id": "h", "op": "hole", "diameter": 4, "at": [15, 0, 5], "through": True}
    full = vol([c, h, {"id": "p", "op": "pattern", "features": ["h"], "kind": "circular", "count": 6, "axis": "Z"}])
    assert full == pytest.approx(math.pi * 400 * 5 - 6 * math.pi * 4 * 5, rel=1e-9)
    pb = build([c, h, {"id": "p", "op": "pattern", "features": ["h"], "kind": "circular", "count": 3, "axis": "Z", "angle": 90}])
    # Endexemplar liegt bei 90°: Bohrung bei (0, 15)
    from build123d import Vector
    assert not pb.solid.is_inside(Vector(0, 15, 2.5)) and pb.solid.is_inside(Vector(0, -15, 2.5))


def test_pattern_of_sketch_cut_and_count_parameter():
    sk = {"plane": {"base": "XY", "face": {"normal": "+Z", "at": "max"}},
          "entities": [{"id": "k", "type": "circle", "center": [5, 15], "r": 2}], "constraints": []}
    cut = {"id": "t", "op": "cut_extrude", "distance": 4, "direction": "reverse", "sketch": sk}
    p = {"id": "p", "op": "pattern", "features": ["t"], "kind": "linear", "count": {"ref": "n"}, "direction": "+X", "spacing": 7.5}
    assert vol([BOX, cut, p], {"n": {"value": 5}}) == pytest.approx(V_BOX - 5 * math.pi * 4 * 4, rel=1e-9)


def test_mirror_body_and_features():
    assert vol([BOX, {"id": "m", "op": "mirror", "plane": {"base": "YZ"}}]) == pytest.approx(2 * V_BOX, rel=1e-12)
    h = {"id": "h", "op": "hole", "diameter": 4, "at": [5, 15, 20], "through": True}
    pb = build([BOX, h, {"id": "m", "op": "mirror", "plane": {"base": "YZ", "offset": 20}, "features": ["h"]}])
    from build123d import Vector
    assert pb.solid.volume == pytest.approx(V_BOX - 2 * math.pi * 4 * 20, rel=1e-9)
    assert not pb.solid.is_inside(Vector(35, 15, 10))
    # gespiegelter Körper ohne Berührung: zwei Körper, klarer Fehler
    pb = build([BOX, {"id": "m", "op": "mirror", "plane": {"base": "YZ", "offset": -5}}])
    assert pb.error[0]["code"] == "GEOMETRY_INVALID" and "getrennte" in pb.error[0]["message"]


@pytest.mark.parametrize("feat,needle", [
    ({"id": "p", "op": "pattern", "features": ["b"], "kind": "linear", "count": 2, "direction": "+X", "spacing": 50}, "Startkörper"),
    ({"id": "p", "op": "pattern", "features": ["h"], "kind": "linear", "count": 2.5, "direction": "+X", "spacing": 5}, "ganze Zahl"),
])
def test_pattern_errors(feat, needle):
    h = {"id": "h", "op": "hole", "diameter": 3, "at": [5, 5, 20], "through": True}
    pb = build([BOX, h, feat])
    assert pb.solid is None and needle in pb.error[0]["message"]


def test_pattern_reference_must_be_earlier():
    with pytest.raises(CadError) as e:
        parse_model({"schema_version": 1, "units": "mm", "parameters": {}, "parts": [{"id": "t", "label": "T", "features": [
            BOX, {"id": "p", "op": "pattern", "features": ["h"], "kind": "linear", "count": 2, "direction": "+X", "spacing": 5},
            {"id": "h", "op": "hole", "diameter": 3, "at": [5, 5, 20], "through": True}]}]})
    assert "früherer Schritt" in str(e.value.issues[0].message)


# ---------------------------------------------------------------- A-07 Sweep und Loft

def test_sweep_circle_along_path_with_arc():
    prof = {"plane": {"base": "YZ"}, "entities": [{"id": "c", "type": "circle", "center": [0, 0], "r": 2}], "constraints": []}
    path = {"plane": {"base": "XY"}, "entities": [
        L("a", (0, 0), (30, 0)), {"id": "g", "type": "arc", "center": [30, 10], "start": [30, 0], "end": [40, 10]},
        L("b", (40, 10), (40, 30))], "constraints": []}
    assert vol([{"id": "s", "op": "sweep", "sketch": prof, "path": path}]) == \
        pytest.approx(math.pi * 4 * (30 + 20 + math.pi * 10 / 2), rel=1e-6)


def test_loft_ruled_pyramid_frustum_and_cut_loft():
    def sq(z, a):
        return {"plane": {"base": "XY", "offset": z}, "entities": [
            L("l1", (-a, -a), (a, -a)), L("l2", (a, -a), (a, a)), L("l3", (a, a), (-a, a)), L("l4", (-a, a), (-a, -a))],
            "constraints": []}
    assert vol([{"id": "l", "op": "loft", "sections": [sq(0, 10), sq(20, 5)], "ruled": True}]) == \
        pytest.approx(20 / 3 * (400 + 100 + 200), rel=1e-9)
    base = {"id": "b", "op": "box", "size": [40, 40, 20], "at": [-20, -20, 0]}
    cut = {"id": "c", "op": "cut_loft", "sections": [sq(10, 5), sq(21, 8)], "ruled": True}
    v = vol([base, cut])
    # Schnitt bis z=20 (von 10 bis 21 linear 5→8 Halbkante): Kegelstumpf-Prismatoid bis z=20
    a20 = 5 + 3 * 10 / 11
    cutv = 10 / 3 * ((2 * 5) ** 2 + (2 * a20) ** 2 + (2 * 5) * (2 * a20))
    assert v == pytest.approx(40 * 40 * 20 - cutv, rel=1e-6)


def test_loft_section_with_hole_rejected():
    ring = {"plane": {"base": "XY"}, "entities": [{"id": "a", "type": "circle", "center": [0, 0], "r": 5},
                                                  {"id": "b", "type": "circle", "center": [0, 0], "r": 2}], "constraints": []}
    top = {"plane": {"base": "XY", "offset": 10}, "entities": [{"id": "a", "type": "circle", "center": [0, 0], "r": 3}],
           "constraints": []}
    pb = build([{"id": "l", "op": "loft", "sections": [ring, top]}])
    assert pb.error[0]["code"] == "SKETCH_PROFILE" and "ohne Loch" in pb.error[0]["message"]


# ---------------------------------------------------------------- A-16 Zeitachse

def test_suppress_and_rollback():
    h1 = {"id": "h1", "op": "hole", "diameter": 4, "at": [10, 15, 20], "through": True}
    h2 = {"id": "h2", "op": "hole", "diameter": 4, "at": [30, 15, 20], "through": True}
    one = math.pi * 4 * 20
    assert vol([BOX, h1, h2]) == pytest.approx(V_BOX - 2 * one, rel=1e-9)
    assert vol([BOX, {**h1, "suppressed": True}, h2]) == pytest.approx(V_BOX - one, rel=1e-9)
    m = parse_model({"schema_version": 1, "units": "mm", "parameters": {},
                     "parts": [{"id": "t", "label": "T", "rollback": "h1", "features": [BOX, h1, h2]}]})
    pb = build_model(m, "r", validate_semantics(m)).parts["t"]
    assert pb.solid.volume == pytest.approx(V_BOX - one, rel=1e-9)
    assert pb.steps[-1] == {"id": "h2", "ok": True, "rolled_back": True}
    with pytest.raises(CadError):  # Startkörper unterdrücken ist nicht erlaubt
        parse_model({"schema_version": 1, "units": "mm", "parameters": {},
                     "parts": [{"id": "t", "label": "T", "features": [{**BOX, "suppressed": True}]}]})


def test_suppressed_pattern_source_gives_clear_error():
    h = {"id": "h", "op": "hole", "diameter": 3, "at": [5, 5, 20], "through": True, "suppressed": True}
    p = {"id": "p", "op": "pattern", "features": ["h"], "kind": "linear", "count": 2, "direction": "+X", "spacing": 10}
    pb = build([BOX, h, p])
    assert pb.error[0]["code"] == "REFERENCE_UNRESOLVED" and "unterdrückt" in pb.error[0]["message"]


def test_new_features_via_commands_undo_and_agent_proposal(make_project):
    p = make_project("plate", "Neue Schritte")
    m = p.require_model()
    part = m.parts[0].id
    r0 = p.revision
    bb = m.parts[0].features[0]
    cmds = [{"op": "add_feature", "part": part, "feature": {"id": "wand", "op": "shell", "thickness": 1.0,
                                                            "open": [{"normal": "+Z", "at": "max"}]}}]
    r1 = p.apply(cmds, r0, "Wandung")["revision"]
    assert p.require_model().parts[0].features[-1].op == "shell"
    p.apply([{"op": "update_feature", "part": part, "id": "wand", "set": {"suppressed": True}}], r1, "unterdrücken")
    assert p.require_model().parts[0].features[-1].suppressed is True
    p.undo()
    p.undo()
    assert p.revision == r0
    # Agentenweg: Vorschlag mit Muster wird isoliert geprüft, nicht übernommen
    prop = p.create_proposal({"base_revision": r0, "summary": "Muster", "commands": [
        {"op": "add_feature", "part": part, "feature": {"id": "h", "op": "hole", "diameter": 3, "at": [5, 5, 100], "through": True}},
        {"op": "add_feature", "part": part, "feature": {"id": "pm", "op": "pattern", "features": ["h"], "kind": "linear",
                                                        "count": 3, "direction": "+X", "spacing": 8}}]}, origin="agent")
    assert p.revision == r0 and prop["id"].startswith("p-")
    assert bb.op == "box"


# ---------------------------------------------------------------- A-13 betroffene Geometrie

def test_failed_step_returns_state_before_failure():
    from cadwb.geometry.ops import op_build
    data = {"schema_version": 1, "units": "mm", "parameters": {}, "parts": [{"id": "t", "label": "T", "features": [
        BOX, {"id": "h", "op": "hole", "diameter": 4, "at": [20, 15, 20], "through": True},
        {"id": "f", "op": "fillet", "size": 30, "edges": {"parallel": "Z", "at": {"x": "min", "y": "min"}}}]}]}
    r = op_build(data, "preview")
    e = r["parts"]["t"]
    assert not e["ok"] and e["failed_step"] == "f" and e["errors"][0]["code"] == "GEOMETRY_ERROR"
    assert e["fallback_metrics"]["volume"] == pytest.approx(V_BOX - math.pi * 4 * 20, rel=1e-9)
    assert e["fallback_mesh"]["indices"]


def test_reference_candidates_offer_unique_selectors_without_auto_replace():
    """A-15: verlorener Kantenbezug -> klarer Fehler, Kandidaten mit eindeutigen Selektoren, Neuzuordnung baut."""
    from cadwb.geometry.ops import op_build, op_ref_candidates
    from cadwb.geometry.build import resolve_edges  # noqa: F401
    d = {"schema_version": 1, "units": "mm", "parameters": {"w": {"value": 90}}, "parts": [{"id": "g", "label": "G", "features": [
        {"id": "q", "op": "box", "size": [{"ref": "w"}, 50, 30]},
        {"id": "s", "op": "shell", "thickness": 2, "open": [{"normal": "+Z", "at": "max"}]},
        {"id": "f", "op": "chamfer", "size": 1, "edges": {"parallel": "Z", "at": {"x": 78, "y": 2}}}]}]}
    b = op_build(d, mesh=False)["parts"]["g"]
    assert not b["ok"] and b["errors"][0]["code"] == "REFERENCE_UNRESOLVED" and "Keine automatische Ersatzkante" in b["errors"][0]["message"]
    r = op_ref_candidates(d, "g", "f")
    assert r["kind"] == "edge" and r["current"]["at"] == {"x": 78, "y": 2}
    c = [x for x in r["candidates"] if x["selector"]["parallel"] == "Z" and x["selector"]["at"] == {"x": 88, "y": 2}]
    assert len(c) == 1 and r["candidates"][0]["same_type"]
    d["parts"][0]["features"][2]["edges"] = c[0]["selector"]
    assert op_build(d, mesh=False)["parts"]["g"]["ok"]
    # Flächenbezug (Wandung) ebenfalls
    fr = op_ref_candidates(d, "g", "s")
    assert fr["kind"] == "faces" and {"normal": "+Z", "at": "max"} in [x["selector"] for x in fr["candidates"]]


def test_timeline_branches_create_switch_back_and_validate():
    """A-16: Verzweigung der Zeitachse – Alternative ab Schritt anlegen, umschalten, zurückschalten, Prüfungen."""
    from cadwb.core.commands import apply_commands as _ac, parse_commands

    def apply_commands(mm, cmds):
        return _ac(mm, parse_commands(cmds))
    h1 = {"id": "h1", "op": "hole", "diameter": 4, "at": [10, 15, 20], "through": True}
    h2 = {"id": "h2", "op": "hole", "diameter": 4, "at": [30, 15, 20], "through": True}
    one = math.pi * 4 * 20
    m = parse_model({"schema_version": 1, "units": "mm", "parameters": {},
                     "parts": [{"id": "t", "label": "T", "features": [BOX, h1, h2]}]})

    def v(mm):
        return build_model(mm, "r", validate_semantics(mm)).parts["t"].solid.volume
    # Zweig ab h1 (Kopie der Fortsetzung h2), dann im Zweig h2 durch Tasche ersetzen
    m1 = apply_commands(m, [{"op": "timeline_branch", "part": "t", "action": "create", "base": "h1", "label": "Tasche statt Loch"}])
    br = m1.parts[0].branches[0]
    assert br.base == "h1" and [f.id for f in br.features] == ["h2"] and v(m1) == pytest.approx(V_BOX - 2 * one, rel=1e-9)
    m2 = apply_commands(m1, [{"op": "timeline_branch", "part": "t", "action": "switch", "branch": br.id}])
    p2 = m2.parts[0]
    assert p2.branch_label == "Tasche statt Loch" and p2.branches[0].label == "Hauptzweig"
    m3 = apply_commands(m2, [{"op": "remove_feature", "part": "t", "id": "h2"},
                             {"op": "add_feature", "part": "t", "feature": {"id": "h3", "op": "hole", "diameter": 8, "at": [30, 15, 20], "depth": 5}}])
    assert v(m3) == pytest.approx(V_BOX - one - math.pi * 16 * 5, rel=1e-9)
    # zurück auf den Hauptzweig: h2 wieder aktiv, die Tasche liegt im Zweig
    m4 = apply_commands(m3, [{"op": "timeline_branch", "part": "t", "action": "switch", "branch": br.id}])
    p4 = m4.parts[0]
    assert [f.id for f in p4.features] == ["b", "h1", "h2"] and p4.branch_label == "Hauptzweig"
    assert [f.id for f in p4.branches[0].features] == ["h3"] and p4.branches[0].label == "Tasche statt Loch"
    assert v(m4) == pytest.approx(V_BOX - 2 * one, rel=1e-9)
    # leerer Zweig ab Startkörper, umbenennen, entfernen
    m5 = apply_commands(m4, [{"op": "timeline_branch", "part": "t", "action": "create", "base": "b", "copy_tail": False, "branch": "nackt"},
                             {"op": "timeline_branch", "part": "t", "action": "rename", "branch": "nackt", "label": "Nur Block"}])
    # Umschalten, das einen anderen Zweig vom Abzweigpunkt trennen würde, wird klar abgelehnt
    with pytest.raises(CadError, match="zweigt an 'h1' ab"):
        apply_commands(m5, [{"op": "timeline_branch", "part": "t", "action": "switch", "branch": "nackt"}])
    m6 = apply_commands(m5, [{"op": "timeline_branch", "part": "t", "action": "remove", "branch": br.id},
                             {"op": "timeline_branch", "part": "t", "action": "switch", "branch": "nackt"}])
    assert v(m6) == pytest.approx(V_BOX, rel=1e-9) and m6.parts[0].branch_label == "Nur Block"
    assert [b.id for b in m6.parts[0].branches] == ["nackt"] and [f.id for f in m6.parts[0].branches[0].features] == ["h1", "h2"]
    # Abzweigschritt löschen, solange ein Zweig daran hängt → klare Meldung
    with pytest.raises(CadError, match="zweigt an 'h1' ab"):
        apply_commands(m4, [{"op": "remove_feature", "part": "t", "id": "h1"}])
    with pytest.raises(CadError):
        apply_commands(m4, [{"op": "timeline_branch", "part": "t", "action": "create", "base": "gibtsnicht"}])
    # Zweige verändern den Geometrie-Cache-Schlüssel nicht
    from cadwb.geometry.build import resolve_part
    env = validate_semantics(m4)
    assert resolve_part(m4.parts[0], env) == resolve_part(apply_commands(m4, [{"op": "timeline_branch", "part": "t", "action": "rename", "label": "Haupt"}]).parts[0], env)


# ---------------------------------------------------------------- A-03 geneigte Flächen, assoziative Projektion

def _circle_sketch(c, r, plane, **extra):
    return {"plane": plane, "entities": [{"id": "k", "type": "circle", "center": list(c), "r": r, **extra}]}


def test_sketch_on_inclined_face_follows_face():
    """Fase 45° an der oberen Kante x = max; Zapfen senkrecht auf der Fasenfläche, folgt einer größeren Fase."""
    from cadwb.geometry.sketchgeo import tilted_axes
    s2 = math.sqrt(0.5)
    ch = {"id": "f", "op": "chamfer", "size": {"ref": "fase"}, "edges": {"type": "line", "parallel": "Y", "at": {"x": "max", "z": "max"}}}
    near = [38, 15, 18]
    u, v, n = tilted_axes([s2, 0, s2])

    def boss(fase):
        # Mitte der Fasenfläche in Skizzenkoordinaten (u = Z × n = +Y, v = n × u)
        c = np.array([40 - fase / 2, 15, 20 - fase / 2])
        return {"id": "z", "op": "add_extrude", "distance": 4,
                "sketch": _circle_sketch((float(c @ u), float(c @ v)), 1.5, {"tilted": {"normal": [s2, 0, s2], "near": near}})}, c

    for fase in (6, 8):
        b, c = boss(fase)
        pb = build([BOX, ch, b], {"fase": {"value": fase}})
        assert pb.solid is not None, pb.error
        v_ch = V_BOX - fase * fase / 2 * 30
        assert pb.solid.volume == pytest.approx(v_ch + math.pi * 1.5 ** 2 * 4, rel=1e-6)
        info = pb.sketches["z"]["plane"]
        assert info["base"] == "FACE" and info["normal"] == pytest.approx([s2, 0, s2])
        assert info["offset"] == pytest.approx(float(c @ n), abs=1e-9)         # Ebene liegt auf der (verschobenen) Fase
        tip = c + 4 * n                                                           # Zapfen steht senkrecht auf der Fase
        assert any(np.allclose([f.center().X, f.center().Y, f.center().Z], tip, atol=1e-6) for f in pb.solid.faces())
    # Fläche verschwindet (keine Fase): klare Meldung
    b, _ = boss(6)
    pb = build([BOX, b])
    assert pb.error[0]["code"] == "REFERENCE_UNRESOLVED" and "Normale" in pb.error[0]["message"]


def test_projected_edge_is_associative():
    """Kreiskante der Bohrung in die Deckflächen-Skizze projizieren; Bohrung wandert → Projektion folgt."""
    hole = {"id": "h", "op": "hole", "diameter": 6, "at": [{"ref": "hx"}, 15, 20], "depth": 5}
    sk = _circle_sketch((0, 0), 1, {"base": "XY", "face": {"normal": "+Z", "at": "max"}}, source={"near": [13, 15, 20]})
    ring = {"id": "p", "op": "cut_extrude", "distance": 10, "direction": "reverse", "sketch": sk}
    res = []
    for hx in (10, 25):
        pb = build([BOX, hole, ring], {"hx": {"value": hx}})
        assert pb.solid is not None, pb.error
        e = next(x for x in pb.sketches["p"]["entities"] if x["id"] == "k")
        assert e["center"] == pytest.approx([hx, 15], abs=1e-6) and e["r"] == pytest.approx(3) and e["fixed"]
        assert pb.sketches["p"]["projected"][0]["id"] == "k"
        # projizierter Kreis vertieft die Bohrung auf 10 mm: Volumen und Lage folgen der Bohrung
        assert pb.solid.volume == pytest.approx(V_BOX - math.pi * 9 * 10, rel=1e-6)
        floor = [f for f in pb.solid.faces() if abs(f.center().Z - 10) < 1e-6 and f.geom_type.name == "PLANE" and abs(f.normal_at().Z) > 0.999]
        assert floor and floor[0].center().X == pytest.approx(hx, abs=1e-6)
        res.append(e["center"])
    assert res[0] != res[1]
    # Kante verschwindet: klare Meldung statt stiller Schnappschuss
    pb = build([BOX, ring])
    assert pb.error[0]["code"] == "REFERENCE_UNRESOLVED" and "Projizierte Kante" in pb.error[0]["message"]


def test_thread_bolt_and_nut_fit_with_clearance():
    """Echtes Gewinde: Bolzen M8×1,25 und Mutter mit radialem Spiel greifen ineinander, ohne sich zu durchdringen."""
    from cadwb.geometry.ops import op_build, op_report
    def model(cl):
        return {"schema_version": 1, "units": "mm", "parameters": {"spiel": {"value": cl}}, "parts": [
            {"id": "bolzen", "label": "Bolzen", "features": [
                {"id": "kopf", "op": "cylinder", "diameter": 13, "height": 4, "at": [0, 0, -4]},
                {"id": "gew", "op": "add_thread", "diameter": 8, "pitch": 1.25, "length": 12, "clearance": {"ref": "spiel"}}]},
            {"id": "mutter", "label": "Mutter", "features": [
                {"id": "k", "op": "box", "size": [14, 14, 6], "at": [-7, -7, 3]},
                {"id": "gew", "op": "cut_thread", "diameter": 8, "pitch": 1.25, "length": 8, "at": [0, 0, 2.5], "clearance": {"ref": "spiel"}}]}]}
    b = op_build(model(0.1), mesh=False)
    assert b["parts"]["bolzen"]["ok"] and b["parts"]["mutter"]["ok"], b["errors"]
    vol = b["parts"]["bolzen"]["metrics"]["volume"]
    kern, aussen = 3.14159 * (3.9 - 0.6134 * 1.25) ** 2 * 12, 3.14159 * 3.9 ** 2 * 12
    assert kern < vol - 3.14159 * 6.5 ** 2 * 4 < aussen                       # zwischen Kern- und Außenzylinder
    tests = [{"id": "frei", "label": "Gewinde greift ohne Durchdringung", "type": "kollisionsfrei"},
             {"id": "nah", "label": "Flankenspiel klein", "type": "abstand", "a": "bolzen", "b": "mutter", "min": 0.05, "max": 0.25}]
    t = {c["test"]: c for c in op_report(model(0.1), tests=tests)["checks"] if c.get("test")}
    assert t["frei"]["status"] == "pass" and t["nah"]["status"] == "pass", t
    # um halbe Steigung versetzt: Gänge stehen ineinander -> Kollision wird gefunden
    bad = model(0.1)
    bad["parts"][1]["features"][1]["at"] = [0, 0, 3.125]
    t = {c["test"]: c for c in op_report(bad, tests=tests[:1])["checks"] if c.get("test")}
    assert t["frei"]["status"] == "fail"
    # zu grobe Steigung wird abgelehnt
    grob = model(0.1)
    grob["parts"][0]["features"][1]["pitch"] = 4
    from cadwb.core.errors import CadError
    with pytest.raises(CadError):
        op_build(grob, mesh=False)
