# CAD Workbench 0.1 · lokale KI-CAD-Workbench für FDM

[Die vollständige Vision von KOMBA Factory](VISION.md)

**Neu in KOMBA Factory** · [Mechanismen, Druckberichte, KI-Werkzeuge, STEP/STL-Import, 3MF-Export und Variantenvergleich](docs/BIBLIOTHEK.md)

Lokale CAD-App (Windows x64, Deutsch): Projekt öffnen, mit der Maus oder per Vorlage konstruieren, Maße
ändern, Stellen am Modell pinnen. Claude Code oder Codex schlagen über `cad-cli` Änderungen vor; angenommen
wird nur in der App. Export: STL je Druckteil in Drucklage, STEP-Baugruppe in Montagelage.
Keine Anmeldung, keine laufende KI und kein Netzwerk für die normale Bearbeitung nötig.

- Start und Einrichtung: [docs/START.md](docs/START.md)
- Bedienung und CLI: [docs/BEDIENUNG.md](docs/BEDIENUNG.md)
- Datenvertrag: [docs/SCHEMA.md](docs/SCHEMA.md)
- Fehlerbehebung: [docs/TROUBLESHOOTING.md](docs/TROUBLESHOOTING.md)
- Abnahmebericht: [docs/ABNAHMEBERICHT.md](docs/ABNAHMEBERICHT.md) · Stand: [STATUS.md](STATUS.md)
- Fremdkomponenten: [THIRD_PARTY.md](THIRD_PARTY.md)
- Beispiele: `examples/enclosure`, `examples/plate`, `examples/agent-task`

| Ordner | Inhalt |
|---|---|
| `cadwb/core` | Modell, Typen, Ausdrücke, Befehle, Revisionen |
| `cadwb/geometry` | build123d-Adapter, Prüfungen, Tessellierung, Export |
| `cadwb/service` | Projektzugriff, Sperre, Worker, HTTP-Dienst, Starter |
| `cadwb/cli` | `cad-cli` |
| `ui` | Oberfläche (React, Three.js), Bedienungstests |
| `windows` | Einrichtung und Starter |
| `tests` | pytest |
