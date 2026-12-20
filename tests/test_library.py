"""Etappe C: Bibliothek, Bestand, Stückliste, Motortausch über Schnittstellen, Import STEP/STL/3MF/DXF."""
from __future__ import annotations

import base64
import io
import math
import struct
import warnings
import zipfile

import pytest

from cadwb.core.commands import apply_commands, parse_commands
from cadwb.core.errors import CadError
from cadwb.core.model import dump_model, parse_model
from cadwb.geometry.ops import op_build
from cadwb.library.catalog import Library, insert_plan, swap_plan


@pytest.fixture()
def lib(tmp_path):
    return Library(tmp_path / "bib.sqlite")


def empty():
    return parse_model({"schema_version": 1, "units": "mm", "parameters": {}, "parts": []})


def insert(m, lib, item, pid, variant=None, measured=None):
    plan = insert_plan(lib.get(item), pid, variant, measured, set(m.parameters), {p.id for p in m.parts})
    return apply_commands(m, parse_commands(plan["commands"])), plan


# ---------------------------------------------------------------- C-01, C-02, C-07

def test_start_data_searchable_with_source_license_and_status(lib):
    cats = {i["category"] for i in lib.search()}
    assert cats == {"normteil", "elektronik", "antrieb", "lager", "verbinder", "mechanismus"}
    assert [i["id"] for i in lib.search("608")] == ["lager_608"]
    assert {i["id"] for i in lib.search("m3 schraube")} == {"iso4762_m3"}
    assert lib.search(category="antrieb") and all(i["category"] == "antrieb" for i in lib.search(category="antrieb"))
    for it in (lib.get(x["id"]) for x in lib.search()):
        assert it.source and it.license and it.version
        for k, v in it.values.items():
            assert v.status in ("bestätigt", "unbekannt") and v.source, (it.id, k)
            assert (v.value is None) == (v.status == "unbekannt"), (it.id, k)


def test_unknown_manufacturer_values_are_never_invented(lib):
    nema = lib.get("nema17")
    assert nema.values["laenge"].status == "unbekannt" and nema.values["laenge"].value is None
    with pytest.raises(CadError) as e:
        insert(empty(), lib, "nema17", "motor")
    msgs = " ".join(i.message for i in e.value.issues)
    assert "laenge" in msgs and "welle_l" in msgs and all(i.code == "VALUE_UNKNOWN" for i in e.value.issues)
    m, plan = insert(empty(), lib, "nema17", "motor", measured={"laenge": 40, "welle_l": 24})
    assert plan["values"]["laenge"]["status"] == "gemessen" and plan["values"]["lochabstand"]["status"] == "bestätigt"
    assert m.part("motor").library.measured == ["laenge", "welle_l"]
    assert "gemessen" in m.parameters["motor_laenge"].label


# ---------------------------------------------------------------- C-03 Befestigungsbild, Freiräume, vereinfachte Geometrie

def test_inserted_parts_build_with_exact_simplified_geometry(lib):
    m, _ = insert(empty(), lib, "iso4762_m3", "schraube", "l12")
    m, _ = insert(m, lib, "lager_608", "lager")
    m, plan = insert(m, lib, "nema17", "motor", measured={"laenge": 40, "welle_l": 24})
    b = op_build(dump_model(m), mesh=False)
    assert b["parts"]["schraube"]["metrics"]["volume"] == pytest.approx(math.pi / 4 * (5.5 ** 2 * 3 + 3 ** 2 * 12))
    assert b["parts"]["lager"]["metrics"]["volume"] == pytest.approx(math.pi / 4 * (22 ** 2 - 8 ** 2) * 7)
    mb = b["parts"]["motor"]["metrics"]["bbox"]
    assert mb["size"] == pytest.approx([42.3, 42.3, 66.0])
    flansch = next(i for i in plan["interfaces"] if i["name"] == "flansch")
    assert flansch["parameters"] == ["motor_lochabstand", "motor_loch", "motor_bund_d"]
    assert lib.get("iso4762_m3").clearances["kopf_freiraum_d"] == 6.5
    with pytest.raises(CadError):
        insert(m, lib, "iso4762_m3", "schraube", "l12")  # ID vergeben
    with pytest.raises(CadError):
        insert(m, lib, "iso4762_m3", "s2", "l999")  # Variante unbekannt


