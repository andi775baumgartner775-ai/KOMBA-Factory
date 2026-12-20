"""Fester Adapter: typisierte Features -> build123d-Aufrufe.

Kein Projektcode wird ausgeführt. Jede Operation wird nach dem Schritt auf Gültigkeit
und genau einen Solid geprüft. Mehrdeutige Kanten-Selektoren blockieren (REFERENCE_UNRESOLVED).
"""
from __future__ import annotations

import math
from dataclasses import dataclass, field
from typing import Any

import numpy as np
from build123d import Align, Axis as BAxis, Box, Cone, Cylinder, GeomType, Location, Plane, Pos, Rot, Vector
from nanocct.gp import gp_Trsf

from ..core.errors import CadError, Issue
from ..core.expr import Env
from ..core.jsonio import content_hash
from ..core.model import (BoxFeature, CylinderFeature, ThreadFeature, EdgeFeature, EdgeSelector, ExtrudeFeature, FaceSelector,
                          HoleFeature, LoftFeature, MirrorFeature, Model, Part, PatternFeature, Pose, RevolveFeature,
                          ShellFeature, SweepFeature, ImportFeature)
from ..core.sketch import dimension_values, solve_sketch

KERNEL_TOL = 1e-6  # Toleranz des CAD-Kernels, unabhängig von FDM-Passungen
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


# ---------------------------------------------------------------- Auflösen

def resolve_part(part: Part, env: Env) -> dict[str, Any]:
    """Teil mit eingesetzten Zahlenwerten. Dient als Cache-Schlüssel und für Vergleiche."""
    def r(v: Any) -> Any:
        if isinstance(v, dict) and len(v) == 1 and next(iter(v)) in ("ref", "add", "sub", "mul", "div"):
            return env.evaluate(v)
        if isinstance(v, dict):
            return {k: r(x) for k, x in v.items()}
        if isinstance(v, list):
            return [r(x) for x in v]
        return v
    return r(part.model_dump(mode="json", exclude={"label", "color", "material_label", "branches", "branch_label"}))


@dataclass
class PartBuild:
    part_id: str
    solid: Any | None
    key: str
    steps: list[dict[str, Any]] = field(default_factory=list)  # je Feature: id, ok, Fehler
    error: list[dict[str, Any]] | None = None
    bodies_before: dict[str, Any] = field(default_factory=dict)  # Körper vor einer Kantenoperation
    sketches: dict[str, dict[str, Any]] = field(default_factory=dict)  # Löserergebnis + Ebene je Skizzenschritt
    tools: dict[str, tuple[Any, str]] = field(default_factory=dict)  # Werkzeugkörper + Art (add/cut) je Schritt


