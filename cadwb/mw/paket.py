"""MakerWorld-Paket je Produkt und Revision.

Inhalt (ein Ordner unter exports/, zusätzlich als ZIP):
- factory-projekt.zip: editierbares Factory-Projekt (Baugruppe, Einzelteile, Prüfungen), dazu STL/STEP aus dem Export.
- <Produkt>_<Drucker>_<Düse>_<Material>.3mf: von der lokal installierten Bambu-Studio-Engine geschnittene
  Projekt-3MF mit generischem Systemprofil. Gegenprobe: dieselbe Engine öffnet die Datei erneut und schneidet sie
  mit den eingebetteten Einstellungen. Ohne Engine gibt es nur die Geometrie-3MF, und das Paket sagt
  „Druckprofil/Slice offen“.
- MakerWorld.txt: Titel, Beschreibung, Druckhinweise, Teile, Kaufteile mit Maß, Montage, Bedienung, ehrlicher Prüfstand,
  Kategorie- und Lizenzvorschlag zur Prüfung, Tag-Auswahl im eingestellten Limit, bis zu 50 Kandidaten.
- demo.gif (und funktion.mp4 aus der App): CAD-Demo derselben Revision, nur bei beweglichen Produkten.
- CHECKLISTE.md (erster vollständiger Druck, Funktion, Fotomotive, Upload-Zuordnung), MONTAGE.md, PRUEFBERICHT.md.
- manifest.json: Revision und SHA-256 je Datei, Konsistenzprüfung.

Nichts wird hochgeladen. Druckzeit und Material kommen nur aus einem echten Slicer-Ergebnis.
"""
from __future__ import annotations

import base64
import hashlib
import json
import re
import shutil
import tempfile
import time
import zipfile
from pathlib import Path
from typing import Any

from ..core.errors import CadError
from ..core.jsonio import atomic_write_bytes, atomic_write_text
from ..core.model import dump_model

PLATTEN = [("textured_plate_temp", "Textured PEI Plate"), ("hot_plate_temp", "High Temp Plate"),
           ("eng_plate_temp", "Engineering Plate"), ("cool_plate_temp", "Cool Plate")]
KATEGORIEN = {"gelenk": "Gadgets / Mechanik", "fuehrung": "Haushalt / Organisation", "getriebe": "Bildung / Mechanik",
              "rastung": "Gadgets", "verschluss": "Haushalt / Aufbewahrung", "gehaeuse": "Elektronik / Gehäuse",
              "halterung": "Werkzeuge / Halter", "befestigung": "Werkzeuge", "werkzeug": "Werkzeuge"}


def _slug(t: str) -> str:
    s = re.sub(r"[^\w\-]+", "_", t.strip(), flags=re.UNICODE).strip("_")
    return s[:40] or "Produkt"


def profile_waehlen(engine: Any, drucker: str, duese: str, material: str) -> dict[str, str]:
    from ..fab import bambu
    pre = bambu.list_presets(engine)
    mach = f"{drucker} {duese} nozzle"
    if not any(m["name"] == mach for m in pre["machine"]):
        raise CadError("PROFILE_MISSING", f"Kein Systemprofil für „{mach}“ in Bambu Studio {engine.version}",
                       hint="Drucker/Düse wählen, die die installierte Bambu-Studio-Version kennt")
    proc = [x["name"] for x in pre["process"] if mach in (x.get("compatible_printers") or [])]
    pick = next((p for p in proc if p.startswith("0.20mm Standard")), None) or next((p for p in proc if "Standard" in p), None)
    fil = sorted((x["name"] for x in pre["filament"] if mach in (x.get("compatible_printers") or [])
                  and re.match(rf"^Generic {re.escape(material)}( |@|$)", x["name"]) and not re.search(r"\b(HF|CF|GF|Translucent|Silk)\b", x["name"])), key=len)
    if not pick or not fil:
        raise CadError("PROFILE_MISSING", f"Kein generisches Profil „Generic {material}“ / Standardprozess für „{mach}“",
                       hint="Anderes Material oder anderen Drucker wählen")
    return {"machine": mach, "process": pick, "filament": fil[0]}


