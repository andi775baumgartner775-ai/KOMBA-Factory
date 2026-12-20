"""Skizze -> Ebene, Profile (geschlossene Schleifen mit Löchern) -> Extrusion/Rotation.

Profilregeln (bewusst streng, damit nichts geraten wird):
- Nur Linien, Bögen und Kreise ohne Hilfsgeometrie-Kennzeichen bilden Profile.
- Jeder Endpunkt muss genau zwei Kurven verbinden (geschlossene, einfache Schleifen).
- Schleifen dürfen sich nicht schneiden; verschachtelte Schleifen werden abwechselnd Fläche/Loch.
"""
from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Any

import numpy as np
from build123d import Axis, Edge, Face, Vector, Wire, extrude, revolve

from ..core.errors import CadError
from ..core.sketch import SolveResult

NODE_TOL = 1e-6
AXIS_INDEX = {"X": 0, "Y": 1, "Z": 2}
BASE_AXES = {  # u, v, Normalenachse (Weltindex)
    "XY": (0, 1, 2),
    "XZ": (0, 2, 1),
    "YZ": (1, 2, 0),
}


@dataclass
class PlaneFrame:
    base: str
    offset: float
    out: float = 1.0  # Extrusionssinn von "normal": +1 = +Normalenachse; bei Flächen mit Normale −Achse: −1

    @property
    def u(self) -> np.ndarray:
        e = np.zeros(3)
        e[BASE_AXES[self.base][0]] = 1
        return e

    @property
    def v(self) -> np.ndarray:
        e = np.zeros(3)
        e[BASE_AXES[self.base][1]] = 1
        return e

    @property
    def n(self) -> np.ndarray:
        e = np.zeros(3)
        e[BASE_AXES[self.base][2]] = 1
        return e

    def world(self, p: Any) -> Vector:
        w = self.u * float(p[0]) + self.v * float(p[1]) + self.n * self.offset
        return Vector(*w.tolist())

    def to_local(self, w: Any) -> tuple[float, float]:
        w = np.asarray(w, dtype=float)
        return float(w @ self.u), float(w @ self.v)

    def info(self) -> dict[str, Any]:
        return {"base": self.base, "offset": self.offset, "u": self.u.tolist(), "v": self.v.tolist(),
                "normal": self.n.tolist(), "extrude_normal": (self.n * self.out).tolist()}


def resolve_plane(plane: Any, body: Any, evaluate, path: str, ids: list[str]) -> PlaneFrame:
    """Ebene aus Grundebene + Versatz oder aus einer Fläche des bisherigen Körpers."""
    if plane.face is None:
        return PlaneFrame(plane.base, float(evaluate(plane.offset, path + "/offset")))
    if body is None:
        raise CadError("REFERENCE_UNRESOLVED", "Skizze auf einer Fläche braucht einen vorhandenen Körper", path=path,
                       ids=ids, hint="Für den ersten Schritt eine Grundebene (XY, XZ, YZ) wählen")
    from .build import KERNEL_TOL, _bbox  # spät importiert: build importiert dieses Modul
    sel = plane.face
    ax = AXIS_INDEX[sel.normal[1]]
    lo, hi = _bbox(body)
    if sel.at in ("min", "max"):
        coord = float(lo[ax] if sel.at == "min" else hi[ax])
    else:
        coord = float(evaluate(sel.at, path + "/face/at"))
    want = 1.0 if sel.normal[0] == "+" else -1.0
    hits = 0
    for f in body.faces():
        try:
            nrm = f.normal_at()
        except Exception:  # noqa: BLE001 - nicht ebene Flächen haben keine eindeutige Normale
            continue
        nv = np.array([nrm.X, nrm.Y, nrm.Z])
        c = f.center()
        if abs(nv[ax] - want) < 1e-9 and abs(np.array([c.X, c.Y, c.Z])[ax] - coord) < KERNEL_TOL * 10:
            hits += 1
    if hits == 0:
        raise CadError("REFERENCE_UNRESOLVED",
                       f"Keine ebene Fläche mit Normale {sel.normal} bei {'XYZ'[ax]} = {coord:g} mm am Körper",
                       path=path + "/face", ids=ids, hint="Fläche neu wählen oder Grundebene verwenden")
    return PlaneFrame(plane.base, coord, want)


