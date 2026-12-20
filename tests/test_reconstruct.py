"""C-10: parametrische Rekonstruktion aus Netzen mit Restnetz und Abweichung."""
import math
import os
import tempfile

import pytest

from cadwb.core.errors import CadError
from cadwb.geometry.reconstruct import reconstruct_bytes


def stl_of(shape, tol=0.01):
    from build123d import export_stl
    fd, p = tempfile.mkstemp(suffix=".stl")
    os.close(fd)
    try:
        export_stl(shape, p, tolerance=tol, angular_tolerance=0.05)
        return open(p, "rb").read()
    finally:
        os.unlink(p)


def stepped_plate():
    from build123d import Align, Box, Cylinder, Pos
    a = (Align.MIN, Align.MIN, Align.MIN)
    s = Box(60, 40, 4, align=a) + Pos(10, 10, 4) * Box(20, 20, 6, align=a)            # Grundplatte + Absatz
    for x, y in ((6, 6), (54, 6), (54, 34), (6, 34)):
        s -= Pos(x, y, 0) * Cylinder(1.7, 4, align=(Align.CENTER, Align.CENTER, Align.MIN))   # Bohrbild 4 × Ø3,4
    return s


def test_prismatic_plate_with_step_and_hole_pattern():
    r = reconstruct_bytes(stl_of(stepped_plate()), "stl")
    assert r["axis"] == "Z" and r["plane"] == "XY" and r["prismatic_share"] > 0.9999
    assert r["levels"] == pytest.approx([0, 4, 10]) and r["features"] == 2
    f0, f1 = r["part"]["features"]
    assert f0["op"] == "extrude" and f1["op"] == "add_extrude" and f1["sketch"]["plane"]["offset"] == pytest.approx(4)
    assert sum(e["type"] == "line" for e in f0["sketch"]["entities"]) == 4      # Rechteck: kollineare Punkte zusammengelegt
    assert sum(e["type"] == "line" for e in f1["sketch"]["entities"]) == 4
    (hp,) = r["hole_patterns"]
    assert hp["diameter"] == pytest.approx(3.4, abs=0.01) and hp["count"] == 4
    exact = 60 * 40 * 4 + 20 * 20 * 6 - 4 * math.pi * 1.7 ** 2 * 4
    assert r["volume"]["reconstruction"] == pytest.approx(exact, rel=1e-4)
    assert r["status"] in ("exakt", "angenähert") and r["residual"]["share"] < 1e-3
    assert r["deviation"]["max"] < 0.02 and r["deviation"]["bbox_delta"] < 1e-3
    assert any("2,5D" in x for x in r["limits"]) and "Restnetz" in r["method"]
    # Rekonstruiertes Teil baut im Programm als normales Teil
    from cadwb.geometry.ops import op_build
    b = op_build({"schema_version": 1, "units": "mm", "parameters": {}, "parts": [r["part"]]}, mesh=False)
    assert b["parts"]["rekonstruktion"]["metrics"]["volume"] == pytest.approx(exact, rel=1e-4)


def test_axis_detection_along_x_and_exact_polygon():
    from build123d import Align, Box, Pos
    a = (Align.MIN, Align.MIN, Align.MIN)
    s = Box(30, 20, 10, align=a) - Pos(0, 5, 5) * Box(30, 10, 5, align=a)   # U-Profil entlang X
    r = reconstruct_bytes(stl_of(s), "stl")
    assert r["axis"] == "X" and r["plane"] == "YZ" and r["features"] == 1
    assert r["status"] == "exakt" and r["residual"]["share"] < 1e-9 and r["deviation"]["max"] < 1e-3
    assert r["volume"]["reconstruction"] == pytest.approx(30 * 20 * 10 - 30 * 10 * 5, rel=1e-9)
    assert "residual_mesh" not in r


def test_chamfer_stays_in_residual_mesh_with_deviation():
    from build123d import Align, Box, chamfer
    b = Box(40, 30, 10, align=(Align.MIN, Align.MIN, Align.MIN))
    s = chamfer(b.edges().group_by()[-1], 2)     # Fase an den oberen Kanten: nicht 2,5D
    r = reconstruct_bytes(stl_of(s), "stl")
    assert r["prismatic_share"] < 0.999            # keine Achse beschreibt die Fasen vollständig
    assert r["status"] in ("angenähert", "teilweise") and r["residual"]["share"] > 1e-3
    assert r["residual_mesh"]["positions"] and any("Restnetz" in n for n in r["notes"]) and r["deviation"]["max"] > 0.1
    with pytest.raises(CadError):
        reconstruct_bytes(b"x", "dxf")
