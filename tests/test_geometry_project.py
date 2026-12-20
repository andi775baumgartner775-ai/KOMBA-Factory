"""Geometrie, Projektzugriff, Vorschläge, Historie, Exporte (A01, A04-A09, A11, A12, Teile A10/A13)."""
import math
from pathlib import Path

import pytest

from cadwb.core import templates
from cadwb.core.commands import revision_of
from cadwb.core.errors import CadError
from cadwb.core.jsonio import load_file, simulate_write_failure
from cadwb.core.model import dump_model, parse_model
from cadwb.geometry import ops
from cadwb.service.project import Project, create_project


def build(model_data):
    return ops.op_build(model_data, mesh=False)


def test_a01_plate(tmp_path, engine):
    root = create_project(tmp_path / "Platte", "plate")
    p = Project(root, engine)
    b = build(dump_model(p.model))
    m = b["parts"]["plate"]["metrics"]
    assert m["solids"] == 1 and m["valid"]
    assert m["bbox"]["size"] == pytest.approx([80, 50, 3], abs=0.001)
    assert m["volume"] == pytest.approx(12000 - 12 * math.pi, abs=0.01)
    rev = p.revision
    p.close()
    p2 = Project(root, engine)  # Neustart reproduziert den Stand
    assert p2.revision == rev
    assert build(dump_model(p2.model))["parts"]["plate"]["metrics"]["volume"] == pytest.approx(m["volume"], abs=1e-6)
    p2.close()


def test_enclosure_reference_dims(make_project):
    p = make_project()
    b = build(dump_model(p.model))
    case, lid = b["parts"]["case"], b["parts"]["lid"]
    assert case["metrics"]["bbox"]["size"] == pytest.approx([80, 50, 25])
    assert lid["metrics"]["bbox"]["size"] == pytest.approx([80, 50, 5])
    assert lid["assembly_metrics"]["bbox"]["min"][2] == pytest.approx(22)
    assert lid["assembly_metrics"]["bbox"]["max"][2] == pytest.approx(27)
    assert case["metrics"]["volume"] == pytest.approx(80 * 50 * 25 - 76 * 46 * 23)
    assert lid["metrics"]["volume"] == pytest.approx(8000 + (75.6 * 45.6 - 72.4 * 42.4) * 3)
    rep = ops.op_report(dump_model(p.model))
    coll = [c for c in rep["checks"] if c["id"] == "collision.case.lid"][0]
    assert coll["status"] == "pass"


def test_m0_edge_selection_survives_width_change(make_project):
    p = make_project()
    data = dump_model(p.model)
    b = ops.op_build(data)
    # Kante suchen: gerade, parallel Z, X-min, Y-min am Gehäuse
    sel = None
    for i, em in enumerate(b["parts"]["case"]["mesh"]["edge_meta"]):
        if em["type"] != "line":
            continue
        try:
            r = ops.op_selector(data, "case", i)
        except CadError:
            continue
        if r["selector"] == {"type": "line", "parallel": "Z", "at": {"x": "min", "y": "min"}, "count": 1}:
            sel = r["selector"]
            break
    assert sel is not None
    p.apply([{"op": "add_feature", "part": "case", "feature": {"id": "ch1", "op": "chamfer", "size": 1, "edges": sel}}],
            p.revision)
    v1 = build(dump_model(p.model))["parts"]["case"]["metrics"]["volume"]
    p.apply([{"op": "set_parameter", "id": "width", "value": 90}], p.revision)
    b2 = build(dump_model(p.model))["parts"]["case"]
    assert b2["ok"]
    assert b2["metrics"]["bbox"]["size"][0] == pytest.approx(90)
    # Fase 1 mm entfernt 0.5 * 1 * 1 * 25 mm3 an einer Kante der Höhe 25
    assert b2["metrics"]["volume"] == pytest.approx(90 * 50 * 25 - 86 * 46 * 23 - 12.5, abs=1e-6)
    assert v1 == pytest.approx(80 * 50 * 25 - 76 * 46 * 23 - 12.5, abs=1e-6)


