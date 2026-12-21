"""Kompakter Kontext für Agenten und Vergleich zweier Modellstände (ohne volumetrische Differenz)."""
from __future__ import annotations

from typing import Any

from ..core.commands import revision_of
from ..core.expr import expr_to_text
from ..core.model import Model, dump_model

LIST_LIMIT = 50


def _limited(items: list[Any], limit: int, name: str, offset: int = 0) -> tuple[list[Any], dict[str, Any] | None]:
    sl = items[offset:offset + limit]
    if len(items) > offset + limit:
        return sl, {"list": name, "shown": len(sl), "total": len(items), "next_offset": offset + limit,
                    "hint": f"Mit --offset {offset + limit} fortsetzen"}
    return sl, None


def context(project: Any, model: Model, build: dict[str, Any], report: dict[str, Any] | None, offset: int = 0,
            proposal: dict[str, Any] | None = None) -> dict[str, Any]:
    params = build.get("parameters", {})
    editable, locked, derived = [], [], []
    for pid, p in model.parameters.items():
        e = {"id": pid, "value": params.get(pid)}
        if p.label:
            e["label"] = p.label
        if p.kind != "length":
            e["kind"] = p.kind
        if p.expr is not None:
            e["expr"] = expr_to_text(p.expr)
            derived.append(e)
            continue
        if p.min is not None:
            e["min"] = p.min
        if p.max is not None:
            e["max"] = p.max
        (locked if p.locked else editable).append(e)
    parts = []
    for p in model.parts:
        b = build["parts"].get(p.id, {})
        e = {"id": p.id, "label": p.label, "role": p.role, "features": [f.id for f in p.features], "ok": b.get("ok", False)}
        if "assembly_metrics" in b:
            e["bbox_assembly"] = b["assembly_metrics"]["bbox"]
            e["size_local"] = b["metrics"]["bbox"]["size"]
            e["volume_mm3"] = b["metrics"]["volume"]
        parts.append(e)
    truncated = []
    parts, t = _limited(parts, LIST_LIMIT, "parts", offset)
    if t:
        truncated.append(t)
    editable, t = _limited(editable, LIST_LIMIT, "parameters_editable", offset)
    if t:
        truncated.append(t)
    ann = project.annotations()
    pins = [{k: p.get(k) for k in ("id", "part", "feature", "point", "normal", "comment", "revision", "stale")}
            for p in ann.get("pins", []) if not p.get("resolved")]
    pins, t = _limited(pins, LIST_LIMIT, "pins", 0)
    if t:
        truncated.append(t)
    out: dict[str, Any] = {
        "revision": revision_of(model), "units": "mm", "coordinate_system": "rechtshändig, Z oben, Grad",
        "parts": parts, "parameters": {"editable": editable, "locked": locked, "derived_readonly": derived},
        "open_pins": pins,
        "last_errors": (build.get("errors") or []) + list(project.last_errors[-5:]),
        "requirements": [{"id": r.id, "label": r.label, "hard": r.hard} for r in model.requirements],
        "manual_checks": [m.text for m in model.manual_checks],
        "proposals_open": [p["id"] for p in project.list_proposals() if p.get("status") == "valid" and not p.get("stale")],
    }
    if report is not None:
        out["check_summary"] = report["summary"]
    if model.tests:
        res = {c.get("test"): c for c in (report or {}).get("checks", []) if c.get("test")}
        out["tests"] = [{"id": t.id, "label": t.label or t.id, "type": t.type, "hard": t.hard,
                         **{k: res[t.id][k] for k in ("status", "value", "unit", "limit") if t.id in res and k in res[t.id]}}
                        for t in model.tests]
        if report is not None:
            out["check_blocking"] = report["blocking"]
    if proposal is not None:
        out["proposal"] = {"id": proposal["id"], "status": proposal["status"], "base_revision": proposal["base_revision"],
                           "summary": proposal["summary"]}
    if truncated:
        out["truncated"] = truncated
    return out


