"""Vision §2–§4: Lösungsbibliothek, Funktionssuche, Werkzeuge der KI (Selbsttest, Freigabe), Nachweise, Bewegungsweg."""
from __future__ import annotations

import copy
import json
from pathlib import Path

import pytest

from cadwb.core.errors import CadError
from cadwb.loesungen.bibliothek import EINGEBAUT_DIR, Bibliothek, _fall, bewerten, einsatz_modell, selbsttest
from cadwb.loesungen.rezept import aufloesen, formel, parse_rezept, teil_zustand

REZEPTE = sorted(p.stem for p in EINGEBAUT_DIR.glob("*.json") if not p.name.startswith("_"))


@pytest.fixture()
def bib(tmp_path):
    return Bibliothek(tmp_path / "loesungen.sqlite")


def rezept(id_: str) -> dict:
    return json.loads((EINGEBAUT_DIR / f"{id_}.json").read_text(encoding="utf-8"))


def werkzeug(**kw) -> dict:
    """Kleines Werkzeug, wie es ein Agent vorschlagen würde: Kabelschelle (Bügel mit zwei Schraubenlöchern)."""
    r = {
        "format": "komba-loesung", "id": "kabelschelle", "version": 1, "name": "Kabelschelle", "kategorie": "befestigung",
        "beschreibung": "Bügel für ein Kabel oder Rohr mit zwei Schraubenlöchern.", "funktionen": ["Kabel an der Wand befestigen"],
        "stichworte": ["kabel", "schelle", "rohr"],
        "eingaben": {"d": {"label": "Kabeldurchmesser", "standard": 6, "min": 2, "max": 20},
                     "wand": {"label": "Wandstärke", "art": "wall", "standard": 2, "min": 1.2, "max": 4}},
        "berechnet": {"b": "d + 2*wand", "l": "d + 2*wand + 16"},
        "bedingungen": [{"expr": "{p}d - {p}wand", "min": 0.5, "meldung": "Wand zu dick für dieses Kabel"}],
        "befehle": [{"op": "add_part", "part": {"id": "{p}schelle", "label": "Schelle", "features": [
            {"id": "fuss", "op": "box", "size": ["=l", 8, "=wand"], "at": ["=x - l/2", "=y - 4", "=z"]},
            {"id": "buegel", "op": "add_box", "size": ["=b", 8, "=d + wand"], "at": ["=x - b/2", "=y - 4", "=z"]},
            {"id": "kanal", "op": "cut_cylinder", "diameter": "=d", "height": 8, "axis": "Y", "at": ["=x", "=y - 4", "=z + d/2"]},
            {"id": "loch1", "op": "hole", "diameter": 3.4, "at": ["=x - l/2 + 4", "=y", "=z + wand"], "direction": "-Z", "through": True},
            {"id": "loch2", "op": "hole", "diameter": 3.4, "at": ["=x + l/2 - 4", "=y", "=z + wand"], "direction": "-Z", "through": True}]}}],
        "pruefungen": [{"id": "{p}breite", "type": "mass", "teil": "{p}schelle", "was": "x", "min": "=l - 0.01", "max": "=l + 0.01"}],
        "testfaelle": [{"name": "dünnes Kabel", "eingaben": {"d": 3, "wand": 1.2}},
                       {"name": "zu dicke Wand", "eingaben": {"d": 2, "wand": 4}, "erwartet": "ungueltig", "meldung_enthaelt": "Wand zu dick"}],
        "doku": "Kabeldurchmesser und Wandstärke wählen.",
    }
    r.update(kw)
    return r


# ---------------------------------------------------------------- Format und Formeln

def test_formel_is_safe_and_uses_degrees():
    assert formel("sin(30) * 2", {}) == pytest.approx(1.0)
    assert formel("a + b if a > 1 else 0", {"a": 2, "b": 3}) == 5
    for bad in ("__import__('os')", "a.b", "[1]", "x(1)", "2 ** 99", "open('f')", "lambda: 1"):
        with pytest.raises(CadError):
            formel(bad, {"a": 1})
    with pytest.raises(CadError):
        formel("1/0", {})


