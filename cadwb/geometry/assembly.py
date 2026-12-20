"""Etappe D: Baugruppen, Instanzen, Gelenke, Bewegung und Abstands-/Kollisionsverlauf.

Konvention: Gelenkursprung und -achse sind in Montagelage (Gelenkwerte 0) angegeben. Bewegt sich das Elternteil,
wandern Ursprung und Achse mit. Endlage eines Teils: M = Delta(Kette) · Baugruppenlagen · Montagelage.
"""
from __future__ import annotations

import math
from typing import Any

import numpy as np

from ..core.errors import CadError
from ..core.expr import Env
from ..core.model import Joint, Model

AXES = {"X": (1, 0, 0), "Y": (0, 1, 0), "Z": (0, 0, 1), "-X": (-1, 0, 0), "-Y": (0, -1, 0), "-Z": (0, 0, -1)}


def _rot(axis: tuple[float, float, float], deg: float) -> np.ndarray:
    x, y, z = axis
    a = math.radians(deg)
    c, s, t = math.cos(a), math.sin(a), 1 - math.cos(a)
    r = np.array([[t * x * x + c, t * x * y - s * z, t * x * z + s * y],
                  [t * x * y + s * z, t * y * y + c, t * y * z - s * x],
                  [t * x * z - s * y, t * y * z + s * x, t * z * z + c]])
    r[np.abs(r) < 1e-15] = 0.0
    return np.where(np.abs(r - np.round(r)) < 1e-12, np.round(r), r)


def joint_transform(j: Joint, origin: tuple[float, float, float], q: float) -> np.ndarray:
    m = np.eye(4)
    if j.type == "fixed" or q == 0:
        return m
    ax = AXES[j.axis]
    if j.type == "prismatic":
        m[:3, 3] = np.array(ax, dtype=float) * q
        return m
    o = np.array(origin, dtype=float)
    r = _rot(ax, q)
    m[:3, :3] = r
    m[:3, 3] = o - r @ o
    return m


def joint_values(model: Model, env: Env, drive: dict[str, float] | None = None) -> tuple[dict[str, float], list[dict[str, Any]]]:
    """Gelenkwerte inkl. Kopplungen; `drive` überschreibt angetriebene Gelenke. Liefert Werte und Anschlag-Befunde."""
    by = {j.id: j for j in model.assembly.joints}
    vals: dict[str, float] = {}
    stops: list[dict[str, Any]] = []

    def val(jid: str) -> float:
        if jid in vals:
            return vals[jid]
        j = by[jid]
        if j.type == "fixed":
            v = 0.0
        elif j.coupled:
            v = j.coupled.ratio * val(j.coupled.joint) + j.coupled.offset
        elif drive and jid in drive:
            v = float(drive[jid])
        else:
            v = env.evaluate(j.value, path=f"assembly/joints/{jid}/value")
        vals[jid] = v
        if (j.min is not None and v < j.min - 1e-9) or (j.max is not None and v > j.max + 1e-9):
            stops.append({"joint": jid, "value": round(v, 9), "min": j.min, "max": j.max,
                          "message": f"Gelenk '{jid}' steht bei {v:g} außerhalb der Anschläge "
                                     f"[{'' if j.min is None else f'{j.min:g}'} … {'' if j.max is None else f'{j.max:g}'}]"})
        return v

    for jid in by:
        val(jid)
    return vals, stops


def group_chain(model: Model, env: Env) -> dict[str, np.ndarray]:
    """Lage der Baugruppen je Mitglied (äußere zuerst multipliziert)."""
    from .build import pose_matrix
    owner = {m: g for g in model.assembly.groups for m in g.members}
    gpose = {g.id: pose_matrix(g.pose, env) for g in model.assembly.groups}
    memo: dict[str, np.ndarray] = {}

    def chain(x: str) -> np.ndarray:
        if x in memo:
            return memo[x]
        g = owner.get(x)
        m = np.eye(4) if g is None else chain(g.id) @ gpose[g.id]
        memo[x] = m
        return m

    return {x: chain(x) for x in owner}


def static_matrices(model: Model, env: Env) -> dict[str, np.ndarray]:
    """Montagelage ohne Gelenkbewegung für Teile und Instanzen (mit Baugruppen-Bezugssystemen)."""
    from .build import pose_matrix
    g = group_chain(model, env)
    out = {}
    for p in model.parts:
        out[p.id] = g.get(p.id, np.eye(4)) @ pose_matrix(p.assembly_pose, env)
    for i in model.assembly.instances:
        out[i.id] = g.get(i.id, np.eye(4)) @ pose_matrix(i.pose, env)
    return out


