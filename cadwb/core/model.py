"""Strikte Datentypen für model.json (Schema-Version 1).

Einheiten: mm und Grad. Rechtshändiges Koordinatensystem, Z nach oben.
Box: Ursprung ist die Ecke mit minimalen Koordinaten.
Zylinder: Ursprung ist der Mittelpunkt der unteren Kreisfläche, er wächst entlang +Achse.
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


_FORMULA_OPS = {"Add": "add", "Sub": "sub", "Mult": "mul", "Div": "div"}
# Formeltext nur beim Einlesen von Befehlen (Agenten, Oberfläche). model.json bleibt streng: nur Ausdrucksbäume.
import contextvars
ALLOW_FORMULA_TEXT: contextvars.ContextVar[bool] = contextvars.ContextVar("allow_formula_text", default=False)
MAX_FORMULA_LEN = 200


def parse_formula(text: str) -> Any:
    """Formeltext wie "3*breite/4 - staerke" in den Ausdrucksbaum übersetzen (nur + - * /, Klammern, Zahlen,
    Parameter-IDs). Sicher: Python-ast wird nur gelesen, nie ausgeführt; alles andere wird abgewiesen."""
    import ast
    t = text.strip()
    if not t or len(t) > MAX_FORMULA_LEN:
        raise ValueError(f"Formel leer oder länger als {MAX_FORMULA_LEN} Zeichen")
    if t in ("min", "max"):                      # Kantenwahl 'min'/'max' ist kein Ausdruck
        raise ValueError("Zahl oder Ausdruck erwartet")
    try:
        node = ast.parse(t, mode="eval").body
    except SyntaxError:
        raise ValueError(f"Formel nicht lesbar: '{t}' (erlaubt: Zahlen, Parameter-IDs, + - * /, Klammern)") from None

    def conv(n: Any) -> Any:
        if isinstance(n, ast.Constant) and isinstance(n.value, (int, float)) and not isinstance(n.value, bool):
            return float(n.value)
        if isinstance(n, ast.Name):
            if not ID_RE.match(n.id):
                raise ValueError(f"'{n.id}' ist keine gültige Parameter-ID")
            return {"ref": n.id}
        if isinstance(n, ast.BinOp) and type(n.op).__name__ in _FORMULA_OPS:
            return {_FORMULA_OPS[type(n.op).__name__]: [conv(n.left), conv(n.right)]}
        if isinstance(n, ast.UnaryOp) and isinstance(n.op, (ast.USub, ast.UAdd)):
            inner = conv(n.operand)
            if isinstance(n.op, ast.UAdd):
                return inner
            return -inner if isinstance(inner, float) else {"sub": [0.0, inner]}
        raise ValueError(f"In Formeln nicht erlaubt: '{ast.unparse(n)}' (nur Zahlen, Parameter-IDs, + - * /, Klammern)")
    return conv(node)


def validate_expr(v: Any, depth: int = 0) -> Any:
    """Ausdruck als Datenbaum: Zahl, {"ref": id} oder {"add"|"sub"|"mul"|"div": [a, b]}. Formeltext
    ("3*breite/4") wird beim Einlesen in diesen Baum übersetzt; gespeichert wird immer der Baum."""
    if depth > MAX_EXPR_DEPTH:
        raise ValueError(f"EXPR_TOO_DEEP: Ausdruck tiefer als {MAX_EXPR_DEPTH} Ebenen")
    if isinstance(v, str) and depth == 0 and ALLOW_FORMULA_TEXT.get():
        return validate_expr(parse_formula(v), 0)
    if isinstance(v, bool):
        raise ValueError("Wahrheitswert ist keine Länge")
    if isinstance(v, (int, float)):
        return _validate_number(v)
    if isinstance(v, dict):
        if len(v) != 1:
            raise ValueError("Ausdruck muss genau einen Schlüssel haben (ref, add, sub, mul, div)")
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
    "description": "Zahl, Parameterreferenz oder binärer Rechenausdruck (add, sub, mul, div). Beim Einlesen auch "
                   "Formeltext wie \"3*breite/4\" – nur in Befehlen; gespeichert wird immer der Baum.",
    "anyOf": [
        {"type": "number"},
        {"type": "string", "description": "Formel: Zahlen, Parameter-IDs, + - * /, Klammern", "maxLength": MAX_FORMULA_LEN},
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
            raise ValueError("min ist größer als max")
        if self.value is not None:
            if self.min is not None and self.value < self.min:
                raise ValueError(f"OUT_OF_RANGE: Wert {self.value} unter Minimum {self.min}")
            if self.max is not None and self.value > self.max:
                raise ValueError(f"OUT_OF_RANGE: Wert {self.value} über Maximum {self.max}")
        return self


class Pose(Strict):
    rotation: tuple[Number, Number, Number] = (0.0, 0.0, 0.0)
    translation: Vec3 = (0.0, 0.0, 0.0)


class _FeatureBase(Strict):
    id: Id
    label: str | None = Field(default=None, max_length=120)
    suppressed: StrictBool = Field(default=False, description="Unterdrückt: Schritt wird beim Aufbau übersprungen")
    print_variant: StrictBool = Field(default=False, description="Druckvariante (z. B. Fase gegen Elefantenfuß, Tropfenbohrung): "
                                      "darf Passflächen des Teils nicht verändern (geprüft)")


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


class ThreadFeature(_FeatureBase):
    """Gewinde (60°-Profil wie ISO-Regelgewinde) als echte Schraubenfläche. 'thread'/'add_thread': Außengewinde
    (Bolzen), 'cut_thread': Innengewinde (Mutter). 'clearance' ist das radiale Spiel für den Druck: es macht das
    Außengewinde kleiner bzw. das Innengewinde größer."""
    op: Literal["thread", "add_thread", "cut_thread"]
    diameter: Expr = Field(description="Nenndurchmesser (Außendurchmesser des Bolzens), z. B. 8 für M8")
    pitch: Expr = Field(description="Steigung in mm je Umdrehung, z. B. 1.25 für M8")
    length: Expr
    at: Vec3 = (0.0, 0.0, 0.0)
    axis: Axis = "Z"
    clearance: Expr = Field(default=0.0, description="Radiales Spiel in mm (Druck: etwa halbe Düse im Paar)")


class HoleFeature(_FeatureBase):
    op: Literal["hole"]
    diameter: Expr
    at: Vec3 = Field(description="Startpunkt auf der Bohrachse. Bei durchgehender Bohrung zählen nur die Koordinaten quer zur Achse.")
    direction: Direction = "-Z"
    depth: Expr | None = None
    through: StrictBool = False
    sink: Literal["none", "counterbore", "countersink"] = Field(
        default="none", description="counterbore: Senkbohrung (sink_diameter, sink_depth); "
                                    "countersink: Kegelsenkung (sink_diameter, sink_angle, Standard 90°)")
    sink_diameter: Expr | None = None
    sink_depth: Expr | None = None
    sink_angle: Expr | None = None
    teardrop: StrictBool = Field(default=False, description="Tropfenform für liegende Bohrungen: 45°-Dach statt Überhang")
    teardrop_up: Direction = Field(default="+Z", description="Richtung der Tropfenspitze (Druck-Oben), quer zur Bohrachse")

    @model_validator(mode="after")
    def _check(self) -> "HoleFeature":
        if self.teardrop and self.teardrop_up[1] == self.direction[1]:
            raise ValueError("Tropfenspitze muss quer zur Bohrachse zeigen")
        if self.teardrop and self.sink != "none":
            raise ValueError("Tropfenbohrung ohne Senkung")
        if self.through == (self.depth is not None):
            raise ValueError("Bohrung ist entweder 'through': true oder hat eine 'depth'")
        if self.sink == "none" and any(v is not None for v in (self.sink_diameter, self.sink_depth, self.sink_angle)):
            raise ValueError("sink_* nur mit 'sink': counterbore oder countersink")
        if self.sink != "none" and self.sink_diameter is None:
            raise ValueError("Senkung braucht 'sink_diameter'")
        if self.sink == "counterbore" and (self.sink_depth is None or self.sink_angle is not None):
            raise ValueError("Senkbohrung braucht 'sink_depth' und keinen 'sink_angle'")
        if self.sink == "countersink" and self.sink_depth is not None:
            raise ValueError("Kegelsenkung hat keine 'sink_depth' (Tiefe folgt aus Durchmesser und Winkel)")
        return self


AtValue = Union[Literal["min", "max"], Expr]


class EdgeSelector(Strict):
    """Selektor am Körper unmittelbar vor der Operation.

    Beispiel: gerade Kante parallel Z bei X-Minimum und Y-Minimum, genau ein Treffer.
    'at' bezieht sich auf die Bounding-Box des Körpers vor der Operation ("min"/"max")
    oder auf eine Koordinate in mm.
    """
    type: Literal["line", "circle"] = Field(
        default="line", description="line: gerade Kante parallel zur Achse, 'at' für die Kantenmitte; circle: Kreiskante "
                                    "(Vollkreis oder Bogen) mit Achse parallel 'parallel', 'at' für den Kreismittelpunkt")
    parallel: Axis
    at: dict[Literal["x", "y", "z"], AtValue] = Field(default_factory=dict)
    radius: Expr | None = Field(default=None, description="nur circle: Radius der Kante")
    count: StrictInt = Field(default=1, ge=1, le=64)

    @model_validator(mode="after")
    def _check(self) -> "EdgeSelector":
        if self.type == "line" and self.parallel.lower() in self.at:
            raise ValueError("Lagekriterium entlang der Kantenrichtung ist nicht erlaubt")
        if self.type == "line" and self.radius is not None:
            raise ValueError("'radius' nur bei Kreiskanten")
        return self


class EdgeFeature(_FeatureBase):
    op: Literal["fillet", "chamfer"]
    size: Expr
    edges: EdgeSelector


# ---------------------------------------------------------------- Skizzen

MAX_SK_ENTITIES = 500
MAX_SK_CONSTRAINTS = 1000
SK_RESERVED = ("origin", "x_axis", "y_axis")
SK_REF_RE = re.compile(r"^(origin|x_axis|y_axis|[a-z][a-z0-9_]{0,47}(\.(p1|p2|center|start|end))?)$")
P2 = tuple[Number, Number]


class SkSource(Strict):
    """A-03: assoziative Projektion. Die Körperkante (Gerade oder Kreis) des Körpers vor dem Schritt, die `near`
    (Weltpunkt bei der Auswahl) am nächsten liegt, wird bei jedem Aufbau neu in die Skizzenebene projiziert."""
    near: tuple[Number, Number, Number]


class _SkEntity(Strict):
    id: Id
    construction: StrictBool = Field(default=False, description="Hilfsgeometrie: nicht Teil des Profils")
    fixed: StrictBool = Field(default=False, description="Unbeweglich (z. B. projizierte Kante)")
    source: SkSource | None = Field(default=None, description="Assoziativ projizierte Körperkante (nur Linie/Kreis)")


class SkPoint(_SkEntity):
    type: Literal["point"]
    at: P2


class SkLine(_SkEntity):
    type: Literal["line"]
    p1: P2
    p2: P2


class SkCircle(_SkEntity):
    type: Literal["circle"]
    center: P2
    r: Number = Field(gt=0)


class SkArc(_SkEntity):
    """Bogen gegen den Uhrzeigersinn von start nach end um center (Radius aus center–start)."""
    type: Literal["arc"]
    center: P2
    start: P2
    end: P2


SketchEntity = Annotated[Union[SkPoint, SkLine, SkCircle, SkArc], Field(discriminator="type")]

SK_CONSTRAINT_TYPES = (
    "coincident", "horizontal", "vertical", "parallel", "perpendicular", "equal", "tangent", "point_on",
    "midpoint", "concentric", "symmetric", "fix",
    "distance", "distance_x", "distance_y", "point_line_distance", "length", "radius", "diameter", "angle")
SK_DIMENSIONS = ("distance", "distance_x", "distance_y", "point_line_distance", "length", "radius", "diameter", "angle")


class SkConstraint(Strict):
    id: Id
    type: Literal[SK_CONSTRAINT_TYPES]  # type: ignore[valid-type]
    refs: list[Annotated[str, Field(pattern=SK_REF_RE.pattern)]] = Field(min_length=1, max_length=3)
    value: Expr | None = Field(default=None, description="Maß in mm bzw. Grad (nur Bemaßungen)")
    at: P2 | None = Field(default=None, description="Zielpunkt für 'fix'")

    @model_validator(mode="after")
    def _check(self) -> "SkConstraint":
        if (self.type in SK_DIMENSIONS) != (self.value is not None):
            raise ValueError(f"Bedingung '{self.id}': 'value' nur und genau bei Bemaßungen")
        if (self.type == "fix") != (self.at is not None):
            raise ValueError(f"Bedingung '{self.id}': 'at' nur und genau bei 'fix'")
        return self


class FaceSelector(Strict):
    """Ebene Fläche senkrecht zu einer Achse am Körper vor dem Schritt (Bounding-Box min/max oder Koordinate)."""
    normal: Direction
    at: AtValue = "max"


SK_AXIS_OF_BASE = {"XY": "Z", "XZ": "Y", "YZ": "X"}


class TiltedFace(Strict):
    """A-03: beliebig geneigte ebene Fläche. Gewählt wird die ebene Fläche des Körpers mit dieser (äußeren) Normale,
    die `near` am nächsten liegt; Lage und Ausrichtung folgen der Fläche bei jedem Aufbau (assoziativ).
    Skizzenachsen: u = Z × n (waagerecht), v = n × u; bei waagerechter Fläche u = X."""
    normal: tuple[Number, Number, Number]
    near: tuple[Number, Number, Number]


class SketchPlane(Strict):
    """Skizzenebene. XY: u=X, v=Y; XZ: u=X, v=Z; YZ: u=Y, v=Z. 'offset' ist die Weltkoordinate entlang der
    Normalenachse (Z, Y bzw. X). Mit 'face' wird die Lage aus einer Fläche des Körpers bestimmt (assoziativ),
    mit 'tilted' aus einer beliebig geneigten ebenen Fläche."""
    base: Literal["XY", "XZ", "YZ"] = "XY"
    offset: Expr = 0.0
    face: FaceSelector | None = None
    tilted: TiltedFace | None = None

    @model_validator(mode="after")
    def _check(self) -> "SketchPlane":
        if self.tilted is not None:
            if self.face is not None or self.offset != 0.0:
                raise ValueError("'tilted' schließt 'face' und 'offset' aus")
            if sum(float(x) ** 2 for x in self.tilted.normal) < 1e-12:
                raise ValueError("Flächennormale darf nicht null sein")
        if self.face is not None:
            if SK_AXIS_OF_BASE[self.base] != self.face.normal[1]:
                raise ValueError(f"Ebene {self.base} passt nicht zur Flächennormale {self.face.normal}")
            if self.offset != 0.0:
                raise ValueError("Bei 'face' ergibt sich die Lage aus der Fläche, 'offset' muss 0 sein")
        return self


class Sketch(Strict):
    plane: SketchPlane = Field(default_factory=SketchPlane)
    entities: list[SketchEntity] = Field(default_factory=list, max_length=MAX_SK_ENTITIES)
    constraints: list[SkConstraint] = Field(default_factory=list, max_length=MAX_SK_CONSTRAINTS)

    @model_validator(mode="after")
    def _check(self) -> "Sketch":
        seen: set[str] = set()
        for e in self.entities:
            if e.id in SK_RESERVED:
                raise ValueError(f"Skizzen-ID '{e.id}' ist reserviert")
            if e.id in seen:
                raise ValueError(f"Skizzen-ID '{e.id}' doppelt")
            seen.add(e.id)
        for c in self.constraints:
            if c.id in seen:
                raise ValueError(f"Skizzen-ID '{c.id}' doppelt")
            seen.add(c.id)
        return self


class ExtrudeFeature(_FeatureBase):
    op: Literal["extrude", "add_extrude", "cut_extrude"]
    sketch: Sketch
    distance: Expr
    direction: Literal["normal", "reverse", "symmetric"] = Field(
        default="normal", description="normal: +Normalenachse der Ebene bzw. bei Flächenskizzen nach außen "
                                      "(Flächennormale); reverse: Gegenrichtung; symmetric: "
                                      "Gesamtlänge 'distance' je zur Hälfte beidseits")


class RevolveFeature(_FeatureBase):
    op: Literal["revolve", "add_revolve", "cut_revolve"]
    sketch: Sketch
    axis: Id = Field(description="ID einer Linie der Skizze als Drehachse")
    angle: Expr = 360.0


class ShellFeature(_FeatureBase):
    """Wandung: Körper aushöhlen. 'open' sind Flächen, die entfernt werden (leer = geschlossener Hohlkörper)."""
    op: Literal["shell"]
    thickness: Expr
    open: list[FaceSelector] = Field(default_factory=list, max_length=12)
    side: Literal["inside", "outside"] = "inside"


class MirrorPlane(Strict):
    base: Literal["XY", "XZ", "YZ"]
    offset: Expr = 0.0


class MirrorFeature(_FeatureBase):
    """Spiegeln: ohne 'features' wird der ganze Körper gespiegelt und vereinigt, sonst die Werkzeuge der genannten
    früheren Schritte (Vereinigen/Abziehen/Bohrung wie im Original)."""
    op: Literal["mirror"]
    plane: MirrorPlane
    features: list[Id] = Field(default_factory=list, max_length=32)


class PatternFeature(_FeatureBase):
    """Muster der Werkzeuge früherer Schritte. linear: 'direction' (+ optional zweite Richtung); circular: um 'axis'
    durch 'center', 'count' Exemplare über 'angle' Grad (360 = gleichmäßig verteilt, sonst Endexemplar auf 'angle')."""
    op: Literal["pattern"]
    features: list[Id] = Field(min_length=1, max_length=32)
    kind: Literal["linear", "circular"]
    count: Expr
    direction: Direction | None = None
    spacing: Expr | None = None
    direction2: Direction | None = None
    count2: Expr | None = None
    spacing2: Expr | None = None
    axis: Axis | None = None
    center: Vec3 | None = None
    angle: Expr = 360.0

    @model_validator(mode="after")
    def _check(self) -> "PatternFeature":
        if self.kind == "linear":
            if self.direction is None or self.spacing is None:
                raise ValueError("Lineares Muster braucht 'direction' und 'spacing'")
            if self.axis is not None or self.center is not None:
                raise ValueError("'axis'/'center' nur beim Kreismuster")
            if (self.direction2 is None) != (self.count2 is None) or (self.count2 is None) != (self.spacing2 is None):
                raise ValueError("Zweite Richtung braucht 'direction2', 'count2' und 'spacing2' gemeinsam")
            if self.direction2 is not None and self.direction2[1] == self.direction[1]:
                raise ValueError("Zweite Richtung muss eine andere Achse sein")
        else:
            if self.axis is None:
                raise ValueError("Kreismuster braucht 'axis'")
            if self.direction is not None or self.spacing is not None or self.direction2 is not None:
                raise ValueError("'direction'/'spacing' nur beim linearen Muster")
        return self


class SweepFeature(_FeatureBase):
    """Profil (geschlossen) entlang eines Pfades (offene Kette aus Linien/Bögen einer zweiten Skizze)."""
    op: Literal["sweep", "add_sweep", "cut_sweep"]
    sketch: Sketch
    path: Sketch
    transition: Literal["round", "right"] = "right"


class LoftFeature(_FeatureBase):
    """Übergang durch ≥ 2 Querschnitte (je eine geschlossene Kontur ohne Loch), in der angegebenen Reihenfolge."""
    op: Literal["loft", "add_loft", "cut_loft"]
    sections: list[Sketch] = Field(min_length=2, max_length=12)
    ruled: StrictBool = False


class ImportFeature(_FeatureBase):
    """Startkörper aus importierter Datei im Projektordner (imports/…), Inhalt per SHA-256 festgehalten."""
    op: Literal["import"]
    file: str = Field(pattern=r"^imports/[^/\\:*?\"<>|]{1,120}$")
    sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    format: Literal["step", "stl", "3mf"]
    scale: Expr = 1.0
    at: Vec3 = (0.0, 0.0, 0.0)


START_OPS = {"box", "cylinder", "thread", "extrude", "revolve", "sweep", "loft", "import"}
SKETCH_FEATURES = ("ExtrudeFeature", "RevolveFeature", "SweepFeature", "LoftFeature")
Feature = Annotated[Union[BoxFeature, CylinderFeature, ThreadFeature, HoleFeature, EdgeFeature, ExtrudeFeature, RevolveFeature,
                          ShellFeature, MirrorFeature, PatternFeature, SweepFeature, LoftFeature, ImportFeature],
                    Field(discriminator="op")]


class LibraryRef(Strict):
    """Herkunft aus der Bauteilbibliothek (Kaufteil). Werte stehen als Parameter <teil>_<wert> im Modell."""
    item: str = Field(pattern=r"^[a-z][a-z0-9_]{0,40}$")
    version: str = Field(max_length=40)
    name: str = Field(max_length=160)
    category: str = Field(max_length=40)
    variant: str | None = Field(default=None, max_length=40)
    measured: list[str] = Field(default_factory=list)


class TimelineBranch(Strict):
    """A-16: alternative Fortsetzung der Zeitachse ab Schritt `base` (nicht aktiv, wird nicht aufgebaut)."""
    id: Id
    label: str = Field(max_length=120)
    base: Id
    features: list["Feature"] = Field(default_factory=list, max_length=MAX_FEATURES)


class Load(Strict):
    """Lastfall für die Druckausrichtung: Richtung der Beanspruchung im Teilkoordinatensystem (vor der Drucklage).
    FDM-Teile sind quer zu den Schichten deutlich schwächer; die Ausrichtung berücksichtigt das."""
    kind: Literal["zug", "biegung", "schub", "druck"] = "biegung"
    axis: Literal["X", "Y", "Z"] = Field(description="zug/druck: Kraftrichtung; biegung: Längsachse des gebogenen Bereichs "
                                                     "(Zugfasern laufen entlang dieser Achse); schub: Kraftrichtung")
    note: str = Field(default="", max_length=200)


class SolutionRef(Strict):
    """Herkunft aus der Lösungsbibliothek: welches Rezept in welcher Version mit welchen Eingaben dieses Teil erzeugt hat.
    Nachweise (gedruckt, Dauertest) gelten nur, solange das Teil unverändert dieser Herkunft entspricht."""
    loesung: str = Field(pattern=r"^[a-z][a-z0-9_]{0,47}$")
    version: StrictInt = Field(ge=1)
    hash: str = Field(pattern=r"^[0-9a-f]{16}$", description="Inhalt des Rezepts (gekürzter SHA-256)")
    praefix: str = Field(pattern=r"^[a-z][a-z0-9]{0,11}_$")
    eingaben: dict[str, float] = Field(default_factory=dict)
    teil_hash: str = Field(pattern=r"^[0-9a-f]{16}$", description="Schritte des Teils beim Einsetzen; weicht es ab, ist das Teil verändert")


class Part(Strict):
    id: Id
    label: str = Field(max_length=120)
    role: Literal["print", "reference"] = "print"
    color: str | None = Field(default=None, pattern=r"^#[0-9a-fA-F]{6}$")
    material_label: str | None = Field(default=None, max_length=60)
    assembly_pose: Pose | None = None
    print_pose: Pose | None = None
    features: list[Feature] = Field(min_length=1, max_length=MAX_FEATURES)
    rollback: Id | None = Field(default=None, description="Rücksprung: Aufbau endet nach diesem Schritt (Zeitachse)")
    library: LibraryRef | None = Field(default=None, description="Bibliotheksbezug (Kauf-/Bestandsteil)")
    fit_faces: list[FaceSelector] = Field(default_factory=list, max_length=20,
                                          description="Passflächen: Druckvarianten dürfen sie nicht verändern (Prüfung beim Aufbau)")
    branches: list[TimelineBranch] = Field(default_factory=list, max_length=20,
                                           description="Verzweigungen der Zeitachse: inaktive Alternativen ab einem Schritt")
    branch_label: str | None = Field(default=None, max_length=120, description="Name des aktiven Zweigs (Standard: Hauptzweig)")
    loads: list[Load] = Field(default_factory=list, max_length=6, description="Lastfälle für die Druckausrichtung (Festigkeit)")
    quelle: SolutionRef | None = Field(default=None, description="Herkunft aus der Lösungsbibliothek")

    @model_validator(mode="after")
    def _check(self) -> "Part":
        if self.features[0].op not in START_OPS:
            raise ValueError("Erstes Feature muss ein Startkörper sein (box, cylinder, extrude, revolve, sweep, loft oder import)")
        if self.features[0].suppressed:
            raise ValueError("Der Startkörper kann nicht unterdrückt werden")
        seen = set()
        for i, f in enumerate(self.features):
            if i > 0 and f.op in START_OPS:
                raise ValueError(f"Feature '{f.id}': nur ein Startkörper je Teil, danach add_/cut_-Operationen")
            if f.id in seen:
                raise ValueError(f"Feature-ID '{f.id}' doppelt")
            for ref in getattr(f, "features", None) or []:
                if ref not in seen:
                    raise ValueError(f"Feature '{f.id}' verweist auf '{ref}', der kein früherer Schritt ist")
            seen.add(f.id)
        if self.rollback is not None and self.rollback not in seen:
            raise ValueError(f"Rücksprung auf unbekannten Schritt '{self.rollback}'")
        ids = [f.id for f in self.features]
        bseen: set[str] = set()
        for br in self.branches:
            if br.id in bseen:
                raise ValueError(f"Zweig-ID '{br.id}' doppelt")
            bseen.add(br.id)
            if br.base not in ids:
                raise ValueError(f"Zweig '{br.label}' zweigt an '{br.base}' ab, der nicht (mehr) in der Zeitachse ist")
            prefix = set(ids[:ids.index(br.base) + 1])
            own: set[str] = set()
            for f in br.features:
                if f.op in START_OPS:
                    raise ValueError(f"Zweig '{br.label}': kein Startkörper in einer Fortsetzung")
                if f.id in prefix or f.id in own:
                    raise ValueError(f"Zweig '{br.label}': Feature-ID '{f.id}' doppelt")
                for ref in getattr(f, "features", None) or []:
                    if ref not in prefix and ref not in own:
                        raise ValueError(f"Zweig '{br.label}': '{f.id}' verweist auf '{ref}', der kein früherer Schritt ist")
                own.add(f.id)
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


TEST_TYPES = ("abstand", "kollisionsfrei", "ueberstand", "mass", "punkt", "hub", "druck")


class GeoTest(Strict):
    """Ausführbare Prüfung am gebauten Modell (Geometrie, Bewegung, Druck). Grenzwerte min/max in mm, mm³ oder mm².

    abstand: kleinster Abstand der Teile a und b (bei = Gelenkwerte). kollisionsfrei: keine Durchdringung, optional
    über den Weg eines Gelenks (gelenk, von, bis). ueberstand: wie weit a in Richtung achse über b hinausragt.
    mass: Abmessung (x, y, z) oder volumen eines Teils. punkt: an punkt (Montagelage) ist Material bzw. keines.
    hub: Gelenk hat Anschläge und fährt den ganzen Weg kollisionsfrei; Wert = Hub. druck: Überhang-/Auflagefläche
    in Drucklage (was = ueberhang oder auflage)."""
    id: Id
    label: str = Field(default="", max_length=200, description="Bezeichnung; leer = Kennung")
    type: Literal["abstand", "kollisionsfrei", "ueberstand", "mass", "punkt", "hub", "druck"]
    a: Id | None = None
    b: Id | None = None
    teil: Id | None = None
    gelenk: Id | None = None
    bei: dict[Id, Number] = Field(default_factory=dict, description="Gelenkwerte für diese Prüfung")
    achse: Literal["X", "Y", "Z", "-X", "-Y", "-Z"] | None = None
    von: Number | None = None
    bis: Number | None = None
    schritte: int = Field(default=12, ge=2, le=60)
    punkt: tuple[Number, Number, Number] | None = None
    material: StrictBool | None = None
    was: Literal["x", "y", "z", "volumen", "ueberhang", "auflage"] | None = None
    min: Number | None = None
    max: Number | None = None
    hard: StrictBool = True

    @model_validator(mode="after")
    def _check(self) -> "GeoTest":
        need = {"abstand": ("a", "b"), "ueberstand": ("a", "b", "achse"), "mass": ("teil", "was"), "punkt": ("teil", "punkt", "material"),
                "hub": ("gelenk",), "druck": ("teil", "was"), "kollisionsfrei": ()}[self.type]
        miss = [k for k in need if getattr(self, k) is None]
        if miss:
            raise ValueError(f"Prüfung '{self.id}' ({self.type}) braucht: {', '.join(miss)}")
        if self.type in ("abstand", "ueberstand", "mass", "hub", "druck") and self.min is None and self.max is None:
            raise ValueError(f"Prüfung '{self.id}' ({self.type}) braucht min und/oder max")
        if self.type == "kollisionsfrei" and (self.gelenk is None) != (self.von is None or self.bis is None) and self.gelenk is None:
            raise ValueError(f"Prüfung '{self.id}': von/bis nur zusammen mit gelenk")
        if self.type == "kollisionsfrei" and self.gelenk is not None and (self.von is None or self.bis is None):
            raise ValueError(f"Prüfung '{self.id}': mit gelenk auch von und bis angeben")
        if self.type == "mass" and self.was not in ("x", "y", "z", "volumen"):
            raise ValueError(f"Prüfung '{self.id}': was = x, y, z oder volumen")
        if self.type == "druck" and self.was not in ("ueberhang", "auflage"):
            raise ValueError(f"Prüfung '{self.id}': was = ueberhang oder auflage")
        if self.min is not None and self.max is not None and self.min > self.max:
            raise ValueError(f"Prüfung '{self.id}': min ist größer als max")
        return self


class Settings(Strict):
    min_wall: Number | None = Field(default=None, description="Mindestwandstärke für FDM-Hinweise in mm")
    bed: tuple[Number, Number, Number] | None = Field(default=None, description="Nutzbare Druckfläche B x T x H in mm")


# ---------------------------------------------------------------- Etappe D: Baugruppen und Bewegung

AxisSpec = Annotated[Literal["X", "Y", "Z", "-X", "-Y", "-Z"], Field(description="Gelenkachse in Montagelage")]


class Group(Strict):
    """Unterbaugruppe mit lokalem Bezugssystem: pose wirkt auf alle Mitglieder (Teile, Instanzen, Untergruppen)."""
    id: Id
    label: str = Field(max_length=120)
    members: list[Id] = Field(default_factory=list, max_length=500)
    pose: Pose = Field(default_factory=Pose)


class Instance(Strict):
    """Weitere Platzierung eines Teils (gleiche Geometrie, eigene Lage). Zählt in Stückliste und Kollision."""
    id: Id
    part: Id
    label: str | None = Field(default=None, max_length=120)
    pose: Pose = Field(default_factory=Pose)
    print_pose: Pose | None = Field(default=None, description="Eigene Drucklage dieser Instanz; leer = wie das Teil")


class Coupling(Strict):
    joint: Id
    ratio: Number = 1.0
    offset: Number = 0.0


class Spring(Strict):
    """Lineare Feder: Lineargelenk F = k · (Wert − frei) [k in N/mm]; Drehgelenk (Drehfeder) M = k · (Winkel − frei)
    [k in N·mm/°]. Ideal-linear, ohne Reibung und Dämpfung."""
    k: Number = Field(description="Federrate: N/mm (Lineargelenk) bzw. N·mm/° (Drehgelenk)")
    free: Number = Field(default=0.0, description="Gelenkwert bei entspannter Feder (mm bzw. °)")
    source: str = Field(default="", max_length=200, description="Herkunft der Federrate (Datenblatt, Messung)")


class Joint(Strict):
    id: Id
    label: str | None = Field(default=None, max_length=120)
    type: Literal["fixed", "revolute", "prismatic"]
    parent: Id | None = Field(default=None, description="Teil/Instanz, an dem das Gelenk hängt; leer = fest in der Welt")
    child: Id
    origin: Vec3 = (0.0, 0.0, 0.0)
    axis: AxisSpec = "Z"
    value: Expr = Field(default=0.0, description="Aktueller Gelenkwert (Grad bzw. mm); Montagelage entspricht 0")
    min: Number | None = None
    max: Number | None = None
    coupled: Coupling | None = Field(default=None, description="Gekoppelt: Wert = ratio * Wert(joint) + offset")
    spring: Spring | None = None

    @model_validator(mode="after")
    def _check(self) -> "Joint":
        if self.parent == self.child:
            raise ValueError("Gelenk verbindet ein Teil mit sich selbst")
        if self.min is not None and self.max is not None and self.min > self.max:
            raise ValueError("Anschlag min ist größer als max")
        if self.type == "fixed" and (self.coupled or self.spring):
            raise ValueError("Starres Gelenk kann nicht gekoppelt sein oder eine Feder haben")
        if self.coupled and self.coupled.joint == self.id:
            raise ValueError("Gelenk kann nicht mit sich selbst gekoppelt sein")
        return self


class Motion(Strict):
    """Antrieb: ein Gelenk fährt von start nach end (optional zurück), in steps Schritten."""
    id: Id
    label: str | None = Field(default=None, max_length=120)
    joint: Id
    start: Number
    end: Number
    return_stroke: StrictBool = True
    steps: int = Field(default=40, ge=2, le=400)
    duration: Number = Field(default=2.0, description="Sekunden je Hub bei Wiedergabe (1×)")
    pairs: list[tuple[Id, Id]] | None = Field(default=None, description="Nur diese Paare prüfen; leer = alle mit einem bewegten Teil")


class Assembly(Strict):
    groups: list[Group] = Field(default_factory=list, max_length=200)
    instances: list[Instance] = Field(default_factory=list, max_length=500)
    joints: list[Joint] = Field(default_factory=list, max_length=200)
    motions: list[Motion] = Field(default_factory=list, max_length=100)


class Model(Strict):
    schema_version: Literal[1]
    units: Literal["mm"]
    parameters: dict[Id, Parameter] = Field(default_factory=dict)
    parts: list[Part] = Field(default_factory=list, max_length=MAX_PARTS)
    requirements: list[Requirement] = Field(default_factory=list)
    manual_checks: list[ManualCheck] = Field(default_factory=list)
    tests: list[GeoTest] = Field(default_factory=list, max_length=100, description="Ausführbare Prüfungen (nur vom Benutzer festlegbar)")
    settings: Settings = Field(default_factory=Settings)
    assembly: Assembly = Field(default_factory=Assembly)

    @model_validator(mode="after")
    def _check(self) -> "Model":
        if len(self.parameters) > MAX_PARAMETERS:
            raise ValueError("Zu viele Parameter")
        ids = set()
        for p in self.parts:
            if p.id in ids:
                raise ValueError(f"Teil-ID '{p.id}' doppelt")
            ids.add(p.id)
        _check_assembly(self, ids)
        tids = set()
        for t in self.tests:
            if t.id in tids:
                raise ValueError(f"Prüfungs-ID '{t.id}' doppelt")
            tids.add(t.id)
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
            if isinstance(f, (ExtrudeFeature, RevolveFeature, SweepFeature)):
                dp["features"][fi]["sketch"] = dump_sketch(f.sketch)
            if isinstance(f, SweepFeature):
                dp["features"][fi]["path"] = dump_sketch(f.path)
            if isinstance(f, LoftFeature):
                dp["features"][fi]["sections"] = [dump_sketch(x) for x in f.sections]
            if isinstance(f, MirrorFeature):
                dp["features"][fi]["plane"]["base"] = f.plane.base
            if isinstance(f, PatternFeature):
                dp["features"][fi]["kind"] = f.kind
                dp["features"][fi]["features"] = list(f.features)
            if isinstance(f, ShellFeature) and f.open:
                dp["features"][fi]["open"] = [o.model_dump(mode="json") for o in f.open]
    # Reihenfolge der Schlüssel lesbar halten
    order = ["schema_version", "units", "parameters", "parts", "assembly", "requirements", "manual_checks", "tests", "settings"]
    return {k: d[k] for k in order if k in d}


def dump_sketch(sk: Sketch) -> dict[str, Any]:
    d = sk.model_dump(mode="json", exclude_defaults=True)
    d["entities"] = [e.model_dump(mode="json", exclude_defaults=True) | {"id": e.id, "type": e.type}
                     for e in sk.entities]
    d["constraints"] = [c.model_dump(mode="json", exclude_defaults=True) | {"id": c.id, "type": c.type, "refs": c.refs}
                        for c in sk.constraints]
    if sk.plane.face is not None:
        d.setdefault("plane", {})["face"] = sk.plane.face.model_dump(mode="json")
    return d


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
                           f"Schema-Version {v} ist neuer als diese App ({SCHEMA_VERSION}). Datei wird nur schreibgeschützt angezeigt.",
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


def _check_assembly(m: "Model", part_ids: set[str]) -> None:
    a = m.assembly
    taken = set(part_ids)
    for kind, items in (("Instanz", a.instances), ("Baugruppe", a.groups)):
        for it in items:
            if it.id in taken:
                raise ValueError(f"{kind}-ID '{it.id}' ist bereits vergeben")
            taken.add(it.id)
    for it in a.instances:
        if it.part not in part_ids:
            raise ValueError(f"Instanz '{it.id}' verweist auf unbekanntes Teil '{it.part}'")
    placeable = part_ids | {i.id for i in a.instances}
    owner: dict[str, str] = {}
    gids = {g.id for g in a.groups}
    for g in a.groups:
        for mid in g.members:
            if mid not in placeable and mid not in gids:
                raise ValueError(f"Baugruppe '{g.id}' enthält Unbekanntes '{mid}'")
            if mid == g.id:
                raise ValueError(f"Baugruppe '{g.id}' enthält sich selbst")
            if mid in owner:
                raise ValueError(f"'{mid}' gehört schon zu Baugruppe '{owner[mid]}'")
            owner[mid] = g.id
    for g in a.groups:  # Zyklen in Untergruppen
        seen, cur = set(), g.id
        while cur in owner:
            if cur in seen:
                raise ValueError(f"Baugruppen bilden einen Zyklus über '{cur}'")
            seen.add(cur)
            cur = owner[cur]
    jids, child_of = set(), {}
    for j in a.joints:
        if j.id in jids:
            raise ValueError(f"Gelenk-ID '{j.id}' doppelt")
        jids.add(j.id)
        for ref, what in ((j.child, "child"), (j.parent, "parent")):
            if ref is not None and ref not in placeable:
                raise ValueError(f"Gelenk '{j.id}': {what} '{ref}' ist kein Teil und keine Instanz")
        if j.child in child_of:
            raise ValueError(f"'{j.child}' hängt schon an Gelenk '{child_of[j.child]}' (je Teil höchstens ein Elterngelenk)")
        child_of[j.child] = j.id
    parent_of = {j.child: j.parent for j in a.joints}
    for c in parent_of:  # Gelenkkette ohne Zyklus
        seen, cur = set(), c
        while cur is not None and cur in parent_of:
            if cur in seen:
                raise ValueError(f"Gelenke bilden einen geschlossenen Kreis über '{cur}' (nicht unterstützt)")
            seen.add(cur)
            cur = parent_of[cur]
    by = {j.id: j for j in a.joints}
    for j in a.joints:
        if j.coupled:
            if j.coupled.joint not in by:
                raise ValueError(f"Gelenk '{j.id}' ist mit unbekanntem Gelenk '{j.coupled.joint}' gekoppelt")
            seen, cur = {j.id}, by[j.coupled.joint]
            while cur.coupled:
                if cur.id in seen:
                    raise ValueError(f"Kopplungen bilden einen Zyklus über '{cur.id}'")
                seen.add(cur.id)
                cur = by[cur.coupled.joint]
    mids = set()
    for mo in a.motions:
        if mo.id in mids:
            raise ValueError(f"Bewegungs-ID '{mo.id}' doppelt")
        mids.add(mo.id)
        if mo.joint not in by:
            raise ValueError(f"Bewegung '{mo.id}' nutzt unbekanntes Gelenk '{mo.joint}'")
        j = by[mo.joint]
        if j.type == "fixed" or j.coupled:
            raise ValueError(f"Bewegung '{mo.id}': Gelenk '{j.id}' ist starr oder gekoppelt und kann nicht angetrieben werden")
        for v, n in ((mo.start, "start"), (mo.end, "end")):
            if (j.min is not None and v < j.min - 1e-9) or (j.max is not None and v > j.max + 1e-9):
                raise ValueError(f"Bewegung '{mo.id}': {n} = {v:g} liegt außerhalb der Anschläge von '{j.id}'")
        for pa, pb in mo.pairs or []:
            for x in (pa, pb):
                if x not in placeable:
                    raise ValueError(f"Bewegung '{mo.id}': Paar nennt Unbekanntes '{x}'")