# ---------------------------------------------------------------- C-04, C-05 Bestand und Stückliste

def test_inventory_and_bom_buy_existing_missing(lib, tmp_path):
    from cadwb.geometry.ops import op_export
    lib.set_stock("iso4762_m3", "l12", "Kiste A", 3)
    lib.set_stock("iso4762_m3", "l12", "Kiste B", 1)
    lib.set_stock("lager_608", "", "Regal", 1)
    assert lib.stock() == {"iso4762_m3|l12": 4, "lager_608|": 1}
    with pytest.raises(CadError):
        lib.set_stock("iso4762_m3", "l12", "", -1)
    with pytest.raises(CadError):
        lib.set_stock("gibtsnicht", "", "", 1)
    m, _ = insert(empty(), lib, "iso4762_m3", "schraube", "l12")
    m, _ = insert(m, lib, "lager_608", "lager")
    d = dump_model(m)
    d["parts"].append({"id": "halter", "label": "Halter", "features": [{"id": "b", "op": "box", "size": [30, 30, 5], "at": [0, 0, 40]}]})
    d["assembly"] = {"instances": [{"id": f"schraube_{i}", "part": "schraube", "pose": {"translation": [i * 10, 0, 0]}} for i in range(2, 6)] +
                                 [{"id": "lager_2", "part": "lager", "pose": {"translation": [50, 50, 0]}}]}
    res = op_export(d, str(tmp_path / "out"), None, ["bom"], stock=lib.stock())
    from cadwb.geometry.threemf import read_bom
    rows = {r["Teil-ID"]: r for r in read_bom(tmp_path / "out" / "stueckliste.csv")}
    assert rows["schraube"]["Rolle"] == "Kaufteil" and rows["schraube"]["Anzahl"] == "5"
    assert "fehlt 1" in rows["schraube"]["Fertigung"] and "Bestand 4" in rows["schraube"]["Fertigung"]
    assert rows["lager"]["Anzahl"] == "2" and "fehlt 1" in rows["lager"]["Fertigung"]
    assert rows["halter"]["Rolle"] == "Druckteil"
    assert "Keine Bestellung" in res["manifest"]["bom"]["note"]


# ---------------------------------------------------------------- C-06 Importwege, bewusster Versionswechsel

def test_pack_import_requires_deliberate_version_change(lib):
    it = lib.get("lager_608").model_dump()
    it["version"] = "2"
    it["values"]["b"]["source"] = "neuer Stand"
    r = lib.import_pack({"format": "komba-bibliothek", "version": "x", "items": [it]})
    assert r["skipped"] == [{"id": "lager_608", "installed": "1", "offered": "2"}] and lib.get("lager_608").version == "1"
    r = lib.import_pack({"format": "komba-bibliothek", "version": "x", "items": [it]}, allow_update=True)
    assert r["updated"] == [{"id": "lager_608", "from": "1", "to": "2"}] and lib.get("lager_608").version == "2"
    lib.seed()  # Startdaten überschreiben bewussten Stand nicht
    assert lib.get("lager_608").version == "2"
    with pytest.raises(CadError):
        lib.import_pack({"format": "falsch", "items": []})
    own = {"id": "mein_halter", "category": "eigene", "name": "Mein Halter", "version": "1", "source": "selbst gemessen",
           "license": "eigen", "template": "box", "values": {"x": {"value": 10, "status": "gemessen"}, "y": {"value": 5, "status": "gemessen"},
                                                              "z": {"value": 2, "status": "gemessen"}}}
    assert lib.save_own(own).id == "mein_halter"
    with pytest.raises(CadError):
        lib.save_own(own | {"id": "lager_608"})


# ---------------------------------------------------------------- C-12 Leitfall 2: Motortausch über Schnittstellen

