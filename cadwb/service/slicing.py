"""Fertigungsstand eines Projekts und Schichtaufträge im Hintergrund.

- `fertigung.json` im Projekt hält die bewusst gewählten Profile samt Fingerabdruck (eigene Fertigungsrevision,
  getrennt von Modell und Anmerkungen). Ändert sich ein installiertes Profil, gilt der Stand als abweichend,
  bis der Benutzer ihn bestätigt. Nur die Oberfläche darf diese Datei ändern.
- Ein Ergebnis trägt Modellrevision, Drucklagen (in der Revision enthalten), Profil-Fingerabdruck und
  Engineversion als Schlüssel. Passt der Schlüssel nicht mehr zum aktuellen Stand, ist es veraltet und wird nie
  als aktuell angezeigt. Ein neuer Auftrag bricht den laufenden ab; verspätete Ergebnisse werden verworfen.
- Notizen und Anmerkungen gehören nicht zum Schlüssel: sie lösen kein neues Slicing aus.
"""
from __future__ import annotations

import hashlib
import shutil
import threading
import time
from pathlib import Path
from typing import Any

from ..core.commands import revision_of
from ..core.errors import CadError
from ..core.jsonio import atomic_write_json, load_file
from ..core.model import dump_model
from ..fab import bambu

FILE = "fertigung.json"
KEEP_JOBS = 2


def _default() -> dict[str, Any]:
    return {"schema_version": 1, "machine": None, "process": None, "filament": None, "overrides": {},
            "fingerprints": {}, "engine_version": None}


def _num(v: Any) -> float | None:
    try:
        return float(str(v).rstrip("%"))
    except (TypeError, ValueError):
        return None


def _one(v: Any) -> Any:
    """Listenwert (je Extruder/Variante) als ein Wert, wenn alle Einträge gleich sind."""
    if isinstance(v, list):
        return v[0] if v and all(x == v[0] for x in v) else v
    return v


