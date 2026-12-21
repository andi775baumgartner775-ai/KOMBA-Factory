"""Funktionsdemo aus der CAD-Revision: Bilder einer Bewegung mit leichter Drehung (für GIF/MP4 der Modellseite).

Gleicher Renderer wie das Agentenbild (render.py), gleiche Kinematik wie Prüfung und Export (assembly.py). Jedes Teil
wird einmal vernetzt und je Bild nur umgesetzt. Der Bildausschnitt bleibt über die ganze Demo fest (Hüllkugel über
alle Lagen), damit nichts springt. Die Bilder tragen die Kennzeichnung „CAD-Demo“ und die Revision: es ist kein Film
eines echten Drucks.
"""
from __future__ import annotations

import base64
import io
import math
from typing import Any

import numpy as np

from ..core.errors import CadError
from .render import PALETTE, _basis, _raster, _tris, scene

BG = (16, 22, 32)


def _antrieb(model: Any, motion: str | None) -> tuple[str, float, float]:
    by = {j.id: j for j in model.assembly.joints}
    mos = model.assembly.motions
    if motion:
        mo = next((m for m in mos if m.id == motion), None)
        if mo is None:
            raise CadError("NOT_FOUND", f"Bewegung '{motion}' existiert nicht", ids=[motion])
        return mo.joint, float(mo.start), float(mo.end)
    if mos:
        return mos[0].joint, float(mos[0].start), float(mos[0].end)
    for j in by.values():
        if j.type != "fixed" and not j.coupled and j.min is not None and j.max is not None:
            return j.id, float(j.min), float(j.max)
    raise CadError("NOT_FOUND", "Keine Bewegung und kein Gelenk mit Weg: eine Funktionsdemo entfällt",
                   hint="Statische Produkte brauchen kein Video; Bilder aus mehreren Ansichten genügen")


