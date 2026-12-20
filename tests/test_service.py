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
    assert t0 == s0["data"]["changes"] and t0["revision"] == s0["revision"]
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
