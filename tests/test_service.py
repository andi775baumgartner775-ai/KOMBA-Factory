"""HTTP-Dienst mit echtem Worker-Prozess: Sicherheit (A13), Robustheit (A10), Rollen, Startablauf."""
import json
import os
import subprocess
import sys
import threading
import time
import warnings
from pathlib import Path

import pytest

with warnings.catch_warnings():
    warnings.simplefilter("ignore")
    from fastapi.testclient import TestClient

from cadwb.service.app import State, create_app
from cadwb.service.project import create_project
from cadwb.service.worker import WorkerEngine

PORT = 18765
BASE = f"http://127.0.0.1:{PORT}"


@pytest.fixture(scope="module")
def worker():
    w = WorkerEngine(timeout=30)
    yield w
    w.stop()


@pytest.fixture
def svc(tmp_path, worker, monkeypatch):
    monkeypatch.setenv("CADWB_DEBUG", "1")
    root = create_project(tmp_path / "Projekt mit Ümlaut", "enclosure")
    st = State(worker, PORT)
    st.open_project(root)
    c = TestClient(create_app(st), base_url=BASE)
    r = c.get(f"/launch?k={st.launch_key}", follow_redirects=False)
    assert r.status_code == 303
    c.headers.update({"X-CAD-UI": "1"})
    yield st, c
    st.project.close()


def test_host_and_origin_checks(svc):
    st, c = svc
    assert c.get("/api/state").status_code == 200
    assert c.get("/api/state", headers={"Host": "evil.example:80"}).status_code == 403
    assert c.get("/api/state", headers={"Host": "127.0.0.1:1"}).status_code == 403
    assert c.post("/api/undo", headers={"Origin": "http://evil.example"}).status_code == 403
    assert c.post("/api/undo", headers={"Sec-Fetch-Site": "cross-site"}).status_code == 403
    # ohne Sitzung kein Zugriff
    anon = TestClient(c.app, base_url=BASE)
    assert anon.get("/api/state").status_code == 401
    assert anon.get("/launch?k=falsch").status_code == 401
    # UI-Schreibzugriff braucht CSRF-Kopfzeile
    r = c.post("/api/undo", headers={"X-CAD-UI": "0"})
    assert r.status_code == 403


def test_cli_token_cannot_accept_or_commit(svc):
    st, c = svc
    cli = TestClient(c.app, base_url=BASE, headers={"X-CAD-Token": st.cli_token})
    rev = cli.get("/api/state").json()["revision"]
    r = cli.post("/api/commands", json={"base_revision": rev, "commands": [{"op": "set_parameter", "id": "width", "value": 90}]})
    assert r.status_code == 403
    r = cli.post("/api/proposals", json={"base_revision": rev, "summary": "Spiel",
                                         "commands": [{"op": "set_parameter", "id": "clearance", "value": 0.25}]})
    assert r.status_code == 200, r.text
    prop = r.json()["data"]
    r = cli.post(f"/api/proposals/{prop['id']}/accept", json={"content_hash": prop["content_hash"]})
    assert r.status_code == 403
    r = c.post(f"/api/proposals/{prop['id']}/accept", json={"content_hash": prop["content_hash"]})
    assert r.status_code == 200, r.text
    assert r.json()["revision"] == prop["result_revision"]


