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
        assert names == {"kontext", "teil", "befehle", "pruefen", "vorschlag_anlegen", "vorschlag_vergleich", "bauen", "druckregeln",
                         "bibliothek", "datenbank"}
        assert not names & {"annehmen", "accept", "einstellungen", "druckstart"}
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


AUFTRAG = {"ziel": "Innenraum mindestens 80 mm breit, Gehäuse so schmal wie möglich", "teile": ["case", "lid"], "sperren": ["depth"],
           "hart": [{"id": "innen", "label": "Innenraum Breite", "expr": {"ref": "inner_w"}, "min": 80}],
           "weich": [{"id": "schmal", "label": "Außenbreite klein", "expr": {"ref": "width"}, "ziel": "min"}],
           "pruefprofil": "voll", "grenzen": {"iterationen": 3, "aufbauten": 10, "varianten": 2, "minuten": 2}}


def test_autonomous_mode_workcopy_variants_limits_scope(tmp_path, worker, fake_llm):
    """B-03/B-12/B-14: Arbeitskopie, Auftrag mit Sperren/Teilen/Anforderungen, zwei Varianten verschiedener Prinzipien."""
    _Fake.script = [
        lambda b: _call("kontext", {}),
        lambda b: _call("arbeitskopie_pruefen", {"commands": [{"op": "set_parameter", "id": "width", "value": 84}]}),
        lambda b: _call("arbeitskopie_pruefen", {"commands": [{"op": "set_parameter", "id": "depth", "value": 60}]}),
        lambda b: _call("variante_abschliessen", {"name": "A", "prinzip": "Außenmaß vergrößern",
                                                  "commands": [{"op": "set_parameter", "id": "width", "value": 84}]}),
        lambda b: _call("variante_abschliessen", {"name": "B", "prinzip": "Wand dünner, Außenmaß fast gleich",
                                                  "commands": [{"op": "set_parameter", "id": "width", "value": 82},
                                                               {"op": "set_parameter", "id": "wall", "value": 1}]}),
        lambda b: _call("variante_abschliessen", {"name": "C", "prinzip": "zu viel", "commands": [{"op": "set_parameter", "id": "width", "value": 90}]}),
        lambda b: {"role": "assistant", "content": "Zwei Varianten angelegt."},
    ]
    st, c, agent = _svc(tmp_path, worker, fake_llm)
    try:
        before = (st.project.root / "model.json").read_bytes()
        r = c.post("/api/assistant", json={"prompt": "", "auftrag": AUFTRAG}).json()
        assert r["ok"] and r["data"]["mode"] == "autonom" and r["data"]["precheck"]["ok"], r
        j = _wait(c)
        assert j["state"] == "fertig", j
        names = {t["function"]["name"] for t in _Fake.seen[0]["tools"]}
        assert {"arbeitskopie_pruefen", "variante_abschliessen", "auftrag"} <= names and "vorschlag_anlegen" not in names
        it = [e for e in j["log"] if e["type"] == "iteration"]
        assert it[0]["gesamt"] in ("erfüllt", "nicht belegt") and not it[0]["scope"]
        assert any("gesperrt" in s for s in it[1]["scope"])  # gesperrter Parameter -> Verstoß gemeldet
        assert [v["name"] for v in j["variants"]] == ["A", "B"] and j["iterations"] == 2 and j["builds"] == 4
        assert all(v["bewertung"]["hart"][0]["status"] == "erfüllt" for v in j["variants"])
        assert j["variants"][1]["bewertung"]["weich"][0]["value"] == 82
        last = _Fake.seen[6]  # Antwort auf die dritte Variante: abgelehnt (Grenze)
        assert _last_tool(last)["errors"][0]["code"] == "LIMIT_REACHED"
        assert j["ergebnis"] in ("erfüllt", "nicht belegt")
        assert (st.project.root / "model.json").read_bytes() == before
        cmp = c.get("/api/variants/compare?ids=" + ",".join(j["proposals"])).json()["data"]["variants"]
        assert [v["summary"].split("Variante ")[1][0] for v in cmp] == ["A", "B"]
        assert {p["id"]: p["new"] for p in cmp[1]["parameters"]}["wall"] == 1
        # Teile-Grenze: Auftrag nur für den Deckel, Breite wirkt aber auf das Gehäuse
        a2 = dict(AUFTRAG, teile=["lid"])
        rev = agent.get("/api/context").json()["data"]["revision"]
        chk = agent.post("/api/workcopy/check", json={"base_revision": rev, "auftrag": a2,
                                                      "commands": [{"op": "set_parameter", "id": "width", "value": 84}]}).json()["data"]
        assert any("außerhalb des Auftrags" in s and "case" in s for s in chk["scope_errors"])
    finally:
        st.project.close()


