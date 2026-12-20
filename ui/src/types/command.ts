export type Command =
  | AddParameter
  | SetParameter
  | SetParameterMeta
  | RemoveParameter
  | AddPart
  | UpdatePart
  | RemovePart
  | DuplicatePart
  | AddFeature
  | UpdateFeature
  | RemoveFeature
  | SetPose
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
 * Zahl, Parameterreferenz oder binärer Rechenausdruck (add, sub, mul, div)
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
  BoxFeature | CylinderFeature | HoleFeature | EdgeFeature | ExtrudeFeature | RevolveFeature,
  ...(BoxFeature | CylinderFeature | HoleFeature | EdgeFeature | ExtrudeFeature | RevolveFeature)[]
];
export type Id5 = string;
export type Label3 = string | null;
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
export type Op6 = "cylinder" | "add_cylinder" | "cut_cylinder";
/**
 * @minItems 3
 * @maxItems 3
 */
export type At1 = [unknown, unknown, unknown];
export type Axis = "X" | "Y" | "Z";
export type Id7 = string;
export type Label5 = string | null;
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
export type Id8 = string;
export type Label6 = string | null;
export type Op8 = "fillet" | "chamfer";
export type Type = "line";
export type Parallel = "X" | "Y" | "Z";
export type Count = number;
export type Id9 = string;
export type Label7 = string | null;
export type Op9 = "extrude" | "add_extrude" | "cut_extrude";
export type Base = "XY" | "XZ" | "YZ";
export type Normal = "+X" | "-X" | "+Y" | "-Y" | "+Z" | "-Z";
export type At4 = ("min" | "max") | Expr1;
export type Id10 = string;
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
export type Op10 = "revolve" | "add_revolve" | "cut_revolve";
/**
 * ID einer Linie der Skizze als Drehachse
 */
export type Axis1 = string;
export type Op11 = "update_part";
export type Id16 = string;
export type Label9 = string | null;
export type Role1 = ("print" | "reference") | null;
export type Color1 = string | null;
export type MaterialLabel1 = string | null;
export type Op12 = "remove_part";
export type Id17 = string;
export type Op13 = "duplicate_part";
export type Id18 = string;
export type NewId = string;
export type Label10 = string | null;
/**
 * @minItems 3
 * @maxItems 3
 */
export type Offset = [unknown, unknown, unknown];
export type Op14 = "add_feature";
export type Part1 = string;
export type Feature = BoxFeature | CylinderFeature | HoleFeature | EdgeFeature | ExtrudeFeature | RevolveFeature;
export type Op15 = "update_feature";
export type Part2 = string;
export type Id19 = string;
export type Op16 = "remove_feature";
export type Part3 = string;
export type Id20 = string;
export type Op17 = "set_pose";
export type Part4 = string;
export type Kind2 = "assembly" | "print";
export type Op18 = "set_settings";
/**
 * Mindestwandstärke für FDM-Hinweise in mm
 */
export type MinWall = number | null;
/**
 * Nutzbare Druckfläche B x T x H in mm
 */
export type Bed = [unknown, unknown, unknown] | null;
export type Op19 = "set_requirement";
export type Id21 = string;
export type Label11 = string;
export type Min2 = number | null;
export type Max2 = number | null;
export type Hard = boolean;
export type Op20 = "remove_requirement";
export type Id22 = string;
export type Op21 = "set_manual_check";
export type Id23 = string;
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
}
export interface Pose {
  rotation?: Rotation;
  translation?: Translation;
}
export interface BoxFeature {
  id: Id5;
  label?: Label3;
  op: Op5;
  size: Size;
  at?: At;
}
export interface CylinderFeature {
  id: Id6;
  label?: Label4;
  op: Op6;
  diameter: Expr1;
  height: Expr1;
  at?: At1;
  axis?: Axis;
}
export interface HoleFeature {
  id: Id7;
  label?: Label5;
  op: Op7;
  diameter: Expr1;
  at: At2;
  direction?: Direction;
  depth?: Depth;
  through?: Through;
}
export interface EdgeFeature {
  id: Id8;
  label?: Label6;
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
  count?: Count;
}
export interface At3 {
  [k: string]: "min" | "max" | Expr1;
}
export interface ExtrudeFeature {
  id: Id9;
  label?: Label7;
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
 * Normalenachse (Z, Y bzw. X). Mit 'face' wird die Lage aus einer Fläche des Körpers bestimmt (assoziativ).
 */
export interface SketchPlane {
  base?: Base;
  offset?: Expr1;
  face?: FaceSelector | null;
}
/**
 * Ebene Fläche senkrecht zu einer Achse am Körper vor dem Schritt (Bounding-Box min/max oder Koordinate).
 */
export interface FaceSelector {
  normal: Normal;
  at?: At4;
}
export interface SkPoint {
  id: Id10;
  construction?: Construction;
  fixed?: Fixed;
  type: Type1;
  at: At5;
}
export interface SkLine {
  id: Id11;
  construction?: Construction1;
  fixed?: Fixed1;
  type: Type2;
  p1: P1;
  p2: P2;
}
export interface SkCircle {
  id: Id12;
  construction?: Construction2;
  fixed?: Fixed2;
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
  op: Op10;
  sketch: Sketch;
  axis: Axis1;
  angle?: Expr1;
}
export interface UpdatePart {
  op: Op11;
  id: Id16;
  label?: Label9;
  role?: Role1;
  color?: Color1;
  material_label?: MaterialLabel1;
}
export interface RemovePart {
  op: Op12;
  id: Id17;
}
export interface DuplicatePart {
  op: Op13;
  id: Id18;
  new_id: NewId;
  label?: Label10;
  offset?: Offset;
}
export interface AddFeature {
  op: Op14;
  part: Part1;
  feature: Feature;
}
/**
 * Felder eines Features teilweise ersetzen. 'id' und 'op' sind unveränderlich.
 */
export interface UpdateFeature {
  op: Op15;
  part: Part2;
  id: Id19;
  set: Set;
}
export interface Set {
  [k: string]: unknown;
}
export interface RemoveFeature {
  op: Op16;
  part: Part3;
  id: Id20;
}
export interface SetPose {
  op: Op17;
  part: Part4;
  kind: Kind2;
  pose?: Pose | null;
}
/**
 * Nur UI.
 */
export interface SetSettings {
  op: Op18;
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
  op: Op19;
  requirement: Requirement;
}
export interface Requirement {
  id: Id21;
  label: Label11;
  expr: Expr1;
  min?: Min2;
  max?: Max2;
  hard?: Hard;
}
export interface RemoveRequirement {
  op: Op20;
  id: Id22;
}
export interface SetManualCheck {
  op: Op21;
  check: ManualCheck;
}
export interface ManualCheck {
  id: Id23;
  text: Text;
}
