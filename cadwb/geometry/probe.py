"""Leitfall 3 – klemmende Führung: Befundanalyse an einer Bewegungsstellung und gezielter Probekörper.

Die Analyse trennt *berechnete* Ursachen (Kollision, Spiel unter der Toleranzgrenze, Engstelle) von
*vermuteten* (Reibung, Maßabweichung des Drucks, Schichtkanten), die erst eine Messung bestätigen kann.
Der Probekörper schneidet nur den fraglichen Bereich aus beiden beteiligten Teilen aus und legt ihn in die
Drucklage des jeweiligen Teils, damit Schichtrichtung und Spiel dem echten Teil entsprechen.
"""
from __future__ import annotations

import math
from pathlib import Path
from typing import Any

import numpy as np

from ..core.errors import CadError
from .assembly import AXES, analyze_motion
from .checks import COLLISION_EPS
from .build import _bbox, apply_matrix

SLIDE_FIT_MIN = 0.2   # mm je Seite: Richtwert für gedruckte Gleitpassungen (mit Spieltest-Prüfsatz kalibrierbar)
PROBE_MIN, PROBE_MAX = 6.0, 40.0


def _frame(r: dict[str, Any], q: float, phase: str | None) -> dict[str, Any]:
    cands = [f for f in r["frames"] if phase is None or f["phase"] == phase] or r["frames"]
    return min(cands, key=lambda f: abs(f["q"] - q))


def _layer_direction(axis_world: np.ndarray, m_asm: np.ndarray, m_print: np.ndarray) -> dict[str, Any]:
    local = m_asm[:3, :3].T @ axis_world
    in_print = m_print[:3, :3] @ local
    in_print = in_print / (np.linalg.norm(in_print) or 1.0)
    ang = math.degrees(math.acos(min(1.0, abs(float(in_print[2])))))  # 0° = parallel zu Z (quer zu den Schichten)
    if ang < 25:
        verdict, text = "quer", "Gleitrichtung quer zu den Schichten: Gleiten über Schichtkanten (Treppenstufen), erhöhte Reibung möglich"
    elif ang > 65:
        verdict, text = "eben", "Gleitrichtung in der Schichtebene: Gleiten entlang der Bahnen, günstig"
    else:
        verdict, text = "schraeg", "Gleitrichtung schräg zu den Schichten: Treppenstufen in Gleitrichtung möglich"
    return {"axis_print": [round(float(x), 6) for x in in_print], "angle_to_layers_deg": round(90 - ang, 3), "verdict": verdict, "text": text}


def analyze_finding(model: Any, env: Any, mb: Any, motion: str, part: str, q: float, phase: str | None,
                    tol_min: float = SLIDE_FIT_MIN, tol_source: str = "Richtwert FDM-Gleitpassung") -> dict[str, Any]:
    r = analyze_motion(model, env, mb, motion, None)
    if part not in r["moving"] and not any(part in p for p in r["pairs"]):
        raise CadError("NOT_FOUND", f"Teil '{part}' ist an der Bewegung '{motion}' nicht beteiligt", ids=[part, motion])
    f = _frame(r, q, phase)
    contact = {tuple(sorted(p)) for p in r["contact_pairs"]}
    mine = [e for e in f["pairs"] if part in (e["a"], e["b"])]
    if not mine:
        raise CadError("NOT_FOUND", f"Für '{part}' gibt es an dieser Stellung kein prüfbares Paar", ids=[part])
    free = [e for e in mine if tuple(sorted((e["a"], e["b"]))) not in contact] or mine
    worst = min(free, key=lambda e: (-(e["overlap"] or 0), e["distance"]))
    pair = (worst["a"], worst["b"])
    idxs = [i for i, p in enumerate(r["pairs"]) if part in p and tuple(sorted(p)) not in contact] \
        or [i for i, p in enumerate(r["pairs"]) if part in p]
    smin, at, spair = min(((fr["pairs"][i]["distance"], fr, r["pairs"][i]) for fr in r["frames"] for i in idxs), key=lambda t: t[0])
    collision = (worst["overlap"] or 0) > COLLISION_EPS or worst["overlap"] is None
    if collision:
        kind, text = "berechnet", f"Kollision an dieser Stellung: {pair[0]} und {pair[1]} überschneiden sich ({worst['overlap']} mm³)"
    elif worst["distance"] < tol_min:
        kind, text = "berechnet", (f"Spiel {worst['distance']:.3f} mm zwischen {pair[0]} und {pair[1]} liegt unter der "
                                   f"Toleranzgrenze {tol_min:.2f} mm ({tol_source})")
    else:
        kind, text = "vermutet", (f"Geometrisch frei: Spiel {worst['distance']:.3f} mm ≥ Toleranzgrenze {tol_min:.2f} mm. "
                                  "Klemmen nicht aus der Geometrie erklärbar – Reibung, Maßabweichung oder Schichtkanten vermutet; nur Messung bestätigt")
    j = next(x for x in model.assembly.joints if x.id == r["joint"])
    layer = None
    mover = part if part in r["moving"] else next((x for x in pair if x in r["moving"]), None)
    if j.type == "prismatic" and mover and mover in mb.matrices:
        layer = _layer_direction(np.array(AXES[j.axis], dtype=float), np.asarray(mb.matrices[mover]["assembly"], dtype=float),
                                 np.asarray(mb.matrices[mover]["print"], dtype=float))
        layer["part"] = mover
    return {
        "motion": r["motion"], "joint": r["joint"], "unit": r["unit"],
        "position": {"index": f["index"], "q": f["q"], "phase": f["phase"]},
        "pair": list(pair), "clearance_mm": worst["distance"], "overlap_mm3": worst["overlap"], "collision": collision,
        "p1": worst["p1"], "p2": worst["p2"],
        "stroke_min": {"clearance_mm": smin, "q": at["q"], "phase": at["phase"], "pair": list(spair)},
        "narrow": r["narrow"], "contact_pairs": r["contact_pairs"],
        "tolerance": {"min_mm": tol_min, "source": tol_source},
        "layer": layer, "cause_kind": kind, "cause": text,
        "method": r["method"],
    }