def test_autonomous_conflict_before_optimization_and_limits(tmp_path, worker, fake_llm):
    """B-13: unvereinbare harte Anforderung -> Konflikt mit Alternativen, kein Modellaufruf; Iterationsgrenze, Pause."""
    _Fake.script = [lambda b: _call("arbeitskopie_pruefen", {"commands": [{"op": "set_parameter", "id": "width", "value": 84}]})]
    st, c, agent = _svc(tmp_path, worker, fake_llm)
    try:
        bad = dict(AUFTRAG, sperren=["width", "wall"], hart=[{"id": "innen", "label": "Innenraum Breite", "expr": {"ref": "inner_w"}, "min": 100}])
        r = c.post("/api/assistant", json={"auftrag": bad}).json()["data"]
        assert r["state"] == "konflikt" and not r["precheck"]["ok"] and _Fake.seen == []
        k = r["precheck"]["konflikte"][0]
        assert "gesperrt" in k["text"] and any("width" in a for a in k["alternativen"]) and any("lockern" in a for a in k["alternativen"])
        two = dict(AUFTRAG, hart=[{"id": "a", "label": "A", "expr": {"ref": "width"}, "min": 100},
                                  {"id": "b", "label": "B", "expr": {"ref": "width"}, "max": 90}])
        pre = c.post("/api/auftrag/precheck", json={"auftrag": two}).json()["data"]
        assert not pre["ok"] and "unvereinbare" in pre["konflikte"][0]["text"]
        # Iterationsgrenze und Pause direkt am Assistenten
        paused = {"on": True}
        threading.Timer(0.6, lambda: paused.update(on=False)).start()
        res = A.Assistant(st.assistant_backend(), fake_llm, "fake-modell", "", auftrag=A_parse(AUFTRAG), paused=lambda: paused["on"],
                          session="t").run()
        assert res["iterations"] == 3 and "Iterationsgrenze" in res["stop_reason"] and res["variants"] == []
        assert res["ergebnis"] == "keine erfüllende Variante"
    finally:
        st.project.close()


def A_parse(a):
    from cadwb.ai.auftrag import parse_auftrag
    return parse_auftrag(a).model_dump(mode="json")


def test_proposal_retry_reuses_and_batch_is_atomic(tmp_path, worker, fake_llm):
    """B-11: gleicher Vorschlag erneut -> kein Duplikat; ungültiger Befehl im Stapel -> nichts wird angelegt/geändert."""
    st, c, agent = _svc(tmp_path, worker, fake_llm)
    try:
        rev = agent.get("/api/context").json()["data"]["revision"]
        body = {"base_revision": rev, "summary": "Breite 90", "commands": [{"op": "set_parameter", "id": "width", "value": 90}]}
        a = agent.post("/api/proposals", json=body).json()["data"]
        b = agent.post("/api/proposals", json=body).json()["data"]
        assert a["id"] == b["id"] and b.get("reused") and len(c.get("/api/proposals").json()["data"]) == 1
        before = (st.project.root / "model.json").read_bytes()
        bad = {"base_revision": rev, "summary": "teils falsch", "commands": [{"op": "set_parameter", "id": "width", "value": 95},
                                                                           {"op": "set_parameter", "id": "gibtsnicht", "value": 1}]}
        r = agent.post("/api/proposals", json=bad).json()
        assert not r["ok"] and len(c.get("/api/proposals").json()["data"]) == 1
        assert (st.project.root / "model.json").read_bytes() == before
    finally:
        st.project.close()


