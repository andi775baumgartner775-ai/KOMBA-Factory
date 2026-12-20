export type Command =
  | AddParameter
  | SetParameter
  | SetParameterMeta
  | RemoveParameter
  | AddPart
  | UpdatePart
  | RemovePart
  | DuplicatePart
  | TimelineBranchCmd
  | AddFeature
  | UpdateFeature
  | RemoveFeature
  | SetPose
  | SetAssemblyItem
  | RemoveAssemblyItem
  | SetJointValue
  | SetSettings
  | SetRequirement
  | RemoveRequirement
  | SetManualCheck;
export type Op = "add_parameter";
export type Id = string;
export type Value = number | null;
/**
 * Abgeleiteter Parameter (nur lesbar)
 */
export type Expr = Expr1 | null;
/**
 * Zahl, Parameterreferenz oder binärer Rechenausdruck (add, sub, mul, div). Beim Einlesen auch Formeltext wie "3*breite/4" – nur in Befehlen; gespeichert wird immer der Baum.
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
export type Op1 = "set_parameter";
export type Id1 = string;
export type Value1 = number;
export type Op2 = "set_parameter_meta";
export type Id2 = string;
export type Min1 = number | null;
export type Max1 = number | null;
export type Locked1 = boolean | null;
export type Label1 = string | null;
export type Kind1 = ("length" | "wall" | "clearance" | "angle" | "count" | "factor") | null;
export type ClearMin = boolean;
export type ClearMax = boolean;
export type Op3 = "remove_parameter";
export type Id3 = string;
export type Op4 = "add_part";
export type Id4 = string;
export type Label2 = string;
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
export type Id5 = string;
export type Label3 = string | null;
/**
 * Unterdrückt: Schritt wird beim Aufbau übersprungen
 */
export type Suppressed = boolean;
/**
 * Druckvariante (z. B. Fase gegen Elefantenfuß, Tropfenbohrung): darf Passflächen des Teils nicht verändern (geprüft)
 */
export type PrintVariant = boolean;
export type Op5 = "box" | "add_box" | "cut_box";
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
export type Id6 = string;
export type Label4 = string | null;
/**
 * Unterdrückt: Schritt wird beim Aufbau übersprungen
 */
export type Suppressed1 = boolean;
/**
 * Druckvariante (z. B. Fase gegen Elefantenfuß, Tropfenbohrung): darf Passflächen des Teils nicht verändern (geprüft)
 */
export type PrintVariant1 = boolean;
export type Op6 = "cylinder" | "add_cylinder" | "cut_cylinder";
/**
 * @minItems 3
 * @maxItems 3
 */
export type At1 = [unknown, unknown, unknown];
export type Axis = "X" | "Y" | "Z";
export type Id7 = string;
export type Label5 = string | null;
/**
 * Unterdrückt: Schritt wird beim Aufbau übersprungen
 */
export type Suppressed2 = boolean;
/**
 * Druckvariante (z. B. Fase gegen Elefantenfuß, Tropfenbohrung): darf Passflächen des Teils nicht verändern (geprüft)
 */
export type PrintVariant2 = boolean;
export type Op7 = "hole";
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
export type Id8 = string;
export type Label6 = string | null;
/**
 * Unterdrückt: Schritt wird beim Aufbau übersprungen
 */
export type Suppressed3 = boolean;
/**
 * Druckvariante (z. B. Fase gegen Elefantenfuß, Tropfenbohrung): darf Passflächen des Teils nicht verändern (geprüft)
 */
export type PrintVariant3 = boolean;
export type Op8 = "fillet" | "chamfer";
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
export type Id9 = string;
export type Label7 = string | null;
/**
 * Unterdrückt: Schritt wird beim Aufbau übersprungen
 */
export type Suppressed4 = boolean;
/**
 * Druckvariante (z. B. Fase gegen Elefantenfuß, Tropfenbohrung): darf Passflächen des Teils nicht verändern (geprüft)
 */
