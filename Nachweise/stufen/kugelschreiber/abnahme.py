"""Abnahme der drei Stufen am Beispiel Kugelschreiber mit Druckmechanik.

Rollen wie im Betrieb: der MENSCH wählt den Druckauftrag, nimmt den Vorschlag an, legt Prüfungen fest, übernimmt den
Druckplan und gibt die Druckdatei aus (Oberflächenrechte). Der AGENT liest Regeln, baut in EINEM Aufruf, lässt den
Druckplan rechnen (Agentenrechte, kann nichts davon selbst übernehmen). Aufruf:  python abnahme.py <leerer Zielordner>
"""
import base64
import json
import math
import sys
import time
import warnings
import zipfile
from pathlib import Path

with warnings.catch_warnings():
    warnings.simplefilter("ignore")
    from fastapi.testclient import TestClient

from cadwb.service.app import State, create_app
from cadwb.service.project import create_project
from cadwb.service.worker import WorkerEngine

OUT = Path(__file__).parent
BASE = "http://127.0.0.1:18790"
M, P, F = "Bambu Lab X2D 0.4 nozzle", "0.20mm Standard @BBL X2D", "Bambu PLA Basic @BBL X2D 0.4 nozzle"
log: list[str] = []


def say(s: str) -> None:
    print(s)
    log.append(s)


def ok(r, what):
    j = r.json()
    assert j.get("ok"), f"{what}: {j.get('errors')}"
    return j["data"]


R = 5.5 / math.cos(math.radians(30))
HEX = [(round(R * math.cos(math.radians(30 + 60 * k)), 4), round(R * math.sin(math.radians(30 + 60 * k)), 4)) for k in range(6)]
hexs = {"plane": {"base": "XY", "offset": 20}, "entities": [
    {"id": f"s{i + 1}", "type": "line", "p1": list(HEX[i]), "p2": list(HEX[(i + 1) % 6])} for i in range(6)]}
kegel = {"plane": {"base": "XZ"}, "entities": [
    {"id": "achse", "type": "line", "p1": [0, 0], "p2": [0, 20], "construction": True},
    {"id": "a", "type": "line", "p1": [0, 0], "p2": [2.4, 0]}, {"id": "b", "type": "line", "p1": [2.4, 0], "p2": [5.5, 14]},
    {"id": "c", "type": "line", "p1": [5.5, 14], "p2": [5.5, 20]}, {"id": "d", "type": "line", "p1": [5.5, 20], "p2": [0, 20]},
    {"id": "e", "type": "line", "p1": [0, 20], "p2": [0, 0]}]}

