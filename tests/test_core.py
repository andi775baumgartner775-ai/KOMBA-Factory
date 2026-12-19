"""Datenvertrag, Ausdruecke, Befehle, Revisionen."""
import json
import math

import pytest

from cadwb.core import templates
from cadwb.core.commands import apply_commands, parse_batch, parse_commands, revision_of
from cadwb.core.errors import CadError
from cadwb.core.jsonio import loads_strict
from cadwb.core.model import dump_model, json_schema, parse_model
from cadwb.core.validate import validate_semantics

from .conftest import ROOT


def codes(e: CadError):
    return {i.code for i in e.issues}


def test_example_file_is_literal_and_valid():
    data = loads_strict((ROOT / "examples" / "plate" / "model.json").read_text(encoding="utf-8"))
    assert data == templates.plate()
    m = parse_model(data)
    validate_semantics(m)


def test_duplicate_key_rejected():
    with pytest.raises(CadError) as e:
        loads_strict('{"a": 1, "a": 2}')
    assert e.value.code == "DUPLICATE_KEY"


def test_nan_rejected():
    with pytest.raises(CadError) as e:
        loads_strict('{"a": NaN}')
    assert e.value.code == "NOT_FINITE"


def test_unknown_field_rejected():
    d = templates.plate()
    d["parts"][0]["colour"] = "#ffffff"
    with pytest.raises(CadError) as e:
        parse_model(d)
    assert "colour" in e.value.issues[0].message


def test_higher_schema_version_read_only():
    d = templates.plate()
    d["schema_version"] = 2
    with pytest.raises(CadError) as e:
        parse_model(d)
    assert e.value.code == "SCHEMA_VERSION_UNSUPPORTED"


def test_revision_ignores_number_format_and_key_order():
    a = templates.plate()
    b = json.loads(json.dumps(a))
    b["parameters"]["width"]["value"] = 80.0
    b["parts"][0] = dict(reversed(list(b["parts"][0].items())))
    assert revision_of(parse_model(a)) == revision_of(parse_model(b))


def test_feature_order_changes_revision():
    a = templates.enclosure()
    b = templates.enclosure()
    b["parts"].reverse()
    assert revision_of(parse_model(a)) != revision_of(parse_model(b))


def test_expression_errors():
    d = templates.plate()
    d["parameters"]["a"] = {"expr": {"ref": "b"}}
    d["parameters"]["b"] = {"expr": {"add": [{"ref": "a"}, 1]}}
    with pytest.raises(CadError) as e:
        validate_semantics(parse_model(d))
    assert "REF_CYCLE" in codes(e.value)

    d = templates.plate()
    d["parameters"]["a"] = {"expr": {"div": [1, 0]}}
    with pytest.raises(CadError) as e:
        validate_semantics(parse_model(d))
    assert "DIV_ZERO" in codes(e.value)

    d = templates.plate()
    d["parts"][0]["features"][0]["size"][0] = {"ref": "missing"}
    with pytest.raises(CadError) as e:
        validate_semantics(parse_model(d))
    assert "REF_MISSING" in codes(e.value)

    deep = 1
    for _ in range(20):
        deep = {"add": [deep, 1]}
    d = templates.plate()
    d["parameters"]["a"] = {"expr": deep}
    with pytest.raises(CadError) as e:
        parse_model(d)
    assert "EXPR_TOO_DEEP" in codes(e.value)

    d = templates.plate()
    d["parameters"]["a"] = {"expr": "width * 2"}
    with pytest.raises(CadError):
        parse_model(d)


def test_derived_parameter_read_only():
    m = parse_model(templates.enclosure())
    with pytest.raises(CadError) as e:
        apply_commands(m, parse_commands([{"op": "set_parameter", "id": "inner_w", "value": 70}]))
    assert e.value.code == "READ_ONLY"


def test_out_of_range_wall():
    m = parse_model(templates.enclosure())
    with pytest.raises(CadError) as e:
        apply_commands(m, parse_commands([{"op": "set_parameter", "id": "wall", "value": 30}]))
    assert e.value.code == "OUT_OF_RANGE"


def test_agent_cannot_touch_locks_requirements_settings():
    m = parse_model(templates.enclosure())
    m = apply_commands(m, parse_commands([{"op": "set_parameter_meta", "id": "wall", "locked": True}]), "user")
    for cmd, code in [
        ({"op": "set_parameter", "id": "wall", "value": 3}, "LOCKED"),
        ({"op": "set_parameter_meta", "id": "wall", "locked": False}, "FORBIDDEN_FOR_AGENT"),
        ({"op": "set_settings", "settings": {"min_wall": 0.4}}, "FORBIDDEN_FOR_AGENT"),
        ({"op": "remove_requirement", "id": "rim_fits_height"}, "FORBIDDEN_FOR_AGENT"),
    ]:
        with pytest.raises(CadError) as e:
            apply_commands(m, parse_commands([cmd]), "agent")
        assert e.value.code == code, cmd


def test_batch_rejects_generic_commands():
    with pytest.raises(CadError):
        parse_batch({"base_revision": "r1", "summary": "x", "commands": [{"op": "write_file", "path": "a"}]})
    with pytest.raises(CadError):
        parse_batch({"base_revision": "r1", "summary": "x", "commands": [{"op": "set_parameter", "id": "a", "value": 1,
                                                                         "shell": "rm"}]})


def test_a02_a03_width_change_values():
    m = parse_model(templates.enclosure())
    new = apply_commands(m, parse_commands([{"op": "set_parameter", "id": "width", "value": 90}]))
    env = validate_semantics(new)
    assert env.values["inner_w"] == pytest.approx(86)
    assert env.values["rim_out_w"] == pytest.approx(85.6)


def test_a04_clearance_values():
    m = parse_model(templates.enclosure())
    new = apply_commands(m, parse_commands([{"op": "set_parameter", "id": "clearance", "value": 0.25}]), "agent")
    env = validate_semantics(new)
    assert env.values["rim_out_w"] == pytest.approx(75.5)
    assert env.values["rim_out_d"] == pytest.approx(45.5)


def test_remove_parameter_with_dependents_blocked():
    m = parse_model(templates.enclosure())
    with pytest.raises(CadError) as e:
        apply_commands(m, parse_commands([{"op": "remove_parameter", "id": "wall"}]))
    assert e.value.code == "HAS_DEPENDENTS"


def test_rotation_order_intrinsic_xyz():
    import numpy as np

    from cadwb.core.expr import Env
    from cadwb.core.model import Pose
    from cadwb.geometry.build import pose_matrix
    m = parse_model(templates.plate())
    env = Env(m)
    M = pose_matrix(Pose(rotation=(90, 90, 0)), env)[:3, :3]
    rx = np.array([[1, 0, 0], [0, 0, -1], [0, 1, 0]])
    ry = np.array([[0, 0, 1], [0, 1, 0], [-1, 0, 0]])
    assert np.allclose(M, rx @ ry)
    assert not np.allclose(M, ry @ rx)


def test_json_schema_generated():
    s = json_schema()
    assert "Expr" in s["$defs"]
    assert s["additionalProperties"] is False


def test_dump_roundtrip_stable():
    for t in ("plate", "enclosure", "empty"):
        m = parse_model(templates.TEMPLATES[t]())
        assert parse_model(dump_model(m)) == m