def deltas(model: Model, env: Env, values: dict[str, float]) -> dict[str, np.ndarray]:
    """Bewegungsanteil je Teil/Instanz aus der Gelenkkette."""
    joint_of = {j.child: j for j in model.assembly.joints}
    memo: dict[str, np.ndarray] = {}

    def delta(x: str | None) -> np.ndarray:
        if x is None or x not in joint_of:
            return np.eye(4)
        if x in memo:
            return memo[x]
        j = joint_of[x]
        d = delta(j.parent) @ joint_transform(j, env.vec(j.origin), values.get(j.id, 0.0))
        memo[x] = d
        return d

    return {x: delta(x) for x in joint_of}


def assembly_matrices(model: Model, env: Env, values: dict[str, float] | None = None) -> dict[str, np.ndarray]:
    if values is None:
        values, _ = joint_values(model, env)
    st = static_matrices(model, env)
    dl = deltas(model, env, values)
    return {k: (dl[k] @ m if k in dl else m) for k, m in st.items()}


def moving_ids(model: Model, joint_id: str) -> set[str]:
    """Alle Teile/Instanzen, die sich mit diesem Gelenk (inkl. gekoppelter Gelenke) bewegen."""
    js = model.assembly.joints
    driven = {joint_id}
    changed = True
    while changed:
        changed = False
        for j in js:
            if j.coupled and j.coupled.joint in driven and j.id not in driven:
                driven.add(j.id)
                changed = True
    children: dict[str | None, list[str]] = {}
    for j in js:
        children.setdefault(j.parent, []).append(j.child)
    out: set[str] = set()
    for j in js:
        if j.id in driven:
            stack = [j.child]
            while stack:
                x = stack.pop()
                if x in out:
                    continue
                out.add(x)
                stack.extend(children.get(x, []))
    return out


# ---------------------------------------------------------------- Bewegungsanalyse

def motion_samples(start: float, end: float, steps: int, return_stroke: bool) -> list[tuple[float, str]]:
    fwd = [start + (end - start) * i / steps for i in range(steps + 1)]
    out = [(q, "hin") for q in fwd]
    if return_stroke:
        out += [(q, "zurück") for q in reversed(fwd[:-1])]
    return out


def _distance(a: Any, b: Any) -> tuple[float, list[float], list[float]]:
    """Kleinster Abstand mit nächstgelegenen Punkten (OCCT BRepExtrema über build123d)."""
    try:
        d, p1, p2 = a.distance_to_with_closest_points(b)
    except Exception as e:  # noqa: BLE001
        raise CadError("GEOMETRY_ERROR", f"Abstandsberechnung fehlgeschlagen: {type(e).__name__}") from None
    return float(d), [p1.X, p1.Y, p1.Z], [p2.X, p2.Y, p2.Z]


LOAD_MODEL = ("Quasistatisch, starre Teile, ideale Gelenke und Kopplungen (Prinzip der virtuellen Arbeit): "
              "Last am Antrieb = Σ Federlast · dq_Feder/dq_Antrieb")
LOAD_LIMITS = ["Reibung, Verschleiß, Spiel und Wirkungsgrad: offen (nicht berechnet) – reale Antriebslast ist höher",
               "Trägheit und Dynamik (Beschleunigung, Stoß): nicht berechnet",
               "Kontaktkräfte zwischen Teilen und Anschläge: nicht berechnet",
               "Federn ideal-linear ohne Vorspannungs-/Blockgrenzen außer den eingegebenen Werten",
               "Festigkeit und Schichthaftung der Teile: offen"]


