"""Strikte Datentypen fuer model.json (Schema-Version 1).

Einheiten: mm und Grad. Rechtshaendiges Koordinatensystem, Z nach oben.
Box: Ursprung ist die Ecke mit minimalen Koordinaten.
Zylinder: Ursprung ist der Mittelpunkt der unteren Kreisflaeche, er waechst entlang +Achse.
"""
from __future__ import annotations

import math
import re
from typing import Annotated, Any, Literal, Union

from pydantic import (BaseModel, BeforeValidator, ConfigDict, Field, StrictBool, StrictInt,
                      WithJsonSchema, field_validator, model_validator)

from .errors import CadError, Issue

SCHEMA_VERSION = 1
ID_RE = re.compile(r"^[a-z][a-z0-9_]{0,47}$")
MAX_EXPR_DEPTH = 16
MAX_PARTS = 100
MAX_FEATURES = 200
MAX_PARAMETERS = 500

EXPR_OPS = ("add", "sub", "mul", "div")


class Strict(BaseModel):
    model_config = ConfigDict(extra="forbid")


def _validate_number(v: Any) -> float:
    if isinstance(v, bool) or not isinstance(v, (int, float)):
        raise ValueError("Zahl erwartet")
    if not math.isfinite(v):
        raise ValueError("Zahl muss endlich sein")
    return float(v)


def validate_expr(v: Any, depth: int = 0) -> Any:
    """Ausdruck als Datenbaum: Zahl, {"ref": id} oder {"add"|"sub"|"mul"|"div": [a, b]}."""
    if depth > MAX_EXPR_DEPTH:
        raise ValueError(f"EXPR_TOO_DEEP: Ausdruck tiefer als {MAX_EXPR_DEPTH} Ebenen")
    if isinstance(v, bool):
        raise ValueError("Wahrheitswert ist keine Laenge")
    if isinstance(v, (int, float)):
        return _validate_number(v)
    if isinstance(v, dict):
        if len(v) != 1:
            raise ValueError("Ausdruck muss genau einen Schluessel haben (ref, add, sub, mul, div)")
        (k, arg), = v.items()
        if k == "ref":
            if not isinstance(arg, str) or not ID_RE.match(arg):
                raise ValueError("ref erwartet eine Parameter-ID")
            return {"ref": arg}
        if k in EXPR_OPS:
            if not isinstance(arg, list) or len(arg) != 2:
                raise ValueError(f"{k} erwartet genau zwei Operanden")
            return {k: [validate_expr(arg[0], depth + 1), validate_expr(arg[1], depth + 1)]}
        raise ValueError(f"Unbekannter Ausdrucksoperator '{k}'. Erlaubt: ref, add, sub, mul, div")
    raise ValueError("Zahl oder Ausdruck erwartet")


EXPR_JSON_SCHEMA = {"x-cadwb-expr": True}
EXPR_DEF = {
    "description": "Zahl, Parameterreferenz oder binaerer Rechenausdruck (add, sub, mul, div)",
    "anyOf": [
        {"type": "number"},
        {"type": "object", "properties": {"ref": {"type": "string", "pattern": ID_RE.pattern}},
         "required": ["ref"], "additionalProperties": False},
        *[{"type": "object", "properties": {op: {"type": "array", "items": {"$ref": "#/$defs/Expr"},
                                                  "minItems": 2, "maxItems": 2}},
           "required": [op], "additionalProperties": False} for op in EXPR_OPS],
    ],
}

Expr = Annotated[Any, BeforeValidator(validate_expr), WithJsonSchema(EXPR_JSON_SCHEMA)]
Number = Annotated[float, BeforeValidator(_validate_number), WithJsonSchema({"type": "number"})]
Vec3 = tuple[Expr, Expr, Expr]
Id = Annotated[str, Field(pattern=ID_RE.pattern)]
Axis = Literal["X", "Y", "Z"]
Direction = Literal["+X", "-X", "+Y", "-Y", "+Z", "-Z"]


