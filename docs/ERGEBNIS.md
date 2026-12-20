# Ergebnis KOMBA Factory · Stand 2026-12-20

**Kurz:** KOMBA Factory 0.2.0 ist **nicht vollständig abgenommen**.

Gebaut, getestet und als Windows-Installer geprüft ist:
- ein lauffähiger, lokaler Kern: Tauri-2-Desktop, CAD-Dienst, KOMBA-Design mit Geisto
- echter Slicer-Anschluss, MCP-Server, lokaler KI-Assistent
- 3MF und Stückliste
- Skizzen mit eigenem 2D-Löser (Freiheitsgrade, Über-/Unterbestimmung, Widersprüche), Extrusion und
  Rotation aus Skizzen, Skizzen auf Flächen (Fortsetzung „weiter mit A“)

Bibliothek/Import (C), Baugruppen/Bewegung (D) sowie Sweep, Loft, Shell, Muster und Spiegeln (Rest A) sind
**noch nicht gebaut**.

Die Abnahmematrix zählt 155 Prüfpunkte:

| Status | Anzahl |
|---|---|
| bestanden | 53 |
| teil | 45 |
| offen | 56 |
| real-offen | 1 (Nutzerfreigabe) |

Details: `KOMBA Factory Entwicklung/docs/ABNAHME.md`.

## Wo alles liegt

| Was | Ort |
|---|---|
| Entwicklung | `KOMBA Factory Entwicklung/` (Git, Zweig `komba-factory`, GitHub `andi775baumgartner775-ai/KOMBA-Factory`) |
| Installer | `KOMBA Factory Entwicklung/desktop/src-tauri/target/release/bundle/nsis/KOMBA Factory_0.2.0_x64-setup.exe` (194,29 MiB, SHA-256 `da4ff63e…f382`, nicht im Git, mit `npm run paket` reproduzierbar) |
| Nachweise | `KOMBA Factory Entwicklung/Nachweise/etappe0 … etappe7`, `etappeA` (Skizzen) |
| Dokumente | `docs/HANDBUCH.md`, `AGENTEN.md`, `LIZENZEN.md`, `WIEDERHERSTELLUNG.md`, `FORTSETZEN.md`, `ABNAHME.md` |
| Ausgangssicherung | `Sicherung KOMBA Factory Ausgang/` |

Unverändert geblieben:
- installierte KOMBA-App, CAD Workbench mit Verknüpfungen
- Projekt „Gehäuse Prüfung“, Ordner `CAD Workbench/`, KOMBA-Repository

Ein Druck wurde nie gestartet. Es gibt keine Cloud, keine Telemetrie und keinen Schlüssel.

## Gebaut und belegt (M = real gemessen, R = rechnerisch)

### Desktop

- Tauri-2-Hülle beaufsichtigt den CAD-Dienst:
  - Job-Objekt mit Speichergrenze
  - begrenzter Neustart nach Absturz
  - geordnetes Beenden
  - Einzelinstanz und Navigationsschutz
- Hartes Beenden hinterlässt 0 Restprozesse (M, 3×).
- Start bis Dienst bereit: 4,0–4,6 s (M).

### Installer

- NSIS-Installer mit eigener Python-Laufzeit; braucht keine Adminrechte.
- Installation 35 s, Deinstallation 11 s, sauber (M).

### Design

- Klar-Tokens hell/dunkel mit Geisterlicht-Orange.
- Alle Textkontraste ≥ 4,5:1, das Minimum liegt bei 5,18:1 (R).
- Geisto (Helm mit Krempe, Hammer) in 16–256 px, als ICO und Kontaktbogen; erscheint in EXE, Fenster,
  Installer, Startmenü und App.
- Echte Umlaute in allen Texten.

### Skizzen (A-02 bis A-07)

- Eigener Löser (gedämpfter Gauß-Newton, Python/NumPy, keine GPL-Abhängigkeit): 12 geometrische und
  8 Maßbedingungen, Maße an Parameter bindbar (R).
- Freiheitsgrade über den Rang der Jacobi-Matrix; freie Elemente, redundante und widersprüchliche
  Bedingungen werden benannt und farbig gezeigt. Ein Widerspruch sperrt die Übernahme und meldet
  `SKETCH_CONFLICT`; der letzte gültige Stand bleibt (R).
- Profile mit Löchern; offene, verzweigte und sich schneidende Konturen werden mit Ort abgewiesen.
- Extrusion (normal, umgekehrt, symmetrisch) und Rotation um eine Skizzenlinie, jeweils als neues Teil,
  vereinigt oder abgezogen. Volumina stimmen exakt mit der Formel überein (R).
- Skizze auf ebener Fläche (min/max/Wert) folgt Höhenänderungen. Fangen an Punkten, Mitten, Ursprung,
  Raster und Körperecken.
