/* Automatisch aus dem JSON Schema erzeugt (npm run gen-types). Nicht von Hand bearbeiten. */

export type SchemaVersion = 1;
export type Units = "mm";
export type Value = number | null;
/**
 * Abgeleiteter Parameter (nur lesbar)
 */
export type Expr = Expr1 | null;
/**
 * Zahl, Parameterreferenz oder binärer Rechenausdruck (add, sub, mul, div). Beim Einlesen auch Formeltext wie "3*breite/4" – nur in Befehlen; gespeichert wird immer der Baum.
 *
 * This interface was referenced by `CADWorkbenchModelJsonSchemaVersion1`'s JSON-Schema
 * via the `definition` "Expr".
 */
export type Expr1 =
  | number
  | string
  | {
      ref: string;
    }
  | {
      /**
       * @minItems 2
       * @maxItems 2
       */
      add: [Expr1, Expr1];
    }
  | {
      /**
       * @minItems 2
       * @maxItems 2
       */
      sub: [Expr1, Expr1];
    }
  | {
      /**
       * @minItems 2
       * @maxItems 2
       */
      mul: [Expr1, Expr1];
    }
  | {
      /**
       * @minItems 2
       * @maxItems 2
       */
      div: [Expr1, Expr1];
    };
export type Min = number | null;
export type Max = number | null;
export type Locked = boolean;
export type Kind = "length" | "wall" | "clearance" | "angle" | "count" | "factor";
export type Label = string | null;
export type Id = string;
export type Label1 = string;
export type Role = "print" | "reference";
export type Color = string | null;
export type MaterialLabel = string | null;
/**
 * @minItems 3
 * @maxItems 3
 */
export type Rotation = [unknown, unknown, unknown];
/**
 * @minItems 3
 * @maxItems 3
 */
export type Translation = [unknown, unknown, unknown];
/**
 * @minItems 1
 * @maxItems 200
 */
export type Features = [
  (
    | BoxFeature
    | CylinderFeature
    | HoleFeature
    | EdgeFeature
    | ExtrudeFeature
    | RevolveFeature
    | ShellFeature
    | MirrorFeature
    | PatternFeature
    | SweepFeature
    | LoftFeature
    | ImportFeature
  ),
  ...(
    | BoxFeature
    | CylinderFeature
    | HoleFeature
    | EdgeFeature
    | ExtrudeFeature
    | RevolveFeature
    | ShellFeature
    | MirrorFeature
    | PatternFeature
    | SweepFeature
    | LoftFeature
    | ImportFeature
  )[]
];
export type Id1 = string;
export type Label2 = string | null;
/**
 * Unterdrückt: Schritt wird beim Aufbau übersprungen
 */
export type Suppressed = boolean;
/**
 * Druckvariante (z. B. Fase gegen Elefantenfuß, Tropfenbohrung): darf Passflächen des Teils nicht verändern (geprüft)
 */
export type PrintVariant = boolean;
export type Op = "box" | "add_box" | "cut_box";
/**
 * @minItems 3
 * @maxItems 3
 */
export type Size = [unknown, unknown, unknown];
/**
 * @minItems 3
 * @maxItems 3
 */
export type At = [unknown, unknown, unknown];
export type Id2 = string;
export type Label3 = string | null;
/**
 * Unterdrückt: Schritt wird beim Aufbau übersprungen
 */
export type Suppressed1 = boolean;
/**
 * Druckvariante (z. B. Fase gegen Elefantenfuß, Tropfenbohrung): darf Passflächen des Teils nicht verändern (geprüft)
 */
export type PrintVariant1 = boolean;
export type Op1 = "cylinder" | "add_cylinder" | "cut_cylinder";
/**
 * @minItems 3
 * @maxItems 3
 */
export type At1 = [unknown, unknown, unknown];
export type Axis = "X" | "Y" | "Z";
export type Id3 = string;
export type Label4 = string | null;
/**
 * Unterdrückt: Schritt wird beim Aufbau übersprungen
 */
export type Suppressed2 = boolean;
/**
 * Druckvariante (z. B. Fase gegen Elefantenfuß, Tropfenbohrung): darf Passflächen des Teils nicht verändern (geprüft)
 */
export type PrintVariant2 = boolean;
export type Op2 = "hole";
/**
 * Startpunkt auf der Bohrachse. Bei durchgehender Bohrung zählen nur die Koordinaten quer zur Achse.
 *
 * @minItems 3
 * @maxItems 3
 */
export type At2 = [unknown, unknown, unknown];
export type Direction = "+X" | "-X" | "+Y" | "-Y" | "+Z" | "-Z";
export type Depth = Expr1 | null;
export type Through = boolean;
/**
 * counterbore: Senkbohrung (sink_diameter, sink_depth); countersink: Kegelsenkung (sink_diameter, sink_angle, Standard 90°)
 */
export type Sink = "none" | "counterbore" | "countersink";
export type SinkDiameter = Expr1 | null;
export type SinkDepth = Expr1 | null;
export type SinkAngle = Expr1 | null;
/**
 * Tropfenform für liegende Bohrungen: 45°-Dach statt Überhang
 */
export type Teardrop = boolean;
/**
 * Richtung der Tropfenspitze (Druck-Oben), quer zur Bohrachse
 */
export type TeardropUp = "+X" | "-X" | "+Y" | "-Y" | "+Z" | "-Z";
export type Id4 = string;
export type Label5 = string | null;
/**
 * Unterdrückt: Schritt wird beim Aufbau übersprungen
 */
export type Suppressed3 = boolean;
/**
 * Druckvariante (z. B. Fase gegen Elefantenfuß, Tropfenbohrung): darf Passflächen des Teils nicht verändern (geprüft)
 */
export type PrintVariant3 = boolean;
export type Op3 = "fillet" | "chamfer";
/**
 * line: gerade Kante parallel zur Achse, 'at' für die Kantenmitte; circle: Kreiskante (Vollkreis oder Bogen) mit Achse parallel 'parallel', 'at' für den Kreismittelpunkt
 */
export type Type = "line" | "circle";
export type Parallel = "X" | "Y" | "Z";
/**
 * nur circle: Radius der Kante
 */
