"""Druckplan (Stufe 3): je Druckteil die beste Drucklage finden, die besten Kandidaten echt schneiden,
Einstellungen begründet empfehlen und den ganzen Auftrag mit Empfehlung als geprüfte 3MF berechnen.

Der Plan ändert nichts am Projekt. Übernehmen (Drucklagen + Einstellungen) und Ausgeben löst nur der Mensch aus.
Gedruckt wird nie von hier aus.
"""
from __future__ import annotations

import hashlib
import json
import shutil
import threading
import time
from pathlib import Path
from typing import Any

from ..core.commands import apply_commands, parse_commands, revision_of
from ..core.errors import CadError
from ..core.model import dump_model
from ..fab import bambu
from ..fab.rules import design_rules, material_key
from .slicing import Fertigung, _num, _one

TOP_N = 3
URTEIL = {"fest": 0, "mittel": 1, "schwach": 2}


def filament_type(prof: dict[str, bambu.Profile]) -> str | None:
    v = _one(prof["filament"].data.get("filament_type"))
    return str(v) if v else None


def rules_for(project: Any) -> dict[str, Any]:
    fert = Fertigung(project)
    st = fert.status()
    ft = None
    if st.get("profile_state") == "aktuell":
        _, prof = fert.resolve()
        ft = filament_type(prof)
    return design_rules(st, ft)


def _with_pose(model: Any, part: str, rotation: list[float]) -> Any:
    return apply_commands(model, parse_commands([{"op": "set_pose", "part": part, "kind": "print", "pose": {"rotation": list(rotation)}}]), "user")


def recommend_settings(st: dict[str, Any], parts: dict[str, Any], material: str | None) -> list[dict[str, Any]]:
    """Regelbasierte Empfehlung je Einstellwert mit Begründung und auslösendem Teil. Nur erlaubte Überschreibungen."""
    cur = {v["key"]: v for v in st.get("values") or []}

    def eff(k: str) -> Any:
        return (cur.get(k) or {}).get("effective")
    out: list[dict[str, Any]] = []

    def rec(key: str, value: Any, reason: str, by: list[str]) -> None:
        if key not in bambu.OVERRIDE_SPEC:
            return
        val = bambu.normalize_override(key, value)
        out.append({"key": key, "label": bambu.OVERRIDE_SPEC[key]["label"], "unit": bambu.OVERRIDE_SPEC[key]["unit"],
                    "current": eff(key), "value": val, "changed": str(eff(key)) != str(val), "reason": reason, "parts": by})
    need_sup = [pid for pid, p in parts.items() if p["best"].get("support_needed")]
    if need_sup:
        rec("enable_support", "1", "In der besten Drucklage bleiben Überhänge unter der Profilschwelle", need_sup)
        rec("support_type", "tree(auto)", "Baumstütze: wenig Kontaktfläche, löst sich sauber", need_sup)
    else:
        rec("enable_support", "0", "Keine Drucklage braucht Stütze", list(parts))
    loaded = [pid for pid, p in parts.items() if any(x["kind"] != "druck" for x in p.get("loads") or [])]
    if loaded:
        walls = max(int(_num(eff("wall_loops")) or 2), 4)
        dens = max(int(_num(str(eff("sparse_infill_density") or "15").rstrip("%")) or 15), 25)
        rec("wall_loops", walls, "Belastete Teile: Festigkeit kommt vor allem aus den Wandlinien", loaded)
        rec("sparse_infill_density", dens, "Belastete Teile: dichtere Füllung stützt die Wände", loaded)
        rec("sparse_infill_pattern", "gyroid", "Gyroid trägt in allen Richtungen gleichmäßig", loaded)
    slender = [pid for pid, p in parts.items() if p["best"].get("schlankheit", 0) > 3.0 or p["best"].get("auflage_mm2", 1e9) < 60.0]
    from ..fab.datenbank import MATERIALIEN
    _m = MATERIALIEN.get(material or "") or {}
    warp = _m.get("kammer") in ("nötig", "beheizt") or (_m.get("schwindung_pct") or 0) >= 0.6
    if slender or warp:
        why = "Schlanke Teile oder kleine Auflage: Rand hält das Teil auf dem Bett" if slender else f"{material} verzieht sich: Rand hält die Ecken unten"
        rec("brim_type", "outer_only", why, slender or list(parts))
        rec("brim_width", 5, "5 mm Rand, nach dem Druck abziehbar", slender or list(parts))
    else:
        rec("brim_type", "auto_brim", "Auflage reicht: Rand nur, wenn die Engine ihn für nötig hält", list(parts))
    return out


