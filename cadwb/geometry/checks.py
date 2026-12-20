"""Prüfbericht. Status je Prüfung: pass, warn, fail, unknown, error."""
from __future__ import annotations

from typing import Any

import numpy as np

from ..core.model import Model
from ..core.validate import evaluate_requirements
from .build import ModelBuild, _bbox, apply_matrix, intersection_volume

COLLISION_EPS = 0.001  # mm^3, für die Referenzmodelle (Bauplan 7.1)
TOUCH_EPS = 1e-6


def _entry(id_: str, status: str, method: str, revision: str, parts: list[str], message: str = "", value: Any = None,
           unit: str = "", limit: str = "", remedy: str = "", **extra: Any) -> dict[str, Any]:
    d = {"id": id_, "status": status, "method": method, "revision": revision, "parts": parts, "message": message}
    if value is not None:
        d["value"] = value
    if unit:
        d["unit"] = unit
    if limit:
        d["limit"] = limit
    if remedy:
        d["remedy"] = remedy
    d.update(extra)
    return d


def body_checks(model: Model, mb: ModelBuild) -> list[dict[str, Any]]:
    out = []
    for p in model.parts:
        pb = mb.parts[p.id]
        if pb.solid is None:
            msg = "; ".join(e["message"] for e in (pb.error or []))
            out.append(_entry(f"body.{p.id}", "fail", "Körperprüfung (Gültigkeit, Anzahl Solids, Volumen)", mb.revision,
                              [p.id], msg, remedy="Fehlerhaften Schritt korrigieren", blocking=True))
            continue
        s = pb.solid
        n = len(s.solids())
        vol = float(s.volume)
        lo, hi = _bbox(s)
        finite = bool(np.all(np.isfinite(lo)) and np.all(np.isfinite(hi)))
        ok = s.is_valid and n == 1 and vol > 0 and finite
        size = hi - lo if finite else None
        if ok:
            msg = (f"1 gültiges Solid, {size[0]:.2f} x {size[1]:.2f} x {size[2]:.2f} mm, "
                   f"Volumen {vol:.2f} mm3").replace(".", ",")
        else:
            why = [t for c, t in ((not s.is_valid, "OCCT meldet ungültige Topologie"),
                                  (n != 1, f"{n} Solids statt 1"),
                                  (vol <= 0, "Volumen nicht positiv"),
                                  (not finite, "unendliche Ausdehnung")) if c]
            msg = "Körper ungültig: " + "; ".join(why)
        out.append(_entry(f"body.{p.id}", "pass" if ok else "fail",
                          "Körperprüfung (Gültigkeit, Anzahl Solids, Volumen)", mb.revision, [p.id],
                          msg, value=round(vol, 4), unit="mm3", limit="1 Solid, Volumen > 0",
                          remedy=None if ok else "Schritt in der Timeline prüfen, der die Teilung oder den Fehler verursacht",
                          blocking=not ok))
    return out


def collision_checks(model: Model, mb: ModelBuild) -> list[dict[str, Any]]:
    """Statische Kollision in Montagelage. Keine Aussage über Montagebewegungen."""
    out = []
    items = []
    for p in model.parts:
        pb = mb.parts[p.id]
        if pb.solid is None:
            continue
        w = apply_matrix(pb.solid, mb.matrices[p.id]["assembly"])
        items.append((p, w, _bbox(w)))
    from types import SimpleNamespace
    for iid, info in getattr(mb, "instances", {}).items():
        sol = mb.parts[info["part"]].solid
        if sol is not None:
            w = apply_matrix(sol, info["assembly"])
            items.append((SimpleNamespace(id=iid), w, _bbox(w)))
    any_candidate = False
    for i in range(len(items)):
        for j in range(i + 1, len(items)):
            (pa, a, (la, ha)), (pb_, b, (lb, hb)) = items[i], items[j]
            if np.any(ha < lb - TOUCH_EPS) or np.any(hb < la - TOUCH_EPS):
                continue  # Bounding-Boxes getrennt
            any_candidate = True
            ids = [pa.id, pb_.id]
            try:
                v = intersection_volume(a, b)
            except Exception as e:  # noqa: BLE001
                out.append(_entry(f"collision.{pa.id}.{pb_.id}", "error", "Gemeinsames Volumen (OCCT Boolean)", mb.revision,
                                  ids, f"Kernel-Aufruf fehlgeschlagen: {type(e).__name__}"))
                continue
            if v > COLLISION_EPS:
                status, msg = "fail", f"Überschneidung {v:.4f} mm3 in Montagelage"
            elif v > 0:
                status, msg = "warn", f"Grenzfall: gemeinsames Volumen {v:.6f} mm3 unter Schwelle"
            else:
                status, msg = "pass", "Keine Volumenüberschneidung (Berührung möglich)"
            out.append(_entry(f"collision.{pa.id}.{pb_.id}", status, "Gemeinsames Volumen (OCCT Boolean) in Montagelage",
                              mb.revision, ids, msg, value=round(v, 6), unit="mm3", limit=f"<= {COLLISION_EPS} mm3",
                              remedy="" if status == "pass" else "Montagelage oder Maße prüfen",
                              note="Statische Prüfung, keine Aussage über den Montageweg"))
    if len(items) > 1 and not any_candidate:
        out.append(_entry("collision.all", "pass", "Bounding-Box-Vorprüfung in Montagelage", mb.revision,
                          [p.id for p, _, _ in items], "Keine überlappenden Bounding-Boxes"))
    return out


