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
 * Zahl, Parameterreferenz oder binaerer Rechenausdruck (add, sub, mul, div)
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
  BoxFeature | CylinderFeature | HoleFeature | EdgeFeature | ProfileFeature | SphereFeature | ImportFeature,
  ...(BoxFeature | CylinderFeature | HoleFeature | EdgeFeature | ProfileFeature | SphereFeature | ImportFeature)[]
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
 * Startpunkt auf der Bohrachse. Bei durchgehender Bohrung zaehlen nur die Koordinaten quer zur Achse.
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
export type Op9 = "prism" | "add_prism" | "cut_prism" | "revolve" | "add_revolve" | "cut_revolve";
/**
 * @minItems 3
 * @maxItems 512
 */
export type Points = [[unknown, unknown], [unknown, unknown], [unknown, unknown], ...[unknown, unknown][]];
export type Height = Expr1 | null;
/**
 * @minItems 3
 * @maxItems 3
 */
export type At4 = [unknown, unknown, unknown];
export type Id10 = string;
export type Label8 = string | null;
export type Op10 = "sphere" | "add_sphere" | "cut_sphere";
/**
 * @minItems 3
 * @maxItems 3
 */
export type At5 = [unknown, unknown, unknown];
export type Id11 = string;
export type Label9 = string | null;
export type Op11 = "step" | "stl";
export type Data = string;
export type Solid = number | null;
/**
 * @minItems 3
 * @maxItems 3
 */
export type At6 = [unknown, unknown, unknown];
export type Op12 = "update_part";
export type Id12 = string;
export type Label10 = string | null;
export type Role1 = ("print" | "reference") | null;
export type Color1 = string | null;
export type MaterialLabel1 = string | null;
export type Op13 = "remove_part";
export type Id13 = string;
export type Op14 = "duplicate_part";
export type Id14 = string;
export type NewId = string;
export type Label11 = string | null;
/**
 * @minItems 3
 * @maxItems 3
 */
export type Offset = [unknown, unknown, unknown];
export type Op15 = "add_feature";
export type Part1 = string;
export type Feature =
  BoxFeature | CylinderFeature | HoleFeature | EdgeFeature | ProfileFeature | SphereFeature | ImportFeature;
export type Op16 = "update_feature";
export type Part2 = string;
export type Id15 = string;
export type Op17 = "remove_feature";
export type Part3 = string;
export type Id16 = string;
export type Op18 = "set_pose";
export type Part4 = string;
export type Kind2 = "assembly" | "print";
export type Op19 = "set_settings";
/**
 * Mindestwandstaerke fuer FDM-Hinweise in mm
 */
export type MinWall = number | null;
/**
 * Nutzbare Druckflaeche B x T x H in mm
 */
export type Bed = [unknown, unknown, unknown] | null;
export type Op20 = "set_requirement";
export type Id17 = string;
export type Label12 = string;
export type Min2 = number | null;
export type Max2 = number | null;
export type Hard = boolean;
export type Op21 = "remove_requirement";
export type Id18 = string;
export type Op22 = "set_manual_check";
export type Id19 = string;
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
 * Selektor am Koerper unmittelbar vor der Operation.
 *
 * Beispiel: gerade Kante parallel Z bei X-Minimum und Y-Minimum, genau ein Treffer.
 * 'at' bezieht sich auf die Bounding-Box des Koerpers vor der Operation ("min"/"max")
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
/**
 * Geschlossenes XY-Profil oder radialer Querschnitt (Radius, Z) um die Z-Achse.
 */
export interface ProfileFeature {
  id: Id9;
  label?: Label7;
  op: Op9;
  points: Points;
  height?: Height;
  at?: At4;
}
export interface SphereFeature {
  id: Id10;
  label?: Label8;
  op: Op10;
  diameter: Expr1;
  at?: At5;
}
export interface ImportFeature {
  id: Id11;
  label?: Label9;
  op: Op11;
  data: Data;
  solid?: Solid;
  at?: At6;
}
export interface UpdatePart {
  op: Op12;
  id: Id12;
  label?: Label10;
  role?: Role1;
  color?: Color1;
  material_label?: MaterialLabel1;
}
export interface RemovePart {
  op: Op13;
  id: Id13;
}
export interface DuplicatePart {
  op: Op14;
  id: Id14;
  new_id: NewId;
  label?: Label11;
  offset?: Offset;
}
export interface AddFeature {
  op: Op15;
  part: Part1;
  feature: Feature;
}
/**
 * Felder eines Features teilweise ersetzen. 'id' und 'op' sind unveraenderlich.
 */
export interface UpdateFeature {
  op: Op16;
  part: Part2;
  id: Id15;
  set: Set;
}
export interface Set {
  [k: string]: unknown;
}
export interface RemoveFeature {
  op: Op17;
  part: Part3;
  id: Id16;
}
export interface SetPose {
  op: Op18;
  part: Part4;
  kind: Kind2;
  pose?: Pose | null;
}
/**
 * Nur UI.
 */
export interface SetSettings {
  op: Op19;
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
  op: Op20;
  requirement: Requirement;
}
export interface Requirement {
  id: Id17;
  label: Label12;
  expr: Expr1;
  min?: Min2;
  max?: Max2;
  hard?: Hard;
}
export interface RemoveRequirement {
  op: Op21;
  id: Id18;
}
export interface SetManualCheck {
  op: Op22;
  check: ManualCheck;
}
export interface ManualCheck {
  id: Id19;
  text: Text;
}
