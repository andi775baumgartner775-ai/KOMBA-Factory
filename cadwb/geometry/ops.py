"""Geometrieaufträge. Werden im abgetrennten Worker (oder für die CLI im eigenen Prozess) ausgeführt.

Eingaben sind reine Daten (Modell-JSON), Ausgaben sind JSON-fähige Dicts.
"""
from __future__ import annotations

import copy
import math
import json
from pathlib import Path
from typing import Any

import numpy as np
from build123d import GeomType, Vector

from ..core.commands import revision_of
from ..core.errors import CadError
from ..core.model import parse_model
from ..core.validate import validate_semantics
from .build import (ModelBuild, _bbox, apply_matrix, build_model, kernel_versions, resolve_edges, selector_for_edge,
                    solid_metrics)
from .checks import full_report
from .export import export_model, export_testfit
from .tessellate import tessellate_solid

_BUILDS: dict[str, ModelBuild] = {}
_MODELS: dict[str, Any] = {}
_TESS: dict[tuple[str, str], dict[str, Any]] = {}


def _get(model_data: dict[str, Any]) -> tuple[Any, ModelBuild]:
    model = parse_model(model_data)
    rev = revision_of(model)
    mb = _BUILDS.get(rev)
    if mb is None:
        env = validate_semantics(model)
        mb = build_model(model, rev, env)
        _BUILDS[rev] = mb
        _MODELS[rev] = model
        while len(_BUILDS) > 6:
            k = next(iter(_BUILDS))
            _BUILDS.pop(k)
            _MODELS.pop(k, None)
    return _MODELS[rev], mb


def op_build(model_data: dict[str, Any], quality: str = "normal", mesh: bool = True) -> dict[str, Any]:
    model, mb = _get(model_data)
    parts = {}
    for p in model.parts:
        pb = mb.parts[p.id]
        entry: dict[str, Any] = {
            "ok": pb.solid is not None, "errors": pb.error or [], "steps": pb.steps, "key": pb.key,
            "sketches": {fid: {k: v for k, v in sk.items() if k != "entities"} for fid, sk in pb.sketches.items()},
            "matrices": {k: v.round(12).tolist() for k, v in mb.matrices[p.id].items()},
        }
        if pb.solid is not None:
            entry["metrics"] = solid_metrics(pb.solid)
            entry["assembly_metrics"] = solid_metrics(apply_matrix(pb.solid, mb.matrices[p.id]["assembly"]))
            entry["print_metrics"] = solid_metrics(apply_matrix(pb.solid, mb.matrices[p.id]["print"]))
            if mesh:
                tk = (pb.key, quality)
                t = _TESS.get(tk)
                if t is None:
                    t = tessellate_solid(pb.solid, quality)
                    _TESS[tk] = t
                    while len(_TESS) > 64:
                        _TESS.pop(next(iter(_TESS)))
                entry["mesh"] = t
        elif pb.steps and not pb.steps[-1].get("ok", True):
            # A-13: Zustand unmittelbar vor dem fehlgeschlagenen Schritt zeigen (betroffene Geometrie)
            failed = pb.steps[-1]["id"]
            before = pb.bodies_before.get(failed)
            entry["failed_step"] = failed
            if before is not None and mesh:
                tk = (pb.key + ":vor:" + failed, quality)
                t = _TESS.get(tk)
                if t is None:
                    t = tessellate_solid(before, quality)
                    _TESS[tk] = t
                entry["fallback_mesh"] = t
                entry["fallback_metrics"] = solid_metrics(before)
        parts[p.id] = entry
    out = {"revision": mb.revision, "parts": parts, "errors": mb.errors,
           "parameters": {k: round(v, 9) for k, v in mb.env.values.items()}, "kernel": kernel_versions()}
    if mb.instances:
        out["instances"] = {k: {"part": v["part"], "matrices": {"assembly": v["assembly"].round(12).tolist()}} for k, v in mb.instances.items()}
    if mb.joint_values:
        out["joints"] = {k: round(v, 9) for k, v in mb.joint_values.items()}
    return out


