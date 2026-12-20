"""Übernahme von v1-Projekten (CAD Workbench) in KOMBA Factory – nur über eine Kopie.

Ablauf (ARCH-07, ARCH-18):
1. Vorprüfung am Original, ohne zu schreiben: Modell lesen, Semantik prüfen, alle Teile bauen,
   Anmerkungen/Vorschläge lesbar, genug freier Speicher, Zielname frei.
2. Kopie in einen Zwischenordner ``<Ziel>.übernahme-läuft`` (mit Kennung), danach Umbenennen.
   Bricht die Übernahme ab (Strom, volle Platte), bleibt nur dieser Zwischenordner; der nächste
   Versuch erkennt ihn an der Kennung und räumt ihn weg. Das Original wird nie verändert.
3. Nachprüfung an der Kopie: gleiche Revision, jedes Teil mit gleichem Volumen und Hüllquader.
4. Kennung ``.cad/factory.json`` und Bericht ``.cad/migration.json`` in der Kopie.
Rückweg: Das Original bleibt unverändert und kann jederzeit wieder mit CAD Workbench oder
schreibgeschützt hier geöffnet werden; die Kopie lässt sich einfach löschen.
"""
from __future__ import annotations

import datetime as _dt
import json
import shutil
from pathlib import Path
from typing import Any

from ..core.errors import CadError
from ..core.commands import revision_of
from ..core.jsonio import atomic_write_json, load_file
from ..core.model import dump_model, parse_model

FACTORY_MARKER = Path(".cad") / "factory.json"
FORMAT = 1
IN_PROGRESS = ".übernahme-läuft"
TMP_TAG = ".komba-uebernahme"
SKIP = {"build", "__pycache__"}  # Bauergebnisse werden neu erzeugt


def is_factory_project(root: Path) -> bool:
    return (Path(root) / FACTORY_MARKER).exists()


def write_marker(root: Path, **extra: Any) -> None:
    from .. import __version__
    data = {"format": FORMAT, "app": "KOMBA Factory", "version": __version__,
            "time": _dt.datetime.now().isoformat(timespec="seconds"), **extra}
    (Path(root) / ".cad").mkdir(parents=True, exist_ok=True)
    atomic_write_json(Path(root) / FACTORY_MARKER, data)


def _size(root: Path) -> int:
    total = 0
    for p in root.rglob("*"):
        if p.is_file() and not any(part in SKIP for part in p.relative_to(root).parts):
            total += p.stat().st_size
    return total


def _measure(engine: Any, model_data: dict[str, Any]) -> tuple[dict[str, Any], list[dict[str, Any]]]:
    b = engine.call("build", model_data=model_data, mesh=False)
    parts, errors = {}, []
    for pid, e in b["parts"].items():
        if not e.get("ok"):
            errors.append({"code": "BUILD_FAILED", "path": pid, "message": f"Teil '{pid}' lässt sich nicht bauen",
                           "detail": e.get("errors")})
            continue
        m = e.get("metrics") or {}
        parts[pid] = {"volume": m.get("volume"), "size": (m.get("bbox") or {}).get("size")}
    return parts, errors


def default_target(src: Path) -> Path:
    base = src.parent / f"{src.name} (Factory)"
    t, n = base, 2
    while t.exists():
        t = src.parent / f"{src.name} (Factory {n})"
        n += 1
    return t