export type PrintVariant4 = boolean;
export type Op9 = "extrude" | "add_extrude" | "cut_extrude";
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
export type Id10 = string;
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
export type Id11 = string;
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
export type Id12 = string;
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
export type Id13 = string;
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
export type Id14 = string;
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
export type Value2 = Expr1 | null;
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
export type Id15 = string;
export type Label8 = string | null;
/**
 * Unterdrückt: Schritt wird beim Aufbau übersprungen
 */
export type Suppressed5 = boolean;
/**
 * Druckvariante (z. B. Fase gegen Elefantenfuß, Tropfenbohrung): darf Passflächen des Teils nicht verändern (geprüft)
 */
export type PrintVariant5 = boolean;
export type Op10 = "revolve" | "add_revolve" | "cut_revolve";
/**
 * ID einer Linie der Skizze als Drehachse
 */
export type Axis1 = string;
export type Id16 = string;
export type Label9 = string | null;
/**
 * Unterdrückt: Schritt wird beim Aufbau übersprungen
 */
export type Suppressed6 = boolean;
/**
 * Druckvariante (z. B. Fase gegen Elefantenfuß, Tropfenbohrung): darf Passflächen des Teils nicht verändern (geprüft)
 */
export type PrintVariant6 = boolean;
export type Op11 = "shell";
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
export type Id17 = string;
export type Label10 = string | null;
/**
 * Unterdrückt: Schritt wird beim Aufbau übersprungen
 */
export type Suppressed7 = boolean;
/**
 * Druckvariante (z. B. Fase gegen Elefantenfuß, Tropfenbohrung): darf Passflächen des Teils nicht verändern (geprüft)
 */
export type PrintVariant7 = boolean;
export type Op12 = "mirror";
export type Base1 = "XY" | "XZ" | "YZ";
/**
 * @maxItems 32
 */
export type Features1 = string[];
export type Id18 = string;
export type Label11 = string | null;
/**
 * Unterdrückt: Schritt wird beim Aufbau übersprungen
 */
export type Suppressed8 = boolean;
/**
 * Druckvariante (z. B. Fase gegen Elefantenfuß, Tropfenbohrung): darf Passflächen des Teils nicht verändern (geprüft)
 */
export type PrintVariant8 = boolean;
export type Op13 = "pattern";
/**
 * @minItems 1
 * @maxItems 32
 */
export type Features2 = [string, ...string[]];
export type Kind2 = "linear" | "circular";
export type Direction2 = ("+X" | "-X" | "+Y" | "-Y" | "+Z" | "-Z") | null;
export type Spacing = Expr1 | null;
export type Direction21 = ("+X" | "-X" | "+Y" | "-Y" | "+Z" | "-Z") | null;
export type Count2 = Expr1 | null;
export type Spacing2 = Expr1 | null;
export type Axis2 = ("X" | "Y" | "Z") | null;
export type Center2 = [unknown, unknown, unknown] | null;
export type Id19 = string;
export type Label12 = string | null;
/**
 * Unterdrückt: Schritt wird beim Aufbau übersprungen
 */
export type Suppressed9 = boolean;
/**
 * Druckvariante (z. B. Fase gegen Elefantenfuß, Tropfenbohrung): darf Passflächen des Teils nicht verändern (geprüft)
 */
export type PrintVariant9 = boolean;
export type Op14 = "sweep" | "add_sweep" | "cut_sweep";
export type Transition = "round" | "right";
export type Id20 = string;
export type Label13 = string | null;
/**
 * Unterdrückt: Schritt wird beim Aufbau übersprungen
 */
export type Suppressed10 = boolean;
/**
 * Druckvariante (z. B. Fase gegen Elefantenfuß, Tropfenbohrung): darf Passflächen des Teils nicht verändern (geprüft)
 */