def op_report(model_data: dict[str, Any], tests: list[dict[str, Any]] | None = None, gruendlich: bool = False) -> dict[str, Any]:
    """Prüfbericht; 'tests' sind zusätzliche Ad-hoc-Prüfungen eines Agenten (nicht gespeichert).
    gruendlich: Bewegungswege zusätzlich lückenlos belegen (langsamer; Prüfstand)."""
    import json as _json

    from .geotests import parse_tests, print_context
    model, mb = _get(model_data)
    extra = parse_tests(tests) if tests else None
    ctx = {**print_context(), "gruendlich": True} if gruendlich else print_context()
    # gleicher Stand, gleiche Prüfungen, gleicher Druckauftrag -> gleiches Ergebnis (bauen + Vorschlag rechnen nur einmal)
    key = (mb.revision, _json.dumps(tests or [], sort_keys=True), _json.dumps(ctx, sort_keys=True, default=str))
    if key not in _REPORTS:
        import time as _t
        t0 = _t.monotonic()
        _REPORTS[key] = full_report(model, mb, extra, ctx)
        try:   # Kennzahl Rechenzeit (nur neu gerechnete Berichte, lokal)
            from ..loesungen.kennzahlen import Kennzahlen
            Kennzahlen.default().log("bericht", dauer_s=round(_t.monotonic() - t0, 3), gruendlich=bool(gruendlich),
                                     teile=len(model.parts), pruefungen=len(model.tests) + len(tests or []))
        except Exception:  # noqa: BLE001 – Kennzahlen dürfen nie einen Bericht verhindern
            pass
        while len(_REPORTS) > 12:
            _REPORTS.pop(next(iter(_REPORTS)))
    return copy.deepcopy(_REPORTS[key])


_REPORTS: dict[Any, dict[str, Any]] = {}


def op_metrics(model_data: dict[str, Any]) -> dict[str, Any]:
    return op_build(model_data, mesh=False)


def op_export(model_data: dict[str, Any], out_dir: str, parts: list[str] | None, formats: list[str],
              step_per_part: bool = False, root: str | None = None, stock: dict[str, int] | None = None) -> dict[str, Any]:
    """`root`: Projektordner; jede Ausgabedatei wird vor der Freigabe erneut dagegen geprüft."""
    model, mb = _get(model_data)
    rep = full_report(model, mb)
    return {"manifest": export_model(model, mb, Path(out_dir), parts, tuple(formats), step_per_part, rep["checks"],
                                     root=Path(root) if root else None, stock=stock),
            "report": rep}


def op_testfit(out_dir: str, revision: str, root: str | None = None) -> dict[str, Any]:
    return export_testfit(Path(out_dir), revision, root=Path(root) if root else None)


def op_selector(model_data: dict[str, Any], part: str, edge: int) -> dict[str, Any]:
    model, mb = _get(model_data)
    pb = mb.parts.get(part)
    if pb is None or pb.solid is None:
        raise CadError("NOT_FOUND", f"Teil '{part}' hat keinen gültigen Körper", ids=[part])
    sel = selector_for_edge(pb.solid, edge)
    from ..core.model import EdgeSelector
    s = EdgeSelector.model_validate(sel)
    hits = resolve_edges(pb.solid, s, mb.env, "selector", [part])  # wirft bei Mehrdeutigkeit
    e = hits[0]
    return {"selector": sel, "edge_length": round(e.length, 6)}