class PlanJobs:
    """Ein Druckplan gleichzeitig; Ergebnis gilt nur für Revision + Profil-Fingerabdruck."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._gen = 0
        self.status: dict[str, Any] = {"state": "leer"}
        self.result: dict[str, Any] | None = None

    def cancel(self) -> dict[str, Any]:
        with self._lock:
            if self.status.get("state") == "läuft":
                self._gen += 1
                self.status = {"state": "abgebrochen", "finished": time.time()}
            return dict(self.status)

    def _alive(self, gen: int) -> bool:
        with self._lock:
            return self._gen == gen

    def _set(self, gen: int, **kw: Any) -> bool:
        with self._lock:
            if self._gen != gen:
                return False
            self.status.update(kw)
            return True

    def view(self, project: Any) -> dict[str, Any]:
        with self._lock:
            st, res = dict(self.status), self.result
        out: dict[str, Any] = {"status": st, "result": None}
        if res is not None and res.get("project") == str(project.root):
            fs = Fertigung(project).status()
            r = dict(res)
            fp = fs.get("fingerprint")
            r["applied"] = res["result_revision"] == project.revision and res["fingerprint"] == fp
            fresh = res["base_revision"] == project.revision and res["base_fingerprint"] == fp
            r["stale"] = "" if (r["applied"] or fresh) else (
                "Stand geändert" if project.revision not in (res["base_revision"], res["result_revision"]) else "Druckauftrag geändert")
            out["result"] = r
        return out

    def start(self, project: Any, parts: list[str] | None = None, top_n: int = TOP_N) -> dict[str, Any]:
        fert = Fertigung(project)
        st = fert.status()
        if st.get("profile_state") != "aktuell":
            raise CadError("PROFILE_MISSING", "Druckplan braucht einen aktuellen Druckauftrag (Maschine, Prozess, Filament)",
                           hint="Unter Drucken Maschine, Prozess und Filament wählen")
        e, prof = fert.resolve()
        if not e.pinned:
            raise CadError("ENGINE_VERSION", f"Engineversion {e.version} ist nicht die geprüfte ({', '.join(bambu.PINNED_VERSIONS)})",
                           hint="Geprüfte Version installieren; der Druckplan rechnet nur mit geprüfter Engine")
        model = project.require_model()
        with self._lock:
            if self.status.get("state") == "läuft":
                raise CadError("CONFLICT", "Es läuft bereits ein Druckplan", hint="Abwarten oder abbrechen")
            self._gen += 1
            gen = self._gen
            self.status = {"state": "läuft", "revision": project.revision, "started": time.time(), "step": "Drucklagen bewerten", "done": 0, "total": 0}
        threading.Thread(target=self._run, name="druckplan", daemon=True,
                         args=(gen, project, fert, st, e, prof, model, parts, max(1, min(int(top_n), 4)))).start()
        return dict(self.status)

    # ------------------------------------------------------------------ Lauf
    def _slice(self, gen: int, project: Any, e: bambu.Engine, prof: dict[str, bambu.Profile], model: Any, parts: list[str], work: Path,
               ov: dict[str, Any]) -> dict[str, Any]:
        proc = bambu.apply_overrides(prof["process"], {k: v for k, v in ov.items()}, "process")
        fil = bambu.apply_overrides(prof["filament"], {k: v for k, v in ov.items()}, "filament")
        shutil.rmtree(work, ignore_errors=True)
        stl = project.engine.call("print_stl", timeout=120, model_data=dump_model(model), out_dir=str(work / "stl"), parts=parts)
        run = bambu.run_slice(e, work / "job", [work / "stl" / f["file"] for f in stl["files"]], prof["machine"], proc, fil,
                              cancel=lambda: not self._alive(gen))
        g = bambu.parse_gcode(run["gcode"], fil)
        g.pop("layers", None)
        ext = g.get("extrusion_mm_by_feature") or {}
        sup = sum(v for k, v in ext.items() if k.startswith("Support"))
        tot = sum(ext.values()) or 1.0
        return {"time_s": g.get("model_time_s") or g.get("total_time_s"), "weight_g": g.get("weight_g"), "layers": g.get("layer_count"),
                "filament_mm": g.get("filament_length_mm"), "support_actual": sup > 0, "support_share": round(sup / tot, 4),
                "seconds": run["seconds"], "threemf": work / "job" / "out" / "plate.gcode.3mf", "time_source": "Engine (Bambu Studio Schätzung)"}

    def _run(self, gen: int, project: Any, fert: Fertigung, st: dict[str, Any], e: bambu.Engine, prof: dict[str, bambu.Profile],
             model: Any, only: list[str] | None, top_n: int) -> None:
        root = project.root / ".cad" / "druckplan"
        key = hashlib.sha256(f"{project.revision}|{st['fingerprint']}|{only}".encode()).hexdigest()[:16]
        work = root / key
        try:
            md = dump_model(model)
            mat = material_key(filament_type(prof))
            build = project.engine.call("metrics", model_data=md)
            pids = [p.id for p in model.parts if p.role == "print" and (only is None or p.id in only)
                    and (build.get("parts") or {}).get(p.id, {}).get("ok")]
            if not pids:
                raise CadError("CHECK_FAILED", "Kein gültiges Druckteil für den Druckplan")
            analyses = {}
            for pid in pids:
                analyses[pid] = project.engine.call("orient", timeout=120, model_data=md, part=pid,
                                                    threshold_deg=st["threshold_deg"], limits=st["limits"])
            total = sum(min(top_n, len(a["ranking"])) for a in analyses.values()) + 1
            done = 0
            if not self._set(gen, total=total, step="Kandidaten schneiden"):
                return
            probe = {"enable_support": "1", "support_type": "tree(auto)"}   # Kandidaten mit Stütze schneiden: echte Stützmenge messen
            parts: dict[str, Any] = {}
            new = model
            for pid in pids:
                a = analyses[pid]
                if not a["ranking"]:
                    parts[pid] = {"label": model.part(pid).label, "error": a.get("note"), "candidates": [], "best": None}
                    continue
                cands = []
                for rank, idx in enumerate(a["ranking"][:top_n]):
                    row = dict(a["rows"][idx])
                    if not self._set(gen, step=f"{model.part(pid).label or pid}: Lage {rank + 1} schneiden", done=done):
                        return
                    try:
                        m = self._slice(gen, project, e, prof, _with_pose(model, pid, row["rotation"]), [pid], work / f"k-{pid}-{rank}", probe)
                        m.pop("threemf")
                        row["sliced"] = m
                    except CadError as err:
                        if err.code == "CANCELLED":
                            raise
                        row["sliced"] = None
                        row["slice_error"] = err.issues[0].message
                    done += 1
                    cands.append(row)
                ok = [c for c in cands if c.get("sliced")]
                if not ok:
                    parts[pid] = {"label": model.part(pid).label, "error": "Keine Lage ließ sich schneiden", "candidates": cands, "best": None}
                    continue
                worst = lambda c: max([URTEIL[x["urteil"]] for x in c["festigkeit"]["rows"]] or [0])  # noqa: E731
                tmin = min(c["sliced"]["time_s"] or 1e9 for c in ok)

                def cost(c: dict[str, Any]) -> tuple[int, float]:
                    s = c["sliced"]
                    # Festigkeit geht vor; dann gemessene Zeit, Stützanteil (zählt vierfach: Nacharbeit, Oberfläche, Passflächen) und Standsicherheit
                    return worst(c), (s["time_s"] or 1e9) / tmin + 4.0 * s["support_share"] + 0.05 * min(c["schlankheit"], 10)
                best = min(ok, key=cost)
                for c in cands:
                    c["chosen"] = c is best
                best_out = {k: best[k] for k in ("label", "rotation", "ueberhang_mm2", "auflage_mm2", "hoehe_mm", "schlankheit", "festigkeit", "why", "current")}
                best_out["sliced"] = best["sliced"]
                best_out["support_needed"] = bool(best["sliced"]["support_actual"])
                best_out["decision"] = ("Festigkeit zuerst (Lastfall in den Schichten), dann gemessene Druckzeit, Stützanteil und Standsicherheit"
                                        if a.get("loads") else "Gemessene Druckzeit, Stützanteil und Standsicherheit (kein Lastfall erklärt)")
                parts[pid] = {"label": model.part(pid).label, "loads": a.get("loads") or [], "candidates": cands, "best": best_out,
                              "pose_changed": not best["current"]}
                if not best["current"]:
                    new = _with_pose(new, pid, best["rotation"])
            good = {k: v for k, v in parts.items() if v.get("best")}
            if not good:
                raise CadError("SLICE_FAILED", "Für kein Teil ließ sich eine Drucklage schneiden")
            settings = recommend_settings(st, good, mat)
            ov_new = {**(st["settings"].get("overrides") or {}), **{s["key"]: s["value"] for s in settings}}
            if not self._set(gen, step="Ganzen Auftrag mit Empfehlung schneiden", done=done):
                return
            base_proc = bambu.resolve_profile(e, "process", st["settings"]["process"])
            base_fil = bambu.resolve_profile(e, "filament", st["settings"]["filament"])
            final = self._slice(gen, project, e, {"machine": prof["machine"], "process": base_proc, "filament": base_fil}, new, list(good),
                                work / "auftrag", ov_new)
            threemf = final.pop("threemf")
            fp_new = bambu.fingerprint(e, [prof["machine"], base_proc, base_fil], ov_new)
            result = {
                "project": str(project.root), "key": key, "base_revision": project.revision, "result_revision": revision_of(new),
                "base_fingerprint": st["fingerprint"], "fingerprint": fp_new,
                "profiles": {k: prof[k].name for k in prof}, "engine": e.info(), "material": mat,
                "rules": design_rules(st, filament_type(prof)), "parts": parts, "settings": settings, "overrides": ov_new,
                "poses": {pid: v["best"]["rotation"] for pid, v in good.items() if v["pose_changed"]},
                "final": final, "threemf": str(threemf.relative_to(project.root)), "created": time.time(),
                "note": "Einstellungen gelten für die ganze Platte (die Engine-Kommandozeile kennt keine Werte je Teil); "
                        "bei jedem Wert steht, welches Teil ihn auslöst. Zeiten und Gewicht sind Schätzungen der Engine.",
            }
            with self._lock:
                if self._gen != gen:
                    return
                self.result = result
                self.status = {"state": "fertig", "revision": project.revision, "finished": time.time(), "done": total, "total": total}
            for d in root.iterdir():
                if d.is_dir() and d.name != key:
                    shutil.rmtree(d, ignore_errors=True)
        except CadError as err:
            self._set(gen, state="fehler", errors=err.to_list(), finished=time.time())
        except Exception as ex:  # noqa: BLE001
            self._set(gen, state="fehler", finished=time.time(), errors=[{"code": "INTERNAL", "path": "", "message": f"{type(ex).__name__}: {ex}"}])

    # ------------------------------------------------------------------ Übernehmen und Ausgeben (nur Mensch)
    def apply(self, project: Any) -> dict[str, Any]:
        """Drucklagen als Befehle und Einstellungen als Überschreibungen übernehmen. Danach gilt die berechnete 3MF."""
        with self._lock:
            res = self.result
        if res is None or res.get("project") != str(project.root):
            raise CadError("NOT_FOUND", "Kein Druckplan vorhanden", hint="Druckplan zuerst berechnen")
        fert = Fertigung(project)
        if res["result_revision"] == project.revision and res["fingerprint"] == fert.status().get("fingerprint"):
            return {"applied": True, "unchanged": True, "revision": project.revision}
        if res["base_revision"] != project.revision or res["base_fingerprint"] != fert.status().get("fingerprint"):
            raise CadError("REVISION_CONFLICT", "Stand oder Druckauftrag wurde seit dem Druckplan geändert", hint="Druckplan neu berechnen")
        if res["poses"]:
            cmds = [{"op": "set_pose", "part": pid, "kind": "print", "pose": {"rotation": rot}} for pid, rot in res["poses"].items()]
            project.apply(cmds, project.revision, "Druckplan: Drucklagen übernommen", "user")
        s = fert.settings()
        with project._mutex:
            fert.save(s.get("machine"), s.get("process"), s.get("filament"), res["overrides"])
        return {"applied": True, "revision": project.revision, "fingerprint": fert.status().get("fingerprint"),
                "matches_plan": project.revision == res["result_revision"] and fert.status().get("fingerprint") == res["fingerprint"]}

    def export(self, project: Any) -> dict[str, Any]:
        """Geprüfte 3MF (mit Schichtdaten und allen Einstellungen) in exports/ ablegen. Nur für den übernommenen Stand."""
        from .paths import prepare_output_dir
        with self._lock:
            res = self.result
        if res is None or res.get("project") != str(project.root):
            raise CadError("NOT_FOUND", "Kein Druckplan vorhanden", hint="Druckplan zuerst berechnen")
        fs = Fertigung(project).status()
        if res["result_revision"] != project.revision or res["fingerprint"] != fs.get("fingerprint"):
            raise CadError("REVISION_CONFLICT", "Die berechnete 3MF passt nicht zum aktuellen Stand",
                           hint="Druckplan zuerst übernehmen (oder neu berechnen)")
        src = project.root / res["threemf"]
        if not src.is_file():
            raise CadError("NOT_FOUND", "Die berechnete 3MF liegt nicht mehr im Arbeitsordner", hint="Druckplan neu berechnen")
        rep = project.engine.call("report", model_data=dump_model(project.require_model()))
        if rep["blocking"]:
            raise CadError("CHECK_FAILED", "Harte Prüfungen verletzt: keine Druckdatei", ids=rep["blocking"])
        name = f"{project.root.name}-druck.gcode.3mf"
        out = prepare_output_dir(project.root, project.root / "exports" / f"druck-{project.revision}", [name, "manifest.json"])
        data = src.read_bytes()
        (out / name).write_bytes(data)
        manifest = {"schema_version": 1, "kind": "druckauftrag", "created": time.strftime("%Y-%m-%dT%H:%M:%S"), "revision": project.revision,
                    "file": name, "sha256": hashlib.sha256(data).hexdigest(), "bytes": len(data), "engine": res["engine"],
                    "profiles": res["profiles"], "fingerprint": res["fingerprint"], "overrides": res["overrides"],
                    "settings": [{k: s[k] for k in ("key", "label", "value", "unit", "reason", "parts")} for s in res["settings"]],
                    "parts": {pid: {"rotation": v["best"]["rotation"], "decision": v["best"]["decision"], "why": v["best"]["why"],
                                    "festigkeit": v["best"]["festigkeit"]["rows"]} for pid, v in res["parts"].items() if v.get("best")},
                    "estimate": {k: res["final"].get(k) for k in ("time_s", "weight_g", "filament_mm", "layers", "support_actual", "time_source")},
                    "checks": rep.get("summary"),
                    "note": "Geschnittene Druckdatei für Bambu Studio / Drucker. Der Druck wird nur vom Menschen gestartet."}
        (out / "manifest.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=1), "utf-8")
        return {"dir": str(out.relative_to(project.root)), "file": name, "bytes": len(data), "sha256": manifest["sha256"],
                "estimate": manifest["estimate"]}
