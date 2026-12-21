"""Druckdatenbank: Materialrichtwerte, Druckerdaten und Filamente großer Hersteller.

Herkunft und Regeln:
- Profile, die die lokale Engine (Bambu Studio) mitbringt, sind die erste Quelle (Drucker aller dort enthaltenen
  Hersteller, Herstellerfilamente wie Polymaker, SUNLU, eSUN, Overture, QIDI). Ihre Werte werden live gelesen.
- Die Tabellen hier sind **Richtwerte** aus öffentlichen Herstellerangaben und typischen Datenblattwerten, nicht live
  geprüft. Jeder Eintrag trägt seine Quelle; das Etikett der Spule und das Datenblatt des Herstellers haben Vorrang.
- Fehlt ein Wert, bleibt er None („unbekannt“) – es wird nichts geschätzt.
- Ein Filament aus der Tabelle wird für einen Drucker zum Engine-Profil, indem es vom passenden „Generic“-Profil dieses
  Druckers erbt und nur Temperaturen, Dichte und Hersteller setzt (bewusste Handlung in der Oberfläche).
"""
from __future__ import annotations

import re
from typing import Any

from ..core.errors import CadError

QUELLE_MAT = ("Richtwert: typische Werte gedruckter Probekörper (Lage XY) aus gängigen Datenblättern; "
              "das Datenblatt des gewählten Filaments hat Vorrang")
QUELLE_FIL = "Richtwert nach Herstellerangabe (Spule/Datenblatt), nicht live geprüft – Etikett der Spule hat Vorrang"
QUELLE_DR = "Richtwert nach Herstellerangabe; ist ein Engine-Profil vorhanden, gelten dessen Werte"


def _m(name, gruppe, dichte, zug, e_mod, bruch, zul, waerme, tg, schwind, duese, bett, kammer, trocknen, abrasiv, haftung,
       hinweis, uv=False, flexibel=False, loeslich=False):
    return {"name": name, "gruppe": gruppe, "dichte": dichte, "zug_mpa": zug, "e_modul_mpa": e_mod, "bruchdehnung_pct": bruch,
            "dehnung_pct": zul, "waerme_c": waerme, "tg_c": tg, "schwindung_pct": schwind, "duese_c": duese, "bett_c": bett,
            "kammer": kammer, "trocknen": trocknen, "abrasiv": abrasiv, "schichthaftung": haftung, "uv_fest": uv,
            "flexibel": flexibel, "loeslich": loeslich, "hinweis": hinweis, "quelle": QUELLE_MAT}


