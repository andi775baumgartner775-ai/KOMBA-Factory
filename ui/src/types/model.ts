/* Automatisch aus dem JSON Schema erzeugt (npm run gen-types). Nicht von Hand bearbeiten. */

export type SchemaVersion = 1;
export type Units = "mm";
export type Value = number | null;
/**
 * Abgeleiteter Parameter (nur lesbar)
 */
export type Expr = Expr1 | null;
/**
 * Zahl, Parameterreferenz oder binärer Rechenausdruck (add, sub, mul, div)
 *
 * This interface was referenced by `CADWorkbenchModelJsonSchemaVersion1`'s JSON-Schema
 * via the `definition` "Expr".
 */
export type Expr1 =
  | number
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
  BoxFeature | CylinderFeature | HoleFeature | EdgeFeature | ExtrudeFeature | RevolveFeature,
  ...(BoxFeature | CylinderFeature | HoleFeature | EdgeFeature | ExtrudeFeature | RevolveFeature)[]
];
export type Id1 = string;
export type Label2 = string | null;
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
export type Op1 = "cylinder" | "add_cylinder" | "cut_cylinder";
/**
 * @minItems 3
 * @maxItems 3
 */
export type At1 = [unknown, unknown, unknown];
export type Axis = "X" | "Y" | "Z";
export type Id3 = string;
export type Label4 = string | null;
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
export type Id4 = string;
export type Label5 = string | null;
export type Op3 = "fillet" | "chamfer";
export type Type = "line";
export type Parallel = "X" | "Y" | "Z";
export type Count = number;
export type Id5 = string;
export type Label6 = string | null;
export type Op4 = "extrude" | "add_extrude" | "cut_extrude";
export type Base = "XY" | "XZ" | "YZ";
export type Normal = "+X" | "-X" | "+Y" | "-Y" | "+Z" | "-Z";
export type At4 = ("min" | "max") | Expr1;
export type Id6 = string;
/**
 * Hilfsgeometrie: nicht Teil des Profils
 */
export type Construction = boolean;
/**
 * Unbeweglich (z. B. projizierte Kante)
 */
export type Fixed = boolean;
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
export type Op5 = "revolve" | "add_revolve" | "cut_revolve";
/**
 * ID einer Linie der Skizze als Drehachse
 */
export type Axis1 = string;
/**
 * @maxItems 100
 */
export type Parts = Part[];
export type Id12 = string;
export type Label8 = string;
export type Min1 = number | null;
export type Max1 = number | null;
export type Hard = boolean;
export type Requirements = Requirement[];
export type Id13 = string;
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

export interface CADWorkbenchModelJsonSchemaVersion1 {
  schema_version: SchemaVersion;
  units: Units;
  parameters?: Parameters;
  parts?: Parts;
  requirements?: Requirements;
  manual_checks?: ManualChecks;
  settings?: Settings;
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
  op: Op2;
  diameter: Expr1;
  at: At2;
  direction?: Direction;
  depth?: Depth;
  through?: Through;
}
/**
 * This interface was referenced by `CADWorkbenchModelJsonSchemaVersion1`'s JSON-Schema
 * via the `definition` "EdgeFeature".
 */
export interface EdgeFeature {
  id: Id4;
  label?: Label5;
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
 * Normalenachse (Z, Y bzw. X). Mit 'face' wird die Lage aus einer Fläche des Körpers bestimmt (assoziativ).
 *
 * This interface was referenced by `CADWorkbenchModelJsonSchemaVersion1`'s JSON-Schema
 * via the `definition` "SketchPlane".
 */
export interface SketchPlane {
  base?: Base;
  offset?: Expr1;
  face?: FaceSelector | null;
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
 * This interface was referenced by `CADWorkbenchModelJsonSchemaVersion1`'s JSON-Schema
 * via the `definition` "SkPoint".
 */
export interface SkPoint {
  id: Id6;
  construction?: Construction;
  fixed?: Fixed;
  type: Type1;
  at: At5;
}
/**
 * This interface was referenced by `CADWorkbenchModelJsonSchemaVersion1`'s JSON-Schema
 * via the `definition` "SkLine".
 */
export interface SkLine {
  id: Id7;
  construction?: Construction1;
  fixed?: Fixed1;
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
  op: Op5;
  sketch: Sketch;
  axis: Axis1;
  angle?: Expr1;
}
/**
 * This interface was referenced by `CADWorkbenchModelJsonSchemaVersion1`'s JSON-Schema
 * via the `definition` "Requirement".
 */
export interface Requirement {
  id: Id12;
  label: Label8;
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
  id: Id13;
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
