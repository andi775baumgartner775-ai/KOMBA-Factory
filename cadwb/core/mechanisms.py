"""Mechanisms expressed as printable solids and prescribed paths in assembly coordinates."""

from math import asin, cos, degrees, radians, sin, sqrt

from .library import box, cyl, part, polygon, prism, turn
from .templates import R, add, mul, sub


def sample_poses(motion, amount, offset):
    """Absolute poses relative to the insertion point. Each sample starts at the same origin."""
    poses = {}

    def place(i, x=0, y=0, z=0, rz=0):
        poses[i] = {"translation": [offset[0] + x, offset[1] + y, offset[2] + z], "rotation": [0, 0, rz]}

    axis = motion["axis"]
    index = motion["index"]
    if axis in ("X", "Y", "Z"):
        for i in motion.get("linked", [index]):
            place(i, **{axis.lower(): amount})
    elif axis in ("RX", "RY", "RZ"):
        place(index)
        poses[index]["rotation"]["XYZ".index(axis[1])] = amount
    else:
        a = radians(amount)
        x, y = 8 * cos(a), 8 * sin(a)
        place(0, rz=amount)
        if axis == "yoke":
            place(1, x=x - 8)
        elif axis == "crank_slider":
            # 8 mm crank, 28 mm link. The wrist pin stays on the X axis.
            place(1, x=x, y=y, rz=-degrees(asin(y / 28)))
            place(2, x=x + sqrt(784 - y * y) - 36)
        elif axis == "parallelogram":
            place(1, x=32, rz=amount)
            place(2, x=x - 8, y=y)
        elif axis == "gears":
            teeth = motion["teeth"]
            place(1, x=18 + teeth, rz=-amount * 18 / teeth)
        elif axis == "rack":
            place(1, x=18 * a)
        elif axis == "cam":
            place(1, x=4 * (cos(a) - 1))
        elif axis == "wedge":
            place(0, x=-amount)
            poses[0]["rotation"] = [90, 0, 0]
            place(1, z=amount / 2)
        elif axis == "bayonet":
            place(0)
            # Insert up to the shoulder, then rotate under the retaining lip.
            place(1, z=max(0, 10 - amount / 3), rz=max(0, amount - 30))
        else:
            raise ValueError(f"Unknown motion {axis}")
    return poses


