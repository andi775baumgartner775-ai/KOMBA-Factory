"""Bild des Modells für Agenten: offline gerendert, ohne GPU, ohne Fremdbibliothek (NumPy + zlib).

Orthografische Projektion mit Z-Puffer, flach schattiert, CAD-Kanten aus Normalen-/Teilwechseln, optionaler
Schnitt mit farbiger Schnittfläche (Rückseiten-Trick an geschlossenen Körpern), Maßstabsbalken und Achsenkreuz.
Mehrere Ansichten werden zu einem Raster zusammengesetzt. Das Bild ist eine Darstellung, kein Messwert: Maße
kommen aus dem Kernel (Legende, Abstand, Messen).
"""
from __future__ import annotations

import base64
import math
import struct
import zlib
from typing import Any

import numpy as np

from ..core.errors import CadError
from .build import apply_matrix

VIEWS: dict[str, tuple[float, float, float]] = {
    "iso": (1.0, -1.0, 0.8), "iso_hinten": (-1.0, 1.0, 0.8), "iso_unten": (1.0, -1.0, -0.8),
    "oben": (0.0, 0.0, 1.0), "unten": (0.0, 0.0, -1.0), "vorne": (0.0, -1.0, 0.0), "hinten": (0.0, 1.0, 0.0),
    "rechts": (1.0, 0.0, 0.0), "links": (-1.0, 0.0, 0.0),
}
PALETTE = [(222, 120, 48), (70, 130, 200), (90, 170, 100), (200, 80, 120), (150, 110, 200), (60, 170, 170),
           (200, 170, 60), (130, 130, 130), (190, 100, 60), (90, 110, 160)]
BG = np.array([245, 245, 242], np.float32)
EDGE = np.array([40, 40, 46], np.float32)
CUT = np.array([214, 48, 48], np.float32)
MAX_PIXELS = 4_000_000


def _png(rgb: np.ndarray) -> bytes:
    h, w, _ = rgb.shape
    raw = b"".join(b"\x00" + rgb[y].tobytes() for y in range(h))
    def chunk(t: bytes, d: bytes) -> bytes:
        return struct.pack(">I", len(d)) + t + d + struct.pack(">I", zlib.crc32(t + d) & 0xFFFFFFFF)
    return b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", w, h, 8, 2, 0, 0, 0)) + \
        chunk(b"IDAT", zlib.compress(raw, 6)) + chunk(b"IEND", b"")


def _basis(direction: Any) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    d = np.asarray(direction, float)
    d = d / np.linalg.norm(d)                       # vom Ziel zum Auge
    up = np.array([0.0, 0.0, 1.0]) if abs(d[2]) < 0.999 else np.array([0.0, 1.0 if d[2] > 0 else -1.0, 0.0])
    if abs(d[2]) >= 0.999 and d[2] < 0:
        up = np.array([0.0, -1.0, 0.0])
    right = np.cross(up, d); right /= np.linalg.norm(right)
    upv = np.cross(d, right)
    return right, upv, d


def _tris(solid: Any, tol: float) -> np.ndarray:
    v, t = solid.tessellate(tol, 0.3)
    if not t:
        return np.zeros((0, 3, 3))
    V = np.array([[p.X, p.Y, p.Z] for p in v], float)
    return V[np.array(t, int)]


