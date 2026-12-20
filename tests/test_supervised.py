"""Launcher unter Aufsicht des Desktop-Rahmens (KOMBA Factory): Ereigniszeilen, Steuertoken, Elternprozess-Wache."""
from __future__ import annotations

import json
import os
import subprocess
import sys
import time
from pathlib import Path

import httpx

from cadwb.service.project import create_project

ROOT = Path(__file__).resolve().parents[1]
TOKEN = "kf-test-steuertoken-0123456789"


def _spawn(project: Path, tmp_path: Path, parent_pid: int | None = None) -> subprocess.Popen:
    env = {**os.environ, "KOMBA_FACTORY_SUPERVISED": "1", "KOMBA_FACTORY_CONTROL_TOKEN": TOKEN,
           "CADWB_STATE_DIR": str(tmp_path / "state"), "PYTHONPATH": str(ROOT), "PYTHONIOENCODING": "utf-8"}
    if parent_pid is not None:
        env["KOMBA_FACTORY_PARENT_PID"] = str(parent_pid)
    return subprocess.Popen([sys.executable, "-m", "cadwb.service.launcher", str(project), "--no-browser", "--print-url"],
                            stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, env=env,
                            cwd=str(tmp_path), text=True, encoding="utf-8")


def _read_until_url(p: subprocess.Popen) -> tuple[str, list[dict]]:
    events: list[dict] = []
    while True:
        line = p.stdout.readline()
        if not line:
            return "", events
        line = line.strip()
        if line.startswith("KF-EVENT "):
            events.append(json.loads(line[len("KF-EVENT "):]))
        elif line.startswith("http"):
            return line, events


def test_supervised_events_and_control_shutdown(tmp_path):
    proj = create_project(tmp_path / "Gehäuse ß", "plate")
    p = _spawn(proj, tmp_path)
    try:
        url, events = _read_until_url(p)
        assert url.startswith("http://127.0.0.1:") and "/launch?k=" in url
        assert any(e.get("event") == "project" and Path(e["path"]).resolve() == proj.resolve() for e in events)
        base = url.split("/launch")[0]
        h = {"x-kf-control": TOKEN}
        # Steuertoken darf nichts anderes: kein Lesen, keine Befehle
        assert httpx.get(base + "/api/state", headers=h, trust_env=False).status_code in (401, 403)
        assert httpx.post(base + "/api/undo", headers=h, trust_env=False).status_code == 403
        # falsches Token wird nicht als Steuerung akzeptiert
        assert httpx.post(base + "/api/shutdown", headers={"x-kf-control": "falsch"}, trust_env=False).status_code == 401
        r = httpx.post(base + "/api/shutdown", headers=h, trust_env=False)
        assert r.status_code == 200 and r.json()["data"]["stopping"] is True
        assert p.wait(timeout=30) == 0
    finally:
        if p.poll() is None:
            p.kill()


def test_supervised_parent_death_stops_service_and_frees_lock(tmp_path):
    """Stirbt der Rahmen, beendet sich der Dienst selbst geordnet und gibt die Projektsperre frei."""
    proj = create_project(tmp_path / "eltern", "plate")
    parent = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(600)"])
    p = _spawn(proj, tmp_path, parent_pid=parent.pid)
    try:
        url, _ = _read_until_url(p)
        assert url
        time.sleep(1.5)
        assert p.poll() is None, "Dienst darf bei lebendem Rahmen nicht enden"
        parent.kill()
        parent.wait()
        assert p.wait(timeout=30) == 0
        p2 = _spawn(proj, tmp_path)  # Sperre frei: zweiter Start gelingt
        try:
            url2, _ = _read_until_url(p2)
            assert url2
            httpx.post(url2.split("/launch")[0] + "/api/shutdown", headers={"x-kf-control": TOKEN}, trust_env=False)
            assert p2.wait(timeout=30) == 0
        finally:
            if p2.poll() is None:
                p2.kill()
    finally:
        for q in (p, parent):
            if q.poll() is None:
                q.kill()
