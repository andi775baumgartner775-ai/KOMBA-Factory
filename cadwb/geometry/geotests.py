"""Ausführbare Prüfungen (Stufe 2): Anforderungen an Geometrie, Bewegung und Druck, die nach jeder Änderung laufen.

Jede Prüfung liefert einen Eintrag im Format des Prüfberichts (pass, fail, warn, unknown, error) mit Messwert,
Grenzwert und einem Hinweis, was zu ändern ist. Alle Werte stammen aus dem Kernel (OCCT), nicht aus dem Netz.
Gelenkwerte ("bei") werden über die Kinematik der Baugruppe angewandt, ohne das Modell zu ändern.
"""
from __future__ import annotations

from typing import Any

import numpy as np

from ..core.errors import CadError
from .build import apply_matrix, intersection_volume

EPS_VOL = 0.001          # mm³, wie Kollisionsprüfung
AXES = {"X": (0, 1.0), "Y": (1, 1.0), "Z": (2, 1.0), "-X": (0, -1.0), "-Y": (1, -1.0), "-Z": (2, -1.0)}


def _limit(t: Any, unit: str) -> str:
    return " und ".join(x for x in [f">= {t.min:g} {unit}" if t.min is not None else "",
                                     f"<= {t.max:g} {unit}" if t.max is not None else ""] if x)


def _in(t: Any, v: float) -> bool:
    return (t.min is None or v >= t.min - 1e-6) and (t.max is None or v <= t.max + 1e-6)


class _Scene:
    """Körper in Montagelage für gegebene Gelenkwerte (zwischengespeichert je Stellung)."""

    def __init__(self, model: Any, mb: Any):
        self.model, self.mb = model, mb
        self.local: dict[str, Any] = {p.id: mb.parts[p.id].solid for p in model.parts if mb.parts[p.id].solid is not None}
        self.of: dict[str, str] = {p: p for p in self.local}
        for i in model.assembly.instances:
            if i.part in self.local:
                self.of[i.id] = i.part
        self._cache: dict[tuple[tuple[str, float], ...], dict[str, Any]] = {}

    def at(self, drive: dict[str, float] | None) -> tuple[dict[str, Any], list[dict[str, Any]]]:
        from .assembly import assembly_matrices, joint_values
        drive = {k: float(v) for k, v in (drive or {}).items()}
        by = {j.id: j for j in self.model.assembly.joints}
        for k in drive:
            if k not in by:
                raise CadError("NOT_FOUND", f"Gelenk '{k}' existiert nicht", ids=[k])
            if by[k].type == "fixed" or by[k].coupled:
                raise CadError("NOT_DRIVABLE", f"Gelenk '{k}' ist starr oder gekoppelt", ids=[k])
        key = tuple(sorted(drive.items()))
        if key not in self._cache:
            vals, stops = joint_values(self.model, self.mb.env, drive)
            mats = assembly_matrices(self.model, self.mb.env, vals)
            self._cache[key] = {"w": {k: apply_matrix(self.local[self.of[k]], mats[k]) for k in self.of if k in mats}, "stops": stops}
            while len(self._cache) > 80:
                self._cache.pop(next(iter(self._cache)))
        c = self._cache[key]
        return c["w"], c["stops"]

    def mats(self, drive: dict[str, float]) -> dict[str, Any]:
        from .assembly import assembly_matrices, joint_values
        vals, _ = joint_values(self.model, self.mb.env, {k: float(v) for k, v in drive.items()})
        return assembly_matrices(self.model, self.mb.env, vals)

    def need(self, w: dict[str, Any], *ids: str) -> None:
        miss = [i for i in ids if i not in w]
        if miss:
            raise CadError("NOT_FOUND", f"Teil/Instanz ohne gültigen Körper: {', '.join(miss)}", ids=miss)


