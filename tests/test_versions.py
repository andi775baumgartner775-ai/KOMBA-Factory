"""A-17: Versionen vergleichen und einzelne Teile mit Abhängigkeitsprüfung übernehmen."""
from __future__ import annotations

import warnings

import pytest

from cadwb.core.model import parse_model
from cadwb.service.insight import adopt_plan


def M(params, parts):
    return parse_model({"schema_version": 1, "units": "mm", "parameters": params, "parts": parts})


BOX = lambda pid, w: {"id": pid, "label": pid, "features": [{"id": "b", "op": "box", "size": [w, 10, 5]}]}


def test_adopt_adds_missing_parameters_in_dependency_order_and_keeps_differing():
    src = M({"a": {"value": 10}, "b": {"expr": {"mul": [{"ref": "a"}, 2]}}, "w": {"value": 33}},
            [{"id": "p", "label": "P", "features": [{"id": "b", "op": "box", "size": [{"ref": "b"}, {"ref": "w"}, 5]}]}])
    cur = M({"w": {"value": 44, "locked": True}}, [BOX("p", 20), BOX("q", 5)])
    plan = adopt_plan(src, cur, "p")
    ops = [c["op"] for c in plan["commands"]]
    assert ops == ["add_parameter", "add_parameter", "remove_part", "add_part"]
    assert [c["id"] for c in plan["commands"][:2]] == ["a", "b"]
    st = {d["parameter"]: d["status"] for d in plan["dependencies"]}
    assert st == {"a": "fehlt", "b": "fehlt", "w": "abweichend"}
    assert plan["replaces"] and plan["warnings"] and "w" in plan["warnings"][0]
    # anwenden: Ergebnis enthält Teil aus src, Parameter w bleibt gesperrt auf 44
    from cadwb.core.commands import apply_commands, parse_commands
    new = apply_commands(cur, parse_commands(plan["commands"]))
    assert new.parameters["w"].value == 44 and new.parameters["w"].locked
    assert [p.id for p in new.parts] == ["q", "p"]
    from cadwb.geometry.ops import op_build
    from cadwb.core.model import dump_model
    b = op_build(dump_model(new), mesh=False)
    assert b["parts"]["p"]["metrics"]["volume"] == pytest.approx(20 * 44 * 5)


def test_adopt_missing_part_and_unknown_part():
    from cadwb.core.errors import CadError
    src = M({}, [BOX("neu", 7)])
    plan = adopt_plan(src, M({}, [BOX("x", 1)]), "neu")
    assert [c["op"] for c in plan["commands"]] == ["add_part"] and not plan["replaces"]
    assert adopt_plan(src, src, "neu")["unchanged"]
    with pytest.raises(CadError):
        adopt_plan(src, src, "gibtsnicht")


def test_service_compare_and_adopt(tmp_path, monkeypatch):
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        from fastapi.testclient import TestClient
    from cadwb.service.app import State, create_app
    from cadwb.service.project import create_project
    from cadwb.service.worker import InProcessEngine
    monkeypatch.setenv("CADWB_DEBUG", "1")
    root = create_project(tmp_path / "Versionen", "empty")
    st = State(InProcessEngine(), 18767)
    st.open_project(root)
    base = "http://127.0.0.1:18767"
    c = TestClient(create_app(st), base_url=base)
    assert c.get(f"/launch?k={st.launch_key}", follow_redirects=False).status_code == 303
    c.headers.update({"X-CAD-UI": "1"})
    try:
        p = st.project
        r1 = p.apply([{"op": "add_part", "part": BOX("t", 20)}], p.revision, "Teil")["revision"]
        r2 = p.apply([{"op": "update_feature", "part": "t", "id": "b", "set": {"size": [30, 10, 5]}}], r1, "breiter")["revision"]
        v = c.get("/api/versions").json()["data"]
        assert v["current"] == r2 and r1 in [h["revision"] for h in v["history"]]
        d = c.get("/api/compare", params={"source": r1}).json()
        assert d["ok"], d
        t = next(x for x in d["data"]["parts"] if x["id"] == "t")
        assert t["change"] == "geometry" and t["volume_delta"] == pytest.approx(500)
        plan = c.get("/api/adopt", params={"source": r1, "part": "t"}).json()["data"]
        assert plan["base_revision"] == r2
        r = c.post("/api/commands", json={"base_revision": r2, "summary": "Teil t aus r1 übernommen", "commands": plan["commands"]}).json()
        assert r["ok"], r
        assert p.require_model().parts[0].features[0].size[0] == 20
        # Undo stellt den vorherigen Stand her
        assert c.post("/api/undo").json()["ok"] and p.require_model().parts[0].features[0].size[0] == 30
        # Variante daneben: UI darf vergleichen, Agent nicht
        assert c.post("/api/variant", json={"name": "Versionen Variante"}).json()["ok"]
        assert "Versionen Variante" in c.get("/api/versions").json()["data"]["siblings"]
        assert c.get("/api/compare", params={"source": "Versionen Variante"}).json()["ok"]
        agent = TestClient(c.app, base_url=base, headers={"X-CAD-Token": st.cli_token})
        assert agent.get("/api/versions").json()["data"]["siblings"] == []
        bad = agent.get("/api/compare", params={"source": "Versionen Variante"}).json()
        assert not bad["ok"] and bad["errors"][0]["code"] == "FORBIDDEN_FOR_AGENT"
        assert agent.get("/api/compare", params={"source": r1}).json()["ok"]
        # Agent darf die Übernahme nur vorschlagen; /api/commands ist gesperrt
        assert agent.post("/api/commands", json={"base_revision": p.revision, "commands": plan["commands"]}).status_code == 403
        nf = c.get("/api/compare", params={"source": "../x"}).json()
        assert not nf["ok"]
    finally:
        st.project.close()
