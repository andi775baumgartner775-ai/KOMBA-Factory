"""Erzeugt die eingebauten Rezepte Schiebeführung, Lageraufnahme, Platinenhalter und Schnappverschluss.

Maße aus Normen sind als solche benannt (Kugellager ISO 15, Durchgangsbohrung ISO 273 mittel). Herstellerabhängige Werte
(Kernloch für selbstschneidende Schrauben, Spiel, Presssitz) sind Eingaben mit Hinweis auf eine eigene Versuchsreihe.
"""
import json
from pathlib import Path

DIR = Path(__file__).resolve().parents[2] / "cadwb" / "loesungen" / "rezepte"


def line_loop(pts):
    return [{"id": f"l{i + 1}", "type": "line", "p1": pts[i], "p2": pts[(i + 1) % len(pts)]} for i in range(len(pts))]


def save(r):
    (DIR / f"{r['id']}.json").write_text(json.dumps(r, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(r["id"])


# ---------------------------------------------------------------- Schiebeführung (T-Schiene, C-Schlitten, Endanschläge)
yz = lambda u, v: [f"=y + {u}", f"=z + {v}"]  # noqa: E731
T = [yz("-steg/2", "0"), yz("steg/2", "0"), yz("steg/2", "steg_h"), yz("kopf/2", "steg_h"), yz("kopf/2", "steg_h + kopf_h"),
     yz("-kopf/2", "steg_h + kopf_h"), yz("-kopf/2", "steg_h"), yz("-steg/2", "steg_h")]
C = [yz("-ca", "zb"), yz("-ci", "zb"), yz("-ci", "zl"), yz("-ck", "zl"), yz("-ck", "zi"), yz("ck", "zi"), yz("ck", "zl"),
     yz("ci", "zl"), yz("ci", "zb"), yz("ca", "zb"), yz("ca", "zt"), yz("-ca", "zt")]
save({
    "format": "komba-loesung", "id": "schiebefuehrung", "version": 1, "name": "Schiebeführung mit Endanschlägen", "kategorie": "fuehrung",
    "beschreibung": "T-Schiene auf einer Grundplatte und ein C-Schlitten, der den Schienenkopf umgreift und nicht abheben kann. "
                    "Zwei Anschlagklötze begrenzen den Hub. Schienenachse ist X.",
    "funktionen": ["Schlitten linear führen", "Teil verschieben", "Schublade führen", "Linearführung mit Anschlag", "Hub begrenzen"],
    "stichworte": ["schiene", "schlitten", "linear", "fuehrung", "schieber", "schublade", "gleiten", "verschieben", "hub", "anschlag"],
    "eingaben": {
        "laenge": {"label": "Schienenlänge", "standard": 120, "min": 40, "max": 400},
        "schlitten": {"label": "Schlittenlänge", "standard": 30, "min": 12, "max": 150},
        "kopf": {"label": "Breite Schienenkopf", "standard": 12, "min": 6, "max": 30},
        "steg": {"label": "Breite Schienensteg", "standard": 6, "min": 3, "max": 20},
        "steg_h": {"label": "Höhe Steg", "standard": 5, "min": 3, "max": 20},
        "kopf_h": {"label": "Höhe Schienenkopf", "standard": 3, "min": 2, "max": 10},
        "wand": {"label": "Wandstärke Schlitten", "art": "wall", "standard": 2.4, "min": 1.6, "max": 5},
        "spiel": {"label": "Spiel je Seite", "art": "clearance", "standard": 0.3, "min": 0.15, "max": 0.8,
                  "hinweis": "Mit einer Spieltest-Reihe auf dem eigenen Drucker bestimmen"},
        "anschlag": {"label": "Dicke Anschlagklotz", "standard": 5, "min": 3, "max": 15},
        "dicke": {"label": "Dicke Grundplatte", "art": "wall", "standard": 3, "min": 2, "max": 8}
    },
    "berechnet": {
        "ca": "kopf/2 + spiel + wand", "ck": "kopf/2 + spiel", "ci": "steg/2 + spiel",
        "zb": "steg_h - spiel - wand", "zl": "steg_h - spiel", "zi": "steg_h + kopf_h + spiel", "zt": "steg_h + kopf_h + spiel + wand",
        "breite": "kopf + 2*spiel + 2*wand + 2", "hub": "laenge - 2*anschlag - schlitten - 1"
    },
    "bedingungen": [
        {"expr": "{p}kopf - {p}steg", "min": 2, "meldung": "Schienenkopf muss mindestens 2 mm breiter als der Steg sein, sonst hält der Schlitten nicht"},
        {"expr": "{p}steg_h - 2*{p}spiel - {p}wand", "min": 0.4, "meldung": "Steg zu niedrig: die Schlittenlippen streifen die Grundplatte"},
        {"expr": "{p}laenge - 2*{p}anschlag - {p}schlitten - 1", "min": 5, "meldung": "Schiene zu kurz: weniger als 5 mm Hub"}
    ],
    "grenzen": {
        "masse": "Schiene 40–400 mm, Schlitten 12–150 mm, Kopf 6–30 mm, Steg 3–20 mm.",
        "spiel": "0,15–0,8 mm je Seite, oben und an den Lippen gleich. Längere Schlitten kippen weniger.",
        "bewegungsraum": "Schlitten fährt in X zwischen den Anschlägen; Hub = Länge − 2·Anschlag − Schlitten − 1 mm.",
        "druckrichtung": "Schiene liegend (Grundplatte auf dem Bett). Schlitten auf der Stirnseite (C-Profil steht aufrecht), "
                         "dann entsteht der Hohlraum ohne Stützen.",
        "material": "PLA, PETG. Für Dauerbetrieb PETG oder Gleitlager-Filament; Schiene nicht schmieren, wenn PLA.",
        "montage": ["Einen Anschlagklotz erst nach dem Aufschieben des Schlittens einkleben, oder Schlitten vor dem Druck des Anschlags aufschieben.",
                    "Schlitten über den gesamten Hub schieben: kein Haken, kein Kippen."],
        "fremdteile": [],
        "fehlerbilder": ["Schlitten klemmt: Spiel zu klein oder Elefantenfuß an der Schiene.", "Schlitten kippt: Schlitten zu kurz im Verhältnis zur Breite.",
                         "Lippe bricht: Wandstärke zu klein oder Schlitten falsch ausgerichtet gedruckt."]
    },
    "faehigkeiten": [{"groesse": "Hub", "einheit": "mm", "min": 5, "max": 373, "text": "Hub aus Schienen- und Schlittenlänge"},
                     {"groesse": "Schienenlänge", "einheit": "mm", "eingabe": "laenge"}],
    "befehle": [
        {"op": "add_part", "part": {"id": "{p}schiene", "label": "Schiene", "features": [
            {"id": "platte", "op": "box", "size": ["=laenge", "=breite", "=dicke"], "at": ["=x", "=y - breite/2", "=z - dicke"]},
            {"id": "profil", "op": "add_extrude", "label": "T-Profil", "distance": "=laenge",
             "sketch": {"plane": {"base": "YZ", "offset": "=x"}, "entities": line_loop(T)}},
            {"id": "anschlag_a", "op": "add_box", "size": ["=anschlag", "=breite", "=zt"], "at": ["=x", "=y - breite/2", "=z"]},
            {"id": "anschlag_b", "op": "add_box", "size": ["=anschlag", "=breite", "=zt"], "at": ["=x + laenge - anschlag", "=y - breite/2", "=z"]}
        ]}},
        {"op": "add_part", "part": {"id": "{p}schlitten", "label": "Schlitten", "features": [
            {"id": "profil", "op": "extrude", "label": "C-Profil", "distance": "=schlitten",
             "sketch": {"plane": {"base": "YZ", "offset": "=x + anschlag + 0.5"}, "entities": line_loop(C)}}
        ]}},
        {"op": "set_assembly_item", "kind": "joint", "item": {"id": "{p}fahren", "label": "Schlitten fahren", "type": "prismatic",
                                                              "child": "{p}schlitten", "origin": ["=x", "=y", "=z"], "axis": "X", "min": 0, "max": "=hub"}},
        {"op": "set_assembly_item", "kind": "motion", "item": {"id": "{p}hin_her", "label": "Schlitten über den Hub", "joint": "{p}fahren",
                                                               "start": 0, "end": "=hub", "steps": 40}}
    ],
    "pruefungen": [
        {"id": "{p}weg", "label": "Schlitten fährt frei über den ganzen Hub", "type": "hub", "gelenk": "{p}fahren", "min": "=hub - 0.01"},
        {"id": "{p}spiel", "label": "Schlitten läuft mit Spiel auf der Schiene", "type": "abstand", "a": "{p}schlitten", "b": "{p}schiene",
         "bei": {"{p}fahren": "=hub/2"}, "min": "=spiel*0.9"},
        {"id": "{p}anschlag", "label": "Anschlag am Hubende", "type": "abstand", "a": "{p}schlitten", "b": "{p}schiene",
         "bei": {"{p}fahren": "=hub"}, "max": 0.6}
    ],
    "testfaelle": [
        {"name": "kurz und schmal", "eingaben": {"laenge": 40, "schlitten": 12, "kopf": 6, "steg": 3, "steg_h": 3, "kopf_h": 2, "wand": 1.6, "spiel": 0.15, "anschlag": 3}},
        {"name": "lang und breit", "eingaben": {"laenge": 300, "schlitten": 80, "kopf": 24, "steg": 12, "steg_h": 10, "kopf_h": 6, "wand": 4, "spiel": 0.5}},
        {"name": "Kopf so breit wie Steg", "eingaben": {"kopf": 8, "steg": 8}, "erwartet": "ungueltig", "meldung_enthaelt": "Schienenkopf"},
        {"name": "kein Hub", "eingaben": {"laenge": 40, "schlitten": 40}, "erwartet": "ungueltig", "meldung_enthaelt": "Hub"}
    ],
    "versuche": [
        {"name": "Leichtgängigkeit", "messgroesse": "Klemmstellen über den Hub", "einheit": "Anzahl", "ziel_max": 0,
         "methode": "Schlitten langsam über den ganzen Hub schieben."},
        {"name": "Kippspiel", "messgroesse": "Kippen des Schlittens an der Stirn", "einheit": "mm", "ziel_max": 0.5,
         "methode": "Schlitten an einem Ende hoch- und runterdrücken, Weg mit Messschieber an der Stirn messen."}
    ],
    "dauertest": {"groesse": "Doppelhübe", "ziel": 5000},
    "doku": "Schienenlänge, Schlittenlänge, Profilmaße, Spiel und Anschlag wählen. Die Schiene beginnt im Einsatzpunkt und läuft in +X; "
            "der Schlitten steht in Stellung 0 am ersten Anschlag. Prüfstand: Hub lückenlos, Spiel in der Mitte, Anschlag am Ende."
})

# ---------------------------------------------------------------- Lageraufnahme (Rillenkugellager, Nennmaße ISO 15)
save({
    "format": "komba-loesung", "id": "lageraufnahme", "version": 1, "name": "Lageraufnahme für Rillenkugellager", "kategorie": "halterung",
    "beschreibung": "Lagerbock mit Sitz für ein Rillenkugellager, Schulter als axialer Anschlag und zwei Schraubenlöchern im Fuß. "
                    "Das Lager ist als Bezugsteil (Zukauf) eingesetzt. Lagerachse ist Z.",
    "funktionen": ["Welle lagern", "Kugellager aufnehmen", "Drehende Welle halten", "Lager einpressen", "Lagerbock"],
    "stichworte": ["lager", "kugellager", "608", "625", "6000", "welle", "lagerbock", "lagersitz", "presssitz"],
    "eingaben": {
        "lager_d": {"label": "Lager Innendurchmesser d", "standard": 8, "min": 3, "max": 30, "hinweis": "Nennmaß nach ISO 15, z. B. 608: 8 mm"},
        "lager_da": {"label": "Lager Außendurchmesser D", "standard": 22, "min": 8, "max": 62, "hinweis": "Nennmaß nach ISO 15, z. B. 608: 22 mm"},
        "lager_b": {"label": "Lagerbreite B", "standard": 7, "min": 3, "max": 16, "hinweis": "Nennmaß nach ISO 15, z. B. 608: 7 mm"},
        "passung": {"label": "Aufmaß Lagersitz (Durchmesser)", "art": "clearance", "standard": 0.1, "min": 0, "max": 0.4,
                    "hinweis": "Gedruckte Bohrungen fallen meist kleiner aus: mit einer Presssitz-Reihe bestimmen"},
        "wand": {"label": "Wand um das Lager", "art": "wall", "standard": 4, "min": 2.4, "max": 12},
        "schulter": {"label": "Schulterbreite (radial)", "standard": 1.5, "min": 0.8, "max": 4},
        "boden": {"label": "Dicke der Schulter (axial)", "standard": 2, "min": 1.2, "max": 6},
        "schraube": {"label": "Schraubengröße M", "einheit": "Stück", "art": "count", "standard": 4, "min": 3, "max": 6, "hinweis": "Nenngröße als ganze Zahl: 3, 4, 5 oder 6"}
    },
    "berechnet": {
        "sitz": "lager_da + passung", "aussen": "lager_da + 2*wand", "hoehe": "lager_b + boden",
        "loch": "schraube + (0.4 if schraube <= 3 else (0.5 if schraube <= 5 else 0.6))",
        "fuss": "lager_da + 2*wand + 4*schraube + 6", "fuss_d": "max(4, schraube + 1)"
    },
    "bedingungen": [
        {"expr": "{p}lager_da - {p}lager_d", "min": 3, "meldung": "Außendurchmesser muss deutlich größer als der Innendurchmesser sein"},
        {"expr": "{p}lager_da - 2*{p}schulter - {p}lager_d", "min": 1, "meldung": "Schulter zu breit: sie würde den Innenring berühren"},
    ],
    "grenzen": {
        "masse": "Lager d 3–30, D 8–62, B 3–16 mm (Nennmaße nach ISO 15), Schrauben M3–M6.",
        "spiel": "Lagersitz D + Aufmaß 0–0,4 mm. Durchgangsbohrung nach ISO 273 mittel (M3 3,4 / M4 4,5 / M5 5,5 / M6 6,6).",
        "bewegungsraum": "Welle läuft durch die Schulterbohrung; der Innenring berührt den Bock nicht.",
        "druckrichtung": "Fuß auf dem Bett, Lagersitz oben offen: rund ohne Stützen, maßhaltig in XY.",
        "material": "PLA, PETG, ASA. Für warme Umgebung (Motor) PETG oder ASA.",
        "montage": ["Lager gerade aufsetzen und mit einer Schraubzwinge oder Mutter-Gewindestange bis zur Schulter einpressen.",
                    "Sitz zu lose: Lager mit einem Tropfen Fügeklebstoff sichern oder Aufmaß verkleinern.",
                    "Bock mit zwei Schrauben befestigen."],
        "fremdteile": [{"text": "Rillenkugellager (d × D × B nach Eingabe)", "anzahl": 1},
                       {"text": "Zylinderschraube M (Eingabe), Länge nach Bauteil", "anzahl": 2}],
        "fehlerbilder": ["Lager lässt sich nicht einpressen: Bohrung zu klein gedruckt, Aufmaß erhöhen.",
                         "Lager dreht im Sitz mit: Aufmaß verkleinern oder kleben.", "Bock reißt beim Einpressen: Wand zu dünn."]
    },
    "faehigkeiten": [{"groesse": "Wellendurchmesser", "einheit": "mm", "eingabe": "lager_d"},
                     {"groesse": "Lageraußendurchmesser", "einheit": "mm", "eingabe": "lager_da"}],
    "befehle": [
        {"op": "add_part", "part": {"id": "{p}bock", "label": "Lagerbock", "features": [
            {"id": "fuss", "op": "box", "size": ["=fuss", "=aussen", "=fuss_d"], "at": ["=x - fuss/2", "=y - aussen/2", "=z"]},
            {"id": "nabe", "op": "add_cylinder", "diameter": "=aussen", "height": "=hoehe", "at": ["=x", "=y", "=z"]},
            {"id": "sitz", "op": "cut_cylinder", "label": "Lagersitz", "diameter": "=sitz", "height": "=lager_b + 1",
             "at": ["=x", "=y", "=z + boden"]},
            {"id": "durchgang", "op": "hole", "diameter": "=lager_da - 2*schulter", "at": ["=x", "=y", "=z + hoehe"], "direction": "-Z", "through": True},
            {"id": "schraube_a", "op": "hole", "diameter": "=loch", "at": ["=x - aussen/2 - schraube - 1.5", "=y", "=z + fuss_d"], "direction": "-Z", "through": True},
            {"id": "schraube_b", "op": "hole", "diameter": "=loch", "at": ["=x + aussen/2 + schraube + 1.5", "=y", "=z + fuss_d"], "direction": "-Z", "through": True}
        ]}},
        {"op": "add_part", "part": {"id": "{p}lager", "label": "Kugellager (Zukauf)", "role": "reference", "color": "#9aa4b2", "features": [
            {"id": "ring", "op": "cylinder", "diameter": "=lager_da", "height": "=lager_b", "at": ["=x", "=y", "=z + boden"]},
            {"id": "bohrung", "op": "hole", "diameter": "=lager_d", "at": ["=x", "=y", "=z + boden + lager_b"], "direction": "-Z", "through": True}
        ]}}
    ],
    "pruefungen": [
        {"id": "{p}sitz", "label": "Lager sitzt ohne Durchdringung", "type": "kollisionsfrei", "a": "{p}lager", "b": "{p}bock"},
        {"id": "{p}wand", "label": "Sitzwand umschließt das Lager", "type": "punkt", "teil": "{p}bock",
         "punkt": ["=x + sitz/2 + 0.3", "=y", "=z + boden + lager_b/2"], "material": True},
        {"id": "{p}auflage", "label": "Lager liegt auf der Schulter (Material unter dem Außenring)", "type": "punkt", "teil": "{p}bock",
         "punkt": ["=x + lager_da/2 - schulter/2", "=y", "=z + boden - 0.3"], "material": True}
    ],
    "testfaelle": [
        {"name": "625 (5×16×5), M3", "eingaben": {"lager_d": 5, "lager_da": 16, "lager_b": 5, "schraube": 3, "wand": 3}},
        {"name": "6001 (12×28×8), M5", "eingaben": {"lager_d": 12, "lager_da": 28, "lager_b": 8, "schraube": 5, "passung": 0.2}},
        {"name": "Schulter berührt Innenring", "eingaben": {"lager_d": 8, "lager_da": 12, "schulter": 2}, "erwartet": "ungueltig", "meldung_enthaelt": "Schulter"},
        {"name": "Schraube M3,5", "eingaben": {"schraube": 3.5}, "erwartet": "ungueltig", "meldung_enthaelt": "ganzzahlig"}
    ],
    "versuche": [
        {"name": "Einpressen", "messgroesse": "Lager sitzt nach dem Einpressen fest (dreht nicht mit)", "einheit": "ja/nein",
         "methode": "Lager bis zur Schulter einpressen, Außenring von Hand zu drehen versuchen."},
        {"name": "Rundlauf", "messgroesse": "Taumeln der Welle am Wellenende", "einheit": "mm", "ziel_max": 0.3,
         "methode": "Welle einstecken, Ende mit Messuhr oder Messschieber über eine Umdrehung beobachten."}
    ],
    "dauertest": {"groesse": "Betriebsstunden", "ziel": 50},
    "doku": "Lagermaße (Nennmaße nach ISO 15) eintragen, Aufmaß des Sitzes aus einer eigenen Presssitz-Reihe übernehmen. "
            "Der Bock steht mit der Lagerachse im Einsatzpunkt auf der XY-Ebene."
})

# ---------------------------------------------------------------- Platinenhalter
save({
    "format": "komba-loesung", "id": "platinenhalter", "version": 1, "name": "Platinenhalter mit Abstandsbolzen", "kategorie": "halterung",
    "beschreibung": "Grundplatte mit vier Abstandsbolzen im Lochbild einer Platine. Die Bolzen haben ein Kernloch für selbstschneidende "
                    "Schrauben oder für Gewindeeinsätze. Die Platine ist als Bezugsteil eingesetzt.",
    "funktionen": ["Platine befestigen", "Leiterplatte auf Abstand halten", "Elektronik montieren", "Board halten"],
    "stichworte": ["platine", "leiterplatte", "pcb", "board", "abstandsbolzen", "distanz", "elektronik", "arduino", "raspberry"],
    "eingaben": {
        "loch_x": {"label": "Lochabstand X", "standard": 58, "min": 10, "max": 250, "hinweis": "Aus dem Datenblatt der Platine (z. B. Raspberry Pi 4: 58 × 49)"},
        "loch_y": {"label": "Lochabstand Y", "standard": 49, "min": 10, "max": 250},
        "rand": {"label": "Platinenrand um die Löcher", "standard": 3.5, "min": 2, "max": 15},
        "platine_d": {"label": "Platinendicke", "standard": 1.6, "min": 0.8, "max": 3, "hinweis": "Üblich 1,6 mm; nachmessen"},
        "hoehe": {"label": "Bolzenhöhe (Abstand)", "standard": 6, "min": 3, "max": 40},
        "bolzen_d": {"label": "Bolzendurchmesser", "standard": 6, "min": 4, "max": 12},
        "kernloch": {"label": "Kernloch", "standard": 2.4, "min": 1.5, "max": 5,
                     "hinweis": "Richtwert für M2,5 selbstschneidend; hängt von Schraube und Material ab: mit Versuch bestimmen"},
        "platte": {"label": "Dicke Grundplatte", "art": "wall", "standard": 3, "min": 2, "max": 8}
    },
    "berechnet": {"px": "loch_x + 2*rand", "py": "loch_y + 2*rand", "x0": "x - loch_x/2", "y0": "y - loch_y/2"},
    "bedingungen": [
        {"expr": "{p}bolzen_d - {p}kernloch", "min": 2.4, "meldung": "Bolzenwand zu dünn: Bolzen mindestens 2,4 mm dicker als das Kernloch"},
        {"expr": "2*{p}rand - {p}bolzen_d", "min": 0, "meldung": "Bolzen ragt über den Platinenrand: Rand vergrößern oder Bolzen dünner"}
    ],
    "grenzen": {
        "masse": "Lochbild 10–250 mm, Bolzenhöhe 3–40 mm, Bolzen Ø 4–12 mm.",
        "spiel": "Kernloch ist ein Richtwert: Schrauben greifen je nach Hersteller und Material verschieden. Versuch 'Halt' machen.",
        "bewegungsraum": "Unter der Platine bleibt der Bolzenabstand frei für Lötstellen (Höhe ≥ längster Pin + 1 mm).",
        "druckrichtung": "Grundplatte auf dem Bett, Bolzen stehen senkrecht: Löcher rund, keine Stützen.",
        "material": "PLA, PETG. Bei Wärme (Spannungsregler) PETG oder ASA.",
        "montage": ["Platine auflegen, Löcher ausrichten.", "Schrauben von Hand eindrehen, nicht überdrehen."],
        "fremdteile": [{"text": "Schraube M2,5 selbstschneidend oder M2,5 + Gewindeeinsatz", "anzahl": 4}],
        "fehlerbilder": ["Bolzen platzt beim Eindrehen: Kernloch zu klein oder Bolzen zu dünn.", "Schraube dreht durch: Kernloch zu groß.",
                         "Platine verspannt: Lochbild weicht vom Datenblatt ab, nachmessen."]
    },
    "faehigkeiten": [{"groesse": "Lochabstand", "einheit": "mm", "min": 10, "max": 250}, {"groesse": "Abstand unter der Platine", "einheit": "mm", "eingabe": "hoehe"}],
    "befehle": [
        {"op": "add_part", "part": {"id": "{p}halter", "label": "Platinenhalter", "features": [
            {"id": "platte", "op": "box", "size": ["=px", "=py", "=platte"], "at": ["=x - px/2", "=y - py/2", "=z"]},
            {"id": "bolzen", "op": "add_cylinder", "diameter": "=bolzen_d", "height": "=hoehe", "at": ["=x0", "=y0", "=z + platte"]},
            {"id": "kern", "op": "cut_cylinder", "diameter": "=kernloch", "height": "=hoehe + platte - 0.8", "at": ["=x0", "=y0", "=z + 0.8"]},
            {"id": "muster", "op": "pattern", "kind": "linear", "features": ["bolzen", "kern"], "count": 2, "direction": "+X", "spacing": "=loch_x",
             "direction2": "+Y", "count2": 2, "spacing2": "=loch_y"}
        ]}},
        {"op": "add_part", "part": {"id": "{p}platine", "label": "Platine (Bezug)", "role": "reference", "color": "#2f7d4f", "features": [
            {"id": "platte", "op": "box", "size": ["=px", "=py", "=platine_d"], "at": ["=x - px/2", "=y - py/2", "=z + platte + hoehe"]},
            {"id": "loch", "op": "cut_cylinder", "diameter": 2.7, "height": "=platine_d", "at": ["=x0", "=y0", "=z + platte + hoehe"]},
            {"id": "loecher", "op": "pattern", "kind": "linear", "features": ["loch"], "count": 2, "direction": "+X", "spacing": "=loch_x",
             "direction2": "+Y", "count2": 2, "spacing2": "=loch_y"}
        ]}}
    ],
    "pruefungen": [
        {"id": "{p}frei", "label": "Platine liegt auf, ohne Durchdringung", "type": "kollisionsfrei", "a": "{p}platine", "b": "{p}halter"},
        {"id": "{p}auflage", "label": "Bolzen tragen die Platine", "type": "abstand", "a": "{p}platine", "b": "{p}halter", "max": 0.01},
        {"id": "{p}boden", "label": "Unter der Platine frei (Kernloch nicht durch die Platte)", "type": "punkt", "teil": "{p}halter",
         "punkt": ["=x0", "=y0", "=z + 0.4"], "material": True}
    ],
    "testfaelle": [
        {"name": "Arduino-Uno-Ausschnitt 50,8 × 27,9", "eingaben": {"loch_x": 50.8, "loch_y": 27.9, "hoehe": 5}},
        {"name": "großes Board, hohe Bolzen", "eingaben": {"loch_x": 200, "loch_y": 120, "hoehe": 30, "bolzen_d": 8, "kernloch": 2.9, "rand": 5}},
        {"name": "Bolzen zu dünn", "eingaben": {"bolzen_d": 4, "kernloch": 2.5}, "erwartet": "ungueltig", "meldung_enthaelt": "Bolzenwand"},
        {"name": "Bolzen zu dick für den Rand", "eingaben": {"bolzen_d": 10, "rand": 3}, "erwartet": "ungueltig", "meldung_enthaelt": "Platinenrand"}
    ],
    "versuche": [
        {"name": "Halt", "messgroesse": "Schrauben ziehen fest, ohne durchzudrehen (von 4)", "einheit": "Anzahl", "ziel_min": 4,
         "methode": "Alle vier Schrauben von Hand anziehen."},
        {"name": "Lochbild", "messgroesse": "Platine passt ohne Spannung", "einheit": "ja/nein", "methode": "Platine auflegen, alle Löcher fluchten."}
    ],
    "doku": "Lochbild aus dem Datenblatt der Platine eintragen (Mitte des Lochbilds im Einsatzpunkt). Kernloch mit einem Probedruck "
            "für die eigenen Schrauben bestimmen."
})

# ---------------------------------------------------------------- Schnappverschluss (Deckel mit Schnapphaken, Wand mit Fenster)
save({
    "format": "komba-loesung", "id": "schnappverschluss", "version": 1, "name": "Schnappverschluss Deckel–Wand", "kategorie": "verschluss",
    "beschreibung": "Ein Schnapphaken am Deckel greift in ein Fenster der Gehäusewand. Der Haken ist ein Biegebalken mit Einführschräge; "
                    "die Randdehnung beim Fügen wird gegen den Materialrichtwert des Druckauftrags gerechnet. Lösbar durch Drücken auf die Nase.",
    "funktionen": ["Deckel ohne Schrauben verschließen", "Deckel einrasten", "Gehäuse zuschnappen", "Klappe verriegeln", "Rastverbindung"],
    "stichworte": ["schnapp", "schnapphaken", "rast", "clip", "verschluss", "deckel", "einrasten", "zuschnappen", "gehaeuse"],
    "eingaben": {
        "balken": {"label": "Balkenlänge", "standard": 12, "min": 8, "max": 30},
        "dicke": {"label": "Balkendicke", "art": "wall", "standard": 1.6, "min": 1.0, "max": 3},
        "breite": {"label": "Hakenbreite", "standard": 8, "min": 4, "max": 20},
        "nase": {"label": "Hinterschnitt (Nasenhöhe)", "standard": 1.0, "min": 0.5, "max": 2.5},
        "wand": {"label": "Wanddicke Gehäuse", "art": "wall", "standard": 2.4, "min": 1.6, "max": 5},
        "deckel": {"label": "Deckeldicke", "art": "wall", "standard": 2, "min": 1.2, "max": 5},
        "spiel": {"label": "Spiel Haken–Wand", "art": "clearance", "standard": 0.25, "min": 0.1, "max": 0.6}
    },
    "berechnet": {
        "land": "max(0.3, 0.25*nase)", "ln": "nase/tan(30) + max(0.3, 0.25*nase)", "zr": "z - (balken - ln)",
        "hw": "balken + 6", "lb": "breite + 16"
    },
    "bedingungen": [
        {"expr": "{p}nase - {p}spiel - {p}wand", "max": -0.4, "meldung": "Nase reicht durch die ganze Wand: Wand dicker oder Hinterschnitt kleiner"},
        {"expr": "{p}nase - 2*{p}spiel", "min": 0.3, "meldung": "Hinterschnitt zu klein gegenüber dem Spiel: der Haken hält nicht sicher"}
    ],
    "grenzen": {
        "masse": "Balken 8–30 mm, Dicke 1–3 mm, Hinterschnitt 0,5–2,5 mm. Randdehnung ≈ 1,5·h·t/L² muss unter dem Materialrichtwert bleiben.",
        "spiel": "Haken läuft mit Spiel an der Wandinnenseite; Fenster mit Spiel um die Nase.",
        "bewegungsraum": "Beim Schließen biegt der Balken um den Hinterschnitt nach innen: innen hinter dem Haken frei halten.",
        "druckrichtung": "Deckel mit der Außenseite auf dem Bett, Haken steht senkrecht: Biegung quer zu den Schichten ist schwach, "
                         "für viele Zyklen den Deckel so legen, dass der Balken in der Ebene gedruckt wird.",
        "material": "PETG oder PA für viele Zyklen. PLA ist spröde: nur für wenige Öffnungen.",
        "montage": ["Deckel ansetzen, Haken über die Einführschräge in das Fenster drücken, bis er hörbar einrastet.",
                    "Lösen: Nase durch das Fenster nach innen drücken und Deckel abheben."],
        "fremdteile": [],
        "fehlerbilder": ["Balken bricht am Fuß: Dehnung zu groß (Balken länger, dünner, Hinterschnitt kleiner, Material zäher).",
                         "Haken rastet nicht: Spiel zu groß oder Fenster zu tief.", "Deckel wackelt: Fenster zu groß, Spiel kleiner wählen."]
    },
    "faehigkeiten": [{"groesse": "Hinterschnitt", "einheit": "mm", "eingabe": "nase"}],
    "befehle": [
        {"op": "add_part", "part": {"id": "{p}gehaeuse", "label": "Gehäusewand", "features": [
            {"id": "wand", "op": "box", "size": ["=wand", "=lb", "=hw"], "at": ["=x", "=y - lb/2", "=z - hw"]},
            {"id": "fuss", "op": "add_box", "size": ["=wand + 8", "=lb", "=wand"], "at": ["=x - 8", "=y - lb/2", "=z - hw"]},
            {"id": "fenster", "op": "cut_box", "label": "Rastfenster", "size": ["=wand + 2", "=breite + 2*spiel", "=ln + spiel + 0.8"],
             "at": ["=x - 1", "=y - breite/2 - spiel", "=z - balken - 0.8"]}
        ]}},
        {"op": "add_part", "part": {"id": "{p}deckel", "label": "Deckel", "features": [
            {"id": "platte", "op": "box", "size": ["=wand + 14", "=lb", "=deckel"], "at": ["=x - 14", "=y - lb/2", "=z"]}
        ]}},
        {"op": "baustein", "typ": "schnapphaken", "part": "{p}deckel", "id": "haken", "at": ["=x - spiel", "=y", "=z"],
         "richtung": "-Z", "nase": "+X", "laenge": "=balken", "dicke": "=dicke", "breite": "=breite", "hinterschnitt": "=nase"},
    ],
    "pruefungen": [
        {"id": "{p}geschlossen", "label": "Geschlossen ohne Durchdringung", "type": "kollisionsfrei", "a": "{p}deckel", "b": "{p}gehaeuse"},
        {"id": "{p}haelt", "label": "Nase greift unter die Fensterkante", "type": "punkt", "teil": "{p}deckel",
         "punkt": ["=x + nase - spiel - 0.15", "=y", "=zr - 0.3"], "material": True},
        {"id": "{p}kante", "label": "Wand über dem Fenster hält die Nase", "type": "punkt", "teil": "{p}gehaeuse",
         "punkt": ["=x + 0.1", "=y", "=zr + spiel + 0.3"], "material": True},
        {"id": "{p}fenster_frei", "label": "Fenster lässt die Nase durch (Spiel)", "type": "abstand", "a": "{p}deckel", "b": "{p}gehaeuse",
         "min": 0}
    ],
    "testfaelle": [
        {"name": "kurzer steifer Haken", "eingaben": {"balken": 8, "dicke": 1.2, "breite": 5, "nase": 0.6, "wand": 2, "spiel": 0.15}},
        {"name": "langer Haken, dicke Wand", "eingaben": {"balken": 25, "dicke": 2.4, "breite": 14, "nase": 2, "wand": 4, "spiel": 0.4}},
        {"name": "Nase zu hoch für die Wand", "eingaben": {"nase": 2.5, "wand": 1.6}, "erwartet": "ungueltig", "meldung_enthaelt": "Nase reicht"},
        {"name": "zu wenig Hinterschnitt", "eingaben": {"nase": 0.5, "spiel": 0.3}, "erwartet": "ungueltig", "meldung_enthaelt": "Hinterschnitt"}
    ],
    "versuche": [
        {"name": "Einrasten", "messgroesse": "Haken rastet hörbar ein (von 10)", "einheit": "Anzahl", "ziel_min": 10,
         "methode": "Deckel zehnmal schließen und öffnen."},
        {"name": "Haltekraft", "messgroesse": "Kraft zum Abziehen ohne Lösen der Nase", "einheit": "N",
         "methode": "Deckel mit Federwaage senkrecht abziehen, Wert beim Ausrasten ablesen."}
    ],
    "dauertest": {"groesse": "Öffnungszyklen", "ziel": 200},
    "doku": "Die Wandinnenseite liegt im Einsatzpunkt bei x, die Deckelunterseite bei z. Der Haken hängt innen an der Wand und greift "
            "nach außen in das Fenster. Die Dehnungsrechnung braucht einen Druckauftrag mit Material; ohne ihn steht ein Hinweis in den Notizen."
})
