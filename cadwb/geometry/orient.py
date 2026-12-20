"""Automatische Druckausrichtung (Stufe 3): Kandidaten aus den ebenen Flächen des Teils, bewertet nach Stütze,
Festigkeit (Lastfälle gegen Schichtrichtung), Standsicherheit und Höhe. Prognose aus der Vernetzung – die besten
Kandidaten werden anschließend echt geschnitten (druckplan.py).

Festigkeitsmodell (regelbasiert, keine Simulation): FDM-Teile sind über Schichtgrenzen deutlich schwächer.
Zug und Biegung entlang einer Achse verlangen, dass diese Achse IN der Schichtebene liegt (nicht entlang Druck-Z).
Schub quer zur Schicht ist ebenfalls schwach. Druck (Kompression) ist in jeder Lage unkritisch.
"""
from __future__ import annotations

import math
from typing import Any

import numpy as np
from build123d import GeomType

from ..core.errors import CadError
from ..core.model import Pose
from .build import pose_matrix
from .printcheck import ORIENTATIONS, part_printcheck
from .tessellate import tessellate_solid

WEIGHTS = {"stuetze": 0.35, "festigkeit": 0.35, "stand": 0.15, "hoehe": 0.15}
MAX_CANDIDATES = 14


def rot_matrix(rotation: Any) -> np.ndarray:
    """Drehanteil einer Pose (M = Rx*Ry*Rz, Grad) – dieselbe Konvention wie build.pose_matrix."""
    rx, ry, rz = (math.radians(float(a)) for a in rotation)
    cx, sx, cy, sy, cz, sz = math.cos(rx), math.sin(rx), math.cos(ry), math.sin(ry), math.cos(rz), math.sin(rz)
    X = np.array([[1, 0, 0], [0, cx, -sx], [0, sx, cx]])
    Y = np.array([[cy, 0, sy], [0, 1, 0], [-sy, 0, cy]])
    Z = np.array([[cz, -sz, 0], [sz, cz, 0], [0, 0, 1]])
    return X @ Y @ Z


def euler_from_matrix(R: np.ndarray) -> tuple[float, float, float]:
    """Winkel (Grad) für M = Rx*Ry*Rz (Konvention der Posen)."""
    sy = float(np.clip(R[0, 2], -1.0, 1.0))
    ry = math.asin(sy)
    if abs(sy) < 1 - 1e-9:
        rx = math.atan2(-R[1, 2], R[2, 2])
        rz = math.atan2(-R[0, 1], R[0, 0])
    else:  # Kardansperre: rz = 0
        rx = math.atan2(R[2, 1], R[1, 1])
        rz = 0.0
    out = tuple(round(math.degrees(a), 6) + 0.0 for a in (rx, ry, rz))
    return tuple(0.0 if abs(a) < 1e-9 else a for a in out)  # type: ignore[return-value]


def rotation_to_down(n: np.ndarray) -> np.ndarray:
    """Drehmatrix, die die Flächennormale n auf −Z legt (Fläche liegt auf dem Bett)."""
    n = n / np.linalg.norm(n)
    t = np.array([0.0, 0.0, -1.0])
    v = np.cross(n, t)
    c = float(n @ t)
    if np.linalg.norm(v) < 1e-9:
        return np.eye(3) if c > 0 else np.diag([1.0, -1.0, -1.0])
    k = np.array([[0, -v[2], v[1]], [v[2], 0, -v[0]], [-v[1], v[0], 0]])
    return np.eye(3) + k + k @ k * (1.0 / (1.0 + c))


def candidates(solid: Any, current: tuple[float, float, float]) -> list[dict[str, Any]]:
    """Sechs Grundlagen, die aktuelle Lage und jede größere ebene Fläche als Auflage."""
    cands: list[dict[str, Any]] = [{"label": lab, "rotation": tuple(rot), "source": "grundlage"} for lab, rot in ORIENTATIONS]
    faces = [f for f in solid.faces() if f.geom_type == GeomType.PLANE]
    if faces:
        amax = max(f.area for f in faces)
        for f in sorted(faces, key=lambda x: -x.area):
            if f.area < 0.08 * amax:
                break
            n = f.normal_at()
            R = rotation_to_down(np.array([n.X, n.Y, n.Z]))
            cands.append({"label": f"Fläche {f.area:.0f} mm² unten", "rotation": euler_from_matrix(R), "source": "flaeche"})
    cands.insert(0, {"label": "Aktuelle Drucklage", "rotation": tuple(float(a) for a in current), "source": "aktuell"})
    uniq: list[dict[str, Any]] = []
    seen: list[np.ndarray] = []
    for c in cands:
        m = rot_matrix(c["rotation"])
        down = m.T @ np.array([0.0, 0.0, -1.0])           # welche Teilrichtung zeigt nach unten
        if any(float(down @ s) > 1 - 1e-6 for s in seen):
            continue                                       # gleiche Fläche unten (Drehung um Z ist für den Druck gleichwertig)
        seen.append(down)
        uniq.append(c)
        if len(uniq) >= MAX_CANDIDATES:
            break
    cur = rot_matrix(current).T @ np.array([0.0, 0.0, -1.0])
    for c in uniq:
        m = rot_matrix(c["rotation"])
        c["current"] = bool(float((m.T @ np.array([0.0, 0.0, -1.0])) @ cur) > 1 - 1e-6)
    return uniq


