"""PERF-05: Dauerlauf ohne Speicherwachstum und ohne Prozessreste.

300 warme Maßänderungen über den echten Dienst (Übernahme, Aufbau mit Netz, Prüfbericht), Speicher (RSS) von
Dienst und CAD-Worker alle 25 Schritte; danach Worker beenden und auf Restprozesse prüfen.
Aufruf: .venv/Scripts/python.exe tools/speicher_dauerlauf.py  ->  Nachweise/leistung/speicher.json
"""
from __future__ import annotations

import json
import os
import sys
import tempfile
import time
from pathlib import Path

import psutil

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))


def main() -> None:
    from fastapi.testclient import TestClient

    from cadwb.service.app import State, create_app
    from cadwb.service.project import create_project
    from cadwb.service.worker import WorkerEngine

    tmp = Path(tempfile.mkdtemp(prefix="kf-speicher-"))
    w = WorkerEngine(timeout=60)
    root = create_project(tmp / "Dauerlauf", "enclosure")
    st = State(w, 18798)
    st.open_project(root)
    c = TestClient(create_app(st), base_url="http://127.0.0.1:18798")
    c.get(f"/launch?k={st.launch_key}", follow_redirects=False)
    c.headers.update({"X-CAD-UI": "1"})
    me = psutil.Process(os.getpid())
    samples = []
    t0 = time.time()
    N = 300
    for i in range(N + 1):
        r = c.get("/api/state").json()["revision"]
        j = c.post("/api/commands", json={"base_revision": r, "commands": [{"op": "set_parameter", "id": "height", "value": 24 + i % 7}]}).json()
        assert j["ok"], j
        c.get("/api/build")
        c.get("/api/report")
        if i % 25 == 0:
            wp = psutil.Process(w.status()["pid"])
            samples.append({"schritt": i, "dienst_mb": round(me.memory_info().rss / 2**20, 1), "worker_mb": round(wp.memory_info().rss / 2**20, 1)})
    secs = time.time() - t0
    wpid = w.status()["pid"]
    kids_before = [p.pid for p in me.children(recursive=True)]
    st.project.close()
    w.stop()
    time.sleep(1.0)
    rest = [p for p in kids_before if psutil.pid_exists(p) and psutil.Process(p).status() != psutil.STATUS_ZOMBIE]
    warm = [s for s in samples if s["schritt"] >= 50]
    out = {"schritte": N, "sekunden": round(secs, 1), "proben": samples,
           "worker_wachstum_mb_ab_schritt_50": round(warm[-1]["worker_mb"] - warm[0]["worker_mb"], 1),
           "dienst_wachstum_mb_ab_schritt_50": round(warm[-1]["dienst_mb"] - warm[0]["dienst_mb"], 1),
           "worker_pid": wpid, "restprozesse_nach_stopp": rest}
    d = ROOT / "Nachweise" / "leistung"
    d.mkdir(parents=True, exist_ok=True)
    (d / "speicher.json").write_text(json.dumps(out, indent=1, ensure_ascii=False), encoding="utf-8")
    print(json.dumps({k: v for k, v in out.items() if k != "proben"}, ensure_ascii=False))


if __name__ == "__main__":
    main()
