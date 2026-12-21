# Fremdkomponenten (CAD Workbench 0.1)

Stand: 2026-12-19. Quelle der Versionen: `uv.lock` (Python) und `ui/package-lock.json` (Frontend).
Lizenzangaben aus den Paket-Metadaten der installierten Versionen (bzw. der beiliegenden LICENSE-Datei), nicht geschätzt.

## Auslieferungsart

| Art | Bedeutung |
|---|---|
| **PyPI bei Einrichtung** | Nicht im Repository. `windows/install.ps1` bzw. `uv sync --frozen` lädt genau die Version aus `uv.lock` von PyPI auf den Rechner des Nutzers. Das Projekt verteilt diese Binärdateien nicht selbst. |
| **gebündelt (Frontend)** | Quelltext ist in `cadwb/service/static/assets/*.js` eingebaut und wird mit dem Repository verteilt. Lizenztexte liegen in `licenses/npm/`. |
| **nur Entwicklung** | Wird nur zum Bauen oder Testen verwendet, nicht ausgeliefert. |

Es werden **keine Slicer-Binärdateien** und keine anderen fremden Binärdateien im Repository mitgeliefert.

## Direkt verwendete Python-Pakete

| Paket | Version | Lizenz | Quelle | Auslieferung | Hinweis |
|---|---|---|---|---|---|
| build123d | 0.15.0 | Apache-2.0 | https://github.com/build123d/build123d | PyPI bei Einrichtung | CAD-Modellierung |
| nanocct | 8.0.2.2 | Apache-2.0 AND LGPL-2.1-only WITH OCCT-exception-1.0 AND weitere (siehe unten) | https://github.com/build123d/nanocct | PyPI bei Einrichtung | Python-Bindung mit nativer OpenCASCADE-Bibliothek (OCCT 8.0). Enthält native DLLs. |
| fastapi | 0.168.3 | MIT | https://github.com/fastapi/fastapi | PyPI bei Einrichtung | lokale HTTP-Routen |
| starlette | 1.11.1 | BSD-3-Clause | https://github.com/Kludex/starlette | PyPI bei Einrichtung | über FastAPI |
| uvicorn | 0.58.0 | BSD-3-Clause | https://uvicorn.dev/ | PyPI bei Einrichtung | Server, nur 127.0.0.1 |
| pydantic | 2.14.4 | MIT | https://github.com/pydantic/pydantic | PyPI bei Einrichtung | strikte Modelle, JSON Schema |
| pydantic_core | 2.50.5 | MIT | https://github.com/pydantic/pydantic | PyPI bei Einrichtung | native Erweiterung (Rust) |
| typer | 0.29.5 | MIT | https://github.com/fastapi/typer | PyPI bei Einrichtung | CLI |
| platformdirs | 4.16.0 | MIT | https://github.com/tox-dev/platformdirs | PyPI bei Einrichtung | benutzerprivater Laufzeitordner |
| httpx | 0.29.0 | BSD-3-Clause | https://github.com/encode/httpx | PyPI bei Einrichtung | nur für den In-Prozess-Weg der CLI ohne laufende App (keine Netzwerkverbindung) |

**Hinweise zu nanocct / OpenCASCADE.** Die Lizenz-Expression laut Metadaten lautet vollständig:
`Apache-2.0 AND LGPL-2.1-only WITH OCCT-exception-1.0 AND Unicode-3.0 AND dtoa AND LicenseRef-FlexLexer AND MIT AND LicenseRef-Khronos-khrplatform AND Bitstream-Vera AND FTL AND FreeImage AND Zlib AND libpng-2.0 AND libpng-1.6.35 AND LicenseRef-IJG-libjpeg-10 AND libtiff AND BSD-2-Clause AND BSD-3-Clause AND HPND-sell-variant AND LicenseRef-libpng-1.6.34 AND bzip2-1.0.6 AND LicenseRef-libuuid`.
OCCT steht unter LGPL-2.1 mit OCCT-Ausnahme. Weil das Projekt die Bibliothek nicht selbst weitergibt, sondern der Nutzer sie unverändert von PyPI bezieht und dynamisch lädt, ist keine Änderung oder statische Einbindung im Spiel. Wer ein Release mit gebündelter `.venv` bauen möchte, muss die Lizenztexte aus `nanocct-*.dist-info/licenses/` beilegen und die LGPL-Pflichten (Austauschbarkeit der Bibliothek, Quellhinweis) erfüllen. Für 0.1 ist das **nicht** vorgesehen.

