"""Fertigungsexport: binäre STL je Druckteil in Drucklage, STEP-Baugruppe in Montagelage, Manifest.

Jede Datei wird unter einem temporären Namen im Zielordner geschrieben, dort erneut eingelesen und geprüft
und erst dann unter ihrem endgültigen Namen freigegeben (core.outputs). Nichts wird überschrieben.
Maße werden nie automatisch verändert.

STL wird nicht mehr über OCCTs StlAPI_Writer geschrieben: der nimmt den Pfad als 8-Bit-Zeichenkette und
scheitert unter Windows still an Pfaden mit Umlauten. Vernetzt wird weiterhin von OCCT (BRepMesh, gleiche
Toleranzen wie build123d.export_stl), geschrieben von Python (Unicode-sicher).
"""
from __future__ import annotations

import struct
from pathlib import Path
from typing import Any, Callable

import numpy as np
from build123d import Align, Box, Compound, Pos, export_step, import_step

from ..core.errors import CadError
from ..core.jsonio import pretty_dumps
from ..core.model import Model
from ..core.outputs import part_file_stems, safe_name, staged_file, unique_dir, write_new_bytes
from .build import ModelBuild, _bbox, apply_matrix, kernel_versions, solid_metrics
from .threemf import bom_csv, read_bom, shape_mesh, threemf_bytes, verify_3mf

STL_TOL = 0.05     # mm lineare Abweichung
STL_ANG = 0.15     # rad Winkelabweichung
STL_HEADER = b"CAD Workbench binary STL, mm".ljust(80, b" ")
STL_DTYPE = np.dtype([("n", "<f4", 3), ("v", "<f4", (3, 3)), ("a", "<u2")])

__all__ = ["safe_name", "unique_dir", "read_binary_stl", "verify_stl", "verify_step", "stl_bytes", "export_model",
           "export_testfit", "testfit_parts"]


def read_binary_stl(path: Path) -> tuple[np.ndarray, np.ndarray]:
    data = Path(path).read_bytes()
    if len(data) < 84:
        raise CadError("GEOMETRY_INVALID", f"{Path(path).name}: STL zu kurz")
    n = struct.unpack("<I", data[80:84])[0]
    if len(data) != 84 + 50 * n:
        raise CadError("GEOMETRY_INVALID", f"{Path(path).name}: STL-Länge passt nicht zur Dreieckszahl")
    if n == 0:
        raise CadError("GEOMETRY_INVALID", f"{Path(path).name}: STL enthält keine Dreiecke")
    rec = np.frombuffer(data, dtype=STL_DTYPE, count=n, offset=84)
    return np.array(rec["n"]), np.array(rec["v"])


def verify_stl(path: Path) -> dict[str, Any]:
    normals, tris = read_binary_stl(path)
    pts = tris.reshape(-1, 3)
    if not np.all(np.isfinite(pts)):
        raise CadError("GEOMETRY_INVALID", f"{Path(path).name}: STL enthält ungültige Koordinaten")
    lo, hi = pts.min(axis=0), pts.max(axis=0)
    # Punkte verschweißen, dann jede Kante muss genau zweimal (gegenläufig) vorkommen -> geschlossen
    q = np.round(pts / 1e-4).astype(np.int64)
    _, inv = np.unique(q, axis=0, return_inverse=True)
    f = inv.reshape(-1, 3)
    e = np.concatenate([f[:, [0, 1]], f[:, [1, 2]], f[:, [2, 0]]])
    directed = {(int(a), int(b)) for a, b in e}
    und = np.sort(e, axis=1)
    _, counts = np.unique(und, axis=0, return_counts=True)
    closed = bool(np.all(counts == 2))
    oriented = closed and all((b, a) in directed for a, b in directed)
    # Normalen gegen Wicklung prüfen
    cn = np.cross(tris[:, 1] - tris[:, 0], tris[:, 2] - tris[:, 0])
    ln = np.linalg.norm(cn, axis=1)
    good = ln > 1e-12
    agree = float(np.mean(np.sum(cn[good] / ln[good, None] * normals[good], axis=1) > 0.5)) if good.any() else 0.0
    # Volumen mit Vorzeichen (nach außen orientiert -> positiv)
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


