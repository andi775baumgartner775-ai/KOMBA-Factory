# Lizenzübersicht

Die vollständige, aus den Paketmetadaten erzeugte Liste aller mitgelieferten Python-Pakete liegt im
Installer als `LIZENZEN.txt` bei. Sie wird von `tools/build_package.py` erzeugt.

## Mitgeliefert

| Komponente | Lizenz | Hinweis |
|---|---|---|
| CPython 3.12 (python-build-standalone) | PSF-2.0 | eigene Laufzeit im Paket |
| build123d | Apache-2.0 | CAD-Modellierung |
| ezdxf | MIT | DXF lesen (Import), über build123d mitgeliefert |
| Open CASCADE Technology über nanocct | LGPL-2.1 mit OCCT-Ausnahme | dynamisch gebunden, als eigene Dateien austauschbar |
| FastAPI, Starlette, Uvicorn, Pydantic, NumPy, SciPy, Typer | MIT / BSD | Dienst und Rechnen |
| Tauri 2 (Rust) | MIT / Apache-2.0 | Desktop-Rahmen |
| React, three.js, Vite (nur Bau) | MIT | Oberfläche |
| Geisto-Icon | eigenes Werk dieses Projekts | aus KOMBA-Gestaltung abgeleitet, Pixelquelle `design/geisto` |

## Nicht mitgeliefert (nur genutzt, wenn lokal vorhanden)

| Komponente | Lizenz | Nutzung |
|---|---|---|
| Bambu Studio 02.09.01.70 | AGPL-3.0 | Aufruf als eigenständiges Programm über die Kommandozeile, kein Code eingebunden, nicht verteilt |
| Bambu-Systemprofile | Teil von Bambu Studio | gelesen aus dessen Installationsordner, flache Kopien nur im Projekt-Arbeitsordner |
| LM Studio | proprietär, kostenlos | lokaler Modellserver für Geisto |
| Sprachmodelle (z. B. Gemma) | jeweilige Modelllizenz (Gemma Terms of Use) | vom Nutzer selbst geladen |
| WebView2 | Microsoft | Teil von Windows |

## Bau-Werkzeuge

Tauri CLI lädt beim Bau des Installers einmalig NSIS und nsis-tauri-utils von GitHub. Beide sind
zlib/MIT-artig lizenziert und nur Werkzeuge, kein Laufzeitbestandteil.
