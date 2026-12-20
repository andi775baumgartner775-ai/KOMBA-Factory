"""2D-Skizzenlöser: geometrische Bedingungen und Bemaßungen, Freiheitsgrade, Redundanz, Widersprüche.

Verfahren: gedämpftes Gauss-Newton mit Minimalnorm-Schritt (lstsq). Bei unterbestimmten Skizzen bewegt sich
die Geometrie dadurch so wenig wie möglich vom gespeicherten Stand weg. Ausgangspunkt ist immer der
gespeicherte Stand: das Ergebnis ist deterministisch.

Analyse am Lösungspunkt (Jacobi-Matrix, zentrale Differenzen):
- Freiheitsgrade = Unbekannte − Rang
- frei bewegliche Elemente = Anteile im Nullraum
- redundante Bedingungen = Zeilen ohne Rangzuwachs (in Reihenfolge der Bedingungen)
- Widerspruch = keine Lösung; betroffen sind Bedingungen, ohne die eine Lösung existiert

Vorzeichenbehaftete Maße (Abstand X/Y, Punkt–Linie, Tangentenseite) behalten die Seite des gespeicherten
Stands, statt in eine gespiegelte Lösung zu springen.
"""
from __future__ import annotations

import math
from dataclasses import dataclass, field
from typing import Any, Callable

import numpy as np

from .errors import CadError, Issue

TOL = 1e-8          # mm: Restfehler, ab dem eine Bedingung als erfüllt gilt
RANK_TOL = 1e-7
MAX_ITER = 100
SUBPOINTS = {"point": ("at",), "line": ("p1", "p2"), "circle": ("center",), "arc": ("center", "start", "end")}
SUB_ALIAS = {"point": {"": "at"}, "line": {"p1": "p1", "p2": "p2"}, "circle": {"center": "center"},
             "arc": {"center": "center", "start": "start", "end": "end"}}

# Erwartete Bezugsarten je Bedingung: pt = Punkt, ln = Linie, cv = Kreis/Bogen
SIGNATURES: dict[str, list[tuple[str, ...]]] = {
    "coincident": [("pt", "pt")],
    "horizontal": [("ln",), ("pt", "pt")],
    "vertical": [("ln",), ("pt", "pt")],
    "parallel": [("ln", "ln")],
    "perpendicular": [("ln", "ln")],
    "equal": [("ln", "ln"), ("cv", "cv")],
    "tangent": [("ln", "cv"), ("cv", "ln"), ("cv", "cv")],
    "point_on": [("pt", "ln"), ("pt", "cv")],
    "midpoint": [("pt", "ln")],
    "concentric": [("cv", "cv")],
    "symmetric": [("pt", "pt", "ln")],
    "fix": [("pt",)],
    "distance": [("pt", "pt")],
    "distance_x": [("pt", "pt")],
    "distance_y": [("pt", "pt")],
    "point_line_distance": [("pt", "ln")],
    "length": [("ln",)],
    "radius": [("cv",)],
    "diameter": [("cv",)],
    "angle": [("ln", "ln")],
}
LABEL_DE = {
    "coincident": "Deckungsgleich", "horizontal": "Horizontal", "vertical": "Vertikal", "parallel": "Parallel",
    "perpendicular": "Senkrecht", "equal": "Gleich", "tangent": "Tangential", "point_on": "Auf Kurve",
    "midpoint": "Mittelpunkt", "concentric": "Konzentrisch", "symmetric": "Symmetrisch", "fix": "Fixiert",
    "distance": "Abstand", "distance_x": "Abstand X", "distance_y": "Abstand Y",
    "point_line_distance": "Abstand Punkt–Linie", "length": "Länge", "radius": "Radius", "diameter": "Durchmesser",
    "angle": "Winkel",
}


def _as_dict(sketch: Any) -> dict[str, Any]:
    if hasattr(sketch, "model_dump"):
        return sketch.model_dump(mode="json")
    return sketch


# ---------------------------------------------------------------- Struktur prüfen

