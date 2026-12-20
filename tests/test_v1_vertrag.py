"""ALT-11: Der v1-CLI-Vertrag (Exitcodes, Fehlerklassen, Grenzen, Befehle und Optionen) bleibt unverändert.

Der Vertrag ist aus dem gesicherten Ausgangsstand (Commit 1204776) eingefroren: tests/data/v1_cli_vertrag.json.
Neues darf hinzukommen (Fehlercodes, Befehle, Optionen), nichts Bestehendes darf sich ändern oder wegfallen.
"""
from __future__ import annotations

import ast
import json
from pathlib import Path

import pytest
from typer.testing import CliRunner

from cadwb.cli import main as cli
from cadwb.core import commands, errors, jsonio, model, outputs

ROOT = Path(__file__).resolve().parent.parent
V1 = json.loads((ROOT / "tests" / "data" / "v1_cli_vertrag.json").read_text(encoding="utf-8"))


def test_exit_codes_and_error_classes_unchanged():
    for name, val in V1["exit"].items():
        assert getattr(errors, name) == val, name
    now = {c: errors.exit_code_for_errors([{"code": c}]) for c in V1["codes"]}
    assert now == V1["codes"]
    # unbekannte Codes fallen weiter auf Laufzeit, mehrere Fehler auf den ersten Eingabefehler wie bisher
    assert errors.exit_code_for_errors([]) in (errors.EXIT_OK, errors.EXIT_RUNTIME)


def test_limits_unchanged():
    mods = {"MAX_COMMANDS": commands, "MAX_JSON_BYTES": jsonio, "MAX_DEPTH": jsonio, "SCHEMA_VERSION": model,
            "MAX_EXPR_DEPTH": model, "MAX_PARTS": model, "MAX_FEATURES": model, "MAX_PARAMETERS": model, "WIN_MAX_PATH": outputs}
    for k, v in V1["limits"].items():
        assert getattr(mods[k], k) == v, k


def test_cli_commands_and_options_still_present():
    tree = ast.parse((ROOT / "cadwb" / "cli" / "main.py").read_text(encoding="utf-8"))
    now = {}
    for n in tree.body:
        if isinstance(n, ast.FunctionDef) and any(ast.unparse(d).startswith("app.command") for d in n.decorator_list):
            opts = {}
            for a, d in zip(n.args.args, n.args.defaults[-len(n.args.args):] if n.args.defaults else []):
                opts[a.arg] = [c.value for c in d.args[1:] if isinstance(c, ast.Constant)] if isinstance(d, ast.Call) else []
            now[n.name] = opts
    for cmd, opts in V1["commands"].items():
        assert cmd in now, f"v1-Befehl fehlt: {cmd}"
        for o in opts:
            assert o["name"] in now[cmd], f"{cmd}: Option {o['name']} fehlt"
            assert set(o["flags"]) <= set(now[cmd][o["name"]]), f"{cmd}: Schalter {o['flags']} geändert"


@pytest.mark.parametrize("files,args,code,err", [
    ({}, ["propose", "-f", "nix.json"], 2, "JSON_INVALID"),  # Datei wird vor dem Projekt gelesen (wie v1)
    ({}, ["context"], 2, "NO_PROJECT"),
    ({"model.json": "{}", "dup.json": '{"a":1,"a":2}'}, ["propose", "-f", "dup.json"], 2, None),
    ({"model.json": "{nicht json"}, ["context"], 2, "JSON_INVALID"),
])
def test_cli_error_paths_keep_v1_exit_code_and_json_envelope(tmp_path, monkeypatch, files, args, code, err):
    for name, txt in files.items():
        (tmp_path / name).write_text(txt, encoding="utf-8")
    r = CliRunner().invoke(cli.app, ["--json", "--project", str(tmp_path), *args])
    assert r.exit_code == code, (r.exit_code, r.output)
    env = json.loads(r.stdout)
    assert set(env) >= {"ok", "revision", "data", "warnings", "errors"} and env["ok"] is False
    if err:
        assert env["errors"][0]["code"] == err
