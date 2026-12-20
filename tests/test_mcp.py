"""MCP über stdio (B-09/B-10/B-19/B-20): echter Prozess, echtes Protokoll, gleiche Rechte wie die CLI."""
import json
import math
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
        assert not err and q["data"]["threshold_deg"] is None and "duenne_waende" in q["data"]["unchecked"]
    finally:
        c.close()
    # Zwischen den Aufrufen hält der MCP-Server keine Projektsperre: die App kann das Projekt öffnen
    p = Project(proj, InProcessEngine())
    p.close()


def test_mcp_components_dependencies_variants(tmp_path):
    """B-09: Komponentensuche, Einfüge-/Tauschplan, Abhängigkeiten, Variantenvergleich, Bewegung, Messreihen über MCP."""
    proj = create_project(tmp_path / "MCP Komponenten", "enclosure")
    p = Project(proj, InProcessEngine())
    try:
        old_rev = p.revision
        p.apply([{"op": "set_parameter", "id": "width", "value": 90}], p.revision, "Breite 90")
    finally:
        p.close()
    env = {**os.environ, "PYTHONPATH": str(ROOT), "CADWB_STATE_DIR": os.environ["CADWB_STATE_DIR"]}
    c = Client(proj, env)
    try:
        c.rpc("initialize", {"protocolVersion": "2025-06-18", "capabilities": {}, "clientInfo": {"name": "t", "version": "1"}})
        tools = {t["name"] for t in c.rpc("tools/list")["result"]["tools"]}
        assert {"komponenten_suchen", "komponente", "komponente_einfuegen_plan", "komponente_tauschen_plan", "abhaengigkeiten",
                "versionen", "variantenvergleich", "bewegung_pruefen", "messreihen_auswerten"} <= tools
        cap, _ = c.tool("faehigkeiten")
        assert cap["data"]["not_available"] == []
        s, err = c.tool("komponenten_suchen", q="608")
        assert not err and s["data"]["items"][0]["id"] == "lager_608"
        it, err = c.tool("komponente", id="nema17")
        assert not err and it["data"]["item"]["values"]["laenge"]["status"] == "unbekannt"
        plan, err = c.tool("komponente_einfuegen_plan", item="lager_608", part="lager")
        assert not err and plan["data"]["commands"][-1]["op"] == "add_part"
        ctx, _ = c.tool("kontext")
        pr, err = c.tool("vorschlag_anlegen", base_revision=ctx["data"]["revision"], summary="Lager", commands=plan["data"]["commands"])
        assert not err and pr["ok"], pr
        unk, err = c.tool("komponente_einfuegen_plan", item="nema17", part="motor")
        assert err and unk["errors"][0]["code"] == "VALUE_UNKNOWN"
        dep, err = c.tool("abhaengigkeiten", id="width")
        assert not err and dep["data"]["kind"] == "parameter" and "case" in dep["data"]["parts"]
        dp, err = c.tool("abhaengigkeiten", id="case")
        assert not err and "width" in dp["data"]["parameters"]
        vs, err = c.tool("versionen")
        assert not err and any(h.get("revision") == old_rev or old_rev in json.dumps(h) for h in vs["data"]["history"])
        cmp_, err = c.tool("variantenvergleich", source=old_rev)
        assert not err and cmp_["ok"], cmp_
        assert "90" in json.dumps(cmp_["data"]) and "80" in json.dumps(cmp_["data"])
        m, err = c.tool("messreihen_auswerten")
        assert not err and "gruppen" in m["data"]
        mo, err = c.tool("bewegung_pruefen", motion="gibtsnicht")
        assert err
    finally:
        c.close()