def op_sketch_refs(model_data: dict[str, Any], part: str, plane: dict[str, Any], before: str | None = None) -> dict[str, Any]:
    """Ebene auflösen und Körperkanten, die in der Ebene liegen, als 2D-Polylinien liefern (Fangen, Projektion).

    'before': ID des bearbeiteten Skizzenschritts. Dann gilt der Körper vor diesem Schritt.
    """
    from ..core.model import SketchPlane
    from .sketchgeo import resolve_plane
    model, mb = _get(model_data)
    pb = mb.parts.get(part) if part else None
    body = None
    if pb is not None:
        if before is not None and before in pb.bodies_before:
            body = pb.bodies_before[before]
        elif before is None:
            body = pb.solid
    pl = SketchPlane.model_validate(plane)
    fr = resolve_plane(pl, body, mb.env.evaluate, "plane", [part] if part else [])
    edges, points, projectable = [], [], []
    if body is not None:
        for e in body.edges():
            pts = [e.position_at(t) for t in np.linspace(0, 1, 2 if e.geom_type == GeomType.LINE else 25)]
            if all(abs(float(np.dot([q.X, q.Y, q.Z], fr.n)) - fr.offset) < 1e-6 for q in pts):
                edges.append({"kind": "line" if e.geom_type == GeomType.LINE else "curve",
                              "points": [[round(c, 6) for c in fr.to_local([q.X, q.Y, q.Z])] for q in pts]})
        for v in body.vertices():
            w = [v.X, v.Y, v.Z]
            if abs(float(np.dot(w, fr.n)) - fr.offset) < 1e-6:
                points.append([round(c, 6) for c in fr.to_local(w)])
        # A-03: projizierbare Kanten (Geraden nicht senkrecht zur Ebene, Kreise parallel zur Ebene) mit Weltpunkt für 'source'
        for e in body.edges():
            mid = e.position_at(0.5)
            r6 = lambda w: [round(c, 6) for c in fr.to_local(w)]  # noqa: E731
            if e.geom_type == GeomType.LINE:
                a, b = e.position_at(0), e.position_at(1)
                pa, pb2 = r6([a.X, a.Y, a.Z]), r6([b.X, b.Y, b.Z])
                if math.hypot(pa[0] - pb2[0], pa[1] - pb2[1]) < 1e-6:
                    continue
                proj = {"type": "line", "p1": pa, "p2": pb2}
            elif e.geom_type == GeomType.CIRCLE:
                ax_ = e.normal()
                if abs(abs(float(np.dot([ax_.X, ax_.Y, ax_.Z], fr.n))) - 1) > 1e-6:
                    continue
                c = e.arc_center
                proj = {"type": "circle", "center": r6([c.X, c.Y, c.Z]), "r": round(float(e.radius), 6)}
            else:
                continue
            on = all(abs(float(np.dot([q.X, q.Y, q.Z], fr.n)) - fr.offset) < 1e-6 for q in (e.position_at(0), mid, e.position_at(1)))
            projectable.append({**proj, "near": [round(mid.X, 6), round(mid.Y, 6), round(mid.Z, 6)], "in_plane": on})
        lo, hi = _bbox(body)
        corners = [[x, y, z] for x in (lo[0], hi[0]) for y in (lo[1], hi[1]) for z in (lo[2], hi[2])]
        loc = np.array([fr.to_local(c) for c in corners])
        extent = {"min": loc.min(axis=0).round(6).tolist(), "max": loc.max(axis=0).round(6).tolist()}
    else:
        extent = None
    return {"plane": fr.info(), "edges": edges, "points": points, "extent": extent, "projectable": projectable[:400]}


def _world(mb: ModelBuild, part: str, mode: str) -> Any:
    pb = mb.parts.get(part)
    if pb is None or pb.solid is None:
        raise CadError("NOT_FOUND", f"Teil '{part}' hat keinen gültigen Körper", ids=[part])
    return apply_matrix(pb.solid, mb.matrices[part][mode])


def _entity(mb: ModelBuild, ref: dict[str, Any], mode: str) -> tuple[str, Any]:
    w = _world(mb, ref["part"], mode)
    kind, i = ref["kind"], int(ref["index"])
    coll = {"vertex": w.vertices(), "edge": w.edges(), "face": w.faces()}.get(kind)
    if coll is None or not (0 <= i < len(coll)):
        raise CadError("REFERENCE_UNRESOLVED", "Messobjekt gehört nicht zum aktuellen Build", hint="Neu auswählen")
    return kind, coll[i]


def op_measure(model_data: dict[str, Any], a: dict[str, Any], b: dict[str, Any] | None, mode: str = "assembly") -> dict[str, Any]:
    """Exakte Messung im Kernel. Ergebnisse sind Kernelwerte, keine Mesh-Näherung."""
    _, mb = _get(model_data)
    ka, ea = _entity(mb, a, mode)
    out: dict[str, Any] = {"exact": True, "revision": mb.revision}
    if b is None:
        if ka == "edge":
            out["length"] = round(ea.length, 6)
            if ea.geom_type == GeomType.CIRCLE:
                out["diameter"] = round(2 * ea.radius, 6)
                out["radius"] = round(ea.radius, 6)
        elif ka == "face":
            out["area"] = round(ea.area, 6)
            if ea.geom_type == GeomType.PLANE:
                n = ea.normal_at()
                out["normal"] = [round(n.X, 6), round(n.Y, 6), round(n.Z, 6)]
        elif ka == "vertex":
            out["point"] = [round(ea.X, 6), round(ea.Y, 6), round(ea.Z, 6)]
        return out
    kb, eb = _entity(mb, b, mode)
    if ka == "vertex" and kb == "vertex":
        pa = np.array([ea.X, ea.Y, ea.Z])
        pb_ = np.array([eb.X, eb.Y, eb.Z])
        d = pb_ - pa
        out.update({"kind": "point_distance", "distance": round(float(np.linalg.norm(d)), 6),
                    "delta": [round(float(x), 6) for x in d]})
        return out
    if ka == "face" and kb == "face" and ea.geom_type == GeomType.PLANE and eb.geom_type == GeomType.PLANE:
        na, nb = ea.normal_at(), eb.normal_at()
        if abs(abs(na.dot(nb)) - 1) < 1e-9:
            ca, cb = ea.center(), eb.center()
            dist = abs((cb - ca).dot(na))
            out.update({"kind": "parallel_planes", "distance": round(float(dist), 6)})
            return out
    out.update({"kind": "min_distance", "distance": round(float(ea.distance_to(eb)), 6)})
    return out