def test_a06_errors_leave_file_intact(make_project):
    p = make_project()
    before = p.model_path.read_bytes()
    rev = p.revision
    # zu große Wandstärke
    with pytest.raises(CadError) as e:
        p.apply([{"op": "set_parameter", "id": "wall", "value": 30}], rev)
    assert e.value.code == "OUT_OF_RANGE"
    # zyklische Referenz
    with pytest.raises(CadError) as e:
        p.apply([{"op": "add_parameter", "id": "a", "parameter": {"expr": {"ref": "b"}}},
                 {"op": "add_parameter", "id": "b", "parameter": {"expr": {"ref": "a"}}}], rev)
    assert e.value.code == "REF_CYCLE"
    # mehrdeutige Kante: parallel Z bei X-min trifft zwei Kanten
    with pytest.raises(CadError) as e:
        p.apply([{"op": "add_feature", "part": "case", "feature": {"id": "f1", "op": "fillet", "size": 1,
                                                                   "edges": {"parallel": "Z", "at": {"x": "min"}}}}], rev)
    assert e.value.code == "REFERENCE_UNRESOLVED"
    assert "2 Kante" in e.value.issues[0].message
    # ungültiger Radius
    with pytest.raises(CadError) as e:
        p.apply([{"op": "add_feature", "part": "case", "feature": {"id": "f1", "op": "fillet", "size": 40,
                                                                   "edges": {"parallel": "Z", "at": {"x": "min", "y": "min"}}}}], rev)
    assert e.value.code in ("GEOMETRY_ERROR", "GEOMETRY_INVALID")
    # Wandstärke, die den Innenraum aufbraucht (Grenze bewusst entfernt) -> harte Anforderung
    p.apply([{"op": "set_parameter_meta", "id": "wall", "clear_max": True}], rev)
    with pytest.raises(CadError) as e:
        p.apply([{"op": "set_parameter", "id": "wall", "value": 45}], p.revision)
    assert e.value.code in ("NOT_POSITIVE", "OUT_OF_RANGE", "REQUIREMENT_VIOLATED")
    p.undo()
    assert p.model_path.read_bytes() == before
    assert p.revision == rev


def test_a07_collision_and_reset(make_project):
    p = make_project()
    rev0 = p.revision
    print0 = build(dump_model(p.model))["parts"]["lid"]["matrices"]["print"]
    p.apply([{"op": "set_pose", "part": "lid", "kind": "assembly",
              "pose": {"rotation": [180, 0, 0], "translation": [1, {"ref": "depth"}, {"ref": "total_h"}]}}], rev0)
    rep = ops.op_report(dump_model(p.model))
    c = [c for c in rep["checks"] if c["id"] == "collision.case.lid"][0]
    assert c["status"] == "fail" and c["value"] > 0.001
    # Rand 3,2..78,8 gegen Wand 78..80: 0,8 mm x 45,6 mm x 3 mm Ueberlappung (plus Gegenseite frei)
    assert c["value"] == pytest.approx(0.8 * 45.6 * 3, rel=1e-6)
    assert build(dump_model(p.model))["parts"]["lid"]["matrices"]["print"] == print0
    p.undo()
    assert p.revision == rev0
    rep = ops.op_report(dump_model(p.model))
    assert [c for c in rep["checks"] if c["id"] == "collision.case.lid"][0]["status"] == "pass"


def test_a11_batch_undo_redo_restart(tmp_path, engine):
    root = create_project(tmp_path / "Undo Test", "enclosure")
    p = Project(root, engine)
    r0 = p.revision
    p.apply([{"op": "set_parameter", "id": "width", "value": 90},
             {"op": "set_parameter", "id": "depth", "value": 60}], r0, "Zwei Änderungen")
    r1 = p.revision
    p.undo()
    assert p.revision == r0
    p.redo()
    assert p.revision == r1
    p.close()
    p = Project(root, engine)
    assert p.revision == r1
    assert p.model.parameters["width"].value == 90 and p.model.parameters["depth"].value == 60
    p.undo()
    assert p.revision == r0
    p.close()
    p = Project(root, engine)
    assert p.revision == r0 and p.history_info()["can_redo"]
    # Redo nach neuer Änderung leeren
    p.apply([{"op": "set_parameter", "id": "height", "value": 30}], p.revision)
    assert not p.history_info()["can_redo"]
    p.close()