def _dist(a: Any, b: Any) -> tuple[float, float]:
    """(Abstand, Überdeckungsvolumen). Abstand 0 bei Berührung oder Durchdringung."""
    d = float(a.distance_to(b))
    vol = 0.0
    if d < 1e-7:
        try:
            vol = float(intersection_volume(a, b))
        except Exception:  # noqa: BLE001 – nie stillschweigend "frei" melden
            raise CadError("GEOMETRY_INVALID", "Überdeckung ließ sich im Kernel nicht berechnen") from None
    return d, vol


def _collisions(w: dict[str, Any], pairs: list[tuple[str, str]]) -> list[dict[str, Any]]:
    out = []
    boxes = {k: v.bounding_box() for k, v in w.items()}
    for a, b in pairs:
        ba, bb = boxes[a], boxes[b]
        if (ba.max.X < bb.min.X or bb.max.X < ba.min.X or ba.max.Y < bb.min.Y or bb.max.Y < ba.min.Y
                or ba.max.Z < bb.min.Z or bb.max.Z < ba.min.Z):
            continue
        try:
            v = float(intersection_volume(w[a], w[b]))
        except Exception:  # noqa: BLE001 – nie stillschweigend "frei" melden
            raise CadError("GEOMETRY_INVALID", f"Durchdringung {a}–{b} ließ sich im Kernel nicht berechnen", ids=[a, b]) from None
        if v > EPS_VOL:
            out.append({"a": a, "b": b, "volume": round(v, 4)})
    return out


CERT_BUDGET = 400        # höchstens so viele Abstandsmessungen je Prüfung für den lückenlosen Nachweis
CERT_SECONDS = 60.0      # und höchstens so lange
CONTACT_MM = 1e-3        # Abstand darunter = Berührung (Gleitkontakt): mit Abständen nicht beweisbar
CERT_MIN_FRAC = 1 / 4096 # kleinster Teilabschnitt relativ zum Weg


CLIP_MM = 1.0            # Abstände bis hierhin exakt, darüber nur als untere Schranke (schnell, für den Nachweis genügt das)


def _dist_lb(a: Any, b: Any, e: float = CLIP_MM) -> tuple[float, bool]:
    """Abstand oder untere Schranke: (Wert, exakt).

    Satz: Liegt ein Punkt von A außerhalb des um e vergrößerten Schnitts I der beiden Hüllquader, ist er weiter als e von B
    entfernt (er liegt in einer Achse mehr als e neben dem Hüllquader von B); ebenso für B. Also ist
    d(A, B) = d(A∩I, B∩I), falls dieser Wert ≤ e, sonst d(A, B) > e. Bei vielen Flächen (Zahnräder, Gewinde) ist das um ein
    Vielfaches schneller als der Abstand der ganzen Körper."""
    if len(a.faces()) + len(b.faces()) < 60:
        return float(a.distance_to(b)), True
    ba, bb = a.bounding_box(), b.bounding_box()
    lo = [max(x, y) - e for x, y in ((ba.min.X, bb.min.X), (ba.min.Y, bb.min.Y), (ba.min.Z, bb.min.Z))]
    hi = [min(x, y) + e for x, y in ((ba.max.X, bb.max.X), (ba.max.Y, bb.max.Y), (ba.max.Z, bb.max.Z))]
    if any(h - l <= 1e-9 for l, h in zip(lo, hi)):
        return e, False
    import build123d as bd
    box = bd.Pos(*[(l + h) / 2 for l, h in zip(lo, hi)]) * bd.Box(*[h - l for l, h in zip(lo, hi)])
    try:
        ca, cb = a & box, b & box
        if not ca.solids() or not cb.solids():
            return e, False
        d = float(ca.distance_to(cb))
    except Exception:  # noqa: BLE001 – Rückfall: ganzer Körper
        return float(a.distance_to(b)), True
    return (d, True) if d <= e else (e, False)


MESH_TOL = 0.02          # Netzabweichung für die Wegschranke


