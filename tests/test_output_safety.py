"""0.1.1 Windows-Stabilisierung: sichere Ausgabe (Ziel, Junctions, Pfadlaenge) und STL in Unicode-Pfaden."""
import errno
import hashlib
import os
import subprocess
import sys
from pathlib import Path

import pytest

from cadwb.core.errors import CadError
from cadwb.core.outputs import TESTFIT_FILES, TMP_EXTRA, export_file_names, os_error_to_cad, write_new_bytes
from cadwb.service.project import Project, create_project

UNICODE_NAME = "Gehäuse Prüfung ß ü"


def make_dir_link(link: Path, target: Path) -> None:
    """Windows: Junction (ohne Adminrechte). Sonst: Symlink. Ueberspringt, wenn nicht moeglich."""
    if sys.platform == "win32":
        r = subprocess.run(["cmd", "/c", "mklink", "/J", str(link), str(target)], capture_output=True)
        if r.returncode != 0 or not os.path.lexists(link):
            pytest.skip("Junction konnte nicht angelegt werden")
    else:
        try:
            os.symlink(target, link, target_is_directory=True)
        except OSError:
            pytest.skip("Symlinks nicht verfuegbar")


def remove_dir_link(link: Path) -> None:
    # Junction/Symlink selbst entfernen, nie den Inhalt des Ziels
    if sys.platform == "win32":
        os.rmdir(link)
    else:
        os.unlink(link)


def snapshot(d: Path) -> dict[str, str]:
    out = {}
    for p in sorted(d.rglob("*")):
        rel = str(p.relative_to(d))
        out[rel] = hashlib.sha256(p.read_bytes()).hexdigest() if p.is_file() else "<dir>"
    return out


def no_temp_files(d: Path) -> bool:
    return not any(p.name.startswith(".") and ".tmp" in p.name for p in d.rglob("*"))


# ---------------------------------------------------------------- Teil 2: STL in Unicode-Pfaden

def test_export_and_testfit_unicode_path_match_ascii(tmp_path, engine):
    """Gehaeuse und Spieltest unter Leerzeichen/ae/ue/ss liefern dieselben Dateien wie unter einem ASCII-Pfad."""
    results = {}
    for name in ("ASCII Projekt", UNICODE_NAME):
        p = Project(create_project(tmp_path / name, "enclosure"), engine)
        try:
            man = p.export(None, ["stl", "step"], False, confirm_warnings=False)["manifest"]
            tf = p.testfit()
            d = p.root / "exports" / man["dir"]
            dt = p.root / "exports" / tf["dir"]
            assert sorted(x.name for x in d.iterdir()) == ["assembly.step", "case.stl", "lid.stl", "manifest.json"]
            assert sorted(x.name for x in dt.iterdir()) == sorted(["manifest.json", *TESTFIT_FILES])
            assert no_temp_files(p.root)
            results[name] = (man, tf)
        finally:
            p.close()
    (ma, ta), (mu, tu) = results["ASCII Projekt"], results[UNICODE_NAME]
    for a, u in zip(ma["exported"], mu["exported"]):
        assert a["id"] == u["id"]
        for k in ("triangles", "closed", "oriented", "normals_agree", "bbox", "volume", "ok", "max_size_deviation"):
            assert a["stl"][k] == u["stl"][k], k
        assert u["stl"]["ok"] and u["stl"]["closed"] and u["stl"]["oriented"]
    st = {e["id"]: e["stl"] for e in mu["exported"]}
    assert st["case"]["bbox"]["size"] == pytest.approx([80, 50, 25], abs=1e-3)
    assert st["lid"]["bbox"]["size"] == pytest.approx([80, 50, 5], abs=1e-3)
    assert st["case"]["volume"] == pytest.approx(19592.0, abs=0.5)
    assert st["lid"]["volume"] == pytest.approx(9132.8, abs=0.5)
    assert st["lid"]["bbox"]["min"][2] == pytest.approx(0, abs=1e-6)  # Drucklage auf Z = 0
    assert mu["assembly_step"] == ma["assembly_step"]
    assert mu["assembly_step"]["solids"] == 2 and mu["assembly_step"]["bbox"]["size"][2] == pytest.approx(27, abs=1e-3)
    assert [c["status"] for c in mu["checks"]] == [c["status"] for c in ma["checks"]]  # Pruefungen erhalten
    assert len(tu["parts"]) == 5
    for a, u in zip(ta["parts"], tu["parts"]):
        assert a["stl"] == u["stl"] and a.get("inner_measured") == u.get("inner_measured")
        assert u["stl"]["closed"] and u["stl"]["oriented"]


