"""Erzeugt cadwb/library/start.json: vorhandene Einträge bleiben unverändert, neue Normteile werden ergänzt.

Regel wie im Katalog: nur Werte aus Normen, Nennmaßen (Bestellbezeichnung) oder Rechnung sind „bestätigt“.
Herstellerabhängiges bleibt „unbekannt“ und wird vor dem Einfügen gemessen. Aufruf:  python tools/gen_bibliothek.py
"""
from __future__ import annotations

import json
import math
from pathlib import Path

OUT = Path(__file__).resolve().parents[1] / "cadwb" / "library" / "start.json"
NORM_LIC = "Maße aus Norm übernommen (Zahlenwerte, kein Normtext)"
items: list[dict] = []


def v(value, source, status="bestätigt"):
    return {"value": value, "status": status, "source": source}


def u(source):
    return {"value": None, "status": "unbekannt", "source": source}


def ident(s: str) -> str:
    return s.lower().replace(".", "_").replace(",", "_").replace(" ", "_").replace("-", "_")


def add(**kw):
    kw.setdefault("version", "1")
    kw.setdefault("interfaces", [])
    items.append(kw)


def lengths(ls, key="l"):
    return {f"l{ident(str(x))}": {"label": f"Länge {str(x).replace('.', ',')} mm", "values": {key: x}} for x in ls}


# ------------------------------------------------------------------ Schrauben
LOCH = {"M2": 2.4, "M2.5": 2.9, "M3": 3.4, "M4": 4.5, "M5": 5.5, "M6": 6.6, "M8": 9.0, "M10": 11.0, "M12": 13.5, "M16": 17.5}
D = {"M2": 2, "M2.5": 2.5, "M3": 3, "M4": 4, "M5": 5, "M6": 6, "M8": 8, "M10": 10, "M12": 12, "M16": 16}
LEN = {"M2": [4, 5, 6, 8, 10, 12, 16], "M2.5": [4, 5, 6, 8, 10, 12, 16, 20], "M3": [4, 5, 6, 8, 10, 12, 16, 20, 25, 30, 35, 40],
       "M4": [6, 8, 10, 12, 16, 20, 25, 30, 35, 40, 50], "M5": [8, 10, 12, 16, 20, 25, 30, 35, 40, 50],
       "M6": [10, 12, 16, 20, 25, 30, 35, 40, 50, 60], "M8": [12, 16, 20, 25, 30, 35, 40, 50, 60, 80],
       "M10": [16, 20, 25, 30, 40, 50, 60, 80, 100], "M12": [20, 25, 30, 40, 50, 60, 80, 100], "M16": [30, 40, 50, 60, 80, 100]}


def screw(norm, nid, size, name, tags, dk, k, s, note, dk_src, k_src, ls=None):
    add(id=f"{nid}_{ident(size)}", category="normteil", name=f"{name} {norm} {size}", tags=[*tags, size.lower()],
        source=f"{norm}; Durchgangsloch ISO 273 mittel", license=NORM_LIC, template="screw",
        values={"d": v(D[size], norm), "dk": v(dk, f"{norm} ({dk_src})"), "k": v(k, f"{norm} ({k_src})"),
                **({"s": v(s, f"{norm} (Schlüsselweite)")} if s else {}), "loch": v(LOCH[size], "ISO 273 mittel")},
        variants=lengths(ls or LEN[size]),
        interfaces=[{"name": "durchgangsloch", "kind": "lochbild", "params": ["loch"], "description": "Durchgangsbohrung für das Gegenstück"}],
        clearances={"kopf_freiraum_d": round(dk + 1.0, 2)}, notes=note)


for size, dk, k, s in (("M10", 16, 10, 8), ("M12", 18, 12, 10), ("M16", 24, 16, 14)):
    screw("ISO 4762", "iso4762", size, "Zylinderschraube", ["schraube", "innensechskant", "din 912"], dk, k, s,
          "Vereinfachte Geometrie: ohne Innensechskant und Gewinde.", "dk max", "k max")
for size, dk, k, s in (("M3", 5.7, 1.65, 2), ("M4", 7.6, 2.2, 2.5), ("M5", 9.5, 2.75, 3), ("M6", 10.5, 3.3, 4),
                       ("M8", 14, 4.4, 5), ("M10", 17.5, 5.5, 6), ("M12", 21, 6.6, 8)):
    screw("ISO 7380-1", "iso7380", size, "Linsenkopfschraube", ["schraube", "linsenkopf", "flachkopf", "innensechskant"], dk, k, s,
          "Vereinfachte Geometrie: Linsenkopf als Hüllzylinder (dk × k), ohne Innensechskant und Gewinde.", "dk max", "k max",
          [x for x in LEN[size] if x <= 50])
