"""TEST-03 / ARCH-05: Schema-Parität und ein gemeinsamer Vertragstest über App, CLI/Agent, MCP und Geisto.

Alle vier Wege gehen über dieselben Dienstrouten und dieselbe Befehlslogik: gleiche Befehle ergeben dasselbe
Modell, gleiche Fehler ergeben dieselben Fehlercodes, Agentenverbote gelten auf allen Agentenwegen.
"""
from __future__ import annotations

import json
import re
import warnings
from pathlib import Path

import pytest

from cadwb.core.commands import Command, Batch  # noqa: F401
from cadwb.core.model import json_schema, schema_for

ROOT = Path(__file__).resolve().parents[1]


def test_committed_schema_matches_python_source():
    """Die TypeScript-Typen der Oberfläche entstehen aus diesen Dateien; sie dürfen nicht hinter dem Kern zurückbleiben."""
    model = json.loads((ROOT / "ui" / "schema" / "model.schema.json").read_text(encoding="utf-8"))
    cmd = json.loads((ROOT / "ui" / "schema" / "command.schema.json").read_text(encoding="utf-8"))
    assert model == json.loads(json.dumps(json_schema())), "ui/schema/model.schema.json veraltet: npm run gen-types"
    assert cmd == json.loads(json.dumps(schema_for(Command))), "ui/schema/command.schema.json veraltet: npm run gen-types"
    ts = (ROOT / "ui" / "src" / "types" / "command.ts").read_text(encoding="utf-8")
    ops = set(re.findall(r'"op":\s*\{\s*"const":\s*"([a-z_]+)"', json.dumps(cmd))) or \
        {o for d in cmd.get("$defs", {}).values() for o in [d.get("properties", {}).get("op", {}).get("const")] if o}
    assert ops, "keine Befehle im Schema gefunden"
    for op in ops:
        assert f'"{op}"' in ts, f"Befehl {op} fehlt in den TypeScript-Typen"


def _routes(app) -> set[tuple[str, str]]:
    out = set()
    for r in app.routes:
        for m in getattr(r, "methods", None) or []:
            out.add((m, re.sub(r"\{[^}]+\}", "{}", r.path)))
    return out


def test_cli_mcp_assistant_use_existing_routes():
    from cadwb.service.app import State, create_app
    from cadwb.service.worker import InProcessEngine
    routes = _routes(create_app(State(InProcessEngine(), 18770)))
    used: set[tuple[str, str]] = set()
    for f in ("cadwb/cli/main.py", "cadwb/mcp/server.py", "cadwb/ai/assistant.py"):
        src = (ROOT / f).read_text(encoding="utf-8")
        for m, path in re.findall(r'"(GET|POST)",\s*"(/api/[a-z0-9_/\-]+)', src):
            used.add((m, path))
        for path in re.findall(r'get\("(/api/[a-z0-9_/\-]+)"', src):
            used.add(("GET", path))
        for path in re.findall(r'lib_post\("(/api/[a-z0-9_/\-]+)"', src):
            used.add(("POST", path))
    assert len(used) > 15
    missing = {u for u in used if u not in routes and (u[0], u[1].rstrip("/") + "/{}") not in routes}
    assert not missing, f"Routen fehlen im Dienst: {sorted(missing)}"


class _Backend:
    def __init__(self, client):
        self.c = client

    def request(self, method, path, body=None):
        r = self.c.request(method, path, json=body) if body is not None else self.c.request(method, path)
        return r.json()


@pytest.fixture()
def svc(tmp_path, monkeypatch):
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        from fastapi.testclient import TestClient
    from cadwb.service.app import State, create_app
    from cadwb.service.project import create_project
    from cadwb.service.worker import InProcessEngine
    root = create_project(tmp_path / "Vertrag", "enclosure")
    st = State(InProcessEngine(), 18771)
    st.open_project(root)
    base = "http://127.0.0.1:18771"
    ui = TestClient(create_app(st), base_url=base)
    assert ui.get(f"/launch?k={st.launch_key}", follow_redirects=False).status_code == 303
    ui.headers.update({"X-CAD-UI": "1"})
    agent = TestClient(ui.app, base_url=base, headers={"X-CAD-Token": st.cli_token})
    yield st, ui, agent
    st.project.close()


