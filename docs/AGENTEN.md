# Lokale Agenten: cad-cli und cad-mcp

Externe Agenten wie Claude Code, Codex oder ein eigener MCP-Client arbeiten mit **Agentenrechten**. Das
gilt ebenso für Geisto. Erlaubt sind:

- Projekt lesen: Kontext, Schema, Teile, Auswahl der UI, Pins, Anforderungen.
- Prüfen sowie Schnellprüfung und Schichtberechnung anstoßen.
- Vorschläge anlegen und vergleichen.

Nicht erlaubt ist, was ein Mensch in der App bewusst tun muss: Vorschläge annehmen, Sperren, Anforderungen,
Grenzen, Prüfregeln, Druck- und Fertigungseinstellungen, Ressourcen, beliebiger Code und Druckstart. Diese
Grenzen setzt der Dienst selbst durch, unabhängig von der Oberfläche. Tests:
`test_agent_cannot_touch_locks_requirements_settings`, `test_settings_are_ui_only` und `test_assistant_*`.

## cad-cli

Läuft die App mit dem Projekt, geht `cad-cli` über den laufenden Dienst. Sonst öffnet es das Projekt
kurz selbst.

```powershell
cad-cli context --project "C:\CAD\Gehäuse"
```

```powershell
cad-cli propose --file change.json --project "C:\CAD\Gehäuse"
```

| Befehl | Zweck |
|---|---|
| `context` | Revision, Teile, Parameter (änderbar, gesperrt, abgeleitet), Prüfstatus |
| `schema` | Befehlsformat (`op`, Felder), Beispiele, verbotene Befehle |
| `inspect` | Details zu Teil, Feature oder Kante |
| `check` | Prüfbericht |
| `propose --file` | Vorschlag aus JSON `{base_revision, summary, commands:[{op:…}]}` anlegen und prüfen |
| `diff --proposal` | Vorher/Nachher mit Maßdifferenzen |
| `proposals` | Liste mit Status und `content_hash` |
| `init`, `testfit`, `export --format stl --format step --format 3mf --format bom` | Projekt anlegen, Spieltest, Export |

Skizzenschritte sind normale Features (`extrude`/`add_extrude`/`cut_extrude`, `revolve`/`add_revolve`/
`cut_revolve`) mit einem Feld `sketch` = `{plane, entities, constraints}`. Das vollständige Format liefert
`cad-cli schema`. Beispiel für einen Zapfen auf der Oberseite:

```json
{"op": "add_feature", "part": "platte", "feature": {"id": "zapfen", "op": "add_extrude", "distance": 3,
 "sketch": {"plane": {"base": "XY", "face": {"normal": "+Z", "at": "max"}},
            "entities": [{"id": "k", "type": "circle", "center": [10, 10], "r": 4}],
            "constraints": [{"id": "d", "type": "diameter", "refs": ["k"], "value": {"ref": "zapfen_d"}}]}}}
```

Widersprüchliche Skizzen scheitern beim Vorschlag mit `SKETCH_CONFLICT` (beteiligte Bedingungen in `ids`),
offene oder sich schneidende Profile mit `SKETCH_PROFILE`. Lösen ohne Speichern: `POST /api/sketch/solve`
(alle Rollen, nur lesend).

Ausgabe ist immer UTF-8-JSON im Umschlag `{ok, revision, data, warnings, errors}`. Die Exitcodes
unterscheiden Eingabefehler, Konflikt und Laufzeitfehler.

## cad-mcp (Model Context Protocol, stdio)

```powershell
cad-mcp --project "C:\CAD\Gehäuse"
```

Beispiel für einen MCP-Client:

```json
{ "mcpServers": { "komba-factory": {
    "command": "C:\\…\\KOMBA Factory Entwicklung\\.venv\\Scripts\\cad-mcp.exe",
    "args": ["--project", "C:\\CAD\\Gehäuse"] } } }
```

Protokolle 2025-06-18, 2025-03-26 und 2024-11-05. Jede Antwort enthält einen kurzen Text und
`structuredContent` mit IDs und Einheiten.

| Werkzeug | Zweck |
|---|---|
| `faehigkeiten` | was dieser Server darf und nicht darf |
| `kontext`, `schema`, `teil` | Projektstand, Befehlsformat, Teildetails |
| `auswahl` | aktuelle Auswahl in der App (mit Kennzeichnung, ob sie noch zur Revision passt) |
| `pins`, `anforderungen` | Pins und Anforderungen lesen |
| `pruefen` | Prüfbericht |
| `vorschlaege`, `vorschlag_vergleich` | Vorschläge und Vergleich |
| `vorschlag_anlegen` | Vorschlag anlegen; das einzige schreibende Werkzeug, es erzeugt nur einen Vorschlag |
| `schnellpruefung` | Überhang, Auflage, Bauraum je Teil |
| `schichten_berechnen`, `schichten_status` | echte Schichtberechnung mit dem gespeicherten Profil anstoßen und abfragen |

Läuft die App, nutzt cad-mcp deren Dienst. Sonst öffnet es das Projekt nur für jeden Aufruf und hält
keine Sperre. Die Annahme eines Vorschlags erfolgt immer in der App. Auf Konflikte (Revision geändert)
reagiert der Agent mit `kontext` und einem neuen Vorschlag.
