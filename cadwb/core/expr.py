"""Auswertung von Ausdrucksbaeumen. Kein Text wird als Code ausgewertet."""
from __future__ import annotations

import math
from typing import Any

from .errors import CadError, Issue
from .model import MAX_EXPR_DEPTH, Model


class Env:
    """Aufgeloeste Parameterwerte eines Modells (inkl. abgeleiteter Parameter)."""

    def __init__(self, model: Model):
        self.model = model
        self.values: dict[str, float] = {}
        self._resolving: list[str] = []
        issues: list[Issue] = []
        for pid in model.parameters:
            try:
                self.param(pid)
            except CadError as e:
                for i in e.issues:
                    if not any(x.code == i.code and x.path == i.path for x in issues):
                        issues.append(i)
        if issues:
            raise CadError.many(issues)

    def param(self, pid: str) -> float:
        if pid in self.values:
            return self.values[pid]
        p = self.model.parameters.get(pid)
        if p is None:
            raise CadError("REF_MISSING", f"Parameter '{pid}' existiert nicht", path=f"parameters/{pid}", ids=[pid])
        if pid in self._resolving:
            cycle = self._resolving[self._resolving.index(pid):] + [pid]
            raise CadError("REF_CYCLE", f"Zyklische Referenz: {' -> '.join(cycle)}", path=f"parameters/{pid}",
                           ids=cycle[:-1])
        self._resolving.append(pid)
        try:
            if p.expr is not None:
                v = self.evaluate(p.expr, path=f"parameters/{pid}/expr")
                if p.min is not None and v < p.min - 1e-9:
                    raise CadError("OUT_OF_RANGE", f"Abgeleiteter Wert {pid} = {v:g} unter Minimum {p.min:g}",
                                   path=f"parameters/{pid}", ids=[pid])
                if p.max is not None and v > p.max + 1e-9:
                    raise CadError("OUT_OF_RANGE", f"Abgeleiteter Wert {pid} = {v:g} ueber Maximum {p.max:g}",
                                   path=f"parameters/{pid}", ids=[pid])
            else:
                v = float(p.value)  # type: ignore[arg-type]
        finally:
            self._resolving.pop()
        self.values[pid] = v
        return v

    def evaluate(self, e: Any, path: str = "", depth: int = 0) -> float:
        if depth > MAX_EXPR_DEPTH:
            raise CadError("EXPR_TOO_DEEP", "Ausdruck zu tief verschachtelt", path=path)
        if isinstance(e, (int, float)) and not isinstance(e, bool):
            v = float(e)
        elif isinstance(e, dict) and len(e) == 1:
            (k, a), = e.items()
            if k == "ref":
                v = self.param(a)
            else:
                x = self.evaluate(a[0], path, depth + 1)
                y = self.evaluate(a[1], path, depth + 1)
                if k == "add":
                    v = x + y
                elif k == "sub":
                    v = x - y
                elif k == "mul":
                    v = x * y
                elif k == "div":
                    if y == 0:
                        raise CadError("DIV_ZERO", "Division durch null", path=path)
                    v = x / y
                else:
                    raise CadError("SCHEMA_INVALID", f"Unbekannter Operator {k}", path=path)
        else:
            raise CadError("SCHEMA_INVALID", "Ungueltiger Ausdruck", path=path)
        if not math.isfinite(v):
            raise CadError("NOT_FINITE", "Ergebnis ist nicht endlich", path=path)
        return v

    def vec(self, v: Any, path: str = "") -> tuple[float, float, float]:
        return (self.evaluate(v[0], path + "/0"), self.evaluate(v[1], path + "/1"), self.evaluate(v[2], path + "/2"))


def expr_to_text(e: Any) -> str:
    if isinstance(e, (int, float)):
        return f"{e:g}"
    (k, a), = e.items()
    if k == "ref":
        return a
    sym = {"add": "+", "sub": "-", "mul": "*", "div": "/"}[k]
    return f"({expr_to_text(a[0])} {sym} {expr_to_text(a[1])})"