def test_same_commands_same_result_on_all_four_paths(svc):
    from cadwb.ai.assistant import Assistant
    from cadwb.mcp.server import TOOLS
    st, ui, agent = svc
    cmds = [{"op": "set_parameter", "id": "width", "value": 92}, {"op": "set_parameter", "id": "depth", "value": 61}]
    base = st.project.revision

    def state():
        s = ui.get("/api/state").json()["data"]
        return json.dumps(s["model"], sort_keys=True)

    def accept(env):
        assert env["ok"], env["errors"]
        pid = env["data"]["id"]
        h = ui.get(f"/api/proposals/{pid}").json()["data"]["content_hash"]  # Mensch prüft, dann Annahme
        r = ui.post(f"/api/proposals/{pid}/accept", json={"content_hash": h}).json()
        assert r["ok"], r["errors"]

    results = {}
    # 1 App (Mensch)
    r = ui.post("/api/commands", json={"base_revision": base, "summary": "x", "commands": cmds}).json()
    assert r["ok"]
    results["app"] = state()
    assert ui.post("/api/undo", json={}).json()["ok"] and st.project.revision == base
    # 2 CLI/externer Agent über HTTP (gleiche Route wie cad-cli propose)
    accept(agent.post("/api/proposals", json={"base_revision": base, "summary": "x", "commands": cmds}).json())
    results["cli"] = state()
    ui.post("/api/undo", json={})
    # 3 MCP-Werkzeug
    tool = {t.name: t for t in TOOLS}["vorschlag_anlegen"]
    accept(tool.fn(_Backend(agent), {"base_revision": st.project.revision, "summary": "x", "commands": cmds}))
    results["mcp"] = state()
    ui.post("/api/undo", json={})
    # 4 Geisto (lokaler Assistent, gleicher Werkzeugweg ohne Modellaufruf)
    a = Assistant(_Backend(agent), "http://127.0.0.1:1234", "test", "x")
    accept(a._tool("vorschlag_anlegen", {"base_revision": st.project.revision, "summary": "x", "commands": cmds}))
    results["geisto"] = state()
    assert len(set(results.values())) == 1, {k: v[:80] for k, v in results.items()}
    assert '"value": 92' in results["app"].replace(":92", ": 92")

    # gleiche Fehler auf allen Wegen
    bad = [{"op": "set_parameter", "id": "gibtsnicht", "value": 1}]
    rev = st.project.revision
    codes = {
        "app": ui.post("/api/commands", json={"base_revision": rev, "commands": bad}).json()["errors"][0]["code"],
        "cli": agent.post("/api/proposals", json={"base_revision": rev, "summary": "", "commands": bad}).json()["errors"][0]["code"],
        "mcp": tool.fn(_Backend(agent), {"base_revision": rev, "commands": bad})["errors"][0]["code"],
        "geisto": a._tool("vorschlag_anlegen", {"base_revision": rev, "commands": bad})["errors"][0]["code"],
    }
    assert len(set(codes.values())) == 1, codes
    # Agentenverbot gilt auf allen Agentenwegen, der Mensch darf
    lock = [{"op": "set_parameter_meta", "id": "width", "locked": True}]
    forb = {
        "cli": agent.post("/api/proposals", json={"base_revision": rev, "summary": "", "commands": lock}).json()["errors"][0]["code"],
        "mcp": tool.fn(_Backend(agent), {"base_revision": rev, "commands": lock})["errors"][0]["code"],
        "geisto": a._tool("vorschlag_anlegen", {"base_revision": rev, "commands": lock})["errors"][0]["code"],
    }
    assert set(forb.values()) == {"FORBIDDEN_FOR_AGENT"}, forb
    assert ui.post("/api/commands", json={"base_revision": rev, "commands": lock}).json()["ok"]
