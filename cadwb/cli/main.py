"""cad-cli: Ein- und Ausgabe, Fehlercodes und Verbindung zum Dienst. Keine eigene CAD-Logik.

Laeuft die App fuer das Projekt, spricht die CLI ueber Loopback mit ihr (Token aus der benutzerprivaten
Laufzeitdatei). Sonst ruft sie denselben Dienst kurzlebig im eigenen Prozess auf und haelt dafuer die
Projektsperre. Annehmen von Vorschlaegen ist ueber die CLI nicht moeglich.
"""
from __future__ import annotations

import json
import sys
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any, Optional

import typer

from ..core.errors import EXIT_OK, CadError, exit_code_for_errors

app = typer.Typer(add_completion=False, no_args_is_help=True, help="CAD Workbench Kommandozeile (Vorschlaege, Kontext, Pruefung, Export)")


class Opts:
    json: bool = False
    project: Path = Path.cwd()


OPTS = Opts()


@app.callback()
def _global(json_out: bool = typer.Option(False, "--json", help="Genau ein JSON-Dokument auf stdout"),
            project: Optional[Path] = typer.Option(None, "--project", "-C", help="Projektordner (Standard: aktuelles Verzeichnis)")) -> None:
    OPTS.json = json_out
    OPTS.project = project or Path.cwd()


def _log(msg: str) -> None:
    print(msg, file=sys.stderr)


class Backend:
    def request(self, method: str, path: str, body: Any = None) -> dict[str, Any]:
        raise NotImplementedError

    def close(self) -> None:
        pass


# Loopback-Verbindung zur eigenen App: Proxy-Einstellungen aus Umgebung oder Windows-Registry nie verwenden,
# sonst landen Anfrage und CLI-Schluessel beim Proxy.
_OPENER = urllib.request.build_opener(urllib.request.ProxyHandler({}))


def _utf8_streams() -> None:
    """Unter Windows schreibt Python in Pipes sonst mit der ANSI-Codepage; Agenten erwarten UTF-8."""
    for s in (sys.stdout, sys.stderr):
        enc = (getattr(s, "encoding", None) or "").lower().replace("-", "")
        if enc != "utf8" and hasattr(s, "reconfigure"):
            try:
                s.reconfigure(encoding="utf-8", errors="replace")
            except (ValueError, OSError):
                pass


class ServiceBackend(Backend):
    def __init__(self, info: dict[str, Any]):
        self.base = f"http://127.0.0.1:{info['port']}"
        self.token = info["token"]

    def request(self, method: str, path: str, body: Any = None) -> dict[str, Any]:
        data = None if body is None else json.dumps(body).encode("utf-8")
        req = urllib.request.Request(self.base + path, data=data, method=method,
                                     headers={"X-CAD-Token": self.token, "Content-Type": "application/json"})
        try:
            with _OPENER.open(req, timeout=180) as r:
                return json.loads(r.read().decode("utf-8"))
        except urllib.error.HTTPError as e:
            try:
                return json.loads(e.read().decode("utf-8"))
            except ValueError:
                return {"ok": False, "revision": None, "data": None, "warnings": [],
                        "errors": [{"code": "SERVICE_UNAVAILABLE", "path": "", "message": f"HTTP {e.code}"}]}
        except (urllib.error.URLError, OSError) as e:
            raise CadError("SERVICE_UNAVAILABLE", f"Laufende App nicht erreichbar: {e}") from None


class LocalBackend(Backend):
    """Kurzlebiger Aufruf desselben Dienstes im eigenen Prozess (gleiche Routen, gleiche Pruefungen)."""

    def __init__(self, project: Path | None):
        import warnings
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")
            from fastapi.testclient import TestClient

        from ..service.app import State, create_app
        from ..service.worker import InProcessEngine
        self.state = State(InProcessEngine(), port=1)
        if project is not None:
            self.state.open_project(project)  # erwirbt die Projektsperre, LOCK_BUSY bei belegter Sperre
        self.client = TestClient(create_app(self.state), base_url="http://127.0.0.1:1")

    def request(self, method: str, path: str, body: Any = None) -> dict[str, Any]:
        r = self.client.request(method, path, json=body, headers={"X-CAD-Token": self.state.cli_token})
        return r.json()

    def close(self) -> None:
        if self.state.project is not None:
            self.state.project.close()