def op_pins(model_data: dict[str, Any], pins: list[dict[str, Any]]) -> dict[str, Any]:
    """Pin gilt als aktuell, wenn sein lokaler Punkt noch auf der Oberfläche des Teils liegt."""
    _, mb = _get(model_data)
    out = {}
    for pin in pins:
        pb = mb.parts.get(pin.get("part", ""))
        if pb is None or pb.solid is None:
            out[pin["id"]] = {"stale": True, "reason": "Teil fehlt oder ist ungültig"}
            continue
        p = Vector(*pin["point"])
        try:
            d = min(f.distance_to(p) for f in pb.solid.faces())
        except Exception:  # noqa: BLE001
            out[pin["id"]] = {"stale": True, "reason": "Abstand nicht bestimmbar"}
            continue
        out[pin["id"]] = {"stale": d > 0.01, "distance": round(d, 6),
                          "reason": "" if d <= 0.01 else f"Punkt liegt {d:.3f} mm neben der aktuellen Oberfläche"}
    return {"revision": mb.revision, "pins": out}


def op_printcheck(model_data: dict[str, Any], threshold_deg: float | None = None,
                  limits: dict[str, Any] | None = None, walls: dict[str, Any] | None = None) -> dict[str, Any]:
    from .printcheck import op_printcheck as _pc
    model, mb = _get(model_data)
    res = _pc(model, mb, _TESS, threshold_deg, limits, walls=walls)
    while len(_TESS) > 64:
        _TESS.pop(next(iter(_TESS)))
    return res


def op_orientations(model_data: dict[str, Any], part: str, threshold_deg: float | None = None,
                    limits: dict[str, Any] | None = None, load_axis: str | None = None) -> dict[str, Any]:
    from .printcheck import compare_orientations
    model, mb = _get(model_data)
    return compare_orientations(model, mb, part, _TESS, threshold_deg, limits, load_axis)


