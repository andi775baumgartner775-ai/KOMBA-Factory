"""C-10: parametrische Rekonstruktion aus Dreiecksnetzen (STL/3MF).

Verfahren (nachvollziehbar, ohne Heuristik-Blackbox):
1. Hauptachse suchen: Anteil der Netzfläche, deren Normalen parallel (Deckflächen) oder senkrecht (Wände) zu X, Y oder Z stehen.
2. Höhenstufen = Lagen der Deckflächen entlang der Achse. Zwischen zwei Stufen ist ein 2,5D-Körper ein Prisma.
3. Je Stufe Schnitt in der Mitte → geschlossene Konturen; Kreise (Vertices auf gleichem Radius) werden als Kreis erkannt,
   sonst Linienzug mit zusammengelegten kollinearen Punkten. Gleiche Kreisdurchmesser → Bohrbild.
4. Ergebnis: Teil mit Skizzen-Extrusionen (erste Stufe `extrude`, weitere `add_extrude`), Maße als Zahlen in den Skizzen.
5. Restnetz = symmetrische Differenz Netzkörper ↔ Rekonstruktion; Abweichung an Stichproben der Netzoberfläche.
"""
from __future__ import annotations

import math
from typing import Any

import numpy as np

from ..core.errors import CadError

AXES = {"Z": (2, "XY", (0, 1)), "Y": (1, "XZ", (0, 2)), "X": (0, "YZ", (1, 2))}
PAR, PERP = 0.9995, 0.0005
MAX_TRIS = 60000
MAX_LEVELS = 40
LIMITS = ["Rekonstruiert werden 2,5D-Körper entlang einer Hauptachse (Stufen, Durchbrüche, Bohrungen, Taschen von oben/unten)",
          "Schrägen, Fasen, Rundungen quer zur Achse und Freiformflächen bleiben im Restnetz und werden als Abweichung ausgewiesen",
          "Kreise werden aus der Facettierung geschätzt (mittlerer Eckenabstand); Bögen in Konturen bleiben Linienzüge",
          "Maße sind Zahlen in der Skizze, keine benannten Parameter – Parameter bei Bedarf danach zuweisen"]


def _r(x: float) -> float:
    return float(round(x, 4))


def _axis(v: np.ndarray, t: np.ndarray, tol: float = 1e-3) -> tuple[str, float, np.ndarray, np.ndarray]:
    """Achse mit dem größten 2,5D-Flächenanteil; bei Gleichstand die mit den wenigsten Höhenstufen (einfachste Beschreibung)."""
    tri = v[t]
    n = np.cross(tri[:, 1] - tri[:, 0], tri[:, 2] - tri[:, 0])
    ln = np.linalg.norm(n, axis=1)
    ok = ln > 1e-12
    area = ln / 2
    nn = np.zeros_like(n)
    nn[ok] = n[ok] / ln[ok, None]
    tot = float(area.sum())
    cand = []
    for name, (ax, _, _) in AXES.items():
        c = np.abs(nn[:, ax])
        share = float(area[(c > PAR) | (c < PERP)].sum()) / tot
        caps = v[t[c > PAR]][:, :, ax].mean(axis=1) if (c > PAR).any() else np.array([])
        lv = len(np.unique(np.round(caps / tol))) if len(caps) else 99
        cand.append((-round(share, 6), lv, "ZYX".index(name), name, share))
    cand.sort()
    return cand[0][3], cand[0][4], nn, area


def _levels(v: np.ndarray, t: np.ndarray, nn: np.ndarray, area: np.ndarray, ax: int, tol: float) -> list[float]:
    caps = np.abs(nn[:, ax]) > PAR
    zs = sorted(float(z) for z in v[t[caps]][:, :, ax].mean(axis=1))
    zs += [float(v[:, ax].min()), float(v[:, ax].max())]
    zs.sort()
    out: list[float] = []
    for z in zs:
        if not out or z - out[-1] > tol:
            out.append(z)
    if len(out) - 1 > MAX_LEVELS:
        raise CadError("TOO_LARGE", f"{len(out) - 1} Höhenstufen (Grenze {MAX_LEVELS}): Körper ist kein 2,5D-Teil",
                       hint="Netz bleibt als Importkörper nutzbar")
    return out


