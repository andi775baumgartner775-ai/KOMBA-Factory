"""Fester Adapter: typisierte Features -> build123d-Aufrufe.

Kein Projektcode wird ausgefuehrt. Jede Operation wird nach dem Schritt auf Gueltigkeit
und genau einen Solid geprueft. Mehrdeutige Kanten-Selektoren blockieren (REFERENCE_UNRESOLVED).
"""
from __future__ import annotations

import math
from dataclasses import dataclass, field
from typing import Any

import numpy as np
from build123d import Align, Box, Cylinder, GeomType, Location, Pos, Rot
from nanocct.gp import gp_Trsf

from ..core.errors import CadError, Issue
from ..core.expr import Env
from ..core.jsonio import content_hash
from ..core.model import ImportFeature, ProfileFeature, SphereFeature, BoxFeature, CylinderFeature, EdgeFeature, EdgeSelector, HoleFeature, Model, Part, Pose

KERNEL_TOL = 1e-6  # Toleranz des CAD-Kernels, unabhaengig von FDM-Passungen
AXES = {"X": 0, "Y": 1, "Z": 2}
MIN_ALIGN = (Align.MIN, Align.MIN, Align.MIN)
CYL_ALIGN = (Align.CENTER, Align.CENTER, Align.MIN)


def kernel_versions() -> dict[str, str]:
    import importlib.metadata as md
    out = {}
    for name in ("build123d", "nanocct"):
        try:
            out[name] = md.version(name)
        except md.PackageNotFoundError:
            out[name] = "unknown"
    return out


# ---------------------------------------------------------------- Transformationen

def pose_matrix(pose: Pose | None, env: Env) -> np.ndarray:
    """4x4-Matrix: intrinsische Drehungen um lokale X, dann Y, dann Z (M = Rx*Ry*Rz), Translation zuletzt."""
    m = np.eye(4)
    if pose is None:
        return m
    rx, ry, rz = (math.radians(a) for a in pose.rotation)

    def Rx(a):
        c, s = math.cos(a), math.sin(a)
        return np.array([[1, 0, 0], [0, c, -s], [0, s, c]])

    def Ry(a):
        c, s = math.cos(a), math.sin(a)
        return np.array([[c, 0, s], [0, 1, 0], [-s, 0, c]])

    def Rz(a):
        c, s = math.cos(a), math.sin(a)
        return np.array([[c, -s, 0], [s, c, 0], [0, 0, 1]])

    r = Rx(rx) @ Ry(ry) @ Rz(rz)
    r[np.abs(r) < 1e-15] = 0.0
    # Exakte Werte bei Vielfachen von 90 Grad, damit Exporte nicht verrauschen
    r = np.where(np.abs(r - np.round(r)) < 1e-12, np.round(r), r)
    m[:3, :3] = r
    m[:3, 3] = env.vec(pose.translation)
    return m


def location_from_matrix(m: np.ndarray) -> Location:
    t = gp_Trsf()
    t.SetValues(*[float(m[i, j]) for i in range(3) for j in range(4)])
    return Location(t)


def apply_matrix(shape: Any, m: np.ndarray) -> Any:
    if np.allclose(m, np.eye(4)):
        return shape
    return shape.moved(location_from_matrix(m))


# ---------------------------------------------------------------- Aufloesen

def resolve_part(part: Part, env: Env) -> dict[str, Any]:
    """Teil mit eingesetzten Zahlenwerten. Dient als Cache-Schluessel und fuer Vergleiche."""
    def r(v: Any) -> Any:
        if isinstance(v, dict) and len(v) == 1 and next(iter(v)) in ("ref", "add", "sub", "mul", "div"):
            return env.evaluate(v)
        if isinstance(v, dict):
            return {k: r(x) for k, x in v.items()}
        if isinstance(v, list):
            return [r(x) for x in v]
        return v
    # Poses only affect the matrices built by build_model. Reuse local solids
    # and meshes during motion checks, even for complex gear profiles.
    return r(part.model_dump(mode="json", exclude={"label", "color", "material_label", "assembly_pose", "print_pose"}))


@dataclass
class PartBuild:
    part_id: str
    solid: Any | None
    key: str
    steps: list[dict[str, Any]] = field(default_factory=list)  # je Feature: id, ok, Fehler
    error: list[dict[str, Any]] | None = None
    bodies_before: dict[str, Any] = field(default_factory=dict)  # Koerper vor einer Kantenoperation


