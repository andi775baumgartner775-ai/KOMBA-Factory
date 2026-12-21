"""Printable components and mating geometry for the dimensional catalog."""

from math import cos, sin, sqrt, tau

from .hardware import hardware, rows
from .library import box, cyl, part, polygon, prism
from .templates import R, add, mul


def components(register):
    gap = R("gap")
    length = R("length")

    def fit(d):
        return add(d, mul(2, gap))

    def add_part(uid, label, group, features, inputs=(), note=""):
        register(uid, label, group, [part("body", label, *features)], inputs, None, note)

    def hole(d, h, x=0, y=0, z=-1):
        return cyl(d, h, [x, y, z], "cut_")

    # Matching seats are separate printable parts, with bottom shoulder and two mounting holes.
    for key, ref in hardware().items():
        if ref["group"] not in ("Kugellager", "Zylinderrollenlager"):
            continue
        d, D, B = (ref["dimensions"][field] for field in ("inner", "outer", "width"))
        add_part(
            "seat_" + key[4:],
            "Lagerbock " + ref["label"],
            "Lageraufnahmen",
            [
                box([D + 26, D + 8, B + 3], [-D / 2 - 13, -D / 2 - 4, 0]),
                hole(fit(D), B + 1, 0, 0, 3),
                hole((d + D) / 2, 5),
                *[hole(4.5, B + 5, s * (D / 2 + 7)) for s in (-1, 1)],
            ],
            ["gap"],
            f"Passend zu {key}. Lager ab Z=3 mm. Bundfreigang, Sicherung und Passung prüfen.",
        )
    for row in rows("hex_nut"):
        if "iso4032:s" not in row:
            continue
        d = float(row["Size"][1:].split("-")[0])
        if d > 12:
            continue
        s, h = float(row["iso4032:s"]), float(row["iso4032:m"])
        hexagon = [[mul(v, fit(s)) for v in point] for point in polygon(6, 1 / sqrt(3))]
        for key, label, base in [
            ("trap", "Mutternaufnahme", cyl(s * 1.3 + 6, h + 4)),
            ("grip", "Sternmutter", prism(polygon(7, s + 10, s * 0.75 + 4), h + 4)),
        ]:
            add_part(
                key + "_" + row["Size"].lower().replace("-", "_").replace(".", "_"),
                label + " " + row["Size"],
                "Schraubverbindungen",
                [base, hole(fit(d), h + 6), prism(hexagon, h + 1, [0, 0, 4], "cut_")],
                ["gap"],
                f"Sechskant für ISO 4032, SW {s:g} mm. Mutter von oben einsetzen.",
            )
    for size, pitch in [
        (25, 20),
        (30, 24),
        (40, 32),
        (50, 40),
        (60, 50),
        (70, 60),
        (80, 71.5),
        (92, 82.5),
        (120, 105),
        (140, 124.5),
    ]:
        screw = 3.4 if size <= 60 else 4.5
        holes = [hole(screw, 6, a * pitch / 2, b * pitch / 2) for a in (-1, 1) for b in (-1, 1)]
        add_part(
            f"fan_{size}",
            f"Lüfterrahmen {size} mm",
            "Kühlung",
            [box([size + 4, size + 4, 3], [-size / 2 - 2, -size / 2 - 2, 0]), hole(size - 5, 6), *holes],
            [],
            f"Quadratisches Lochbild {pitch:g} mm. Bohrung Ø {screw} mm. Am Lüfter nachmessen.",
        )
    for n, pitch, shaft in [(8, 16, 16), (11, 23, 23), (14, 26, 23), (17, 31, 23), (23, 47.14, 39)]:
        half = pitch / 2 + 8
        add_part(
            f"stepper_{n}",
            f"Motorplatte NEMA {n}",
            "Antrieb",
            [
                box([2 * half, 2 * half, 5], [-half, -half, 0]),
                hole(shaft, 7),
                *[
                    hole(5.5 if n == 23 else 3.5, 7, s * pitch / 2, t * pitch / 2)
                    for s in (-1, 1)
                    for t in (-1, 1)
                ],
            ],
            [],
            f"Lochabstand {pitch:g} mm, Zentrieröffnung Ø {shaft} mm. Muster vor Montage abgleichen.",
        )
    for size in (6, 8, 10, 12, 16, 20, 25, 32):
        add_part(
            f"clamp_{size}",
            f"Rohrschelle Ø {size} mm",
            "Befestigung",
            [
                box([size + 24, size + 8, 12], [-size / 2 - 12, -size / 2 - 4, 0]),
                hole(fit(size), 15),
                box([2, size, 15], [-1, 0, -1], "cut_"),
                *[hole(4.4, 15, s * (size / 2 + 6)) for s in (-1, 1)],
            ],
            ["gap"],
            "Geschlitzte Rohrführung mit zwei Befestigungsbohrungen. Rohr axial montieren.",
        )
    for size in [4, 5, 6, 8, 10, 12]:
        add_part(
            f"shaft_{size}",
            f"Stellring Ø {size} mm",
            "Antrieb",
            [cyl(size + 12, 10), hole(fit(size), 12), dict(hole(3.3, size + 14, -1, 0, 5), axis="X")],
            ["gap"],
            "Radiale Kernbohrung für M4. Gewinde nachschneiden.",
        )
    for n in [2, 3, 4, 5, 6]:
        add_part(
            f"cables_{n}",
            f"Kabelkamm {n}-fach",
            "Kabelmanagement",
            [
                box([10 * n + 12, 8, 14]),
                *[box([6, 10, 10], [8 + 10 * i, -1, 5], "cut_") for i in range(n)],
                *[hole(3.4, 16, x, 4) for x in (4, 10 * n + 8)],
            ],
            [],
            "Offene Kanäle für Leitungen bis 6 mm.",
        )
    for kind, points in [
        ("L", [(0, 0), (20, 0), (20, 3), (3, 3), (3, 20), (0, 20)]),
        ("U", [(0, 0), (20, 0), (20, 16), (17, 16), (17, 3), (3, 3), (3, 16), (0, 16)]),
        ("T", [(0, 0), (24, 0), (24, 3), (14, 3), (14, 18), (10, 18), (10, 3), (0, 3)]),
        (
            "H",
            [
                (0, 0),
                (3, 0),
                (3, 8),
                (17, 8),
                (17, 0),
                (20, 0),
                (20, 20),
                (17, 20),
                (17, 12),
                (3, 12),
                (3, 20),
                (0, 20),
            ],
        ),
        ("Z", [(0, 0), (14, 0), (14, 13), (25, 13), (25, 16), (11, 16), (11, 3), (0, 3)]),
    ]:
        add_part("profile_" + kind.lower(), kind + "-Profil", "Profile", [prism(points, length)], ["length"])
    for n in (3, 4, 5, 6, 8):
        add_part(
            f"hub_{n}",
            f"Mitnehmerflansch {n} Loch",
            "Antrieb",
            [
                cyl(46, 4),
                cyl(16, 12, mode="add_"),
                hole(R("bore"), 14),
                *[hole(4.4, 6, 17 * cos(tau * i / n), 17 * sin(tau * i / n)) for i in range(n)],
            ],
            ["bore"],
            "Lochkreis Ø 34 mm.",
        )
