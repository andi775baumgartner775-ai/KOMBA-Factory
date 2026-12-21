"""Erzeugt cadwb/loesungen/rezepte/stirnradpaar.json (Evolventenflanken als Polygonzug, 4 Stützpunkte je Flanke)."""
import json
from pathlib import Path

OUT = Path(__file__).resolve().parents[2] / "cadwb" / "loesungen" / "rezepte" / "stirnradpaar.json"


def rad(i):
    b = {}
    b[f"r{i}"] = f"modul*z{i}/2"
    b[f"rb{i}"] = f"r{i}*cos(20)"
    b[f"ra{i}"] = f"r{i} + modul"
    b[f"rf{i}"] = f"r{i} - 1.25*modul"
    b[f"psi{i}"] = f"pi/(2*z{i}) - spiel/(4*r{i})"
    b[f"ri{i}"] = f"rf{i} - 0.3*modul"
    b[f"p0_{i}"] = f"max(rb{i}, rf{i} + 0.05*modul)"
    for k in (1, 2):
        b[f"p{k}_{i}"] = f"p0_{i} + {k}*(ra{i} - p0_{i})/3"
    b[f"p3_{i}"] = f"ra{i}"
    for k in range(4):
        b[f"t{k}_{i}"] = f"degrees(psi{i} + inv20 - (tan(acos(rb{i}/p{k}_{i})) - radians(acos(rb{i}/p{k}_{i}))))"
    return b


def zahn(i, cx, cy, phi):
    pts = [(f"ri{i}", f"-t0_{i}")] + [(f"p{k}_{i}", f"-t{k}_{i}") for k in range(4)] + \
          [(f"p{k}_{i}", f"t{k}_{i}") for k in (3, 2, 1, 0)] + [(f"ri{i}", f"t0_{i}")]
    def xy(p):
        r, t = p
        return [f"={cx} + {r}*cos({phi} + {t})", f"={cy} + {r}*sin({phi} + {t})"]
    ents = []
    for n in range(len(pts)):
        ents.append({"id": f"l{n + 1}", "type": "line", "p1": xy(pts[n]), "p2": xy(pts[(n + 1) % len(pts)])})
    return ents


def rad_teil(i, cx, cy, phi, label):
    return {"op": "add_part", "part": {"id": f"{{p}}rad{i}", "label": label, "features": [
        {"id": "kern", "op": "cylinder", "diameter": f"=2*rf{i} + 0.02", "height": "=breite", "at": [f"={cx}", f"={cy}", "=z"]},
        {"id": "zahn", "op": "add_extrude", "label": "Zahn (Evolvente)", "distance": "=breite",
         "sketch": {"plane": {"base": "XY", "offset": "=z"}, "entities": zahn(i, cx, cy, phi)}},
        {"id": "zaehne", "op": "pattern", "kind": "circular", "features": ["zahn"], "count": f"=z{i}", "axis": "Z",
         "center": [f"={cx}", f"={cy}", "=z"]},
        {"id": "bohrung", "op": "hole", "diameter": "=bohrung", "at": [f"={cx}", f"={cy}", "=z + breite"], "direction": "-Z", "through": True},
    ]}}