# ---------------------------------------------------------------- Schreiben

def stl_bytes(shape: Any, tolerance: float = STL_TOL, angular_tolerance: float = STL_ANG) -> bytes:
    """Binaere STL aus der OCCT-Vernetzung (BRepMesh, relativ, wie build123d.export_stl).

    Dreiecke reversierter Flächen sind bereits umgedreht (Shape.tessellate), die Facettennormale folgt der
    Wicklung (Gegenuhrzeigersinn von außen gesehen), wie im STL-Format gefordert.
    """
    verts, tris = shape.tessellate(tolerance, angular_tolerance)
    t = np.asarray(tris, dtype=np.int64).reshape(-1, 3)
    if len(t) == 0:
        raise CadError("GEOMETRY_INVALID", "Vernetzung ergab keine Dreiecke, STL wird nicht geschrieben")
    v = np.array([[p.X, p.Y, p.Z] for p in verts], dtype=np.float64)
    corners = v[t]  # (n, 3, 3)
    n = np.cross(corners[:, 1] - corners[:, 0], corners[:, 2] - corners[:, 0])
    ln = np.linalg.norm(n, axis=1, keepdims=True)
    n = np.divide(n, ln, out=np.zeros_like(n), where=ln > 0)
    rec = np.zeros(len(t), dtype=STL_DTYPE)
    rec["n"] = n
    rec["v"] = corners
    return STL_HEADER + struct.pack("<I", len(t)) + rec.tobytes()


class _Run:
    """Merkt sich die in diesem Lauf freigegebenen Dateien, um sie bei einem späteren Fehler zu entfernen."""

    def __init__(self, out_dir: Path, root: Path | None):
        self.out_dir = out_dir
        self.root = root
        self.files: list[Path] = []

    def stl(self, shape: Any, name: str, what: str) -> dict[str, Any]:
        fp = self.out_dir / name
        result: dict[str, Any] = {}
        write_new_bytes(fp, stl_bytes(shape), self.root, what, verify=lambda tmp: result.update(verify_stl(tmp)))
        self.files.append(fp)
        return result

    def step(self, shape: Any, name: str, what: str, verify: Callable[[Path], dict[str, Any]] | None = None) -> dict[str, Any]:
        fp = self.out_dir / name
        result: dict[str, Any] = {}
        with staged_file(fp, self.root, what) as tmp:
            if not export_step(shape, str(tmp)):
                raise CadError("WRITE_FAILED", f"{what}: CAD-Kern konnte '{name}' nicht schreiben", path=name)
            if verify is not None:
                result.update(verify(tmp))
        self.files.append(fp)
        return result

    def json(self, obj: Any, name: str) -> None:
        fp = self.out_dir / name
        write_new_bytes(fp, pretty_dumps(obj).encode("utf-8"), self.root, "Manifest")
        self.files.append(fp)

    def rollback(self) -> None:
        for fp in reversed(self.files):
            try:
                fp.unlink()
            except OSError:
                pass


def _open_out_dir(out_dir: Path) -> Path:
    """Vom Dienst vorbereiteten (leeren) Ordner verwenden; ohne Dienst (direkter Aufruf) neuen anlegen."""
    out_dir = Path(out_dir)
    if out_dir.exists():
        if any(out_dir.iterdir()):
            raise CadError("TARGET_EXISTS", f"Ausgabeordner '{out_dir.name}' ist nicht leer und wird nicht beschrieben",
                           path=out_dir.name)
        return out_dir
    out_dir = unique_dir(out_dir)
    out_dir.mkdir(parents=True)
    return out_dir


