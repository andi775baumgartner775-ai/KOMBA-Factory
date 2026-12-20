"""Mitgelieferte Beispieldaten: gültig, reproduzierbar und als Agentenauftrag ohne KI-Aufruf durchspielbar (M3)."""
import json
import shutil
import subprocess
import sys
from pathlib import Path

from cadwb.core.commands import revision_of
from cadwb.core.jsonio import loads_strict
from cadwb.core.model import parse_model
from cadwb.core.templates import TEMPLATES
from cadwb.service.project import Project

ROOT = Path(__file__).resolve().parents[1]
EX = ROOT / "examples"


def _cli(cwd: Path, *args: str) -> tuple[int, dict]:
    r = subprocess.run([sys.executable, "-m", "cadwb.cli.main", "--json", *args], cwd=cwd, capture_output=True, text=True, encoding="utf-8")
    return r.returncode, json.loads(r.stdout)


def test_examples_are_valid_and_match_templates():
    enc = parse_model(loads_strict((EX / "enclosure" / "model.json").read_text("utf-8")))
    assert revision_of(enc) == revision_of(parse_model(TEMPLATES["enclosure"]()))
    plate = parse_model(loads_strict((EX / "plate" / "model.json").read_text("utf-8")))
    assert plate.parts[0].id
    task = json.loads((EX / "agent-task" / "change.json").read_text("utf-8"))
    assert task["base_revision"] == revision_of(enc)


def test_agent_task_from_example_file(tmp_path, engine):
    proj = tmp_path / "Beispiel Gehäuse"
    shutil.copytree(EX / "enclosure", proj)
    shutil.copy(EX / "agent-task" / "change.json", proj / "change.json")
    before = (proj / "model.json").read_bytes()
    code, ctx = _cli(proj, "context")
    assert code == 0 and ctx["revision"] == "r51b0459c182427c2"
    code, pr = _cli(proj, "propose", "--file", "change.json")
    assert code == 0 and pr["ok"], pr
    pid = pr["data"]["id"]
    code, diff = _cli(proj, "diff", "--proposal", pid)
    assert code == 0
    params = {p["id"]: p for p in diff["data"]["parameters"]}
    assert params["rim_out_w"]["new"] == 75.5 and params["rim_out_d"]["new"] == 45.5
    code, chk = _cli(proj, "check", "--proposal", pid)
    assert code == 0 and not chk["data"]["blocking"]
    assert (proj / "model.json").read_bytes() == before, "Vorschlag verändert das Modell nicht"
    # Annahme nur über die Projektschicht der App (UI-Rolle)
    p = Project(proj, engine)
    try:
        prop = p.get_proposal(pid)
        p.accept_proposal(pid, prop["content_hash"])
        m = loads_strict((proj / "model.json").read_text("utf-8"))
        assert m["parameters"]["clearance"]["value"] == 0.25
        assert m["parameters"]["width"]["value"] == 80
    finally:
        p.close()


def test_cli_json_is_utf8_even_with_windows_codepage(tmp_path):
    """Unter Windows schreibt Python in Pipes mit der ANSI-Codepage; die CLI muss trotzdem UTF-8 liefern."""
    import os
    env = {**os.environ, "PYTHONIOENCODING": "cp1252"}
    r = subprocess.run([sys.executable, "-m", "cadwb.cli.main", "--json", "init", "--template", "plate", "Halter Ø4 → Test"],
                       cwd=tmp_path, capture_output=True, env=env)
    assert r.returncode == 0, r.stdout + r.stderr
    d = json.loads(r.stdout.decode("utf-8"))
    assert d["ok"] and d["data"]["project"] == "Halter Ø4 → Test"
