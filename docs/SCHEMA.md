# Datenvertrag · model.json (schema_version 1)

Maßgeblich ist das generierte JSON Schema: `cad-cli --json schema` (Modell, Stapel, jeder Befehl, mit
Beispielen). Daraus werden auch die TypeScript-Typen der Oberfläche erzeugt (`ui/schema/*.json`,
`ui/src/types/*.ts`). Dieses Dokument fasst die Regeln zusammen.

## Grundregeln

- Projektdateien sind **nur Daten**. Es wird kein Projektcode ausgeführt.
- Einheit immer `mm`, Winkel in Grad. Unbekannte Felder, doppelte Schlüssel, `NaN`/`Infinity` werden abgewiesen.
- Grenzen: Datei ≤ 2 MiB, Verschachtelung ≤ 64, Ausdrucksbaum ≤ 16 Ebenen, Stapel ≤ 200 Befehle.
- **Revision** = `r` + erste 16 Hex-Zeichen von SHA-256 über das kanonisch normalisierte JSON
  (sortierte Schlüssel, `80.0` ≡ `80`, 12 signifikante Stellen). Formatierung ändert die Revision nicht,
  die Reihenfolge der Features schon.
- Höhere `schema_version` → Projekt wird nur lesend geöffnet (`SCHEMA_VERSION_UNSUPPORTED`).

## Aufbau

```
schema_version: 1
units: "mm"
parameters: { <id>: Parameter }
parts: [ Part ]
requirements: [ {id, label, expr, min?, max?, hard} ]
manual_checks: [ {id, text} ]                 # erscheinen im Prüfbericht als unknown
settings: { min_wall?, bed?: [B, T, H] }
```

**Parameter:** genau eines von `value` (Zahl) oder `expr` (abgeleitet, nur lesbar); optional `min`, `max`,
`locked`, `label`, `kind` ∈ `length | wall | clearance | angle | count | factor`.

**Ausdruck (Expr):** Zahl, `{"ref": "<parameter>"}` oder `{"add"|"sub"|"mul"|"div": [a, b]}`.
Fehler: `REF_MISSING`, `REF_CYCLE`, `DIV_ZERO`, `NOT_FINITE`, `EXPR_TOO_DEEP`, `OUT_OF_RANGE`.

**Part:** `id`, `label`, `role` (`print` | `reference`), `color`, `material_label`, `features`,
`assembly_pose`, `print_pose`. Pose = `{rotation: [rx, ry, rz], translation: [x, y, z]}`;
Matrix `M = Rx · Ry · Rz` (intrinsisch X, dann Y, dann Z), Translation zuletzt. Für den Druck wird
zusätzlich die tiefste Stelle auf Z = 0 gelegt.

## Operationen (Features)

| op | Felder | Bemerkung |
|---|---|---|
| `box` / `add_box` / `cut_box` | `size [x,y,z]`, `at [x,y,z]` | `box` nur als erster Schritt (Startkörper) |
| `cylinder` / `add_cylinder` / `cut_cylinder` | `diameter`, `height`, `at`, `axis` X/Y/Z | `at` = Mittelpunkt der Grundfläche |
| `hole` | `diameter`, `at`, `direction` (±X/±Y/±Z, Standard −Z), `depth` **oder** `through: true` | durchgehend = über die Teilausdehnung hinaus |
| `fillet` / `chamfer` | `size`, `edges` | `edges` = Selektor, siehe unten |

Alle Maße dürfen Ausdrücke sein. Pro Teil genau ein Startkörper.

**Kantenselektor:** `{"type": "line", "parallel": "X"|"Y"|"Z", "at": {"y": "min", "z": "max"}, "count": n}`.
`at` akzeptiert `min`, `max` oder einen Ausdruck. Aufgelöst wird gegen den Körper **vor** dem jeweiligen
Schritt (Toleranz 1e-6 mm). Stimmt die Anzahl nicht mit `count` überein → `REFERENCE_UNRESOLVED` mit den
Kandidaten. Es werden keine Netz- oder Kantennummern gespeichert.