def drive_loads(model: Model, drive: Joint, frames: list[dict[str, Any]]) -> dict[str, Any] | None:
    """D-08: Feder-Lasten aller mitbewegten Gelenke und die daraus folgende Last am Antrieb je Stellung.

    Arbeit je Feder: Lineargelenk F[N] · dx[mm], Drehgelenk M[N·mm] · dθ[rad]. Übersetzungen gehen über die
    tatsächlich berechneten Gelenkwerte ein (numerische Ableitung über die Stellungen), Kopplungsketten eingeschlossen."""
    springs = [x for x in model.assembly.joints if x.spring is not None]
    fwd = [f for f in frames if f["phase"] == "hin"]
    if not springs or len(fwd) < 2:
        return None
    rad = math.pi / 180.0
    inputs = [{"joint": s.id, "type": s.type, "k": s.spring.k, "unit_k": "N/mm" if s.type == "prismatic" else "N·mm/°",
               "free": s.spring.free, "source": s.spring.source or "nicht angegeben"} for s in springs]
    rows = []
    for i, f in enumerate(fwd):
        a, b = fwd[max(i - 1, 0)], fwd[min(i + 1, len(fwd) - 1)]
        dq = b["q"] - a["q"]
        per = {}
        total = 0.0
        for s in springs:
            v = f["values"].get(s.id)
            if v is None:
                continue
            load = s.spring.k * (v - s.spring.free)          # N bzw. N·mm
            per[s.id] = round(load, 6)
            dv = (b["values"].get(s.id, v) - a["values"].get(s.id, v)) / dq if dq else 0.0   # Gelenkeinheit je Antriebseinheit
            work_per_drive = load * dv * (rad if s.type == "revolute" else 1.0)            # N·mm je mm bzw. je °
            total += work_per_drive / (rad if drive.type == "revolute" else 1.0)            # → N bzw. N·mm
        rows.append({"index": f["index"], "q": f["q"], "springs": per, "drive": round(total, 6)})
    peak = max(rows, key=lambda r: abs(r["drive"]))
    return {"model": LOAD_MODEL, "limits": LOAD_LIMITS, "inputs": inputs, "unit_drive": "N" if drive.type == "prismatic" else "N·mm",
            "frames": rows, "peak": {"q": peak["q"], "drive": peak["drive"]},
            "message": f"Größte Last am Antrieb {mo_unit(drive)}: {abs(peak['drive']):.3g} "
                       f"{'N' if drive.type == 'prismatic' else 'N·mm'} bei {peak['q']:g} – ohne Reibung (offen)"}


def mo_unit(j: Joint) -> str:
    return f"„{j.label or j.id}“"