def _check_solid(shape: Any, part_id: str, fid: str) -> Any:
    solids = shape.solids() if shape is not None else []
    if len(solids) != 1:
        raise CadError("GEOMETRY_INVALID",
                       f"Schritt '{fid}' ergibt {len(solids)} getrennte Körper. Je Teil ist genau ein Solid erlaubt.",
                       path=f"parts/{part_id}/features/{fid}", ids=[part_id, fid],
                       hint="Getrennte Teile als eigene Einträge modellieren")
    s = solids[0]
    if not s.is_valid:
        raise CadError("GEOMETRY_INVALID", f"Schritt '{fid}' erzeugt ungültige Geometrie", path=f"parts/{part_id}/features/{fid}",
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


def _thread(d: float, pitch: float, length: float, at: tuple[float, float, float], axis: str, clearance: float,
            internal: bool) -> Any:
    """Gewindekörper: Kernzylinder plus entlang einer Schraubenlinie geführtes 60°-Trapez, auf die Länge gekappt.

    Außen (Bolzen): Außenradius d/2 − Spiel. Innen (Werkzeug für die Mutter): Außenradius d/2 + Spiel.
    Gangtiefe 0,6134·P, Zahngrund 0,85·P breit, Zahnspitze 0,125·P breit.
    """
    from build123d import Helix, Plane, Polygon, SweepFrame, sweep
    h = 0.6134 * pitch
    r_major = d / 2 + (clearance if internal else -clearance)
    r_minor = r_major - h
    if r_minor <= 0.2:
        raise CadError("OUT_OF_RANGE", "Gewinde: Kerndurchmesser wird zu klein (Durchmesser größer oder Steigung kleiner wählen)")
    w, cr = 0.425 * pitch, 0.0625 * pitch
    core = Cylinder(r_minor, length, align=CYL_ALIGN)
    cap = Cylinder(r_major + 1, length, align=CYL_ALIGN)
    helix = Helix(pitch, length + 2 * pitch, r_minor, center=(0, 0, -pitch))
    # Sollvolumen aus Kern + Gangquerschnitt × Bahnlänge (Guldin): fängt stille Fehlvereinigungen des Kernels ab
    expect = core.volume + 0.4875 * pitch * h * (length / pitch) * 2 * math.pi * (r_minor + 0.38 * h)
    c = None
    for ef in (0.1, 0.2, 0.02, 0.15, 0.05):       # Überlappung in den Kern; erste gültige Variante gewinnt
        e = min(ef * pitch, r_minor / 2)
        pts = [(r_minor - e, -w), (r_minor, -w), (r_major, -cr), (r_major, cr), (r_minor, w), (r_minor - e, w)]
        try:
            ridge = sweep(Plane.XZ.shift_origin((0, 0, -pitch)) * Polygon(*pts, align=None), path=helix, frame=SweepFrame.FRENET)
            cand = core + (ridge & cap)
            solids = cand.solids()
        except Exception:  # noqa: BLE001 – OCCT-Ausnahme: nächste Variante
            continue
        if len(solids) == 1 and cand.is_valid and abs(cand.volume - expect) / expect < 0.03:
            c = solids[0]
            break
    if c is None:
        raise CadError("GEOMETRY_INVALID", "Gewinde ließ sich nicht als ein gültiger Körper erzeugen",
                       hint="Steigung, Durchmesser oder Länge leicht ändern")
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


def _circle_normal(e: Any) -> np.ndarray:
    try:
        n = e.normal()
        return np.array([n.X, n.Y, n.Z])
    except Exception:  # noqa: BLE001 - Bogen ohne eindeutige Ebene
        pts = [np.array([e.position_at(t).X, e.position_at(t).Y, e.position_at(t).Z]) for t in (0, 0.33, 0.66)]
        n = np.cross(pts[1] - pts[0], pts[2] - pts[0])
        return n / (np.linalg.norm(n) or 1)


def _resolve_circle_edges(body: Any, sel: EdgeSelector, env: Env, path: str, ids: list[str]) -> list[Any]:
    ax = AXES[sel.parallel]
    lo, hi = _bbox(body)
    r_want = env.evaluate(sel.radius, path + "/radius") if sel.radius is not None else None
    hits, cands = [], []
    for e in body.edges():
        if e.geom_type != GeomType.CIRCLE:
            continue
        n = _circle_normal(e)
        if abs(abs(n[ax]) - 1) > 1e-9:
            continue
        c = np.array([e.arc_center.X, e.arc_center.Y, e.arc_center.Z])
        cands.append(f"R{e.radius:.3f} @ (" + ", ".join(f"{x:.3f}" for x in c) + ")")
        if r_want is not None and abs(e.radius - r_want) > KERNEL_TOL * 10:
            continue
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
        raise CadError("REFERENCE_UNRESOLVED",
                       f"Kreiskanten-Selektor (Achse {sel.parallel}) trifft {len(hits)} Kante(n), erwartet {sel.count}. "
                       "Keine automatische Ersatzkante.", path=path, ids=ids,
                       hint="Mittelpunkt/Radius ergänzen oder Kante neu auswählen. Kandidaten: " + ", ".join(cands[:12]))
    return hits


def resolve_edges(body: Any, sel: EdgeSelector, env: Env, path: str, ids: list[str]) -> list[Any]:
    if sel.type == "circle":
        return _resolve_circle_edges(body, sel, env, path, ids)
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
                       hint="Lagekriterien ergänzen oder Kante neu auswählen. Kandidaten (Mittelpunkte): " + ", ".join(cands[:12]))
    return hits