export type PrintVariant10 = boolean;
export type Op15 = "loft" | "add_loft" | "cut_loft";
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
export type Id21 = string;
export type Label14 = string | null;
/**
 * Unterdrückt: Schritt wird beim Aufbau übersprungen
 */
export type Suppressed11 = boolean;
/**
 * Druckvariante (z. B. Fase gegen Elefantenfuß, Tropfenbohrung): darf Passflächen des Teils nicht verändern (geprüft)
 */
export type PrintVariant11 = boolean;
export type Op16 = "import";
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
export type Id22 = string;
export type Label15 = string;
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
export type Op17 = "update_part";
export type Id23 = string;
export type Label16 = string | null;
export type Role1 = ("print" | "reference") | null;
export type Color1 = string | null;
export type MaterialLabel1 = string | null;
/**
 * Rücksprung auf diesen Schritt; "" hebt ihn auf
 */
export type Rollback1 = string | "" | null;
/**
 * Bibliotheksbezug ersetzen (Tausch)
 */
export type Library = {
  [k: string]: unknown;
} | null;
/**
 * Passflächen ersetzen ([] = keine)
 */
export type FitFaces1 =
  | []
  | [
      {
        [k: string]: unknown;
      }
    ]
  | [
      {
        [k: string]: unknown;
      },
      {
        [k: string]: unknown;
      }
    ]
  | [
      {
        [k: string]: unknown;
      },
      {
        [k: string]: unknown;
      },
      {
        [k: string]: unknown;
      }
    ]
  | [
      {
        [k: string]: unknown;
      },
      {
        [k: string]: unknown;
      },
      {
        [k: string]: unknown;
      },
      {
        [k: string]: unknown;
      }
    ]
  | [
      {
        [k: string]: unknown;
      },
      {
        [k: string]: unknown;
      },
      {
        [k: string]: unknown;
      },
      {
        [k: string]: unknown;
      },
      {
        [k: string]: unknown;
      }
    ]
  | [
      {
        [k: string]: unknown;
      },
      {
        [k: string]: unknown;
      },
      {
        [k: string]: unknown;
      },
      {
        [k: string]: unknown;
      },
      {
        [k: string]: unknown;
      },
      {
        [k: string]: unknown;
      }
    ]
  | [
      {
        [k: string]: unknown;
      },
      {
        [k: string]: unknown;
      },
      {
        [k: string]: unknown;
      },
      {
        [k: string]: unknown;
      },
      {
        [k: string]: unknown;
      },
      {
        [k: string]: unknown;
      },
      {
        [k: string]: unknown;
      }
    ]
  | [
      {
        [k: string]: unknown;
      },
      {
        [k: string]: unknown;
      },
      {
        [k: string]: unknown;
      },
      {
        [k: string]: unknown;
      },
      {
        [k: string]: unknown;
      },
      {
        [k: string]: unknown;
      },
      {
        [k: string]: unknown;
      },
      {
        [k: string]: unknown;
      }
    ]
  | [
      {
        [k: string]: unknown;
      },
      {
        [k: string]: unknown;
      },
      {
        [k: string]: unknown;
      },
      {
        [k: string]: unknown;
      },
      {
        [k: string]: unknown;
      },
      {
        [k: string]: unknown;
      },
      {
        [k: string]: unknown;
      },
      {
        [k: string]: unknown;
      },
      {
        [k: string]: unknown;
      }
    ]
  | [
      {
        [k: string]: unknown;
      },
      {
        [k: string]: unknown;
      },
      {
        [k: string]: unknown;
      },
      {
        [k: string]: unknown;
      },
      {
        [k: string]: unknown;
      },
      {
        [k: string]: unknown;
      },
      {
        [k: string]: unknown;
      },
      {
        [k: string]: unknown;
      },
      {
        [k: string]: unknown;
      },
      {
        [k: string]: unknown;
      }
    ]
  | [
      {
        [k: string]: unknown;
      },
      {
        [k: string]: unknown;
      },
      {
        [k: string]: unknown;
      },
      {
        [k: string]: unknown;
      },
      {
        [k: string]: unknown;
      },
      {
        [k: string]: unknown;
      },
      {
        [k: string]: unknown;
      },
      {
        [k: string]: unknown;
      },
      {
        [k: string]: unknown;
      },
      {
        [k: string]: unknown;
      },
      {
        [k: string]: unknown;
      }
    ]
  | [
      {
        [k: string]: unknown;
      },
      {
        [k: string]: unknown;
      },
      {
        [k: string]: unknown;
      },
      {
        [k: string]: unknown;
      },
      {
        [k: string]: unknown;
      },
      {
        [k: string]: unknown;
      },
      {
        [k: string]: unknown;
      },
      {
        [k: string]: unknown;
      },
      {
        [k: string]: unknown;
      },
      {
        [k: string]: unknown;
      },
      {
        [k: string]: unknown;
      },
      {
        [k: string]: unknown;
      }
    ]
  | [
      {
        [k: string]: unknown;
      },
      {
        [k: string]: unknown;
      },
      {
        [k: string]: unknown;
      },
      {
        [k: string]: unknown;
      },
      {
        [k: string]: unknown;
      },
      {
        [k: string]: unknown;
      },
      {
        [k: string]: unknown;
      },
      {
        [k: string]: unknown;
      },
      {
        [k: string]: unknown;
      },
      {
        [k: string]: unknown;
      },
      {
        [k: string]: unknown;
      },
      {
        [k: string]: unknown;
      },
      {
        [k: string]: unknown;
      }
    ]
  | [
      {
        [k: string]: unknown;
      },
      {
        [k: string]: unknown;
      },
      {
        [k: string]: unknown;
      },
      {
        [k: string]: unknown;
      },
      {
        [k: string]: unknown;
      },
      {
        [k: string]: unknown;
      },
      {
        [k: string]: unknown;
      },
      {
        [k: string]: unknown;
      },
      {
        [k: string]: unknown;
      },
      {
        [k: string]: unknown;
      },
      {
        [k: string]: unknown;
      },
      {
        [k: string]: unknown;
      },
      {
        [k: string]: unknown;
      },
      {
        [k: string]: unknown;
      }
    ]
  | [
      {
        [k: string]: unknown;
      },
      {
        [k: string]: unknown;
      },
      {
        [k: string]: unknown;
      },
      {
        [k: string]: unknown;
      },
      {
        [k: string]: unknown;
      },
      {
        [k: string]: unknown;
      },
      {
        [k: string]: unknown;
      },
      {
        [k: string]: unknown;
      },
      {
        [k: string]: unknown;
      },
      {
        [k: string]: unknown;
      },
      {
        [k: string]: unknown;
      },
      {
        [k: string]: unknown;
      },
      {
        [k: string]: unknown;
      },
      {
        [k: string]: unknown;
      },
      {
        [k: string]: unknown;
      }
    ]
  | [
      {
        [k: string]: unknown;
      },
      {
        [k: string]: unknown;
      },
      {
        [k: string]: unknown;
      },
      {
        [k: string]: unknown;
      },
      {
        [k: string]: unknown;
      },
      {
        [k: string]: unknown;
      },
      {
        [k: string]: unknown;
      },
      {
        [k: string]: unknown;
      },
      {
        [k: string]: unknown;
      },
      {
        [k: string]: unknown;
      },
      {
        [k: string]: unknown;
      },
      {
        [k: string]: unknown;
      },
      {
        [k: string]: unknown;
      },
      {
        [k: string]: unknown;
      },
      {
        [k: string]: unknown;
      },
      {
        [k: string]: unknown;
      }
    ]
  | [
      {
        [k: string]: unknown;
      },
      {
        [k: string]: unknown;
      },
      {
        [k: string]: unknown;
      },
      {
        [k: string]: unknown;
      },
      {
        [k: string]: unknown;
      },
      {
        [k: string]: unknown;
      },
      {
        [k: string]: unknown;
      },
      {
        [k: string]: unknown;
      },
      {
        [k: string]: unknown;
      },
      {
        [k: string]: unknown;
      },
      {
        [k: string]: unknown;
      },
      {
        [k: string]: unknown;
      },
      {
        [k: string]: unknown;
      },
      {
        [k: string]: unknown;
      },
      {
        [k: string]: unknown;
      },
      {
        [k: string]: unknown;
      },
      {
        [k: string]: unknown;
      }
    ]
  | [
      {
        [k: string]: unknown;
      },
      {
        [k: string]: unknown;
      },
      {
        [k: string]: unknown;
      },
      {
        [k: string]: unknown;
      },
      {
        [k: string]: unknown;
      },
      {
        [k: string]: unknown;
      },
      {
        [k: string]: unknown;
      },
      {
        [k: string]: unknown;
      },
      {
        [k: string]: unknown;
      },
      {
        [k: string]: unknown;
      },
      {
        [k: string]: unknown;
      },
      {
        [k: string]: unknown;
      },
      {
        [k: string]: unknown;
      },
      {
        [k: string]: unknown;
      },
      {
        [k: string]: unknown;
      },
      {
        [k: string]: unknown;
      },
      {
        [k: string]: unknown;
      },
      {
        [k: string]: unknown;
      }
    ]
  | [
      {
        [k: string]: unknown;
      },
      {
        [k: string]: unknown;
      },
      {
        [k: string]: unknown;
      },
      {
        [k: string]: unknown;
      },
      {
        [k: string]: unknown;
      },
      {
        [k: string]: unknown;
      },
      {
        [k: string]: unknown;
      },
      {
        [k: string]: unknown;
      },
      {
        [k: string]: unknown;
      },
      {
        [k: string]: unknown;
      },
      {
        [k: string]: unknown;
      },
      {
        [k: string]: unknown;
      },
      {
        [k: string]: unknown;
      },
      {
        [k: string]: unknown;
      },
      {
        [k: string]: unknown;
      },
      {
        [k: string]: unknown;
      },
      {
        [k: string]: unknown;
      },
      {
        [k: string]: unknown;
      },
      {
        [k: string]: unknown;
      }
    ]
  | [
      {
        [k: string]: unknown;
      },
      {
        [k: string]: unknown;
      },
      {
        [k: string]: unknown;
      },
      {
        [k: string]: unknown;
      },
      {
        [k: string]: unknown;
      },
      {
        [k: string]: unknown;
      },
      {
        [k: string]: unknown;
      },
      {
        [k: string]: unknown;
      },
      {
        [k: string]: unknown;
      },
      {
        [k: string]: unknown;
      },
      {
        [k: string]: unknown;
      },
      {
        [k: string]: unknown;
      },
      {
        [k: string]: unknown;
      },
      {
        [k: string]: unknown;
      },
      {
        [k: string]: unknown;
      },
      {
        [k: string]: unknown;
      },
      {
        [k: string]: unknown;
      },
      {
        [k: string]: unknown;
      },
      {
        [k: string]: unknown;
      },
      {
        [k: string]: unknown;
      }
    ]
  | null;