def test_a03_proposal_equals_ui_change(tmp_path, engine):
    r1 = create_project(tmp_path / "ui", "enclosure")
    r2 = create_project(tmp_path / "cli", "enclosure")
    a, b = Project(r1, engine), Project(r2, engine)
    assert a.revision == b.revision
    a.apply([{"op": "set_parameter", "id": "width", "value": 90}], a.revision)
    before = b.model_path.read_bytes()
    prop = b.create_proposal({"base_revision": b.revision, "summary": "Breite 90",
                              "commands": [{"op": "set_parameter", "id": "width", "value": 90}]})
    assert prop["status"] == "valid"
    assert b.model_path.read_bytes() == before  # vor Annahme unverändert
    b.accept_proposal(prop["id"], prop["content_hash"])
    assert load_file(a.model_path) == load_file(b.model_path)
    assert a.revision == b.revision
    a.close()
    b.close()


def test_a04_reject_has_no_side_effects(make_project):
    p = make_project()
    before = p.model_path.read_bytes()
    prop = p.create_proposal({"base_revision": p.revision, "summary": "Spiel 0,25",
                              "commands": [{"op": "set_parameter", "id": "clearance", "value": 0.25}]})
    pm = p.proposal_model(prop)
    b = build(dump_model(pm))
    lid = b["parts"]["lid"]
    assert b["parameters"]["rim_out_w"] == pytest.approx(75.5)
    assert lid["metrics"]["bbox"]["size"][:2] == pytest.approx([80, 50])
    p.reject_proposal(prop["id"])
    assert p.model_path.read_bytes() == before
    with pytest.raises(CadError):
        p.accept_proposal(prop["id"], prop["content_hash"])


def test_a05_conflict(make_project):
    p = make_project()
    prop = p.create_proposal({"base_revision": p.revision, "summary": "Spiel",
                              "commands": [{"op": "set_parameter", "id": "clearance", "value": 0.25}]})
    p.apply([{"op": "set_parameter", "id": "height", "value": 30}], p.revision)
    user_rev = p.revision
    with pytest.raises(CadError) as e:
        p.accept_proposal(prop["id"], prop["content_hash"])
    assert e.value.code == "REVISION_CONFLICT"
    assert p.revision == user_rev
    assert p.model.parameters["height"].value == 30


def test_proposal_tamper_detected(make_project):
    import json
    p = make_project()
    prop = p.create_proposal({"base_revision": p.revision, "summary": "Spiel",
                              "commands": [{"op": "set_parameter", "id": "clearance", "value": 0.25}]})
    f = p.proposals_dir / f"{prop['id']}.json"
    d = json.loads(f.read_text())
    d["commands"][0]["value"] = 0.3
    f.write_text(json.dumps(d))
    with pytest.raises(CadError) as e:
        p.accept_proposal(prop["id"], prop["content_hash"])
    assert e.value.code == "PROPOSAL_CHANGED"


def test_a08_reference_excluded_from_export(make_project):
    p = make_project()
    p.apply([{"op": "add_part", "part": {"id": "pcb", "label": "Platine (Referenz)", "role": "reference",
                                         "features": [{"id": "board", "op": "box", "size": [60, 40, 1.6], "at": [10, 5, 4]}]}}],
            p.revision)
    rep = ops.op_report(dump_model(p.model))
    assert [c for c in rep["checks"] if c["id"] == "body.pcb"][0]["status"] == "pass"  # prüfbar
    res = p.export(None, ["stl", "step"], False, confirm_warnings=False)
    man = res["manifest"]
    ids = [e["id"] for e in man["exported"]]
    assert ids == ["case", "lid"]
    assert any(e["id"] == "pcb" for e in man["excluded"])
    assert man["assembly_step"]["solids"] == 2


