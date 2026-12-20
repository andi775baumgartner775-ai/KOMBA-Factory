"""Strenges JSON: doppelte Schlüssel, NaN/Infinity, zu tiefe oder zu große Dokumente werden abgelehnt.

Normalisierung: Zahlen werden einheitlich dargestellt (ganzzahlige Floats als int),
damit Revisionen unabhängig davon sind, ob jemand 80 oder 80.0 schreibt.
"""
from __future__ import annotations

import hashlib
import json
import math
import os
import tempfile
import time
from pathlib import Path
from typing import Any

from .errors import CadError

MAX_JSON_BYTES = 2 * 1024 * 1024
MAX_DEPTH = 64


def _pairs_hook(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    out: dict[str, Any] = {}
    for k, v in pairs:
        if k in out:
            raise CadError("DUPLICATE_KEY", f"Doppelter JSON-Schlüssel '{k}'", path=k)
        out[k] = v
    return out


def _reject_constant(name: str) -> Any:
    raise CadError("NOT_FINITE", f"Nicht endliche Zahl '{name}' ist nicht erlaubt")


def _check_depth(obj: Any, depth: int = 0) -> None:
    if depth > MAX_DEPTH:
        raise CadError("INPUT_TOO_LARGE", f"JSON ist tiefer als {MAX_DEPTH} Ebenen verschachtelt")
    if isinstance(obj, dict):
        for v in obj.values():
            _check_depth(v, depth + 1)
    elif isinstance(obj, list):
        for v in obj:
            _check_depth(v, depth + 1)


def loads_strict(text: str | bytes, max_bytes: int = MAX_JSON_BYTES) -> Any:
    if isinstance(text, bytes):
        if len(text) > max_bytes:
            raise CadError("INPUT_TOO_LARGE", f"JSON größer als {max_bytes} Bytes")
        try:
            text = text.decode("utf-8-sig")
        except UnicodeDecodeError as e:
            raise CadError("JSON_INVALID", f"Datei ist kein UTF-8: {e}") from None
    elif len(text.encode("utf-8")) > max_bytes:
        raise CadError("INPUT_TOO_LARGE", f"JSON größer als {max_bytes} Bytes")
    try:
        obj = json.loads(text, object_pairs_hook=_pairs_hook, parse_constant=_reject_constant)
    except CadError:
        raise
    except json.JSONDecodeError as e:
        raise CadError("JSON_INVALID", f"Ungültiges JSON in Zeile {e.lineno}, Spalte {e.colno}: {e.msg}") from None
    except RecursionError:
        raise CadError("INPUT_TOO_LARGE", "JSON zu tief verschachtelt") from None
    _check_depth(obj)
    return obj


def load_file(path: Path) -> Any:
    data = Path(path).read_bytes()
    return loads_strict(data)


def normalize(obj: Any) -> Any:
    """Zahlen vereinheitlichen, Tupel zu Listen. Reihenfolge von Listen bleibt erhalten."""
    if isinstance(obj, bool) or obj is None or isinstance(obj, str):
        return obj
    if isinstance(obj, int):
        return obj
    if isinstance(obj, float):
        if not math.isfinite(obj):
            raise CadError("NOT_FINITE", "Nicht endliche Zahl im Modell")
        if obj == 0:
            return 0
        if obj.is_integer() and abs(obj) < 1e15:
            return int(obj)
        # 12 signifikante Stellen genügen für mm-Konstruktionen und vermeiden Rundungsrauschen
        r = float(f"{obj:.12g}")
        return int(r) if r.is_integer() and abs(r) < 1e15 else r
    if isinstance(obj, dict):
        return {str(k): normalize(v) for k, v in obj.items()}
    if isinstance(obj, (list, tuple)):
        return [normalize(v) for v in obj]
    raise TypeError(f"Nicht serialisierbar: {type(obj)}")


def canonical_dumps(obj: Any) -> str:
    return json.dumps(normalize(obj), sort_keys=True, separators=(",", ":"), ensure_ascii=False, allow_nan=False)


def content_hash(obj: Any) -> str:
    return hashlib.sha256(canonical_dumps(obj).encode("utf-8")).hexdigest()


def pretty_dumps(obj: Any) -> str:
    return json.dumps(normalize(obj), indent=2, ensure_ascii=False, allow_nan=False) + "\n"


# Testhaken: erlaubt das gezielte Simulieren eines Schreibfehlers (A10)
_FAIL_NEXT_WRITE: list[str] = []


def simulate_write_failure(path_suffix: str) -> None:
    _FAIL_NEXT_WRITE.append(path_suffix)


def replace_with_retry(src: str | Path, dst: str | Path, attempts: int = 12) -> None:
    """os.replace mit kurzer Wiederholung bei PermissionError.

    Unter Windows schlägt das Ersetzen fehl, solange ein anderer Prozess (Virenscanner, Cloud-Sync,
    Editor, Indexdienst) die Zieldatei ohne Löschfreigabe geöffnet hat. Gesamtwartezeit ca. 2 s.
    """
    delay = 0.02
    for i in range(attempts):
        try:
            os.replace(src, dst)
            return
        except PermissionError:
            if i == attempts - 1:
                raise
            time.sleep(delay)
            delay = min(delay * 1.6, 0.4)


def atomic_write_text(path: Path, text: str) -> None:
    """Im gleichen Verzeichnis schreiben, flushen, fsync und atomar ersetzen."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(prefix=f".{path.name}.", suffix=".tmp", dir=str(path.parent))
    try:
        with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as f:
            f.write(text)
            f.flush()
            os.fsync(f.fileno())
        for i, suffix in enumerate(list(_FAIL_NEXT_WRITE)):
            if str(path).endswith(suffix):
                _FAIL_NEXT_WRITE.pop(i)
                raise OSError("Simulierter Schreibfehler")
        replace_with_retry(tmp, path)
    except OSError as e:
        try:
            os.unlink(tmp)
        except OSError:
            pass
        raise CadError("WRITE_FAILED", f"Schreiben von {path.name} fehlgeschlagen: {e}. Letzter gültiger Stand bleibt erhalten.") from None


def atomic_write_bytes(path: Path, data: bytes) -> None:
    """Binärdatei atomar schreiben (gleiches Verfahren wie Text)."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(prefix=f".{path.name}.", suffix=".tmp", dir=str(path.parent))
    try:
        with os.fdopen(fd, "wb") as f:
            f.write(data)
            f.flush()
            os.fsync(f.fileno())
        replace_with_retry(tmp, path)
    except OSError as e:
        try:
            os.unlink(tmp)
        except OSError:
            pass
        raise CadError("WRITE_FAILED", f"Schreiben von {path.name} fehlgeschlagen: {e}") from None


def atomic_write_json(path: Path, obj: Any) -> None:
    atomic_write_text(path, pretty_dumps(obj))
