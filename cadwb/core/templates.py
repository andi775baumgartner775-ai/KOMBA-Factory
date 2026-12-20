"""Vorlagen. Sie verwenden ausschließlich die normalen Modelloperationen."""
from __future__ import annotations

from typing import Any


def R(pid: str) -> dict[str, str]:
    return {"ref": pid}


def sub(a: Any, b: Any) -> dict[str, Any]:
    return {"sub": [a, b]}


def add(a: Any, b: Any) -> dict[str, Any]:
    return {"add": [a, b]}


def mul(a: Any, b: Any) -> dict[str, Any]:
    return {"mul": [a, b]}


def empty() -> dict[str, Any]:
    return {"schema_version": 1, "units": "mm", "parameters": {}, "parts": []}


def plate() -> dict[str, Any]:
    """Kleinstes vollständiges Beispiel aus Abschnitt 4.1 (wörtlich)."""
    return {
        "schema_version": 1,
        "units": "mm",
        "parameters": {
            "width": {"value": 80, "min": 40, "max": 160},
            "hole_d": {"value": 4, "min": 1, "max": 10},
        },
        "parts": [
            {
                "id": "plate",
                "label": "Grundplatte",
                "role": "print",
                "features": [
                    {"id": "base", "op": "box", "size": [R("width"), 50, 3], "at": [0, 0, 0]},
                    {"id": "mount", "op": "cut_cylinder", "diameter": R("hole_d"), "height": 5, "at": [10, 10, -1]},
                ],
            }
        ],
    }


def enclosure() -> dict[str, Any]:
    """Elektronikgehäuse mit Einsteckdeckel (Abschnitt 8.1)."""
    two = lambda x: mul(2, x)  # noqa: E731
    return {
        "schema_version": 1,
        "units": "mm",
        "parameters": {
            "width": {"value": 80, "min": 30, "max": 250, "label": "Gehäuse Breite X"},
            "depth": {"value": 50, "min": 20, "max": 250, "label": "Gehäuse Tiefe Y"},
            "height": {"value": 25, "min": 10, "max": 200, "label": "Gehäuse Höhe Z"},
            "wall": {"value": 2, "min": 0.8, "max": 10, "kind": "wall", "label": "Wandstärke"},
            "floor": {"value": 2, "min": 0.8, "max": 10, "kind": "wall", "label": "Bodenstärke"},
            "lid_t": {"value": 2, "min": 0.8, "max": 10, "kind": "wall", "label": "Deckelplatte Dicke"},
            "rim_h": {"value": 3, "min": 1, "max": 50, "label": "Zentrierrand Höhe"},
            "rim_t": {"value": 1.6, "min": 0.8, "max": 10, "kind": "wall", "label": "Zentrierrand Dicke"},
            "clearance": {"value": 0.2, "min": 0, "max": 1, "kind": "clearance", "label": "Spiel pro Seite (Testwert)"},
            "inner_w": {"expr": sub(R("width"), two(R("wall"))), "label": "Innenraum Breite"},
            "inner_d": {"expr": sub(R("depth"), two(R("wall"))), "label": "Innenraum Tiefe"},
            "inner_h": {"expr": sub(R("height"), R("floor")), "label": "Innenraum Höhe"},
            "rim_out_w": {"expr": sub(R("inner_w"), two(R("clearance"))), "label": "Zentrierrand außen Breite"},
            "rim_out_d": {"expr": sub(R("inner_d"), two(R("clearance"))), "label": "Zentrierrand außen Tiefe"},
            "rim_in_w": {"expr": sub(R("rim_out_w"), two(R("rim_t"))), "label": "Zentrierrand innen Breite"},
            "rim_in_d": {"expr": sub(R("rim_out_d"), two(R("rim_t"))), "label": "Zentrierrand innen Tiefe"},
            "rim_off": {"expr": add(R("wall"), R("clearance")), "label": "Zentrierrand Versatz"},
            "total_h": {"expr": add(R("height"), R("lid_t")), "label": "Zusammengebaut Höhe"},
        },
        "parts": [
            {
                "id": "case",
                "label": "Gehäuse",
                "role": "print",
                "color": "#4a7fb5",
                "features": [
                    {"id": "outer", "op": "box", "size": [R("width"), R("depth"), R("height")], "at": [0, 0, 0],
                     "label": "Außenkörper"},
                    {"id": "cavity", "op": "cut_box",
                     "size": [R("inner_w"), R("inner_d"), add(R("inner_h"), 1)],
                     "at": [R("wall"), R("wall"), R("floor")], "label": "Innenraum (1 mm über Öffnung)"},
                ],
            },
            {
                "id": "lid",
                "label": "Deckel",
                "role": "print",
                "color": "#d08c3a",
                "assembly_pose": {"rotation": [180, 0, 0], "translation": [0, R("depth"), R("total_h")]},
                "features": [
                    {"id": "plate", "op": "box", "size": [R("width"), R("depth"), R("lid_t")], "at": [0, 0, 0],
                     "label": "Deckelplatte"},
                    {"id": "rim", "op": "add_box", "size": [R("rim_out_w"), R("rim_out_d"), R("rim_h")],
                     "at": [R("rim_off"), R("rim_off"), R("lid_t")], "label": "Zentrierrand"},
                    {"id": "rim_cut", "op": "cut_box", "size": [R("rim_in_w"), R("rim_in_d"), add(R("rim_h"), 1)],
                     "at": [add(R("rim_off"), R("rim_t")), add(R("rim_off"), R("rim_t")), R("lid_t")],
                     "label": "Zentrierrand innen"},
                ],
            },
        ],
        "requirements": [
            {"id": "rim_fits_height", "label": "Randhöhe kleiner als freie Innenhöhe",
             "expr": sub(R("inner_h"), R("rim_h")), "min": 0.001},
            {"id": "rim_inner_positive", "label": "Zentrierrand innen positiv (Breite)", "expr": R("rim_in_w"), "min": 0.001},
            {"id": "rim_inner_positive_d", "label": "Zentrierrand innen positiv (Tiefe)", "expr": R("rim_in_d"), "min": 0.001},
            {"id": "inner_positive_w", "label": "Innenraum Breite positiv", "expr": R("inner_w"), "min": 0.001},
            {"id": "inner_positive_d", "label": "Innenraum Tiefe positiv", "expr": R("inner_d"), "min": 0.001},
        ],
        "manual_checks": [
            {"id": "fit_print", "text": "Passung des Deckels nach Testdruck prüfen. Spiel ist ein Testwert."},
        ],
        "settings": {"min_wall": 1.2},
    }


