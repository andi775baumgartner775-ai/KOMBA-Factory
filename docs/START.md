# Start · CAD Workbench 0.1 (Windows x64)

## Einmalige Einrichtung (braucht Internet)

1. **uv** installieren, falls noch nicht vorhanden: `winget install --id=astral-sh.uv -e`
   (oder nach https://docs.astral.sh/uv/getting-started/installation/). Neues Terminal öffnen.
2. App-Ordner an einen festen Ort legen, z. B. `%LOCALAPPDATA%\CAD Workbench` (Leerzeichen und Umlaute sind erlaubt).
3. Im App-Ordner ausführen:
   ```
   powershell -ExecutionPolicy Bypass -File windows\install.ps1
   ```
   Das Skript
   - installiert Python 3.12 über uv und genau die Paketversionen aus `uv.lock` (`uv sync --frozen --no-dev`),
   - prüft, dass der CAD-Kern lädt, und rechnet offline eine Testplatte,
   - trägt `windows\bin` (enthält `cad-cli.cmd`) in den **Benutzer**-PATH ein (`-NoPath` verhindert das),
   - legt die Verknüpfung **CAD Workbench** auf dem Desktop und im Startmenü an (`-NoShortcut` verhindert das).

Node.js ist für die Nutzung nicht nötig: das Frontend liegt fertig gebaut in `cadwb\service\static`.

## Normaler Start (offline)

- Verknüpfung **CAD Workbench** doppelklicken, oder
- `windows\start.cmd` bzw. `windows\start.cmd "D:\Projekte\Gehäuse"` für einen bestimmten Projektordner.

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