def _backend(need_project: bool = True) -> Backend:
    from ..service.paths import canonical, find_instance
    root = canonical(OPTS.project)
    if need_project and not (root / "model.json").exists():
        raise CadError("NO_PROJECT", f"Kein Projekt in '{root.name}' (model.json fehlt)",
                       hint="In den Projektordner wechseln, --project angeben oder 'cad-cli init --template enclosure'")
    info = find_instance(root)
    if info is not None:
        b = ServiceBackend(info)
        try:
            b.request("GET", "/api/state")
            _log(f"Verbunden mit laufender App (Port {info['port']})")
            return b
        except CadError:
            _log("Laufzeitdatei verweist auf keine erreichbare App, arbeite im eigenen Prozess")
    return LocalBackend(root if need_project else None)


def _emit(res: dict[str, Any], human: Any = None) -> None:
    if OPTS.json:
        sys.stdout.write(json.dumps(res, ensure_ascii=False, separators=(",", ":")) + "\n")
    else:
        if res.get("ok"):
            if human is not None:
                human(res)
            else:
                print(json.dumps(res.get("data"), ensure_ascii=False, indent=2))
            for w in res.get("warnings", []):
                print(f"Hinweis: {w}")
        else:
            for e in res.get("errors", []):
                print(f"Fehler {e.get('code')}: {e.get('message')}" + (f" [{e['path']}]" if e.get("path") else ""), file=sys.stderr)
                if e.get("hint"):
                    print(f"  Abhilfe: {e['hint']}", file=sys.stderr)
    raise typer.Exit(exit_code_for_errors(res.get("errors", [])) if not res.get("ok") else EXIT_OK)


def _run(method: str, path: str, body: Any = None, need_project: bool = True, human: Any = None) -> None:
    try:
        b = _backend(need_project)
    except CadError as e:
        _emit({"ok": False, "revision": None, "data": None, "warnings": [], "errors": e.to_list()})
        return
    try:
        res = b.request(method, path, body)
    except CadError as e:
        res = {"ok": False, "revision": None, "data": None, "warnings": [], "errors": e.to_list()}
    finally:
        b.close()
    _emit(res, human)


def _q(**kw: Any) -> str:
    from urllib.parse import urlencode
    q = {k: v for k, v in kw.items() if v is not None}
    return ("?" + urlencode(q)) if q else ""


@app.command()
def context(proposal: Optional[str] = typer.Option(None, help="Kontext eines Vorschlags"),
            offset: int = typer.Option(0, help="Fortsetzung grosser Listen")) -> None:
    """Kompakter Projektkontext: Revision, Teile, Parameter, Pins, letzte Fehler."""
    _run("GET", "/api/context" + _q(proposal=proposal, offset=offset or None))


@app.command()
def schema() -> None:
    """Strikte Schemas fuer Modell, Stapel und Befehle mit kopierbaren Beispielen."""
    _run("GET", "/api/schema", need_project=False)


@app.command()
def inspect(part: str = typer.Option(..., help="Teil-ID"), proposal: Optional[str] = typer.Option(None)) -> None:
    """Details eines Teils: Features, Schritte, Masse, Transformationen."""
    _run("GET", "/api/inspect" + _q(part=part, proposal=proposal))


def _human_check(res: dict[str, Any]) -> None:
    d = res["data"]
    print(f"Revision {d['revision']}: " + ", ".join(f"{k} {v}" for k, v in d["summary"].items()))
    for c in d["checks"]:
        print(f"  [{c['status']:7}] {c['id']}: {c.get('message') or c.get('label', '')}")


@app.command()
def check(proposal: Optional[str] = typer.Option(None, help="Vorschlag pruefen")) -> None:
    """Pruefbericht (pass/warn/fail/unknown/error). Exitcode 5 bei blockierenden Verletzungen."""
    try:
        b = _backend()
    except CadError as e:
        _emit({"ok": False, "revision": None, "data": None, "warnings": [], "errors": e.to_list()})
        return
    try:
        res = b.request("GET", "/api/report" + _q(proposal=proposal))
    finally:
        b.close()
    if res.get("ok") and res["data"]["blocking"]:
        res["ok"] = False
        res["errors"] = [{"code": "CHECK_FAILED", "path": c, "message": "Blockierende Pruefung verletzt"} for c in res["data"]["blocking"]]
    _emit(res, _human_check if res.get("ok") else None)