def _curves(entities: list[dict[str, Any]]) -> list[dict[str, Any]]:
    return [e for e in entities if not e.get("construction") and e["type"] in ("line", "arc", "circle")]


def _arc_angles(e: dict[str, Any]) -> tuple[float, float, float]:
    c = np.array(e["center"])
    s, t = np.array(e["start"]) - c, np.array(e["end"]) - c
    a0 = math.atan2(s[1], s[0])
    a1 = math.atan2(t[1], t[0])
    while a1 <= a0 + 1e-12:
        a1 += 2 * math.pi
    return a0, a1, float(np.linalg.norm(s))


def _samples(e: dict[str, Any], forward: bool = True) -> list[tuple[float, float]]:
    if e["type"] == "line":
        pts = [tuple(e["p1"]), tuple(e["p2"])]
    elif e["type"] == "circle":
        c, r = e["center"], e["r"]
        pts = [(c[0] + r * math.cos(a), c[1] + r * math.sin(a)) for a in np.linspace(0, 2 * math.pi, 65)]
    else:
        a0, a1, r = _arc_angles(e)
        c = e["center"]
        n = max(4, int((a1 - a0) / (math.pi / 32)))
        pts = [(c[0] + r * math.cos(a), c[1] + r * math.sin(a)) for a in np.linspace(a0, a1, n + 1)]
    return pts if forward else pts[::-1]


def _num(x: float) -> str:
    """Koordinate für Meldungen: Rundungsrauschen (1e-09) als 0 zeigen."""
    v = round(float(x), 6) + 0.0
    return f"{v:g}"


def _ends(e: dict[str, Any]) -> tuple[tuple[float, float], tuple[float, float]]:
    if e["type"] == "line":
        return tuple(e["p1"]), tuple(e["p2"])
    return tuple(e["start"]), tuple(e["end"])


def find_loops(entities: list[dict[str, Any]], path: str = "", ids: list[str] | None = None
               ) -> list[list[tuple[dict[str, Any], bool]]]:
    """Geschlossene Schleifen als Folge (Kurve, vorwärts?)."""
    curves = _curves(entities)
    loops: list[list[tuple[dict[str, Any], bool]]] = [[(e, True)] for e in curves if e["type"] == "circle"]
    open_curves = [e for e in curves if e["type"] != "circle"]
    nodes: list[np.ndarray] = []

    def node(p: tuple[float, float]) -> int:
        for i, q in enumerate(nodes):
            if abs(q[0] - p[0]) < NODE_TOL and abs(q[1] - p[1]) < NODE_TOL:
                return i
        nodes.append(np.array(p))
        return len(nodes) - 1

    ends = [(node(a), node(b)) for a, b in (_ends(e) for e in open_curves)]
    deg: dict[int, list[int]] = {}
    for ci, (a, b) in enumerate(ends):
        deg.setdefault(a, []).append(ci)
        deg.setdefault(b, []).append(ci)
    bad_open = [i for i, cs in deg.items() if len(cs) == 1]
    bad_branch = [i for i, cs in deg.items() if len(cs) > 2]
    if bad_open:
        p = nodes[bad_open[0]]
        names = sorted({open_curves[c]["id"] for i in bad_open for c in deg[i]})
        raise CadError("SKETCH_PROFILE", f"Offenes Profil: Endpunkt bei ({_num(p[0])}, {_num(p[1])}) ist nur mit einer Kurve verbunden",
                       path=path, ids=(ids or []) + names,
                       hint="Endpunkte deckungsgleich setzen oder offene Linien als Hilfsgeometrie markieren")
    if bad_branch:
        p = nodes[bad_branch[0]]
        names = sorted({open_curves[c]["id"] for c in deg[bad_branch[0]]})
        raise CadError("SKETCH_PROFILE", f"Verzweigung bei ({_num(p[0])}, {_num(p[1])}): mehr als zwei Kurven treffen sich",
                       path=path, ids=(ids or []) + names,
                       hint="Profile als getrennte, geschlossene Schleifen zeichnen; Trennlinien als Hilfsgeometrie")
    used = [False] * len(open_curves)
    for start in range(len(open_curves)):
        if used[start]:
            continue
        loop: list[tuple[dict[str, Any], bool]] = []
        ci, fwd = start, True
        first_node = ends[start][0]
        while True:
            used[ci] = True
            loop.append((open_curves[ci], fwd))
            cur = ends[ci][1] if fwd else ends[ci][0]
            if cur == first_node:
                break
            nxt = [c for c in deg[cur] if c != ci]
            ci = nxt[0]
            fwd = ends[ci][0] == cur
        loops.append(loop)
    return loops


