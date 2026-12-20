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
| `komponenten_suchen`, `komponente`, `komponente_einfuegen_plan`, `komponente_tauschen_plan` | Bibliothek, Einfüge- und Tauschplan |
| `abhaengigkeiten`, `versionen`, `variantenvergleich`, `varianten_vergleichen` | Wirkung einer Änderung, Stände und Varianten |
| `bewegung_pruefen`, `messreihen_auswerten`, `auftrag_vorpruefen`, `arbeitskopie_pruefen` | Bewegung, Messreihen, Aufträge, Arbeitskopie |
| **`ansicht`** | **Bild des Modells** (PNG als MCP-Bildinhalt): Ansichten `iso`, `iso_hinten`, `iso_unten`, `oben`, `unten`, `vorne`, `hinten`, `rechts`, `links` oder eigene Richtung, mehrere als Raster; Schnitt (`{axis, offset}` oder `{normal, point}`), Hervorhebung, nur bestimmte Teile, Drucklage, Stand eines Vorschlags. Dazu Legende (Farbe, Abmessungen je Teil), px/mm und Maßstabsbalken |
| **`abstand`** | exakter Mindestabstand zweier Teile/Instanzen mit nächsten Punkten; `frei`, `berührung` oder `durchdringung` mit Überdeckungsvolumen |
| **`skizze_loesen`** | Skizze lösen ohne zu speichern: Bestimmtheit, Konflikte, geschlossene Profile mit Fläche |
| **`zugang_pruefen`**, **`referenz_kandidaten`** | Werkzeugzugang prüfen; Ersatzbezüge für verlorene Kanten/Flächen |

### Formeln in Befehlen

Statt Ausdrucksbäumen dürfen Befehle Formeltext enthalten: `"size": ["breite", "breite/2", 4]`,
`"at": ["3*breite/4", 17, "staerke"]`. Erlaubt sind Zahlen, Parameter-IDs, `+ - * /` und Klammern. Die App
übersetzt den Text beim Einlesen in den Baum (`{"div":[{"mul":[3,{"ref":"breite"}]},4]}`) und speichert nur
diesen. `schnellpruefung` nimmt außerdem `proposal` an, um einen Vorschlag vor der Annahme zu prüfen.

### Arbeitsweise mit Bild (für Claude und andere Agenten mit Bildeingabe)

1. `kontext`, dann `ansicht` mit `views: ["iso","oben","vorne"]`: Aufbau verstehen.
2. Exakt nachmessen: `teil` (Maße), `abstand` (Spiel/Kollision), `pruefen`.
3. Änderung als Befehle mit `arbeitskopie_pruefen` testen, dann `vorschlag_anlegen`.
4. `ansicht` mit `proposal` und `vorschlag_vergleich`: Vorher/Nachher sehen und belegen.
5. Bei Innenleben `section` nutzen (Schnittfläche in dunkler Teilfarbe mit roter Schraffur).

Das Bild wird offline im Geometrieprozess gerechnet (NumPy-Z-Puffer, keine GPU, kein Netz, keine
Zusatzbibliothek) und ändert nichts am Projekt. In der Shell gibt es dasselbe als
`cad-cli ansicht -o bild.png [--view …] [--section Y=25] [--highlight teil] [--proposal id]` und
`cad-cli abstand <a> <b>`. Endpunkte `POST /api/render` und `POST /api/distance` (Agentenrecht).

Läuft die App, nutzt cad-mcp deren Dienst. Sonst öffnet es das Projekt nur für jeden Aufruf und hält
keine Sperre. Die Annahme eines Vorschlags erfolgt immer in der App. Auf Konflikte (Revision geändert)
reagiert der Agent mit `kontext` und einem neuen Vorschlag.

## HTTP-Endpunkte für Bewegung, Bibliothek und Import (Agentenrecht über `X-CAD-Token`)