def test_stl_writer_matches_occt_writer(tmp_path):
    """Eigener Schreibweg = gleiche OCCT-Vernetzung wie build123d.export_stl (Vergleich unter ASCII-Pfad)."""
    if not str(tmp_path).isascii():
        pytest.skip("Vergleich mit dem OCCT-Schreiber braucht einen ASCII-Pfad")
    from build123d import Cylinder, export_stl

    from cadwb.geometry.export import STL_ANG, STL_TOL, stl_bytes, testfit_parts, verify_stl
    shapes = [t["solid"] for t in testfit_parts()[:2]] + [Cylinder(6, 12)]
    for i, s in enumerate(shapes):
        occt = tmp_path / f"occt{i}.stl"
        own = tmp_path / f"own{i}.stl"
        assert export_stl(s, str(occt), tolerance=STL_TOL, angular_tolerance=STL_ANG)
        own.write_bytes(stl_bytes(s))
        a, b = verify_stl(occt), verify_stl(own)
        assert a["triangles"] == b["triangles"]
        assert a["bbox"] == b["bbox"]
        assert b["volume"] == pytest.approx(a["volume"], abs=1e-3)
        assert b["closed"] and b["oriented"] and b["normals_agree"] > 0.99


def test_export_failure_rolls_back_and_cleans_temp(make_project, monkeypatch):
    """Scheitert ein Schritt (hier die STEP-Pruefung), bleiben weder Teildateien noch Temp-Dateien noch der Ordner."""
    from cadwb.geometry import export as ex
    p = make_project()

    def broken(path):
        raise CadError("GEOMETRY_INVALID", "simuliert")

    monkeypatch.setattr(ex, "verify_step", broken)
    with pytest.raises(CadError) as e:
        p.export(None, ["stl", "step"], False, confirm_warnings=False)
    assert e.value.code == "GEOMETRY_INVALID"
    exports = p.root / "exports"
    assert not exports.exists() or not any(exports.iterdir())


# ---------------------------------------------------------------- Teil 1: Ziel vor dem Schreiben pruefen

def test_junction_exports_rejected_outside_untouched(tmp_path, engine):
    root = create_project(tmp_path / "proj", "plate")
    outside = tmp_path / "draussen"
    outside.mkdir()
    (outside / "vorhanden.txt").write_text("bleibt", encoding="utf-8")
    (outside / "manifest.json").write_text("{}", encoding="utf-8")
    before = snapshot(outside)
    make_dir_link(root / "exports", outside)
    p = Project(root, engine)
    try:
        for action in (lambda: p.export(None, ["stl", "step"], False, True), p.testfit):
            with pytest.raises(CadError) as e:
                action()
            assert e.value.code == "INVALID_PATH"
        assert snapshot(outside) == before
        # Unterordner als Junction: der Export weicht auf einen freien Namen im Projekt aus
        remove_dir_link(root / "exports")
        (root / "exports").mkdir()
        make_dir_link(root / "exports" / p.revision, outside)
        make_dir_link(root / "exports" / "testfit", outside)
        man = p.export(None, ["stl"], False, True)["manifest"]
        tf = p.testfit()
        assert man["dir"] == f"{p.revision}-2" and tf["dir"] == "testfit-2"
        assert (root / "exports" / man["dir"] / "plate.stl").is_file()
        assert snapshot(outside) == before
    finally:
        p.close()


def test_worker_guard_rejects_redirected_target(tmp_path):
    """Zweite Sicherung im Worker: zeigt der vorbereitete Ordner nach aussen, wird nichts freigegeben."""
    from cadwb.core.model import dump_model
    from cadwb.geometry import ops
    from cadwb.service.worker import InProcessEngine
    root = create_project(tmp_path / "proj", "plate")
    outside = tmp_path / "draussen"
    outside.mkdir()
    (root / "exports").mkdir()
    make_dir_link(root / "exports" / "ziel", outside)
    p = Project(root, InProcessEngine())
    try:
        data = dump_model(p.model)
    finally:
        p.close()
    with pytest.raises(CadError) as e:
        ops.op_export(data, str(root / "exports" / "ziel"), None, ["stl", "step"], False, root=str(root))
    assert e.value.code == "INVALID_PATH"
    with pytest.raises(CadError) as e:
        ops.op_testfit(str(root / "exports" / "ziel"), "r0", root=str(root))
    assert e.value.code == "INVALID_PATH"
    assert list(outside.iterdir()) == []


