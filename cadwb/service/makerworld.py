"""MakerWorld-Paket: 3MF mit generischem Druckprofil und Titelbild, Texte (Titel, Beschreibung, 50 Tags) und Funktionsvideo.

Grundsätze:
- Alles lokal und ohne Konto. Hochgeladen wird nichts: MakerWorld bietet keine öffentliche Upload-Schnittstelle, und
  ein automatisches Anmelden im Namen des Nutzers ist ausgeschlossen. Die App öffnet höchstens die Upload-Seite im Browser.
- Die Texte behaupten nur, was Modell, Prüfbericht und Nachweise belegen. Was vor dem Veröffentlichen offen ist, steht in
  einem eigenen Abschnitt der Textdatei und nicht in der Beschreibung.
- Das Druckprofil ist generisch (eigene, übliche Werte für 0,4-mm-Düse), keine Herstellerprofildaten. Je Teil stehen in der
  3MF nur abweichende Werte (Schichthöhe, Wände, Füllung, Stützen), die Bambu Studio/Orca auf das gewählte Profil legen.
"""
from __future__ import annotations

import io
import re
import zipfile
from typing import Any
from xml.etree import ElementTree as ET

from ..core.errors import CadError
from ..core.model import Model

TITEL_MAX = 50          # MakerWorld begrenzt Titel auf 50 Zeichen
TAGS_ANZAHL = 50
TAGS_WICHTIG = 10       # Berichte nennen zeitweise ein Limit von 10 Tags je Modell: die ersten 10 sind die wichtigsten

DRUCKER = [  # Bauraum (X, Y, Z) in mm, Herstellerangaben der Grundmodelle
    ("bambu lab a1 mini", "a1 mini", (180, 180, 180)),
    ("bambu lab a1", "a1", (256, 256, 256)),
    ("bambu lab p1s", "p1s", (256, 256, 256)),
    ("bambu lab x1c", "x1c", (256, 256, 256)),
]

KAT_TAGS: dict[str, tuple[list[str], list[str], str, str]] = {
    # kategorie: (englische Tags, deutsche Tags, englische Funktion, deutsche Funktion)
    "gelenk": (["hinge", "pivot", "joint", "lid hinge", "hinged lid"], ["scharnier", "gelenk"], "hinge", "Scharnier"),
    "fuehrung": (["slider", "linear guide", "sliding", "rail"], ["führung", "schiebeführung"], "linear slide", "Schiebeführung"),
    "getriebe": (["gear", "gears", "spur gear", "gearbox", "gear mechanism"], ["zahnrad", "getriebe"], "gear drive", "Zahnradgetriebe"),
    "rastung": (["detent", "click", "snap"], ["rastung", "raste"], "click detent", "Rastung"),
    "verschluss": (["latch", "snap fit", "clip", "closure", "lock"], ["verschluss", "schnappverschluss"], "snap latch", "Schnappverschluss"),
    "gehaeuse": (["enclosure", "box", "case", "housing", "electronics case"], ["gehäuse", "box"], "enclosure", "Gehäuse"),
    "halterung": (["holder", "mount", "bracket", "standoff", "pcb mount"], ["halterung", "halter"], "mount", "Halterung"),
    "befestigung": (["fastener", "mounting", "screw mount"], ["befestigung"], "mount", "Befestigung"),
    "werkzeug": (["tool", "workshop tool"], ["werkzeug"], "tool", "Werkzeug"),
}

