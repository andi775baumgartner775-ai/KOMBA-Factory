"""A-02 bis A-07: Skizzen, Löser, Freiheitsgrade, Konflikte, Profile, Extrusion und Rotation aus Skizzen."""
import math

import pytest

from cadwb.core.errors import CadError
from cadwb.core.model import parse_model
from cadwb.core.sketch import solve_sketch
from cadwb.core.validate import validate_semantics
from cadwb.geometry.build import build_model


def L(i, a, b, **kw):
    return {"id": i, "type": "line", "p1": list(a), "p2": list(b), **kw}


def C(i, *refs, value=None, **kw):
    d = {"id": i, "type": kw.pop("t"), "refs": list(refs), **kw}
    if value is not None:
        d["value"] = value
    return d


def rect(extra=(), w_val=40, offs=(0, 0)):
    """Grob gezeichnetes Rechteck (schief), Topologie über Deckungsgleich."""
    x, y = offs
    ents = [L("l1", (x, y), (x + 38, y + 1)), L("l2", (x + 38, y + 1), (x + 39, y + 22)),
            L("l3", (x + 39, y + 22), (x + 1, y + 21)), L("l4", (x + 1, y + 21), (x, y))]
    cons = [C("c1", "l1.p2", "l2.p1", t="coincident"), C("c2", "l2.p2", "l3.p1", t="coincident"),
            C("c3", "l3.p2", "l4.p1", t="coincident"), C("c4", "l4.p2", "l1.p1", t="coincident"),
            C("h1", "l1", t="horizontal"), C("h2", "l3", t="horizontal"),
            C("v1", "l2", t="vertical"), C("v2", "l4", t="vertical")]
    return {"entities": ents, "constraints": cons + list(extra)}


FULL = [C("o", "l1.p1", "origin", t="coincident"), C("w", "l1", t="length", value=40), C("h", "l2", t="length", value=20)]


# ---------------------------------------------------------------- A-05 / A-06

def test_underdetermined_reports_dof_and_free_elements():
    r = solve_sketch(rect())
    assert r.status == "unterbestimmt" and r.dof == 4
    assert set(r.free) == {"l1", "l2", "l3", "l4"}
    # Topologie erfüllt: Rechteck achsparallel und geschlossen
    e = {x["id"]: x for x in r.entities}
    assert e["l1"]["p1"][1] == pytest.approx(e["l1"]["p2"][1], abs=1e-9)
    assert e["l1"]["p2"] == pytest.approx(e["l2"]["p1"], abs=1e-9)


def test_fully_determined_rectangle_exact():
    r = solve_sketch(rect(FULL))
    assert r.status == "bestimmt" and r.dof == 0 and not r.free and not r.redundant
    e = {x["id"]: x for x in r.entities}
    assert e["l1"]["p1"] == pytest.approx([0, 0], abs=1e-9) and e["l1"]["p2"] == pytest.approx([40, 0], abs=1e-9)
    assert e["l3"]["p1"] == pytest.approx([40, 20], abs=1e-9)
    assert r.residual < 1e-8


def test_overdetermined_consistent_names_redundant_constraint():
    r = solve_sketch(rect(FULL + [C("w2", "l3", t="length", value=40)]))
    assert r.status == "überbestimmt" and r.redundant == ["w2"] and r.dof == 0


def test_conflicting_constraints_named_dimensions_first():
    r = solve_sketch(rect(FULL + [C("w2", "l3", t="length", value=45)]))
    assert r.status == "widersprüchlich"
    assert r.conflicting[:2] == ["w", "w2"]
    assert "h" not in r.conflicting  # die Höhe ist am Widerspruch nicht beteiligt


def test_structure_errors_are_clear():
    sk = rect([C("x", "l1", "c9", t="parallel")])
    with pytest.raises(CadError) as e:
        solve_sketch(sk)
    assert e.value.issues[0].code == "SKETCH_INVALID" and "c9" in e.value.issues[0].message
    with pytest.raises(CadError) as e:
        solve_sketch(rect([C("x", "l1", t="radius", value=3)]))
    assert "Kreis/Bogen" in e.value.issues[0].message


# ---------------------------------------------------------------- A-04: alle Bedingungsarten