def test_rezept_validation_rejects_unknown_fields_and_bad_ranges():
    with pytest.raises(CadError):
        parse_rezept({**werkzeug(), "code": "import os"})
    bad = werkzeug()
    bad["eingaben"]["d"]["standard"] = 50
    with pytest.raises(CadError):
        parse_rezept(bad)
    bad = werkzeug()
    bad["testfaelle"][0]["eingaben"] = {"unbekannt": 1}
    with pytest.raises(CadError):
        parse_rezept(bad)


@pytest.mark.parametrize("rid", REZEPTE)
def test_eingebaute_rezepte_bauen_und_bestehen_ihre_testfaelle(rid, engine):
    """Jede eingebaute Lösung: Standard und alle Testfälle bauen bzw. werden mit der erwarteten Meldung abgewiesen."""
    r = parse_rezept(rezept(rid))
    assert r.doku and r.pruefungen and r.grenzen.fehlerbilder and r.grenzen.montage
    assert any(t.erwartet == "gueltig" for t in r.testfaelle) and any(t.erwartet == "ungueltig" for t in r.testfaelle)
    for f in [{"eingaben": {}, "erwartet": "gueltig", "meldung_enthaelt": None}] + [t.model_dump() for t in r.testfaelle]:
        res = _fall(r, f["eingaben"], engine.call, gruendlich=False)
        if f["erwartet"] == "gueltig":
            assert res["gueltig"], (rid, f, res["meldung"])
            assert res["tests"] and all(t["status"] == "pass" for t in res["tests"]), (rid, f, res["tests"])
        else:
            assert not res["gueltig"] and f["meldung_enthaelt"].lower() in res["meldung"].lower(), (rid, f, res["meldung"])


def test_aufloesen_prefixes_parameters_and_records_origin(engine):
    from cadwb.core.model import parse_model
    r = parse_rezept(rezept("scharnier_offenhalter"))
    m0 = parse_model({"schema_version": 1, "units": "mm"})
    res = aufloesen(r, {"winkel": 120}, m0, at=(10, 0, 5))
    assert res["praefix"] == "so1_"
    adds = [c for c in res["commands"] if c["op"] == "add_parameter"]
    assert {c["id"] for c in adds} >= {"so1_winkel", "so1_spiel"} and all(c["parameter"]["locked"] for c in adds)
    parts = [c["part"] for c in res["commands"] if c["op"] == "add_part"]
    assert all(p["quelle"]["loesung"] == "scharnier_offenhalter" and p["quelle"]["hash"] == r.hash for p in parts)
    joint = next(c["item"] for c in res["commands"] if c.get("kind") == "joint")
    assert joint["max"] == 120 and joint["origin"] == [10, 0, 5]
    assert res["requirements"] and all(q["op"] == "set_requirement" for q in res["requirements"])
    # zweiter Einsatz bekommt ein freies Präfix
    m, _ = einsatz_modell(r, {}, m0)
    assert aufloesen(r, {}, m)["praefix"] == "so2_"
    with pytest.raises(CadError, match="Einsatzgrenzen"):
        aufloesen(r, {"winkel": 60}, m0)
    assert all("locked" not in c["parameter"] for c in aufloesen(r, {}, m0, sperren=False)["commands"] if c["op"] == "add_parameter")


# ---------------------------------------------------------------- Suche nach Funktion

