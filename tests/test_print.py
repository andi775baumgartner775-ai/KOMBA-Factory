

def test_orientation_comparison_goals_conflicts_and_load():
    """E-09: Sechs Lagen nach Zielen, Zielkonflikt offen, Lastrichtung, keine Übernahme durch den Vergleich."""
    from cadwb.geometry.ops import op_orientations
    d = {"schema_version": 1, "units": "mm", "parameters": {}, "parts": [{"id": "w", "label": "Winkel", "features": [
        {"id": "a", "op": "box", "size": [60, 40, 4]}, {"id": "b", "op": "add_box", "size": [4, 40, 30], "at": [56, 0, 0]},
        {"id": "c", "op": "add_box", "size": [30, 40, 4], "at": [30, 0, 26]}]}]}
    lim = {"area": [[0, 0], [256, 0], [256, 256], [0, 256]], "height": 256}
    r = op_orientations(d, "w", 45, lim, "X")
    rows = r["rows"]
    assert len(rows) == 6 and rows[0]["current"] and rows[0]["ueberhang_mm2"] == 1040.0
    assert r["best"]["stuetze"] == [2, 3, 4] and r["best"]["hoehe"] == [0, 1] and r["best"]["auflage"] == [0]
    assert any(set(c["ziele"]) == {"stuetze", "hoehe"} for c in r["conflicts"]) and r["all_goals"] == []
    assert rows[4]["last_quer_zu_schichten"] and not rows[0]["last_quer_zu_schichten"]
    assert d["parts"][0].get("print_pose") is None and r["kind"] == "prognose"
    # zu kleiner Bauraum: hohe Lagen passen nicht und sind nie "beste"
    r2 = op_orientations(d, "w", 45, {"area": [[0, 0], [70, 0], [70, 70], [0, 70]], "height": 35}, None)
    assert not r2["rows"][4]["fits"]["ok"] and 4 not in r2["best"]["stuetze"]
    import pytest
    from cadwb.core.errors import CadError
    with pytest.raises(CadError) as e:
        op_orientations(d, "w", None, lim, None)
    assert e.value.issues[0].code == "PROFILE_MISSING"


def test_print_variants_teardrop_fit_faces_and_split():
    """E-10/D-09: Tropfenbohrung exakt, Druckvariante darf Passfläche nicht ändern, Teilung mit Passstiften."""
    import math
    import pytest
    from cadwb.core.commands import apply_commands, parse_commands
    from cadwb.core.model import parse_model
    from cadwb.core.errors import CadError
    from cadwb.geometry.ops import op_build, op_split_plan
    d = {"schema_version": 1, "units": "mm", "parameters": {}, "parts": [{"id": "p", "label": "P", "features": [
        {"id": "q", "op": "box", "size": [30, 20, 20]},
        {"id": "h", "op": "hole", "diameter": 6, "at": [0, 10, 10], "direction": "+X", "through": True, "teardrop": True, "print_variant": True}]}]}
    b = op_build(d, mesh=False)["parts"]["p"]
    assert b["ok"] and abs(b["metrics"]["volume"] - (12000 - 30 * (math.pi * 9 * 0.75 + 9))) < 1e-3
    with pytest.raises(Exception):
        parse_model({**d, "parts": [{**d["parts"][0], "features": [d["parts"][0]["features"][0],
                     {**d["parts"][0]["features"][1], "teardrop_up": "-X"}]}]})
    # Passfläche Unterseite; Fase als Druckvariante an der Unterkante verändert sie -> Fehler; oben -> erlaubt
    m = parse_model({"schema_version": 1, "units": "mm", "parameters": {}, "parts": [{"id": "p", "label": "P", "features": [
        {"id": "q", "op": "box", "size": [30, 20, 10]}]}]})
    m = apply_commands(m, parse_commands([{"op": "update_part", "id": "p", "fit_faces": [{"normal": "-Z", "at": "min"}]}]))
    bad = apply_commands(m, parse_commands([{"op": "add_feature", "part": "p", "feature": {"id": "f", "op": "chamfer", "size": 0.4,
                         "print_variant": True, "edges": {"parallel": "X", "at": {"y": "min", "z": "min"}}}}]))
    r = op_build(bad.model_dump(mode="json", exclude_none=True), mesh=False)["parts"]["p"]
    assert not r["ok"] and r["errors"][0]["code"] == "FIT_FACE_CHANGED" and "f" in r["errors"][0]["ids"]
    good = apply_commands(m, parse_commands([{"op": "add_feature", "part": "p", "feature": {"id": "f", "op": "chamfer", "size": 0.4,
                          "print_variant": True, "edges": {"parallel": "X", "at": {"y": "min", "z": "max"}}}}]))
    assert op_build(good.model_dump(mode="json", exclude_none=True), mesh=False)["parts"]["p"]["ok"]
    # ohne Druckvariante keine Prüfung (normale Konstruktion darf Flächen ändern)
    plain = apply_commands(m, parse_commands([{"op": "add_feature", "part": "p", "feature": {"id": "f", "op": "chamfer", "size": 0.4,
                           "edges": {"parallel": "X", "at": {"y": "min", "z": "min"}}}}]))
    assert op_build(plain.model_dump(mode="json", exclude_none=True), mesh=False)["parts"]["p"]["ok"]
    # Teilung: dicke Wand -> 2 Stifte, beide Hälften passen; dünne Wand -> ehrlich keine Stifte
    fr = {"schema_version": 1, "units": "mm", "parameters": {}, "parts": [{"id": "r", "label": "Rahmen", "features": [
        {"id": "q", "op": "box", "size": [300, 40, 20]}, {"id": "s", "op": "shell", "thickness": 8, "open": [{"normal": "+Z", "at": "max"}]}]}]}
    lim = {"area": [[0, 0], [256, 0], [256, 256], [0, 256]], "height": 256}
    sp = op_split_plan(fr, "r", "X", None, pin_d=3, limits=lim)
    assert sp["at"] == 150 and len(sp["pins"]) == 2 and all(h["fits_some_orientation"] for h in sp["halves"])
    assert [h["size"][0] for h in sp["halves"]] == [150.0, 150.0]
    m2 = apply_commands(parse_model(fr), parse_commands(sp["commands"]))
    bb = op_build(m2.model_dump(mode="json", exclude_none=True), mesh=False)["parts"]
    ops_b = [f.op for f in m2.part("r_b").features]
    assert bb["r"]["ok"] and bb["r_b"]["ok"] and ops_b == ["box", "shell", "cut_box", "hole", "hole"], ops_b
    assert abs(bb["r"]["metrics"]["volume"] + bb["r_b"]["metrics"]["volume"] + 2 * 2 * math.pi * (3.15 / 2) ** 2 * 6
               - op_build(fr, mesh=False)["parts"]["r"]["metrics"]["volume"]) < 0.5
    fr["parts"][0]["features"][1]["thickness"] = 3
    thin = op_split_plan(fr, "r", "X", None, limits=lim)
    assert thin["pins"] == [] and thin["warnings"]
    with pytest.raises(CadError):
        op_split_plan(fr, "r", "X", 3.0)


