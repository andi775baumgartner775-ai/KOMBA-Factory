"""MCP über stdio (B-09/B-10/B-19/B-20): echter Prozess, echtes Protokoll, gleiche Rechte wie die CLI."""
import json
import os
import subprocess
import sys
from pathlib import Path

from cadwb.service.project import Project, create_project
from cadwb.service.worker import InProcessEngine

ROOT = Path(__file__).resolve().parents[1]


class Client:
    def __init__(self, project: Path, env: dict[str, str]):
        self.p = subprocess.Popen([sys.executable, "-m", "cadwb.mcp.server", "--project", str(project)],
                                  stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                                  env=env, cwd=str(ROOT), text=True, encoding="utf-8")
        self.n = 0

    def rpc(self, method, params=None, notify=False):
        msg = {"jsonrpc": "2.0", "method": method}
        if params is not None:
            msg["params"] = params
        if not notify:
            self.n += 1
            msg["id"] = self.n
        self.p.stdin.write(json.dumps(msg) + "\n")
        self.p.stdin.flush()
        if notify:
            return None
        line = self.p.stdout.readline()
        assert line, self.p.stderr.read()
        r = json.loads(line)
        assert r["id"] == self.n
        return r

    def tool(self, name, **args):
        r = self.rpc("tools/call", {"name": name, "arguments": args})
        res = r["result"]
        assert res["content"][0]["type"] == "text"
        body = json.loads(res["content"][0]["text"])
        assert body == res["structuredContent"]
        return body, res["isError"]

    def close(self):
        self.p.stdin.close()
        self.p.wait(30)


def test_mcp_stdio_end_to_end(tmp_path):
    proj = create_project(tmp_path / "MCP Gehäuse", "enclosure")
    env = {**os.environ, "PYTHONPATH": str(ROOT), "CADWB_STATE_DIR": os.environ["CADWB_STATE_DIR"]}
    c = Client(proj, env)
    try:
        init = c.rpc("initialize", {"protocolVersion": "2025-06-18", "capabilities": {}, "clientInfo": {"name": "test", "version": "1"}})
        assert init["result"]["protocolVersion"] == "2025-06-18"
        assert init["result"]["serverInfo"]["name"] == "komba-factory"
        c.rpc("notifications/initialized", notify=True)
        assert c.rpc("ping")["result"] == {}
        tools = {t["name"]: t for t in c.rpc("tools/list")["result"]["tools"]}
        assert {"faehigkeiten", "kontext", "auswahl", "pins", "anforderungen", "teil", "pruefen", "vorschlag_anlegen",
                "vorschlag_vergleich", "schnellpruefung", "schichten_berechnen", "schichten_status"} <= set(tools)
        # kein Werkzeug zum Annehmen, Rückgängig, für Profile oder Sperren
        assert not any(k in n for n in tools for k in ("annehm", "accept", "undo", "profil", "sperr", "druckstart"))
        assert tools["kontext"]["annotations"]["readOnlyHint"] is True

        cap, err = c.tool("faehigkeiten")
        assert not err and "Vorschläge annehmen" in cap["data"]["agent_forbidden"]
        ctx, err = c.tool("kontext")
        assert not err and ctx["data"]["units"] == "mm"
        rev = ctx["data"]["revision"]
        part, err = c.tool("teil", part="case")
        assert not err and part["data"]["metrics"]["bbox"]["size"][0] == 80
        chk, err = c.tool("pruefen")
        assert not err and "summary" in chk["data"]
        sel, err = c.tool("auswahl")
        assert not err and sel["data"]["current"] is False  # niemand hat etwas ausgewählt

        # Vorschlag anlegen (Projekt bleibt unverändert), vergleichen
        before = (proj / "model.json").read_bytes()
        pr, err = c.tool("vorschlag_anlegen", base_revision=rev, summary="Breite 90",
                         commands=[{"op": "set_parameter", "id": "width", "value": 90}])
        assert not err and pr["ok"], pr
        assert (proj / "model.json").read_bytes() == before
        pid = pr["data"]["id"]
        d, err = c.tool("vorschlag_vergleich", proposal=pid)
        assert not err and d["data"]["proposal"]["id"] == pid

        # Verbotene Änderung (Sperre setzen) und manipulierte Eingaben werden abgewiesen
        bad, err = c.tool("vorschlag_anlegen", base_revision=rev, summary="Sperre",
                          commands=[{"op": "set_parameter_meta", "id": "width", "locked": True}])
        assert err and bad["errors"][0]["code"] == "FORBIDDEN_FOR_AGENT", bad
        bad, err = c.tool("teil", part="case", extra="x")
        assert err and bad["errors"][0]["code"] == "SCHEMA_INVALID"
        bad, err = c.tool("vorschlag_anlegen", base_revision="r0000000000000000", commands=[{"op": "set_parameter", "id": "width", "value": 91}])
        assert err and bad["errors"][0]["code"] == "REVISION_CONFLICT", bad
        unknown = c.rpc("tools/call", {"name": "annehmen", "arguments": {}})
        assert unknown["error"]["code"] == -32602
        assert c.rpc("resources/list")["error"]["code"] == -32601

        # Schichten ohne vom Menschen gewähltes Profil: abgewiesen, keine Annahme
        s, err = c.tool("schichten_berechnen")
        assert err and s["errors"][0]["code"] in ("PROFILE_MISSING", "ENGINE_MISSING")
        q, err = c.tool("schnellpruefung")
        assert not err and q["data"]["threshold_deg"] is None and "inseln" in q["data"]["unchecked"]
    finally:
        c.close()
    # Zwischen den Aufrufen hält der MCP-Server keine Projektsperre: die App kann das Projekt öffnen
    p = Project(proj, InProcessEngine())
    p.close()
