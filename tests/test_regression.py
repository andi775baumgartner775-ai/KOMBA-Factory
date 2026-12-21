import pytest

from cadwb.core import templates
from cadwb.core.errors import CadError
from cadwb.core.jsonio import simulate_write_failure
from cadwb.geometry.export import verify_step
from cadwb.geometry.ops import op_export
from cadwb.service.project import Project, create_project
from cadwb.service.worker import InProcessEngine


@pytest.fixture(autouse=True)
def local_state(tmp_path, monkeypatch):
    monkeypatch.setenv("CADWB_STATE_DIR", str(tmp_path / "state"))


def test_history_write_failure(tmp_path):
    root = create_project(tmp_path / "case", "enclosure")
    p = Project(root, InProcessEngine())
    old = p.revision
    try:
        simulate_write_failure("index.json")
        try:
            p.apply([{"op": "set_parameter", "id": "width", "value": 90}], old)
        except CadError as err:
            assert err.issues[0].code == "WRITE_FAILED"
    finally:
        p.close()
    reopened = Project(root, InProcessEngine())
    try:
        if reopened.revision != old:
            assert reopened.history_info()["can_undo"]
            assert reopened.undo() == old
    finally:
        reopened.close()


def test_part_named_assembly(tmp_path):
    model = templates.enclosure()
    model["parts"][0]["id"] = "assembly"
    folder = tmp_path / "step"
    manifest = op_export(model, str(folder), None, ["step"], True)["manifest"]
    part = manifest["exported"][0]["step_file"]
    assert verify_step(folder / part)["solids"] == 1
    assert part != manifest["assembly_step"]["file"]


def test_empty_export(tmp_path):
    p = Project(create_project(tmp_path / "empty", "empty"), InProcessEngine())
    try:
        with pytest.raises(CadError):
            p.export(None, ["step", "stl"], False, False)
    finally:
        p.close()


def test_crash_before_history_index(tmp_path, monkeypatch):
    root = create_project(tmp_path / "crash", "plate")
    p = Project(root, InProcessEngine())
    old = p.revision

    def crash(*args):
        raise SystemExit

    monkeypatch.setattr(p, "_write_index", crash)
    with pytest.raises(SystemExit):
        p.apply([{"op": "set_parameter", "id": "width", "value": 90}], old)
    p.close()
    p = Project(root, InProcessEngine())
    try:
        assert p.revision != old
        assert p.undo() == old
    finally:
        p.close()


@pytest.mark.parametrize("transition", ["undo", "redo"])
def test_failed_history_move(make_project, transition):
    p = make_project("plate")
    p.apply([{"op": "set_parameter", "id": "width", "value": 90}], p.revision)
    if transition == "redo":
        p.undo()
    before = (p.revision, p.history_info())
    simulate_write_failure("index.json")
    with pytest.raises(CadError):
        getattr(p, transition)()
    assert before == (p.revision, p.history_info())
    p._check_disk_unchanged()
