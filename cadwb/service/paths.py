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
from ..core.outputs import SHORTER_HINT, TMP_EXTRA, canonical, check_within, is_within, os_error_to_cad, unique_dir

__all__ = ["canonical", "check_within", "is_within"]  # Pfadhilfen liegen in core.outputs (auch fuer den Worker)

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


def path_key(path: Path) -> str:
    return hashlib.sha256(os.path.normcase(str(canonical(path))).encode("utf-8")).hexdigest()[:24]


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


WIN_MAX_PATH = 259  # MAX_PATH ohne abschliessende Null


def check_output_path_length(out_dir: Path, file_names: list[str]) -> None:
    """Vor dem Schreiben pruefen, ob jede Ausgabedatei unter MAX_PATH bleibt.

    `out_dir` ist der endgueltige Ausgabeordner (ein Suffix '-N' ist schon enthalten), `file_names` sind die
    tatsaechlichen Dateinamen. Eingerechnet wird auch der laengere temporaere Name beim Schreiben.
    Python koennte laengere Pfade bei aktivierten LongPaths schreiben, der CAD-Kern (STEP) aber nicht
    zuverlaessig. Statt eines unverstaendlichen Kernel-Fehlers eine klare Meldung.
    CADWB_CHECK_PATH_LENGTH=1 aktiviert die Pruefung auf anderen Systemen (Tests).
    """
    if sys.platform != "win32" and os.environ.get("CADWB_CHECK_PATH_LENGTH") != "1":
        return
    parent = Path(out_dir).parent
    base = len(str(canonical(parent) if os.path.lexists(parent) else Path(os.path.abspath(parent)))) + 1 + len(Path(out_dir).name)
    longest = max((len(n) + TMP_EXTRA for n in file_names), default=0)
    total = base + 1 + longest
    if total > WIN_MAX_PATH:
        raise CadError("INVALID_PATH", f"Ausgabepfad waere {total} Zeichen lang (Windows-Grenze {WIN_MAX_PATH})",
                       path=str(Path(out_dir).name), hint=SHORTER_HINT)


def prepare_output_dir(root: Path, base: Path, file_names: list[str]) -> Path:
    """Freien Ausgabeordner unter `root` festlegen, pruefen und anlegen.

    Reihenfolge: vorhandene Zwischenordner gegen Junctions/Symlinks nach aussen pruefen -> freien Zielnamen
    bestimmen -> Pfadlaenge mit den tatsaechlichen Dateinamen pruefen -> fehlende Ordner einzeln anlegen und
    jeweils erneut pruefen. Ausserhalb des Projekts wird nichts angelegt, Vorhandenes nie wiederverwendet.
    """
    root = Path(root)
    base = Path(base)
    rel = base.parent.relative_to(root)
    for i in range(len(rel.parts) + 1):
        cur = root.joinpath(*rel.parts[:i])
        if os.path.lexists(cur):
            check_within(root, cur)
            if not cur.is_dir():
                raise CadError("INVALID_PATH", f"'{cur.name}' ist kein Ordner", path=cur.name)
    target = unique_dir(base)
    check_output_path_length(target, file_names)
    try:
        for i in range(1, len(rel.parts) + 1):
            cur = root.joinpath(*rel.parts[:i])
            if not os.path.lexists(cur):
                cur.mkdir()
            check_within(root, cur)
        target.mkdir()
    except OSError as e:
        raise os_error_to_cad(e, target, "Ausgabeordner anlegen", is_dir=True) from None
    check_within(root, target)
    return target


class FileLock:
    """Exklusive OS-Dateisperre je kanonischem Projektpfad (im benutzerprivaten Verzeichnis)."""

    def __init__(self, project: Path):
        self.project = canonical(project)
        d = state_dir() / "locks"
        d.mkdir(exist_ok=True)
        self.path = d / f"{path_key(self.project)}.lock"
        self._fd: int | None = None

    def acquire(self) -> None:
        fd = os.open(str(self.path), os.O_RDWR | os.O_CREAT | getattr(os, "O_BINARY", 0), 0o600)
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


