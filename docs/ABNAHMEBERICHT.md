# Abnahmebericht · CAD Workbench 0.1 (Phase 1, M0–M5)

Stand: 2026-12-19 · Branch `claude/magical-ride-ezbc1c`

## Testumgebung – bitte zuerst lesen

Alle automatischen Tests liefen in einem **Linux-Container (x86_64) ohne GPU**, nicht auf dem Ziel-PC.

- **Keine echte Windows-Oberfläche verfügbar.** `windows/install.ps1`, `start.cmd`, `cad-cli.cmd`, die
  Verknüpfung, Windows-Dateisperren (msvcrt), Junctions und der native Ordnerdialog wurden **nicht unter
  Windows ausgeführt**. Geprüft ist nur, dass für alle gesperrten Pakete Windows-x64-Wheels für
  Python 3.12 existieren und der gleiche Python-Code unter Linux läuft.
- **Kein Slicer verfügbar.** Bambu Studio / OrcaSlicer wurden nicht geöffnet. Ersatzweise wurden die STL
  mit dem eigenen Leser **und** unabhängig mit trimesh 4 nachgemessen, STEP mit OCCT zurückgelesen.
- **Keine echte Maus, kein Drucker.** Mausbedienung wurde mit Playwright-Mausereignissen in Chromium
  (Software-Rendering SwiftShader) getestet. Es wurde nichts gedruckt; eine erfolgreiche Softwareprüfung ist
  kein Nachweis einer physischen Passung.
- Leistungswerte stammen aus diesem Container und sind auf dem Ziel-PC zu wiederholen.

## Ergebnis je Abnahmeszenario

Legende: **bestanden** = automatischer Test grün in dieser Umgebung · **offen** = Teil kann hier nicht
geprüft werden · **fehlgeschlagen** = keiner.