# kammer: "nein" | "empfohlen" | "nötig" | "beheizt"; trocknen: [°C, Stunden]; haftung: gut | mittel | schwach
MATERIALIEN: dict[str, dict[str, Any]] = {
    "PLA": _m("PLA", "Standard", 1.24, 55, 3500, 4, 2.0, 55, 60, 0.3, [190, 230], [45, 65], "nein", [50, 6], False, "gut",
              "steif, spröde: Schnapphaken lang und flach auslegen, nicht dauerhaft vorspannen; kriecht unter Last und Wärme"),
    "PLA+": _m("PLA+ / PLA Tough", "Standard", 1.24, 48, 2800, 8, 3.0, 55, 60, 0.3, [200, 230], [45, 65], "nein", [50, 6], False, "gut",
               "zäher als PLA (Schlagzäh-Zusatz), etwas weicher; Werte je Hersteller verschieden"),
    "PLA-MATT": _m("PLA matt", "Standard", 1.32, 35, 2600, 3, 1.5, 55, 60, 0.3, [190, 230], [45, 65], "nein", [50, 6], False, "mittel",
                   "Füllstoff macht die Oberfläche matt und die Schichthaftung etwas schwächer"),
    "PLA-SILK": _m("PLA Silk", "Standard", 1.24, 35, 2400, 5, 1.5, 55, 60, 0.3, [200, 230], [45, 65], "nein", [50, 6], False, "mittel",
                   "für Optik; mechanisch schwächer, Schichthaftung geringer"),
    "PLA-HS": _m("PLA High Speed", "Standard", 1.24, 50, 3000, 4, 2.0, 55, 60, 0.3, [200, 240], [45, 65], "nein", [50, 6], False, "gut",
                 "für hohe Volumenströme; sonst wie PLA"),
    "PLA-CF": _m("PLA-CF", "Faserverstärkt", 1.29, 45, 4500, 2.5, 1.5, 57, 60, 0.2, [210, 240], [45, 65], "nein", [55, 8], True, "mittel",
                 "steifer, maßhaltiger, spröder; gehärtete Düse nötig"),
    "PLA-HOLZ": _m("PLA Holz", "Füllstoff", 1.2, 30, 2500, 3, 1.0, 50, 60, 0.3, [190, 220], [45, 60], "nein", [50, 6], False, "mittel",
                   "Holzfasern: 0,6-mm-Düse empfohlen, verstopft feine Düsen"),
    "PLA-METALL": _m("PLA mit Metallpulver", "Füllstoff", None, 25, None, 2, 1.0, 50, 60, 0.3, [195, 220], [45, 60], "nein", [50, 6], True, "schwach",
                     "Dichte je Füllgrad 2–4 g/cm³; abrasiv, spröde"),
    "PLA-GLOW": _m("PLA nachleuchtend", "Füllstoff", 1.3, 40, None, 3, 1.5, 55, 60, 0.3, [190, 230], [45, 65], "nein", [50, 6], True, "mittel",
                   "Leuchtpigment ist abrasiv: gehärtete Düse"),
    "PETG": _m("PETG", "Standard", 1.27, 50, 2000, 8, 4.0, 70, 80, 0.4, [230, 260], [70, 90], "nein", [65, 6], False, "gut",
               "zäh, gut für Schnapphaken und Clips; neigt zu Fäden, Spiel etwas größer"),
    "PETG-CF": _m("PETG-CF", "Faserverstärkt", 1.30, 50, 3500, 3, 2.0, 75, 80, 0.2, [240, 270], [70, 90], "nein", [65, 8], True, "mittel",
                  "steif und maßhaltig; gehärtete Düse"),
    "PCTG": _m("PCTG", "Standard", 1.23, 45, 1700, 15, 5.0, 70, 80, 0.4, [240, 270], [70, 90], "nein", [65, 6], False, "gut",
               "sehr zäh und schlagfest, klarer als PETG"),
    "PET-CF": _m("PET-CF", "Technisch", 1.29, 60, 4500, 2.5, 1.5, 100, 80, 0.2, [260, 290], [70, 100], "empfohlen", [80, 8], True, "mittel",
                 "formbeständig, steif; nach Tempern deutlich wärmefester (Datenblatt); gehärtete Düse"),
    "ABS": _m("ABS", "Technisch", 1.04, 40, 2100, 8, 3.0, 90, 105, 0.7, [240, 270], [90, 110], "nötig", [80, 4], False, "mittel",
              "verzieht sich: große flache Teile mit Rand (Brim), geschlossener Bauraum; Dämpfe absaugen"),
    "ABS-GF": _m("ABS-GF", "Faserverstärkt", 1.1, 45, 3500, 3, 2.0, 95, 105, 0.4, [250, 280], [90, 110], "nötig", [80, 6], True, "mittel",
                 "weniger Verzug als ABS; gehärtete Düse"),
    "ASA": _m("ASA", "Technisch", 1.07, 42, 2100, 6, 3.0, 95, 100, 0.6, [240, 270], [90, 110], "nötig", [80, 4], False, "mittel",
              "wie ABS, UV- und witterungsfest; Rand (Brim) bei großen Flächen", uv=True),
    "ASA-CF": _m("ASA-CF", "Faserverstärkt", 1.10, 45, 4000, 2, 1.5, 100, 100, 0.3, [250, 280], [90, 110], "nötig", [80, 6], True, "mittel",
                 "UV-fest, steif, wenig Verzug; gehärtete Düse", uv=True),
    "HIPS": _m("HIPS", "Technisch", 1.04, 25, 1800, 10, 2.5, 85, 100, 0.6, [220, 250], [90, 110], "empfohlen", [70, 4], False, "mittel",
               "leicht; als lösliche Stütze für ABS (Limonen)"),
    "PC": _m("PC", "Technisch", 1.20, 60, 2300, 6, 4.0, 115, 147, 0.7, [260, 300], [100, 120], "nötig", [80, 8], False, "gut",
             "fest, schlagzäh, wärmefest; verzieht sich stark: Rand (Brim) und geschlossener Bauraum"),
    "PC-ABS": _m("PC-ABS", "Technisch", 1.13, 45, 2100, 6, 3.5, 105, 120, 0.6, [250, 280], [100, 110], "nötig", [80, 6], False, "gut",
                 "Kompromiss aus PC-Festigkeit und ABS-Verarbeitbarkeit"),
    "PC-CF": _m("PC-CF", "Faserverstärkt", 1.25, 65, 5000, 2.5, 1.5, 120, 147, 0.3, [270, 300], [100, 120], "nötig", [80, 8], True, "mittel",
                "sehr steif und wärmefest; gehärtete Düse"),
    "PA": _m("PA (Nylon, PA6/PA66)", "Technisch", 1.13, 50, 1800, 20, 6.0, 80, 60, 1.0, [250, 280], [70, 100], "nötig", [80, 10], False, "gut",
             "sehr zäh, verschleißfest, nimmt stark Feuchte auf: trocken drucken und lagern; Maße nach Trocknung prüfen"),
    "PA12": _m("PA12", "Technisch", 1.01, 45, 1500, 25, 6.0, 90, 50, 0.8, [250, 270], [70, 100], "empfohlen", [80, 8], False, "gut",
               "weniger feuchteempfindlich als PA6, zäh"),
    "PA-CF": _m("PA-CF (PA6/PA12-CF)", "Faserverstärkt", 1.17, 85, 6000, 3, 2.0, 150, 60, 0.2, [260, 300], [80, 100], "nötig", [80, 12], True, "mittel",
                "sehr steif und fest, wärmefest; nur trocken drucken; gehärtete Düse"),
    "PA-GF": _m("PA-GF", "Faserverstärkt", 1.3, 70, 4500, 4, 2.5, 130, 60, 0.3, [260, 300], [80, 100], "nötig", [80, 12], True, "mittel",
                "zäher als PA-CF, schwerer; gehärtete Düse"),
    "PPA-CF": _m("PPA-CF", "Hochleistung", 1.2, 95, 7000, 2, 1.5, 180, 120, 0.2, [280, 320], [80, 120], "beheizt", [80, 12], True, "mittel",
                 "sehr wärmefest (Datenblatt: nach Tempern höher, hier konservativ); nur trocken; gehärtete Düse"),
    "PPS": _m("PPS", "Hochleistung", 1.35, 55, 3500, 2, 1.5, 180, 90, 0.4, [300, 340], [100, 120], "beheizt", [100, 6], False, "mittel",
              "chemikalien- und flammbeständig; Hochtemperaturdrucker nötig"),
    "PPS-CF": _m("PPS-CF", "Hochleistung", 1.35, 65, 6000, 1.5, 1.0, 200, 90, 0.2, [300, 340], [100, 120], "beheizt", [100, 8], True, "mittel",
                 "wie PPS, steifer; gehärtete Düse"),
    "PEEK": _m("PEEK", "Hochleistung", 1.30, 95, 3800, 15, 4.0, 150, 143, 1.2, [360, 420], [120, 150], "beheizt", [120, 4], False, "mittel",
               "nur Industriedrucker mit Hochtemperaturkammer"),
    "PEI": _m("PEI (ULTEM 9085)", "Hochleistung", 1.34, 70, 2200, 5, 3.0, 153, 186, 0.6, [350, 390], [120, 160], "beheizt", [120, 4], False, "mittel",
              "flammhemmend, wärmefest; nur Industriedrucker"),
    "PP": _m("PP", "Technisch", 0.90, 25, 1100, 50, 8.0, 85, -10, 1.6, [220, 250], [80, 100], "empfohlen", [60, 4], False, "gut",
             "ideal für Filmscharniere; haftet nur auf PP-Band oder Spezialplatte; schwindet stark"),
    "PP-GF": _m("PP-GF", "Faserverstärkt", 1.05, 35, 2500, 5, 3.0, 110, -10, 0.6, [230, 260], [80, 100], "empfohlen", [70, 6], True, "mittel",
                "weniger Verzug als PP; gehärtete Düse"),
    "TPU": _m("TPU 95A", "Flexibel", 1.21, 35, 26, 400, 50.0, 60, -30, 0.5, [210, 240], [30, 60], "nein", [55, 8], False, "gut",
              "flexibel: keine Passungen über Spiel auslegen, dicke Wände, langsam drucken, wenig Rückzug", flexibel=True),
    "TPU-85A": _m("TPU 85A", "Flexibel", 1.15, 25, 10, 500, 80.0, 55, -40, 0.5, [210, 230], [30, 60], "nein", [55, 8], False, "gut",
                  "sehr weich: nur Direktextruder, sehr langsam", flexibel=True),
    "TPE": _m("TPE", "Flexibel", 1.2, 15, 8, 500, 80.0, 50, -40, 0.5, [210, 230], [30, 60], "nein", [50, 6], False, "gut",
              "weich und gummiartig; schwierig zu fördern", flexibel=True),
    "PVA": _m("PVA", "Stützmaterial", 1.23, None, None, None, None, None, 75, None, [190, 220], [45, 60], "nein", [55, 8], False, "mittel",
              "wasserlösliche Stütze; extrem feuchteempfindlich", loeslich=True),
    "BVOH": _m("BVOH", "Stützmaterial", None, None, None, None, None, None, None, None, [190, 220], [45, 60], "nein", [55, 8], False, "mittel",
               "schneller wasserlöslich als PVA", loeslich=True),
    "PVB": _m("PVB", "Standard", 1.08, 40, 2000, 5, 2.0, 55, 65, 0.3, [205, 225], [50, 75], "nein", [50, 6], False, "gut",
              "mit Isopropanol glättbar (glasige Oberfläche)"),
}

