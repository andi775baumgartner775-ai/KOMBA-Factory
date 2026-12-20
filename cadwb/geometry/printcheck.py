"""Schnellprüfung in Drucklage (ohne Slicing-Engine) und Druck-STL für die Engine.

Die Schnellprüfung arbeitet auf genau der Vernetzung, die die Oberfläche zeigt (gleiche Dreiecksindizes),
damit das Overlay deckungsgleich ist. Sie ist eine Prognose; die tatsächlichen Stützen und Brücken liefert
erst die Schichtberechnung der Engine. Was die Schnellprüfung nicht beurteilen kann, wird als „ungeprüft“
ausgewiesen und nie als bestanden gemeldet.
"""
from __future__ import annotations

import base64
import math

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
    "ueberhang": "Überhang unter Profilschwelle (Stütze nötig)",
    "grenzwertig": "Überhang nahe der Profilschwelle (bis +15°)",
    "bruecke": "Brücke: waagrechte Unterseite, an zwei gegenüberliegenden Seiten aufliegend",
    "zu_duenn": "Wand dünner als eine Linienbreite (Engine lässt sie weg oder füllt sie nicht)",
    "duenn": "Wand dünner als zwei Linienbreiten (nur eine Wandlinie)",
}
UNCHECKED_WALLS = {"id": "duenne_waende", "label": "Dünne Wände", "reason": "Ohne Prozessprofil keine Linienbreite bekannt (keine eigene Annahme)"}
UNCHECKED = [UNCHECKED_WALLS]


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