def schneiden(project: Any, model: Any, rep: dict[str, Any], wahl: dict[str, str], out: Path, name: str) -> dict[str, Any]:
    """Echte Schichtberechnung aller Druckteile in Drucklage, automatisch angeordnet, mit generischem Profil."""
    from ..fab import bambu
    from ..service.makerworld import _stuetzen
    e = bambu.find_engine()
    if e is None:
        return {"status": "offen", "grund": "Keine Bambu-Studio-Engine gefunden: Druckprofil/Slice offen"}
    try:
        names = profile_waehlen(e, wahl["drucker"], wahl["duese"], wahl["material"])
        prof = {k: bambu.resolve_profile(e, k, v) for k, v in names.items()}
    except CadError as err:
        return {"status": "offen", "grund": err.message}
    fil = prof["filament"].data
    platte = next((pl for key, pl in PLATTEN if str((fil.get(key) or ["0"])[0]) not in ("0", "")), "Textured PEI Plate")
    ov: dict[str, Any] = {}
    druck = [p for p in model.parts if p.role == "print"]
    if any(_stuetzen(rep, p.id) for p in druck):
        ov.update({"enable_support": "1", "support_type": "tree(auto)"})
    proc = bambu.apply_overrides(prof["process"], ov, "process")
    pd = dict(proc.data)
    pd["curr_bed_type"] = platte
    proc = bambu.Profile(proc.kind, proc.name, pd, proc.chain, proc.fingerprint)
    work = Path(tempfile.mkdtemp(prefix="komba-mw-"))
    try:
        stl = project.engine.call("print_stl", timeout=180, model_data=dump_model(model), out_dir=str(work / "stl"), parts=None)
        named = []
        used: set[str] = set()
        for f in stl["files"]:
            stem = _slug(f.get("label") or f["id"])
            while stem in used:
                stem += "_2"
            used.add(stem)
            dst = work / "named" / f"{stem}.stl"
            dst.parent.mkdir(exist_ok=True)
            shutil.copyfile(work / "stl" / f["file"], dst)
            named.append(dst)
        try:
            run = bambu.run_slice(e, work / "job", named, prof["machine"], proc, prof["filament"], arrange=True)
        except CadError as err:
            return {"status": "offen", "grund": f"Slicer: {err.message}", "profile": names}
        src = work / "job" / "out" / "plate.gcode.3mf"
        info = lies_slice_info(src)
        g = bambu.parse_gcode(run["gcode"], prof["filament"])
        # Gegenprobe: dieselbe Engine öffnet die Projekt-3MF und schneidet sie mit den eingebetteten Einstellungen
        try:
            chk = bambu.run_slice(e, work / "check", [src], None, None, None)
            gegen = {"ok": True, "sekunden": chk["seconds"]}
        except CadError as err:
            gegen = {"ok": False, "grund": err.message}
        datei = f"{_slug(name)}_{wahl['drucker'].replace('Bambu Lab ', '').replace(' ', '')}_{wahl['duese']}_{wahl['material']}.3mf"
        atomic_write_bytes(out / datei, src.read_bytes())
        return {"status": "geslict" if gegen["ok"] and not info["ausserhalb"] else "warnung", "datei": datei, "profile": names,
                "platte": platte, "stuetzen": ov.get("enable_support") == "1", "engine": f"Bambu Studio {e.version}",
                "schaetzung": {"zeit_s": g.get("model_time_s") or g.get("total_time_s") or info.get("zeit_s"),
                               "gewicht_g": g.get("weight_g") or info.get("gewicht_g"), "schichten": g.get("layer_count"),
                               "quelle": "Schätzung aus echtem Slicer-Ergebnis (Bambu Studio)"},
                "warnungen": info["warnungen"], "ausserhalb": info["ausserhalb"], "objekte": info["objekte"], "gegenprobe": gegen}
    finally:
        shutil.rmtree(work, ignore_errors=True)


