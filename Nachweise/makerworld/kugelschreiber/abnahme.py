"""MakerWorld-Abnahme am Kugelschreiber: Knopf drücken -> Mine fährt aus -> erneut betätigen -> Mine fährt ein.

Grundlage ist der geprüfte Kugelschreiber aus Nachweise/stufen/kugelschreiber (Prüfbericht dort: keine roten Prüfungen).
Dieses Skript legt eine Kopie als neues Projekt an, prüft sie erneut, wertet die Kinematik an den Endlagen aus und baut
das MakerWorld-Paket (echter Bambu-Studio-Slice mit generischem Profil, Texte, CAD-Demo mit Schnitt, Checkliste).

Ehrlich: Das Modell hat keinen Druck-Druck-Klickmechanismus (Herzkurve). Ausgefahren hält ein Mitnehmerstift in einer
Riegelkerbe, gelöst wird durch Drehen. Die Demo zeigt den Hub des Drückers mit Mine aus und wieder ein. Ob der Stift
physisch funktioniert, ist ungeprüft: es wurde nichts gedruckt.

Aufruf:  python abnahme.py <leerer Zielordner>
"""
import json
import shutil
import sys
import time
import warnings
from pathlib import Path

with warnings.catch_warnings():
    warnings.simplefilter("ignore")
    from fastapi.testclient import TestClient

from cadwb.service.app import State, create_app
from cadwb.service.project import create_project
from cadwb.service.worker import WorkerEngine

HIER = Path(__file__).parent
QUELLE = HIER.parents[1] / "stufen" / "kugelschreiber" / "model.json"
BASE = "http://127.0.0.1:18791"
log: list[str] = []


def say(s: str) -> None:
    print(s)
    log.append(s)


def ok(r, was):
    j = r.json()
    assert j.get("ok"), f"{was}: {j.get('errors')}"
    return j["data"]


def main(ziel: Path) -> int:
    ziel.mkdir(parents=True, exist_ok=True)
    root = create_project(ziel / "Kugelschreiber", "empty")
    shutil.copyfile(QUELLE, root / "model.json")
    st = State(WorkerEngine(), 18791)
    st.open_project(root)
    c = TestClient(create_app(st), base_url=BASE)
    c.get(f"/launch?k={st.launch_key}", follow_redirects=False)
    c.headers.update({"X-CAD-UI": "1"})
    try:
        say(f"1 Geprüftes Modell übernommen: {QUELLE.relative_to(HIER.parents[2])} -> neues Projekt {root}")
        rep = ok(c.get("/api/report"), "Bericht")
        s = rep["summary"]
        say(f"2 Prüfbericht der Kopie: {s} · blockierend: {rep['blocking'] or 'nichts'}")
        for t in rep["checks"]:
            if t["id"].startswith("test") or "Mine" in (t.get("label") or ""):
                if any(k in (t.get("label") or "") for k in ("Mine", "Hub", "Riegel", "Stift", "Feder")):
                    say(f"   [{t['status']:5}] {t.get('label')}: {t.get('message')}")
        kin = {}
        for q in (0.0, 8.0, 0.0):
            k = ok(c.post("/api/kinematics", json={"drive": {"druck": q}}), "Kinematik")
            kin[q] = k
        k0, k8 = kin[0.0], kin[8.0]
        mine = lambda k: next((v for j, v in (k.get("values") or {}).items() if j == "mine_mit"), None)  # noqa: E731
        say(f"3 Kinematik: Drücker 0 mm -> Mine {mine(k0)} mm · Drücker 8 mm (ausgefahren, Stift in Riegelkerbe) -> Mine {mine(k8)} mm · "
            f"zurück 0 mm -> Mine {mine(kin[0.0])} mm")
        say("   Ablauf: drücken (0 -> 8 mm) = Mine fährt aus; erneut betätigen (Stift aus der Kerbe drehen, Feder drückt zurück) = Mine fährt ein.")
        say("   Grenze: kein Druck-Druck-Klickmechanismus modelliert; die Rückstellung per Feder ist als Annahme hinterlegt (Feder 4,5 × 0,4 × 20).")
        t0 = time.time()
        env = c.post("/api/export", json={"formats": ["makerworld"], "confirm": True,
                                          "makerworld": {"drucker": "Bambu Lab X2D", "duese": "0.4", "material": "PLA",
                                                         "titel": {"de": "Kugelschreiber mit Druckmechanik", "en": "Ballpoint Pen with Push Mechanism"}}}).json()
        assert env["ok"], env["errors"]
        mw = env["data"]["makerworld"]
        out = root / "exports" / mw["dir"]
        sl = mw["slice"]
        say(f"4 MakerWorld-Paket in {time.time() - t0:.1f} s: {out}")
        if sl.get("datei"):
            sch = sl["schaetzung"]
            say(f"   Druckprofil: {sl['datei']} · {sl['profile']['machine']} · {sl['profile']['process']} · {sl['profile']['filament']} · Platte {sl['platte']}")
            say(f"   Slicer ({sl['engine']}): {sch['zeit_s'] / 60:.0f} min, {sch['gewicht_g']:.1f} g, {sch['schichten']} Schichten, Stützen {'ja' if sl['stuetzen'] else 'nein'}")
            say(f"   Gegenprobe (Projekt-3MF erneut geöffnet und geslict): {'bestanden' if sl['gegenprobe']['ok'] else sl['gegenprobe']}")
            say(f"   Slicer-Warnungen: {[w['text'] for w in sl['warnungen']] or 'keine'} · Objekte: {sl['objekte']}")
        else:
            say(f"   Druckprofil/Slice offen: {sl.get('grund')}")
        d = mw["demo"] or {}
        say(f"5 CAD-Demo: {d.get('datei')} · Gelenk {d.get('gelenk')} {d.get('von')}–{d.get('bis')} mm · {d.get('bilder')} Bilder, "
            f"{(d.get('dauer_ms') or 0) / 1000:.1f} s · Schnitt: {'ja' if d.get('schnitt') else 'nein'} · bewegt: {d.get('bewegt')}")
        say(f"6 Texte: „{mw['titel']}“ / „{mw['titel_de']}“ · {len(mw['tags'])} Tag-Kandidaten, Auswahl {mw['tags_auswahl']}")
        say(f"7 Revision {mw['revision']}: Konsistenz {mw['konsistenz']}")
        man = json.loads((out / "manifest_makerworld.json").read_text(encoding="utf-8"))
        say(f"8 Dateien: {sorted(man['dateien'])}")
        say("9 Stand: CAD geprüft" + (", geslict" if sl.get("datei") else "") + ". Nicht gedruckt, nicht funktional geprüft, nicht veröffentlicht.")
        for f in ("demo.gif", "MakerWorld.txt", "CHECKLISTE.md"):
            shutil.copyfile(out / f, HIER / f)
        if sl.get("datei"):
            shutil.copyfile(out / sl["datei"], HIER / sl["datei"])
        (HIER / "protokoll.txt").write_text("\n".join(log) + "\n", encoding="utf-8")
        return 0
    finally:
        st.project.close()
        st.engine.stop()


if __name__ == "__main__":
    sys.exit(main(Path(sys.argv[1])))
