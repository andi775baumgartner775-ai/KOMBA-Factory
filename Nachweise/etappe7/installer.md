# Etappe 7 – Installer (Nachweis, 2026-12-20)

Gebaut mit `uv run python tools/build_package.py` und `npm run paket` (desktop/, Tauri CLI 2.13.1, NSIS).

| Messung | Ergebnis |
|---|---|
| Installer | `desktop/src-tauri/target/release/bundle/nsis/KOMBA Factory_0.2.0_x64-setup.exe`, 194,3 MiB |
| Inhalt | eigene CPython 3.12.16 (python-build-standalone), build123d 0.15.0, OCCT/nanocct 8.0.2.2, cadwb 0.2.0, LIZENZEN.txt |
| Installation still (`/S /D=%TEMP%\kf-installtest\KOMBA Factory`), Benutzermodus, keine Adminrechte | 34,7 s, 19 964 Dateien, 632 MB |
| Laufzeit | Dienst und CAD-Worker laufen aus `…\runtime\python.exe` des Pakets (nicht aus .venv) |
| Start bis Dienst bereit (warm, 3 Läufe) | 4,6 s / 4,0 s / 4,5 s, lauscht nur auf 127.0.0.1 |
| Fenster | Splash mit Geisto („CAD-Kern startet …, es wird nichts aus dem Internet geladen“), danach Startseite; Bilder installiert-splash.jpg, installiert-startseite.jpg |
| Schließen über Fenster | 0 Restprozesse |
| Hülle hart beendet (Stop-Process), 3× | jeweils 0 Restprozesse (Job-Objekt) |
| Deinstallation still | 10,9 s, Programmordner und Startmenüeintrag entfernt, Uninstall-Eintrag entfernt |
| Bestehende Software | KOMBA-App (`%LOCALAPPDATA%\Programs\KOMBA`, eigener Uninstall-Eintrag, KOMBA.lnk) und CAD Workbench unverändert |

Nicht geprüft: Installation auf einem zweiten, sauberen Rechner; Code-Signatur (keine, Windows SmartScreen kann warnen);
erster Start ohne WebView2 (WebView2 wird nicht mitgeliefert, ist unter Windows 11 Bestandteil des Systems).
Beim Bau lädt das Tauri-Werkzeug einmalig NSIS und nsis-tauri-utils von GitHub (Bauzeit, nicht Laufzeit).

## Endgültiger Build (2026-12-20 10:51, mit vollständiger Lizenzliste)

SHA-256 `da4ff63ead6103f99081f16a9feb89810fa19ea3ac381478be98f88e4121f382`, 194,29 MiB.

Erneut geprüft:
- still installiert
- erster Start bis Dienst bereit 6,0 s, Laufzeit aus dem Paket
- hart beendet: 0 Restprozesse
- still deinstalliert, Ordner entfernt
- KOMBA-App unverändert

Testläufe gesamt:
- e2e 14/14 mit lokalem Modell (`e2e-volllauf.txt`)
- ohne Modell: B-UI meldet ehrlich SKIP und die UI zeigt „Modus Manuell“
- pytest ohne Modell 79 bestanden, 2 übersprungen (`pytest.txt`); mit Modell 80/1