def lies_slice_info(path: Path) -> dict[str, Any]:
    from xml.etree import ElementTree as ET
    with zipfile.ZipFile(path) as z:
        raw = z.read("Metadata/slice_info.config") if "Metadata/slice_info.config" in z.namelist() else b"<config/>"
        names = z.namelist()
    if b"<!DOCTYPE" in raw.upper() or b"<!ENTITY" in raw.upper():
        raise CadError("WRITE_FAILED", "slice_info enthält DOCTYPE/ENTITY")
    root = ET.fromstring(raw)
    meta = {m.get("key"): m.get("value") for m in root.iter("metadata")}
    warn = [{"text": w.get("msg") or w.get("message") or "", "stufe": w.get("level"), "code": w.get("error_code")} for w in root.iter("warning")]
    objs = [o.get("name") for o in root.iter("object")]
    return {"warnungen": warn, "ausserhalb": meta.get("outside") == "true", "objekte": objs,
            "zeit_s": float(meta["prediction"]) if meta.get("prediction") else None,
            "gewicht_g": float(meta["weight"]) if meta.get("weight") else None,
            "einstellungen": "Metadata/project_settings.config" in names}


def _projekt_zip(root: Path) -> bytes:
    import io
    buf = io.BytesIO()
    skip = {"exports", "build", ".cad-lock", "__pycache__"}
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
        for p in sorted(root.rglob("*")):
            rel = p.relative_to(root)
            if any(part in skip or part.startswith(".") and part not in (".gitignore",) for part in rel.parts):
                continue
            if p.is_file() and p.stat().st_size < 200 * 1024 * 1024:
                z.write(p, f"{root.name}/{rel.as_posix()}")
    return buf.getvalue()


def nachtragen(out: Path, datei: str, revision: str) -> None:
    """Später aufgenommenes Funktionsvideo (gleiche Revision) in Manifest und ZIP des Pakets aufnehmen."""
    import io
    mp = out / "manifest_makerworld.json"
    man = json.loads(mp.read_text(encoding="utf-8"))
    if man.get("revision") != revision:
        raise CadError("CONFLICT", "Video stammt aus einer anderen Revision als das Paket")
    man["dateien"][datei] = {"sha256": sha(out / datei), "bytes": (out / datei).stat().st_size}
    man["konsistenz"]["revisionen"]["video"] = revision
    atomic_write_text(mp, json.dumps(man, ensure_ascii=False, indent=1))
    for z in out.glob("*_makerworld.zip"):
        buf = io.BytesIO()
        with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as zf:
            for p in sorted(out.iterdir()):
                if p.is_file() and p != z:
                    zf.write(p, p.name)
        atomic_write_bytes(z, buf.getvalue())