def test_stale_proposal_rebuild_keeps_user_change_and_agent_rights(tmp_path, worker, fake_llm):
    """B-17: REVISION_CONFLICT erhält die Änderung des Menschen; Neuaufbau erzeugt einen neuen Vorschlag mit Agentenrechten."""
    st, c, agent = _svc(tmp_path, worker, fake_llm)
    try:
        rev = agent.get("/api/context").json()["data"]["revision"]
        a = agent.post("/api/proposals", json={"base_revision": rev, "summary": "Breite 90",
                                               "commands": [{"op": "set_parameter", "id": "width", "value": 90}]}).json()["data"]
        assert c.post("/api/commands", json={"base_revision": rev, "commands": [{"op": "set_parameter", "id": "depth", "value": 60}]}).json()["ok"]
        acc = c.post(f"/api/proposals/{a['id']}/accept", json={"content_hash": a["content_hash"]}).json()
        assert not acc["ok"] and acc["errors"][0]["code"] == "REVISION_CONFLICT"
        assert agent.post(f"/api/proposals/{a['id']}/rebuild").status_code == 403  # nur der Mensch
        n = c.post(f"/api/proposals/{a['id']}/rebuild").json()["data"]
        assert n["rebuilt_from"] == a["id"] and n["origin"] == "agent" and n["summary"].endswith("(neu aufgebaut)")
        assert c.post(f"/api/proposals/{n['id']}/accept", json={"content_hash": n["content_hash"]}).json()["ok"]
        m = json.loads((st.project.root / "model.json").read_text(encoding="utf-8"))
        assert m["parameters"]["width"]["value"] == 90 and m["parameters"]["depth"]["value"] == 60
    finally:
        st.project.close()


def test_diff_shows_requirements_checks_and_size_deltas(tmp_path, worker, fake_llm):
    """B-15: Vorher/Nachher mit Maßdifferenzen je Achse, Teil hinzu, Anforderungen alt/neu, Prüfstatus in beide Richtungen."""
    st, c, agent = _svc(tmp_path, worker, fake_llm)
    try:
        rev = agent.get("/api/context").json()["data"]["revision"]
        body = {"base_revision": rev, "summary": "breiter, Rand zu hoch, Halter neu", "commands": [
            {"op": "set_parameter", "id": "width", "value": 90},
            {"op": "set_parameter", "id": "rim_h", "value": 30},
            {"op": "add_part", "part": {"id": "halter", "label": "Halter", "features": [{"id": "b", "op": "box", "size": [10, 10, 5]}]}}]}
        pr = agent.post("/api/proposals", json=body).json()
        assert pr["ok"], pr
        d = c.get(f"/api/diff?proposal={pr['data']['id']}").json()["data"]
        parts = {p["id"]: p for p in d["parts"]}
        assert parts["case"]["size_delta"] == [10, 0, 0] and parts["halter"]["change"] == "added"
        reqs = {r["id"]: r for r in d["requirements"]}
        assert reqs["rim_inner_positive"]["old_value"] == pytest.approx(72.4) and reqs["rim_inner_positive"]["new_value"] == pytest.approx(82.4)
        rf = reqs["rim_fits_height"]
        assert rf["old_status"] == "pass" and rf["new_status"] in ("fail", "warn")
        ch = {x["id"]: x for x in d["checks_changed"]}
        assert ch["req.rim_fits_height"]["trend"] == "verschlechtert" and d["checks_available"]
        assert d["check_summary_old"]["pass"] > d["check_summary_new"]["pass"]
    finally:
        st.project.close()