def precheck(src: Path, engine: Any, target: Path | None = None) -> dict[str, Any]:
    """Nur lesen. Liefert Bericht mit ``ok``, ``errors``, ``warnings`` und Messwerten des Originals."""
    src = Path(src)
    errors: list[dict[str, Any]] = []
    warnings: list[dict[str, Any]] = []
    rep: dict[str, Any] = {"source": str(src), "errors": errors, "warnings": warnings}
    try:
        raw = load_file(src / "model.json")
        m = parse_model(raw)
        from ..core.validate import validate_semantics
        validate_semantics(m)
    except CadError as e:
        errors.extend(e.to_list())
        rep["ok"] = False
        return rep
    rep["schema_version"] = raw.get("schema_version")
    rep["revision"] = revision_of(m)
    for fn in ("annotations.json",):
        if (src / fn).exists():
            try:
                json.loads((src / fn).read_text(encoding="utf-8"))
            except (OSError, ValueError) as e:
                errors.append({"code": "PARSE_ERROR", "path": fn, "message": f"{fn} nicht lesbar: {e}"})
    bad_props = []
    for f in sorted((src / "proposals").glob("*.json")) if (src / "proposals").is_dir() else []:
        try:
            json.loads(f.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            bad_props.append(f.name)
    if bad_props:
        warnings.append({"code": "PROPOSAL_UNREADABLE", "path": "proposals",
                         "message": f"{len(bad_props)} Vorschlag/Vorschläge nicht lesbar; werden unverändert mitkopiert"})
    parts, berr = _measure(engine, dump_model(m))
    errors.extend(berr)
    rep["parts"] = parts
    need = _size(src)
    tgt = Path(target) if target else default_target(src)
    rep["target"] = str(tgt)
    rep["bytes"] = need
    try:
        free = shutil.disk_usage(tgt.parent).free
        rep["free_bytes"] = free
        if free < need * 2 + 50_000_000:
            errors.append({"code": "DISK_FULL", "path": str(tgt.parent),
                           "message": "Zu wenig freier Speicher für eine sichere Kopie", "hint": "Speicher freigeben"})
    except OSError:
        warnings.append({"code": "DISK_UNKNOWN", "path": str(tgt.parent), "message": "Freier Speicher nicht ermittelbar"})
    if tgt.exists():
        errors.append({"code": "TARGET_EXISTS", "path": str(tgt), "message": "Zielordner existiert bereits"})
    if is_factory_project(src):
        warnings.append({"code": "ALREADY_FACTORY", "path": str(src), "message": "Projekt ist bereits ein KOMBA-Factory-Projekt"})
    rep["ok"] = not errors
    return rep


def _cleanup_stale(tgt: Path) -> bool:
    tmp = tgt.parent / (tgt.name + IN_PROGRESS)
    if tmp.exists() and (tmp / TMP_TAG).exists():
        shutil.rmtree(tmp)
        return True
    return False


def migrate_copy(src: Path, engine: Any, target: Path | None = None) -> dict[str, Any]:
    src = Path(src)
    tgt = Path(target) if target else default_target(src)
    cleaned = _cleanup_stale(tgt)
    rep = precheck(src, engine, tgt)
    rep["cleaned_interrupted"] = cleaned
    if not rep["ok"]:
        raise CadError.from_dicts(rep["errors"])
    tmp = tgt.parent / (tgt.name + IN_PROGRESS)
    if tmp.exists():
        raise CadError("TARGET_EXISTS", f"Zwischenordner {tmp.name} gehört nicht zu einer Übernahme", hint="Ordner prüfen und entfernen")
    tmp.mkdir(parents=True)
    (tmp / TMP_TAG).write_text("KOMBA Factory Übernahme läuft – bei Abbruch löschbar\n", encoding="utf-8")
    try:
        for item in src.iterdir():
            if item.name in SKIP or item.name == "lock":
                continue
            if item.is_dir():
                shutil.copytree(item, tmp / item.name, ignore=shutil.ignore_patterns("lock", "*.lock"))
            else:
                shutil.copy2(item, tmp / item.name)
        m2 = parse_model(load_file(tmp / "model.json"))
        if revision_of(m2) != rep["revision"]:
            raise CadError("MIGRATION_MISMATCH", "Kopie hat eine andere Revision als das Original")
        parts2, berr = _measure(engine, dump_model(m2))
        diffs = []
        for pid, a in rep["parts"].items():
            b = parts2.get(pid)
            if b is None or abs((a["volume"] or 0) - (b["volume"] or 0)) > 1e-6 * max(1.0, abs(a["volume"] or 0)) \
                    or any(abs(x - y) > 1e-6 for x, y in zip(a["size"] or [], b["size"] or [])):
                diffs.append(pid)
        if berr or diffs:
            raise CadError("MIGRATION_MISMATCH", f"Nachprüfung der Kopie abweichend: {', '.join(diffs) or 'Baufehler'}")
        rep["post_check"] = {"parts": len(parts2), "identical": True}
        rep["time"] = _dt.datetime.now().isoformat(timespec="seconds")
        rep["way_back"] = f"Original unverändert: {src}"
        atomic_write_json(tmp / ".cad" / "migration.json", rep)
        write_marker(tmp, migrated_from=str(src), source_revision=rep["revision"])
        (tmp / TMP_TAG).unlink()
        tmp.rename(tgt)
    except BaseException:
        shutil.rmtree(tmp, ignore_errors=True)
        raise
    rep["target"] = str(tgt)
    return rep


def adopt_in_place(root: Path) -> dict[str, Any]:
    """Ausdrückliche Nutzerentscheidung: Original hier weiterbearbeiten. Vorher Sicherung der v1-Dateien."""
    root = Path(root)
    stamp = _dt.datetime.now().strftime("%Y%m%d-%H%M%S")
    bak = root / ".cad" / f"v1-sicherung-{stamp}"
    bak.mkdir(parents=True, exist_ok=False)
    for fn in ("model.json", "annotations.json"):
        if (root / fn).exists():
            shutil.copy2(root / fn, bak / fn)
    if (root / "proposals").is_dir():
        shutil.copytree(root / "proposals", bak / "proposals")
    write_marker(root, adopted_in_place=True, backup=str(bak.relative_to(root)))
    return {"backup": str(bak)}