def test_a09_export_dims(make_project):
    p = make_project()
    res = p.export(None, ["stl", "step"], False, confirm_warnings=False)
    man = res["manifest"]
    d = p.root / "exports" / man["dir"]
    assert man["assembly_step"]["bbox"]["size"][2] == pytest.approx(27, abs=1e-3)
    assert man["assembly_step"]["solids"] == 2
    st = {e["id"]: e["stl"] for e in man["exported"]}
    assert st["case"]["bbox"]["size"][2] == pytest.approx(25, abs=1e-3)
    assert st["lid"]["bbox"]["size"][2] == pytest.approx(5, abs=1e-3)
    assert all(s["ok"] and s["closed"] for s in st.values())
    # Deckelplatte liegt flach unten: Querschnitt der untersten Schicht ist die volle Platte
    from cadwb.geometry.export import read_binary_stl
    _, tris = read_binary_stl(d / "lid.stl")
    z0 = tris[(abs(tris[:, :, 2]) < 1e-4).all(axis=1)]
    area = sum(0.5 * abs((t[1][0] - t[0][0]) * (t[2][1] - t[0][1]) - (t[2][0] - t[0][0]) * (t[1][1] - t[0][1])) for t in z0)
    assert area == pytest.approx(80 * 50, rel=1e-6)
    # vorhandene Ausgabe wird nie ersetzt
    res2 = p.export(None, ["stl"], False, confirm_warnings=False)
    assert res2["manifest"]["dir"] != man["dir"]
    assert (p.root / "exports" / man["dir"] / "assembly.step").exists()


def test_a12_testfit(make_project):
    p = make_project()
    rev = p.revision
    before = p.model_path.read_bytes()
    tf = p.testfit()
    parts = tf["parts"]
    assert len(parts) == 5
    rings = {r["clearance_per_side"]: r for r in parts if r["clearance_per_side"]}
    expect = {0.15: (10.30, 6.30), 0.20: (10.40, 6.40), 0.25: (10.50, 6.50), 0.30: (10.60, 6.60)}
    for c, (x, y) in expect.items():
        assert rings[c]["inner_measured"] == pytest.approx([x, y], abs=1e-6)
        assert rings[c]["outer"][2] == pytest.approx(4)
        assert rings[c]["stl"]["closed"]
    plug = [r for r in parts if r["id"] == "plug"][0]
    assert plug["outer"] == pytest.approx([10, 6, 5])
    from cadwb.geometry.export import verify_stl
    for r in parts:
        v = verify_stl(p.root / "exports" / tf["dir"] / r["file"])
        assert v["closed"]
    assert p.revision == rev and p.model_path.read_bytes() == before


def test_a10_write_failure_keeps_last_state(make_project):
    p = make_project()
    before = p.model_path.read_bytes()
    rev = p.revision
    simulate_write_failure("model.json")
    with pytest.raises(CadError) as e:
        p.apply([{"op": "set_parameter", "id": "width", "value": 100}], rev)
    assert e.value.code == "WRITE_FAILED"
    assert p.model_path.read_bytes() == before
    assert p.revision == rev
    assert not list(p.root.glob(".model.json.*.tmp"))
    p.apply([{"op": "set_parameter", "id": "width", "value": 100}], rev)
    assert p.model.parameters["width"].value == 100


def test_corrupt_file_restore(tmp_path, engine):
    root = create_project(tmp_path / "Kaputt", "enclosure")
    p = Project(root, engine)
    p.apply([{"op": "set_parameter", "id": "width", "value": 95}], p.revision)
    good = p.revision
    p.close()
    (root / "model.json").write_text('{"schema_version": 1, "units": "mm", "parts": [', encoding="utf-8")
    p = Project(root, engine)
    assert p.model is None and p.load_error[0]["code"] == "JSON_INVALID"
    assert p.restore_last_valid() == good
    assert list(root.glob("model.json.defekt-*"))
    p.close()