def ref_kind(ref: str, ents: dict[str, dict[str, Any]]) -> str | None:
    """'pt', 'ln', 'cv' oder None (unbekannt)."""
    if ref == "origin":
        return "pt"
    if ref in ("x_axis", "y_axis"):
        return "ln"
    base, _, sub = ref.partition(".")
    e = ents.get(base)
    if e is None:
        return None
    t = e["type"]
    if sub:
        return "pt" if sub in SUB_ALIAS[t] else None
    if t == "point":
        return "pt"
    if t == "line":
        return "ln"
    return "cv"


def check_structure(sketch: Any, path: str = "", ids: list[str] | None = None) -> list[Issue]:
    sk = _as_dict(sketch)
    ents = {e["id"]: e for e in sk.get("entities", [])}
    issues: list[Issue] = []
    for c in sk.get("constraints", []):
        kinds = tuple(ref_kind(r, ents) for r in c["refs"])
        cp = f"{path}/constraints/{c['id']}"
        if None in kinds:
            bad = [r for r, k in zip(c["refs"], kinds) if k is None]
            issues.append(Issue("SKETCH_INVALID", f"Bedingung '{c['id']}' verweist auf Unbekanntes: {', '.join(bad)}", cp,
                                (ids or []) + [c["id"]]))
            continue
        if kinds not in SIGNATURES[c["type"]]:
            want = " oder ".join("(" + ", ".join(s) + ")" for s in SIGNATURES[c["type"]])
            issues.append(Issue("SKETCH_INVALID",
                                f"{LABEL_DE[c['type']]} '{c['id']}' passt nicht zu ({', '.join(kinds)}); erwartet {want} "
                                "(pt = Punkt, ln = Linie, cv = Kreis/Bogen)", cp, (ids or []) + [c["id"]]))
            continue
        if c["type"] in ("coincident", "concentric", "parallel", "perpendicular", "equal") and c["refs"][0] == c["refs"][1]:
            issues.append(Issue("SKETCH_INVALID", f"Bedingung '{c['id']}' bezieht sich zweimal auf dasselbe Element", cp,
                                (ids or []) + [c["id"]]))
    return issues


# ---------------------------------------------------------------- Variablen

@dataclass
class _Layout:
    ents: dict[str, dict[str, Any]]
    index: dict[tuple[str, str], int]          # (entity, feld) -> erste Variable (x; y = +1; r = einzeln)
    consts: dict[tuple[str, str], np.ndarray]  # fixierte Werte
    owner: list[str]                           # Variable -> Entity-ID
    x0: np.ndarray


def _layout(sk: dict[str, Any]) -> _Layout:
    ents = {e["id"]: e for e in sk.get("entities", [])}
    index: dict[tuple[str, str], int] = {}
    consts: dict[tuple[str, str], np.ndarray] = {}
    owner: list[str] = []
    x0: list[float] = []
    for e in sk.get("entities", []):
        fields = list(SUBPOINTS[e["type"]]) + (["r"] if e["type"] == "circle" else [])
        for f in fields:
            val = np.atleast_1d(np.array(e[f], dtype=float))
            if e.get("fixed"):
                consts[(e["id"], f)] = val
                continue
            index[(e["id"], f)] = len(x0)
            x0.extend(val.tolist())
            owner.extend([e["id"]] * len(val))
    return _Layout(ents, index, consts, owner, np.array(x0, dtype=float))


class _View:
    def __init__(self, lay: _Layout, x: np.ndarray):
        self.lay, self.x = lay, x

    def _f(self, eid: str, f: str, n: int) -> np.ndarray:
        i = self.lay.index.get((eid, f))
        if i is None:
            return self.lay.consts[(eid, f)]
        return self.x[i:i + n]

    def pt(self, ref: str) -> np.ndarray:
        if ref == "origin":
            return np.zeros(2)
        base, _, sub = ref.partition(".")
        t = self.lay.ents[base]["type"]
        return self._f(base, SUB_ALIAS[t][sub], 2)

    def ln(self, ref: str) -> tuple[np.ndarray, np.ndarray]:
        if ref == "x_axis":
            return np.zeros(2), np.array([1.0, 0.0])
        if ref == "y_axis":
            return np.zeros(2), np.array([0.0, 1.0])
        return self._f(ref, "p1", 2), self._f(ref, "p2", 2)

    def cv(self, ref: str) -> tuple[np.ndarray, float]:
        e = self.lay.ents[ref]
        c = self._f(ref, "center", 2)
        if e["type"] == "circle":
            return c, float(self._f(ref, "r", 1)[0])
        return c, float(np.linalg.norm(self._f(ref, "start", 2) - c))


