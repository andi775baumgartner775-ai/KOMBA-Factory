/* Automatisch aus dem JSON Schema erzeugt (npm run gen-types). Nicht von Hand bearbeiten. */

export type SchemaVersion = 1;
export type Units = "mm";
export type Value = number | null;
/**
 * Abgeleiteter Parameter (nur lesbar)
 */
export type Expr = Expr1 | null;
/**
 * Zahl, Parameterreferenz oder binaerer Rechenausdruck (add, sub, mul, div)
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
  BoxFeature | CylinderFeature | HoleFeature | EdgeFeature | ProfileFeature | SphereFeature | ImportFeature,
  ...(BoxFeature | CylinderFeature | HoleFeature | EdgeFeature | ProfileFeature | SphereFeature | ImportFeature)[]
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
 * Startpunkt auf der Bohrachse. Bei durchgehender Bohrung zaehlen nur die Koordinaten quer zur Achse.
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
export type Op4 = "prism" | "add_prism" | "cut_prism" | "revolve" | "add_revolve" | "cut_revolve";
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
export type Id6 = string;
export type Label7 = string | null;
export type Op5 = "sphere" | "add_sphere" | "cut_sphere";
/**
 * @minItems 3
 * @maxItems 3
 */
export type At5 = [unknown, unknown, unknown];
export type Id7 = string;
export type Label8 = string | null;
export type Op6 = "step" | "stl";
export type Data = string;
export type Solid = number | null;
/**
 * @minItems 3
 * @maxItems 3
 */
export type At6 = [unknown, unknown, unknown];
/**
 * @maxItems 100
 */
export type Parts = Part[];
export type Id8 = string;
export type Label9 = string;
export type Min1 = number | null;
export type Max1 = number | null;
export type Hard = boolean;
export type Requirements = Requirement[];
export type Id9 = string;
export type Text = string;
export type ManualChecks = ManualCheck[];
/**
 * Mindestwandstaerke fuer FDM-Hinweise in mm
 */
export type MinWall = number | null;
/**
 * Nutzbare Druckflaeche B x T x H in mm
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
 * Selektor am Koerper unmittelbar vor der Operation.
 *
 * Beispiel: gerade Kante parallel Z bei X-Minimum und Y-Minimum, genau ein Treffer.
 * 'at' bezieht sich auf die Bounding-Box des Koerpers vor der Operation ("min"/"max")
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
 * Geschlossenes XY-Profil oder radialer Querschnitt (Radius, Z) um die Z-Achse.
 *
 * This interface was referenced by `CADWorkbenchModelJsonSchemaVersion1`'s JSON-Schema
 * via the `definition` "ProfileFeature".
 */
export interface ProfileFeature {
  id: Id5;
  label?: Label6;
  op: Op4;
  points: Points;
  height?: Height;
  at?: At4;
}
/**
 * This interface was referenced by `CADWorkbenchModelJsonSchemaVersion1`'s JSON-Schema
 * via the `definition` "SphereFeature".
 */
export interface SphereFeature {
  id: Id6;
  label?: Label7;
  op: Op5;
  diameter: Expr1;
  at?: At5;
}
/**
 * This interface was referenced by `CADWorkbenchModelJsonSchemaVersion1`'s JSON-Schema
 * via the `definition` "ImportFeature".
 */
export interface ImportFeature {
  id: Id7;
  label?: Label8;
  op: Op6;
  data: Data;
  solid?: Solid;
  at?: At6;
}
/**
 * This interface was referenced by `CADWorkbenchModelJsonSchemaVersion1`'s JSON-Schema
 * via the `definition` "Requirement".
 */
export interface Requirement {
  id: Id8;
  label: Label9;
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
  id: Id9;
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