def export_model(model: Model, mb: ModelBuild, out_dir: Path, parts: list[str] | None = None,
                 formats: tuple[str, ...] = ("stl", "step"), step_per_part: bool = False,
                 checks: list[dict[str, Any]] | None = None, root: Path | None = None,
                 stock: dict[str, int] | None = None) -> dict[str, Any]:
    if mb.errors:
        raise CadError("GEOMETRY_INVALID", "Ungültige Geometrie wird nicht exportiert", hint="Prüfbericht ansehen")
    selected = [p for p in model.parts if parts is None or p.id in parts]
    if parts:
        unknown = set(parts) - {p.id for p in model.parts}
        if unknown:
            raise CadError("NOT_FOUND", f"Unbekannte Teile: {', '.join(sorted(unknown))}", ids=sorted(unknown))
    out_dir = _open_out_dir(out_dir)
    run = _Run(out_dir, root)
    exported, excluded, files = [], [], []
    stems = part_file_stems([p.id for p in model.parts if p.role == "print" and p in selected])
    step_solids = []
    mf_objects: list[dict[str, Any]] = []
    bom_rows: list[dict[str, Any]] = []
    count = {p.id: 1 + sum(1 for i in model.assembly.instances if i.part == p.id) for p in model.parts}
    try:
        for p in model.parts:
            if p.role != "print":
                excluded.append({"id": p.id, "reason": "Referenzkörper (role=reference) wird nicht gefertigt"})
                continue
            if p not in selected:
                continue
            pb = mb.parts[p.id]
            name = stems[p.id]
            asm = mb.matrices[p.id]["assembly"]
            prn = mb.matrices[p.id]["print"]
            entry: dict[str, Any] = {"id": p.id, "label": p.label, "assembly_matrix": asm.round(9).tolist(),
                                     "print_matrix": prn.round(9).tolist()}
            if "stl" in formats:
                ps = apply_matrix(pb.solid, prn)
                v = run.stl(ps, f"{name}.stl", f"STL '{p.id}'")
                lo, hi = _bbox(ps)
                cad_size = hi - lo
                dev = float(np.max(np.abs(np.array(v["bbox"]["size"]) - cad_size)))
                v["cad_size"] = [round(float(x), 6) for x in cad_size]
                v["max_size_deviation"] = round(dev, 5)
                v["ok"] = v["closed"] and v["oriented"] and v["normals_agree"] > 0.99 and dev <= STL_TOL + 1e-3
                entry["stl"] = {"file": f"{name}.stl", **v}
                files.append(f"{name}.stl")
            if "3mf" in formats or "bom" in formats:
                ps3 = apply_matrix(pb.solid, prn)
                if "3mf" in formats:
                    v3, t3 = shape_mesh(ps3, STL_TOL, STL_ANG)
                    mf_objects.append({"name": p.label or p.id, "id": p.id, "vertices": v3, "triangles": t3,
                                       "cad_size": (_bbox(ps3)[1] - _bbox(ps3)[0]).tolist()})
                if "bom" in formats:
                    met = solid_metrics(ps3)
                    bom_rows.append({"id": p.id, "label": p.label, "role": "Druckteil", "fertigung": "3D-Druck", "anzahl": count[p.id],
                                     "material": p.material_label, "volume": met.get("volume"), "size": met["bbox"]["size"],
                                     "file": f"{name}.stl" if "stl" in formats else ("teile.3mf" if "3mf" in formats else "")})
            if "step" in formats:
                ws = apply_matrix(pb.solid, asm)
                ws.label = p.label
                step_solids.append(ws)
                if step_per_part:
                    run.step(apply_matrix(pb.solid, prn), f"{name}.step", f"STEP '{p.id}'")
                    entry["step_file"] = f"{name}.step"
                    files.append(f"{name}.step")
            # E-02: Instanzen mit eigener Drucklage als eigene Druckobjekte
            for iid, inf in mb.instances.items():
                if inf["part"] != p.id or "print" not in inf:
                    continue
                ip = apply_matrix(pb.solid, inf["print"])
                ient: dict[str, Any] = {"id": iid, "print_matrix": inf["print"].round(9).tolist()}
                if "stl" in formats:
                    iv = run.stl(ip, f"{name}__{iid}.stl", f"STL '{iid}'")
                    ient["stl"] = {"file": f"{name}__{iid}.stl", **iv}
                    files.append(f"{name}__{iid}.stl")
                if "3mf" in formats:
                    v3, t3 = shape_mesh(ip, STL_TOL, STL_ANG)
                    mf_objects.append({"name": f"{p.label or p.id} ({iid})", "id": iid, "vertices": v3, "triangles": t3,
                                       "cad_size": (_bbox(ip)[1] - _bbox(ip)[0]).tolist()})
                entry.setdefault("instances", []).append(ient)
            exported.append(entry)
        for p in model.parts:
            if parts is not None and p.id not in parts and p.role == "print":
                excluded.append({"id": p.id, "reason": "Nicht ausgewählt"})
        if "bom" in formats:
            need: dict[str, int] = {}
            for p in model.parts:
                if p.library is not None:
                    k = f"{p.library.item}|{p.library.variant or ''}"
                    need[k] = need.get(k, 0) + count[p.id]
            for p in model.parts:
                if p.role == "reference":
                    pb = mb.parts[p.id]
                    met = solid_metrics(pb.solid) if pb.solid is not None else {}
                    if p.library is not None:
                        k = f"{p.library.item}|{p.library.variant or ''}"
                        have = (stock or {}).get(k, 0)
                        st = (f"vorhanden ({have} im Bestand)" if have >= need[k] else
                              f"fehlt {need[k] - have} (Bestand {have}, Bedarf {need[k]})")
                        bom_rows.append({"id": p.id, "label": p.label, "role": "Kaufteil", "anzahl": count[p.id],
                                         "fertigung": f"Kauf/Bestand: {st} · Bibliothek {p.library.item} v{p.library.version}",
                                         "material": p.material_label, "volume": met.get("volume"),
                                         "size": (met.get("bbox") or {}).get("size"), "file": ""})
                        continue
                    bom_rows.append({"id": p.id, "label": p.label, "role": "Referenzkörper", "anzahl": count[p.id],
                                     "fertigung": "nicht gefertigt (Kauf-/Bestandsteil oder Umgebung, ungeprüft)",
                                     "material": p.material_label, "volume": met.get("volume"),
                                     "size": (met.get("bbox") or {}).get("size"), "file": ""})
        threemf_info = None
        if "3mf" in formats and mf_objects:
            fp = out_dir / "teile.3mf"
            res3: dict[str, Any] = {}
            write_new_bytes(fp, threemf_bytes(mf_objects), root, "3MF", verify=lambda tmp: res3.update(verify_3mf(tmp)))
            run.files.append(fp)
            for o, r in zip(mf_objects, res3["objects"]):
                dev = float(np.max(np.abs(np.array(r["size"] if "size" in r else r["bbox"]["size"]) - np.array(o["cad_size"]))))
                r["id"] = o["id"]
                r["max_size_deviation"] = round(dev, 5)
                r["ok"] = r["closed"] and dev <= STL_TOL + 1e-3
            res3["ok"] = res3["ok"] and all(r["ok"] for r in res3["objects"]) and len(res3["objects"]) == len(mf_objects)
            threemf_info = {"file": "teile.3mf", **res3}
            files.append("teile.3mf")
        bom_info = None
        if "bom" in formats:
            fp = out_dir / "stueckliste.csv"
            rows_back: list[dict[str, str]] = []
            write_new_bytes(fp, bom_csv(bom_rows), root, "Stückliste", verify=lambda tmp: rows_back.extend(read_bom(tmp)))
            run.files.append(fp)
            bom_info = {"file": "stueckliste.csv", "rows": len(rows_back), "ok": len(rows_back) == len(bom_rows),
                        "note": "Keine Bestellung, keine Preise. Kaufteile aus der Bibliothek mit Bestandsabgleich (vorhanden/fehlt)."}
            files.append("stueckliste.csv")
        asm_info = None
        if "step" in formats and step_solids:
            comp = Compound(children=step_solids)
            comp.label = "assembly"
            asm_info = {"file": "assembly.step", **run.step(comp, "assembly.step", "STEP-Baugruppe", verify_step)}
            asm_info["ok"] = asm_info["solids"] == len(step_solids)
            files.append("assembly.step")
        manifest = {
            "revision": mb.revision, "units": "mm", "kernel": kernel_versions(),
            "tessellation": {"linear_mm": STL_TOL, "angular_rad": STL_ANG},
            "exported": exported, "excluded": excluded, "assembly_step": asm_info, "threemf": threemf_info,
            "bom": bom_info, "files": files,
            "checks": [{k: c[k] for k in ("id", "status", "message") if k in c} for c in (checks or [])],
            "note": "Geometrie-Export. Profil, Plattenanordnung, Support und Druckfreigabe erfolgen im Slicer.",
        }
        run.json(manifest, "manifest.json")
    except BaseException:
        run.rollback()  # keine halben Exporte: nur die in diesem Lauf freigegebenen Dateien entfernen
        raise
    manifest["dir"] = out_dir.name
    return manifest