_TYPE_ORDER = [
    ("PPA-CF", "PPA-CF"), ("PPS-CF", "PPS-CF"), ("PPS", "PPS"), ("PEEK", "PEEK"), ("PEI", "PEI"), ("ULTEM", "PEI"),
    ("PET-CF", "PET-CF"), ("PETG-CF", "PETG-CF"), ("PCTG", "PCTG"), ("PETG", "PETG"),
    ("PLA-CF", "PLA-CF"), ("PC-ABS", "PC-ABS"), ("PC-CF", "PC-CF"), ("ABS-GF", "ABS-GF"), ("ASA-CF", "ASA-CF"),
    ("PA-CF", "PA-CF"), ("PA6-CF", "PA-CF"), ("PA12-CF", "PA-CF"), ("PAHT-CF", "PA-CF"), ("PA612-CF", "PA-CF"), ("PA-GF", "PA-GF"),
    ("PA6-GF", "PA-GF"), ("PA12", "PA12"), ("PP-GF", "PP-GF"), ("PP-CF", "PP-GF"), ("TPU", "TPU"), ("TPE", "TPE"),
    ("PVA", "PVA"), ("BVOH", "BVOH"), ("PVB", "PVB"), ("HIPS", "HIPS"), ("ASA", "ASA"), ("ABS", "ABS"),
]


def material_key(filament_type: str | None, name: str | None = None) -> str | None:
    """Materialklasse aus filament_type (Profil) und optional dem Profilnamen (Silk, Matte, Wood, …)."""
    t = (filament_type or "").upper()
    n = (name or "").upper()
    toks = [x for x in re.split(r"[\s_/()]+", t) if x]
    if "PC" in toks and "ABS" in toks:
        return "PC-ABS"
    for a, b, key in (("PETG", "CF", "PETG-CF"), ("PET", "CF", "PET-CF"), ("PLA", "CF", "PLA-CF"), ("ABS", "GF", "ABS-GF"),
                      ("ASA", "CF", "ASA-CF"), ("PC", "CF", "PC-CF"), ("PPS", "CF", "PPS-CF"), ("PPA", "CF", "PPA-CF"),
                      ("PPA", "GF", "PPA-CF"), ("PP", "GF", "PP-GF"), ("PA", "CF", "PA-CF"), ("PA", "GF", "PA-GF")):
        if a in toks and b in toks:
            return key
    for frag, key in _TYPE_ORDER:
        if any(x.startswith(frag) for x in toks):
            if key == "TPU" and re.search(r"\b8[05]A\b", n + " " + t):
                return "TPU-85A"
            return key
    for x in toks:
        if re.fullmatch(r"PPA(-.*)?", x):
            return "PPA-CF"  # PPA wird praktisch nur faserverstärkt gedruckt; Richtwerte dieser Klasse
        for pre, key in (("PA", "PA"), ("PC", "PC"), ("PP", "PP"), ("PE", None)):
            if re.fullmatch(pre + r"(\d+)?(-.*)?", x):
                return key
    if "PLA" in t:
        for frag, key in (("SILK", "PLA-SILK"), ("MATT", "PLA-MATT"), ("WOOD", "PLA-HOLZ"), ("HOLZ", "PLA-HOLZ"),
                          ("METAL", "PLA-METALL"), ("GLOW", "PLA-GLOW"), ("TOUGH", "PLA+"), ("PLA+", "PLA+"), ("PRO", "PLA+"),
                          ("HIGH SPEED", "PLA-HS"), ("HYPER", "PLA-HS"), ("RAPIDO", "PLA-HS")):
            if frag in n + " " + t:
                return key
        return "PLA"
    return None


# ---------------------------------------------------------------- Drucker

def _d(hersteller, modell, bauraum, duese_max, bett_max, gehaeuse, kammer_c, kinematik, engine=(), extra=""):
    return {"id": re.sub(r"[^a-z0-9]+", "_", f"{hersteller} {modell}".lower()).strip("_"), "hersteller": hersteller, "modell": modell,
            "bauraum": list(bauraum) if bauraum else None, "duese_max_c": duese_max, "bett_max_c": bett_max, "gehaeuse": gehaeuse,
            "kammer_beheizt_c": kammer_c, "kinematik": kinematik, "engine": list(engine), "hinweis": extra, "quelle": QUELLE_DR}


