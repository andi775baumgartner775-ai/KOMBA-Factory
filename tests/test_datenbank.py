"""Druckdatenbank: Bauteilbibliothek, Materialien, Drucker aller Engine-Hersteller, Filamente großer Hersteller."""
import json
import time

from cadwb.fab import bambu
from cadwb.fab import datenbank as D
from cadwb.library.catalog import Pack, START_FILE, insert_plan, missing_values, resolved_values
from tests.test_slicing import _svc, _wait, needs_engine, worker  # noqa: F401


def test_bibliothek_gross_gueltig_und_ehrlich():
    pk = Pack.model_validate(json.loads(START_FILE.read_text("utf-8")))
    ids = [i.id for i in pk.items]
    assert len(ids) == len(set(ids)) >= 250
    cats = {i.category for i in pk.items}
    assert {"normteil", "lager", "elektronik", "antrieb", "magnet", "energie", "dichtung", "alltag"} <= cats
    for it in pk.items:
        for k, v in it.values.items():
            assert (v.value is None) == (v.status == "unbekannt"), (it.id, k)   # nichts geschätzt
            assert v.source, (it.id, k)
    m3 = next(i for i in pk.items if i.id == "iso7380_m3")
    plan = insert_plan(m3, "schraube", "l10", None, set(), set())
    assert plan["values"]["dk"]["value"] == 5.7 and plan["values"]["l"]["value"] == 10
    fan = next(i for i in pk.items if i.id == "luefter_40")
    assert [m["key"] for m in missing_values(fan, resolved_values(fan, "t10", None))] == ["loch"]   # Lochdurchmesser messen


def test_materialien_vollstaendig_und_erkennung():
    assert len(D.MATERIALIEN) >= 35
    for k, m in D.MATERIALIEN.items():
        assert m["duese_c"][0] < m["duese_c"][1] and m["bett_c"][0] <= m["bett_c"][1], k
        assert m["kammer"] in ("nein", "empfohlen", "nötig", "beheizt") and m["quelle"]
    cases = {("PLA", "Bambu PLA Matte"): "PLA-MATT", ("PLA+", None): "PLA+", ("PETG", None): "PETG", ("PA6-CF", None): "PA-CF",
             ("TPU", "Bambu TPU 85A"): "TPU-85A", ("PC", None): "PC", ("Generic PA", None): "PA", ("PCTG", None): "PCTG",
             ("PET-CF", None): "PET-CF", ("PPS-CF", None): "PPS-CF", ("ASA", None): "ASA", ("EVA", None): None}
    for (t, n), want in cases.items():
        assert D.material_key(t, n) == want, (t, n)


def test_drucker_material_kombination():
    k1 = D.drucker_fuer_maschine("Creality K1 0.4 nozzle")
    a1 = D.drucker_fuer_maschine("Bambu Lab A1 0.4 nozzle")
    assert k1["gehaeuse"] == "geschlossen" and a1["gehaeuse"] == "offen"
    assert any(x["level"] == "warnung" for x in D.pruefe_kombination(a1, "ABS"))           # ABS offen: Verzug
    assert not [x for x in D.pruefe_kombination(k1, "ABS") if x["level"] != "hinweis"]
    assert any(x["level"] == "fehler" for x in D.pruefe_kombination(a1, "PEEK"))
    assert any("gehärtete Düse" in x["text"] for x in D.pruefe_kombination(k1, "PA-CF"))