def test_mcp_agent_view_distance_sketch(tmp_path):
    """KI-Steuerung für Agenten: Bild (MCP-Bildinhalt), Schnitt, exakter Abstand, Skizze lösen, Rechte unverändert."""
    import base64
    proj = create_project(tmp_path / "MCP Ansicht", "enclosure")
    env = {**os.environ, "PYTHONPATH": str(ROOT), "CADWB_STATE_DIR": os.environ["CADWB_STATE_DIR"]}
    c = Client(proj, env)
    try:
        c.rpc("initialize", {"protocolVersion": "2025-06-18", "capabilities": {}, "clientInfo": {"name": "t", "version": "1"}})
        tools = {t["name"]: t for t in c.rpc("tools/list")["result"]["tools"]}
        for n in ("ansicht", "abstand", "skizze_loesen", "zugang_pruefen", "referenz_kandidaten"):
            assert tools[n]["annotations"]["readOnlyHint"] is True
        r = c.rpc("tools/call", {"name": "ansicht", "arguments": {"views": ["iso", "oben"], "width": 320, "height": 240,
                                                                     "section": {"axis": "Y", "offset": 25}}})["result"]
        assert not r["isError"]
        body = json.loads(r["content"][0]["text"])
        img = [x for x in r["content"] if x["type"] == "image"]
        assert len(img) == 1 and img[0]["mimeType"] == "image/png"
        png = base64.b64decode(img[0]["data"])
        assert png[:8] == b"\x89PNG\r\n\x1a\n" and "png_b64" not in body["data"]
        assert body["data"]["size"] == [644, 240]
        legend = {x["id"]: x for x in body["data"]["legend"]}
        assert set(legend) == {"case", "lid"} and legend["case"]["bbox_mm"]["max"][0] > legend["case"]["bbox_mm"]["min"][0]
        assert body["data"]["views"][1]["direction"] == [0.0, 0.0, 1.0]
        # unbekannte Ansicht / unbekanntes Teil: saubere Fehler
        bad, err = c.tool("ansicht", views=["schräg"])
        assert err and bad["errors"][0]["code"] == "SCHEMA_INVALID"
        bad, err = c.tool("ansicht", highlight=["gibtsnicht"])
        assert err and bad["errors"][0]["code"] == "NOT_FOUND"
        d, err = c.tool("abstand", a="case", b="lid")
        assert not err and d["data"]["exact"] and d["data"]["state"] in ("berührung", "frei")
        sk = {"plane": {"base": "XY"}, "entities": [
            {"id": "l1", "type": "line", "p1": [0, 0], "p2": [10, 0]}, {"id": "l2", "type": "line", "p1": [10, 0], "p2": [10, 10]},
            {"id": "l3", "type": "line", "p1": [10, 10], "p2": [0, 10]}, {"id": "l4", "type": "line", "p1": [0, 10], "p2": [0, 0]}],
            "constraints": []}
        s, err = c.tool("skizze_loesen", sketch=sk)
        assert not err, s
        assert s["data"]["profiles"] and abs(s["data"]["profiles"][0]["area"] - 100) < 1e-6
        # Rechte: Bild ändert nichts, Revision gleich
        k1, _ = c.tool("kontext")
        c.tool("ansicht")
        k2, _ = c.tool("kontext")
        assert k1["revision"] == k2["revision"]
    finally:
        c.close()


def test_render_print_mode_highlight_and_direction():
    from cadwb.core.templates import enclosure
    from cadwb.geometry.ops import op_render
    import numpy as np
    r = op_render(enclosure(), mode="print", highlight=["lid"], direction=[1, 1, 1], width=200, height=160)
    assert r["views"][0]["view"] == "eigene" and r["mode"] == "print"
    assert abs(np.linalg.norm(r["views"][0]["direction"]) - 1) < 1e-3
    assert r["views"][0]["px_per_mm"] > 0 and r["views"][0]["scale_bar_mm"] in (1, 2, 5, 10, 20, 50, 100, 200, 500)


