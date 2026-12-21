# STATUS · CAD Workbench 0.1 (Phase 1)

Aktueller Ausbau unter [Bibliothek und Druckanalyse](docs/BIBLIOTHEK.md). Die nachfolgenden Angaben dokumentieren den früheren Stand von Phase 1.

Stand 2026-12-19 · Branch `claude/magical-ride-ezbc1c` · Phase 1 (M0–M5) abgeschlossen bis auf die
offen ausgewiesenen Prüfungen auf dem Ziel-PC. **Entwicklung hier beendet.** Phase 2 wurde nicht begonnen
(keine Menüs, Platzhalter oder Abhängigkeiten dafür).

Abschlussbericht: [`docs/ABNAHMEBERICHT.md`](docs/ABNAHMEBERICHT.md) · Start: [`docs/START.md`](docs/START.md)

## M0 · Machbarkeit

- Repository war leer (keine vorhandenen Regeln oder Nutzeränderungen).
- Gewählte Kombination: Python 3.12, **build123d 0.15.0** mit OCCT-Bindung **nanocct 8.0.2.2** (OCCT 8.0),
  festgeschrieben in `uv.lock`. Windows-x64-Wheels für alle 75 gesperrten Pakete im Lockfile geprüft.
- Platte aus Abschnitt 4.1: 1 Solid, 80 × 50 × 3, Volumen 11 962,30089 mm³ (= 12 000 − 12π).
  Gehäuse: 19 592 mm³, Deckel 9 132,8 mm³, Deckel in Montage z = 22 … 27, Überschneidung 0.
- Kante gewählt, Breite 80 → 90 geändert: Selektor trifft weiterhin genau die gewünschte Kante; bei
  Mehrdeutigkeit `REFERENCE_UNRESOLVED` (Test `test_m0_edge_selection_survives_width_change`).
- STEP zurückgelesen (2 Solids, 27 mm); STL mit 0,05 mm / 0,15 rad: geschlossen, Maße exakt.
- **Viewer-Entscheidung (Abweichung vom Plan dokumentiert):** ocp-tessellate 3.7.0 lief mit nanocct.
  three-cad-viewer wurde **nicht** eingebaut: er bringt eigenen Baum, eigene Werkzeugleiste und eigene
  Navigation mit, die dem geforderten Layout (Baum links, Eigenschaften rechts, Fusion-Mausbelegung) und der
  exakten Zuordnung Auswahl → Kernel-Fläche/-Kante widersprechen. Ausgeliefert wird nur der direkte
  Three.js-Viewer (`ui/src/viewer/core.ts`) mit eigener Tessellierung je Fläche (`geometry/tessellate.py`),
  die jedes Dreieck einer Kernel-Fläche und jedes Liniensegment einer Kernel-Kante zuordnet.
  ocp-tessellate ist keine Abhängigkeit.

## M1 · Kern

- `cadwb/core`: strikte Pydantic-Modelle + JSON Schema, Ausdrücke als Datenbäume, Revision per SHA-256,
  Befehle (16), Stapel, Agentenregeln, semantische Prüfung, Anforderungen, Vorlagen (leer, Platte, Gehäuse).
- `cadwb/geometry`: build123d-Adapter, Kantenselektoren, Kollision, Prüfbericht, Export, Spieltest, Messen.
- `cadwb/service`: Projekt mit OS-Dateisperre, atomaren Schreibvorgängen, Historie (Undo/Redo 30),
  Wiederherstellung, Vorschläge mit Inhalts-Hash, Annotationen, Worker-Prozess mit 30-s-Zeitlimit,
  FastAPI-Dienst mit Sicherheitsprüfungen.
- `cadwb/cli`: `cad-cli` (Typer) mit context, schema, inspect, check, propose, diff, proposals, init,
  testfit, export; verbindet sich mit laufender App, sonst In-Prozess.
- Tests: A01, A06, A07, A11 + Kernfälle.

## M2 · Manuelle Nutzung

- Startseite, Viewer, Baum, Parameter mit Vorschau (150 ms gebündelt, nur neuester Auftrag), Timeline,
  Werkzeuge (Quader, Zylinder, Extrusion, Bohrung, Fase, Rundung, Verschieben, Duplizieren),
  Fusion-Mausbelegung, Ansichten 1–6/0, Messen (Kernel), Schnitt, Isolieren, Undo/Redo, Kontextmenü,
  Befehlsliste (S), Prüfbericht.
- Browsertests NAV, A02, PERF, A14 grün. Korrigiert in M5-Abnahme: Kantenauswahl rechnete den
  Trefferpunkt nicht perspektivisch korrekt und verwarf dadurch sichtbare Kanten als verdeckt.

## M3 · Zusammenarbeit

- Pins (an lokalem Teilpunkt, veraltet-Erkennung), `cad-cli context`, Vorschläge, Vergleich, Vorher/Nachher
  mit gleicher Kamera, Annehmen/Verwerfen nur in der UI, Konflikterkennung, `AGENTS.md` + `CLAUDE.md`
  im Projekt.