DRUCKER: list[dict[str, Any]] = [
    _d("Bambu Lab", "A1 mini", (180, 180, 180), 300, 80, "offen", None, "Bettschubser", ["Bambu Lab A1 mini 0.4 nozzle"]),
    _d("Bambu Lab", "A1", (256, 256, 256), 300, 100, "offen", None, "Bettschubser", ["Bambu Lab A1 0.4 nozzle"]),
    _d("Bambu Lab", "P1P", (256, 256, 256), 300, 100, "offen", None, "CoreXY", ["Bambu Lab P1P 0.4 nozzle"]),
    _d("Bambu Lab", "P1S", (256, 256, 256), 300, 100, "geschlossen", None, "CoreXY", ["Bambu Lab P1S 0.4 nozzle"]),
    _d("Bambu Lab", "X1 Carbon", (256, 256, 256), 300, 110, "geschlossen", None, "CoreXY", ["Bambu Lab X1 Carbon 0.4 nozzle"]),
    _d("Bambu Lab", "X1E", (256, 256, 256), 320, 110, "geschlossen", 60, "CoreXY", ["Bambu Lab X1E 0.4 nozzle"]),
    _d("Bambu Lab", "H2D", (350, 320, 325), 350, 120, "geschlossen", 65, "CoreXY", ["Bambu Lab H2D 0.4 nozzle"], "Zweidüsen-System; Bauraum je Düse kleiner"),
    _d("Bambu Lab", "H2S", (340, 320, 340), 350, 120, "geschlossen", 65, "CoreXY", ["Bambu Lab H2S 0.4 nozzle"]),
    _d("Bambu Lab", "P2S", None, None, None, "geschlossen", None, "CoreXY", ["Bambu Lab P2S 0.4 nozzle"]),
    _d("Bambu Lab", "X2D", None, None, None, "geschlossen", None, "CoreXY", ["Bambu Lab X2D 0.4 nozzle"]),
    _d("Prusa Research", "MK4S", (250, 210, 220), 290, 120, "offen", None, "Bettschubser", [], "Gehäuse als Zubehör"),
    _d("Prusa Research", "MK4", (250, 210, 220), 290, 120, "offen", None, "Bettschubser"),
    _d("Prusa Research", "MK3S+", (250, 210, 210), 300, 120, "offen", None, "Bettschubser", ["Prusa MK3S 0.4 nozzle"]),
    _d("Prusa Research", "MINI+", (180, 180, 180), 280, 100, "offen", None, "Bettschubser", ["Prusa MINI 0.4 nozzle"]),
    _d("Prusa Research", "Core One", (250, 220, 270), 290, 120, "geschlossen", None, "CoreXY"),
    _d("Prusa Research", "XL", (360, 360, 360), 290, 120, "offen", None, "CoreXY", [], "Werkzeugwechsler bis 5 Köpfe"),
    _d("Creality", "Ender-3 V3 SE", (220, 220, 250), 260, 100, "offen", None, "Bettschubser"),
    _d("Creality", "Ender-3 V3 KE", (220, 220, 240), 300, 100, "offen", None, "Bettschubser", ["Creality Ender-3 V3 KE 0.4 nozzle"]),
    _d("Creality", "Ender-3 V3", None, None, None, "offen", None, "CoreXZ", ["Creality Ender-3 V3 0.4 nozzle"]),
    _d("Creality", "Ender-3 V2", (220, 220, 250), 260, 100, "offen", None, "Bettschubser", ["Creality Ender-3 V2 0.4 nozzle"]),
    _d("Creality", "Ender-3 S1", (220, 220, 270), 260, 100, "offen", None, "Bettschubser", ["Creality Ender-3 S1 0.4 nozzle"]),
    _d("Creality", "K1", (220, 220, 250), 300, 100, "geschlossen", None, "CoreXY", ["Creality K1 0.4 nozzle"]),
    _d("Creality", "K1C", (220, 220, 250), 300, 100, "geschlossen", None, "CoreXY", ["Creality K1C 0.4 nozzle"]),
    _d("Creality", "K1 Max", (300, 300, 300), 300, 100, "geschlossen", None, "CoreXY", ["Creality K1 Max 0.4 nozzle"]),
    _d("Creality", "K2 Plus", (350, 350, 350), 350, 120, "geschlossen", 60, "CoreXY"),
    _d("Elegoo", "Neptune 4", (225, 225, 265), 300, 110, "offen", None, "Bettschubser", ["Elegoo Neptune 4 0.4 nozzle"]),
    _d("Elegoo", "Neptune 4 Pro", (225, 225, 265), 300, 110, "offen", None, "Bettschubser", ["Elegoo Neptune 4 Pro 0.4 nozzle"]),
    _d("Elegoo", "Neptune 4 Plus", (320, 320, 385), 300, 100, "offen", None, "Bettschubser", ["Elegoo Neptune 4 Plus 0.4 nozzle"]),
    _d("Elegoo", "Neptune 4 Max", (420, 420, 480), 300, 100, "offen", None, "Bettschubser", ["Elegoo Neptune 4 Max 0.4 nozzle"]),
    _d("Elegoo", "Centauri Carbon", (256, 256, 256), 320, 110, "geschlossen", None, "CoreXY"),
    _d("Anycubic", "Kobra 3", (250, 250, 260), 300, 120, "offen", None, "Bettschubser"),
    _d("Anycubic", "Kobra S1", (250, 250, 250), 320, 120, "geschlossen", None, "CoreXY"),
    _d("Anycubic", "Kobra 2", (220, 220, 250), 260, 110, "offen", None, "Bettschubser", ["Anycubic Kobra 2 0.4 nozzle"]),
    _d("Qidi", "X-Plus 4", (305, 305, 280), 370, 120, "geschlossen", 65, "CoreXY", ["Qidi X-Plus 4 0.4 nozzle"]),
    _d("Qidi", "Q1 Pro", (245, 245, 240), 350, 120, "geschlossen", 60, "CoreXY", ["Qidi Q1 Pro 0.4 nozzle"]),
    _d("Qidi", "X-Max 3", (325, 325, 315), 350, 120, "geschlossen", 65, "CoreXY", ["Qidi X-Max 3 0.4 nozzle"]),
    _d("Qidi", "X-Plus 3", (280, 280, 270), 350, 120, "geschlossen", 65, "CoreXY", ["Qidi X-Plus 3 0.4 nozzle"]),
    _d("Sovol", "SV08", (350, 350, 345), 300, 100, "offen", None, "CoreXY", [], "Voron-2.4-Bauweise"),
    _d("Sovol", "SV06", (220, 220, 250), 300, 100, "offen", None, "Bettschubser"),
    _d("Voron", "2.4 (250)", (250, 250, 250), None, None, "geschlossen", None, "CoreXY", ["Voron 2.4 250 0.4 nozzle"], "Bausatz: Temperaturen je Aufbau"),
    _d("Voron", "2.4 (300)", (300, 300, 300), None, None, "geschlossen", None, "CoreXY", ["Voron 2.4 300 0.4 nozzle"], "Bausatz: Temperaturen je Aufbau"),
    _d("Voron", "2.4 (350)", (350, 350, 350), None, None, "geschlossen", None, "CoreXY", ["Voron 2.4 350 0.4 nozzle"], "Bausatz: Temperaturen je Aufbau"),
    _d("Voron", "Trident (300)", (300, 300, 250), None, None, "geschlossen", None, "CoreXY", ["Voron Trident 300 0.4 nozzle"], "Bausatz"),
    _d("Flashforge", "Adventurer 5M", (220, 220, 220), 280, 110, "offen", None, "CoreXY"),
    _d("Flashforge", "Adventurer 5M Pro", (220, 220, 220), 280, 110, "geschlossen", None, "CoreXY"),
    _d("Anker", "M5", (235, 235, 250), 260, 100, "offen", None, "Bettschubser", ["Anker M5 0.4 nozzle"]),
    _d("Anker", "M5C", (220, 220, 250), 300, 100, "offen", None, "Bettschubser", ["Anker M5C 0.4 nozzle"]),
    _d("Ultimaker", "S5", (330, 240, 300), 280, 140, "geschlossen", None, "kartesisch (Portal)"),
    _d("Raise3D", "Pro3", (300, 300, 300), 300, 120, "geschlossen", None, "kartesisch (Portal)", [], "Zweidüsen-System"),
]


