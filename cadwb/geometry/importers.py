"""Etappe C: Import STEP, STL, 3MF, DXF als Referenz- oder Startkörper.

Sicherheitsregeln (ARCH-17): Datei liegt im Projektordner unter imports/, Größe und Dreieckszahl begrenzt,
Inhalt per SHA-256 festgehalten (verändert = Fehler), 3MF wird nur als ZIP gelesen (keine Pfade außerhalb,
Größe entpackt begrenzt), keine Skripte. Netze werden zu facettierten Körpern vernäht; offene Netze werden abgewiesen.
"""
from __future__ import annotations

import hashlib
import io
import math
import re
import struct
import zipfile
from pathlib import Path
from typing import Any
from xml.etree import ElementTree as ET

import numpy as np

from ..core.errors import CadError

MAX_FILE = 64 * 1024 * 1024
MAX_TRIANGLES = 60000
MAX_UNZIPPED = 256 * 1024 * 1024
FORMATS = {"step": "step", "stp": "step", "stl": "stl", "3mf": "3mf", "dxf": "dxf"}

_ROOT: Path | None = None


def set_root(root: str | None) -> None:
    global _ROOT
    _ROOT = Path(root) if root else None


def get_root() -> Path | None:
    return _ROOT


def sha256_bytes(b: bytes) -> str:
    return hashlib.sha256(b).hexdigest()


def project_file(rel: str) -> Path:
    if _ROOT is None:
        raise CadError("NO_PROJECT", "Importdatei kann ohne geöffnetes Projekt nicht gelesen werden")
    if not re.fullmatch(r"imports/[^/\\:*?\"<>|]{1,120}", rel):
        raise CadError("PATH_INVALID", f"Importpfad '{rel}' ist nicht erlaubt (nur imports/<Datei>)")
    p = (_ROOT / rel)
    rp, rr = p.resolve(), _ROOT.resolve()
    if rr not in rp.parents:
        raise CadError("PATH_INVALID", "Importdatei liegt außerhalb des Projekts")
    if p.is_symlink():
        raise CadError("PATH_INVALID", "Importdatei ist ein Link und wird nicht gelesen")
    if not p.is_file():
        raise CadError("NOT_FOUND", f"Importdatei '{rel}' fehlt im Projekt", hint="Datei erneut importieren")
    return p


def read_checked(rel: str, sha: str) -> bytes:
    p = project_file(rel)
    if p.stat().st_size > MAX_FILE:
        raise CadError("TOO_LARGE", f"Importdatei größer als {MAX_FILE // 2**20} MB")
    b = p.read_bytes()
    if sha256_bytes(b) != sha:
        raise CadError("IMPORT_CHANGED", f"Importdatei '{rel}' wurde nach dem Import verändert (Prüfsumme weicht ab)",
                       hint="Datei erneut importieren oder Original wiederherstellen")
    return b


# ---------------------------------------------------------------- Netze

def parse_stl(b: bytes) -> tuple[np.ndarray, np.ndarray]:
    if len(b) >= 84:
        n = struct.unpack_from("<I", b, 80)[0]
        if 84 + 50 * n == len(b):
            if n > MAX_TRIANGLES:
                raise CadError("TOO_LARGE", f"STL hat {n} Dreiecke (Grenze {MAX_TRIANGLES})", hint="Netz vorher reduzieren")
            arr = np.frombuffer(b, dtype=np.dtype([("n", "<f4", 3), ("v", "<f4", (3, 3)), ("a", "<u2")]), count=n, offset=84)
            return _index(arr["v"].reshape(-1, 3).astype(float))
    try:
        txt = b.decode("ascii")
    except UnicodeDecodeError:
        raise CadError("IMPORT_INVALID", "STL ist weder gültiges Binär- noch ASCII-STL") from None
    if not txt.lstrip().lower().startswith("solid"):
        raise CadError("IMPORT_INVALID", "STL ist weder gültiges Binär- noch ASCII-STL")
    nums = re.findall(r"vertex\s+([-+0-9.eE]+)\s+([-+0-9.eE]+)\s+([-+0-9.eE]+)", txt)
    if not nums or len(nums) % 3:
        raise CadError("IMPORT_INVALID", "ASCII-STL ohne vollständige Dreiecke")
    if len(nums) // 3 > MAX_TRIANGLES:
        raise CadError("TOO_LARGE", f"STL hat {len(nums) // 3} Dreiecke (Grenze {MAX_TRIANGLES})")
    return _index(np.array(nums, dtype=float))


