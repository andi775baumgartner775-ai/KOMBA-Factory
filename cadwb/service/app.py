"""FastAPI-Dienst: statische UI und dieselben Befehle für Oberfläche und CLI.

Sicherheit: nur Loopback, Host- und Origin-Prüfung, keine CORS-Freigaben.
Zwei Rollen: 'ui' (Sitzungscookie aus dem Startlink) und 'cli' (Token aus der benutzerprivaten Laufzeitdatei).
Nur die Rolle 'ui' darf Änderungen direkt übernehmen und Vorschläge annehmen.
"""
from __future__ import annotations

import re
import json
import datetime as _dt
import os
import secrets
import subprocess
import sys
import threading
from pathlib import Path
from typing import Any, Callable

from fastapi import FastAPI, Request
from fastapi.responses import FileResponse, JSONResponse, RedirectResponse, Response

from ..core.commands import AGENT_FORBIDDEN, Batch, revision_of
from ..core.errors import EXIT_CONFLICT, EXIT_GEOMETRY, EXIT_INPUT, EXIT_CHECK, CadError, exit_code_for
from ..core.jsonio import loads_strict
from ..core.model import Model, dump_model, json_schema, schema_for
from . import insight
from . import migrate as MIG
from .paths import add_recent, canonical, check_within, list_recent, location_warnings, path_key, prepare_output_dir, register_instance
from .project import Project, _remove_if_empty, create_project
from .druckplan import PlanJobs
from .slicing import Fertigung, SliceJobs, presets_for
from .vision import auswirkung, projekt_loesungen
from ..ai.assistant import DEFAULT_ENDPOINT, AssistantJobs, list_models

STATIC_DIR = Path(__file__).parent / "static"
MAX_BODY = 2 * 1024 * 1024
MAX_VIDEO = 300 * 1024 * 1024  # Funktionsvideo (Rohdaten, nur Oberfläche)
MAX_UPLOAD = 96 * 1024 * 1024  # Base64-Datei bis 64 MB, nur für Importe (nur Oberfläche)
UPLOAD_PATHS = {"/api/import", "/api/import/probe", "/api/import/reconstruct", "/api/speech/transcribe", "/api/library/import", "/api/notes/photo"}


class State:
    def __init__(self, engine: Any, port: int = 0):
        self.engine = engine
        self.port = port
        self.remember_recent = False  # nur der Launcher (echte App) setzt das
        # ARCH-07: v1-Projekte in der App nur lesend öffnen; CLI bleibt v1-kompatibel (ALT-11)
        self.guard_legacy = False
        self.project: Project | None = None
        self.cli_token = secrets.token_urlsafe(32)
        self.launch_key = secrets.token_urlsafe(24)
        self.sessions: set[str] = set()
        self.lock = threading.RLock()
        self.shutdown_cb: Callable[[], None] | None = None
        self.instance_info: dict[str, Any] = {}
        self.event_cb: Callable[[dict[str, Any]], None] | None = None  # Desktop-Rahmen (KOMBA Factory) beobachtet
        self.control_token: str | None = None  # Desktop-Rahmen darf damit nur geordnet beenden
        self.debug = os.environ.get("CADWB_DEBUG") == "1"
        self.debug_fail_builds = 0  # nur Testmodus: nächste Neuaufbauten scheitern wie eine Zeitüberschreitung
        self.slices = SliceJobs()
        self.plans = PlanJobs()
        self.ui_selection: dict[str, Any] = {}
        self.assistant = AssistantJobs()
        self.llm_endpoint = os.environ.get("KOMBA_FACTORY_LLM_ENDPOINT", DEFAULT_ENDPOINT)
        self.assistant_backend: Callable[[], Any] | None = None  # Tests: eigener Weg zum Dienst

    def require_project(self) -> Project:
        if self.project is None:
            raise CadError("NO_PROJECT", "Kein Projekt geöffnet")
        return self.project

    def open_project(self, path: Path) -> Project:
        with self.lock:
            newp = Project(path, self.engine, guard_legacy=self.guard_legacy)
            old = self.project
            self.project = newp
            if old is not None and old.root != newp.root:
                # ARCH-15: Agentenrechte gelten nur für ein Projekt – Wechsel macht den alten Schlüssel ungültig
                self.cli_token = secrets.token_urlsafe(32)
            self.slices.cancel()
            self.slices = SliceJobs()
            self.plans.cancel()
            self.plans = PlanJobs()
            if old is not None and old.root != newp.root:
                self.assistant.cancel()
                self.assistant.chat = []  # Chatverlauf gehört zum Projekt
            self.ui_selection = {}  # Ergebnisse gehören zum Projekt, nie projektübergreifend
            if old is not None:
                old.close()
            self._register()
            if self.remember_recent:  # nur die laufende App merkt sich Projekte, nicht kurze CLI-Aufrufe
                add_recent(newp.root)
            if self.event_cb is not None:
                self.event_cb({"event": "project", "path": str(newp.root)})
            return newp

    def _register(self) -> None:
        if not self.instance_info:
            return
        self.instance_info["project_key"] = path_key(self.project.root) if self.project else None
        self.instance_info["token"] = self.cli_token
        register_instance(self.instance_info)


def envelope(data: Any = None, revision: str | None = None, warnings: list[Any] | None = None,
             errors: list[dict[str, Any]] | None = None) -> dict[str, Any]:
    return {"ok": not errors, "revision": revision, "data": data, "warnings": warnings or [], "errors": errors or []}


def _http_status(errors: list[dict[str, Any]]) -> int:
    code = min(exit_code_for(e.get("code", "")) for e in errors)
    return {EXIT_INPUT: 400, EXIT_CONFLICT: 409, EXIT_GEOMETRY: 422, EXIT_CHECK: 422}.get(code, 500)