def _section(v: np.ndarray, t: np.ndarray, ax: int, uv: tuple[int, int], h: float) -> list[np.ndarray]:
    """Schnittkonturen des Netzes in Höhe h (Ebene senkrecht zur Achse), als geschlossene Punktfolgen (u, v)."""
    tri = v[t]
    d = tri[:, :, ax] - h
    segs: list[tuple[np.ndarray, np.ndarray]] = []
    for k in np.nonzero((d.min(axis=1) < 0) & (d.max(axis=1) > 0))[0]:
        pts = []
        for i, j in ((0, 1), (1, 2), (2, 0)):
            if (d[k, i] < 0) != (d[k, j] < 0):
                s = d[k, i] / (d[k, i] - d[k, j])
                p = tri[k, i] + s * (tri[k, j] - tri[k, i])
                pts.append(np.array([p[uv[0]], p[uv[1]]]))
        if len(pts) == 2:
            segs.append((pts[0], pts[1]))
    key = lambda p: (round(float(p[0]), 5), round(float(p[1]), 5))  # noqa: E731
    adj: dict[tuple[float, float], list[int]] = {}
    for i, (a, b) in enumerate(segs):
        adj.setdefault(key(a), []).append(i)
        adj.setdefault(key(b), []).append(i)
    used = [False] * len(segs)
    loops: list[np.ndarray] = []
    for i0 in range(len(segs)):
        if used[i0]:
            continue
        used[i0] = True
        a, b = segs[i0]
        loop = [a, b]
        cur = b
        for _ in range(len(segs)):
            nxt = next((j for j in adj.get(key(cur), []) if not used[j]), None)
            if nxt is None:
                break
            used[nxt] = True
            p, q = segs[nxt]
            cur = q if key(p) == key(cur) else p
            if key(cur) == key(loop[0]):
                break
            loop.append(cur)
        if len(loop) >= 3:
            loops.append(np.array(loop))
    return loops


def _area(p: np.ndarray) -> float:
    x, y = p[:, 0], p[:, 1]
    return 0.5 * float(np.dot(x, np.roll(y, -1)) - np.dot(y, np.roll(x, -1)))


def _simplify(p: np.ndarray, tol: float) -> np.ndarray:
    keep = []
    n = len(p)
    for i in range(n):
        a, b, c = p[i - 1], p[i], p[(i + 1) % n]
        ab, bc = b - a, c - b
        cross = abs(ab[0] * bc[1] - ab[1] * bc[0])
        if cross / max(np.linalg.norm(ab) + np.linalg.norm(bc), 1e-12) > tol * 0.1 or np.dot(ab, bc) < 0:
            keep.append(b)
    return np.array(keep) if len(keep) >= 3 else p


def _loop_entities(p: np.ndarray, prefix: str, tol: float) -> tuple[list[dict[str, Any]], dict[str, Any] | None]:
    c = p.mean(axis=0)
    rr = np.linalg.norm(p - c, axis=1)
    if len(p) >= 8 and rr.mean() > 0 and rr.std() / rr.mean() < 0.01:
        # Facettenkreis: Fläche des Polygons = Fläche des Kreises mit gleichem Umfang nähert schlecht → Eckenradius nehmen
        circ = {"id": f"{prefix}k", "type": "circle", "center": [_r(c[0]), _r(c[1])], "r": _r(float(rr.mean()))}
        return [circ], circ
    q = _simplify(p, tol)
    ents = []
    for i in range(len(q)):
        a, b = q[i], q[(i + 1) % len(q)]
        ents.append({"id": f"{prefix}l{i + 1}", "type": "line", "p1": [_r(a[0]), _r(a[1])], "p2": [_r(b[0]), _r(b[1])]})
    return ents, None