def op_split_plan(model_data: dict[str, Any], part: str, axis: str = "X", at: float | None = None, new_id: str | None = None,
                  pin_d: float = 4.0, pin_depth: float = 6.0, clearance: float = 0.15, pins: int = 2,
                  limits: dict[str, Any] | None = None) -> dict[str, Any]:
    """D-09/E-10: Teilung eines Teils an einer Ebene mit Passstiftbohrungen planen (nur Befehle, keine Übernahme).

    Die Stiftlagen werden am echten Querschnitt gesucht (Material rund um die Bohrung in beiden Hälften),
    beide Hälften werden zur Kontrolle gebaut (Größe, Bauraum). Übernahme nur als bewusste Änderung.
    """
    from build123d import Vector as V
    model, mb = _get(model_data)
    pm = model.part(part)
    pb = mb.parts[part]
    if pb.solid is None:
        raise CadError("GEOMETRY_INVALID", "Ungültiges Teil wird nicht geteilt", ids=[part])
    if axis not in ("X", "Y", "Z"):
        raise CadError("SCHEMA_INVALID", "Achse X, Y oder Z")
    if not (pin_d > 0 and pin_depth > 0 and clearance >= 0 and 0 <= pins <= 4):
        raise CadError("OUT_OF_RANGE", "Stift: Durchmesser/Tiefe > 0, Spiel ≥ 0, 0–4 Stifte")
    solid = pb.solid
    lo, hi = _bbox(solid)
    ai = "XYZ".index(axis)
    if at is None:
        at = round(float((lo[ai] + hi[ai]) / 2), 3)
    if not lo[ai] + pin_depth < at < hi[ai] - pin_depth:
        raise CadError("OUT_OF_RANGE", f"Schnitt bei {axis} = {at:g} mm liegt zu nah am Rand (Teil {lo[ai]:.1f}…{hi[ai]:.1f} mm, Stifttiefe {pin_depth:g} mm)")
    ids = {p.id for p in model.parts}
    nid = new_id or f"{part}_b"
    k = 2
    while nid in ids:
        nid = f"{part}_b{k}"
        k += 1
    fids = {f.id for f in pm.features}

    def fid(base: str) -> str:
        n, j = base, 2
        while n in fids:
            n = f"{base}{j}"
            j += 1
        fids.add(n)
        return n
    oth = [i for i in range(3) if i != ai]
    rh = (pin_d + clearance) / 2
    margin = 0.8  # Mindestwand um die Bohrung

    def ok_at(u: float, v: float) -> bool:
        for side in (-1, 1):
            for dz in (0.3, pin_depth / 2, pin_depth + 0.3):
                for a in np.linspace(0, 2 * np.pi, 12, endpoint=False):
                    q = [0.0, 0.0, 0.0]
                    q[ai] = at + side * dz
                    q[oth[0]] = u + (rh + margin) * np.cos(a)
                    q[oth[1]] = v + (rh + margin) * np.sin(a)
                    if not solid.is_inside(V(*q)):
                        return False
        return True
    cands = []
    nu, nv = 24, 24
    for iu in range(nu + 1):
        for iv in range(nv + 1):
            u = lo[oth[0]] + (hi[oth[0]] - lo[oth[0]]) * iu / nu
            v = lo[oth[1]] + (hi[oth[1]] - lo[oth[1]]) * iv / nv
            cands.append((round(float(u), 3), round(float(v), 3)))
    good = [c for c in cands if ok_at(*c)] if pins else []
    chosen: list[tuple[float, float]] = []
    warnings = []
    if pins:
        if good:
            chosen.append(good[0])
            while len(chosen) < pins:
                rest = [c for c in good if all(np.hypot(c[0] - x[0], c[1] - x[1]) >= 2 * rh + 2 * margin for x in chosen)]
                if not rest:
                    break
                chosen.append(max(rest, key=lambda c: min(np.hypot(c[0] - x[0], c[1] - x[1]) for x in chosen)))
            if len(chosen) > 1:  # erste Lage ebenfalls weit weg vom zweiten optimieren
                chosen[0] = max(good, key=lambda c: min(np.hypot(c[0] - x[0], c[1] - x[1]) for x in chosen[1:]))
        if len(chosen) < pins:
            warnings.append(f"Nur {len(chosen)} von {pins} Stiften finden genug Material (Ø {2 * rh:.2f} mm + {margin} mm Wand)")
    big = 10.0
    size = [float(hi[i] - lo[i]) + 2 * big for i in range(3)]
    org = [float(lo[i]) - big for i in range(3)]
    keep_a = dict(size=list(size), at=list(org))   # schneidet alles oberhalb 'at' weg
    keep_a["at"][ai] = at
    keep_a["size"][ai] = float(hi[ai] - at) + big
    keep_b = dict(size=list(size), at=list(org))
    keep_b["size"][ai] = at - org[ai]
    lab = pm.label
    ca = {"op": "add_feature", "part": part, "feature": {"id": fid("teilung"), "op": "cut_box", "label": f"Teilung {axis} = {at:g}", **keep_a}}
    cmds: list[dict[str, Any]] = [{"op": "duplicate_part", "id": part, "new_id": nid, "label": f"{lab} (Teil B)"}, ca]
    fids_b = set(fids)
    cb = {"op": "add_feature", "part": nid, "feature": {"id": ca["feature"]["id"], "op": "cut_box", "label": f"Teilung {axis} = {at:g}", **keep_b}}
    cmds.append(cb)
    for n, (u, v) in enumerate(chosen, 1):
        pos = [0.0, 0.0, 0.0]
        pos[ai] = at
        pos[oth[0]], pos[oth[1]] = u, v
        hid = fid(f"stift{n}")
        for pid, d in ((part, "-"), (nid, "+")):
            cmds.append({"op": "add_feature", "part": pid, "feature": {"id": hid, "op": "hole", "label": f"Passstift {n} Ø{pin_d:g}+{clearance:g}",
                         "diameter": round(pin_d + clearance, 4), "at": pos, "direction": d + axis, "depth": pin_depth}})
    del fids_b
    # Kontrolle: beide Hälften bauen
    from ..core.commands import apply_commands, parse_commands
    m2 = apply_commands(model, parse_commands(cmds))
    b2 = build_model(m2, revision_of(m2), validate_semantics(m2))
    halves = []
    for pid in (part, nid):
        h = b2.parts[pid]
        if h.solid is None:
            raise CadError("GEOMETRY_ERROR", f"Teilung ergibt ungültiges Teil '{pid}'", ids=[pid], hint="Andere Schnittlage wählen")
        hl, hh = _bbox(h.solid)
        sz = [round(float(hh[i] - hl[i]), 3) for i in range(3)]
        fit = None
        if limits and limits.get("area"):
            ax_ = [q[0] for q in limits["area"]]
            ay_ = [q[1] for q in limits["area"]]
            bw, bd, bh = max(ax_) - min(ax_), max(ay_) - min(ay_), limits.get("height")
            srt = sorted(sz)
            fit = (srt[2] <= max(bw, bd) + 1e-6 and srt[1] <= min(bw, bd) + 1e-6 and (bh is None or srt[0] <= bh + 1e-6))
        halves.append({"id": pid, "size": sz, "volume_mm3": round(float(h.solid.volume), 2), "fits_some_orientation": fit})
    return {"part": part, "new_id": nid, "axis": axis, "at": at, "commands": cmds, "pins": [list(c) for c in chosen],
            "halves": halves, "warnings": warnings,
            "pin_note": f"Passstift Ø{pin_d:g} × {2 * pin_depth - 0.5:g} mm (Kaufteil oder gedruckt), Bohrung Ø{pin_d + clearance:g} mm"}


