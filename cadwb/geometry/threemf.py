"""3MF (Core-Spezifikation) für Slicer-Übergaben und Stückliste.

- Eine Datei `teile.3mf` mit allen gewählten Druckteilen in Drucklage, Einheit Millimeter, je Teil ein Objekt
  mit Name. Gemeinsame Ecken werden zusammengeführt, damit das Netz geschlossen ist.
- Der Inhalt ist deterministisch (feste Zeitstempel im Archiv).
- `verify_3mf` liest die Datei unabhängig vom Schreiber wieder ein (Zip + XML) und prüft Einheit, Objektzahl,
  Dreiecke, Geschlossenheit (jede Kante genau zweimal, gegenläufig) und Abmessungen.
"""
from __future__ import annotations

import csv
import io
import zipfile
from pathlib import Path
from typing import Any
from xml.etree import ElementTree as ET

import numpy as np

from ..core.errors import CadError

NS = "http://schemas.microsoft.com/3dmanufacturing/core/2015/02"
_FIXED = (2026, 1, 1, 0, 0, 0)

CONTENT_TYPES = ('<?xml version="1.0" encoding="UTF-8"?>\n'
                 '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
                 '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>'
                 '<Default Extension="model" ContentType="application/vnd.ms-package.3dmanufacturing-3dmodel+xml"/>'
                 '</Types>')
RELS = ('<?xml version="1.0" encoding="UTF-8"?>\n'
        '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
        '<Relationship Target="/3D/3dmodel.model" Id="rel0" '
        'Type="http://schemas.microsoft.com/3dmanufacturing/2013/01/3dmodel"/></Relationships>')


def shape_mesh(shape: Any, tol: float, ang: float) -> tuple[np.ndarray, np.ndarray]:
    """Vernetzung (OCCT) mit zusammengeführten Ecken (Rundung auf 1e-6 mm)."""
    verts, tris = shape.tessellate(tol, ang)
    v = np.array([[p.X, p.Y, p.Z] for p in verts], dtype=np.float64)
    t = np.asarray(tris, dtype=np.int64).reshape(-1, 3)
    if len(t) == 0:
        raise CadError("GEOMETRY_INVALID", "Vernetzung ergab keine Dreiecke")
    key = np.round(v, 6)
    uniq, inv = np.unique(key, axis=0, return_inverse=True)
    t2 = inv.reshape(-1)[t]
    keep = (t2[:, 0] != t2[:, 1]) & (t2[:, 1] != t2[:, 2]) & (t2[:, 0] != t2[:, 2])  # entartete Dreiecke
    return uniq, t2[keep]


def threemf_bytes(objects: list[dict[str, Any]]) -> bytes:
    """objects: [{"name", "vertices" (n,3), "triangles" (m,3)}] in mm."""
    root = ET.Element("model", {"unit": "millimeter", "xml:lang": "de-DE", "xmlns": NS})
    meta = ET.SubElement(root, "metadata", {"name": "Application"})
    meta.text = "KOMBA Factory"
    res = ET.SubElement(root, "resources")
    build = ET.SubElement(root, "build")
    for i, o in enumerate(objects, start=1):
        ob = ET.SubElement(res, "object", {"id": str(i), "type": "model", "name": o["name"]})
        mesh = ET.SubElement(ob, "mesh")
        vs = ET.SubElement(mesh, "vertices")
        for x, y, z in o["vertices"]:
            ET.SubElement(vs, "vertex", {"x": f"{x:.6f}", "y": f"{y:.6f}", "z": f"{z:.6f}"})
        ts = ET.SubElement(mesh, "triangles")
        for a, b, c in o["triangles"]:
            ET.SubElement(ts, "triangle", {"v1": str(int(a)), "v2": str(int(b)), "v3": str(int(c))})
        ET.SubElement(build, "item", {"objectid": str(i)})
    xml = b'<?xml version="1.0" encoding="UTF-8"?>\n' + ET.tostring(root, encoding="utf-8")
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
        for name, data in (("[Content_Types].xml", CONTENT_TYPES.encode()), ("_rels/.rels", RELS.encode()),
                           ("3D/3dmodel.model", xml)):
            zi = zipfile.ZipInfo(name, _FIXED)
            zi.compress_type = zipfile.ZIP_DEFLATED
            z.writestr(zi, data)
    return buf.getvalue()