def _cross(a: np.ndarray, b: np.ndarray) -> float:
    return float(a[0] * b[1] - a[1] * b[0])


def _wrap(a: float) -> float:
    return (a + math.pi) % (2 * math.pi) - math.pi


# ---------------------------------------------------------------- Gleichungen

def _equations(sk: dict[str, Any], lay: _Layout, values: dict[str, float], x0: np.ndarray
               ) -> tuple[list[tuple[str, Callable[[_View], list[float]]]], dict[str, float]]:
    """Liste (Bedingungs-ID, Funktion -> Residuen). Seitenwahl aus dem Ausgangsstand."""
    eqs: list[tuple[str, Callable[[_View], list[float]]]] = []
    v0 = _View(lay, x0)
    signs: dict[str, float] = {}

    def side(cid: str, val: float) -> float:
        s = 1.0 if val >= 0 else -1.0
        signs[cid] = s
        return s

    for e in sk.get("entities", []):
        if e["type"] == "arc" and not e.get("fixed"):
            eid = e["id"]
            eqs.append((f"@arc:{eid}", lambda v, eid=eid: [
                float(np.linalg.norm(v.pt(eid + ".end") - v.pt(eid + ".center"))
                      - np.linalg.norm(v.pt(eid + ".start") - v.pt(eid + ".center")))]))

    for c in sk.get("constraints", []):
        cid, t, r = c["id"], c["type"], c["refs"]
        val = values.get(cid)
        kinds = tuple(ref_kind(x, lay.ents) for x in r)
        fn: Callable[[_View], list[float]]
        if t == "coincident":
            fn = lambda v, a=r[0], b=r[1]: list(v.pt(a) - v.pt(b))
        elif t in ("horizontal", "vertical"):
            k = 1 if t == "horizontal" else 0
            if kinds == ("ln",):
                fn = lambda v, a=r[0], k=k: [float(v.ln(a)[1][k] - v.ln(a)[0][k])]
            else:
                fn = lambda v, a=r[0], b=r[1], k=k: [float(v.pt(b)[k] - v.pt(a)[k])]
        elif t in ("parallel", "perpendicular"):
            def fn(v, a=r[0], b=r[1], t=t):
                p, q = v.ln(a), v.ln(b)
                d1, d2 = p[1] - p[0], q[1] - q[0]
                n = max(float(np.linalg.norm(d1) * np.linalg.norm(d2)), 1e-12)
                return [(_cross(d1, d2) if t == "parallel" else float(d1 @ d2)) / n]
        elif t == "equal":
            if kinds == ("ln", "ln"):
                fn = lambda v, a=r[0], b=r[1]: [float(np.linalg.norm(v.ln(a)[1] - v.ln(a)[0])
                                                      - np.linalg.norm(v.ln(b)[1] - v.ln(b)[0]))]
            else:
                fn = lambda v, a=r[0], b=r[1]: [v.cv(a)[1] - v.cv(b)[1]]
        elif t == "tangent":
            if "ln" in kinds:
                ln_ref, cv_ref = (r[0], r[1]) if kinds[0] == "ln" else (r[1], r[0])
                a, b = v0.ln(ln_ref)
                cc, _ = v0.cv(cv_ref)
                s = side(cid, _cross(b - a, cc - a))

                def fn(v, lr=ln_ref, cr=cv_ref, s=s):
                    a, b = v.ln(lr)
                    c, rr = v.cv(cr)
                    d = b - a
                    return [_cross(d, c - a) / max(float(np.linalg.norm(d)), 1e-12) - s * rr]
            else:
                c1, r1 = v0.cv(r[0])
                c2, r2 = v0.cv(r[1])
                d0 = float(np.linalg.norm(c2 - c1))
                internal = abs(d0 - abs(r1 - r2)) < abs(d0 - (r1 + r2))
                signs[cid] = -1.0 if internal else 1.0

                def fn(v, a=r[0], b=r[1], internal=internal):
                    c1, r1 = v.cv(a)
                    c2, r2 = v.cv(b)
                    d = float(np.linalg.norm(c2 - c1))
                    return [d - abs(r1 - r2)] if internal else [d - (r1 + r2)]
        elif t == "point_on":
            if kinds[1] == "ln":
                def fn(v, p=r[0], l=r[1]):
                    a, b = v.ln(l)
                    d = b - a
                    return [_cross(d, v.pt(p) - a) / max(float(np.linalg.norm(d)), 1e-12)]
            else:
                def fn(v, p=r[0], cr=r[1]):
                    c, rr = v.cv(cr)
                    return [float(np.linalg.norm(v.pt(p) - c)) - rr]
        elif t == "midpoint":
            fn = lambda v, p=r[0], l=r[1]: list(v.pt(p) - (v.ln(l)[0] + v.ln(l)[1]) / 2)
        elif t == "concentric":
            fn = lambda v, a=r[0], b=r[1]: list(v.cv(a)[0] - v.cv(b)[0])
        elif t == "symmetric":
            def fn(v, p=r[0], q=r[1], l=r[2]):
                a, b = v.ln(l)
                d = b - a
                n = max(float(np.linalg.norm(d)), 1e-12)
                m = (v.pt(p) + v.pt(q)) / 2
                return [_cross(d, m - a) / n, float((v.pt(q) - v.pt(p)) @ d) / n]
        elif t == "fix":
            at = np.array(c["at"], dtype=float)
            fn = lambda v, p=r[0], at=at: list(v.pt(p) - at)
        elif t == "distance":
            fn = lambda v, a=r[0], b=r[1], val=val: [float(np.linalg.norm(v.pt(b) - v.pt(a))) - val]
        elif t in ("distance_x", "distance_y"):
            k = 0 if t == "distance_x" else 1
            s = side(cid, float(v0.pt(r[1])[k] - v0.pt(r[0])[k]))
            fn = lambda v, a=r[0], b=r[1], k=k, s=s, val=val: [float(v.pt(b)[k] - v.pt(a)[k]) - s * val]
        elif t == "point_line_distance":
            a, b = v0.ln(r[1])
            s = side(cid, _cross(b - a, v0.pt(r[0]) - a))

            def fn(v, p=r[0], l=r[1], s=s, val=val):
                a, b = v.ln(l)
                d = b - a
                return [_cross(d, v.pt(p) - a) / max(float(np.linalg.norm(d)), 1e-12) - s * val]
        elif t == "length":
            fn = lambda v, l=r[0], val=val: [float(np.linalg.norm(v.ln(l)[1] - v.ln(l)[0])) - val]
        elif t == "radius":
            fn = lambda v, cr=r[0], val=val: [v.cv(cr)[1] - val]
        elif t == "diameter":
            fn = lambda v, cr=r[0], val=val: [2 * v.cv(cr)[1] - val]
        elif t == "angle":
            target = math.radians(val)

            def fn(v, a=r[0], b=r[1], target=target):
                p, q = v.ln(a), v.ln(b)
                d1, d2 = p[1] - p[0], q[1] - q[0]
                return [_wrap(math.atan2(_cross(d1, d2), float(d1 @ d2)) - target)]
        else:  # pragma: no cover - durch Schema ausgeschlossen
            raise CadError("SKETCH_INVALID", f"Unbekannte Bedingung {t}")
        eqs.append((cid, fn))
    return eqs, signs