def fdm_checks(model: Model, mb: ModelBuild) -> list[dict[str, Any]]:
    out = []
    mw = model.settings.min_wall
    walls = [(pid, p) for pid, p in model.parameters.items() if p.kind == "wall"]
    if not walls:
        out.append(_entry("fdm.walls", "unknown", "Explizit angegebene Wandstärken", mb.revision, [],
                          "Keine Parameter der Art 'wall' angegeben. Eine Wanddickenanalyse des Körpers wird nicht durchgeführt."))
    for pid, p in walls:
        v = mb.env.values.get(pid)
        if mw is None:
            out.append(_entry(f"fdm.wall.{pid}", "unknown", "Explizite Wandstärke gegen Mindestwert", mb.revision, [],
                              "Kein Mindestwert gewählt (Einstellungen)", value=v, unit="mm"))
        else:
            ok = v >= mw - 1e-9
            out.append(_entry(f"fdm.wall.{pid}", "pass" if ok else "warn", "Explizite Wandstärke gegen Mindestwert",
                              mb.revision, [], f"{p.label or pid} {v:g} mm >= Mindestwert {mw:g} mm" if ok else f"{p.label or pid} {v:g} mm unter Mindestwert {mw:g} mm",
                              value=v, unit="mm", limit=f">= {mw:g}", remedy="" if ok else "Wandstärke erhöhen"))
    return out


def bed_checks(model: Model, mb: ModelBuild) -> list[dict[str, Any]]:
    out = []
    bed = model.settings.bed
    for p in model.parts:
        if p.role != "print":
            continue
        pb = mb.parts[p.id]
        if pb.solid is None:
            continue
        if bed is None:
            out.append(_entry(f"bed.{p.id}", "unknown", "Bounding-Box der Drucklage gegen Druckraum", mb.revision, [p.id],
                              "Kein Druckraum eingetragen: ungeprüft"))
            continue
        lo, hi = _bbox(apply_matrix(pb.solid, mb.matrices[p.id]["print"]))
        size = hi - lo
        fits = bool(np.all(size <= np.array(bed) + 1e-9))
        fits_rot = bool(size[1] <= bed[0] + 1e-9 and size[0] <= bed[1] + 1e-9 and size[2] <= bed[2] + 1e-9)
        status = "pass" if fits else ("warn" if fits_rot else "fail")
        dims = " x ".join(f"{x:.1f}" for x in size)
        msg = (f"Drucklage {dims} mm passt in {' x '.join(f'{b:g}' for b in bed)} mm" if fits else
               (f"Drucklage {dims} mm passt nur um 90 Grad um Z gedreht" if fits_rot else f"Drucklage {dims} mm größer als der Druckraum"))
        out.append(_entry(f"bed.{p.id}", status, "Bounding-Box der Drucklage gegen Druckraum", mb.revision, [p.id], msg,
                          value=[round(float(x), 3) for x in size], unit="mm", limit=" x ".join(f"{b:g}" for b in bed),
                          note="Keine Aussage zu Sperrzonen oder Werkzeugwegen"))
    return out


def full_report(model: Model, mb: ModelBuild, extra_tests: list[Any] | None = None, ctx: dict[str, Any] | None = None) -> dict[str, Any]:
    checks = body_checks(model, mb)
    reqs = evaluate_requirements(model, mb.env)
    for r in reqs:
        r["revision"] = mb.revision
        if r.get("status") == "fail" and r.get("hard"):
            r["blocking"] = True
    checks += reqs
    checks += collision_checks(model, mb)
    checks += fdm_checks(model, mb)
    checks += bed_checks(model, mb)
    tests = list(model.tests) + list(extra_tests or [])
    if tests:
        from .geotests import print_context, run_tests
        checks += run_tests(model, mb, tests, ctx if ctx is not None else print_context())
    summary = {s: sum(1 for c in checks if c["status"] == s) for s in ("pass", "warn", "fail", "unknown", "error")}
    blocking = [c["id"] for c in checks if c.get("blocking")]
    return {"revision": mb.revision, "checks": checks, "summary": summary, "blocking": blocking}