def _hull_pts(solid: Any) -> np.ndarray:
    """Punkte, deren Verschiebung jede Verschiebung des Körpers nach oben abschätzt (+ 2·MESH_TOL).

    |T·p − p| ist konvex in p. Jeder Oberflächenpunkt liegt höchstens MESH_TOL neben einem Dreieck des Netzes, das Maximum
    über ein Dreieck liegt in einer Ecke, und das Innere liegt in der konvexen Hülle der Oberfläche. Also genügt das Maximum
    über die Netzecken plus 2·MESH_TOL. Viel enger als die Ecken des Hüllquaders (bei runden Teilen etwa Faktor 1,4)."""
    try:
        verts, _ = solid.tessellate(MESH_TOL, 0.3)
        pts = np.array([[v.X, v.Y, v.Z, 1.0] for v in verts])
        if len(pts):
            return pts
    except Exception:  # noqa: BLE001 – Rückfall: Hüllquader
        pass
    return _corners(solid)


def _corners(solid: Any) -> np.ndarray:
    bb = solid.bounding_box()
    xs, ys, zs = (bb.min.X, bb.max.X), (bb.min.Y, bb.max.Y), (bb.min.Z, bb.max.Z)
    return np.array([[x, y, z, 1.0] for x in xs for y in ys for z in zs])