| Endpunkt | Agent | Zweck |
|---|---|---|
| `POST /api/motion`, `POST /api/kinematics` | lesen | Bewegungsablauf mit Abstand/Kollision, Gelenkstellungen berechnen (ändert nichts) |
| `GET /api/library?q=&category=`, `GET /api/library/item?id=` | lesen | Bibliothek durchsuchen, Werte mit Status und Quelle |
| `POST /api/library/insert` `{item, part, variant?, measured?}` | Plan | Befehle zum Einfügen (Parameter `<teil>_<wert>` + Teil mit Bibliotheksbezug); als Vorschlag einreichen |
| `POST /api/library/swap` `{part, item, variant?, measured?}` | Plan | Tausch über Schnittstellen: Änderungen, betroffene Teile, Konflikte, Befehle |
| `GET /api/library/inventory` | lesen | Bestand |
| `POST /api/library/inventory`, `/api/library/import`, `/api/library/own` | **nur App** | Bestand ändern, Pakete/eigene Einträge |
| `POST /api/import/probe`, `POST /api/import` | **nur App** | Datei prüfen bzw. unter `imports/` ablegen |

Neue Befehle im Modell: `set_assembly_item`, `remove_assembly_item`, `set_joint_value`, `update_part.library`,
Feature `import`. Unbekannte Herstellerwerte werden nie geschätzt: ohne Messwert antwortet der Dienst mit `VALUE_UNKNOWN`.

## Version 0.3: Zugang, Befunde, Varianten, Eingabe (Agentenrecht über `X-CAD-Token`)

| Endpunkt | Agent | Zweck |
|---|---|---|
| `GET /api/access`, `POST /api/access/check` `{spec}` oder `{id}` | lesen/prüfen | Zugangsprüfung mit Hüllkörper (Schraubendreher, Stecker, Kabel, Wartung): je Teil frei/knapp/blockiert, Abstand bzw. Überdeckung, Hüllnetz; ändert nichts |
| `POST /api/access` `{action: save/remove}` | **nur App** | Zugangsprüfung im Projekt speichern/entfernen |
| `GET /api/findings` | lesen | Befunde (Druck, Prüfung) mit Ort und Status |
| `POST /api/findings`, `/api/findings/{id}` | **nur App** | Befund anlegen, erledigen, verwerfen |
| `POST /api/workcopy/check`, `GET /api/variants/compare`, `POST /api/print/compare` | lesen | Arbeitskopie prüfen, Varianten bzw. Druckwerte vergleichen |
| `POST /api/variant`, `/api/project/migrate/check`, `/api/project/migrate` | **nur App** | Variante sichern, Projekt einer älteren Version prüfen/übernehmen |
| `POST /api/fertigung/import` | **nur App** | eigenes Druckprofil (Bambu-JSON) übernehmen – Einstellungen bleiben beim Menschen |
| `POST /api/import/reconstruct` | **nur App** | STL/3MF parametrisch rekonstruieren (Urteil, Abweichung, Restnetz, Grenzen); Übernahme ist ein normaler Befehl |
| `GET /api/assistant?probe=1&tools=1&model=` | **nur App** | Werkzeugfähigkeit eines lokalen Modells prüfen |
| `GET /api/speech`, `POST /api/speech/transcribe` | **nur App** | Offline-Spracherkennung (Windows); Text wird erst nach Korrektur bewusst übernommen |
| `GET /api/spacemouse` | **nur App** | Zustand und Achswerte der 3D-Maus |

Neue Modellbausteine: `timeline_branch` (Zweige anlegen/umschalten/umbenennen/entfernen), Skizzenebene
`tilted {normal, near}` (geneigte ebene Fläche), Skizzenelement `source {near}` (assoziativ projizierte
Körperkante, unbeweglich), Federn an Gelenken, `instance.print_pose`. Agenten nutzen sie nur in Vorschlägen.

## Kalibrieren und Lernen (Etappe F)

| Endpunkt | Agent | Zweck |
|---|---|---|
| `GET /api/learning`, `GET /api/learning/analyze?ids=` | lesen | Messreihen und Korrekturvorschläge mit Datenbasis |
| `POST /api/learning/series`, `/api/learning/delete` | **nur App** | Messreihe speichern/löschen |
| `POST /api/calibration` | ja | Kalibrierkörper nach `exports/kalibrierung` (STL + Manifest mit Sollwerten) |
| `POST /api/notes/photo`, `GET /api/notes/photo` | **nur App** | Foto an Drucknotiz |

Korrekturvorschläge ändern nie ein Profil oder das Modell; Übernahme ist immer eine bewusste Parameteränderung.