COMMANDS = [
    {"op": "add_parameter", "id": "hub", "parameter": {"value": 8, "min": 4, "max": 12, "label": "Hub des Drückers"}},
    # Schaft: Sechskant (liegt flach auf dem Druckbett), Bohrung für den Drücker, Innengewinde vorn, Führungsschlitz mit Riegelkerbe
    {"op": "add_part", "part": {"id": "schaft", "label": "Schaft", "features": [
        {"id": "sechskant", "op": "extrude", "sketch": hexs, "distance": 100}]}},
    {"op": "baustein", "typ": "passung", "part": "schaft", "id": "bohrung", "art": "bohrung", "d": 6, "laenge": 100, "at": [0, 0, 20], "sitz": "gleit"},
    {"op": "baustein", "typ": "gewinde", "part": "schaft", "id": "gewinde", "art": "innen", "d": 8, "laenge": 8.75, "at": [0, 0, 20]},
    {"op": "add_feature", "part": "schaft", "feature": {"id": "schlitz", "op": "cut_box", "label": "Führungsschlitz",
                                                         "size": [4, 3.4, "hub + 3.4"], "at": [2.5, -1.7, "104.3 - hub"]}},
    {"op": "add_feature", "part": "schaft", "feature": {"id": "kerbe", "op": "cut_box", "label": "Riegelkerbe (ausgefahren verriegeln)",
                                                         "size": [4, 3.2, 3.4], "at": [2.5, -4.9, "104.3 - hub"]}},
    {"op": "update_part", "id": "schaft", "loads": [{"kind": "biegung", "axis": "Z", "note": "Schreibdruck biegt den Schaft"}]},
    # Spitze: Kegel, Außengewinde, Minenführung, Federsitz
    {"op": "add_part", "part": {"id": "spitze", "label": "Spitze", "features": [
        {"id": "kegel", "op": "revolve", "axis": "achse", "angle": 360, "sketch": kegel}]}},
    {"op": "baustein", "typ": "gewinde", "part": "spitze", "id": "gewinde", "art": "aussen", "d": 8, "laenge": 7.5, "at": [0, 0, 20]},
    {"op": "baustein", "typ": "passung", "part": "spitze", "id": "fuehrung", "art": "bohrung", "d": 3, "laenge": 27.5, "at": [0, 0, 0], "sitz": "gleit"},
    {"op": "baustein", "typ": "federsitz", "part": "spitze", "id": "federsitz", "feder_aussen": 4.5, "tiefe": 17.5, "at": [0, 0, 10]},
    # Drücker mit Querbohrung für den Mitnehmerstift (Presssitz)
    {"op": "add_part", "part": {"id": "druecker", "label": "Drücker", "features": [
        {"id": "stange", "op": "cylinder", "diameter": 6, "height": 24, "at": [0, 0, 104]},
        {"id": "kopf", "op": "add_cylinder", "diameter": 9, "height": 3, "at": [0, 0, "120 + hub"]}]}},
    {"op": "baustein", "typ": "passung", "part": "druecker", "id": "querbohrung", "art": "bohrung", "d": 3, "laenge": 3, "at": [0, 0, 106], "axis": "X", "sitz": "press"},
    {"op": "add_part", "part": {"id": "stift", "label": "Mitnehmerstift", "features": [
        {"id": "k", "op": "cylinder", "diameter": 3, "height": 6.2, "at": [0.1, 0, 106], "axis": "X"}]}},
    # Kaufteile als Referenz: Mine Ø3 × 98 mit Bund, Druckfeder 4,5 × 0,4 (in Blocknähe dargestellt)
    {"op": "add_part", "part": {"id": "mine", "label": "Mine (Kaufteil Ø3 × 98)", "role": "reference", "features": [
        {"id": "rohr", "op": "cylinder", "diameter": 3, "height": 98, "at": [0, 0, 6]},
        {"id": "bund", "op": "add_cylinder", "diameter": 4.4, "height": 1, "at": [0, 0, 26]}]}},
    {"op": "add_part", "part": {"id": "feder", "label": "Druckfeder (Kaufteil 4,5 × 0,4)", "role": "reference", "features": [
        {"id": "k", "op": "cylinder", "diameter": 4.5, "height": 8, "at": [0, 0, 10]},
        {"id": "innen", "op": "cut_cylinder", "diameter": 3.6, "height": 8, "at": [0, 0, 10]}]}},
    # Mechanik: Drücker fährt den Hub zur Spitze, Mine und Stift laufen mit, Feder drückt zurück
    {"op": "set_assembly_item", "kind": "joint", "item": {"id": "druck", "label": "Drücker", "type": "prismatic", "parent": "schaft", "child": "druecker",
                                                           "axis": "-Z", "min": 0, "max": 8, "spring": {"k": 0.25, "free": -4, "source": "Annahme für Feder 4,5 × 0,4 × 20"}}},
    {"op": "set_assembly_item", "kind": "joint", "item": {"id": "mine_mit", "type": "prismatic", "parent": "schaft", "child": "mine", "axis": "-Z", "coupled": {"joint": "druck"}}},
    {"op": "set_assembly_item", "kind": "joint", "item": {"id": "stift_mit", "type": "prismatic", "parent": "schaft", "child": "stift", "axis": "-Z", "coupled": {"joint": "druck"}}},
]
TESTS = [
    {"id": "hub", "label": "Drücker-Hub 8 mm, über den ganzen Weg frei", "type": "hub", "gelenk": "druck", "min": 8, "max": 8, "schritte": 16},
    {"id": "mine_aus", "label": "Mine fährt 2 mm aus", "type": "ueberstand", "a": "mine", "b": "spitze", "achse": "-Z", "bei": {"druck": 8}, "min": 1.9, "max": 2.1},
    {"id": "mine_ein", "label": "Mine eingefahren mindestens 5 mm in der Spitze", "type": "ueberstand", "a": "mine", "b": "spitze", "achse": "-Z", "max": -5},
    {"id": "spiel_mine", "label": "Spiel Mine/Spitze 0,2 mm", "type": "abstand", "a": "mine", "b": "spitze", "min": 0.19, "max": 0.21},
    {"id": "spiel_druecker", "label": "Spiel Drücker/Schaft 0,2 mm", "type": "abstand", "a": "druecker", "b": "schaft", "min": 0.19, "max": 0.21},
    {"id": "gewinde", "label": "Gewinde Spitze/Schaft greift mit Spiel", "type": "abstand", "a": "spitze", "b": "schaft", "min": 0.0, "max": 0.25},
    {"id": "anschlag", "label": "Kopf liegt ausgefahren am Schaft an", "type": "abstand", "a": "druecker", "b": "schaft", "bei": {"druck": 8}, "max": 0.01},
    {"id": "stift_fest", "label": "Stift sitzt im Drücker (Presssitz)", "type": "abstand", "a": "stift", "b": "druecker", "min": 0.05, "max": 0.15},
    {"id": "stift_schlitz", "label": "Stift läuft im Schlitz mit Spiel", "type": "abstand", "a": "stift", "b": "schaft", "min": 0.15, "max": 0.25},
    {"id": "kerbe", "label": "Riegelkerbe ist offen (Stift gedreht, ausgefahren)", "type": "punkt", "teil": "schaft", "punkt": [4.4, -3.3, 98], "material": False},
    {"id": "feder_frei", "label": "Feder sitzt frei im Federsitz", "type": "abstand", "a": "feder", "b": "spitze", "min": 0.0, "max": 0.35},
    {"id": "schaft_auflage", "label": "Schaft liegt flach: Auflage mindestens 400 mm²", "type": "druck", "teil": "schaft", "was": "auflage", "min": 400, "hard": False},
]