| ID | Ergebnis | Nachweis | Offen / Grenzen |
|---|---|---|---|
| A01 | **bestanden** | `test_a01_plate`: ein Solid, 80 × 50 × 3 mm, Volumen 11 962,3009 mm³, Sollwert 12 000 − π·2²·3 = 11 962,3009 mm³. Neuöffnen ergibt dieselbe Revision. Offline-Lauf im Netz-Namespace ohne Netzwerk (nur Loopback) inkl. Einrichtung aus frischem Klon | Windows-Ziel-PC |
| A02 | **bestanden** | Browser `A02`: Breite 80 → 90 in der Parameterliste. Innenbreite 86, Rand außen 85,6, Deckel 90 × 50 × 5 mm, Kamerazustand identisch | echte Maus |
| A03 | **bestanden** | Browser `A03` + `test_a03_proposal_equals_ui_change`: CLI-Vorschlag gleicher Ausgangsstand, Modell vor Annahme bytegleich, nach Annahme in der UI gleiche normalisierte Modelldaten/Revision wie A02 | – |
| A04 | **bestanden** | Browser `A04`: Pin am Deckel → in `cad-cli context`; Vorschlag `clearance = 0,25` → Rand 75,5 × 45,5, Außenmaße unverändert; Verwerfen ohne Änderung an `model.json`. Zusätzlich mit der mitgelieferten Datei `examples/agent-task/change.json` (`test_agent_task_from_example_file`) ohne KI-Aufruf | – |
| A05 | **bestanden** | Browser `A05` + `test_a05_conflict`: offener Vorschlag, Benutzer ändert Höhe auf 30 → Annahme scheitert mit `REVISION_CONFLICT`, Höhe 30 bleibt | – |
| A06 | **bestanden** | `test_a06_errors_leave_file_intact`: zu große Wand (`OUT_OF_RANGE`), Zyklus (`REF_CYCLE`), mehrdeutige Kante (`REFERENCE_UNRESOLVED` mit Kandidaten), zu großer Radius (`GEOMETRY_ERROR`); jeweils Einzelfehler, Datei bytegleich | – |
| A07 | **bestanden** | `test_a07_collision_and_reset`: Deckel +1 mm in X → Kollision `fail`, gemeinsames Volumen 109,44 mm³ (= 0,8 × 45,6 × 3, rechnerisch bestätigt); zurück → nur Kontakt, keine Kollision; Drucklage unverändert | – |
| A08 | **bestanden** | `test_a08_reference_excluded_from_export` + Browser `M4-UI`: Referenzkörper bleibt in Kollisionsprüfung, fehlt im Export und steht als „ausgeschlossen“ im Manifest; ausgeblendetes Druckteil `case` wird trotzdem exportiert | – |
| A09 | **bestanden (Software) / offen (Slicer)** | `test_a09_export_dims`: STEP 2 Solids, Gesamthöhe 27 mm; STL Gehäuse 80 × 50 × 25, Deckel 80 × 50 × 5, Deckelplatte liegt unten (Aufstandsfläche 80 × 50 mm gemessen). Unabhängig mit trimesh: beide STL wasserdicht, konsistente Orientierung, Volumen 19 592,0 / 9 132,8 mm³, z_min = 0 | **Import in Bambu Studio/OrcaSlicer nicht geprüft** (kein Slicer). Bitte manuell: beide STL als getrennte Objekte laden, Höhen 25 und 5 mm ablesen |
| A10 | **bestanden** | `test_a10_worker_kill_timeout_and_rapid_changes`, `test_a10_write_failure_keeps_last_state`, `test_simulated_write_error_via_service`, Browser `A10-UI`: Worker per Debug-Endpunkt beendet, UI bleibt bedienbar, automatischer Neustart; Zeitlimit bricht ab und startet neu; zehn schnelle Änderungen → angezeigt wird die neueste Revision, kein älteres Ergebnis überschreibt sie; simulierter Schreibfehler → `WRITE_FAILED`, Datei unverändert, letzter Stand wiederherstellbar | Echte Abstürze des nativen Kerns unter Windows |
| A11 | **bestanden** | `test_a11_batch_undo_redo_restart`: Stapel mit zwei Befehlen, ein Undo nimmt beide zurück, Redo und Neuöffnen liefern das richtige Modell | – |
| A12 | **bestanden** | `test_a12_testfit` + Browser `M4-UI`: fünf STL, Innenmaße im Kern gemessen 10,30 × 6,30 / 10,40 × 6,40 / 10,50 × 6,50 / 10,60 × 6,60 mm, Steckstück 10 × 6 × 5, Revision unverändert | Druck des Prüfsatzes |
| A13 | **bestanden (Linux) / offen (Windows)** | `test_a13_paths`, `test_symlink_escape_rejected`, `test_paths_rejected`, `test_host_and_origin_checks`: Projektpfade mit Leerzeichen und Umlauten funktionieren; reservierte/ungültige Windows-Dateinamen abgewiesen; Symlink aus dem Projekt heraus abgewiesen; fremder Host, fremde Origin, `Sec-Fetch-Site: cross-site`, fehlende Sitzung → 403/401 | **Junctions und echte Windows-Pfade** nicht auf Windows getestet (Code nutzt `os.path.realpath`, das unter Windows Junctions auflöst) |
| A14 | **bestanden** | Browser `A14`: leeres Projekt, Platte per Werkzeug, Fläche anklicken → Bohrung, Kante anklicken → Fase (Selektor „parallel X, Y = Minimum, Z = Maximum“), zweites Teil (Zylinder), Fase in der Timeline auf 1,5 mm geändert, Messen zweier Ecken = 80 mm (Kernel), Export `platte.stl`, `stift.stl`, `assembly.step`, Undo | echte Maus |

**Zusammenfassung:** 14 von 14 Szenarien in dieser Umgebung bestanden. **Offen:** Slicerimport (A09),
Windows-spezifische Prüfungen (A13 Junctions, Installation/Start/Verknüpfung, Dateisperre), Bedienung mit
echter Maus (M2-Freigabekriterium „tatsächlicher Maustest“), Leistung auf dem Ziel-PC, physische Passung.
Es gibt deshalb **keine pauschale Fertigmeldung**: die offenen Pflichtprüfungen müssen auf dem Ziel-PC
nachgeholt werden (Checkliste unten).

## Leistung (Referenzgehäuse, dieser Container, ohne GPU)

