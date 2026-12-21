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

### Schneller Weg: `bauen`, Bausteine, Prüfungen, Druckplan

Der kürzeste Weg von der Idee zum geprüften Vorschlag ist **ein** Aufruf:

| Werkzeug (MCP / CLI) | Zweck |
|---|---|
| `bauen` / `cad-cli bauen -f bau.json [--bild b.png] [--vorschlag]` | Befehle auf den aktuellen Stand anwenden (nichts wird gespeichert) und in einer Antwort: Aufbau je Teil mit fehlgeschlagenem Schritt, Prüfbericht, eigene Prüfungen, Druck-Schnellprüfung, Bild, `ready`, `next`. Mit `propose`/`--vorschlag` wird bei Grün gleich der Vorschlag angelegt. |
| `druckregeln` | Konstruktionsregeln aus dem gewählten Druckauftrag: Düse, Linienbreite, Mindestwand, Spiel je Sitz, Bohrungszugabe, Überhangwinkel, Brücke, Bauraum, Materialhinweise. Quelle je Wert: Profil oder Richtwert. |
| `bausteine` | Liste der Konstruktionsbausteine mit Feldern. |
| `drucklage <teil>` | Kandidaten aus den ebenen Flächen des Teils, bewertet nach Stütze, Festigkeit, Standsicherheit, Höhe. |
| `druckplan` | Beste Lagen echt schneiden, Lage wählen, Einstellungen begründet empfehlen, ganzen Auftrag als 3MF berechnen. Ändert nichts. |

**Bausteine** stehen als Befehl in `commands` und werden vor der Prüfung zu gewöhnlichen Schritten aufgelöst
(der Mensch sieht im Vorschlag echte Features):

```json
{"op": "baustein", "typ": "schnapphaken", "part": "deckel", "id": "haken", "at": [20, 4, 30],
 "richtung": "+Z", "nase": "+Y", "laenge": 16, "dicke": 1.6, "breite": 6, "hinterschnitt": 1.2}
```

`passung` (Bohrung/Zapfen mit Spiel als Parameter), `federsitz`, `clip`, `schnapphaken` (mit Dehnungsnachweis gegen den
Materialrichtwert und Lastfall am Teil), `rastnase`, `gewinde` (ISO-Regelgewinde als echte Schraubenfläche, Schritte
`add_thread`/`cut_thread`). Spiel kommt aus `druckregeln` oder ausdrücklich aus `spiel`; ohne beides wird nichts angenommen.

**Prüfungen** (`tests`) sagen, was das Teil können muss, und laufen im Kernel:

| Typ | Prüft | Felder |
|---|---|---|
| `abstand` | Mindestabstand zweier Teile (Durchdringung = rot) | `a`, `b`, `min`/`max`, optional `bei` |
| `kollisionsfrei` | keine Durchdringung, in Montagelage oder über den Weg eines Gelenks | optional `gelenk`, `von`, `bis`, `schritte`, `a`, `b` |
| `ueberstand` | wie weit `a` über `b` entlang einer Achse hinausragt | `a`, `b`, `achse`, `min`/`max`, `bei` |
| `mass` | Größe X/Y/Z oder Volumen | `teil`, `was`, `min`/`max` |
| `punkt` | an einem Punkt Material oder frei | `teil`, `punkt`, `material` |
| `hub` | Weg zwischen den Anschlägen eines Gelenks, über den ganzen Weg frei | `gelenk`, `min`/`max` |
| `druck` | Auflage oder Überhang in Drucklage | `teil`, `was`, `min`/`max` |

`bei` setzt Gelenkwerte für diese Prüfung (`{"druck": 8}`), ohne das Modell zu ändern. `hard: false` macht aus Rot eine Warnung.
Prüfungen eines Agenten gelten nur für den Aufruf und hängen als Beleg am Vorschlag; dauerhaft legt sie nur der Mensch
fest (Reiter „Prüfungen“ oder „Prüfungen dauerhaft ins Projekt übernehmen“ am Vorschlag). Gespeicherte Prüfungen laufen
bei jedem `bauen`, jedem Vorschlag und vor jedem Export mit; harte sperren bei Rot.

**Lastfälle** (`update_part` mit `loads`: `zug`, `biegung`, `schub`, `druck` entlang X, Y oder Z) erklären die Belastung.
Die Drucklage wird so gewählt, dass Zug und Biegung in den Schichten liegen. Das ist eine Regel, keine Simulation.

**Rechte:** Agenten lesen Regeln, bauen, lassen rechnen. Profil, Überschreibungen, gespeicherte Prüfungen, Annahme,
„Druckplan übernehmen“ und „Druckdatei ausgeben“ sind dem Menschen vorbehalten (403 für Agenten).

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

## Version 0.5: Druckdatenbank und Chat

**Druckdatenbank.** Agenten dürfen sie lesen:

- CLI:
  - `cad-cli datenbank` liefert eine Übersicht.
  - `cad-cli datenbank materialien`
  - `cad-cli datenbank drucker --q K1`
  - `cad-cli datenbank filamente --material PETG --drucker "Creality K1 0.4 nozzle"` zeigt Eignung und Profilweg je Filament.
- MCP: Werkzeug `datenbank` (art, q, hersteller, material, drucker, limit).
- HTTP:
  - `GET /api/datenbank`
  - `GET /api/datenbank/materialien`
  - `GET /api/datenbank/drucker`
  - `GET /api/datenbank/filamente`

`POST /api/datenbank/filament-uebernehmen` ist nur für den Menschen, Agenten bekommen 403.

**Projektkontext.** `GET /api/context` (MCP `kontext`) enthält jetzt `tests`. Das ist die Liste der ausführbaren Prüfungen mit Status, Messwert, Einheit und Grenze.

