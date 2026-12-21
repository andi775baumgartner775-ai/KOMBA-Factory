"""Local, versioned CAD templates and user-reported print observations."""

import json
import sqlite3
from contextlib import closing, contextmanager
from copy import deepcopy
from time import perf_counter
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, ValidationError

from ..core.commands import apply_commands, parse_commands, revision_of
from ..core.errors import CadError
from ..core.library import recipes
from ..core.hardware import hardware
from ..core.mechanisms import sample_poses
from ..core.model import Id, Number, dump_model, parse_model
from ..core.templates import add
from ..core.validate import evaluate_requirements, validate_semantics
from .paths import state_dir


class Inputs(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True, str_strip_whitespace=True)
    base_revision: str


class Generate(Inputs):
    key: Id
    recipe: dict | None = None
    prefix: str = Field(pattern=r"^[a-z][a-z0-9_]{0,11}$")
    values: dict[Id, Number] = Field(default_factory=dict)
    offset: list[Number] = Field(default_factory=lambda: [0, 0, 0], min_length=3, max_length=3)
    propose: bool = False


class Capture(Inputs):
    label: str = Field(min_length=1, max_length=80)
    note: str = Field(max_length=1000, default="")
    outcome: Literal["digital", "pass", "fail"] = "digital"
    material: str = Field(default="", max_length=60)
    printer: str = Field(default="", max_length=100)
    nozzle: Number | None = None
    layer: Number | None = None
    cycles: int = Field(default=0, ge=0, le=100000000)
    evidence: str = Field(default="", max_length=500)


class Compare(Inputs):
    parameter: Id
    values: list[Number] = Field(min_length=2, max_length=12)
    propose: bool = False


@contextmanager
def database():
    try:
        with closing(sqlite3.connect(state_dir() / "library.sqlite3")) as db, db:
            db.executescript("""
            CREATE TABLE IF NOT EXISTS templates(
              id TEXT PRIMARY KEY, label TEXT NOT NULL, model TEXT NOT NULL);
            CREATE TABLE IF NOT EXISTS observations(
              id INTEGER PRIMARY KEY, template TEXT NOT NULL, created TEXT DEFAULT CURRENT_TIMESTAMP,
              payload TEXT NOT NULL);
            CREATE INDEX IF NOT EXISTS by_template ON observations(template);
            """)
            yield db
    except (sqlite3.Error, OSError, json.JSONDecodeError) as exc:
        raise CadError("WRITE_FAILED", f"Lokale Bibliothek nicht verfügbar: {exc}") from None


def catalog(query="", key=None, kind="", compact=False):
    if kind not in ("", "mechanism", "part", "reference"):
        raise CadError("SCHEMA_INVALID", "Typ muss mechanism, part oder reference sein")
    items = recipes()
    if not key or key.startswith("ref_"):
        items.update({k: dict(v) for k, v in hardware().items() if not key or k == key})
    with database() as db:
        for uid, label, model in db.execute(
            "SELECT id,label,model FROM templates WHERE ? IS NULL OR id=?", (key, key)
        ):
            trials = [
                dict(json.loads(row), created=date)
                for row, date in db.execute(
                    "SELECT payload,created FROM observations WHERE template=? ORDER BY id DESC", (uid,)
                )
            ]
            items[uid] = {
                "id": uid,
                "label": label,
                "group": "Eigene Vorlagen",
                "version": 1,
                "note": trials[0]["note"],
                "motion": None,
                "model": json.loads(model),
                "trials": trials,
            }
    if key is not None and key not in items:
        raise CadError("NOT_FOUND", "Unbekannte Vorlage")
    found = []
    for item in items.values():
        if key and item["id"] != key:
            continue
        item["kind"] = (
            "reference" if item["id"].startswith("ref_") else ("mechanism" if item["motion"] else "part")
        )
        if kind and kind != item["kind"]:
            continue
        model = item["model"]
        item["source_checks"] = [c["label"] for c in model.get("requirements", [])] + [
            c["text"] for c in model.get("manual_checks", [])
        ]
        item["parameters"] = {k: v for k, v in model["parameters"].items() if "value" in v and not v.get("locked")}
        item["parts"] = [p["label"] for p in model["parts"]]
        trials = item.get("trials", [])
        item["passed"] = sum(t["outcome"] == "pass" for t in trials)
        item["failed"] = sum(t["outcome"] == "fail" for t in trials)
        if query:
            text = " ".join(
                str(item.get(k, "")) for k in ("id", "label", "parts", "group", "note", "trials")
            ).casefold()
            if not all(token in text for token in query.casefold().split()):
                continue
        if key is None:
            del item["model"]
        if compact:
            item = {k: item[k] for k in ("id", "kind", "group", "label", "passed", "failed")}
        found.append(item)
    return sorted(found, key=lambda i: (bool(i["failed"]), -i["passed"], i["label"]))


