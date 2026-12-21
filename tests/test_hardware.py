from collections import Counter

import pytest

from cadwb.core.hardware import hardware
from cadwb.geometry.ops import op_metrics
from cadwb.service.library import catalog, run


@pytest.mark.parametrize("key", hardware())
def test_hardware_model(key):
    item = hardware()[key]
    assert item["model"]["parts"][0]["role"] == "reference"
    assert len(key) <= 48
    result = op_metrics(item["model"])
    assert not result["errors"]
    assert result["parts"]["body"]["metrics"]["volume"] > 0


def test_bearing_and_matching_seat(make_project):
    p = make_project("empty")
    for key, prefix, offset in [("seat_ball_608", "housing", [0, 0, 0]), ("ref_ball_608", "bearing", [0, 0, 3])]:
        result = run(
            p,
            "generate",
            {"key": key, "base_revision": p.revision, "prefix": prefix, "offset": offset, "propose": True},
        )
        proposal = p.get_proposal(result["proposal"])
        p.accept_proposal(proposal["id"], proposal["content_hash"])
    exported = p.export(None, ["step"], False, False)["manifest"]
    assert [e["id"] for e in exported["exported"]] == ["housing_body"]
    assert [e["id"] for e in exported["excluded"]] == ["bearing_body"]
    assert exported["assembly_step"]["solids"] == 1


def test_catalog_search_and_cache():
    counts = Counter(x["kind"] for x in catalog())
    assert counts["reference"] >= 696 and counts["mechanism"] >= 40 and counts["part"] >= 125
    items = catalog("608 kugellager", kind="reference", compact=True)
    assert [x["id"] for x in items] == ["ref_ball_608"]
    assert "model" not in items[0]
    assert catalog(key=items[0]["id"])[0]["model"]["parts"][0]["role"] == "reference"
    assert catalog("bajonett", kind="mechanism")[0]["id"] == "bayonet"


def test_motion_coordinates():
    from math import cos, dist, radians, sin

    from cadwb.core.library import recipes
    from cadwb.core.mechanisms import sample_poses

    items = recipes()
    wrist_x = items["crank_slider"]["model"]["parts"][2]["features"][1]["at"][0]
    for angle in range(0, 361, 15):
        p = sample_poses(items["crank_slider"]["motion"], angle, [42, -9, 3])
        x, y, _ = p[1]["translation"]
        assert x == pytest.approx(42 + 8 * cos(radians(angle)))
        assert y == pytest.approx(-9 + 8 * sin(radians(angle)))
        assert dist((x, y), (wrist_x + p[2]["translation"][0], -9)) == pytest.approx(28)
    assert sample_poses(items["bayonet"]["motion"], 120, [1, 2, 3])[1] == {
        "translation": [1, 2, 3],
        "rotation": [0, 0, 90],
    }
    assert sample_poses(items["spur_18_36"]["motion"], 20, [1, 2, 3])[1] == {
        "translation": [55, 2, 3],
        "rotation": [0, 0, -10],
    }


def test_moving_parts_reuse_mesh_with_distinct_matrices():
    from cadwb.core.library import recipes
    from cadwb.geometry.ops import op_build

    model = recipes()["crank"]["model"]
    first = op_build(model)["parts"]["arm"]
    model["parts"][1]["assembly_pose"] = {"rotation": [0, 0, 35]}
    second = op_build(model)["parts"]["arm"]
    assert first["mesh"] is second["mesh"]
    assert first["matrices"]["assembly"] != second["matrices"]["assembly"]


def test_sweep_hits_obstacle_only_between_endpoints(make_project):
    p = make_project("empty")
    # At 90 degrees the crank arm reaches this post, away from its starting pose.
    obstacle = {
        "id": "stop",
        "label": "Anschlag",
        "features": [{"id": "post", "op": "box", "at": [-1, 18, 0], "size": [2, 2, 8]}],
    }
    p.apply([{"op": "add_part", "part": obstacle}], p.revision)
    revision = p.revision
    from cadwb.core.errors import CadError

    with pytest.raises(CadError, match="Bewegungsprüfung"):
        run(p, "generate", {"key": "crank", "prefix": "m", "base_revision": revision, "propose": True})
    assert p.revision == revision and not p.list_proposals()