def test_motor_swap_via_named_interfaces(lib):
    m, _ = insert(empty(), lib, "nema17", "motor", measured={"laenge": 40, "welle_l": 24})
    d = dump_model(m)
    R = lambda k: {"ref": f"motor_{k}"}  # noqa: E731
    half = lambda e: {"div": [e, 2]}  # noqa: E731
    d["parts"].append({"id": "halter", "label": "Motorhalter", "features": [
        {"id": "platte", "op": "box", "size": [70, 70, 5], "at": [-35, -35, 0]},
        {"id": "zentrierung", "op": "hole", "diameter": {"add": [R("bund_d"), 0.4]}, "at": [0, 0, 5], "through": True},
        {"id": "l1", "op": "hole", "diameter": 3.4, "at": [half(R("lochabstand")), half(R("lochabstand")), 5], "through": True},
        {"id": "l2", "op": "pattern", "features": ["l1"], "kind": "circular", "count": 4, "axis": "Z"}]})
    d["parts"].append({"id": "deckel", "label": "Deckel", "features": [{"id": "b", "op": "box", "size": [10, 10, 2], "at": [100, 0, 0]}]})
    m = parse_model(d)
    plan = swap_plan(m, "motor", lib.get("nema23"), None, {"loch": 5.0, "bund_h": 1.6, "laenge": 56, "welle_l": 21})
    assert [a["part"] for a in plan["affected"]] == ["halter"]
    assert set(plan["affected"][0]["via"]) == {"motor_bund_d", "motor_lochabstand"}
    ch = {c["key"]: (c["old"], c["new"]) for c in plan["changes"]}
    assert ch["lochabstand"] == (31.0, 47.14) and ch["flansch"] == (42.3, 56.4)
    assert plan["conflicts"] == [] and plan["commands"][-1]["op"] == "update_part"
    new = apply_commands(m, parse_commands(plan["commands"]))
    assert new.part("motor").library.item == "nema23" and new.parameters["motor_lochabstand"].value == 47.14
    b = op_build(dump_model(new), mesh=False)
    assert b["parts"]["halter"]["ok"] and b["parts"]["motor"]["metrics"]["bbox"]["size"] == pytest.approx([56.4, 56.4, 56 + 1.6 + 21])
    # gesperrter Parameter = Konflikt, keine Befehle
    d2 = dump_model(m)
    d2["parameters"]["motor_lochabstand"]["locked"] = True
    plan2 = swap_plan(parse_model(d2), "motor", lib.get("nema23"), None, {"loch": 5.0, "bund_h": 1.6, "laenge": 56, "welle_l": 21})
    assert plan2["commands"] == [] and "gesperrt" in plan2["conflicts"][0]["reason"]
    # andere Bauform
    with pytest.raises(CadError) as e:
        swap_plan(m, "motor", lib.get("lager_608"), None, None)
    assert e.value.issues[0].code == "INCOMPATIBLE"
    # unbekannte Werte des Zielteils müssen gemessen werden
    with pytest.raises(CadError) as e:
        swap_plan(m, "motor", lib.get("nema23"), None, {"laenge": 56})
    assert {i.code for i in e.value.issues} == {"VALUE_UNKNOWN"}


# ---------------------------------------------------------------- C-08, C-10, C-11 Import

def stl_binary(tris):
    out = bytearray(80) + struct.pack("<I", len(tris))
    for t in tris:
        out += struct.pack("<3f", 0, 0, 0) + b"".join(struct.pack("<3f", *p) for p in t) + b"\0\0"
    return bytes(out)


def cube_tris(s=10.0):
    v = [(0, 0, 0), (s, 0, 0), (s, s, 0), (0, s, 0), (0, 0, s), (s, 0, s), (s, s, s), (0, s, s)]
    f = [(0, 2, 1), (0, 3, 2), (4, 5, 6), (4, 6, 7), (0, 1, 5), (0, 5, 4), (1, 2, 6), (1, 6, 5), (2, 3, 7), (2, 7, 6), (3, 0, 4), (3, 4, 7)]
    return [[v[a], v[b], v[c]] for a, b, c in f]