def mechanisms(register):
    g = R("gap")

    def fit(d):
        return add(d, mul(2, g))

    def cut(d, h, x=0, y=0, z=-1):
        return cyl(d, h, [x, y, z], "cut_")

    def pair(key, label, group, parts, axis, end, note, index=1, params=("gap",)):
        register(key, label, group, parts, params, {"axis": axis, "end": end, "index": index}, note)

    pin = cyl(4, 6, [8, 0, 3], "add_")
    driver = part("drive", "Kurbelscheibe", cyl(24, 3), cut(5, 5), pin)
    pair(
        "scotch_yoke",
        "Kreuzschleife · Scotch Yoke",
        "Bewegungswandler",
        [
            driver,
            part(
                "slider",
                "Schlitzschieber",
                box([12, 28, 4], [2, -14, 4]),
                box([fit(4), fit(20), 6], [sub(6, g), sub(-10, g), 3], "cut_"),
                box([20, 6, 4], [14, -3, 4], "add_"),
            ),
        ],
        "yoke",
        360,
        "16 mm Hub. Schieber extern in X führen. Scheibe am Zentrum lagern.",
    )
    rod = part("link", "Pleuel", box([38, 10, 4], [-5, -5, 4]), cut(fit(4), 6, 0, 0, 3), cut(fit(4), 6, 28, 0, 3))
    rod["assembly_pose"] = {"translation": [8, 0, 0]}
    pair(
        "crank_slider",
        "Schubkurbel mit Pleuel",
        "Bewegungswandler",
        [driver, rod, part("piston", "Kreuzkopf", box([12, 12, 3], [30, -6, 0]), cyl(4, 6, [36, 0, 3], "add_"))],
        "crank_slider",
        360,
        "16 mm Hub, 28 mm Pleuel. Kreuzkopf extern führen, Zapfen sichern.",
    )

    def arm(name):
        return part(name, "Parallelkurbel", box([16, 8, 3], [-4, -4, 0]), cut(3, 5), pin)

    right = arm("right")
    right["assembly_pose"] = {"translation": [32, 0, 0]}
    pair(
        "parallelogram",
        "Parallelführung · Viergelenk",
        "Bewegungswandler",
        [
            arm("left"),
            right,
            part("bar", "Koppel", box([42, 10, 4], [3, -5, 4]), cut(fit(4), 6, 8, 0, 3), cut(fit(4), 6, 40, 0, 3)),
        ],
        "parallelogram",
        360,
        "Drehpunkte im Abstand 32 mm am Gestell lagern. Totpunkte beachten.",
    )
    pair(
        "cam",
        "Exzenter mit Flachstößel",
        "Bewegungswandler",
        [
            part("eccentric", "Exzenterscheibe", cyl(24, 6, [4, 0, 0]), cut(5, 8)),
            part(
                "tappet",
                "Flachstößel",
                box([4, 18, 6], [add(16, g), -9, 0]),
                box([18, 6, 6], [add(20, g), -3, 0], "add_"),
            ),
        ],
        "cam",
        360,
        "8 mm Nennhub mit Spiel. Rückstellfeder und Führung ergänzen.",
    )
    wedge = part("wedge", "Hubkeil", prism([(0, 0), (32, 0), (32, 18), (0, 2)], 12))
    # Move the XY profile into the XZ assembly plane.
    wedge["assembly_pose"] = {"rotation": [90, 0, 0]}
    pair(
        "lifting_wedge",
        "Hubkeil 1:2",
        "Bewegungswandler",
        [wedge, part("follower", "Hubstück", box([6, 10, 10], [8, -11, add(9, g)]))],
        "wedge",
        12,
        "12 mm horizontal ergeben 6 mm Hub. Hubstück vertikal führen.",
    )
    # Slot in the top lip admits the crossbar at 0°, retains it at 90°.
    socket = part(
        "socket",
        "Bajonettaufnahme",
        cyl(32, 14),
        cut(26, 12),
        cut(fit(12), 6, 0, 0, 10),
        box([fit(22), fit(4), 6], [sub(-11, g), sub(-2, g), 10], "cut_"),
    )
    plug = part(
        "plug",
        "Drehstopfen",
        box([22, 4, 3], [-11, -2, 7]),
        cyl(10, 12, [0, 0, 7], "add_"),
        cyl(22, 4, [0, 0, 19], "add_"),
    )
    plug["assembly_pose"] = {"translation": [0, 0, 10]}
    socket["print_pose"] = {"rotation": [180, 0, 0]}
    pair(
        "bayonet",
        "Bajonettverschluss mit Quersteg",
        "Verschlüsse",
        [socket, plug],
        "bayonet",
        120,
        "10 mm einführen, dann 90° drehen. Ohne Rastung. Brücken am Bund beim Slicen prüfen.",
    )
    register(
        "deadbolt",
        "Schubriegel mit zwei Ösen",
        "Verschlüsse",
        [
            part(
                "bracket",
                "Riegelführung",
                box([52, 18, 3], [-26, -9, 0]),
                *[box([6, 14, 12], [x, -7, 3], "add_") for x in (-22, 16)],
                box([56, fit(8), fit(6)], [-28, sub(-4, g), sub(6, g)], "cut_"),
            ),
            part("bolt", "Riegel mit Steckbohrung", box([64, 8, 6], [-34, -4, 6]), cut(fit(4), 8, 0, 0, 5)),
            part(
                "handle",
                "Griff zum Einkleben",
                cyl(4, 5, [0, 0, 7]),
                cyl(7, 10, [0, 0, 12], "add_"),
            )
            | {"print_pose": {"rotation": [180, 0, 0]}},
        ],
        ["gap"],
        {"axis": "X", "end": 12, "index": 1, "linked": [1, 2]},
        "12 mm Riegelweg. Riegel zuerst einschieben, dann Griff von oben einkleben.",
    )
    pair(
        "turn_latch",
        "Drehriegel mit Anschraubplatte",
        "Verschlüsse",
        [
            part(
                "plate",
                "Grundplatte",
                box([30, 18, 3], [-15, -9, 0]),
                cyl(6, 7, [0, 0, 3], "add_"),
                cut(3.4, 5, -11),
                cut(3.4, 5, 11),
            ),
            part("tab", "Riegelzunge", box([36, 12, 5], [-6, -6, add(3, g)]), cut(fit(6), 12)),
        ],
        "RZ",
        90,
        "Riegel mit Sicherungsscheibe halten. Gegenstück am Rahmen vorsehen.",
    )
    pair(
        "keyhole",
        "Schlüsselloch-Aufhängung",
        "Verschlüsse",
        [
            part(
                "plate",
                "Lochplatte",
                box([40, 20, 4], [-12, -10, 0]),
                cut(fit(12), 6),
                box([18, fit(6), 6], [0, sub(-3, g), -1], "cut_"),
            ),
            part("stud", "Pilzzapfen", cyl(6, 10, [0, 0, -5]), cyl(12, 3, [0, 0, 5], "add_")),
        ],
        "X",
        14,
        "Kopf durch die große Öffnung einführen und in den Schlitz schieben.",
    )
    pair(
        "rotary_gate",
        "Drehschieber mit Dosieröffnung",
        "Verschlüsse",
        [
            part("seat", "Lochscheibe", cyl(40, 3), cut(10, 5, 11), cyl(6, 6, [0, 0, 3], "add_")),
            part(
                "gate",
                "Blende",
                cyl(40, 4, [0, 0, add(3, g)]),
                cut(fit(6), 10),
                cut(10, 10, 11),
                cyl(6, 6, [-11, 0, add(7, g)], "add_"),
            ),
        ],
        "RZ",
        90,
        "Zum Dosieren von Granulat, ohne Dichtung.",
    )
    pair(
        "slide_gate",
        "Flachschieber mit Durchlass",
        "Verschlüsse",
        [
            part(
                "frame",
                "Grundrahmen",
                box([52, 28, 3], [-26, -14, 0]),
                cut(12, 5),
                *[box([52, 3, 6], [-26, y, 3], "add_") for y in (-14, 11)],
            ),
            part("slide", "Lochschieber", box([48, sub(22, mul(2, g)), 4], [-24, sub(g, 11), 3]), cut(12, 10)),
        ],
        "X",
        16,
        "Schieber axial einschieben. Keine Dichtheitszusage.",
    )
    for key, label, features, group in [
        (
            "v_roller",
            "V-Nut-Umlenkung",
            [turn([(4, -6), (15, -6), (15, -4), (11, 0), (15, 4), (15, 6), (4, 6)])],
            "Rollen",
        ),
        (
            "belt_idler",
            "Zahnriemen-Umlenkung glatt",
            [turn([(4, -7), (14, -7), (14, -5), (11, -5), (11, 5), (14, 5), (14, 7), (4, 7)])],
            "Rollen",
        ),
        ("caster", "Transportrolle", [turn([(4, -8), (15, -8), (18, -5), (18, 5), (15, 8), (4, 8)])], "Rollen"),
        (
            "drum",
            "Seilwinde mit Kurbel",
            [
                turn([(4, -9), (17, -9), (17, -7), (10, -7), (10, 7), (17, 7), (17, 9), (4, 9)]),
                cyl(5, 12, [12, 0, 9], "add_"),
            ],
            "Rollen",
        ),
        ("turntable", "Drehteller", [cyl(60, 4, [0, 0, -2]), cut(8, 6, 0, 0, -3)], "Gelenke"),
        (
            "index_disc",
            "Teilapparat · Lochscheibe",
            [
                cyl(50, 5, [0, 0, -3]),
                cut(8, 8, 0, 0, -4),
                *[cut(3, 8, 18 * cos(i * 0.5235987756), 18 * sin(i * 0.5235987756), -4) for i in range(12)],
            ],
            "Gelenke",
        ),
        (
            "bellcrank",
            "Winkelhebel 90°",
            [
                prism([(-6, -6), (36, -6), (36, 6), (6, 6), (6, 30), (-6, 30)], 5),
                cut(8, 7),
                cut(4, 7, 30),
                cut(4, 7, 0, 24),
            ],
            "Gelenke",
        ),
        (
            "rocker",
            "Wippe mit zwei Anlenkpunkten",
            [box([64, 12, 6], [-32, -6, 0]), cut(8, 8), cut(4, 8, -26), cut(4, 8, 26)],
            "Gelenke",
        ),
        (
            "slotted",
            "Schlitzhebel",
            [box([52, 14, 5], [-7, -7, 0]), cut(8, 7), box([29, 5, 7], [10, -2.5, -1], "cut_")],
            "Gelenke",
        ),
        ("starwheel", "Mitnehmerstern", [prism(polygon(6, 24, 12), 6), cut(8, 8)], "Gelenke"),
    ]:
        pair(
            key,
            label,
            group,
            [part("axle", "Lagerachse", cyl(sub(8, mul(2, g)), 24, [0, 0, -12])), part("rotor", label, *features)],
            "RZ",
            360 if group == "Rollen" or key in ("turntable", "index_disc", "starwheel") else 60,
            "Achse beidseitig extern sichern. Spiel radial.",
        )
    for key, label, axis in [
        ("double_rail", "Doppelwellenführung", "X"),
        ("guide_post", "Zweisäulenführung", "Z"),
    ]:
        horizontal = axis == "X"

        def rod(d, h, y, start, mode=""):
            return dict(cyl(d, h, [start, y, 0] if horizontal else [0, y, start], mode), axis=axis)

        pair(
            key,
            label,
            "Führungen",
            [
                part(
                    "rails",
                    "Führung mit Endplatte",
                    box(
                        [4, 40, 16] if horizontal else [16, 40, 4], [-4, -20, -8] if horizontal else [-8, -20, -4]
                    ),
                    *[rod(8, 50, y, 0, "add_") for y in (-12, 12)],
                ),
                part(
                    "carriage",
                    "Schlitten",
                    box([16, 40, 16], [0, -20, -8] if horizontal else [-8, -20, 0]),
                    *[rod(fit(8), 18, y, -1, "cut_") for y in (-12, 12)],
                ),
            ],
            axis,
            30,
            "Von der offenen Seite montieren.",
        )
    for key, label, d, h in [("plunger", "Pumpenkolben", 16, 12), ("pushbutton", "Drucktaster mit Stößel", 8, 20)]:
        pair(
            key,
            label,
            "Führungen",
            [
                part("housing", "Führungsrohr", cyl(d + 8, 26), cut(fit(d), 28)),
                part(
                    "stem",
                    "Stößel",
                    cyl(d, h),
                    cyl(d / 2, 32, [0, 0, h], "add_"),
                    cyl(d + 4, 3, [0, 0, h + 32], "add_"),
                ),
            ],
            "Z",
            26 - h,
            "Von oben montieren. Rückstellung und Dichtung separat auslegen.",
        )
