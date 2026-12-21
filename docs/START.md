# Start · CAD Workbench 0.1 (Windows x64)

## Einmalige Einrichtung (braucht Internet)

1. **uv** installieren, falls noch nicht vorhanden: `winget install --id=astral-sh.uv -e`
   (oder nach https://docs.astral.sh/uv/getting-started/installation/). Neues Terminal öffnen.
2. App-Ordner an einen festen Ort legen, z. B. `%LOCALAPPDATA%\CAD Workbench` (Leerzeichen und Umlaute sind erlaubt).
3. `windows\install.cmd` doppelklicken (oder im Terminal:
   `powershell -ExecutionPolicy Bypass -File windows\install.ps1`). Der Ordner muss beschreibbar sein,
   also nicht unter `C:\Program Files`; das Skript prüft das zuerst. Das Skript
   - installiert Python 3.12 über uv und genau die Paketversionen aus `uv.lock` (`uv sync --frozen --no-dev`),
   - prüft, dass der CAD-Kern lädt, und rechnet offline eine Testplatte,
   - trägt `windows\bin` in den **Benutzer**-PATH ein (`-NoPath` verhindert das). Dort liegen `cad-cli.cmd`
     für cmd/PowerShell (Codex) und `cad-cli` für Git Bash (die Shell von Claude Code unter Windows),
   - legt die Verknüpfung **CAD Workbench** auf dem Desktop und im Startmenü an (`-NoShortcut` verhindert das).

Node.js ist für die Nutzung nicht nötig: das Frontend liegt fertig gebaut in `cadwb\service\static`.
Wird der App-Ordner später verschoben, funktionieren Starter und `cad-cli` weiter (sie laden den Code
immer aus ihrem eigenen Ordner); nur Verknüpfungen und PATH-Eintrag zeigen dann noch auf den alten Ort –
`install.cmd` einfach erneut ausführen.

## Normaler Start (offline)

- Verknüpfung **CAD Workbench** doppelklicken, oder
- `windows\start.cmd` bzw. `windows\start.cmd "D:\Projekte\Gehäuse"` für einen bestimmten Projektordner, oder
- einen Projektordner per Drag & Drop auf die Verknüpfung ziehen.

Die Startseite zeigt die zuletzt in der App geöffneten Projekte (gespeichert nur im benutzerprivaten
Laufzeitordner, nicht im Projekt). Liegt ein Projekt in OneDrive/Dropbox, auf einem Netzlaufwerk oder in
einem sehr langen Pfad, erscheint ein Hinweis über dem Modell.

Ein minimiertes Konsolenfenster startet Dienst und CAD-Worker und öffnet die App im Standardbrowser
(`http://127.0.0.1:<zufälliger Port>`). Ohne Projektordner erscheint die Startseite mit
**Leeres Projekt**, **Gehäusevorlage**, **Grundplatte** und **Projekt öffnen**.

Wird dasselbe Projekt ein zweites Mal gestartet, öffnet sich die laufende App im Browser; eine zweite
Schreibinstanz entsteht nicht.

**Beenden:** `S` → „Beenden“ in der App (schließt Worker und Server und gibt die Projektsperre frei),
oder Strg+C im Konsolenfenster.

## Claude Code oder Codex dazunehmen

Die App startet keine Agenten. Den Agenten selbst in einem Terminal im **Projektordner** starten.
Dort liegen `AGENTS.md` und `CLAUDE.md` mit den Projektregeln. Der Agent arbeitet nur über
`cad-cli` (siehe `docs/BEDIENUNG.md`, Abschnitt „Agenten“). Läuft die App, verbindet sich `cad-cli`
automatisch mit ihr; sonst arbeitet `cad-cli` direkt auf dem Ordner.

## Entwicklung (alle Plattformen)

```
uv sync                      # inkl. Testwerkzeuge
uv run pytest -q             # Kern, Geometrie, Dienst
uv run cad-workbench <ordner>
cd ui && npm ci && npm run gen-types && npm run build   # Frontend nach cadwb/service/static
node e2e/run.cjs             # Bedienungstests mit Playwright gegen den echten Dienst
```

## Aktualisieren und Windows-Integration entfernen

Bei geschlossenem Programm kann ein sauberes Git-Arbeitsverzeichnis mit eingerichtetem Upstream über `windows\update.ps1` aktualisiert werden. Das Skript verwendet ausschließlich einen Fast-Forward und führt die Einrichtung erneut aus. Bei einer ZIP-Installation eine neue Version separat entpacken und einrichten.

`windows\remove-integration.ps1 -WhatIf` zeigt die geplante Entfernung von Verknüpfungen und PATH-Eintrag dieser Installation. Ohne `-WhatIf` führt es die Entfernung aus. Programmordner, Projekte und persönliche Bibliothek bleiben erhalten.
