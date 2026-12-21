"""Ausgabedateien sicher anlegen (Export, Spieltest).

Gemeinsam genutzt vom Dienst (Ziel festlegen, vorab prüfen) und vom CAD-Worker (Dateien schreiben).
Ohne CAD-Kern-Abhängigkeiten, damit der Dienst es importieren kann.

Regeln:
- Ausgaben entstehen nur innerhalb des Projektordners. Junctions und Symlinks werden aufgelöst und
  geprüft, bevor etwas angelegt wird.
- Vorhandene Dateien und Ordner werden nie überschrieben, auch Manifeste nicht.
- Jede Datei wird zuerst unter einem temporären Namen im Zielordner geschrieben, dort geprüft und erst
  dann unter ihrem endgültigen Namen freigegeben. Temporäre Dateien werden auch im Fehlerfall entfernt.
- Pfadbedingte Betriebssystemfehler werden zu INVALID_PATH mit Hinweis, andere zu WRITE_FAILED.
"""
from __future__ import annotations

import errno
import os
import re
import secrets
import sys
import time
from contextlib import contextmanager
from pathlib import Path
from typing import Any, Iterator

from .errors import CadError

WIN_MAX_PATH = 259  # MAX_PATH ohne abschließende Null
SAFE_RE = re.compile(r"[^a-z0-9_-]")
TMP_EXTRA = len(".") + len(".") + 8 + len(".tmp")  # ".<name>.<8 hex>.tmp<endung>" gegenüber "<name><endung>"
TESTFIT_FILES = ["testfit_plug.stl", "testfit_ring_015.stl", "testfit_ring_020.stl", "testfit_ring_025.stl",
                 "testfit_ring_030.stl"]
SHORTER_HINT = "Projektordner an einen kürzeren Ort verschieben, z. B. C:\\CAD\\<Projekt>"


# ---------------------------------------------------------------- Pfade

def canonical(path: str | Path) -> Path:
    """Kanonischer Pfad: absolut, Symlinks/Junctions aufgelöst."""
    return Path(os.path.realpath(os.path.abspath(str(path))))


def is_within(root: Path, p: Path) -> bool:
    r = os.path.normcase(str(canonical(root)))
    q = os.path.normcase(str(canonical(p)))
    return q == r or q.startswith(r.rstrip(os.sep) + os.sep)


def check_within(root: Path, p: Path) -> Path:
    if not is_within(root, p):
        raise CadError("INVALID_PATH", "Zugriff außerhalb des geöffneten Projektordners abgewiesen", path=str(Path(p).name),
                       hint="Der Pfad führt aus dem Projektordner heraus, z. B. über eine Junction oder einen Symlink.")
    return canonical(p)


def path_length_check_active() -> bool:
    return sys.platform == "win32" or os.environ.get("CADWB_CHECK_PATH_LENGTH") == "1"


_PATH_WINERRORS = {3, 123, 161, 206}  # Pfad nicht gefunden, ungültiger Name, ungültiger Pfad, zu lang


def os_error_to_cad(e: OSError, target: Path, what: str, is_dir: bool = False) -> CadError:
    """Pfadbedingte Fehler -> INVALID_PATH mit Hinweis; alle anderen -> WRITE_FAILED (unterscheidbar)."""
    winerr = getattr(e, "winerror", None)
    name = Path(target).name
    # Windows legt Ordner nur bis MAX_PATH - 12 an (Platz für einen 8.3-Dateinamen)
    too_long = path_length_check_active() and len(str(target)) > WIN_MAX_PATH - (12 if is_dir else 0)
    if e.errno == errno.ENAMETOOLONG or winerr in (206,) or (too_long and (winerr in _PATH_WINERRORS
                                                                           or isinstance(e, FileNotFoundError))):
        return CadError("INVALID_PATH", f"{what}: Pfad ist zu lang ({len(str(target))} Zeichen)", path=name,
                        hint=SHORTER_HINT)
    if winerr in (123, 161) or e.errno == errno.EINVAL:
        return CadError("INVALID_PATH", f"{what}: ungültiger Pfad ({e.strerror or e})", path=name,
                        hint="Ordner- und Dateinamen prüfen")
    if isinstance(e, FileExistsError):
        return CadError("TARGET_EXISTS", f"{what}: '{name}' existiert bereits und wird nicht überschrieben", path=name)
    if isinstance(e, FileNotFoundError) or winerr == 3:
        return CadError("INVALID_PATH", f"{what}: Zielordner nicht gefunden", path=name,
                        hint="Projektordner verschoben oder gelöscht? Projekt neu öffnen.")
    return CadError("WRITE_FAILED", f"{what}: {type(e).__name__}: {e.strerror or e}", path=name,
                    hint="Schreibrechte, freien Speicher und Sperren durch andere Programme prüfen")