export type Radius = Expr1 | null;
export type Count = number;
export type Id5 = string;
export type Label6 = string | null;
/**
 * Unterdrückt: Schritt wird beim Aufbau übersprungen
 */
export type Suppressed4 = boolean;
/**
 * Druckvariante (z. B. Fase gegen Elefantenfuß, Tropfenbohrung): darf Passflächen des Teils nicht verändern (geprüft)
 */
export type PrintVariant4 = boolean;
export type Op4 = "extrude" | "add_extrude" | "cut_extrude";
export type Base = "XY" | "XZ" | "YZ";
export type Normal = "+X" | "-X" | "+Y" | "-Y" | "+Z" | "-Z";
export type At4 = ("min" | "max") | Expr1;
/**
 * @minItems 3
 * @maxItems 3
 */
export type Normal1 = [unknown, unknown, unknown];
/**
 * @minItems 3
 * @maxItems 3
 */
export type Near = [unknown, unknown, unknown];
export type Id6 = string;
/**
 * Hilfsgeometrie: nicht Teil des Profils
 */
export type Construction = boolean;
/**
 * Unbeweglich (z. B. projizierte Kante)
 */
export type Fixed = boolean;
/**
 * @minItems 3
 * @maxItems 3
 */
export type Near1 = [unknown, unknown, unknown];
export type Type1 = "point";
/**
 * @minItems 2
 * @maxItems 2
 */
export type At5 = [unknown, unknown];
export type Id7 = string;
/**
 * Hilfsgeometrie: nicht Teil des Profils
 */
export type Construction1 = boolean;
/**
 * Unbeweglich (z. B. projizierte Kante)
 */
export type Fixed1 = boolean;
export type Type2 = "line";
/**
 * @minItems 2
 * @maxItems 2
 */
export type P1 = [unknown, unknown];
/**
 * @minItems 2
 * @maxItems 2
 */
export type P2 = [unknown, unknown];
export type Id8 = string;
/**
 * Hilfsgeometrie: nicht Teil des Profils
 */
export type Construction2 = boolean;
/**
 * Unbeweglich (z. B. projizierte Kante)
 */
export type Fixed2 = boolean;
export type Type3 = "circle";
/**
 * @minItems 2
 * @maxItems 2
 */
export type Center = [unknown, unknown];
export type R = number;
export type Id9 = string;
/**
 * Hilfsgeometrie: nicht Teil des Profils
 */
export type Construction3 = boolean;
/**
 * Unbeweglich (z. B. projizierte Kante)
 */
export type Fixed3 = boolean;
export type Type4 = "arc";
/**
 * @minItems 2
 * @maxItems 2
 */
export type Center1 = [unknown, unknown];
/**
 * @minItems 2
 * @maxItems 2
 */
export type Start = [unknown, unknown];
/**
 * @minItems 2
 * @maxItems 2
 */
export type End = [unknown, unknown];
/**
 * @maxItems 500
 */
export type Entities = (SkPoint | SkLine | SkCircle | SkArc)[];
export type Id10 = string;
export type Type5 =
  | "coincident"
  | "horizontal"
  | "vertical"
  | "parallel"
  | "perpendicular"
  | "equal"
  | "tangent"
  | "point_on"
  | "midpoint"
  | "concentric"
  | "symmetric"
  | "fix"
  | "distance"
  | "distance_x"
  | "distance_y"
  | "point_line_distance"
  | "length"
  | "radius"
  | "diameter"
  | "angle";
/**
 * @minItems 1
 * @maxItems 3
 */
export type Refs = [string] | [string, string] | [string, string, string];
/**
 * Maß in mm bzw. Grad (nur Bemaßungen)
 */
export type Value1 = Expr1 | null;
/**
 * Zielpunkt für 'fix'
 */
export type At6 = [unknown, unknown] | null;
/**
 * @maxItems 1000
 */
export type Constraints = SkConstraint[];
/**
 * normal: +Normalenachse der Ebene bzw. bei Flächenskizzen nach außen (Flächennormale); reverse: Gegenrichtung; symmetric: Gesamtlänge 'distance' je zur Hälfte beidseits
 */
export type Direction1 = "normal" | "reverse" | "symmetric";
export type Id11 = string;
export type Label7 = string | null;
/**
 * Unterdrückt: Schritt wird beim Aufbau übersprungen
 */
export type Suppressed5 = boolean;
/**
 * Druckvariante (z. B. Fase gegen Elefantenfuß, Tropfenbohrung): darf Passflächen des Teils nicht verändern (geprüft)
 */
export type PrintVariant5 = boolean;
export type Op5 = "revolve" | "add_revolve" | "cut_revolve";
/**
 * ID einer Linie der Skizze als Drehachse
 */
export type Axis1 = string;
export type Id12 = string;
export type Label8 = string | null;
/**
 * Unterdrückt: Schritt wird beim Aufbau übersprungen
 */
export type Suppressed6 = boolean;
/**
 * Druckvariante (z. B. Fase gegen Elefantenfuß, Tropfenbohrung): darf Passflächen des Teils nicht verändern (geprüft)
 */
export type PrintVariant6 = boolean;
export type Op6 = "shell";
/**
 * @maxItems 12
 */
export type Open =
  | []
  | [FaceSelector]
  | [FaceSelector, FaceSelector]
  | [FaceSelector, FaceSelector, FaceSelector]
  | [FaceSelector, FaceSelector, FaceSelector, FaceSelector]
  | [FaceSelector, FaceSelector, FaceSelector, FaceSelector, FaceSelector]
  | [FaceSelector, FaceSelector, FaceSelector, FaceSelector, FaceSelector, FaceSelector]
  | [FaceSelector, FaceSelector, FaceSelector, FaceSelector, FaceSelector, FaceSelector, FaceSelector]
  | [FaceSelector, FaceSelector, FaceSelector, FaceSelector, FaceSelector, FaceSelector, FaceSelector, FaceSelector]
  | [
      FaceSelector,
      FaceSelector,
      FaceSelector,
      FaceSelector,
      FaceSelector,
      FaceSelector,
      FaceSelector,
      FaceSelector,
      FaceSelector
    ]
  | [
      FaceSelector,
      FaceSelector,
      FaceSelector,
      FaceSelector,
      FaceSelector,
      FaceSelector,
      FaceSelector,
      FaceSelector,
      FaceSelector,
      FaceSelector
    ]
  | [
      FaceSelector,
      FaceSelector,
      FaceSelector,
      FaceSelector,
      FaceSelector,
      FaceSelector,
      FaceSelector,
      FaceSelector,
      FaceSelector,
      FaceSelector,
      FaceSelector
    ]
  | [
      FaceSelector,
      FaceSelector,
      FaceSelector,
      FaceSelector,
      FaceSelector,
      FaceSelector,
      FaceSelector,
      FaceSelector,
      FaceSelector,
      FaceSelector,
      FaceSelector,
      FaceSelector
    ];