# ---------------------------------------------------------------- Passungstest (7.3)

TESTFIT_CLEARANCES = [0.15, 0.20, 0.25, 0.30]
PLUG = (10.0, 6.0, 5.0)
RING_WALL = 2.0
RING_H = 4.0


def testfit_parts() -> list[dict[str, Any]]:
    """Steckstück 10x6x5 und vier offene Prüfringe (2 mm Wand, 4 mm Höhe). Innenmaß = Steckmaß + 2 * Spiel."""
    out = [{"id": "plug", "label": "Steckstück 10 x 6 x 5", "inner": None, "clearance": None,
            "solid": Box(*PLUG, align=(Align.MIN,) * 3)}]
    for i, c in enumerate(TESTFIT_CLEARANCES):
        ix, iy = PLUG[0] + 2 * c, PLUG[1] + 2 * c
        ox, oy = ix + 2 * RING_WALL, iy + 2 * RING_WALL
        ring = Box(ox, oy, RING_H, align=(Align.MIN,) * 3) - Pos(RING_WALL, RING_WALL, -1) * Box(ix, iy, RING_H + 2, align=(Align.MIN,) * 3)
        out.append({"id": f"ring_{int(round(c * 100)):03d}", "label": f"Prüfring Spiel {c:.2f} mm pro Seite",
                    "clearance": c, "inner": [round(ix, 4), round(iy, 4)], "solid": ring})
    return out


