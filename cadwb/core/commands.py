"""Typisierte Aenderungsbefehle. UI und Agenten ändern das Modell ausschließlich hierüber.

Ein Stapel wird vollständig validiert und atomar angewandt (ein Undo-Schritt).
"""
from __future__ import annotations

import copy
from typing import Annotated, Any, Literal, Union

from pydantic import BaseModel, ConfigDict, Field, StrictBool

from .errors import CadError, Issue
from .jsonio import content_hash
from .model import (ID_RE, Expr, Feature, GeoTest, Id, ManualCheck, Model, Number, Parameter, Part, Pose,
                    Requirement, Settings, collect_refs, dump_model, parse_model)
from .validate import validate_semantics

MAX_COMMANDS = 200


class _Cmd(BaseModel):
    model_config = ConfigDict(extra="forbid")


class AddParameter(_Cmd):
    op: Literal["add_parameter"]
    id: Id
    parameter: Parameter


class SetParameter(_Cmd):
    op: Literal["set_parameter"]
    id: Id
    value: Number


class SetParameterMeta(_Cmd):
    """Nur UI: Grenzen, Sperre, Bezeichnung, Art."""
    op: Literal["set_parameter_meta"]
    id: Id
    min: Number | None = None
    max: Number | None = None
    locked: StrictBool | None = None
    label: str | None = None
    kind: Literal["length", "wall", "clearance", "angle", "count", "factor"] | None = None
    clear_min: StrictBool = False
    clear_max: StrictBool = False


class RemoveParameter(_Cmd):
    op: Literal["remove_parameter"]
    id: Id


class AddPart(_Cmd):
    op: Literal["add_part"]
    part: Part


class UpdatePart(_Cmd):
    op: Literal["update_part"]
    id: Id
    label: str | None = None
    role: Literal["print", "reference"] | None = None
    color: str | None = Field(default=None, pattern=r"^#[0-9a-fA-F]{6}$")
    material_label: str | None = None
    rollback: Id | Literal[""] | None = Field(default=None, description="Rücksprung auf diesen Schritt; \"\" hebt ihn auf")
    library: dict[str, Any] | None = Field(default=None, description="Bibliotheksbezug ersetzen (Tausch)")
    fit_faces: list[dict[str, Any]] | None = Field(default=None, max_length=20, description="Passflächen ersetzen ([] = keine)")
    loads: list[dict[str, Any]] | None = Field(default=None, max_length=6, description="Lastfälle ersetzen ([] = keine)")


class TimelineBranchCmd(_Cmd):
    """A-16: Zeitachse verzweigen. create: Alternative ab Schritt `base` anlegen (Kopie der aktuellen Fortsetzung oder leer);
    switch: Zweig aktivieren (die bisherige Fortsetzung wird selbst zum Zweig); rename; remove (nur inaktive)."""
    op: Literal["timeline_branch"]
    part: Id
    action: Literal["create", "switch", "rename", "remove"]
    branch: Id | None = None
    base: Id | None = None
    label: str | None = Field(default=None, max_length=120)
    copy_tail: bool = True


class RemovePart(_Cmd):
    op: Literal["remove_part"]
    id: Id


class DuplicatePart(_Cmd):
    op: Literal["duplicate_part"]
    id: Id
    new_id: Id
    label: str | None = None
    offset: tuple[Number, Number, Number] = (0.0, 0.0, 0.0)


class AddFeature(_Cmd):
    op: Literal["add_feature"]
    part: Id
    feature: Feature


class UpdateFeature(_Cmd):
    """Felder eines Features teilweise ersetzen. 'id' und 'op' sind unveränderlich."""
    op: Literal["update_feature"]
    part: Id
    id: Id
    set: dict[str, Any]


class RemoveFeature(_Cmd):
    op: Literal["remove_feature"]
    part: Id
    id: Id


class SetAssemblyItem(_Cmd):
    """Baugruppe, Instanz, Gelenk oder Bewegung anlegen oder ersetzen (gleiche ID)."""
    op: Literal["set_assembly_item"]
    kind: Literal["group", "instance", "joint", "motion"]
    item: dict[str, Any]