def _check_solid(shape: Any, part_id: str, fid: str) -> Any:
    solids = shape.solids() if shape is not None else []
    if len(solids) != 1:
        raise CadError("GEOMETRY_INVALID",
                       f"Schritt '{fid}' ergibt {len(solids)} getrennte Koerper. Je Teil ist genau ein Solid erlaubt.",
                       path=f"parts/{part_id}/features/{fid}", ids=[part_id, fid],
                       hint="Getrennte Teile als eigene Eintraege modellieren")
    s = solids[0]
    if not s.is_valid:
        raise CadError("GEOMETRY_INVALID", f"Schritt '{fid}' erzeugt ungueltige Geometrie", path=f"parts/{part_id}/features/{fid}",
                       ids=[part_id, fid])
    v = s.volume
    if not (v > 1e-9 and math.isfinite(v)):
        raise CadError("GEOMETRY_INVALID", f"Schritt '{fid}' ergibt kein positives Volumen", path=f"parts/{part_id}/features/{fid}",
                       ids=[part_id, fid])
    return s


def _cyl(d: float, h: float, at: tuple[float, float, float], axis: str) -> Any:
    c = Cylinder(d / 2, h, align=CYL_ALIGN)
    if axis == "X":
        c = Rot(0, 90, 0) * c
    elif axis == "Y":
        c = Rot(-90, 0, 0) * c
    return Pos(*at) * c


def _bbox(shape: Any) -> tuple[np.ndarray, np.ndarray]:
    bb = shape.bounding_box(optimal=True)
    return np.array([bb.min.X, bb.min.Y, bb.min.Z]), np.array([bb.max.X, bb.max.Y, bb.max.Z])


def _edge_dir(e: Any) -> np.ndarray:
    t = e.tangent_at(0)
    return np.array([t.X, t.Y, t.Z])


def _edge_center(e: Any) -> np.ndarray:
    c = e.center()
    return np.array([c.X, c.Y, c.Z])


def resolve_edges(body: Any, sel: EdgeSelector, env: Env, path: str, ids: list[str]) -> list[Any]:
    ax = AXES[sel.parallel]
    lo, hi = _bbox(body)
    hits = []
    for e in body.edges():
        if e.geom_type != GeomType.LINE:
            continue
        d = _edge_dir(e)
        if abs(abs(d[ax]) - 1) > 1e-9:
            continue
        c = _edge_center(e)
        ok = True
        for k, v in sel.at.items():
            i = "xyz".index(k)
            target = lo[i] if v == "min" else hi[i] if v == "max" else env.evaluate(v, path)
            if abs(c[i] - target) > KERNEL_TOL * 10:
                ok = False
                break
        if ok:
            hits.append(e)
    if len(hits) != sel.count:
        desc = f"gerade Kante parallel {sel.parallel}" + "".join(
            f", {k.upper()}={'Minimum' if v == 'min' else 'Maximum' if v == 'max' else v}" for k, v in sel.at.items())
        cands = []
        for e in body.edges():
            if e.geom_type == GeomType.LINE and abs(abs(_edge_dir(e)[ax]) - 1) < 1e-9:
                c = _edge_center(e)
                cands.append("(" + ", ".join(f"{x:.3f}" for x in c) + ")")
        raise CadError("REFERENCE_UNRESOLVED",
                       f"Selektor '{desc}' trifft {len(hits)} Kante(n), erwartet {sel.count}. Keine automatische Ersatzkante.",
                       path=path, ids=ids,
                       hint="Lagekriterien ergaenzen oder Kante neu auswaehlen. Kandidaten (Mittelpunkte): " + ", ".join(cands[:12]))
    return hits