def test_probe_known_geometry_scaling_hints_and_damaged_sources():
    from cadwb.geometry.importers import probe
    r = probe(stl_binary(cube_tris()), "stl")
    assert r["volume"] == pytest.approx(1000) and r["bbox"]["size"] == pytest.approx([10, 10, 10]) and r["triangles"] == 12
    tiny = probe(stl_binary(cube_tris(0.01)), "stl")
    assert any("Skalierung" in n for n in tiny["notes"])
    ascii_stl = "solid c\n" + "".join("facet normal 0 0 0\nouter loop\n" + "".join(f"vertex {p[0]} {p[1]} {p[2]}\n" for p in t) + "endloop\nendfacet\n" for t in cube_tris()) + "endsolid c\n"
    assert probe(ascii_stl.encode(), "stl")["volume"] == pytest.approx(1000)
    with pytest.raises(CadError) as e:
        probe(stl_binary(cube_tris()[:-1]), "stl")
    assert e.value.issues[0].code == "MESH_OPEN"
    with pytest.raises(CadError) as e:
        probe(b"kaputt" * 20, "stl")
    assert e.value.issues[0].code == "IMPORT_INVALID"
    # 3MF: gültig, Pfad-Angriff, Entity
    from cadwb.geometry.threemf import threemf_bytes
    import numpy as np
    v = np.array([p for t in cube_tris() for p in t], dtype=float)
    t3 = np.arange(len(v)).reshape(-1, 3)
    good = threemf_bytes([{"name": "w", "id": "w", "vertices": v, "triangles": t3}])
    assert probe(good, "3mf")["volume"] == pytest.approx(1000)
    bad = io.BytesIO()
    with zipfile.ZipFile(bad, "w") as z:
        z.writestr("../boese.model", "<model/>")
    with pytest.raises(CadError):
        probe(bad.getvalue(), "3mf")
    ent = io.BytesIO()
    with zipfile.ZipFile(ent, "w") as z:
        z.writestr("3D/3dmodel.model", '<?xml version="1.0"?><!DOCTYPE m [<!ENTITY a "x">]><model/>')
    with pytest.raises(CadError):
        probe(ent.getvalue(), "3mf")
    with pytest.raises(CadError):
        probe(b"ISO-10303-21;kaputt", "step")


def dxf_plate():
    import ezdxf
    doc = ezdxf.new()
    doc.header["$INSUNITS"] = 4
    msp = doc.modelspace()
    msp.add_lwpolyline([(0, 0), (60, 0), (60, 40), (0, 40)], close=True)
    for x, y in ((8, 8), (52, 8), (52, 32), (8, 32)):
        msp.add_circle((x, y), 1.7)
    msp.add_text("Hinweis")
    s = io.StringIO()
    doc.write(s)
    return s.getvalue().encode()


def test_dxf_reconstruction_contour_and_hole_pattern():
    from cadwb.geometry.importers import probe
    r = probe(dxf_plate(), "dxf")
    assert r["hole_patterns"] == [{"diameter": 3.4, "count": 4, "centers": [[8, 8], [52, 8], [52, 32], [8, 32]]}]
    assert r["size"] == pytest.approx([60, 40]) and any("TEXT" in n for n in r["notes"])
    d = {"schema_version": 1, "units": "mm", "parameters": {}, "parts": [
        {"id": "platte", "label": "Platte", "features": [{"id": "k", "op": "extrude", "sketch": r["sketch"], "distance": 3}]}]}
    b = op_build(d, mesh=False)
    assert b["parts"]["platte"]["metrics"]["volume"] == pytest.approx((60 * 40 - 4 * math.pi * 1.7 ** 2) * 3)