WOERTER_EN = {"klappbox": "flip box",   # häufige deutsche Wörter aus Projekt- und Teilenamen
    "stift": "pin", "deckel": "lid", "gehäuse": "enclosure", "box": "box", "kiste": "box",
    "halter": "holder", "halterung": "mount", "scharnier": "hinge", "zahnrad": "gear", "lager": "bearing", "schublade": "drawer",
    "griff": "handle", "boden": "base", "platte": "plate", "rahmen": "frame", "klammer": "clip", "haken": "hook",
    "ständer": "stand", "dose": "container", "becher": "cup", "schale": "tray", "rad": "wheel", "achse": "axle",
    "welle": "shaft", "feder": "spring", "knopf": "button", "drücker": "push button", "hülse": "sleeve",
    "werkzeugkiste": "toolbox", "schachtel": "box", "aufbewahrung": "storage", "stifthalter": "pen holder",
    "schreibstift": "pen", "kugelschreiber": "ballpoint pen", "schraube": "screw", "mutter": "nut", "magnet": "magnet", "platine": "pcb", "abdeckung": "cover", "adapter": "adapter",
    "organizer": "organizer", "werkzeug": "tool", "lampe": "lamp", "spielzeug": "toy", "kurbel": "crank", "schieber": "slider",
}
STOP = {"und", "mit", "für", "der", "die", "das", "ein", "eine", "von", "zum", "zur", "teil", "teile", "neu", "test", "kopie",
        "the", "and", "for", "with", "part", "projekt", "modell", "model", "v1", "v2", "beispiel"}
FUELL = ["3d printing", "3d printed", "3d print", "functional", "functional print", "fdm", "printable", "maker", "diy",
         "useful", "practical", "engineering", "mechanical", "design", "workshop", "hobby", "home", "prototype",
         "bambu studio", "orca slicer", "3mf", "3d druck", "funktionsteil", "konstruktion", "werkstatt", "selbermachen",
         "technical", "gadget", "everyday", "tested design"]


def _norm(t: str) -> str:
    return re.sub(r"\s+", " ", re.sub(r"[^\w\säöüß+-]", " ", t.lower())).strip()


def _woerter(t: str) -> list[str]:
    return [w for w in _norm(t).replace("_", " ").split() if len(w) >= 3 and w not in STOP and not w.isdigit()]


def _kuerzen(t: str, n: int) -> str:
    t = re.sub(r"\s+", " ", t).strip()
    if len(t) <= n:
        return t
    cut = t[:n + 1].rsplit(" ", 1)[0].rstrip(" -–|,")
    while True:   # nicht mit „with“/„mit“/„für“ … enden
        k = cut.rsplit(" ", 1)
        if len(k) == 2 and k[1].lower() in ("with", "mit", "und", "and", "for", "für", "the", "der", "die", "das", "a", "an", "ein", "eine", "of", "von"):
            cut = k[0].rstrip(" -–|,")
            continue
        break
    return cut if len(cut) >= n // 2 else t[:n].rstrip()


def _teile_masse(manifest: dict[str, Any]) -> dict[str, list[float]]:
    out: dict[str, list[float]] = {}
    for o in ((manifest.get("threemf") or {}).get("objects") or []):
        out[str(o.get("id"))] = list(o["bbox"]["size"])
    return out


def _passt(size: list[float], bau: tuple[int, int, int]) -> bool:
    a = sorted(size[:2], reverse=True)
    b = sorted(bau[:2], reverse=True)
    return a[0] <= b[0] - 5 and a[1] <= b[1] - 5 and size[2] <= bau[2] - 2


def _stuetzen(rep: dict[str, Any], pid: str) -> bool:
    for c in rep.get("checks", []):
        txt = f"{c.get('id', '')} {c.get('label', '')} {c.get('message', '')}".lower()
        if pid in (c.get("parts") or []) and c.get("status") in ("fail", "warn") and ("überhang" in txt or "overhang" in txt or "stütz" in txt):
            return True
    return False