def op_islands(model_data: dict[str, Any], layer_z: list[float] | None = None, first_layer: float | None = None,
               layer_height: float | None = None) -> dict[str, Any]:
    from .printcheck import find_islands
    model, mb = _get(model_data)
    return find_islands(model, mb, _TESS, layer_z, first_layer, layer_height)


def op_access(model_data: dict[str, Any], spec: dict[str, Any]) -> dict[str, Any]:
    from .access import check_access
    model, mb = _get(model_data)
    return check_access(model, mb, spec)


def op_print_stl(model_data: dict[str, Any], out_dir: str, parts: list[str] | None = None) -> dict[str, Any]:
    from .printcheck import write_print_stls
    model, mb = _get(model_data)
    return write_print_stls(model, mb, Path(out_dir), parts)


def op_ping() -> dict[str, Any]:
    return {"ok": True, "kernel": kernel_versions()}


def op_sleep(seconds: float) -> dict[str, Any]:
    """Nur für Tests: hängender Kernel."""
    import time
    time.sleep(seconds)
    return {"slept": seconds}


def op_motion(model_data: dict[str, Any], motion: str, steps: int | None = None) -> dict[str, Any]:
    from .assembly import analyze_motion
    model, mb = _get(model_data)
    return analyze_motion(model, mb.env, mb, motion, steps)


def op_kinematics(model_data: dict[str, Any], drive: dict[str, float]) -> dict[str, Any]:
    """Lagen aller Teile/Instanzen für vorgegebene Gelenkwerte (z. B. Schieberegler), ohne Neuaufbau."""
    from .assembly import assembly_matrices, joint_values
    model, mb = _get(model_data)
    by = {j.id: j for j in model.assembly.joints}
    for k in drive:
        if k not in by:
            raise CadError("NOT_FOUND", f"Gelenk '{k}' existiert nicht", ids=[k])
        if by[k].type == "fixed" or by[k].coupled:
            raise CadError("NOT_DRIVABLE", f"Gelenk '{k}' ist starr oder gekoppelt", ids=[k])
    vals, stops = joint_values(model, mb.env, drive)
    mats = assembly_matrices(model, mb.env, vals)
    return {"values": {k: round(v, 9) for k, v in vals.items()}, "stops": stops,
            "matrices": {k: v.round(12).tolist() for k, v in mats.items()}}