for size, dk, k, s in (("M3", 6.72, 1.86, 2), ("M4", 8.96, 2.48, 2.5), ("M5", 11.2, 3.1, 3), ("M6", 13.44, 3.72, 4),
                       ("M8", 17.92, 4.96, 5), ("M10", 22.4, 6.2, 6), ("M12", 26.88, 7.44, 8)):
    screw("ISO 10642", "iso10642", size, "Senkschraube", ["schraube", "senkkopf", "din 7991", "innensechskant"], dk, k, s,
          "Vereinfachte Geometrie: Senkkopf (90°) als Hüllzylinder dk × k. Für die Senkung im Druckteil 90°-Fase mit "
          "Durchmesser dk vorsehen.", "dk theoretisch max", "k max")
for size, s, k in (("M3", 5.5, 2), ("M4", 7, 2.8), ("M5", 8, 3.5), ("M6", 10, 4), ("M8", 13, 5.3), ("M10", 16, 6.4),
                   ("M12", 18, 7.5), ("M16", 24, 10)):
    screw("ISO 4017", "iso4017", size, "Sechskantschraube", ["schraube", "sechskant", "din 933"], round(s / math.cos(math.radians(30)), 2),
          k, s, "Vereinfachte Geometrie: Sechskantkopf als Hüllzylinder über die Ecken (konservativ für Kollision).",
          "e aus s berechnet", "k nenn")
for size in ("M3", "M4", "M5", "M6", "M8"):
    add(id=f"iso4026_{ident(size)}", category="normteil", name=f"Gewindestift ISO 4026 {size}",
        tags=["gewindestift", "madenschraube", "din 913", size.lower()], source="ISO 4026", license=NORM_LIC, template="rod",
        values={"d": v(D[size], "ISO 4026 (Nenndurchmesser)")}, variants=lengths([x for x in (3, 4, 5, 6, 8, 10, 12, 16, 20) if x >= D[size]]),
        notes="Vereinfacht als Vollzylinder mit Nenndurchmesser.")

# ------------------------------------------------------------------ Muttern und Scheiben
NUT_TAG = {"tags": ["mutter"]}
for size, s, m in (("M10", 16, 8.4), ("M12", 18, 10.8), ("M16", 24, 14.8)):
    add(id=f"iso4032_{ident(size)}", category="normteil", name=f"Sechskantmutter ISO 4032 {size}", tags=["mutter", "din 934", size.lower()],
        source="ISO 4032", license=NORM_LIC, template="nut",
        values={"d": v(D[size], "ISO 4032"), "s": v(s, "ISO 4032 (Schlüsselweite)"), "m": v(m, "ISO 4032 (m max)")},
        interfaces=[{"name": "sechskant", "kind": "aufnahme", "params": ["s", "m"], "description": "Sechskanttasche: Schlüsselweite und Höhe"}],
        notes="Vereinfachte Geometrie: Umkreiszylinder statt Sechskant (konservativ für Kollision).")
for size, s, m in (("M3", 5.5, 1.8), ("M4", 7, 2.2), ("M5", 8, 2.7), ("M6", 10, 3.2), ("M8", 13, 4), ("M10", 16, 5), ("M12", 18, 6)):
    add(id=f"iso4035_{ident(size)}", category="normteil", name=f"Flache Sechskantmutter ISO 4035 {size}",
        tags=["mutter", "flach", "kontermutter", "din 439", size.lower()], source="ISO 4035", license=NORM_LIC, template="nut",
        values={"d": v(D[size], "ISO 4035"), "s": v(s, "ISO 4035 (Schlüsselweite)"), "m": v(m, "ISO 4035 (m max)")},
        interfaces=[{"name": "sechskant", "kind": "aufnahme", "params": ["s", "m"], "description": "Sechskanttasche"}],
        notes="Vereinfachte Geometrie: Umkreiszylinder statt Sechskant.")
for size, s, h in (("M3", 5.5, 4), ("M4", 7, 5), ("M5", 8, 5), ("M6", 10, 6), ("M8", 13, 8)):
    add(id=f"din985_{ident(size)}", category="normteil", name=f"Sicherungsmutter DIN 985 {size}",
        tags=["mutter", "stoppmutter", "nylon", "selbstsichernd", size.lower()], source="DIN 985", license=NORM_LIC, template="nut",
        values={"d": v(D[size], "DIN 985"), "s": v(s, "DIN 985 (Schlüsselweite)"), "m": v(h, "DIN 985 (h max, mit Klemmteil)")},
        interfaces=[{"name": "sechskant", "kind": "aufnahme", "params": ["s", "m"], "description": "Sechskanttasche"}],
        notes="Vereinfachte Geometrie: Umkreiszylinder über die ganze Höhe mit Klemmteil.")