def _certify(sc: _Scene, t: Any, j: Any, q0: float, q1: float, pairs: list[tuple[str, str]], moving: set[str]) -> dict[str, Any]:
    """Lückenloser Nachweis zwischen den Stichproben.

    Zwischen zwei Stellungen bewegt sich jeder Punkt der bewegten Körper höchstens um δ (Bogenlänge; aus der Sehne der
    Hüllquader-Ecken und dem Drehwinkel). Haben zwei Körper an den Enden die Abstände d₀ und d₁ und gilt d₀ + d₁ > δ,
    können sie sich dazwischen nicht berühren. Sonst wird der Abschnitt halbiert. Jeder bewegte Körper muss
    rein schieben oder um genau ein (auch gekoppeltes) Drehgelenk drehen."""
    import math
    js = {x.id: x for x in sc.model.assembly.joints}
    driven = {j.id: 1.0}
    changed = True
    while changed:   # mitlaufende (gekoppelte) Gelenke mit ihrem Übersetzungsfaktor
        changed = False
        for x in js.values():
            if x.coupled and x.coupled.joint in driven and x.id not in driven:
                driven[x.id] = driven[x.coupled.joint] * float(x.coupled.ratio)
                changed = True
    joint_of = {x.child: x for x in js.values()}

    def motion(body: str) -> tuple[str, float] | None:
        """Bewegungsart des Körpers über den Weg: ("schieben", 0) oder ("drehen", Faktor °/Wegeinheit); None = zusammengesetzt."""
        chain, x = [], joint_of.get(body)
        while x is not None:
            if x.id in driven:
                chain.append(x)
            x = joint_of.get(x.parent) if x.parent else None
        if all(c.type == "prismatic" for c in chain):
            return ("schieben", 0.0)
        if len(chain) == 1 and chain[0].type == "revolute":
            return ("drehen", abs(driven[chain[0].id]))
        return None

    mov_pairs = [(a, b) if a in moving else (b, a) for a, b in pairs if a in moving or b in moving]
    if not mov_pairs:
        return {"lueckenlos": True, "min_abstand": None, "pruefstellen": 0}
    kinds = {x: motion(x) for pr in mov_pairs for x in pr if x in moving}
    if any(v is None for v in kinds.values()):
        return {"lueckenlos": False, "grund": "zusammengesetzte Bewegung (Drehung in Drehung oder Schub): nur Stichproben"}
    corners = {k: _hull_pts(sc.local[sc.of[k]]) for k in kinds}
    span = abs(q1 - q0)
    import time as _time
    t_end = _time.monotonic() + CERT_SECONDS
    base = {**t.bei}
    m0 = sc.mats({**base, j.id: q0})
    static_w: dict[str, Any] = {}
    mat_cache: dict[float, Any] = {}
    dcache: dict[tuple[float, str, str], float] = {}
    inexact: set[tuple[float, str, str]] = set()
    count = [0]

    def mats(q: float) -> Any:
        k = round(q, 9)
        if k not in mat_cache:
            mat_cache[k] = sc.mats({**base, j.id: q})
        return mat_cache[k]

    def body(q: float, x: str) -> Any:
        """Weltlage: feste Körper einmal, bewegte je Stellung (spart Kernelzeit)."""
        if x not in moving:
            if x not in static_w:
                static_w[x] = apply_matrix(sc.local[sc.of[x]], m0[x])
            return static_w[x]
        return apply_matrix(sc.local[sc.of[x]], mats(q)[x])

    def dist(q: float, a: str, b: str) -> float:
        key = (round(q, 9), a, b)
        if key not in dcache:
            count[0] += 1
            d, exact = _dist_lb(body(q, a), body(q, b))
            dcache[key] = d
            if not exact:
                inexact.add(key)
        return dcache[key]

    def vol_at(q: float, a: str, b: str) -> float:
        try:
            return float(intersection_volume(body(q, a), body(q, b)))
        except Exception:  # noqa: BLE001
            raise CadError("GEOMETRY_INVALID", f"Durchdringung {a}–{b} ließ sich im Kernel nicht berechnen", ids=[a, b]) from None

    static_c: dict[str, Any] = {}

    def arc(c: Any, ma: Any, mb: Any, x: str, qa: float, qb: float) -> float:
        chord = float(np.max(np.linalg.norm((c @ np.asarray(ma).T - c @ np.asarray(mb).T)[:, :3], axis=1))) + 2 * MESH_TOL
        kind, f = kinds[x]  # type: ignore[misc]
        if kind == "drehen":
            th = math.radians(abs(qb - qa) * f)
            chord *= 1.0 if th < 1e-9 else (th / 2) / math.sin(th / 2)
        return chord

    def delta(qa: float, qb: float, a: str, b: str) -> float:
        """Obere Schranke, wie weit sich ein Punkt relativ zum anderen Körper bewegt. Bewegt sich nur a, genügt der kleinere
        Weg der beiden Hüllquader (der Abstand hängt nur von der Relativlage ab; wichtig bei Stift in Bohrung). Bewegen sich
        beide (z. B. Zahnräder), addieren sich die Wege."""
        da = arc(corners[a], mats(qa)[a], mats(qb)[a], a, qa, qb)
        if b in moving:
            return (da + arc(corners[b], mats(qa)[b], mats(qb)[b], b, qa, qb)) * 1.001 + 1e-6
        if b not in static_c:
            static_c[b] = _hull_pts(sc.local[sc.of[b]]) @ np.asarray(m0[b]).T
        rel = np.asarray(mats(qb)[a]) @ np.linalg.inv(np.asarray(mats(qa)[a]))
        ds = float(np.max(np.linalg.norm((static_c[b] @ rel.T - static_c[b])[:, :3], axis=1))) + 2 * MESH_TOL
        kind, f = kinds[a]  # type: ignore[misc]
        if kind == "drehen":
            th = math.radians(abs(qb - qa) * f)
            ds *= 1.0 if th < 1e-9 else (th / 2) / math.sin(th / 2)
        return min(da, ds) * 1.001 + 1e-6

    # Startabschnitte: bei Drehgelenken höchstens 10° je Abschnitt (Bogenfaktor klein)
    rot = max([f for k, f in kinds.values() if k == "drehen"] or [0.0])  # type: ignore[misc]  # noqa: E501
    n0 = max(t.schritte, math.ceil(span * rot / 10))
    grid = [float(x) for x in np.linspace(q0, q1, n0 + 1)]
    # Gleitkontakte: Paare, die sich irgendwo auf dem Raster berühren, sind geführt (an allen Stellungen ohne Durchdringung,
    # das prüft der Stichprobenlauf); ihr Spalt ist 0 und lässt sich mit Abständen nicht beweisen.
    contact = [(a, b) for a, b in mov_pairs if min(dist(q, a, b) for q in grid) < CONTACT_MM]
    for a, b in contact:   # Berührung auf dem feineren Raster: echte Durchdringung ausschließen
        for q in grid:
            if dist(q, a, b) < CONTACT_MM:
                vol = vol_at(q, a, b)
                if vol > EPS_VOL:
                    return {"lueckenlos": False, "kollision": {"q": round(q, 4), "a": a, "b": b, "volume": round(vol, 4)}}
    free = [pr for pr in mov_pairs if pr not in contact]
    start_count = count[0]
    stack = [(pr, a, b) for pr in free for a, b in zip(grid[:-1], grid[1:])]
    open_spots: list[float] = []
    exhausted = False
    while stack:
        if _time.monotonic() > t_end or count[0] - start_count > CERT_BUDGET:
            exhausted = True
            open_spots.append(stack[-1][1])
            break
        (a, b), qa, qb = stack.pop()
        if dist(qa, a, b) + dist(qb, a, b) > delta(qa, qb, a, b):
            continue
        if abs(qb - qa) <= span * CERT_MIN_FRAC or min(dcache[(round(qa, 9), a, b)], dcache[(round(qb, 9), a, b)]) < CONTACT_MM:
            qm = qa if dcache[(round(qa, 9), a, b)] <= dcache[(round(qb, 9), a, b)] else qb
            for qq in (qm, (qa + qb) / 2):
                vol = vol_at(qq, a, b)
                if vol > EPS_VOL:
                    return {"lueckenlos": False, "kollision": {"q": round(qq, 4), "a": a, "b": b, "volume": round(vol, 4)}}
            if abs(qb - qa) <= span * CERT_MIN_FRAC:
                open_spots.append((qa + qb) / 2)   # sehr enger Spalt: nicht beweisbar
                continue
        mid = (qa + qb) / 2
        stack += [((a, b), qa, mid), ((a, b), mid, qb)]
    best = {"d": math.inf, "q": None, "pair": None}
    for (q, a, b), d in dcache.items():
        if (a, b) in free and (q, a, b) not in inexact and d < best["d"]:
            best.update(d=d, q=q, pair=(a, b))
    out = {"lueckenlos": not open_spots, "min_abstand": None if best["d"] == math.inf else round(best["d"], 4),
           "q_min": None if best["q"] is None else round(best["q"], 4), "paar_min": best["pair"],
           "pruefstellen": count[0]}
    if contact:
        out["gleitkontakt"] = [list(pr) for pr in contact]
        if not open_spots:
            out["lueckenlos"] = False
            out["grund"] = "Gleitkontakt nur an Stellungen belegt"
    if open_spots:
        out["grund"] = ("Rechenbudget erschöpft" if exhausted else "Spalt kleiner als die Rechengenauigkeit")
        out["offen_bei"] = round(open_spots[0], 4)
    return out