export type Side = "inside" | "outside";
export type Id13 = string;
export type Label9 = string | null;
/**
 * Unterdrückt: Schritt wird beim Aufbau übersprungen
 */
export type Suppressed7 = boolean;
/**
 * Druckvariante (z. B. Fase gegen Elefantenfuß, Tropfenbohrung): darf Passflächen des Teils nicht verändern (geprüft)
 */
export type PrintVariant7 = boolean;
export type Op7 = "mirror";
export type Base1 = "XY" | "XZ" | "YZ";
/**
 * @maxItems 32
 */
export type Features1 = string[];
export type Id14 = string;
export type Label10 = string | null;
/**
 * Unterdrückt: Schritt wird beim Aufbau übersprungen
 */
export type Suppressed8 = boolean;
/**
 * Druckvariante (z. B. Fase gegen Elefantenfuß, Tropfenbohrung): darf Passflächen des Teils nicht verändern (geprüft)
 */
export type PrintVariant8 = boolean;
export type Op8 = "pattern";
/**
 * @minItems 1
 * @maxItems 32
 */
export type Features2 = [string, ...string[]];
export type Kind1 = "linear" | "circular";
export type Direction2 = ("+X" | "-X" | "+Y" | "-Y" | "+Z" | "-Z") | null;
export type Spacing = Expr1 | null;
export type Direction21 = ("+X" | "-X" | "+Y" | "-Y" | "+Z" | "-Z") | null;
export type Count2 = Expr1 | null;
export type Spacing2 = Expr1 | null;
export type Axis2 = ("X" | "Y" | "Z") | null;
export type Center2 = [unknown, unknown, unknown] | null;
export type Id15 = string;
export type Label11 = string | null;
/**
 * Unterdrückt: Schritt wird beim Aufbau übersprungen
 */
export type Suppressed9 = boolean;
/**
 * Druckvariante (z. B. Fase gegen Elefantenfuß, Tropfenbohrung): darf Passflächen des Teils nicht verändern (geprüft)
 */
export type PrintVariant9 = boolean;
export type Op9 = "sweep" | "add_sweep" | "cut_sweep";
export type Transition = "round" | "right";
export type Id16 = string;
export type Label12 = string | null;
/**
 * Unterdrückt: Schritt wird beim Aufbau übersprungen
 */
export type Suppressed10 = boolean;
/**
 * Druckvariante (z. B. Fase gegen Elefantenfuß, Tropfenbohrung): darf Passflächen des Teils nicht verändern (geprüft)
 */
export type PrintVariant10 = boolean;
export type Op10 = "loft" | "add_loft" | "cut_loft";
/**
 * @minItems 2
 * @maxItems 12
 */
export type Sections =
  | [Sketch, Sketch]
  | [Sketch, Sketch, Sketch]
  | [Sketch, Sketch, Sketch, Sketch]
  | [Sketch, Sketch, Sketch, Sketch, Sketch]
  | [Sketch, Sketch, Sketch, Sketch, Sketch, Sketch]
  | [Sketch, Sketch, Sketch, Sketch, Sketch, Sketch, Sketch]
  | [Sketch, Sketch, Sketch, Sketch, Sketch, Sketch, Sketch, Sketch]
  | [Sketch, Sketch, Sketch, Sketch, Sketch, Sketch, Sketch, Sketch, Sketch]
  | [Sketch, Sketch, Sketch, Sketch, Sketch, Sketch, Sketch, Sketch, Sketch, Sketch]
  | [Sketch, Sketch, Sketch, Sketch, Sketch, Sketch, Sketch, Sketch, Sketch, Sketch, Sketch]
  | [Sketch, Sketch, Sketch, Sketch, Sketch, Sketch, Sketch, Sketch, Sketch, Sketch, Sketch, Sketch];
export type Ruled = boolean;
export type Id17 = string;
export type Label13 = string | null;
/**
 * Unterdrückt: Schritt wird beim Aufbau übersprungen
 */
export type Suppressed11 = boolean;
/**
 * Druckvariante (z. B. Fase gegen Elefantenfuß, Tropfenbohrung): darf Passflächen des Teils nicht verändern (geprüft)
 */
export type PrintVariant11 = boolean;
export type Op11 = "import";
export type File = string;
export type Sha256 = string;
export type Format = "step" | "stl" | "3mf";
/**
 * @minItems 3
 * @maxItems 3
 */
export type At7 = [unknown, unknown, unknown];
/**
 * Rücksprung: Aufbau endet nach diesem Schritt (Zeitachse)
 */
export type Rollback = string | null;
export type Item = string;
export type Version = string;
export type Name = string;
export type Category = string;
export type Variant = string | null;
export type Measured = string[];
/**
 * Passflächen: Druckvarianten dürfen sie nicht verändern (Prüfung beim Aufbau)
 *
 * @maxItems 20
 */