for size, s, m in (("M3", 5.5, 1.8), ("M4", 7, 2.2), ("M5", 8, 2.7), ("M6", 10, 3.2), ("M8", 13, 4)):
    add(id=f"din562_{ident(size)}", category="normteil", name=f"Vierkantmutter DIN 562 {size}",
        tags=["mutter", "vierkant", "einlegemutter", size.lower()], source="DIN 562", license=NORM_LIC, template="box",
        values={"x": v(s, "DIN 562 (Schlüsselweite)"), "y": v(s, "DIN 562 (Schlüsselweite)"), "z": v(m, "DIN 562 (m max)"),
                "d": v(D[size], "DIN 562")},
        interfaces=[{"name": "tasche", "kind": "aufnahme", "params": ["x", "z"], "description": "Einlegetasche: Schlüsselweite und Höhe"}],
        notes="Ohne Gewindebohrung; Tasche im Druckteil mit Spiel aus den Konstruktionsregeln.")
for size, d1, d2, h in (("M10", 10.5, 20, 2), ("M12", 13, 24, 2.5), ("M16", 17, 30, 3)):
    add(id=f"iso7089_{ident(size)}", category="normteil", name=f"Scheibe ISO 7089 {size}", tags=["scheibe", "unterlegscheibe", "din 125", size.lower()],
        source="ISO 7089", license=NORM_LIC, template="washer",
        values={"d1": v(d1, "ISO 7089"), "d2": v(d2, "ISO 7089"), "h": v(h, "ISO 7089")})
for size, d1, d2, h in (("M3", 3.2, 9, 0.8), ("M4", 4.3, 12, 1), ("M5", 5.3, 15, 1.2), ("M6", 6.4, 18, 1.6), ("M8", 8.4, 24, 2), ("M10", 10.5, 30, 2.5)):
    add(id=f"iso7093_{ident(size)}", category="normteil", name=f"Große Scheibe ISO 7093 {size}",
        tags=["scheibe", "kotflügelscheibe", "din 9021", size.lower()], source="ISO 7093-1", license=NORM_LIC, template="washer",
        values={"d1": v(d1, "ISO 7093-1"), "d2": v(d2, "ISO 7093-1"), "h": v(h, "ISO 7093-1")})
for d, ls in ((2, [6, 8, 10, 12, 16]), (3, [8, 10, 12, 16, 20, 24]), (4, [10, 12, 16, 20, 24, 30]), (5, [12, 16, 20, 24, 30]),
              (6, [16, 20, 24, 30, 40]), (8, [20, 24, 30, 40, 50]), (10, [24, 30, 40, 50, 60])):
    add(id=f"iso8734_d{d}", category="normteil", name=f"Zylinderstift ISO 8734 Ø{d}", tags=["zylinderstift", "passstift", "din 6325", "stift"],
        source="ISO 8734 (Nenndurchmesser, Toleranz m6)", license=NORM_LIC, template="rod",
        values={"d": v(d, "ISO 8734 (Nenndurchmesser)")}, variants=lengths(ls),
        interfaces=[{"name": "stift", "kind": "welle", "params": ["d"], "description": "Stiftdurchmesser"}],
        notes="Toleranz m6: im Druckteil Pressbohrung über den Passungstest bestimmen.")
for size in ("M3", "M4", "M5", "M6", "M8", "M10", "M12"):
    add(id=f"din976_{ident(size)}", category="normteil", name=f"Gewindestange DIN 976 {size}", tags=["gewindestange", "gewinde", size.lower()],
        source="DIN 976-1", license=NORM_LIC, template="rod", values={"d": v(D[size], "DIN 976 (Nenndurchmesser)")},
        variants=lengths([100, 200, 300, 500, 1000]), notes="Vereinfacht als Vollzylinder mit Nenndurchmesser.")