def _dir_vec(direction: str) -> np.ndarray:
    v = np.zeros(3)
    v[AXES[direction[1]]] = 1.0 if direction[0] == "+" else -1.0
    return v


def _along(solid: Any, start: Any, d: np.ndarray) -> Any:
    """Körper, der lokal entlang +Z ab dem Ursprung liegt, an 'start' entlang Richtung 'd' setzen."""
    x = np.array([1.0, 0, 0]) if abs(d[0]) < 0.9 else np.array([0, 1.0, 0])
    pl = Plane(origin=Vector(*map(float, start)), x_dir=Vector(*np.cross(d, np.cross(x, d))), z_dir=Vector(*d))
    return pl.location * solid


def _hole_tool(f: HoleFeature, body: Any, env: Env, path: str) -> Any:
    d = env.evaluate(f.diameter, path + "/diameter")
    ai = AXES[f.direction[1]]
    dv = _dir_vec(f.direction)
    at = np.array(env.vec(f.at, path + "/at"), dtype=float)
    lo, hi = _bbox(body)
    if f.through:
        at[ai] = hi[ai] if dv[ai] < 0 else lo[ai]  # Eintritt auf der Gegenseite der Bohrrichtung
        depth = hi[ai] - lo[ai]
    else:
        depth = env.evaluate(f.depth, path + "/depth")
    over = 1.0  # Überstand gegen koplanare Flächen
    tool = _along(Cylinder(d / 2, depth + 2 * over if f.through else depth + over, align=CYL_ALIGN), at - dv * over, dv)
    if f.sink == "counterbore":
        sd = env.evaluate(f.sink_diameter, path + "/sink_diameter")
        sdep = env.evaluate(f.sink_depth, path + "/sink_depth")
        if sd <= d:
            raise CadError("OUT_OF_RANGE", f"Senkdurchmesser {sd:g} mm muss größer als die Bohrung ({d:g} mm) sein",
                           path=path + "/sink_diameter")
        if sdep >= depth:
            raise CadError("OUT_OF_RANGE", f"Senktiefe {sdep:g} mm muss kleiner als die Bohrtiefe ({depth:g} mm) sein",
                           path=path + "/sink_depth")
        tool = tool + _along(Cylinder(sd / 2, sdep + over, align=CYL_ALIGN), at - dv * over, dv)
    elif f.sink == "countersink":
        sd = env.evaluate(f.sink_diameter, path + "/sink_diameter")
        ang = env.evaluate(f.sink_angle, path + "/sink_angle") if f.sink_angle is not None else 90.0
        if sd <= d:
            raise CadError("OUT_OF_RANGE", f"Senkdurchmesser {sd:g} mm muss größer als die Bohrung ({d:g} mm) sein",
                           path=path + "/sink_diameter")
        if not 30 <= ang <= 150:
            raise CadError("OUT_OF_RANGE", f"Senkwinkel {ang:g}° außerhalb 30–150°", path=path + "/sink_angle")
        t = math.tan(math.radians(ang / 2))
        h = (sd - d) / 2 / t
        if h >= depth:
            raise CadError("OUT_OF_RANGE", "Kegelsenkung ist tiefer als die Bohrung", path=path + "/sink_diameter")
        r_top = sd / 2 + over * t  # Kegel über die Oberfläche hinaus verlängert
        tool = tool + _along(Cone(r_top, d / 2, h + over, align=CYL_ALIGN), at - dv * over, dv)
    if f.teardrop:
        # Quadrat mit Ecke in der Bohrachse, Diagonale zur Spitze: Seiten tangential an den Kreis (45°-Dach)
        r = d / 2
        L = depth + 2 * over if f.through else depth + over
        up = _dir_vec(f.teardrop_up)
        side = np.cross(up, dv)
        c45 = math.sqrt(0.5)
        R = np.column_stack([side, up, dv]) @ np.array([[c45, -c45, 0], [c45, c45, 0], [0, 0, 1]])
        m = np.eye(4)
        m[:3, :3] = R
        m[:3, 3] = at - dv * over
        tool = tool + apply_matrix(Box(r, r, L, align=(Align.MIN, Align.MIN, Align.MIN)), m)
    return tool