def _polygon(loop: list[tuple[dict[str, Any], bool]]) -> np.ndarray:
    pts: list[tuple[float, float]] = []
    for e, fwd in loop:
        s = _samples(e, fwd)
        pts.extend(s if not pts else s[1:])
    return np.array(pts)


def _area(poly: np.ndarray) -> float:
    x, y = poly[:, 0], poly[:, 1]
    return 0.5 * float(np.dot(x, np.roll(y, -1)) - np.dot(y, np.roll(x, -1)))


def _inside(p: np.ndarray, poly: np.ndarray) -> bool:
    x, y = p
    inside = False
    n = len(poly)
    for i in range(n):
        x1, y1 = poly[i]
        x2, y2 = poly[(i + 1) % n]
        if (y1 > y) != (y2 > y) and x < (x2 - x1) * (y - y1) / (y2 - y1) + x1:
            inside = not inside
    return inside


def profile_regions(entities: list[dict[str, Any]], path: str = "", ids: list[str] | None = None) -> list[dict[str, Any]]:
    """Flächen als {outer: Schleife, holes: [Schleifen], area} in Skizzenkoordinaten."""
    loops = find_loops(entities, path, ids)
    if not loops:
        raise CadError("SKETCH_PROFILE", "Skizze enthält kein geschlossenes Profil", path=path, ids=ids or [],
                       hint="Geschlossene Kontur aus Linien/Bögen oder einen Kreis zeichnen (keine Hilfsgeometrie)")
    polys = [_polygon(l) for l in loops]
    areas = [abs(_area(p)) for p in polys]
    for i, a in enumerate(areas):
        if a < 1e-9:
            raise CadError("SKETCH_PROFILE", "Schleife ohne Fläche (deckungsgleiche Kurven)", path=path,
                           ids=(ids or []) + [e["id"] for e, _ in loops[i]])
    # Schnittprüfung grob über Kantenkreuzungen der Polygone
    for i in range(len(polys)):
        for j in range(i + 1, len(polys)):
            if _polys_cross(polys[i], polys[j]):
                raise CadError("SKETCH_PROFILE", "Profile schneiden oder berühren sich", path=path,
                               ids=(ids or []) + sorted({e["id"] for e, _ in loops[i] + loops[j]}),
                               hint="Überschneidende Konturen auftrennen oder eine davon als Hilfsgeometrie markieren")
    parent: list[int | None] = []
    depth: list[int] = []
    for i, p in enumerate(polys):
        cont = [j for j in range(len(polys)) if j != i and areas[j] > areas[i] and _inside(p[0], polys[j])]
        depth.append(len(cont))
        parent.append(min(cont, key=lambda j: areas[j]) if cont else None)
    regions = []
    for i in range(len(loops)):
        if depth[i] % 2 == 0:
            holes = [j for j in range(len(loops)) if parent[j] == i]
            regions.append({"outer": loops[i], "holes": [loops[j] for j in holes],
                            "area": areas[i] - sum(areas[j] for j in holes),
                            "polygon": polys[i].round(6).tolist(), "hole_polygons": [polys[j].round(6).tolist() for j in holes]})
    return regions