def diff(old: Model, new: Model, b_old: dict[str, Any], b_new: dict[str, Any], r_old: dict[str, Any] | None,
         r_new: dict[str, Any] | None) -> dict[str, Any]:
    po, pn = b_old.get("parameters", {}), b_new.get("parameters", {})
    params = []
    for pid in sorted(set(po) | set(pn)):
        a, b = po.get(pid), pn.get(pid)
        if a is None or b is None or abs(a - b) > 1e-9:
            mo, mn = old.parameters.get(pid), new.parameters.get(pid)
            derived = (mn or mo).expr is not None if (mn or mo) else False
            params.append({"id": pid, "old": a, "new": b, "derived": derived,
                           "delta": None if a is None or b is None else round(b - a, 9)})
    do, dn = {p.id: p for p in old.parts}, {p.id: p for p in new.parts}
    parts = []
    for pid in list(do) + [x for x in dn if x not in do]:
        a, b = do.get(pid), dn.get(pid)
        ba, bb = b_old["parts"].get(pid, {}), b_new["parts"].get(pid, {})
        e: dict[str, Any] = {"id": pid}
        if a is None:
            e["change"] = "added"
        elif b is None:
            e["change"] = "removed"
        else:
            same_def = a.model_dump() == b.model_dump()
            same_geo = ba.get("key") == bb.get("key") and ba.get("matrices") == bb.get("matrices")
            e["change"] = "unchanged" if same_def and same_geo else ("geometry" if not same_geo else "definition")
        if "metrics" in ba:
            e["size_old"] = ba["metrics"]["bbox"]["size"]
            e["volume_old"] = ba["metrics"]["volume"]
        if "metrics" in bb:
            e["size_new"] = bb["metrics"]["bbox"]["size"]
            e["volume_new"] = bb["metrics"]["volume"]
        if "volume_old" in e and "volume_new" in e:
            e["volume_delta"] = round(e["volume_new"] - e["volume_old"], 6)
        if "size_old" in e and "size_new" in e:
            e["size_delta"] = [round(b_ - a_, 6) for a_, b_ in zip(e["size_old"], e["size_new"])]
        if "assembly_metrics" in ba and "assembly_metrics" in bb:
            e["assembly_bbox_old"] = ba["assembly_metrics"]["bbox"]
            e["assembly_bbox_new"] = bb["assembly_metrics"]["bbox"]
        if bb.get("errors"):
            e["errors"] = bb["errors"]
        parts.append(e)
    new_warn = []
    if r_new is not None:
        old_status = {c["id"]: c["status"] for c in (r_old or {}).get("checks", [])}
        for c in r_new["checks"]:
            if c["status"] in ("warn", "fail", "error") and old_status.get(c["id"]) != c["status"]:
                new_warn.append({"id": c["id"], "status": c["status"], "message": c.get("message", "")})
    # B-15: Anforderungen und Prüfstatus vorher/nachher (beide Richtungen, nicht nur neue Warnungen)
    co = {c["id"]: c for c in (r_old or {}).get("checks", [])}
    cn = {c["id"]: c for c in (r_new or {}).get("checks", [])}
    rank = {"pass": 0, "unknown": 1, "warn": 2, "fail": 3, "error": 4}
    reqs = []
    for rid in [x for x in co if x.startswith("req.")] + [x for x in cn if x.startswith("req.") and x not in co]:
        a_, b_ = co.get(rid), cn.get(rid)
        reqs.append({"id": rid[4:], "label": (b_ or a_ or {}).get("label"), "limit": (b_ or a_ or {}).get("limit"),
                     "hard": (b_ or a_ or {}).get("hard"),
                     "old_value": (a_ or {}).get("value"), "new_value": (b_ or {}).get("value"),
                     "old_status": (a_ or {}).get("status"), "new_status": (b_ or {}).get("status")})
    changed_checks = []
    if r_old is not None and r_new is not None:
        for cid in list(co) + [x for x in cn if x not in co]:
            a_, b_ = co.get(cid), cn.get(cid)
            sa, sb = (a_ or {}).get("status"), (b_ or {}).get("status")
            if sa != sb:
                trend = ("neu" if a_ is None else "entfallen" if b_ is None
                         else "verbessert" if rank.get(sb, 9) < rank.get(sa, 9) else "verschlechtert")
                changed_checks.append({"id": cid, "label": (b_ or a_ or {}).get("label") or cid, "old": sa, "new": sb, "trend": trend,
                                       "message": (b_ or {}).get("message", "")})
    locks_old = {k: (v.locked, v.min, v.max) for k, v in old.parameters.items()}
    locks_new = {k: (v.locked, v.min, v.max) for k, v in new.parameters.items()}
    locks_unchanged = all(locks_new.get(k) == v for k, v in locks_old.items())
    feats = []
    for pid in dn:
        if pid in do:
            fo = {f.id: f.model_dump(mode="json") for f in do[pid].features}
            fn = {f.id: f.model_dump(mode="json") for f in dn[pid].features}
            for fid in fo.keys() | fn.keys():
                if fo.get(fid) != fn.get(fid):
                    feats.append({"part": pid, "feature": fid,
                                  "change": "added" if fid not in fo else "removed" if fid not in fn else "modified"})
    return {
        "from_revision": revision_of(old), "to_revision": revision_of(new),
        "parameters": params, "parts": parts, "features": sorted(feats, key=lambda x: (x["part"], x["feature"])),
        "new_warnings": new_warn, "locks_unchanged": locks_unchanged,
        "locked_parameters": [k for k, v in new.parameters.items() if v.locked],
        "requirements_unchanged": [r.model_dump() for r in old.requirements] == [r.model_dump() for r in new.requirements],
        "settings_unchanged": dump_model(old).get("settings") == dump_model(new).get("settings"),
        "check_summary_new": (r_new or {}).get("summary"),
        "check_summary_old": (r_old or {}).get("summary"),
        "requirements": reqs, "checks_changed": changed_checks,
        "checks_available": r_old is not None and r_new is not None,
        "note": "Vergleich über Parameter, Außenmaße und Volumen. Keine volumetrische Differenzbildung.",
    }