@app.command()
def propose(file: Path = typer.Option(..., "--file", "-f", help="Aenderungsdatei (JSON mit base_revision, summary, commands)")) -> None:
    """Stapel validieren, isoliert bauen und als Vorschlag speichern. Nimmt nichts an."""
    from ..core.jsonio import loads_strict
    try:
        raw = loads_strict(Path(file).read_bytes())
    except (CadError, OSError) as e:
        errs = e.to_list() if isinstance(e, CadError) else [{"code": "JSON_INVALID", "path": str(file), "message": str(e)}]
        _emit({"ok": False, "revision": None, "data": None, "warnings": [], "errors": errs})
        return

    def human(res: dict[str, Any]) -> None:
        d = res["data"]
        print(f"Vorschlag {d['id']} ({d['status']}): {d['summary']}")
        print(f"  Basis {d['base_revision']} -> Ergebnis {d['result_revision']}")
        for e in d.get("errors", []):
            print(f"  Fehler {e['code']}: {e['message']}")
        print("  Annahme nur in der Oberflaeche. Review: cad-cli diff --proposal " + d["id"])
    try:
        b = _backend()
    except CadError as e:
        _emit({"ok": False, "revision": None, "data": None, "warnings": [], "errors": e.to_list()})
        return
    try:
        res = b.request("POST", "/api/proposals", raw)
    finally:
        b.close()
    if res.get("ok") and res["data"]["status"] != "valid":
        # Gespeichert zur Durchsicht, aber nicht annehmbar: Fehler und passender Exitcode
        res["ok"] = False
        res["errors"] = res["data"].get("errors") or [{"code": "CHECK_FAILED", "path": "", "message": "Vorschlag ungueltig"}]
        if not OPTS.json:
            human(res)
    _emit(res, human)


@app.command()
def diff(proposal: str = typer.Option(..., help="Vorschlags-ID")) -> None:
    """Vergleich Basis gegen Vorschlag: Parameter, Aussenmasse, Volumen, neue Warnungen, Sperren."""
    _run("GET", "/api/diff" + _q(proposal=proposal))


@app.command()
def proposals() -> None:
    """Vorschlaege mit Status auflisten."""
    _run("GET", "/api/proposals")


@app.command()
def init(template: str = typer.Option("empty", help="empty, plate oder enclosure"),
         directory: Optional[Path] = typer.Argument(None, help="Neuer Projektordner (Standard: aktuelles Verzeichnis)")) -> None:
    """Neues Projekt mit Vorlage anlegen. Vorhandene Dateien werden nie ueberschrieben."""
    from ..service.project import create_project
    target = directory or OPTS.project
    try:
        root = create_project(Path(target), template)
        res = {"ok": True, "revision": None, "data": {"project": root.name, "template": template,
                                                       "files": ["model.json", "annotations.json", "AGENTS.md", "CLAUDE.md", ".gitignore"]},
               "warnings": [], "errors": []}
        from ..core.commands import revision_of
        from ..core.jsonio import load_file
        from ..core.model import parse_model
        res["revision"] = revision_of(parse_model(load_file(root / "model.json")))
    except CadError as e:
        res = {"ok": False, "revision": None, "data": None, "warnings": [], "errors": e.to_list()}
    _emit(res)


@app.command()
def testfit() -> None:
    """Passungstest: Steckstueck und vier Pruefringe als fuenf STL in exports/testfit*. Modell bleibt unveraendert."""
    _run("POST", "/api/testfit", {})


@app.command()
def export(format: list[str] = typer.Option(["stl", "step"], "--format", help="stl, step oder 3mf"),
           part: Optional[list[str]] = typer.Option(None, "--part", help="Nur diese Teile"),
           step_per_part: bool = typer.Option(False, help="Zusaetzlich STEP je Teil"),
           confirm: bool = typer.Option(False, help="Trotz Montage- oder Druckraumhinweisen exportieren")) -> None:
    """Exportiert den bestaetigten Stand nach exports/<revision>/ (nie ueberschreibend)."""
    _run("POST", "/api/export", {"formats": format, "parts": part or None, "step_per_part": step_per_part, "confirm": confirm})


@app.command()
def analyze(proposal: Optional[str] = None) -> None:
    """Wandstärken stichprobenartig schätzen, sechs Drucklagen vergleichen."""
    _run("GET","/api/analysis"+_q(proposal=proposal))


@app.command()
def tools(query: str = "", detail: bool = False) -> None:
    """Kompakter Index aller Feature- und Befehlsnamen, optional inklusive Feldern."""
    from typing import get_args
    from ..core.model import Feature
    from ..core.commands import Command, AGENT_FORBIDDEN
    result = []
    for group, union in (("feature", Feature), ("command", Command)):
        for cls in get_args(get_args(union)[0]):
            fields = cls.model_fields
            for op in get_args(fields["op"].annotation):
                if query.casefold() not in op.casefold():
                    continue
                item = {"op":op, "group":group, "ui_only":op in AGENT_FORBIDDEN}
                if detail:
                    item["required"] = [k for k,v in fields.items() if k != "op" and v.is_required()]
                    item["optional"] = [k for k,v in fields.items() if not v.is_required()]
                    if op.endswith("prism"):
                        item["required"].append("height")
                        item["optional"].remove("height")
                    if op.endswith("revolve"):
                        item["optional"].remove("height")
                    if op == "stl":
                        item["optional"].remove("solid")
                    if op == "hole":
                        item["constraint"] = "Entweder through=true oder depth setzen"
                result.append(item)
    _emit({"ok":True,"data":result})


