# Fortsetzen

So geht eine nächste Sitzung ohne Vorwissen weiter. Stand: 2026-12-20, Version 0.2.0. Git-Zweig `komba-factory`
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

Erwartet: 97 bestanden, 2 übersprungen (Symlink-Recht; echter Geisto-Lauf ohne LM Studio). Die Tests mit Modell und Slicer laufen nur, wenn
LM Studio bzw. Bambu Studio erreichbar sind, sonst werden sie übersprungen.

```powershell
cd ui; $env:PW_CHANNEL="chrome"; node e2e/run.cjs
```

Erwartet: 15/15, ohne lokales Modell 14/15 mit B-UI übersprungen. Mit `$env:ONLY="A-SK"` läuft nur der
Skizzentest. B-UI braucht das lokale Modell, sonst wird
B-UI übersprungen.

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
Weglassen je Bedingung), Geometrie in `cadwb/geometry/sketchgeo.py`, Endpunkte `/api/sketch/solve` und
`/api/sketch/refs`.

Die Fertigung liegt in `cadwb/fab` (Bambu-CLI, G-Code-Parser) und `cadwb/service/slicing.py` (Profile,
Aufträge, Veraltung). Agenten sind in `cadwb/mcp/server.py` (stdio) und `cadwb/ai/assistant.py`
(Geisto, nur Loopback-Modell). 3MF und Stückliste stehen in `cadwb/geometry/threemf.py`.

## Was als Nächstes sinnvoll ist (nach Wirkung)

Siehe `docs/ABNAHME.md`, Status `offen`/`teil`.

1. **A · Rest: Shell, Muster, Spiegeln, Senkung, Sweep/Loft.** Skizzen sind gebaut (`cadwb/core/sketch.py`
   Löser, `cadwb/geometry/sketchgeo.py` Profile/Extrusion/Rotation, `ui/src/components/Sketch.tsx` Editor).
   Sweep/Loft können die vorhandenen Skizzen als Querschnitt/Pfad nutzen. Offen bei Skizzen: assoziative
   Kantenprojektion (heute nur Schnappschuss), schräge Flächen.
2. **D · Baugruppen und Bewegung (D-01 bis D-10).** Instanzen mit lokalen Bezugssystemen, Gelenke,
   Kollisionsabtastung über den Bewegungsweg (OCCT-Abstand je Schritt).
3. **C · Bibliothek und Import (C-01 bis C-11).** SQLite-Index, STEP/STL/3MF/DXF als Referenz, Importprüfung
   (ARCH-17).
4. **E · Rest:** dünne Wände und Inseln in der Schnellprüfung, Drucklagenvergleich (E-09),
   Druckvarianten (E-10), Vergleich mit der Bambu-GUI dokumentieren (E-14).
5. **F · Druckerlernen (F-03, F-05, F-06):** Messreihen, Korrekturvorschläge.
6. **B · Modus Assistiert/Autonom (B-02, B-03), Auftrag mit Anforderungen (B-12 bis B-14).**
7. **Auslieferung:** Signatur, Test auf sauberem Zweitrechner ohne Internet (TEST-07), Update-Installation
   (TEST-08), Paketgröße reduzieren. 632 MB installiert; ipython/jedi/scipy kommen als harte
   Abhängigkeiten von build123d mit.

## Bekannte Eigenheiten

- Projekte aus 0.1 behalten ihre gespeicherten Bezeichnungen (z. B. „Gehaeuse“). Neue Vorlagen haben echte
  Umlaute. Geänderte Vorlagenbezeichnungen ändern die Revision der Beispiele, siehe `tests/test_examples.py`.
- e2e A05 enthält bewusst zwei gültige Wege, weil die UI je nach Zeitpunkt schon sperrt.
- Geisto: Lokale Modelle antworten gelegentlich leer. Geisto fragt dann höchstens zweimal nach (Logeintrag
  „Nachfrage“).