def capture(p, req):
    data = dump_model(p.require_model())
    if not any(t.get("role", "print") == "print" for t in data["parts"]):
        raise CadError("CHECK_FAILED", "Keine Druckteile vorhanden")
    if req.outcome != "digital" and not (
        req.material
        and req.printer
        and req.note
        and req.evidence
        and req.nozzle
        and req.layer
        and 0 < req.layer <= req.nozzle <= 5
    ):
        raise CadError(
            "SCHEMA_INVALID", "Drucker, Material, Düse, Schichthöhe, Beobachtung und Nachweis erforderlich"
        )
    p._verify_geometry(p.require_model())
    uid = "local_" + p.revision
    with database() as db:
        db.execute("INSERT OR IGNORE INTO templates VALUES(?,?,?)", (uid, req.label, json.dumps(data)))
        db.execute("INSERT INTO observations(template,payload) VALUES(?,?)", (uid, req.model_dump_json()))
    return {"id": uid}


def batch_for(item, req):
    model = deepcopy(item["model"])
    if req.values.keys() - item["parameters"].keys():
        raise CadError("SCHEMA_INVALID", "Unbekannter oder gesperrter Parameter")
    for key, value in req.values.items():
        model["parameters"][key]["value"] = value
    parsed = parse_model(model)
    checks = evaluate_requirements(parsed, validate_semantics(parsed))
    for check in checks:
        if check.get("hard") and check["status"] != "pass":
            raise CadError("CHECK_FAILED", check["message"])
    prefix = req.prefix + "_"

    def rename(data):
        if isinstance(data, dict):
            if set(data) == {"ref"}:
                return {"ref": prefix + data["ref"]}
            return {k: rename(v) for k, v in data.items()}
        if isinstance(data, (list, tuple)):
            return [rename(v) for v in data]
        return data

    commands = [
        {"op": "add_parameter", "id": prefix + k, "parameter": rename(v)} for k, v in model["parameters"].items()
    ]
    for part in rename(model["parts"]):
        part["id"] = prefix + part["id"]
        if any(req.offset):
            pose = part.setdefault("assembly_pose", {})
            pose["translation"] = [add(a, b) for a, b in zip(pose.get("translation", [0, 0, 0]), req.offset)]
        commands.append({"op": "add_part", "part": part})
    return {
        "base_revision": req.base_revision,
        "summary": f"{item['label']} ({item['id']} v{item['version']})",
        "commands": commands,
    }


def evaluate(p, commands):
    model = apply_commands(p.require_model(), parse_commands(commands), "agent")
    data = dump_model(model)
    report = p.engine.call("report", model_data=data)
    problems = [c for c in report["checks"] if c["status"] in ("error", "fail", "warn")]
    if report["blocking"] or any(c["status"] in ("error", "fail") for c in problems):
        raise CadError(
            "CHECK_FAILED", " · ".join(c["message"] or c["id"] for c in problems) or "Prüfung blockiert"
        )
    metrics = p.engine.call("metrics", model_data=data)["parts"]
    volume = sum(metrics[t.id]["metrics"]["volume"] for t in model.parts if t.role == "print")
    return data, {
        "revision": revision_of(model),
        "volume_mm3": round(volume, 4),
        "summary": report["summary"],
        "warnings": problems,
    }