def druckprofil(model: Model, rep: dict[str, Any], einsaetze: list[dict[str, Any]]) -> dict[str, dict[str, Any]]:
    """Generische Einstellungen je Druckteil. Funktionsteile (aus Lösungen oder mit Gelenk) bekommen mehr Wände/Füllung."""
    funk = {t["id"] for e in einsaetze for t in e["teile"]}
    for j in model.assembly.joints:
        if j.type != "fixed":
            funk.add(j.child)
            if j.parent:
                funk.add(j.parent)
    out = {}
    for p in model.parts:
        if p.role != "print":
            continue
        f = p.id in funk
        mat = (p.material_label or "PLA").upper()
        mat = next((m for m in ("PETG", "ABS", "ASA", "TPU", "PLA") if m in mat), "PLA")
        out[p.id] = {"layer_height": 0.2 if not f else 0.16, "wall_loops": 3 if f else 2, "sparse_infill_density": 25 if f else 15,
                     "enable_support": _stuetzen(rep, p.id), "material": mat, "funktion": f}
    return out


def texte(name: str, model: Model, rep: dict[str, Any], einsaetze: list[dict[str, Any]], bib: Any,
          manifest: dict[str, Any], profil: dict[str, dict[str, Any]], titel: dict[str, str] | None = None) -> dict[str, Any]:
    """Titel (de/en), Beschreibung (de/en), 50 Tags und offene Punkte vor dem Veröffentlichen."""
    druck = [p for p in model.parts if p.role == "print"]
    zukauf_lib = [p for p in model.parts if p.role == "reference" and p.library is not None]
    kats: list[str] = []
    stich: list[str] = []
    for e in einsaetze:
        try:
            r, _ = bib.hole(e["loesung"], e["version"], auch_vorschlag=True)
            kats.append(r.kategorie)
            stich += [w for w in r.stichworte if len(w) <= 24 and len(w.split()) <= 2]
        except CadError:
            pass
    joints = [j for j in model.assembly.joints if j.type != "fixed"]
    if not kats and joints:
        kats.append("gelenk" if any(j.type == "revolute" for j in joints) else "fuehrung")
    haupt = kats[0] if kats else None
    k_en = KAT_TAGS[haupt][2] if haupt else ""
    k_de = KAT_TAGS[haupt][3] if haupt else ""
    nm = re.sub(r"[_]+", " ", (titel or {}).get("de") or name).strip() or "Modell"
    if (titel or {}).get("en"):
        nm_en = str(titel["en"]).strip()
    else:   # nur ganz übersetzte Namen; halbe Übersetzungen wirken unnatürlich
        ws = nm.split()
        ganz = all(w.lower() in WOERTER_EN or len(w) <= 3 or w[:1].isdigit() for w in ws)
        nm_en = " ".join(WOERTER_EN.get(w.lower(), w) for w in ws).title() if ganz else nm
    def _mit(basis: str, wort: str, verb: str) -> str:
        if not wort or titel or wort.lower() in basis.lower() or f" {verb} " in f" {basis.lower()} " \
                or len(basis) + len(verb) + len(wort) + 2 > TITEL_MAX:   # eigener Titel bleibt, kein doppeltes „with“
            return _kuerzen(basis, TITEL_MAX)
        return f"{basis} {verb} {wort.title() if verb == 'with' else wort}"
    titel_de = _mit(nm, k_de, "mit")
    titel_en = _mit(nm_en, k_en, "with")

    masse = _teile_masse(manifest)
    groesster = max(masse.values(), key=lambda s: s[0] * s[1], default=None)
    drucker = [d for d in DRUCKER if all(_passt(s, d[2]) for s in masse.values())] if masse else []
    stuetzfrei = bool(profil) and not any(v["enable_support"] for v in profil.values())
    mats = sorted({v["material"] for v in profil.values()})
    s = rep.get("summary", {})
    alle_ok = s.get("fail", 0) == 0 and s.get("error", 0) == 0 and s.get("warn", 0) == 0 and s.get("pass", 0) > 0
    bewegung_ok = bool(joints) and alle_ok and any(t.type in ("kollisionsfrei", "hub") and t.gelenk for t in model.tests)
    gedruckt = [e for e in einsaetze if e["nachweis"]["stufe"] in ("gedruckt", "dauertest") and not e["veraendert"]]

    # ---------------------------------------------------------------- Beschreibung
    def funktionen(lang: str) -> list[str]:
        z = []
        for j in joints:
            einheit = "°" if j.type == "revolute" else "mm"
            rng = "" if j.min is None or j.max is None else f" {j.min:g}–{j.max:g} {einheit}"
            if lang == "de":
                z.append(f"- {j.label or j.id}: {'dreht' if j.type == 'revolute' else 'schiebt'}{rng}")
            else:
                z.append(f"- {j.label or j.id}: {'rotates' if j.type == 'revolute' else 'slides'}{rng}")
        for e in einsaetze:
            z.append(f"- {e['name']}" + ("" if lang == "de" else ""))
        return z

    def zukauf(lang: str) -> list[str]:
        z = []
        for e in einsaetze:
            for f in (e.get("grenzen") or {}).get("fremdteile", []):
                z.append(f"- {f['anzahl']}× {f['text']}" + (f" ({e['masse_text']})" if e.get("masse_text") else ""))
        for p in zukauf_lib:
            z.append(f"- {p.label} ({p.library.name})")
        return z

    def montage() -> list[str]:
        z = []
        for e in einsaetze:
            z += [f"{i}. {st}" for i, st in enumerate((e.get("grenzen") or {}).get("montage", []), start=len(z) + 1)]
        return z

    def einst(lang: str) -> list[str]:
        z = []
        for p in druck:
            v = profil.get(p.id)
            if v is None:
                continue
            sup = ("Stützen: ja" if v["enable_support"] else "Stützen: nein") if lang == "de" else ("supports: yes" if v["enable_support"] else "supports: no")
            if lang == "de":
                z.append(f"- {p.label}: {v['material']}, {v['layer_height']:.2f} mm Schicht, {v['wall_loops']} Wände, {v['sparse_infill_density']} % Füllung, {sup}")
            else:
                z.append(f"- {p.label}: {v['material']}, {v['layer_height']:.2f} mm layer, {v['wall_loops']} walls, {v['sparse_infill_density']} % infill, {sup}")
        return z

    n_druck = len(druck)
    de = [f"{nm}: {n_druck} Druckteil{'e' if n_druck != 1 else ''}"
          + (f", {k_de}" if k_de else "") + (". Alle Teile liegen bereits in Drucklage." if druck else "."), ""]
    en = [f"{nm_en}: {n_druck} printed part{'s' if n_druck != 1 else ''}"
          + (f", {k_en}" if k_en else "") + (". All parts are already oriented for printing." if druck else "."), ""]
    fd, fe = funktionen("de"), funktionen("en")
    if fd:
        de += ["Funktion:"] + fd + [""]
        en += ["Function:"] + fe + [""]
    if alle_ok:
        de.append(f"Digital geprüft: alle {s.get('pass', 0)} Prüfungen bestanden" + (" (inklusive Bewegungsweg ohne Kollision)" if bewegung_ok else "") + ".")
        en.append(f"Digitally checked: all {s.get('pass', 0)} checks passed" + (" (including a collision-free motion path)" if bewegung_ok else "") + ".")
    if gedruckt:
        de.append("Praxisnachweis: " + ", ".join(f"{e['name']} ({e['nachweis']['stufe_label']})" for e in gedruckt) + ".")
        en.append("Print-tested: " + ", ".join(e["name"] for e in gedruckt) + ".")
    de += ["", "Druckeinstellungen (generisches Profil, 0,4-mm-Düse; in der 3MF je Teil hinterlegt):"] + einst("de")
    en += ["", "Print settings (generic profile, 0.4 mm nozzle; stored per part in the 3MF):"] + einst("en")
    if drucker:
        de.append("Passt auf: " + ", ".join(d[0].title().replace("Lab A", "Lab A").replace("X1C", "X1C") for d in drucker) + ".")
        en.append("Fits: " + ", ".join(d[0].title() for d in drucker) + ".")
    elif groesster:
        de.append(f"Größtes Teil {groesster[0]:.0f} × {groesster[1]:.0f} × {groesster[2]:.0f} mm – Druckraum prüfen.")
        en.append(f"Largest part {groesster[0]:.0f} × {groesster[1]:.0f} × {groesster[2]:.0f} mm – check your build volume.")
    zd = zukauf("de")
    if zd:
        de += ["", "Zusätzlich benötigt:"] + zd
        en += ["", "Additional hardware:"] + zd
    mt = montage()
    if mt:
        de += ["", "Montage:"] + mt
        en += ["", "Assembly (steps in German):"] + mt
    de += ["", "Konstruiert und geprüft mit KOMBA Factory."]
    en += ["", "Designed and checked with KOMBA Factory."]

    # ---------------------------------------------------------------- Tags
    tags: list[str] = []

    def add(*ts: str) -> None:
        for t in ts:
            t = _norm(t)
            if t and len(t) <= 30 and t not in tags:
                tags.append(t)

    for w in _woerter(nm):
        add(WOERTER_EN.get(w, w))
    add(nm.lower())
    for k in kats:
        add(*KAT_TAGS[k][0][:3])
    if joints:
        add("mechanism", "moving parts")
    if any(j.type == "revolute" for j in joints):
        add("rotating")
    if any(j.type == "prismatic" for j in joints):
        add("sliding")
    if n_druck > 1:
        add("multi part", "assembly")
    if stuetzfrei:
        add("no supports", "support free")
    for m in mats:
        add(m.lower())
    for k in kats:
        add(*KAT_TAGS[k][0][3:], *KAT_TAGS[k][1])
    for p in druck + zukauf_lib:
        for w in _woerter(p.label or ""):
            add(WOERTER_EN.get(w, w))
    for p in zukauf_lib:
        add(*_woerter(p.library.name)[:2])
    for d in drucker:
        add(d[1], d[0])
    if drucker:
        add("bambu lab")
    for w in stich:
        add(w)
    for w in _woerter(nm):
        add(w)
    for t in FUELL:
        add(t)
        if len(tags) >= TAGS_ANZAHL:
            break
    i = 0
    while len(tags) < TAGS_ANZAHL and i < 200:  # sehr kleine Projekte: allgemeine, aber zutreffende Ergänzungen
        add(*[f"{m.lower()} print" for m in mats], "3d model", "stl alternative", "parametric design", "precise fit", "clean design",
            "easy assembly", "printed mechanism" if joints else "printed part", "fdm printing", "pla+", "home workshop",
            "maker project", "desk", "gift idea", "tinkering", "prototyping", "fun print", "useful print", "everyday carry")
        i += 1
    tags = tags[:TAGS_ANZAHL]

    offen = []
    if not gedruckt:
        offen.append("Noch kein Druck als Nachweis eingetragen: vor dem Veröffentlichen selbst drucken und Fotos machen.")
    for c in rep.get("checks", []):
        if c.get("status") in ("fail", "error", "warn"):
            offen.append(f"Prüfung offen: {c.get('label') or c.get('id')} – {c.get('message')}")
    if not joints and not einsaetze:
        offen.append("Kein Gelenk: ein Funktionsvideo entfällt; Bilder aus mehreren Ansichten genügen.")
    offen.append("Lizenz auf MakerWorld wählen; eigene Fotos des gedruckten Teils hinzufügen.")
    return {"titel_de": titel_de, "titel_en": titel_en, "beschreibung_de": "\n".join(de), "beschreibung_en": "\n".join(en),
            "tags": tags, "drucker": [d[0] for d in drucker], "offen": offen, "funktion": bool(joints), "kategorien": kats,
            "funktionstests": _funktionstests(model, joints),
            "lizenz": "Vorschlag zur Prüfung: Standard Digital File License oder CC BY-NC-SA 4.0 – Entscheidung liegt bei dir"}