ber = {"inv20": "tan(20) - radians(20)", "a": "modul*(z1 + z2)/2", "phi2": "180 + 180/z2"}
ber.update(rad(1))
ber.update(rad(2))
rez = {
    "format": "komba-loesung", "id": "stirnradpaar", "version": 1, "name": "Stirnradpaar (Evolvente)", "kategorie": "getriebe",
    "beschreibung": "Zwei gerade Stirnräder mit Evolventenverzahnung (Eingriffswinkel 20°, Kopfhöhe 1·m, Fußhöhe 1,25·m) im Achsabstand "
                    "a = m·(z1+z2)/2. Die Flanken sind als Polygonzug mit vier Stützpunkten je Flanke angenähert. Das Flankenspiel entsteht "
                    "durch dünnere Zähne. Rad 2 ist mit Rad 1 gekoppelt (Übersetzung −z1/z2).",
    "funktionen": ["Drehung übertragen", "Drehzahl untersetzen", "Drehzahl übersetzen", "Drehrichtung umkehren", "Zahnradgetriebe"],
    "stichworte": ["zahnrad", "zahnraeder", "getriebe", "stirnrad", "uebersetzung", "untersetzung", "evolvente", "ritzel", "antrieb"],
    "eingaben": {
        "modul": {"label": "Modul", "einheit": "mm", "standard": 1.5, "min": 0.8, "max": 3, "hinweis": "Ab Modul 1 gut druckbar (0,4-mm-Düse)"},
        "z1": {"label": "Zähne Rad 1 (Antrieb)", "einheit": "Stück", "art": "count", "standard": 15, "min": 12, "max": 60},
        "z2": {"label": "Zähne Rad 2", "einheit": "Stück", "art": "count", "standard": 30, "min": 12, "max": 90},
        "breite": {"label": "Zahnbreite", "einheit": "mm", "standard": 8, "min": 3, "max": 30},
        "spiel": {"label": "Flankenspiel", "einheit": "mm", "art": "clearance", "standard": 0.3, "min": 0.1, "max": 0.8,
                  "hinweis": "Gedruckte Räder brauchen mehr Flankenspiel als gefräste"},
        "bohrung": {"label": "Bohrung (Welle)", "einheit": "mm", "standard": 5, "min": 2, "max": 12}
    },
    "berechnet": ber,
    "bedingungen": [
        {"expr": "{p}modul*({p}z1 - 2.5)/2 - {p}bohrung/2", "min": 1.5, "meldung": "Bohrung zu groß für Rad 1: unter dem Zahnfuß bleiben weniger als 1,5 mm Wand"},
        {"expr": "{p}modul*({p}z2 - 2.5)/2 - {p}bohrung/2", "min": 1.5, "meldung": "Bohrung zu groß für Rad 2: unter dem Zahnfuß bleiben weniger als 1,5 mm Wand"}
    ],
    "grenzen": {
        "masse": "Modul 0,8–3 mm, 12–60 bzw. 12–90 Zähne (unter 12 Zähnen Unterschnitt), Zahnbreite 3–30 mm.",
        "spiel": "Flankenspiel 0,1–0,8 mm, Achsabstand exakt m·(z1+z2)/2. Bohrung auf Welle mit Spieltest abstimmen.",
        "bewegungsraum": "Beide Räder drehen um parallele Z-Achsen; Kopfkreise frei halten (Durchmesser m·(z+2)).",
        "druckrichtung": "Flach drucken (Zahnbreite in Z): Flanken entstehen aus Umfängen, kein Stützmaterial.",
        "material": "PLA für Vorführungen, PETG oder PA für Dauerbetrieb. Nur für kleine Drehmomente; keine Festigkeitsrechnung enthalten.",
        "montage": ["Wellen oder Achsstifte im Achsabstand m·(z1+z2)/2 fest einbauen.", "Räder aufstecken und axial sichern.",
                    "Von Hand durchdrehen: kein Klemmen über eine volle Umdrehung von Rad 2."],
        "fremdteile": [{"text": "Welle oder Achsstift, Ø Bohrung", "anzahl": 2}],
        "fehlerbilder": ["Klemmen an einer Stelle: Achsabstand zu klein oder Rad unrund (Elefantenfuß, Naht).",
                         "Rattern/Überspringen: Achsabstand zu groß oder Achsen biegen sich.",
                         "Zahnbruch: Modul zu klein für das Drehmoment."]
    },
    "faehigkeiten": [{"groesse": "Übersetzung", "einheit": "Stück", "min": 0.2, "max": 7.5, "text": "z2/z1 von 12/60 bis 90/12"},
                     {"groesse": "Modul", "einheit": "mm", "eingabe": "modul"}],
    "befehle": [
        rad_teil(1, "x", "y", "0", "Zahnrad 1 (Antrieb)"),
        rad_teil(2, "x + a", "y", "phi2", "Zahnrad 2"),
        {"op": "set_assembly_item", "kind": "joint", "item": {"id": "{p}welle1", "label": "Welle Rad 1", "type": "revolute",
                                                              "child": "{p}rad1", "origin": ["=x", "=y", "=z"], "axis": "Z"}},
        {"op": "set_assembly_item", "kind": "joint", "item": {"id": "{p}welle2", "label": "Welle Rad 2", "type": "revolute",
                                                              "child": "{p}rad2", "origin": ["=x + a", "=y", "=z"], "axis": "Z",
                                                              "coupled": {"joint": "{p}welle1", "ratio": "=-z1/z2"}}},
        {"op": "set_assembly_item", "kind": "motion", "item": {"id": "{p}drehen", "label": "Rad 1 dreht eine Umdrehung", "joint": "{p}welle1",
                                                               "start": 0, "end": 360, "steps": 120}}
    ],
    "pruefungen": [
        {"id": "{p}eingriff", "label": "Zähne kämmen ohne Kollision (eine Zahnteilung)", "type": "kollisionsfrei", "gelenk": "{p}welle1",
         "von": 0, "bis": "=360/z1", "schritte": 16},
        {"id": "{p}spiel", "label": "Flankenspiel vorhanden", "type": "abstand", "a": "{p}rad1", "b": "{p}rad2", "min": "=spiel*0.15"}
    ],
    "testfaelle": [
        {"name": "kleines Ritzel 12:40, Modul 1", "eingaben": {"modul": 1, "z1": 12, "z2": 40, "breite": 5, "spiel": 0.25, "bohrung": 3}},
        {"name": "1:1, Modul 2", "eingaben": {"modul": 2, "z1": 20, "z2": 20, "breite": 6, "spiel": 0.4, "bohrung": 6}},
        {"name": "zu wenig Zähne", "eingaben": {"z1": 9}, "erwartet": "ungueltig", "meldung_enthaelt": "Einsatzgrenzen"},
        {"name": "Bohrung zu groß", "eingaben": {"modul": 1, "z1": 12, "bohrung": 10}, "erwartet": "ungueltig", "meldung_enthaelt": "Bohrung zu groß"}
    ],
    "versuche": [
        {"name": "Leichtlauf", "messgroesse": "Klemmstellen über eine Umdrehung von Rad 2", "einheit": "Anzahl", "ziel_max": 0,
         "methode": "Räder auf Achsen im Achsabstand montieren und langsam von Hand drehen."},
        {"name": "Flankenspiel", "messgroesse": "Verdrehspiel an Rad 2 bei festgehaltenem Rad 1", "einheit": "°",
         "methode": "Rad 1 festhalten, Rad 2 hin und her drehen, Winkel mit Zeiger und Skala ablesen."}
    ],
    "dauertest": {"groesse": "Umdrehungen Rad 1", "ziel": 10000},
    "doku": "Modul, Zähnezahlen, Breite, Flankenspiel und Bohrung wählen. Rad 1 liegt mit der Achse im Einsatzpunkt, Rad 2 im Achsabstand in +X. "
            "Im Prüfstand dreht Rad 1 eine Zahnteilung; die Kopplung dreht Rad 2 mit −z1/z2. Für Lasten über Handbetrieb Festigkeit gesondert prüfen."
}
OUT.write_text(json.dumps(rez, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
print(OUT, len(ber))