class Parameter(Strict):
    value: Number | None = None
    expr: Expr | None = Field(default=None, description="Abgeleiteter Parameter (nur lesbar)")
    min: Number | None = None
    max: Number | None = None
    locked: StrictBool = False
    kind: Literal["length", "wall", "clearance", "angle", "count", "factor"] = "length"
    label: str | None = Field(default=None, max_length=120)

    @model_validator(mode="after")
    def _check(self) -> "Parameter":
        if (self.value is None) == (self.expr is None):
            raise ValueError("Parameter braucht genau eines von 'value' oder 'expr'")
        if self.min is not None and self.max is not None and self.min > self.max:
            raise ValueError("min ist groesser als max")
        if self.value is not None:
            if self.min is not None and self.value < self.min:
                raise ValueError(f"OUT_OF_RANGE: Wert {self.value} unter Minimum {self.min}")
            if self.max is not None and self.value > self.max:
                raise ValueError(f"OUT_OF_RANGE: Wert {self.value} ueber Maximum {self.max}")
        return self


class Pose(Strict):
    rotation: tuple[Number, Number, Number] = (0.0, 0.0, 0.0)
    translation: Vec3 = (0.0, 0.0, 0.0)


class _FeatureBase(Strict):
    id: Id
    label: str | None = Field(default=None, max_length=120)


class BoxFeature(_FeatureBase):
    op: Literal["box", "add_box", "cut_box"]
    size: Vec3
    at: Vec3 = (0.0, 0.0, 0.0)


class CylinderFeature(_FeatureBase):
    op: Literal["cylinder", "add_cylinder", "cut_cylinder"]
    diameter: Expr
    height: Expr
    at: Vec3 = (0.0, 0.0, 0.0)
    axis: Axis = "Z"


class HoleFeature(_FeatureBase):
    op: Literal["hole"]
    diameter: Expr
    at: Vec3 = Field(description="Startpunkt auf der Bohrachse. Bei durchgehender Bohrung zaehlen nur die Koordinaten quer zur Achse.")
    direction: Direction = "-Z"
    depth: Expr | None = None
    through: StrictBool = False

    @model_validator(mode="after")
    def _check(self) -> "HoleFeature":
        if self.through == (self.depth is not None):
            raise ValueError("Bohrung ist entweder 'through': true oder hat eine 'depth'")
        return self


AtValue = Union[Literal["min", "max"], Expr]


class EdgeSelector(Strict):
    """Selektor am Koerper unmittelbar vor der Operation.

    Beispiel: gerade Kante parallel Z bei X-Minimum und Y-Minimum, genau ein Treffer.
    'at' bezieht sich auf die Bounding-Box des Koerpers vor der Operation ("min"/"max")
    oder auf eine Koordinate in mm.
    """
    type: Literal["line"] = "line"
    parallel: Axis
    at: dict[Literal["x", "y", "z"], AtValue] = Field(default_factory=dict)
    count: StrictInt = Field(default=1, ge=1, le=64)

    @model_validator(mode="after")
    def _check(self) -> "EdgeSelector":
        if self.parallel.lower() in self.at:
            raise ValueError("Lagekriterium entlang der Kantenrichtung ist nicht erlaubt")
        return self


class EdgeFeature(_FeatureBase):
    op: Literal["fillet", "chamfer"]
    size: Expr
    edges: EdgeSelector


class ImportFeature(_FeatureBase):
    op: Literal["step", "stl"]
    data: str = Field(min_length=8, max_length=1400000)
    solid: StrictInt | None = Field(default=None, ge=0)
    at: Vec3 = (0.0, 0.0, 0.0)