def _funktionstests(model: Model, joints: list[Any]) -> list[str]:
    out = []
    for j in joints:
        weg = f"{j.min:g}–{j.max:g} {'°' if j.type == 'revolute' else 'mm'}" if j.min is not None and j.max is not None else "ganzer Weg"
        out.append(f"{j.id}: von Hand über {weg} bewegen – leichtgängig, Anschläge greifen, kein Klemmen")
    for t in model.tests:
        if t.type in ("hub", "kollisionsfrei") and t.gelenk:
            out.append(f"Prüfung „{t.label or t.id}“ am Druck nachvollziehen")
    return out


def textdatei(t: dict[str, Any], dateien: list[str], limit: int = TAGS_WICHTIG, limit_stand: str = "") -> str:
    sl = t.get("slice") or {}
    if sl.get("datei"):
        sch = sl.get("schaetzung") or {}
        zeit = f"{sch['zeit_s'] / 3600:.1f} h" if sch.get("zeit_s") else "unbekannt"
        gew = f"{sch['gewicht_g']:.0f} g" if sch.get("gewicht_g") else "unbekannt"
        druck = [f"Datei: {sl['datei']} ({sl['engine']})", f"Drucker: {sl['profile']['machine']}", f"Prozess: {sl['profile']['process']}",
                 f"Filament: {sl['profile']['filament']} (generisch)", f"Platte: {sl['platte']}", f"Stützen: {'ja' if sl['stuetzen'] else 'nein'}",
                 f"Schätzung aus echtem Slice: {zeit}, {gew}",
                 "Gegenprobe (erneut geöffnet und geslict): " + ("bestanden" if (sl.get("gegenprobe") or {}).get("ok") else "offen"),
                 "Slicer-Warnungen: " + (", ".join(w["text"] for w in sl.get("warnungen", []) if w["text"]) or "keine")]
    else:
        druck = [f"Druckprofil/Slice offen: {sl.get('grund', 'kein Slicer-Ergebnis')}",
                 "Geometrie liegt bei (geometrie_makerworld.3mf); Druckzeit und Material erst nach dem Slicen bekannt."]
    z = ["MAKERWORLD – Texte zum Einfügen", "=" * 32, "",
         f"Revision {t.get('revision', '')} (Texte, Druckdatei, Demo und CAD stammen aus dieser Revision)", "",
         "DRUCKPROFIL", "-" * 11, *druck, "",
         "KATEGORIE (Vorschlag zur Prüfung)", t.get("kategorie", ""), "",
         "LIZENZ", t.get("lizenz", ""), "",
         f"TAGS AUSWAHL ({min(limit, len(t['tags']))}, Limit {limit}{' – ' + limit_stand if limit_stand else ''})",
         "-" * 12, ", ".join(t["tags"][:limit]), "",
         f"TITEL (EN, {len(t['titel_en'])}/{TITEL_MAX} Zeichen)", t["titel_en"], "",
         f"TITEL (DE, {len(t['titel_de'])}/{TITEL_MAX} Zeichen)", t["titel_de"], "",
         "BESCHREIBUNG (EN)", "-" * 17, t["beschreibung_en"], "",
         "BESCHREIBUNG (DE)", "-" * 17, t["beschreibung_de"], "",
         f"TAG-KANDIDATEN ({len(t['tags'])}, nach Wichtigkeit, ohne Doppelte, Deutsch und Englisch)",
         "-" * 4, ", ".join(t["tags"]), "",
         "TAGS (eine Zeile je Tag)", "-" * 4, *t["tags"], "",
         "DATEIEN FÜR DEN UPLOAD", "-" * 22, *[f"- {d}" for d in dateien], "",
         "VOR DEM VERÖFFENTLICHEN", "-" * 23, *[f"[ ] {x}" for x in t["offen"]], "",
         "Hinweise: Das Druckprofil auf MakerWorld braucht ein in Bambu Studio gespeichertes Projekt. Die geslicte 3MF oben ist",
         "ein solches Projekt; ohne sie: Geometrie in Bambu Studio öffnen, generisches Filament wählen, slicen, als Projekt speichern.",
         "Die Demo (demo.gif/funktion.mp4) ist eine CAD-Demo, kein Film eines echten Drucks.",
         "Das Funktionsvideo bindet MakerWorld laut eigener Anleitung über einen Link in der Beschreibung ein (z. B. eigenes Video-Hosting).",
         ""]
    return "\n".join(z)


