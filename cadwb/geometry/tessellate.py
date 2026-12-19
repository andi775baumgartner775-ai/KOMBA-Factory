"""Anzeigemesh je Teil mit Zuordnung Dreiecksbereich -> Flaeche und Kantenzug -> Kante.

Die IDs (Index in faces()/edges()/vertices()) sind fluechtig und gelten nur fuer diesen Build.
"""
from __future__ import annotations

import base64
from typing import Any

import numpy as np
from build123d import GeomType

QUALITY = {"preview": (0.2, 0.5), "normal": (0.05, 0.15)}


def _b64(a: np.ndarray) -> str:
    return base64.b64encode(np.ascontiguousarray(a).tobytes()).decode("ascii")


def tessellate_solid(solid: Any, quality: str = "normal") -> dict[str, Any]:
    tol, ang = QUALITY.get(quality, QUALITY["normal"])
    positions: list[np.ndarray] = []
    normals: list[np.ndarray] = []
    indices: list[np.ndarray] = []
    face_ranges: list[list[int]] = []
    face_meta: list[dict[str, Any]] = []
    voff = 0
    toff = 0
    for fi, f in enumerate(solid.faces()):
        verts, tris = f.tessellate(tol, ang)
        v = np.array([[p.X, p.Y, p.Z] for p in verts], dtype=np.float64)
        t = np.array(tris, dtype=np.int64).reshape(-1, 3)
        if len(t) == 0:
            face_ranges.append([toff, 0])
            face_meta.append({"type": f.geom_type.name.lower()})
            continue
        # glatte Normalen innerhalb einer Flaeche, harte Kanten zwischen Flaechen
        n = np.zeros_like(v)
        tn = np.cross(v[t[:, 1]] - v[t[:, 0]], v[t[:, 2]] - v[t[:, 0]])
        for k in range(3):
            np.add.at(n, t[:, k], tn)
        ln = np.linalg.norm(n, axis=1, keepdims=True)
        ln[ln == 0] = 1
        n = n / ln
        positions.append(v)
        normals.append(n)
        indices.append(t + voff)
        face_ranges.append([toff, len(t)])
        meta: dict[str, Any] = {"type": f.geom_type.name.lower()}
        if f.geom_type == GeomType.PLANE:
            nn = f.normal_at()
            meta["normal"] = [round(nn.X, 9), round(nn.Y, 9), round(nn.Z, 9)]
        face_meta.append(meta)
        voff += len(v)
        toff += len(t)
    pos = np.concatenate(positions).astype(np.float32) if positions else np.zeros((0, 3), np.float32)
    nor = np.concatenate(normals).astype(np.float32) if normals else np.zeros((0, 3), np.float32)
    idx = np.concatenate(indices).astype(np.uint32) if indices else np.zeros((0, 3), np.uint32)

    seg_points: list[np.ndarray] = []
    edge_ranges: list[list[int]] = []
    edge_meta: list[dict[str, Any]] = []
    soff = 0
    for e in solid.edges():
        if e.geom_type == GeomType.LINE:
            pts = [e.position_at(0), e.position_at(1)]
        else:
            n = max(8, min(96, int(e.length / 0.5)))
            pts = e.positions([i / n for i in range(n + 1)])
        a = np.array([[p.X, p.Y, p.Z] for p in pts], dtype=np.float32)
        segs = np.repeat(a, 2, axis=0)[1:-1]  # Polylinie -> Segmentpaare
        seg_points.append(segs)
        edge_ranges.append([soff, len(segs) // 2])
        m: dict[str, Any] = {"type": e.geom_type.name.lower(), "length": round(e.length, 6)}
        if e.geom_type == GeomType.CIRCLE:
            m["radius"] = round(e.radius, 6)
        edge_meta.append(m)
        soff += len(segs) // 2
    segs = np.concatenate(seg_points).astype(np.float32) if seg_points else np.zeros((0, 3), np.float32)
    verts = np.array([[v.X, v.Y, v.Z] for v in solid.vertices()], dtype=np.float32).reshape(-1, 3)
    return {
        "positions": _b64(pos), "normals": _b64(nor), "indices": _b64(idx),
        "face_ranges": face_ranges, "face_meta": face_meta,
        "edge_segments": _b64(segs), "edge_ranges": edge_ranges, "edge_meta": edge_meta,
        "vertices": _b64(verts),
        "counts": {"triangles": int(len(idx)), "faces": len(face_ranges), "edges": len(edge_ranges),
                   "vertices": int(len(verts))},
        "quality": quality,
    }