def test_existing_files_and_manifests_never_overwritten(tmp_path):
    from cadwb.geometry.export import export_testfit
    f = tmp_path / "manifest.json"
    f.write_text("alt", encoding="utf-8")
    with pytest.raises(CadError) as e:
        write_new_bytes(f, b"neu")
    assert e.value.code == "TARGET_EXISTS" and f.read_text(encoding="utf-8") == "alt"
    # nicht leerer Zielordner wird nicht beschrieben (auch kein Manifest)
    d = tmp_path / "testfit"
    d.mkdir()
    (d / "manifest.json").write_text("alt", encoding="utf-8")
    with pytest.raises(CadError) as e:
        export_testfit(d, "r0")
    assert e.value.code == "TARGET_EXISTS"
    assert [x.name for x in d.iterdir()] == ["manifest.json"] and (d / "manifest.json").read_text(encoding="utf-8") == "alt"
    # Pruefung scheitert vor der Freigabe -> keine Datei, keine Temp-Datei
    g = tmp_path / "neu.bin"

    def bad(tmp):
        raise CadError("GEOMETRY_INVALID", "simuliert")

    with pytest.raises(CadError):
        write_new_bytes(g, b"x", verify=bad)
    assert not g.exists() and no_temp_files(tmp_path)


def test_path_length_uses_real_names_and_suffix(make_project, monkeypatch):
    """Grenze exakt mit tatsaechlichen Dateinamen, Temp-Namen und Suffix '-N'; nichts wird angelegt."""
    from cadwb.service import paths
    p = make_project("enclosure")
    monkeypatch.setenv("CADWB_CHECK_PATH_LENGTH", "1")
    names = export_file_names(["case", "lid"], ["stl", "step"], False)
    first = len(str(paths.canonical(p.root / "exports").parent)) + len("/exports/") + len(p.revision) + 1 + \
        max(len(n) + TMP_EXTRA for n in names)
    monkeypatch.setattr(paths, "WIN_MAX_PATH", first - 1)
    with pytest.raises(CadError) as e:
        p.export(None, ["stl", "step"], False, True)
    assert e.value.code == "INVALID_PATH" and "kuerzeren Ort" in e.value.issues[0].hint
    assert not (p.root / "exports").exists()
    monkeypatch.setattr(paths, "WIN_MAX_PATH", first)
    man = p.export(None, ["stl", "step"], False, True)["manifest"]
    assert man["dir"] == p.revision
    # zweiter Export braeuchte '-2' (2 Zeichen mehr) -> klar abgewiesen, kein neuer Ordner
    with pytest.raises(CadError) as e:
        p.export(None, ["stl", "step"], False, True)
    assert e.value.code == "INVALID_PATH"
    assert sorted(x.name for x in (p.root / "exports").iterdir()) == [p.revision]


def test_os_errors_are_classified(monkeypatch, tmp_path):
    monkeypatch.setenv("CADWB_CHECK_PATH_LENGTH", "1")
    long_target = tmp_path / ("x" * 300)
    assert os_error_to_cad(OSError(errno.ENAMETOOLONG, "zu lang"), tmp_path / "a", "t").code == "INVALID_PATH"
    assert os_error_to_cad(FileNotFoundError(2, "fehlt"), long_target, "t").code == "INVALID_PATH"
    e = os_error_to_cad(FileNotFoundError(2, "fehlt"), long_target, "t")
    assert "kuerzeren Ort" in e.issues[0].hint
    assert os_error_to_cad(PermissionError(13, "verweigert"), tmp_path / "a", "t").code == "WRITE_FAILED"
    assert os_error_to_cad(OSError(errno.ENOSPC, "voll"), tmp_path / "a", "t").code == "WRITE_FAILED"
    assert os_error_to_cad(FileExistsError(17, "da"), tmp_path / "a", "t").code == "TARGET_EXISTS"


@pytest.mark.skipif(sys.platform != "win32", reason="nur Windows ohne Langpfade")
def test_create_project_too_long_path_windows(tmp_path):
    import winreg
    try:
        with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, r"SYSTEM\CurrentControlSet\Control\FileSystem") as k:
            enabled = winreg.QueryValueEx(k, "LongPathsEnabled")[0]
    except OSError:
        enabled = 0
    if enabled:
        pytest.skip("Langpfade sind aktiviert")
    target = tmp_path / ("x" * 120) / ("y" * 120)
    with pytest.raises(CadError) as e:
        create_project(target, "plate")
    assert e.value.code == "INVALID_PATH" and "kuerzeren Ort" in e.value.issues[0].hint