def test_a13_paths(tmp_path, engine):
    from cadwb.service.paths import check_within, valid_filename
    root = create_project(tmp_path / "Mein Gehäuse für Öl", "enclosure")
    p = Project(root, engine)
    assert p.revision
    for bad in ("CON", "a<b", "x:y", "name.", "na|me", "nul.txt", ""):
        assert not valid_filename(bad), bad
    assert valid_filename("Gehäuse Variante 2")
    with pytest.raises(CadError):
        check_within(root, root / ".." / "fremd")
    with pytest.raises(CadError):
        p.get_proposal("../../etc/passwd")
    v = p.save_variant("Gehäuse Variante 2")
    assert (Path(v["path"]) / "model.json").exists()
    with pytest.raises(CadError) as e:
        p.save_variant("Gehäuse Variante 2")
    assert e.value.code == "TARGET_EXISTS"
    p.close()


def test_symlink_escape_rejected(tmp_path, engine):
    import os
    from cadwb.service.paths import check_within
    root = create_project(tmp_path / "proj", "plate")
    outside = tmp_path / "outside"
    outside.mkdir()
    link = root / "link"
    try:
        os.symlink(outside, link, target_is_directory=True)
    except OSError:
        pytest.skip("Symlinks nicht verfügbar")
    with pytest.raises(CadError):
        check_within(root, link / "x.json")


def test_lock_busy(tmp_path, engine):
    root = create_project(tmp_path / "lock", "plate")
    p = Project(root, engine)
    with pytest.raises(CadError) as e:
        Project(root, engine)
    assert e.value.code == "LOCK_BUSY"
    p.close()
    Project(root, engine).close()


def test_remove_feature_dependents(make_project):
    p = make_project()
    with pytest.raises(CadError) as e:
        p.apply([{"op": "remove_feature", "part": "case", "id": "outer"}], p.revision)
    assert e.value.code == "HAS_DEPENDENTS"
    assert "cavity" in e.value.issues[0].ids


def test_duplicate_part_gets_new_id_and_shares_params(make_project):
    p = make_project("plate")
    p.apply([{"op": "duplicate_part", "id": "plate", "new_id": "plate_2", "offset": [0, 60, 0]}], p.revision)
    b = build(dump_model(p.model))
    assert b["parts"]["plate_2"]["assembly_metrics"]["bbox"]["min"][1] == pytest.approx(60)
    p.apply([{"op": "set_parameter", "id": "width", "value": 100}], p.revision)
    b = build(dump_model(p.model))
    assert b["parts"]["plate_2"]["metrics"]["bbox"]["size"][0] == pytest.approx(100)


def test_hole_through_and_blind(make_project):
    p = make_project("plate")
    p.apply([{"op": "add_feature", "part": "plate", "feature": {"id": "h1", "op": "hole", "diameter": 3, "at": [40, 25, 3],
                                                                 "through": True}},
             {"op": "add_feature", "part": "plate", "feature": {"id": "h2", "op": "hole", "diameter": 2, "at": [60, 25, 3],
                                                                 "direction": "-Z", "depth": 1.5}}], p.revision)
    v = build(dump_model(p.model))["parts"]["plate"]["metrics"]["volume"]
    assert v == pytest.approx(12000 - 12 * math.pi - math.pi * 1.5 ** 2 * 3 - math.pi * 1 * 1.5, abs=1e-6)


def test_pins_stale_detection(make_project):
    p = make_project("plate")
    data = dump_model(p.model)
    r = ops.op_pins(data, [{"id": "a", "part": "plate", "point": [80, 25, 1.5]}])
    assert not r["pins"]["a"]["stale"]
    p.apply([{"op": "set_parameter", "id": "width", "value": 70}], p.revision)
    r = ops.op_pins(dump_model(p.model), [{"id": "a", "part": "plate", "point": [80, 25, 1.5]}])
    assert r["pins"]["a"]["stale"]


def test_measure_exact(make_project):
    p = make_project("plate")
    data = dump_model(p.model)
    b = ops.op_build(data)
    mesh = b["parts"]["plate"]["mesh"]
    ci = [i for i, e in enumerate(mesh["edge_meta"]) if e["type"] == "circle"][0]
    r = ops.op_measure(data, {"part": "plate", "kind": "edge", "index": ci}, None)
    assert r["diameter"] == pytest.approx(4)
    planes = [i for i, f in enumerate(mesh["face_meta"]) if f.get("normal") and abs(f["normal"][2]) == 1]
    r = ops.op_measure(data, {"part": "plate", "kind": "face", "index": planes[0]},
                       {"part": "plate", "kind": "face", "index": planes[1]})
    assert r["kind"] == "parallel_planes" and r["distance"] == pytest.approx(3)