**Geisto-Chat** (lokale Modelle). Diese Routen sind nur für die Oberfläche:

- `GET /api/assistant/servers` erkennt lokale Server.
- `POST /api/assistant/endpoint` setzt den Endpunkt, nur Loopback.
- `POST /api/assistant {prompt, chat:true}` startet eine Chatrunde mit Verlauf.
- `POST /api/assistant/chat/clear` leert den Verlauf.

Diese Werkzeuge bekommt das Modell:

- kontext, teil, befehle, pruefen
- vorschlag_anlegen, vorschlag_vergleich
- **bauen** (Befehle, Prüfungen, propose)
- druckregeln, bibliothek, datenbank

Annehmen, Einstellungen, Sperren, Profile und Druckstart sind nicht darunter.

**Prüfungen.** `label` ist jetzt optional. Fehlt sie, gilt die Kennung als Bezeichnung.

## Version 0.5.1: Änderungen für Agenten

- `POST /api/agent/build`: `proposal` (vorhandenen Vorschlag prüfen) geht nicht mehr zusammen mit `commands` oder `propose`. Antwort dann `SCHEMA_INVALID`.
- `GET /api/context` antwortet auch bei kaputtem Modell (ohne `check_blocking`), statt mit einem Serverfehler.
- Prüfung `hub`: Einheit ist jetzt `mm` (Schubgelenk) oder `°` (Drehgelenk) statt `mm/°`.
- Werkzeug `datenbank` (Geisto): liefert höchstens 15 kompakte Einträge mit `anzahl` vorn. Eine Suche ohne Treffer liefert eine leere Liste.
- Lokaler Endpunkt: Umleitungen werden nicht verfolgt, ein Port, der keine Zahl ist, wird abgewiesen.
- Profilnamen der Engine sind die Dateinamen (z. B. `Bambu Support For PA PET @BBL A1`); der Anzeigename mit „/“ steht in `label`.

## Version 0.6: Lösungen zuerst, Werkzeuge nur als Vorschlag

Arbeitsweise für Agenten (MCP-Werkzeuge in Klammern):
1. **Erst suchen:** `loesungen_suchen` mit der Funktion in Worten und Zahlen mit Einheit. Passende Lösung mit
   `loesung` ansehen (Grenzen, Nachweise, Versuche).
2. **Planen:** `loesung_planen` liefert Annahmen mit Herkunft, Befehle, Prüfungen und Bedingungen. Agenten bekommen
   die Parameter ungesperrt, gesperrt setzt nur der Mensch ein.
3. **Vorschlagen:** `loesung_vorschlagen` legt den Einsatz als Vorschlag an. Die Prüfungen liegen als Beleg bei,
   dauerhaft übernimmt sie der Mensch („Prüfungen übernehmen“).
4. **Nur wenn nichts passt:** `werkzeug_vorschlagen` mit einem vollständigen Rezept (Format `komba-loesung`).
   - Eingaben brauchen Grenzen.
   - Testfälle brauchen mindestens einen weiteren gültigen und einen ungültigen Fall.
   - Doku und Prüfungen sind Pflicht.
   - Der Selbsttest läuft sofort, `werkzeug_status` zeigt das Ergebnis.
   - Freigeben oder ablehnen darf nur der Mensch.
5. **Auswirkung** vor Maßänderungen: `auswirkung` mit Parameter und Delta zeigt Teile, Nachbarn und Prüfungen.
6. `loesungen_im_projekt` zeigt Einsätze, den Zustand ihrer Teile und den Nachweisstand. `kennzahlen` liefert
   Praxis- und Softwarekennzahlen.

Verboten bleiben wie bisher: Nachweise eintragen, Werkzeuge freigeben, Einsetzen ohne Vorschlag und
MakerWorld-Video speichern. Diese Endpunkte sind nur über die Oberfläche erreichbar.

HTTP: `GET /api/loesungen`, `/api/loesungen/detail`, `/api/loesungen/projekt`, `/api/loesungen/vorschlaege`,
`/api/kennzahlen`, `POST /api/loesungen/plan`, `/api/loesungen/vorschlag`, `/api/loesungen/pruefen`,
`/api/loesungen/werkzeug`, `/api/auswirkung`, `/api/kennzahlen/benchmark`; `POST /api/report?gruendlich=true`
belegt Bewegungswege lückenlos. Export-Formate `paket` und `makerworld`.

## MakerWorld: Aufträge für Agenten

- **Lesen (alle Rollen):** `GET /api/mw` (Radar, Trends, Lücken, Wettbewerbe), `GET /api/mw/ideen`, `GET /api/mw/auftraege`,
  `GET /api/mw/entwurf/{id}`, `GET /api/mw/modelle`. MCP: `mw_radar`, `mw_ideen`, `mw_auftraege`, `mw_entwurf`.
- **Vorschlagen:** `POST /api/mw/idee` (MCP `mw_idee_vorschlagen`). Status bleibt „idee“; freigeben kann nur der Mensch.
- **Bearbeiten:** Aufträge mit Status `wartet_auf_agent` haben im Projektordner `AUFTRAG.md`. Arbeite dort nur über Vorschläge.
  Melde dich über `POST /api/mw/auftraege/{id}/bericht` (MCP `mw_bericht`):
  - `fortschritt` mit Text
  - `blocker` mit Grund. Nur wenn ein fehlendes Maß die Funktion unmöglich macht; sonst Annahmen dokumentieren.
  - `fertig`: Factory baut dann das Paket der aktuellen Revision.
- **Verboten (403):** Quellen, Beobachtungen, Wettbewerbe, Modelle, Messungen, Erträge, Einstellungen, Freigabe, Stopp,
  „gedruckt und geprüft“, „veröffentlicht“. Factory lädt nichts hoch und meldet sich nirgends an.
