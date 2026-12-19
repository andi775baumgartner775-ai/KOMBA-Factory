# Fehlerbehebung

| Symptom | Ursache | Abhilfe |
|---|---|---|
| `install.ps1`: „uv ist nicht installiert“ | uv fehlt oder neues Terminal nicht geöffnet | `winget install --id=astral-sh.uv -e`, neues Terminal, Skript erneut |
| `install.ps1` bricht bei `uv sync` ab | keine Internetverbindung bei der Einrichtung, Proxy | Einrichtung braucht einmalig Netz; danach läuft alles offline |
| `start.cmd`: „Umgebung fehlt“ | `.venv` nicht angelegt oder App-Ordner verschoben | `windows\install.ps1` erneut ausführen |
| Browser öffnet sich nicht | Standardbrowser nicht gesetzt | Adresse aus dem Konsolenfenster öffnen (`http://127.0.0.1:<port>`). Der Link `…/launch?k=…` steht in der Laufzeitdatei, siehe unten |
| „Ungültiger Startlink“ / 401 | Seite aus altem Tab, App wurde neu gestartet | Über die Verknüpfung neu öffnen (jeder Start hat einen neuen Schlüssel) |
| `LOCK_BUSY` | Projekt ist in einer anderen App-Instanz geöffnet | Ein zweiter Start desselben Projekts öffnet automatisch die laufende App. Ist die alte Instanz abgestürzt, gibt das Betriebssystem die Sperre mit dem Prozess frei |
| `REVISION_CONFLICT` bei Übernahme | Modell wurde nach dem Vorschlag geändert | Agent soll `cad-cli context` neu lesen und den Vorschlag auf der aktuellen Revision neu stellen |
| `PROPOSAL_CHANGED` | Vorschlagsdatei wurde nach der Prüfung verändert | Vorschlag erneut ansehen; nur der geprüfte Inhalt kann übernommen werden |
| `REFERENCE_UNRESOLVED` | Kantenselektor trifft nach Maßänderung 0 oder mehrere Kanten | Fase/Rundung in der Timeline anklicken und Kante neu wählen, oder Maß zurücknehmen. Es wird nichts still ersetzt |
| `GEOMETRY_ERROR` bei Rundung | Radius zu groß für die Kante | Kleineren Radius wählen |
| `WORKER_TIMEOUT` / „Worker abgestürzt“ | CAD-Kern hing > 30 s oder ist beendet worden | Der Worker wird automatisch neu gestartet; letzter gültiger Stand bleibt. Manuell: `S` → „CAD-Worker neu starten“ |
| `WRITE_FAILED` | Datei gesperrt (Virenscanner, Synchronisierung), Platte voll, keine Rechte | Ursache beheben und erneut übernehmen. `model.json` wird nur atomar ersetzt und bleibt unbeschädigt |
| „model.json ungültig“ beim Öffnen | Datei extern beschädigt | Projekt öffnet nur lesend. „Letzten bestätigten Stand wiederherstellen“ legt die defekte Datei als `model.json.defekt-<zeit>` ab und schreibt den letzten Historienstand |
| Extern geänderte `model.json` | Editor oder Git hat die Datei geändert | `S` → „Externen Stand neu laden“. Übernahmen auf veraltetem Stand werden abgewiesen |
| `INVALID_PATH` | Pfad außerhalb des Projektordners, Verknüpfung/Junction nach außen, unzulässiger Windows-Dateiname (`CON`, `NUL`, `<>:"/\|?*`, Punkt/Leerzeichen am Ende) | Anderen Namen bzw. Ort wählen |
| `cad-cli` nicht gefunden | PATH-Eintrag fehlt oder Terminal alt | Neues Terminal; sonst `"<App>\windows\bin\cad-cli.cmd"` (cmd/PowerShell) bzw. `"<App>/windows/bin/cad-cli"` (Git Bash) direkt aufrufen |
| `cad-cli` meldet `LOCK_BUSY`, obwohl die App läuft | früher: Systemproxy leitete den Loopback-Aufruf um | Behoben: die CLI verwendet für `127.0.0.1` nie einen Proxy. Bei älteren Ständen `NO_PROXY=127.0.0.1` setzen |
| Hinweis „synchronisierter Cloud-Ordner“ | Projekt liegt in OneDrive/Dropbox/… (unter Windows liegen „Dokumente“ oft in OneDrive) | Funktioniert, aber der Sync kann Dateien kurz sperren (die App wiederholt das Speichern bis ca. 2 s) oder ältere Stände zurückspielen. Besser lokaler Ordner, z. B. `C:\CAD\` |
| `INVALID_PATH` „Ausgabepfad wäre … Zeichen lang“ | Windows-Grenze von 260 Zeichen beim Export | Projekt an einen kürzeren Ort verschieben |
| Umlaute in `cad-cli`-Ausgabe falsch | Terminal liest nicht UTF-8 | `cad-cli` schreibt immer UTF-8. In PowerShell 5.1: `[Console]::OutputEncoding = [Text.Encoding]::UTF8` |
| Ansicht ruckelt | Integrierte Grafik, Browser ohne Hardwarebeschleunigung | Hardwarebeschleunigung im Browser aktivieren. Kamera bewegt sich ohne CAD-Kern |

**Laufzeitdatei und Logs.** Benutzerprivater Ordner (`%LOCALAPPDATA%\cad-workbench` unter Windows;
überschreibbar mit `CADWB_STATE_DIR`): `instances.json` (Port, Startlink, CLI-Schlüssel der laufenden
Instanzen) und Sperrdateien. Diese Datei nicht weitergeben.

**Diagnose:** `CADWB_DEBUG=1` aktiviert zusätzliche Testendpunkte (Worker absichtlich beenden,
künstliche Verzögerung). Nur für Tests.
