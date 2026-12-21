# Fortsetzen

So geht eine nächste Sitzung ohne Vorwissen weiter. Stand: 2026-12-20, Version 0.3.0. Git-Zweig `komba-factory`
im Repository `andi775baumgartner775-ai/KOMBA-Factory`.

## Umgebung

| Was | Wo / Wie |
|---|---|
| Entwicklungsordner | `C:\Users\andi7\Desktop\KOMBA FACTORY\KOMBA Factory Entwicklung` (nur hier arbeiten) |
| Nicht anfassen | `..\CAD Workbench\` (andere Arbeitskopie), installierte KOMBA-App, CAD Workbench, Projekt „Gehäuse Prüfung“, KOMBA-Repo (nur lesen) |
| Python | `uv sync`, dann `.venv\Scripts\python.exe` (3.12, build123d 0.15, OCCT 8 über nanocct) |
| Oberfläche | `cd ui; npm ci; npx tsc -b; npm run build` → `cadwb/service/static` |
| Desktop | `cd desktop/src-tauri; cargo test; cargo clippy --all-targets -- -D warnings; cargo fmt --check` |
| Installer | `uv run python tools/build_package.py`, dann `cd desktop; npm install; npm run paket` → `desktop/src-tauri/target/release/bundle/nsis/` |
| Slicer | Bambu Studio 02.09.01.70, `C:\Program Files\Bambu Studio\bambu-studio.exe` (fixiert in `cadwb/fab/bambu.py`) |
| Lokales Modell | LM Studio: `lms server start`, `lms load gemma-4-12b-it-qat` (127.0.0.1:1234); nach Tests `lms unload --all`, `lms server stop` |

## Tests

```powershell
.venv\Scripts\python.exe -m pytest -q
```

Erwartet (3–9 min): 211 bestanden, 1 übersprungen (Symlink-Recht) mit laufendem LM Studio; ohne LM Studio
wird zusätzlich der echte Geisto-Lauf übersprungen. Tests mit Bambu Studio, 3D-Maus und Windows-Spracherkennung
laufen nur, wo das jeweilige Gerät/Programm vorhanden ist.

```powershell
cd ui; $env:PW_CHANNEL="chrome"; node e2e/run.cjs
```

Alle Fälle grün (Zahl siehe `Nachweise/abschluss/e2e-volllauf.txt`); ohne lokales Modell wird B-UI als SKIP
gemeldet. Mit `$env:ONLY="A-03-UI,C-10-UI"` laufen nur einzelne Fälle (kommagetrennt). Der Lauf baut zuerst die
Oberfläche (vite); nie zwei Läufe gleichzeitig starten.

Klicktest im echten Desktopfenster des installierten Programms (TEST-05):

```powershell
cd ui; node e2e/desktop.cjs "$env:LOCALAPPDATA\KOMBA Factory\komba-factory.exe" ..\Nachweise\abschluss
```

## Architektur in einem Absatz

Tauri-2-Hülle (Rust, `desktop/src-tauri`) startet und beaufsichtigt den Python-Dienst
(`cadwb.service.launcher`, FastAPI auf 127.0.0.1, Zufallsport). Die Hülle hält Dienst und Worker in einem
Job-Objekt mit Speichergrenze und startet sie begrenzt neu.

Der Dienst hält das Projekt mit Dateisperre und rechnet CAD in einem eigenen Worker-Prozess. Er bedient
drei Rollen:
- UI: Cookie plus Kopfzeile.
- Agent: Token für CLI, MCP und Geisto.
- Steuerung: Beenden.

Skizzen: Schema `SketchPlane/Sketch/ExtrudeFeature/RevolveFeature` in `cadwb/core/model.py`, Löser in
`cadwb/core/sketch.py` (Freiheitsgrade per SVD-Rang, Redundanz per Gram-Schmidt, Konflikte per
Weglassen je Bedingung), Geometrie in `cadwb/geometry/sketchgeo.py` (auch geneigte Flächen `tilted` und
assoziative Projektion `source`), Endpunkte `/api/sketch/solve` und `/api/sketch/refs`.

Weitere Bausteine (0.3): Baugruppen/Bewegung `cadwb/geometry/assembly.py`, Zugang `cadwb/geometry/access.py`,
Rekonstruktion `cadwb/geometry/reconstruct.py`, Bibliothek `cadwb/library`, Lernen `cadwb/learning`, Kalibrierkörper `cadwb/geometry/calibration.py`, Agentenbild/Abstand `cadwb/geometry/render.py` (MCP `ansicht`/`abstand`), 3D-Maus
`cadwb/service/spacemouse.py` (Windows-HID, nur lesend), Sprache `cadwb/service/speech.py` + `speech.ps1`
(System.Speech offline), Zeitachsen-Zweige `timeline_branch` in `cadwb/core/commands.py`.

Die Fertigung liegt in `cadwb/fab` (Bambu-CLI, G-Code-Parser) und `cadwb/service/slicing.py` (Profile,
Aufträge, Veraltung). Agenten sind in `cadwb/mcp/server.py` (stdio) und `cadwb/ai/assistant.py`
(Geisto, nur Loopback-Modell). 3MF und Stückliste stehen in `cadwb/geometry/threemf.py`.

## Was als Nächstes sinnvoll ist (nach Wirkung)

Siehe `docs/ABNAHME.md`, Status `teil`/`real-offen`. Alle Funktionsblöcke A–F sind gebaut; offen sind nur noch
Prüfungen, die echte Hardware, einen zweiten Rechner oder den Nutzer brauchen:

1. **TEST-07 sauberer Zweitrechner ohne Internet:** Installer auf einem frischen Windows 11 (VM oder Gerät)
   ohne Netz installieren und starten.
2. **ARCH-03:** bewusst dokumentierte Abweichung (Sitzungen/Aufträge im Python-Dienst statt in Rust).
3. **Auslieferung:** Code-Signatur, Paketgröße (ipython/jedi/scipy kommen als harte Abhängigkeiten von
   build123d mit).
4. **KI-Steuerung weiter ausbauen** (für Claude/Agenten, `cadwb/mcp/server.py`, `cadwb/geometry/render.py`):
   Ideen: Bildvergleich vorher/nachher in einem Bild, Beschriftung von Flächen-IDs im Bild für gezieltes
   `messen`, Schichtvorschau als Bild.

## Drei Stufen (2026-12-21): wo was liegt

| Thema | Dateien |
|---|---|
| Ein Aufruf `bauen` | `cadwb/service/app.py` (`/api/agent/build`), MCP `bauen`, CLI `bauen` |
| Ausführbare Prüfungen | `cadwb/core/model.py` (`GeoTest`, `Model.tests`), `cadwb/geometry/geotests.py`, im Prüfbericht als `test.<id>` |
| Bausteine | `cadwb/core/bausteine.py` (Auflösung zu gewöhnlichen Befehlen), `/api/bausteine` |
| Gewinde | `ThreadFeature` in `model.py`, `_thread` in `cadwb/geometry/build.py` (mit Volumen-Selbstprüfung) |
| Konstruktionsregeln | `cadwb/fab/rules.py`, `/api/print/rules` |
| Drucklage mit Festigkeit | `cadwb/geometry/orient.py`, `Part.loads`, `/api/print/orient` |
| Druckplan und 3MF | `cadwb/service/druckplan.py`, `/api/print/plan` (+ `/apply`, `/export` nur Mensch) |
| Oberfläche | `ui/src/components/Druckplan.tsx` (Prüfungen, Lastfälle, Druckplan) – bewusst schlicht, Gestaltung folgt |
| Abnahme | `Nachweise/stufen/kugelschreiber/abnahme.py`, `tests/test_stufen_beispiele.py`, e2e `STUFEN-UI` |

Grenzen, ehrlich: Festigkeit ist eine Regel (Schichtrichtung gegen erklärten Lastfall), keine Simulation.
Einstellungen gelten je Platte, nicht je Teil. Drucklagen-Kandidaten kommen aus ebenen Flächen und den sechs
Grundlagen; rein runde Teile ohne ebene Fläche bekommen nur die Grundlagen. Skizzenbasierte Bausteine
(Schnapphaken, Rastnase) rechnen ihre Maße beim Einsetzen aus und sind danach nicht mehr an Parameter gebunden.
Der Kugelschreiber verriegelt über Stift und Kerbe durch Drehen; geprüft ist der gerade Hub, die Kerbe nur als freier Raum.

## Bekannte Eigenheiten

- 3D-Maus: Bei fast leerem Akku sendet der SpaceMouse-Wireless-Empfänger Werte weit außerhalb ±350. Die App
  begrenzt sie und zählt sie im Dialog als „Ausreißer“.

- Projekte aus 0.1 behalten ihre gespeicherten Bezeichnungen (z. B. „Gehaeuse“). Neue Vorlagen haben echte
  Umlaute. Geänderte Vorlagenbezeichnungen ändern die Revision der Beispiele, siehe `tests/test_examples.py`.
- e2e A05 enthält bewusst zwei gültige Wege, weil die UI je nach Zeitpunkt schon sperrt.
- Geisto: Lokale Modelle antworten gelegentlich leer. Geisto fragt dann höchstens zweimal nach (Logeintrag
  „Nachfrage“).

## Version 0.5 (2026-12-21): wo was liegt

**Datenbanken**

- `cadwb/fab/datenbank.py`: Materialien, Drucker, Filamente, `pruefe_kombination`, `ableiten`.
- `cadwb/fab/bambu.py`: alle Engine-Hersteller (`vendor_dirs`, `system_file`, Cache `_PRESETS`).
- `tools/gen_bibliothek.py`: erzeugt die 223 neuen Bibliotheksteile in `cadwb/library/start.json`. Hersteller-Werte nie erfinden, Unbekanntes bleibt `None`.

**Chat**

- `cadwb/ai/assistant.py`:
  - `discover_servers` erkennt lokale Server.
  - `AssistantJobs.chat` hält den Verlauf.
  - Neue Werkzeuge: `bauen`, `druckregeln`, `bibliothek`, `datenbank`.
- UI: `ui/src/components/Geisto.tsx` (`ConnBar`, `ChatWindow`) und `Markdown.tsx` (React-Elemente, nie innerHTML; Regeln nach KOMBA `chat-markdown.js`).

**Leitstand-UI**

- `ui/src/styles.css`: Tokens oben, der HUD-Block steht am Ende der Datei.
- `ui/src/components/Pruefstand.tsx`: Ablauf Scan → je Prüfung Halo, Zähler und Gelenkfahrt über `/api/kinematics`.
- Viewer-Methoden `setScan`, `setHalo`, `setInset`.
- `ui/src/components/Datenbank.tsx`.

**Tests:** `tests/test_datenbank.py`, `tests/test_assistant.py::test_chat_mit_verlauf_bauen_und_servererkennung`.

**Nachweise:** Bilder in `Nachweise/v05/`.

## Version 0.5.1 (2026-12-21): was man wissen muss

- **Installieren nur aus einem echten Terminal.** Aus den Werkzeugen der Claude-Desktop-App landet eine Installation nach `%LOCALAPPDATA%` in einem abgeschotteten Ordner. Die App startet dann mit „CAD-Kern nicht gefunden“. Richtig: `Start-Process -FilePath '<setup.exe>' -ArgumentList '/S' -Wait` im Terminal.
- **Testprojekte für die installierte App** liegen unter `Nachweise/v051/projekte` (echter Ordner). Start mit Projekt: `komba-factory.exe "<Projektordner>"`.
- **Abgebrochene e2e-Läufe** lassen `cad-workbench.exe` aus `.venv/Scripts` laufen. Danach scheitert `uv run` (Datei gesperrt) und der Lauf endet mit „0/0“. Diese Prozesse beenden, dann neu starten.
- **Versionswechsel nicht während eines e2e-Laufs.** `uv run` baut das Paket dann neu und die Kommandozeile liefert kurz nichts.
- **Neuer e2e-Test `V051`**: Prüfstand mit Grundprüfungen, Vorschlag-Hinweis, Druckdatenbank, Exporthinweis.
- **Prüfstand** (`ui/src/components/Pruefstand.tsx`): eigene Prüfungen zuerst, danach die Einträge aus `/api/report` ohne `test` als kurze Schritte (`basis`).
- **Vorladen der Profile**: `cadwb/service/launcher.py` (`warm`), nur im echten Dienst, nicht in Tests.
- **Speichern in zwei Schritten** (`cadwb/service/project.py`, `_switch`): erst `pending.json`, dann `model.json`, dann `index.json`. `_settle_pending` schließt beim Öffnen ab. Die Befunde stammen aus dem Codex-Bericht auf dem Zweig `claude/magical-ride-ezbc1c`. Diese Linie ist von 0.5.1 getrennt und wurde nicht zusammengeführt.

## Version 0.6 (2026-12-21): wo was liegt

- Rezeptformat `cadwb/loesungen/rezept.py`; Bibliothek, Selbsttest und Nachweise in `cadwb/loesungen/bibliothek.py`
  (sqlite `loesungen.sqlite` im Zustandsordner); Kennzahlen in `cadwb/loesungen/kennzahlen.py` (`kennzahlen.sqlite`).
- Rezepte `cadwb/loesungen/rezepte/*.json`: Stirnrad, Schiebeführung, Lageraufnahme, Platinenhalter und
  Schnappverschluss werden von `tools/rezepte/*.py` erzeugt; dort ändern und neu erzeugen.
- Lückenloser Bewegungsweg: `_certify` in `cadwb/geometry/geotests.py`. Die Bisektion nutzt eine Schranke aus
  Netzpunkten, auch für gekoppelte Paare. Opt-in über `gruendlich`.
- Auswirkung, Projektlösungen und Projektpaket-Texte: `cadwb/service/vision.py`. MakerWorld:
  `cadwb/service/makerworld.py` (Texte, Tags, Profil-3MF) und `Project._makerworld` / `video_speichern`.
- Oberfläche:
  - `ui/src/components/Loesungen.tsx` (Lösungen, Werkzeuge, Kennzahlen, Mehr Platz)
  - `ui/src/components/Video.tsx` (Aufnahme der 3D-Ansicht mit MediaRecorder)
  - `ViewerCore.beginRecording/endRecording/spin/fitBox/partBounds`
- Tests: `tests/test_loesungen.py`, `tests/test_vision_api.py`, `tests/test_bewegungsweg.py`, e2e `VISION` und `MW`.
- Grenzen (ehrlich):
  - Kurbelschwinge/Schubkurbel fehlt, weil das Baugruppenmodell keine geschlossenen Ketten und keine
    nichtlinearen Kopplungen kennt. Das wäre der nächste Kernausbau.
  - Der Kugelschreiber mit verschachtelten Schiebeteilen ist gründlich nicht lückenlos belegt (Budget).
  - Praxisnachweise und Kennzahlen entstehen erst durch echte Drucke.

## MakerWorld-Bereich (2026-12-21): wo was liegt

- `cadwb/mw/`:
  - `store.py`: sqlite `makerworld.sqlite` im Zustandsordner
  - `radar.py`: Trends, Lücken, Wettbewerbsstatus, fällige Quellen
  - `ideen.py`: Generator ohne KI, Bewertung, Ähnlichkeit
  - `auftraege.py`: Warteschlange mit eigener Engine, Stopp/Fortsetzen, Briefing
  - `paket.py`: Slice mit Gegenprobe, Demo, Checkliste, Manifest, ZIP, Video nachtragen
  - `modelle.py`: Fenster, CSV, Empfehlungen, Erträge
  - `api.py`: Routen `/api/mw/...`
- `cadwb/geometry/demo.py`: CAD-Demo (GIF) aus der Kinematik, mit Auto-Schnitt und Hinlegen langer Teile. Engine-Op `demo`.
- `cadwb/fab/bambu.py`: `run_slice(..., arrange=True)` und Gegenprobe (Profile `None` = eingebettete Einstellungen).
- UI `ui/src/components/MakerWorld.tsx`. Die e2e-Tests `MW`, `MWPEN` und `MWB` setzen `CADWB_MW_DIR` und
  `CADWB_NO_BROWSER` (dann öffnet sich kein Browser oder Explorer).
- Abnahme Kugelschreiber: `Nachweise/makerworld/kugelschreiber/abnahme.py <Zielordner>` mit Protokoll, Demo, 3MF und Texten.
- Tests: `tests/test_makerworld_bereich.py` deckt Radar, 10→5→5 mit Stopp/Fortsetzen/Blocker, Entwurf, Meine Modelle
  und Rechte ab. Dazu kommt `tests/test_vision_api.py::test_makerworld_paket...`.
