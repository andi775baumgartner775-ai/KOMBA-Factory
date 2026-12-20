"""A-23: 3D-Maus – Berichte, Wiederverbinden, Rechte, echtes Gerät (falls angeschlossen)."""
import os
import struct
import threading
import time

import pytest

from cadwb.service import spacemouse as S


def rep(rid, *vals):
    return bytes([rid]) + struct.pack("<" + "h" * len(vals), *vals)


def test_reports_six_axes_and_buttons():
    st = {"axes": [0] * 6, "buttons": []}
    assert S.parse_report(rep(1, 10, -20, 30), st) and st["axes"] == [10, -20, 30, 0, 0, 0]
    assert S.parse_report(rep(2, -1, 2, -350), st) and st["axes"] == [10, -20, 30, -1, 2, -350]
    assert S.parse_report(rep(1, 1, 2, 3, 4, 5, 6), st) and st["axes"] == [1, 2, 3, 4, 5, 6]     # kombinierter Bericht (12 Byte)
    assert S.parse_report(bytes([3, 0b101, 0, 0, 0]), st) and st["buttons"] == [0, 2]
    assert not S.parse_report(bytes([0x17, 80]), st) and not S.parse_report(b"", st)            # Akku: keine Bewegung
    assert st["battery"] == 80


def test_real_receiver_report_with_outliers_is_clamped():
    """Echter Mitschnitt SpaceMouse Wireless Receiver (PID C62F, Akku 1 %): Werte weit über dem Deskriptorbereich ±350."""
    st = {"axes": [0] * 6, "buttons": []}
    assert S.parse_report(bytes.fromhex("01a60106fe59335aff59ff1000"), st)
    assert st["axes"] == [350, -350, 350, -166, -167, 16] and st["clipped"] == 1
    assert S.parse_report(bytes.fromhex("014200f0ff2503e9ffcc00bc04"), st)       # rz 1212 -> 350
    assert st["axes"] == [66, -16, 350, -23, 204, 350] and st["clipped"] == 2
    S.parse_report(bytes.fromhex("17010100000000000000000000"), st)
    assert st["battery"] == 1


def test_reconnect_after_unplug(monkeypatch):
    calls = {"find": 0}
    plugged = threading.Event()
    plugged.set()

    def find():
        calls["find"] += 1
        return {"path": "x", "report_len": 13, "name": "Test", "vid": "256f", "pid": "c62f", "usage": "multi-axis"} if plugged.is_set() else None

    def read(path, n, feed, stop):
        feed(rep(1, 5, 6, 7, 8, 9, 10))
        while plugged.is_set() and not stop.is_set():
            time.sleep(0.01)
        raise OSError("weg")
    monkeypatch.setattr(S, "_find_device", find)
    monkeypatch.setattr(S, "_read_loop", read)
    monkeypatch.setattr(S.os, "name", "nt")
    monkeypatch.delenv("CADWB_NO_SPACEMOUSE", raising=False)
    sm = S.SpaceMouse()
    sm.start()
    try:
        for _ in range(200):
            if sm.view()["axes"] == [5, 6, 7, 8, 9, 10]:
                break
            time.sleep(0.01)
        v = sm.view()
        assert v["connected"] and v["device"]["name"] == "Test" and v["axes"] == [5, 6, 7, 8, 9, 10]
        plugged.clear()                                  # abgezogen: getrennt, Achsen auf null
        for _ in range(300):
            if not sm.view()["connected"]:
                break
            time.sleep(0.01)
        v = sm.view()
        assert not v["connected"] and v["axes"] == [0] * 6 and "getrennt" in v["error"]
        plugged.set()                                    # wieder eingesteckt: neu verbunden
        for _ in range(500):
            if sm.view()["connected"] and sm.view()["reconnects"] >= 1:
                break
            time.sleep(0.01)
        assert sm.view()["connected"] and sm.view()["reconnects"] == 1
    finally:
        sm.stop()
        plugged.clear()