def _index(pts: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    if not np.all(np.isfinite(pts)):
        raise CadError("IMPORT_INVALID", "Netz enthält ungültige Zahlen (NaN/Unendlich)")
    key = np.round(pts, 6)
    uniq, inv = np.unique(key, axis=0, return_inverse=True)
    tris = inv.reshape(-1, 3)
    tris = tris[(tris[:, 0] != tris[:, 1]) & (tris[:, 1] != tris[:, 2]) & (tris[:, 0] != tris[:, 2])]
    return uniq, tris


def parse_3mf(b: bytes) -> tuple[np.ndarray, np.ndarray]:
    try:
        z = zipfile.ZipFile(io.BytesIO(b))
    except zipfile.BadZipFile:
        raise CadError("IMPORT_INVALID", "3MF ist kein gültiges ZIP-Archiv") from None
    total = 0
    models = []
    for info in z.infolist():
        name = info.filename
        if name.startswith("/") or ".." in name.split("/") or "\\" in name or ":" in name:
            raise CadError("IMPORT_INVALID", f"3MF enthält unzulässigen Pfad '{name}'")
        total += info.file_size
        if total > MAX_UNZIPPED:
            raise CadError("TOO_LARGE", "3MF entpackt zu groß (Schutz gegen ZIP-Bomben)")
        if name.lower().endswith(".model"):
            models.append(name)
    if not models:
        raise CadError("IMPORT_INVALID", "3MF enthält kein 3D-Modell")
    verts_all, tris_all, off = [], [], 0
    for name in models:
        data = z.read(name)
        if b"<!DOCTYPE" in data or b"<!ENTITY" in data:
            raise CadError("IMPORT_INVALID", "3MF enthält DTD/Entities und wird nicht gelesen")
        root = ET.fromstring(data)
        for mesh in root.iter():
            if not mesh.tag.endswith("mesh"):
                continue
            vs = [(float(v.get("x")), float(v.get("y")), float(v.get("z"))) for v in mesh.iter() if v.tag.endswith("vertex")]
            ts = [(int(t.get("v1")), int(t.get("v2")), int(t.get("v3"))) for t in mesh.iter() if t.tag.endswith("triangle")]
            if any(i >= len(vs) or i < 0 for t in ts for i in t):
                raise CadError("IMPORT_INVALID", "3MF-Dreieck verweist auf fehlenden Punkt")
            verts_all.extend(vs)
            tris_all.extend([(a + off, b_ + off, c + off) for a, b_, c in ts])
            off += len(vs)
    if not tris_all:
        raise CadError("IMPORT_INVALID", "3MF enthält keine Dreiecke")
    if len(tris_all) > MAX_TRIANGLES:
        raise CadError("TOO_LARGE", f"3MF hat {len(tris_all)} Dreiecke (Grenze {MAX_TRIANGLES})")
    v = np.array(verts_all, dtype=float)
    return _index(v[np.array(tris_all).reshape(-1)])


def mesh_solid(v: np.ndarray, t: np.ndarray) -> Any:
    """Dreiecke vernähen und als Körper schließen. Offenes Netz = Fehler."""
    from build123d import Solid
    from nanocct.BRepBuilderAPI import BRepBuilderAPI_MakeFace, BRepBuilderAPI_MakePolygon, BRepBuilderAPI_MakeSolid, BRepBuilderAPI_Sewing
    from nanocct.gp import gp_Pnt
    import nanocct.TopoDS as T
    edges: dict[tuple[int, int], int] = {}
    for a, b, c in t:
        for e in ((a, b), (b, c), (c, a)):
            k = (min(e), max(e))
            edges[k] = edges.get(k, 0) + 1
    open_edges = sum(1 for n in edges.values() if n != 2)
    if open_edges:
        raise CadError("MESH_OPEN", f"Netz ist nicht geschlossen ({open_edges} offene oder mehrfach genutzte Kanten)",
                       hint="Netz reparieren (z. B. im Slicer) und erneut importieren")
    sew = BRepBuilderAPI_Sewing(1e-6)
    for a, b, c in t:
        poly = BRepBuilderAPI_MakePolygon(gp_Pnt(*v[a]), gp_Pnt(*v[b]), gp_Pnt(*v[c]), True)
        sew.Add(BRepBuilderAPI_MakeFace(poly.Wire(), True).Face())
    sew.Perform()
    sh = sew.SewedShape()
    try:
        shell = T.Shell(sh)
    except Exception:  # noqa: BLE001
        raise CadError("MESH_OPEN", "Netz ergibt mehrere Schalen (mehrere Körper); bitte einzeln exportieren") from None
    s = Solid(BRepBuilderAPI_MakeSolid(shell).Solid())
    if s.volume < 0:
        s = Solid(s.wrapped.Reversed())
    if not s.is_valid or s.volume <= 0:
        raise CadError("MESH_INVALID", "Netz ergibt keinen gültigen Körper")
    return s


# ---------------------------------------------------------------- DXF (Konturen -> Skizze)

def dxf_entities(b: bytes) -> tuple[list[dict[str, Any]], list[str]]:
    """Linien, Bögen, Kreise und Polylinien als Skizzenelemente (mm). Liefert Elemente und Hinweise."""
    import ezdxf
    try:
        doc = ezdxf.read(io.StringIO(b.decode("utf-8", errors="replace")))
    except Exception as e:  # noqa: BLE001
        raise CadError("IMPORT_INVALID", f"DXF nicht lesbar: {type(e).__name__}") from None
    notes = []
    units = doc.header.get("$INSUNITS", 0)
    scale = {0: 1.0, 1: 25.4, 4: 1.0, 5: 10.0, 6: 1000.0}.get(units)
    if scale is None:
        raise CadError("IMPORT_UNITS", f"DXF-Einheit {units} wird nicht unterstützt")
    if units == 0:
        notes.append("DXF ohne Einheit: als Millimeter gelesen – Maßstab prüfen")
    ents: list[dict[str, Any]] = []
    n = 0

    def pid() -> str:
        nonlocal n
        n += 1
        return f"e{n}"

    skipped: dict[str, int] = {}
    R = lambda v: round(v, 6)  # noqa: E731
    for e in doc.modelspace():
        t = e.dxftype()
        if t == "LINE":
            s_, en = e.dxf.start, e.dxf.end
            ents.append({"id": pid(), "type": "line", "p1": [R(s_.x * scale), R(s_.y * scale)], "p2": [R(en.x * scale), R(en.y * scale)]})
        elif t == "CIRCLE":
            c = e.dxf.center
            ents.append({"id": pid(), "type": "circle", "center": [R(c.x * scale), R(c.y * scale)], "r": R(e.dxf.radius * scale)})
        elif t == "ARC":  # DXF-Bögen laufen gegen den Uhrzeigersinn von start_angle nach end_angle
            c, r = e.dxf.center, e.dxf.radius
            a0, a1 = math.radians(e.dxf.start_angle), math.radians(e.dxf.end_angle)
            P = lambda a: [R((c.x + r * math.cos(a)) * scale), R((c.y + r * math.sin(a)) * scale)]  # noqa: E731
            ents.append({"id": pid(), "type": "arc", "center": [R(c.x * scale), R(c.y * scale)], "start": P(a0), "end": P(a1)})
        elif t == "LWPOLYLINE":
            pts = [(p[0] * scale, p[1] * scale, p[4] if len(p) > 4 else 0) for p in e.get_points("xyseb")]
            if e.closed:
                pts.append(pts[0])
            for (x1, y1, bulge), (x2, y2, _) in zip(pts, pts[1:]):
                if abs(bulge) > 1e-12:
                    ang = 4 * math.atan(bulge)
                    chord = math.hypot(x2 - x1, y2 - y1)
                    r = chord / (2 * math.sin(abs(ang) / 2))
                    mx, my = (x1 + x2) / 2, (y1 + y2) / 2
                    h = r * math.cos(abs(ang) / 2)
                    nx, ny = -(y2 - y1) / chord, (x2 - x1) / chord
                    sgn = 1 if bulge > 0 else -1
                    cx, cy = mx + sgn * nx * h, my + sgn * ny * h
                    a, b_ = ([x1, y1], [x2, y2]) if bulge > 0 else ([x2, y2], [x1, y1])
                    ents.append({"id": pid(), "type": "arc", "center": [R(cx), R(cy)], "start": [R(a[0]), R(a[1])], "end": [R(b_[0]), R(b_[1])]})
                else:
                    ents.append({"id": pid(), "type": "line", "p1": [R(x1), R(y1)], "p2": [R(x2), R(y2)]})
        else:
            skipped[t] = skipped.get(t, 0) + 1
    if skipped:
        notes.append("Nicht übernommen: " + ", ".join(f"{k} ×{v}" for k, v in sorted(skipped.items())))
    if not ents:
        raise CadError("IMPORT_INVALID", "DXF enthält keine Linien, Bögen, Kreise oder Polylinien")
    if len(ents) > 2000:
        raise CadError("TOO_LARGE", f"DXF hat {len(ents)} Elemente (Grenze 2000)")
    return ents, notes


def dxf_sketch(b: bytes) -> tuple[dict[str, Any], list[str], dict[str, Any]]:
    """Skizze (XY) aus DXF und erkannte Bohrbilder (gleiche Kreisdurchmesser)."""
    ents, notes = dxf_entities(b)
    groups: dict[float, list[list[float]]] = {}
    for c in ents:
        if c["type"] == "circle":
            groups.setdefault(round(c["r"] * 2, 4), []).append(c["center"])
    patterns = [{"diameter": d, "count": len(cs), "centers": cs} for d, cs in sorted(groups.items()) if len(cs) >= 2]
    return {"entities": ents}, notes, {"hole_patterns": patterns, "elements": len(ents)}


def load_import(feature: Any) -> Any:
    """Körper aus einem Import-Schritt (im Worker, Datei aus dem Projektordner)."""
    from build123d import import_step
    b = read_checked(feature.file, feature.sha256)
    fmt = feature.format
    if fmt == "step":
        import tempfile
        with tempfile.NamedTemporaryFile(suffix=".step", delete=False) as tf:
            tf.write(b)
            tmp = tf.name
        try:
            shape = import_step(tmp)
        except Exception as e:  # noqa: BLE001
            raise CadError("IMPORT_INVALID", f"STEP nicht lesbar: {type(e).__name__}") from None
        finally:
            Path(tmp).unlink(missing_ok=True)
        solids = list(shape.solids())
        if not solids:
            raise CadError("IMPORT_INVALID", "STEP enthält keinen Volumenkörper")
        solid = solids[0]
        for s in solids[1:]:
            solid = solid.fuse(s)
        if len(list(solid.solids())) != 1:
            raise CadError("IMPORT_MULTI", f"STEP enthält {len(solids)} getrennte Körper; je Teil ist genau ein Körper erlaubt",
                           hint="Körper einzeln exportieren und importieren")
        solid = list(solid.solids())[0]
    elif fmt in ("stl", "3mf"):
        v, t = parse_stl(b) if fmt == "stl" else parse_3mf(b)
        solid = mesh_solid(v, t)
    else:
        raise CadError("SCHEMA_INVALID", "DXF wird als Skizze importiert, nicht als Körper")
    return solid


def probe(b: bytes, fmt: str) -> dict[str, Any]:
    """Prüfung vor dem Import: lesbar, geschlossen, plausible Größe. Keine Datei im Projekt nötig."""
    from .build import _bbox
    warnings: list[str] = []
    if fmt == "dxf":
        sk, notes, info = dxf_sketch(b)
        xs = [p for e in sk["entities"] for k in ("p1", "p2", "center", "start", "end") if k in e for p in [e[k]]]
        lo = np.min(xs, axis=0).tolist(); hi = np.max(xs, axis=0).tolist()
        size = [hi[0] - lo[0], hi[1] - lo[1]]
        if max(size) < 1:
            warnings.append(f"Sehr klein ({max(size):.4f} mm): fehlt eine Skalierung (z. B. Meter)?")
        if max(size) > 2000:
            warnings.append(f"Sehr groß ({max(size):.0f} mm): Einheit prüfen (z. B. Zoll/Mikrometer)?")
        return {"format": "dxf", "sketch": sk, "notes": notes + warnings, **info, "size": size}
    if fmt == "step":
        import tempfile
        from build123d import import_step
        with tempfile.NamedTemporaryFile(suffix=".step", delete=False) as tf:
            tf.write(b)
            tmp = tf.name
        try:
            shape = import_step(tmp)
        except Exception as e:  # noqa: BLE001
            raise CadError("IMPORT_INVALID", f"STEP nicht lesbar: {type(e).__name__}") from None
        finally:
            Path(tmp).unlink(missing_ok=True)
        solids = list(shape.solids())
        if not solids:
            raise CadError("IMPORT_INVALID", "STEP enthält keinen Volumenkörper")
        info = {"solids": len(solids)}
        solid = solids[0]
        for s_ in solids[1:]:
            solid = solid.fuse(s_)
        if len(list(solid.solids())) != 1:
            raise CadError("IMPORT_MULTI", f"STEP enthält {len(solids)} getrennte Körper; je Teil ist genau ein Körper erlaubt",
                           hint="Körper einzeln exportieren und importieren")
        solid = list(solid.solids())[0]
    else:
        v, t = parse_stl(b) if fmt == "stl" else parse_3mf(b)
        info = {"triangles": int(len(t)), "vertices": int(len(v))}
        solid = mesh_solid(v, t)
        warnings.append("Facettierter Körper aus Dreiecksnetz: gekrümmte Flächen sind angenähert")
    lo, hi = _bbox(solid)
    size = (hi - lo).tolist()
    if max(size) < 1:
        warnings.append(f"Sehr klein ({max(size):.4f} mm): fehlt eine Skalierung (z. B. Meter)?")
    if max(size) > 2000:
        warnings.append(f"Sehr groß ({max(size):.0f} mm): Einheit prüfen (z. B. Zoll/Mikrometer)?")
    return {"format": fmt, **info, "volume": round(float(solid.volume), 6), "bbox": {"min": lo.tolist(), "max": hi.tolist(), "size": size},
            "notes": warnings}