def _resolve_faces(body: Any, sels: list[FaceSelector], env: Env, path: str, ids: list[str]) -> list[Any]:
    lo, hi = _bbox(body)
    out = []
    for k, sel in enumerate(sels):
        ax = AXES[sel.normal[1]]
        want = 1.0 if sel.normal[0] == "+" else -1.0
        coord = lo[ax] if sel.at == "min" else hi[ax] if sel.at == "max" else env.evaluate(sel.at, f"{path}/{k}/at")
        hits = []
        for fc in body.faces():
            if fc.geom_type != GeomType.PLANE:
                continue
            n = fc.normal_at()
            c = fc.center()
            if abs((n.X, n.Y, n.Z)[ax] - want) < 1e-9 and abs((c.X, c.Y, c.Z)[ax] - coord) < KERNEL_TOL * 10:
                hits.append(fc)
        if not hits:
            raise CadError("REFERENCE_UNRESOLVED", f"Keine ebene Fläche mit Normale {sel.normal} bei {'XYZ'[ax]} = {coord:g} mm",
                           path=f"{path}/{k}", ids=ids, hint="Fläche neu wählen")
        out.extend(hits)
    return out


def _apply(body: Any, tool: Any, mode: str) -> Any:
    if mode == "start":
        return tool
    return body + tool if mode == "add" else body - tool


def _mode_of(op: str) -> str:
    if op.startswith("add_"):
        return "add"
    if op.startswith("cut_") or op == "hole":
        return "cut"
    return "start"


def _sketch_step(f: Any, body: Any, env: Env, path: str, ids: list[str], pb: "PartBuild", sk: Any, key: str):
    from .sketchgeo import project_sources, resolve_plane
    fr = resolve_plane(sk.plane, body, env.evaluate, path + "/plane", ids)
    sk, projected = project_sources(sk, body, fr, path, ids)
    vals = dimension_values(sk, env.evaluate, path)
    solved = solve_sketch(sk, vals)
    pb.sketches[key] = {"plane": fr.info(), **solved.to_dict(), **({"projected": projected} if projected else {})}
    if solved.status == "widersprüchlich":
        raise CadError("SKETCH_CONFLICT", f"Skizze in '{f.id}' ist widersprüchlich: keine Lösung für alle Bedingungen",
                       path=path, ids=ids + solved.conflicting[:6],
                       hint="Eine der Bedingungen entfernen oder ändern: " + ", ".join(solved.conflicting[:6]))
    if solved.warnings:
        raise CadError("SKETCH_PROFILE", "; ".join(solved.warnings), path=path, ids=ids)
    return fr, solved