def main(target: Path) -> None:
    eng = WorkerEngine(timeout=120)
    root = create_project(target, "empty")
    st = State(eng, 18790)
    st.open_project(root)
    mensch = TestClient(create_app(st), base_url=BASE)
    assert mensch.get(f"/launch?k={st.launch_key}", follow_redirects=False).status_code == 303
    mensch.headers.update({"X-CAD-UI": "1"})
    agent = TestClient(mensch.app, base_url=BASE, headers={"X-CAD-Token": st.cli_token})
    p = st.project
    try:
        say("1 MENSCH wählt den Druckauftrag: " + " · ".join((M, P, F)))
        ok(mensch.post("/api/fertigung", json={"machine": M, "process": P, "filament": F}), "Druckauftrag")
        t0 = time.time()
        rules = ok(agent.get("/api/print/rules"), "Regeln")
        v = rules["values"]
        say(f"2 AGENT liest Regeln: Düse {v['duese']}, Mindestwand {v['wand_empfohlen']}, Spiel press/gleit/lose {v['spiel_press']}/{v['spiel_gleit']}/{v['spiel_lose']}, "
            f"Überhang bis {v['ueberhang']}°, Material {v['material']}")
        body = {"commands": COMMANDS, "tests": TESTS, "summary": "Kugelschreiber mit Druckmechanik", "propose": True,
                "image": {"views": ["iso", "vorne"], "section": {"axis": "Y", "at": 0}, "width": 560, "height": 760}}
        r = ok(agent.post("/api/agent/build", json=body), "bauen")
        dt = time.time() - t0
        (OUT / "schnitt-eingefahren.png").write_bytes(base64.b64decode(r.pop("png_b64")))
        say(f"3 AGENT baut in EINEM Aufruf ({dt:.1f} s): {len(COMMANDS)} Befehle -> {r['commands_expanded']} Schritte, Aufbau ok={r['build_ok']}, bereit={r['ready']}")
        for t in r["tests"]:
            say(f"   [{t['status']:5}] {t['label']}: {t.get('message', '')}")
        for h in r["hinweise"]:
            say("   Hinweis: " + h)
        assert r["build_ok"] and r["ready"] and all(t["status"] in ("pass", "warn") for t in r["tests"]), r.get("report")
        assert [t["test"] for t in r["tests"] if t["status"] == "warn"] == ["schaft_auflage"]   # steht noch: der Druckplan legt ihn hin
        pid = r["proposal"]["id"]
        # Gegenprobe: dieselbe Konstruktion mit zu kurzer Mine muss an den Prüfungen scheitern (kein Vorschlag)
        bad = json.loads(json.dumps(COMMANDS))
        rohr = next(c for c in bad if isinstance(c.get("part"), dict) and c["part"]["id"] == "mine")["part"]["features"][0]
        rohr["height"], rohr["at"] = 94, [0, 0, 10]
        rb = ok(agent.post("/api/agent/build", json={"commands": bad, "tests": TESTS, "propose": True}), "Gegenprobe")
        fails = [t["test"] for t in rb["tests"] if t["status"] == "fail"]
        assert not rb["ready"] and "proposal" not in rb and "mine_aus" in fails, fails
        say(f"   Gegenprobe (Mine 4 mm zu kurz): nicht bereit, kein Vorschlag, rot: {', '.join(fails)}")
        # Ausgefahren ansehen (nichts wird gespeichert)
        ra = ok(agent.post("/api/agent/build", json={"proposal": pid, "image": {"views": ["vorne"], "section": {"axis": "Y", "at": 0}, "width": 420, "height": 900}}), "Bild")
        assert agent.post(f"/api/proposals/{pid}/accept", json={}).status_code == 403
        say("4 MENSCH nimmt den Vorschlag an und legt die Prüfungen dauerhaft fest (Agent darf beides nicht: 403)")
        prop = ok(mensch.get(f"/api/proposals/{pid}"), "Vorschlag")
        ok(mensch.post(f"/api/proposals/{pid}/accept", json={"content_hash": prop["content_hash"]}), "Annahme")
        ok(mensch.post("/api/commands", json={"base_revision": p.revision, "summary": "Prüfungen übernommen",
                                              "commands": [{"op": "set_test", "test": t} for t in prop["tests"]]}), "Prüfungen")
        rep = ok(mensch.get("/api/report"), "Bericht")
        tests = [c for c in rep["checks"] if c.get("test")]
        assert len(tests) == len(TESTS) and all(c["status"] in ("pass", "warn") for c in tests) and not rep["blocking"]
        say(f"   Prüfbericht: {rep['summary']} · {len(tests)} gespeicherte Prüfungen, keine rot")
        r8 = ok(agent.post("/api/agent/build", json={"commands": [{"op": "set_joint_value", "id": "druck", "value": 8}],
                                                     "image": {"views": ["vorne"], "section": {"axis": "Y", "at": 0}, "width": 420, "height": 900}}), "ausgefahren")
        (OUT / "schnitt-ausgefahren.png").write_bytes(base64.b64decode(r8["png_b64"]))
        # Agent ändert den Hub auf 10: gespeicherte Prüfung des Menschen sperrt
        rh = ok(agent.post("/api/agent/build", json={"commands": [{"op": "set_parameter", "id": "hub", "value": 10}], "propose": True}), "Hub 10")
        assert not rh["ready"] and "proposal" not in rh
        say(f"   Agent versucht Hub 10: gesperrt durch gespeicherte Prüfung ({', '.join(t['test'] for t in rh['tests'] if t['status'] == 'fail')})")
        say("5 AGENT lässt den Druckplan rechnen (echte Schichtberechnung der besten Lagen)")
        t1 = time.time()
        ok(agent.post("/api/print/plan", json={}), "Druckplan")
        while True:
            view = ok(agent.get("/api/print/plan"), "Druckplan lesen")
            if view["status"]["state"] != "läuft":
                break
            time.sleep(0.5)
        assert view["status"]["state"] == "fertig", view["status"]
        res = view["result"]
        say(f"   fertig nach {time.time() - t1:.0f} s")
        for part, d in res["parts"].items():
            b = d["best"]
            say(f"   {d['label']}: {b['label']} {b['rotation']} – {b['sliced']['time_s'] / 60:.0f} min, {b['sliced']['weight_g']} g, "
                f"Stützanteil {b['sliced']['support_share'] * 100:.0f} %" + (f" · {b['festigkeit']['rows'][0]['text']}" if b["festigkeit"]["rows"] else ""))
            for c in d["candidates"]:
                s = c.get("sliced")
                say(f"      {'->' if c.get('chosen') else '  '} {c['label']}: " + (f"{s['time_s'] / 60:.0f} min, {s['weight_g']} g, Stütze {s['support_share'] * 100:.0f} %" if s else c.get("slice_error", "")))
        for s in res["settings"]:
            say(f"   Einstellung {s['label']}: {s['current']} -> {s['value']} ({s['reason']}; {', '.join(s['parts'])})")
        fin = res["final"]
        say(f"   Ganzer Auftrag: {fin['time_s'] / 60:.0f} min, {fin['weight_g']} g, {fin['layers']} Schichten, Stütze {'ja' if fin['support_actual'] else 'keine'}")
        assert agent.post("/api/print/plan/apply").status_code == 403 and agent.post("/api/print/plan/export").status_code == 403
        say("6 MENSCH übernimmt Lagen und Einstellungen und gibt die Druckdatei aus (Agent darf beides nicht: 403)")
        a = ok(mensch.post("/api/print/plan/apply"), "übernehmen")
        assert a.get("matches_plan") or a.get("unchanged"), a
        e = ok(mensch.post("/api/print/plan/export"), "ausgeben")
        src = p.root / e["dir"]
        man = json.loads((src / "manifest.json").read_text("utf-8"))
        with zipfile.ZipFile(src / e["file"]) as z:
            names = z.namelist()
            cfg = json.loads(z.read("Metadata/project_settings.config"))
        assert any(n.endswith(".gcode") for n in names)
        say(f"   Druckdatei: {e['file']} ({e['bytes'] / 1024:.0f} KiB, SHA-256 {e['sha256'][:16]}…) – enthält Schichtdaten und Einstellungen: "
            f"Drucker {cfg.get('printer_settings_id')}, Filament {cfg.get('filament_settings_id')}, Wandlinien {cfg.get('wall_loops')}, "
            f"Füllung {cfg.get('sparse_infill_density')} {cfg.get('sparse_infill_pattern')}, Stütze {cfg.get('enable_support')}, Rand {cfg.get('brim_type')}")
        rep = ok(mensch.get("/api/report"), "Bericht")
        assert not rep["blocking"]
        auf = next(c for c in rep["checks"] if c.get("test") == "schaft_auflage")
        assert auf["status"] == "pass", auf
        say(f"   Nach der Übernahme: {auf['message']} -> weiche Prüfung jetzt grün; Prüfbericht {rep['summary']}")
        (OUT / e["file"]).write_bytes((src / e["file"]).read_bytes())
        (OUT / "manifest.json").write_text(json.dumps(man, ensure_ascii=False, indent=1), "utf-8")
        (OUT / "model.json").write_text((p.root / "model.json").read_text("utf-8"), "utf-8")
        img = ok(agent.post("/api/render", json={"views": ["iso", "oben"], "mode": "print", "width": 640, "height": 420}), "Druckbild")
        (OUT / "drucklage.png").write_bytes(base64.b64decode(img["png_b64"]))
        say("7 Kein Druckstart: die Datei liegt im Projekt unter " + e["dir"])
        (OUT / "protokoll.txt").write_text("\n".join(log) + "\n", "utf-8")
    finally:
        p.close()
        eng.stop()


if __name__ == "__main__":
    main(Path(sys.argv[1]))
