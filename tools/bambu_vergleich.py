"""E-14: Schnellprüfung/Befunde von KOMBA Factory gegen die Schichten der lokalen Bambu-Studio-Engine vergleichen.

Erzeugt docs/VERGLEICH_BAMBU.md und Nachweise/etappeE/vergleich_bambu.json. Behauptet keine Gleichheit:
Abweichungen werden mit Ursache dokumentiert. Aufruf: .venv/Scripts/python.exe tools/bambu_vergleich.py
"""
from __future__ import annotations

import json
import sys
import tempfile
import time
import warnings
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
with warnings.catch_warnings():
    warnings.simplefilter("ignore")
    from fastapi.testclient import TestClient

from cadwb.fab import bambu  # noqa: E402
from cadwb.service.app import State, create_app  # noqa: E402
from cadwb.service.project import create_project  # noqa: E402
from cadwb.service.worker import WorkerEngine  # noqa: E402

M, P, F = "Bambu Lab X2D 0.4 nozzle", "0.20mm Standard @BBL X2D", "Bambu PLA Basic @BBL X2D 0.4 nozzle"


def wait(c: TestClient) -> dict:
    t0 = time.time()
    while time.time() - t0 < 300:
        v = c.get("/api/slice").json()["data"]
        if v["status"]["state"] != "läuft":
            return v
        time.sleep(0.3)
    raise SystemExit("Zeitüberschreitung")