def _feature_tool(f: Any, body: Any, env: Env, path: str, ids: list[str], pb: "PartBuild") -> Any:
    """Werkzeugkörper eines formgebenden Schritts in Teilkoordinaten."""
    if isinstance(f, BoxFeature):
        sx, sy, sz = env.vec(f.size, path + "/size")
        return Pos(*env.vec(f.at, path + "/at")) * Box(sx, sy, sz, align=MIN_ALIGN)
    if isinstance(f, CylinderFeature):
        return _cyl(env.evaluate(f.diameter), env.evaluate(f.height), env.vec(f.at), f.axis)
    if isinstance(f, ThreadFeature):
        return _thread(env.evaluate(f.diameter), env.evaluate(f.pitch), env.evaluate(f.length), env.vec(f.at), f.axis,
                       env.evaluate(f.clearance), internal=f.op == "cut_thread")
    if isinstance(f, HoleFeature):
        return _hole_tool(f, body, env, path)
    if isinstance(f, ImportFeature):
        from .importers import load_import
        s = load_import(f)
        k = env.evaluate(f.scale, path + "/scale")
        if not k > 0:
            raise CadError("OUT_OF_RANGE", "Skalierung muss größer als 0 sein", path=path + "/scale", ids=ids)
        if abs(k - 1) > 1e-12:
            s = s.scale(k)
        return Pos(*env.vec(f.at, path + "/at")) * s
    if isinstance(f, (ExtrudeFeature, RevolveFeature)):
        from .sketchgeo import sketch_solid
        fr, solved = _sketch_step(f, body, env, path + "/sketch", ids, pb, f.sketch, f.id)
        return sketch_solid(f, solved, fr, env.evaluate, path, ids)
    if isinstance(f, SweepFeature):
        from .sketchgeo import path_wire, profile_regions, region_faces
        from build123d import Transition, sweep
        fr, solved = _sketch_step(f, body, env, path + "/sketch", ids, pb, f.sketch, f.id)
        pfr, psolved = _sketch_step(f, body, env, path + "/path", ids, pb, f.path, f.id + ".path")
        faces = region_faces(profile_regions(solved.entities, path + "/sketch", ids), fr, path + "/sketch", ids)
        if len(faces) != 1:
            raise CadError("SKETCH_PROFILE", f"Sweep braucht genau ein Profil (gefunden {len(faces)})", path=path + "/sketch", ids=ids)
        wire = path_wire(psolved.entities, pfr, path + "/path", ids)
        try:
            tool = sweep(faces[0], path=wire, transition=Transition.ROUND if f.transition == "round" else Transition.RIGHT)
        except Exception as e:  # noqa: BLE001
            raise CadError("GEOMETRY_ERROR", f"Sweep nicht möglich: {type(e).__name__}", path=path, ids=ids,
                           hint="Profil am Pfadanfang senkrecht zum Pfad legen; enge Bögen vermeiden") from None
        return tool
    if isinstance(f, LoftFeature):
        from .sketchgeo import profile_regions, region_faces
        from build123d import loft
        faces = []
        for k, sec in enumerate(f.sections):
            fr, solved = _sketch_step(f, body, env, f"{path}/sections/{k}", ids, pb, sec, f"{f.id}.{k}")
            regs = profile_regions(solved.entities, f"{path}/sections/{k}", ids)
            if len(regs) != 1 or regs[0]["holes"]:
                raise CadError("SKETCH_PROFILE", f"Querschnitt {k + 1} muss genau eine Kontur ohne Loch sein",
                               path=f"{path}/sections/{k}", ids=ids)
            faces.extend(region_faces(regs, fr, f"{path}/sections/{k}", ids))
        try:
            return loft(faces, ruled=f.ruled)
        except Exception as e:  # noqa: BLE001
            raise CadError("GEOMETRY_ERROR", f"Loft nicht möglich: {type(e).__name__}", path=path, ids=ids,
                           hint="Querschnitte auf verschiedenen, sich nicht schneidenden Ebenen anordnen") from None
    raise CadError("SCHEMA_INVALID", f"Schritt '{f.id}' hat kein Werkzeug", path=path, ids=ids)