def analyze_motion(model: Model, env: Env, mb: Any, motion_id: str, steps: int | None = None) -> dict[str, Any]:
    """Abstand und Kollision über den Bewegungsweg inkl. Grenzlagen und Rückhub.

    Je Stellung: kleinster Abstand je Paar (OCCT BRepExtrema), bei Berührung zusätzlich gemeinsames Volumen.
    Engstelle = innerer Tiefpunkt des kleinsten Abstands, kleiner als an beiden Endlagen.
    """
    from .build import apply_matrix, intersection_volume
    from .checks import COLLISION_EPS
    mo = next((m for m in model.assembly.motions if m.id == motion_id), None)
    if mo is None:
        raise CadError("NOT_FOUND", f"Bewegung '{motion_id}' existiert nicht", ids=[motion_id])
    n = steps or mo.steps
    moving = moving_ids(model, mo.joint)
    solids: dict[str, Any] = {}
    for p in model.parts:
        if mb.parts[p.id].solid is not None:
            solids[p.id] = mb.parts[p.id].solid
    for i in model.assembly.instances:
        if i.part in solids:
            solids[i.id] = solids[i.part]
    if mo.pairs:
        pairs = [tuple(x) for x in mo.pairs]
    else:
        ids = list(solids)
        pairs = [(a, b) for k, a in enumerate(ids) for b in ids[k + 1:] if (a in moving) != (b in moving)]
    pairs = [(a, b) for a, b in pairs if a in solids and b in solids]
    if not pairs:
        raise CadError("NO_PAIRS", "Keine prüfbaren Paare: das Gelenk bewegt kein Teil gegenüber einem anderen",
                       ids=[mo.id, mo.joint], hint="Gelenk mit child an einem Teil anlegen")
    samples = motion_samples(mo.start, mo.end, n, mo.return_stroke)
    cache: dict[float, dict[str, Any]] = {}
    frames = []
    first_stop = None
    # Erst alle Stellungen rechnen, dann Paare in Dauerberührung (Gleitkontakt, z. B. Auflage in der Führung) erkennen
    for q, _ in samples:
        key = round(q, 9)
        if key not in cache:
            vals, stops = joint_values(model, env, {mo.joint: q})
            mats = assembly_matrices(model, env, vals)
            worlds: dict[str, Any] = {}
            per = []
            for a, b in pairs:
                for x in (a, b):
                    if x not in worlds:
                        worlds[x] = apply_matrix(solids[x], mats[x])
                dist, p1, p2 = _distance(worlds[a], worlds[b])
                vol = 0.0
                if dist <= 1e-6:
                    try:
                        vol = intersection_volume(worlds[a], worlds[b])
                    except Exception:  # noqa: BLE001
                        vol = float("nan")
                per.append({"a": a, "b": b, "distance": round(dist, 6), "p1": [round(v, 6) for v in p1],
                            "p2": [round(v, 6) for v in p2], "overlap": round(vol, 6) if vol == vol else None})
            cache[key] = {"pairs": per, "stops": stops,
                          "matrices": {x: mats[x].round(12).tolist() for x in moving if x in mats},
                          "values": {j: round(v, 9) for j, v in vals.items()}}
    contact = set()
    for idx, (a, b) in enumerate(pairs):
        if all(c["pairs"][idx]["distance"] <= 1e-6 and (c["pairs"][idx]["overlap"] or 0) <= COLLISION_EPS
               and c["pairs"][idx]["overlap"] is not None for c in cache.values()):
            contact.add(idx)
    curve_idx = [i for i in range(len(pairs)) if i not in contact] or list(range(len(pairs)))
    for k, (q, phase) in enumerate(samples):
        c = cache[round(q, 9)]
        worst = min((c["pairs"][i] for i in curve_idx), key=lambda e: (-(e["overlap"] or 0), e["distance"]))
        colliding = any((e["overlap"] or 0) > COLLISION_EPS or e["overlap"] is None for e in c["pairs"])
        if c["stops"] and first_stop is None:
            first_stop = {"index": k, "q": round(q, 9), **c["stops"][0]}
        frames.append({"index": k, "q": round(q, 9), "phase": phase, "min_distance": worst["distance"],
                       "min_pair": [worst["a"], worst["b"]], "p1": worst["p1"], "p2": worst["p2"],
                       "overlap": worst["overlap"], "collision": colliding, "stops": c["stops"],
                       "matrices": c["matrices"], "values": c["values"], "pairs": c["pairs"]})
    fwd = [f for f in frames if f["phase"] == "hin"]
    dmin = min(fwd, key=lambda f: f["min_distance"])
    ends = min(fwd[0]["min_distance"], fwd[-1]["min_distance"])
    narrow = None
    if 0 < dmin["index"] < len(fwd) - 1 and dmin["min_distance"] < ends - 1e-6:
        narrow = {"index": dmin["index"], "q": dmin["q"], "distance": dmin["min_distance"], "pair": dmin["min_pair"],
                  "p1": dmin["p1"], "p2": dmin["p2"],
                  "message": f"Engstelle bei {dmin['q']:g}: {dmin['min_distance']:.3f} mm zwischen {dmin['min_pair'][0]} und "
                             f"{dmin['min_pair'][1]} (Endlagen: {fwd[0]['min_distance']:.3f} / {fwd[-1]['min_distance']:.3f} mm)"}
    coll = [f for f in frames if f["collision"]]
    j = next(x for x in model.assembly.joints if x.id == mo.joint)
    force = None
    if j.spring:
        force = [{"index": f["index"], "q": f["q"], "force": round(j.spring.k * (f["q"] - j.spring.free), 6)} for f in frames]
    loads = drive_loads(model, j, frames)
    return {
        "motion": mo.id, "joint": mo.joint, "unit": "°" if j.type == "revolute" else "mm", "moving": sorted(moving),
        "pairs": [list(p) for p in pairs], "frames": frames,
        "contact_pairs": [list(pairs[i]) for i in sorted(contact)], "min": {k: dmin[k] for k in ("index", "q", "min_distance", "min_pair", "p1", "p2")},
        "narrow": narrow, "collisions": [{"index": f["index"], "q": f["q"], "phase": f["phase"], "pair": f["min_pair"],
                                          "overlap": f["overlap"]} for f in coll],
        "first_collision": ({"index": coll[0]["index"], "q": coll[0]["q"], "phase": coll[0]["phase"], "pair": coll[0]["min_pair"],
                             "overlap": coll[0]["overlap"]} if coll else None),
        "stop": first_stop, "spring_force": force, "loads": loads, "duration": mo.duration,
        "method": "OCCT BRepExtrema (kleinster Abstand) und Boolean-Schnitt (gemeinsames Volumen) je Stellung; "
                  f"{len(frames)} Stellungen inkl. Endlagen{' und Rückhub' if mo.return_stroke else ''}",
    }
