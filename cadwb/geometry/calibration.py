"""Etappe F: Kalibrierkörper mit Sollwerten je Messstelle (Achsmaß, Bohrung, Presssitz, Überhang, Brücke).

Jede Messstelle trägt Art, Richtung und Soll; das Manifest dient als Vorlage einer Messreihe.
Die Sollwerte werden am erzeugten CAD-Körper nachgemessen (Volumen/Abmessungen), nicht nur behauptet.
"""
from __future__ import annotations

import math
from pathlib import Path
from typing import Any

from build123d import Align, Box, Cylinder, Polyline, Pos, Rot, extrude, make_face

MIN = (Align.MIN,) * 3
CAL_FILES = ["kal_achsen.stl", "kal_bohrungen.stl", "kal_presssitz_stift.stl", "kal_presssitz_platte.stl",
             "kal_ueberhang.stl", "kal_bruecke.stl"]
HOLES = (3.0, 5.0, 8.0, 10.0)
PRESS = (0.05, 0.10, 0.15, 0.20)  # Übermaß im Durchmesser
ANGLES = (30, 40, 50, 60, 70)  # Überhang zur Senkrechten
SPANS = (10, 20, 30, 40, 50)


def _axes() -> tuple[Any, list[dict[str, Any]]]:
    """Treppe: Stufen 10/20/40 mm in X, 10/20/40 in Y (gestaffelt), Höhen 5/10/20 in Z."""
    s = Box(40, 10, 5, align=MIN) + Pos(0, 10, 0) * Box(20, 10, 10, align=MIN) + Pos(0, 20, 0) * Box(10, 20, 20, align=MIN)
    pts = [{"id": f"x{l}", "art": "mass", "richtung": "X", "soll": float(l), "wo": f"Stufe {i + 1} Länge X"} for i, l in enumerate((40, 20, 10))]
    pts += [{"id": "y40", "art": "mass", "richtung": "Y", "soll": 40.0, "wo": "Gesamttiefe Y"},
            {"id": "y20", "art": "mass", "richtung": "Y", "soll": 20.0, "wo": "Turm Tiefe Y"}]
    pts += [{"id": f"z{h}", "art": "mass", "richtung": "Z", "soll": float(h), "wo": f"Stufenhöhe {h}"} for h in (5, 10, 20)]
    return s, pts


def _holes() -> tuple[Any, list[dict[str, Any]]]:
    plate = Box(70, 18, 4, align=MIN)
    pts = []
    x = 8.0
    for d in HOLES:
        plate -= Pos(x, 9, -1) * Cylinder(d / 2, 6, align=(Align.CENTER, Align.CENTER, Align.MIN))
        pts.append({"id": f"bohrung_{int(d)}", "art": "mass", "richtung": "Bohrung", "soll": d, "wo": f"Bohrung ⌀{d:g} bei x={x:g}"})
        x += d + 8
    return plate, pts


def _press() -> tuple[Any, Any, list[dict[str, Any]]]:
    pin = Cylinder(2.5, 12, align=(Align.CENTER, Align.CENTER, Align.MIN))
    plate = Box(48, 12, 6, align=MIN)
    pts = []
    for i, u in enumerate(PRESS):
        x = 6 + i * 12
        plate -= Pos(x, 6, -1) * Cylinder((5 - u) / 2, 8, align=(Align.CENTER, Align.CENTER, Align.MIN))
        pts.append({"id": f"press_{int(round(u * 100)):03d}", "art": "presssitz", "soll": u, "wo": f"Loch {i + 1}: ⌀{5 - u:.2f} für Stift ⌀5"})
    return pin, plate, pts


def _overhang() -> tuple[Any, list[dict[str, Any]]]:
    base = Box(len(ANGLES) * 12, 10, 2, align=MIN)
    pts = []
    for i, a in enumerate(ANGLES):
        h = 8.0
        dx = h * math.tan(math.radians(a))
        prof = make_face(Polyline((0, 0), (2, 0), (2 + dx, h), (dx, h), (0, 0)))  # XZ-Profil: Rampe a° zur Senkrechten
        wedge = extrude(prof, 6)
        base += Pos(i * 12 + 1, 8, 2) * Rot(90, 0, 0) * wedge
        pts.append({"id": f"ueberhang_{a}", "art": "ueberhang", "soll": float(a), "wo": f"Rampe {i + 1}: {a}° zur Senkrechten"})
    return base, pts


def _bridge() -> tuple[Any, list[dict[str, Any]]]:
    s = None
    pts = []
    x = 0.0
    for sp in SPANS:
        b = Pos(x, 0, 0) * Box(3, 6, 6, align=MIN) + Pos(x + 3 + sp, 0, 0) * Box(3, 6, 6, align=MIN) + Pos(x, 0, 6) * Box(sp + 6, 6, 1.2, align=MIN)
        s = b if s is None else s + Pos(0, 0, 0) * b
        pts.append({"id": f"bruecke_{sp}", "art": "bruecke", "soll": float(sp), "wo": f"Brücke {sp} mm Spannweite"})
        x += sp + 10
    base = Box(x - 4, 6, 0.6, align=MIN)  # dünne Verbindung, damit ein Körper entsteht
    return base + s, pts


def calibration_bodies() -> list[dict[str, Any]]:
    a, pa = _axes()
    h, ph = _holes()
    pin, pl, pp = _press()
    o, po = _overhang()
    b, pb = _bridge()
    return [
        {"file": "kal_achsen.stl", "label": "Achsmaß-Treppe", "solid": a, "punkte": pa},
        {"file": "kal_bohrungen.stl", "label": "Bohrungslehre", "solid": h, "punkte": ph},
        {"file": "kal_presssitz_stift.stl", "label": "Presssitz Stift ⌀5", "solid": pin, "punkte": []},
        {"file": "kal_presssitz_platte.stl", "label": "Presssitz Platte", "solid": pl, "punkte": pp},
        {"file": "kal_ueberhang.stl", "label": "Überhangrampen", "solid": o, "punkte": po},
        {"file": "kal_bruecke.stl", "label": "Brückenreihe", "solid": b, "punkte": pb},
    ]


def export_calibration(out_dir: Path, revision: str, root: Path | None = None) -> dict[str, Any]:
    from .build import _bbox
    from .export import _open_out_dir, _Run
    out_dir = _open_out_dir(out_dir)
    run = _Run(out_dir, root)
    table = []
    try:
        for c in calibration_bodies():
            s = c["solid"]
            if len(list(s.solids())) != 1 or not s.is_valid:
                from ..core.errors import CadError
                raise CadError("GEOMETRY_INVALID", f"Kalibrierkörper '{c['label']}' ist kein einzelner gültiger Körper")
            lo, hi = _bbox(s)
            v = run.stl(s, c["file"], f"Kalibrierkörper '{c['label']}'")
            table.append({"file": c["file"], "label": c["label"], "size": [round(float(x), 4) for x in hi - lo],
                          "volume": round(float(s.volume), 4), "punkte": c["punkte"], "stl": v})
        manifest = {"model_revision": revision, "kind": "kalibrierung", "units": "mm", "bodies": table,
                    "note": "Messwerte in eine Messreihe übernehmen (Soll vorbelegt). Vorschläge ändern nie automatisch ein Profil."}
        run.json(manifest, "manifest.json")
    except BaseException:
        run.rollback()
        raise
    manifest["dir"] = out_dir.name
    return manifest