| Messung | Wert |
|---|---|
| Warme Maßänderung über die UI, 20 Wiederholungen (Commit, Rebuild, Tessellierung, Neuzeichnen) | Median 384 ms, P95 400 ms, Max 403 ms (Ziel < 500 ms) |
| Einzelne UI-Änderung A02 (Eingabe bis neue Revision sichtbar) | 439 ms |
| Kaltstart: Prozessstart bis Startlink erreichbar (inkl. Worker-Vorwärmen) | 1,62 s |
| Erster Modell-Build nach Start | 82 ms |
| Bildrate beim Orbit, Software-Rendering SwiftShader | ca. 49–50 FPS (Ziel 60 FPS auf echter GPU, hier nicht messbar) |
| Dienstaufrufe während Kamerabewegung | 0 |

Median = 11. von 20 sortierten Werten, P95 = 19. von 20 (Nearest-Rank).

## Sicherheit und Betrieb (geprüft)

- Nur `127.0.0.1`, zufälliger Port, Host- und Origin-Prüfung, keine CORS-Regeln, CSP `default-src 'self'`.
- Sitzung über einen Startlink mit zufälligem Schlüssel je App-Start → HttpOnly/SameSite=Strict-Cookie; Schreibaufrufe
  der UI brauchen zusätzlich `X-CAD-UI`. CLI nutzt einen eigenen Schlüssel aus der benutzerprivaten
  Laufzeitdatei und kann **nicht** annehmen, committen, Einstellungen ändern oder den Dienst beenden
  (`test_cli_token_cannot_accept_or_commit`).
- JSON ≤ 2 MiB, Tiefe ≤ 64, Ausdrücke ≤ 16, Stapel ≤ 200; unbekannte Felder/doppelte Schlüssel abgewiesen.
- Worker-Zeitlimit 30 s, danach kontrollierter Abbruch und Neustart. Die Prozessgrenze ist **keine Sandbox**.
- Kein Ausführen von Projektcode, keine Hooks, keine Paketinstallation zur Laufzeit, keine Agentenprozesse,
  keine Nachrichten an externe Dienste. Nachweis Offline: komplette pytest- (50) und Browser-Suite (9)
  in einem Netz-Namespace nur mit Loopback grün; Frontend-Bundle enthält keine externen Ladeadressen.
- Exporte und Varianten überschreiben nie; `model.json` wird atomar ersetzt.

## Testläufe

| Lauf | Ergebnis |
|---|---|
| `uv run pytest -q` | 50 bestanden (Kern 18, Geometrie/Projekt 23, Dienst 7, Beispiele 2) |
| `node ui/e2e/run.cjs` (Playwright, echter Dienst, echter Worker) | 9/9 bestanden: NAV, A02, PERF, A10-UI, A03, A04, A05, A14, M4-UI; Ergebnisse in `ui/e2e/results.json` |
| Offline (Netz-Namespace, nur Loopback): pytest + Browser-Suite | 50 + 9 bestanden |
| Frischer Klon: `uv sync --frozen --no-dev`, danach offline `init`, `check`, `export`, `testfit`, App-Start, erster Build, Beenden | alles erfolgreich, Launcher-Exitcode 0 |
| Zweitstart desselben Projekts | öffnet laufende Instanz, keine zweite Schreibinstanz |

## Manuelle Nachprüfung auf dem Ziel-PC (offen)

1. `windows\install.ps1` ausführen; Verknüpfung „CAD Workbench“ starten; Startseite erscheint.
2. Gehäusevorlage anlegen in einem Ordner mit Leerzeichen und Umlaut; Breite 80 → 90 (A02) mit echter
   Maus; Orbit/Pan/Zoom flüssig? Bildrate in der Statuszeile ablesen.
3. Junction (`mklink /J`) im Projektordner, die nach außen zeigt, als Exportziel bzw. Projektdatei
   verwenden → muss mit `INVALID_PATH` abgewiesen werden.
4. Export öffnen in Bambu Studio/OrcaSlicer: zwei getrennte Objekte, Höhe 25 bzw. 5 mm, Deckelplatte
   liegt unten (A09). `assembly.step` in einem CAD öffnen: zwei Körper, 27 mm.
5. Spieltest drucken (nur nach Ihrer Freigabe am Drucker), Ergebnis als Drucknotiz erfassen.
6. Claude Code oder Codex im Projektordner starten, `AGENTS.md` lesen lassen, Pin-Auftrag A04 real
   durchspielen.
