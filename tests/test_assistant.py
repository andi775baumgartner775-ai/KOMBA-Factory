"""Geisto-Assistent (B-01/B-05/B-19/B-20): nur Loopback, Agentenrechte, Ergebnis nur als Vorschlag."""
import json
import threading
import time
import warnings
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

import pytest

with warnings.catch_warnings():
    warnings.simplefilter("ignore")
    from fastapi.testclient import TestClient

from cadwb.ai import assistant as A
from cadwb.core.errors import CadError
from cadwb.service.app import State, create_app
from cadwb.service.project import create_project
from cadwb.service.worker import WorkerEngine

PORT = 18767
BASE = f"http://127.0.0.1:{PORT}"


def test_only_loopback_endpoints():
    for ok in ("http://127.0.0.1:1234/v1", "http://localhost:1234/v1", "http://[::1]:1234/v1"):
        assert A.check_endpoint(ok)
    for bad in ("http://192.168.1.5:1234/v1", "https://api.example.com/v1", "http://10.0.0.1/v1", "file:///etc", "http://127.0.0.1.evil.com/v1"):
        with pytest.raises(CadError):
            A.check_endpoint(bad)


class _Fake(BaseHTTPRequestHandler):
    script: list = []
    seen: list = []

    def log_message(self, *a):  # still
        pass

    def do_GET(self):
        self._send({"data": [{"id": "fake-modell"}, {"id": "text-embedding-x"}]})

    def do_POST(self):
        body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        _Fake.seen.append(body)
        step = _Fake.script[min(len(_Fake.seen) - 1, len(_Fake.script) - 1)]
        self._send({"choices": [{"message": step(body)}]})

    def _send(self, obj):
        raw = json.dumps(obj).encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(raw)))
        self.end_headers()
        self.wfile.write(raw)


def _call(name, args):
    return {"role": "assistant", "content": "", "tool_calls": [{"id": f"c{name}", "type": "function",
                                                                "function": {"name": name, "arguments": json.dumps(args)}}]}


def _last_tool(body):
    return json.loads([m for m in body["messages"] if m["role"] == "tool"][-1]["content"])


@pytest.fixture
def fake_llm():
    srv = HTTPServer(("127.0.0.1", 0), _Fake)
    _Fake.seen = []
    t = threading.Thread(target=srv.serve_forever, daemon=True)
    t.start()
    yield f"http://127.0.0.1:{srv.server_address[1]}/v1"
    srv.shutdown()


@pytest.fixture(scope="module")
def worker():
    w = WorkerEngine(timeout=60)
    yield w
    w.stop()


def _svc(tmp_path, worker, endpoint):
    root = create_project(tmp_path / "Geisto Gehäuse", "enclosure")
    st = State(worker, PORT)
    st.open_project(root)
    st.llm_endpoint = endpoint
    c = TestClient(create_app(st), base_url=BASE)
    assert c.get(f"/launch?k={st.launch_key}", follow_redirects=False).status_code == 303
    c.headers.update({"X-CAD-UI": "1"})
    agent = TestClient(c.app, base_url=BASE, headers={"X-CAD-Token": st.cli_token})

    class B:
        def request(self, method, path, body=None):
            return agent.request(method, path, json=body).json()
    st.assistant_backend = B
    return st, c, agent


def _wait(c, timeout=60):
    t0 = time.time()
    while time.time() - t0 < timeout:
        j = c.get("/api/assistant").json()["data"]["job"]
        if j["state"] != "läuft":
            return j
        time.sleep(0.2)
    raise AssertionError("Assistent hängt")