# ---------------------------------------------------------------- Filamente (Tabelle; Engine-Herstellerprofile kommen live dazu)

def _f(hersteller, produkt, material, duese, bett, dichte=None, empfohlen=None, extra=""):
    return {"id": re.sub(r"[^a-z0-9]+", "_", f"{hersteller} {produkt}".lower()).strip("_"), "hersteller": hersteller,
            "produkt": produkt, "material": material, "duese_c": list(duese), "bett_c": list(bett), "dichte": dichte,
            "empfohlen_c": empfohlen, "hinweis": extra, "quelle": QUELLE_FIL, "herkunft": "tabelle"}


FILAMENTE: list[dict[str, Any]] = [
    # Prusament (Prusa Research)
    _f("Prusament", "PLA", "PLA", (205, 225), (40, 60), 1.24, 215),
    _f("Prusament", "PLA Blend", "PLA", (205, 225), (40, 60), 1.24, 215),
    _f("Prusament", "PETG", "PETG", (230, 250), (70, 90), 1.27, 240),
    _f("Prusament", "PETG Carbon Fiber", "PETG-CF", (250, 270), (70, 90), None, 260, "gehärtete Düse"),
    _f("Prusament", "ASA", "ASA", (250, 270), (105, 110), 1.07, 260),
    _f("Prusament", "PC Blend", "PC", (265, 285), (100, 115), 1.22, 275),
    _f("Prusament", "PC Blend Carbon Fiber", "PC-CF", (275, 295), (100, 115), None, 285, "gehärtete Düse"),
    _f("Prusament", "PA11 Carbon Fiber", "PA-CF", (275, 295), (100, 110), None, 285, "gehärtete Düse; trocken drucken"),
    _f("Prusament", "PVB", "PVB", (205, 225), (50, 75), 1.08, 215),
    _f("Prusament", "rPLA", "PLA", (205, 225), (40, 60), 1.24, 215),
    # Extrudr
    _f("Extrudr", "PLA NX2", "PLA", (200, 230), (50, 70), None, 215),
    _f("Extrudr", "GreenTEC Pro", "PLA+", (200, 230), (50, 70), None, 215, "Biopolymer-Mischung, wärmefester als PLA (Datenblatt)"),
    _f("Extrudr", "PETG", "PETG", (220, 250), (60, 90), None, 235),
    _f("Extrudr", "PCTG", "PCTG", (240, 270), (70, 90), None, 255),
    _f("Extrudr", "ABS", "ABS", (235, 260), (90, 110), None, 245),
    _f("Extrudr", "ASA", "ASA", (235, 260), (90, 110), None, 250),
    _f("Extrudr", "Flex Medium", "TPU", (210, 235), (30, 60), None, 220),
    _f("Extrudr", "Flex Hard", "TPU", (210, 235), (30, 60), None, 225),
    # Polymaker (Ergänzung zu den Engine-Profilen)
    _f("Polymaker", "PolyMax PLA", "PLA+", (190, 230), (25, 60), None, 210),
    _f("Polymaker", "Polymaker PLA Pro", "PLA+", (190, 230), (25, 60), None, 215),
    _f("Polymaker", "PolyLite PC", "PC", (250, 270), (90, 105), None, 260),
    _f("Polymaker", "PolyMide CoPA", "PA", (250, 270), (25, 50), None, 260, "auf PEI oder Garolite; trocken drucken"),
    _f("Polymaker", "PolyFlex TPU95", "TPU", (210, 230), (25, 60), None, 220),
    _f("Polymaker", "PolySonic PLA", "PLA-HS", (190, 230), (25, 65), None, 220),
    # eSUN
    _f("eSUN", "PLA+", "PLA+", (205, 225), (60, 80), None, 215),
    _f("eSUN", "PLA Basic", "PLA", (190, 220), (45, 60), None, 205),
    _f("eSUN", "PLA Matte", "PLA-MATT", (190, 220), (45, 60), None, 210),
    _f("eSUN", "ePLA-HS", "PLA-HS", (190, 230), (45, 65), None, 220),
    _f("eSUN", "PETG", "PETG", (230, 250), (75, 85), None, 240),
    _f("eSUN", "ABS+", "ABS", (230, 260), (95, 110), None, 245),
    _f("eSUN", "ASA", "ASA", (240, 260), (90, 110), None, 250),
    _f("eSUN", "eTPU-95A", "TPU", (200, 230), (30, 60), None, 215),
    _f("eSUN", "ePA-CF", "PA-CF", (260, 280), (70, 90), None, 270, "gehärtete Düse; trocken drucken"),
    # SUNLU (Ergänzung)
    _f("SUNLU", "PLA", "PLA", (200, 230), (50, 70), None, 210),
    _f("SUNLU", "ABS", "ABS", (230, 260), (90, 110), None, 245),
    _f("SUNLU", "TPU 95A", "TPU", (210, 230), (30, 60), None, 220),
    # Elegoo
    _f("Elegoo", "PLA", "PLA", (190, 220), (45, 65), None, 210),
    _f("Elegoo", "PLA+", "PLA+", (205, 230), (45, 65), None, 215),
    _f("Elegoo", "Rapid PLA+", "PLA-HS", (200, 230), (45, 65), None, 220),
    _f("Elegoo", "PETG", "PETG", (230, 250), (70, 80), None, 240),
    _f("Elegoo", "ASA", "ASA", (240, 270), (90, 110), None, 255),
    # Overture (Ergänzung)
    _f("Overture", "PETG", "PETG", (230, 250), (70, 85), None, 240),
    _f("Overture", "TPU", "TPU", (210, 230), (30, 60), None, 220),
    _f("Overture", "ASA", "ASA", (240, 260), (90, 110), None, 250),
    # Fillamentum
    _f("Fillamentum", "PLA Extrafill", "PLA", (190, 210), (50, 60), None, 200),
    _f("Fillamentum", "PETG", "PETG", (230, 250), (70, 90), None, 240),
    _f("Fillamentum", "ASA Extrafill", "ASA", (245, 265), (95, 110), None, 255),
    _f("Fillamentum", "Flexfill TPU 98A", "TPU", (220, 235), (30, 60), None, 230),
    _f("Fillamentum", "CPE HG100", "PETG", (250, 270), (70, 90), None, 260, "Copolyester (CPE)"),
    # Fiberlogy
    _f("Fiberlogy", "Easy PLA", "PLA", (200, 230), (50, 70), None, 210),
    _f("Fiberlogy", "Easy PETG", "PETG", (230, 250), (80, 90), None, 240),
    _f("Fiberlogy", "ASA", "ASA", (245, 265), (90, 110), None, 255),
    _f("Fiberlogy", "Nylon PA12", "PA12", (250, 270), (80, 100), None, 260),
    _f("Fiberlogy", "Fiberflex 40D", "TPU", (220, 240), (40, 60), None, 230),
    # das Filament
    _f("das Filament", "PLA", "PLA", (200, 220), (50, 60), None, 210),
    _f("das Filament", "PETG", "PETG", (230, 250), (70, 85), None, 240),
    _f("das Filament", "ASA", "ASA", (240, 260), (90, 110), None, 250),
    # colorFabb
    _f("colorFabb", "PLA/PHA", "PLA", (195, 220), (50, 60), None, 210),
    _f("colorFabb", "nGen", "PETG", (230, 250), (75, 85), None, 240, "Copolyester (Amphora)"),
    _f("colorFabb", "XT", "PETG", (240, 260), (70, 80), None, 250, "Copolyester (Amphora)"),
    _f("colorFabb", "varioShore TPU", "TPU-85A", (190, 250), (30, 50), None, 220, "schäumt je nach Temperatur auf"),
    # Formfutura
    _f("Formfutura", "EasyFil PLA", "PLA", (190, 220), (50, 60), None, 205),
    _f("Formfutura", "HDglass", "PETG", (230, 260), (70, 85), None, 245),
    _f("Formfutura", "ApolloX", "ASA", (240, 260), (90, 110), None, 250),
    # Spectrum
    _f("Spectrum", "PLA Premium", "PLA", (190, 220), (40, 60), None, 210),
    _f("Spectrum", "PETG Premium", "PETG", (230, 250), (70, 90), None, 240),
    _f("Spectrum", "ASA 275", "ASA", (240, 270), (90, 110), None, 255),
    # Creality / Anycubic / Geeetech / Kingroon / Eryone / Jayo
    _f("Creality", "Hyper PLA", "PLA-HS", (190, 230), (50, 65), None, 220),
    _f("Creality", "Ender PLA", "PLA", (190, 220), (45, 60), None, 205),
    _f("Creality", "Hyper PETG", "PETG", (230, 260), (70, 85), None, 245),
    _f("Creality", "Hyper ABS", "ABS", (240, 270), (90, 110), None, 255),
    _f("Anycubic", "PLA", "PLA", (190, 230), (45, 60), None, 210),
    _f("Anycubic", "PETG", "PETG", (230, 250), (70, 80), None, 240),
    _f("Geeetech", "PLA", "PLA", (185, 215), (45, 60), None, 200),
    _f("Kingroon", "PLA", "PLA", (190, 220), (45, 60), None, 205),
    _f("Eryone", "PLA", "PLA", (190, 220), (45, 60), None, 205),
    _f("Jayo", "PLA", "PLA", (190, 220), (45, 60), None, 205),
    _f("Jayo", "PETG", "PETG", (220, 250), (70, 80), None, 235),
    # Spezial: Recreus, NinjaTek, BASF Forward AM (Ultrafuse), Azurefilm, Devil Design, Rosa3D, 3DJake
    _f("Recreus", "Filaflex 82A", "TPU-85A", (215, 235), (30, 60), None, 225, "sehr weich: Direktextruder"),
    _f("Recreus", "Filaflex 95A", "TPU", (215, 235), (30, 60), None, 225),
    _f("NinjaTek", "NinjaFlex 85A", "TPU-85A", (225, 235), (30, 60), None, 230, "sehr weich: Direktextruder"),
    _f("NinjaTek", "Cheetah 95A", "TPU", (225, 245), (30, 60), None, 235),
    _f("BASF Forward AM", "Ultrafuse PLA", "PLA", (210, 230), (50, 60), None, 220),
    _f("BASF Forward AM", "Ultrafuse PET", "PETG", (210, 230), (70, 80), None, 220, "PET-Copolymer"),
    _f("BASF Forward AM", "Ultrafuse PAHT CF15", "PA-CF", (260, 280), (100, 120), None, 270, "gehärtete Düse; trocken drucken"),
    _f("Azurefilm", "PLA", "PLA", (195, 220), (50, 60), None, 210),
    _f("Azurefilm", "PETG", "PETG", (230, 250), (70, 85), None, 240),
    _f("Devil Design", "PLA", "PLA", (190, 220), (50, 60), None, 205),
    _f("Devil Design", "PETG", "PETG", (230, 250), (70, 85), None, 240),
    _f("Rosa3D", "PLA Starter", "PLA", (195, 220), (50, 60), None, 210),
    _f("Rosa3D", "PETG Standard", "PETG", (225, 245), (70, 85), None, 235),
    _f("3DJake", "ecoPLA", "PLA", (190, 220), (50, 60), None, 205),
    _f("3DJake", "PETG", "PETG", (230, 250), (70, 85), None, 240),
    _f("3DJake", "ASA", "ASA", (240, 260), (90, 110), None, 250),
]