def test_cli_ansicht_and_abstand(tmp_path):
    proj = create_project(tmp_path / "CLI Ansicht", "pruefkoerper")
    env = {**os.environ, "PYTHONPATH": str(ROOT), "CADWB_STATE_DIR": os.environ["CADWB_STATE_DIR"]}
    out = tmp_path / "bilder" / "schnitt.png"
    cmd = [sys.executable, "-m", "cadwb.cli.main", "--json", "--project", str(proj)]
    r = subprocess.run(cmd + ["ansicht", "-o", str(out), "--view", "iso", "--view", "vorne", "--section", "Y=10",
                              "--part", "koerper", "--width", "300", "--height", "200"],
                       capture_output=True, text=True, encoding="utf-8", env=env, cwd=str(ROOT))
    assert r.returncode == 0, r.stderr
    body = json.loads(r.stdout)
    assert body["ok"] and out.read_bytes()[:4] == b"\x89PNG" and "png_b64" not in body["data"]
    assert body["data"]["section"] == {"axis": "Y", "offset": 10.0}
    # nie überschreiben
    r = subprocess.run(cmd + ["ansicht", "-o", str(out)], capture_output=True, text=True, encoding="utf-8", env=env, cwd=str(ROOT))
    assert r.returncode != 0 and json.loads(r.stdout)["errors"][0]["code"] == "TARGET_EXISTS"
    r = subprocess.run(cmd + ["abstand", "koerper", "zu_gross"], capture_output=True, text=True, encoding="utf-8", env=env, cwd=str(ROOT))
    d = json.loads(r.stdout)
    assert d["ok"] and d["data"]["state"] == "frei" and d["data"]["distance_mm"] > 0


def test_formula_text_in_commands_and_printcheck_on_proposal(tmp_path):
    """Realtest-Befund: Formeltext in Befehlen (sicher übersetzt) und Druck-Schnellprüfung eines Vorschlags."""
    import pytest
    from cadwb.core.model import ALLOW_FORMULA_TEXT, validate_expr
    with pytest.raises(ValueError):
        validate_expr("3*breite/4")                                      # model.json bleibt streng
    tok = ALLOW_FORMULA_TEXT.set(True)
    try:
        assert validate_expr("3*breite/4") == {"div": [{"mul": [3.0, {"ref": "breite"}]}, 4.0]}
        assert validate_expr("-s + 2") == {"add": [{"sub": [0.0, {"ref": "s"}]}, 2.0]}
        for bad in ("__import__('os')", "a**2", "min", "x.y", "f(1)", "a if b else c", "", "1" * 300):
            with pytest.raises(ValueError):
                validate_expr(bad)
    finally:
        ALLOW_FORMULA_TEXT.reset(tok)
    proj = create_project(tmp_path / "Formel", "empty")
    p = Project(proj, InProcessEngine())
    try:
        prop = p.create_proposal({"base_revision": p.revision, "summary": "Platte mit Formel", "commands": [
            {"op": "add_parameter", "id": "breite", "parameter": {"value": 40}},
            {"op": "add_part", "part": {"id": "platte", "label": "Platte", "features": [
                {"id": "k", "op": "box", "size": ["breite", "breite/2", 4], "at": [0, 0, 0]},
                {"id": "l", "op": "hole", "diameter": 5, "at": ["3*breite/4", "breite/4", 4], "direction": "-Z", "through": True}]}}]},
            origin="agent")
        stored = p.get_proposal(prop["id"])["commands"][1]["part"]["features"][0]["size"]
        assert stored[1] == {"div": [{"ref": "breite"}, 2.0]}            # gespeichert als Baum, nicht als Text
        pid = prop["id"]
    finally:
        p.close()
    env = {**os.environ, "PYTHONPATH": str(ROOT), "CADWB_STATE_DIR": os.environ["CADWB_STATE_DIR"]}
    c = Client(proj, env)
    try:
        c.rpc("initialize", {"protocolVersion": "2025-06-18", "capabilities": {}, "clientInfo": {"name": "t", "version": "1"}})
        s, err = c.tool("schnellpruefung", proposal=pid)
        assert not err and abs(s["data"]["parts"]["platte"]["area_mm2"]["auflage"] - (800 - math.pi * 6.25)) < 0.5
        s, err = c.tool("schnellpruefung")
        assert not err and s["data"]["parts"] == {}                      # Projekt selbst ist noch leer
    finally:
        c.close()