def checkliste(name: str, rev: str, t: dict[str, Any], sl: dict[str, Any], hat_demo: bool) -> str:
    z = [f"# Checkliste – {name}", "", f"Revision {rev}", "", "## Erster vollständiger Druck", ""]
    if sl.get("datei"):
        z.append(f"- [ ] {sl['datei']} in Bambu Studio öffnen: Drucker {sl['profile']['machine']}, Filament {sl['profile']['filament']}, Platte {sl['platte']}")
        z.append("- [ ] Slicer-Warnungen ansehen (im Paket geprüft: " + (", ".join(w["text"] for w in sl["warnungen"]) or "keine") + ")")
    else:
        z.append(f"- [ ] Druckprofil/Slice offen: {sl.get('grund', '')}")
    z += ["- [ ] Alle Teile in einem Durchgang drucken (kein Probecoupon nötig)", "- [ ] Erste Schicht und Haftung beobachten",
          "", "## Funktion", ""]
    z += [f"- [ ] {x}" for x in t.get("funktionstests", [])] or ["- [ ] Teile zusammensetzen und Passung prüfen"]
    z += ["- [ ] Ergebnis in Factory eintragen (Lösungen → Im Projekt → Nachweis); Fehlschläge mit Fehlerbild", "",
          "## Fotomotive", "", "- [ ] Titelbild vom echten Modell (freigestellt, Tageslicht)", "- [ ] Detail des Mechanismus" if hat_demo else "- [ ] Detail der Passung",
          "- [ ] Fertige Anwendung im Einsatz", "- [ ] Alle Teile nebeneinander (Teileliste)", "- [ ] Größenvergleich", "",
          "## Upload (Creator Center, von Hand)", "",
          "| Feld | Quelle |", "|---|---|",
          "| Titel | MakerWorld.txt → TITEL (EN) |", "| Beschreibung | MakerWorld.txt → BESCHREIBUNG |",
          "| Tags | MakerWorld.txt → TAGS (AUSWAHL) |", "| Kategorie, Lizenz | Vorschlag prüfen und selbst wählen |",
          f"| Druckprofil | {sl.get('datei') or 'offen'} |", "| Bilder | eigene Fotos (siehe oben); demo.gif |" if hat_demo else "| Bilder | eigene Fotos |",
          "| Modelldateien | STL/STEP aus dem Paket, optional |", ""]
    return "\n".join(z)


