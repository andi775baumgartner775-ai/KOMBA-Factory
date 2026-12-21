"""Bounded mesh estimates, independent of named design parameters. No print approval."""

from math import sqrt

import numpy as np

from ..core.errors import CadError
from .build import apply_matrix


def wall_samples(tri, normals):
    # Cast rays from triangle centroids along inward normals. The first exit
    # estimates local thickness, including the walls of hollow bodies.
    budget = min(256, len(tri), 3000000 // len(tri))
    if not budget:
        return []
    chosen = np.linspace(0, len(tri) - 1, budget, dtype=int)
    a = tri[:, 0]
    u, v = tri[:, 1] - a, tri[:, 2] - a
    hits = []
    for i in chosen:
        point = tri[i].mean(axis=0)
        ray = -normals[i]
        h = np.cross(ray, v)
        det = np.einsum("ij,ij->i", u, h)
        mask = det < -1e-10
        s = point - a[mask]
        q = np.cross(s, u[mask])
        b = np.einsum("ij,ij->i", s, h[mask]) / det[mask]
        c = (q @ ray) / det[mask]
        t = np.einsum("ij,ij->i", v[mask], q) / det[mask]
        valid = (t > 1e-6) & (b >= -1e-8) & (c >= -1e-8) & (b + c <= 1 + 1e-8)
        if valid.any():
            hits.append((float(t[valid].min()), point.tolist()))
    return hits


def analyze(model, mb):
    if mb.errors:
        raise CadError("GEOMETRY_INVALID", "Geometrie vor der Druckanalyse korrigieren")
    parts = {}
    for p in model.parts:
        if p.role != "print":
            continue
        shape = apply_matrix(mb.parts[p.id].solid, mb.matrices[p.id]["print"])
        points, indices = shape.tessellate(0.05, 0.15)
        tri = np.asarray([list(v) for v in points])[np.asarray(indices, dtype=int)]
        cross = np.cross(tri[:, 1] - tri[:, 0], tri[:, 2] - tri[:, 0])
        lengths = np.linalg.norm(cross, axis=1)
        keep = lengths > 1e-10
        tri = tri[keep]
        if not len(tri):
            raise CadError("GEOMETRY_INVALID", "Keine auswertbaren Dreiecke")
        normals = cross[keep] / lengths[keep, None]
        areas = lengths[keep] / 2
        samples = wall_samples(tri, normals)
        poses = []
        for axis, rot in enumerate(
            [[[0, -90, 0], [0, 90, 0]], [[90, 0, 0], [-90, 0, 0]], [[0, 0, 0], [180, 0, 0]]]
        ):
            for j, sign in enumerate([1, -1]):
                z = sign * tri[:, :, axis]
                on_bed = (z.max(axis=1) - z.min()) < 0.01
                down = sign * normals[:, axis] < -1 / sqrt(2) - 1e-6
                poses.append(
                    {
                        "rotation_delta": rot[j],
                        "height_mm": round(float(np.ptp(z)), 3),
                        "overhang_mm2": round(float(areas[down & ~on_bed].sum()), 3),
                        "contact_mm2": round(float(areas[down & on_bed].sum()), 3),
                    }
                )
        ranked = sorted(
            poses, key=lambda r: (r["contact_mm2"] == 0, r["overhang_mm2"], -r["contact_mm2"], r["height_mm"])
        )
        wall, at = min(samples, key=lambda s: s[0]) if samples else (None, None)
        limit = model.settings.min_wall
        parts[p.id] = {
            "min_sample_mm": round(wall, 4) if wall is not None else None,
            "at": at,
            "samples": len(samples),
            "below_limit": bool(wall < limit) if limit and wall is not None else None,
            "current": poses[4],
            "orientations": ranked,
        }
    if not parts:
        raise CadError("CHECK_FAILED", "Keine Druckteile")
    return {
        "revision": mb.revision,
        "parts": parts,
        "note": "Netzstichproben in Drucklage. Überhänge über 45° ohne Bodenfläche. Drehungen relativ zur Drucklage. Kein Festigkeits-, Bauraum- oder Drucknachweis.",
    }