export type FitFaces =
  | []
  | [FaceSelector]
  | [FaceSelector, FaceSelector]
  | [FaceSelector, FaceSelector, FaceSelector]
  | [FaceSelector, FaceSelector, FaceSelector, FaceSelector]
  | [FaceSelector, FaceSelector, FaceSelector, FaceSelector, FaceSelector]
  | [FaceSelector, FaceSelector, FaceSelector, FaceSelector, FaceSelector, FaceSelector]
  | [FaceSelector, FaceSelector, FaceSelector, FaceSelector, FaceSelector, FaceSelector, FaceSelector]
  | [FaceSelector, FaceSelector, FaceSelector, FaceSelector, FaceSelector, FaceSelector, FaceSelector, FaceSelector]
  | [
      FaceSelector,
      FaceSelector,
      FaceSelector,
      FaceSelector,
      FaceSelector,
      FaceSelector,
      FaceSelector,
      FaceSelector,
      FaceSelector
    ]
  | [
      FaceSelector,
      FaceSelector,
      FaceSelector,
      FaceSelector,
      FaceSelector,
      FaceSelector,
      FaceSelector,
      FaceSelector,
      FaceSelector,
      FaceSelector
    ]
  | [
      FaceSelector,
      FaceSelector,
      FaceSelector,
      FaceSelector,
      FaceSelector,
      FaceSelector,
      FaceSelector,
      FaceSelector,
      FaceSelector,
      FaceSelector,
      FaceSelector
    ]
  | [
      FaceSelector,
      FaceSelector,
      FaceSelector,
      FaceSelector,
      FaceSelector,
      FaceSelector,
      FaceSelector,
      FaceSelector,
      FaceSelector,
      FaceSelector,
      FaceSelector,
      FaceSelector
    ]
  | [
      FaceSelector,
      FaceSelector,
      FaceSelector,
      FaceSelector,
      FaceSelector,
      FaceSelector,
      FaceSelector,
      FaceSelector,
      FaceSelector,
      FaceSelector,
      FaceSelector,
      FaceSelector,
      FaceSelector
    ]
  | [
      FaceSelector,
      FaceSelector,
      FaceSelector,
      FaceSelector,
      FaceSelector,
      FaceSelector,
      FaceSelector,
      FaceSelector,
      FaceSelector,
      FaceSelector,
      FaceSelector,
      FaceSelector,
      FaceSelector,
      FaceSelector
    ]
  | [
      FaceSelector,
      FaceSelector,
      FaceSelector,
      FaceSelector,
      FaceSelector,
      FaceSelector,
      FaceSelector,
      FaceSelector,
      FaceSelector,
      FaceSelector,
      FaceSelector,
      FaceSelector,
      FaceSelector,
      FaceSelector,
      FaceSelector
    ]
  | [
      FaceSelector,
      FaceSelector,
      FaceSelector,
      FaceSelector,
      FaceSelector,
      FaceSelector,
      FaceSelector,
      FaceSelector,
      FaceSelector,
      FaceSelector,
      FaceSelector,
      FaceSelector,
      FaceSelector,
      FaceSelector,
      FaceSelector,
      FaceSelector
    ]
  | [
      FaceSelector,
      FaceSelector,
      FaceSelector,
      FaceSelector,
      FaceSelector,
      FaceSelector,
      FaceSelector,
      FaceSelector,
      FaceSelector,
      FaceSelector,
      FaceSelector,
      FaceSelector,
      FaceSelector,
      FaceSelector,
      FaceSelector,
      FaceSelector,
      FaceSelector
    ]
  | [
      FaceSelector,
      FaceSelector,
      FaceSelector,
      FaceSelector,
      FaceSelector,
      FaceSelector,
      FaceSelector,
      FaceSelector,
      FaceSelector,
      FaceSelector,
      FaceSelector,
      FaceSelector,
      FaceSelector,
      FaceSelector,
      FaceSelector,
      FaceSelector,
      FaceSelector,
      FaceSelector
    ]
  | [
      FaceSelector,
      FaceSelector,
      FaceSelector,
      FaceSelector,
      FaceSelector,
      FaceSelector,
      FaceSelector,
      FaceSelector,
      FaceSelector,
      FaceSelector,
      FaceSelector,
      FaceSelector,
      FaceSelector,
      FaceSelector,
      FaceSelector,
      FaceSelector,
      FaceSelector,
      FaceSelector,
      FaceSelector
    ]
  | [
      FaceSelector,
      FaceSelector,
      FaceSelector,
      FaceSelector,
      FaceSelector,
      FaceSelector,
      FaceSelector,
      FaceSelector,
      FaceSelector,
      FaceSelector,
      FaceSelector,
      FaceSelector,
      FaceSelector,
      FaceSelector,
      FaceSelector,
      FaceSelector,
      FaceSelector,
      FaceSelector,
      FaceSelector,
      FaceSelector
    ];
/**
 * Verzweigungen der Zeitachse: inaktive Alternativen ab einem Schritt
 *
 * @maxItems 20
 */