def generate(p, req):
    if req.key == "custom":
        # Agents can develop reusable tools as data. They cannot install code
        # or write to the user's library through this operation.
        model = parse_model(req.recipe)
        if not model.parts:
            raise CadError("SCHEMA_INVALID", "Eigene Vorlage braucht mindestens ein Teil")
        data = dump_model(model)
        item = {
            "id": "custom_" + revision_of(model),
            "version": 1,
            "model": data,
            "label": "Eigene Vorlage",
            "motion": None,
            "parameters": {k: v for k, v in data["parameters"].items() if "value" in v and not v.get("locked")},
            "source_checks": [c.label for c in model.requirements] + [c.text for c in model.manual_checks],
        }
    else:
        if req.recipe is not None:
            raise CadError("SCHEMA_INVALID", "Eigene Vorlagen brauchen key=custom")
        item = catalog(key=req.key)[0]
    batch = batch_for(item, req)
    data, result = evaluate(p, batch["commands"])
    motion = item["motion"]
    if motion:
        inserted = data["parts"][len(p.require_model().parts) :]
        result["samples"] = []
        for i in range(1, 9):
            amount = motion["end"] * i / 8
            for index, pose in sample_poses(motion, amount, req.offset).items():
                inserted[index]["assembly_pose"] = pose
            report = p.engine.call("report", model_data=data)
            if report["blocking"] or any(
                c["status"] != "pass" for c in report["checks"] if c["id"].startswith("collision.")
            ):
                raise CadError(
                    "CHECK_FAILED", f"Bewegungsprüfung fehlgeschlagen bei {motion['axis']} = {amount:g}"
                )
            result["samples"].append(amount)
    result["source_checks"] = item["source_checks"]
    result["validation"] = "V2" if motion else "V1"
    result["batch"] = batch
    if req.propose:
        result["proposal"] = p.create_proposal(batch)["id"]
    return result


def compare(p, req):
    trials = []
    if len(set(req.values)) < 2:
        raise CadError("SCHEMA_INVALID", "Mindestens zwei verschiedene Werte angeben")
    for value in dict.fromkeys(req.values):
        commands = [{"op": "set_parameter", "id": req.parameter, "value": value}]
        start = perf_counter()
        try:
            data, result = evaluate(p, commands)
            if any(part.get("role", "print") == "print" for part in data["parts"]):
                analysis = p.engine.call("analysis", model_data=data, timeout=120)
                result["thin_parts"] = [key for key, v in analysis["parts"].items() if v["below_limit"]]
                result["overhang_mm2"] = round(
                    sum(v["current"]["overhang_mm2"] for v in analysis["parts"].values()), 3
                )
                for key in result["thin_parts"]:
                    result["warnings"].append({"id": "sample." + key, "message": key + " unter Mindestwandstärke"})
        except CadError as exc:
            result = {"errors": exc.to_list()}
        trials.append(dict(value=value, ms=round(1000 * (perf_counter() - start)), **result))
    good = [t for t in trials if "errors" not in t and not t.get("thin_parts")]
    best = min(good, key=lambda t: (len(t["warnings"]), t["volume_mm3"]), default=None)
    result = {"trials": trials, "best": best, "criterion": "Zuerst weniger Warnungen, dann kleineres Druckvolumen"}
    if req.propose and best and best["revision"] != p.revision:
        result["proposal"] = p.create_proposal(
            {
                "base_revision": p.revision,
                "summary": result["criterion"],
                "commands": [{"op": "set_parameter", "id": req.parameter, "value": best["value"]}],
            }
        )["id"]
    return result


def run(p, action, raw):
    schema, fn = {"generate": (Generate, generate), "capture": (Capture, capture), "compare": (Compare, compare)}[
        action
    ]
    try:
        req = schema.model_validate(raw)
    except ValidationError as exc:
        raise CadError("SCHEMA_INVALID", str(exc)) from None
    with p._mutex:
        p._check_disk_unchanged()
        if p.revision != req.base_revision:
            raise CadError("REVISION_CONFLICT", "Projektstand hat sich geändert")
        return fn(p, req)


class Preview(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    key: Id
    values: dict[Id, Number] = Field(default_factory=dict)


def preview(engine, raw):
    """Build the isolated template once. Playback never calls the kernel."""
    try:
        req = Preview.model_validate(raw)
    except ValidationError as exc:
        raise CadError("SCHEMA_INVALID", str(exc)) from None
    item = catalog(key=req.key)[0]
    if req.values.keys() - item["parameters"].keys():
        raise CadError("SCHEMA_INVALID", "Unbekannter oder gesperrter Parameter")
    data = deepcopy(item["model"])
    for key, value in req.values.items():
        data["parameters"][key]["value"] = value
    model = parse_model(data)
    validate_semantics(model)
    result = engine.call("build", model_data=dump_model(model), quality="normal", mesh=True)
    if result["errors"]:
        raise CadError.from_dicts(result["errors"])
    motion = item["motion"]
    frames = []
    if motion:
        for i in range(121):
            poses = sample_poses(motion, motion["end"] * i / 120, [0, 0, 0])
            frames.append({model.parts[j].id: pose for j, pose in poses.items()})
    return {"frames": frames, "parts": {
        p.id: {"mesh": result["parts"][p.id]["mesh"], "matrix": result["parts"][p.id]["matrices"]["assembly"]}
        for p in model.parts
    }}