def test_all_constraint_types_hold_after_solve():
    ents = [L("a", (0, 0), (30, 2)), L("b", (31, 1), (33, 25)), L("c", (5, 10), (20, 30)), L("d", (-10, 5), (-9, 25)),
            {"id": "k", "type": "circle", "center": [50, 10], "r": 7}, {"id": "k2", "type": "circle", "center": [52, 11], "r": 3},
            {"id": "g", "type": "arc", "center": [0, 40], "start": [6, 40], "end": [0, 47]},
            {"id": "p", "type": "point", "at": [12, -4]}, {"id": "q", "type": "point", "at": [14, 9]},
            {"id": "s", "type": "point", "at": [-3, 3]}, {"id": "t", "type": "point", "at": [4, 6]},
            L("m", (60, 0), (61, 20)), L("n", (-20, 0), (-10, 30))]
    cons = [
        C("f", "a.p1", t="fix", at=[0, 0]), C("hor", "a", t="horizontal"), C("len", "a", t="length", value=30),
        C("co", "a.p2", "b.p1", t="coincident"), C("per", "a", "b", t="perpendicular"), C("eq", "a", "b", t="equal"),
        C("par", "c", "a", t="parallel"), C("pl", "c.p1", "a", t="point_line_distance", value=10),
        C("dx", "a.p1", "c.p1", t="distance_x", value=5), C("cl", "c", t="length", value=12),
        C("ver", "d", t="vertical"), C("dd", "d.p1", "a.p1", t="distance", value=12), C("dl", "d", t="length", value=15),
        C("kr", "k", t="radius", value=8), C("kc", "k", "k2", t="concentric"), C("kd", "k2", t="diameter", value=6),
        C("kx", "a.p2", "k.center", t="distance_x", value=20), C("ky", "a.p2", "k.center", t="distance_y", value=10),
        C("tg", "m", "k", t="tangent"), C("mv", "m", t="vertical"),
        C("gr", "g", t="radius", value=6), C("ge", "g", "k2", t="equal"),  # Widerspruch? nein: g = 6 vs k2 = 3 -> siehe unten
        C("on", "p", "k", t="point_on"), C("mid", "q", "c", t="midpoint"),
        C("sym", "s", "t", "a", t="symmetric"), C("ang", "a", "n", t="angle", value=60),
    ]
    sk = {"entities": ents, "constraints": cons}
    r = solve_sketch(sk)
    assert r.status == "widersprüchlich" and "ge" in r.conflicting  # 6 ≠ 3 wird erkannt
    sk["constraints"] = [c for c in cons if c["id"] != "ge"]
    r = solve_sketch(sk)
    assert r.status in ("bestimmt", "unterbestimmt"), r.status
    e = {x["id"]: x for x in r.entities}

    def vec(l):
        return (e[l]["p2"][0] - e[l]["p1"][0], e[l]["p2"][1] - e[l]["p1"][1])
    a, b, c = vec("a"), vec("b"), vec("c")
    assert e["a"]["p1"] == pytest.approx([0, 0], abs=1e-8) and a[1] == pytest.approx(0, abs=1e-8)
    assert math.hypot(*a) == pytest.approx(30) and math.hypot(*b) == pytest.approx(30)
    assert a[0] * b[0] + a[1] * b[1] == pytest.approx(0, abs=1e-6)
    assert a[0] * c[1] - a[1] * c[0] == pytest.approx(0, abs=1e-6) and math.hypot(*c) == pytest.approx(12)
    assert abs(e["c"]["p1"][1]) == pytest.approx(10)
    assert e["c"]["p1"][0] == pytest.approx(5)
    assert vec("d")[0] == pytest.approx(0, abs=1e-8) and math.dist(e["d"]["p1"], [0, 0]) == pytest.approx(12)
    assert e["k"]["r"] == pytest.approx(8) and e["k2"]["r"] == pytest.approx(3) and e["k"]["center"] == pytest.approx(e["k2"]["center"])
    assert e["k"]["center"] == pytest.approx([50, 10])
    m = e["m"]
    assert abs(m["p1"][0] - 50) == pytest.approx(8)  # vertikale Tangente im Abstand r
    assert math.dist(e["g"]["center"], e["g"]["start"]) == pytest.approx(6)
    assert math.dist(e["g"]["center"], e["g"]["end"]) == pytest.approx(6)
    assert math.dist(e["p"]["at"], e["k"]["center"]) == pytest.approx(8)
    assert e["q"]["at"] == pytest.approx([(e["c"]["p1"][i] + e["c"]["p2"][i]) / 2 for i in range(2)])
    assert e["s"]["at"][0] == pytest.approx(e["t"]["at"][0]) and e["s"]["at"][1] == pytest.approx(-e["t"]["at"][1])
    n = vec("n")
    assert math.degrees(math.atan2(n[1], n[0])) == pytest.approx(60)