def _segments_cross(a, b, c, d) -> bool:
    def orient(p, q, r):
        return (q[0] - p[0]) * (r[1] - p[1]) - (q[1] - p[1]) * (r[0] - p[0])
    eps = 1e-9
    o1, o2, o3, o4 = orient(a, b, c), orient(a, b, d), orient(c, d, a), orient(c, d, b)
    if o1 * o2 < -eps and o3 * o4 < -eps:
        return True

    def on_seg(p, q, r, o):  # r auf Strecke pq (Berührung zählt als Schnitt)
        return abs(o) <= eps and min(p[0], q[0]) - eps <= r[0] <= max(p[0], q[0]) + eps \
            and min(p[1], q[1]) - eps <= r[1] <= max(p[1], q[1]) + eps
    return on_seg(a, b, c, o1) or on_seg(a, b, d, o2) or on_seg(c, d, a, o3) or on_seg(c, d, b, o4)


def _polys_cross(p: np.ndarray, q: np.ndarray) -> bool:
    # grober Hüllentest zuerst
    if (p[:, 0].max() < q[:, 0].min() or q[:, 0].max() < p[:, 0].min()
            or p[:, 1].max() < q[:, 1].min() or q[:, 1].max() < p[:, 1].min()):
        return False
    for i in range(len(p) - 1):
        for j in range(len(q) - 1):
            if _segments_cross(p[i], p[i + 1], q[j], q[j + 1]):
                return True
    return False


def _edge(e: dict[str, Any], fr: PlaneFrame) -> Edge:
    if e["type"] == "line":
        return Edge.make_line(fr.world(e["p1"]), fr.world(e["p2"]))
    if e["type"] == "circle":
        return _circle_edge(fr, e["center"], e["r"])
    a0, a1, r = _arc_angles(e)
    c = e["center"]
    am = (a0 + a1) / 2
    return Edge.make_three_point_arc(fr.world(e["start"]), fr.world((c[0] + r * math.cos(am), c[1] + r * math.sin(am))),
                                     fr.world(e["end"]))


def _circle_edge(fr: PlaneFrame, c, r: float) -> Edge:
    from build123d import Plane
    pl = Plane(origin=fr.world(c), x_dir=Vector(*fr.u.tolist()), z_dir=Vector(*np.cross(fr.u, fr.v).tolist()))
    return Edge.make_circle(r, pl)


def _wire(loop: list[tuple[dict[str, Any], bool]], fr: PlaneFrame) -> Wire:
    return Wire([_edge(e, fr) for e, _ in loop])


def region_faces(regions: list[dict[str, Any]], fr: PlaneFrame, path: str, ids: list[str]) -> list[Face]:
    faces = []
    for reg in regions:
        try:
            outer = _wire(reg["outer"], fr)
            holes = [_wire(h, fr) for h in reg["holes"]]
            f = Face(outer, holes)
        except Exception as e:  # noqa: BLE001
            raise CadError("SKETCH_PROFILE", f"Profilfläche konnte nicht gebildet werden: {type(e).__name__}", path=path,
                           ids=ids) from None
        if not f.is_valid:
            raise CadError("SKETCH_PROFILE", "Profilfläche ist ungültig (Selbstüberschneidung?)", path=path, ids=ids)
        faces.append(f)
    return faces