- 2D-Editor in der App (SVG, Fusion-Maus: Mitte verschieben, Rad zum Zeiger), im echten Browser per Maus
  geprüft (e2e `A-SK`, 3× grün).
- Tests danach: pytest 97 bestanden / 2 übersprungen, Browser-Volllauf 14/15 (B-UI ohne Modell
  übersprungen). Nebenbei behoben: Die Druckprofil-Auswahl verlor bei schneller Folgeauswahl den Prozess.
- Der Installer (0.2.0) enthält die Skizzen noch nicht; neu bauen mit `npm run paket`.

### Drucken (E)

- Bambu Studio 02.09.01.70 ist fixiert und wird als Hintergrundprozess aufgerufen.
- Profile werden mit Vererbung aufgelöst und per Fingerabdruck in `fertigung.json` festgehalten.
  Nachbearbeitungsskripte werden abgewiesen.
- Schnellprüfung (Überhang, grenzwertig, Auflage, Bauraum) mit Overlay und Legende.
- Echte Schichtberechnung mit Abbruch.
- Schichtansicht nach Bahntyp.
- Stützen getrennt als Prognose und tatsächlich erzeugt.
- Veraltung bei Drehen, Profil- oder Düsenwechsel; eine Notiz lässt das Ergebnis gültig.
- Prüfkörper-Vorlage (M).

### Agenten (B)

- `cad-mcp` (stdio, 14 Werkzeuge) läuft als echter Prozess (M).
- Geisto mit LM Studio / gemma-4-12b-it-qat: Bitte → Vorschlag → Vergleich → Annahme durch den Menschen →
  Undo (M, mehrfach).
- Nur ein Loopback-Endpunkt ist erlaubt, Geisto hat Agentenrechte, verbotene Befehle werden serverseitig
  abgewiesen.
- „Modus Manuell“ ohne Modell.

### Export (F)

- STL, STEP, **3MF** und **Stückliste**, jeweils unabhängig zurückgelesen.
- Bambu Studio liest die 3MF mit Namen und exakten Maßen (M).

### Tests

| Ebene | Ergebnis |
|---|---|
| Python | 80 bestanden, 1 übersprungen (Symlink-Recht) mit laufendem Modell; ohne Modell 79/2 |
| Browser-e2e | 14/14; ohne Modell wird B-UI als SKIP gemeldet |
| Rust | 12 Tests, fmt, Clippy ohne Warnungen |

## Teilweise gebaut

- **A:** nur die v1-Features: Quader, Zylinder, Extrusion von Rechteck/Kreis, Bohrung, gerade
  Fase/Rundung.
- **B:**
  - Assistiert/Autonom (B-02, B-03) fehlen.
  - Ein Paralleltest Geisto + externer Agent fehlt.
  - Komponentensuche und Variantenvergleich in MCP fehlen.
- **E:** Dünne Wände und Inseln sind als „ungeprüft“ markiert. Drucklagenvergleich, Druckvarianten und
  dokumentierter Vergleich mit der Bambu-GUI fehlen.
- **Auslieferung:** keine Signatur, kein Test auf sauberem Zweitrechner ohne Internet, keine
  Update-Installation geprüft. Die Paketgröße beträgt 632 MB installiert.

## Offen (nicht gebaut)

- **A:** Sweep/Loft, Shell, Senkung, Muster, Spiegeln, Ziehgriffe, Zeitachse mit Verzweigungen,
  Ansichtswürfel, SpaceMouse. Bei Skizzen: assoziative Kantenprojektion und Skizzen auf schrägen Flächen.
- **C:** Bibliothek, Bestand, Importe (STEP/STL/3MF/DXF/Foto), Rekonstruktion, Leitfall Motortausch.
- **D:** Baugruppen, Gelenke, Bewegung, Kollision über den Weg, Leitfall klemmende Führung.
- **F:** Messreihen, Korrekturvorschläge, widersprüchliche Profile.
- **Leistung:** fps-Messungen und Eingabelatenz bei laufendem Slice.

## Kleinste nächste Handlung

Wiedereinstieg laut `docs/FORTSETZEN.md`: Tests ausführen, dann **Rest A** (Shell, Muster, Spiegeln,
Senkung, Sweep/Loft auf Basis der neuen Skizzen) oder **D · Baugruppen** beginnen.

Nichts davon ist blockiert. Es fehlt Arbeitszeit, keine Freigabe und keine Hardware. Ausnahmen:
- SpaceMouse-Test am realen Gerät.
- Subjektive Gestaltungsfreigabe (DES-18), die nur der Nutzer geben kann.

## Zustand von LM Studio

Für die Tests hatte ich den lokalen LM-Studio-Server gestartet und das Modell geladen. Am Ende habe ich
beides wieder beendet bzw. entladen. Das entspricht dem Zustand vor der Arbeit.