## Befehle (Stapel)

`{"base_revision": "r…", "summary": "…", "commands": [ … ]}`

| op | Agent darf |
|---|---|
| `add_parameter`, `set_parameter`, `remove_parameter` (nicht bei Abhängigen) | ja (Werte innerhalb min/max, nicht gesperrt) |
| `add_part`, `update_part`, `remove_part`, `duplicate_part` | ja |
| `add_feature`, `update_feature` (`set`, `null` entfernt Feld), `remove_feature` | ja |
| `set_pose` | ja |
| `set_parameter_meta` (Grenzen, Sperre, Art) | **nein**, nur Oberfläche |
| `set_settings`, `set_requirement`, `remove_requirement`, `set_manual_check` | **nein**, nur Oberfläche |

Zusätzlich prüft der Kern nach dem Anwenden, dass ein Agentenstapel keine Grenzen, Sperren,
Anforderungen, Prüfungen oder Einstellungen verändert hat (`FORBIDDEN_FOR_AGENT`).

## Weitere Dateien im Projektordner

| Datei | Inhalt |
|---|---|
| `annotations.json` | `pins` (Teil, lokaler Punkt, Normale, Kommentar, Status), `print_notes`, `favorites`; eigene Revision |
| `proposals/<id>.json` | Stapel, Basisrevision, Ergebnisrevision, `content_hash`, Status `open/accepted/rejected/invalid`, Fehler |
| `.cad/history/` | Undo/Redo-Stände (max. 30), `index.json` |
| `build/<rev>/report.json` | Prüfbericht |
| `exports/<rev>/` | STL, STEP, `manifest.json` |

## Antwortformat (CLI und HTTP)

```
{ "ok": bool, "revision": "r…", "data": …, "warnings": [...],
  "errors": [ { "code", "path", "message", "ids"?, "hint"? } ] }
```

| Exitcode | Fehlerklassen |
|---|---|
| 2 Eingabe | JSON_INVALID, DUPLICATE_KEY, SCHEMA_INVALID, SCHEMA_VERSION_UNSUPPORTED, INPUT_TOO_LARGE, REF_*, DIV_ZERO, NOT_FINITE, EXPR_TOO_DEEP, OUT_OF_RANGE, NOT_POSITIVE, LOCKED, FORBIDDEN_FOR_AGENT, ID_EXISTS, NOT_FOUND, HAS_DEPENDENTS, READ_ONLY, INVALID_PATH, NO_PROJECT, PROPOSAL_INVALID |
| 3 Konflikt | REVISION_CONFLICT, LOCK_BUSY, TARGET_EXISTS, PROPOSAL_CHANGED |
| 4 Geometrie | REFERENCE_UNRESOLVED, GEOMETRY_INVALID, GEOMETRY_ERROR |
| 5 Prüfung | REQUIREMENT_VIOLATED, CHECK_FAILED |
| 6 Laufzeit | WORKER_TIMEOUT, WORKER_CRASHED, WRITE_FAILED, SERVICE_UNAVAILABLE, INTERNAL, SUPERSEDED |

## Zusätzliche Startkörper und Operationen

- `prism`, `add_prism`, `cut_prism` verwenden 3 bis 512 XY-Paare in `points` und eine positive `height`. Das Polygon schließt automatisch und wächst in +Z.
- `revolve`, `add_revolve`, `cut_revolve` verwenden `points` als Paare von Radius und Z. Die volle Umdrehung erfolgt um Z, ohne `height`.
- `sphere`, `add_sphere`, `cut_sphere` verwenden `diameter` und Mittelpunkt `at`.
- `step` und `stl` sind eingebettete Startkörper mit Base64 in `data`. Bei STEP kann `solid` den Körperindex ab 0 festlegen.

Alle unterstützen den lokalen Versatz `at`. Der [Bibliotheksleitfaden](BIBLIOTHEK.md) beschreibt Grenzen und Bedienung.