def build_part(part: Part, env: Env) -> PartBuild:
    resolved = resolve_part(part, env)
    key = content_hash(resolved)
    pb = PartBuild(part.id, None, key)
    body = None
    for f in part.features:
        path = f"parts/{part.id}/features/{f.id}"
        ids = [part.id, f.id]
        try:
            if isinstance(f, ImportFeature):
                from base64 import b64decode
                from pathlib import Path
                from tempfile import TemporaryDirectory
                from build123d import Mesher, import_step

                with TemporaryDirectory() as temp:
                    source = Path(temp) / ("model." + f.op)
                    source.write_bytes(b64decode(f.data, validate=True))
                    if f.op == "step":
                        imported = import_step(str(source))
                        if f.solid is not None:
                            imported = imported.solids()[f.solid]
                    else:
                        from .export import verify_stl
                        if source.stat().st_size > 100084 or f.solid is not None:
                            raise CadError("SCHEMA_INVALID","Binäre STL mit maximal 2.000 Dreiecken ohne Körperindex erwartet")
                        stats = verify_stl(source)
                        if not stats["closed"] or not stats["oriented"] or stats["volume"] <= 0:
                            raise CadError("GEOMETRY_INVALID","Geschlossene, orientierte STL erforderlich")
                        shapes = Mesher().read(str(source))
                        if len(shapes) != 1 or abs(shapes[0].volume-stats["volume"]) > max(0.01, stats["volume"] * 1e-4):
                            raise CadError("GEOMETRY_INVALID","STL muss einen geschlossenen Körper ergeben")
                        imported = shapes[0]
                body = Pos(*env.vec(f.at)) * imported
            elif isinstance(f, BoxFeature):
                sx, sy, sz = env.vec(f.size, path + "/size")
                tool = Pos(*env.vec(f.at, path + "/at")) * Box(sx, sy, sz, align=MIN_ALIGN)
                body = tool if f.op == "box" else (body + tool if f.op == "add_box" else body - tool)
            elif isinstance(f, CylinderFeature):
                tool = _cyl(env.evaluate(f.diameter), env.evaluate(f.height), env.vec(f.at), f.axis)
                body = tool if f.op == "cylinder" else (body + tool if f.op == "add_cylinder" else body - tool)
            elif isinstance(f, (SphereFeature, ProfileFeature)):
                from build123d import Axis, Plane, Polygon, Sphere, extrude, revolve
                if isinstance(f, SphereFeature):
                    tool = Sphere(env.evaluate(f.diameter) / 2)
                else:
                    points = [(env.evaluate(x), env.evaluate(y)) for x, y in f.points]
                    face = Polygon(*points, align=None)
                    if not face.is_valid:
                        raise CadError("GEOMETRY_INVALID", "Ungültiges Profil", path=path)
                    if f.height is None:
                        tool = revolve(Plane.XZ * face, axis=Axis.Z)
                    else:
                        tool = extrude(face, amount=env.evaluate(f.height), dir=(0, 0, 1))
                tool = Pos(*env.vec(f.at)) * tool
                if f.op.startswith("cut_"):
                    body = body - tool
                elif f.op.startswith("add_"):
                    body = body + tool
                else:
                    body = tool
            elif isinstance(f, HoleFeature):
                d = env.evaluate(f.diameter)
                at = list(env.vec(f.at))
                axis = f.direction[1]
                ai = AXES[axis]
                sign = 1 if f.direction[0] == "+" else -1
                if f.through:
                    lo, hi = _bbox(body)
                    start = lo[ai] - 1.0
                    length = (hi[ai] - lo[ai]) + 2.0  # kleiner Ueberstand auf beiden Seiten
                    at[ai] = start
                    tool = _cyl(d, length, tuple(at), axis)
                else:
                    depth = env.evaluate(f.depth)
                    if sign < 0:
                        at[ai] -= depth
                    tool = _cyl(d, depth, tuple(at), axis)
                body = body - tool
            elif isinstance(f, EdgeFeature):
                pb.bodies_before[f.id] = body
                edges = resolve_edges(body, f.edges, env, path + "/edges", ids)
                size = env.evaluate(f.size)
                try:
                    body = body.fillet(size, edges) if f.op == "fillet" else body.chamfer(size, None, edges)
                except Exception as e:  # noqa: BLE001 - Kernel meldet ungueltigen Radius als Ausnahme
                    raise CadError("GEOMETRY_ERROR",
                                   f"{'Rundung' if f.op == 'fillet' else 'Fase'} mit {size:g} mm nicht moeglich: {type(e).__name__}",
                                   path=path + "/size", ids=ids, hint="Kleineres Mass waehlen") from None
            body = _check_solid(body, part.id, f.id)
            pb.steps.append({"id": f.id, "ok": True})
        except CadError as e:
            pb.steps.append({"id": f.id, "ok": False, "errors": e.to_list()})
            pb.error = e.to_list()
            pb.solid = None
            return pb
        except Exception as e:  # noqa: BLE001
            err = CadError("GEOMETRY_ERROR", f"Kernel-Fehler in Schritt '{f.id}': {type(e).__name__}: {e}", path=path, ids=ids)
            pb.steps.append({"id": f.id, "ok": False, "errors": err.to_list()})
            pb.error = err.to_list()
            return pb
    pb.solid = body
    return pb