**Windows-Verfügbarkeit (geprüft im Lockfile).** Für alle 75 gesperrten Pakete gibt es entweder ein reines Python-Wheel oder ein `cp312`/`abi3`/`py3-none`-Wheel für `win_amd64` (u. a. nanocct, numpy, scipy, pydantic-core, lib3mf, pillow, psutil). `py-lib3mf` wird nur unter Linux/aarch64 verwendet.

## Indirekte Python-Pakete (über build123d, FastAPI, Typer)

| Paket | Version | Lizenz |
|---|---|---|
| annotated-doc | 0.0.7 | MIT |
| annotated-types | 0.8.0 | MIT |
| anyio | 4.16.0 | MIT |
| anytree | 2.13.0 | Apache-2.0 |
| asttokens | 3.0.2 | Apache-2.0 |
| bd_materials | 0.2.6 | Apache-2.0 |
| certifi | 2026.11.20 | MPL-2.0 |
| charset-normalizer | 3.5.3 | MIT |
| click | 8.5.1 | BSD-3-Clause |
| colorama (nur Windows) | 0.4.6 | BSD-3-Clause |
| dataclasses-json | 0.6.7 | MIT |
| deprecated | 3.0.1 | MIT |
| executing | 2.3.0 | MIT |
| ezdxf | 1.4.5 | MIT |
| fonttools | 4.69.1 | MIT |
| h11 | 0.16.0 | MIT |
| httpcore | 1.0.9 | BSD-3-Clause |
| idna | 3.22 | BSD-3-Clause |
| ipython | 9.19.1 | BSD-3-Clause |
| ipython_pygments_lexers | 1.2.0 | BSD-3-Clause |
| jedi | 0.20.2 | MIT |
| lib3mf | 2.5.0 | BSD (enthält native Bibliothek) |
| markdown-it-py | 4.4.0 | MIT |
| marshmallow | 3.26.2 | MIT |
| matplotlib-inline | 0.2.2 | BSD-3-Clause |
| mdurl | 0.1.2 | MIT |
| mypy_extensions | 1.2.0 | MIT |
| numpy | 2.5.5 | BSD-3-Clause AND 0BSD AND MIT AND Zlib AND CC0-1.0 |
| ocp_gordon | 0.4.0 | Apache-2.0 |
| ocpsvg | 0.8.0 | Apache-2.0 (LICENSE-Datei; Metadatenfeld leer) |
| opentelemetry-api | 1.46.2 | Apache-2.0 |
| packaging | 26.4 | Apache-2.0 OR BSD-2-Clause |
| parso | 0.8.8 | MIT |
| pexpect | 4.9.0 | ISC |
| pillow | 13.0.0 | MIT-CMU |
| prompt_toolkit | 3.0.53 | BSD-3-Clause |
| psutil | 7.2.2 | BSD-3-Clause |
| ptyprocess | 0.7.0 | ISC |
| pure_eval | 0.2.4 | MIT |
| py-lib3mf (nur Linux aarch64) | 2.5.0 | BSD |
| pygltflib | 1.16.5 | MIT |
| pygments | 2.21.0 | BSD-2-Clause |
| pyparsing | 3.3.4 | MIT |
| requests | 2.34.2 | Apache-2.0 |
| rich | 15.0.0 | MIT |
| scipy | 1.18.1 | BSD-3-Clause (enthält native Bibliotheken) |
| shellingham | 1.5.4 | ISC |
| stack-data | 0.6.3 | MIT |
| svgelements | 1.9.6 | MIT |
| svgpathtools | 1.8.0 | MIT |
| svgwrite | 1.4.3 | MIT |
| threejs-materials | 1.2.5 | Apache-2.0 |
| traitlets | 5.16.1 | BSD-3-Clause |
| trianglesolver | 1.2 | MIT |
| typing-inspect | 0.9.0 | MIT |
| typing-inspection | 0.4.5 | MIT |
| typing_extensions | 4.16.0 | PSF-2.0 |
| urllib3 | 2.8.1 | MIT |
| wcwidth | 0.9.6 | MIT |
| webcolors | 24.8.0 | BSD-3-Clause |
| wrapt | 2.5.2 | BSD-2-Clause |