def _inner_opening(solid: Any) -> list[float]:
    """Innenmaß am CAD-Körper nachmessen: Innenkontur der oberen Planfläche."""
    from build123d import GeomType
    _, hi = _bbox(solid)
    for f in solid.faces():
        if f.geom_type == GeomType.PLANE and abs(f.normal_at().Z - 1) < 1e-9 and abs(f.center().Z - hi[2]) < 1e-9:
            inner = f.inner_wires()
            if len(inner) == 1:
                lo_i, hi_i = _bbox(inner[0])
                return [round(float(hi_i[0] - lo_i[0]), 6), round(float(hi_i[1] - lo_i[1]), 6)]
    raise CadError("GEOMETRY_INVALID", "Innenöffnung des Prüfrings nicht eindeutig messbar")


def export_testfit(out_dir: Path, revision: str, root: Path | None = None) -> dict[str, Any]:
    out_dir = _open_out_dir(out_dir)
    run = _Run(out_dir, root)
    table = []
    x = 0.0
    try:
        for t in testfit_parts():
            name = f"testfit_{t['id']}.stl"
            s = t["solid"]
            lo, hi = _bbox(s)
            v = run.stl(s, name, f"Spieltest '{t['id']}'")
            row = {"file": name, "id": t["id"], "label": t["label"], "clearance_per_side": t["clearance"],
                   "inner_xy": t["inner"], "outer": [round(float(a), 4) for a in hi - lo], "bed_position_hint_x": x,
                   "print_direction": "+Z, Unterseite auf der Druckfläche", "stl": v}
            if t["inner"]:
                row["inner_measured"] = _inner_opening(s)
            table.append(row)
            x += float(hi[0] - lo[0]) + 5
        manifest = {"model_revision": revision, "kind": "testfit", "units": "mm", "parts": table,
                    "rule": "Innenmaß je Achse = Steckmaß + 2 x Spiel pro Seite",
                    "note": "Ein gutes Ergebnis liefert einen Startwert. Lange Wände, Ecken und Verzug können sich im Original anders verhalten. Keine Druckdauerangabe."}
        run.json(manifest, "manifest.json")
    except BaseException:
        run.rollback()
        raise
    manifest["dir"] = out_dir.name
    return manifest