# ------------------------------------------------------------------ Lager
BEAR = {
    "Rillenkugellager": [("681", 1, 3, 1), ("682", 2, 5, 1.5), ("683", 3, 7, 2), ("684", 4, 9, 2.5), ("685", 5, 11, 3), ("686", 6, 13, 3.5),
                         ("687", 7, 14, 3.5), ("689", 9, 17, 4),
                         ("693", 3, 8, 3), ("694", 4, 11, 4), ("695", 5, 13, 4), ("696", 6, 15, 5), ("697", 7, 17, 5), ("698", 8, 19, 6), ("699", 9, 20, 6),
                         ("624", 4, 13, 5), ("626", 6, 19, 6), ("627", 7, 22, 7), ("628", 8, 24, 8), ("629", 9, 26, 8),
                         ("6002", 15, 32, 9), ("6003", 17, 35, 10), ("6004", 20, 42, 12), ("6005", 25, 47, 12), ("6006", 30, 55, 13),
                         ("6201", 12, 32, 10), ("6202", 15, 35, 11), ("6203", 17, 40, 12), ("6204", 20, 47, 14), ("6205", 25, 52, 15),
                         ("6800", 10, 19, 5), ("6801", 12, 21, 5), ("6802", 15, 24, 5), ("6803", 17, 26, 5), ("6804", 20, 32, 7), ("6805", 25, 37, 7),
                         ("6900", 10, 22, 6), ("6901", 12, 24, 6), ("6902", 15, 28, 7), ("6903", 17, 30, 7), ("6904", 20, 37, 9), ("6905", 25, 42, 9),
                         ("MR52", 2, 5, 2), ("MR63", 3, 6, 2), ("MR74", 4, 7, 2), ("MR85", 5, 8, 2), ("MR105", 5, 10, 4), ("MR106", 6, 10, 3),
                         ("MR115", 5, 11, 4), ("MR126", 6, 12, 4), ("MR128", 8, 12, 3.5), ("MR148", 8, 14, 4)],
}
for name, d, da, b in BEAR["Rillenkugellager"]:
    mr = name.startswith("MR")
    add(id=f"lager_{name.lower()}", category="lager", name=f"Rillenkugellager {name}", tags=["kugellager", "lager", name.lower(), *(["miniaturlager"] if mr or len(name) == 3 else [])],
        source="Hauptabmessungen der Maßreihe (ISO 15 bzw. Miniaturreihe MR)", license=NORM_LIC, template="bearing",
        values={"d": v(d, "Bohrung"), "da": v(da, "Außendurchmesser"), "b": v(b, "Breite")},
        interfaces=[{"name": "lagersitz", "kind": "welle", "params": ["da", "b"], "description": "Bohrung für den Außenring"},
                    {"name": "welle", "kind": "welle", "params": ["d"], "description": "Wellendurchmesser"}],
        notes="Passungen (Toleranzen) nicht enthalten; im Spieltest ermitteln. Abgedichtete Ausführungen (ZZ, 2RS) haben dieselben Hauptmaße.")
for name, d, da, b in (("51100", 10, 24, 9), ("51101", 12, 26, 9), ("51102", 15, 28, 9), ("51103", 17, 30, 9), ("51104", 20, 35, 10)):
    add(id=f"lager_{name}", category="lager", name=f"Axial-Rillenkugellager {name}", tags=["axiallager", "drucklager", "lager", name],
        source="ISO 104 (Hauptabmessungen)", license=NORM_LIC, template="bearing",
        values={"d": v(d, "ISO 104 (Wellenscheibe Bohrung)"), "da": v(da, "ISO 104 (Außendurchmesser)"), "b": v(b, "ISO 104 (Bauhöhe)")},
        interfaces=[{"name": "lagersitz", "kind": "welle", "params": ["da", "b"], "description": "Aufnahme"}],
        notes="Gehäusescheibe hat eine größere Bohrung als die Wellenscheibe; vereinfacht als ein Ring.")
for n, d, da, b in (("LM3UU", 3, 7, 10), ("LM4UU", 4, 8, 12), ("LM5UU", 5, 10, 15), ("LM6UU", 6, 12, 19), ("LM10UU", 10, 19, 29),
                    ("LM12UU", 12, 21, 30), ("LM16UU", 16, 28, 37), ("LM20UU", 20, 32, 42)):
    add(id=n.lower(), category="lager", name=f"Linearkugellager {n}", tags=["linearlager", n.lower(), "führung"],
        source="Reihe LM (Abmessungen dr × D × L, herstellerübergreifend gleich)", license="Zahlenwerte", template="bearing",
        values={"d": v(d, "Reihe LM"), "da": v(da, "Reihe LM"), "b": v(b, "Reihe LM")},
        interfaces=[{"name": "lagersitz", "kind": "welle", "params": ["da", "b"], "description": "Aufnahme"}],
        notes="Nutmaße für Sicherungsringe sind herstellerabhängig und nicht enthalten.")

# ------------------------------------------------------------------ Wellen, Gewindespindeln, Riemen, Führungen
for d in (3, 4, 5, 6, 10, 12, 16, 20):
    add(id=f"welle_{d}", category="mechanismus", name=f"Präzisionswelle Ø{d}", tags=["welle", "linearwelle", "führung"],
        source="Durchmesser nach Bestellbezeichnung", license="Zahlenwerte", template="rod", values={"d": v(float(d), "Nenndurchmesser")},
        variants=lengths([100, 150, 200, 300, 400, 500]),
        interfaces=[{"name": "welle", "kind": "welle", "params": ["d"], "description": "Wellendurchmesser"}], notes="Toleranz (z. B. h6) nicht enthalten.")