def test_service_import_library_and_bom(tmp_path, monkeypatch):
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        from fastapi.testclient import TestClient
    from cadwb.service.app import State, create_app
    from cadwb.service.project import create_project
    from cadwb.service.worker import InProcessEngine
    monkeypatch.setenv("CADWB_DEBUG", "1")
    Library._default = None
    root = create_project(tmp_path / "Import", "empty")
    st = State(InProcessEngine(), 18768)
    st.open_project(root)
    base = "http://127.0.0.1:18768"
    c = TestClient(create_app(st), base_url=base)
    assert c.get(f"/launch?k={st.launch_key}", follow_redirects=False).status_code == 303
    c.headers.update({"X-CAD-UI": "1"})
    agent = TestClient(c.app, base_url=base, headers={"X-CAD-Token": st.cli_token})
    try:
        p = st.project
        data = base64.b64encode(stl_binary(cube_tris())).decode()
        pr = c.post("/api/import/probe", json={"name": "wuerfel.stl", "data": data}).json()
        assert pr["ok"] and pr["data"]["volume"] == pytest.approx(1000)
        r = c.post("/api/import", json={"name": "wuerfel.stl", "data": data, "part": "wuerfel"}).json()
        assert r["ok"], r["errors"]
        assert r["data"]["stored"]["file"] == "imports/wuerfel.stl" and (root / "imports" / "wuerfel.stl").is_file()
        rc = c.post("/api/commands", json={"base_revision": p.revision, "summary": "Import", "commands": r["data"]["commands"]}).json()
        assert rc["ok"], rc["errors"]
        b = c.get("/api/build?quality=preview").json()["data"]
        assert b["parts"]["wuerfel"]["metrics"]["volume"] == pytest.approx(1000)
        # gleiche Datei erneut: wiederverwendet; andere Datei gleichen Namens: neuer Name
        r2 = c.post("/api/import", json={"name": "wuerfel.stl", "data": base64.b64encode(stl_binary(cube_tris(5))).decode(), "part": "w2"}).json()
        assert r2["data"]["stored"]["file"] == "imports/wuerfel (2).stl"
        # Datei manipuliert -> Build meldet IMPORT_CHANGED
        (root / "imports" / "wuerfel.stl").write_bytes(stl_binary(cube_tris(11)))
        from cadwb.geometry import build as gb
        gb._CACHE.clear()
        from cadwb.geometry import ops as go
        go._BUILDS.clear()
        b2 = c.get("/api/build?quality=preview").json()["data"]
        assert not b2["parts"]["wuerfel"]["ok"] and b2["parts"]["wuerfel"]["errors"][0]["code"] == "IMPORT_CHANGED"
        # Sicherheit: falsches Format, Pfad im Namen, Agent
        assert c.post("/api/import", json={"name": "x.exe", "data": data, "part": "x"}).json()["errors"][0]["code"] == "IMPORT_FORMAT"
        assert not c.post("/api/import", json={"name": "../x.stl", "data": data, "part": "x"}).json()["ok"]
        assert agent.post("/api/import", json={"name": "wuerfel.stl", "data": data, "part": "x"}).status_code == 403
        # Bibliothek: Agent liest und plant, Bestand nur UI
        assert agent.get("/api/library", params={"q": "608"}).json()["data"]["items"][0]["id"] == "lager_608"
        plan = agent.post("/api/library/insert", json={"item": "lager_608", "part": "lager"}).json()
        assert plan["ok"] and plan["data"]["commands"][-1]["op"] == "add_part"
        assert agent.post("/api/library/inventory", json={"item": "lager_608", "qty": 2}).status_code == 403
        assert c.post("/api/library/inventory", json={"item": "lager_608", "qty": 2, "location": "Regal"}).json()["ok"]
        miss = c.post("/api/library/insert", json={"item": "nema17", "part": "motor"}).json()
        assert not miss["ok"] and {e["code"] for e in miss["errors"]} == {"VALUE_UNKNOWN"}
    finally:
        st.project.close()
        Library._default = None


def test_step_import_roundtrip_with_scale(tmp_path):
    from build123d import Box, Cylinder, Pos, export_step
    from cadwb.geometry import importers
    from cadwb.geometry.importers import probe, sha256_bytes
    body = Box(20, 10, 5) - Pos(0, 0, 0) * Cylinder(2, 5)
    f = tmp_path / "teil.step"
    export_step(body, str(f))
    b = f.read_bytes()
    r = probe(b, "step")
    assert r["solids"] == 1 and r["volume"] == pytest.approx(1000 - math.pi * 4 * 5, rel=1e-6)
    (tmp_path / "imports").mkdir()
    (tmp_path / "imports" / "teil.step").write_bytes(b)
    importers.set_root(str(tmp_path))
    try:
        d = {"schema_version": 1, "units": "mm", "parameters": {"k": {"value": 2}}, "parts": [{"id": "t", "label": "T", "features": [
            {"id": "i", "op": "import", "file": "imports/teil.step", "sha256": sha256_bytes(b), "format": "step", "scale": {"ref": "k"}},
            {"id": "h", "op": "hole", "diameter": 3, "at": [12, 0, 5], "through": True}]}]}
        out = op_build(d, mesh=False)["parts"]["t"]
        assert out["ok"], out["errors"]
        assert out["metrics"]["volume"] == pytest.approx(8 * (1000 - math.pi * 4 * 5) - math.pi * 2.25 * 10, rel=1e-6)
        d["parts"][0]["features"][0]["file"] = "imports/../model.json"
        with pytest.raises(Exception):
            parse_model(d)
    finally:
        importers.set_root(None)