class RemoveAssemblyItem(_Cmd):
    op: Literal["remove_assembly_item"]
    kind: Literal["group", "instance", "joint", "motion"]
    id: Id


class SetJointValue(_Cmd):
    """Gelenkstellung speichern (Montagelage der Kette)."""
    op: Literal["set_joint_value"]
    id: Id
    value: Expr


class SetPose(_Cmd):
    op: Literal["set_pose"]
    part: Id
    kind: Literal["assembly", "print"]
    pose: Pose | None = None


class SetSettings(_Cmd):
    """Nur UI."""
    op: Literal["set_settings"]
    settings: Settings


class SetRequirement(_Cmd):
    """Nur UI: Anforderung anlegen oder ersetzen."""
    op: Literal["set_requirement"]
    requirement: Requirement


class RemoveRequirement(_Cmd):
    op: Literal["remove_requirement"]
    id: Id


class SetManualCheck(_Cmd):
    op: Literal["set_manual_check"]
    check: ManualCheck


class SetTest(_Cmd):
    """Nur UI: ausführbare Prüfung anlegen oder ersetzen."""
    op: Literal["set_test"]
    test: GeoTest


class RemoveTest(_Cmd):
    op: Literal["remove_test"]
    id: Id


Command = Annotated[Union[AddParameter, SetParameter, SetParameterMeta, RemoveParameter, AddPart, UpdatePart,
                          RemovePart, DuplicatePart, TimelineBranchCmd, AddFeature, UpdateFeature, RemoveFeature, SetPose, SetAssemblyItem, RemoveAssemblyItem, SetJointValue,
                          SetSettings, SetRequirement, RemoveRequirement, SetManualCheck, SetTest, RemoveTest],
                    Field(discriminator="op")]

AGENT_FORBIDDEN = {"set_parameter_meta", "set_settings", "set_requirement", "remove_requirement", "set_manual_check",
                   "set_test", "remove_test"}


class Batch(BaseModel):
    model_config = ConfigDict(extra="forbid")
    base_revision: str
    summary: str = Field(max_length=500)
    commands: list[Command] = Field(min_length=1, max_length=MAX_COMMANDS)


def revision_of(model: Model) -> str:
    return "r" + content_hash(dump_model(model))[:16]


def parse_commands(raw: Any) -> list[Any]:
    from pydantic import TypeAdapter, ValidationError
    if not isinstance(raw, list):
        raise CadError("SCHEMA_INVALID", "commands muss eine Liste sein", path="commands")
    if len(raw) > MAX_COMMANDS:
        raise CadError("INPUT_TOO_LARGE", f"Höchstens {MAX_COMMANDS} Befehle je Stapel", path="commands")
    from .model import ALLOW_FORMULA_TEXT
    ta = TypeAdapter(list[Command])
    tok = ALLOW_FORMULA_TEXT.set(True)              # Formeltext in Befehlen erlaubt, im Modell nicht
    try:
        return ta.validate_python(raw)
    except ValidationError as e:
        issues = []
        for err in e.errors(include_url=False):
            loc = "commands/" + "/".join(str(x) for x in err.get("loc", ()))
            msg = err.get("msg", "").replace("Value error, ", "")
            if err.get("type") == "extra_forbidden":
                msg = f"Unbekanntes Feld '{loc.split('/')[-1]}'"
            issues.append(Issue("SCHEMA_INVALID", msg, loc))
        raise CadError.many(issues) from None
    finally:
        ALLOW_FORMULA_TEXT.reset(tok)