def pruefkoerper() -> dict[str, Any]:
    """Druckprüfkörper (Abnahme E): bekannte Stellen mit festen Koordinaten in Drucklage.

    Wand x 2–3,2; Ausleger-Unterseite z = 17 über x 16–30; Insel (Nase) z = 12 bei x 27–30;
    Brücke z = 14 über x 40–52 (abgestützt); Steg 0,4 mm bei x 36; geschlossener Hohlraum mit Decke z = 10
    (eingeschlossene Stütze); zweites Teil 300 mm lang (größer als übliche Bauräume).
    """
    def box(fid: str, label: str, size: list[float], at: list[float], op: str = "add_box") -> dict[str, Any]:
        return {"id": fid, "op": op, "size": size, "at": at, "label": label}
    return {
        "schema_version": 1,
        "units": "mm",
        "parameters": {},
        "parts": [
            {
                "id": "koerper", "label": "Druckprüfkörper", "role": "print", "color": "#8796a5",
                "features": [
                    box("basis", "Grundplatte", [60, 40, 2], [0, 0, 0], op="box"),
                    box("wand", "Senkrechte Wand 1,2 mm", [1.2, 30, 20], [2, 5, 0]),
                    box("saeule", "Säule für Ausleger", [6, 6, 17.5], [10, 5, 0]),
                    box("ausleger", "Einseitiger Ausleger", [20, 6, 3], [10, 5, 17]),
                    box("insel", "Freie Insel (hängende Nase)", [3, 6, 5.5], [27, 5, 12]),
                    box("pfeiler_a", "Brückenpfeiler links", [4, 6, 14.5], [36, 5, 0]),
                    box("pfeiler_b", "Brückenpfeiler rechts", [4, 6, 14.5], [52, 5, 0]),
                    box("bruecke", "Abgestützte Brücke", [20, 6, 2], [36, 5, 14]),
                    box("steg", "Dünner Steg 0,4 mm", [0.4, 14, 8], [36, 20, 0]),
                    box("kammer", "Geschlossene Kammer", [14, 14, 12], [12, 22, 0]),
                    box("hohlraum", "Hohlraum mit Decke (eingeschlossene Stütze)", [10, 10, 6], [14, 24, 4], op="cut_box"),
                ],
            },
            {
                "id": "zu_gross", "label": "Zu großes Teil", "role": "print", "color": "#c4642a",
                "features": [box("leiste", "Leiste 300 mm", [300, 10, 2], [0, 50, 0], op="box")],
            },
        ],
    }


TEMPLATES = {"empty": empty, "plate": plate, "enclosure": enclosure, "pruefkoerper": pruefkoerper}