- Beispielauftrag als Datei: `examples/agent-task/change.json` (Test ohne KI-Aufruf).
- Browsertests A03, A04, A05 grün.

## M4 · Druckvorbereitung

- Prüfbericht mit pass/warn/fail/unknown/error, Drucklagen, Export STL/STEP + Manifest, Referenzkörper,
  Spieltest (5 STL), Favoriten mit abhängigen Werten, Druckraumprüfung, Drucknotizen, Varianten.
- Browsertest M4-UI (A08, A12 in der Oberfläche) und pytest A08, A09, A12 grün.
- Slicerprüfung: **offen** (kein Slicer verfügbar); Ersatz: unabhängige STL-Prüfung mit trimesh.

## M5 · Auslieferung

- `windows/install.ps1` (uv, Python 3.12, `uv sync --frozen --no-dev`, Selbsttest, PATH, Verknüpfungen),
  `windows/start.cmd` (offline, ruft `.venv` direkt auf), `windows/bin/cad-cli.cmd`, Icon.
- Gebündeltes Frontend in `cadwb/service/static` (Node nur für Entwicklung).
- Zweitstart desselben Projekts öffnet die laufende Instanz.
- Doku: `docs/START.md`, `docs/BEDIENUNG.md`, `docs/SCHEMA.md`, `docs/TROUBLESHOOTING.md`,
  `docs/ABNAHMEBERICHT.md`, `THIRD_PARTY.md`, Lizenztexte `licenses/npm/`.

## Nachprüfung Windows-Tauglichkeit und Ergänzungen (nach M5)

Gezielte Durchsicht auf Windows-Fehler, Funde wo möglich unter Linux reproduziert und behoben (Details mit
Nachweisen in `docs/ABNAHMEBERICHT.md`):

- CLI umgeht Proxys für die Loopback-Verbindung (vorher: mit Firmenproxy falsches `LOCK_BUSY`).
- CLI schreibt immer UTF-8 (vorher: Absturz bei Zeichen außerhalb der Windows-Codepage).
- Atomares Speichern wiederholt kurz bei Sperren durch Virenscanner/OneDrive.
- Vorabprüfung der Exportpfadlänge (260 Zeichen).
- `install.ps1` korrigiert (leerer PATH, `Join-Path`, stderr von `uv`, Schreibrechte), `install.cmd` für
  Doppelklick, mit PowerShell 7.7.1 durchgespielt.
- `cad-cli` auch für Git Bash; `.gitattributes` für stabile Zeilenenden; Starter setzen `PYTHONPATH`.
- Eigene Ergänzungen: zuletzt geöffnete Projekte, Hinweis bei Cloud-/Netz-/Langpfad, Messwerte bei
  bestandenen Prüfungen.

## Ausgeführte Befehle (Auswahl)

```
uv lock && uv sync
uv run pytest -q                                   # 55 bestanden
cd ui && npm ci && npm run gen-types && npm run build
node ui/e2e/run.cjs                                # 10/10 bestanden
unshare -rn …                                      # pytest + Browsertests ohne Netzwerk: grün
git clone … && uv sync --frozen --no-dev           # frischer Klon, danach Offline-Ablauf
```

## Messwerte (Container ohne GPU)

| Messung | Wert |
|---|---|
| Warme Maßänderung über die UI, 20× | Median 384–400 ms, P95 400–419 ms (mehrere Läufe) |
| Kaltstart bis Startlink | 1,62 s; erster Build 82 ms |
| Orbit, Software-Rendering | 41–50 FPS (60 FPS auf GPU nicht messbar) |

## Bekannte Grenzen und Fehler

- Nicht auf Windows, nicht mit Slicer, nicht mit echter Maus, nicht mit Drucker getestet (siehe Bericht).
- Windows-spezifische Pfade (msvcrt-Sperre, Junctions, `multiprocessing` spawn unter Windows, tkinter-
  Ordnerdialog) sind implementiert, aber nur unter Linux ausgeführt.
- Modellumfang Phase 1: Quader, Zylinder, Bohrung, Fase, Rundung; Extrusion nur mit Rechteck- oder
  Kreisprofil auf XY/XZ/YZ (keine Skizzen). Kantenselektoren nur für gerade Kanten.
- Keine Zieh-Griffe im Viewer; „vereinfachte Vorschau beim Ziehen“ ist als Vorschau während der
  Zahleneingabe umgesetzt (gröbere Tessellierung, nur neuester Auftrag).
- Kollisionsprüfung statisch in Montagelage, keine Montagebewegung. FDM-Hinweise nur für Parameter der Art
  `wall`.
- Frontend-Bundle ist ein einzelnes Skript (≈ 860 kB, Vite-Größenwarnung), lädt lokal.
- Der Median in der Leistungsmessung ist der 11. von 20 sortierten Werten.

## Nächster Schritt

Manuelle Abnahme auf dem Windows-Ziel-PC nach der Checkliste in `docs/ABNAHMEBERICHT.md`
(Installation, echte Maus, Junction-Test, Slicerimport, optional Testdruck nach Freigabe am Drucker).
Keine weitere Entwicklung ohne neuen Auftrag.