def parse_batch(raw: Any) -> Batch:
    from pydantic import ValidationError
    if not isinstance(raw, dict):
        raise CadError("SCHEMA_INVALID", "Vorschlag muss ein JSON-Objekt sein")
    cmds = parse_commands(raw.get("commands", None))
    rest = {k: v for k, v in raw.items() if k != "commands"}
    try:
        b = Batch.model_validate({**rest, "commands": [c.model_dump(mode="json") for c in cmds]})
    except ValidationError as e:
        issues = [Issue("SCHEMA_INVALID", err.get("msg", "") if err.get("type") != "extra_forbidden"
                        else f"Unbekanntes Feld '{err['loc'][-1]}'", "/".join(str(x) for x in err.get("loc", ())))
                  for err in e.errors(include_url=False)]
        raise CadError.many(issues) from None
    return b


def _param_users(data: dict[str, Any], pid: str) -> list[str]:
    users = []
    for qid, q in data["parameters"].items():
        refs: set[str] = set()
        collect_refs(q, refs)
        if pid in refs and qid != pid:
            users.append(f"parameters/{qid}")
    for p in data["parts"]:
        refs = set()
        collect_refs(p, refs)
        if pid in refs:
            users.append(f"parts/{p['id']}")
    for r in data.get("requirements", []):
        refs = set()
        collect_refs(r, refs)
        if pid in refs:
            users.append(f"requirements/{r['id']}")
    return users


def _find_part(data: dict[str, Any], pid: str, path: str) -> dict[str, Any]:
    for p in data["parts"]:
        if p["id"] == pid:
            return p
    raise CadError("NOT_FOUND", f"Teil '{pid}' existiert nicht", path=path, ids=[pid])


def _find_feature(part: dict[str, Any], fid: str, path: str) -> tuple[int, dict[str, Any]]:
    for i, f in enumerate(part["features"]):
        if f["id"] == fid:
            return i, f
    raise CadError("NOT_FOUND", f"Feature '{fid}' existiert nicht in Teil '{part['id']}'", path=path,
                   ids=[part["id"], fid])


def _new_feature_id(existing: set[str], base: str) -> str:
    base = base[:40]
    i = 2
    while f"{base}_{i}" in existing:
        i += 1
    return f"{base}_{i}"


def _timeline_branch(data: dict[str, Any], c: Any, path: str) -> None:
    p = _find_part(data, c.part, path)
    brs = p.setdefault("branches", [])
    ids = [f["id"] for f in p["features"]]

    def find(bid: Any) -> dict[str, Any]:
        for b in brs:
            if b["id"] == bid:
                return b
        raise CadError("NOT_FOUND", f"Zweig '{bid}' nicht gefunden", path=path, ids=[c.part, str(bid)])
    if c.action == "create":
        if c.base not in ids:
            raise CadError("NOT_FOUND", f"Schritt '{c.base}' nicht in der Zeitachse", path=path, ids=[c.part, str(c.base)])
        bid = c.branch or f"zweig{len(brs) + 1}"
        n = len(brs) + 1
        while any(b["id"] == bid for b in brs):
            n += 1
            bid = f"zweig{n}"
        tail = p["features"][ids.index(c.base) + 1:] if c.copy_tail else []
        brs.append({"id": bid, "label": c.label or f"Zweig {n}", "base": c.base, "features": [dict(f) for f in tail]})
    elif c.action == "rename":
        if c.label is None:
            raise CadError("SCHEMA_INVALID", "label fehlt", path=path)
        if c.branch is None:
            p["branch_label"] = c.label
        else:
            find(c.branch)["label"] = c.label
    elif c.action == "remove":
        b = find(c.branch)
        brs.remove(b)
    else:  # switch
        b = find(c.branch)
        k = ids.index(b["base"]) + 1 if b["base"] in ids else None
        if k is None:
            raise CadError("NOT_FOUND", f"Abzweigschritt '{b['base']}' fehlt", path=path, ids=[c.part, b["base"]])
        current = p["features"][k:]
        brs[brs.index(b)] = {"id": b["id"], "label": p.get("branch_label") or "Hauptzweig", "base": b["base"], "features": current}
        p["features"] = p["features"][:k] + b.get("features", [])
        p["branch_label"] = b["label"]
        if p.get("rollback") and p["rollback"] not in [f["id"] for f in p["features"]]:
            p.pop("rollback")
    if not brs:
        p.pop("branches", None)