export type Branches =
  | []
  | [TimelineBranch]
  | [TimelineBranch, TimelineBranch]
  | [TimelineBranch, TimelineBranch, TimelineBranch]
  | [TimelineBranch, TimelineBranch, TimelineBranch, TimelineBranch]
  | [TimelineBranch, TimelineBranch, TimelineBranch, TimelineBranch, TimelineBranch]
  | [TimelineBranch, TimelineBranch, TimelineBranch, TimelineBranch, TimelineBranch, TimelineBranch]
  | [TimelineBranch, TimelineBranch, TimelineBranch, TimelineBranch, TimelineBranch, TimelineBranch, TimelineBranch]
  | [
      TimelineBranch,
      TimelineBranch,
      TimelineBranch,
      TimelineBranch,
      TimelineBranch,
      TimelineBranch,
      TimelineBranch,
      TimelineBranch
    ]
  | [
      TimelineBranch,
      TimelineBranch,
      TimelineBranch,
      TimelineBranch,
      TimelineBranch,
      TimelineBranch,
      TimelineBranch,
      TimelineBranch,
      TimelineBranch
    ]
  | [
      TimelineBranch,
      TimelineBranch,
      TimelineBranch,
      TimelineBranch,
      TimelineBranch,
      TimelineBranch,
      TimelineBranch,
      TimelineBranch,
      TimelineBranch,
      TimelineBranch
    ]
  | [
      TimelineBranch,
      TimelineBranch,
      TimelineBranch,
      TimelineBranch,
      TimelineBranch,
      TimelineBranch,
      TimelineBranch,
      TimelineBranch,
      TimelineBranch,
      TimelineBranch,
      TimelineBranch
    ]
  | [
      TimelineBranch,
      TimelineBranch,
      TimelineBranch,
      TimelineBranch,
      TimelineBranch,
      TimelineBranch,
      TimelineBranch,
      TimelineBranch,
      TimelineBranch,
      TimelineBranch,
      TimelineBranch,
      TimelineBranch
    ]
  | [
      TimelineBranch,
      TimelineBranch,
      TimelineBranch,
      TimelineBranch,
      TimelineBranch,
      TimelineBranch,
      TimelineBranch,
      TimelineBranch,
      TimelineBranch,
      TimelineBranch,
      TimelineBranch,
      TimelineBranch,
      TimelineBranch
    ]
  | [
      TimelineBranch,
      TimelineBranch,
      TimelineBranch,
      TimelineBranch,
      TimelineBranch,
      TimelineBranch,
      TimelineBranch,
      TimelineBranch,
      TimelineBranch,
      TimelineBranch,
      TimelineBranch,
      TimelineBranch,
      TimelineBranch,
      TimelineBranch
    ]
  | [
      TimelineBranch,
      TimelineBranch,
      TimelineBranch,
      TimelineBranch,
      TimelineBranch,
      TimelineBranch,
      TimelineBranch,
      TimelineBranch,
      TimelineBranch,
      TimelineBranch,
      TimelineBranch,
      TimelineBranch,
      TimelineBranch,
      TimelineBranch,
      TimelineBranch
    ]
  | [
      TimelineBranch,
      TimelineBranch,
      TimelineBranch,
      TimelineBranch,
      TimelineBranch,
      TimelineBranch,
      TimelineBranch,
      TimelineBranch,
      TimelineBranch,
      TimelineBranch,
      TimelineBranch,
      TimelineBranch,
      TimelineBranch,
      TimelineBranch,
      TimelineBranch,
      TimelineBranch
    ]
  | [
      TimelineBranch,
      TimelineBranch,
      TimelineBranch,
      TimelineBranch,
      TimelineBranch,
      TimelineBranch,
      TimelineBranch,
      TimelineBranch,
      TimelineBranch,
      TimelineBranch,
      TimelineBranch,
      TimelineBranch,
      TimelineBranch,
      TimelineBranch,
      TimelineBranch,
      TimelineBranch,
      TimelineBranch
    ]
  | [
      TimelineBranch,
      TimelineBranch,
      TimelineBranch,
      TimelineBranch,
      TimelineBranch,
      TimelineBranch,
      TimelineBranch,
      TimelineBranch,
      TimelineBranch,
      TimelineBranch,
      TimelineBranch,
      TimelineBranch,
      TimelineBranch,
      TimelineBranch,
      TimelineBranch,
      TimelineBranch,
      TimelineBranch,
      TimelineBranch
    ]
  | [
      TimelineBranch,
      TimelineBranch,
      TimelineBranch,
      TimelineBranch,
      TimelineBranch,
      TimelineBranch,
      TimelineBranch,
      TimelineBranch,
      TimelineBranch,
      TimelineBranch,
      TimelineBranch,
      TimelineBranch,
      TimelineBranch,
      TimelineBranch,
      TimelineBranch,
      TimelineBranch,
      TimelineBranch,
      TimelineBranch,
      TimelineBranch
    ]
  | [
      TimelineBranch,
      TimelineBranch,
      TimelineBranch,
      TimelineBranch,
      TimelineBranch,
      TimelineBranch,
      TimelineBranch,
      TimelineBranch,
      TimelineBranch,
      TimelineBranch,
      TimelineBranch,
      TimelineBranch,
      TimelineBranch,
      TimelineBranch,
      TimelineBranch,
      TimelineBranch,
      TimelineBranch,
      TimelineBranch,
      TimelineBranch,
      TimelineBranch
    ];
export type Id18 = string;
export type Label14 = string;
export type Base2 = string;
/**
 * @maxItems 200
 */
export type Features3 = (
  | BoxFeature
  | CylinderFeature
  | HoleFeature
  | EdgeFeature
  | ExtrudeFeature
  | RevolveFeature
  | ShellFeature
  | MirrorFeature
  | PatternFeature
  | SweepFeature
  | LoftFeature
  | ImportFeature
)[];
/**
 * Name des aktiven Zweigs (Standard: Hauptzweig)
 */
export type BranchLabel = string | null;
/**
 * @maxItems 100
 */
export type Parts = Part[];
export type Id19 = string;
export type Label15 = string;
export type Min1 = number | null;
export type Max1 = number | null;
export type Hard = boolean;
export type Requirements = Requirement[];
export type Id20 = string;
export type Text = string;
export type ManualChecks = ManualCheck[];
/**
 * Mindestwandstärke für FDM-Hinweise in mm
 */
export type MinWall = number | null;
/**
 * Nutzbare Druckfläche B x T x H in mm
 */
export type Bed = [unknown, unknown, unknown] | null;
export type Id21 = string;
export type Label16 = string;
/**
 * @maxItems 500
 */
export type Members = string[];
/**
 * @maxItems 200
 */
export type Groups = Group[];
export type Id22 = string;
export type Part1 = string;
export type Label17 = string | null;
/**
 * @maxItems 500
 */
export type Instances = Instance[];
export type Id23 = string;
export type Label18 = string | null;
export type Type6 = "fixed" | "revolute" | "prismatic";
/**
 * Teil/Instanz, an dem das Gelenk hängt; leer = fest in der Welt
 */
export type Parent = string | null;
export type Child = string;
/**
 * @minItems 3
 * @maxItems 3
 */
export type Origin = [unknown, unknown, unknown];
/**
 * Gelenkachse in Montagelage
 */
export type Axis3 = "X" | "Y" | "Z" | "-X" | "-Y" | "-Z";
export type Min2 = number | null;
export type Max2 = number | null;
export type Joint1 = string;
export type Ratio = number;
export type Offset = number;
/**
 * Federrate: N/mm (Lineargelenk) bzw. N·mm/° (Drehgelenk)
 */
export type K = number;
/**
 * Gelenkwert bei entspannter Feder (mm bzw. °)
 */
export type Free = number;
/**
 * Herkunft der Federrate (Datenblatt, Messung)
 */
export type Source = string;
/**
 * @maxItems 200
 */
export type Joints = Joint[];
export type Id24 = string;
export type Label19 = string | null;
export type Joint2 = string;
export type Start1 = number;
export type End1 = number;
export type ReturnStroke = boolean;
export type Steps = number;
/**
 * Sekunden je Hub bei Wiedergabe (1×)
 */
export type Duration = number;
/**
 * Nur diese Paare prüfen; leer = alle mit einem bewegten Teil
 */