# ---------------------------------------------------------------- A-17 Teil aus anderer Version übernehmen

def _refs(obj: Any, out: set[str]) -> set[str]:
    if isinstance(obj, dict):
        if len(obj) == 1 and "ref" in obj and isinstance(obj["ref"], str):
            out.add(obj["ref"])
        else:
            for v in obj.values():
                _refs(v, out)
    elif isinstance(obj, list):
        for v in obj:
            _refs(v, out)
    return out


def adopt_plan(src: Model, cur: Model, part_id: str) -> dict[str, Any]:
    """Befehle, um Teil `part_id` aus `src` in `cur` zu übernehmen, mit Abhängigkeitsprüfung.

    Fehlende Parameter werden mit ihrer Definition aus `src` angelegt; vorhandene, abweichende Parameter
    bleiben unverändert (Warnung), denn Werte und Sperren im aktuellen Stand haben Vorrang.
    """
    from ..core.errors import CadError
    sp = next((p for p in src.parts if p.id == part_id), None)
    if sp is None:
        raise CadError("NOT_FOUND", f"Teil '{part_id}' existiert in der Vergleichsversion nicht", ids=[part_id])
    sd = dump_model(src)
    part = next(p for p in sd["parts"] if p["id"] == part_id)
    need = _refs(part, set())
    todo, seen = list(need), set()
    while todo:  # abgeleitete Parameter ziehen ihre Quellen nach
        pid = todo.pop()
        if pid in seen:
            continue
        seen.add(pid)
        sdef = sd["parameters"].get(pid)
        if sdef and sdef.get("expr") is not None:
            for r in _refs(sdef["expr"], set()):
                if r not in seen:
                    todo.append(r)
    cd = dump_model(cur)
    cmds: list[dict[str, Any]] = []
    deps: list[dict[str, Any]] = []
    order = [k for k in sd["parameters"] if k in seen]  # Reihenfolge der Quelle, Quellen vor Ableitungen
    added = []
    for pid in order:
        sdef, cdef = sd["parameters"][pid], cd["parameters"].get(pid)
        if cdef is None:
            added.append(pid)
            deps.append({"parameter": pid, "status": "fehlt", "action": "wird angelegt", "source": sdef})
        elif sdef != cdef:
            deps.append({"parameter": pid, "status": "abweichend", "action": "bleibt wie im aktuellen Stand",
                         "source": sdef, "current": cdef})
        else:
            deps.append({"parameter": pid, "status": "gleich", "action": "keine"})
    # Abgeleitete Parameter erst, wenn ihre Quellen existieren
    pending = list(added)
    while pending:
        progressed = False
        for pid in list(pending):
            e = sd["parameters"][pid].get("expr")
            if e is None or all(r in cd["parameters"] or r not in pending for r in _refs(e, set())):
                cmds.append({"op": "add_parameter", "id": pid, "parameter": sd["parameters"][pid]})
                pending.remove(pid)
                progressed = True
        if not progressed:
            raise CadError("REF_CYCLE", "Parameter der Vergleichsversion bilden einen Zyklus", ids=pending)
    exists = any(p.id == part_id for p in cur.parts)
    if exists:
        cmds.append({"op": "remove_part", "id": part_id})
    cmds.append({"op": "add_part", "part": part})
    cur_part = next((p for p in cd["parts"] if p["id"] == part_id), None)
    return {"part": part_id, "replaces": exists, "unchanged": cur_part == part, "commands": cmds, "dependencies": deps,
            "warnings": [f"Parameter '{d['parameter']}' weicht ab und bleibt wie im aktuellen Stand" for d in deps
                         if d["status"] == "abweichend"]}


