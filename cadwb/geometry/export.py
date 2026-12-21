"""Fertigungsexport: binaere STL je Druckteil in Drucklage, STEP-Baugruppe in Montagelage, Manifest.

Nach dem Schreiben wird jede Datei erneut eingelesen und geprueft. Masse werden nie automatisch veraendert.
"""
from __future__ import annotations

import re
import struct
from pathlib import Path
from typing import Any

import numpy as np
from build123d import Align, Box, Compound, Pos, export_step, export_stl, import_step

from ..core.errors import CadError
from ..core.jsonio import atomic_write_json
from ..core.model import Model
from .build import ModelBuild, _bbox, apply_matrix, kernel_versions

STL_TOL = 0.05     # mm lineare Abweichung
STL_ANG = 0.15     # rad Winkelabweichung
SAFE_RE = re.compile(r"[^a-z0-9_-]")


def safe_name(s: str) -> str:
    n = SAFE_RE.sub("_", s.lower())[:60]
    return n or "teil"


def read_binary_stl(path: Path) -> np.ndarray:
    data = Path(path).read_bytes()
    if len(data) < 84:
        raise CadError("GEOMETRY_INVALID", f"{path.name}: STL zu kurz")
    n = struct.unpack("<I", data[80:84])[0]
    if len(data) != 84 + 50 * n:
        raise CadError("GEOMETRY_INVALID", f"{path.name}: STL-Laenge passt nicht zur Dreieckszahl")
    rec = np.frombuffer(data, dtype=np.dtype([("n", "<f4", 3), ("v", "<f4", (3, 3)), ("a", "<u2")]), count=n, offset=84)
    return np.array(rec["n"]), np.array(rec["v"])


def verify_stl(path: Path) -> dict[str, Any]:
    normals, tris = read_binary_stl(path)
    pts = tris.reshape(-1, 3)
    lo, hi = pts.min(axis=0), pts.max(axis=0)
    # Punkte verschweissen, dann jede Kante muss genau zweimal (gegenlaeufig) vorkommen -> geschlossen
    q = np.round(pts / 1e-4).astype(np.int64)
    _, inv = np.unique(q, axis=0, return_inverse=True)
    f = inv.reshape(-1, 3)
    e = np.concatenate([f[:, [0, 1]], f[:, [1, 2]], f[:, [2, 0]]])
    directed = {(int(a), int(b)) for a, b in e}
    und = np.sort(e, axis=1)
    _, counts = np.unique(und, axis=0, return_counts=True)
    closed = bool(np.all(counts == 2))
    oriented = closed and all((b, a) in directed for a, b in directed)
    # Normalen gegen Wicklung pruefen
    cn = np.cross(tris[:, 1] - tris[:, 0], tris[:, 2] - tris[:, 0])
    ln = np.linalg.norm(cn, axis=1)
    good = ln > 1e-12
    agree = float(np.mean(np.sum(cn[good] / ln[good, None] * normals[good], axis=1) > 0.5)) if good.any() else 0.0
    # Volumen mit Vorzeichen (nach aussen orientiert -> positiv)
    vol = float(np.sum(np.einsum("ij,ij->i", tris[:, 0], np.cross(tris[:, 1], tris[:, 2]))) / 6.0)
    return {"triangles": int(len(tris)), "closed": closed, "oriented": oriented, "normals_agree": round(agree, 4),
            "bbox": {"min": [round(float(x), 4) for x in lo], "max": [round(float(x), 4) for x in hi],
                     "size": [round(float(x), 4) for x in hi - lo]}, "volume": round(vol, 3)}


def verify_step(path: Path) -> dict[str, Any]:
    c = import_step(str(path))
    solids = c.solids()
    lo, hi = _bbox(c)
    return {"solids": len(solids), "bbox": {"min": [round(float(x), 4) for x in lo], "max": [round(float(x), 4) for x in hi],
                                             "size": [round(float(x), 4) for x in hi - lo]},
            "solid_sizes": [[round(float(x), 4) for x in (_bbox(s)[1] - _bbox(s)[0])] for s in solids]}


def export_3mf(path: Path, solid: Any) -> dict[str, Any]:
    from build123d import Mesher
    writer = Mesher()
    writer.add_shape(solid, linear_deflection=STL_TOL, angular_deflection=STL_ANG)
    writer.write(str(path))
    check = Mesher()
    check.model.QueryReader("3mf").ReadFromFile(str(path))
    meshes = check.model.GetMeshObjects()
    if check.mesh_count != 1 or not meshes.MoveNext() or check.model.GetUnit() != writer.model.GetUnit():
        raise CadError("CHECK_FAILED", f"Ungültige 3MF-Ausgabe {path.name}")
    mesh = meshes.GetCurrentMeshObject()
    vertices = np.array([v.Coordinates[:3] for v in mesh.GetVertices()])
    size = np.ptp(vertices,axis=0)
    lo, hi = _bbox(solid)
    if not mesh.IsValid() or not mesh.IsManifoldAndOriented() or np.max(np.abs(size-(hi-lo))) > STL_TOL+0.001:
        raise CadError("CHECK_FAILED", f"3MF-Netzprüfung fehlgeschlagen: {path.name}")
    return {"file": path.name, "triangles": mesh.GetTriangleCount(), "ok": True,
            "bbox":{"size":size.round(4).tolist()}, "closed":True}