export type Pairs = [unknown, unknown][] | null;
/**
 * @maxItems 100
 */
export type Motions = Motion[];

export interface CADWorkbenchModelJsonSchemaVersion1 {
  schema_version: SchemaVersion;
  units: Units;
  parameters?: Parameters;
  parts?: Parts;
  requirements?: Requirements;
  manual_checks?: ManualChecks;
  settings?: Settings;
  assembly?: Assembly;
}
export interface Parameters {
  [k: string]: Parameter;
}
/**
 * This interface was referenced by `Parameters`'s JSON-Schema definition
 * via the `patternProperty` "^[a-z][a-z0-9_]{0,47}$".
 *
 * This interface was referenced by `CADWorkbenchModelJsonSchemaVersion1`'s JSON-Schema
 * via the `definition` "Parameter".
 */
export interface Parameter {
  value?: Value;
  expr?: Expr;
  min?: Min;
  max?: Max;
  locked?: Locked;
  kind?: Kind;
  label?: Label;
}
/**
 * This interface was referenced by `CADWorkbenchModelJsonSchemaVersion1`'s JSON-Schema
 * via the `definition` "Part".
 */
export interface Part {
  id: Id;
  label: Label1;
  role?: Role;
  color?: Color;
  material_label?: MaterialLabel;
  assembly_pose?: Pose | null;
  print_pose?: Pose | null;
  features: Features;
  rollback?: Rollback;
  /**
   * Bibliotheksbezug (Kauf-/Bestandsteil)
   */
  library?: LibraryRef | null;
  fit_faces?: FitFaces;
  branches?: Branches;
  branch_label?: BranchLabel;
}
/**
 * This interface was referenced by `CADWorkbenchModelJsonSchemaVersion1`'s JSON-Schema
 * via the `definition` "Pose".
 */
export interface Pose {
  rotation?: Rotation;
  translation?: Translation;
}
/**
 * This interface was referenced by `CADWorkbenchModelJsonSchemaVersion1`'s JSON-Schema
 * via the `definition` "BoxFeature".
 */
export interface BoxFeature {
  id: Id1;
  label?: Label2;
  suppressed?: Suppressed;
  print_variant?: PrintVariant;
  op: Op;
  size: Size;
  at?: At;
}
/**
 * This interface was referenced by `CADWorkbenchModelJsonSchemaVersion1`'s JSON-Schema
 * via the `definition` "CylinderFeature".
 */
export interface CylinderFeature {
  id: Id2;
  label?: Label3;
  suppressed?: Suppressed1;
  print_variant?: PrintVariant1;
  op: Op1;
  diameter: Expr1;
  height: Expr1;
  at?: At1;
  axis?: Axis;
}
/**
 * This interface was referenced by `CADWorkbenchModelJsonSchemaVersion1`'s JSON-Schema
 * via the `definition` "HoleFeature".
 */
export interface HoleFeature {
  id: Id3;
  label?: Label4;
  suppressed?: Suppressed2;
  print_variant?: PrintVariant2;
  op: Op2;
  diameter: Expr1;
  at: At2;
  direction?: Direction;
  depth?: Depth;
  through?: Through;
  sink?: Sink;
  sink_diameter?: SinkDiameter;
  sink_depth?: SinkDepth;
  sink_angle?: SinkAngle;
  teardrop?: Teardrop;
  teardrop_up?: TeardropUp;
}
/**
 * This interface was referenced by `CADWorkbenchModelJsonSchemaVersion1`'s JSON-Schema
 * via the `definition` "EdgeFeature".
 */
export interface EdgeFeature {
  id: Id4;
  label?: Label5;
  suppressed?: Suppressed3;
  print_variant?: PrintVariant3;
  op: Op3;
  size: Expr1;
  edges: EdgeSelector;
}
/**
 * Selektor am Körper unmittelbar vor der Operation.
 *
 * Beispiel: gerade Kante parallel Z bei X-Minimum und Y-Minimum, genau ein Treffer.
 * 'at' bezieht sich auf die Bounding-Box des Körpers vor der Operation ("min"/"max")
 * oder auf eine Koordinate in mm.
 *
 * This interface was referenced by `CADWorkbenchModelJsonSchemaVersion1`'s JSON-Schema
 * via the `definition` "EdgeSelector".
 */
export interface EdgeSelector {
  type?: Type;
  parallel: Parallel;
  at?: At3;
  radius?: Radius;
  count?: Count;
}
export interface At3 {
  [k: string]: "min" | "max" | Expr1;
}
/**
 * This interface was referenced by `CADWorkbenchModelJsonSchemaVersion1`'s JSON-Schema
 * via the `definition` "ExtrudeFeature".
 */
export interface ExtrudeFeature {
  id: Id5;
  label?: Label6;
  suppressed?: Suppressed4;
  print_variant?: PrintVariant4;
  op: Op4;
  sketch: Sketch;
  distance: Expr1;
  direction?: Direction1;
}
/**
 * This interface was referenced by `CADWorkbenchModelJsonSchemaVersion1`'s JSON-Schema
 * via the `definition` "Sketch".
 */
export interface Sketch {
  plane?: SketchPlane;
  entities?: Entities;
  constraints?: Constraints;
}
/**
 * Skizzenebene. XY: u=X, v=Y; XZ: u=X, v=Z; YZ: u=Y, v=Z. 'offset' ist die Weltkoordinate entlang der
 * Normalenachse (Z, Y bzw. X). Mit 'face' wird die Lage aus einer Fläche des Körpers bestimmt (assoziativ),
 * mit 'tilted' aus einer beliebig geneigten ebenen Fläche.
 *
 * This interface was referenced by `CADWorkbenchModelJsonSchemaVersion1`'s JSON-Schema
 * via the `definition` "SketchPlane".
 */
export interface SketchPlane {
  base?: Base;
  offset?: Expr1;
  face?: FaceSelector | null;
  tilted?: TiltedFace | null;
}
/**
 * Ebene Fläche senkrecht zu einer Achse am Körper vor dem Schritt (Bounding-Box min/max oder Koordinate).
 *
 * This interface was referenced by `CADWorkbenchModelJsonSchemaVersion1`'s JSON-Schema
 * via the `definition` "FaceSelector".
 */