`opentelemetry-api` ist eine Abhängigkeit von FastAPI und enthält nur die API ohne Exporter. Die App konfiguriert keine Telemetrie; der Offline-Test (siehe `docs/ABNAHMEBERICHT.md`) läuft ohne jede Netzwerkschnittstelle außer Loopback.

## Frontend (gebündelt in `cadwb/service/static`)

| Paket | Version | Lizenz | Quelle | Lizenztext |
|---|---|---|---|---|
| lucide-react | 1.94.0 | ISC, MIT | https://github.com/lucide-icons/lucide | `licenses/npm/lucide-react.LICENSE.txt` |
| react | 19.3.1 | MIT | https://github.com/facebook/react | `licenses/npm/react.LICENSE.txt` |
| react-dom | 19.3.1 | MIT | https://github.com/facebook/react | `licenses/npm/react-dom.LICENSE.txt` |
| scheduler | 0.28.0 | MIT | https://github.com/facebook/react | `licenses/npm/scheduler.LICENSE.txt` |
| three | 0.187.0 | MIT | https://github.com/mrdoob/three.js | `licenses/npm/three.LICENSE.txt` |

Das Frontend lädt nichts aus dem Netz: keine CDN-Skripte, keine Webfonts (Systemschrift), CSP `default-src 'self'`.

## Nur Entwicklung und Tests (nicht ausgeliefert)

| Paket | Version | Lizenz | Zweck |
|---|---|---|---|
| pytest (+ iniconfig, pluggy) | 9.2.0 | MIT | Tests |
| vite | 8.4.4 | MIT | Frontend-Build |
| @vitejs/plugin-react | 6.3.1 | MIT | Frontend-Build |
| typescript | 7.1.2 | Apache-2.0 | Typprüfung |
| json-schema-to-typescript | 16.0.0 | MIT | TS-Typen aus dem JSON Schema |
| @types/react, @types/react-dom, @types/three | siehe package-lock | MIT | Typen |
| Playwright + Chromium | vorinstalliert in der Testumgebung | Apache-2.0 / BSD | Bedienungstests, nicht im Repository |
| PowerShell (Linux-Paket von packages.microsoft.com) | 7.7.1 | MIT | Syntax- und Ablaufprüfung von `install.ps1`, nicht im Repository |
| trimesh | 4.x | MIT | einmalige, unabhängige Gegenprüfung der STL-Dateien (`uv run --with`), keine Projektabhängigkeit |

## Laufzeitwerkzeuge auf dem Zielrechner

| Werkzeug | Lizenz | Herkunft |
|---|---|---|
| uv | MIT OR Apache-2.0 | vom Nutzer installiert (z. B. `winget install astral-sh.uv`) |
| Python 3.12 | PSF-2.0 | von `uv python install 3.12` bezogen (python-build-standalone) |

## Maßtabellen für Kaufteile

Die [sieben Maßtabellen aus bd_warehouse](cadwb/core/dimensions/README.md) werden mit der Anwendung ausgeliefert. Die [Apache-Lizenz 2.0](cadwb/core/dimensions/LICENSE) liegt neben den Daten. Für die Verwendung wird keine zusätzliche Python-Bibliothek installiert.