ENGINE_BRANDS = {  # Namensanfang in der Engine -> Hersteller
    "Bambu ": "Bambu Lab", "PolyLite": "Polymaker", "PolyTerra": "Polymaker", "Fiberon": "Polymaker", "SUNLU": "SUNLU",
    "eSUN": "eSUN", "Overture": "Overture", "QIDI": "Qidi", "Generic": "Generisch",
}


def _engine_filaments(presets: dict[str, Any]) -> list[dict[str, Any]]:
    """Herstellerfilamente der Engine, nach Produkt zusammengefasst (Name ohne „@Drucker“)."""
    prods: dict[str, dict[str, Any]] = {}
    for f in presets.get("filament", []):
        if f.get("origin") == "eigene":
            continue
        base = f["name"].split(" @")[0].strip()
        brand = next((b for k, b in ENGINE_BRANDS.items() if base.startswith(k)), None)
        if brand is None:
            continue
        e = prods.setdefault(base, {"id": "engine_" + re.sub(r"[^a-z0-9]+", "_", base.lower()).strip("_"), "hersteller": brand,
                                    "produkt": base, "material": material_key(base.replace(brand, ""), base), "herkunft": "engine",
                                    "quelle": "Profil der lokalen Engine (Bambu Studio), Werte live", "profile": [], "drucker": set()})
        e["profile"].append(f["name"])
        e["drucker"].update(f.get("compatible_printers") or [])
    out = []
    for e in prods.values():
        e["drucker"] = sorted(e["drucker"])
        out.append(e)
    return sorted(out, key=lambda x: (x["hersteller"], x["produkt"]))