@app.command()
def library(query: str = "", key: Optional[str] = None, kind: str = "", compact: bool = False) -> None:
    """Vorlagen nach --kind mechanism, part oder reference suchen. --compact für Kurzlisten."""
    _run("GET", "/api/library" + _q(query=query, key=key, kind=kind, compact=compact), need_project=False)


def _library_request(action: str, file: Path) -> None:
    from ..core.jsonio import load_file
    try:
        data = load_file(file)
    except OSError as exc:
        _emit({"ok":False,"errors":CadError("JSON_INVALID",str(exc)).to_list()})
        return
    except CadError as exc:
        _emit({"ok": False, "errors": exc.to_list()})
        return
    _run("POST", "/api/library/" + action, data)


@app.command()
def generate(file: Path = typer.Option(..., "--file", "-f", exists=True, dir_okay=False)) -> None:
    """Vorlage im Projekt prüfen, optional als Vorschlag speichern."""
    _library_request("generate", file)


@app.command()
def compare(file: Path = typer.Option(..., "--file", "-f", exists=True, dir_okay=False)) -> None:
    """Varianten eines Parameters nach Warnungen und Druckvolumen vergleichen."""
    _library_request("compare", file)


def _references() -> dict[str, Any]:
    from importlib.resources import files
    return json.loads(files("cadwb.core").joinpath("references.json").read_text(encoding="utf-8"))


@app.command()
def references(query: str = "") -> None:
    """Herstellerteile mit Abmessungen, Quell-URL, Lizenz und Prüfsumme suchen."""
    data = _references()
    data["items"] = [t for t in data["items"] if query.casefold() in t["name"].casefold()]
    _emit({"ok": True, "data": data})


@app.command("import-step")
def import_step_cmd(base_revision: str = typer.Option(...), part: str = typer.Option(...),
                    file: Optional[Path] = typer.Option(None, exists=True, dir_okay=False),
                    reference: Optional[str] = None, solid: Optional[int] = None,
                    printable: bool = False) -> None:
    """Lokales STEP oder ein explizit gewähltes Herstellerteil als Vorschlag einbetten."""
    import base64
    import hashlib
    try:
        if bool(file) == bool(reference):
            raise CadError("SCHEMA_INVALID", "Entweder --file oder --reference angeben")
        if file:
            with file.open("rb") as stream:
                raw = stream.read(1050001)
            label = file.name
        else:
            entry = next((e for e in _references()["items"] if e["name"]==reference),None)
            if not entry:
                raise CadError("NOT_FOUND","Herstellerteil nicht gefunden")
            with urllib.request.urlopen(entry["url"],timeout=25) as stream:
                raw = stream.read(1050001)
            if hashlib.sha256(raw).hexdigest()!=entry["sha256"]:
                raise CadError("CHECK_FAILED","Herstellerdatei stimmt nicht mit der geprüften Version überein")
            label = "Prusa MK3S / "+entry["name"]
        if len(raw)>1050000:
            raise CadError("INPUT_TOO_LARGE","STEP größer als 1.050.000 Bytes")
        feature = dict(id="source",op="step",data=base64.b64encode(raw).decode("ascii"),solid=solid)
        obj = dict(id=part,label=label,role="print" if printable else "reference",features=[feature])
        _run("POST","/api/proposals",dict(base_revision=base_revision,summary="STEP-Import "+label,
            commands=[dict(op="add_part",part=obj)]),human=lambda r: print(r["data"]["id"],r["data"]["status"]))
    except (OSError,CadError) as exc:
        error = exc if isinstance(exc,CadError) else CadError("NOT_FOUND",str(exc))
        _emit({"ok":False,"errors":error.to_list()})


def main() -> None:
    _utf8_streams()
    try:
        app()
    except SystemExit:
        raise
    except Exception as e:  # noqa: BLE001
        err = {"ok": False, "revision": None, "data": None, "warnings": [],
               "errors": [{"code": "INTERNAL", "path": "", "message": f"{type(e).__name__}: {e}"}]}
        if OPTS.json:
            sys.stdout.write(json.dumps(err) + "\n")
        else:
            print(f"Interner Fehler: {e}", file=sys.stderr)
        sys.exit(6)


if __name__ == "__main__":
    main()