def op_ref_candidates(model_data: dict[str, Any], part: str, feature: str) -> dict[str, Any]:
    """Ersatzkandidaten für einen nicht auflösbaren Kanten- oder Flächenbezug (Körper vor dem Schritt).

    Liefert je Kandidat einen eindeutigen Selektor; nichts wird automatisch ersetzt (A-15).
    """
    from ..core.model import EdgeFeature, ShellFeature
    from .build import AXES, KERNEL_TOL, _circle_normal, _edge_center
    model, mb = _get(model_data)
    pm = model.part(part)
    f = next((x for x in pm.features if x.id == feature), None)
    if f is None:
        raise CadError("NOT_FOUND", f"Schritt '{feature}' nicht gefunden", ids=[part, feature])
    pb = mb.parts[part]
    body = pb.bodies_before.get(feature)
    if body is None:
        raise CadError("REFERENCE_UNRESOLVED", "Körper vor diesem Schritt nicht verfügbar (früherer Schritt fehlerhaft)",
                       ids=[part, feature], hint="Zuerst den früheren Fehler beheben")
    lo, hi = _bbox(body)

    def lab(v: Any, k: str) -> str:
        return f"{k.upper()}={'Minimum' if v == 'min' else 'Maximum' if v == 'max' else f'{v:g}'}"
    out: list[dict[str, Any]] = []
    if isinstance(f, EdgeFeature):
        kind = "edge"
        cur = f.edges.model_dump(mode="json")
        for i, e in enumerate(body.edges()):
            try:
                sel = selector_for_edge(body, i)
            except CadError:
                continue
            if sel.get("type", "line") == "line":
                c = _edge_center(e)
                text = f"Kante parallel {sel['parallel']}, " + ", ".join(lab(v, k) for k, v in sel["at"].items()) + f", Länge {e.length:.2f} mm"
            else:
                c = np.array([e.arc_center.X, e.arc_center.Y, e.arc_center.Z])
                text = f"Kreiskante R{sel['radius']:g}, Achse {sel['parallel']}, Mitte ({', '.join(f'{x:.2f}' for x in c)})"
            out.append({"selector": sel, "label": text, "center": [round(float(x), 4) for x in c],
                        "same_type": sel.get("type", "line") == cur.get("type", "line") and sel["parallel"] == cur["parallel"]})
        out.sort(key=lambda x: (not x["same_type"], x["label"]))
        return {"kind": "edge", "part": part, "feature": feature, "current": cur, "candidates": out[:200]}
    faces: list[dict[str, Any]] = []
    for fc in body.faces():
        if fc.geom_type != GeomType.PLANE:
            continue
        n = fc.normal_at()
        nv = np.array([n.X, n.Y, n.Z])
        ax = int(np.argmax(np.abs(nv)))
        if abs(abs(nv[ax]) - 1) > 1e-9:
            continue
        c = fc.center()
        cv = [c.X, c.Y, c.Z][ax]
        at: Any = "min" if abs(cv - lo[ax]) < KERNEL_TOL * 10 else "max" if abs(cv - hi[ax]) < KERNEL_TOL * 10 else float(round(cv, 6))
        normal = ("+" if nv[ax] > 0 else "-") + "XYZ"[ax]
        faces.append({"selector": {"normal": normal, "at": at}, "label": f"Fläche Normale {normal}, {lab(at, 'xyz'[ax])}, {fc.area:.1f} mm²",
                      "center": [round(float(c.X), 4), round(float(c.Y), 4), round(float(c.Z), 4)]})
    seen, uniq = set(), []
    for x in faces:
        k = json.dumps(x["selector"], sort_keys=True)
        if k not in seen:
            seen.add(k)
            uniq.append(x)
    if isinstance(f, ShellFeature):
        return {"kind": "faces", "part": part, "feature": feature, "current": [s_.model_dump(mode="json") for s_ in f.open], "candidates": uniq}
    sk = getattr(f, "sketch", None)
    if sk is not None and sk.plane.face is not None:
        return {"kind": "face", "part": part, "feature": feature, "current": sk.plane.face.model_dump(mode="json"), "candidates": uniq}
    raise CadError("SCHEMA_INVALID", f"Schritt '{feature}' hat keinen Kanten- oder Flächenbezug", ids=[part, feature])


def op_calibration(out_dir: str, revision: str, root: str | None = None) -> dict[str, Any]:
    from .calibration import export_calibration
    return export_calibration(Path(out_dir), revision, root=Path(root) if root else None)


def op_reconstruct(data: bytes, fmt: str, part_id: str = "rekonstruktion", label: str = "Rekonstruktion") -> dict[str, Any]:
    from .reconstruct import reconstruct_bytes
    return reconstruct_bytes(data, fmt, part_id=part_id, label=label)


def op_import_probe(data: bytes, fmt: str) -> dict[str, Any]:
    from .importers import probe
    return probe(data, fmt)