def _ray_thickness(wp: np.ndarray, idx: np.ndarray, maxd: float, max_samples: int = 20000) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Wanddicke an Dreiecksmittelpunkten: Strahl nach innen bis zur Gegenseite (nur bis maxd gesucht).

    Liefert (Dreiecksindex, Dicke, Treffer-Dreieck) für Dicken < maxd. Ohne externe Bibliothek: Kandidaten über
    Hüllquader des kurzen Strahls, dann Möller-Trumbore nur für diese Paare."""
    c = wp[idx]
    n = np.cross(c[:, 1] - c[:, 0], c[:, 2] - c[:, 0])
    ln = np.linalg.norm(n, axis=1)
    ok = ln > 1e-12
    nn = np.zeros_like(n)
    nn[ok] = n[ok] / ln[ok, None]
    cen = c.mean(axis=1)
    cand = np.nonzero(ok)[0]
    if len(cand) > max_samples:
        cand = cand[np.linspace(0, len(cand) - 1, max_samples).astype(np.int64)]
    tmin, tmax = c.min(axis=1), c.max(axis=1)
    res_i, res_d, res_h = [], [], []
    eps = 1e-4
    for k in range(0, len(cand), 384):
        ii = cand[k:k + 384]
        o = cen[ii] - nn[ii] * eps
        d = -nn[ii]
        e = o + d * maxd
        lo, hi = np.minimum(o, e) - 1e-6, np.maximum(o, e) + 1e-6
        m = np.all((tmin[None, :, :] <= hi[:, None, :]) & (tmax[None, :, :] >= lo[:, None, :]), axis=2)
        m[np.arange(len(ii)), ii] = False
        si, ti = np.nonzero(m)
        if not len(si):
            continue
        O, D = o[si], d[si]
        v0, v1, v2 = c[ti, 0], c[ti, 1], c[ti, 2]
        e1, e2 = v1 - v0, v2 - v0
        pv = np.cross(D, e2)
        det = np.einsum("ij,ij->i", e1, pv)
        good = np.abs(det) > 1e-14
        inv = np.zeros_like(det)
        inv[good] = 1.0 / det[good]
        tv = O - v0
        u = np.einsum("ij,ij->i", tv, pv) * inv
        qv = np.cross(tv, e1)
        v = np.einsum("ij,ij->i", D, qv) * inv
        t = np.einsum("ij,ij->i", e2, qv) * inv
        hit = good & (u >= -1e-9) & (v >= -1e-9) & (u + v <= 1 + 1e-9) & (t > 1e-6) & (t < maxd)
        if not hit.any():
            continue
        si, ti, t = si[hit], ti[hit], t[hit]
        order = np.lexsort((t, si))
        si, ti, t = si[order], ti[order], t[order]
        first = np.r_[True, si[1:] != si[:-1]]
        res_i.append(ii[si[first]]); res_d.append(t[first] + eps); res_h.append(ti[first])
    if not res_i:
        z = np.zeros(0, dtype=np.int64)
        return z, np.zeros(0), z
    return np.concatenate(res_i), np.concatenate(res_d), np.concatenate(res_h)


def _face_of(face_ranges: list[list[int]]) -> np.ndarray:
    tot = sum(r[1] for r in face_ranges)
    f = np.zeros(tot, dtype=np.int64)
    for i, (o, k) in enumerate(face_ranges):
        f[o:o + k] = i
    return f


def thin_walls(mesh: dict[str, Any], prn: np.ndarray, line_width: float) -> dict[str, Any]:
    pos = _arr(mesh["positions"], np.float32, 3).astype(np.float64)
    idx = _arr(mesh["indices"], np.uint32, 3).astype(np.int64)
    wp = pos @ prn[:3, :3].T + prn[:3, 3]
    ti, th, hit = _ray_thickness(wp, idx, 2 * line_width)
    fof = _face_of(mesh["face_ranges"])
    spots: dict[tuple[int, int], dict[str, Any]] = {}
    for t, d, h in zip(ti.tolist(), th.tolist(), hit.tolist()):
        key = tuple(sorted((int(fof[t]), int(fof[h]))))
        cur = spots.get(key)
        if cur is None or d < cur["thickness"]:
            cen = wp[idx[t]].mean(axis=0)
            spots[key] = {"faces": list(key), "thickness": round(d, 3), "point": [round(float(x), 3) for x in cen]}
    out = sorted(spots.values(), key=lambda x: x["thickness"])
    for x in out:
        x["status"] = "zu_duenn" if x["thickness"] < line_width - 1e-6 else "duenn"
    tri_zu = ti[th < line_width - 1e-6]
    tri_du = ti[th >= line_width - 1e-6]
    return {"spots": out[:50], "tri": {"zu_duenn": np.unique(tri_zu), "duenn": np.setdiff1d(np.unique(tri_du), tri_zu)},
            "min": round(float(th.min()), 3) if len(th) else None}


def find_bridges(solid_print: Any, zmin: float) -> list[dict[str, Any]]:
    """Waagrechte Unterseiten (Normale -Z, nicht auf dem Bett), deren Rand an mindestens zwei nicht
    benachbarten Kanten auf Material darunter liegt. Spannweite = kleinster Abstand solcher Kanten."""
    from build123d import Vector as B3V
    out = []
    d = 0.3
    for fi, f in enumerate(solid_print.faces()):
        try:
            if f.geom_type.name != "PLANE":
                continue
            nrm = f.normal_at()
            if nrm.Z > -0.999:
                continue
            z = f.center().Z
            if z <= zmin + BED_TOL:
                continue
            edges = list(f.outer_wire().edges())
            sup = []
            for e in edges:
                m = e.position_at(0.5)
                t = e.tangent_at(0.5)
                perp = B3V(t.Y, -t.X, 0)
                if perp.length < 1e-9:
                    continue
                perp = perp.normalized()
                a, b = m + perp * d, m - perp * d
                out_pt = a if f.distance_to(a) > f.distance_to(b) else b
                q = B3V(out_pt.X, out_pt.Y, z - d)
                if solid_print.is_inside(q):
                    sup.append(e)
            if len(edges) == 1 and sup:
                bb = f.bounding_box()
                span = min(bb.size.X, bb.size.Y)
                out.append({"face": fi, "z": round(z, 3), "span": round(float(span), 2), "art": "umlaufend gestützt",
                            "area": round(float(f.area), 2), "point": [round(float(v), 3) for v in f.center()]})
                continue
            pairs = []
            for i in range(len(sup)):
                for j in range(i + 1, len(sup)):
                    ei, ej = sup[i], sup[j]
                    vi = {(round(v.X, 4), round(v.Y, 4), round(v.Z, 4)) for v in ei.vertices()}
                    vj = {(round(v.X, 4), round(v.Y, 4), round(v.Z, 4)) for v in ej.vertices()}
                    if vi & vj:
                        continue  # benachbart: Ecke, keine Brücke
                    pairs.append(float(ei.distance_to(ej)))
            if pairs:
                out.append({"face": fi, "z": round(z, 3), "span": round(min(pairs), 2), "art": "zwei Auflager" if len(sup) == 2 else f"{len(sup)} Auflager",
                            "area": round(float(f.area), 2), "point": [round(float(v), 3) for v in f.center()]})
        except Exception:  # noqa: BLE001 - eine ungewöhnliche Fläche verhindert die übrige Prüfung nicht
            continue
    return out


def op_printcheck(model: Any, mb: ModelBuild, tess_cache: dict[Any, Any], threshold_deg: float | None,
                  limits: dict[str, Any] | None, quality: str = "normal", walls: dict[str, Any] | None = None) -> dict[str, Any]:
    parts = {}
    lw = float(walls["line_width"]) if walls and walls.get("line_width") else None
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
        # ARCH-11/E-02: das Teil in seiner Drucklage und jede Instanz mit eigener Drucklage
        targets = [(p.id, None, mb.matrices[p.id]["print"])]
        targets += [(iid, iid, inf["print"]) for iid, inf in mb.instances.items() if inf["part"] == p.id and "print" in inf]
        for key, inst, prn in targets:
            parts[key] = _check_target(p, pb, mesh, prn, inst, threshold_deg, limits, lw)
    unchecked = [] if lw else [UNCHECKED_WALLS]
    return {"revision": mb.revision, "parts": parts, "categories": CATEGORIES, "unchecked": unchecked,
            "threshold_deg": threshold_deg, "limits": limits, "walls": walls, "kind": "prognose"}


def _check_target(p: Any, pb: Any, mesh: dict[str, Any], prn: np.ndarray, inst: str | None, threshold_deg: float | None,
                  limits: dict[str, Any] | None, lw: float | None) -> dict[str, Any]:
        res = part_printcheck(mesh, prn, threshold_deg, limits)
        # Brücken (B-Rep in Drucklage): ihre Dreiecke zählen nicht mehr als Überhang
        moved = apply_matrix(pb.solid, prn)
        bridges = find_bridges(moved, res["z_min"])
        fr = mesh["face_ranges"]
        btri = np.concatenate([np.arange(fr[b["face"]][0], fr[b["face"]][0] + fr[b["face"]][1]) for b in bridges]) if bridges else np.zeros(0, dtype=np.int64)
        pos = _arr(mesh["positions"], np.float32, 3).astype(np.float64)
        idx = _arr(mesh["indices"], np.uint32, 3).astype(np.int64)
        c = (pos @ prn[:3, :3].T + prn[:3, 3])[idx]
        area = np.linalg.norm(np.cross(c[:, 1] - c[:, 0], c[:, 2] - c[:, 0]), axis=1) / 2
        def _set(cat: str, tri: np.ndarray) -> None:
            res["triangles"][cat] = _b64u32(tri)
            res["area_mm2"][cat] = round(float(area[tri].sum()), 3)
            res["count"][cat] = int(len(tri))
            res["first_z"][cat] = (round(float(c[tri][:, :, 2].min()) - res["z_min"], 3) if len(tri) else None)
        for cat in ("ueberhang", "grenzwertig"):
            if cat in res["triangles"]:
                cur = np.frombuffer(base64.b64decode(res["triangles"][cat]), dtype=np.uint32).astype(np.int64)
                _set(cat, np.setdiff1d(cur, btri))
        _set("bruecke", btri)
        res["bridges"] = bridges
        if lw:
            tw = thin_walls(mesh, prn, lw)
            _set("zu_duenn", tw["tri"]["zu_duenn"])
            _set("duenn", tw["tri"]["duenn"])
            res["thin_walls"] = {"spots": tw["spots"], "min_mm": tw["min"], "line_width": lw}
        return {"ok": True, "label": p.label if inst is None else f"{p.label or p.id} ({inst})", "part": p.id, "instance": inst,
                "print_matrix": np.asarray(prn).round(9).tolist(), **res}


def write_print_stls(model: Any, mb: ModelBuild, out_dir: Path, parts: list[str] | None) -> dict[str, Any]:
    """Je Druckteil eine STL in Drucklage für die Engine (Arbeitsordner, kein Projektexport)."""
    if mb.errors:
        raise CadError("GEOMETRY_INVALID", "Ungültige Geometrie wird nicht berechnet", hint="Prüfbericht ansehen")
    out_dir.mkdir(parents=True, exist_ok=True)
    files = []
    for i, p in enumerate(model.parts):
        if p.role != "print":
            continue
        pb = mb.parts[p.id]
        for iid, inf in mb.instances.items():  # Instanzen mit eigener Drucklage als eigene Objekte (eigene Auswahl)
            if inf["part"] != p.id or "print" not in inf or (parts is not None and iid not in parts):
                continue
            ips = apply_matrix(pb.solid, inf["print"])
            fi = out_dir / f"teil_{i:02d}_{iid}.stl"
            fi.write_bytes(stl_bytes(ips))
            lo, hi = _bbox(ips)
            files.append({"id": iid, "part": p.id, "label": f"{p.label or p.id} ({iid})", "file": fi.name, "instance": iid,
                          "bbox_min": [round(float(x), 6) for x in lo], "bbox_max": [round(float(x), 6) for x in hi],
                          "print_matrix": inf["print"].round(9).tolist()})
        if parts is not None and p.id not in parts:
            continue
        ps = apply_matrix(pb.solid, mb.matrices[p.id]["print"])
        f = out_dir / f"teil_{i:02d}.stl"
        f.write_bytes(stl_bytes(ps))
        v = verify_stl(f)
        if not (v["closed"] and v["oriented"]):
            raise CadError("GEOMETRY_INVALID", f"Druck-STL von '{p.id}' ist nicht geschlossen", ids=[p.id])
        lo, hi = _bbox(ps)
        files.append({"id": p.id, "label": p.label, "file": f.name, "bbox_min": [round(float(x), 6) for x in lo],
                      "bbox_max": [round(float(x), 6) for x in hi], "instance": None,
                      "print_matrix": mb.matrices[p.id]["print"].round(9).tolist()})
    if not files:
        raise CadError("NOT_FOUND", "Keine Druckteile ausgewählt")
    return {"revision": mb.revision, "files": files}





# ---------------------------------------------------------------- E-09 Drucklagenvergleich

ORIENTATIONS = [
    ("Wie modelliert (Unterseite −Z)", (0.0, 0.0, 0.0)),
    ("Oberseite +Z unten", (180.0, 0.0, 0.0)),
    ("Vorderseite −Y unten", (-90.0, 0.0, 0.0)),
    ("Rückseite +Y unten", (90.0, 0.0, 0.0)),
    ("Rechte Seite +X unten", (0.0, 90.0, 0.0)),
    ("Linke Seite −X unten", (0.0, -90.0, 0.0)),
]
GOALS = {
    "stuetze": "Wenig Stütze (Überhangfläche klein)",
    "hoehe": "Geringe Höhe (weniger Schichten, kürzer)",
    "auflage": "Große Auflage (Haftung, kein Kippen)",
    "festigkeit": "Last quer zu den Schichten vermeiden",
}


def compare_orientations(model: Any, mb: ModelBuild, part: str, tess_cache: dict[Any, Any], threshold_deg: float | None,
                         limits: dict[str, Any] | None, load_axis: str | None = None) -> dict[str, Any]:
    """Sechs Grundlagen plus aktuelle Drucklage nach Zielen bewerten; Zielkonflikte offen ausweisen (Prognose)."""
    from ..core.model import Pose
    from .build import pose_matrix
    p = model.part(part)
    if p.role != "print":
        raise CadError("SCHEMA_INVALID", f"'{part}' ist kein Druckteil")
    pb = mb.parts[part]
    if pb.solid is None:
        raise CadError("GEOMETRY_INVALID", "Teil ist ungültig", ids=[part])
    if threshold_deg is None:
        raise CadError("PROFILE_MISSING", "Überhangschwelle unbekannt: zuerst Druckprofil wählen", hint="Unter Drucken Profil wählen")
    tk = (pb.key, "normal")
    mesh = tess_cache.get(tk)
    if mesh is None:
        mesh = tessellate_solid(pb.solid, "normal")
        tess_cache[tk] = mesh
    cands = list(ORIENTATIONS)
    cur = tuple(float(a) for a in (p.print_pose.rotation if p.print_pose else (0, 0, 0)))
    if cur not in [r for _, r in cands]:
        cands.insert(0, ("Aktuelle Drucklage", cur))
    rows = []
    for label, rot in cands:
        m = pose_matrix(Pose(rotation=rot), mb.env)
        r = part_printcheck(mesh, m, threshold_deg, limits)
        R = m[:3, :3]
        row = {"label": label, "rotation": list(rot), "current": rot == cur,
               "ueberhang_mm2": r["area_mm2"].get("ueberhang", 0.0), "auflage_mm2": r["area_mm2"].get("auflage", 0.0),
               "hoehe_mm": round(r["print_size"][2], 3), "size": r["print_size"], "fits": r["fits"]}
        if load_axis:
            v = np.zeros(3)
            v["XYZ".index(load_axis)] = 1.0
            row["last_quer_zu_schichten"] = bool(abs(float((R @ v)[2])) > 0.7)  # Last entlang Druck-Z = über Schichtgrenzen
        rows.append(row)
    usable = [r for r in rows if not r["fits"] or r["fits"]["ok"]]
    best: dict[str, list[int]] = {}
    if usable:
        def pick(key: str, rev: bool = False) -> list[int]:
            vals = [r[key] for r in usable]
            b = max(vals) if rev else min(vals)
            tol = max(abs(b) * 0.02, 0.01)
            return [rows.index(r) for r in usable if abs(r[key] - b) <= tol]
        best["stuetze"] = pick("ueberhang_mm2")
        best["hoehe"] = pick("hoehe_mm")
        best["auflage"] = pick("auflage_mm2", True)
        if load_axis:
            ok = [rows.index(r) for r in usable if not r["last_quer_zu_schichten"]]
            best["festigkeit"] = ok
    conflicts = []
    keys = list(best)
    for i, a in enumerate(keys):
        for b in keys[i + 1:]:
            if best[a] and best[b] and not set(best[a]) & set(best[b]):
                conflicts.append({"ziele": [a, b], "text": f"{GOALS[a]} → {rows[best[a][0]]['label']}; {GOALS[b]} → {rows[best[b][0]]['label']}"})
    common = set(range(len(rows)))
    for v in best.values():
        common &= set(v)
    return {"part": part, "revision": mb.revision, "threshold_deg": threshold_deg, "rows": rows, "best": best, "goals": GOALS,
            "conflicts": conflicts, "all_goals": sorted(common), "kind": "prognose",
            "note": "Prognose aus der Vernetzung; tatsächliche Stützen und Zeit liefert die Schichtberechnung. Übernahme nur bewusst."}


# ---------------------------------------------------------------- Leitfall 1: frei beginnende Schichten

def find_islands(model: Any, mb: ModelBuild, tess_cache: dict[Any, Any], layer_z: list[float] | None = None,
                 first_layer: float | None = None, layer_height: float | None = None) -> dict[str, Any]:
    """Frei beginnende Bereiche in Drucklage: Querschnitt knapp über einer Unterseite ohne Material knapp darunter.

    Exakt am B-Rep in Drucklage (keine Engine nötig). Zuordnung zu Schritten nur, wenn deren Werkzeug den Punkt
    enthält; sonst mehrere oder keine Kandidaten (nie ein erfundenes eindeutiges Feature).
    """
    from build123d import Box as B3Box, Location as B3Loc, Vector as B3V
    from .build import apply_matrix
    eps, slab = 0.05, 0.02
    out = []
    for p in model.parts:
        if p.role != "print":
            continue
        pb = mb.parts[p.id]
        if pb.solid is None:
            continue
        prn = mb.matrices[p.id]["print"]
        moved = apply_matrix(pb.solid, prn)
        lo, hi = _bbox(moved)
        tk = (pb.key, "normal")
        mesh = tess_cache.get(tk)
        if mesh is None:
            mesh = tessellate_solid(pb.solid, "normal")
            tess_cache[tk] = mesh
        pos = _arr(mesh["positions"], np.float32, 3).astype(np.float64)
        idx = _arr(mesh["indices"], np.uint32, 3).astype(np.int64)
        wp = pos @ prn[:3, :3].T + prn[:3, 3]
        c = wp[idx]
        n = np.cross(c[:, 1] - c[:, 0], c[:, 2] - c[:, 0])
        nz = n[:, 2] / np.maximum(np.linalg.norm(n, axis=1), 1e-12)
        zmin = float(wp[:, 2].min())
        down = (nz < -1e-6) & (c[:, :, 2].max(axis=1) > zmin + BED_TOL)
        cand = sorted({round(float(z), 3) for z in c[down][:, :, 2].min(axis=1)})[:60]
        big = float(max(hi[0] - lo[0], hi[1] - lo[1])) + 20
        cx, cy = float(lo[0] + hi[0]) / 2, float(lo[1] + hi[1]) / 2

        def section(z: float) -> list[Any]:
            s = moved & B3Box(big, big, slab).moved(B3Loc((cx, cy, z)))
            return list(s.solids()) if s is not None else []
        inv = np.linalg.inv(prn)
        seen: list[tuple[float, float, float]] = []
        for z0 in cand:
            up, lowr = section(z0 + eps), section(z0 - eps)
            for u in up:
                sh = u.moved(B3Loc((0, 0, -2 * eps)))
                if any((sh & L).volume > 1e-9 for L in lowr):
                    continue
                ct = u.center()
                key = (round(ct.X, 1), round(ct.Y, 1), round(z0, 2))
                if key in seen:
                    continue
                seen.append(key)
                ub = u.bounding_box()
                area = round(float(u.volume) / slab, 2)
                pp = np.array([ct.X, ct.Y, z0 + eps, 1.0])
                local = (inv @ pp)[:3]
                asm = (mb.matrices[p.id]["assembly"] @ np.array([*local, 1.0]))[:3]
                feats = []
                for fid, (tool, mode) in pb.tools.items():
                    if mode in ("add", "start"):
                        try:
                            if tool.is_inside(B3V(*map(float, local))):
                                feats.append(fid)
                        except Exception:  # noqa: BLE001
                            pass
                feats = [f.id for f in p.features if f.id in feats and not f.suppressed]
                if layer_z:
                    li = next((i for i, lz in enumerate(layer_z) if lz > z0 + 1e-6), None)
                    lsrc = "Engine-Schichten"
                elif first_layer and layer_height:
                    li = 0 if z0 < first_layer else int(math.floor((z0 - first_layer) / layer_height + 1e-9)) + 1
                    lsrc = f"aus Profil (erste Schicht {first_layer:g} mm, Schicht {layer_height:g} mm)"
                else:
                    li, lsrc = None, "Schichthöhe unbekannt (kein Profil)"
                out.append({
                    "part": p.id, "label": p.label, "kind": "insel", "z": round(z0, 3), "layer": None if li is None else li + 1,
                    "layer_source": lsrc, "area_mm2": area,
                    "bbox_print": [[round(ub.min.X, 3), round(ub.min.Y, 3)], [round(ub.max.X, 3), round(ub.max.Y, 3)]],
                    "print_point": [round(float(ct.X), 3), round(float(ct.Y), 3), round(z0, 3)],
                    "local_point": [round(float(x), 3) for x in local],
                    "assembly_point": [round(float(x), 3) for x in asm],
                    "features": feats,
                    "assignment": "eindeutig" if len(feats) == 1 else ("mehrdeutig" if feats else "keine (Bereich zeigen)"),
                    "cause": f"Schicht beginnt bei z = {z0:g} mm ohne Material darunter ({area:g} mm²): ohne Stütze wird frei in die Luft gedruckt",
                    "certainty": "berechnet am Volumenmodell in Drucklage (sicher); Zuordnung zur Engine-Schicht über die Höhe",
                })
    out.sort(key=lambda f: (f["part"], f["z"]))
    return {"revision": mb.revision, "findings": out, "kind": "befund"}
