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
            if t.a and t.b:
                pairs = [(t.a, t.b)]
            hits = []
            for q in np.linspace(q0, q1, t.schritte + 1):
                w, _ = sc.at({**t.bei, t.gelenk: float(q)})
                hits += [{"q": round(float(q), 4), **h} for h in _collisions(w, pairs)]
                if hits:
                    break
        if hits:
            h = hits[0]
            at = "" if h["q"] is None else f" bei {t.gelenk} = {h['q']:g}"
            return {"status": "fail", "value": value, "unit": "mm" if value is not None else "", "collision": h,
                    "message": f"Kollision {h['a']}–{h['b']}{at}: {h['volume']:g} mm³",
                    "remedy": "Spiel vergrößern oder Anschlag vor die Kollision legen"}
        if typ == "hub":
            ok = _in(t, value)
            unit = "°" if j.type == "revolute" else "mm"
            return {"status": "pass" if ok else "fail", "value": round(value, 4), "unit": unit, "limit": _limit(t, unit),
                    "message": f"Hub {t.gelenk}: {value:g}, kollisionsfrei über den ganzen Weg",
                    "remedy": "" if ok else "Anschläge des Gelenks anpassen"}
        return {"status": "pass", "message": "Keine Durchdringung" + ("" if t.gelenk is None else f" über {t.gelenk} = {t.von:g} … {t.bis:g}")}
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
