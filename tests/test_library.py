import pytest

from cadwb.core.errors import CadError
from cadwb.core.library import recipes
from cadwb.geometry.ops import op_report
from cadwb.service.library import catalog, run


@pytest.mark.parametrize("key", recipes())
def test_geometry(key):
    report = op_report(recipes()[key]["model"])
    assert not report["blocking"]
    assert not [c for c in report["checks"] if c["status"] in ("error", "fail")]


@pytest.mark.parametrize("key", recipes())
def test_insert(make_project, key):
    p = make_project("empty")
    before = p.revision
    result = run(
        p, "generate", {"key": key, "prefix": "m", "base_revision": before, "propose": True, "offset": [40, 50, 0]}
    )
    assert p.revision == before
    assert result["volume_mm3"] > 0
    prop = p.get_proposal(result["proposal"])
    assert prop["status"] == "valid"
    assert result["validation"] == ("V2" if recipes()[key]["motion"] else "V1")
    p.accept_proposal(prop["id"], prop["content_hash"])
    assert p.undo() == before


def test_capture(make_project):
    p = make_project("plate")
    args = {"base_revision": p.revision, "label": "Probe", "outcome": "pass"}
    with pytest.raises(CadError):
        run(p, "capture", args)
    uid = run(
        p,
        "capture",
        dict(**args, material="PLA", printer="Test", nozzle=0.4, layer=0.2, note="passt", evidence="Testbericht"),
    )["id"]
    assert catalog("Probe")[0]["passed"] == 1
    assert catalog(key=uid)[0]["trials"][0]["material"] == "PLA"
    p2 = make_project("empty", "Other")
    assert (
        run(p2, "generate", {"key": uid, "prefix": "b", "base_revision": p2.revision, "values": {"width": 70}})[
            "validation"
        ]
        == "V1"
    )


def test_compare(make_project):
    p = make_project("plate")
    r = run(
        p, "compare", {"base_revision": p.revision, "parameter": "width", "values": [5, 60, 90], "propose": True}
    )
    assert "errors" in r["trials"][0]
    assert r["best"]["value"] == 60
    assert r["proposal"]


@pytest.mark.parametrize("key", recipes())
def test_print_analysis_and_roundtrip(key, tmp_path):
    from cadwb.geometry.ops import op_analysis, op_export

    model = recipes()[key]["model"]
    analysis = op_analysis(model)
    for result in analysis["parts"].values():
        assert result["samples"] > 0
        assert len(result["orientations"]) == 6
    m = op_export(model, str(tmp_path / "out"), None, ["stl", "step", "3mf"], True)["manifest"]
    assert m["assembly_step"]["ok"]
    assert len(set(m["files"])) == len(m["files"])
    assert all(p["3mf"]["ok"] and p["stl"]["ok"] for p in m["exported"])


def test_analysis_wall():
    from cadwb.geometry.ops import op_analysis

    model = recipes()["plate"]["model"]
    model["settings"] = {"min_wall": 3.1}
    r = op_analysis(model)["parts"]["plate"]
    assert r["min_sample_mm"] == pytest.approx(3)
    assert r["below_limit"]
    assert r["current"]["overhang_mm2"] == 0
    assert r["current"]["contact_mm2"] > 3900


def test_capture_constraints(make_project):
    p = make_project("enclosure")
    saved = run(p, "capture", {"base_revision": p.revision, "label": "Mein Gehäuse"})
    target = make_project("empty", "target")
    args = {"base_revision": target.revision, "key": saved["id"], "prefix": "case1"}
    with pytest.raises(CadError):
        run(target, "generate", dict(**args, values={"rim_h": 45}))
    r = run(target, "generate", args)
    assert r["source_checks"]
    assert all(c["op"] in ("add_part", "add_parameter") for c in r["batch"]["commands"])


@pytest.mark.parametrize("fmt", ["step", "stl"])
def test_embedded_roundtrip(tmp_path, fmt):
    import base64

    from cadwb.geometry.ops import op_export, op_metrics

    folder = tmp_path / "test"
    op_export(recipes()["plate"]["model"], str(folder), None, [fmt], True)
    payload = base64.b64encode((folder / ("plate." + fmt)).read_bytes()).decode()
    data = recipes()["plate"]["model"]
    data["parts"][0]["features"] = [{"id": "imported", "op": fmt, "data": payload}]
    result = op_metrics(data)
    assert result["parts"]["plate"]["metrics"]["bbox"]["size"] == [80, 50, 3]


def test_agent_recipe_keeps_library_and_project_unchanged(make_project):
    p = make_project("empty")
    before = p.revision
    keys = [x["id"] for x in catalog()]
    args = {"base_revision": before, "key": "custom", "recipe": recipes()["plate"]["model"], "prefix": "self"}
    trial = run(p, "generate", {**args, "values": {"width": 73}})
    assert trial["validation"] == "V1"
    assert trial["batch"]["commands"][0]["id"] == "self_width"
    with pytest.raises(CadError):
        run(p, "generate", {**args, "values": {"width": 12}})
    assert p.revision == before and not p.list_proposals()
    assert [x["id"] for x in catalog()] == keys