class ProfileFeature(_FeatureBase):
    """Geschlossenes XY-Profil oder radialer Querschnitt (Radius, Z) um die Z-Achse."""
    op: Literal["prism", "add_prism", "cut_prism", "revolve", "add_revolve", "cut_revolve"]
    points: list[tuple[Expr, Expr]] = Field(min_length=3, max_length=512)
    height: Expr | None = None
    at: Vec3 = (0.0, 0.0, 0.0)

    @model_validator(mode="after")
    def check_height(self) -> "ProfileFeature":
        if self.op.endswith("prism") != (self.height is not None):
            raise ValueError("Nur Extrusionen benötigen eine Höhe")
        return self


class SphereFeature(_FeatureBase):
    op: Literal["sphere", "add_sphere", "cut_sphere"]
    diameter: Expr
    at: Vec3 = (0.0, 0.0, 0.0)


START_OPS = {"box", "cylinder", "prism", "revolve", "sphere", "step", "stl"}
Feature = Annotated[Union[BoxFeature, CylinderFeature, HoleFeature, EdgeFeature, ProfileFeature, SphereFeature, ImportFeature], Field(discriminator="op")]


class Part(Strict):
    id: Id
    label: str = Field(max_length=120)
    role: Literal["print", "reference"] = "print"
    color: str | None = Field(default=None, pattern=r"^#[0-9a-fA-F]{6}$")
    material_label: str | None = Field(default=None, max_length=60)
    assembly_pose: Pose | None = None
    print_pose: Pose | None = None
    features: list[Feature] = Field(min_length=1, max_length=MAX_FEATURES)

    @model_validator(mode="after")
    def _check(self) -> "Part":
        if self.features[0].op not in START_OPS:
            raise ValueError("Erstes Feature muss ein Startkoerper sein")
        seen = set()
        for i, f in enumerate(self.features):
            if i > 0 and f.op in START_OPS:
                raise ValueError(f"Feature '{f.id}': nur ein Startkoerper je Teil, danach add_/cut_-Operationen")
            if f.id in seen:
                raise ValueError(f"Feature-ID '{f.id}' doppelt")
            seen.add(f.id)
        return self


class Requirement(Strict):
    id: Id
    label: str = Field(max_length=200)
    expr: Expr
    min: Number | None = None
    max: Number | None = None
    hard: StrictBool = True


class ManualCheck(Strict):
    id: Id
    text: str = Field(max_length=500)


class Settings(Strict):
    min_wall: Number | None = Field(default=None, description="Mindestwandstaerke fuer FDM-Hinweise in mm")
    bed: tuple[Number, Number, Number] | None = Field(default=None, description="Nutzbare Druckflaeche B x T x H in mm")


class Model(Strict):
    schema_version: Literal[1]
    units: Literal["mm"]
    parameters: dict[Id, Parameter] = Field(default_factory=dict)
    parts: list[Part] = Field(default_factory=list, max_length=MAX_PARTS)
    requirements: list[Requirement] = Field(default_factory=list)
    manual_checks: list[ManualCheck] = Field(default_factory=list)
    settings: Settings = Field(default_factory=Settings)

    @model_validator(mode="after")
    def _check(self) -> "Model":
        if len(self.parameters) > MAX_PARAMETERS:
            raise ValueError("Zu viele Parameter")
        ids = set()
        for p in self.parts:
            if p.id in ids:
                raise ValueError(f"Teil-ID '{p.id}' doppelt")
            ids.add(p.id)
        rids = set()
        for r in self.requirements:
            if r.id in rids:
                raise ValueError(f"Anforderungs-ID '{r.id}' doppelt")
            rids.add(r.id)
        return self

    def part(self, part_id: str) -> Part:
        for p in self.parts:
            if p.id == part_id:
                return p
        raise CadError("NOT_FOUND", f"Teil '{part_id}' existiert nicht", path=f"parts/{part_id}", ids=[part_id])

    def to_data(self) -> dict[str, Any]:
        return dump_model(self)