def test_geisto_and_external_agent_work_overlapping_on_same_state(tmp_path, worker, fake_llm):
    """B-04: Geisto läuft, während ein externer Agent (CLI/MCP-Rolle) vorschlägt und der Mensch einen Pin setzt.
    Beide arbeiten zeitlich überlappend am selben Dienst und Projektstand, sehen denselben Pin, keiner übernimmt etwas."""
    gate = threading.Event()
    go = threading.Event()

    def slow_second_look(b):
        gate.set()          # Geisto „denkt“: jetzt arbeiten Mensch und externer Agent
        assert go.wait(30)
        return _call("kontext", {})
    _Fake.script = [
        lambda b: _call("kontext", {}),
        slow_second_look,
        lambda b: _call("vorschlag_anlegen", {"base_revision": _last_tool(b)["revision"], "summary": "Geisto: Breite 95",
                                              "commands": [{"op": "set_parameter", "id": "width", "value": 95}]}),
        lambda b: {"role": "assistant", "content": "Pin gesehen, Vorschlag angelegt."},
    ]
    st, c, agent = _svc(tmp_path, worker, fake_llm)
    try:
        before = (st.project.root / "model.json").read_bytes()
        assert c.post("/api/assistant", json={"prompt": "Schau dir den Pin an"}).json()["ok"]
        assert gate.wait(30)
        assert c.get("/api/assistant").json()["data"]["job"]["state"] == "läuft"
        pin = c.post("/api/annotations", json={"action": "add_pin", "pin": {"part": "case", "point": [80, 25, 12], "normal": [1, 0, 0],
                                                                            "comment": "hier zu eng"}}).json()
        assert pin["ok"], pin
        ctx = agent.get("/api/context").json()
        pid = ctx["data"]["open_pins"][0]["id"]
        ext = agent.post("/api/proposals", json={"base_revision": ctx["revision"], "summary": "Extern: Höhe 30",
                                                 "commands": [{"op": "set_parameter", "id": "height", "value": 30}]}).json()
        assert ext["ok"], ext
        assert c.get("/api/assistant").json()["data"]["job"]["state"] == "läuft", "überlappend"
        go.set()
        j = _wait(c)
        assert j["state"] == "fertig", j
        # Geisto hat im zweiten Blick denselben Pin gesehen wie der externe Agent
        second = json.loads([m for m in _Fake.seen[2]["messages"] if m["role"] == "tool"][-1]["content"])
        assert pid in [x["id"] for x in second["data"]["open_pins"]] and second["revision"] == ctx["revision"]
        props = c.get("/api/proposals").json()["data"]
        assert sorted(p["summary"] for p in props) == ["Extern: Höhe 30", "Geisto: Breite 95"]
        assert (st.project.root / "model.json").read_bytes() == before  # nur Vorschläge, keine Übernahme
    finally:
        go.set()
        st.project.close()


def test_tool_capability_probe_per_model(tmp_path, worker, fake_llm):
    """B-06: Werkzeugprobe je Modell: korrekt / fehlerhaft / ruft keine Werkzeuge."""
    answers = iter([
        _call("mass_melden", {"teil": "deckel", "wert_mm": 42.5}),
        _call("mass_melden", {"teil": "deckel", "wert_mm": "viel"}),
    ])
    _Fake.script = [lambda b: next(answers, {"role": "assistant", "content": "42,5 mm"})]
    st, c, agent = _svc(tmp_path, worker, fake_llm)
    try:
        assert agent.get("/api/assistant?probe=1&tools=1").status_code == 403
        r = c.get("/api/assistant?probe=1&tools=1").json()["data"]
        assert [x["model"] for x in r["tool_probe"]] == ["fake-modell"]
        assert r["tool_probe"][0]["verdict"] == "werkzeugfähig" and r["tool_probe"][0]["arguments"]["wert_mm"] == 42.5
        assert _Fake.seen[-1]["tools"][0]["function"]["name"] == "mass_melden"
        r = c.get("/api/assistant?probe=1&tools=1&model=fake-modell").json()["data"]
        assert r["tool_probe"][0]["verdict"] == "ruft Werkzeuge, aber fehlerhaft"
        r = c.get("/api/assistant?probe=1&tools=1").json()["data"]
        assert r["tool_probe"][0]["verdict"] == "ruft keine Werkzeuge" and r["tool_probes"]["fake-modell"]["verdict"] == "ruft keine Werkzeuge"
    finally:
        st.project.close()