def test_changes_token_for_live_ui(svc):
    """0.1.1: /api/changes meldet neue Agentenvorschläge und Pins ohne Geometrie; Revision nur bei Modelländerung."""
    st, c = svc
    cli = TestClient(c.app, base_url=BASE, headers={"X-CAD-Token": st.cli_token})
    s0 = c.get("/api/state").json()
    t0 = c.get("/api/changes").json()["data"]
    assert {k: t0[k] for k in s0["data"]["changes"]} == s0["data"]["changes"] and t0["revision"] == s0["revision"]
    assert t0["tasks"]["slice"] == "leer" and t0["print"] is None, "DES-09/10: laufende Aufgaben, Druckstatus ohne Rechnen"
    assert c.get("/api/changes").json()["data"] == t0, "ohne Änderung stabil"
    assert cli.get("/api/changes").status_code == 200, "auch für Agenten lesbar"
    r = cli.post("/api/proposals", json={"base_revision": t0["revision"], "summary": "Spiel",
                                         "commands": [{"op": "set_parameter", "id": "clearance", "value": 0.25}]})
    assert r.status_code == 200, r.text
    t1 = c.get("/api/changes").json()["data"]
    assert t1["proposals"] != t0["proposals"] and t1["revision"] == t0["revision"] and t1["annotations"] == t0["annotations"]
    r = c.post("/api/annotations", json={"action": "add_pin", "pin": {"comment": "Test", "part": "lid", "point": [1, 2, 3], "normal": [0, 0, 1]}})
    assert r.status_code == 200, r.text
    t2 = c.get("/api/changes").json()["data"]
    assert t2["annotations"] != t1["annotations"] and t2["revision"] == t0["revision"], "Pin ändert Anmerkungen, nicht das Modell"
    r = c.post("/api/commands", json={"base_revision": t0["revision"], "commands": [{"op": "set_parameter", "id": "width", "value": 90}]})
    assert r.status_code == 200, r.text
    t3 = c.get("/api/changes").json()["data"]
    assert t3["revision"] == r.json()["revision"] != t0["revision"]
    calls = []
    orig = st.engine.call
    st.engine.call = lambda *a, **k: calls.append(a) or orig(*a, **k)
    try:
        for _ in range(5):
            assert c.get("/api/changes").status_code == 200
    finally:
        st.engine.call = orig
    assert calls == [], f"/api/changes darf den CAD-Kern nicht aufrufen: {calls}"


def test_strict_body(svc):
    st, c = svc
    r = c.post("/api/commands", content=b'{"base_revision": "a", "base_revision": "b"}',
               headers={"Content-Type": "application/json"})
    assert r.status_code == 400 and r.json()["errors"][0]["code"] == "DUPLICATE_KEY"


def test_a10_worker_kill_timeout_and_rapid_changes(svc):
    st, c = svc
    assert c.get("/api/build").status_code == 200
    # absichtlich beendeter Worker: Oberfläche bleibt bedienbar, nächster Aufruf startet neu
    assert c.post("/api/debug/kill-worker").status_code == 200
    r = c.get("/api/build?mesh=0")
    if r.status_code != 200:
        assert r.json()["errors"][0]["code"] in ("WORKER_CRASHED",)
        r = c.get("/api/build?mesh=0")
    assert r.status_code == 200
    assert c.get("/api/state").status_code == 200
    # hängender Kernel: Zeitlimit, Neustart, letzter Stand unverändert
    rev = c.get("/api/state").json()["revision"]
    r = c.post("/api/debug/sleep?seconds=5&timeout=1")
    assert r.status_code == 500 and r.json()["errors"][0]["code"] == "WORKER_TIMEOUT"
    assert c.get("/api/build?mesh=0").status_code == 200
    assert c.get("/api/state").json()["revision"] == rev
    # zehn schnelle Vorschau-Änderungen parallel: veraltete werden verworfen, die neueste gewinnt
    results = {}

    def preview(i):
        r = c.post("/api/preview", json={"base_revision": rev, "commands": [{"op": "set_parameter", "id": "width", "value": 80 + i}]})
        results[i] = r.json()
    ts = []
    for i in range(10):
        t = threading.Thread(target=preview, args=(i,))
        t.start()
        ts.append(t)
        time.sleep(0.01)
    for t in ts:
        t.join()
    ok = {i: r for i, r in results.items() if r["ok"]}
    sup = [i for i, r in results.items() if not r["ok"]]
    assert all(results[i]["errors"][0]["code"] == "SUPERSEDED" for i in sup)
    assert ok, "mindestens ein Ergebnis"
    for i, r in ok.items():
        assert r["data"]["parameters"]["width"] == 80 + i  # jedes gelieferte Ergebnis gehört zu seiner Anfrage
    # zehn schnelle Uebernahmen: nur auf aktueller Basis erfolgreich, keine verlorene Änderung
    for i in range(10):
        cur = c.get("/api/state").json()["revision"]
        r = c.post("/api/commands", json={"base_revision": cur, "commands": [{"op": "set_parameter", "id": "width", "value": 81 + i}]})
        assert r.status_code == 200, r.text
    r = c.post("/api/commands", json={"base_revision": rev, "commands": [{"op": "set_parameter", "id": "width", "value": 99}]})
    assert r.status_code == 409
    assert st.project.model.parameters["width"].value == 90


