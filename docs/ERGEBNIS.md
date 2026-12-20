# Ergebnis KOMBA Factory · Stand 2026-12-20, Version 0.3.0

**Kurz:** Alle Funktionsblöcke des Masterprompts (A Konstruktion, B Agenten, C Bibliothek/Import,
D Baugruppen/Bewegung, E Drucken, F Lernen/Export) sind gebaut und automatisch geprüft. Dazu gehören Design,
Installer und Dokumentation. **Vollständig abgenommen ist KOMBA Factory trotzdem nicht.** Acht Prüfpunkte
sind nur teilweise belegt. Sie brauchen Dinge, die ohne Person am Gerät nicht gehen: die bewegte 3D-Maus,
den Vergleich in der Bambu-Studio-Oberfläche, einen sauberen Zweitrechner und die Gestaltungsfreigabe durch
den Nutzer. Einer davon ist eine bewusst dokumentierte Architekturabweichung.

Die Abnahmematrix zählt 155 Prüfpunkte:

| Status | Anzahl |
|---|---|
| bestanden | {BESTANDEN} |
| teil | {TEIL} |
| offen | 0 |
| real-offen | 1 (DES-18, Gestaltungsfreigabe durch den Nutzer) |

Details: `KOMBA Factory Entwicklung/docs/ABNAHME.md`.

## Wo alles liegt

| Was | Ort |
|---|---|
| Entwicklung | `KOMBA Factory Entwicklung/` (Git, Zweig `komba-factory`, GitHub `andi775baumgartner775-ai/KOMBA-Factory`) |
| Installer | `KOMBA Factory Entwicklung/desktop/src-tauri/target/release/bundle/nsis/KOMBA Factory_0.3.0_x64-setup.exe` ({INST_GROESSE}, SHA-256 `{INST_SHA}`, nicht im Git, mit `npm run paket` reproduzierbar) |
| Nachweise | `KOMBA Factory Entwicklung/Nachweise/` (je Etappe, `gestaltung/`, `geisto/`, `abschluss/`) |
| Dokumente | `docs/HANDBUCH.md`, `BEDIENUNG.md`, `AGENTEN.md`, `LIZENZEN.md`, `WIEDERHERSTELLUNG.md`, `FORTSETZEN.md`, `ABNAHME.md` |
| Ausgangssicherung | `Sicherung KOMBA Factory Ausgang/` |

Unverändert geblieben:
- die installierte KOMBA-App (`%LOCALAPPDATA%\Programs\KOMBA`, KOMBA.lnk)
- CAD Workbench mit Verknüpfungen
- Projekt „Gehäuse Prüfung“
- Ordner `CAD Workbench/` und das KOMBA-Repository

Ein Druck wurde nie gestartet. Es gibt keine Cloud, keine Telemetrie, kein Konto und keinen Schlüssel.

## Was gebaut ist (M = real gemessen, R = rechnerisch)

### A · Konstruktion

- **Skizzen** mit eigenem 2D-Löser:
  - Freiheitsgrade, Über- und Unterbestimmung, Widersprüche
  - Extrusion und Rotation
  - Skizzen auf ebenen Flächen, auch **schrägen**, die der Fläche folgen
  - **assoziativ projizierte Körperkanten**
- **Features:**
  - Sweep, Loft, Wandung, Boolesche Operationen
  - Bohrung mit Senkung
  - Fase und Rundung auch an Kreiskanten
  - Muster und Spiegeln
- **Bedienung von Features:**
  - Ziehgriffe mit Live-Vorschau
  - Fehler zeigen die betroffene Geometrie, der letzte gültige Stand bleibt
- **Parameter:** Einheiten, Formeln, Favoriten, Sperren, Grenzen und Zyklenprüfung.
- **Stabile Referenzen** mit Neuzuordnung.
- **Zeitachse:** Rücksprung, Unterdrücken, Bearbeiten und **Zweige**.
- **Versionsvergleich** mit Teilübernahme.
- **Bedienung:**
  - ≥ 30 Undo-Schritte
  - Fusion-Maus und anpassbare Kürzel
  - Ansichtswürfel, Messen, Schnitt, Isolieren, Explosion
  - **3D-Maus** über Windows-HID mit Empfindlichkeit, Totzone, Invertierung und Wiederverbinden