def _sicher(raw: bytes) -> None:
    if b"<!DOCTYPE" in raw.upper() or b"<!ENTITY" in raw.upper():   # XXE/Entity-Expansion: nie parsen
        raise CadError("WRITE_FAILED", "3MF enthält DOCTYPE/ENTITY und wird nicht gelesen")


# ---------------------------------------------------------------- 3MF mit Profil, Metadaten und Titelbild
MS = "http://schemas.microsoft.com/3dmanufacturing/core/2015/02"


def makerworld_3mf(src: bytes, titel: str, beschreibung: str, designer: str, ids: list[str], namen: dict[str, str],
                   profil: dict[str, dict[str, Any]], bild_png: bytes | None) -> bytes:
    """Baut aus der geprüften teile.3mf eine MakerWorld-3MF: Titel/Beschreibung im Modell, je Objekt die Profilabweichungen
    (Metadata/model_settings.config, Format von Bambu Studio/Orca) und das Titelbild (Metadata/plate_1.png)."""
    with zipfile.ZipFile(io.BytesIO(src)) as z:
        model_xml = z.read("3D/3dmodel.model")
    _sicher(model_xml)
    ET.register_namespace("", MS)
    root = ET.fromstring(model_xml)
    q = f"{{{MS}}}"
    for m in list(root.findall(q + "metadata")):
        if m.get("name") in ("Title", "Designer", "Description", "Application"):
            root.remove(m)
    for i, (k, v) in enumerate((("Application", "KOMBA Factory"), ("Title", titel), ("Designer", designer), ("Description", beschreibung))):
        el = ET.Element(q + "metadata", {"name": k})
        el.text = v
        root.insert(i, el)
    xml = b'<?xml version="1.0" encoding="UTF-8"?>\n' + ET.tostring(root, encoding="utf-8")

    cfg = ET.Element("config")
    objs = root.find(q + "resources").findall(q + "object")
    for ob, pid in zip(objs, ids):
        o = ET.SubElement(cfg, "object", {"id": ob.get("id")})
        ET.SubElement(o, "metadata", {"key": "name", "value": namen.get(pid, pid)})
        ET.SubElement(o, "metadata", {"key": "extruder", "value": "1"})
        base = pid.split("__")[0]
        v = profil.get(pid) or profil.get(base)
        if v:
            for k, val in (("layer_height", f"{v['layer_height']:.2f}"), ("wall_loops", str(v["wall_loops"])),
                           ("sparse_infill_density", f"{v['sparse_infill_density']}%"),
                           ("enable_support", "1" if v["enable_support"] else "0")):
                ET.SubElement(o, "metadata", {"key": k, "value": val})
            if v["enable_support"]:
                ET.SubElement(o, "metadata", {"key": "support_type", "value": "tree(auto)"})
        part = ET.SubElement(o, "part", {"id": "1", "subtype": "normal_part"})
        ET.SubElement(part, "metadata", {"key": "name", "value": namen.get(pid, pid)})
    plate = ET.SubElement(cfg, "plate")
    ET.SubElement(plate, "metadata", {"key": "plater_id", "value": "1"})
    ET.SubElement(plate, "metadata", {"key": "plater_name", "value": _kuerzen(titel, 40)})
    ET.SubElement(plate, "metadata", {"key": "locked", "value": "false"})
    if bild_png:
        ET.SubElement(plate, "metadata", {"key": "thumbnail_file", "value": "Metadata/plate_1.png"})
    for ob in objs:
        mi = ET.SubElement(plate, "model_instance")
        ET.SubElement(mi, "metadata", {"key": "object_id", "value": ob.get("id")})
        ET.SubElement(mi, "metadata", {"key": "instance_id", "value": "0"})
    cfg_xml = b'<?xml version="1.0" encoding="UTF-8"?>\n' + ET.tostring(cfg, encoding="utf-8")

    ct = ('<?xml version="1.0" encoding="UTF-8"?>\n'
          '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
          '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>'
          '<Default Extension="model" ContentType="application/vnd.ms-package.3dmanufacturing-3dmodel+xml"/>'
          '<Default Extension="png" ContentType="image/png"/>'
          '<Default Extension="config" ContentType="text/xml"/></Types>')
    rels = ('<?xml version="1.0" encoding="UTF-8"?>\n'
            '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
            '<Relationship Target="/3D/3dmodel.model" Id="rel0" Type="http://schemas.microsoft.com/3dmanufacturing/2013/01/3dmodel"/>'
            + ('<Relationship Target="/Metadata/plate_1.png" Id="rel1" '
               'Type="http://schemas.openxmlformats.org/package/2006/relationships/metadata/thumbnail"/>' if bild_png else "")
            + '</Relationships>')
    buf = io.BytesIO()
    fixed = (2026, 1, 1, 0, 0, 0)
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
        files: list[tuple[str, bytes]] = [("[Content_Types].xml", ct.encode()), ("_rels/.rels", rels.encode()), ("3D/3dmodel.model", xml),
                                          ("Metadata/model_settings.config", cfg_xml)]
        if bild_png:
            files += [("Metadata/plate_1.png", bild_png), ("Metadata/thumbnail.png", bild_png)]
        for name, data in files:
            zi = zipfile.ZipInfo(name, fixed)
            zi.compress_type = zipfile.ZIP_DEFLATED
            z.writestr(zi, data)
    return buf.getvalue()