VENDOR_NAMEN = {"BBL": "Bambu Lab"}  # Herstellerordner der Engine -> Herstellername


def drucker_liste(presets: dict[str, Any] | None) -> list[dict[str, Any]]:
    """Tabelle + jede Engine-Maschine; Tabelleneinträge werden mit vorhandenen Engine-Profilen verknüpft."""
    machines = {m["name"]: m for m in (presets or {}).get("machine", [])}
    out, linked = [], set()
    strip = lambda n: re.sub(r"\s+\d\.\d nozzle$", "", n)  # noqa: E731
    for d in DRUCKER:
        bases = {strip(n) for n in d["engine"]}
        # alle Düsenvarianten derselben Maschine gehören zum Tabelleneintrag (keine Doppelten ohne Daten)
        eng = [n for n in sorted(machines) if n in d["engine"] or (strip(n) in bases and machines[n].get("origin") != "eigene")]
        e = {**d, "engine": eng, "schichtberechnung": bool(eng)}
        linked.update(eng)
        out.append(e)
    for name, m in sorted(machines.items()):
        if name in linked or m.get("origin") == "eigene":
            continue
        mod = re.sub(r"\s+\d\.\d nozzle$", "", name)
        out.append({"id": "engine_" + re.sub(r"[^a-z0-9]+", "_", name.lower()).strip("_"), "hersteller": VENDOR_NAMEN.get(m.get("vendor", ""), m.get("vendor", "")),
                    "modell": mod[len(VENDOR_NAMEN.get(m.get("vendor", ""), "\0")):].strip() or mod,
                    "bauraum": None, "duese_max_c": None, "bett_max_c": None, "gehaeuse": None, "kammer_beheizt_c": None,
                    "kinematik": None, "engine": [name], "hinweis": f"Düse {m.get('nozzle')} mm", "schichtberechnung": True,
                    "quelle": "Profil der lokalen Engine (Bambu Studio)"})
    return out


def drucker_fuer_maschine(machine: str | None) -> dict[str, Any] | None:
    if not machine:
        return None
    base = re.sub(r"\s+\d\.\d nozzle$", "", machine)
    for d in DRUCKER:
        if machine in d["engine"] or any(re.sub(r"\s+\d\.\d nozzle$", "", n) == base for n in d["engine"]):
            return d
    return None


def filament_liste(presets: dict[str, Any] | None) -> list[dict[str, Any]]:
    eng = _engine_filaments(presets or {})
    have = {(e["hersteller"].lower(), e["produkt"].lower()) for e in eng}
    tab = [dict(f) for f in FILAMENTE if (f["hersteller"].lower(), f["produkt"].lower()) not in have]  # Kopien: Aufrufer ergänzen Felder
    return sorted(eng + tab, key=lambda x: (x["hersteller"].lower(), x["produkt"].lower()))


def suche(liste: list[dict[str, Any]], q: str = "", **filt: Any) -> list[dict[str, Any]]:
    words = [w for w in q.lower().split() if w]
    out = []
    for e in liste:
        hay = " ".join(str(e.get(k) or "") for k in ("hersteller", "produkt", "modell", "material", "kinematik", "gehaeuse")).lower()
        if all(w in hay for w in words) and all(v in (None, "") or str(e.get(k)) == str(v) for k, v in filt.items()):
            out.append(e)
    return out


# ---------------------------------------------------------------- Prüfung Drucker × Material

