"""Benutzerprivate Laufzeitdaten, Betriebssystem-Dateisperre und Pfadpruefung."""
from __future__ import annotations

import hashlib
import json
import os
import re
import sys
from pathlib import Path
from typing import Any

from ..core.errors import CadError

APP = "cad-workbench"
WIN_RESERVED = {"CON", "PRN", "AUX", "NUL", *(f"COM{i}" for i in range(1, 10)), *(f"LPT{i}" for i in range(1, 10))}
BAD_CHARS = re.compile(r'[<>:"/\\|?*\x00-\x1f]')


def state_dir() -> Path:
    """Benutzerprivates Verzeichnis ausserhalb jedes Projekts (Laufzeitdatei, Sperren, Schluessel)."""
    env = os.environ.get("CADWB_STATE_DIR")
    if env:
        d = Path(env)
    else:
        from platformdirs import user_state_dir
        d = Path(user_state_dir(APP, appauthor=False))
    d.mkdir(parents=True, exist_ok=True)
    if os.name != "nt":
        try:
            os.chmod(d, 0o700)
        except OSError:
            pass
    return d


def canonical(path: str | Path) -> Path:
    """Kanonischer Pfad: absolut, Symlinks/Junctions aufgeloest."""
    return Path(os.path.realpath(os.path.abspath(str(path))))


def path_key(path: Path) -> str:
    return hashlib.sha256(os.path.normcase(str(canonical(path))).encode("utf-8")).hexdigest()[:24]


def is_within(root: Path, p: Path) -> bool:
    r = os.path.normcase(str(canonical(root)))
    q = os.path.normcase(str(canonical(p)))
    return q == r or q.startswith(r.rstrip(os.sep) + os.sep)


def check_within(root: Path, p: Path) -> Path:
    if not is_within(root, p):
        raise CadError("INVALID_PATH", "Zugriff ausserhalb des geoeffneten Projektordners abgewiesen", path=str(p.name))
    return canonical(p)


def valid_filename(name: str) -> bool:
    if not name or len(name) > 120 or name in (".", ".."):
        return False
    if BAD_CHARS.search(name):
        return False
    if name[-1] in " .":
        return False
    stem = name.split(".")[0].upper()
    return stem not in WIN_RESERVED


def check_filename(name: str) -> str:
    if not valid_filename(name):
        raise CadError("INVALID_PATH", f"Ungueltiger Datei- oder Ordnername: '{name}'",
                       hint='Keine Zeichen < > : " / \\ | ? *, keine reservierten Namen (CON, NUL, ...), kein Punkt/Leerzeichen am Ende')
    return name


class FileLock:
    """Exklusive OS-Dateisperre je kanonischem Projektpfad (im benutzerprivaten Verzeichnis)."""

    def __init__(self, project: Path):
        self.project = canonical(project)
        d = state_dir() / "locks"
        d.mkdir(exist_ok=True)
        self.path = d / f"{path_key(self.project)}.lock"
        self._fd: int | None = None

    def acquire(self) -> None:
        fd = os.open(str(self.path), os.O_RDWR | os.O_CREAT, 0o600)
        try:
            if sys.platform == "win32":
                import msvcrt
                os.lseek(fd, 0, os.SEEK_SET)
                msvcrt.locking(fd, msvcrt.LK_NBLCK, 1)
            else:
                import fcntl
                fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError:
            os.close(fd)
            holder = ""
            try:
                holder = self.path.read_text(encoding="utf-8").strip()
            except OSError:
                pass
            raise CadError("LOCK_BUSY", "Projekt ist von einer anderen Instanz zum Schreiben geoeffnet",
                           hint=f"Andere Instanz schliessen oder ueber die laufende App arbeiten. {holder}".strip()) from None
        try:
            os.ftruncate(fd, 0)
            os.write(fd, f"pid={os.getpid()}".encode())
        except OSError:
            pass
        self._fd = fd

    def release(self) -> None:
        if self._fd is None:
            return
        try:
            if sys.platform == "win32":
                import msvcrt
                os.lseek(self._fd, 0, os.SEEK_SET)
                try:
                    msvcrt.locking(self._fd, msvcrt.LK_UNLCK, 1)
                except OSError:
                    pass
            else:
                import fcntl
                fcntl.flock(self._fd, fcntl.LOCK_UN)
        finally:
            os.close(self._fd)
            self._fd = None

    def __enter__(self) -> "FileLock":
        self.acquire()
        return self

    def __exit__(self, *a: Any) -> None:
        self.release()


# ---------------------------------------------------------------- Laufzeitdatei

def runtime_file() -> Path:
    return state_dir() / "instances.json"


def _write_private(path: Path, text: str) -> None:
    tmp = path.with_suffix(".tmp")
    fd = os.open(str(tmp), os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w", encoding="utf-8") as f:
        f.write(text)
    os.replace(tmp, path)


def read_instances() -> dict[str, Any]:
    try:
        return json.loads(runtime_file().read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def register_instance(info: dict[str, Any]) -> None:
    data = {k: v for k, v in read_instances().items() if v.get("pid") != info["pid"]}
    data[str(info["pid"])] = info
    _write_private(runtime_file(), json.dumps(data, indent=1))


def unregister_instance(pid: int) -> None:
    data = {k: v for k, v in read_instances().items() if v.get("pid") != pid}
    _write_private(runtime_file(), json.dumps(data, indent=1))


def find_instance(project: Path) -> dict[str, Any] | None:
    key = path_key(project)
    for v in read_instances().values():
        if v.get("project_key") == key:
            return v
    return None