def test_signed_dimensions_keep_side():
    # Punkt unterhalb der Linie bleibt unterhalb, auch wenn das Maß wächst
    sk = {"entities": [L("a", (0, 0), (10, 0)), {"id": "p", "type": "point", "at": [5, -2]}],
          "constraints": [C("f1", "a.p1", t="fix", at=[0, 0]), C("f2", "a.p2", t="fix", at=[10, 0]),
                          C("d", "p", "a", t="point_line_distance", value=7)]}
    r = solve_sketch(sk)
    p = next(x for x in r.entities if x["id"] == "p")
    assert p["at"][1] == pytest.approx(-7)


# ---------------------------------------------------------------- Geometrie

def _model(parts, params=None):
    m = parse_model({"schema_version": 1, "units": "mm", "parameters": params or {}, "parts": parts})
    env = validate_semantics(m)
    return m, build_model(m, "r", env)


def _bb(s):
    b = s.bounding_box()
    return [round(v, 6) for v in (b.min.X, b.min.Y, b.min.Z, b.max.X, b.max.Y, b.max.Z)]


def test_extrude_rectangle_with_hole_follows_parameter():
    sk = rect([C("o", "l1.p1", "origin", t="coincident"), C("w", "l1", t="length", value={"ref": "breite"}),
               C("h", "l2", t="length", value=20), C("d", "k", t="diameter", value=8),
               C("mx", "origin", "k.center", t="distance_x", value={"div": [{"ref": "breite"}, 2]}),
               C("my", "origin", "k.center", t="distance_y", value=10)])
    sk["entities"].append({"id": "k", "type": "circle", "center": [20, 10], "r": 3})
    parts = [{"id": "platte", "label": "Platte", "features": [{"id": "e", "op": "extrude", "distance": 5, "sketch": sk}]}]
    for b in (40, 60):
        m, mb = _model(parts, {"breite": {"value": b}})
        s = mb.parts["platte"].solid
        assert mb.errors == []
        assert s.volume == pytest.approx(b * 20 * 5 - math.pi * 16 * 5, rel=1e-9)
        assert _bb(s) == [0, 0, 0, b, 20, 5]
        assert mb.parts["platte"].sketches["e"]["status"] == "bestimmt"


def test_slot_from_arcs_and_tangent_lines():
    r, l, h = 5.0, 30.0, 4.0
    ents = [L("t", (0, 5), (30, 5)), {"id": "re", "type": "arc", "center": [30, 0], "start": [30, -5], "end": [30, 5]},
            L("b", (30, -5), (0, -5)), {"id": "li", "type": "arc", "center": [0, 0], "start": [0, 5], "end": [0, -5]}]
    cons = [C("k1", "t.p2", "re.end", t="coincident"), C("k2", "re.start", "b.p1", t="coincident"),
            C("k3", "b.p2", "li.end", t="coincident"), C("k4", "li.start", "t.p1", t="coincident"),
            C("g1", "t", "re", t="tangent"), C("g2", "b", "li", t="tangent"), C("hz", "t", t="horizontal"),
            C("rr", "re", t="radius", value=r), C("eq", "re", "li", t="equal"), C("ln", "t", t="length", value=l),
            C("o", "li.center", "origin", t="coincident")]
    parts = [{"id": "lang", "label": "Langloch", "features": [
        {"id": "e", "op": "extrude", "distance": h, "direction": "symmetric", "sketch": {"entities": ents, "constraints": cons}}]}]
    m, mb = _model(parts)
    assert mb.errors == []
    s = mb.parts["lang"].solid
    assert s.volume == pytest.approx((l * 2 * r + math.pi * r * r) * h, rel=1e-6)
    assert _bb(s) == pytest.approx([-5, -5, -2, 35, 5, 2], abs=1e-6)


