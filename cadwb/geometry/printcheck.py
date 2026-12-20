"""Schnellprüfung in Drucklage (ohne Slicing-Engine) und Druck-STL für die Engine.

Die Schnellprüfung arbeitet auf genau der Vernetzung, die die Oberfläche zeigt (gleiche Dreiecksindizes),
damit das Overlay deckungsgleich ist. Sie ist eine Prognose; die tatsächlichen Stützen und Brücken liefert
erst die Schichtberechnung der Engine. Was die Schnellprüfung nicht beurteilen kann, wird als „ungeprüft“
ausgewiesen und nie als bestanden gemeldet.
"""
from __future__ import annotations

import base64

from pathlib import Path
from typing import Any

import numpy as np

from ..core.errors import CadError
from .build import ModelBuild, apply_matrix, _bbox
from .export import stl_bytes, verify_stl
from .tessellate import tessellate_solid

BED_TOL = 0.05  # mm: Dreiecke so nah an der tiefsten Stelle gelten als Auflage

CATEGORIES = {
    "auflage": "Auflage auf dem Druckbett",
    "ueberhang": "Überhang unter Profilschwelle (Stütze oder Brücke nötig)",
    "grenzwertig": "Überhang nahe der Profilschwelle (bis +15°)",
}
UNCHECKED = [
    {"id": "duenne_waende", "label": "Dünne Wände", "reason": "Schnellprüfung misst keine Wanddicken; Schichtberechnung zeigt Lücken"},
    {"id": "inseln", "label": "Freie Inseln", "reason": "Erst in den Schichtdaten der Engine erkennbar"},
    {"id": "bruecken", "label": "Brücken", "reason": "Schnellprüfung unterscheidet Brücke und Überhang nicht; Engine weist Brücken aus"},
]


def _b64u32(a: np.ndarray) -> str:
    return base64.b64encode(np.ascontiguousarray(a, dtype=np.uint32).tobytes()).decode()


def _arr(s: str, dtype: Any, cols: int) -> np.ndarray:
    return np.frombuffer(base64.b64decode(s), dtype=dtype).reshape(-1, cols)


def part_printcheck(mesh: dict[str, Any], prn: np.ndarray, threshold_deg: float | None,
                    limits: dict[str, Any] | None) -> dict[str, Any]:
    pos = _arr(mesh["positions"], np.float32, 3).astype(np.float64)
    idx = _arr(mesh["indices"], np.uint32, 3).astype(np.int64)
    R, t = prn[:3, :3], prn[:3, 3]
    wp = pos @ R.T + t
    c = wp[idx]
    n = np.cross(c[:, 1] - c[:, 0], c[:, 2] - c[:, 0])
    area2 = np.linalg.norm(n, axis=1)
    nz = np.divide(n[:, 2], area2, out=np.zeros(len(n)), where=area2 > 0)
    area = area2 / 2
    zmin = float(wp[:, 2].min()) if len(wp) else 0.0
    tri_zmax = c[:, :, 2].max(axis=1)
    down = nz < -1e-6
    slope = np.degrees(np.arccos(np.clip(-nz, -1, 1)))  # 0° = waagrecht nach unten, 90° = senkrecht
    on_bed = down & (tri_zmax <= zmin + BED_TOL)
    cats: dict[str, np.ndarray] = {"auflage": np.nonzero(on_bed)[0]}
    if threshold_deg is not None:
        over = down & ~on_bed & (slope < threshold_deg)
        near = down & ~on_bed & ~over & (slope < threshold_deg + 15)
        cats["ueberhang"] = np.nonzero(over)[0]
        cats["grenzwertig"] = np.nonzero(near)[0]
    lo, hi = wp.min(axis=0), wp.max(axis=0)
    size = (hi - lo).tolist() if len(wp) else [0, 0, 0]
    out: dict[str, Any] = {
        "triangles": {k: _b64u32(v) for k, v in cats.items()},
        "area_mm2": {k: round(float(area[v].sum()), 3) for k, v in cats.items()},
        "count": {k: int(len(v)) for k, v in cats.items()},
        "first_z": {k: (round(float(c[v][:, :, 2].min()) - zmin, 3) if len(v) else None) for k, v in cats.items()},
        "print_size": [round(float(x), 4) for x in size],
        "z_min": round(zmin, 6),
    }
    fit = None
    if limits and limits.get("area") and len(wp):
        ax = [p[0] for p in limits["area"]]
        ay = [p[1] for p in limits["area"]]
        bw, bd = max(ax) - min(ax), max(ay) - min(ay)
        h = limits.get("height")
        reasons = []
        if size[0] > bw + 1e-6 or size[1] > bd + 1e-6:
            # Drehung um Z versuchen ist Sache des Benutzers; hier nur ehrliche Meldung
            reasons.append(f"Grundfläche {size[0]:.1f} × {size[1]:.1f} mm > Bauraum {bw:.0f} × {bd:.0f} mm")
        if h is not None and size[2] > h + 1e-6:
            reasons.append(f"Höhe {size[2]:.1f} mm > Bauraumhöhe {h:.0f} mm")
        fit = {"ok": not reasons, "reasons": reasons, "bed": [bw, bd, h], "source": limits.get("source")}
    out["fits"] = fit
    return out


def op_printcheck(model: Any, mb: ModelBuild, tess_cache: dict[Any, Any], threshold_deg: float | None,
                  limits: dict[str, Any] | None, quality: str = "normal") -> dict[str, Any]:
    parts = {}
    for p in model.parts:
        if p.role != "print":
            continue
        pb = mb.parts[p.id]
        if pb.solid is None:
            parts[p.id] = {"ok": False, "reason": "Teil ist ungültig"}
            continue
        tk = (pb.key, quality)
        mesh = tess_cache.get(tk)
        if mesh is None:
            mesh = tessellate_solid(pb.solid, quality)
            tess_cache[tk] = mesh
        parts[p.id] = {"ok": True, "label": p.label, **part_printcheck(mesh, mb.matrices[p.id]["print"], threshold_deg, limits)}
    return {"revision": mb.revision, "parts": parts, "categories": CATEGORIES, "unchecked": UNCHECKED,
            "threshold_deg": threshold_deg, "limits": limits, "kind": "prognose"}


def write_print_stls(model: Any, mb: ModelBuild, out_dir: Path, parts: list[str] | None) -> dict[str, Any]:
    """Je Druckteil eine STL in Drucklage für die Engine (Arbeitsordner, kein Projektexport)."""
    if mb.errors:
        raise CadError("GEOMETRY_INVALID", "Ungültige Geometrie wird nicht berechnet", hint="Prüfbericht ansehen")
    out_dir.mkdir(parents=True, exist_ok=True)
    files = []
    for i, p in enumerate(model.parts):
        if p.role != "print" or (parts is not None and p.id not in parts):
            continue
        pb = mb.parts[p.id]
        ps = apply_matrix(pb.solid, mb.matrices[p.id]["print"])
        f = out_dir / f"teil_{i:02d}.stl"
        f.write_bytes(stl_bytes(ps))
        v = verify_stl(f)
        if not (v["closed"] and v["oriented"]):
            raise CadError("GEOMETRY_INVALID", f"Druck-STL von '{p.id}' ist nicht geschlossen", ids=[p.id])
        lo, hi = _bbox(ps)
        files.append({"id": p.id, "label": p.label, "file": f.name, "bbox_min": [round(float(x), 6) for x in lo],
                      "bbox_max": [round(float(x), 6) for x in hi]})
    if not files:
        raise CadError("NOT_FOUND", "Keine Druckteile ausgewählt")
    return {"revision": mb.revision, "files": files}