def test_windows_path_length_guard(make_project, monkeypatch):
    """Zu lange Ausgabepfade (Windows MAX_PATH) werden vor dem Schreiben klar abgewiesen, nichts entsteht."""
    from cadwb.core.errors import CadError
    from cadwb.service import paths
    p = make_project("plate")
    monkeypatch.setenv("CADWB_CHECK_PATH_LENGTH", "1")
    monkeypatch.setattr(paths, "WIN_MAX_PATH", len(str(p.root)) + 20)
    with pytest.raises(CadError) as e:
        p.export(None, ["stl", "step"], False, True)
    assert e.value.code == "INVALID_PATH" and "kürzeren Ort" in e.value.issues[0].hint
    with pytest.raises(CadError):
        p.testfit()
    assert not (p.root / "exports").exists() or not any((p.root / "exports").iterdir())
    monkeypatch.setattr(paths, "WIN_MAX_PATH", 259)
    assert p.export(None, ["stl"], False, True)["manifest"]["exported"]


def test_replace_retries_on_transient_permission_error(tmp_path, monkeypatch):
    """Windows: Virenscanner/Cloud-Sync halten die Zieldatei kurz offen -> Ersetzen wird wiederholt."""
    import os as _os
    from cadwb.core import jsonio
    target = tmp_path / "model.json"
    target.write_text("alt", encoding="utf-8")
    real = _os.replace
    calls = {"n": 0}

    def flaky(src, dst):
        calls["n"] += 1
        if calls["n"] < 3:
            raise PermissionError(13, "Zugriff verweigert")
        return real(src, dst)

    monkeypatch.setattr(jsonio.os, "replace", flaky)
    jsonio.atomic_write_text(target, "neu")
    assert target.read_text(encoding="utf-8") == "neu" and calls["n"] == 3
    # dauerhaft gesperrt -> WRITE_FAILED, alte Datei bleibt, keine Temp-Reste
    monkeypatch.setattr(jsonio.os, "replace", lambda s, d: (_ for _ in ()).throw(PermissionError(13, "gesperrt")))
    monkeypatch.setattr(jsonio.time, "sleep", lambda s: None)
    with pytest.raises(jsonio.CadError) as e:
        jsonio.atomic_write_text(target, "x")
    assert e.value.code == "WRITE_FAILED" and target.read_text(encoding="utf-8") == "neu"
    assert [f.name for f in tmp_path.iterdir()] == ["model.json"]


def test_only_affected_parts_are_rebuilt_and_retessellated():
    """ARCH-12: Ändert sich nur ein Teil (Deckeldicke), wird nur dieses neu gebaut; das Gehäuse kommt aus dem Cache."""
    import copy
    from cadwb.core.templates import enclosure
    from cadwb.geometry import build as B
    from cadwb.geometry.ops import _get
    d0 = enclosure()
    _, mb0 = _get(d0)
    calls = []
    orig = B.build_part
    B.build_part = lambda p, env: (calls.append(p.id), orig(p, env))[1]
    try:
        d1 = copy.deepcopy(d0)
        d1["parameters"]["lid_t"]["value"] = 3
        _, mb1 = _get(d1)
        assert calls == ["lid"], calls
        assert mb1.parts["case"] is mb0.parts["case"] and mb1.parts["lid"] is not mb0.parts["lid"]
        assert mb1.parts["case"].key == mb0.parts["case"].key  # gleicher Schlüssel → Tessellierung wird wiederverwendet
        calls.clear()
        d2 = copy.deepcopy(d0)
        d2["parameters"]["width"]["value"] = 91.37  # wirkt auf beide Teile (eindeutiger Wert: kein Treffer im prozessweiten Cache)
        _get(d2)
        assert sorted(calls) == ["case", "lid"]
    finally:
        B.build_part = orig
