"""D-07: Zugang über definierte Hüllkörper – Schraubendreher, Stecker, Kabelweg, Wartungsgriff.

Ein Hüllkörper ist ein einfacher, nachvollziehbarer Körper (Zylinder, Quader, Rohr entlang eines Weges) in Montagelage.
Er wird gegen alle Teile und Instanzen geprüft (OCCT BRepExtrema für den Abstand, Boolean-Schnitt für Überdeckung).
Ergebnis je Teil: frei (Abstand ≥ Luft), knapp (0 < Abstand < Luft), blockiert (Überdeckung).
"""
from __future__ import annotations

import math
from typing import Any

import numpy as np

from ..core.errors import CadError
from .assembly import _distance
from .build import ModelBuild, apply_matrix, intersection_volume

KINDS = {
    "schraubendreher": {"label": "Schraubendreherzugang",
                        "defaults": {"shaft_d": 5.0, "shaft_l": 100.0, "handle_d": 30.0, "handle_l": 100.0}},
    "stecker": {"label": "Steckraum", "defaults": {"w": 12.0, "h": 8.0, "l": 30.0, "cable_d": 5.0, "cable_l": 50.0}},
    "kabel": {"label": "Kabelweg", "defaults": {"d": 5.0}},
    "wartung": {"label": "Wartungszugang (Hand/Werkzeug)", "defaults": {"w": 60.0, "h": 30.0, "l": 120.0}},
}
OVERLAP_EPS = 1e-3  # mm³
LIMITS = ["Hüllkörper sind vereinfachte Ersatzkörper (Zylinder/Quader/Rohr) – die reale Werkzeugform kann abweichen",
          "Geprüft wird die aktuelle Montagelage; Bewegungen und Montagereihenfolge über die Bewegungsprüfung",
          "Biegeradius, Steifigkeit und Zugentlastung von Kabeln werden nicht berechnet (nur Knickwinkel angezeigt)",
          "Sicht auf die Schraube, Hand- und Fingerfreiheit außerhalb des Hüllkörpers: nicht geprüft"]


def _vec(v: Any, name: str) -> np.ndarray:
    try:
        a = np.array([float(x) for x in v], dtype=float)
    except (TypeError, ValueError):
        raise CadError("SCHEMA_INVALID", f"{name}: drei Zahlen erwartet") from None
    if a.shape != (3,) or not np.all(np.isfinite(a)):
        raise CadError("SCHEMA_INVALID", f"{name}: drei endliche Zahlen erwartet")
    return a


def _frame(start: np.ndarray, direction: np.ndarray) -> np.ndarray:
    """Matrix, die lokale +Z auf die Richtung dreht und den Ursprung auf den Startpunkt legt."""
    n = np.linalg.norm(direction)
    if n < 1e-9:
        raise CadError("SCHEMA_INVALID", "Richtung darf nicht null sein")
    z = direction / n
    helper = np.array([1.0, 0, 0]) if abs(z[0]) < 0.9 else np.array([0, 1.0, 0])
    x = np.cross(helper, z)
    x /= np.linalg.norm(x)
    y = np.cross(z, x)
    m = np.eye(4)
    m[:3, 0], m[:3, 1], m[:3, 2], m[:3, 3] = x, y, z, start
    return m


def _cyl(d: float, length: float, z0: float = 0.0) -> Any:
    from build123d import Align, Cylinder, Pos
    return Pos(0, 0, z0) * Cylinder(d / 2, length, align=(Align.CENTER, Align.CENTER, Align.MIN))


def _box(w: float, h: float, length: float, z0: float = 0.0) -> Any:
    from build123d import Align, Box, Pos
    return Pos(0, 0, z0) * Box(w, h, length, align=(Align.CENTER, Align.CENTER, Align.MIN))


def _pos(p: dict[str, float], k: str) -> float:
    v = float(p[k])
    if not math.isfinite(v) or v <= 0 or v > 5000:
        raise CadError("OUT_OF_RANGE", f"{k} = {v:g} mm: erwartet 0 < Wert ≤ 5000")
    return v


