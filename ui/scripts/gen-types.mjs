// Erzeugt TypeScript-Typen aus dem JSON Schema, das der Python-Kern generiert (eine Quelle).
import { compile } from "json-schema-to-typescript";
import { execFileSync } from "node:child_process";
import { writeFileSync, mkdirSync } from "node:fs";

const py = `import json; from cadwb.core.model import json_schema, schema_for; from cadwb.core.commands import Batch, Command
print(json.dumps({"model": json_schema(), "batch": schema_for(Batch), "command": schema_for(Command)}))`;
const out = execFileSync("uv", ["run", "--project", "..", "python", "-c", py], { encoding: "utf8" });
const s = JSON.parse(out);
mkdirSync("schema", { recursive: true });
writeFileSync("schema/model.schema.json", JSON.stringify(s.model, null, 2));
writeFileSync("schema/command.schema.json", JSON.stringify(s.command, null, 2));
const opts = { bannerComment: "/* Automatisch aus dem JSON Schema erzeugt (npm run gen-types). Nicht von Hand bearbeiten. */", additionalProperties: false, unreachableDefinitions: true };
const model = await compile(s.model, "Model", opts);
const cmd = await compile({ ...s.command, title: "Command" }, "Command", { ...opts, bannerComment: "" });
mkdirSync("src/types", { recursive: true });
writeFileSync("src/types/model.ts", model);
writeFileSync("src/types/command.ts", cmd);
console.log("Typen erzeugt");