def test_chat_mit_verlauf_bauen_und_servererkennung(tmp_path, worker, fake_llm):
    """Chatfenster: mehrere Runden mit Verlauf; das Modell baut mit bauen (Prüfungen + Vorschlag in einem Aufruf)."""
    _Fake.script = [
        lambda b: _call("bauen", {"commands": [{"op": "set_parameter", "id": "width", "value": 95}], "propose": True, "summary": "Breite 95",
                                  "tests": [{"id": "breit", "type": "mass", "teil": "body", "was": "x", "min": 94.9, "max": 95.1}]}),
        lambda b: {"role": "assistant", "content": "Vorschlag Breite 95 mm angelegt, Prüfung grün."},
        lambda b: {"role": "assistant", "content": "Du hattest 95 mm verlangt."},
    ]
    st, c, agent = _svc(tmp_path, worker, fake_llm)
    try:
        assert agent.get("/api/assistant/servers").status_code == 403
        srv = c.get("/api/assistant/servers").json()["data"]
        mine = next(x for x in srv["servers"] if x["endpoint"] == fake_llm)
        assert mine["reachable"] and mine["models"] == ["fake-modell"]
        assert c.post("/api/assistant/endpoint", json={"endpoint": "http://192.168.1.5:1234/v1"}).json()["errors"][0]["code"] == "FORBIDDEN"
        assert c.post("/api/assistant/endpoint", json={"endpoint": fake_llm}).json()["ok"]
        model = st.require_project().require_model()
        body = next((p.id for p in model.parts if p.role == "print"), model.parts[0].id)
        _Fake.script[0] = lambda b: _call("bauen", {"commands": [{"op": "set_parameter", "id": "width", "value": 95}], "propose": True,
                                                    "summary": "Breite 95", "tests": [{"id": "breit", "type": "mass", "teil": body, "was": "x",
                                                                                       "min": 94.9, "max": 95.1}]})
        assert c.post("/api/assistant", json={"prompt": "Mach das Gehäuse 95 mm breit", "chat": True}).json()["ok"]
        j = _wait(c)
        assert j["state"] == "fertig" and j["mode"] == "chat", j
        build_res = _last_tool(_Fake.seen[1])
        assert build_res["ok"] and build_res["data"]["ready"] and build_res["data"]["tests"][0]["status"] == "pass", build_res.get("errors")
        assert len(j["proposals"]) == 1, j
        assert c.post("/api/assistant", json={"prompt": "Was hatte ich verlangt?", "chat": True}).json()["ok"]
        j2 = _wait(c)
        hist = _Fake.seen[2]["messages"]
        assert [m["role"] for m in hist[1:4]] == ["user", "assistant", "user"] and "95 mm breit" in hist[1]["content"]
        assert [t["role"] for t in j2["chat"]] == ["user", "assistant", "user", "assistant"]
        assert j2["chat"][1]["proposals"] == j["proposals"] and "bauen" in j2["chat"][1]["tools"]
        assert c.post("/api/assistant/chat/clear").json()["data"]["chat"] == []
    finally:
        st.project.close()


def test_endpunkt_haertung_umleitung_port_und_verlauf():
    """Lokaler Server darf nicht auf fremde Rechner umleiten; kaputte Ports werden abgewiesen; Verlauf bleibt abwechselnd."""
    class Redir(BaseHTTPRequestHandler):
        def log_message(self, *a):
            pass

        def do_GET(self):
            self.send_response(302)
            self.send_header("Location", "http://192.0.2.1:9/v1/models")
            self.end_headers()
    srv = HTTPServer(("127.0.0.1", 0), Redir)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    try:
        t0 = time.time()
        with pytest.raises(CadError) as e:
            A.list_models(f"http://127.0.0.1:{srv.server_address[1]}/v1")
        assert e.value.issues[0].code == "SERVICE_UNAVAILABLE" and time.time() - t0 < 2.5  # keine Anfrage an 192.0.2.1
    finally:
        srv.shutdown()
    with pytest.raises(CadError) as e:
        A.check_endpoint("http://127.0.0.1:abc/v1")
    assert e.value.issues[0].code == "SCHEMA_INVALID"
    h = A.pair_history([{"role": "user", "content": "a"}, {"role": "assistant", "state": "fehler", "content": "x"},
                        {"role": "user", "content": "b"}, {"role": "user", "content": "c"}, {"role": "assistant", "content": "C"},
                        {"role": "user", "content": "d"}])
    assert h == [{"role": "user", "content": "c"}, {"role": "assistant", "content": "C"}]
    many = [t for i in range(10) for t in ({"role": "user", "content": f"u{i}"}, {"role": "assistant", "content": f"a{i}"})]
    h = A.pair_history(many)
    assert len(h) == 12 and h[0]["role"] == "user" and h[-1]["content"] == "a9"