def pruefe_kombination(drucker: dict[str, Any] | None, mat_key: str | None) -> list[dict[str, str]]:
    """Hinweise, ob ein Material auf dem Drucker sinnvoll ist (Gehäuse, Temperaturen, Düse)."""
    out: list[dict[str, str]] = []
    m = MATERIALIEN.get(mat_key or "")
    if not m or not drucker:
        return out
    nmax, bmax = drucker.get("duese_max_c"), drucker.get("bett_max_c")
    if nmax is not None and m["duese_c"][0] > nmax:
        out.append({"level": "fehler", "text": f"{m['name']} braucht mindestens {m['duese_c'][0]} °C Düse, der Drucker schafft {nmax} °C"})
    elif nmax is not None and m["duese_c"][1] > nmax:
        out.append({"level": "warnung", "text": f"{m['name']}: obere Düsentemperatur {m['duese_c'][1]} °C über dem Maximum {nmax} °C"})
    if bmax is not None and m["bett_c"][0] > bmax:
        out.append({"level": "fehler", "text": f"{m['name']} braucht mindestens {m['bett_c'][0]} °C Bett, der Drucker schafft {bmax} °C"})
    geh = drucker.get("gehaeuse")
    if m["kammer"] == "beheizt" and not drucker.get("kammer_beheizt_c"):
        out.append({"level": "fehler", "text": f"{m['name']} braucht eine beheizte Kammer"})
    elif m["kammer"] == "nötig" and geh == "offen":
        out.append({"level": "warnung", "text": f"{m['name']} verzieht sich ohne geschlossenen Bauraum: Gehäuse oder Abdeckung verwenden"})
    if m["abrasiv"]:
        out.append({"level": "hinweis", "text": f"{m['name']} ist abrasiv: gehärtete Düse verwenden"})
    if m["flexibel"] and drucker.get("kinematik") and "bowden" in str(drucker.get("hinweis", "")).lower():
        out.append({"level": "warnung", "text": "Flexibles Material mit Bowden-Extruder: sehr langsam drucken"})
    return out


# ---------------------------------------------------------------- Tabellenfilament -> Engine-Profil

_BED_KEYS = ("hot_plate_temp", "hot_plate_temp_initial_layer", "textured_plate_temp", "textured_plate_temp_initial_layer",
             "eng_plate_temp", "eng_plate_temp_initial_layer", "cool_plate_temp", "cool_plate_temp_initial_layer",
             "supertack_plate_temp", "supertack_plate_temp_initial_layer")
_GENERIC = {"PLA": "PLA", "PLA+": "PLA", "PLA-MATT": "PLA", "PLA-SILK": "PLA Silk", "PLA-HS": "PLA High Speed", "PLA-CF": "PLA-CF",
            "PLA-HOLZ": "PLA", "PLA-METALL": "PLA", "PLA-GLOW": "PLA", "PVB": "PLA", "PETG": "PETG", "PETG-CF": "PETG-CF",
            "PCTG": "PCTG", "PET-CF": "PETG-CF", "ABS": "ABS", "ABS-GF": "ABS", "ASA": "ASA", "ASA-CF": "ASA", "HIPS": "HIPS",
            "PC": "PC", "PC-ABS": "PC", "PC-CF": "PC", "PA": "PA", "PA12": "PA", "PA-CF": "PA-CF", "PA-GF": "PA-CF",
            "PPA-CF": "PPA-CF", "PPS": "PPS", "PPS-CF": "PPS-CF", "PP": "PP", "PP-GF": "PP-GF", "TPU": "TPU", "TPU-85A": "TPU",
            "TPE": "TPU", "PVA": "PVA", "BVOH": "BVOH"}


def basisprofil(presets: dict[str, Any], machine: str, mat_key: str) -> str | None:
    """„Generic <Material>“-Profil, das für die Maschine freigegeben ist (Engine). Rückfall: Generic PLA/PETG/ABS."""
    gen = _GENERIC.get(mat_key)
    cands = [f["name"] for f in presets.get("filament", []) if machine in (f.get("compatible_printers") or [])
             and f.get("origin") != "eigene"]
    for want in ([gen] if gen else []) + ([g for g in ("PETG", "ABS", "PLA") if gen and gen.startswith(g)]):
        for n in cands:
            if n.split(" @")[0] == f"Generic {want}":
                return n
    return None


def ableiten(presets: dict[str, Any], eintrag: dict[str, Any], machine: str, base_data: dict[str, Any] | None = None) -> dict[str, Any]:
    """Engine-Profil (Rohdaten für import_user_profile) aus einem Tabellenfilament für eine Maschine."""
    if eintrag.get("herkunft") != "tabelle":
        raise CadError("SCHEMA_INVALID", "Nur Tabellenfilamente werden abgeleitet; Engine-Profile direkt wählen")
    mk = eintrag["material"]
    base = basisprofil(presets, machine, mk)
    if base is None:
        raise CadError("PROFILE_MISSING", f"Für „{machine}“ gibt es kein passendes Generic-{_GENERIC.get(mk, mk)}-Profil in der Engine",
                       hint="Anderen Drucker wählen oder ein Profil des Filamentherstellers importieren")
    lo, hi = eintrag["duese_c"]
    t = eintrag.get("empfohlen_c") or int(round((lo + hi) / 10.0) * 5)
    t0 = min(hi, t + 5)
    bed = int(round(sum(eintrag["bett_c"]) / 2))
    name = f"{eintrag['hersteller']} {eintrag['produkt']} @{machine}"
    name = re.sub(r"[\\/:*?\"<>|]", "-", name)[:120]
    raw: dict[str, Any] = {"name": name, "inherits": base, "filament_vendor": [eintrag["hersteller"]],
                           "nozzle_temperature": [str(t)], "nozzle_temperature_initial_layer": [str(t0)],
                           "nozzle_temperature_range_low": [str(lo)], "nozzle_temperature_range_high": [str(hi)],
                           "compatible_printers": [machine], "filament_settings_id": [name],
                           "filament_notes": [f"KOMBA Factory: {QUELLE_FIL}. Basis {base}."]}
    for k in _BED_KEYS:  # nur Platten, die das Basisprofil unterstützt (0 = ungeeignet bleibt 0)
        if base_data is None:
            raw[k] = [str(bed)]
        elif k in base_data:
            bv = base_data[k][0] if isinstance(base_data[k], list) and base_data[k] else (base_data[k] or "")
            if str(bv).strip() not in ("", "0"):
                raw[k] = [str(bed)]
    if eintrag.get("dichte"):
        raw["filament_density"] = [str(eintrag["dichte"])]
    return raw


def zusammenfassung(presets: dict[str, Any] | None) -> dict[str, Any]:
    fl, dl = filament_liste(presets), drucker_liste(presets)
    return {"materialien": len(MATERIALIEN), "drucker": len(dl), "drucker_mit_schichtberechnung": sum(1 for d in dl if d["schichtberechnung"]),
            "filamente": len(fl), "filament_hersteller": len({f["hersteller"] for f in fl}),
            "hersteller_drucker": len({d["hersteller"] for d in dl})}
