"""Semantische Prüfung eines Modells vor jeder Geometrieberechnung."""
from __future__ import annotations

from typing import Any

from .errors import CadError, Issue
from .expr import Env
from .model import (BoxFeature, CylinderFeature, ThreadFeature, EdgeFeature, ExtrudeFeature, HoleFeature, LoftFeature, MirrorFeature, Model,
                    PatternFeature, RevolveFeature, ShellFeature, SweepFeature, collect_refs)
from .sketch import check_structure, dimension_values


def _positive(env: Env, e: Any, path: str, ids: list[str], issues: list[Issue], what: str) -> None:
    try:
        v = env.evaluate(e, path)
    except CadError as err:
        issues.extend(err.issues)
        return
    if v <= 0:
        issues.append(Issue("NOT_POSITIVE", f"{what} muss positiv sein (ist {v:g} mm)", path, ids,
                            "Parameter oder Maß so wählen, dass das Ergebnis größer als 0 ist"))


def validate_semantics(model: Model) -> Env:
    """Wirft CadError mit allen gefundenen Einzelfehlern. Liefert die Parameterumgebung."""
    env = Env(model)  # Zyklen, fehlende Bezüge, Division durch null, Bereiche abgeleiteter Werte
    issues: list[Issue] = []
    for p in model.parts:
        for i, f in enumerate(p.features):
            base = f"parts/{p.id}/features/{f.id}"
            ids = [p.id, f.id]
            refs: set[str] = set()
            collect_refs(f.model_dump(mode="json"), refs)
            missing = [r for r in sorted(refs) if r not in model.parameters]
            for r in missing:
                issues.append(Issue("REF_MISSING", f"Feature '{f.id}' verweist auf fehlenden Parameter '{r}'", base, ids + [r]))
            if missing:
                continue
            if isinstance(f, BoxFeature):
                for k, ax in enumerate("XYZ"):
                    _positive(env, f.size[k], f"{base}/size/{k}", ids, issues, f"Größe {ax}")
                try:
                    env.vec(f.at, f"{base}/at")
                except CadError as e:
                    issues.extend(e.issues)
            elif isinstance(f, CylinderFeature):
                _positive(env, f.diameter, f"{base}/diameter", ids, issues, "Durchmesser")
                _positive(env, f.height, f"{base}/height", ids, issues, "Höhe")
            elif isinstance(f, ThreadFeature):
                _positive(env, f.diameter, f"{base}/diameter", ids, issues, "Gewindedurchmesser")
                _positive(env, f.pitch, f"{base}/pitch", ids, issues, "Steigung")
                _positive(env, f.length, f"{base}/length", ids, issues, "Gewindelänge")
                try:
                    d, pt, ln, cl = (env.evaluate(x) for x in (f.diameter, f.pitch, f.length, f.clearance))
                    if d > 0 and pt > 0 and ln > 0:
                        if pt > d / 3:
                            issues.append(Issue("OUT_OF_RANGE", f"Steigung {pt:g} mm ist für Durchmesser {d:g} mm zu grob (höchstens ein Drittel)", f"{base}/pitch", ids))
                        if ln / pt > 150:
                            issues.append(Issue("OUT_OF_RANGE", f"Mehr als 150 Gewindegänge ({ln / pt:.0f}): Steigung größer oder Länge kleiner wählen", f"{base}/length", ids))
                        if not (0 <= cl <= 0.25 * pt):
                            issues.append(Issue("OUT_OF_RANGE", f"Spiel {cl:g} mm: erlaubt 0 bis ein Viertel der Steigung", f"{base}/clearance", ids))
                except CadError as e:
                    issues.extend(e.issues)
            elif isinstance(f, HoleFeature):
                _positive(env, f.diameter, f"{base}/diameter", ids, issues, "Bohrungsdurchmesser")
                if f.depth is not None:
                    _positive(env, f.depth, f"{base}/depth", ids, issues, "Bohrtiefe")
                if f.sink_diameter is not None:
                    _positive(env, f.sink_diameter, f"{base}/sink_diameter", ids, issues, "Senkdurchmesser")
                if f.sink_depth is not None:
                    _positive(env, f.sink_depth, f"{base}/sink_depth", ids, issues, "Senktiefe")
            elif isinstance(f, EdgeFeature):
                _positive(env, f.size, f"{base}/size", ids, issues, "Fasen-/Rundungsmaß")
            elif isinstance(f, ShellFeature):
                _positive(env, f.thickness, f"{base}/thickness", ids, issues, "Wandstärke")
            elif isinstance(f, PatternFeature):
                _positive(env, f.count, f"{base}/count", ids, issues, "Anzahl")
                if f.spacing is not None:
                    _positive(env, f.spacing, f"{base}/spacing", ids, issues, "Abstand")
                if f.spacing2 is not None:
                    _positive(env, f.spacing2, f"{base}/spacing2", ids, issues, "Abstand 2")
            elif isinstance(f, MirrorFeature):
                try:
                    env.evaluate(f.plane.offset, f"{base}/plane/offset")
                except CadError as e:
                    issues.extend(e.issues)
            elif isinstance(f, (SweepFeature, LoftFeature)):
                sks = [("sketch", f.sketch), ("path", f.path)] if isinstance(f, SweepFeature) else \
                    [(f"sections/{k}", s) for k, s in enumerate(f.sections)]
                for sub, sk in sks:
                    issues.extend(check_structure(sk, f"{base}/{sub}", ids))
                    try:
                        dimension_values(sk, env.evaluate, f"{base}/{sub}")
                    except CadError as e:
                        issues.extend(e.issues)
            elif isinstance(f, (ExtrudeFeature, RevolveFeature)):
                issues.extend(check_structure(f.sketch, f"{base}/sketch", ids))
                try:
                    dimension_values(f.sketch, env.evaluate, f"{base}/sketch")
                except CadError as e:
                    issues.extend(e.issues)
                if isinstance(f, ExtrudeFeature):
                    _positive(env, f.distance, f"{base}/distance", ids, issues, "Extrusionslänge")
                else:
                    if not any(e.id == f.axis and e.type == "line" for e in f.sketch.entities):
                        issues.append(Issue("SKETCH_INVALID", f"Drehachse '{f.axis}' ist keine Linie der Skizze",
                                            f"{base}/axis", ids + [f.axis]))
                    try:
                        a = env.evaluate(f.angle, f"{base}/angle")
                        if not 0 < a <= 360:
                            issues.append(Issue("OUT_OF_RANGE", f"Drehwinkel muss in (0, 360] Grad liegen (ist {a:g})",
                                                f"{base}/angle", ids))
                    except CadError as e:
                        issues.extend(e.issues)
        for kind in ("assembly_pose", "print_pose"):
            pose = getattr(p, kind)
            if pose is not None:
                refs = set()
                collect_refs(pose.model_dump(mode="json"), refs)
                for r in sorted(refs):
                    if r not in model.parameters:
                        issues.append(Issue("REF_MISSING", f"{kind} von '{p.id}' verweist auf fehlenden Parameter '{r}'",
                                            f"parts/{p.id}/{kind}", [p.id, r]))
                if not refs - set(model.parameters):
                    try:
                        env.vec(pose.translation, f"parts/{p.id}/{kind}/translation")
                    except CadError as e:
                        issues.extend(e.issues)
    for r in model.requirements:
        try:
            env.evaluate(r.expr, f"requirements/{r.id}")
        except CadError as e:
            issues.extend(e.issues)
    _validate_assembly(model, env, issues)
    if issues:
        raise CadError.many(issues)
    return env