def dump_model(m: Model) -> dict[str, Any]:
    """Normalisierte Daten: Standardwerte weglassen, damit die Datei knapp bleibt."""
    d = m.model_dump(mode="json", exclude_defaults=True)
    d["schema_version"] = m.schema_version
    d["units"] = m.units
    d.setdefault("parameters", {})
    d.setdefault("parts", [])
    # Feature-'op' ist Diskriminator und muss immer drin bleiben, ebenso Pflichtfelder
    for pi, p in enumerate(m.parts):
        dp = d["parts"][pi]
        dp["id"] = p.id
        dp["label"] = p.label
        for fi, f in enumerate(p.features):
            dp["features"][fi]["op"] = f.op
            dp["features"][fi]["id"] = f.id
            if isinstance(f, EdgeFeature):
                dp["features"][fi]["edges"]["parallel"] = f.edges.parallel
    # Reihenfolge der Schluessel lesbar halten
    order = ["schema_version", "units", "parameters", "parts", "requirements", "manual_checks", "settings"]
    return {k: d[k] for k in order if k in d}


def _issues_from_validation(e: Exception) -> list[Issue]:
    from pydantic import ValidationError
    issues: list[Issue] = []
    if isinstance(e, ValidationError):
        for err in e.errors(include_url=False):
            loc = "/".join(str(x) for x in err.get("loc", ()))
            msg = err.get("msg", "")
            code = "SCHEMA_INVALID"
            for c in ("EXPR_TOO_DEEP", "OUT_OF_RANGE"):
                if c in msg:
                    code = c
            if err.get("type") == "extra_forbidden":
                msg = f"Unbekanntes Feld '{loc.split('/')[-1]}'"
            issues.append(Issue(code, msg.replace("Value error, ", ""), loc))
    else:
        issues.append(Issue("SCHEMA_INVALID", str(e)))
    return issues


def parse_model(data: Any) -> Model:
    if isinstance(data, dict):
        v = data.get("schema_version")
        if isinstance(v, int) and not isinstance(v, bool) and v > SCHEMA_VERSION:
            raise CadError("SCHEMA_VERSION_UNSUPPORTED",
                           f"Schema-Version {v} ist neuer als diese App ({SCHEMA_VERSION}). Datei wird nur schreibgeschuetzt angezeigt.",
                           path="schema_version", hint="Neuere App-Version verwenden")
    try:
        return Model.model_validate(data)
    except Exception as e:  # noqa: BLE001
        raise CadError.many(_issues_from_validation(e)) from None


def json_schema() -> dict[str, Any]:
    s = _replace_expr(Model.model_json_schema())
    s.setdefault("$defs", {})["Expr"] = EXPR_DEF
    s["$schema"] = "https://json-schema.org/draft/2020-12/schema"
    s["title"] = "CAD Workbench model.json (schema_version 1)"
    return s


def _replace_expr(node: Any) -> Any:
    if isinstance(node, dict):
        if node.get("x-cadwb-expr"):
            return {"$ref": "#/$defs/Expr"}
        return {k: _replace_expr(v) for k, v in node.items()}
    if isinstance(node, list):
        return [_replace_expr(v) for v in node]
    return node


def schema_for(tp: Any) -> dict[str, Any]:
    from pydantic import TypeAdapter
    s = _replace_expr(TypeAdapter(tp).json_schema())
    s.setdefault("$defs", {})["Expr"] = EXPR_DEF
    return s


def feature_dependencies(f: Any) -> set[str]:
    """Parameter-IDs, die ein Feature direkt referenziert."""
    out: set[str] = set()
    collect_refs(f.model_dump(mode="json"), out)
    return out


def collect_refs(obj: Any, out: set[str]) -> None:
    if isinstance(obj, dict):
        if set(obj.keys()) == {"ref"} and isinstance(obj["ref"], str):
            out.add(obj["ref"])
        else:
            for v in obj.values():
                collect_refs(v, out)
    elif isinstance(obj, (list, tuple)):
        for v in obj:
            collect_refs(v, out)