export interface FaceSelector {
  normal: Normal;
  at?: At4;
}
/**
 * A-03: beliebig geneigte ebene Fläche. Gewählt wird die ebene Fläche des Körpers mit dieser (äußeren) Normale,
 * die `near` am nächsten liegt; Lage und Ausrichtung folgen der Fläche bei jedem Aufbau (assoziativ).
 * Skizzenachsen: u = Z × n (waagerecht), v = n × u; bei waagerechter Fläche u = X.
 *
 * This interface was referenced by `CADWorkbenchModelJsonSchemaVersion1`'s JSON-Schema
 * via the `definition` "TiltedFace".
 */
export interface TiltedFace {
  normal: Normal1;
  near: Near;
}
/**
 * This interface was referenced by `CADWorkbenchModelJsonSchemaVersion1`'s JSON-Schema
 * via the `definition` "SkPoint".
 */
export interface SkPoint {
  id: Id6;
  construction?: Construction;
  fixed?: Fixed;
  /**
   * Assoziativ projizierte Körperkante (nur Linie/Kreis)
   */
  source?: SkSource | null;
  type: Type1;
  at: At5;
}
/**
 * A-03: assoziative Projektion. Die Körperkante (Gerade oder Kreis) des Körpers vor dem Schritt, die `near`
 * (Weltpunkt bei der Auswahl) am nächsten liegt, wird bei jedem Aufbau neu in die Skizzenebene projiziert.
 *
 * This interface was referenced by `CADWorkbenchModelJsonSchemaVersion1`'s JSON-Schema
 * via the `definition` "SkSource".
 */
export interface SkSource {
  near: Near1;
}
/**
 * This interface was referenced by `CADWorkbenchModelJsonSchemaVersion1`'s JSON-Schema
 * via the `definition` "SkLine".
 */
export interface SkLine {
  id: Id7;
  construction?: Construction1;
  fixed?: Fixed1;
  /**
   * Assoziativ projizierte Körperkante (nur Linie/Kreis)
   */
  source?: SkSource | null;
  type: Type2;
  p1: P1;
  p2: P2;
}
/**
 * This interface was referenced by `CADWorkbenchModelJsonSchemaVersion1`'s JSON-Schema
 * via the `definition` "SkCircle".
 */
export interface SkCircle {
  id: Id8;
  construction?: Construction2;
  fixed?: Fixed2;
  /**
   * Assoziativ projizierte Körperkante (nur Linie/Kreis)
   */
  source?: SkSource | null;
  type: Type3;
  center: Center;
  r: R;
}
/**
 * Bogen gegen den Uhrzeigersinn von start nach end um center (Radius aus center–start).
 *
 * This interface was referenced by `CADWorkbenchModelJsonSchemaVersion1`'s JSON-Schema
 * via the `definition` "SkArc".
 */
export interface SkArc {
  id: Id9;
  construction?: Construction3;
  fixed?: Fixed3;
  /**
   * Assoziativ projizierte Körperkante (nur Linie/Kreis)
   */
  source?: SkSource | null;
  type: Type4;
  center: Center1;
  start: Start;
  end: End;
}
/**
 * This interface was referenced by `CADWorkbenchModelJsonSchemaVersion1`'s JSON-Schema
 * via the `definition` "SkConstraint".
 */
export interface SkConstraint {
  id: Id10;
  type: Type5;
  refs: Refs;
  value?: Value1;
  at?: At6;
}
/**
 * This interface was referenced by `CADWorkbenchModelJsonSchemaVersion1`'s JSON-Schema
 * via the `definition` "RevolveFeature".
 */
export interface RevolveFeature {
  id: Id11;
  label?: Label7;
  suppressed?: Suppressed5;
  print_variant?: PrintVariant5;
  op: Op5;
  sketch: Sketch;
  axis: Axis1;
  angle?: Expr1;
}
/**
 * Wandung: Körper aushöhlen. 'open' sind Flächen, die entfernt werden (leer = geschlossener Hohlkörper).
 *
 * This interface was referenced by `CADWorkbenchModelJsonSchemaVersion1`'s JSON-Schema
 * via the `definition` "ShellFeature".
 */
export interface ShellFeature {
  id: Id12;
  label?: Label8;
  suppressed?: Suppressed6;
  print_variant?: PrintVariant6;
  op: Op6;
  thickness: Expr1;
  open?: Open;
  side?: Side;
}
/**
 * Spiegeln: ohne 'features' wird der ganze Körper gespiegelt und vereinigt, sonst die Werkzeuge der genannten
 * früheren Schritte (Vereinigen/Abziehen/Bohrung wie im Original).
 *
 * This interface was referenced by `CADWorkbenchModelJsonSchemaVersion1`'s JSON-Schema
 * via the `definition` "MirrorFeature".
 */
export interface MirrorFeature {
  id: Id13;
  label?: Label9;
  suppressed?: Suppressed7;
  print_variant?: PrintVariant7;
  op: Op7;
  plane: MirrorPlane;
  features?: Features1;
}
/**
 * This interface was referenced by `CADWorkbenchModelJsonSchemaVersion1`'s JSON-Schema
 * via the `definition` "MirrorPlane".
 */
export interface MirrorPlane {
  base: Base1;
  offset?: Expr1;
}
/**
 * Muster der Werkzeuge früherer Schritte. linear: 'direction' (+ optional zweite Richtung); circular: um 'axis'
 * durch 'center', 'count' Exemplare über 'angle' Grad (360 = gleichmäßig verteilt, sonst Endexemplar auf 'angle').
 *
 * This interface was referenced by `CADWorkbenchModelJsonSchemaVersion1`'s JSON-Schema
 * via the `definition` "PatternFeature".
 */
export interface PatternFeature {
  id: Id14;
  label?: Label10;
  suppressed?: Suppressed8;
  print_variant?: PrintVariant8;
  op: Op8;
  features: Features2;
  kind: Kind1;
  count: Expr1;
  direction?: Direction2;
  spacing?: Spacing;
  direction2?: Direction21;
  count2?: Count2;
  spacing2?: Spacing2;
  axis?: Axis2;
  center?: Center2;
  angle?: Expr1;
}
/**
 * Profil (geschlossen) entlang eines Pfades (offene Kette aus Linien/Bögen einer zweiten Skizze).
 *
 * This interface was referenced by `CADWorkbenchModelJsonSchemaVersion1`'s JSON-Schema
 * via the `definition` "SweepFeature".
 */