def _run(t: Any, sc: _Scene, ctx: dict[str, Any]) -> dict[str, Any]:
    typ = t.type
    if typ == "abstand":
        w, _ = sc.at(t.bei)
        sc.need(w, t.a, t.b)
        d, vol = _dist(w[t.a], w[t.b])
        if vol > EPS_VOL:
            return {"status": "fail", "value": round(-vol, 4), "unit": "mm³ Überdeckung", "limit": _limit(t, "mm"),
                    "message": f"{t.a} und {t.b} durchdringen sich um {vol:.3f} mm³", "remedy": "Maße oder Lage ändern, bis die Teile frei sind"}
        ok = _in(t, d)
        return {"status": "pass" if ok else "fail", "value": round(d, 4), "unit": "mm", "limit": _limit(t, "mm"),
                "message": f"Abstand {t.a}–{t.b}: {d:.3f} mm".replace(".", ","),
                "remedy": "" if ok else ("Spiel vergrößern" if t.min is not None and d < t.min else "Spiel verkleinern")}
    if typ == "ueberstand":
        w, _ = sc.at(t.bei)
        sc.need(w, t.a, t.b)
        i, s = AXES[t.achse]
        ba, bb = w[t.a].bounding_box(), w[t.b].bounding_box()
        ext = lambda bx: (bx.max.X, bx.max.Y, bx.max.Z)[i] if s > 0 else -(bx.min.X, bx.min.Y, bx.min.Z)[i]  # noqa: E731
        v = ext(ba) - ext(bb)
        ok = _in(t, v)
        return {"status": "pass" if ok else "fail", "value": round(v, 4), "unit": "mm", "limit": _limit(t, "mm"),
                "message": f"{t.a} ragt in {t.achse} {v:.3f} mm über {t.b}".replace(".", ","),
                "remedy": "" if ok else "Länge, Hub oder Anschlag anpassen"}
    if typ == "mass":
        s = sc.local.get(sc.of.get(t.teil, ""))
        if s is None:
            raise CadError("NOT_FOUND", f"Teil '{t.teil}' ohne gültigen Körper", ids=[t.teil])
        if t.was == "volumen":
            v, unit = float(s.volume), "mm³"
        else:
            bb = s.bounding_box()
            v, unit = float((bb.size.X, bb.size.Y, bb.size.Z)["xyz".index(t.was)]), "mm"
        ok = _in(t, v)
        return {"status": "pass" if ok else "fail", "value": round(v, 4), "unit": unit, "limit": _limit(t, unit),
                "message": f"{t.teil}: {t.was} = {v:.3f} {unit}".replace(".", ","), "remedy": "" if ok else "Maß anpassen"}
    if typ == "punkt":
        from build123d import Vector
        w, _ = sc.at(t.bei)
        sc.need(w, t.teil)
        inside = bool(w[t.teil].is_inside(Vector(*t.punkt)))
        ok = inside == t.material
        return {"status": "pass" if ok else "fail", "value": 1 if inside else 0, "limit": "Material" if t.material else "frei",
                "message": f"{t.teil} bei {list(t.punkt)}: {'Material' if inside else 'frei'}",
                "remedy": "" if ok else ("Öffnung/Bohrung an dieser Stelle fehlt" if not t.material else "Hier fehlt Material")}
    if typ in ("kollisionsfrei", "hub"):
        from .assembly import moving_ids
        ids = list(sc.of)
        value = None
        if t.gelenk is None:
            w, _ = sc.at(t.bei)
            pairs = [(a, b) for k, a in enumerate(ids) for b in ids[k + 1:]]
            if t.a and t.b:
                pairs = [(t.a, t.b)]
            hits = [{"q": None, **h} for h in _collisions(w, pairs)]
        else:
            j = next((x for x in sc.model.assembly.joints if x.id == t.gelenk), None)
            if j is None:
                raise CadError("NOT_FOUND", f"Gelenk '{t.gelenk}' existiert nicht", ids=[t.gelenk])
            if typ == "hub":
                if j.min is None or j.max is None:
                    return {"status": "fail", "message": f"Gelenk {t.gelenk} hat keine Anschläge (min/max)", "limit": _limit(t, "mm"),
                            "remedy": "Anschläge am Gelenk setzen"}
                q0, q1 = float(j.min), float(j.max)
                value = q1 - q0
            else:
                q0, q1 = float(t.von), float(t.bis)
            moving = moving_ids(sc.model, t.gelenk)
            pairs = [(a, b) for k, a in enumerate(ids) for b in ids[k + 1:] if (a in moving) != (b in moving)]
            # Beide bewegt, aber nicht starr miteinander (z. B. gekoppelte Zahnräder): ebenfalls prüfen
            both = [(a, b) for k, a in enumerate(ids) for b in ids[k + 1:] if a in moving and b in moving]
            if both:
                probe = [sc.mats({**t.bei, t.gelenk: q0 + f * (q1 - q0)}) for f in (0.0, 0.37, 0.71)]
                for a, b in both:
                    rel = [np.linalg.inv(np.asarray(m[a])) @ np.asarray(m[b]) for m in probe]
                    if any(np.max(np.abs(r - rel[0])) > 1e-9 for r in rel[1:]):
                        pairs.append((a, b))
            if t.a and t.b:
                pairs = [(t.a, t.b)]
            hits = []
            for q in np.linspace(q0, q1, t.schritte + 1):
                w, _ = sc.at({**t.bei, t.gelenk: float(q)})
                hits += [{"q": round(float(q), 4), **h} for h in _collisions(w, pairs)]
                if hits:
                    break
            cert = None if hits or not ctx.get("gruendlich") else _certify(sc, t, j, q0, q1, pairs, moving)
            if cert is not None and cert.get("kollision"):
                hits = [cert["kollision"]]
        if hits:
            h = hits[0]
            at = "" if h["q"] is None else f" bei {t.gelenk} = {h['q']:g}"
            return {"status": "fail", "value": value, "unit": "mm" if value is not None else "", "collision": h,
                    "message": f"Kollision {h['a']}–{h['b']}{at}: {h['volume']:g} mm³",
                    "remedy": "Spiel vergrößern oder Anschlag vor die Kollision legen"}
        weg = "" if t.gelenk is None or hits else f", geprüft an {t.schritte + 1} Stellungen"
        extra: dict[str, Any] = {}
        if t.gelenk is not None and cert is not None:
            extra["weg"] = cert
            u = "°" if j.type == "revolute" else " mm"
            gk = ""
            if cert.get("gleitkontakt"):
                gk = "; Gleitkontakt " + ", ".join("–".join(pr) for pr in cert["gleitkontakt"]) + f" an {len(np.linspace(q0, q1, t.schritte + 1))}+ Stellungen ohne Durchdringung"
            if cert["lueckenlos"] or (cert.get("gleitkontakt") and not cert.get("offen_bei")):
                md = cert.get("min_abstand")
                weg = (", Weg lückenlos belegt" + ("" if md is None else f" (kleinster Spalt {md:.2f} mm bei {cert['q_min']:g}{u})").replace(".", ",")
                       + gk)
            else:
                weg = f", nur an {t.schritte + 1} Stellungen belegt ({cert.get('grund')}" + \
                      (f", offen bei {cert['offen_bei']:g}{u}" if cert.get("offen_bei") is not None else "") + ")"
        if typ == "hub":
            ok = _in(t, value)
            unit = "°" if j.type == "revolute" else "mm"
            return {"status": "pass" if ok else "fail", "value": round(value, 4), "unit": unit, "limit": _limit(t, unit),
                    "message": f"Hub {t.gelenk}: {value:g}, kollisionsfrei" + weg,
                    "remedy": "" if ok else "Anschläge des Gelenks anpassen", **extra}
        return {"status": "pass", "message": "Keine Durchdringung" + ("" if t.gelenk is None else f" über {t.gelenk} = {t.von:g} … {t.bis:g}") + weg,
                **extra}
    if typ == "druck":
        from .printcheck import part_printcheck
        from .tessellate import tessellate_solid
        pid = sc.of.get(t.teil)
        if pid is None:
            raise CadError("NOT_FOUND", f"Teil '{t.teil}' ohne gültigen Körper", ids=[t.teil])
        thr = ctx.get("threshold_deg")
        if t.was == "ueberhang" and thr is None:
            return {"status": "unknown", "message": "Überhang ungeprüft: kein Druckprofil mit Überhangschwelle gewählt",
                    "remedy": "Unter Drucken Maschine, Prozess und Filament wählen"}
        mesh = tessellate_solid(sc.local[pid], "normal")
        r = part_printcheck(mesh, sc.mb.matrices[pid]["print"], thr, ctx.get("limits"))
        v = float(r["area_mm2"].get(t.was, 0.0))
        ok = _in(t, v)
        return {"status": "pass" if ok else "fail", "value": round(v, 3), "unit": "mm²", "limit": _limit(t, "mm²"),
                "message": f"{t.teil}: {'Überhang' if t.was == 'ueberhang' else 'Auflage'} {v:.1f} mm² in Drucklage".replace(".", ","),
                "remedy": "" if ok else "Drucklage ändern oder Geometrie druckgerecht gestalten (Fase statt Überhang)"}
    raise CadError("SCHEMA_INVALID", f"Unbekannter Prüfungstyp {typ}")