for n, d, p, lead in (("Tr8x8", 8, 2, 8), ("Tr8x2", 8, 2, 2), ("Tr10x2", 10, 2, 2), ("Tr12x3", 12, 3, 3)):
    add(id=f"spindel_{ident(n)}", category="antrieb", name=f"Trapezgewindespindel {n.replace('x', '×')}", tags=["spindel", "trapezgewinde", "leadscrew", "t8" if d == 8 else "tr"],
        source="Bezeichnung Tr d×Steigung (DIN 103)", license="Zahlenwerte", template="rod",
        values={"d": v(float(d), "Nenndurchmesser"), "steigung": v(float(lead), "Steigung je Umdrehung"), "teilung": v(float(p), "Teilung")},
        variants=lengths([100, 200, 300, 400, 500]),
        interfaces=[{"name": "welle", "kind": "welle", "params": ["d"], "description": "Außendurchmesser"}],
        notes="Vereinfacht als Vollzylinder. Mehrgängig, wenn Steigung > Teilung." if lead > p else "Vereinfacht als Vollzylinder.")
for z in (16, 36, 40, 60):
    add(id=f"gt2_{z}z", category="mechanismus", name=f"Zahnriemenrad GT2 {z} Zähne", tags=["riemenrad", "gt2", "pulley", "zahnriemen"],
        source="Teilung 2 mm; Wirkdurchmesser = Zähne × Teilung / π", license="Zahlenwerte", template="pulley",
        values={"teilung": v(2.0, "GT2"), "zaehne": v(z, "Bestellbezeichnung"), "wirk_d": v(round(z * 2 / math.pi, 3), f"berechnet {z}·2/π"),
                "bohrung": u("Bohrung herstellerabhängig (5 oder 8 mm): messen"), "breite": u("Gesamtbreite herstellerabhängig: messen"),
                "bund_d": u("Bunddurchmesser herstellerabhängig: messen")},
        interfaces=[{"name": "welle", "kind": "welle", "params": ["bohrung"], "description": "Bohrung"}],
        notes="Nur Teilung und Wirkdurchmesser sind eindeutig; Rest messen.")
for n, w, h, p, loch in (("MGN7", 7, 4.8, 15, 2.4), ("MGN9", 9, 6.5, 20, 3.5), ("MGN12", 12, 8, 25, 3.5), ("MGN15", 15, 10, 40, 3.5)):
    add(id=f"schiene_{n.lower()}", category="mechanismus", name=f"Profilschiene {n}", tags=["linearschiene", "führung", n.lower(), "rail"],
        source="Baureihe MGN (Schienenbreite, -höhe, Lochteilung)", license="Zahlenwerte", template="box",
        values={"y": v(float(w), "Schienenbreite"), "z": v(h, "Schienenhöhe"), "teilung": v(float(p), "Lochteilung"),
                "loch": v(loch, "Durchgangsloch")}, variants={f"l{x}": {"label": f"Länge {x} mm", "values": {"x": x}} for x in (100, 150, 200, 250, 300, 350, 400, 500)},
        interfaces=[{"name": "lochbild", "kind": "lochbild", "params": ["teilung", "loch"], "description": "Befestigung in Reihe"}],
        notes="Vereinfacht als Quader; Wagen (Block) nicht enthalten, Maße je Bauform (C/H) unterschiedlich.")
for n, x, y in (("2040", 20, 40), ("3030", 30, 30), ("3060", 30, 60), ("4040", 40, 40)):
    add(id=f"profil_{n}", category="mechanismus", name=f"Aluminiumprofil {x}×{y}", tags=["profil", "nutprofil", n, "alu"],
        source="Außenmaß nach Bestellbezeichnung", license="Zahlenwerte", template="box",
        values={"x": v(float(x), "Bestellbezeichnung"), "y": v(float(y), "Bestellbezeichnung"), "nut": u("Nutbreite je nach System: messen")},
        variants={f"l{z}": {"label": f"Länge {z} mm", "values": {"z": z}} for z in (100, 200, 300, 500, 1000)},
        notes="Vereinfacht als Vollquader ohne Nuten (konservativ für Kollision).")

