"""Abgetrennter CAD-Worker-Prozess.

Hängt oder stürzt der Kernel ab, wird der Prozess beendet und beim nächsten Auftrag neu gestartet.
Die Oberfläche bleibt bedienbar, der letzte gültige Stand bleibt auf der Platte erhalten.
Die Prozessgrenze ist keine Sandbox.
"""
from __future__ import annotations

import multiprocessing as mp
import threading
import time
import traceback
from typing import Any

from ..core.errors import CadError

DEFAULT_TIMEOUT = 30.0


def _worker_main(conn: Any) -> None:
    from ..geometry.ops import dispatch  # Kernel erst im Worker laden
    while True:
        try:
            msg = conn.recv()
        except (EOFError, OSError):
            return
        if msg is None:
            return
        job_id, kind, kwargs = msg
        try:
            res = {"ok": True, "result": dispatch(kind, kwargs)}
        except CadError as e:
            res = {"ok": False, "errors": e.to_list()}
        except Exception as e:  # noqa: BLE001
            res = {"ok": False, "errors": [{"code": "INTERNAL", "path": "", "message": f"{type(e).__name__}: {e}",
                                            "hint": traceback.format_exc(limit=3)}]}
        try:
            conn.send((job_id, res))
        except (EOFError, OSError, BrokenPipeError):
            return


class InProcessEngine:
    """Für kurzlebige CLI-Aufrufe ohne laufende App."""

    root: str | None = None  # Projektordner für Importdateien

    def call(self, kind: str, timeout: float | None = None, **kwargs: Any) -> dict[str, Any]:
        from ..geometry.ops import dispatch
        kwargs.setdefault("_root", self.root or "")
        return dispatch(kind, kwargs)

    def status(self) -> dict[str, Any]:
        return {"mode": "in-process"}

    def restart(self) -> None:
        pass

    def stop(self) -> None:
        pass


class WorkerEngine:
    def __init__(self, timeout: float = DEFAULT_TIMEOUT):
        self.timeout = timeout
        self._ctx = mp.get_context("spawn")
        self._proc: Any = None
        self._conn: Any = None
        self._lock = threading.Lock()
        self._job = 0
        self._gen: dict[str, int] = {}
        self._gen_lock = threading.Lock()
        self.restarts = 0
        self.last_error: str | None = None

    def _ensure(self) -> None:
        if self._proc is not None and self._proc.is_alive():
            return
        if self._proc is not None:
            self.restarts += 1
        parent, child = self._ctx.Pipe()
        self._proc = self._ctx.Process(target=_worker_main, args=(child,), daemon=True, name="cad-worker")
        self._proc.start()
        child.close()
        self._conn = parent

    def _kill(self) -> None:
        if self._proc is not None:
            try:
                self._proc.kill()
                self._proc.join(5)
            except Exception:  # noqa: BLE001
                pass
        try:
            if self._conn is not None:
                self._conn.close()
        except Exception:  # noqa: BLE001
            pass
        self._proc = None
        self._conn = None

    def restart(self) -> None:
        with self._lock:
            self._kill()
            self.restarts += 1
            self._ensure()

    def kill_for_test(self) -> None:
        """Simuliert einen Absturz (A10)."""
        if self._proc is not None:
            self._proc.kill()
            self._proc.join(5)

    def status(self) -> dict[str, Any]:
        return {"mode": "worker", "alive": bool(self._proc and self._proc.is_alive()),
                "pid": self._proc.pid if self._proc else None, "restarts": self.restarts, "last_error": self.last_error}

    def call(self, kind: str, timeout: float | None = None, supersede: str | None = None, **kwargs: Any) -> dict[str, Any]:
        """Fuehrt einen Auftrag aus. Mit 'supersede' wird ein wartender älterer Auftrag derselben Gruppe verworfen."""
        kwargs.setdefault("_root", getattr(self, "root", None) or "")
        gen = None
        if supersede:
            with self._gen_lock:
                gen = self._gen.get(supersede, 0) + 1
                self._gen[supersede] = gen
        with self._lock:
            if supersede and self._gen.get(supersede) != gen:
                raise CadError("SUPERSEDED", "Neuerer Auftrag liegt vor; Ergebnis verworfen")
            self._ensure()
            self._job += 1
            job_id = self._job
            try:
                self._conn.send((job_id, kind, kwargs))
            except (OSError, BrokenPipeError, EOFError):
                self._kill()
                self._ensure()
                self._conn.send((job_id, kind, kwargs))
            t = timeout or self.timeout
            deadline = time.monotonic() + t
            while True:
                left = deadline - time.monotonic()
                if left <= 0:
                    self.last_error = f"Zeitlimit {t:g}s bei Auftrag '{kind}'"
                    self._kill()
                    raise CadError("WORKER_TIMEOUT", f"CAD-Worker hat nach {t:g} s nicht geantwortet und wurde neu gestartet",
                                   hint="Letzter gültiger Stand bleibt erhalten. Änderung vereinfachen und erneut versuchen.")
                try:
                    if self._conn.poll(min(left, 0.25)):
                        rid, res = self._conn.recv()
                        if rid != job_id:
                            continue  # Antwort eines alten Auftrags verwerfen
                        break
                except (EOFError, OSError):
                    self.last_error = f"Worker beendet bei Auftrag '{kind}'"
                    self._kill()
                    raise CadError("WORKER_CRASHED", "CAD-Worker wurde unerwartet beendet und wird neu gestartet",
                                   hint="Aktion erneut ausführen. Letzter gültiger Stand bleibt erhalten.") from None
                if self._proc is None or not self._proc.is_alive():
                    self.last_error = f"Worker beendet bei Auftrag '{kind}'"
                    self._kill()
                    raise CadError("WORKER_CRASHED", "CAD-Worker wurde unerwartet beendet und wird neu gestartet",
                                   hint="Aktion erneut ausführen. Letzter gültiger Stand bleibt erhalten.")
        if not res["ok"]:
            raise CadError.from_dicts(res["errors"])
        return res["result"]

    def stop(self) -> None:
        with self._lock:
            if self._conn is not None:
                try:
                    self._conn.send(None)
                except Exception:  # noqa: BLE001
                    pass
            if self._proc is not None:
                self._proc.join(3)
            self._kill()