def sketch_solid(feature: Any, solved: SolveResult, fr: PlaneFrame, evaluate, path: str, ids: list[str]) -> Any:
    """Werkzeugkörper eines Extrusions- oder Rotationsschritts."""
    regions = profile_regions(solved.entities, path + "/sketch", ids)
    faces = region_faces(regions, fr, path + "/sketch", ids)
    if feature.op.endswith("extrude"):
        d = float(evaluate(feature.distance, path + "/distance"))
        n = Vector(*(fr.n * fr.out).tolist())
        if feature.direction == "reverse":
            n = -n
        sym = feature.direction == "symmetric"
        # symmetrisch: 'distance' ist die Gesamtlänge, je Hälfte auf beiden Seiten der Ebene
        solids = [extrude(f, amount=d / 2 if sym else d, dir=n, both=sym) for f in faces]
    else:
        axis_e = next((e for e in solved.entities if e["id"] == feature.axis), None)
        if axis_e is None or axis_e["type"] != "line":
            raise CadError("SKETCH_INVALID", f"Drehachse '{feature.axis}' ist keine Linie dieser Skizze",
                           path=path + "/axis", ids=ids + [feature.axis])
        a, b = fr.world(axis_e["p1"]), fr.world(axis_e["p2"])
        if (b - a).length < 1e-9:
            raise CadError("SKETCH_INVALID", "Drehachse hat die Länge 0", path=path + "/axis", ids=ids + [feature.axis])
        ang = float(evaluate(feature.angle, path + "/angle"))
        ax = Axis(a, b - a)
        for reg in regions:
            if _crosses_axis(reg, axis_e):
                raise CadError("SKETCH_PROFILE", "Profil liegt auf beiden Seiten der Drehachse", path=path + "/sketch",
                               ids=ids + [feature.axis], hint="Profil vollständig auf eine Seite der Achse legen")
        solids = [revolve(f, axis=ax, revolution_arc=ang) for f in faces]
    tool = solids[0]
    for s in solids[1:]:
        tool = tool + s
    return tool


def _crosses_axis(reg: dict[str, Any], axis_e: dict[str, Any]) -> bool:
    a, b = np.array(axis_e["p1"]), np.array(axis_e["p2"])
    d = b - a
    sides = [float(d[0] * (p[1] - a[1]) - d[1] * (p[0] - a[0])) for p in reg["polygon"]]
    return min(sides) < -1e-7 and max(sides) > 1e-7


def path_wire(entities: list[dict[str, Any]], fr: PlaneFrame, path: str, ids: list[str]) -> Wire:
    """Pfad für Sweep: genau eine zusammenhängende Kette aus Linien/Bögen (offen oder geschlossen)."""
    curves = [e for e in _curves(entities) if e["type"] != "circle"]
    circles = [e for e in _curves(entities) if e["type"] == "circle"]
    if circles and not curves and len(circles) == 1:
        return Wire([_edge(circles[0], fr)])
    if not curves or circles:
        raise CadError("SKETCH_PROFILE", "Pfad braucht eine Kette aus Linien/Bögen (Kreise nur allein)", path=path, ids=ids)
    nodes: list[tuple[float, float]] = []

    def node(p) -> int:
        for i, q in enumerate(nodes):
            if abs(q[0] - p[0]) < NODE_TOL and abs(q[1] - p[1]) < NODE_TOL:
                return i
        nodes.append(tuple(p))
        return len(nodes) - 1
    ends = [(node(a), node(b)) for a, b in (_ends(e) for e in curves)]
    deg: dict[int, list[int]] = {}
    for ci, (a, b) in enumerate(ends):
        deg.setdefault(a, []).append(ci)
        deg.setdefault(b, []).append(ci)
    if any(len(v) > 2 for v in deg.values()):
        raise CadError("SKETCH_PROFILE", "Pfad verzweigt sich", path=path, ids=ids)
    starts = [n for n, v in deg.items() if len(v) == 1]
    cur = starts[0] if starts else ends[0][0]
    order, used = [], set()
    ci = deg[cur][0]
    while ci is not None and ci not in used:
        used.add(ci)
        order.append(curves[ci])
        a, b = ends[ci]
        cur = b if a == cur else a
        nxt = [c for c in deg[cur] if c not in used]
        ci = nxt[0] if nxt else None
    if len(used) != len(curves):
        raise CadError("SKETCH_PROFILE", "Pfad besteht aus mehreren getrennten Ketten", path=path, ids=ids)
    return Wire([_edge(e, fr) for e in order])