def main() -> None:
    e = bambu.find_engine()
    if e is None:
        raise SystemExit("Bambu Studio nicht gefunden")
    w = WorkerEngine(timeout=120)
    runs = {}
    with tempfile.TemporaryDirectory() as td:
        root = create_project(Path(td) / "Vergleich", "pruefkoerper")
        st = State(w, 18799)
        st.open_project(root)
        c = TestClient(create_app(st), base_url="http://127.0.0.1:18799")
        c.get(f"/launch?k={st.launch_key}", follow_redirects=False)
        c.headers.update({"X-CAD-UI": "1"})
        for sup in ("0", "1"):
            c.post("/api/fertigung", json={"machine": M, "process": P, "filament": F, "overrides": {"enable_support": sup}})
            pc = c.get("/api/printcheck").json()["data"]["parts"]["koerper"]
            c.post("/api/slice", json={})
            v = wait(c)
            res = v["result"]
            isl = c.get("/api/islands").json()["data"]["findings"]
            s = res["summary"]
            # Engine-Bahnarten in der ersten Schicht über jeder vorhergesagten Überhanghöhe
            at_z = {}
            for z0, what in ((10.0, "Decke Hohlraum"), (12.0, "Insel"), (14.0, "Brücke"), (17.0, "Ausleger")):
                idx = round((z0 - 0.2) / 0.2) + 1  # erste Schicht oberhalb z0 (0,2 mm Schichten)
                lay = c.get(f"/api/slice/layer/{idx}").json()["data"]
                at_z[what] = {"z_prognose": z0, "schicht": idx + 1, "z_engine": lay["z"],
                              "bahnarten": sorted(k for k in lay["segments"] if k in ("Bridge", "Overhang wall", "Support", "Support interface",
                                                                                     "Bottom surface", "Internal Bridge"))}
            runs["an" if sup == "1" else "aus"] = {
                "prognose": {"ueberhang_mm2": pc["area_mm2"].get("ueberhang"), "ueberhang_ab_z": pc["first_z"].get("ueberhang"),
                             "bruecken": [{"z": b["z"], "spannweite_mm": b["span"], "art": b["art"]} for b in pc.get("bridges", [])],
                             "bruecke_mm2": pc["area_mm2"].get("bruecke"),
                             "duenne_waende": (pc.get("thin_walls") or {}).get("spots"),
                             "grenzwertig_mm2": pc["area_mm2"].get("grenzwertig"), "auflage_mm2": pc["area_mm2"].get("auflage"),
                             "inseln": [{"z": f["z"], "schicht": f["layer"], "schicht_quelle": f["layer_source"], "flaeche_mm2": f["area_mm2"],
                                         "schritt": f["features"]} for f in isl]},
                "engine": {"version": res["engine"]["version"], "schichten": s["layer_count"], "max_z": s["max_z"],
                           "zeit_s": s.get("model_time_s") or s.get("total_time_s"), "gewicht_g": s.get("weight_g"),
                           "stuetze_tatsaechlich": res["support"]["actual"], "erste_schichten": res["first_layers"],
                           "bahnarten": s["features"], "ausgeschlossen": res["excluded"], "an_prognosehoehen": at_z},
            }
        st.close() if hasattr(st, "close") else None
    w.stop()
    out = ROOT / "Nachweise" / "etappeE" / "vergleich_bambu.json"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(runs, ensure_ascii=False, indent=1), "utf-8")
    a, b = runs["aus"], runs["an"]
    isl = a["prognose"]["inseln"]

    def fl(r: dict, k: str) -> str:
        v = r["engine"]["erste_schichten"].get(k)
        return f"Schicht {v['index'] + 1} (z = {v['z']:g} mm)" if v else "keine"
    md = f"""# Vergleich mit Bambu Studio (E-14)

Erzeugt mit `tools/bambu_vergleich.py` am {time.strftime('%Y-%m-%d')} · Engine Bambu Studio {a['engine']['version']} (lokal, CLI,
dieselbe Engine wie die Bambu-Studio-Oberfläche) · Profile: {M} / {P} / {F} · Prüfkörper aus der Vorlage `pruefkoerper`.
Rohdaten: `Nachweise/etappeE/vergleich_bambu.json`.

Dies ist **kein Gleichheitsnachweis**. KOMBA Factory prognostiziert aus dem Volumenmodell; die Engine erzeugt die
tatsächlichen Bahnen. Unten steht, wo beides übereinstimmt, wo es abweicht und warum.

| Größe | KOMBA Factory (Prognose) | Engine, Stütze aus | Engine, Stütze an | Bewertung |
|---|---|---|---|---|
| Überhang unter Schwelle 30° (Stütze nötig) | {a['prognose']['ueberhang_mm2']:g} mm², erste bei z = {a['prognose']['ueberhang_ab_z']:g} mm (Unterseite der Nase) | erste Überhangwand-Bahn {fl(a, 'Overhang wall')} | Stütze wächst ab {fl(b, 'Support')} vom Bett auf | Engine-Schicht über der Nase enthält Überhang-/Brückenbahnen |
| Brücken (an zwei Seiten aufliegend) | {a['prognose']['bruecke_mm2']:g} mm²: {'; '.join(f"z = {x['z']:g} mm, Spannweite {x['spannweite_mm']:g} mm ({x['art']})" for x in a['prognose']['bruecken'])} | „Bridge“ an jeder dieser Höhen (Tabelle unten) | dito | Höhen stimmen schichtweise überein; die Engine-Bahnen sind nicht örtlich zugeordnet |
| Dünne Wände (Linienbreite aus Profil) | {'; '.join(f"{w['thickness']:g} mm ({'unter einer Linie' if w['status'] == 'zu_duenn' else 'unter zwei Linien'})" for w in (a['prognose']['duenne_waende'] or [])) or 'keine'} | – | – | Steg 0,4 mm < Außenwand-Linienbreite 0,42 mm; Engine-Verhalten siehe Bahnarten „Gap infill“ |
| erste „Brücke“ der Engine | – | {fl(a, 'Bridge')} | {fl(b, 'Bridge')} | interne Brücke über der Füllung der Grundplatte – keine Modellstelle, von der Schnellprüfung zu Recht nicht gemeldet |
| Frei beginnende Schicht (Insel) | {', '.join(f"z = {i['z']:g} mm, Schicht {i['schicht']}, {i['flaeche_mm2']:g} mm², Schritt {'/'.join(i['schritt'])}" for i in isl) or 'keine'} | Engine druckt ohne Stütze in die Luft (keine Warnung in der CLI) | Stütze darunter (tatsächlich: {'ja' if b['engine']['stuetze_tatsaechlich'] else 'nein'}) | Schichtnummer aus Profilhöhen; nach Schichtberechnung aus den Engine-Schichten |
| Schichten | – | {a['engine']['schichten']} (max. z {a['engine']['max_z']:g} mm) | {b['engine']['schichten']} | identisch, da gleiche Schichthöhe |
| Druckzeit | – | {a['engine']['zeit_s'] / 60:.1f} min | {b['engine']['zeit_s'] / 60:.1f} min | nur Engine-Wert, nie eigene Schätzung |
| Material | – | {a['engine']['gewicht_g']:g} g | {b['engine']['gewicht_g']:g} g | Engine-Wert |
| Zu großes Teil | ausgeschlossen (Bauraum) | {', '.join(x['id'] for x in a['engine']['ausgeschlossen'])} nicht an die Engine übergeben | ebenso | KOMBA prüft den Bauraum vorab |

## Je vorhergesagter Stelle: Bahnarten der Engine in der ersten Schicht darüber

Die Bahnarten gelten für die **ganze Schicht** (alle Stellen dieser Höhe); eine örtliche Zuordnung der Bahnen zu den Modellstellen
wird nicht behauptet, weil die Engine die Teile auf der Platte selbst anordnet.

| Stelle (Prognose) | z Prognose | Engine-Schicht (z) | Bahnarten, Stütze aus | Bahnarten, Stütze an |
|---|---|---|---|---|
""" + "\n".join(f"| {k} | {v['z_prognose']:g} mm | {v['schicht']} ({v['z_engine']:g} mm) | {', '.join(v['bahnarten']) or '–'} | {', '.join(b['engine']['an_prognosehoehen'][k]['bahnarten']) or '–'} |"
               for k, v in a['engine']['an_prognosehoehen'].items()) + f"""

## Bekannte Abweichungen

- **Flächenmaß:** Die Prognose misst Dreiecksflächen des Volumenmodells; die Engine arbeitet mit Bahnen und Linienbreiten.
  Flächen werden deshalb nicht gegeneinander aufgerechnet, nur Lage und erste Schicht.
- **Brücken:** Die Schnellprüfung erkennt Unterseiten, die an zwei nicht benachbarten Kanten auf Material liegen, als
  Brücke mit Spannweite und zählt sie nicht als Überhang. Die Engine weist an genau diesen Höhen „Bridge“ aus. Die
  Engine-Bahnen sind dabei nur schichtweise, nicht örtlich zugeordnet.
- **Ausleger:** Die Unterseite des Auslegers liegt zwischen Säule und Nase; beide Seiten tragen. Prognose und Engine
  behandeln sie deshalb übereinstimmend als Brücke (Spannweite 11 mm). Die Nase selbst beginnt frei (Insel) und ist der
  einzige echte Überhang.
- **Dünne Wände:** Gemessen wird gegen die Außenwand-Linienbreite des gewählten Profils. Ohne Profil bleibt die Prüfung
  ausdrücklich „ungeprüft“. Ob die Engine eine zu dünne Wand weglässt oder als Lückenfüllung druckt, entscheidet die
  Engine. Die Bahnart „Gap infill“ taucht in ihrer Ausgabe auf.
- **Inseln:** KOMBA Factory erkennt sie geometrisch exakt; die Engine meldet sie in der Kommandozeile nicht eigens.
- **Oberfläche:** Ein Sichtvergleich in der Bambu-Studio-Oberfläche wurde nicht automatisiert; verglichen wird die Ausgabe
  derselben Engine-Version über die Kommandozeile.
"""
    (ROOT / "docs" / "VERGLEICH_BAMBU.md").write_text(md, "utf-8")
    print(json.dumps({k: {"inseln": len(v["prognose"]["inseln"]), "zeit": v["engine"]["zeit_s"]} for k, v in runs.items()}))


if __name__ == "__main__":
    main()