def test_funktionssuche_findet_offenhalter_und_belegt_winkel_vor(bib):
    hits = bib.suche("Deckel bei 110 Grad offen halten")
    assert hits[0]["id"] == "scharnier_offenhalter" and hits[0]["vorbelegung"] == {"winkel": 110.0}
    assert hits[0]["treffer"]["erfuellt"][0]["bereich"].startswith("95")
    low = bib.suche("Deckel bei 80 Grad offen halten")
    assert low[0]["id"] == "scharnier_offenhalter" and low[0]["treffer"]["verfehlt"] and not low[0]["vorbelegung"]
    assert low[0]["treffer"]["score"] < hits[0]["treffer"]["score"]
    assert bib.suche("Zahnräder Übersetzung")[0]["id"] == "stirnradpaar"
    assert bib.suche("Kugellager 608 Welle lagern")[0]["id"] == "lageraufnahme"
    assert bib.suche("Schlitten linear verschieben")[0]["id"] == "schiebefuehrung"
    assert bib.suche("Platine befestigen")[0]["id"] == "platinenhalter"
    assert bib.suche("Deckel einrasten ohne Schrauben")[0]["id"] == "schnappverschluss"
    assert bib.suche("Quantencomputer") == []
    assert len(bib.suche("")) == len(REZEPTE)


def test_bewerten_beachtet_einheiten():
    r = parse_rezept(rezept("scharnier_offenhalter"))
    assert bewerten(r, "Klappe 120 mm breit")["erfuellt"][0]["groesse"] == "Scharnierlänge"
    assert bewerten(r, "Klappe 120°")["erfuellt"][0]["groesse"] == "Öffnungswinkel"


# ---------------------------------------------------------------- Werkzeuge der KI

def test_werkzeug_vorschlag_selbsttest_und_freigabe(bib, engine):
    v = bib.vorschlagen(werkzeug(), "agent", engine.call)
    assert v["status"] == "vorgeschlagen" and v["autor"] == "agent" and v["vorschau_png"]
    st = v["selbsttest"]
    assert st["bestanden"] and [f["bestanden"] for f in st["faelle"]] == [True, True, True]
    assert "kabelschelle" not in {x["id"] for x in bib.suche("")}          # noch nicht verfügbar
    with pytest.raises(CadError, match="neu laden"):
        bib.entscheiden("kabelschelle", 1, "0" * 16, True)
    ok = bib.entscheiden("kabelschelle", 1, v["hash"], True)
    assert ok["status"] == "freigegeben"
    assert bib.suche("Kabel an der Wand")[0]["id"] == "kabelschelle"
    assert bib.nachweis_stand("kabelschelle", v["hash"])["stufe"] == "digital"
    # Versionen sind unveränderlich
    with pytest.raises(CadError, match="unveränderlich"):
        bib.vorschlagen(werkzeug(name="Kabelschelle neu"), "agent", engine.call)
    with pytest.raises(CadError, match="schon"):
        bib.entscheiden("kabelschelle", 1, v["hash"], False)
    # eingebaute Lösungen kann ein Agent nicht überschreiben
    with pytest.raises(CadError, match="eingebaut"):
        bib.vorschlagen({**rezept("schiebefuehrung"), "name": "anders"}, "agent", engine.call)


def test_werkzeug_ohne_ungueltigen_testfall_ist_nicht_freigebbar(bib, engine):
    w = werkzeug(id="schelle_ohne_tests", testfaelle=[{"name": "dünn", "eingaben": {"d": 3}}])
    v = bib.vorschlagen(w, "agent", engine.call)
    assert not v["selbsttest"]["bestanden"] and any("ungültiger" in x for x in v["selbsttest"]["maengel"])
    with pytest.raises(CadError, match="Selbsttest"):
        bib.entscheiden("schelle_ohne_tests", 1, v["hash"], True)
    assert bib.entscheiden("schelle_ohne_tests", 1, v["hash"], False)["status"] == "abgelehnt"


def test_werkzeug_mit_falschem_testfall_faellt_durch(bib, engine):
    w = werkzeug(id="schelle_falsch")
    w["testfaelle"][1]["meldung_enthaelt"] = "etwas ganz anderes"
    v = bib.vorschlagen(w, "agent", engine.call)
    assert not v["selbsttest"]["bestanden"] and not v["selbsttest"]["faelle"][2]["bestanden"]


def test_selbsttest_belegt_bewegung_lueckenlos(engine):
    r = parse_rezept(rezept("scharnier_offenhalter"))
    t = selbsttest(r, engine.call, bild=False)
    assert t["bestanden"] and t["bewegung_geprueft"], t
    weg = [w for f in t["faelle"] for w in f.get("weg", [])]
    assert weg and all(w["lueckenlos"] for w in weg)