def _residuals(eqs, lay: _Layout, x: np.ndarray) -> tuple[np.ndarray, list[str]]:
    v = _View(lay, x)
    out: list[float] = []
    rows: list[str] = []
    for cid, fn in eqs:
        r = fn(v)
        out.extend(r)
        rows.extend([cid] * len(r))
    return np.array(out, dtype=float), rows


def _jacobian(eqs, lay: _Layout, x: np.ndarray, m: int) -> np.ndarray:
    n = len(x)
    J = np.zeros((m, n))
    for j in range(n):
        h = 1e-6 * max(1.0, abs(x[j]))
        xp, xm = x.copy(), x.copy()
        xp[j] += h
        xm[j] -= h
        J[:, j] = (_residuals(eqs, lay, xp)[0] - _residuals(eqs, lay, xm)[0]) / (2 * h)
    return J


def _newton(eqs, lay: _Layout, x0: np.ndarray) -> tuple[np.ndarray, float, int]:
    x = x0.copy()
    F, _ = _residuals(eqs, lay, x)
    if len(F) == 0 or len(x) == 0:
        return x, float(np.max(np.abs(F))) if len(F) else 0.0, 0
    err = float(np.max(np.abs(F)))
    it = 0
    for it in range(1, MAX_ITER + 1):
        if err < TOL:
            break
        J = _jacobian(eqs, lay, x, len(F))
        dx = np.linalg.lstsq(J, -F, rcond=None)[0]
        norm0 = float(F @ F)
        alpha = 1.0
        while alpha > 1e-4:
            xn = x + alpha * dx
            Fn, _ = _residuals(eqs, lay, xn)
            if np.all(np.isfinite(Fn)) and float(Fn @ Fn) < norm0:
                break
            alpha /= 2
        else:
            break  # kein Fortschritt mehr: Minimum der Fehlerquadrate erreicht
        x, F = xn, Fn
        err = float(np.max(np.abs(F)))
    return x, err, it