export type Op18 = "remove_part";
export type Id24 = string;
export type Op19 = "duplicate_part";
export type Id25 = string;
export type NewId = string;
export type Label17 = string | null;
/**
 * @minItems 3
 * @maxItems 3
 */
export type Offset = [unknown, unknown, unknown];
export type Op20 = "timeline_branch";
export type Part1 = string;
export type Action = "create" | "switch" | "rename" | "remove";
export type Branch = string | null;
export type Base3 = string | null;
export type Label18 = string | null;
export type CopyTail = boolean;
export type Op21 = "add_feature";
export type Part2 = string;
export type Feature =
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
  | ImportFeature;
export type Op22 = "update_feature";
export type Part3 = string;
export type Id26 = string;
export type Op23 = "remove_feature";
export type Part4 = string;
export type Id27 = string;
export type Op24 = "set_pose";
export type Part5 = string;
export type Kind3 = "assembly" | "print";
export type Op25 = "set_assembly_item";
export type Kind4 = "group" | "instance" | "joint" | "motion";
export type Op26 = "remove_assembly_item";
export type Kind5 = "group" | "instance" | "joint" | "motion";
export type Id28 = string;
export type Op27 = "set_joint_value";
export type Id29 = string;
export type Op28 = "set_settings";
/**
 * Mindestwandstärke für FDM-Hinweise in mm
 */