# ------------------------------------------------------------------ Antriebe
for n, f, a, loch, bd, bh, wd in (("8", 20.3, 16.0, 2.0, 15.0, 1.5, 4.0), ("11", 28.2, 23.0, 2.5, 22.0, 2.0, 5.0), ("14", 35.2, 26.0, 3.0, 22.0, 2.0, 5.0)):
    add(id=f"nema{n}", category="antrieb", name=f"Schrittmotor NEMA {n}", tags=["schrittmotor", "stepper", f"nema {n}", "motor"],
        source="NEMA ICS 16 (Flansch, Lochbild, Zentrierbund, Welle)", license="Zahlenwerte", template="nema",
        values={"flansch": v(f, "NEMA ICS 16"), "lochabstand": v(a, "NEMA ICS 16"), "loch": v(loch, f"M{loch:g} nach NEMA ICS 16"),
                "bund_d": v(bd, "NEMA ICS 16"), "bund_h": v(bh, "NEMA ICS 16"), "welle_d": v(wd, "NEMA ICS 16"),
                "laenge": u("Herstellerabhängig: Körperlänge selbst messen"), "welle_l": u("Herstellerabhängig: Wellenlänge selbst messen")},
        interfaces=[{"name": "flansch", "kind": "lochbild", "params": ["lochabstand", "loch", "bund_d"], "description": "4 Löcher im Quadrat, Zentrierbund"},
                    {"name": "welle", "kind": "welle", "params": ["welle_d"], "description": "Abtriebswelle"}],
        notes="Länge und Wellenlänge sind nicht genormt und müssen gemessen werden.")
for n, label in (("sg90", "Mikroservo SG90"), ("mg90s", "Mikroservo MG90S"), ("mg996r", "Servo MG996R")):
    add(id=f"servo_{n}", category="antrieb", name=label, tags=["servo", "modellbau", n], source="Handelsbezeichnung", license="Zahlenwerte",
        template="box", values={"x": u("Gehäuselänge messen (herstellerabhängig)"), "y": u("Gehäusebreite messen"), "z": u("Gehäusehöhe ohne Abtrieb messen")},
        notes="Maße weichen zwischen Herstellern ab: vor dem Einfügen am eigenen Servo messen.")
add(id="kupplung_5_8", category="antrieb", name="Wellenkupplung 5 auf 8 mm", tags=["kupplung", "coupler", "spindel"], source="Bestellbezeichnung (Bohrungen)",
    license="Zahlenwerte", template="rod", values={"d": u("Außendurchmesser messen (typisch 19–20 mm)"), "l": u("Länge messen (typisch 25 mm)"),
                                                   "bohrung_a": v(5.0, "Bestellbezeichnung"), "bohrung_b": v(8.0, "Bestellbezeichnung")},
    notes="Nur die Bohrungen sind eindeutig.")

# ------------------------------------------------------------------ Elektronik
for nid, name, w, t, loch, lx, ly, src in (
        ("rpi_5", "Raspberry Pi 5", 85.0, 56.0, 2.7, 58.0, 49.0, "Raspberry Pi 5, mechanische Zeichnung"),
        ("rpi_3b_plus", "Raspberry Pi 3 Modell B+", 85.0, 56.0, 2.7, 58.0, 49.0, "Raspberry Pi 3 Model B+, mechanische Zeichnung"),
        ("rpi_zero_2w", "Raspberry Pi Zero 2 W", 65.0, 30.0, 2.75, 58.0, 23.0, "Raspberry Pi Zero 2 W, mechanische Zeichnung")):
    add(id=nid, category="elektronik", name=name, tags=["einplatinencomputer", "raspberry pi", "platine"], source=src,
        license="Zahlenwerte aus öffentlicher Zeichnung", template="board",
        values={"breite": v(w, "Zeichnung"), "tiefe": v(t, "Zeichnung"), "loch": v(loch, "Zeichnung (M2.5)"), "loch_x": v(lx, "Zeichnung"),
                "loch_y": v(ly, "Zeichnung"), "dicke": u("Platinendicke messen"), "hoehe_bauteile": u("Höhe der Anschlüsse messen")},
        interfaces=[{"name": "befestigung", "kind": "lochbild", "params": ["loch_x", "loch_y", "loch"], "description": "4 Löcher M2.5"}],
        notes="Lochbild hier mittig vereinfacht; in der Zeichnung liegt es je nach Modell versetzt – vor Verwendung prüfen.",
        warnings=["Lochbild vereinfacht mittig angeordnet"])
for nid, name, x, y in (("arduino_uno", "Arduino Uno R3", 68.6, 53.4), ("arduino_nano", "Arduino Nano", 45.0, 18.0), ("arduino_mega", "Arduino Mega 2560", 101.6, 53.3)):
    add(id=nid, category="elektronik", name=name, tags=["arduino", "mikrocontroller", "platine"], source="Arduino, Platinenumriss",
        license="Zahlenwerte", template="box", values={"x": v(x, "Platinenumriss"), "y": v(y, "Platinenumriss"), "z": u("Höhe mit Bauteilen messen")},
        notes="Nur der Umriss; Lochbild ist nicht rechteckig und nicht abgebildet.")