# ---------------------------------------------------------------- Speicherort und zuletzt geoeffnete Projekte

CLOUD_MARKERS = ("onedrive", "dropbox", "google drive", "googledrive", "icloud drive", "iclouddrive", "nextcloud", "owncloud")


def location_warnings(root: Path) -> list[str]:
    """Hinweise zum Speicherort, keine Sperre. Cloud-Sync und Netzlaufwerke halten Dateien kurz offen
    oder liefern verzoegerte Aenderungen; sehr lange Pfade scheitern unter Windows beim Export."""
    out: list[str] = []
    r = canonical(root)
    low = os.path.normcase(str(r))
    sync_roots = [os.environ.get(k) for k in ("OneDrive", "OneDriveConsumer", "OneDriveCommercial")]
    in_sync = any(s and is_within(Path(s), r) for s in sync_roots)
    in_sync = in_sync or any(part.lower().startswith(CLOUD_MARKERS) for part in r.parts)
    if in_sync:
        out.append("Projekt liegt in einem synchronisierten Cloud-Ordner. Der Sync kann Dateien kurz sperren oder "
                   "aeltere Staende zurueckspielen. Fuer die Arbeit besser einen lokalen Ordner verwenden.")
    if sys.platform == "win32":
        if low.startswith("\\\\"):
            out.append("Projekt liegt auf einem Netzwerkpfad. Dateisperre und atomares Speichern sind dort nicht garantiert.")
        else:
            try:
                import ctypes
                if ctypes.windll.kernel32.GetDriveTypeW(str(r)[:3]) == 4:  # DRIVE_REMOTE
                    out.append("Projekt liegt auf einem Netzlaufwerk. Dateisperre und atomares Speichern sind dort nicht garantiert.")
            except (AttributeError, OSError):
                pass
    if (sys.platform == "win32" or os.environ.get("CADWB_CHECK_PATH_LENGTH") == "1") and len(str(r)) > 180:
        out.append(f"Projektpfad ist {len(str(r))} Zeichen lang. Exporte koennen die Windows-Grenze von 260 Zeichen "
                   "ueberschreiten; ein kuerzerer Ort ist sicherer.")
    return out


RECENT_MAX = 8


def recent_file() -> Path:
    return state_dir() / "recent.json"


def _read_recent() -> list[dict[str, Any]]:
    try:
        data = json.loads(recent_file().read_text(encoding="utf-8"))
        return [e for e in data if isinstance(e, dict) and isinstance(e.get("path"), str)][:50]
    except (OSError, ValueError, TypeError):
        return []


def add_recent(root: Path) -> None:
    """Benutzerprivat (nicht im Projekt) merken, welche Projekte zuletzt geoeffnet wurden."""
    import time
    r = str(canonical(root))
    key = os.path.normcase(r)
    entries = [e for e in _read_recent() if os.path.normcase(e["path"]) != key]
    entries.insert(0, {"path": r, "name": Path(r).name, "opened": time.strftime("%Y-%m-%d %H:%M")})
    try:
        _write_private(recent_file(), json.dumps(entries[:RECENT_MAX], ensure_ascii=False, indent=1))
    except OSError:
        pass  # Komfortfunktion, darf das Oeffnen nie verhindern


def list_recent() -> list[dict[str, Any]]:
    """Nur Eintraege, deren Ordner noch ein Projekt enthaelt."""
    return [e for e in _read_recent()[:RECENT_MAX] if (Path(e["path"]) / "model.json").is_file()]


# ---------------------------------------------------------------- Laufzeitdatei

def runtime_file() -> Path:
    return state_dir() / "instances.json"


def _write_private(path: Path, text: str) -> None:
    tmp = path.with_suffix(".tmp")
    fd = os.open(str(tmp), os.O_WRONLY | os.O_CREAT | os.O_TRUNC | getattr(os, "O_BINARY", 0), 0o600)
    with os.fdopen(fd, "w", encoding="utf-8") as f:
        f.write(text)
    from ..core.jsonio import replace_with_retry
    replace_with_retry(tmp, path)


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