def test_assistant_with_scripted_model_creates_only_proposal(tmp_path, worker, fake_llm):
    _Fake.script = [
        lambda b: _call("kontext", {}),
        # erst ein verbotener Versuch (Sperre setzen): wird vom Dienst abgewiesen, Fehler geht an das Modell zurück
        lambda b: _call("vorschlag_anlegen", {"base_revision": _last_tool(b)["revision"], "summary": "x",
                                              "commands": [{"op": "set_parameter_meta", "id": "width", "locked": True}]}),
        lambda b: _call("vorschlag_anlegen", {"base_revision": json.loads([m for m in b["messages"] if m["role"] == "tool"][0]["content"])["revision"],
                                              "summary": "Breite 90", "commands": [{"op": "set_parameter", "id": "width", "value": 90}]}),
        lambda b: _call("vorschlag_vergleich", {"proposal": _last_tool(b)["data"]["id"]}),
        lambda b: {"role": "assistant", "content": "Breite 80 → 90 mm als Vorschlag angelegt."},
    ]
    st, c, agent = _svc(tmp_path, worker, fake_llm)
    try:
        before = (st.project.root / "model.json").read_bytes()
        probe = c.get("/api/assistant?probe=1").json()["data"]
        assert probe["reachable"] and [m["id"] for m in probe["models"]] == ["fake-modell"]  # Einbettung ausgefiltert
        # Agenten dürfen Geisto weder starten noch abfragen
        assert agent.post("/api/assistant", json={"prompt": "x"}).status_code == 403
        r = c.post("/api/assistant", json={"prompt": "Gehäuse 90 mm breit"})
        assert r.json()["ok"], r.text
        j = _wait(c)
        assert j["state"] == "fertig", j
        assert len(j["proposals"]) == 1 and "90" in j["answer"]
        errs = [e for e in j["log"] if e["type"] == "werkzeug" and not e["ok"]]
        assert errs and errs[0]["name"] == "vorschlag_anlegen"
        assert (st.project.root / "model.json").read_bytes() == before  # nichts direkt geändert
        props = c.get("/api/proposals").json()["data"]
        assert [p["id"] for p in props] == j["proposals"] and props[0]["origin"] in ("agent", "cli")
        # Werkzeuge im Modellaufruf: keine Annahme, keine Einstellungen
        names = {t["function"]["name"] for t in _Fake.seen[0]["tools"]}
        assert names == {"kontext", "teil", "befehle", "pruefen", "vorschlag_anlegen", "vorschlag_vergleich"}
        assert _Fake.seen[0]["model"] == "fake-modell"
    finally:
        st.project.close()


def test_assistant_step_limit_and_unreachable(tmp_path, worker, fake_llm):
    _Fake.script = [lambda b: _call("kontext", {})]  # endlos Werkzeuge: Schrittgrenze greift
    st, c, agent = _svc(tmp_path, worker, fake_llm)
    try:
        res = A.Assistant(st.assistant_backend(), fake_llm, "fake-modell", "x", max_steps=3).run()
        assert res["steps"] == 3 and "Schrittgrenze" in res["answer"] and res["proposals"] == []
        st.llm_endpoint = "http://127.0.0.1:9/v1"  # nichts lauscht
        r = c.post("/api/assistant", json={"prompt": "x"}).json()
        assert not r["ok"] and r["errors"][0]["code"] == "SERVICE_UNAVAILABLE" and "Manuell" in r["errors"][0]["hint"]
        st.llm_endpoint = "http://192.168.0.10:1234/v1"
        r = c.post("/api/assistant", json={"prompt": "x", "model": "m"}).json()
        assert not r["ok"] and r["errors"][0]["code"] == "FORBIDDEN"
    finally:
        st.project.close()


def _real_endpoint():
    try:
        m = A.list_models(A.DEFAULT_ENDPOINT)
        return m[0]["id"] if m else None
    except CadError:
        return None


REAL = _real_endpoint()


@pytest.mark.skipif(REAL is None, reason="kein lokales Modell erreichbar (LM Studio aus)")
def test_real_local_model_creates_valid_proposal(tmp_path, worker):
    st, c, agent = _svc(tmp_path, worker, A.DEFAULT_ENDPOINT)
    try:
        before = (st.project.root / "model.json").read_bytes()
        assert c.post("/api/assistant", json={"prompt": "Mach das Gehäuse 90 mm breit (Parameter width)."}).json()["ok"]
        j = _wait(c, timeout=300)
        out = Path(__file__).resolve().parents[1] / "Nachweise" / "etappe3"
        out.mkdir(parents=True, exist_ok=True)
        (out / "geisto-echter-lauf.json").write_text(json.dumps(j, ensure_ascii=False, indent=1), "utf-8")
        assert j["state"] == "fertig", j
        assert j["proposals"], j
        d = agent.get(f"/api/diff?proposal={j['proposals'][-1]}").json()["data"]
        assert any(x.get("id") == "width" and x.get("new") == 90 for x in d["parameters"]), d["parameters"]
        assert (st.project.root / "model.json").read_bytes() == before
    finally:
        st.project.close()
