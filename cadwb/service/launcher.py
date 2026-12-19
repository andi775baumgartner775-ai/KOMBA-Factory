"""Startet Dienst und Worker, registriert die Instanz in der benutzerprivaten Laufzeitdatei und oeffnet den Browser.

Beenden ueber die App schliesst Worker und Server und gibt die Projektsperre frei.
"""
from __future__ import annotations

import argparse
import os
import socket
import sys
import threading
import webbrowser
from pathlib import Path


def free_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def _reachable(port: int) -> bool:
    try:
        with socket.create_connection(("127.0.0.1", int(port)), timeout=1):
            return True
    except (OSError, ValueError):
        return False


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="cad-workbench", description="Lokale CAD-Workbench starten")
    ap.add_argument("project", nargs="?", help="Projektordner (optional)")
    ap.add_argument("--no-browser", action="store_true", help="Browser nicht oeffnen")
    ap.add_argument("--port", type=int, default=0, help="Fester Port (Standard: zufaellig)")
    ap.add_argument("--print-url", action="store_true", help="Startlink auf stdout ausgeben")
    args = ap.parse_args(argv)
    from ..cli.main import _utf8_streams
    _utf8_streams()

    import uvicorn

    from ..core.errors import CadError
    from .app import State, create_app
    from .paths import unregister_instance
    from .worker import WorkerEngine

    engine = WorkerEngine()
    port = args.port or free_port()
    state = State(engine, port)
    state.remember_recent = True
    if args.project:
        try:
            state.open_project(Path(args.project))
        except CadError as e:
            if e.code == "LOCK_BUSY":
                # Projekt laeuft bereits: vorhandene Instanz im Browser zeigen statt zweite Schreibinstanz
                from .paths import find_instance
                inst = find_instance(Path(args.project))
                if inst and _reachable(inst.get("port", 0)):
                    engine.stop()
                    print(f"Projekt ist bereits geoeffnet: http://127.0.0.1:{inst['port']}", flush=True)
                    if not args.no_browser:
                        webbrowser.open(inst["url"])
                    return 0
            engine.stop()
            print(f"Projekt konnte nicht geoeffnet werden: {e.issues[0].message}", file=sys.stderr)
            if e.issues[0].hint:
                print(e.issues[0].hint, file=sys.stderr)
            return 3 if e.code == "LOCK_BUSY" else 2
    app = create_app(state)
    url = f"http://127.0.0.1:{port}/launch?k={state.launch_key}"
    state.instance_info = {"pid": os.getpid(), "port": port, "token": state.cli_token, "url": url,
                           "project_key": None}
    state._register()

    config = uvicorn.Config(app, host="127.0.0.1", port=port, log_level="warning", access_log=False, lifespan="off")
    server = uvicorn.Server(config)

    def stop() -> None:
        server.should_exit = True

    state.shutdown_cb = stop
    engine.call("ping", timeout=60)  # Worker vorwaermen

    def announce() -> None:
        import time
        while not server.started and not server.should_exit:
            time.sleep(0.05)
        if server.should_exit:
            return
        if args.print_url:
            print(url, flush=True)
        else:
            print(f"CAD Workbench laeuft auf http://127.0.0.1:{port}  (Beenden in der App oder mit Strg+C)", flush=True)
        if not args.no_browser:
            webbrowser.open(url)

    threading.Thread(target=announce, daemon=True).start()
    try:
        server.run()
    finally:
        engine.stop()
        if state.project is not None:
            state.project.close()
        unregister_instance(os.getpid())
    return 0


if __name__ == "__main__":
    sys.exit(main())