for size, a in ((25, 20.0), (30, 24.0), (40, 32.0), (50, 40.0), (60, 50.0), (80, 71.5), (92, 82.5), (120, 105.0), (140, 124.5)):
    add(id=f"luefter_{size}", category="elektronik", name=f"Lüfter {size} mm", tags=["lüfter", "fan", "kühlung", f"{size}mm"],
        source="Baugröße und Lochabstand (herstellerübergreifend)", license="Zahlenwerte", template="board",
        values={"breite": v(float(size), "Baugröße"), "tiefe": v(float(size), "Baugröße"), "loch_x": v(a, "Lochabstand"), "loch_y": v(a, "Lochabstand"),
                "loch": u("Lochdurchmesser je nach Lüfter (Schraube oder Gewindeformer): messen")},
        variants={f"t{t}": {"label": f"Dicke {t} mm", "values": {"dicke": t}} for t in ((7, 10, 15, 20) if size <= 60 else (15, 20, 25, 38) if size == 120 else (15, 25))},
        interfaces=[{"name": "befestigung", "kind": "lochbild", "params": ["loch_x", "loch_y", "loch"], "description": "4 Löcher im Quadrat"}],
        notes="Vereinfacht als Quader mit Löchern, ohne Luftöffnung.")
for d, l in ((3, 5.3), (5, 8.6)):
    add(id=f"led_{d}mm", category="elektronik", name=f"LED {d} mm", tags=["led", "leuchtdiode"], source="Baugröße (Linsendurchmesser)", license="Zahlenwerte",
        template="rod", values={"d": v(float(d), "Nenndurchmesser"), "l": u("Körperhöhe messen (typisch ~%s mm)" % str(l).replace(".", ",")),
                                "bund": u("Bunddurchmesser messen")}, notes="Bohrung im Druckteil: Nenndurchmesser + Spiel aus den Konstruktionsregeln.")
for s in (6, 12):
    add(id=f"taster_{s}x{s}", category="elektronik", name=f"Taster {s}×{s} mm (THT)", tags=["taster", "schalter", "button"], source="Baugröße",
        license="Zahlenwerte", template="box", values={"x": v(float(s), "Baugröße"), "y": v(float(s), "Baugröße"), "z": u("Höhe je nach Ausführung messen")})

# ------------------------------------------------------------------ Energie und Alltagsteile
for nid, name, d, h, src in (("batterie_aa", "Batterie AA (LR6)", 14.5, 50.5, "IEC 60086-2 (Maximalmaße)"),
                             ("batterie_aaa", "Batterie AAA (LR03)", 10.5, 44.5, "IEC 60086-2 (Maximalmaße)"),
                             ("batterie_c", "Batterie C (LR14)", 26.2, 50.0, "IEC 60086-2 (Maximalmaße)"),
                             ("batterie_d", "Batterie D (LR20)", 34.2, 61.5, "IEC 60086-2 (Maximalmaße)"),
                             ("knopfzelle_cr2032", "Knopfzelle CR2032", 20.0, 3.2, "IEC 60086 (Bezeichnung: Ø20 × 3,2)"),
                             ("knopfzelle_cr2025", "Knopfzelle CR2025", 20.0, 2.5, "IEC 60086 (Bezeichnung: Ø20 × 2,5)"),
                             ("knopfzelle_cr2016", "Knopfzelle CR2016", 20.0, 1.6, "IEC 60086 (Bezeichnung: Ø20 × 1,6)")):
    add(id=nid, category="energie", name=name, tags=["batterie", "zelle", "energie"], source=src, license=NORM_LIC, template="rod",
        values={"d": v(d, src), "l": v(h, src)}, notes="Für Batteriefächer Kontaktfedern und Spiel zusätzlich vorsehen.")
for nid, name, d, l in (("akku_18650", "Li-Ion-Zelle 18650", 18, 65), ("akku_21700", "Li-Ion-Zelle 21700", 21, 70)):
    add(id=nid, category="energie", name=name, tags=["akku", "li-ion", "zelle", "energie"], source="Bezeichnung (Ø × Länge in mm)", license="Zahlenwerte",
        template="rod", values={"d": v(float(d), "Nennmaß aus der Bezeichnung"), "l": v(float(l), "Nennmaß aus der Bezeichnung")},
        warnings=["Geschützte Zellen sind deutlich länger, reale Zellen oft bis ~0,5 mm dicker: Fach mit Spiel auslegen"],
        notes="Nennmaß; Zelle vor dem Konstruieren messen.")
add(id="batterie_9v", category="energie", name="Batterie 9 V (6LR61)", tags=["batterie", "9v", "block", "energie"], source="IEC 60086-2 (Maximalmaße)",
    license=NORM_LIC, template="box", values={"x": v(26.5, "IEC 60086-2"), "y": v(17.5, "IEC 60086-2"), "z": v(48.5, "IEC 60086-2")})