def create_app(state: State) -> FastAPI:
    app = FastAPI(title="KOMBA Factory", docs_url=None, redoc_url=None, openapi_url=None)

    def allowed_hosts() -> set[str]:
        return {f"127.0.0.1:{state.port}", f"localhost:{state.port}"}

    def allowed_origins() -> set[str]:
        return {f"http://127.0.0.1:{state.port}", f"http://localhost:{state.port}"}

    @app.middleware("http")
    async def guard(request: Request, call_next: Any) -> Response:
        host = request.headers.get("host", "")
        if host not in allowed_hosts():
            return JSONResponse(envelope(errors=[{"code": "FORBIDDEN", "path": "", "message": "Host nicht erlaubt"}]), 403)
        origin = request.headers.get("origin")
        if origin is not None and origin not in allowed_origins():
            return JSONResponse(envelope(errors=[{"code": "FORBIDDEN", "path": "", "message": "Fremde Browser-Origin abgewiesen"}]), 403)
        sfs = request.headers.get("sec-fetch-site")
        if sfs is not None and sfs not in ("same-origin", "none"):
            return JSONResponse(envelope(errors=[{"code": "FORBIDDEN", "path": "", "message": "Seitenübergreifende Anfrage abgewiesen"}]), 403)
        cl = request.headers.get("content-length")
        lim = MAX_VIDEO if request.url.path == "/api/makerworld/video" else MAX_UPLOAD if request.url.path in UPLOAD_PATHS else MAX_BODY
        if cl is not None and cl.isdigit() and int(cl) > lim:
            return JSONResponse(envelope(errors=[{"code": "INPUT_TOO_LARGE", "path": "", "message": "Anfrage zu groß"}]), 413)
        path = request.url.path
        if path.startswith("/api/"):
            role = None
            tok = request.headers.get("x-cad-token")
            ctl = request.headers.get("x-kf-control")
            if tok is not None and secrets.compare_digest(tok, state.cli_token):
                role = "cli"
            elif ctl is not None and state.control_token and secrets.compare_digest(ctl, state.control_token):
                if not (path == "/api/shutdown" and request.method == "POST"):
                    return JSONResponse(envelope(errors=[{"code": "FORBIDDEN", "path": "", "message": "Steuertoken erlaubt nur das Beenden"}]), 403)
                role = "control"
            else:
                sid = request.cookies.get("cadwb_s")
                if sid and sid in state.sessions:
                    role = "ui"
                    if request.method not in ("GET", "HEAD") and request.headers.get("x-cad-ui") != "1":
                        return JSONResponse(envelope(errors=[{"code": "FORBIDDEN", "path": "", "message": "UI-Kopfzeile fehlt"}]), 403)
            if role is None:
                return JSONResponse(envelope(errors=[{"code": "UNAUTHORIZED", "path": "", "message": "Nicht angemeldet. App über die Startverknüpfung öffnen."}]), 401)
            request.state.role = role
        resp = await call_next(request)
        resp.headers["X-Content-Type-Options"] = "nosniff"
        resp.headers["Referrer-Policy"] = "no-referrer"
        resp.headers["Cache-Control"] = "no-store" if path.startswith("/api/") else resp.headers.get("Cache-Control", "no-cache")
        if not path.startswith("/api/"):
            resp.headers["Content-Security-Policy"] = ("default-src 'self'; img-src 'self' data: blob:; style-src 'self' 'unsafe-inline'; "
                                                       "connect-src 'self'; frame-ancestors 'none'")
        return resp

    def handle(request: Request, fn: Callable[[], tuple[Any, list[Any]] | Any], ui_only: bool = False) -> JSONResponse:
        if ui_only and getattr(request.state, "role", None) != "ui":
            return JSONResponse(envelope(errors=[{"code": "FORBIDDEN_FOR_AGENT", "path": "",
                                                  "message": "Nur die Oberfläche darf diese Aktion ausführen"}]), 403)
        try:
            res = fn()
            warnings: list[Any] = []
            if isinstance(res, tuple) and len(res) == 2 and isinstance(res[1], list):
                res, warnings = res
            rev = state.project.revision if state.project else None
            return JSONResponse(envelope(res, rev, warnings))
        except CadError as e:
            errs = e.to_list()
            if state.project is not None:
                state.project.last_errors = (state.project.last_errors + errs)[-10:]
            return JSONResponse(envelope(None, state.project.revision if state.project else None, errors=errs), _http_status(errs))

    async def body(request: Request, limit: int | None = None) -> Any:
        raw = await request.body()
        if not raw:
            return {}
        if limit is None:
            if len(raw) > MAX_BODY:
                raise CadError("INPUT_TOO_LARGE", "Anfrage zu groß")
            return loads_strict(raw)
        return loads_strict(raw, max_bytes=limit)

    def model_for(proposal: str | None) -> tuple[Model, dict[str, Any] | None]:
        p = state.require_project()
        if proposal:
            prop = p.get_proposal(proposal)
            return p.proposal_model(prop), prop
        return p.require_model(), None

    # ------------------------------------------------------------ Start und statische Dateien
    @app.get("/launch")
    def launch(k: str = "") -> Response:
        if not secrets.compare_digest(k, state.launch_key):
            return JSONResponse(envelope(errors=[{"code": "UNAUTHORIZED", "path": "", "message": "Ungültiger Startlink"}]), 401)
        sid = secrets.token_urlsafe(32)
        state.sessions.add(sid)
        r = RedirectResponse("/", 303)
        r.set_cookie("cadwb_s", sid, httponly=True, samesite="strict", path="/")
        return r

    @app.get("/")
    def index() -> Response:
        f = STATIC_DIR / "index.html"
        if not f.exists():
            return Response("Frontend nicht gebaut. Siehe docs/START.md", media_type="text/plain")
        return FileResponse(f, media_type="text/html")

    @app.get("/assets/{name}")
    def assets(name: str) -> Response:
        f = STATIC_DIR / "assets" / name
        if "/" in name or "\\" in name or ".." in name or not f.is_file():
            return Response(status_code=404)
        return FileResponse(f, headers={"Cache-Control": "public, max-age=31536000, immutable"})

    @app.get("/favicon.svg")
    def favicon() -> Response:
        f = STATIC_DIR / "favicon.svg"
        return FileResponse(f) if f.exists() else Response(status_code=404)

    # ------------------------------------------------------------ Zustand
    @app.get("/api/state")
    def get_state(request: Request) -> JSONResponse:
        def fn() -> Any:
            p = state.project
            if p is None:
                return {"project": None, "role": request.state.role}
            return {
                "role": request.state.role,
                "project": {"name": p.root.name, "path": str(p.root) if request.state.role == "ui" else None,
                            "read_only": p.read_only, "read_only_reason": p.read_only_reason, "load_error": p.load_error, "legacy": getattr(p, "legacy", False),
                            "location_warnings": location_warnings(p.root) if request.state.role == "ui" else []},
                "model": dump_model(p.model) if p.model else None,
                "history": p.history_info(),
                "annotations": p.annotations(),
                "proposals": p.list_proposals(),
                "changes": p.change_token(),
                "worker": state.engine.status(),
            }
        return handle(request, fn)

    @app.get("/api/changes")
    def get_changes(request: Request) -> JSONResponse:
        """Leichte Abfrage für die Oberfläche (neue Agentenvorschläge, Pins) ohne Geometrieberechnung."""
        def fn() -> Any:
            p = state.project
            if p is None:
                return {"project": None}
            out = dict(p.change_token())
            # DES-09/10: laufende Aufgaben und kompakter Druckstatus, ohne Geometrie oder Profilauflösung
            ss = state.slices.status or {}
            js = state.assistant.status or {}
            out["tasks"] = {"slice": ss.get("state"), "slice_step": ss.get("step"), "geisto": js.get("state"), "geisto_mode": js.get("mode")}
            r = state.slices.result
            if r:
                g = r.get("summary") or {}
                out["print"] = {"revision": r.get("revision"), "current": r.get("revision") == p.revision,
                                "time_s": g.get("model_time_s") or g.get("total_time_s"), "weight_g": g.get("weight_g"),
                                "layers": g.get("layer_count"), "profile": (r.get("profiles") or {}).get("process", {}).get("name")}
            else:
                out["print"] = None
            return out
        return handle(request, fn)

    @app.get("/api/schema")
    def get_schema(request: Request) -> JSONResponse:
        from ..core.commands import Command
        def fn() -> Any:
            return {
                "model": json_schema(), "batch": schema_for(Batch), "command": schema_for(Command),
                "agent_forbidden_commands": sorted(AGENT_FORBIDDEN),
                "examples": {
                    "set_parameter": {"op": "set_parameter", "id": "hole_d", "value": 4.5},
                    "add_feature_hole": {"op": "add_feature", "part": "plate", "feature": {
                        "id": "hole_2", "op": "hole", "diameter": 3, "at": [70, 40, 3], "direction": "-Z", "through": True}},
                    "add_feature_chamfer": {"op": "add_feature", "part": "case", "feature": {
                        "id": "ch_1", "op": "chamfer", "size": 1,
                        "edges": {"type": "line", "parallel": "Z", "at": {"x": "min", "y": "min"}, "count": 1}}},
                    "update_feature": {"op": "update_feature", "part": "plate", "id": "mount", "set": {"at": [12, 10, -1]}},
                    "add_part": {"op": "add_part", "part": {"id": "spacer", "label": "Abstandshalter", "features": [
                        {"id": "body", "op": "cylinder", "diameter": 8, "height": 5, "at": [0, 0, 0]}]}},
                    "set_pose": {"op": "set_pose", "part": "lid", "kind": "assembly",
                                 "pose": {"rotation": [180, 0, 0], "translation": [0, {"ref": "depth"}, {"ref": "total_h"}]}},
                    "batch": {"base_revision": "<revision aus context>", "summary": "Kurzbeschreibung",
                              "commands": [{"op": "set_parameter", "id": "hole_d", "value": 4.5}]},
                },
                "conventions": {"units": "mm, Grad", "axes": "rechtshändig, Z oben",
                                "box_origin": "Ecke mit minimalen Koordinaten", "cylinder_origin": "Mittelpunkt der unteren Kreisfläche, wächst entlang +Achse",
                                "pose": "Drehung intrinsisch um lokale X, dann Y, dann Z (Rx*Ry*Rz), Translation zuletzt"},
            }
        return handle(request, fn)

    @app.get("/api/build")
    def get_build(request: Request, quality: str = "normal", proposal: str | None = None, mesh: int = 1) -> JSONResponse:
        def fn() -> Any:
            m, _ = model_for(proposal)
            if state.debug and state.debug_fail_builds > 0 and proposal is None:
                state.debug_fail_builds -= 1
                raise CadError("WORKER_TIMEOUT", "Geometrieberechnung hat das Zeitlimit überschritten (Testmodus)",
                               hint="Erneut berechnen; der Worker wurde neu gestartet")
            return state.engine.call("build", model_data=dump_model(m), quality=quality, mesh=bool(mesh))
        return handle(request, fn)

    @app.get("/api/report")
    def get_report(request: Request, proposal: str | None = None, gruendlich: bool = False) -> JSONResponse:
        def fn() -> Any:
            m, _ = model_for(proposal)
            rep = state.engine.call("report", timeout=900 if gruendlich else None, model_data=dump_model(m), gruendlich=gruendlich) \
                if gruendlich else state.engine.call("report", model_data=dump_model(m))
            p = state.require_project()
            if proposal is None and p.revision and not gruendlich:
                from ..core.jsonio import atomic_write_json
                try:
                    atomic_write_json(p.root / "build" / p.revision / "report.json", rep)
                except CadError:
                    pass
            return rep
        return handle(request, fn)

    @app.get("/api/context")
    def get_context(request: Request, proposal: str | None = None, offset: int = 0) -> JSONResponse:
        def fn() -> Any:
            m, prop = model_for(proposal)
            data = dump_model(m)
            b = state.engine.call("build", model_data=data, mesh=False)
            try:
                rep = state.engine.call("report", model_data=data)
            except CadError:
                rep = None
            p = state.require_project()
            ctx = insight.context(p, m, b, rep, offset, prop)
            pins = [x for x in p.annotations().get("pins", []) if not x.get("resolved")]
            if pins:
                st = state.engine.call("pins", model_data=data, pins=pins)["pins"]
                for x in ctx["open_pins"]:
                    s = st.get(x["id"], {})
                    x["stale"] = bool(s.get("stale")) or x.get("revision") != revision_of(m)
                    x["geometry_matches"] = not s.get("stale", True)
            return ctx
        return handle(request, fn)

    @app.get("/api/inspect")
    def get_inspect(request: Request, part: str, proposal: str | None = None) -> JSONResponse:
        def fn() -> Any:
            m, _ = model_for(proposal)
            pm = m.part(part)
            b = state.engine.call("build", model_data=dump_model(m), mesh=False)["parts"][part]
            return {"part": pm.model_dump(mode="json", exclude_defaults=True) | {"id": pm.id, "role": pm.role},
                    "ok": b["ok"], "steps": b["steps"], "errors": b["errors"], "metrics": b.get("metrics"),
                    "assembly_metrics": b.get("assembly_metrics"), "print_metrics": b.get("print_metrics"),
                    "matrices": b["matrices"]}
        return handle(request, fn)

    @app.post("/api/reference/candidates")
    async def post_ref_candidates(request: Request) -> JSONResponse:
        """Ersatzkandidaten für einen verlorenen Bezug; optional auf dem Stand nach 'commands' (noch nicht übernommen)."""
        b = await _safe_body(request)
        if isinstance(b, JSONResponse):
            return b
        def fn() -> Any:
            from ..core.commands import apply_commands, parse_commands
            m = state.require_project().require_model()
            if b.get("commands"):
                m = apply_commands(m, parse_commands(b["commands"]))
            return state.engine.call("ref_candidates", model_data=dump_model(m), part=str(b.get("part", "")), feature=str(b.get("feature", "")))
        return handle(request, fn)

    @app.get("/api/dependencies")
    def get_dependencies(request: Request, id: str, proposal: str | None = None) -> JSONResponse:
        def fn() -> Any:
            m, _ = model_for(proposal)
            return insight.dependencies(m, id)
        return handle(request, fn)

    @app.get("/api/diff")
    def get_diff(request: Request, proposal: str) -> JSONResponse:
        def fn() -> Any:
            p = state.require_project()
            prop = p.get_proposal(proposal)
            new = p.proposal_model(prop)
            base = _base_model(p, prop)
            bo = state.engine.call("build", model_data=dump_model(base), mesh=False)
            bn = state.engine.call("build", model_data=dump_model(new), mesh=False)
            ro = _try(lambda: state.engine.call("report", model_data=dump_model(base)))
            rn = _try(lambda: state.engine.call("report", model_data=dump_model(new)))
            d = insight.diff(base, new, bo, bn, ro, rn)
            d["proposal"] = {k: prop.get(k) for k in ("id", "summary", "status", "stale", "tampered", "base_revision",
                                                      "result_revision", "content_hash", "errors", "origin", "created")}
            if prop.get("tests"):
                d["proposal"]["tests"], d["proposal"]["test_results"] = prop["tests"], prop.get("test_results") or []
            d["commands"] = prop["commands"]
            return d
        return handle(request, fn)

    # ------------------------------------------------------------ Etappe C: Bibliothek, Bestand, Import
    def _lib() -> Any:
        from ..library.catalog import Library
        return Library.default()

    @app.get("/api/library")
    def get_library(request: Request, q: str = "", category: str | None = None) -> JSONResponse:
        from ..library.catalog import CATEGORIES
        return handle(request, lambda: {"items": _lib().search(q[:200], category), "categories": CATEGORIES})

    @app.get("/api/library/item")
    def get_library_item(request: Request, id: str) -> JSONResponse:
        def fn() -> Any:
            lib = _lib()
            it = lib.get(id)
            st = [r for r in lib.inventory() if r["item"] == id]
            return {"item": it.model_dump(), "origin": lib.origin(id), "inventory": st}
        return handle(request, fn)

    @app.post("/api/library/insert")
    async def post_library_insert(request: Request) -> JSONResponse:
        """Nur Plan (Befehle); übernehmen per /api/commands (UI) oder als Vorschlag (Agent)."""
        b = await _safe_body(request)
        if isinstance(b, JSONResponse):
            return b
        def fn() -> Any:
            from ..library.catalog import insert_plan
            m = state.require_project().require_model()
            plan = insert_plan(_lib().get(str(b.get("item", ""))), str(b.get("part", "")), b.get("variant") or None,
                               b.get("measured") or None, set(m.parameters), {p.id for p in m.parts} | {i.id for i in m.assembly.instances})
            plan["base_revision"] = state.require_project().revision
            return plan
        return handle(request, fn)

    @app.post("/api/library/swap")
    async def post_library_swap(request: Request) -> JSONResponse:
        b = await _safe_body(request)
        if isinstance(b, JSONResponse):
            return b
        def fn() -> Any:
            from ..core.commands import apply_commands, parse_commands
            from ..library.catalog import swap_plan
            p = state.require_project()
            m = p.require_model()
            plan = swap_plan(m, str(b.get("part", "")), _lib().get(str(b.get("item", ""))), b.get("variant") or None, b.get("measured") or None)
            plan["base_revision"] = p.revision
            plan["build_errors"] = []
            if plan["commands"]:
                try:
                    new = apply_commands(m, parse_commands(plan["commands"]))
                    bn = state.engine.call("build", model_data=dump_model(new), mesh=False)
                    plan["build_errors"] = [e for e in bn["errors"]]
                    bo = state.engine.call("build", model_data=dump_model(m), mesh=False)
                    plan["diff"] = insight.diff(m, new, bo, bn, None, None)["parts"]
                except CadError as e:
                    plan["build_errors"] = [i.to_dict() for i in e.issues]
                if plan["build_errors"]:
                    plan["conflicts"].append({"parameter": "", "reason": "Neuaufbau mit neuen Werten schlägt fehl: " +
                                              "; ".join(x["message"] for x in plan["build_errors"])})
                    plan["commands"] = []
            return plan
        return handle(request, fn)

    @app.get("/api/library/inventory")
    def get_inventory(request: Request) -> JSONResponse:
        return handle(request, lambda: {"inventory": _lib().inventory()})

    @app.post("/api/library/inventory")
    async def post_inventory(request: Request) -> JSONResponse:
        b = await _safe_body(request)
        if isinstance(b, JSONResponse):
            return b
        def fn() -> Any:
            _lib().set_stock(str(b.get("item", "")), str(b.get("variant") or ""), str(b.get("location") or ""), b.get("qty"))
            return {"inventory": _lib().inventory()}
        return handle(request, fn, ui_only=True)

    @app.post("/api/library/import")
    async def post_library_import(request: Request) -> JSONResponse:
        if getattr(request.state, "role", None) != "ui":  # vor dem Lesen großer Daten abweisen
            return handle(request, lambda: None, ui_only=True)
        b = await _safe_body(request, limit=32 * 1024 * 1024)
        if isinstance(b, JSONResponse):
            return b
        return handle(request, lambda: _lib().import_pack(b.get("pack"), bool(b.get("allow_update", False))), ui_only=True)

    @app.post("/api/library/own")
    async def post_library_own(request: Request) -> JSONResponse:
        b = await _safe_body(request)
        if isinstance(b, JSONResponse):
            return b
        return handle(request, lambda: {"item": _lib().save_own(b.get("item")).model_dump()}, ui_only=True)

    def _upload(b: dict[str, Any]) -> tuple[str, bytes]:
        import base64
        name = str(b.get("name", ""))
        try:
            data = base64.b64decode(str(b.get("data", "")), validate=True)
        except Exception:  # noqa: BLE001
            raise CadError("SCHEMA_INVALID", "Dateiinhalt ist kein gültiges Base64") from None
        from ..geometry.importers import FORMATS, MAX_FILE
        ext = name.rsplit(".", 1)[-1].lower() if "." in name else ""
        if ext not in FORMATS:
            raise CadError("IMPORT_FORMAT", f"Format '.{ext}' wird nicht unterstützt (STEP, STL, 3MF, DXF)")
        if len(data) > MAX_FILE:
            raise CadError("TOO_LARGE", f"Datei größer als {MAX_FILE // 2**20} MB")
        return name, data

    @app.post("/api/import/reconstruct")
    async def post_import_reconstruct(request: Request) -> JSONResponse:
        """C-10: Netz (STL/3MF) parametrisch rekonstruieren – reine Analyse; Übernahme als Teil durch den Menschen (Befehl add_part)."""
        if getattr(request.state, "role", None) != "ui":
            return handle(request, lambda: None, ui_only=True)
        b = await _safe_body(request, limit=96 * 1024 * 1024)
        if isinstance(b, JSONResponse):
            return b

        def fn() -> Any:
            from ..geometry.importers import FORMATS
            name, data = _upload(b)
            pid = str(b.get("part") or "rekonstruktion")
            return state.engine.call("reconstruct", timeout=300, data=data, fmt=FORMATS[name.rsplit(".", 1)[-1].lower()],
                                     part_id=pid, label=str(b.get("label") or name.rsplit(".", 1)[0])[:120])
        return handle(request, fn, ui_only=True)

    @app.post("/api/import/probe")
    async def post_import_probe(request: Request) -> JSONResponse:
        if getattr(request.state, "role", None) != "ui":  # vor dem Lesen großer Daten abweisen
            return handle(request, lambda: None, ui_only=True)
        b = await _safe_body(request, limit=96 * 1024 * 1024)
        if isinstance(b, JSONResponse):
            return b
        def fn() -> Any:
            from ..geometry.importers import FORMATS
            name, data = _upload(b)
            return state.engine.call("import_probe", timeout=180, data=data, fmt=FORMATS[name.rsplit(".", 1)[-1].lower()])
        return handle(request, fn, ui_only=True)

    @app.post("/api/import")
    async def post_import(request: Request) -> JSONResponse:
        if getattr(request.state, "role", None) != "ui":  # vor dem Lesen großer Daten abweisen
            return handle(request, lambda: None, ui_only=True)
        """Datei ins Projekt (imports/) legen und Befehle zum Anlegen des Teils liefern (Übernahme per /api/commands)."""
        b = await _safe_body(request, limit=96 * 1024 * 1024)
        if isinstance(b, JSONResponse):
            return b
        def fn() -> Any:
            from ..core.model import ID_RE
            from ..geometry.importers import FORMATS
            p = state.require_project()
            name, data = _upload(b)
            fmt = FORMATS[name.rsplit(".", 1)[-1].lower()]
            info = state.engine.call("import_probe", timeout=180, data=data, fmt=fmt)  # erst prüfen, dann ablegen
            m = p.require_model()
            pid = str(b.get("part") or "")
            if not ID_RE.fullmatch(pid) or pid in {x.id for x in m.parts}:
                raise CadError("ID_EXISTS" if pid else "SCHEMA_INVALID", f"Teil-ID '{pid}' ungültig oder vergeben", ids=[pid] if pid else [])
            role = "print" if b.get("role") == "print" else "reference"
            label = str(b.get("label") or name)[:120]
            if fmt == "dxf":
                t = b.get("thickness", 3)
                if not isinstance(t, (int, float)) or isinstance(t, bool) or not 0 < t <= 1000:
                    raise CadError("OUT_OF_RANGE", "Dicke muss zwischen 0 und 1000 mm liegen")
                feats = [{"id": "kontur", "op": "extrude", "sketch": info["sketch"], "distance": t}]
                stored = p.store_import(name, data)  # Quelle bleibt im Projekt nachvollziehbar
            else:
                stored = p.store_import(name, data)
                feats = [{"id": "import", "op": "import", "file": stored["file"], "sha256": stored["sha256"], "format": fmt}]
                sc = b.get("scale", 1)
                if sc != 1:
                    if not isinstance(sc, (int, float)) or isinstance(sc, bool) or not 0 < sc <= 10000:
                        raise CadError("OUT_OF_RANGE", "Skalierung muss größer als 0 sein")
                    feats[0]["scale"] = sc
            cmds = [{"op": "add_part", "part": {"id": pid, "label": label, "role": role, "features": feats}}]
            return {"stored": stored, "probe": {k: v for k, v in info.items() if k != "sketch"}, "commands": cmds, "base_revision": p.revision}
        return handle(request, fn, ui_only=True)

    # ------------------------------------------------------------ Etappe D: Bewegung (nur lesen, alle Rollen)
    @app.post("/api/motion")
    async def post_motion(request: Request) -> JSONResponse:
        b = await _safe_body(request)
        if isinstance(b, JSONResponse):
            return b
        def fn() -> Any:
            m, _ = model_for(b.get("proposal"))
            steps = b.get("steps")
            if steps is not None and (not isinstance(steps, int) or not 2 <= steps <= 400):
                raise CadError("SCHEMA_INVALID", "steps muss eine ganze Zahl 2..400 sein")
            # Bewegungsweg: je Stellung Abstand und Schnitt (OCCT); bei schlanken Baugruppen mit vielen Paaren > 30 s
            return state.engine.call("motion", timeout=300, model_data=dump_model(m), motion=str(b.get("motion", "")), steps=steps)
        return handle(request, fn)

    @app.post("/api/kinematics")
    async def post_kinematics(request: Request) -> JSONResponse:
        b = await _safe_body(request)
        if isinstance(b, JSONResponse):
            return b
        def fn() -> Any:
            m, _ = model_for(b.get("proposal"))
            drive = b.get("drive") or {}
            if not isinstance(drive, dict) or not all(isinstance(v, (int, float)) and not isinstance(v, bool) for v in drive.values()):
                raise CadError("SCHEMA_INVALID", "drive muss {Gelenk: Zahl} sein")
            return state.engine.call("kinematics", model_data=dump_model(m), drive=drive)
        return handle(request, fn)

    # ------------------------------------------------------------ A-17 Versionen vergleichen (nur lesen, alle Rollen)
    @app.get("/api/versions")
    def get_versions(request: Request) -> JSONResponse:
        def fn() -> Any:
            v = state.require_project().list_versions()
            if getattr(request.state, "role", None) != "ui":
                v["siblings"] = []  # Agenten lesen nur dieses Projekt
            return v
        return handle(request, fn)

    def _version_source(request: Request, source: str) -> Model:
        p = state.require_project()
        if not re.fullmatch(r"r[0-9a-f]{16}", source) and getattr(request.state, "role", None) != "ui":
            raise CadError("FORBIDDEN_FOR_AGENT", "Agenten dürfen nur Stände aus dem Verlauf dieses Projekts lesen")
        return p.version_model(source)

    @app.get("/api/compare")
    def get_compare(request: Request, source: str) -> JSONResponse:
        def fn() -> Any:
            p = state.require_project()
            old, cur = _version_source(request, source), p.require_model()
            bo = state.engine.call("build", model_data=dump_model(old), mesh=False)
            bn = state.engine.call("build", model_data=dump_model(cur), mesh=False)
            d = insight.diff(old, cur, bo, bn, None, None)
            d["source"] = source
            return d
        return handle(request, fn)

    @app.get("/api/adopt")
    def get_adopt(request: Request, source: str, part: str) -> JSONResponse:
        """Liefert die Befehle zur Übernahme; angewendet wird nur über /api/commands (UI) oder als Vorschlag."""
        def fn() -> Any:
            p = state.require_project()
            plan = insight.adopt_plan(_version_source(request, source), p.require_model(), part)
            plan["source"] = source
            plan["base_revision"] = p.revision
            return plan
        return handle(request, fn)

    # ------------------------------------------------------------ Änderungen (nur UI)
    @app.post("/api/commands")
    async def post_commands(request: Request) -> JSONResponse:
        b = await _safe_body(request)
        if isinstance(b, JSONResponse):
            return b
        return handle(request, lambda: state.require_project().apply(b.get("commands"), b.get("base_revision", ""),
                                                                     str(b.get("summary", ""))[:200], "user"), ui_only=True)

    @app.post("/api/preview")
    async def post_preview(request: Request) -> JSONResponse:
        b = await _safe_body(request)
        if isinstance(b, JSONResponse):
            return b

        def fn() -> Any:
            p = state.require_project()
            m = p.preview(b.get("commands"), b.get("base_revision", ""))
            return state.engine.call("build", model_data=dump_model(m), quality=b.get("quality", "preview"),
                                     supersede="preview")
        return handle(request, fn, ui_only=True)

    @app.post("/api/undo")
    def post_undo(request: Request) -> JSONResponse:
        return handle(request, lambda: {"revision": state.require_project().undo()}, ui_only=True)

    @app.post("/api/redo")
    def post_redo(request: Request) -> JSONResponse:
        return handle(request, lambda: {"revision": state.require_project().redo()}, ui_only=True)

    @app.post("/api/reload")
    def post_reload(request: Request) -> JSONResponse:
        return handle(request, lambda: state.require_project().reload_external(), ui_only=True)

    @app.post("/api/restore")
    def post_restore(request: Request) -> JSONResponse:
        return handle(request, lambda: {"revision": state.require_project().restore_last_valid()}, ui_only=True)

    @app.post("/api/selector")
    async def post_selector(request: Request) -> JSONResponse:
        b = await _safe_body(request)
        if isinstance(b, JSONResponse):
            return b

        def fn() -> Any:
            m = state.require_project().require_model()
            return state.engine.call("selector", model_data=dump_model(m), part=str(b.get("part")), edge=int(b.get("edge", -1)))
        return handle(request, fn)

    @app.post("/api/sketch/solve")
    async def post_sketch_solve(request: Request) -> JSONResponse:
        """Skizze lösen (ohne zu speichern): Lage, Freiheitsgrade, Redundanz, Widersprüche, Profile."""
        b = await _safe_body(request)
        if isinstance(b, JSONResponse):
            return b

        def fn() -> Any:
            from pydantic import ValidationError
            from ..core.model import Sketch, _issues_from_validation
            from ..core.sketch import dimension_values, solve_sketch
            from ..core.validate import validate_semantics
            from ..geometry.sketchgeo import profile_regions
            m = state.require_project().require_model()
            try:
                sk = Sketch.model_validate(b.get("sketch"))
            except ValidationError as e:
                raise CadError.many(_issues_from_validation(e)) from None
            env = validate_semantics(m)
            res = solve_sketch(sk, dimension_values(sk, env.evaluate, "sketch")).to_dict()
            res["values"] = dimension_values(sk, env.evaluate, "sketch")
            if res["status"] == "widersprüchlich":  # Teillösung: Profile wären nicht aussagekräftig
                res["profiles"], res["profile_error"] = [], None
                return res
            try:
                regions = profile_regions(res["entities"], "sketch")
                res["profiles"] = [{"polygon": r["polygon"], "holes": r["hole_polygons"], "area": round(r["area"], 6)}
                                   for r in regions]
                res["profile_error"] = None
            except CadError as e:
                res["profiles"] = []
                res["profile_error"] = e.to_list()[0]
            return res
        return handle(request, fn)

    @app.post("/api/sketch/refs")
    async def post_sketch_refs(request: Request) -> JSONResponse:
        b = await _safe_body(request)
        if isinstance(b, JSONResponse):
            return b

        def fn() -> Any:
            m = state.require_project().require_model()
            before = b.get("before")
            return state.engine.call("sketch_refs", model_data=dump_model(m), part=str(b.get("part") or ""),
                                     plane=b.get("plane") or {}, before=str(before) if before else None)
        return handle(request, fn)

    @app.post("/api/render")
    async def post_render(request: Request) -> JSONResponse:
        """Bild des Modells für Agenten (PNG base64, Legende mit Farben und Abmessungen). Ändert nichts."""
        b = await _safe_body(request)
        if isinstance(b, JSONResponse):
            return b

        def fn() -> Any:
            m, _ = model_for(b.get("proposal"))
            kw = {k: b[k] for k in ("views", "width", "height", "highlight", "section", "mode", "parts", "direction") if k in b}
            return state.engine.call("render", timeout=120, model_data=dump_model(m), **kw)
        return handle(request, fn)

    @app.post("/api/distance")
    async def post_distance(request: Request) -> JSONResponse:
        """Exakter Mindestabstand zweier Teile/Instanzen (frei/berührung/durchdringung). Ändert nichts."""
        b = await _safe_body(request)
        if isinstance(b, JSONResponse):
            return b

        def fn() -> Any:
            m, _ = model_for(b.get("proposal"))
            return state.engine.call("distance", model_data=dump_model(m), a=str(b.get("a", "")), b=str(b.get("b", "")),
                                     mode=b.get("mode", "assembly"))
        return handle(request, fn)

    @app.post("/api/measure")
    async def post_measure(request: Request) -> JSONResponse:
        b = await _safe_body(request)
        if isinstance(b, JSONResponse):
            return b

        def fn() -> Any:
            m, _ = model_for(b.get("proposal"))
            return state.engine.call("measure", model_data=dump_model(m), a=b["a"], b=b.get("b"),
                                     mode=b.get("mode", "assembly"))
        return handle(request, fn)

    # ------------------------------------------------------------ Vorschläge
    @app.get("/api/proposals")
    def list_props(request: Request) -> JSONResponse:
        return handle(request, lambda: state.require_project().list_proposals())

    @app.get("/api/proposals/{pid}")
    def get_prop(request: Request, pid: str) -> JSONResponse:
        return handle(request, lambda: state.require_project().get_proposal(pid))

    @app.post("/api/proposals")
    async def post_prop(request: Request) -> JSONResponse:
        b = await _safe_body(request)
        if isinstance(b, JSONResponse):
            return b
        # Vorschläge sind immer Agentenvorschläge: Sperren und Grenzen bleiben unangetastet
        def fn() -> Any:
            p = state.require_project()
            raw = b
            if isinstance(b, dict) and isinstance(b.get("commands"), list):
                cmds, _ = _expand(p, b["commands"])      # Bausteine werden zu gewöhnlichen, sichtbaren Befehlen
                raw = {**b, "commands": cmds}
            return p.create_proposal(raw, "agent")
        return handle(request, fn)

    @app.get("/api/bausteine")
    def get_bausteine(request: Request) -> JSONResponse:
        """Konstruktionsbausteine: Felder und Ergebnis je Typ (für Agenten und Hilfe)."""
        from ..core.bausteine import DOC
        return handle(request, lambda: {"bausteine": DOC, "aufruf": {"op": "baustein", "typ": "<typ>", "part": "<teil>", "id": "<neue id>"},
                                        "hinweis": "Als Befehl in bauen/vorschlag_anlegen verwenden; wird zu gewöhnlichen Schritten aufgelöst."})

    @app.post("/api/proposals/{pid}/rebuild")
    def rebuild_prop(request: Request, pid: str) -> JSONResponse:
        """B-17: veralteten Vorschlag auf dem aktuellen Stand neu aufbauen (neuer Vorschlag, gleiche Befehle,
        gleiche Rechte des Urhebers). Nur der Mensch löst das aus; übernommen wird weiterhin nur per Annahme."""
        def fn() -> Any:
            p = state.require_project()
            old = p.get_proposal(pid)
            if old.get("tampered"):
                raise CadError("CONFLICT", "Vorschlag wurde verändert und wird nicht neu aufgebaut", ids=[pid])
            summary = str(old.get("summary") or "")
            summary = summary if summary.endswith("(neu aufgebaut)") else (summary + " (neu aufgebaut)")[:200]
            origin = "user" if old.get("origin") == "user" else "agent"  # Agentenbefehle behalten Agentenrechte
            new = p.create_proposal({"base_revision": p.revision, "summary": summary, "commands": old.get("commands") or []}, origin)
            new["rebuilt_from"] = pid
            return new
        return handle(request, fn, ui_only=True)

    @app.post("/api/proposals/{pid}/accept")
    async def accept_prop(request: Request, pid: str) -> JSONResponse:
        b = await _safe_body(request)
        if isinstance(b, JSONResponse):
            return b
        return handle(request, lambda: state.require_project().accept_proposal(pid, str(b.get("content_hash", ""))), ui_only=True)

    @app.post("/api/proposals/{pid}/reject")
    def reject_prop(request: Request, pid: str) -> JSONResponse:
        return handle(request, lambda: state.require_project().reject_proposal(pid), ui_only=True)

    # ------------------------------------------------------------ Annotationen
    @app.post("/api/annotations")
    async def post_annotations(request: Request) -> JSONResponse:
        b = await _safe_body(request)
        if isinstance(b, JSONResponse):
            return b

        def fn() -> Any:
            p = state.require_project()
            action = b.get("action")

            def mutate(a: dict[str, Any]) -> None:
                if action == "add_pin":
                    pin = b["pin"]
                    for k in ("part", "point", "normal", "comment"):
                        if k not in pin:
                            raise CadError("SCHEMA_INVALID", f"Pin braucht '{k}'")
                    p.require_model().part(pin["part"])
                    a["pins"].append({
                        "id": "pin-" + secrets.token_hex(3), "part": pin["part"], "feature": pin.get("feature"),
                        "point": [float(x) for x in pin["point"]][:3], "normal": [float(x) for x in pin["normal"]][:3],
                        "camera": pin.get("camera"), "revision": p.revision, "comment": str(pin["comment"])[:1000],
                        "created": _dt.datetime.now().isoformat(timespec="seconds")})
                elif action == "update_pin":
                    for x in a["pins"]:
                        if x["id"] == b["id"]:
                            if "comment" in b:
                                x["comment"] = str(b["comment"])[:1000]
                            if "resolved" in b:
                                x["resolved"] = bool(b["resolved"])
                            break
                    else:
                        raise CadError("NOT_FOUND", "Pin nicht gefunden")
                elif action == "remove_pin":
                    a["pins"] = [x for x in a["pins"] if x["id"] != b["id"]]
                elif action == "add_note":
                    n = b["note"]
                    note = {"id": "note-" + secrets.token_hex(3), "revision": p.revision,
                            **{k: str(n.get(k, ""))[:200] for k in ("test_value", "printer", "nozzle", "material", "layer_height", "result")},
                            "created": _dt.datetime.now().isoformat(timespec="seconds")}
                    if n.get("failed"):
                        note["failed"] = True  # Fehlschläge bleiben sichtbar
                    at = n.get("at")
                    if at:  # Stelle am Teil (wie ein Pin)
                        if not isinstance(at, dict) or not isinstance(at.get("point"), list) or len(at["point"]) != 3:
                            raise CadError("SCHEMA_INVALID", "Stelle braucht part und point [x,y,z]")
                        p.require_model().part(str(at.get("part", "")))
                        note["at"] = {"part": str(at["part"]), "point": [float(x) for x in at["point"]]}
                    a["print_notes"].append(note)
                elif action == "remove_note":
                    a["print_notes"] = [x for x in a["print_notes"] if x["id"] != b["id"]]
                elif action == "set_favorites":
                    fav = [str(x) for x in b.get("favorites", [])][:30]
                    a["favorites"] = fav
                else:
                    raise CadError("SCHEMA_INVALID", f"Unbekannte Aktion '{action}'")
            return p.update_annotations(mutate)
        return handle(request, fn, ui_only=True)

    # ------------------------------------------------------------ Leitfall 3: Befunde (D-10)
    def _profile_record(p: Project) -> dict[str, Any]:
        try:
            st = Fertigung(p).status()
        except CadError:
            st = {"settings": {}, "profile_state": "ungültig"}
        se = st.get("settings") or {}
        pv = st.get("process_values") or {}
        return {"machine": se.get("machine"), "process": se.get("process"), "filament": se.get("filament"),
                "fingerprint": st.get("fingerprint"), "state": st.get("profile_state"), "nozzle": st.get("nozzle"),
                "layer_height": pv.get("layer_height")}

    def _finding(p: Project, fid: str) -> dict[str, Any]:
        for f in p.annotations().get("findings", []):
            if f["id"] == fid:
                return f
        raise CadError("NOT_FOUND", f"Befund '{fid}' nicht gefunden", ids=[fid])

    def _update_finding(p: Project, fid: str, fn: Any) -> dict[str, Any]:
        out: dict[str, Any] = {}

        def mutate(a: dict[str, Any]) -> None:
            for f in a.setdefault("findings", []):
                if f["id"] == fid:
                    fn(f)
                    out.update(f)
                    return
            raise CadError("NOT_FOUND", f"Befund '{fid}' nicht gefunden", ids=[fid])
        p.update_annotations(mutate)
        return out

    # ------------------------------------------------------------ D-07 Zugang über Hüllkörper
    @app.get("/api/access")
    def get_access(request: Request) -> JSONResponse:
        """Gespeicherte Zugangsprüfungen (Definitionen; Ergebnisse gehören zur Revision und werden neu gerechnet)."""
        return handle(request, lambda: {"checks": state.require_project().annotations().get("access", [])})

    @app.post("/api/access/check")
    async def access_check(request: Request) -> JSONResponse:
        """Hüllkörper prüfen – reine Analyse, auch für Agenten. Ändert nichts."""
        b = await _safe_body(request)
        if isinstance(b, JSONResponse):
            return b

        def fn() -> Any:
            p = state.require_project()
            spec = b.get("spec")
            if spec is None and b.get("id"):
                spec = next((x["spec"] for x in p.annotations().get("access", []) if x["id"] == b["id"]), None)
                if spec is None:
                    raise CadError("NOT_FOUND", "Zugangsprüfung nicht gefunden", ids=[str(b["id"])])
            if not isinstance(spec, dict):
                raise CadError("SCHEMA_INVALID", "spec: Objekt erwartet")
            return state.engine.call("access", model_data=dump_model(p.require_model()), spec=spec)
        return handle(request, fn)

    @app.post("/api/access")
    async def access_save(request: Request) -> JSONResponse:
        b = await _safe_body(request)
        if isinstance(b, JSONResponse):
            return b

        def fn() -> Any:
            p = state.require_project()
            action = b.get("action")
            out: dict[str, Any] = {}
            spec = b.get("spec")
            if action == "save":
                if not isinstance(spec, dict) or spec.get("kind") is None:
                    raise CadError("SCHEMA_INVALID", "spec mit kind erwartet")
                state.engine.call("access", model_data=dump_model(p.require_model()), spec=spec)  # nur gültige speichern

            def mutate(a: dict[str, Any]) -> None:
                lst = a.setdefault("access", [])
                if action == "save":
                    item = {"id": "zug-" + secrets.token_hex(3), "label": str(b.get("label") or spec["kind"])[:120], "spec": spec,
                            "created": _dt.datetime.now().isoformat(timespec="seconds"), "revision": p.revision}
                    lst.append(item)
                    out["item"] = item
                elif action == "remove":
                    n = len(lst)
                    a["access"] = [x for x in lst if x["id"] != b.get("id")]
                    if len(a["access"]) == n:
                        raise CadError("NOT_FOUND", "Zugangsprüfung nicht gefunden")
                else:
                    raise CadError("SCHEMA_INVALID", "action: save oder remove")
            p.update_annotations(mutate)
            return {**out, "checks": p.annotations().get("access", [])}
        return handle(request, fn, ui_only=True)

    @app.get("/api/findings")
    def get_findings(request: Request) -> JSONResponse:
        """Befunde lesen (auch für Agenten: nur lesen)."""
        return handle(request, lambda: {"findings": state.require_project().annotations().get("findings", [])})

    @app.post("/api/findings")
    async def post_finding(request: Request) -> JSONResponse:
        """Beobachtung festhalten (z. B. „klemmt beim Rückhub“) an Teil, Revision, Bewegungsstellung und Druckprofil.
        Die Analyse liefert eine Hypothese (berechnet oder vermutet); bestätigt ist nichts ohne Messung/Vergleich."""
        b = await _safe_body(request)
        if isinstance(b, JSONResponse):
            return b

        def fn() -> Any:
            p = state.require_project()
            m = p.require_model()
            text = str(b.get("observation", "")).strip()[:500]
            if not text:
                raise CadError("SCHEMA_INVALID", "Beobachtung fehlt (was wurde festgestellt?)", path="observation")
            tol = b.get("tol_min")
            an = state.engine.call("finding", model_data=dump_model(m), motion=str(b.get("motion", "")), part=str(b.get("part", "")),
                                   q=float(b.get("q", 0)), phase=b.get("phase"), tol_min=float(tol) if tol is not None else None,
                                   tol_source=str(b.get("tol_source") or "") or None)
            now = _dt.datetime.now().isoformat(timespec="seconds")
            f = {"id": "bef-" + secrets.token_hex(3), "created": now, "revision": p.revision, "part": str(b["part"]),
                 "motion": an["motion"], "position": an["position"], "profile": _profile_record(p),
                 "observation": {"text": text, "time": now},
                 "hypotheses": [{"kind": an["cause_kind"], "text": an["cause"], "source": f"Analyse an {p.revision}"}],
                 "analysis": {k: an[k] for k in ("pair", "clearance_mm", "overlap_mm3", "collision", "p1", "p2", "stroke_min",
                                                   "narrow", "tolerance", "layer", "cause_kind", "method", "unit")},
                 "status": "hypothese", "measurements": [], "probes": [], "comparisons": []}
            p.update_annotations(lambda a: a.setdefault("findings", []).append(f))
            return f
        return handle(request, fn, ui_only=True)

    @app.post("/api/findings/{fid}")
    async def post_finding_action(fid: str, request: Request) -> JSONResponse:
        b = await _safe_body(request)
        if isinstance(b, JSONResponse):
            return b

        def fn() -> Any:
            p = state.require_project()
            f = _finding(p, fid)
            act = b.get("action")
            now = _dt.datetime.now().isoformat(timespec="seconds")
            if act == "measure":
                try:
                    val = float(b["value"])
                except (KeyError, TypeError, ValueError):
                    raise CadError("SCHEMA_INVALID", "Messwert muss eine Zahl sein", path="value") from None
                rec = {"id": "mess-" + secrets.token_hex(2), "what": str(b.get("what", "Spiel"))[:120], "value": val,
                       "unit": str(b.get("unit", "mm"))[:10], "time": now, "revision": p.revision}
                if b.get("nominal") is not None:
                    rec["nominal"] = float(b["nominal"])
                return _update_finding(p, fid, lambda x: x["measurements"].append(rec))
            if act in ("confirm", "refute"):
                ev = [str(e) for e in b.get("evidence", [])]
                known = {m["id"] for m in f["measurements"]} | {c["id"] for c in f["comparisons"]}
                if not ev or not set(ev) <= known:
                    raise CadError("PRECONDITION_FAILED", "Bestätigen/Verwerfen nur mit Messwert oder Variantenvergleich als Beleg",
                                   hint="Probekörper drucken und messen oder Variante vergleichen")
                cause = str(b.get("cause", "")).strip()[:300]
                if not cause:
                    raise CadError("SCHEMA_INVALID", "Ursache bzw. Begründung fehlt", path="cause")

                def setst(x: dict[str, Any]) -> None:
                    x["status"] = "bestaetigt" if act == "confirm" else "widerlegt"
                    x["decision"] = {"cause": cause, "evidence": ev, "time": now, "revision": p.revision}
                return _update_finding(p, fid, setst)
            if act == "probe":
                m = p.require_model()
                an = f["analysis"]
                center = [(a + c) / 2 for a, c in zip(an["p1"], an["p2"])]
                parts = list(an["pair"])
                out = prepare_output_dir(p.root, p.root / "exports" / f"probekoerper-{fid}", ["manifest.json", *[f"probe_{x}.stl" for x in parts]])
                try:
                    r = state.engine.call("probe", timeout=120, model_data=dump_model(m), motion=f["motion"], q=f["position"]["q"],
                                          phase=f["position"]["phase"], parts=parts, center=center, size=float(b.get("size", 16)),
                                          out_dir=str(out), revision=p.revision or "", root=str(p.root),
                                          info={"finding": fid, "position": f["position"], "profile": f["profile"]})
                except BaseException:
                    _remove_if_empty(out)
                    raise
                rec = {"dir": r["dir"], "files": [x["file"] for x in r["bodies"]], "sizes": {x["part"]: x["size"] for x in r["bodies"]},
                       "revision": p.revision, "time": now}
                return _update_finding(p, fid, lambda x: x["probes"].append(rec))
            if act == "compare":
                prop = b.get("proposal")
                m, pr = model_for(str(prop) if prop else None)
                an = state.engine.call("finding", model_data=dump_model(m), motion=f["motion"], part=f["part"], q=f["position"]["q"],
                                       phase=f["position"]["phase"], tol_min=f["analysis"]["tolerance"]["min_mm"],
                                       tol_source=f["analysis"]["tolerance"]["source"])
                prof = _profile_record(p)
                rec = {"id": "vgl-" + secrets.token_hex(2), "against": prop or p.revision, "time": now,
                       "before": {"clearance_mm": f["analysis"]["clearance_mm"], "cause_kind": f["analysis"]["cause_kind"],
                                  "stroke_min": f["analysis"]["stroke_min"]["clearance_mm"]},
                       "after": {"clearance_mm": an["clearance_mm"], "cause_kind": an["cause_kind"], "cause": an["cause"],
                                 "stroke_min": an["stroke_min"]["clearance_mm"]},
                       "same_conditions": prof.get("fingerprint") == f["profile"].get("fingerprint"),
                       "profile": prof}
                return _update_finding(p, fid, lambda x: x["comparisons"].append(rec))
            raise CadError("SCHEMA_INVALID", f"Unbekannte Aktion '{act}'", hint="measure, probe, compare, confirm, refute")
        return handle(request, fn, ui_only=True)

    @app.get("/api/pins/status")
    def pins_status(request: Request) -> JSONResponse:
        def fn() -> Any:
            p = state.require_project()
            pins = p.annotations().get("pins", [])
            if not pins or p.model is None:
                return {"pins": {}}
            return state.engine.call("pins", model_data=dump_model(p.model), pins=pins)
        return handle(request, fn)

    # ------------------------------------------------------------ Export, Test, Varianten
    @app.post("/api/export")
    async def post_export(request: Request) -> JSONResponse:
        b = await _safe_body(request)
        if isinstance(b, JSONResponse):
            return b

        def fn() -> Any:
            fm = b.get("formats") or ["stl", "step"]
            if not set(fm) <= {"stl", "step", "3mf", "bom", "paket", "makerworld"}:
                raise CadError("SCHEMA_INVALID", "Formate: stl, step, 3mf, bom, paket, makerworld")
            wahl = b.get("makerworld") if isinstance(b.get("makerworld"), dict) else None
            res = state.require_project().export(b.get("parts"), fm, bool(b.get("step_per_part")), bool(b.get("confirm")), makerworld=wahl)
            return res, res.get("warnings", [])
        return handle(request, fn)

    # ------------------------------------------------------------ Vision: Lösungsbibliothek, KI-Werkzeuge, Nachweise
    def _bib() -> Any:
        from ..loesungen.bibliothek import Bibliothek
        return Bibliothek.default()

    def _eng(timeout: float = 300) -> Callable[..., dict[str, Any]]:
        return lambda kind, **kw: state.engine.call(kind, timeout=timeout, **kw)

    def _bed() -> dict[str, str]:
        from ..loesungen.bibliothek import kontext_bedingungen
        return kontext_bedingungen(state.project.root if state.project else None)

    @app.get("/api/loesungen")
    def get_loesungen(request: Request, q: str = "", kategorie: str | None = None) -> JSONResponse:
        from ..loesungen.rezept import KATEGORIEN
        return handle(request, lambda: {"items": _bib().suche(q[:300], kategorie or None), "kategorien": KATEGORIEN,
                                        "kennzahlen": _bib().kennzahlen()})

    @app.get("/api/loesungen/detail")
    def get_loesung_detail(request: Request, id: str, version: int | None = None) -> JSONResponse:
        def fn() -> Any:
            from ..loesungen.bibliothek import erfahrungswerte
            d = _bib().detail(id[:60], version)
            r, _ = _bib().hole(d["id"], d["version"], auch_vorschlag=True)
            d["erfahrungswerte"] = erfahrungswerte(r, _bed())
            d["bedingungen_aktuell"] = _bed()
            return d
        return handle(request, fn)

    def _plan(b: dict[str, Any], sperren: bool) -> dict[str, Any]:
        from ..loesungen.bibliothek import erfahrungswerte, vorbelegung
        from ..loesungen.rezept import aufloesen
        p = state.require_project()
        m = p.require_model()
        r, st = _bib().hole(str(b.get("id", ""))[:60], b.get("version"), auch_vorschlag=False)
        at = b.get("at") or [0, 0, 0]
        if not (isinstance(at, list) and len(at) == 3 and all(isinstance(x, (int, float)) and not isinstance(x, bool) for x in at)):
            raise CadError("SCHEMA_INVALID", "at: [x, y, z] in mm", path="at")
        ein = dict(b.get("eingaben") or {})
        aufgabe = str(b.get("aufgabe") or "")[:300]
        quelle = {k: "Eingabe" for k in ein}
        for k, v in (vorbelegung(r, aufgabe) if aufgabe else {}).items():
            if k not in ein:
                ein[k], quelle[k] = v, "Aufgabe"
        erf = erfahrungswerte(r, _bed())
        if b.get("erfahrung", True):
            for k, e in erf.items():
                if k not in ein:
                    ein[k], quelle[k] = e["wert"], "Erfahrung"
        res = aufloesen(r, ein, m, b.get("praefix") or None, (float(at[0]), float(at[1]), float(at[2])), sperren=sperren)
        res["annahmen"] = [{"eingabe": k, "label": e.label, "wert": res["eingaben"][k], "einheit": e.einheit,
                            "quelle": quelle.get(k, "Standard"), "bereich": [e.min, e.max], "hinweis": e.hinweis,
                            "erfahrung": erf.get(k, {}).get("text")} for k, e in r.eingaben.items()]
        res["grenzen"] = r.grenzen.model_dump(mode="json")
        res["versuche"] = [v.model_dump(mode="json") for v in r.versuche]
        res["nachweis"] = _bib().nachweis_stand(r.id, r.hash)
        res["name"], res["status"] = r.name, st
        res["base_revision"] = p.revision
        return res

    @app.post("/api/loesungen/plan")
    async def post_loesung_plan(request: Request) -> JSONResponse:
        """Nur Plan: Befehle, Prüfungen, Anforderungen, Annahmen. Übernehmen per /api/loesungen/einsetzen (Mensch) oder
        /api/loesungen/vorschlag (Agent)."""
        b = await _safe_body(request)
        if isinstance(b, JSONResponse):
            return b
        return handle(request, lambda: _plan(b, sperren=getattr(request.state, "role", None) == "ui"))

    @app.post("/api/loesungen/einsetzen")
    async def post_loesung_einsetzen(request: Request) -> JSONResponse:
        b = await _safe_body(request)
        if isinstance(b, JSONResponse):
            return b
        def fn() -> Any:
            pl = _plan(b, sperren=True)
            if b.get("base_revision") and b["base_revision"] != pl["base_revision"]:
                raise CadError("REVISION_CONFLICT", "Projekt hat sich geändert: Plan neu erstellen")
            cmds = pl["commands"] + pl["requirements"] + [{"op": "set_test", "test": t} for t in pl["tests"]]
            res = state.require_project().apply(cmds, pl["base_revision"], f"Lösung eingesetzt: {pl['name']} ({pl['praefix']})", "user")
            _try(lambda: _kz().log("einsatz", loesung=pl["quelle"]["loesung"], weg="mensch"))
            return {**res, "praefix": pl["praefix"], "notes": pl["notes"]}
        return handle(request, fn, ui_only=True)

    @app.post("/api/loesungen/vorschlag")
    async def post_loesung_vorschlag(request: Request) -> JSONResponse:
        """Agent: Lösung als Vorschlag mit Prüfungen; der Mensch nimmt ihn an (Anforderungen setzt er bewusst selbst)."""
        b = await _safe_body(request)
        if isinstance(b, JSONResponse):
            return b
        def fn() -> Any:
            pl = _plan(b, sperren=False)
            p = state.require_project()
            prop = p.create_proposal({"base_revision": pl["base_revision"], "summary": f"Lösung {pl['name']} ({pl['praefix']})",
                                      "commands": pl["commands"]}, "agent", tests=pl["tests"])
            _try(lambda: _kz().log("einsatz", loesung=pl["quelle"]["loesung"], weg="agent"))
            return {"proposal": prop, "annahmen": pl["annahmen"], "notes": pl["notes"], "requirements": pl["requirements"]}
        return handle(request, fn)

    @app.post("/api/loesungen/pruefen")
    async def post_loesung_pruefen(request: Request) -> JSONResponse:
        b = await _safe_body(request)
        if isinstance(b, JSONResponse):
            return b
        return handle(request, lambda: _bib().pruefen(str(b.get("id", ""))[:60], _eng(), b.get("version")))

    @app.post("/api/loesungen/werkzeug")
    async def post_loesung_werkzeug(request: Request) -> JSONResponse:
        """Neues Werkzeug (Rezept) vorschlagen: Selbsttest läuft sofort; dauerhaft erst nach Freigabe durch den Menschen."""
        b = await _safe_body(request, limit=2 * 1024 * 1024)
        if isinstance(b, JSONResponse):
            return b
        autor = "nutzer" if getattr(request.state, "role", None) == "ui" else "agent"
        return handle(request, lambda: _bib().vorschlagen(b.get("rezept"), autor, _eng()))

    @app.get("/api/loesungen/vorschlaege")
    def get_loesung_vorschlaege(request: Request) -> JSONResponse:
        return handle(request, lambda: {"vorschlaege": _bib().vorschlaege()})

    @app.post("/api/loesungen/entscheiden")
    async def post_loesung_entscheiden(request: Request) -> JSONResponse:
        b = await _safe_body(request)
        if isinstance(b, JSONResponse):
            return b
        return handle(request, lambda: _bib().entscheiden(str(b.get("id", "")), int(b.get("version") or 0), str(b.get("hash", "")),
                                                          bool(b.get("annehmen"))), ui_only=True)

    @app.post("/api/loesungen/nachweis")
    async def post_loesung_nachweis(request: Request) -> JSONResponse:
        b = await _safe_body(request)
        if isinstance(b, JSONResponse):
            return b
        def fn() -> Any:
            p = state.require_project()
            raw = dict(b.get("nachweis") or {})
            if not raw.get("bedingungen"):
                raw["bedingungen"] = {k: v for k, v in _bed().items() if v}
            return _bib().nachweis_melden(p.require_model(), str(b.get("teil", "")), raw, p.root.name, p.revision or "")
        return handle(request, fn, ui_only=True)

    @app.get("/api/loesungen/projekt")
    def get_loesungen_projekt(request: Request) -> JSONResponse:
        return handle(request, lambda: projekt_loesungen(state.require_project().require_model(), _bib()))

    def _kz() -> Any:
        from ..loesungen.kennzahlen import Kennzahlen
        return Kennzahlen.default()

    @app.get("/api/kennzahlen")
    def get_kennzahlen(request: Request) -> JSONResponse:
        return handle(request, lambda: _kz().zusammenfassung(_bib()))

    @app.post("/api/kennzahlen/benchmark")
    def post_kennzahlen_benchmark(request: Request) -> JSONResponse:
        from ..loesungen.kennzahlen import benchmark
        return handle(request, lambda: benchmark(_bib(), _eng(), _kz()))

    @app.post("/api/auswirkung")
    async def post_auswirkung(request: Request) -> JSONResponse:
        """'2 mm mehr Platz': Parameter um delta ändern und zeigen, welche Maße, Teile, Abstände zu Nachbarteilen und
        Prüfungen sich ändern. Ändert nichts; übernehmen per /api/commands (Mensch) oder Vorschlag (Agent)."""
        b = await _safe_body(request)
        if isinstance(b, JSONResponse):
            return b
        return handle(request, lambda: auswirkung(state.require_project(), state.engine, b))

    # ------------------------------------------------------------ Etappe F: Kalibrieren, Messreihen, Fotos
    def _lern() -> Any:
        from ..learning.store import Lernen
        return Lernen.default()

    @app.post("/api/calibration")
    def post_calibration(request: Request) -> JSONResponse:
        return handle(request, lambda: state.require_project().calibration())

    @app.get("/api/learning")
    def get_learning(request: Request) -> JSONResponse:
        from ..learning.store import ARTEN, ERGEBNISSE
        return handle(request, lambda: {"reihen": _lern().list(), "arten": ARTEN, "ergebnisse": ERGEBNISSE})

    @app.get("/api/learning/analyze")
    def get_learning_analyze(request: Request, ids: str = "") -> JSONResponse:
        return handle(request, lambda: _lern().analyze([x for x in ids.split(",") if x] or None))

    @app.post("/api/learning/series")
    async def post_learning_series(request: Request) -> JSONResponse:
        b = await _safe_body(request)
        if isinstance(b, JSONResponse):
            return b
        def fn() -> Any:
            raw = dict(b.get("reihe") or {})
            p = state.project
            if p is not None and not raw.get("projekt"):
                raw["projekt"], raw["revision"] = p.root.name, p.revision or ""
            return _lern().save(raw, b.get("id") or None)
        return handle(request, fn, ui_only=True)

    @app.post("/api/learning/delete")
    async def post_learning_delete(request: Request) -> JSONResponse:
        b = await _safe_body(request)
        if isinstance(b, JSONResponse):
            return b
        return handle(request, lambda: _lern().delete(str(b.get("id", ""))), ui_only=True)

    @app.post("/api/notes/photo")
    async def post_note_photo(request: Request) -> JSONResponse:
        if getattr(request.state, "role", None) != "ui":
            return handle(request, lambda: None, ui_only=True)
        b = await _safe_body(request, limit=16 * 1024 * 1024)
        if isinstance(b, JSONResponse):
            return b
        def fn() -> Any:
            import base64
            try:
                data = base64.b64decode(str(b.get("data", "")), validate=True)
            except Exception:  # noqa: BLE001
                raise CadError("SCHEMA_INVALID", "Foto ist kein gültiges Base64") from None
            return {"file": state.require_project().store_photo(str(b.get("note", "")), str(b.get("name", "")), data)}
        return handle(request, fn, ui_only=True)

    @app.get("/api/notes/photo")
    def get_note_photo(request: Request, file: str) -> Any:
        if getattr(request.state, "role", None) != "ui":
            return handle(request, lambda: None, ui_only=True)
        import re as _re
        from fastapi.responses import FileResponse
        p = state.project
        if p is None or not _re.fullmatch(r"notizen/note-[0-9a-f]{6}-\d{1,4}\.(png|jpg|webp)", file):
            return JSONResponse(envelope(errors=[{"code": "NOT_FOUND", "path": "", "message": "Foto nicht gefunden"}]), 404)
        f = p.root / file
        if not f.is_file() or f.is_symlink():
            return JSONResponse(envelope(errors=[{"code": "NOT_FOUND", "path": "", "message": "Foto nicht gefunden"}]), 404)
        return FileResponse(str(f), media_type={"png": "image/png", "jpg": "image/jpeg", "webp": "image/webp"}[file.rsplit(".", 1)[1]])

    @app.post("/api/testfit")
    def post_testfit(request: Request) -> JSONResponse:
        return handle(request, lambda: state.require_project().testfit())

    @app.post("/api/open-folder")
    async def open_folder(request: Request) -> JSONResponse:
        b = await _safe_body(request)
        if isinstance(b, JSONResponse):
            return b

        def fn() -> Any:
            p = state.require_project()
            sub = str(b.get("dir", ""))
            target = check_within(p.root, p.root / "exports" / sub) if sub else check_within(p.root, p.root / "exports")
            if not target.is_dir():
                raise CadError("NOT_FOUND", "Exportordner existiert nicht")
            if sys.platform == "win32":
                os.startfile(str(target))  # type: ignore[attr-defined]
            elif sys.platform == "darwin":
                subprocess.Popen(["open", str(target)])
            else:
                subprocess.Popen(["xdg-open", str(target)], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            return {"opened": target.name}
        return handle(request, fn, ui_only=True)

    @app.post("/api/makerworld/video")
    async def post_makerworld_video(request: Request) -> JSONResponse:
        """Funktionsvideo aus der App (Bildschirmaufnahme der 3D-Ansicht) als Rohdaten: neben dem Export speichern."""
        raw = b""
        if getattr(request.state, "role", None) == "ui":
            chunks = []
            n = 0
            async for c in request.stream():
                n += len(c)
                if n > MAX_VIDEO:
                    return JSONResponse(envelope(errors=[{"code": "INPUT_TOO_LARGE", "path": "", "message": "Video größer als 300 MB"}]), 413)
                chunks.append(c)
            raw = b"".join(chunks)
        return handle(request, lambda: state.require_project().video_speichern(raw), ui_only=True)

    @app.post("/api/makerworld/oeffnen")
    def post_makerworld_oeffnen(request: Request) -> JSONResponse:
        """Öffnet MakerWorld im Standardbrowser (Hochladen und Anmelden macht der Mensch selbst)."""
        def fn() -> Any:
            import webbrowser
            webbrowser.open("https://makerworld.com/")
            return {"geoeffnet": "https://makerworld.com/"}
        return handle(request, fn, ui_only=True)

    @app.post("/api/variant")
    async def post_variant(request: Request) -> JSONResponse:
        b = await _safe_body(request)
        if isinstance(b, JSONResponse):
            return b
        return handle(request, lambda: state.require_project().save_variant(str(b.get("name", ""))), ui_only=True)

    # ------------------------------------------------------------ Projekte
    @app.get("/api/project/recent")
    def project_recent(request: Request) -> JSONResponse:
        return handle(request, lambda: {"recent": list_recent()}, ui_only=True)

    @app.post("/api/project/open")
    async def project_open(request: Request) -> JSONResponse:
        b = await _safe_body(request)
        if isinstance(b, JSONResponse):
            return b

        def fn() -> Any:
            path = Path(str(b.get("path", "")))
            if not path.is_absolute():
                raise CadError("INVALID_PATH", "Absoluten Ordnerpfad angeben")
            p = state.open_project(canonical(path))
            return {"name": p.root.name}
        return handle(request, fn, ui_only=True)

    @app.post("/api/project/new")
    async def project_new(request: Request) -> JSONResponse:
        b = await _safe_body(request)
        if isinstance(b, JSONResponse):
            return b

        def fn() -> Any:
            path = Path(str(b.get("path", "")))
            if not path.is_absolute():
                raise CadError("INVALID_PATH", "Absoluten Ordnerpfad angeben")
            root = create_project(path, str(b.get("template", "empty")))
            p = state.open_project(root)
            return {"name": p.root.name}
        return handle(request, fn, ui_only=True)

    EXAMPLES = {"enclosure": "Gehäuse mit Deckel", "pruefkoerper": "Druckprüfkörper", "plate": "Grundplatte"}

    @app.post("/api/project/migrate/check")
    async def project_migrate_check(request: Request) -> JSONResponse:
        """ARCH-07: Vorprüfung der Übernahme (nur lesen)."""
        b = await _safe_body(request)
        if isinstance(b, JSONResponse):
            return b

        def fn() -> Any:
            p = state.require_project()
            return MIG.precheck(p.root, state.engine, Path(b["target"]) if b.get("target") else None)
        return handle(request, fn, ui_only=True)

    @app.post("/api/project/migrate")
    async def project_migrate(request: Request) -> JSONResponse:
        """ARCH-07: v1-Projekt als Kopie übernehmen und die Kopie öffnen. Das Original bleibt unverändert."""
        b = await _safe_body(request)
        if isinstance(b, JSONResponse):
            return b

        def fn() -> Any:
            p = state.require_project()
            src = p.root
            rep = MIG.migrate_copy(src, state.engine, Path(b["target"]) if b.get("target") else None)
            np_ = state.open_project(Path(rep["target"]))
            return {"report": rep, "path": str(np_.root), "name": np_.root.name, "source": str(src)}
        return handle(request, fn, ui_only=True)

    @app.post("/api/project/adopt")
    def project_adopt(request: Request) -> JSONResponse:
        """ARCH-07: ausdrückliche Freigabe, das v1-Original hier zu bearbeiten (vorher Sicherung)."""
        def fn() -> Any:
            p = state.require_project()
            if not getattr(p, "legacy", False):
                raise CadError("PRECONDITION_FAILED", "Projekt ist kein v1-Projekt")
            r = MIG.adopt_in_place(p.root)
            p.legacy, p.read_only, p.read_only_reason = False, False, ""
            if p.model is not None:
                p._snapshot(p.model)
            return r
        return handle(request, fn, ui_only=True)

    @app.get("/api/project/examples")
    def project_examples(request: Request) -> JSONResponse:
        def fn() -> Any:
            return {"examples": [{"template": k, "name": v} for k, v in EXAMPLES.items()], "folder": str(_examples_dir())}
        return handle(request, fn, ui_only=True)

    @app.post("/api/project/example")
    async def project_example(request: Request) -> JSONResponse:
        """DES-12: direkt benutzbares Beispiel – neue Kopie im Beispielordner, sofort geöffnet (nie überschrieben)."""
        b = await _safe_body(request)
        if isinstance(b, JSONResponse):
            return b

        def fn() -> Any:
            tpl = str(b.get("template", ""))
            if tpl not in EXAMPLES:
                raise CadError("NOT_FOUND", f"Unbekanntes Beispiel {tpl!r}")
            base = _examples_dir()
            base.mkdir(parents=True, exist_ok=True)
            name = EXAMPLES[tpl]
            path = base / name
            n = 2
            while path.exists():
                path = base / f"{name} {n}"
                n += 1
            root = create_project(path, tpl)
            p = state.open_project(root)
            return {"name": p.root.name, "path": str(p.root)}
        return handle(request, fn, ui_only=True)

    @app.post("/api/project/pick-folder")
    def pick_folder(request: Request) -> JSONResponse:
        def fn() -> Any:
            return {"path": _native_folder_dialog()}
        return handle(request, fn, ui_only=True)

    @app.post("/api/worker/restart")
    def worker_restart(request: Request) -> JSONResponse:
        def fn() -> Any:
            state.engine.restart()
            return state.engine.status()
        return handle(request, fn, ui_only=True)

    @app.post("/api/debug/kill-worker")
    def kill_worker(request: Request) -> JSONResponse:
        def fn() -> Any:
            if not state.debug:
                raise CadError("FORBIDDEN_FOR_AGENT", "Nur im Testmodus (CADWB_DEBUG=1)")
            state.engine.kill_for_test()
            return state.engine.status()
        return handle(request, fn, ui_only=True)

    # ------------------------------------------------------------ B-07 Spracheingabe (lokal)
    @app.get("/api/speech")
    def get_speech(request: Request) -> JSONResponse:
        from . import speech
        return handle(request, speech.available, ui_only=True)

    @app.post("/api/speech/transcribe")
    async def post_speech(request: Request) -> JSONResponse:
        """Aufnahme (WAV, Base64) offline erkennen. Nur die Oberfläche; die Audiodatei wird danach gelöscht."""
        if getattr(request.state, "role", None) != "ui":
            return handle(request, lambda: None, ui_only=True)
        b = await _safe_body(request, limit=24 * 1024 * 1024)
        if isinstance(b, JSONResponse):
            return b

        def fn() -> Any:
            import base64
            from . import speech
            try:
                wav = base64.b64decode(str(b.get("data", "")), validate=True)
            except Exception:  # noqa: BLE001
                raise CadError("SCHEMA_INVALID", "Aufnahme ist kein gültiges Base64") from None
            return speech.transcribe(wav, str(b.get("culture") or "de-DE"))
        return handle(request, fn, ui_only=True)

    # ------------------------------------------------------------ A-23 3D-Maus
    def _spacemouse() -> Any:
        sm = getattr(state, "spacemouse", None)
        if sm is None:
            from .spacemouse import SpaceMouse
            sm = state.spacemouse = SpaceMouse()
            sm.start()
        return sm

    @app.get("/api/spacemouse")
    def get_spacemouse(request: Request) -> JSONResponse:
        """Zustand der 3D-Maus (6 Achsen, Tasten, verbunden). Nur die Oberfläche; Agenten steuern keine Ansicht."""
        return handle(request, lambda: _spacemouse().view(), ui_only=True)

    @app.post("/api/debug/spacemouse")
    async def debug_spacemouse(request: Request) -> JSONResponse:
        """Testmodus: HID-Bericht einspeisen (Hex), als käme er vom Gerät."""
        b = await _safe_body(request)
        if isinstance(b, JSONResponse):
            return b

        def fn() -> Any:
            if not state.debug:
                raise CadError("FORBIDDEN_FOR_AGENT", "Nur im Testmodus (CADWB_DEBUG=1)")
            sm = _spacemouse()
            for hx in b.get("reports") or []:
                sm.feed(bytes.fromhex(str(hx)))
            if "connected" in b:
                sm._set(connected=bool(b["connected"]), device=sm.state.get("device") or {"name": "Testgerät", "vid": "256f", "pid": "0000", "usage": "multi-axis"})
            return sm.view()
        return handle(request, fn, ui_only=True)

    @app.post("/api/debug/fail-builds")
    def debug_fail_builds(request: Request, n: int = 1) -> JSONResponse:
        def fn() -> Any:
            if not state.debug:
                raise CadError("FORBIDDEN_FOR_AGENT", "Nur im Testmodus (CADWB_DEBUG=1)")
            state.debug_fail_builds = max(0, min(int(n), 10))
            return {"fail_builds": state.debug_fail_builds}
        return handle(request, fn, ui_only=True)

    @app.post("/api/debug/sleep")
    def debug_sleep(request: Request, seconds: float = 2, timeout: float = 1) -> JSONResponse:
        def fn() -> Any:
            if not state.debug:
                raise CadError("FORBIDDEN_FOR_AGENT", "Nur im Testmodus (CADWB_DEBUG=1)")
            return state.engine.call("sleep", timeout=timeout, seconds=seconds)
        return handle(request, fn, ui_only=True)

    # ------------------------------------------------------------ Fertigung: Profile, Schnellprüfung, Schichten
    @app.get("/api/fertigung")
    def get_fertigung(request: Request) -> JSONResponse:
        def fn() -> Any:
            p = state.require_project()
            st = Fertigung(p).status()
            return {**st, "presets": presets_for(st["settings"].get("machine"))}
        return handle(request, fn)

    @app.post("/api/fertigung")
    async def post_fertigung(request: Request) -> JSONResponse:
        b = await _safe_body(request)
        if isinstance(b, JSONResponse):
            return b

        def fn() -> Any:
            p = state.require_project()
            for k in ("machine", "process", "filament"):
                if b.get(k) is not None and not isinstance(b.get(k), str):
                    raise CadError("SCHEMA_INVALID", f"{k}: Profilname erwartet")
            ov = b.get("overrides") or {}
            if not isinstance(ov, dict):
                raise CadError("SCHEMA_INVALID", "overrides: Objekt erwartet")
            with p._mutex:
                return Fertigung(p).save(b.get("machine"), b.get("process"), b.get("filament"), ov)
        return handle(request, fn, ui_only=True)  # Profile sind Einstellungen: nie durch Agenten

    @app.post("/api/fertigung/import")
    async def import_profile(request: Request) -> JSONResponse:
        b = await _safe_body(request)
        if isinstance(b, JSONResponse):
            return b

        def fn() -> Any:
            from ..fab import bambu as _bb
            e = _bb.require_engine()
            return _bb.import_user_profile(e, str(b.get("kind", "")), b.get("content"), bool(b.get("allow_update")))
        return handle(request, fn, ui_only=True)  # Profile sind Einstellungen: nur bewusst durch den Menschen

    @app.post("/api/ui/selection")
    async def post_selection(request: Request) -> JSONResponse:
        b = await _safe_body(request)
        if isinstance(b, JSONResponse):
            return b

        def fn() -> Any:
            p = state.require_project()
            sel = {k: b[k] for k in ("part", "feature", "param", "pin", "entity", "extra") if b.get(k) is not None}
            if len(json.dumps(sel)) > 2000:
                raise CadError("INPUT_TOO_LARGE", "Auswahl zu groß")
            state.ui_selection = {**sel, "revision": p.revision}
            return state.ui_selection
        return handle(request, fn, ui_only=True)

    @app.get("/api/selection")
    def get_selection(request: Request) -> JSONResponse:
        def fn() -> Any:
            p = state.require_project()
            s = dict(state.ui_selection)
            s["current"] = s.get("revision") == p.revision
            return s
        return handle(request, fn)

    # ------------------------------------------------------------ Geisto (lokales Modell, nur Vorschläge)
    @app.get("/api/assistant")
    def get_assistant(request: Request, probe: int = 0, tools: int = 0, model: str | None = None) -> JSONResponse:
        def fn() -> Any:
            out: dict[str, Any] = {"job": state.assistant.view(), "endpoint": state.llm_endpoint}
            if probe:
                try:
                    out["models"] = list_models(state.llm_endpoint)
                    out["reachable"] = True
                except CadError as e:
                    out["models"], out["reachable"], out["probe_error"] = [], False, e.to_list()
                if tools and out["reachable"]:
                    # B-06: Werkzeugfähigkeit je Modell (oder nur das genannte) – Ergebnis wird für die Anzeige gemerkt
                    from ..ai.assistant import tool_probe
                    sel = [m["id"] for m in out["models"] if model is None or m["id"] == model]
                    res = [tool_probe(state.llm_endpoint, mid) for mid in sel]
                    state.tool_probes = {**getattr(state, "tool_probes", {}), **{r["model"]: r for r in res}}
                    out["tool_probe"] = res
                out["tool_probes"] = getattr(state, "tool_probes", {})
            return out
        return handle(request, fn, ui_only=True)

    @app.post("/api/assistant")
    async def post_assistant(request: Request) -> JSONResponse:
        b = await _safe_body(request)
        if isinstance(b, JSONResponse):
            return b

        def fn() -> Any:
            from ..ai import auftrag as AU
            p = state.require_project()
            auftrag = b.get("auftrag")
            model = b.get("model")
            if not model:
                try:
                    models = list_models(state.llm_endpoint)
                except CadError:
                    if auftrag is None:
                        raise
                    models = []  # Vorprüfung des Auftrags läuft auch ohne Modell (Konflikte zuerst)
                if not models and auftrag is None:
                    raise CadError("SERVICE_UNAVAILABLE", "Lokaler Server läuft, aber kein Sprachmodell ist geladen",
                                   hint="Modell in LM Studio laden (lms load …)")
                model = models[0]["id"] if models else ""
            note = {k: v for k, v in state.ui_selection.items() if k != "revision"} if state.ui_selection.get("revision") == p.revision else {}
            cur = b.get("cursor")
            if isinstance(cur, dict) and len(json.dumps(cur)) < 1000:
                note["cursor"] = cur  # B-02: Stelle unter dem Mauszeiger (Leertaste), nur Daten
            factory = state.assistant_backend or (lambda: _SelfBackend(state.port, state.cli_token))
            return state.assistant.start(factory, state.llm_endpoint, str(model), str(b.get("prompt", ""))[:2000], note, auftrag=auftrag,
                                         precheck=lambda a: AU.precheck(p.require_model(), AU.parse_auftrag(a)),
                                         chat=bool(b.get("chat")) and auftrag is None)
        return handle(request, fn, ui_only=True)

    @app.get("/api/assistant/servers")
    def get_assistant_servers(request: Request) -> JSONResponse:
        """Lokale Modellserver erkennen (LM Studio, Ollama, llama.cpp, Jan, …); nur Loopback, startet nichts."""
        from ..ai.assistant import discover_servers
        return handle(request, lambda: {"servers": discover_servers([state.llm_endpoint]), "endpoint": state.llm_endpoint}, ui_only=True)

    @app.post("/api/assistant/endpoint")
    async def post_assistant_endpoint(request: Request) -> JSONResponse:
        b = await _safe_body(request)
        if isinstance(b, JSONResponse):
            return b

        def fn() -> Any:
            from ..ai.assistant import check_endpoint
            state.llm_endpoint = check_endpoint(str(b.get("endpoint", "")))
            return {"endpoint": state.llm_endpoint}
        return handle(request, fn, ui_only=True)

    @app.post("/api/assistant/chat/clear")
    def clear_assistant_chat(request: Request) -> JSONResponse:
        return handle(request, lambda: state.assistant.clear_chat(), ui_only=True)

    @app.post("/api/assistant/cancel")
    def cancel_assistant(request: Request) -> JSONResponse:
        return handle(request, lambda: state.assistant.cancel(), ui_only=True)

    @app.post("/api/assistant/pause")
    async def pause_assistant(request: Request) -> JSONResponse:
        b = await _safe_body(request)
        if isinstance(b, JSONResponse):
            return b
        return handle(request, lambda: state.assistant.pause(bool(b.get("pause", True))), ui_only=True)

    @app.get("/api/printcheck")
    def get_printcheck(request: Request, proposal: str | None = None) -> JSONResponse:
        def fn() -> Any:
            p = state.require_project()
            st = Fertigung(p).status()
            m, _ = model_for(proposal)                  # auch Stand eines Vorschlags (vor der Annahme)
            res = state.engine.call("printcheck", timeout=120, model_data=dump_model(m),
                                    threshold_deg=st.get("threshold_deg"), limits=st.get("limits"), walls=st.get("walls"))
            res["threshold_source"] = (f"Profil „{st['settings'].get('process')}“: support_threshold_angle"
                                       if st.get("threshold_deg") is not None else None)
            warn = [] if st.get("threshold_deg") is not None else [
                "Überhang ungeprüft: kein Profil mit Überhangschwelle gewählt (keine eigene Schwelle angenommen)"]
            if st.get("limits") is None:
                warn.append("Bauraum ungeprüft: kein Maschinenprofil gewählt")
            return res, warn
        return handle(request, fn)

    @app.post("/api/workcopy/check")
    async def post_workcopy_check(request: Request) -> JSONResponse:
        """B-03/B-12: Arbeitskopie eines Agenten prüfen (Befehle auf aktuellem Stand, nichts wird gespeichert).

        Liefert Bauzustand, Prüfbericht nach Profil, Auftragsbewertung und Verstöße gegen den Auftrag."""
        b = await _safe_body(request)
        if isinstance(b, JSONResponse):
            return b
        def fn() -> Any:
            from ..ai import auftrag as AU
            from ..core.commands import apply_commands, parse_commands
            p = state.require_project()
            if str(b.get("base_revision", "")) != p.revision:
                raise CadError("REVISION_CONFLICT", "Arbeitskopie beruht auf einem älteren Stand", hint="Kontext neu lesen")
            a = AU.parse_auftrag(b["auftrag"]) if b.get("auftrag") else None
            base = p.require_model()
            role = getattr(request.state, "role", None)
            new = apply_commands(base, parse_commands(b.get("commands") or []), "user" if role == "ui" else "agent")
            scope = AU.scope_errors(base, new, a) if a else []
            md = dump_model(new)
            rep = _try(lambda: state.engine.call("report", model_data=md))
            build = state.engine.call("metrics", model_data=md)
            res = {"base_revision": p.revision, "result_revision": revision_of(new), "scope_errors": scope,
                   "errors": build.get("errors") or [],
                   "parts": {k: {"size": (v.get("metrics") or {}).get("bbox", {}).get("size"), "volume": (v.get("metrics") or {}).get("volume"),
                                 "ok": v.get("ok")} for k, v in (build.get("parts") or {}).items()},
                   "report": None if rep is None else {"summary": rep.get("summary"), "blocking": rep.get("blocking"),
                                                       "auffaellig": [c for c in rep.get("checks", []) if c.get("status") != "pass"]}}
            if a:
                res["auftrag"] = AU.evaluate(new, a, rep)
            return res
        return handle(request, fn)

    @app.post("/api/agent/build")
    async def post_agent_build(request: Request) -> JSONResponse:
        """Ein Aufruf für Agenten: Befehle auf dem aktuellen Stand anwenden (nichts wird gespeichert), aufbauen, prüfen
        (inkl. eigener Prüfungen), Druck-Schnellprüfung, optional Bild und optional gleich als Vorschlag einreichen."""
        b = await _safe_body(request)
        if isinstance(b, JSONResponse):
            return b

        def fn() -> Any:
            from ..core.commands import apply_commands, parse_commands
            from ..geometry.geotests import parse_tests
            p = state.require_project()
            if b.get("base_revision") and str(b["base_revision"]) != p.revision:
                raise CadError("REVISION_CONFLICT", "Befehle beruhen auf einem älteren Stand", hint="kontext neu lesen")
            raw_cmds = b.get("commands") or []
            notes: list[str] = []
            tests = b.get("tests") or []
            if tests:
                tests = [t.model_dump(mode="json", exclude_defaults=True) | {"id": t.id, "label": t.label, "type": t.type}
                         for t in parse_tests(tests)]
            role = getattr(request.state, "role", None)
            if b.get("proposal") and (raw_cmds or b.get("propose")):
                raise CadError("SCHEMA_INVALID", "proposal (vorhandenen Vorschlag prüfen) nicht zusammen mit commands oder propose",
                               hint="Entweder einen Vorschlag prüfen oder neue Befehle bauen")
            if b.get("proposal"):
                new, _ = model_for(str(b["proposal"]))
            elif raw_cmds:
                raw_cmds, notes = _expand(p, raw_cmds)
                new = apply_commands(p.require_model(), parse_commands(raw_cmds), "user" if role == "ui" else "agent")
            else:
                new = p.require_model()
            md = dump_model(new)
            build = state.engine.call("metrics", model_data=md)
            parts: dict[str, Any] = {}
            for k, v in (build.get("parts") or {}).items():
                e: dict[str, Any] = {"ok": v.get("ok"), "size": (v.get("metrics") or {}).get("bbox", {}).get("size"),
                                     "volume": (v.get("metrics") or {}).get("volume")}
                bad = [s for s in v.get("steps") or [] if not s.get("ok", True)]
                if bad:
                    e["failed_step"] = bad[0].get("id")
                    e["errors"] = v.get("errors")
                parts[k] = e
            res: dict[str, Any] = {"base_revision": p.revision, "result_revision": revision_of(new), "parts": parts, "hinweise": notes,
                                   "commands_expanded": len(raw_cmds) if notes or len(raw_cmds) != len(b.get("commands") or []) else None,
                                   "build_ok": all(x["ok"] for x in parts.values()) and not (build.get("errors") or []),
                                   "errors": build.get("errors") or []}
            rep = _try(lambda: state.engine.call("report", model_data=md, tests=tests or None, gruendlich=bool(b.get("gruendlich"))))
            if rep is not None:
                res["report"] = {"summary": rep.get("summary"), "blocking": rep.get("blocking"),
                                 "auffaellig": [{k: c.get(k) for k in ("id", "status", "message", "remedy", "parts") if c.get(k) not in (None, "", [])}
                                                for c in rep.get("checks", []) if c.get("status") != "pass" and not c.get("test")]}
                res["tests"] = [{k: c.get(k) for k in ("test", "label", "status", "value", "unit", "limit", "message", "remedy", "collision", "weg")
                                 if c.get(k) not in (None, "")} for c in rep.get("checks", []) if c.get("test")]
            st = _try(lambda: Fertigung(p).status()) or {}
            pc = _try(lambda: state.engine.call("printcheck", timeout=120, model_data=md, threshold_deg=st.get("threshold_deg"),
                                                limits=st.get("limits"), walls=st.get("walls")))
            if pc is not None:
                res["druck"] = {"profil": st.get("profile_state"), "threshold_deg": pc.get("threshold_deg"),
                                "parts": {k: {"ok": v.get("ok"), "area_mm2": v.get("area_mm2"), "fits_bed": (v.get("fits") or {}).get("ok")}
                                          for k, v in (pc.get("parts") or {}).items()}}
            img = b.get("image")
            if img and any(x["ok"] for x in parts.values()):
                kw = {k: img[k] for k in ("views", "width", "height", "highlight", "section", "mode", "parts", "direction") if k in img} \
                    if isinstance(img, dict) else {"views": ["iso", "iso_hinten"], "width": 520, "height": 400}
                r = _try(lambda: state.engine.call("render", timeout=120, model_data=md, **kw))
                if r is not None:
                    res["png_b64"] = r["png_b64"]
                    res["image"] = {k: r[k] for k in ("size", "views", "legend")}
            failed = [t for t in res.get("tests", []) if t["status"] in ("fail", "error")]
            ready = res["build_ok"] and rep is not None and not rep.get("blocking")
            res["ready"] = ready
            if b.get("propose"):
                if not raw_cmds:
                    raise CadError("SCHEMA_INVALID", "propose braucht commands", path="commands")
                if ready or b.get("propose") == "force":
                    prop = p.create_proposal({"base_revision": p.revision, "summary": str(b.get("summary") or "Vorschlag"),
                                              "commands": raw_cmds}, "agent", tests=tests or None)
                    res["proposal"] = {k: prop.get(k) for k in ("id", "status", "reused") if prop.get(k) is not None}
            res["next"] = ("Aufbaufehler beheben: " + "; ".join(f"{k}/{v['failed_step']}" for k, v in parts.items() if v.get("failed_step"))
                           if not res["build_ok"] else
                           "Prüfungen nachbessern: " + ", ".join(t["test"] for t in failed) if failed else
                           "Blockierende Prüfpunkte beheben: " + ", ".join(rep.get("blocking") or []) if rep is not None and rep.get("blocking") else
                           "Vorschlag liegt vor – der Mensch nimmt in der App an" if res.get("proposal") else
                           "Bereit: mit propose:true als Vorschlag einreichen")
            return res
        return handle(request, fn)

    @app.post("/api/auftrag/precheck")
    async def post_auftrag_precheck(request: Request) -> JSONResponse:
        b = await _safe_body(request)
        if isinstance(b, JSONResponse):
            return b
        def fn() -> Any:
            from ..ai import auftrag as AU
            p = state.require_project()
            return AU.precheck(p.require_model(), AU.parse_auftrag(b.get("auftrag")))
        return handle(request, fn)

    @app.get("/api/variants/compare")
    def get_props_compare(request: Request, ids: str) -> JSONResponse:
        """B-14: mehrere Vorschläge (Varianten) nebeneinander: Parameter, Maße, Volumen, Prüfstatus."""
        def fn() -> Any:
            p = state.require_project()
            out = []
            base_rows: dict[str, Any] = {}
            for pid in [x for x in ids.split(",") if x][:6]:
                prop = p.get_proposal(pid)
                new = p.proposal_model(prop)
                base = _base_model(p, prop)
                bo = base_rows.get(prop["base_revision"]) or state.engine.call("build", model_data=dump_model(base), mesh=False)
                base_rows[prop["base_revision"]] = bo
                bn = state.engine.call("build", model_data=dump_model(new), mesh=False)
                rn = _try(lambda: state.engine.call("report", model_data=dump_model(new)))
                d = insight.diff(base, new, bo, bn, None, rn)
                out.append({"id": pid, "summary": prop.get("summary"), "status": prop.get("status"), "stale": prop.get("stale"),
                            "parameters": d["parameters"], "parts": d["parts"],
                            "report": None if rn is None else {"summary": rn.get("summary"), "blocking": rn.get("blocking")}})
            return {"variants": out}
        return handle(request, fn)

    @app.post("/api/print/compare")
    async def post_print_compare(request: Request) -> JSONResponse:
        """Leitfall 1: Vorschlag gegen Ausgangsstand mit identischem Profil (Überhang, Inseln, Zeit, Material, Stütze)."""
        b = await _safe_body(request)
        if isinstance(b, JSONResponse):
            return b
        def fn() -> Any:
            from .slicing import compare_print
            p = state.require_project()
            prop = p.get_proposal(str(b.get("proposal", "")))
            res = compare_print(p, Fertigung(p), {"ausgang": _base_model(p, prop), "variante": p.proposal_model(prop)},
                                slice_too=bool(b.get("slice", True)))
            res["proposal"] = prop["id"]
            return res
        return handle(request, fn)

    @app.get("/api/islands")
    def get_islands(request: Request) -> JSONResponse:
        """Leitfall 1: frei beginnende Schichten in Drucklage mit Schicht, Profil, Ursache, Sicherheit, Kandidaten."""
        def fn() -> Any:
            p = state.require_project()
            f = Fertigung(p)
            try:
                st = f.status()
            except CadError:
                st = {}
            pv = st.get("process_values") or {}
            def num(v: Any) -> float | None:
                try:
                    return float(v[0] if isinstance(v, list) else v)
                except (TypeError, ValueError, IndexError):
                    return None
            lz = state.slices.layer_z(p, f) if st.get("profile_state") == "aktuell" else None
            res = state.engine.call("islands", timeout=120, model_data=dump_model(p.require_model()), layer_z=lz,
                                    first_layer=num(pv.get("initial_layer_print_height")), layer_height=num(pv.get("layer_height")))
            res["profile"] = (st.get("settings") or {}).get("process")
            res["engine_layers"] = lz is not None
            warn = [] if lz is not None else ["Schichtnummer aus Profilwerten; nach „Schichten berechnen“ aus den Engine-Schichten"]
            if not pv:
                warn = ["Kein Druckprofil: Schichtnummer unbekannt"]
            return res, warn
        return handle(request, fn)

    @app.post("/api/split/plan")
    async def post_split_plan(request: Request) -> JSONResponse:
        """D-09/E-10: Teilung mit Passstiften planen; liefert nur Befehle (Übernahme über /api/commands bzw. Vorschlag)."""
        b = await _safe_body(request)
        if isinstance(b, JSONResponse):
            return b
        def fn() -> Any:
            p = state.require_project()
            try:
                st = Fertigung(p).status()
                limits = st.get("limits")
            except CadError:
                limits = None
            args = {k: b[k] for k in ("axis", "at", "new_id", "pin_d", "pin_depth", "clearance", "pins") if b.get(k) is not None}
            res = state.engine.call("split_plan", timeout=120, model_data=dump_model(p.require_model()), part=str(b.get("part", "")),
                                    limits=limits, **args)
            return res, ([] if limits else ["Bauraum ungeprüft: kein Maschinenprofil gewählt"])
        return handle(request, fn)

    # ------------------------------------------------------------ Stufe 3: Regeln, Ausrichtung, Druckplan
    def _presets() -> dict[str, Any]:
        from ..fab import bambu as _bb
        e = _bb.find_engine()
        return _bb.list_presets(e) if e is not None else {}

    @app.get("/api/datenbank")
    def get_datenbank(request: Request) -> JSONResponse:
        """Überblick der Druckdatenbank (Materialien, Drucker, Filamente), auch für Agenten lesbar."""
        from ..fab import datenbank as D
        return handle(request, lambda: {**D.zusammenfassung(_presets()), "quellen": {"material": D.QUELLE_MAT, "filament": D.QUELLE_FIL,
                                                                                    "drucker": D.QUELLE_DR}})

    @app.get("/api/datenbank/materialien")
    def get_materialien(request: Request) -> JSONResponse:
        from ..fab import datenbank as D
        return handle(request, lambda: {"items": [{"key": k, **v} for k, v in D.MATERIALIEN.items()]})

    @app.get("/api/datenbank/drucker")
    def get_drucker(request: Request, q: str = "", hersteller: str = "", gehaeuse: str = "") -> JSONResponse:
        from ..fab import datenbank as D
        return handle(request, lambda: {"items": D.suche(D.drucker_liste(_presets()), q[:200], hersteller=hersteller or None,
                                                         gehaeuse=gehaeuse or None)})

    @app.get("/api/datenbank/filamente")
    def get_filamente(request: Request, q: str = "", hersteller: str = "", material: str = "", drucker: str = "") -> JSONResponse:
        """Filamente aller Hersteller; mit drucker=<Engine-Maschine> zusätzlich Eignung und Profilweg je Eintrag."""
        from ..fab import datenbank as D

        def fn() -> Any:
            pre = _presets()
            items = D.suche(D.filament_liste(pre), q[:200], hersteller=hersteller or None, material=material or None)
            if drucker:
                printer = D.drucker_fuer_maschine(drucker)
                compat = {f["name"]: f.get("compatible_printers") or [] for f in (pre or {}).get("filament", [])}
                for it in items:
                    it["eignung"] = D.pruefe_kombination(printer, it.get("material"))
                    if it["herkunft"] == "engine":
                        it["profil"] = next((n for n in it["profile"] if drucker in compat.get(n, ())), None)
                        it["weg"] = "Engine-Profil" if it["profil"] else "nicht für diesen Drucker"
                    else:
                        it["weg"] = "ableiten" if D.basisprofil(pre, drucker, it["material"]) else "kein Basisprofil"
            for it in items:
                it.pop("drucker", None)
            return {"items": items}
        return handle(request, fn)

    @app.post("/api/datenbank/filament-uebernehmen")
    async def post_filament_uebernehmen(request: Request) -> JSONResponse:
        """Tabellenfilament für einen Drucker als eigenes Engine-Profil anlegen (bewusste Handlung, nur Mensch)."""
        b = await _safe_body(request)
        if isinstance(b, JSONResponse):
            return b

        def fn() -> Any:
            from ..fab import bambu as _bb
            from ..fab import datenbank as D
            e = _bb.require_engine()
            pre = _bb.list_presets(e)
            ent = next((f for f in D.FILAMENTE if f["id"] == b.get("id")), None)
            if ent is None:
                raise CadError("NOT_FOUND", f"Filament '{b.get('id')}' nicht in der Tabelle", ids=[str(b.get("id"))])
            machine = str(b.get("machine") or "")
            _bb.resolve_profile(e, "machine", machine)
            base = D.basisprofil(pre, machine, ent["material"])
            raw = D.ableiten(pre, ent, machine, _bb.resolve_profile(e, "filament", base).data if base else None)
            res = _bb.import_user_profile(e, "filament", raw, bool(b.get("allow_update")))
            return {**res, "basis": raw["inherits"], "werte": {k: raw[k] for k in raw if "temp" in k or k == "filament_density"},
                    "quelle": D.QUELLE_FIL}
        return handle(request, fn, ui_only=True)

    @app.get("/api/print/rules")
    def get_print_rules(request: Request) -> JSONResponse:
        """Konstruktionsregeln aus dem gewählten Druckauftrag (nur lesen, auch für Agenten)."""
        from .druckplan import rules_for
        return handle(request, lambda: rules_for(state.require_project()))

    @app.get("/api/print/orient")
    def get_print_orient(request: Request, part: str, proposal: str | None = None) -> JSONResponse:
        """Automatische Drucklage: Kandidaten aus den Flächen des Teils, bewertet nach Stütze, Festigkeit, Stand, Höhe."""
        def fn() -> Any:
            p = state.require_project()
            st = Fertigung(p).status()
            m, _ = model_for(proposal)
            return state.engine.call("orient", timeout=120, model_data=dump_model(m), part=part,
                                     threshold_deg=st.get("threshold_deg"), limits=st.get("limits"))
        return handle(request, fn)

    @app.get("/api/print/plan")
    def get_print_plan(request: Request) -> JSONResponse:
        return handle(request, lambda: state.plans.view(state.require_project()))

    @app.post("/api/print/plan")
    async def post_print_plan(request: Request) -> JSONResponse:
        """Druckplan berechnen (rechnet nur, ändert nichts): beste Lagen echt schneiden, Einstellungen empfehlen, 3MF."""
        b = await _safe_body(request)
        if isinstance(b, JSONResponse):
            return b

        def fn() -> Any:
            parts = b.get("parts")
            if parts is not None and not (isinstance(parts, list) and all(isinstance(x, str) for x in parts)):
                raise CadError("SCHEMA_INVALID", "parts: Liste von Teil-IDs erwartet")
            return state.plans.start(state.require_project(), parts, int(b.get("top_n") or 3))
        return handle(request, fn)

    @app.post("/api/print/plan/cancel")
    def cancel_print_plan(request: Request) -> JSONResponse:
        return handle(request, lambda: state.plans.cancel())

    @app.post("/api/print/plan/apply")
    def apply_print_plan(request: Request) -> JSONResponse:
        """Drucklagen und Einstellungen des Plans übernehmen: Einstellungen ändert nur der Mensch."""
        return handle(request, lambda: state.plans.apply(state.require_project()), ui_only=True)

    @app.post("/api/print/plan/export")
    def export_print_plan(request: Request) -> JSONResponse:
        """Geprüfte Druckdatei (3MF) ausgeben: nur der Mensch."""
        return handle(request, lambda: state.plans.export(state.require_project()), ui_only=True)

    @app.get("/api/orientations")
    def get_orientations(request: Request, part: str, load_axis: str | None = None) -> JSONResponse:
        """E-09: Drucklagen vergleichen (Prognose); Übernahme nur per set_pose durch den Menschen."""
        def fn() -> Any:
            if load_axis not in (None, "", "X", "Y", "Z"):
                raise CadError("SCHEMA_INVALID", "load_axis: X, Y oder Z")
            p = state.require_project()
            st = Fertigung(p).status()
            res = state.engine.call("orientations", timeout=120, model_data=dump_model(p.require_model()), part=part,
                                    threshold_deg=st.get("threshold_deg"), limits=st.get("limits"), load_axis=load_axis or None)
            return res, ([] if st.get("limits") else ["Bauraum ungeprüft: kein Maschinenprofil gewählt"])
        return handle(request, fn)

    @app.get("/api/slice")
    def get_slice(request: Request) -> JSONResponse:
        def fn() -> Any:
            p = state.require_project()
            return state.slices.view(p, Fertigung(p))
        return handle(request, fn)

    @app.post("/api/slice")
    async def post_slice(request: Request) -> JSONResponse:
        b = await _safe_body(request)
        if isinstance(b, JSONResponse):
            return b

        def fn() -> Any:
            p = state.require_project()
            parts = b.get("parts")
            if parts is not None and not (isinstance(parts, list) and all(isinstance(x, str) for x in parts)):
                raise CadError("SCHEMA_INVALID", "parts: Liste von Teil-IDs erwartet")
            cv = b.get("confirm_version")
            if cv is not None and getattr(request.state, "role", None) != "ui":
                raise CadError("FORBIDDEN_FOR_AGENT", "Abweichende Engineversion bestätigt nur der Benutzer")
            return state.slices.start(p, Fertigung(p), parts, cv)
        return handle(request, fn)

    @app.post("/api/slice/cancel")
    def cancel_slice(request: Request) -> JSONResponse:
        return handle(request, lambda: state.slices.cancel())

    @app.get("/api/slice/layer/{index}")
    def get_slice_layer(request: Request, index: int) -> JSONResponse:
        def fn() -> Any:
            p = state.require_project()
            return state.slices.layer(p, Fertigung(p), index)
        return handle(request, fn)

    @app.post("/api/shutdown")
    def shutdown(request: Request) -> JSONResponse:
        def fn() -> Any:
            if state.shutdown_cb:
                threading.Timer(0.2, state.shutdown_cb).start()
            return {"stopping": True}
        if getattr(request.state, "role", None) == "control":
            return handle(request, fn)
        return handle(request, fn, ui_only=True)

    async def _safe_body(request: Request, limit: int | None = None) -> Any:
        try:
            b = await body(request, limit)
        except CadError as e:
            errs = e.to_list()
            return JSONResponse(envelope(errors=errs), _http_status(errs))
        if not isinstance(b, dict):
            return JSONResponse(envelope(errors=[{"code": "SCHEMA_INVALID", "path": "", "message": "JSON-Objekt erwartet"}]), 400)
        return b

    from ..mw.api import register as _mw_register
    _mw_register(app, state, handle, _safe_body)

    return app


def _examples_dir() -> Path:
    env = os.environ.get("KOMBA_FACTORY_EXAMPLES_DIR")
    return Path(env) if env else Path.home() / "Documents" / "KOMBA Factory" / "Beispiele"


class _SelfBackend:
    """Geisto spricht wie ein externer Agent über Loopback mit dem eigenen Dienst (Agentenrolle, gleiche Prüfungen)."""

    def __init__(self, port: int, token: str):
        from ..cli.main import ServiceBackend
        self._b = ServiceBackend({"port": port, "token": token})

    def request(self, method: str, path: str, body: Any = None) -> dict[str, Any]:
        return self._b.request(method, path, body)


def _expand(p: Project, raw_cmds: list[Any]) -> tuple[list[Any], list[str]]:
    """Bausteine mit den Konstruktionsregeln des Druckauftrags auflösen (ohne Profil: nur ausdrückliche Werte)."""
    from ..core.bausteine import expand, has_macros
    if not has_macros(raw_cmds):
        return raw_cmds, []
    from .druckplan import rules_for
    try:
        rules = rules_for(p).get("values") or {}
    except CadError:
        rules = {}
    return expand(raw_cmds, p.require_model(), rules)


def _try(fn: Callable[[], Any]) -> Any:
    try:
        return fn()
    except CadError:
        return None


def _base_model(p: Project, prop: dict[str, Any]) -> Model:
    from ..core.jsonio import load_file
    from ..core.model import parse_model
    if prop["base_revision"] == p.revision:
        return p.require_model()
    f = p.history_dir / f"{prop['base_revision']}.json"
    if not f.exists():
        raise CadError("REVISION_CONFLICT", "Basisstand des Vorschlags ist nicht mehr verfügbar")
    return parse_model(load_file(f))


def _native_folder_dialog() -> str | None:
    """Native Ordnerauswahl im lokalen Prozess (tkinter in eigenem Prozess, damit der Server nicht blockiert)."""
    code = ("import tkinter as tk; from tkinter import filedialog; r=tk.Tk(); r.withdraw(); r.attributes('-topmost', True); "
            "print(filedialog.askdirectory(title='Projektordner wählen') or '')")
    try:
        out = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, timeout=600,
                             encoding="utf-8", env={**os.environ, "PYTHONIOENCODING": "utf-8"})
    except (OSError, subprocess.TimeoutExpired):
        raise CadError("SERVICE_UNAVAILABLE", "Native Ordnerauswahl nicht verfügbar", hint="Pfad von Hand eingeben") from None
    if out.returncode != 0:
        raise CadError("SERVICE_UNAVAILABLE", "Native Ordnerauswahl nicht verfügbar", hint="Pfad von Hand eingeben")
    path = out.stdout.strip()
    return path or None