export type MinWall = number | null;
/**
 * Nutzbare Druckfläche B x T x H in mm
 */
export type Bed = [unknown, unknown, unknown] | null;
export type Op29 = "set_requirement";
export type Id30 = string;
export type Label19 = string;
export type Min2 = number | null;
export type Max2 = number | null;
export type Hard = boolean;
export type Op30 = "remove_requirement";
export type Id31 = string;
export type Op31 = "set_manual_check";
export type Id32 = string;
export type Text = string;

export interface AddParameter {
  op: Op;
  id: Id;
  parameter: Parameter;
}
export interface Parameter {
  value?: Value;
  expr?: Expr;
  min?: Min;
  max?: Max;
  locked?: Locked;
  kind?: Kind;
  label?: Label;
}
export interface SetParameter {
  op: Op1;
  id: Id1;
  value: Value1;
}
/**
 * Nur UI: Grenzen, Sperre, Bezeichnung, Art.
 */
export interface SetParameterMeta {
  op: Op2;
  id: Id2;
  min?: Min1;
  max?: Max1;
  locked?: Locked1;
  label?: Label1;
  kind?: Kind1;
  clear_min?: ClearMin;
  clear_max?: ClearMax;
}
export interface RemoveParameter {
  op: Op3;
  id: Id3;
}
export interface AddPart {
  op: Op4;
  part: Part;
}
export interface Part {
  id: Id4;
  label: Label2;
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
export interface Pose {
  rotation?: Rotation;
  translation?: Translation;
}
export interface BoxFeature {
  id: Id5;
  label?: Label3;
  suppressed?: Suppressed;
  print_variant?: PrintVariant;
  op: Op5;
  size: Size;
  at?: At;
}
export interface CylinderFeature {
  id: Id6;
  label?: Label4;
  suppressed?: Suppressed1;
  print_variant?: PrintVariant1;
  op: Op6;
  diameter: Expr1;
  height: Expr1;
  at?: At1;
  axis?: Axis;
}
export interface HoleFeature {
  id: Id7;
  label?: Label5;
  suppressed?: Suppressed2;
  print_variant?: PrintVariant2;
  op: Op7;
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
export interface EdgeFeature {
  id: Id8;
  label?: Label6;
  suppressed?: Suppressed3;
  print_variant?: PrintVariant3;
  op: Op8;
  size: Expr1;
  edges: EdgeSelector;
}
/**
 * Selektor am Körper unmittelbar vor der Operation.
 *
 * Beispiel: gerade Kante parallel Z bei X-Minimum und Y-Minimum, genau ein Treffer.
 * 'at' bezieht sich auf die Bounding-Box des Körpers vor der Operation ("min"/"max")
 * oder auf eine Koordinate in mm.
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
export interface ExtrudeFeature {
  id: Id9;
  label?: Label7;
  suppressed?: Suppressed4;
  print_variant?: PrintVariant4;
  op: Op9;
  sketch: Sketch;
  distance: Expr1;
  direction?: Direction1;
}
export interface Sketch {
  plane?: SketchPlane;
  entities?: Entities;
  constraints?: Constraints;
}
/**
 * Skizzenebene. XY: u=X, v=Y; XZ: u=X, v=Z; YZ: u=Y, v=Z. 'offset' ist die Weltkoordinate entlang der
 * Normalenachse (Z, Y bzw. X). Mit 'face' wird die Lage aus einer Fläche des Körpers bestimmt (assoziativ),
 * mit 'tilted' aus einer beliebig geneigten ebenen Fläche.
 */
export interface SketchPlane {
  base?: Base;
  offset?: Expr1;
  face?: FaceSelector | null;
  tilted?: TiltedFace | null;
}
/**
 * Ebene Fläche senkrecht zu einer Achse am Körper vor dem Schritt (Bounding-Box min/max oder Koordinate).
 */
export interface FaceSelector {
  normal: Normal;
  at?: At4;
}
/**
 * A-03: beliebig geneigte ebene Fläche. Gewählt wird die ebene Fläche des Körpers mit dieser (äußeren) Normale,
 * die `near` am nächsten liegt; Lage und Ausrichtung folgen der Fläche bei jedem Aufbau (assoziativ).
 * Skizzenachsen: u = Z × n (waagerecht), v = n × u; bei waagerechter Fläche u = X.
 */
export interface TiltedFace {
  normal: Normal1;
  near: Near;
}
export interface SkPoint {
  id: Id10;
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
 */
export interface SkSource {
  near: Near1;
}
export interface SkLine {
  id: Id11;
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
export interface SkCircle {
  id: Id12;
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
 */
export interface SkArc {
  id: Id13;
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
export interface SkConstraint {
  id: Id14;
  type: Type5;
  refs: Refs;
  value?: Value2;
  at?: At6;
}
export interface RevolveFeature {
  id: Id15;
  label?: Label8;
  suppressed?: Suppressed5;
  print_variant?: PrintVariant5;
  op: Op10;
  sketch: Sketch;
  axis: Axis1;
  angle?: Expr1;
}
/**
 * Wandung: Körper aushöhlen. 'open' sind Flächen, die entfernt werden (leer = geschlossener Hohlkörper).
 */
export interface ShellFeature {
  id: Id16;
  label?: Label9;
  suppressed?: Suppressed6;
  print_variant?: PrintVariant6;
  op: Op11;
  thickness: Expr1;
  open?: Open;
  side?: Side;
}
/**
 * Spiegeln: ohne 'features' wird der ganze Körper gespiegelt und vereinigt, sonst die Werkzeuge der genannten
 * früheren Schritte (Vereinigen/Abziehen/Bohrung wie im Original).
 */
export interface MirrorFeature {
  id: Id17;
  label?: Label10;
  suppressed?: Suppressed7;
  print_variant?: PrintVariant7;
  op: Op12;
  plane: MirrorPlane;
  features?: Features1;
}
export interface MirrorPlane {
  base: Base1;
  offset?: Expr1;
}
/**
 * Muster der Werkzeuge früherer Schritte. linear: 'direction' (+ optional zweite Richtung); circular: um 'axis'
 * durch 'center', 'count' Exemplare über 'angle' Grad (360 = gleichmäßig verteilt, sonst Endexemplar auf 'angle').
 */
export interface PatternFeature {
  id: Id18;
  label?: Label11;
  suppressed?: Suppressed8;
  print_variant?: PrintVariant8;
  op: Op13;
  features: Features2;
  kind: Kind2;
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
 */
export interface SweepFeature {
  id: Id19;
  label?: Label12;
  suppressed?: Suppressed9;
  print_variant?: PrintVariant9;
  op: Op14;
  sketch: Sketch;
  path: Sketch;
  transition?: Transition;
}
/**
 * Übergang durch ≥ 2 Querschnitte (je eine geschlossene Kontur ohne Loch), in der angegebenen Reihenfolge.
 */
export interface LoftFeature {
  id: Id20;
  label?: Label13;
  suppressed?: Suppressed10;
  print_variant?: PrintVariant10;
  op: Op15;
  sections: Sections;
  ruled?: Ruled;
}
/**
 * Startkörper aus importierter Datei im Projektordner (imports/…), Inhalt per SHA-256 festgehalten.
 */
export interface ImportFeature {
  id: Id21;
  label?: Label14;
  suppressed?: Suppressed11;
  print_variant?: PrintVariant11;
  op: Op16;
  file: File;
  sha256: Sha256;
  format: Format;
  scale?: Expr1;
  at?: At7;
}
/**
 * Herkunft aus der Bauteilbibliothek (Kaufteil). Werte stehen als Parameter <teil>_<wert> im Modell.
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
 */
export interface TimelineBranch {
  id: Id22;
  label: Label15;
  base: Base2;
  features?: Features3;
}
export interface UpdatePart {
  op: Op17;
  id: Id23;
  label?: Label16;
  role?: Role1;
  color?: Color1;
  material_label?: MaterialLabel1;
  rollback?: Rollback1;
  library?: Library;
  fit_faces?: FitFaces1;
}
export interface RemovePart {
  op: Op18;
  id: Id24;
}
export interface DuplicatePart {
  op: Op19;
  id: Id25;
  new_id: NewId;
  label?: Label17;
  offset?: Offset;
}
/**
 * A-16: Zeitachse verzweigen. create: Alternative ab Schritt `base` anlegen (Kopie der aktuellen Fortsetzung oder leer);
 * switch: Zweig aktivieren (die bisherige Fortsetzung wird selbst zum Zweig); rename; remove (nur inaktive).
 */
export interface TimelineBranchCmd {
  op: Op20;
  part: Part1;
  action: Action;
  branch?: Branch;
  base?: Base3;
  label?: Label18;
  copy_tail?: CopyTail;
}
export interface AddFeature {
  op: Op21;
  part: Part2;
  feature: Feature;
}
/**
 * Felder eines Features teilweise ersetzen. 'id' und 'op' sind unveränderlich.
 */
export interface UpdateFeature {
  op: Op22;
  part: Part3;
  id: Id26;
  set: Set;
}
export interface Set {
  [k: string]: unknown;
}
export interface RemoveFeature {
  op: Op23;
  part: Part4;
  id: Id27;
}
export interface SetPose {
  op: Op24;
  part: Part5;
  kind: Kind3;
  pose?: Pose | null;
}
/**
 * Baugruppe, Instanz, Gelenk oder Bewegung anlegen oder ersetzen (gleiche ID).
 */
export interface SetAssemblyItem {
  op: Op25;
  kind: Kind4;
  item: Item1;
}
export interface Item1 {
  [k: string]: unknown;
}
export interface RemoveAssemblyItem {
  op: Op26;
  kind: Kind5;
  id: Id28;
}
/**
 * Gelenkstellung speichern (Montagelage der Kette).
 */
export interface SetJointValue {
  op: Op27;
  id: Id29;
  value: Expr1;
}
/**
 * Nur UI.
 */
export interface SetSettings {
  op: Op28;
  settings: Settings;
}
export interface Settings {
  min_wall?: MinWall;
  bed?: Bed;
}
/**
 * Nur UI: Anforderung anlegen oder ersetzen.
 */
export interface SetRequirement {
  op: Op29;
  requirement: Requirement;
}
export interface Requirement {
  id: Id30;
  label: Label19;
  expr: Expr1;
  min?: Min2;
  max?: Max2;
  hard?: Hard;
}
export interface RemoveRequirement {
  op: Op30;
  id: Id31;
}
export interface SetManualCheck {
  op: Op31;
  check: ManualCheck;
}
export interface ManualCheck {
  id: Id32;
  text: Text;
}