def test_component_state_is_stored_in_project_and_survives_library_update(lib):
    """ARCH-10: Werte und Version der Komponente stehen im Projekt; ein neuerer Bibliotheksstand ändert es nicht."""
    m, _ = insert(empty(), lib, "lager_608", "lager")
    before = dump_model(m)
    assert m.part("lager").library.version == "1" and m.parameters["lager_da"].value == 22
    it = lib.get("lager_608").model_dump()
    it["version"] = "2"
    it["values"]["da"]["value"] = 23
    lib.import_pack({"format": "komba-bibliothek", "version": "x", "items": [it]}, allow_update=True)
    assert lib.get("lager_608").values["da"].value == 23
    assert dump_model(parse_model(before)) == before  # Projekt unverändert, baut weiter mit 22 mm
    b = op_build(before, mesh=False)
    assert b["parts"]["lager"]["metrics"]["bbox"]["size"][0] == pytest.approx(22)
    # bewusster Wechsel auf den neuen Stand über den Tauschplan zeigt die Änderung
    plan = swap_plan(parse_model(before), "lager", lib.get("lager_608"), None, None)
    assert {c["key"]: (c["old"], c["new"]) for c in plan["changes"]}["da"] == (22, 23)


@pytest.mark.parametrize("extra", [
    {"script": "import os; os.system('calc')"}, {"post_process": "cmd /c del"}, {"command": ["powershell", "-c", "x"]},
    {"template": "python"}, {"template": "shell"}, {"values": {"__import__": {"value": 1, "status": "gemessen"}}},
])
def test_library_pack_with_script_or_shell_content_is_rejected(lib, extra):
    """ARCH-16: Bibliothekseinträge sind reine Daten – Skript-, Befehls- und fremde Vorlagenfelder werden abgewiesen."""
    it = {**lib.get("lager_608").model_dump(), "id": "x_teil"}
    it = {**it, **extra} if "values" not in extra else {**it, "values": {**it["values"], **extra["values"]}}
    with pytest.raises(CadError) as e:
        lib.import_pack({"format": "komba-bibliothek", "version": "x", "items": [it]})
    assert e.value.code == "SCHEMA_INVALID"
    with pytest.raises(CadError):
        lib.get("x_teil")


def test_no_shell_and_no_dynamic_code_paths_in_program():
    """ARCH-16: Prozesse nur an drei festen Stellen mit fester Argumentliste, nie über eine Shell, nie eval/exec."""
    import ast
    from pathlib import Path
    root = Path(__file__).resolve().parent.parent / "cadwb"
    allowed = {("fab", "bambu.py"), ("service", "app.py")}
    seen = set()
    for f in root.rglob("*.py"):
        tree = ast.parse(f.read_text(encoding="utf-8"))
        for n in ast.walk(tree):
            if isinstance(n, ast.Call):
                name = ast.unparse(n.func)
                assert name not in ("eval", "exec", "os.system", "os.popen", "__import__", "compile"), f"{f}: {name}"
                for kw in n.keywords:
                    assert not (kw.arg == "shell" and getattr(kw.value, "value", False)), f"{f}: shell=True"
                if name.startswith("subprocess."):
                    seen.add((f.parent.name, f.name))
                    arg0 = n.args[0] if n.args else None
                    assert isinstance(arg0, (ast.List, ast.Name)), f"{f}: Argumentliste erwartet"
    assert seen <= allowed, seen