def strength(loads: list[Any], R: np.ndarray) -> dict[str, Any]:
    """Je Lastfall: liegt die tragende Richtung in der Schichtebene? z = Anteil entlang Druck-Z (0 gut, 1 schlecht)."""
    rows = []
    worst = 0.0
    for ld in loads:
        v = np.zeros(3)
        v["XYZ".index(ld.axis)] = 1.0
        z = abs(float((R @ v)[2]))
        if ld.kind == "druck":
            pen, txt = 0.0, "Druck: in jeder Lage unkritisch"
        elif ld.kind == "schub":
            pen = z
            txt = "Schub über Schichtgrenzen (schwach)" if z > 0.7 else ("Schub teils über Schichtgrenzen" if z > 0.3 else "Schub in der Schichtebene")
        else:
            pen = z
            name = "Zug" if ld.kind == "zug" else "Biegung"
            txt = (f"{name} entlang {ld.axis} reißt Schichten auseinander (schwach)" if z > 0.7 else
                   f"{name} entlang {ld.axis} teils über Schichtgrenzen" if z > 0.3 else f"{name} entlang {ld.axis} liegt in den Schichten (fest)")
        worst = max(worst, pen)
        rows.append({"kind": ld.kind, "axis": ld.axis, "note": ld.note, "z_anteil": round(z, 3),
                     "urteil": "schwach" if pen > 0.7 else ("mittel" if pen > 0.3 else "fest"), "text": txt})
    return {"rows": rows, "penalty": round(worst, 3), "ok": worst <= 0.3, "declared": bool(loads)}


def analyze(model: Any, mb: Any, part: str, threshold_deg: float | None, limits: dict[str, Any] | None,
            tess_cache: dict[Any, Any] | None = None) -> dict[str, Any]:
    p = model.part(part)
    if p.role != "print":
        raise CadError("SCHEMA_INVALID", f"'{part}' ist kein Druckteil")
    pb = mb.parts[part]
    if pb.solid is None:
        raise CadError("GEOMETRY_INVALID", "Teil ist ungültig", ids=[part])
    if threshold_deg is None:
        raise CadError("PROFILE_MISSING", "Überhangschwelle unbekannt: zuerst Druckprofil wählen", hint="Unter Drucken Profil wählen")
    tk = (pb.key, "normal")
    mesh = (tess_cache or {}).get(tk)
    if mesh is None:
        mesh = tessellate_solid(pb.solid, "normal")
        if tess_cache is not None:
            tess_cache[tk] = mesh
    cur = tuple(float(a) for a in (p.print_pose.rotation if p.print_pose else (0, 0, 0)))
    rows = []
    for c in candidates(pb.solid, cur):  # type: ignore[arg-type]
        m = pose_matrix(Pose(rotation=c["rotation"]), mb.env)
        r = part_printcheck(mesh, m, threshold_deg, limits)
        size = r["print_size"]
        auf = float(r["area_mm2"].get("auflage", 0.0))
        ueb = float(r["area_mm2"].get("ueberhang", 0.0))
        st = strength(list(p.loads), m[:3, :3])
        # Standsicherheit: Höhe im Verhältnis zur Auflage (Kippen/Ablösen); schlank und hoch = schlecht
        slender = size[2] / max(math.sqrt(max(auf, 1e-6)), 1e-6)
        rows.append({"label": c["label"], "rotation": [float(a) for a in c["rotation"]], "source": c["source"], "current": c["current"],
                     "ueberhang_mm2": round(ueb, 2), "grenzwertig_mm2": round(float(r["area_mm2"].get("grenzwertig", 0.0)), 2),
                     "auflage_mm2": round(auf, 2), "hoehe_mm": round(size[2], 3), "size": size, "fits": r["fits"],
                     "schlankheit": round(slender, 3), "festigkeit": st})
    usable = [r for r in rows if not r["fits"] or r["fits"]["ok"]]
    if not usable:
        return {"part": part, "revision": mb.revision, "rows": rows, "ranking": [], "weights": WEIGHTS, "kind": "prognose",
                "note": "Keine Lage passt in den Bauraum: Teil teilen oder größeren Drucker wählen."}

    def norm(key: str) -> dict[int, float]:
        vals = [r[key] for r in usable]
        lo, hi = min(vals), max(vals)
        return {id(r): 0.0 if hi - lo < 1e-9 else (r[key] - lo) / (hi - lo) for r in usable}
    n_s, n_h, n_k = norm("ueberhang_mm2"), norm("hoehe_mm"), norm("schlankheit")
    for r in usable:
        parts = {"stuetze": n_s[id(r)], "festigkeit": r["festigkeit"]["penalty"], "stand": n_k[id(r)], "hoehe": n_h[id(r)]}
        r["score"] = round(sum(WEIGHTS[k] * v for k, v in parts.items()), 4)
        r["score_parts"] = {k: round(v, 3) for k, v in parts.items()}
        why = []
        why.append("keine Stütze nötig" if r["ueberhang_mm2"] < 1.0 else f"Überhang {r['ueberhang_mm2']:.0f} mm² braucht Stütze")
        if r["festigkeit"]["declared"]:
            why.append("; ".join(x["text"] for x in r["festigkeit"]["rows"]))
        why.append(f"Auflage {r['auflage_mm2']:.0f} mm², Höhe {r['hoehe_mm']:.1f} mm")
        r["why"] = why
    ranking = sorted(usable, key=lambda r: (r["score"], r["hoehe_mm"]))
    for r in rows:
        r.setdefault("score", None)
    return {"part": part, "revision": mb.revision, "threshold_deg": threshold_deg, "rows": rows,
            "ranking": [rows.index(r) for r in ranking], "weights": WEIGHTS, "kind": "prognose",
            "loads": [ld.model_dump(mode="json") for ld in p.loads],
            "note": "Prognose aus der Vernetzung, Festigkeit regelbasiert (Schichtrichtung gegen Lastfall, keine Simulation). "
                    "Die besten Lagen werden im Druckplan echt geschnitten."}