def test_simulated_write_error_via_service(svc):
    from cadwb.core.jsonio import simulate_write_failure
    st, c = svc
    before = st.project.model_path.read_bytes()
    rev = c.get("/api/state").json()["revision"]
    simulate_write_failure("model.json")
    r = c.post("/api/commands", json={"base_revision": rev, "commands": [{"op": "set_parameter", "id": "width", "value": 100}]})
    assert r.status_code == 500 and r.json()["errors"][0]["code"] == "WRITE_FAILED"
    assert st.project.model_path.read_bytes() == before
    assert c.get("/api/state").json()["revision"] == rev


def test_paths_rejected(svc):
    st, c = svc
    assert c.get("/api/proposals/..%2F..%2Fmodel").status_code in (400, 404)
    r = c.post("/api/open-folder", json={"dir": "../../"})
    assert r.status_code == 400
    r = c.post("/api/variant", json={"name": "CON"})
    assert r.status_code == 400
    r = c.post("/api/variant", json={"name": "a/b"})
    assert r.status_code == 400
    r = c.get("/assets/..%2F..%2Fapp.py")
    assert r.status_code == 404


def test_launcher_and_cli_roundtrip(tmp_path):
    """Echter Start des Dienstes, CLI findet die Instanz über die Laufzeitdatei, Beenden schließt alles."""
    env = dict(os.environ)
    root = create_project(tmp_path / "Start Test", "plate")
    proc = subprocess.Popen([sys.executable, "-m", "cadwb.service.launcher", str(root), "--no-browser", "--print-url"],
                            stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, encoding="utf-8", env=env)
    try:
        url = proc.stdout.readline().strip()
        assert url.startswith("http://127.0.0.1:")
        out = subprocess.run([sys.executable, "-m", "cadwb.cli.main", "--json", "-C", str(root), "context"],
                             capture_output=True, text=True, encoding="utf-8", env=env, timeout=120)
        assert out.returncode == 0, out.stderr
        assert "Verbunden mit laufender App" in out.stderr
        d = json.loads(out.stdout)
        assert d["ok"] and d["data"]["parts"][0]["id"] == "plate"
        # Systemproxy (Firmennetz) darf den Loopback-Aufruf samt CLI-Schlüssel nie umleiten
        penv = {k: v for k, v in env.items() if k.lower() != "no_proxy"}
        penv.update({"HTTP_PROXY": "http://127.0.0.1:9", "http_proxy": "http://127.0.0.1:9"})
        out = subprocess.run([sys.executable, "-m", "cadwb.cli.main", "--json", "-C", str(root), "context"],
                             capture_output=True, text=True, encoding="utf-8", env=penv, timeout=120)
        assert out.returncode == 0 and "Verbunden mit laufender App" in out.stderr, out.stdout + out.stderr
        # Sperre wird von der App gehalten
        from cadwb.core.errors import CadError
        from cadwb.service.project import Project
        from cadwb.service.worker import InProcessEngine
        with pytest.raises(CadError):
            Project(root, InProcessEngine())
        # Zweiter Start für dasselbe Projekt: keine zweite Schreibinstanz, Hinweis auf die laufende App
        second = subprocess.run([sys.executable, "-m", "cadwb.service.launcher", str(root), "--no-browser"],
                                capture_output=True, text=True, encoding="utf-8", env=env, timeout=120)
        assert second.returncode == 0 and "bereits geöffnet" in second.stdout, second.stderr
        assert url.split("/launch")[0] in second.stdout
        # Beenden über die UI-Sitzung
        import http.cookiejar
        import urllib.request
        jar = http.cookiejar.CookieJar()
        op = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(jar))
        op.open(url).read()
        req = urllib.request.Request(url.split("/launch")[0] + "/api/shutdown", data=b"{}", method="POST",
                                     headers={"X-CAD-UI": "1", "Content-Type": "application/json"})
        assert json.loads(op.open(req).read())["ok"]
        proc.wait(timeout=20)
        assert proc.returncode == 0
        Project(root, InProcessEngine()).close()  # Sperre frei
    finally:
        if proc.poll() is None:
            proc.kill()