def _pattern_transforms(f: PatternFeature, env: Env, path: str) -> list[Location]:
    n = env.evaluate(f.count, path + "/count")
    if n != int(n) or not 2 <= n <= 200:
        raise CadError("OUT_OF_RANGE", f"Anzahl muss eine ganze Zahl von 2 bis 200 sein (ist {n:g})", path=path + "/count")
    n = int(n)
    out: list[Location] = []
    if f.kind == "linear":
        d1 = _dir_vec(f.direction) * env.evaluate(f.spacing, path + "/spacing")
        n2, d2 = 1, np.zeros(3)
        if f.direction2 is not None:
            n2 = env.evaluate(f.count2, path + "/count2")
            if n2 != int(n2) or not 1 <= n2 <= 200:
                raise CadError("OUT_OF_RANGE", "Anzahl 2 muss eine ganze Zahl von 1 bis 200 sein", path=path + "/count2")
            n2 = int(n2)
            d2 = _dir_vec(f.direction2) * env.evaluate(f.spacing2, path + "/spacing2")
        for i in range(n):
            for j in range(n2):
                if i == 0 and j == 0:
                    continue
                out.append(Location(tuple(map(float, d1 * i + d2 * j))))
    else:
        ang = env.evaluate(f.angle, path + "/angle")
        if not 0 < ang <= 360:
            raise CadError("OUT_OF_RANGE", f"Winkel muss in (0, 360] liegen (ist {ang:g})", path=path + "/angle")
        step = ang / n if abs(ang - 360) < 1e-9 else ang / (n - 1)
        c = env.vec(f.center, path + "/center") if f.center is not None else (0.0, 0.0, 0.0)
        axis = BAxis(tuple(map(float, c)), {"X": (1, 0, 0), "Y": (0, 1, 0), "Z": (0, 0, 1)}[f.axis])
        for i in range(1, n):
            out.append(_rot_about(axis, step * i))
    return out


def _rot_about(axis: Any, deg: float) -> Location:
    """Drehung um eine Weltachse durch einen Punkt."""
    o = axis.position
    return Pos(o.X, o.Y, o.Z) * Location((0, 0, 0), tuple(axis.direction), deg) * Pos(-o.X, -o.Y, -o.Z)


def _mirror_plane(f: MirrorFeature, env: Env, path: str) -> Plane:
    off = env.evaluate(f.plane.offset, path + "/plane/offset")
    n = {"XY": (0, 0, 1), "XZ": (0, 1, 0), "YZ": (1, 0, 0)}[f.plane.base]
    return Plane(origin=tuple(off * x for x in n), z_dir=n)


def build_part(part: Part, env: Env) -> PartBuild:
    resolved = resolve_part(part, env)
    key = content_hash(resolved)
    pb = PartBuild(part.id, None, key)
    body = None
    stop = False
    for f in part.features:
        path = f"parts/{part.id}/features/{f.id}"
        ids = [part.id, f.id]
        if stop:
            pb.steps.append({"id": f.id, "ok": True, "rolled_back": True})
            continue
        if f.suppressed:
            pb.steps.append({"id": f.id, "ok": True, "suppressed": True})
            continue
        try:
            pb.bodies_before[f.id] = body
            if isinstance(f, EdgeFeature):
                edges = resolve_edges(body, f.edges, env, path + "/edges", ids)
                size = env.evaluate(f.size)
                try:
                    body = body.fillet(size, edges) if f.op == "fillet" else body.chamfer(size, None, edges)
                except Exception as e:  # noqa: BLE001 - Kernel meldet ungültigen Radius als Ausnahme
                    raise CadError("GEOMETRY_ERROR",
                                   f"{'Rundung' if f.op == 'fillet' else 'Fase'} mit {size:g} mm nicht möglich: {type(e).__name__}",
                                   path=path + "/size", ids=ids, hint="Kleineres Maß wählen") from None
            elif isinstance(f, ShellFeature):
                from build123d import offset
                t = env.evaluate(f.thickness, path + "/thickness")
                if t <= 0:
                    raise CadError("NOT_POSITIVE", "Wandstärke muss positiv sein", path=path + "/thickness", ids=ids)
                faces = _resolve_faces(body, f.open, env, path + "/open", ids)
                try:
                    if faces:
                        body = offset(body, amount=-t if f.side == "inside" else t, openings=faces)
                    else:  # geschlossener Hohlkörper: Differenz aus Außen- und Innenkörper
                        body = body - offset(body, amount=-t) if f.side == "inside" else offset(body, amount=t) - body
                except Exception as e:  # noqa: BLE001
                    raise CadError("GEOMETRY_ERROR", f"Wandung mit {t:g} mm nicht möglich: {type(e).__name__}",
                                   path=path + "/thickness", ids=ids,
                                   hint="Dünnere Wand wählen; Rundungen kleiner als die Wandstärke verhindern die Wandung") from None
            elif isinstance(f, MirrorFeature):
                from build123d import mirror
                pl = _mirror_plane(f, env, path)
                if not f.features:
                    body = body + mirror(body, about=pl)
                else:
                    for ref in f.features:
                        tool, mode = _tool_of(pb, ref, path, ids)
                        body = _apply(body, mirror(tool, about=pl), mode)
            elif isinstance(f, PatternFeature):
                locs = _pattern_transforms(f, env, path)
                for ref in f.features:
                    tool, mode = _tool_of(pb, ref, path, ids)
                    for loc in locs:
                        body = _apply(body, loc * tool, mode)
            else:
                tool = _feature_tool(f, body, env, path, ids, pb)
                mode = _mode_of(f.op)
                pb.tools[f.id] = (tool, mode)
                body = _apply(body, tool, mode)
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
        if part.rollback == f.id:
            stop = True
    if part.fit_faces and body is not None:
        err = _check_fit_faces(part, pb, body, env)
        if err is not None:
            pb.error = err.to_list()
            pb.steps.append({"id": "fit_faces", "ok": False, "errors": pb.error})
            pb.solid = None
            return pb
    pb.solid = body
    return pb