# ---------------------------------------------------------------- Auswahl -> Selektor

def selector_for_edge(body: Any, edge_index: int) -> dict[str, Any]:
    """Erzeugt aus einer im Viewer gewaehlten Kante einen dauerhaften Selektor oder einen klaren Fehler."""
    edges = body.edges()
    if not (0 <= edge_index < len(edges)):
        raise CadError("REFERENCE_UNRESOLVED", "Gewaehlte Kante gehoert nicht zum aktuellen Build", hint="Neu auswaehlen")
    e = edges[edge_index]
    if e.geom_type != GeomType.LINE:
        raise CadError("REFERENCE_UNRESOLVED", "Nur gerade Kanten werden in Version 0.1 unterstuetzt")
    d = _edge_dir(e)
    ax = int(np.argmax(np.abs(d)))
    if abs(abs(d[ax]) - 1) > 1e-9:
        raise CadError("REFERENCE_UNRESOLVED", "Nur achsparallele Kanten werden in Version 0.1 unterstuetzt")
    lo, hi = _bbox(body)
    c = _edge_center(e)
    at: dict[str, Any] = {}
    for i in range(3):
        if i == ax:
            continue
        k = "xyz"[i]
        if abs(c[i] - lo[i]) < KERNEL_TOL * 10:
            at[k] = "min"
        elif abs(c[i] - hi[i]) < KERNEL_TOL * 10:
            at[k] = "max"
        else:
            at[k] = float(round(c[i], 6))
    sel = {"type": "line", "parallel": "XYZ"[ax], "at": at, "count": 1}
    return sel


# ---------------------------------------------------------------- Messungen

def solid_metrics(solid: Any) -> dict[str, Any]:
    lo, hi = _bbox(solid)
    return {"bbox": {"min": [round(float(x), 6) for x in lo], "max": [round(float(x), 6) for x in hi],
                     "size": [round(float(x), 6) for x in hi - lo]},
            "volume": round(float(solid.volume), 6), "solids": len(solid.solids()), "valid": bool(solid.is_valid)}


def intersection_volume(a: Any, b: Any) -> float:
    inter = a & b
    try:
        return float(sum(s.volume for s in inter.solids()))
    except AttributeError:
        return float(inter.volume)


@dataclass
class ModelBuild:
    revision: str
    env: Env
    parts: dict[str, PartBuild]
    matrices: dict[str, dict[str, np.ndarray]]
    errors: list[dict[str, Any]]


_CACHE: dict[str, PartBuild] = {}
_CACHE_ORDER: list[str] = []
_CACHE_MAX = 64


def build_model(model: Model, revision: str, env: Env) -> ModelBuild:
    parts: dict[str, PartBuild] = {}
    matrices: dict[str, dict[str, np.ndarray]] = {}
    errors: list[dict[str, Any]] = []
    for p in model.parts:
        key = content_hash(resolve_part(p, env))
        pb = _CACHE.get(key)
        if pb is None:
            pb = build_part(p, env)
            if pb.error is None:
                _CACHE[key] = pb
                _CACHE_ORDER.append(key)
                while len(_CACHE_ORDER) > _CACHE_MAX:
                    _CACHE.pop(_CACHE_ORDER.pop(0), None)
        parts[p.id] = pb
        if pb.error:
            errors.extend(pb.error)
        matrices[p.id] = {"assembly": pose_matrix(p.assembly_pose, env), "print": print_matrix(p, env, pb.solid)}
    return ModelBuild(revision, env, parts, matrices, errors)


def print_matrix(p: Part, env: Env, solid: Any | None) -> np.ndarray:
    """Drucklage direkt aus dem lokalen Modell, danach Unterkante auf Z = 0."""
    m = pose_matrix(p.print_pose, env)
    if solid is None:
        return m
    moved = apply_matrix(solid, m)
    lo, _ = _bbox(moved)
    m = m.copy()
    m[2, 3] -= lo[2]
    if abs(m[2, 3]) < 1e-12:
        m[2, 3] = 0.0
    return m


def issues_to_error(errors: list[dict[str, Any]]) -> CadError:
    return CadError.many([Issue(e["code"], e["message"], e.get("path", ""), e.get("ids", []), e.get("hint")) for e in errors])