def verify_3mf(path: Path) -> dict[str, Any]:
    """Unabhängiges Zurücklesen (ohne den Schreiber)."""
    with zipfile.ZipFile(path) as z:
        names = set(z.namelist())
        if "3D/3dmodel.model" not in names or "[Content_Types].xml" not in names:
            raise CadError("WRITE_FAILED", "3MF unvollständig (Modellteil oder Content-Types fehlen)")
        for n in names:
            if n.startswith("/") or ".." in n.split("/"):
                raise CadError("WRITE_FAILED", "3MF enthält ungültige Pfade")
        raw = z.read("3D/3dmodel.model")
    if b"<!DOCTYPE" in raw[:4096].upper() or b"<!ENTITY" in raw.upper():
        raise CadError("WRITE_FAILED", "3MF enthält DOCTYPE/ENTITY und wird nicht gelesen")  # XXE/Entity-Expansion
    root = ET.fromstring(raw)
    q = f"{{{NS}}}"
    unit = root.get("unit")
    objs = []
    for ob in root.iter(q + "object"):
        vs = np.array([[float(v.get("x")), float(v.get("y")), float(v.get("z"))] for v in ob.iter(q + "vertex")])
        ts = np.array([[int(t.get("v1")), int(t.get("v2")), int(t.get("v3"))] for t in ob.iter(q + "triangle")], dtype=np.int64)
        e = np.concatenate([ts[:, [0, 1]], ts[:, [1, 2]], ts[:, [2, 0]]])
        directed = {(int(a), int(b)) for a, b in e}
        closed = len(directed) == len(e) and all((b, a) in directed for a, b in directed)
        lo, hi = vs.min(axis=0), vs.max(axis=0)
        objs.append({"name": ob.get("name"), "vertices": int(len(vs)), "triangles": int(len(ts)), "closed": bool(closed),
                     "bbox": {"min": [round(float(x), 6) for x in lo], "max": [round(float(x), 6) for x in hi],
                              "size": [round(float(x), 6) for x in hi - lo]}})
    items = len(list(root.iter(q + "item")))
    return {"unit": unit, "objects": objs, "items": items,
            "ok": unit == "millimeter" and items == len(objs) and all(o["closed"] for o in objs)}


BOM_COLUMNS = ["Pos", "Teil-ID", "Bezeichnung", "Rolle", "Fertigung", "Anzahl", "Material", "Volumen [mm³]",
               "Abmessungen Drucklage [mm]", "Datei"]


def bom_csv(rows: list[dict[str, Any]]) -> bytes:
    """Stückliste als CSV (Semikolon, UTF-8 mit BOM für Tabellenprogramme). Keine Bestellung, keine Preise."""
    buf = io.StringIO(newline="")
    w = csv.writer(buf, delimiter=";", lineterminator="\r\n")
    w.writerow(BOM_COLUMNS)
    for i, r in enumerate(rows, start=1):
        w.writerow([i, r["id"], r["label"], r["role"], r["fertigung"], r["anzahl"], r.get("material") or "",
                    "" if r.get("volume") is None else f"{r['volume']:.2f}".replace(".", ","),
                    " × ".join(f"{x:.2f}".replace(".", ",") for x in r["size"]) if r.get("size") else "", r.get("file") or ""])
    return ("﻿" + buf.getvalue()).encode("utf-8")


def read_bom(path: Path) -> list[dict[str, str]]:
    text = path.read_bytes().decode("utf-8-sig")
    return list(csv.DictReader(io.StringIO(text, newline=""), delimiter=";"))