def envelope(spec: dict[str, Any]) -> tuple[Any, dict[str, Any]]:
    kind = spec.get("kind")
    if kind not in KINDS:
        raise CadError("SCHEMA_INVALID", f"Unbekannte Zugangsart {kind!r}", hint="Erlaubt: " + ", ".join(KINDS))
    p = {**KINDS[kind]["defaults"], **{k: v for k, v in (spec.get("params") or {}).items() if k in KINDS[kind]["defaults"]}}
    info: dict[str, Any] = {"kind": kind, "label": KINDS[kind]["label"], "params": p}
    if kind == "kabel":
        pts = [_vec(x, "Wegpunkt") for x in (spec.get("path") or [])]
        if len(pts) < 2 or len(pts) > 50:
            raise CadError("SCHEMA_INVALID", "Kabelweg braucht 2 bis 50 Wegpunkte")
        d = _pos(p, "d")
        from build123d import Sphere
        body = None
        length, bends = 0.0, []
        for a, b in zip(pts, pts[1:]):
            seg = float(np.linalg.norm(b - a))
            if seg < 1e-6:
                continue
            length += seg
            s = apply_matrix(_cyl(d, seg), _frame(a, b - a))
            body = s if body is None else body.fuse(s)
        for i in range(1, len(pts) - 1):
            u, v = pts[i] - pts[i - 1], pts[i + 1] - pts[i]
            if np.linalg.norm(u) > 1e-9 and np.linalg.norm(v) > 1e-9:
                ang = math.degrees(math.acos(max(-1.0, min(1.0, float(u @ v / np.linalg.norm(u) / np.linalg.norm(v))))))
                bends.append(round(ang, 1))
                sp = apply_matrix(Sphere(d / 2), _frame(pts[i], np.array([0, 0, 1.0])))
                body = body.fuse(sp)
        if body is None:
            raise CadError("SCHEMA_INVALID", "Kabelweg hat keine Länge")
        info.update({"length": round(length, 3), "bends_deg": bends, "path": [x.round(6).tolist() for x in pts]})
        return body.clean() if hasattr(body, "clean") else body, info
    start, direction = _vec(spec.get("start"), "Startpunkt"), _vec(spec.get("direction"), "Richtung")
    m = _frame(start, direction)
    if kind == "schraubendreher":
        sl, hl = _pos(p, "shaft_l"), _pos(p, "handle_l")
        local = _cyl(_pos(p, "shaft_d"), sl).fuse(_cyl(_pos(p, "handle_d"), hl, sl))
    elif kind == "stecker":
        l, cl = _pos(p, "l"), _pos(p, "cable_l")
        local = _box(_pos(p, "w"), _pos(p, "h"), l).fuse(_cyl(_pos(p, "cable_d"), cl, l))
    else:
        local = _box(_pos(p, "w"), _pos(p, "h"), _pos(p, "l"))
    info.update({"start": start.round(6).tolist(), "direction": (direction / np.linalg.norm(direction)).round(6).tolist()})
    return apply_matrix(local, m), info


def check_access(model: Any, mb: ModelBuild, spec: dict[str, Any]) -> dict[str, Any]:
    body, info = envelope(spec)
    clearance = float(spec.get("clearance", 1.0))
    if not math.isfinite(clearance) or clearance < 0 or clearance > 100:
        raise CadError("OUT_OF_RANGE", "Luft muss zwischen 0 und 100 mm liegen")
    ignore = set(spec.get("ignore") or [])
    target = spec.get("target")
    worlds: dict[str, Any] = {}
    for p in model.parts:
        pb = mb.parts.get(p.id)
        if pb is not None and pb.solid is not None:
            worlds[p.id] = apply_matrix(pb.solid, mb.matrices[p.id]["assembly"])
    for iid, inf in mb.instances.items():
        pb = mb.parts.get(inf["part"])
        if pb is not None and pb.solid is not None:
            worlds[iid] = apply_matrix(pb.solid, inf["assembly"])
    unknown = sorted((ignore | ({target} if target else set())) - set(worlds))
    if unknown:
        raise CadError("NOT_FOUND", f"Unbekannte Teile: {', '.join(unknown)}", ids=unknown)
    rows = []
    for pid, w in worlds.items():
        if pid in ignore:
            continue
        dist, p1, p2 = _distance(body, w)
        vol = 0.0
        if dist <= 1e-6:
            try:
                vol = intersection_volume(body, w)
            except Exception:  # noqa: BLE001
                vol = float("nan")
        if pid == target:
            st = "ziel"
        elif vol != vol or vol > OVERLAP_EPS:
            st = "blockiert"
        elif dist < clearance:
            st = "knapp"
        else:
            st = "frei"
        rows.append({"id": pid, "distance": round(dist, 4), "overlap": round(vol, 4) if vol == vol else None,
                     "p1": [round(v, 4) for v in p1], "p2": [round(v, 4) for v in p2], "status": st})
    rows.sort(key=lambda r: ({"blockiert": 0, "knapp": 1, "frei": 2, "ziel": 3}[r["status"]], r["distance"]))
    others = [r for r in rows if r["status"] != "ziel"]
    status = "blockiert" if any(r["status"] == "blockiert" for r in others) else "knapp" if any(r["status"] == "knapp" for r in others) else "frei"
    worst = others[0] if others else None
    if status == "blockiert":
        msg = f"{info['label']} blockiert durch {', '.join(r['id'] for r in others if r['status'] == 'blockiert')}"
    elif status == "knapp":
        msg = f"{info['label']} knapp: {worst['distance']:.2f} mm zu {worst['id']} (Luft {clearance:g} mm)"
    else:
        msg = f"{info['label']} frei" + (f": kleinster Abstand {worst['distance']:.2f} mm zu {worst['id']}" if worst else "")
    from .tessellate import tessellate_solid
    return {"revision": mb.revision, "status": status, "message": msg, "envelope": {**info, "volume": round(float(body.volume), 3)},
            "clearance": clearance, "target": target, "ignored": sorted(ignore), "parts": rows, "worst": worst,
            "mesh": tessellate_solid(body, "preview"),
            "method": "Hüllkörper in Montagelage; kleinster Abstand OCCT BRepExtrema, Überdeckung per Boolean-Schnitt",
            "limits": LIMITS}