def apply_commands(model: Model, commands: list[Any], origin: Literal["user", "agent"] = "user") -> Model:
    """Wendet einen Stapel an. Liefert ein neues, semantisch gültiges Modell oder wirft CadError."""
    data = copy.deepcopy(dump_model(model))
    data.setdefault("requirements", [])
    data.setdefault("manual_checks", [])
    for idx, c in enumerate(commands):
        path = f"commands/{idx}"
        op = c.op
        if origin == "agent" and op in AGENT_FORBIDDEN:
            raise CadError("FORBIDDEN_FOR_AGENT", f"Befehl '{op}' ist nur in der Oberfläche erlaubt", path=path,
                           hint="Grenzen, Sperren, Anforderungen und Einstellungen ändert nur der Benutzer")
        params = data["parameters"]
        if op == "add_parameter":
            if c.id in params:
                raise CadError("ID_EXISTS", f"Parameter '{c.id}' existiert bereits", path=path, ids=[c.id],
                               hint="set_parameter verwenden")
            params[c.id] = c.parameter.model_dump(mode="json", exclude_defaults=True)
        elif op == "set_parameter":
            p = params.get(c.id)
            if p is None:
                raise CadError("NOT_FOUND", f"Parameter '{c.id}' existiert nicht", path=path, ids=[c.id])
            if "expr" in p:
                raise CadError("READ_ONLY", f"'{c.id}' ist abgeleitet und nur lesbar", path=path, ids=[c.id],
                               hint="Die zugrunde liegenden Parameter ändern")
            if p.get("locked") and origin == "agent":
                raise CadError("LOCKED", f"Parameter '{c.id}' ist gesperrt", path=path, ids=[c.id],
                               hint="Nur der Benutzer kann die Sperre in der Oberfläche aufheben")
            if p.get("locked"):
                raise CadError("LOCKED", f"Parameter '{c.id}' ist gesperrt. Erst in den Eigenschaften entsperren.",
                               path=path, ids=[c.id])
            mn, mx = p.get("min"), p.get("max")
            if (mn is not None and c.value < mn) or (mx is not None and c.value > mx):
                raise CadError("OUT_OF_RANGE", f"{c.id} = {c.value:g} liegt außerhalb [{mn}, {mx}]", path=path,
                               ids=[c.id])
            p["value"] = c.value
        elif op == "set_parameter_meta":
            p = params.get(c.id)
            if p is None:
                raise CadError("NOT_FOUND", f"Parameter '{c.id}' existiert nicht", path=path, ids=[c.id])
            for k in ("min", "max", "locked", "label", "kind"):
                v = getattr(c, k)
                if v is not None:
                    p[k] = v
            if c.clear_min:
                p.pop("min", None)
            if c.clear_max:
                p.pop("max", None)
        elif op == "remove_parameter":
            if c.id not in params:
                raise CadError("NOT_FOUND", f"Parameter '{c.id}' existiert nicht", path=path, ids=[c.id])
            if params[c.id].get("locked") and origin == "agent":
                raise CadError("LOCKED", f"Parameter '{c.id}' ist gesperrt", path=path, ids=[c.id])
            users = _param_users(data, c.id)
            if users:
                raise CadError("HAS_DEPENDENTS", f"Parameter '{c.id}' wird noch verwendet", path=path,
                               ids=[c.id] + users, hint="Verwendungen zuerst entfernen: " + ", ".join(users))
            del params[c.id]
        elif op == "add_part":
            if any(p["id"] == c.part.id for p in data["parts"]):
                raise CadError("ID_EXISTS", f"Teil '{c.part.id}' existiert bereits", path=path, ids=[c.part.id])
            data["parts"].append(c.part.model_dump(mode="json", exclude_defaults=True) | {
                "id": c.part.id, "label": c.part.label,
                "features": [f.model_dump(mode="json", exclude_defaults=True) | {"op": f.op, "id": f.id}
                             for f in c.part.features]})
        elif op == "update_part":
            p = _find_part(data, c.id, path)
            for k in ("label", "role", "color", "material_label"):
                v = getattr(c, k)
                if v is not None:
                    p[k] = v
            if c.library is not None:
                from .model import LibraryRef
                try:
                    p["library"] = LibraryRef.model_validate(c.library).model_dump(mode="json", exclude_defaults=True)
                except Exception as e:  # noqa: BLE001
                    raise CadError("SCHEMA_INVALID", f"Bibliotheksbezug ungültig: {e}", path=path) from None
            if c.fit_faces is not None:
                from .model import FaceSelector
                try:
                    ff = [FaceSelector.model_validate(x).model_dump(mode="json") for x in c.fit_faces]
                except Exception as e:  # noqa: BLE001
                    raise CadError("SCHEMA_INVALID", f"Passfläche ungültig: {e}", path=path) from None
                if ff:
                    p["fit_faces"] = ff
                else:
                    p.pop("fit_faces", None)
            if c.loads is not None:
                from .model import Load
                try:
                    ld = [Load.model_validate(x).model_dump(mode="json", exclude_defaults=True) | {"axis": x.get("axis")} for x in c.loads]
                except Exception as e:  # noqa: BLE001
                    raise CadError("SCHEMA_INVALID", f"Lastfall ungültig: {e}", path=path) from None
                if ld:
                    p["loads"] = ld
                else:
                    p.pop("loads", None)
            if c.rollback == "":
                p.pop("rollback", None)
            elif c.rollback is not None:
                p["rollback"] = c.rollback
        elif op == "timeline_branch":
            _timeline_branch(data, c, path)
        elif op == "remove_part":
            p = _find_part(data, c.id, path)
            users = _assembly_users(data, c.id)
            if users:
                raise CadError("HAS_DEPENDENTS", f"Teil '{c.id}' wird in der Baugruppe verwendet: {', '.join(users)}",
                               path=path, ids=[c.id] + users, hint="Zuerst Gelenke, Instanzen und Gruppenmitgliedschaft entfernen")
            data["parts"].remove(p)
        elif op == "duplicate_part":
            src = _find_part(data, c.id, path)
            if any(p["id"] == c.new_id for p in data["parts"]):
                raise CadError("ID_EXISTS", f"Teil '{c.new_id}' existiert bereits", path=path, ids=[c.new_id])
            dup = copy.deepcopy(src)
            dup["id"] = c.new_id
            dup["label"] = c.label or f"{src['label']} (Kopie)"
            # Feature-IDs sind je Teil eindeutig; die Kopie bekommt eigene, stabile IDs
            dup["features"] = [dict(f, id=f"{f['id']}") for f in dup["features"]]
            if any(c.offset):
                pose = dup.get("assembly_pose") or {}
                t = pose.get("translation", [0, 0, 0])
                pose["translation"] = [{"add": [t[i], c.offset[i]]} if c.offset[i] else t[i] for i in range(3)]
                dup["assembly_pose"] = pose
            data["parts"].append(dup)
        elif op == "add_feature":
            p = _find_part(data, c.part, path)
            if any(f["id"] == c.feature.id for f in p["features"]):
                raise CadError("ID_EXISTS", f"Feature '{c.feature.id}' existiert bereits in '{c.part}'", path=path,
                               ids=[c.part, c.feature.id])
            from .model import START_OPS
            if c.feature.op in START_OPS:
                raise CadError("SCHEMA_INVALID", "Startkörper nur über add_part. Für Vereinigung add_box/add_cylinder/"
                               "add_extrude/add_revolve/add_sweep/add_loft",
                               path=path)
            p["features"].append(c.feature.model_dump(mode="json", exclude_defaults=True) | {"op": c.feature.op, "id": c.feature.id})
        elif op == "update_feature":
            p = _find_part(data, c.part, path)
            i, f = _find_feature(p, c.id, path)
            for k, v in c.set.items():
                if k in ("id", "op"):
                    raise CadError("SCHEMA_INVALID", f"'{k}' eines Features ist unveränderlich", path=f"{path}/set/{k}")
                if v is None:
                    f.pop(k, None)
                else:
                    f[k] = v
        elif op == "remove_feature":
            p = _find_part(data, c.part, path)
            i, f = _find_feature(p, c.id, path)
            if i == 0 and len(p["features"]) > 1:
                raise CadError("HAS_DEPENDENTS", "Startkörper kann nicht gelöscht werden, solange weitere Schritte folgen",
                               path=path, ids=[c.part] + [x["id"] for x in p["features"][1:]])
            if i == 0:
                raise CadError("HAS_DEPENDENTS", "Letzter Schritt eines Teils: Teil statt Feature entfernen", path=path,
                               ids=[c.part])
            users = [x["id"] for x in p["features"] if c.id in (x.get("features") or [])]
            if users:
                raise CadError("HAS_DEPENDENTS", f"Schritt '{c.id}' wird von Muster/Spiegeln verwendet: {', '.join(users)}",
                               path=path, ids=[c.part, c.id] + users, hint="Zuerst den abhängigen Schritt anpassen oder löschen")
            p["features"].pop(i)
            if p.get("rollback") == c.id:
                p.pop("rollback")
        elif op in ("set_assembly_item", "remove_assembly_item", "set_joint_value"):
            _assembly_cmd(data, c, path)
        elif op == "set_pose":
            p = _find_part(data, c.part, path)
            key = "assembly_pose" if c.kind == "assembly" else "print_pose"
            if c.pose is None:
                p.pop(key, None)
            else:
                p[key] = c.pose.model_dump(mode="json")
        elif op == "set_settings":
            data["settings"] = c.settings.model_dump(mode="json", exclude_none=True)
        elif op == "set_requirement":
            reqs = data["requirements"]
            d = c.requirement.model_dump(mode="json", exclude_defaults=True) | {"id": c.requirement.id}
            for i, r in enumerate(reqs):
                if r["id"] == c.requirement.id:
                    reqs[i] = d
                    break
            else:
                reqs.append(d)
        elif op == "remove_requirement":
            reqs = data["requirements"]
            if not any(r["id"] == c.id for r in reqs):
                raise CadError("NOT_FOUND", f"Anforderung '{c.id}' existiert nicht", path=path)
            data["requirements"] = [r for r in reqs if r["id"] != c.id]
        elif op == "set_test":
            ts = data.setdefault("tests", [])
            d = c.test.model_dump(mode="json", exclude_defaults=True) | {"id": c.test.id, "label": c.test.label, "type": c.test.type}
            for i, t in enumerate(ts):
                if t["id"] == c.test.id:
                    ts[i] = d
                    break
            else:
                ts.append(d)
        elif op == "remove_test":
            ts = data.get("tests", [])
            if not any(t["id"] == c.id for t in ts):
                raise CadError("NOT_FOUND", f"Prüfung '{c.id}' existiert nicht", path=path)
            data["tests"] = [t for t in ts if t["id"] != c.id]
        elif op == "set_manual_check":
            mc = data["manual_checks"]
            d = c.check.model_dump(mode="json")
            data["manual_checks"] = [x for x in mc if x["id"] != c.check.id] + [d]
        else:  # pragma: no cover
            raise CadError("SCHEMA_INVALID", f"Unbekannter Befehl {op}", path=path)

    new = parse_model(data)
    if origin == "agent":
        _check_agent_invariants(model, new)
    validate_semantics(new)
    return new