@needs_engine
def test_alle_hersteller_und_filament_ableiten_mit_echter_schichtberechnung(tmp_path, worker):
    e = bambu.find_engine()
    pre = bambu.list_presets(e)
    t0 = time.time()
    assert bambu.list_presets(e) == pre and time.time() - t0 < 1.0                          # zwischengespeichert
    vendors = {m["vendor"] for m in pre["machine"]}
    assert {"BBL", "Prusa", "Creality", "Elegoo", "Anycubic", "Qidi", "Voron"} <= vendors
    fl = D.filament_liste(pre)
    brands = {f["hersteller"] for f in fl}
    assert {"Prusament", "Extrudr", "Polymaker", "eSUN", "SUNLU", "Elegoo", "Fillamentum", "Fiberlogy", "colorFabb"} <= brands
    assert any(f["herkunft"] == "engine" and f["hersteller"] == "Polymaker" for f in fl)    # live aus der Engine
    st, c = _svc(tmp_path, worker, "plate")
    agent = c.__class__(c.app, base_url=str(c.base_url), headers={"X-CAD-Token": st.cli_token})
    try:
        assert agent.get("/api/datenbank").json()["data"]["filament_hersteller"] >= 25
        m = "Creality K1 0.4 nozzle"
        items = agent.get(f"/api/datenbank/filamente?q=prusament petg&drucker={m}").json()["data"]["items"]
        pet = next(i for i in items if i["id"] == "prusament_petg")
        assert pet["weg"] == "ableiten" and pet["eignung"] == []
        # Agent darf nichts anlegen; der Mensch legt das Profil bewusst an
        assert agent.post("/api/datenbank/filament-uebernehmen", json={"id": "prusament_petg", "machine": m}).status_code == 403
        r = c.post("/api/datenbank/filament-uebernehmen", json={"id": "prusament_petg", "machine": m}).json()
        assert r["ok"], r
        name = r["data"]["name"]
        assert r["data"]["basis"] == "Generic PETG @Creality" and r["data"]["werte"]["nozzle_temperature"] == ["240"]
        prof = bambu.resolve_profile(e, "filament", name)
        assert prof.data["nozzle_temperature"] == ["240"] and prof.data["filament_vendor"] == ["Prusament"]
        # echter Druckauftrag mit Fremddrucker und abgeleitetem Filament
        proc = next(p["name"] for p in pre["process"] if m in p.get("compatible_printers", []) and "0.20" in p["name"])
        f = c.post("/api/fertigung", json={"machine": m, "process": proc, "filament": name}).json()
        assert f["ok"], f
        rules = agent.get("/api/print/rules").json()["data"]
        assert rules["ready"] and rules["material"] == "PETG" and rules["drucker"]["modell"] == "K1"
        assert c.post("/api/slice", json={}).json()["ok"]
        v = _wait(c)
        assert v["status"]["state"] == "fertig", v["status"]
        s = v["result"]["summary"]
        assert s["weight_g"] > 0 and (s.get("model_time_s") or s.get("total_time_s")), s
    finally:
        st.project.close() if st.project else None


def test_durchsicht_materialerkennung_und_listen_ohne_seiteneffekt():
    from cadwb.fab import datenbank as D
    for typ, soll in {"Bambu PLA Palette": "PLA", "PPA-GF": "PPA-CF", "PC/ABS": "PC-ABS", "PC ABS": "PC-ABS", "PETG CF": "PETG-CF",
                      "PA6": "PA", "Generic PA": "PA", "PP": "PP", "PC": "PC", "PA12-CF": "PA-CF"}.items():
        assert D.material_key(typ, typ) == soll, typ
    a = D.filament_liste(None)
    a[0]["eignung"] = "x"
    assert all("eignung" not in f for f in D.filament_liste(None)) and all("eignung" not in f for f in D.FILAMENTE)
    pre = {"machine": [{"name": f"Bambu Lab A1 {n} nozzle", "vendor": "BBL", "nozzle": n} for n in ("0.2", "0.4", "0.6")]
           + [{"name": "Fremd X 0.4 nozzle", "vendor": "BBL", "nozzle": "0.4"}]}
    dl = D.drucker_liste(pre)
    a1 = [d for d in dl if d["modell"] == "A1" and d["hersteller"] == "Bambu Lab"]
    assert len(a1) == 1 and len(a1[0]["engine"]) == 3 and a1[0]["bauraum"]  # Düsenvarianten hängen am Tabelleneintrag
    assert any(d["hersteller"] == "Bambu Lab" and d["modell"] == "Fremd X" for d in dl) and not any(d["hersteller"] == "BBL" for d in dl)