# ---------------------------------------------------------------- Nachweise

def test_nachweise_an_version_gebunden_fehlschlaege_bleiben(bib, engine):
    from cadwb.core.model import dump_model, parse_model
    r = parse_rezept(rezept("platinenhalter"))
    m, _ = einsatz_modell(r, {})
    bed = {"maschine": "Bambu A1", "material": "PETG"}
    with pytest.raises(CadError, match="Fehlerbild"):
        bib.nachweis_melden(m, "p1_halter", {"stufe": "gedruckt", "ergebnis": "fehlgeschlagen"}, "P", "r1")
    bib.nachweis_melden(m, "p1_halter", {"stufe": "gedruckt", "ergebnis": "fehlgeschlagen", "fehlerbild": "Bolzen gerissen",
                                         "bedingungen": bed}, "P", "r1")
    bib.nachweis_melden(m, "p1_halter", {"stufe": "gedruckt", "ergebnis": "bestanden", "bedingungen": bed,
                                         "messwerte": [{"versuch": "Halt", "wert": 4}]}, "P", "r1")
    st = bib.nachweis_stand("platinenhalter", r.hash)
    assert st["stufe"] == "gedruckt" and st["fehlgeschlagen"] == 1 and st["fehlerbilder"] == ["Bolzen gerissen"]
    assert st["bedingungen"] == ["Bambu A1 / PETG"]
    with pytest.raises(CadError, match="Zyklen"):
        bib.nachweis_melden(m, "p1_halter", {"stufe": "dauertest", "ergebnis": "bestanden"}, "P", "r1")
    # Teil im Projekt verändert: Nachweis gilt nur für die Variante
    d = dump_model(m)
    part = next(p for p in d["parts"] if p["id"] == "p1_halter")
    part["features"][0]["size"][2] = 5
    m2 = parse_model(d)
    assert teil_zustand(m2, m2.part("p1_halter")) == "verändert"
    res = bib.nachweis_melden(m2, "p1_halter", {"stufe": "dauertest", "ergebnis": "bestanden", "zyklen": 100}, "P", "r2")
    assert res["variante"] and bib.nachweis_stand("platinenhalter", r.hash)["stufe"] == "gedruckt"
    # Eingabeparameter geändert zählt ebenfalls als Variante
    d = dump_model(m)
    d["parameters"]["p1_hoehe"]["value"] = 9
    m3 = parse_model(d)
    assert teil_zustand(m3, m3.part("p1_halter")) == "verändert"
    # neue Version erbt keine Nachweise
    assert bib.nachweis_stand("platinenhalter", "f" * 16)["stufe"] is None
    assert len(bib.nachweise("platinenhalter")) == 3          # nichts gelöscht


def test_erfahrungswert_aus_spieltest_reihe(tmp_path, monkeypatch):
    from cadwb.learning.store import Lernen
    from cadwb.loesungen.bibliothek import erfahrungswerte
    lern = Lernen(tmp_path / "lernen.sqlite")
    monkeypatch.setattr(Lernen, "default", classmethod(lambda cls: lern))
    ctx = {"maschine": "Bambu A1", "duese": "0.4", "profil": "0.20mm Standard", "material": "PLA Basic"}
    lern.save({"name": "Spiel", "art": "passung", **ctx, "messungen": [
        {"soll": 0.1, "ergebnis": "klemmt", "anzahl": 2}, {"soll": 0.2, "ergebnis": "passt", "anzahl": 3}, {"soll": 0.3, "ergebnis": "locker"}]})
    r = parse_rezept(rezept("scharnier_offenhalter"))
    e = erfahrungswerte(r, {"maschine": "Bambu A1", "material": "PLA Basic"})
    assert e["spiel"]["wert"] == 0.2 and "Bambu A1" in e["spiel"]["text"]
    assert erfahrungswerte(r, {"maschine": "Prusa MK4", "material": "PLA Basic"}) == {}