def plate_layout(items: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Druckansicht: nur Druckteile, in Drucklage nebeneinander auf z = 0 (lesbares Bild; die echte Anordnung macht die Engine)."""
    from build123d import Pos
    out, x = [], 0.0
    for it in items:
        if it["role"] != "print":
            continue
        bb = it["solid"].bounding_box()
        out.append({**it, "solid": Pos(x - bb.min.X, -(bb.min.Y + bb.max.Y) / 2, -bb.min.Z) * it["solid"]})
        x += bb.size.X + 8.0
    return out


def scene(model: Any, mb: Any, mode: str = "assembly", parts: list[str] | None = None) -> list[dict[str, Any]]:
    """Körper in Weltlage: Teile (ohne Instanzen-Vorlagen doppelt) und Instanzen der Baugruppe."""
    items: list[dict[str, Any]] = []
    roles = {p.id: p.role for p in model.parts}
    labels = {p.id: (p.label or p.id) for p in model.parts}
    for i, p in enumerate(model.parts):
        if parts and p.id not in parts:
            continue
        pb = mb.parts.get(p.id)
        if pb is None or pb.solid is None:
            continue
        items.append({"id": p.id, "label": labels[p.id], "role": roles[p.id],
                      "solid": apply_matrix(pb.solid, mb.matrices[p.id][mode])})
    if mode == "assembly":
        for iid, inf in (mb.instances or {}).items():
            pid = inf["part"]
            if parts and iid not in parts and pid not in parts:
                continue
            pb = mb.parts.get(pid)
            if pb is None or pb.solid is None:
                continue
            items.append({"id": iid, "label": f"{labels.get(pid, pid)} ({iid})", "role": roles.get(pid, "print"),
                          "solid": apply_matrix(pb.solid, inf["assembly"])})
    return items


def _section(section: dict[str, Any] | None) -> tuple[np.ndarray, float] | None:
    if not section:
        return None
    if "axis" in section:
        ax = str(section["axis"]).upper()
        if ax not in "XYZ" or len(ax) != 1:
            raise CadError("SCHEMA_INVALID", "Schnitt: axis X, Y oder Z", path="section/axis")
        n = np.eye(3)[" XYZ".index(ax) - 1]
        if section.get("flip"):
            n = -n
        off = float(section.get("offset", 0.0))
        return n, off * (1 if not section.get("flip") else -1)
    n = np.asarray(section.get("normal"), float)
    if n.shape != (3,) or np.linalg.norm(n) < 1e-9:
        raise CadError("SCHEMA_INVALID", "Schnitt: normal [x,y,z] und point [x,y,z]", path="section")
    n = n / np.linalg.norm(n)
    return n, float(np.dot(n, np.asarray(section.get("point", [0, 0, 0]), float)))


def _raster(meshes: list[tuple[np.ndarray, np.ndarray, int]], basis: tuple[np.ndarray, np.ndarray, np.ndarray],
            lo: np.ndarray, scale: float, W: int, H: int, cut: tuple[np.ndarray, float] | None,
            highlight: set[int] | None) -> np.ndarray:
    right, upv, d = basis
    depth = np.full((H, W), -np.inf, np.float32)
    nbuf = np.zeros((H, W, 3), np.float32)
    ibuf = np.full((H, W), -1, np.int32)
    back = np.zeros((H, W), bool)
    for tris, col, idx in meshes:
        if len(tris) == 0:
            continue
        P = np.stack([tris @ right, tris @ upv, tris @ d], axis=-1)          # (n,3,3) u,v,z (z zum Auge)
        X = (P[..., 0] - lo[0]) * scale
        Y = (H - 1) - (P[..., 1] - lo[1]) * scale
        Z = P[..., 2]
        n = np.cross(tris[:, 1] - tris[:, 0], tris[:, 2] - tris[:, 0])
        ln = np.linalg.norm(n, axis=1); ok = ln > 1e-12
        n[ok] /= ln[ok, None]
        facing = n @ d
        x0 = np.clip(np.floor(X.min(1)), 0, W - 1).astype(int); x1 = np.clip(np.ceil(X.max(1)), 0, W - 1).astype(int)
        y0 = np.clip(np.floor(Y.min(1)), 0, H - 1).astype(int); y1 = np.clip(np.ceil(Y.max(1)), 0, H - 1).astype(int)
        for k in np.nonzero(ok & (x1 >= x0) & (y1 >= y0))[0]:
            xs = np.arange(x0[k], x1[k] + 1) + 0.5; ys = np.arange(y0[k], y1[k] + 1) + 0.5
            gx, gy = np.meshgrid(xs, ys)
            (ax, bx, cx), (ay, by, cy) = X[k], Y[k]
            den = (by - cy) * (ax - cx) + (cx - bx) * (ay - cy)
            if abs(den) < 1e-12:
                continue
            w0 = ((by - cy) * (gx - cx) + (cx - bx) * (gy - cy)) / den
            w1 = ((cy - ay) * (gx - cx) + (ax - cx) * (gy - cy)) / den
            w2 = 1 - w0 - w1
            inside = (w0 >= -1e-6) & (w1 >= -1e-6) & (w2 >= -1e-6)
            if not inside.any():
                continue
            z = w0 * Z[k, 0] + w1 * Z[k, 1] + w2 * Z[k, 2]
            if cut is not None:
                cn, co = cut
                wp = (w0[..., None] * tris[k, 0] + w1[..., None] * tris[k, 1] + w2[..., None] * tris[k, 2])
                inside &= (wp @ cn) <= co + 1e-9                            # Halbraum vor der Ebene entfernt
            sy, sx = slice(y0[k], y1[k] + 1), slice(x0[k], x1[k] + 1)
            cur = depth[sy, sx]
            upd = inside & (z > cur)
            if not upd.any():
                continue
            cur[upd] = z[upd]
            nbuf[sy, sx][upd] = n[k]
            ibuf[sy, sx][upd] = idx
            back[sy, sx][upd] = facing[k] < 0
    # Farbe
    img = np.empty((H, W, 3), np.float32); img[:] = BG
    hit = ibuf >= 0
    light = np.array(d) * 0.55 + upv * 0.55 + right * 0.35; light /= np.linalg.norm(light)
    lam = np.abs(np.einsum("hwc,c->hw", nbuf, light))
    shade = 0.38 + 0.62 * lam
    cols = np.array([c for _, c, _ in meshes] or [(0, 0, 0)], np.float32)
    base = cols[np.clip(ibuf, 0, len(cols) - 1)]
    if highlight is not None:
        dim = hit & ~np.isin(ibuf, list(highlight))
        base[dim] = base[dim] * 0.25 + 0.75 * 205
    img[hit] = base[hit] * shade[hit, None]
    if cut is not None:
        cap = hit & back
        img[cap] = base[cap] * 0.55                                      # Teilfarbe dunkel: Zuordnung im Schnitt
        yy, xx = np.mgrid[0:H, 0:W]
        img[cap & (((xx + yy) // 5) % 3 == 0)] = CUT                    # rote Schraffur = Schnittfläche
    # Kanten: Teilwechsel, Silhouette, Normalenknick > 25°
    e = np.zeros((H, W), bool)
    for dy, dx in ((0, 1), (1, 0)):
        a_i, b_i = ibuf[: H - dy, : W - dx], ibuf[dy:, dx:]
        a_n, b_n = nbuf[: H - dy, : W - dx], nbuf[dy:, dx:]
        a_z, b_z = depth[: H - dy, : W - dx], depth[dy:, dx:]
        ed = (a_i != b_i)
        both = (a_i >= 0) & (b_i >= 0)
        ed |= both & (np.einsum("hwc,hwc->hw", a_n, b_n) < math.cos(math.radians(25)))
        with np.errstate(invalid="ignore"):
            ed |= both & (np.abs(a_z - b_z) > 2.5 / scale)
        e[: H - dy, : W - dx] |= ed
    img[e] = EDGE
    return img


def _overlay(img: np.ndarray, basis: tuple[np.ndarray, np.ndarray, np.ndarray], scale: float) -> float:
    H, W, _ = img.shape
    # Maßstabsbalken (1-2-5-Reihe, ≈ 18 % der Bildbreite), unten links
    target = 0.18 * W / scale
    mag = 10 ** math.floor(math.log10(target))
    bar = min((m * mag for m in (1, 2, 5, 10)), key=lambda x: abs(x - target))
    px = int(round(bar * scale))
    y, x = H - 22, 16
    img[y:y + 5, x:x + px] = EDGE
    for t in range(0, 11):
        xt = x + int(round(px * t / 10))
        img[y - (6 if t in (0, 5, 10) else 3):y, max(xt - 1, 0):xt + 1] = EDGE
    # Achsenkreuz unten rechts: X rot, Y grün, Z blau
    right, upv, _ = basis
    cx, cy, L = W - 46, H - 46, 30
    for vec, col in ((np.eye(3)[0], (210, 50, 50)), (np.eye(3)[1], (50, 160, 60)), (np.eye(3)[2], (50, 90, 210))):
        dx, dy = float(vec @ right), -float(vec @ upv)
        for s in np.linspace(0, 1, 60):
            px_, py_ = int(cx + dx * L * s), int(cy + dy * L * s)
            img[max(py_ - 1, 0):py_ + 2, max(px_ - 1, 0):px_ + 2] = col
    return float(bar)


def render(model: Any, mb: Any, views: list[str] | None = None, width: int = 900, height: int = 700,
           highlight: list[str] | None = None, section: dict[str, Any] | None = None, mode: str = "assembly",
           parts: list[str] | None = None, direction: list[float] | None = None) -> dict[str, Any]:
    views = views or ["iso"]
    if direction is not None:
        views = ["eigene"]
    for v in views:
        if v != "eigene" and v not in VIEWS:
            raise CadError("SCHEMA_INVALID", f"Unbekannte Ansicht '{v}' (erlaubt: {', '.join(VIEWS)})", path="views")
    if not (160 <= width <= 2400 and 120 <= height <= 2400) or width * height * len(views) > MAX_PIXELS:
        raise CadError("SCHEMA_INVALID", "Bildgröße 160–2400 px je Seite, höchstens 4 Mio. Pixel gesamt", path="width")
    if mode not in ("assembly", "print"):
        raise CadError("SCHEMA_INVALID", "mode: assembly oder print", path="mode")
    items = scene(model, mb, mode, parts)
    if mode == "print":
        items = plate_layout(items)
    if not items:
        raise CadError("NOT_FOUND", "Keine darstellbaren Körper (Aufbaufehler oder leere Auswahl)")
    if highlight:
        unknown = [h for h in highlight if h not in {it["id"] for it in items}]
        if unknown:
            raise CadError("NOT_FOUND", f"Hervorheben: unbekannt {unknown}", ids=unknown)
    allv = []
    meshes = []
    legend = []
    for i, it in enumerate(items):
        bb = it["solid"].bounding_box()
        diag = max(bb.diagonal, 1e-6)
        tris = _tris(it["solid"], max(diag / 600, 0.01))
        col = (175, 175, 180) if it["role"] == "reference" else PALETTE[i % len(PALETTE)]
        meshes.append((tris, col, i))
        if len(tris):
            allv.append(tris.reshape(-1, 3))
        legend.append({"id": it["id"], "label": it["label"], "role": it["role"], "color": "#%02x%02x%02x" % col,
                       "bbox_mm": {"min": [round(bb.min.X, 3), round(bb.min.Y, 3), round(bb.min.Z, 3)],
                                   "max": [round(bb.max.X, 3), round(bb.max.Y, 3), round(bb.max.Z, 3)]}})
    pts = np.concatenate(allv)
    hl = {i for i, it in enumerate(items) if highlight and it["id"] in highlight} if highlight else None
    cut = _section(section)
    SS = 2                                                                    # 2× Überabtastung
    tiles, info = [], []
    auto_side = bool(section) and "flip" not in section     # ohne Vorgabe: kameraseitige Hälfte entfernen
    for v in views:
        basis = _basis(direction if v == "eigene" else VIEWS[v])
        right, upv, _ = basis
        vcut = cut
        if cut is not None and auto_side and float(cut[0] @ basis[2]) < 0:
            vcut = (-cut[0], -cut[1])
        keep = pts
        if vcut is not None:                                    # Punkte jenseits der Ebene auf die Ebene ziehen
            over = np.maximum(pts @ vcut[0] - vcut[1], 0.0)
            if (over < 1e-9).any():
                keep = pts - over[:, None] * vcut[0]
        u, w = keep @ right, keep @ upv
        lo = np.array([u.min(), w.min()]); span = np.array([u.max() - u.min(), w.max() - w.min()])
        margin = 0.08
        scale = min((width * SS) * (1 - 2 * margin) / max(span[0], 1e-6),
                    (height * SS) * (1 - 2 * margin) / max(span[1], 1e-6))
        lo = lo - np.array([(width * SS / scale - span[0]) / 2, (height * SS / scale - span[1]) / 2])
        img = _raster(meshes, basis, lo, scale, width * SS, height * SS, vcut, hl)
        img = img.reshape(height, SS, width, SS, 3).mean(axis=(1, 3))
        bar = _overlay(img, basis, scale / SS)
        tiles.append(img)
        info.append({"view": v, "direction": [round(float(x), 4) for x in basis[2]],
                     "px_per_mm": round(scale / SS, 4), "scale_bar_mm": bar,
                     "right": [round(float(x), 4) for x in right], "up": [round(float(x), 4) for x in upv]})
    cols = 1 if len(tiles) == 1 else 2
    rows = math.ceil(len(tiles) / cols)
    sheet = np.empty((rows * height + (rows - 1) * 4, cols * width + (cols - 1) * 4, 3), np.float32)
    sheet[:] = (200, 200, 200)
    for k, t in enumerate(tiles):
        r, c = divmod(k, cols)
        sheet[r * (height + 4): r * (height + 4) + height, c * (width + 4): c * (width + 4) + width] = t
        info[k]["tile"] = {"row": r, "col": c}
    png = _png(np.clip(sheet, 0, 255).astype(np.uint8))
    return {"revision": mb.revision, "png_b64": base64.b64encode(png).decode("ascii"), "bytes": len(png),
            "size": [int(sheet.shape[1]), int(sheet.shape[0])], "views": info, "legend": legend, "mode": mode,
            "section": section or None,
            "method": "orthografisch, Z-Puffer (NumPy), 2× überabgetastet; Kanten aus Normalenknick > 25°, Teil- und "
                      "Tiefenwechsel; Schnittfläche in dunkler Teilfarbe mit roter Schraffur (Rückseiten geschlossener Körper; kameraseitige Hälfte entfernt). Darstellung, "
                      "keine Messung: Maße aus legend.bbox_mm, abstand oder messen.",
            "legend_note": "Farben je Teil in legend; Achsenkreuz unten rechts X rot, Y grün, Z blau; Maßstabsbalken unten "
                           "links mit 10 Teilstrichen (Länge scale_bar_mm)."}


def distance(model: Any, mb: Any, a: str, b: str, mode: str = "assembly") -> dict[str, Any]:
    items = {it["id"]: it for it in scene(model, mb, mode)}
    for k in (a, b):
        if k not in items:
            raise CadError("NOT_FOUND", f"Teil/Instanz '{k}' ohne gültigen Körper", ids=[k])
    sa, sb = items[a]["solid"], items[b]["solid"]
    d, pa, pb = sa.distance_to_with_closest_points(sb)
    out: dict[str, Any] = {"a": a, "b": b, "mode": mode, "distance_mm": round(float(d), 6),
                           "closest_a": [round(pa.X, 4), round(pa.Y, 4), round(pa.Z, 4)],
                           "closest_b": [round(pb.X, 4), round(pb.Y, 4), round(pb.Z, 4)], "exact": True}
    if d < 1e-9:
        try:
            vol = float((sa & sb).volume)
        except Exception:  # noqa: BLE001 – OCCT-Boolean kann an Berührflächen scheitern
            vol = None
        out["overlap_mm3"] = None if vol is None else round(vol, 6)
        out["state"] = "durchdringung" if vol and vol > 1e-6 else "berührung"
    else:
        out["state"] = "frei"
    return out