- **Leitfall A** (leeres Projekt → Gehäuse mit Deckel → 80→90 → Undo/Redo → Export) läuft ohne KI im
  Browser durch.

### B · Agenten

- **Modi:**
  - Manuell, ohne Modellprozess
  - Assistiert: Pin, Mehrfachauswahl, Leertaste am Cursor
  - Autonom: in einer Arbeitskopie mit Grenzen, Pause und Abbruch
- **Geisto** mit echtem lokalem Modell (LM Studio). **Werkzeugfähigkeit je Modell** ist geprüft: `inkling-2-mini`
  und `gemma-4-12b-it-qat` sind werkzeugfähig (M).
- **Spracheingabe:**
  - optional und offline über die Windows-Spracherkennung
  - Aufnahme sichtbar, Text zur Korrektur, Übernahme nur per Klick
  - Erkennung von „Mache die Wand zwei Millimeter dicker.“ ergibt „Mache die Wand 2 mm dicke“ (M)
- **Agenten-Schnittstellen:**
  - `cad-cli` und `cad-mcp` (stdio) mit Komponentensuche und Variantenvergleich
  - Aufträge mit harten und weichen Anforderungen, Konflikten und Varianten
- **Sicherheit:**
  - Annahme nur durch den Menschen, geprüft per Basisrevision und content_hash
  - verbotene Befehle werden serverseitig abgewiesen

### KI-Steuerung für Claude (Zusatzauftrag)

Damit ein Agent wie Claude CAD-Arbeit wirklich *sehen* und *nachmessen* kann, gibt es fünf neue
Lesewerkzeuge in `cad-mcp` (und als `cad-cli ansicht` / `cad-cli abstand`). Alles läuft lokal und kostenlos:
eigener NumPy-Renderer, keine GPU, kein Netz, keine Zusatzbibliothek.
- **`ansicht`:** PNG des Modells als MCP-Bildinhalt.
  - 9 Normansichten oder eine eigene Richtung, mehrere als Raster
  - Schnitt mit schraffierter Schnittfläche, Hervorhebung, Teilauswahl
  - Drucklage und Stand eines Vorschlags (vorher/nachher)
  - Legende mit Farbe und Abmessungen je Teil, px/mm und Maßstabsbalken
- **`abstand`:** exakter Kernel-Mindestabstand mit nächsten Punkten; frei, Berührung oder Durchdringung mit Volumen.
- **`skizze_loesen`, `zugang_pruefen`, `referenz_kandidaten`:** bisher nur über HTTP, jetzt direkt für Agenten.

Die Agentenrechte bleiben gleich: Agenten lesen und schlagen nur vor. Nachweis: `tests/test_mcp.py`
(Bild, Schnitt, Fehlerfälle, Revision unverändert), Beispielbilder in `Nachweise/abschluss/agent-ansicht-*.png`.

### C · Bibliothek und Import

- **Bibliothek** mit Quelle, Lizenz und bestätigten bzw. unbekannten Werten; nichts wird geschätzt.
- **Bestand und Stückliste.**
- **Import:**
  - STEP, STL, 3MF und DXF mit Prüfung
  - Foto oder Skizze kalibrieren
  - **parametrische Rekonstruktion** aus STL/3MF mit Urteil, Abweichung, Restnetz und Grenzen
- **Leitfall Motortausch** über benannte Schnittstellen.

### D · Baugruppen und Bewegung

- **Aufbau:** Instanzen, Unterbaugruppen, Gelenke, Kopplungen und Anschläge.
- **Bewegung:**
  - Antrieb mit Wiedergabe
  - Abstandskurve
  - Kollision über den ganzen Weg, Engstellen
- **Zugang mit Hüllkörpern:** Schraubendreher, Stecker, Kabelweg und Wartungsgriff.
- **Federn und Antriebslasten** mit Modellgrenzen.
- **Weitere Abläufe:**
  - automatische Teilung mit Verbindern
  - Leitfall klemmende Führung bis zur Bestätigung mit Beleg

### E · Drucken

- **Bambu Studio 02.09.01.70** als fixierter Hintergrund-Slicer.
- **Profile:**
  - Profilwerte sichtbar und änderbar
  - eigene Profile bewusst importierbar