def run_tests(model: Any, mb: Any, tests: list[Any], ctx: dict[str, Any] | None = None) -> list[dict[str, Any]]:
    """Alle Prüfungen ausführen. Fehler einer Prüfung (unbekanntes Teil, Kernel) werden zum Eintrag 'error'."""
    sc = _Scene(model, mb)
    out = []
    for t in tests:
        base = {"id": f"test.{t.id}", "label": t.label or t.id, "method": f"Ausführbare Prüfung ({t.type})", "revision": mb.revision,
                "parts": [x for x in (t.a, t.b, t.teil) if x], "hard": t.hard, "test": t.id}
        try:
            r = _run(t, sc, ctx or {})
        except CadError as e:
            r = {"status": "error", "message": e.issues[0].message}
        except Exception as e:  # noqa: BLE001
            r = {"status": "error", "message": f"Kernel-Aufruf fehlgeschlagen: {type(e).__name__}"}
        if r["status"] == "fail" and not t.hard:
            r["status"] = "warn"
        if r["status"] == "fail":
            r["blocking"] = True
        out.append({**base, **{k: v for k, v in r.items() if v not in (None, "")}})
    return out


def parse_tests(raw: Any) -> list[Any]:
    """Ad-hoc-Prüfungen eines Agenten (nicht gespeichert) streng einlesen."""
    from pydantic import ValidationError

    from ..core.model import GeoTest
    if not isinstance(raw, list) or len(raw) > 100:
        raise CadError("SCHEMA_INVALID", "tests muss eine Liste mit höchstens 100 Prüfungen sein", path="tests")
    out, seen = [], set()
    for i, r in enumerate(raw):
        try:
            t = GeoTest.model_validate(r)
        except ValidationError as e:
            err = e.errors(include_url=False)[0]
            raise CadError("SCHEMA_INVALID", err.get("msg", "").replace("Value error, ", ""),
                           path=f"tests/{i}/" + "/".join(str(x) for x in err.get("loc", ()))) from None
        if t.id in seen:
            raise CadError("SCHEMA_INVALID", f"Prüfungs-ID '{t.id}' doppelt", path=f"tests/{i}")
        seen.add(t.id)
        out.append(t)
    return out


_CTX: dict[str, Any] = {"key": None, "value": {}}


def print_context() -> dict[str, Any]:
    """Überhangschwelle und Bauraum aus dem gewählten Druckprofil des Projekts (fertigung.json), zwischengespeichert."""
    from pathlib import Path
    from types import SimpleNamespace

    from .importers import get_root
    root = get_root()
    if not root:
        return {}
    f = Path(root) / "fertigung.json"
    key = (str(f), f.stat().st_mtime_ns if f.exists() else None)
    if _CTX["key"] != key:
        val: dict[str, Any] = {}
        if f.exists():
            try:
                from ..service.slicing import Fertigung
                st = Fertigung(SimpleNamespace(root=Path(root))).status()
                val = {"threshold_deg": st.get("threshold_deg"), "limits": st.get("limits")}
            except Exception:  # noqa: BLE001 – ohne Profil bleiben Druckprüfungen 'unknown'
                val = {}
        _CTX["key"], _CTX["value"] = key, val
    return _CTX["value"]