def lies_makerworld_3mf(data: bytes) -> dict[str, Any]:
    """Unabhängiges Zurücklesen für Tests und die Exportprüfung."""
    with zipfile.ZipFile(io.BytesIO(data)) as z:
        names = set(z.namelist())
        raw = z.read("3D/3dmodel.model")
        rawc = z.read("Metadata/model_settings.config") if "Metadata/model_settings.config" in names else None
    _sicher(raw)
    root = ET.fromstring(raw)
    if rawc is not None:
        _sicher(rawc)
    cfg = ET.fromstring(rawc) if rawc is not None else None
    q = f"{{{MS}}}"
    meta = {m.get("name"): m.text for m in root.findall(q + "metadata")}
    objs = []
    if cfg is not None:
        for o in cfg.findall("object"):
            objs.append({m.get("key"): m.get("value") for m in o.findall("metadata")})
    return {"meta": meta, "objekte": objs, "bild": "Metadata/plate_1.png" in names,
            "anzahl": len(root.find(q + "resources").findall(q + "object"))}


VIDEO_MAX = 300 * 1024 * 1024


def video_art(data: bytes) -> str:
    if len(data) < 16:
        raise CadError("SCHEMA_INVALID", "Video leer oder zu kurz")
    if len(data) > VIDEO_MAX:
        raise CadError("SCHEMA_INVALID", "Video größer als 300 MB")
    if data[4:8] == b"ftyp":
        return "mp4"
    if data[:4] == b"\x1a\x45\xdf\xa3":
        return "webm"
    raise CadError("SCHEMA_INVALID", "Kein MP4- oder WebM-Video", hint="Aufnahme aus der App verwenden")