export interface SweepFeature {
  id: Id15;
  label?: Label11;
  suppressed?: Suppressed9;
  print_variant?: PrintVariant9;
  op: Op9;
  sketch: Sketch;
  path: Sketch;
  transition?: Transition;
}
/**
 * Übergang durch ≥ 2 Querschnitte (je eine geschlossene Kontur ohne Loch), in der angegebenen Reihenfolge.
 *
 * This interface was referenced by `CADWorkbenchModelJsonSchemaVersion1`'s JSON-Schema
 * via the `definition` "LoftFeature".
 */
export interface LoftFeature {
  id: Id16;
  label?: Label12;
  suppressed?: Suppressed10;
  print_variant?: PrintVariant10;
  op: Op10;
  sections: Sections;
  ruled?: Ruled;
}
/**
 * Startkörper aus importierter Datei im Projektordner (imports/…), Inhalt per SHA-256 festgehalten.
 *
 * This interface was referenced by `CADWorkbenchModelJsonSchemaVersion1`'s JSON-Schema
 * via the `definition` "ImportFeature".
 */
export interface ImportFeature {
  id: Id17;
  label?: Label13;
  suppressed?: Suppressed11;
  print_variant?: PrintVariant11;
  op: Op11;
  file: File;
  sha256: Sha256;
  format: Format;
  scale?: Expr1;
  at?: At7;
}
/**
 * Herkunft aus der Bauteilbibliothek (Kaufteil). Werte stehen als Parameter <teil>_<wert> im Modell.
 *
 * This interface was referenced by `CADWorkbenchModelJsonSchemaVersion1`'s JSON-Schema
 * via the `definition` "LibraryRef".
 */
export interface LibraryRef {
  item: Item;
  version: Version;
  name: Name;
  category: Category;
  variant?: Variant;
  measured?: Measured;
}
/**
 * A-16: alternative Fortsetzung der Zeitachse ab Schritt `base` (nicht aktiv, wird nicht aufgebaut).
 *
 * This interface was referenced by `CADWorkbenchModelJsonSchemaVersion1`'s JSON-Schema
 * via the `definition` "TimelineBranch".
 */
export interface TimelineBranch {
  id: Id18;
  label: Label14;
  base: Base2;
  features?: Features3;
}
/**
 * This interface was referenced by `CADWorkbenchModelJsonSchemaVersion1`'s JSON-Schema
 * via the `definition` "Requirement".
 */
export interface Requirement {
  id: Id19;
  label: Label15;
  expr: Expr1;
  min?: Min1;
  max?: Max1;
  hard?: Hard;
}
/**
 * This interface was referenced by `CADWorkbenchModelJsonSchemaVersion1`'s JSON-Schema
 * via the `definition` "ManualCheck".
 */
export interface ManualCheck {
  id: Id20;
  text: Text;
}
/**
 * This interface was referenced by `CADWorkbenchModelJsonSchemaVersion1`'s JSON-Schema
 * via the `definition` "Settings".
 */
export interface Settings {
  min_wall?: MinWall;
  bed?: Bed;
}
/**
 * This interface was referenced by `CADWorkbenchModelJsonSchemaVersion1`'s JSON-Schema
 * via the `definition` "Assembly".
 */
export interface Assembly {
  groups?: Groups;
  instances?: Instances;
  joints?: Joints;
  motions?: Motions;
}
/**
 * Unterbaugruppe mit lokalem Bezugssystem: pose wirkt auf alle Mitglieder (Teile, Instanzen, Untergruppen).
 *
 * This interface was referenced by `CADWorkbenchModelJsonSchemaVersion1`'s JSON-Schema
 * via the `definition` "Group".
 */
export interface Group {
  id: Id21;
  label: Label16;
  members?: Members;
  pose?: Pose;
}
/**
 * Weitere Platzierung eines Teils (gleiche Geometrie, eigene Lage). Zählt in Stückliste und Kollision.
 *
 * This interface was referenced by `CADWorkbenchModelJsonSchemaVersion1`'s JSON-Schema
 * via the `definition` "Instance".
 */
export interface Instance {
  id: Id22;
  part: Part1;
  label?: Label17;
  pose?: Pose;
  /**
   * Eigene Drucklage dieser Instanz; leer = wie das Teil
   */
  print_pose?: Pose | null;
}
/**
 * This interface was referenced by `CADWorkbenchModelJsonSchemaVersion1`'s JSON-Schema
 * via the `definition` "Joint".
 */
export interface Joint {
  id: Id23;
  label?: Label18;
  type: Type6;
  parent?: Parent;
  child: Child;
  origin?: Origin;
  axis?: Axis3;
  value?: Expr1;
  min?: Min2;
  max?: Max2;
  /**
   * Gekoppelt: Wert = ratio * Wert(joint) + offset
   */
  coupled?: Coupling | null;
  spring?: Spring | null;
}
/**
 * This interface was referenced by `CADWorkbenchModelJsonSchemaVersion1`'s JSON-Schema
 * via the `definition` "Coupling".
 */
export interface Coupling {
  joint: Joint1;
  ratio?: Ratio;
  offset?: Offset;
}
/**
 * Lineare Feder: Lineargelenk F = k · (Wert − frei) [k in N/mm]; Drehgelenk (Drehfeder) M = k · (Winkel − frei)
 * [k in N·mm/°]. Ideal-linear, ohne Reibung und Dämpfung.
 *
 * This interface was referenced by `CADWorkbenchModelJsonSchemaVersion1`'s JSON-Schema
 * via the `definition` "Spring".
 */
export interface Spring {
  k: K;
  free?: Free;
  source?: Source;
}
/**
 * Antrieb: ein Gelenk fährt von start nach end (optional zurück), in steps Schritten.
 *
 * This interface was referenced by `CADWorkbenchModelJsonSchemaVersion1`'s JSON-Schema
 * via the `definition` "Motion".
 */
export interface Motion {
  id: Id24;
  label?: Label19;
  joint: Joint2;
  start: Start1;
  end: End1;
  return_stroke?: ReturnStroke;
  steps?: Steps;
  duration?: Duration;
  pairs?: Pairs;
}