def test_sketch_on_face_is_associative_and_cut_works():
    parts = [{"id": "k", "label": "Klotz", "features": [
        {"id": "b", "op": "box", "size": [40, 30, {"ref": "hoehe"}]},
        {"id": "nocke", "op": "add_extrude", "distance": 3,
         "sketch": {"plane": {"base": "XY", "face": {"normal": "+Z", "at": "max"}},
                    "entities": [{"id": "c", "type": "circle", "center": [10, 10], "r": 4}], "constraints": []}},
        {"id": "tasche", "op": "cut_extrude", "distance": 5, "direction": "reverse",
         "sketch": {"plane": {"base": "XZ", "face": {"normal": "-Y", "at": "min"}},
                    "entities": [{"id": "q", "type": "circle", "center": [30, 5], "r": 2}], "constraints": []}}]}]
    for hgt in (10, 16):
        m, mb = _model(parts, {"hoehe": {"value": hgt}})
        assert mb.errors == [], mb.errors
        s = mb.parts["k"].solid
        assert _bb(s)[5] == pytest.approx(hgt + 3)
        # Tasche von der Vorderseite (Normale −Y): "reverse" = gegen die Flächennormale, also 5 mm in den Körper
        exp = 40 * 30 * hgt + math.pi * 16 * 3 - math.pi * 4 * 5
        assert s.volume == pytest.approx(exp, rel=1e-9)


def test_revolve_and_axis_side_check():
    ents = [L("ax", (0, 0), (0, 20), construction=True), L("a", (5, 0), (10, 0)), L("b", (10, 0), (10, 12)),
            L("c", (10, 12), (5, 12)), L("d", (5, 12), (5, 0))]
    cons = [C(f"k{i}", a, b, t="coincident") for i, (a, b) in enumerate([("a.p2", "b.p1"), ("b.p2", "c.p1"),
                                                                       ("c.p2", "d.p1"), ("d.p2", "a.p1")])]
    part = {"id": "ring", "label": "Ring", "features": [
        {"id": "r", "op": "revolve", "axis": "ax", "angle": 360, "sketch": {"plane": {"base": "XZ"}, "entities": ents, "constraints": cons}}]}
    m, mb = _model([part])
    s = mb.parts["ring"].solid
    assert s.volume == pytest.approx(math.pi * (100 - 25) * 12, rel=1e-9)
    assert _bb(s) == pytest.approx([-10, -10, 0, 10, 10, 12], abs=1e-6)
    part["features"][0]["angle"] = 90
    m, mb = _model([part])
    assert mb.parts["ring"].solid.volume == pytest.approx(math.pi * 75 * 12 / 4, rel=1e-9)
    # Achse durch das Profil
    ents2 = [dict(e) for e in ents]
    ents2[0] = L("ax", (7, 0), (7, 20), construction=True)
    part["features"][0]["sketch"]["entities"] = ents2
    m, mb = _model([part])
    assert mb.errors and mb.errors[0]["code"] == "SKETCH_PROFILE" and "Seiten" in mb.errors[0]["message"]


@pytest.mark.parametrize("case,code,needle", [
    ("offen", "SKETCH_PROFILE", "Offenes Profil"),
    ("verzweigt", "SKETCH_PROFILE", "Verzweigung"),
    ("schnitt", "SKETCH_PROFILE", "schneiden"),
    ("leer", "SKETCH_PROFILE", "kein geschlossenes Profil"),
    ("widerspruch", "SKETCH_CONFLICT", "widersprüchlich"),
])
def test_profile_and_conflict_errors(case, code, needle):
    base = rect([C("o", "l1.p1", "origin", t="coincident"), C("w", "l1", t="length", value=40), C("h", "l2", t="length", value=20)])
    if case == "offen":
        base["entities"].append(L("x", (5, 5), (10, 8)))
    elif case == "verzweigt":
        base["entities"].append(L("x", (40, 0), (0, 20)))  # Diagonale: an beiden Enden drei Kurven
        base["constraints"] += [C("cx", "x.p1", "l1.p2", t="coincident"), C("cy", "x.p2", "l3.p2", t="coincident")]
    elif case == "schnitt":
        base["entities"].append({"id": "k", "type": "circle", "center": [40, 10], "r": 5})
    elif case == "leer":
        for e in base["entities"]:
            e["construction"] = True
    elif case == "widerspruch":
        base["constraints"].append(C("w2", "l3", t="length", value=45))
    parts = [{"id": "p", "label": "P", "features": [{"id": "e", "op": "extrude", "distance": 5, "sketch": base}]}]
    m, mb = _model(parts)
    assert mb.parts["p"].solid is None
    err = mb.errors[0]
    assert err["code"] == code and needle in err["message"], err
    assert "e" in err["ids"]