def _validate_assembly(model: Model, env: Env, issues: list[Issue]) -> None:
    a = model.assembly
    for kind, items in (("groups", a.groups), ("instances", a.instances), ("joints", a.joints)):
        for it in items:
            refs: set[str] = set()
            collect_refs(it.model_dump(mode="json"), refs)
            missing = [r for r in sorted(refs) if r not in model.parameters]
            for r in missing:
                issues.append(Issue("REF_MISSING", f"'{it.id}' verweist auf fehlenden Parameter '{r}'", f"assembly/{kind}/{it.id}", [it.id, r]))
            if missing:
                return
            try:
                if kind == "joints":
                    env.vec(it.origin, f"assembly/joints/{it.id}/origin")
                    env.evaluate(it.value, f"assembly/joints/{it.id}/value")
                else:
                    env.vec(it.pose.translation, f"assembly/{kind}/{it.id}/pose")
            except CadError as e:
                issues.extend(e.issues)
    if a.joints and not issues:
        from ..geometry.assembly import joint_values
        _, stops = joint_values(model, env)
        for s in stops:
            issues.append(Issue("OUT_OF_RANGE", s["message"], f"assembly/joints/{s['joint']}/value", [s["joint"]],
                                "Gelenkwert innerhalb der Anschläge wählen"))


def evaluate_requirements(model: Model, env: Env) -> list[dict[str, Any]]:
    """Ergebnis je benannter Anforderung als Prüfeintrag."""
    out = []
    for r in model.requirements:
        try:
            v = env.evaluate(r.expr, f"requirements/{r.id}")
        except CadError as e:
            out.append({"id": f"req.{r.id}", "status": "error", "method": "Ausdruck auswerten", "label": r.label,
                        "message": e.issues[0].message, "hard": r.hard, "parts": []})
            continue
        ok = (r.min is None or v >= r.min - 1e-9) and (r.max is None or v <= r.max + 1e-9)
        limit = " und ".join(x for x in [f">= {r.min:g}" if r.min is not None else "",
                                          f"<= {r.max:g}" if r.max is not None else ""] if x)
        out.append({
            "id": f"req.{r.id}", "label": r.label, "method": "Benannte Anforderung (Ausdruck)",
            "status": "pass" if ok else ("fail" if r.hard else "warn"),
            "value": round(v, 6), "unit": "mm", "limit": limit, "hard": r.hard, "parts": [],
            "message": "" if ok else f"{r.label}: {v:g} verletzt Grenzwert {limit}",
            "remedy": "" if ok else "Beteiligte Parameter anpassen",
        })
    for m in model.manual_checks:
        out.append({"id": f"manual.{m.id}", "label": m.text, "status": "unknown", "method": "Manuell zu prüfen",
                    "message": "Freitext-Anforderung, nicht automatisch prüfbar", "parts": []})
    return out
