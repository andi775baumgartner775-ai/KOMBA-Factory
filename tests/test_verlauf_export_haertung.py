"""Befunde aus dem Codex-Prüfbericht (Stand ef31228), nachgeprüft und behoben in 0.5.1."""
import json

import pytest

import cadwb.service.project as pj
from cadwb.core.errors import CadError
from cadwb.core.outputs import RESERVED_STEMS, export_file_names, part_file_stems


def _fail_on(monkeypatch, name):
    real = pj.atomic_write_json

    def boom(path, data):
        if path.name == name:
            raise CadError("WRITE_FAILED", "simuliert")
        return real(path, data)
    monkeypatch.setattr(pj, "atomic_write_json", boom)
    return real


def _width(p, v):
    return p.apply([{"op": "set_parameter", "id": "width", "value": v}], p.revision)


def test_verlauf_bleibt_bei_schreibfehler_der_indexdatei(make_project, monkeypatch, engine):
    p = make_project()
    r0 = p.revision
    real = _fail_on(monkeypatch, "index.json")
    _width(p, 90)  # Modell gespeichert, Verlauf nur als ausstehend
    r1 = p.revision
    assert r1 != r0 and p.history_info()["can_undo"], "Rückgängig in derselben Sitzung"
    assert (p.history_dir / "pending.json").exists()
    monkeypatch.setattr(pj, "atomic_write_json", real)
    root = p.root
    p.close()
    q = pj.Project(root, engine)
    try:
        assert q.revision == r1 and not q.read_only
        assert q.history_info()["can_undo"], "nach Neuöffnen rückgängig möglich"
        assert not (q.history_dir / "pending.json").exists()
        assert json.loads((q.history_dir / "index.json").read_text(encoding="utf-8"))["undo"][-1] == r0
        assert q.undo() == r0 and q.redo() == r1
    finally:
        q.close()


def test_abbruch_vor_modellwechsel_aendert_nichts(make_project, monkeypatch, engine):
    p = make_project()
    r0 = p.revision
    before = p.model_path.read_bytes()
    _fail_on(monkeypatch, "model.json")
    with pytest.raises(CadError) as e:
        _width(p, 90)
    assert e.value.code == "WRITE_FAILED"
    assert p.revision == r0 and p.model_path.read_bytes() == before
    assert not (p.history_dir / "pending.json").exists()
    assert not p.history_info()["can_undo"]


def test_veralteter_uebergang_wird_beim_oeffnen_verworfen(make_project, engine):
    p = make_project()
    r0 = p.revision
    (p.history_dir / "pending.json").write_text(json.dumps({"revision": "r0000000000000000", "index": {"undo": ["x"], "redo": []}}), encoding="utf-8")
    root = p.root
    p.close()
    q = pj.Project(root, engine)
    try:
        assert q.revision == r0 and not q.read_only and not q.history_info()["can_undo"]
        assert not (q.history_dir / "pending.json").exists()
    finally:
        q.close()


def test_undo_redo_ueber_ausstehenden_verlauf(make_project, monkeypatch):
    p = make_project()
    r0 = p.revision
    _width(p, 90)
    r1 = p.revision
    _fail_on(monkeypatch, "index.json")
    assert p.undo() == r0
    assert p.history_info()["can_redo"]
    assert p.redo() == r1
    assert p.history_info()["can_undo"]


def test_teilname_kollidiert_nicht_mit_sammeldateien():
    names = export_file_names(["assembly", "CON", "teile", "manifest", "lpt1", "halter"], ["stl", "step", "3mf", "bom"], True)
    assert len(names) == len(set(n.lower() for n in names)), names
    stems = part_file_stems(["assembly", "assembly_", "nul"])
    assert all(s not in RESERVED_STEMS for s in stems.values())
    assert len(set(stems.values())) == 3


def test_teil_namens_assembly_exportiert_getrennt(make_project):
    p = make_project("empty")
    p.apply([{"op": "add_part", "part": {"id": "assembly", "label": "Halter", "features": [{"id": "b", "op": "box", "size": [20, 10, 5]}]}},
             {"op": "add_part", "part": {"id": "deckel", "label": "Deckel", "features": [{"id": "b", "op": "box", "size": [20, 10, 2], "at": [40, 0, 0]}]}}],
            p.revision)
    p.export(None, ["step"], True, True)
    files = sorted(f.name for f in (p.root / "exports").rglob("*.step"))
    assert files == ["assembly.step", "assembly_.step", "deckel.step"], files
    from build123d import import_step
    single = next((p.root / "exports").rglob("assembly_.step"))
    assert len(import_step(str(single)).solids()) == 1
    whole = next((p.root / "exports").rglob("assembly.step"))
    assert len(import_step(str(whole)).solids()) == 2


def test_export_ohne_druckteil_ist_fehler(make_project):
    p = make_project("empty")
    for fm in (["stl"], ["step"], ["3mf"], ["stl", "step"]):
        with pytest.raises(CadError) as e:
            p.export(None, fm, False, True)
        assert e.value.code == "NOT_FOUND" and "Druckteil" in str(e.value)
    with pytest.raises(CadError) as e:
        p.export(None, [], False, True)
    assert e.value.code == "SCHEMA_INVALID"
    assert not any((p.root / "exports").rglob("*.stl")) if (p.root / "exports").exists() else True