def test_commit_rejects_conflict_and_keeps_last_state(make_project):
    p = make_project("plate", "Skizze äöü")
    rev0 = p.revision
    sk = rect([C("o", "l1.p1", "origin", t="coincident"), C("w", "l1", t="length", value=40), C("h", "l2", t="length", value=20)],
              offs=(0, 0))
    add = {"op": "add_part", "part": {"id": "skizzenteil", "label": "Skizzenteil", "features": [
        {"id": "e", "op": "extrude", "distance": 4, "sketch": sk}]}}
    res = p.apply([add], rev0, "Skizze")
    rev1 = res["revision"]
    m = p.require_model()
    sk2 = m.part("skizzenteil").features[0].sketch.model_dump(mode="json")
    sk2["constraints"].append(C("w2", "l3", t="length", value=45))
    with pytest.raises(CadError) as e:
        p.apply([{"op": "update_feature", "part": "skizzenteil", "id": "e", "set": {"sketch": sk2}}], rev1, "Widerspruch")
    assert e.value.issues[0].code == "SKETCH_CONFLICT"
    assert p.revision == rev1  # letzter gültiger Stand bleibt
    # Agentenweg: gleiche Befehle, gleiche Prüfung
    with pytest.raises(CadError):
        p.apply([{"op": "update_feature", "part": "skizzenteil", "id": "e", "set": {"sketch": sk2}}], rev1, "x", origin="agent")


# ---------------------------------------------------------------- Dienst: /api/sketch/solve und /api/sketch/refs

def test_service_sketch_endpoints(tmp_path, monkeypatch):
    import warnings
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        from fastapi.testclient import TestClient
    from cadwb.service.app import State, create_app
    from cadwb.service.project import create_project
    from cadwb.service.worker import InProcessEngine
    monkeypatch.setenv("CADWB_DEBUG", "1")
    root = create_project(tmp_path / "Skizze Dienst", "plate")
    st = State(InProcessEngine(), 18766)
    st.open_project(root)
    base = "http://127.0.0.1:18766"
    c = TestClient(create_app(st), base_url=base)
    assert c.get(f"/launch?k={st.launch_key}", follow_redirects=False).status_code == 303
    c.headers.update({"X-CAD-UI": "1"})
    try:
        r = c.post("/api/sketch/solve", json={"sketch": rect()}).json()
        assert r["ok"], r
        d = r["data"]
        assert d["status"] == "unterbestimmt" and d["dof"] == 4 and len(d["profiles"]) == 1 and d["profile_error"] is None
        r = c.post("/api/sketch/solve", json={"sketch": rect(FULL)}).json()["data"]
        assert r["status"] == "bestimmt" and r["values"] == {"w": 40, "h": 20}
        assert r["profiles"][0]["area"] == pytest.approx(800)
        open_sk = rect(FULL)
        open_sk["entities"].append(L("x", (1, 1), (2, 5)))
        r = c.post("/api/sketch/solve", json={"sketch": open_sk}).json()["data"]
        assert r["profiles"] == [] and "Offenes Profil" in r["profile_error"]["message"]
        bad = c.post("/api/sketch/solve", json={"sketch": {"entities": [{"id": "a", "type": "kreis"}]}}).json()
        assert not bad["ok"] and bad["errors"]
        # Agent darf lösen (nur lesen)
        agent = TestClient(c.app, base_url=base, headers={"X-CAD-Token": st.cli_token})
        assert agent.post("/api/sketch/solve", json={"sketch": rect(FULL)}).json()["ok"]
        # Bezugskanten der Plattenoberseite
        m = st.project.require_model()
        pid = m.parts[0].id
        rr = c.post("/api/sketch/refs", json={"part": pid, "plane": {"base": "XY", "face": {"normal": "+Z", "at": "max"}}}).json()
        assert rr["ok"], rr
        top = rr["data"]
        assert top["plane"]["offset"] > 0 and len(top["edges"]) >= 4 and len(top["points"]) >= 4
        none = c.post("/api/sketch/refs", json={"part": "", "plane": {"base": "XZ", "offset": 3}}).json()["data"]
        assert none["edges"] == [] and none["plane"]["offset"] == 3
    finally:
        st.project.close()