def _check_agent_invariants(old: Model, new: Model) -> None:
    """Sperren, Grenzen und Anforderungen bleiben bei Agentenvorschlägen unverändert."""
    for pid, p in old.parameters.items():
        q = new.parameters.get(pid)
        if q is None:
            continue
        if p.locked and q.model_dump() != p.model_dump():
            raise CadError("LOCKED", f"Gesperrter Parameter '{pid}' darf nicht geändert werden", ids=[pid])
        if (p.min, p.max, p.locked, p.kind) != (q.min, q.max, q.locked, q.kind):
            raise CadError("FORBIDDEN_FOR_AGENT", f"Grenzen oder Sperre von '{pid}' darf ein Agent nicht ändern", ids=[pid])
    if [r.model_dump() for r in old.requirements] != [r.model_dump() for r in new.requirements]:
        raise CadError("FORBIDDEN_FOR_AGENT", "Anforderungen darf ein Agent nicht ändern")
    if [t.model_dump() for t in old.tests] != [t.model_dump() for t in new.tests]:
        raise CadError("FORBIDDEN_FOR_AGENT", "Prüfungen darf ein Agent nicht ändern")
    if old.settings.model_dump() != new.settings.model_dump():
        raise CadError("FORBIDDEN_FOR_AGENT", "Einstellungen darf ein Agent nicht ändern")