- **Drucklage je Instanz.**
- **Schnellprüfung:** Überhang, Auflage, dünne Wände, Inseln, Brücken und Bauraum.
- **Echte Schichtberechnung**, Stützen getrennt nach Prognose und tatsächlich erzeugten.
- **Drucklagenvergleich und Druckvarianten:** Teilen mit Passstiften, Tropfenbohrung.
- **Veraltung:** Ergebnisse werden ungültig bei Drehen, Profil- oder Düsenwechsel.
- **Prüfkörper:** 100 Schichten, 18 min 36 s, 9,3 g mit X2D-Profilen (M).

### F · Lernen und Export

- **Lernen:**
  - Kalibrierkörper
  - Messreihen mit Soll/Ist
  - Korrekturvorschläge mit Datenbasis, ohne automatische Profiländerung
  - widersprüchliche Profile getrennt
  - Notizen und Fotos an Revision und Stelle
- **Export:**
  - STL, STEP (Baugruppe und je Teil), 3MF, Stückliste, Prüfmanifest
  - jede Datei wird unabhängig zurückgelesen
  - Bambu Studio liest die 3MF (M)

### Desktop, Installer, Design

- **Desktop:**
  - Tauri-2-Hülle mit Job-Objekt; hartes Beenden hinterlässt 0 Restprozesse (M)
  - Start bis Dienst bereit {START} (M)
- **Installer:**
  - NSIS im Benutzerkonto, ohne Adminrechte
  - **Update 0.2.0 → 0.3.0** still darüber installiert, Projekt und eigene Druckprofile unverändert; danach
    deinstalliert, Projekt bleibt (M, `Nachweise/abschluss/update-test.txt`)
- **Automatischer Klicktest im echten Desktopfenster** (WebView2), nicht nur im Browser: {DESKTOP} (M).
- **Design:**
  - Klar-Tokens hell/dunkel, Kontraste ≥ 4,5:1
  - Geisto in allen Icon-Größen
  - echte Umlaute

### Tests

| Ebene | Ergebnis |
|---|---|
| Python | 211 bestanden, 1 übersprungen (Symlink-Recht fehlt) · `Nachweise/abschluss/pytest.txt` |
| Browser-e2e | {E2E} · `Nachweise/abschluss/e2e-volllauf.txt` |
| Desktopfenster | {DESKTOP_KURZ} · `Nachweise/abschluss/desktop-test.txt` |
| Rust | {RUST} |

## Nur teilweise belegt (ehrlich)

| Punkt | Was fehlt |
|---|---|
| ARCH-03 | Sitzungen, Aufträge und Abbruch liegen im Python-Dienst, nicht in Rust. Die Abweichung ist bewusst und dokumentiert. |
| A-23 3D-Maus | Gerät erkannt, nur lesend geöffnet, Wiederverbinden geprüft. Echte Bewegungsberichte sind nicht beobachtet, weil niemand die Kappe bewegt hat. |
| E-11 Prüfkörper | CLI-Slicing mit realen Werten belegt. Der Vergleich in der Bambu-Studio-**Oberfläche** fehlt, weil die Bildschirmfreigabe am Rechner bestätigt werden muss. |
| DES-06 Icon | {DES06} |
| TEST-05 Desktop | {TEST05} |
| TEST-07 sauberer Rechner | Geprüft ist eine Installation aus der Paketlaufzeit ohne Entwicklungsumgebung. Der Dienst lauscht nur auf 127.0.0.1, externe Verbindungen: 0. Ein frischer Zweitrechner oder eine VM ohne Netz fehlt. |
| TEST-08 Update | {TEST08} |
| DES-18 | Die subjektive Gestaltungsfreigabe kann nur der Nutzer geben. |

## Kleinste nächste Handlung

1. App starten und die Gestaltung freigeben oder Änderungswünsche nennen (DES-18).
2. Im Dialog „3D-Maus“ die Kappe bewegen (A-23).
3. Für E-11 die Freigabe für Bambu Studio am Rechner bestätigen; dann wird der Vergleich nachgetragen.

## Zustand von LM Studio

Für die Tests habe ich den lokalen LM-Studio-Server gestartet und die Modelle geladen. Am Ende habe ich
beides wieder entladen bzw. beendet. Das entspricht dem Zustand vor der Arbeit.