@dataclass
class SolveResult:
    entities: list[dict[str, Any]]
    status: str                      # "unterbestimmt" | "bestimmt" | "überbestimmt" | "widersprüchlich"
    dof: int
    free: list[str] = field(default_factory=list)
    redundant: list[str] = field(default_factory=list)
    conflicting: list[str] = field(default_factory=list)
    residual: float = 0.0
    iterations: int = 0
    unknowns: int = 0
    equations: int = 0
    warnings: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return {"entities": self.entities, "status": self.status, "dof": self.dof, "free": self.free,
                "redundant": self.redundant, "conflicting": self.conflicting, "residual": self.residual,
                "iterations": self.iterations, "unknowns": self.unknowns, "equations": self.equations,
                "warnings": self.warnings}


def _clean(v: float) -> float:
    return round(float(v), 9) + 0.0  # ohne -0.0


def _write_back(sk: dict[str, Any], lay: _Layout, x: np.ndarray) -> list[dict[str, Any]]:
    out = []
    for e in sk.get("entities", []):
        d = dict(e)
        for f in list(SUBPOINTS[e["type"]]) + (["r"] if e["type"] == "circle" else []):
            i = lay.index.get((e["id"], f))
            if i is None:
                continue
            if f == "r":
                d[f] = _clean(x[i])
            else:
                d[f] = [_clean(x[i]), _clean(x[i + 1])]
        out.append(d)
    return out


def _dependent_rows(J: np.ndarray, rows: list[str]) -> list[str]:
    """Bedingungen, deren Zeilen keinen neuen Rang beitragen (Reihenfolge der Bedingungen)."""
    basis: list[np.ndarray] = []
    groups: dict[str, list[int]] = {}
    for i, cid in enumerate(rows):
        groups.setdefault(cid, []).append(i)
    redundant: list[str] = []
    for cid, idx in groups.items():
        added = 0
        for i in idx:
            r = J[i].copy()
            nrm = float(np.linalg.norm(r))
            if nrm < 1e-12:
                continue
            r /= nrm
            for b in basis:
                r -= (r @ b) * b
            rn = float(np.linalg.norm(r))
            if rn > RANK_TOL * 10:
                basis.append(r / rn)
                added += 1
        if added < len(idx) and not cid.startswith("@"):
            redundant.append(cid)
    return redundant


