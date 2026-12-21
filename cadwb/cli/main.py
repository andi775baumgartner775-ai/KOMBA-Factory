"""cad-cli: Ein- und Ausgabe, Fehlercodes und Verbindung zum Dienst. Keine eigene CAD-Logik.

Läuft die App für das Projekt, spricht die CLI über Loopback mit ihr (Token aus der benutzerprivaten
Laufzeitdatei). Sonst ruft sie denselben Dienst kurzlebig im eigenen Prozess auf und hält dafür die
Projektsperre. Annehmen von Vorschlägen ist über die CLI nicht möglich.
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

app = typer.Typer(add_completion=False, no_args_is_help=True, help="KOMBA Factory Kommandozeile (Vorschläge, Kontext, Prüfung, Export)")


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
# sonst landen Anfrage und CLI-Schlüssel beim Proxy.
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
    """Kurzlebiger Aufruf desselben Dienstes im eigenen Prozess (gleiche Routen, gleiche Prüfungen)."""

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
            offset: int = typer.Option(0, help="Fortsetzung großer Listen")) -> None:
    """Kompakter Projektkontext: Revision, Teile, Parameter, Pins, letzte Fehler."""
    _run("GET", "/api/context" + _q(proposal=proposal, offset=offset or None))


@app.command()
def schema() -> None:
    """Strikte Schemas für Modell, Stapel und Befehle mit kopierbaren Beispielen."""
    _run("GET", "/api/schema", need_project=False)


@app.command()
def inspect(part: str = typer.Option(..., help="Teil-ID"), proposal: Optional[str] = typer.Option(None)) -> None:
    """Details eines Teils: Features, Schritte, Maße, Transformationen."""
    _run("GET", "/api/inspect" + _q(part=part, proposal=proposal))


def _human_check(res: dict[str, Any]) -> None:
    d = res["data"]
    print(f"Revision {d['revision']}: " + ", ".join(f"{k} {v}" for k, v in d["summary"].items()))
    for c in d["checks"]:
        print(f"  [{c['status']:7}] {c['id']}: {c.get('message') or c.get('label', '')}")


@app.command()
def check(proposal: Optional[str] = typer.Option(None, help="Vorschlag prüfen")) -> None:
    """Prüfbericht (pass/warn/fail/unknown/error). Exitcode 5 bei blockierenden Verletzungen."""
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
        res["errors"] = [{"code": "CHECK_FAILED", "path": c, "message": "Blockierende Prüfung verletzt"} for c in res["data"]["blocking"]]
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
        print("  Annahme nur in der Oberfläche. Review: cad-cli diff --proposal " + d["id"])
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
        res["errors"] = res["data"].get("errors") or [{"code": "CHECK_FAILED", "path": "", "message": "Vorschlag ungültig"}]
        if not OPTS.json:
            human(res)
    _emit(res, human)


@app.command()
def diff(proposal: str = typer.Option(..., help="Vorschlags-ID")) -> None:
    """Vergleich Basis gegen Vorschlag: Parameter, Außenmaße, Volumen, neue Warnungen, Sperren."""
    _run("GET", "/api/diff" + _q(proposal=proposal))


@app.command()
def proposals() -> None:
    """Vorschläge mit Status auflisten."""
    _run("GET", "/api/proposals")


@app.command()
def init(template: str = typer.Option("empty", help="empty, plate, enclosure oder pruefkoerper"),
         directory: Optional[Path] = typer.Argument(None, help="Neuer Projektordner (Standard: aktuelles Verzeichnis)")) -> None:
    """Neues Projekt mit Vorlage anlegen. Vorhandene Dateien werden nie überschrieben."""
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
    """Passungstest: Steckstück und vier Prüfringe als fünf STL in exports/testfit*. Modell bleibt unverändert."""
    _run("POST", "/api/testfit", {})


@app.command()
def export(format: list[str] = typer.Option(["stl", "step"], "--format", help="stl, step, 3mf, bom"),
           part: Optional[list[str]] = typer.Option(None, "--part", help="Nur diese Teile"),
           step_per_part: bool = typer.Option(False, help="Zusätzlich STEP je Teil"),
           confirm: bool = typer.Option(False, help="Trotz Montage- oder Druckraumhinweisen exportieren")) -> None:
    """Exportiert den bestätigten Stand nach exports/<revision>/ (nie überschreibend)."""
    _run("POST", "/api/export", {"formats": format, "parts": part or None, "step_per_part": step_per_part, "confirm": confirm})


@app.command()
def ansicht(out: Path = typer.Option(..., "--out", "-o", help="Ziel-PNG (wird nicht überschrieben)"),
            view: list[str] = typer.Option(["iso"], "--view", help="iso, iso_hinten, iso_unten, oben, unten, vorne, hinten, rechts, links"),
            width: int = typer.Option(900), height: int = typer.Option(700),
            highlight: Optional[list[str]] = typer.Option(None, "--highlight", help="Teile hervorheben"),
            part: Optional[list[str]] = typer.Option(None, "--part", help="Nur diese Teile"),
            section: Optional[str] = typer.Option(None, help="Schnitt, z. B. Y=25 (kameraseitige Hälfte weg) oder -X=10 (feste Seite: Teil mit X>10 bleibt)"),
            mode: str = typer.Option("assembly", help="assembly oder print"),
            proposal: Optional[str] = typer.Option(None, help="Stand eines Vorschlags zeigen")) -> None:
    """Bild des Modells als PNG (für Agenten und Dokumentation). Ändert nichts am Projekt."""
    import base64
    sec = None
    if section:
        flip = section.startswith("-")
        ax, _, off = section.lstrip("-").partition("=")
        try:
            sec = {"axis": ax.upper(), "offset": float(off or 0)}
            if flip:
                sec["flip"] = True
        except ValueError:
            _emit({"ok": False, "revision": None, "data": None, "warnings": [],
                   "errors": [{"code": "SCHEMA_INVALID", "path": "section", "message": "Schnitt als ACHSE=mm, z. B. Y=25"}]})
    if out.exists():
        _emit({"ok": False, "revision": None, "data": None, "warnings": [],
               "errors": [{"code": "TARGET_EXISTS", "path": "out", "message": f"'{out.name}' existiert bereits"}]})
    body = {"views": view, "width": width, "height": height, "highlight": highlight or None, "parts": part or None,
            "section": sec, "mode": mode, "proposal": proposal}
    body = {k: v for k, v in body.items() if v is not None}

    def save(res: dict[str, Any]) -> dict[str, Any]:
        if res.get("ok"):
            d = res["data"]
            out.parent.mkdir(parents=True, exist_ok=True)
            with open(out, "xb") as f:
                f.write(base64.b64decode(d.pop("png_b64")))
            d["file"] = str(out.resolve())
        return res
    try:
        b = _backend(True)
    except CadError as e:
        _emit({"ok": False, "revision": None, "data": None, "warnings": [], "errors": e.to_list()})
        return
    try:
        res = save(b.request("POST", "/api/render", body))
    except CadError as e:
        res = {"ok": False, "revision": None, "data": None, "warnings": [], "errors": e.to_list()}
    finally:
        b.close()
    _emit(res, lambda r: print(f"{r['data']['file']}  ({r['data']['size'][0]}×{r['data']['size'][1]} px, "
                                  + ", ".join(f"{x['id']} {x['color']}" for x in r['data']['legend']) + ")"))


@app.command()
def bauen(file: Optional[Path] = typer.Option(None, "--file", "-f", help="JSON mit commands, optional tests, summary"),
          bild: Optional[Path] = typer.Option(None, "--bild", help="Bild als PNG speichern (wird nicht überschrieben)"),
          vorschlag: bool = typer.Option(False, "--vorschlag", help="Bei grünem Ergebnis gleich als Vorschlag einreichen"),
          proposal: Optional[str] = typer.Option(None, help="Stattdessen einen vorhandenen Vorschlag auswerten")) -> None:
    """Ein Aufruf: Befehle anwenden (ohne zu speichern), aufbauen, prüfen, Druck prüfen, Bild, optional Vorschlag."""
    import base64
    body: dict[str, Any] = {}
    if file is not None:
        try:
            raw = json.loads(file.read_text("utf-8"))
        except (OSError, ValueError) as e:
            _emit({"ok": False, "revision": None, "data": None, "warnings": [],
                   "errors": [{"code": "SCHEMA_INVALID", "path": "file", "message": f"Datei nicht lesbar: {e}"}]})
            return
        body = {k: raw[k] for k in ("commands", "tests", "summary", "image") if k in raw}
    if bild is not None:
        if bild.exists():
            _emit({"ok": False, "revision": None, "data": None, "warnings": [],
                   "errors": [{"code": "TARGET_EXISTS", "path": "bild", "message": f"'{bild.name}' existiert bereits"}]})
            return
        body.setdefault("image", True)
    if vorschlag:
        body["propose"] = True
    if proposal:
        body["proposal"] = proposal
    try:
        b = _backend(True)
    except CadError as e:
        _emit({"ok": False, "revision": None, "data": None, "warnings": [], "errors": e.to_list()})
        return
    try:
        res = b.request("POST", "/api/agent/build", body)
        if res.get("ok") and res["data"].get("png_b64"):
            png = base64.b64decode(res["data"].pop("png_b64"))
            if bild is not None:
                bild.parent.mkdir(parents=True, exist_ok=True)
                with open(bild, "xb") as f:
                    f.write(png)
                res["data"]["image_file"] = str(bild.resolve())
    except CadError as e:
        res = {"ok": False, "revision": None, "data": None, "warnings": [], "errors": e.to_list()}
    finally:
        b.close()
    _emit(res)


@app.command()
def abstand(a: str = typer.Argument(..., help="Teil/Instanz A"), b: str = typer.Argument(..., help="Teil/Instanz B"),
            mode: str = typer.Option("assembly"), proposal: Optional[str] = typer.Option(None)) -> None:
    """Exakter Mindestabstand zweier Teile (frei, berührung, durchdringung)."""
    body = {"a": a, "b": b, "mode": mode}
    if proposal:
        body["proposal"] = proposal
    _run("POST", "/api/distance", body)


@app.command()
def bausteine() -> None:
    """Konstruktionsbausteine (passung, federsitz, clip, schnapphaken, rastnase, gewinde) mit ihren Feldern."""
    _run("GET", "/api/bausteine")


@app.command()
def druckregeln() -> None:
    """Konstruktionsregeln aus dem gewählten Druckauftrag (Mindestwand, Spiel, Überhang, Bauraum …)."""
    _run("GET", "/api/print/rules")


@app.command()
def datenbank(art: str = typer.Argument("uebersicht", help="uebersicht, materialien, drucker oder filamente"),
              q: str = typer.Option("", help="Suchtext"), hersteller: str = typer.Option("", help="Hersteller"),
              material: str = typer.Option("", help="Materialschlüssel, z. B. PETG"),
              drucker: str = typer.Option("", help="Engine-Maschine: zeigt Eignung und Profilweg je Filament")) -> None:
    """Druckdatenbank lesen: Materialrichtwerte, Druckerspezifikationen, Filamente aller großen Hersteller."""
    import urllib.parse
    if art == "uebersicht":
        _run("GET", "/api/datenbank")
        return
    if art not in ("materialien", "drucker", "filamente"):
        _emit({"ok": False, "revision": None, "data": None, "warnings": [],
               "errors": [{"code": "SCHEMA_INVALID", "path": "art", "message": "art: uebersicht, materialien, drucker oder filamente"}]})
        return
    p = {k: v for k, v in {"q": q, "hersteller": hersteller, "material": material, "drucker": drucker}.items() if v}
    _run("GET", f"/api/datenbank/{art}" + ("?" + urllib.parse.urlencode(p) if p else ""))


@app.command()
def drucklage(part: str = typer.Argument(..., help="Druckteil"), proposal: Optional[str] = typer.Option(None)) -> None:
    """Automatische Drucklage: Kandidaten bewertet nach Stütze, Festigkeit, Standsicherheit, Höhe."""
    import urllib.parse
    _run("GET", "/api/print/orient?part=" + urllib.parse.quote(part) + ("&proposal=" + urllib.parse.quote(proposal) if proposal else ""))


@app.command()
def druckplan(warten: float = typer.Option(300.0, help="Höchstens so viele Sekunden auf das Ergebnis warten"),
              voll: bool = typer.Option(False, "--voll", help="Ungekürztes Ergebnis")) -> None:
    """Druckplan berechnen (ändert nichts): beste Lagen echt schneiden, Einstellungen empfehlen, 3MF berechnen."""
    import time as _t

    from ..mcp.server import short_plan
    try:
        b = _backend(True)
    except CadError as e:
        _emit({"ok": False, "revision": None, "data": None, "warnings": [], "errors": e.to_list()})
        return
    try:
        res = b.request("POST", "/api/print/plan", {})
        if res.get("ok"):
            t0 = _t.time()
            while True:
                res = b.request("GET", "/api/print/plan")
                if not res.get("ok") or res["data"]["status"].get("state") != "läuft" or _t.time() - t0 > warten:
                    break
                _t.sleep(1.0)
            if res.get("ok") and not voll:
                res["data"] = short_plan(res["data"])
    except CadError as e:
        res = {"ok": False, "revision": None, "data": None, "warnings": [], "errors": e.to_list()}
    finally:
        b.close()
    _emit(res)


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