class Fertigung:
    """Lesen/Schreiben von fertigung.json und Profilauflösung."""

    def __init__(self, project: Any):
        self.p = project

    @property
    def path(self) -> Path:
        return self.p.root / FILE

    def settings(self) -> dict[str, Any]:
        if not self.path.exists():
            return _default()
        d = load_file(self.path)
        if not isinstance(d, dict) or d.get("schema_version") != 1:
            raise CadError("SCHEMA_INVALID", f"{FILE} hat ein unbekanntes Format", hint="Datei prüfen oder entfernen")
        return {**_default(), **d}

    def resolve(self, s: dict[str, Any] | None = None) -> tuple[bambu.Engine, dict[str, bambu.Profile]]:
        s = s or self.settings()
        e = bambu.require_engine()
        missing = [k for k in ("machine", "process", "filament") if not s.get(k)]
        if missing:
            raise CadError("PROFILE_MISSING", "Kein vollständiges Druckprofil gewählt: " + ", ".join(missing),
                           hint="Unter Drucken Maschine, Prozess und Filament wählen")
        prof = {k: bambu.resolve_profile(e, k, s[k]) for k in ("machine", "process", "filament")}
        m = prof["machine"].name
        mchain = bambu.compat_names(e, prof["machine"])  # eigener Drucker ist kompatibel wie sein Systemprofil
        for k in ("process", "filament"):
            comp = prof[k].data.get("compatible_printers") or []
            if comp and not (mchain & set(comp)):
                raise CadError("PROFILE_INVALID", f"{k.capitalize()} „{prof[k].name}“ ist laut Profil nicht für „{m}“ freigegeben")
        ov = s.get("overrides") or {}
        prof["process"] = bambu.apply_overrides(prof["process"], ov, "process")
        prof["filament"] = bambu.apply_overrides(prof["filament"], ov, "filament")
        noz = _num(_one(prof["machine"].data.get("nozzle_diameter")))
        for k in ("layer_height", "initial_layer_print_height"):
            lh = _num(_one(prof["process"].data.get(k)))
            if noz and lh and lh > 0.8 * noz + 1e-9:
                raise CadError("OUT_OF_RANGE", f"{bambu.OVERRIDE_SPEC[k]['label']} {lh:g} mm > 80 % der Düse {noz:g} mm",
                               hint="Kleinere Schichthöhe oder Maschinenprofil mit größerer Düse wählen")
        return e, prof

    def status(self) -> dict[str, Any]:
        e = bambu.find_engine()
        s = self.settings()
        out: dict[str, Any] = {"engine": e.info() if e else None, "settings": s, "profile_state": "ungewählt",
                               "changed": [], "limits": None, "threshold_deg": None, "fingerprint": None}
        if e is None:
            out["profile_state"] = "keine Engine"
            return out
        if not all(s.get(k) for k in ("machine", "process", "filament")):
            return out
        try:
            e, prof = self.resolve(s)
        except CadError as err:
            out["profile_state"] = "ungültig"
            out["profile_error"] = err.to_list()
            return out
        fps = {k: prof[k].fingerprint for k in prof}
        changed = [k for k in fps if s.get("fingerprints", {}).get(k) not in (None, fps[k])]
        if s.get("engine_version") and s["engine_version"] != e.version:
            changed.append("engine")
        out["changed"] = changed
        out["profile_state"] = "abweichend" if changed else "aktuell"
        out["limits"] = bambu.machine_limits(prof["machine"])
        out["threshold_deg"] = _threshold(prof["process"])
        out["fingerprint"] = bambu.fingerprint(e, list(prof.values()), s.get("overrides") or {})
        out["chain"] = {k: prof[k].chain for k in prof}
        out["process_values"] = {k: bambu.process_value(prof["process"], k) for k in
                                 ("layer_height", "initial_layer_print_height", "wall_loops", "enable_support", "support_type", "support_threshold_angle",
                                  "sparse_infill_density")}
        out["nozzle"] = (prof["machine"].data.get("nozzle_diameter") or [None])[0]
        # E-01: alle einstellbaren Werte mit Profilwert, Überschreibung, wirksamem Wert, Bereich und Gruppe
        raw = {"process": bambu.resolve_profile(e, "process", s["process"]), "filament": bambu.resolve_profile(e, "filament", s["filament"])}
        ov = s.get("overrides") or {}
        out["values"] = [{"key": k, **{x: sp[x] for x in ("kind", "group", "label", "unit", "type")},
                          "range": list(sp["range"]), "profile": _one(raw[sp["kind"]].data.get(k)),
                          "override": ov.get(k), "effective": _one(prof[sp["kind"]].data.get(k))}
                         for k, sp in bambu.OVERRIDE_SPEC.items()]
        out["machine_values"] = {"Bauraum": bambu.machine_limits(prof["machine"]), "Düse": out["nozzle"],
                                 "Druckhöhe": bambu.process_value(prof["machine"], "printable_height")}
        lw = bambu.process_value(prof["process"], "outer_wall_line_width") or bambu.process_value(prof["process"], "line_width")
        try:
            lwf = float(lw) if lw is not None and not str(lw).endswith("%") else None
        except ValueError:
            lwf = None
        out["walls"] = {"line_width": lwf, "source": f"Profil „{s.get('process')}“: outer_wall_line_width"} if lwf else None
        return out

    def save(self, machine: str | None, process: str | None, filament: str | None, overrides: dict[str, Any]) -> dict[str, Any]:
        self.p._require_writable()
        s = _default()
        ov = {k: bambu.normalize_override(k, v) for k, v in (overrides or {}).items() if v is not None and v != ""}
        s.update({"machine": machine, "process": process, "filament": filament, "overrides": ov})
        if machine and process and filament:
            e, prof = self.resolve(s)  # prüft Existenz, Kompatibilität, Skripte, erlaubte Varianten
            s["fingerprints"] = {k: prof[k].fingerprint for k in prof}
            s["engine_version"] = e.version
        atomic_write_json(self.path, s)
        return self.status()


def _threshold(proc: bambu.Profile) -> float | None:
    v = bambu.process_value(proc, "support_threshold_angle")
    try:
        f = float(v)
    except (TypeError, ValueError):
        return None
    return f if f > 0 else None  # 0 = Engine-Automatik: keine eigene Schwelle erfinden