def sha(p: Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()


def paket_in(project: Any, out: Path, model: Any, rep: dict[str, Any], manifest: dict[str, Any], wahl: dict[str, str],
             einst: dict[str, Any], titel: dict[str, str] | None = None) -> dict[str, Any]:
    from ..loesungen.bibliothek import Bibliothek
    from ..service import makerworld as MW
    from ..service.vision import projekt_loesungen
    t0 = time.monotonic()
    rev = project.revision or ""
    name = project.root.name
    bib = Bibliothek.default()
    eins = projekt_loesungen(model, bib)["einsaetze"]
    profil = MW.druckprofil(model, rep, eins)
    if wahl.get("material"):
        for v in profil.values():
            v["material"] = wahl["material"]
    t = MW.texte(name, model, rep, eins, bib, manifest, profil, titel)
    dateien: list[str] = []
    # 1) Druckfertige Projekt-3MF
    sl = schneiden(project, model, rep, wahl, out, name)
    if sl.get("datei"):
        dateien.append(sl["datei"])
    # Geometrie-3MF mit Teil-Einstellungen (Zusatz, oder Ersatz ohne Engine)
    bild = None
    try:
        img = project.engine.call("render", timeout=120, model_data=dump_model(model), views=["iso"], width=1024, height=768)
        bild = base64.b64decode(img["png_b64"]) if img.get("png_b64") else None
    except CadError:
        bild = None
    if (out / "teile.3mf").exists():
        objs = (manifest.get("threemf") or {}).get("objects") or []
        g3 = MW.makerworld_3mf((out / "teile.3mf").read_bytes(), t["titel_en"], t["beschreibung_en"], "KOMBA Factory",
                               [str(o.get("id")) for o in objs], {p.id: p.label or p.id for p in model.parts}, profil, bild)
        atomic_write_bytes(out / "geometrie_makerworld.3mf", g3)
        dateien.append("geometrie_makerworld.3mf")
    if bild:
        atomic_write_bytes(out / "titelbild_cad.png", bild)
        dateien.append("titelbild_cad.png")
    # 2) Funktionsdemo (nur bewegliche Produkte)
    demo = None
    if t["funktion"]:
        try:
            d = project.engine.call("demo", timeout=600, model_data=dump_model(model), label=f"CAD-Demo - Rev {rev}")
            atomic_write_bytes(out / "demo.gif", base64.b64decode(d["gif_b64"]))
            demo = {"datei": "demo.gif", "revision": d["revision"], "gelenk": d["joint"], "bilder": d["bilder"], "dauer_ms": d["dauer_ms"],
                    "schnitt": d["schnitt"], "von": d["von"], "bis": d["bis"], "bewegt": d["bewegt"],
                    "hinweis": "CAD-Demo aus dieser Revision; Bildzahl ist kein Kollisionsbeweis (dafür die Bewegungsprüfung)."}
            dateien.append("demo.gif")
        except CadError as err:
            demo = {"fehler": err.message}
    # 3) Editierbares Projekt
    atomic_write_bytes(out / "factory-projekt.zip", _projekt_zip(project.root))
    dateien.append("factory-projekt.zip")
    # 4) Texte
    t["slice"] = sl
    t["revision"] = rev
    t["kategorie"] = next((KATEGORIEN[k] for k in t.get("kategorien", []) if k in KATEGORIEN), "Gadgets")
    limit = int(einst.get("tag_limit", 10))
    txt = MW.textdatei(t, dateien + ["MakerWorld.txt", "CHECKLISTE.md", "MONTAGE.md", "PRUEFBERICHT.md"], limit=limit,
                       limit_stand=einst.get("tag_limit_stand", ""))
    atomic_write_text(out / "MakerWorld.txt", txt)
    atomic_write_text(out / "CHECKLISTE.md", checkliste(name, rev, t, sl, bool(demo and demo.get("datei"))))
    dateien += ["MakerWorld.txt", "CHECKLISTE.md"]
    for extra in ("MONTAGE.md", "PRUEFBERICHT.md"):
        if (out / extra).exists():
            dateien.append(extra)
    # 5) Manifest mit Revision je Datei und Konsistenz
    konsistenz = {"3mf": rev if sl.get("datei") else None, "text": rev if f"Revision {rev}" in txt else "fehlt",
                  "demo": (demo or {}).get("revision"), "cad": manifest.get("revision")}
    abweichend = {k: v for k, v in konsistenz.items() if v not in (None, rev)}
    man = {"schema_version": 1, "art": "makerworld-paket", "produkt": name, "revision": rev, "erstellt": time.strftime("%Y-%m-%dT%H:%M:%S"),
           "wahl": wahl, "slice": {k: v for k, v in sl.items() if k != "grund"} | ({"grund": sl["grund"]} if sl.get("grund") else {}),
           "demo": demo, "konsistenz": {"revisionen": konsistenz, "ok": not abweichend, "abweichend": abweichend},
           "dateien": {f: {"sha256": sha(out / f), "bytes": (out / f).stat().st_size} for f in dateien if (out / f).exists()},
           "hinweis": "CAD geprüft ≠ geslict ≠ physisch gedruckt ≠ funktional geprüft. Druck- und Funktionsnachweise trägt der Mensch ein."}
    atomic_write_text(out / "manifest_makerworld.json", json.dumps(man, ensure_ascii=False, indent=1))
    # 6) ZIP des ganzen Pakets
    zname = f"{_slug(name)}_{rev}_makerworld.zip"
    import io
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
        for p in sorted(out.iterdir()):
            if p.is_file() and p.name != zname:
                z.write(p, p.name)
    atomic_write_bytes(out / zname, buf.getvalue())
    stand = "CAD geprüft" + (", geslict" if sl.get("status") == "geslict" else ", Slice mit Warnung" if sl.get("status") == "warnung" else ", Druckprofil/Slice offen")
    return {"dir": out.name, "revision": rev, "dateien": dateien, "zip": zname, "titel": t["titel_en"], "titel_de": t["titel_de"],
            "beschreibung_en": t["beschreibung_en"], "beschreibung_de": t["beschreibung_de"], "tags": t["tags"],
            "tags_auswahl": t["tags"][:limit], "tag_limit": limit, "tag_limit_stand": einst.get("tag_limit_stand", ""),
            "kategorie": t["kategorie"], "lizenz_vorschlag": t.get("lizenz", ""), "slice": sl, "demo": demo, "offen": t["offen"],
            "funktion": t["funktion"], "konsistenz": man["konsistenz"], "stand": stand, "sekunden": round(time.monotonic() - t0, 1),
            "drucker": t["drucker"], "objekte": []}
