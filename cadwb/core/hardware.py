"""Offline dimensional envelopes. Dimensions and attribution in dimensions/README.md."""

import csv
import re
from functools import lru_cache
from importlib.resources import files
from math import sqrt

from .library import cyl, part, polygon, prism, turn
from .templates import R


def rows(table):
    path = files("cadwb.core").joinpath("dimensions", table + ".csv")
    with path.open(encoding="utf-8-sig", newline="") as stream:
        for row in csv.DictReader(stream):
            yield {k.strip(): v.strip() for k, v in row.items() if k and v and v.strip()}


def sleeve(d, outer, h):
    return turn([(d / 2, 0), (outer / 2, 0), (outer / 2, h), (d / 2, h)])


@lru_cache(maxsize=1)
def hardware():
    result = {}

    def store(key, group, title, shape, info, params=None):
        uid = "ref_" + re.sub("[^a-z0-9]+", "_", key.lower()).strip("_")
        if uid in result:
            raise ValueError(f"Duplicate hardware ID {uid}")
        obj = part("body", title, *shape)
        obj["role"] = "reference"
        result[uid] = {
            "id": uid,
            "label": title,
            "group": group,
            "version": 1,
            "motion": None,
            "model": {"schema_version": 1, "units": "mm", "parts": [obj], "parameters": params or {}},
            "note": info + " · Einbaumaß aus bd_warehouse, vereinfacht. Vor Fertigung Datenblatt prüfen.",
        }

        return result[uid]

    for table, group, kind in [
        ("single_row_deep_groove_ball_bearing", "Kugellager", "ball"),
        ("single_row_cylindrical_roller_bearing", "Zylinderrollenlager", "nj"),
    ]:
        for row in rows(table):
            d, D, h = (float(row["SKT:" + k]) for k in ("d", "D", "B"))
            name = row["SKT:Designation"].lstrip("* ")
            item = store(
                kind + "_" + name,
                group,
                f"{group} {name} · {d:g} × {D:g} × {h:g}",
                [sleeve(d, D, h)],
                "Innen-Ø × Außen-Ø × Breite in mm. Keine Wälzkörper",
            )
            item["dimensions"] = {"inner": d, "outer": D, "width": h}
    for row in rows("plain_washer"):
        for iso in ("7089", "7091", "7093", "7094"):
            key = "iso" + iso + ":"
            if key + "d1" in row:
                d, D, h = (float(row[key + k]) for k in ("d1", "d2", "h"))
                store(
                    iso + "_" + row["Size"],
                    "Unterlegscheiben",
                    f"Scheibe {row['Size']} · ISO {iso}",
                    [sleeve(d, D, h)],
                    f"Innen-Ø {d:g} · Außen-Ø {D:g} · Höhe {h:g} mm",
                )
    for row in rows("hex_nut"):
        size = row["Size"]
        d = float(size[1:].split("-")[0])
        for iso in ("4032", "4033", "4035"):
            key = "iso" + iso + ":"
            if key + "s" in row:
                s, h = (float(row[key + k]) for k in ("s", "m"))
                store(
                    iso + "_" + size,
                    "Muttern",
                    f"Sechskantmutter {size} · ISO {iso}",
                    [prism(polygon(6, s / sqrt(3)), h), cyl(d, h + 2, [0, 0, -1], "cut_")],
                    f"Schlüsselweite {s:g} · Höhe {h:g} mm. Gewinde als Nennbohrung",
                )
    for row in rows("socket_head_cap"):
        if "iso4762:dk" not in row:
            continue
        size = row["Size"]
        d = float(size[1:].split("-")[0])
        D, k, lo, hi = (float(row["iso4762:" + n]) for n in ("dk", "k", "short", "long"))
        store(
            "4762_" + size,
            "Schrauben",
            f"Zylinderschraube {size} · ISO 4762",
            [cyl(D, k, [0, 0, -k]), cyl(d, R("length"), mode="add_")],
            f"Kopf Ø {D:g} × {k:g} mm. Kopfunterseite bei Z=0, glatter Schaft entlang +Z",
            {"length": {"value": min(max(16, lo), hi), "min": lo, "max": hi, "label": "Schaftlänge"}},
        )
    for row in rows("heatset_nut"):
        size = row["Size"]
        d = float(size[1:].split("-")[0])
        for brand in ("ruthex", "CNCKitchen", "Hilitchi", "McMaster-Carr", "AE-SamZhihui"):
            if brand + ":s" in row:
                D, h = (float(row[brand + ":" + k]) for k in ("s", "m"))
                store(
                    brand + "_" + size,
                    "Gewindeeinsätze",
                    f"Einschmelzmutter {size} · {brand}",
                    [sleeve(d, D, h)],
                    f"Hüll-Ø {D:g} · Länge {h:g} mm. Ohne Rändelung, keine Bohrvorgabe",
                )
    for row in rows("o-ring"):
        d, w = float(row["iso3601:id"]), float(row["iso3601:w"])
        profile = [[x + (d + w) / 2, y + w / 2] for x, y in polygon(24, w / 2)]
        store(
            "oring_" + row["Size"],
            "Dichtungen",
            f"O-Ring {row['Size']} · {d:g} × {w:g} mm",
            [turn(profile)],
            "ISO 3601 · Innen-Ø × Schnurstärke. Unverformter, angenäherter Querschnitt",
        )
    return result
