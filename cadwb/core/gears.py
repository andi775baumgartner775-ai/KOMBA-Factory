"""Module 2, 20 degree external spur gears. Approximate involutes with polygon segments."""

from math import acos, cos, pi, radians, sin, tan, tau

from .library import cyl, part, prism
from .templates import R

PRESSURE = radians(20)
RELIEF = 0.14  # mm removed per flank at the pitch circle


def outline(teeth, phase=0):
    # For module 2 the reference radius in mm equals the tooth count.
    base = teeth * cos(PRESSURE)
    root, tip = teeth - 2.5, teeth + 2
    points = []

    def point(r, a):
        return [round(r * cos(a), 7), round(r * sin(a), 7)]

    def half_width(r):
        angle = acos(min(1, base / r))
        return (pi / 2 - RELIEF) / teeth + tan(PRESSURE) - PRESSURE - (tan(angle) - angle)

    radii = [root] + [base + (tip - base) * i / 4 for i in range(5)]
    for i in range(teeth):
        a = tau * i / teeth + phase
        points.extend(point(r, a - half_width(r)) for r in radii)
        points.extend(point(r, a + half_width(r)) for r in reversed(radii))
    return points


def rack_outline():
    half = pi / 2 - RELIEF
    pts = [[-37, -27], [37, -27], [37, -20.5]]
    for i in range(5, -6, -1):
        for sign, h in [(1, -2.5), (1, 2), (-1, 2), (-1, -2.5)]:
            pts.append([i * tau + sign * (half - h * tan(PRESSURE)), h - 18])
    return pts + [[-37, -20.5]]


def gears(register):
    def wheel(key, n, phase=0):
        return part(key, f"Stirnrad Z{n}", prism(outline(n, phase), 6), cyl(R("bore"), 8, [0, 0, -1], "cut_"))

    note = "Modul 2, 20° Eingriffswinkel. Polygonale Evolventennäherung mit Flankenspiel. Eine Zahnteilung geprüft. Lagerung ergänzen."
    for n in (24, 36):
        driven = wheel("wheel", n, pi / n)
        driven["assembly_pose"] = {"translation": [18 + n, 0, 0]}
        register(
            f"spur_18_{n}",
            f"Stirnradgetriebe 18:{n}",
            "Getriebe",
            [wheel("pinion", 18), driven],
            ["bore"],
            {"axis": "gears", "end": 20, "index": 0, "teeth": n},
            note + f" Achsabstand {18 + n} mm.",
        )
    register(
        "rack_pinion",
        "Zahnstange mit Ritzel Z18",
        "Getriebe",
        [wheel("pinion", 18), part("rack", "Zahnstange", prism(rack_outline(), 6))],
        ["bore"],
        {"axis": "rack", "end": 20, "index": 0},
        note + " Schiene extern in X führen.",
    )