# ---------------------------------------------------------------- Namen

def safe_name(s: str) -> str:
    n = SAFE_RE.sub("_", s.lower())[:60]
    return n or "teil"


# Namen, die ein Teil nie bekommen darf: Sammeldateien des Exports und unter Windows reservierte Gerätenamen
RESERVED_STEMS = frozenset({"assembly", "teile", "manifest", "stueckliste", "con", "prn", "aux", "nul",
                            *(f"com{i}" for i in range(10)), *(f"lpt{i}" for i in range(10))})


def part_file_stems(part_ids: list[str]) -> dict[str, str]:
    """Eindeutige Dateinamen je Teil-ID (gleiche Regel wie beim Schreiben)."""
    used: set[str] = set()
    out: dict[str, str] = {}
    for pid in part_ids:
        name = safe_name(pid)
        while name in used or name in RESERVED_STEMS:
            name += "_"
        used.add(name)
        out[pid] = name
    return out


def export_file_names(print_part_ids: list[str], formats: list[str] | tuple[str, ...], step_per_part: bool) -> list[str]:
    stems = part_file_stems(print_part_ids)
    names = ["manifest.json"]
    for stem in stems.values():
        if "stl" in formats:
            names.append(f"{stem}.stl")
        if "step" in formats and step_per_part:
            names.append(f"{stem}.step")
    if "step" in formats and print_part_ids:
        names.append("assembly.step")
    if "3mf" in formats and print_part_ids:
        names.append("teile.3mf")
    if "bom" in formats:
        names.append("stueckliste.csv")
    return names


# ---------------------------------------------------------------- Ordner und Dateien

def unique_dir(base: Path) -> Path:
    """Vorhandene Ausgaben werden nie ersetzt: nächsten freien Ordnernamen wählen (auch tote Links zählen)."""
    if not os.path.lexists(base):
        return base
    i = 2
    while os.path.lexists(base.parent / f"{base.name}-{i}"):
        i += 1
    return base.parent / f"{base.name}-{i}"


def _publish_no_overwrite(tmp: Path, final: Path, attempts: int = 12) -> None:
    """Temporäre Datei unter dem endgültigen Namen freigeben, ohne Vorhandenes zu ersetzen."""
    delay = 0.02
    for i in range(attempts):
        try:
            if os.name == "nt":
                os.rename(tmp, final)  # Windows: scheitert mit FileExistsError, wenn das Ziel existiert
            else:
                os.link(tmp, final)  # POSIX: link ersetzt nie
                os.unlink(tmp)
            return
        except PermissionError:
            if i == attempts - 1:
                raise
            time.sleep(delay)
            delay = min(delay * 1.6, 0.4)


@contextmanager
def staged_file(final: Path, root: Path | None = None, what: str = "Ausgabe") -> Iterator[Path]:
    """Liefert einen temporären Pfad im Zielordner. Nach erfolgreichem Block (Schreiben + Prüfen) wird er
    unter `final` freigegeben. Bei jedem Fehler wird die temporäre Datei entfernt."""
    final = Path(final)
    if root is not None:
        check_within(root, final.parent)
    if os.path.lexists(final):
        raise CadError("TARGET_EXISTS", f"{what}: '{final.name}' existiert bereits und wird nicht überschrieben",
                       path=final.name)
    tmp = final.with_name(f".{final.stem}.{secrets.token_hex(4)}.tmp{final.suffix}")
    try:
        yield tmp
        if not tmp.exists():
            raise CadError("WRITE_FAILED", f"{what}: '{final.name}' wurde nicht geschrieben", path=final.name)
        if root is not None:
            check_within(root, final.parent)
        try:
            _publish_no_overwrite(tmp, final)
        except OSError as e:
            raise os_error_to_cad(e, final, what) from None
    except OSError as e:
        raise os_error_to_cad(e, final, what) from None
    finally:
        try:
            if os.path.lexists(tmp):
                os.unlink(tmp)
        except OSError:
            pass


def write_new_bytes(final: Path, data: bytes, root: Path | None = None, what: str = "Ausgabe",
                    verify: Any = None) -> None:
    """Bytes als neue Datei schreiben (Python-Dateizugriff, Unicode-Pfade unter Windows sicher)."""
    with staged_file(final, root, what) as tmp:
        with open(tmp, "xb") as f:
            f.write(data)
            f.flush()
            os.fsync(f.fileno())
        if verify is not None:
            verify(tmp)