def is_valid_id(s: str) -> bool:
    return bool(ID_RE.match(s))


_ASM_LIST = {"group": "groups", "instance": "instances", "joint": "joints", "motion": "motions"}


def _assembly_users(data: dict[str, Any], xid: str) -> list[str]:
    a = data.get("assembly") or {}
    out = []
    for i in a.get("instances", []):
        if i.get("part") == xid:
            out.append(i["id"])
    for g in a.get("groups", []):
        if xid in g.get("members", []):
            out.append(g["id"])
    for j in a.get("joints", []):
        if xid in (j.get("parent"), j.get("child")):
            out.append(j["id"])
    for m in a.get("motions", []):
        if m.get("joint") == xid or any(xid in pr for pr in m.get("pairs") or []):
            out.append(m["id"])
    for j in a.get("joints", []):
        if (j.get("coupled") or {}).get("joint") == xid:
            out.append(j["id"])
    return out


def _assembly_cmd(data: dict[str, Any], c: Any, path: str) -> None:
    from .model import Group, Instance, Joint, Motion
    a = data.setdefault("assembly", {})
    if c.op == "set_joint_value":
        js = a.get("joints", [])
        j = next((x for x in js if x["id"] == c.id), None)
        if j is None:
            raise CadError("NOT_FOUND", f"Gelenk '{c.id}' existiert nicht", path=path, ids=[c.id])
        if j.get("type") == "fixed" or j.get("coupled"):
            raise CadError("NOT_DRIVABLE", f"Gelenk '{c.id}' ist starr oder gekoppelt", path=path, ids=[c.id])
        if c.value == 0:
            j.pop("value", None)
        else:
            j["value"] = c.value
        return
    lst = a.setdefault(_ASM_LIST[c.kind], [])
    if c.op == "remove_assembly_item":
        i = next((k for k, x in enumerate(lst) if x["id"] == c.id), None)
        if i is None:
            raise CadError("NOT_FOUND", f"'{c.id}' existiert nicht", path=path, ids=[c.id])
        users = [u for u in _assembly_users(data, c.id) if u != c.id]
        if users:
            raise CadError("HAS_DEPENDENTS", f"'{c.id}' wird verwendet von: {', '.join(users)}", path=path, ids=[c.id] + users)
        lst.pop(i)
        return
    cls = {"group": Group, "instance": Instance, "joint": Joint, "motion": Motion}[c.kind]
    try:
        obj = cls.model_validate(c.item)
    except Exception as e:  # pydantic ValidationError
        raise CadError("SCHEMA_INVALID", f"Ungültige Angaben für {c.kind}: {e}", path=path + "/item") from None
    d = obj.model_dump(mode="json", exclude_defaults=True) | {"id": obj.id}
    for k in ("type", "child", "joint", "start", "end", "part", "label"):
        if hasattr(obj, k) and getattr(obj, k) is not None and k in cls.model_fields and cls.model_fields[k].is_required():
            d[k] = getattr(obj, k)
    i = next((k for k, x in enumerate(lst) if x["id"] == obj.id), None)
    if i is None:
        lst.append(d)
    else:
        lst[i] = d