def test_islands_layer_assignment_and_ambiguity():
    """Leitfall 1: frei beginnende Schicht exakt, Schichtnummer aus Profil/Engine, Zuordnung nie erfunden."""
    from cadwb.geometry.ops import op_islands
    base = [{"id": "p", "op": "box", "size": [40, 20, 2]}, {"id": "s", "op": "add_box", "size": [4, 4, 14], "at": [2, 2, 0]},
            {"id": "a", "op": "add_box", "size": [20, 4, 2], "at": [2, 2, 12]}]  # Ausleger an Säule: keine Insel
    d = {"schema_version": 1, "units": "mm", "parameters": {}, "parts": [{"id": "k", "label": "K", "features": base + [
        {"id": "n", "op": "add_box", "size": [3, 3, 4], "at": [15, 3, 8]}]}]}  # hängt am Ausleger
    r = op_islands(d, None, 0.2, 0.2)["findings"]
    assert len(r) == 1 and r[0]["z"] == 8 and r[0]["layer"] == 41 and r[0]["area_mm2"] == 9.0
    assert r[0]["features"] == ["n"] and r[0]["assignment"] == "eindeutig"
    assert op_islands(d, [0.2 * (i + 1) for i in range(100)], None, None)["findings"][0]["layer"] == 41
    assert op_islands(d, None, None, None)["findings"][0]["layer"] is None
    # zwei überlappende Schritte an der Stelle -> mehrdeutig, beide Kandidaten
    d["parts"][0]["features"].append({"id": "n2", "op": "add_box", "size": [2, 2, 4], "at": [15.5, 3.5, 8]})
    r2 = op_islands(d, None, 0.2, 0.2)["findings"]
    assert len(r2) == 1 and set(r2[0]["features"]) == {"n", "n2"} and r2[0]["assignment"] == "mehrdeutig"
    # in anderer Drucklage (auf dem Kopf) liegt die Nase oben: keine Insel mehr an dieser Stelle
    d["parts"][0]["print_pose"] = {"rotation": [180, 0, 0]}
    assert all(f["z"] != 8 for f in op_islands(d, None, 0.2, 0.2)["findings"])