def test_location_warnings_and_recent(tmp_path, monkeypatch):
    from cadwb.service import paths
    cloud = create_project(tmp_path / "OneDrive - Firma" / "Halter", "plate")
    local = create_project(tmp_path / "lokal", "plate")
    assert any("Cloud-Ordner" in w for w in paths.location_warnings(cloud))
    assert paths.location_warnings(local) == []
    monkeypatch.setenv("OneDrive", str(tmp_path / "lokal"))  # Windows-Umgebungsvariable des Sync-Ordners
    assert any("Cloud-Ordner" in w for w in paths.location_warnings(local))
    monkeypatch.delenv("OneDrive")
    monkeypatch.setenv("CADWB_CHECK_PATH_LENGTH", "1")
    # Hinweis ab 181 Zeichen; der Ordner bleibt unter der Windows-Grenze für Ordner (248), damit er auch ohne
    # aktivierte Langpfade angelegt werden kann (vorher 200 Zeichen zusätzlich -> scheiterte unter Windows).
    rest = 200 - len(str(tmp_path)) - 2
    assert rest >= 2, "tmp_path zu lang für diesen Test"
    deep = create_project(tmp_path / ("x" * (rest // 2)) / ("y" * (rest - rest // 2)), "plate")
    assert 180 < len(str(paths.canonical(deep))) < 248
    assert any("Zeichen lang" in w for w in paths.location_warnings(deep))
    # zuletzt geöffnet: neueste zuerst, ohne Doppelte, gelöschte Projekte fallen heraus
    paths.add_recent(local)
    paths.add_recent(cloud)
    paths.add_recent(local)
    assert [e["name"] for e in paths.list_recent()] == ["lokal", "Halter"]
    (cloud / "model.json").unlink()
    assert [e["name"] for e in paths.list_recent()] == ["lokal"]
    # kaputte Datei verhindert nichts
    paths.recent_file().write_text("{kaputt", encoding="utf-8")
    assert paths.list_recent() == []
    paths.add_recent(local)
    assert [e["name"] for e in paths.list_recent()] == ["lokal"]


def test_cli_does_not_fill_recent_list(tmp_path):
    from cadwb.service import paths
    root = create_project(tmp_path / "Nur CLI", "plate")
    out = subprocess.run([sys.executable, "-m", "cadwb.cli.main", "--json", "-C", str(root), "context"],
                         capture_output=True, text=True, encoding="utf-8", timeout=120)
    assert out.returncode == 0
    assert paths.list_recent() == []


def _tree_digest(root):
    import hashlib
    out = {}
    for f in sorted(root.rglob("*")):
        if f.is_file():
            out[str(f.relative_to(root))] = hashlib.sha256(f.read_bytes()).hexdigest()
    return out


def test_v1_project_migration_via_copy_precheck_and_way_back(tmp_path, worker, monkeypatch):
    """ARCH-07/18: v1-Projekt öffnet nur lesend, Übernahme über Kopie mit Vor-/Nachprüfung, Original bleibt; Abbruch aufgeräumt."""
    import shutil as _sh
    monkeypatch.setenv("CADWB_DEBUG", "1")
    root = create_project(tmp_path / "Gehäuse v1", "enclosure")
    _sh.rmtree(root / ".cad")  # so sieht ein v1-Projekt der CAD Workbench aus: keine Factory-Kennung
    before = _tree_digest(root)
    st = State(worker, PORT)
    st.guard_legacy = True  # wie der Launcher der App
    st.open_project(root)
    c = TestClient(create_app(st), base_url=BASE)
    assert c.get(f"/launch?k={st.launch_key}", follow_redirects=False).status_code == 303
    c.headers.update({"X-CAD-UI": "1"})
    s = c.get("/api/state").json()["data"]["project"]
    assert s["legacy"] and s["read_only"] and "Kopie" in s["read_only_reason"]
    r = c.post("/api/commands", json={"base_revision": c.get("/api/state").json()["revision"], "commands": [{"op": "set_parameter", "id": "depth", "value": 55}]})
    assert r.json()["errors"][0]["code"] == "READ_ONLY"
    r = c.post("/api/annotations", json={"action": "add_pin", "pin": {"part": "case", "point": [0, 0, 0], "normal": [0, 0, 1], "comment": "x"}}).json()
    assert r["errors"][0]["code"] == "READ_ONLY", r
    assert _tree_digest(root) == before, "Öffnen und abgewiesene Änderungen verändern das Original nicht"
    # Vorprüfung: nur lesen
    pre = c.post("/api/project/migrate/check", json={}).json()["data"]
    assert pre["ok"] and set(pre["parts"]) == {"case", "lid"} and pre["target"].endswith("Gehäuse v1 (Factory)")
    # Abgebrochene frühere Übernahme (z. B. Stromausfall) liegt als Zwischenordner herum
    stale = tmp_path / "Gehäuse v1 (Factory).übernahme-läuft"
    stale.mkdir()
    (stale / ".komba-uebernahme").write_text("x", encoding="utf-8")
    (stale / "model.json").write_text("{kaputt", encoding="utf-8")
    r = c.post("/api/project/migrate", json={}).json()
    assert r["ok"], r
    d = r["data"]
    assert d["report"]["cleaned_interrupted"] and d["report"]["post_check"]["identical"] and not stale.exists()
    tgt = tmp_path / "Gehäuse v1 (Factory)"
    assert d["path"] == str(tgt) and (tgt / ".cad" / "factory.json").exists() and (tgt / ".cad" / "migration.json").exists()
    s2 = c.get("/api/state").json()
    assert not s2["data"]["project"]["read_only"] and s2["data"]["project"]["name"] == "Gehäuse v1 (Factory)"
    r = c.post("/api/commands", json={"base_revision": s2["revision"], "commands": [{"op": "set_parameter", "id": "depth", "value": 55}]})
    assert r.json()["ok"], r.text
    assert _tree_digest(root) == before, "Rückweg: Original unverändert"
    # Ziel existiert -> Vorprüfung meldet Konflikt, nichts wird kopiert
    st.open_project(root)
    pre2 = c.post("/api/project/migrate/check", json={"target": str(tgt)}).json()["data"]
    assert not pre2["ok"] and pre2["errors"][0]["code"] == "TARGET_EXISTS"
    # Ausdrückliche Freigabe am Ort: Sicherung der v1-Dateien, danach schreibbar
    a = c.post("/api/project/adopt").json()
    assert a["ok"], a
    bak = root / ".cad" / Path(a["data"]["backup"]).name
    assert (bak / "model.json").read_bytes() == (tmp_path / "Gehäuse v1" / "model.json").read_bytes()
    s3 = c.get("/api/state").json()
    assert not s3["data"]["project"]["read_only"]
    r = c.post("/api/commands", json={"base_revision": s3["revision"], "commands": [{"op": "set_parameter", "id": "depth", "value": 56}]})
    assert r.json()["ok"], r.text
    st.project.close()


def templates_plate():
    from cadwb.core import templates
    return templates.plate()


def test_newer_format_opens_read_only_and_nothing_is_written(tmp_path, worker, monkeypatch):
    """ARCH-08: unbekanntes neueres Format -> schreibgeschützt; weder Modell noch Anmerkungen/Historie werden geschrieben."""
    monkeypatch.setenv("CADWB_DEBUG", "1")
    root = create_project(tmp_path / "Neu", "plate")
    d = json.loads((root / "model.json").read_text(encoding="utf-8"))
    d["schema_version"] = 7
    (root / "model.json").write_text(json.dumps(d), encoding="utf-8")
    before = _tree_digest(root)
    st = State(worker, PORT)
    st.open_project(root)
    c = TestClient(create_app(st), base_url=BASE)
    assert c.get(f"/launch?k={st.launch_key}", follow_redirects=False).status_code == 303
    c.headers.update({"X-CAD-UI": "1"})
    s = c.get("/api/state").json()["data"]["project"]
    assert s["read_only"] and "7" in s["read_only_reason"] and not s["legacy"]
    r = c.post("/api/annotations", json={"action": "add_pin", "pin": {"part": "plate", "point": [0, 0, 0], "normal": [0, 0, 1], "comment": "x"}}).json()
    assert r["errors"][0]["code"] == "READ_ONLY"
    r = c.post("/api/commands", json={"base_revision": "r0", "commands": [{"op": "set_parameter", "id": "width", "value": 90}]}).json()
    assert not r["ok"]
    import shutil as _sh
    (root / ".cad" / "history").mkdir(parents=True, exist_ok=True)
    _sh.copy2(tmp_path / "Neu" / "model.json", root / ".cad" / "history" / "alt.json")
    (root / ".cad" / "history" / "alt.json").write_text(json.dumps(templates_plate()), encoding="utf-8")
    before = _tree_digest(root)
    assert c.post("/api/restore").json()["errors"][0]["code"] == "READ_ONLY", "neueres Format nie durch älteren Stand ersetzen"
    assert _tree_digest(root) == before
    st.project.close()


def test_leitfall3_finding_probe_measure_compare_confirm(tmp_path, worker, monkeypatch):
    """D-10: Befund an Teil/Revision/Stellung/Profil; Hypothese berechnet; Probekörper nur am Ort; bestätigt nur mit Beleg; Variante verglichen."""
    from tests.test_assembly import rail_model
    monkeypatch.setenv("CADWB_DEBUG", "1")
    root = create_project(tmp_path / "Führung", "empty")
    (root / "model.json").write_text(json.dumps(rail_model(gap=0.5)), encoding="utf-8")
    st = State(worker, PORT)
    st.open_project(root)
    c = TestClient(create_app(st), base_url=BASE)
    assert c.get(f"/launch?k={st.launch_key}", follow_redirects=False).status_code == 303
    c.headers.update({"X-CAD-UI": "1"})
    rev0 = c.get("/api/state").json()["revision"]
    r = c.post("/api/findings", json={"part": "schlitten", "motion": "hub", "q": 44, "phase": "zurück",
                                      "observation": "Schlitten klemmt beim Rückhub etwa in der Mitte"}).json()
    assert r["ok"], r
    f = r["data"]
    assert f["revision"] == rev0 and f["position"] == {"index": f["position"]["index"], "q": 44.0, "phase": "zurück"}
    assert set(f["profile"]) >= {"machine", "process", "filament", "fingerprint", "state"}
    assert f["status"] == "hypothese" and f["hypotheses"][0]["kind"] == "berechnet" and f["analysis"]["pair"] == ["schlitten", "grat"]
    assert f["observation"]["text"].startswith("Schlitten klemmt")
    # Agent darf lesen, aber keinen Befund anlegen oder bestätigen
    cli = TestClient(c.app, base_url=BASE, headers={"X-CAD-Token": st.cli_token})
    assert cli.get("/api/findings").json()["data"]["findings"][0]["id"] == f["id"]
    assert cli.post(f"/api/findings/{f['id']}", json={"action": "measure", "value": 0.05}).status_code == 403
    # Ohne Beleg nicht bestätigen
    r = c.post(f"/api/findings/{f['id']}", json={"action": "confirm", "cause": "Grat", "evidence": []}).json()
    assert r["errors"][0]["code"] == "PRECONDITION_FAILED"
    # Probekörper nur für den fraglichen Bereich
    r = c.post(f"/api/findings/{f['id']}", json={"action": "probe", "size": 16}).json()
    assert r["ok"], r
    pr = r["data"]["probes"][0]
    d = root / "exports" / pr["dir"]
    assert sorted(pr["files"]) == ["probe_grat.stl", "probe_schlitten.stl"] and all((d / x).exists() for x in pr["files"])
    man = json.loads((d / "manifest.json").read_text(encoding="utf-8"))
    assert man["finding"] == f["id"] and man["position"]["phase"] == "zurück"
    # Messwert am Probekörper, dann bestätigen
    r = c.post(f"/api/findings/{f['id']}", json={"action": "measure", "what": "Spiel am Grat (Fühlerlehre)", "value": 0.0, "nominal": 0.1}).json()
    mid = r["data"]["measurements"][0]["id"]
    r = c.post(f"/api/findings/{f['id']}", json={"action": "confirm", "cause": "Grat verengt Kanal auf 0,1 mm, gedruckt 0", "evidence": [mid]}).json()
    assert r["data"]["status"] == "bestaetigt" and r["data"]["decision"]["evidence"] == [mid]
    # Nächste Variante: Grat entfernen als Vorschlag, mit gleicher Stellung/Toleranz vergleichen
    cmds = [{"op": "update_feature", "part": "grat", "id": "b", "set": {"size": [10, 0.1, 8], "at": [40, 15.4, 3]}}]
    pr2 = c.post("/api/proposals", json={"base_revision": rev0, "summary": "Grat schmaler", "commands": cmds}).json()
    assert pr2["ok"], pr2
    r = c.post(f"/api/findings/{f['id']}", json={"action": "compare", "proposal": pr2["data"]["id"]}).json()
    cmp_ = r["data"]["comparisons"][0]
    assert cmp_["before"]["clearance_mm"] == pytest.approx(0.1, abs=1e-6) and cmp_["after"]["clearance_mm"] == pytest.approx(0.4, abs=1e-6)
    assert cmp_["after"]["cause_kind"] == "vermutet" and cmp_["same_conditions"] is True
    st.project.close()


def test_one_writer_while_desktop_and_two_cli_agents_work_in_parallel(tmp_path):
    """ARCH-06: App läuft, zwei CLI-Agenten schlagen gleichzeitig vor, der Mensch ändert gleichzeitig in der UI.
    Alles geht durch den einen Dienst: keine zweite Schreibinstanz, model.json entspricht immer dem Dienststand."""
    import http.cookiejar
    import urllib.request
    from concurrent.futures import ThreadPoolExecutor
    root = create_project(tmp_path / "Parallel", "plate")
    proc = subprocess.Popen([sys.executable, "-m", "cadwb.service.launcher", str(root), "--no-browser", "--print-url"],
                            stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, encoding="utf-8")
    try:
        url = proc.stdout.readline().strip()
        base = url.split("/launch")[0]
        jar = http.cookiejar.CookieJar()
        op = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(jar))
        op.open(url).read()

        def ui(method, path, body=None):
            req = urllib.request.Request(base + path, data=None if body is None else json.dumps(body).encode(), method=method,
                                         headers={"X-CAD-UI": "1", "Content-Type": "application/json"})
            return json.loads(op.open(req).read())
        rev0 = ui("GET", "/api/state")["revision"]
        files = []
        for i in range(2):
            f = tmp_path / f"v{i}.json"
            f.write_text(json.dumps({"base_revision": rev0, "summary": f"Agent {i}",
                                     "commands": [{"op": "set_parameter", "id": "hole_d", "value": 6 + i}]}), encoding="utf-8")
            files.append(f)

        def cli(f):
            return subprocess.run([sys.executable, "-m", "cadwb.cli.main", "--json", "-C", str(root), "propose", "-f", str(f)],
                                  capture_output=True, text=True, encoding="utf-8", timeout=180)

        def human():
            return ui("POST", "/api/commands", {"base_revision": rev0, "commands": [{"op": "set_parameter", "id": "width", "value": 77}]})
        with ThreadPoolExecutor(3) as ex:
            futs = [ex.submit(cli, f) for f in files] + [ex.submit(human)]
            res = [f.result() for f in futs]
        assert res[2]["ok"]
        stale = []
        for i, r in enumerate(res[:2]):
            assert "Verbunden mit laufender App" in r.stderr, r.stderr
            env = json.loads(r.stdout)
            # entweder vor der Änderung des Menschen angenommen, oder sauber als veraltet abgelehnt (v1-Exitcode 3)
            assert (r.returncode == 0 and env["ok"]) or (r.returncode == 3 and env["errors"][0]["code"] == "REVISION_CONFLICT"), r.stdout
            if r.returncode == 3:
                stale.append(i)
        # abgelehnte Agenten lesen den neuen Stand und schlagen erneut vor
        rev1 = ui("GET", "/api/state")["revision"]
        for i in stale:
            d = json.loads(files[i].read_text(encoding="utf-8")); d["base_revision"] = rev1
            files[i].write_text(json.dumps(d), encoding="utf-8")
            r = cli(files[i])
            assert r.returncode == 0, r.stdout
        st = ui("GET", "/api/state")
        props = ui("GET", "/api/proposals")["data"]
        items = props if isinstance(props, list) else props.get("proposals", props.get("items", []))
        assert sorted(p["summary"] for p in items) == ["Agent 0", "Agent 1"]
        on_disk = json.loads((root / "model.json").read_text(encoding="utf-8"))
        assert on_disk["parameters"]["width"]["value"] == 77
        assert on_disk["parameters"]["hole_d"]["value"] == 4, "Vorschlag ändert nichts"
        assert st["revision"] != rev0
        # Die CLI kann das Projekt nicht an der App vorbei öffnen
        from cadwb.core.errors import CadError
        from cadwb.service.project import Project
        from cadwb.service.worker import InProcessEngine
        with pytest.raises(CadError) as e:
            Project(root, InProcessEngine())
        assert e.value.code == "LOCK_BUSY"
        # ARCH-15: der laufende Dienst lauscht nur auf Loopback, keine offene Netzwerkschnittstelle
        if sys.platform == "win32":
            ns = subprocess.run(["netstat", "-ano", "-p", "TCP"], capture_output=True, text=True, encoding="oem", errors="replace").stdout
            listen = [ln.split() for ln in ns.splitlines() if "LISTEN" in ln.upper() or "ABHÖREN" in ln.upper()]
            port = base.rsplit(":", 1)[1]
            pids = {x[-1] for x in listen if len(x) > 1 and x[1].endswith(":" + port)}
            mine = [x[1] for x in listen if x and x[-1] in pids]  # alle Lauschadressen des Dienstprozesses
            assert pids and mine and all(x.startswith("127.0.0.1:") for x in mine), mine
        ui("POST", "/api/shutdown", {})
        proc.wait(timeout=20)
    finally:
        if proc.poll() is None:
            proc.kill()


def test_agent_rights_are_bound_to_one_project(svc, tmp_path):
    """ARCH-15: Wechselt der Mensch das Projekt, gilt der alte Agentenschlüssel nicht mehr (kein Zugriff auf das neue Projekt)."""
    st, c = svc
    old = st.cli_token
    a = TestClient(c.app, base_url=BASE, headers={"X-CAD-Token": old})
    assert a.get("/api/state").status_code == 200
    st.project.reload() if hasattr(st.project, "reload") else None
    same = st.cli_token
    assert same == old, "Neuladen desselben Projekts behält den Schlüssel"
    other = create_project(tmp_path / "Zweites Projekt", "plate")
    r = c.post("/api/project/open", json={"path": str(other)})
    assert r.json()["ok"], r.text
    assert a.get("/api/state").status_code == 401
    assert a.post("/api/proposals", json={"base_revision": "x", "summary": "s", "commands": []}).status_code == 401
    b = TestClient(c.app, base_url=BASE, headers={"X-CAD-Token": st.cli_token})
    s = b.get("/api/state").json()
    assert s["ok"] and st.cli_token != old and s["data"]["model"]["parts"][0]["id"] == "plate"


def test_access_checks_saved_by_human_run_by_anyone(svc):
    """D-07: Zugangsprüfungen speichert nur der Mensch; prüfen dürfen auch Agenten (reine Analyse)."""
    st, c = svc
    agent = TestClient(c.app, base_url=BASE, headers={"X-CAD-Token": st.cli_token})
    spec = {"kind": "schraubendreher", "start": [40, 25, 2], "direction": [0, 0, 1], "target": "case", "ignore": ["lid"]}
    assert agent.post("/api/access", json={"action": "save", "spec": spec}).status_code == 403
    r = c.post("/api/access", json={"action": "save", "label": "Bodenschraube", "spec": spec}).json()
    assert r["ok"], r
    cid = r["data"]["item"]["id"]
    res = agent.post("/api/access/check", json={"id": cid}).json()
    assert res["ok"] and res["data"]["status"] == "frei" and res["revision"] == st.project.revision
    assert [x["id"] for x in agent.get("/api/access").json()["data"]["checks"]] == [cid]
    bad = c.post("/api/access", json={"action": "save", "spec": {"kind": "x"}}).json()
    assert not bad["ok"] and len(c.get("/api/access").json()["data"]["checks"]) == 1
    assert c.post("/api/access", json={"action": "remove", "id": cid}).json()["data"]["checks"] == []