def test_endpoint_is_ui_only_and_debug_injection(tmp_path, monkeypatch):
    import warnings
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        from fastapi.testclient import TestClient
    from cadwb.service.app import State, create_app
    from cadwb.service.project import create_project
    from cadwb.service.worker import InProcessEngine
    monkeypatch.setenv("CADWB_DEBUG", "1")
    monkeypatch.setenv("CADWB_NO_SPACEMOUSE", "1")
    st = State(InProcessEngine(), 18771)
    st.open_project(create_project(tmp_path / "SM", "empty"))
    base = "http://127.0.0.1:18771"
    c = TestClient(create_app(st), base_url=base)
    assert c.get(f"/launch?k={st.launch_key}", follow_redirects=False).status_code == 303
    c.headers.update({"X-CAD-UI": "1"})
    agent = TestClient(c.app, base_url=base, headers={"X-CAD-Token": st.cli_token})
    try:
        assert agent.get("/api/spacemouse").status_code == 403
        v = c.get("/api/spacemouse").json()["data"]
        assert v["supported"] is False and v["connected"] is False
        v = c.post("/api/debug/spacemouse", json={"connected": True, "reports": [rep(1, 100, 0, -50, 0, 0, 200).hex()]}).json()["data"]
        assert v["connected"] and v["axes"] == [100, 0, -50, 0, 0, 200] and v["seq"] == 1
    finally:
        st.project.close()


@pytest.mark.skipif(os.name != "nt", reason="nur Windows")
def test_real_device_is_found_and_opened_read_only_if_present():
    dev = S._find_device()
    if dev is None:
        pytest.skip("keine 3D-Maus angeschlossen")
    assert dev["vid"] in ("256f", "046d") and dev["usage"] == "multi-axis" and dev["report_len"] >= 7
    stop = threading.Event()
    err = []
    th = threading.Thread(target=lambda: _safe(lambda: S._read_loop(dev["path"], dev["report_len"], lambda b: None, stop), err))
    th.start()
    time.sleep(0.6)                                       # öffnen + lesen ohne Fehler, dann sauber beenden
    stop.set()
    th.join(3)
    assert not th.is_alive() and not err, err


def _safe(fn, err):
    try:
        fn()
    except Exception as e:  # noqa: BLE001
        err.append(repr(e))


@pytest.mark.skipif(os.name != "nt", reason="nur Windows")
def test_offline_speech_recognition_and_ui_only(tmp_path, monkeypatch):
    """B-07: Erkennung mit Windows Desktop Speech, offline; nur die Oberfläche darf Audio senden."""
    import base64
    import warnings
    from pathlib import Path
    from cadwb.service import speech
    if not speech.available()["available"]:
        pytest.skip("kein deutscher Offline-Erkenner installiert")
    wav = (Path(__file__).parent / "data" / "sprache_wand.wav").read_bytes()
    r = speech.transcribe(wav)
    assert "Wand" in r["text"] and r["recognizer"].startswith("MS-1031") and r["culture"] == "de-DE"
    with pytest.raises(Exception):
        speech.transcribe(b"kein wav")
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        from fastapi.testclient import TestClient
    from cadwb.service.app import State, create_app
    from cadwb.service.project import create_project
    from cadwb.service.worker import InProcessEngine
    st = State(InProcessEngine(), 18772)
    st.open_project(create_project(tmp_path / "Sp", "empty"))
    base = "http://127.0.0.1:18772"
    c = TestClient(create_app(st), base_url=base)
    c.get(f"/launch?k={st.launch_key}", follow_redirects=False)
    c.headers.update({"X-CAD-UI": "1"})
    agent = TestClient(c.app, base_url=base, headers={"X-CAD-Token": st.cli_token})
    try:
        body = {"data": base64.b64encode(wav).decode()}
        assert agent.post("/api/speech/transcribe", json=body).status_code == 403
        assert agent.get("/api/speech").status_code == 403
        j = c.post("/api/speech/transcribe", json=body).json()
        assert j["ok"] and "Wand" in j["data"]["text"]
        tmpdir = Path(__import__("tempfile").gettempdir())
        assert not list(tmpdir.glob("kf-sprache-*.wav"))           # Aufnahme nach der Erkennung gelöscht
    finally:
        st.project.close()
