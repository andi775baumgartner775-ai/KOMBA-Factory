"""F-07/F-08/F-09: 3MF und Stückliste, unabhängig zurückgelesen; 3MF von Bambu Studio real gelesen."""
import json
import zipfile

import pytest

from cadwb.fab import bambu
from cadwb.geometry.threemf import read_bom, verify_3mf


def test_export_3mf_and_bom_roundtrip(make_project):
    p = make_project("enclosure", "Export Gehäuse äöü")
    res = p.export(None, ["stl", "step", "3mf", "bom"], False, True)
    man = res["manifest"]
    out = p.root / "exports" / man["dir"]
    t = man["threemf"]
    assert t["ok"] and t["unit"] == "millimeter" and t["items"] == 2
    names = {o["id"]: o for o in t["objects"]}
    assert set(names) == {"case", "lid"}
    # Gehäuse in Drucklage 80 × 50 × 25 mm (Toleranz der Vernetzung)
    assert names["case"]["bbox"]["size"] == pytest.approx([80, 50, 25], abs=0.06)
    assert all(o["closed"] for o in t["objects"])
    # Unabhängig: Datei erneut lesen, gleiche Ergebnisse; Archiv deterministisch
    again = verify_3mf(out / "teile.3mf")
    assert [o["triangles"] for o in again["objects"]] == [o["triangles"] for o in t["objects"]]
    with zipfile.ZipFile(out / "teile.3mf") as z:
        assert sorted(z.namelist()) == ["3D/3dmodel.model", "[Content_Types].xml", "_rels/.rels"]
        assert all(i.date_time == (2026, 1, 1, 0, 0, 0) for i in z.infolist())
    rows = read_bom(out / "stueckliste.csv")
    assert [r["Teil-ID"] for r in rows] == ["case", "lid"] and rows[0]["Fertigung"] == "3D-Druck"
    assert rows[0]["Abmessungen Drucklage [mm]"].startswith("80,00 × 50,00 × 25,00")
    assert (out / "stueckliste.csv").read_bytes().startswith(b"\xef\xbb\xbf")
    assert man["bom"]["ok"] and "Keine Bestellung" in man["bom"]["note"]
    assert set(man["files"]) >= {"teile.3mf", "stueckliste.csv", "case.stl", "lid.stl", "assembly.step"}


def test_3mf_reader_rejects_entities(tmp_path):
    f = tmp_path / "boese.3mf"
    with zipfile.ZipFile(f, "w") as z:
        z.writestr("[Content_Types].xml", "<Types/>")
        z.writestr("3D/3dmodel.model", '<?xml version="1.0"?><!DOCTYPE m [<!ENTITY a "aaaa">]><model>&a;</model>')
    from cadwb.core.errors import CadError
    with pytest.raises(CadError):
        verify_3mf(f)


@pytest.mark.skipif(bambu.find_engine() is None, reason="Bambu Studio nicht installiert")
def test_bambu_studio_reads_exported_3mf(make_project, tmp_path):
    p = make_project("enclosure", "Übergabe")
    man = p.export(None, ["3mf"], False, True)["manifest"]
    mf = p.root / "exports" / man["dir"] / "teile.3mf"
    e = bambu.require_engine()
    prof = [bambu.resolve_profile(e, k, n) for k, n in (("machine", "Bambu Lab X2D 0.4 nozzle"),
            ("process", "0.20mm Standard @BBL X2D"), ("filament", "Bambu PLA Basic @BBL X2D 0.4 nozzle"))]
    run = bambu.run_slice(e, tmp_path / "job", [mf], *prof)
    g = bambu.parse_gcode(run["gcode"], prof[2])
    objs = run["result"]["sliced_plates"][0]["objects"]
    assert len(objs) == 2
    dims = sorted((round(o["bbox"]["width"], 3), round(o["bbox"]["depth"], 3), round(o["bbox"]["height"], 3)) for o in objs)
    assert dims == [(80.0, 50.0, 5.0), (80.0, 50.0, 25.0)], dims
    assert sorted(o["name"] for o in objs) == ["Deckel", "Gehäuse"]
    # Gehäuse 25 mm hoch, Deckel 2 + 3 mm Rand = 5 mm: höchster Punkt 25 mm
    assert g["max_z"] == pytest.approx(25.0, abs=0.01)
    (tmp_path / "objs.json").write_text(json.dumps(objs), "utf-8")
