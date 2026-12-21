"""Parametric recipes. All output uses the same declarative schema as hand-built models."""

from math import cos, sin, tau

from .templates import R, add, enclosure, mul, plate, sub


def box(size, at=(0, 0, 0), mode=""):
    return {"op": mode + "box", "size": size, "at": at}


def cyl(d, h, at=(0, 0, 0), mode=""):
    return {"op": mode + "cylinder", "diameter": d, "height": h, "at": at}


def prism(points, h, at=(0, 0, 0), mode=""):
    return {"op": mode + "prism", "points": points, "height": h, "at": at}


def turn(points):
    return {"op": "revolve", "points": points}


def part(key, label, *features):
    return {"id": key, "label": label, "features": [dict(f, id=f"f{i}") for i, f in enumerate(features)]}


def polygon(n, r, inner=None):
    count = n if inner is None else 2 * n
    return [
        [round((inner if inner is not None and i % 2 else r) * fn(tau * i / count), 7) for fn in (cos, sin)]
        for i in range(count)
    ]


def recipes():
    result = {}
    gap, length, bore = R("gap"), R("length"), R("bore")
    params = {
        "gap": {"value": 0.25, "min": 0.1, "max": 0.6, "kind": "clearance", "label": "Spiel pro Seite"},
        "length": {"value": 24, "min": 12, "max": 100, "label": "Länge"},
        "bore": {"value": 5, "min": 2, "max": 8, "label": "Bohrung"},
        "wall": {"value": 2, "min": 1, "max": 4, "kind": "wall", "label": "Wand"},
    }

    def register(key, label, group, parts, inputs=(), motion=None, note=""):
        result[key] = {
            "id": key,
            "label": label,
            "group": group,
            "version": 1,
            "note": note,
            "motion": motion,
            "model": {
                "schema_version": 1,
                "units": "mm",
                "parts": parts,
                "parameters": {i: params[i] for i in inputs},
            },
        }

    def single(key, label, features, inputs=(), group="Bauteile"):
        register(key, label, group, [part(key, label, *features)], inputs)

    def hole(h):
        return cyl(bore, add(h, 2), (0, 0, -1), "cut_")

    def fit(d):
        return add(d, mul(2, gap))

    def move(axis, end, index=1):
        return {"axis": axis, "end": end, "index": index}

    for key, label, make in [("plate", "Grundplatte", plate), ("enclosure", "Gehäuse mit Deckel", enclosure)]:
        register(key, label, "Gehäuse", [])
        result[key]["model"] = make()

    for key, label, profile in [
        ("bearing", "Gleitlager", [(5, 0), (8, 0), (8, 12), (5, 12)]),
        ("flange", "Bundlager", [(5, 0), (11, 0), (11, 3), (8, 3), (8, 12), (5, 12)]),
        ("guide", "Linearbuchse", [(5, 0), (9, 0), (9, 22), (5, 22)]),
    ]:
        ring = turn([(add(x, gap) if x == 5 else x, z) for x, z in profile])
        register(
            key,
            label,
            "Lager",
            [part("sleeve", label, ring), part("shaft", "Welle", cyl(10, 36))],
            ["gap"],
            move("Z", -10) if key == "guide" else move("RZ", 360),
            "Welle getrennt drucken und axial einsetzen.",
        )
    for key, label, shape in [
        ("dovetail", "Schwalbenschwanz", [(-4, -4), (4, -4), (7, 4), (-7, 4)]),
        ("square", "Vierkantführung", [(-5, -5), (5, -5), (5, 5), (-5, 5)]),
        ("hex", "Sechskantkupplung", polygon(6, 6)),
        ("keyed", "Passfederführung", [(-5, -4), (5, -4), (5, 4), (2, 4), (2, 6), (-2, 6), (-2, 4), (-5, 4)]),
        ("tee", "T-Führung", [(-3, -6), (3, -6), (3, 2), (7, 2), (7, 6), (-7, 6), (-7, 2), (-3, 2)]),
    ]:
        # Offset orthogonal faces, radial expansion on the hexagonal profile.
        outer = [[add(x, gap) if x > 0 else sub(x, gap), add(y, gap) if y > 0 else sub(y, gap)] for x, y in shape]
        if key == "dovetail":
            outer = [
                [add(x, mul(1.5, gap)) if x > 0 else sub(x, mul(1.5, gap)), add(y, gap) if y > 0 else sub(y, gap)]
                for x, y in shape
            ]
        if key in ("keyed", "tee"):
            # Offset shoulders toward the narrow region.
            for i, (_, y) in enumerate(shape):
                if (key == "tee" and y == 2) or (key == "keyed" and y == 4):
                    outer[i][1] = sub(y, gap) if key == "tee" else add(y, gap)
        register(
            key,
            label,
            "Führungen",
            [
                part("guide", "Aufnahme", box([22, 20, 12], [-11, -10, 0]), prism(outer, 14, [0, 0, -1], "cut_")),
                part("slide", "Schieber", prism(shape, length)),
            ],
            ["length", "gap"],
            move("Z", -6),
            "Axial einschieben. Spiel in X/Y, an Schrägen abweichender Normalabstand.",
        )
    register(
        "hinge",
        "Steckscharnier",
        "Gelenke",
        [
            part(
                "fixed",
                "Festes Blatt",
                cyl(12, 10),
                box([18, 4, 10], [-20, -2, 0], "add_"),
                cyl(fit(5), 12, [0, 0, -1], "cut_"),
            ),
            part(
                "leaf",
                "Schwenkblatt",
                cyl(12, 10, [0, 0, add(10, gap)]),
                box([18, 4, 10], [2, -2, add(10, gap)], "add_"),
                cyl(fit(5), 13, [0, 0, 9], "cut_"),
            ),
            part("pin", "Achse", cyl(5, 24)),
        ],
        ["gap"],
        move("RZ", 180),
        "Lose Achse separat sichern.",
    )
    register(
        "crank",
        "Kurbel mit Achse",
        "Gelenke",
        [
            part("shaft", "Lagerzapfen", cyl(6, 10)),
            part(
                "arm",
                "Kurbel",
                box([36, 12, 6], [-6, -6, 0]),
                cyl(fit(6), 8, [0, 0, -1], "cut_"),
                cyl(7, 12, [24, 0, 6], "add_"),
            ),
        ],
        ["gap"],
        move("RZ", 360),
    )
    register(
        "telescope",
        "Teleskoprohr",
        "Führungen",
        [
            part("outer", "Außenrohr", cyl(20, length), cyl(fit(14), add(length, 2), [0, 0, -1], "cut_")),
            part("inner", "Innenrohr", cyl(14, length), cyl(10, add(length, 2), [0, 0, -1], "cut_")),
        ],
        ["gap", "length"],
        move("Z", 8),
    )
    register(
        "lid",
        "Steckdeckel rund",
        "Gehäuse",
        [
            part("pot", "Dose", cyl(36, 24), cyl(32, 23, [0, 0, 2], "cut_")),
            part("cap", "Deckel", cyl(36, 2, [0, 0, 24]), cyl(sub(32, mul(2, gap)), 4, [0, 0, 20], "add_")),
        ],
        ["gap"],
        move("Z", 8),
        "Deckel zum Druck umdrehen.",
    )
    result["lid"]["model"]["parts"][1]["print_pose"] = {"rotation": [180, 0, 0], "translation": [0, 0, 26]}
    for key, label, features in [
        ("spacer", "Distanzhülse", [cyl(12, length), hole(length)]),
        ("standoff", "Sechskant-Abstandhalter", [prism(polygon(6, 7), length), hole(length)]),
        ("boss", "Schraubdom mit Fuß", [cyl(18, 3), cyl(12, length, mode="add_"), hole(length)]),
        ("handle", "Sterngriff", [prism(polygon(8, 16, 11), 8), cyl(14, length, mode="add_"), hole(length)]),
        ("knob", "Rändelknopf", [prism(polygon(32, 13, 12), length), hole(length)]),
    ]:
        single(key, label, features, ["bore", "length"])
    for key, label, profile in [
        ("roller", "Laufrolle", [(0, 0), (12, 0), (14, 2), (14, 10), (12, 12), (0, 12)]),
        ("pulley", "Seilrolle", [(0, 0), (15, 0), (15, 3), (11, 6), (15, 9), (15, 12), (0, 12)]),
        ("wheel", "Spurkranzrad", [(0, 0), (16, 0), (16, 2), (13, 2), (13, 12), (0, 12)]),
        ("reel", "Spule", [(0, 0), (20, 0), (20, 2), (8, 2), (8, 20), (20, 20), (20, 22), (0, 22)]),
        ("washer", "Unterlegscheibe", [(0, 0), (8, 0), (8, 2), (0, 2)]),
        ("foot", "Kegelfuß", [(0, 0), (15, 0), (9, 10), (0, 10)]),
    ]:
        single(key, label, [turn(profile), hole(24)], ["bore"])
    single("tube", "Rohr", [cyl(add(bore, mul(2, R("wall"))), length), hole(length)], ["bore", "length", "wall"])
    single("ball", "Kugel mit Durchgang", [{"op": "sphere", "diameter": 20, "at": [0, 0, 10]}, hole(20)], ["bore"])
    single(
        "angle",
        "Montagewinkel",
        [
            box([20, length, 3]),
            box([3, length, 20], mode="add_"),
            cyl(bore, 5, [12, 6, -1], "cut_"),
            dict(cyl(bore, 5, [-1, 6, 12], "cut_"), axis="X"),
        ],
        ["length", "bore"],
    )
    single(
        "vent",
        "Lüftungsgitter",
        [box([44, 32, 2])] + [box([2, 26, 4], [3 + i * 4, 3, -1], "cut_") for i in range(10)],
        group="Gehäuse",
    )
    single(
        "flange_plate",
        "Lochkreisflansch",
        [cyl(40, 4), hole(4)]
        + [cyl(3.4, 6, [15 * cos(i * tau / 6), 15 * sin(i * tau / 6), -1], "cut_") for i in range(6)],
        ["bore"],
    )
    single("funnel", "Trichter", [turn([(5, 0), (7, 0), (7, 12), (24, 30), (22, 30), (5, 13)])])
    from .mechanisms import mechanisms
    mechanisms(register)
    from .components import components
    components(register)
    from .gears import gears
    gears(register)
    return result