def solve_sketch(sketch: Any, values: dict[str, float] | None = None, analyse_conflicts: bool = True) -> SolveResult:
    """Löst die Skizze ausgehend vom gespeicherten Stand. 'values': Bemaßungswerte je Bedingungs-ID."""
    sk = _as_dict(sketch)
    issues = check_structure(sk)
    if issues:
        raise CadError.many(issues)
    values = dict(values or {})
    for c in sk.get("constraints", []):
        if c.get("value") is not None and c["id"] not in values:
            if isinstance(c["value"], (int, float)):
                values[c["id"]] = float(c["value"])
            else:
                raise CadError("SKETCH_INVALID", f"Bemaßung '{c['id']}' ohne ausgewerteten Wert")
    lay = _layout(sk)
    eqs, _ = _equations(sk, lay, values, lay.x0)
    x, err, it = _newton(eqs, lay, lay.x0)
    F, rows = _residuals(eqs, lay, x)
    n, m = len(x), len(F)
    res = SolveResult(_write_back(sk, lay, x), "bestimmt", 0, residual=err, iterations=it, unknowns=n, equations=m)
    if n:
        J = _jacobian(eqs, lay, x, m) if m else np.zeros((0, n))
        if m:
            s = np.linalg.svd(J, compute_uv=False)
            rank = int(np.sum(s > RANK_TOL * max(1.0, float(s[0]) if len(s) else 1.0)))
        else:
            rank = 0
        res.dof = n - rank
        if res.dof > 0:
            if m:
                _, _, vt = np.linalg.svd(J)
                null = vt[rank:].T
            else:
                null = np.eye(n)
            free = set()
            for j in range(n):
                if float(np.linalg.norm(null[j])) > 1e-6:
                    free.add(lay.owner[j])
            res.free = [e["id"] for e in sk.get("entities", []) if e["id"] in free]
        res.redundant = _dependent_rows(J, rows) if m else []
    if err > 1e-6:
        res.status = "widersprüchlich"
        bad = sorted({rows[i] for i in range(m) if abs(F[i]) > 1e-6})
        cand: list[str] = []
        if analyse_conflicts:
            user = [c["id"] for c in sk.get("constraints", [])]
            for cid in user[:80]:
                rest = dict(sk, constraints=[c for c in sk["constraints"] if c["id"] != cid])
                lay2 = _layout(rest)
                eq2, _ = _equations(rest, lay2, values, lay2.x0)
                _, e2, _ = _newton(eq2, lay2, lay2.x0)
                if e2 < 1e-6:
                    cand.append(cid)
        dims = {c["id"] for c in sk.get("constraints", []) if c.get("value") is not None}
        found = cand or [b for b in bad if not b.startswith("@")]
        res.conflicting = [c for c in found if c in dims] + [c for c in found if c not in dims]
        res.redundant = [r for r in res.redundant if r not in res.conflicting]
    elif res.redundant:
        res.status = "überbestimmt"
    elif res.dof > 0:
        res.status = "unterbestimmt"
    for e in res.entities:
        if e["type"] == "circle" and e["r"] <= 0:
            res.warnings.append(f"Kreis '{e['id']}' hat keinen positiven Radius")
        if e["type"] == "line" and math.dist(e["p1"], e["p2"]) < 1e-6:
            res.warnings.append(f"Linie '{e['id']}' hat die Länge 0")
        if e["type"] == "arc" and math.dist(e["center"], e["start"]) < 1e-6:
            res.warnings.append(f"Bogen '{e['id']}' hat den Radius 0")
    return res


def dimension_values(sketch: Any, evaluate: Callable[[Any, str], float], path: str = "") -> dict[str, float]:
    """Bemaßungen auswerten (Parameter/Ausdrücke) und auf gültigen Bereich prüfen."""
    sk = _as_dict(sketch)
    vals: dict[str, float] = {}
    issues: list[Issue] = []
    for c in sk.get("constraints", []):
        if c.get("value") is None:
            continue
        cp = f"{path}/constraints/{c['id']}/value"
        try:
            v = evaluate(c["value"], cp)
        except CadError as e:
            issues.extend(e.issues)
            continue
        if c["type"] != "angle" and v <= 0:
            issues.append(Issue("NOT_POSITIVE", f"{LABEL_DE[c['type']]} '{c['id']}' muss positiv sein (ist {v:g} mm)", cp,
                                [c["id"]], "Für Deckungsgleichheit die Bedingung 'Deckungsgleich' verwenden"))
        vals[c["id"]] = v
    if issues:
        raise CadError.many(issues)
    return vals