def reconstruct(v: np.ndarray, t: np.ndarray, part_id: str = "rekonstruktion", label: str = "Rekonstruktion",
                tol: float = 0.01, samples: int = 400, residual_mesh: bool = True) -> dict[str, Any]:
    from .build import _bbox
    from .importers import mesh_solid
    if len(t) > MAX_TRIS:
        raise CadError("TOO_LARGE", f"{len(t)} Dreiecke (Grenze {MAX_TRIS} für die Rekonstruktion)")
    name, share, nn, area = _axis(v, t, max(tol, 1e-3))
    ax, plane, uv = AXES[name]
    levels = _levels(v, t, nn, area, ax, max(tol, 1e-3))
    feats: list[dict[str, Any]] = []
    patterns: dict[float, list[list[float]]] = {}
    notes: list[str] = []
    for i in range(len(levels) - 1):
        z0, z1 = levels[i], levels[i + 1]
        loops = _section(v, t, ax, uv, (z0 + z1) / 2)
        if not loops:
            continue  # Lücke zwischen getrennten Bereichen
        ents: list[dict[str, Any]] = []
        for j, lp in enumerate(sorted(loops, key=lambda p: -abs(_area(p)))):
            e, circ = _loop_entities(lp, f"s{i + 1}c{j + 1}", tol)
            ents += e
            if circ is not None and j > 0:
                patterns.setdefault(round(circ["r"] * 2, 3), []).append(circ["center"])
        feats.append({"id": f"stufe{i + 1}", "op": "extrude" if not feats else "add_extrude", "label": f"Stufe {i + 1} ({_r(z1 - z0)} mm)",
                      "sketch": {"plane": {"base": plane, "offset": _r(z0)}, "entities": ents}, "distance": _r(z1 - z0)})
    if not feats:
        raise CadError("IMPORT_INVALID", "Keine geschlossenen Schnittkonturen gefunden")
    part = {"id": part_id, "label": label, "features": feats}
    # Aufbau und Vergleich
    from ..core.model import parse_model
    from ..core.validate import validate_semantics
    from .build import build_model
    m = parse_model({"schema_version": 1, "units": "mm", "parameters": {}, "parts": [part]})
    pb = build_model(m, "rekonstruktion", validate_semantics(m)).parts[part_id]
    if pb.solid is None:
        raise CadError("IMPORT_INVALID", "Rekonstruktion lässt sich nicht aufbauen: " + "; ".join(e["message"] for e in (pb.error or [])))
    rec = pb.solid
    src = mesh_solid(v, t)
    # Abweichung: Abstand von Stichproben der Netzoberfläche zur Rekonstruktion
    from build123d import Vector
    tri = v[t]
    cent = tri.mean(axis=1)
    rng = np.random.default_rng(0)
    idx = rng.choice(len(cent), size=min(samples, len(cent)), replace=False)
    pts = np.vstack([cent[idx], v[rng.choice(len(v), size=min(samples // 2, len(v)), replace=False)]])
    shell = rec.shells()[0] if len(rec.shells()) == 1 else rec
    dist_a = np.array([float(shell.distance_to(Vector(*p))) for p in pts])
    vol_src, vol_rec = float(src.volume), float(rec.volume)
    missing = excess = None
    if dist_a.max() < 0.05 and abs(vol_src - vol_rec) <= 1e-3 * vol_src:
        # deckungsgleich bis auf Facettierung: Restnetz aus der Volumendifferenz (Boolean gegen tausende Facetten wäre teuer)
        vm, ve = max(0.0, vol_src - vol_rec), max(0.0, vol_rec - vol_src)
        residual_basis = "Volumendifferenz (Abweichung < 0,05 mm überall an den Stichproben)"
    else:
        residual_basis = "Boolean Netzkörper ↔ Rekonstruktion"
        try:
            missing = src.cut(rec)
            excess = rec.cut(src)
            vm, ve = float(missing.volume), float(excess.volume)
        except Exception:  # noqa: BLE001
            missing = excess = None
            vm = ve = float("nan")
            notes.append("Restnetz-Volumen nicht berechenbar (Boolean fehlgeschlagen)")
    lo, hi = _bbox(rec)
    lo2, hi2 = _bbox(src)
    residual_share = (vm + ve) / vol_src if vol_src > 0 and vm == vm else None
    status = "exakt" if (residual_share is not None and residual_share < 1e-6 and dist_a.max() < 1e-3) else \
        "angenähert" if (residual_share is not None and residual_share < 0.02) else "teilweise"
    if status != "exakt":
        notes.append(f"Restnetz: {vm:.2f} mm³ fehlen in der Rekonstruktion, {ve:.2f} mm³ zu viel"
                     if vm == vm else "Restnetz nicht bestimmbar")
    if share < 0.999:
        notes.append(f"Nur {share * 100:.1f} % der Netzfläche liegen parallel/senkrecht zur Achse {name}: Schrägen/Rundungen im Restnetz")
    out: dict[str, Any] = {
        "status": status, "axis": name, "plane": plane, "prismatic_share": round(share, 6), "levels": [_r(z) for z in levels],
        "part": part, "features": len(feats), "entities": sum(len(f["sketch"]["entities"]) for f in feats),
        "hole_patterns": [{"diameter": d, "count": len(cs), "centers": cs} for d, cs in sorted(patterns.items()) if len(cs) >= 2],
        "volume": {"mesh": round(vol_src, 4), "reconstruction": round(vol_rec, 4)},
        "residual": {"missing": round(vm, 4) if vm == vm else None, "excess": round(ve, 4) if ve == ve else None,
                     "share": round(residual_share, 6) if residual_share is not None else None, "basis": residual_basis},
        "deviation": {"max": round(float(dist_a.max()), 4), "mean": round(float(dist_a.mean()), 4), "samples": int(len(dist_a)),
                      "bbox_delta": round(float(max(np.abs(lo - lo2).max(), np.abs(hi - hi2).max())), 4)},
        "notes": notes, "limits": LIMITS,
        "method": "Hauptachse aus Flächennormalen, Höhenstufen aus Deckflächen, Schnittkonturen je Stufe → Skizzen-Extrusionen; "
                  "Restnetz = Netzkörper ↔ Rekonstruktion (Boolean), Abweichung = Abstand von Netz-Stichproben zur Rekonstruktion; "
                  "exakt: Abweichung < 0,001 mm und Restnetz < 0,0001 % · angenähert: Restnetz < 2 % · sonst teilweise"}
    if residual_mesh and missing is not None and (vm > 1e-6 or ve > 1e-6):
        from .tessellate import tessellate_solid
        try:
            res = missing.fuse(excess) if vm > 1e-6 and ve > 1e-6 else (missing if vm > 1e-6 else excess)
            out["residual_mesh"] = tessellate_solid(res, "preview")
        except Exception:  # noqa: BLE001
            notes.append("Restnetz-Darstellung nicht möglich")
    return out


def reconstruct_bytes(b: bytes, fmt: str, **kw: Any) -> dict[str, Any]:
    from .importers import parse_3mf, parse_stl
    if fmt not in ("stl", "3mf"):
        raise CadError("SCHEMA_INVALID", "Rekonstruktion aus Netzen: STL oder 3MF (DXF wird direkt als Skizze übernommen)")
    v, t = parse_stl(b) if fmt == "stl" else parse_3mf(b)
    return reconstruct(v, t, **kw)
