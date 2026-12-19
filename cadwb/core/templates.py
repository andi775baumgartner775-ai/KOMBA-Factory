"""Vorlagen. Sie verwenden ausschliesslich die normalen Modelloperationen."""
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
    """Kleinstes vollstaendiges Beispiel aus Abschnitt 4.1 (woertlich)."""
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
    """Elektronikgehaeuse mit Einsteckdeckel (Abschnitt 8.1)."""
    two = lambda x: mul(2, x)  # noqa: E731
    return {
        "schema_version": 1,
        "units": "mm",
        "parameters": {
            "width": {"value": 80, "min": 30, "max": 250, "label": "Gehaeuse Breite X"},
            "depth": {"value": 50, "min": 20, "max": 250, "label": "Gehaeuse Tiefe Y"},
            "height": {"value": 25, "min": 10, "max": 200, "label": "Gehaeuse Hoehe Z"},
            "wall": {"value": 2, "min": 0.8, "max": 10, "kind": "wall", "label": "Wandstaerke"},
            "floor": {"value": 2, "min": 0.8, "max": 10, "kind": "wall", "label": "Bodenstaerke"},
            "lid_t": {"value": 2, "min": 0.8, "max": 10, "kind": "wall", "label": "Deckelplatte Dicke"},
            "rim_h": {"value": 3, "min": 1, "max": 50, "label": "Zentrierrand Hoehe"},
            "rim_t": {"value": 1.6, "min": 0.8, "max": 10, "kind": "wall", "label": "Zentrierrand Dicke"},
            "clearance": {"value": 0.2, "min": 0, "max": 1, "kind": "clearance", "label": "Spiel pro Seite (Testwert)"},
            "inner_w": {"expr": sub(R("width"), two(R("wall"))), "label": "Innenraum Breite"},
            "inner_d": {"expr": sub(R("depth"), two(R("wall"))), "label": "Innenraum Tiefe"},
            "inner_h": {"expr": sub(R("height"), R("floor")), "label": "Innenraum Hoehe"},
            "rim_out_w": {"expr": sub(R("inner_w"), two(R("clearance"))), "label": "Zentrierrand aussen Breite"},
            "rim_out_d": {"expr": sub(R("inner_d"), two(R("clearance"))), "label": "Zentrierrand aussen Tiefe"},
            "rim_in_w": {"expr": sub(R("rim_out_w"), two(R("rim_t"))), "label": "Zentrierrand innen Breite"},
            "rim_in_d": {"expr": sub(R("rim_out_d"), two(R("rim_t"))), "label": "Zentrierrand innen Tiefe"},
            "rim_off": {"expr": add(R("wall"), R("clearance")), "label": "Zentrierrand Versatz"},
            "total_h": {"expr": add(R("height"), R("lid_t")), "label": "Zusammengebaut Hoehe"},
        },
        "parts": [
            {
                "id": "case",
                "label": "Gehaeuse",
                "role": "print",
                "color": "#4a7fb5",
                "features": [
                    {"id": "outer", "op": "box", "size": [R("width"), R("depth"), R("height")], "at": [0, 0, 0],
                     "label": "Aussenkoerper"},
                    {"id": "cavity", "op": "cut_box",
                     "size": [R("inner_w"), R("inner_d"), add(R("inner_h"), 1)],
                     "at": [R("wall"), R("wall"), R("floor")], "label": "Innenraum (1 mm ueber Oeffnung)"},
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
            {"id": "rim_fits_height", "label": "Randhoehe kleiner als freie Innenhoehe",
             "expr": sub(R("inner_h"), R("rim_h")), "min": 0.001},
            {"id": "rim_inner_positive", "label": "Zentrierrand innen positiv (Breite)", "expr": R("rim_in_w"), "min": 0.001},
            {"id": "rim_inner_positive_d", "label": "Zentrierrand innen positiv (Tiefe)", "expr": R("rim_in_d"), "min": 0.001},
            {"id": "inner_positive_w", "label": "Innenraum Breite positiv", "expr": R("inner_w"), "min": 0.001},
            {"id": "inner_positive_d", "label": "Innenraum Tiefe positiv", "expr": R("inner_d"), "min": 0.001},
        ],
        "manual_checks": [
            {"id": "fit_print", "text": "Passung des Deckels nach Testdruck pruefen. Spiel ist ein Testwert."},
        ],
        "settings": {"min_wall": 1.2},
    }


TEMPLATES = {"empty": empty, "plate": plate, "enclosure": enclosure}