def unique_dir(base: Path) -> Path:
    """Vorhandene Ausgaben werden nie ersetzt: naechsten freien Ordnernamen waehlen."""
    if not base.exists():
        return base
    i = 2
    while (base.parent / f"{base.name}-{i}").exists():
        i += 1
    return base.parent / f"{base.name}-{i}"


def export_model(model: Model, mb: ModelBuild, out_dir: Path, parts: list[str] | None = None,
                 formats: tuple[str, ...] = ("stl", "step"), step_per_part: bool = False,
                 checks: list[dict[str, Any]] | None = None) -> dict[str, Any]:
    if mb.errors:
        raise CadError("GEOMETRY_INVALID", "Ungueltige Geometrie wird nicht exportiert", hint="Pruefbericht ansehen")
    selected = [p for p in model.parts if parts is None or p.id in parts]
    if parts:
        unknown = set(parts) - {p.id for p in model.parts}
        if unknown:
            raise CadError("NOT_FOUND", f"Unbekannte Teile: {', '.join(sorted(unknown))}", ids=sorted(unknown))
    if not any(p.role == "print" for p in selected):
        raise CadError("CHECK_FAILED", "Kein Druckteil ausgewählt")
    if not formats or set(formats) - {"stl", "step","3mf"}:
        raise CadError("SCHEMA_INVALID", "Mindestens ein gültiges Exportformat wählen")
    out_dir = unique_dir(out_dir)
    out_dir.mkdir(parents=True)
    exported, excluded, files = [], [], []
    used_names = {"assembly", "con", "aux", "prn", "nul"} | {f"{k}{i}" for k in ("com", "lpt") for i in range(1, 10)}
    step_solids = []
    for p in model.parts:
        if p.role != "print":
            excluded.append({"id": p.id, "reason": "Referenzkoerper (role=reference) wird nicht gefertigt"})
            continue
        if p not in selected:
            continue
        pb = mb.parts[p.id]
        name = safe_name(p.id)
        while name in used_names:
            name += "_"
        used_names.add(name)
        asm = mb.matrices[p.id]["assembly"]
        prn = mb.matrices[p.id]["print"]
        entry: dict[str, Any] = {"id": p.id, "label": p.label, "assembly_matrix": asm.round(9).tolist(),
                                 "print_matrix": prn.round(9).tolist()}
        if "stl" in formats:
            fp = out_dir / f"{name}.stl"
            ps = apply_matrix(pb.solid, prn)
            export_stl(ps, str(fp), tolerance=STL_TOL, angular_tolerance=STL_ANG)
            v = verify_stl(fp)
            lo, hi = _bbox(ps)
            cad_size = hi - lo
            dev = float(np.max(np.abs(np.array(v["bbox"]["size"]) - cad_size)))
            v["cad_size"] = [round(float(x), 6) for x in cad_size]
            v["max_size_deviation"] = round(dev, 5)
            v["ok"] = v["closed"] and v["oriented"] and v["normals_agree"] > 0.99 and dev <= STL_TOL + 1e-3
            entry["stl"] = {"file": fp.name, **v}
            files.append(fp.name)
        if "3mf" in formats:
            fp = out_dir / f"{name}.3mf"
            entry["3mf"] = export_3mf(fp, apply_matrix(pb.solid, prn))
            files.append(fp.name)
        if "step" in formats:
            ws = apply_matrix(pb.solid, asm)
            ws.label = p.label
            step_solids.append(ws)
            if step_per_part:
                fp = out_dir / f"{name}.step"
                export_step(apply_matrix(pb.solid, prn), str(fp))
                if verify_step(fp)["solids"] != 1:
                    raise CadError("CHECK_FAILED", f"Ungültiges STEP-Einzelteil {fp.name}")
                entry["step_file"] = fp.name
                files.append(fp.name)
        exported.append(entry)
    for p in model.parts:
        if parts is not None and p.id not in parts and p.role == "print":
            excluded.append({"id": p.id, "reason": "Nicht ausgewaehlt"})
    asm_info = None
    if "step" in formats and step_solids:
        fp = out_dir / "assembly.step"
        comp = Compound(children=step_solids)
        comp.label = "assembly"
        export_step(comp, str(fp))
        asm_info = {"file": fp.name, **verify_step(fp)}
        asm_info["ok"] = asm_info["solids"] == len(step_solids)
        files.append(fp.name)
    if (asm_info and not asm_info["ok"]) or any(not e["stl"]["ok"] for e in exported if "stl" in e):
        raise CadError("CHECK_FAILED", "Exportprüfung fehlgeschlagen. Dateien nicht fertigen.")
    manifest = {
        "revision": mb.revision, "units": "mm", "kernel": kernel_versions(),
        "tessellation": {"linear_mm": STL_TOL, "angular_rad": STL_ANG},
        "exported": exported, "excluded": excluded, "assembly_step": asm_info, "files": files,
        "checks": [{k: c[k] for k in ("id", "status", "message") if k in c} for c in (checks or [])],
        "note": "Geometrie-Export. Profil, Plattenanordnung, Support und Druckfreigabe erfolgen im Slicer.",
    }
    atomic_write_json(out_dir / "manifest.json", manifest)
    manifest["dir"] = out_dir.name
    return manifest