def _check_fit_faces(part: Part, pb: PartBuild, body: Any, env: Env) -> CadError | None:
    """E-10: Passflächen vor der ersten Druckvariante und am Ende vergleichen (Lage, Normale, Fläche)."""
    variants = [f for f in part.features if f.print_variant and not f.suppressed and f.id in pb.bodies_before]
    if not variants:
        return None
    base = pb.bodies_before[variants[0].id]
    path = f"parts/{part.id}/fit_faces"
    try:
        _resolve_faces(base, part.fit_faces, env, path, [part.id])
    except CadError as e:
        return e
    lo, hi = _bbox(base)
    for k, sel in enumerate(part.fit_faces):
        ax = AXES[sel.normal[1]]
        want = 1.0 if sel.normal[0] == "+" else -1.0
        coord = lo[ax] if sel.at == "min" else hi[ax] if sel.at == "max" else env.evaluate(sel.at)

        def area(b: Any) -> float:
            a = 0.0
            for fc in b.faces():
                if fc.geom_type != GeomType.PLANE:
                    continue
                n, c = fc.normal_at(), fc.center()
                if abs((n.X, n.Y, n.Z)[ax] - want) < 1e-9 and abs((c.X, c.Y, c.Z)[ax] - coord) < KERNEL_TOL * 10:
                    a += fc.area
            return a
        a0, a1 = area(base), area(body)
        if abs(a1 - a0) > max(1e-3, a0 * 1e-6):
            names = ", ".join(v.id for v in variants)
            return CadError("FIT_FACE_CHANGED", f"Passfläche {sel.normal} bei {'XYZ'[ax]} = {coord:g} mm verändert "
                            f"({a0:.2f} → {a1:.2f} mm²) durch Druckvariante(n) {names}", path=f"{path}/{k}",
                            ids=[part.id] + [v.id for v in variants],
                            hint="Druckvariante so legen, dass sie die Passfläche nicht berührt, oder Passfläche anpassen")
    return None