def probe_bodies(model: Any, env: Any, mb: Any, motion: str, q: float, phase: str | None, parts: list[str],
                 center: list[float], size: float) -> list[dict[str, Any]]:
    """Ausschnitt um `center` (Weltlage an der Stellung) aus jedem Teil, in dessen Drucklage."""
    from build123d import Box, Pos
    size = float(min(PROBE_MAX, max(PROBE_MIN, size)))
    r = analyze_motion(model, env, mb, motion, None)
    f = _frame(r, q, phase)
    cube = Pos(*[float(c) for c in center]) * Box(size, size, size)
    out = []
    for pid in parts:
        pb = mb.parts.get(pid)
        if pb is None or pb.solid is None:
            raise CadError("NOT_FOUND", f"Teil '{pid}' hat keinen gültigen Körper", ids=[pid])
        m_world = np.asarray(f["matrices"].get(pid) or mb.matrices[pid]["assembly"], dtype=float)
        world = apply_matrix(pb.solid, m_world)
        cut = world & cube
        sol = list(cut.solids()) if hasattr(cut, "solids") else []
        if not sol or sum(s.volume for s in sol) < 1e-3:
            raise CadError("PROBE_EMPTY", f"Im gewählten Bereich liegt nichts von '{pid}'", ids=[pid], hint="Bereich vergrößern")
        m_print = np.asarray(mb.matrices[pid]["print"], dtype=float)
        to_print = m_print @ np.linalg.inv(m_world)
        piece = apply_matrix(cut, to_print)
        lo, hi = _bbox(piece)
        piece = apply_matrix(piece, np.array([[1, 0, 0, -lo[0]], [0, 1, 0, -lo[1]], [0, 0, 1, -lo[2]], [0, 0, 0, 1]], dtype=float))
        out.append({"part": pid, "solid": piece, "size": [round(float(x), 4) for x in hi - lo],
                    "volume": round(float(sum(s.volume for s in sol)), 4)})
    return out


def export_probe(out_dir: Path, revision: str, bodies: list[dict[str, Any]], info: dict[str, Any], root: Path | None = None) -> dict[str, Any]:
    from .export import _open_out_dir, _Run
    out_dir = _open_out_dir(out_dir)
    run = _Run(out_dir, root)
    table = []
    try:
        for b in bodies:
            name = f"probe_{b['part']}.stl"
            v = run.stl(b["solid"], name, f"Probekörper '{b['part']}'")
            table.append({"file": name, "part": b["part"], "size": b["size"], "volume": b["volume"], "stl": v})
        manifest = {"model_revision": revision, "kind": "probekoerper", "units": "mm", "bodies": table, **info,
                    "note": "Nur der fragliche Bereich, je Teil in dessen Drucklage. Messwerte beim Befund eintragen."}
        run.json(manifest, "manifest.json")
    except BaseException:
        run.rollback()
        raise
    manifest["dir"] = out_dir.name
    return manifest
