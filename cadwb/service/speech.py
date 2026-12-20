"""B-07: optionale lokale Spracheingabe.

Die Oberfläche nimmt sichtbar auf (Mikrofon nur nach Klick, Aufnahmeanzeige, Stopp) und sendet eine WAV-Datei.
Erkannt wird mit Windows Desktop Speech (System.Speech/SAPI) – vollständig offline, kein Dienst im Internet.
Aufruf über ein fest mitgeliefertes Skript mit fester Argumentliste (keine Shell-Zeichenkette, keine Benutzerbefehle).
Das Ergebnis ist ein Textvorschlag: der Mensch korrigiert ihn, bevor er übernommen wird.
"""
from __future__ import annotations

import json
import os
import subprocess
import tempfile
import time
from pathlib import Path
from typing import Any

from ..core.errors import CadError

SCRIPT = Path(__file__).with_name("speech.ps1")
MAX_WAV = 16 * 1024 * 1024        # ~8 min bei 16 kHz mono 16 bit
_cache: dict[str, Any] = {}


def _ps() -> str | None:
    root = os.environ.get("SystemRoot", r"C:\Windows")
    p = Path(root) / "System32" / "WindowsPowerShell" / "v1.0" / "powershell.exe"
    return str(p) if p.exists() else None


def _run(args: list[str], timeout: float) -> dict[str, Any]:
    exe = _ps()
    if os.name != "nt" or exe is None:
        raise CadError("SERVICE_UNAVAILABLE", "Spracheingabe nur unter Windows verfügbar")
    cmd = [exe, "-NoLogo", "-NoProfile", "-NonInteractive", "-ExecutionPolicy", "Bypass", "-File", str(SCRIPT), *args]
    try:
        r = subprocess.run(cmd, capture_output=True, timeout=timeout, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    except subprocess.TimeoutExpired:
        raise CadError("TIMEOUT", "Spracherkennung hat zu lange gebraucht") from None
    out = r.stdout.decode("utf-8", "replace").strip()
    try:
        d = json.loads(out.splitlines()[-1]) if out else {}
    except ValueError:
        d = {}
    if r.returncode != 0 or (isinstance(d, dict) and d.get("error")):
        msg = d.get("error") if isinstance(d, dict) and d.get("error") else r.stderr.decode("utf-8", "replace").strip()[:300]
        raise CadError("SERVICE_UNAVAILABLE", f"Spracherkennung fehlgeschlagen: {msg or r.returncode}")
    return d


def available() -> dict[str, Any]:
    if "rec" not in _cache or time.time() - _cache.get("t", 0) > 300:
        try:
            rec = _run(["-Wav", "liste", "-List"], timeout=30)
            recs = rec if isinstance(rec, list) else [rec] if rec else []
            _cache.update(rec=recs, err=None)
        except CadError as e:
            _cache.update(rec=[], err=e.issues[0].message)
        _cache["t"] = time.time()
    recs = _cache["rec"]
    de = [r for r in recs if str(r.get("culture", "")).startswith("de")]
    return {"available": bool(de), "recognizers": recs, "culture": "de-DE" if de else None, "error": _cache.get("err"),
            "engine": "Windows Desktop Speech (System.Speech, offline)",
            "privacy": "Audio bleibt auf diesem Rechner (temporäre Datei, nach der Erkennung gelöscht)"}


def transcribe(wav: bytes, culture: str = "de-DE") -> dict[str, Any]:
    if len(wav) > MAX_WAV:
        raise CadError("TOO_LARGE", "Aufnahme zu lang (Grenze etwa 8 Minuten)")
    if len(wav) < 44 or wav[:4] != b"RIFF" or wav[8:12] != b"WAVE":
        raise CadError("SCHEMA_INVALID", "Keine WAV-Datei")
    if culture not in ("de-DE", "en-US"):
        raise CadError("SCHEMA_INVALID", "Sprache: de-DE oder en-US")
    fd, tmp = tempfile.mkstemp(suffix=".wav", prefix="kf-sprache-")
    try:
        with os.fdopen(fd, "wb") as f:
            f.write(wav)
        t0 = time.monotonic()
        d = _run(["-Wav", tmp, "-Culture", culture], timeout=120)
        d["seconds"] = round(time.monotonic() - t0, 2)
        return d
    finally:
        Path(tmp).unlink(missing_ok=True)