def op_finding(model_data: dict[str, Any], motion: str, part: str, q: float, phase: str | None = None,
               tol_min: float | None = None, tol_source: str | None = None) -> dict[str, Any]:
    from .probe import SLIDE_FIT_MIN, analyze_finding
    model, mb = _get(model_data)
    return analyze_finding(model, mb.env, mb, motion, part, float(q), phase,
                           SLIDE_FIT_MIN if tol_min is None else float(tol_min), tol_source or "Richtwert FDM-Gleitpassung")


def op_probe(model_data: dict[str, Any], motion: str, q: float, phase: str | None, parts: list[str], center: list[float],
             size: float, out_dir: str, revision: str, info: dict[str, Any], root: str | None = None) -> dict[str, Any]:
    from .probe import export_probe, probe_bodies
    model, mb = _get(model_data)
    bodies = probe_bodies(model, mb.env, mb, motion, float(q), phase, parts, center, float(size))
    return export_probe(Path(out_dir), revision, bodies, info, root=Path(root) if root else None)


def op_render(model_data: dict[str, Any], **kw: Any) -> dict[str, Any]:
    """Agentenbild: offline gerendert (siehe render.py)."""
    from .render import render
    model, mb = _get(model_data)
    return render(model, mb, **kw)


def op_demo(model_data: dict[str, Any], motion: str | None = None, n: int = 48, width: int = 640, height: int = 360,
            yaw: float = 30.0, label: str = "CAD-Demo", bilder: bool = False, schnitt: bool | None = None) -> dict[str, Any]:
    """Funktionsdemo (GIF, optional Einzelbilder für MP4) aus dieser Revision, siehe demo.py."""
    import base64
    from .demo import demo_frames, gif_bytes, png_b64_list
    model, mb = _get(model_data)
    d = demo_frames(model, mb, motion, n, width, height, yaw, label, schnitt=schnitt)
    g = gif_bytes(d["frames"])
    out = {k: d[k] for k in ("joint", "von", "bis", "bewegt", "bilder", "schnitt")}
    out.update({"revision": mb.revision, "gif_b64": base64.b64encode(g).decode("ascii"), "gif_bytes": len(g),
                "dauer_ms": sum(ms for _, ms in d["frames"])})
    if bilder:
        out["frames"] = png_b64_list(d["frames"])
    return out


def op_distance(model_data: dict[str, Any], a: str, b: str, mode: str = "assembly") -> dict[str, Any]:
    """Exakter Mindestabstand zweier Teile/Instanzen mit nächsten Punkten (Kernel)."""
    from .render import distance
    model, mb = _get(model_data)
    return distance(model, mb, a, b, mode)


def op_orient(model_data: dict[str, Any], part: str, threshold_deg: float | None = None,
              limits: dict[str, Any] | None = None) -> dict[str, Any]:
    """Automatische Druckausrichtung: Kandidaten bewerten (Stütze, Festigkeit, Stand, Höhe)."""
    from .orient import analyze
    model, mb = _get(model_data)
    return analyze(model, mb, part, threshold_deg, limits, _TESS)


OPS = {
    "orient": op_orient,
    "render": op_render, "demo": op_demo, "distance": op_distance,
    "access": op_access, "finding": op_finding, "probe": op_probe, "islands": op_islands, "split_plan": op_split_plan, "orientations": op_orientations, "ref_candidates": op_ref_candidates, "calibration": op_calibration, "import_probe": op_import_probe, "reconstruct": op_reconstruct, "motion": op_motion, "kinematics": op_kinematics, "build": op_build, "report": op_report, "metrics": op_metrics, "export": op_export, "testfit": op_testfit,
       "selector": op_selector, "sketch_refs": op_sketch_refs, "measure": op_measure, "pins": op_pins, "printcheck": op_printcheck, "print_stl": op_print_stl, "ping": op_ping, "sleep": op_sleep}


def dispatch(kind: str, kwargs: dict[str, Any]) -> dict[str, Any]:
    root = kwargs.pop("_root", None)
    if root is not None:
        from .importers import set_root
        set_root(root or None)
    fn = OPS.get(kind)
    if fn is None:
        raise CadError("INTERNAL", f"Unbekannter Geometrieauftrag {kind}")
    try:
        return fn(**kwargs)
    except OSError as e:  # Dateizugriff: pfadbedingt -> INVALID_PATH, sonst WRITE_FAILED (nicht INTERNAL)
        import os

        from ..core.outputs import os_error_to_cad
        fn_ = e.filename if isinstance(e.filename, (str, bytes)) else (kwargs.get("out_dir") or "")
        raise os_error_to_cad(e, Path(os.fsdecode(fn_)), "Dateizugriff") from None