for d, hs in ((3, (1, 2, 3)), (4, (2, 3)), (5, (1, 2, 3, 5)), (6, (2, 3, 5)), (8, (2, 3, 4, 5)), (10, (1, 2, 3, 5, 10)),
              (12, (2, 3, 5)), (15, (3, 5)), (20, (2, 3, 5, 10)), (25, (5, 10))):
    add(id=f"magnet_d{d}", category="magnet", name=f"Scheibenmagnet Ø{d} mm (NdFeB)", tags=["magnet", "neodym", "scheibe", "rund"],
        source="Nennmaß Ø × Höhe aus der Bestellbezeichnung", license="Zahlenwerte", template="rod", values={"d": v(float(d), "Nennmaß")},
        variants={f"h{h}": {"label": f"Höhe {h} mm", "values": {"l": h}} for h in hs},
        interfaces=[{"name": "tasche", "kind": "aufnahme", "params": ["d", "l"], "description": "Magnettasche"}],
        notes="Toleranz typisch ±0,1 mm; Tasche mit Presssitz-Spiel aus den Konstruktionsregeln oder einkleben. Polung beachten.")
for x, y, z in ((10, 5, 2), (10, 10, 3), (20, 10, 5), (40, 10, 5)):
    add(id=f"magnet_quader_{x}x{y}x{z}", category="magnet", name=f"Quadermagnet {x}×{y}×{z} mm (NdFeB)", tags=["magnet", "neodym", "quader"],
        source="Nennmaß aus der Bestellbezeichnung", license="Zahlenwerte", template="box",
        values={"x": v(float(x), "Nennmaß"), "y": v(float(y), "Nennmaß"), "z": v(float(z), "Nennmaß")}, notes="Toleranz typisch ±0,1 mm.")
add(id="mine_d1", category="alltag", name="Kugelschreibermine D1 (ISO 12757-2)", tags=["mine", "kugelschreiber", "d1", "refill"],
    source="ISO 12757-2, Format D1", license=NORM_LIC, template="rod", values={"d": v(2.35, "ISO 12757-2 D1"), "l": v(67.0, "ISO 12757-2 D1")},
    notes="Mini-Mine für Multifunktionsstifte.")
add(id="mine_g2", category="alltag", name="Großraummine G2 (Parker-Format)", tags=["mine", "kugelschreiber", "g2", "refill", "parker"],
    source="ISO 12757-2, Format G2", license=NORM_LIC, template="rod", values={"l": v(98.0, "ISO 12757-2 G2 (Länge)"),
                                                                              "d": u("Durchmesser über Kappe/Rohr messen")},
    notes="Bund und Rohrdurchmesser unterscheiden sich: für die Führung messen.")
for size in ("M2", "M2.5", "M3", "M4", "M5"):
    add(id=f"einschmelzmutter_{ident(size)}", category="verbinder", name=f"Einschmelzmutter {size}", tags=["einschmelzmutter", "gewindeeinsatz", "heat-set", "insert", size.lower()],
        source="Gewinde aus der Bezeichnung", license="Zahlenwerte", template="rod",
        values={"gewinde": v(D[size], "Bezeichnung"), "d": u("Außendurchmesser messen"), "l": u("Länge messen"),
                "bohrung": u("Bohrung laut Hersteller des Einsatzes")},
        notes="Maße und empfohlene Bohrung sind herstellerabhängig (Datenblatt des Einsatzes).")
for cs, ids in ((1.5, (3, 4, 5, 6, 8, 10)), (2.0, (5, 6, 8, 10, 12, 15, 20)), (2.5, (10, 12, 15, 20, 25)), (3.0, (15, 20, 25, 30, 40))):
    add(id=f"oring_cs{ident(str(cs))}", category="dichtung", name=f"O-Ring Schnurstärke {str(cs).replace('.', ',')} mm", tags=["o-ring", "dichtung", "rundring"],
        source="Nennmaß Innendurchmesser × Schnurstärke", license="Zahlenwerte", template="washer",
        values={"h": v(cs, "Schnurstärke")},
        variants={f"i{ident(str(i))}": {"label": f"Innen-Ø {i} mm", "values": {"d1": float(i), "d2": float(i + 2 * cs)}} for i in ids},
        notes="Vereinfacht als Flachring (Hüllkörper). Nutmaße (Verpressung) nicht enthalten.")

# ------------------------------------------------------------------ zusammenführen
cur = json.loads(OUT.read_text("utf-8"))
have = {i["id"] for i in cur["items"]}
dup = [i["id"] for i in items if i["id"] in have]
seen: set[str] = set()
for i in items:
    assert i["id"] not in seen, i["id"]
    seen.add(i["id"])
new = [i for i in items if i["id"] not in have]
cur["items"] = cur["items"] + new
cur["version"] = "2026.12.2"
OUT.write_text(json.dumps(cur, ensure_ascii=False, indent=1) + "\n", "utf-8")
print(f"{len(cur['items'])} Einträge ({len(new)} neu, {len(dup)} vorhanden übersprungen: {dup})")