def plan(n: int, q0: float, q1: float, yaw: float, orient: float = 0.2) -> list[tuple[float, float, int]]:
    """(Gelenkwert, Drehwinkel in °, Bilddauer ms): erst kurz drehen zur Orientierung, dann langsam betätigen
    (hin und zurück, sanftes Anfahren/Abbremsen), an den Endlagen kurz halten."""
    k = max(2, int(n * orient))
    m = max(4, n - k)
    out = []
    for i in range(k):
        out.append((q0, -yaw / 2 + (yaw / 2) * i / k, 70))
    for i in range(m + 1):
        t = i / m
        ph = (1 - math.cos(2 * math.pi * t)) / 2
        hold = 600 if i in (0, m // 2, m) else 70
        out.append((q0 + (q1 - q0) * ph, (yaw / 2) * t, hold))
    return out


def demo_frames(model: Any, mb: Any, motion: str | None = None, n: int = 48, width: int = 640, height: int = 360,
                yaw: float = 30.0, label: str = "CAD-Demo", view: tuple[float, float, float] = (1.0, -1.0, 0.7),
                schnitt: bool | None = None) -> dict[str, Any]:
    from .assembly import assembly_matrices, joint_values
    if not (8 <= n <= 240 and 160 <= width <= 1920 and 120 <= height <= 1080):
        raise CadError("SCHEMA_INVALID", "n 8–240, Breite 160–1920, Höhe 120–1080")
    jid, q0, q1 = _antrieb(model, motion)
    items = scene(model, mb, "assembly")
    if not items:
        raise CadError("NOT_FOUND", "Keine darstellbaren Körper")
    base = {it["id"]: (np.asarray(mb.matrices[it["id"]]["assembly"]) if it["id"] in mb.matrices
                       else np.asarray(mb.instances[it["id"]]["assembly"])) for it in items}
    # Ausschnitt: bewegte Teile und ihre Gelenkpartner
    vals0, _ = joint_values(model, mb.env, {jid: q0})
    vals1, _ = joint_values(model, mb.env, {jid: q1})
    m0, m1 = assembly_matrices(model, mb.env, vals0), assembly_matrices(model, mb.env, vals1)
    moving = {k for k in m0 if not np.allclose(m0[k], m1[k], atol=1e-9)}
    focus = set(moving)
    for j in model.assembly.joints:
        if j.child in moving and j.parent:
            focus.add(j.parent)
    # Schnitt, wenn bewegte Teile im Inneren stecken (z. B. Mine im Schaft): sonst sieht man die Funktion nicht
    if schnitt is None:
        fest = [it["solid"].bounding_box() for it in items if it["id"] not in moving and it["role"] == "print"]
        def innen(bb: Any) -> bool:
            return any(f.min.X - 0.01 <= bb.min.X and bb.max.X <= f.max.X + 0.01 and f.min.Y - 0.01 <= bb.min.Y and bb.max.Y <= f.max.Y + 0.01
                       for f in fest)
        schnitt = any(innen(it["solid"].bounding_box()) for it in items if it["id"] in moving)
    meshes = []
    for i, it in enumerate(items):
        bb = it["solid"].bounding_box()
        tris = _tris(it["solid"], max(bb.diagonal / 250, 0.03))
        col = (175, 175, 180) if it["role"] == "reference" else PALETTE[i % len(PALETTE)]
        meshes.append((it["id"], tris, col, i))
    fr = plan(n, q0, q1, yaw)
    poses = []
    pts = []
    for q, _, _ in fr:
        vals, _ = joint_values(model, mb.env, {jid: q})
        mats = assembly_matrices(model, mb.env, vals)
        cur = []
        for pid, tris, col, i in meshes:
            if pid in mats and len(tris):
                T = mats[pid] @ np.linalg.inv(base[pid])
                tt = tris @ T[:3, :3].T + T[:3, 3]
            else:
                tt = tris
            cur.append((tt, col, i))
            if (not focus or pid in focus) and len(tt):
                pts.append(tt.reshape(-1, 3)[:: max(1, len(tt) // 400)])
        poses.append(cur)
    P = np.concatenate(pts)
    ext = P.max(0) - P.min(0)
    v = np.asarray(view, float)
    if ext[2] > 2.5 * max(ext[0], ext[1], 1e-6):   # lang und schlank (z. B. Stift): für das Breitbild hinlegen
        Rm = np.array([[0.0, 0.0, 1.0], [0.0, 1.0, 0.0], [-1.0, 0.0, 0.0]])
        P = P @ Rm.T
        poses = [[(tt @ Rm.T if len(tt) else tt, col, i) for tt, col, i in cur] for cur in poses]
        v = np.array([0.35, -1.0, 0.6])
        ext = P.max(0) - P.min(0)
    c = (P.min(0) + P.max(0)) / 2
    scale = math.inf
    for ang in (-yaw / 2, 0.0, yaw / 2):   # Ausschnitt über alle Drehlagen: so groß wie möglich, nichts abgeschnitten
        a_ = math.radians(ang)
        d_ = np.array([v[0] * math.cos(a_) - v[1] * math.sin(a_), v[0] * math.sin(a_) + v[1] * math.cos(a_), v[2]])
        rr, uu, _ = _basis(d_)
        su = 2 * float(np.abs((P - c) @ rr).max()) or 1.0
        sv = 2 * float(np.abs((P - c) @ uu).max()) or 1.0
        scale = min(scale, width * 0.9 / su, height * 0.8 / sv)
    cut = None
    if schnitt:   # Ebene durch die Längsachse, Normale zur Kamera: kameraseitige Hälfte entfernen, Schnitt schraffiert
        a = np.eye(3)[int(np.argmax(ext))]
        nrm = v - (v @ a) * a
        nrm /= np.linalg.norm(nrm) or 1.0
        cut = (nrm, float(nrm @ c))
    from PIL import Image, ImageDraw
    frames = []
    for (q, ang, dur), cur in zip(fr, poses):
        a = math.radians(ang)
        d = np.array([v[0] * math.cos(a) - v[1] * math.sin(a), v[0] * math.sin(a) + v[1] * math.cos(a), v[2]])
        basis = _basis(d)
        right, upv, _ = basis
        lo = np.array([c @ right - width / (2 * scale), c @ upv - height / (2 * scale)])
        img = _raster(cur, basis, lo, scale, width, height, cut, None)
        img = np.where(np.all(np.abs(img - np.array([245, 245, 242])) < 0.5, axis=-1, keepdims=True), np.array(BG, np.float32), img)
        im = Image.fromarray(np.clip(img, 0, 255).astype(np.uint8))
        dr = ImageDraw.Draw(im)
        dr.text((12, height - 22), f"{label}{' - Schnitt' if schnitt else ''} - {jid} = {q:.1f}", fill=(200, 215, 235))
        frames.append((im, dur))
    return {"frames": frames, "joint": jid, "von": q0, "bis": q1, "bewegt": sorted(moving), "bilder": len(frames), "schnitt": bool(schnitt)}


def gif_bytes(frames: list[tuple[Any, int]]) -> bytes:
    from PIL import Image
    pal = [f.convert("P", palette=Image.Palette.ADAPTIVE, colors=128) for f, _ in frames]
    buf = io.BytesIO()
    pal[0].save(buf, format="GIF", save_all=True, append_images=pal[1:], duration=[d for _, d in frames], loop=0, optimize=True,
                disposal=1)
    return buf.getvalue()


def png_b64_list(frames: list[tuple[Any, int]]) -> list[dict[str, Any]]:
    out = []
    for im, dur in frames:
        b = io.BytesIO()
        im.save(b, format="PNG", optimize=False, compress_level=3)
        out.append({"png_b64": base64.b64encode(b.getvalue()).decode("ascii"), "ms": dur})
    return out