def dependencies(model: Model, target: str) -> dict[str, Any]:
    """Wer hängt woran: Parameter → Parameter/Teile/Schritte/Gelenke; Teil → genutzte Parameter, Baugruppe, Bibliothek."""
    from ..core.model import collect_refs
    pdeps: dict[str, set[str]] = {}
    for pid, p in model.parameters.items():
        r: set[str] = set()
        if p.expr is not None:
            collect_refs(p.model_dump(mode="json").get("expr"), r)
        pdeps[pid] = r
    def closure(pid: str) -> set[str]:
        out, stack = set(), [pid]
        while stack:
            x = stack.pop()
            for q, rs in pdeps.items():
                if x in rs and q not in out:
                    out.add(q)
                    stack.append(q)
        return out
    feat_refs: list[tuple[str, str, set[str]]] = []
    for part in model.parts:
        for f in part.features:
            r: set[str] = set()
            collect_refs(f.model_dump(mode="json"), r)
            feat_refs.append((part.id, f.id, r))
    asm = model.assembly
    if target in model.parameters:
        down = closure(target)
        hit = {target} | down
        uses = [{"part": pid, "feature": fid, "via": sorted(r & hit)} for pid, fid, r in feat_refs if r & hit]
        joints = []
        for j in asm.joints:
            r: set[str] = set()
            collect_refs(j.model_dump(mode="json"), r)
            if r & hit:
                joints.append({"joint": j.id, "via": sorted(r & hit)})
        p = model.parameters[target]
        return {"kind": "parameter", "id": target, "locked": bool(p.locked), "depends_on": sorted(pdeps[target]),
                "derived": sorted(down), "used_by": uses, "parts": sorted({u["part"] for u in uses}), "joints": joints}
    part = model.part(target)
    used: set[str] = set()
    for pid, fid, r in feat_refs:
        if pid == target:
            used |= r
    up: set[str] = set(used)
    stack = list(used)
    while stack:
        x = stack.pop()
        for y in pdeps.get(x, ()):
            if y not in up:
                up.add(y)
                stack.append(y)
    shared = sorted({pid for pid, _, r in feat_refs if pid != target and r & used})
    return {"kind": "part", "id": target, "parameters": sorted(used), "parameters_indirect": sorted(up - used),
            "shares_parameters_with": shared,
            "instances": [i.id for i in asm.instances if i.part == target],
            "joints": [j.id for j in asm.joints if target in (j.parent, j.child)],
            "groups": [g.id for g in asm.groups if target in g.members],
            "library": part.library.model_dump() if part.library else None}