# ---------------------------------------------------------------- Passungstest (7.3)

TESTFIT_CLEARANCES = [0.15, 0.20, 0.25, 0.30]
PLUG = (10.0, 6.0, 5.0)
RING_WALL = 2.0
RING_H = 4.0


def testfit_parts() -> list[dict[str, Any]]:
    """Steckstueck 10x6x5 und vier offene Pruefringe (2 mm Wand, 4 mm Hoehe). Innenmass = Steckmass + 2 * Spiel."""
    out = [{"id": "plug", "label": "Steckstueck 10 x 6 x 5", "inner": None, "clearance": None,
            "solid": Box(*PLUG, align=(Align.MIN,) * 3)}]
    for i, c in enumerate(TESTFIT_CLEARANCES):
        ix, iy = PLUG[0] + 2 * c, PLUG[1] + 2 * c
        ox, oy = ix + 2 * RING_WALL, iy + 2 * RING_WALL
        ring = Box(ox, oy, RING_H, align=(Align.MIN,) * 3) - Pos(RING_WALL, RING_WALL, -1) * Box(ix, iy, RING_H + 2, align=(Align.MIN,) * 3)
        out.append({"id": f"ring_{int(round(c * 100)):03d}", "label": f"Pruefring Spiel {c:.2f} mm pro Seite",
                    "clearance": c, "inner": [round(ix, 4), round(iy, 4)], "solid": ring})
    return out


def _inner_opening(solid: Any) -> list[float]:
    """Innenmass am CAD-Koerper nachmessen: Innenkontur der oberen Planflaeche."""
    from build123d import GeomType
    _, hi = _bbox(solid)
    for f in solid.faces():
        if f.geom_type == GeomType.PLANE and abs(f.normal_at().Z - 1) < 1e-9 and abs(f.center().Z - hi[2]) < 1e-9:
            inner = f.inner_wires()
            if len(inner) == 1:
                lo_i, hi_i = _bbox(inner[0])
                return [round(float(hi_i[0] - lo_i[0]), 6), round(float(hi_i[1] - lo_i[1]), 6)]
    raise CadError("GEOMETRY_INVALID", "Innenoeffnung des Pruefrings nicht eindeutig messbar")


def export_testfit(out_dir: Path, revision: str) -> dict[str, Any]:
    out_dir = unique_dir(out_dir)
    out_dir.mkdir(parents=True)
    table = []
    x = 0.0
    for t in testfit_parts():
        fp = out_dir / f"testfit_{t['id']}.stl"
        s = t["solid"]
        lo, hi = _bbox(s)
        export_stl(s, str(fp), tolerance=STL_TOL, angular_tolerance=STL_ANG)
        v = verify_stl(fp)
        row = {"file": fp.name, "id": t["id"], "label": t["label"], "clearance_per_side": t["clearance"],
               "inner_xy": t["inner"], "outer": [round(float(a), 4) for a in hi - lo], "bed_position_hint_x": x,
               "print_direction": "+Z, Unterseite auf der Druckflaeche", "stl": v}
        if t["inner"]:
            row["inner_measured"] = _inner_opening(s)
        table.append(row)
        x += float(hi[0] - lo[0]) + 5
    manifest = {"model_revision": revision, "kind": "testfit", "units": "mm", "parts": table,
                "rule": "Innenmass je Achse = Steckmass + 2 x Spiel pro Seite",
                "note": "Ein gutes Ergebnis liefert einen Startwert. Lange Waende, Ecken und Verzug koennen sich im Original anders verhalten. Keine Druckdauerangabe."}
    atomic_write_json(out_dir / "manifest.json", manifest)
    manifest["dir"] = out_dir.name
    return manifest