class SliceJobs:
    """Höchstens ein laufender Auftrag je Dienst; neuer Auftrag ersetzt den alten."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._gen = 0
        self.status: dict[str, Any] = {"state": "leer"}
        self.result: dict[str, Any] | None = None
        self._layers: list[dict[str, Any]] = []

    # Schlüssel des aktuellen Stands (ohne Notizen/Anmerkungen)
    @staticmethod
    def key_for(project: Any, fp: str | None, parts: list[str] | None) -> str:
        h = hashlib.sha256(f"{project.revision}|{fp}|{sorted(parts) if parts else '*'}".encode())
        return h.hexdigest()[:16]

    def view(self, project: Any, fert: Fertigung) -> dict[str, Any]:
        st = fert.status()
        cur_key = self.key_for(project, st.get("fingerprint"), (self.result or {}).get("parts_requested"))
        with self._lock:
            status = dict(self.status)
            res = self.result
        out: dict[str, Any] = {"status": status, "fertigung": st}
        if res is not None:
            current = res["key"] == cur_key and st.get("profile_state") == "aktuell"
            out["result_state"] = "aktuell" if current else "veraltet"
            if current:
                out["result"] = res
            else:
                # Nur Kennzahlen des alten Laufs, ausdrücklich als veraltet markiert, nie Overlay/Schichten
                out["stale"] = {"revision": res["revision"], "reason": _stale_reason(res, project, st)}
        return out

    def layer_z(self, project: Any, fert: Fertigung) -> list[float] | None:
        """z der Schichten des aktuellen Ergebnisses (sonst None: nie veraltete Schichten verwenden)."""
        if self.view(project, fert).get("result_state") != "aktuell":
            return None
        with self._lock:
            return [float(L["z"]) for L in self._layers if L.get("z") is not None]

    def layer(self, project: Any, fert: Fertigung, index: int) -> dict[str, Any]:
        v = self.view(project, fert)
        if v.get("result_state") != "aktuell":
            raise CadError("STALE", "Kein aktuelles Schichtergebnis", hint="Schichten neu berechnen")
        with self._lock:
            layers = self._layers
        if not 0 <= index < len(layers):
            raise CadError("NOT_FOUND", f"Schicht {index} existiert nicht ({len(layers)} Schichten)")
        return bambu.encode_layer(layers[index])

    def cancel(self) -> dict[str, Any]:
        with self._lock:
            self._gen += 1
            if self.status.get("state") == "läuft":
                self.status = {**self.status, "state": "abgebrochen", "finished": time.time()}
            return dict(self.status)

    def start(self, project: Any, fert: Fertigung, parts: list[str] | None, confirm_version: str | None) -> dict[str, Any]:
        e, prof = fert.resolve()
        st = fert.status()
        if st["profile_state"] != "aktuell":
            raise CadError("PROFILE_CHANGED", "Installierte Profile oder Engine weichen vom gewählten Stand ab: " + ", ".join(st["changed"]),
                           hint="Profilstand unter Drucken bewusst bestätigen")
        if not e.pinned and confirm_version != e.version:
            raise CadError("ENGINE_VERSION", f"Engineversion {e.version} ist nicht die geprüfte ({', '.join(bambu.PINNED_VERSIONS)})",
                           hint="Abweichende Version bewusst bestätigen (confirm_version)")
        model = project.require_model()
        md = dump_model(model)
        rev = project.revision
        key = self.key_for(project, st["fingerprint"], parts)
        with self._lock:
            if self.result and self.result["key"] == key and self.status.get("state") == "fertig":
                return dict(self.status)
            self._gen += 1
            gen = self._gen
            self.status = {"state": "läuft", "key": key, "revision": rev, "started": time.time(), "step": "Druck-STL"}
        work_root = project.root / ".cad" / "slices"
        t = threading.Thread(target=self._run, name="slice", daemon=True,
                             args=(gen, key, rev, md, parts, project, e, prof, st, work_root))
        t.start()
        return dict(self.status)

    def _alive(self, gen: int) -> bool:
        return self._gen == gen

    def _set(self, gen: int, **kw: Any) -> bool:
        with self._lock:
            if self._gen != gen:
                return False
            self.status.update(kw)
            return True

    def _run(self, gen: int, key: str, rev: str, md: dict[str, Any], parts: list[str] | None, project: Any,
             e: bambu.Engine, prof: dict[str, bambu.Profile], st: dict[str, Any], work_root: Path) -> None:
        work = work_root / key
        try:
            shutil.rmtree(work, ignore_errors=True)
            work.mkdir(parents=True, exist_ok=True)
            pc = project.engine.call("printcheck", timeout=120, model_data=md, threshold_deg=st["threshold_deg"],
                                     limits=st["limits"])
            sel = [pid for pid, v in pc["parts"].items() if parts is None or pid in parts]
            too_big = [pid for pid in sel if pc["parts"][pid].get("fits") and not pc["parts"][pid]["fits"]["ok"]]
            run_parts = [pid for pid in sel if pid not in too_big and pc["parts"][pid].get("ok")]
            excluded = [{"id": pid, "reason": "; ".join(pc["parts"][pid]["fits"]["reasons"])} for pid in too_big]
            if not run_parts:
                raise CadError("CHECK_FAILED", "Kein Druckteil passt in den Bauraum", ids=too_big)
            if not self._set(gen, step="Druck-STL"):
                return
            stl = project.engine.call("print_stl", timeout=120, model_data=md, out_dir=str(work / "stl"), parts=run_parts)
            if not self._set(gen, step="Schichtberechnung"):
                return
            run = bambu.run_slice(e, work / "job", [work / "stl" / f["file"] for f in stl["files"]],
                                  prof["machine"], prof["process"], prof["filament"], cancel=lambda: not self._alive(gen))
            if not self._set(gen, step="Auswertung"):
                return
            g = bambu.parse_gcode(run["gcode"], prof["filament"])
            layers = g.pop("layers")
            r = run["result"]
            plate = (r.get("sliced_plates") or [{}])[0]
            times = {k: round(v, 1) for k, v in (plate.get("feature_type_times") or {}).items()}
            support_actual = any(f.startswith("Support") for f in g["features"])
            predicted = {pid: {"ueberhang_mm2": v["area_mm2"].get("ueberhang"), "first_z": v["first_z"].get("ueberhang")}
                         for pid, v in pc["parts"].items() if pid in run_parts}
            first = {f: bambu.first_layer_with(layers, f) for f in ("Support", "Bridge", "Overhang wall", "Internal Bridge")}
            result = {
                "key": key, "revision": rev, "parts_requested": parts, "parts": run_parts, "excluded": excluded,
                "engine": e.info(), "profiles": {k: {"name": prof[k].name, "fingerprint": prof[k].fingerprint,
                                                     "chain": prof[k].chain} for k in prof},
                "overrides": st["settings"].get("overrides") or {}, "fingerprint": st["fingerprint"],
                "seconds": run["seconds"], "summary": g, "feature_times_s": times,
                "time_source": "Engine (Bambu Studio Schätzung)",
                "support": {"enabled_in_profile": bambu.process_value(prof["process"], "enable_support"),
                            "predicted": predicted, "actual": support_actual,
                            "actual_source": "Bahnen vom Typ Support in den Engine-Schichten"},
                "first_layers": {k: v for k, v in first.items() if v},
                "objects": plate.get("objects"), "limits": st["limits"], "created": time.time(),
                "files": {"gcode": str(run["gcode"].relative_to(project.root)),
                          "gcode_3mf": str((work / "job" / "out" / "plate.gcode.3mf").relative_to(project.root))},
            }
            with self._lock:
                if self._gen != gen:
                    return  # verspätet: verwerfen
                self.result = result
                self._layers = layers
                self.status = {"state": "fertig", "key": key, "revision": rev, "finished": time.time(), "seconds": run["seconds"]}
            _prune(work_root, keep=key)
        except CadError as err:
            self._set(gen, state="fehler", errors=err.to_list(), finished=time.time())
        except Exception as ex:  # noqa: BLE001
            self._set(gen, state="fehler", finished=time.time(),
                      errors=[{"code": "INTERNAL", "path": "", "message": f"{type(ex).__name__}: {ex}"}])


def _stale_reason(res: dict[str, Any], project: Any, st: dict[str, Any]) -> str:
    if res["revision"] != project.revision:
        return "Modell oder Drucklage geändert"
    if res.get("fingerprint") != st.get("fingerprint"):
        return "Profil, Düse oder Druckvariante geändert"
    if st.get("profile_state") != "aktuell":
        return "Profilstand abweichend"
    return "Teileauswahl geändert"


def _prune(root: Path, keep: str) -> None:
    try:
        dirs = sorted((d for d in root.iterdir() if d.is_dir()), key=lambda d: d.stat().st_mtime, reverse=True)
    except OSError:
        return
    for d in dirs[KEEP_JOBS:]:
        if d.name != keep:
            shutil.rmtree(d, ignore_errors=True)


def presets_for(machine: str | None) -> dict[str, Any]:
    e = bambu.find_engine()
    if e is None:
        return {"engine": None, "machine": [], "process": [], "filament": []}
    p = bambu.list_presets(e)
    if machine:
        try:
            chain = bambu.compat_names(e, bambu.resolve_profile(e, "machine", machine))
        except CadError:
            chain = {machine}
        for k in ("process", "filament"):
            p[k] = [x for x in p[k] if not x.get("compatible_printers") or chain & set(x["compatible_printers"])]
    return {"engine": e.info(), **p}




def compare_print(project: Any, fert: Fertigung, models: dict[str, Any], slice_too: bool = True) -> dict[str, Any]:
    """Leitfall 1: Ausgangs- und Variantenstand mit identischen Randbedingungen (gleiches Profil, gleiche Engine) vergleichen.

    Je Stand: Schnellprüfung (Überhangfläche), frei beginnende Schichten, optional echte Schichtberechnung
    (Druckzeit, Material, tatsächliche Stütze). Ergebnisse tragen Revision und Profil-Fingerabdruck.
    """
    st = fert.status()
    if st.get("profile_state") != "aktuell":
        raise CadError("PROFILE_MISSING", "Druckvergleich braucht ein aktuelles, vollständiges Druckprofil",
                       hint="Unter Drucken Maschine, Prozess und Filament wählen")
    e, prof = fert.resolve()
    pv = st.get("process_values") or {}

    def num(v: Any) -> float | None:
        try:
            return float(v[0] if isinstance(v, list) else v)
        except (TypeError, ValueError, IndexError):
            return None
    out: dict[str, Any] = {"fingerprint": st["fingerprint"], "profiles": {k: prof[k].name for k in prof}, "engine": e.info(), "states": {}}
    for name, model in models.items():
        md = dump_model(model)
        rev = revision_of(model)
        pc = project.engine.call("printcheck", timeout=120, model_data=md, threshold_deg=st["threshold_deg"], limits=st["limits"], walls=st.get("walls"))
        isl = project.engine.call("islands", timeout=120, model_data=md, layer_z=None,
                                  first_layer=num(pv.get("initial_layer_print_height")), layer_height=num(pv.get("layer_height")))
        parts = [pid for pid, v in pc["parts"].items() if v.get("ok") and (not v.get("fits") or v["fits"]["ok"])]
        row: dict[str, Any] = {
            "revision": rev,
            "ueberhang_mm2": round(sum((v.get("area_mm2") or {}).get("ueberhang") or 0 for v in pc["parts"].values() if v.get("ok")), 1),
            "inseln": len(isl["findings"]), "parts": parts,
        }
        if slice_too and parts:
            work = project.root / ".cad" / "slices" / f"cmp-{rev[:16]}-{st['fingerprint'][:8]}"
            shutil.rmtree(work, ignore_errors=True)
            stl = project.engine.call("print_stl", timeout=120, model_data=md, out_dir=str(work / "stl"), parts=parts)
            run = bambu.run_slice(e, work / "job", [work / "stl" / f["file"] for f in stl["files"]],
                                  prof["machine"], prof["process"], prof["filament"])
            g = bambu.parse_gcode(run["gcode"], prof["filament"])
            g.pop("layers", None)
            row.update(time_s=g.get("model_time_s") or g.get("total_time_s"), weight_g=g.get("weight_g"), weight_source=g.get("weight_source"),
                       filament_mm=g.get("filament_length_mm"), layers=g.get("layer_count"),
                       support_actual=any(f.startswith("Support") for f in g["features"]),
                       time_source="Engine (Bambu Studio Schätzung)")
            shutil.rmtree(work, ignore_errors=True)
        out["states"][name] = row
    a, b = out["states"].get("ausgang"), out["states"].get("variante")
    if a and b:
        out["delta"] = {k: (None if a.get(k) is None or b.get(k) is None else round(b[k] - a[k], 2))
                        for k in ("ueberhang_mm2", "inseln", "time_s", "weight_g", "filament_mm")}
    return out