def _tool_of(pb: PartBuild, ref: str, path: str, ids: list[str]) -> tuple[Any, str]:
    t = pb.tools.get(ref)
    if t is None:
        raise CadError("REFERENCE_UNRESOLVED", f"Schritt '{ref}' hat kein wiederholbares Werkzeug (unterdrückt, Startkörper "
                       "oder Kanten-/Wandungs-/Musterschritt)", path=path + "/features", ids=ids + [ref])
    if t[1] == "start":
        raise CadError("REFERENCE_UNRESOLVED", f"Startkörper '{ref}' kann nicht gemustert/gespiegelt werden; "
                       "für den ganzen Körper Spiegeln ohne 'features' verwenden", path=path + "/features", ids=ids + [ref])
    return t


# ---------------------------------------------------------------- Auswahl -> Selektor

def selector_for_edge(body: Any, edge_index: int) -> dict[str, Any]:
    """Erzeugt aus einer im Viewer gewählten Kante einen dauerhaften Selektor oder einen klaren Fehler."""
    edges = body.edges()
    if not (0 <= edge_index < len(edges)):
        raise CadError("REFERENCE_UNRESOLVED", "Gewählte Kante gehört nicht zum aktuellen Build", hint="Neu auswählen")
    e = edges[edge_index]
    lo, hi = _bbox(body)

    def coord(v: float, i: int) -> Any:
        if abs(v - lo[i]) < KERNEL_TOL * 10:
            return "min"
        if abs(v - hi[i]) < KERNEL_TOL * 10:
            return "max"
        return float(round(v, 6))
    if e.geom_type == GeomType.CIRCLE:
        n = _circle_normal(e)
        ax = int(np.argmax(np.abs(n)))
        if abs(abs(n[ax]) - 1) > 1e-9:
            raise CadError("REFERENCE_UNRESOLVED", "Nur Kreiskanten mit achsparalleler Achse werden unterstützt")
        c = np.array([e.arc_center.X, e.arc_center.Y, e.arc_center.Z])
        return {"type": "circle", "parallel": "XYZ"[ax], "at": {"xyz"[i]: coord(c[i], i) for i in range(3)},
                "radius": float(round(e.radius, 6)), "count": 1}
    if e.geom_type != GeomType.LINE:
        raise CadError("REFERENCE_UNRESOLVED", "Nur gerade Kanten und Kreiskanten werden unterstützt")
    d = _edge_dir(e)
    ax = int(np.argmax(np.abs(d)))
    if abs(abs(d[ax]) - 1) > 1e-9:
        raise CadError("REFERENCE_UNRESOLVED", "Nur achsparallele Kanten werden in Version 0.1 unterstützt")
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
    instances: dict[str, dict[str, Any]] = field(default_factory=dict)  # id -> {"part", "assembly"}
    joint_values: dict[str, float] = field(default_factory=dict)
    joint_stops: list[dict[str, Any]] = field(default_factory=list)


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
    from .assembly import assembly_matrices, joint_values
    a = model.assembly
    vals: dict[str, float] = {}
    stops: list[dict[str, Any]] = []
    instances: dict[str, dict[str, Any]] = {}
    if a.groups or a.instances or a.joints:
        vals, stops = joint_values(model, env)
        am = assembly_matrices(model, env, vals)
        for p in model.parts:
            matrices[p.id]["assembly"] = am[p.id]
        for i in a.instances:
            instances[i.id] = {"part": i.part, "assembly": am[i.id]}
            if i.print_pose is not None:  # E-02: Drucklage je Instanz, unabhängig von der Montagelage
                pb = parts.get(i.part)
                instances[i.id]["print"] = print_matrix_pose(i.print_pose, env, pb.solid if pb else None)
    return ModelBuild(revision, env, parts, matrices, errors, instances, vals, stops)


def print_matrix(p: Part, env: Env, solid: Any | None) -> np.ndarray:
    """Drucklage direkt aus dem lokalen Modell, danach Unterkante auf Z = 0."""
    return print_matrix_pose(p.print_pose, env, solid)


def print_matrix_pose(pose: Any, env: Env, solid: Any | None) -> np.ndarray:
    m = pose_matrix(pose, env)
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
