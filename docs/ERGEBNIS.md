# Ergebnis KOMBA Factory · Stand 2026-12-21, Version 0.6.0

## Neu in 0.6.0: MakerWorld-Bereich vom Ideen-Prompt bis zur Auswertung

| Bauauftrag | Umsetzung | Beleg |
|---|---|---|
| 01 Radar | Quellen mit Zeitplan und Hinweis, solange die App läuft. Beobachtungen tragen Quelle, Zeitpunkt (Zeitzone) und Erfassungsart. Trends entstehen nur aus ≥ 2 datierten Werten, eine einzelne Gesamtzahl ist kein Wachstum. Lücken werden gezählt. Wettbewerbe haben Frist mit Zeitzone und Status machbar/knapp/unklar/abgelaufen; eingerechnet sind Druck, Test, Fotos und Reserve, und vor dem Upload gibt es eine Regelprüfung. | `test_makerworld_bereich.py`, e2e `MWB` |
| 02 Ideen | „10 Ideen vorschlagen“ ohne KI: Lücken und Wettbewerbe × geprüfte Mechanismen. Jede Idee hat Problem, Zielgruppe, Nutzen, Abgrenzung, Aufwand, Kaufteile, Quellen und eine begründete, änderbare Bewertung. Sortieren nach vier Kriterien und Frist. Ähnliche Ideen werden zusammengelegt oder markiert. Freigabe = genau ein Auftrag je Idee. | dito |
| 03 Konstruieren | Warteschlange mit eigener Engine, Fortschritt, Stopp/Fortsetzen und Wiedereinreihen nach Absturz. Jeder Auftrag erhält einen neuen Projektordner. Ein Blocker trifft nur seinen Auftrag. Bibliotheksmechanismus mit dokumentierten Annahmen, sonst ein Briefing `AUFTRAG.md` für Claude/Codex mit Rückmeldung über MCP. | dito (10 → 5 → 5) |
| 04 Paket | Geslicte Bambu-Studio-3MF mit generischem Profil (Drucker/Düse/Material wählbar, Platte je Material, Stützen nach Überhangprüfung) und Gegenprobe durch erneutes Slicen. Dazu Geometrie-3MF, `MakerWorld.txt` (Titel ≤ 50, EN/DE, Kategorie und Lizenz zur Prüfung, Tag-Auswahl im Limit, 50 Kandidaten), CAD-Demo-GIF mit Drehung und automatischem Schnitt, App-MP4, Checkliste, Montage, Prüfbericht, Factory-Projekt, STL/STEP, Manifest mit SHA-256 und Revisionsprüfung, ZIP. | `test_vision_api.py`, e2e `MW`, `MWPEN` |
| 05 Entwurf | Lokaler Entwurf mit Kopierknöpfen, Dateizuordnung, Upload-Schritten und Link zum Creator Center. Kein Login, kein Upload, keine Automation. | e2e `MWB` |
| 06 Meine Modelle | Verknüpfung mit Projekt und Revision. Messungen per Hand oder CSV (leer = unbekannt). Fenster 7/30 Tage ab Veröffentlichung, gemessen, interpoliert oder unvollständig. Unsicherheit bei wenig Daten oder Wettbewerb. Empfehlungen mit Datengrund ohne Ursachenbehauptung. Erträge getrennt nach Art, ohne Prognose. | `test_makerworld_bereich.py` |

**Abnahme Kugelschreiber** (`Nachweise/makerworld/kugelschreiber/`):
- Das geprüfte Modell (27 bestanden, 0 rot, 5 ungeprüft) wurde kopiert und erneut geprüft.
- Kinematik: Drücker 0 → 8 → 0 mm bewegt die Mine aus und ein, kollisionsfrei über 33 Stellungen.
- Paket: Slice X2D / Generic PLA mit 25 min und 9,4 g, Gegenprobe bestanden. Demo im Schnitt, gleiche Revision überall.
- Die Projekt-3MF öffnet in der Bambu-Studio-Oberfläche auf diesem Windows-Rechner ohne Fehler (X2D, Generic PLA,
  0.20mm Standard).
- MP4 und GIF spielen im Browser ab.
- **Grenzen:** Ein Druck-Druck-Klickmechanismus ist nicht modelliert. Ausgefahren hält ein Stift in einer Riegelkerbe,
  gelöst wird durch Drehen. Nichts wurde gedruckt; ob der Stift physisch funktioniert, ist offen.

**Gefundene und behobene Fehler:**
- Die Bewegungsprüfung brach bei schlanken Baugruppen nach 30 s ab; das Zeitlimit liegt jetzt bei 300 s.
- Ein Ergebnis der Bewegungsprüfung ging verloren, wenn der erste Aufbau später eintraf. Jetzt gilt es für seine
  Revision.

**Nicht möglich oder bewusst nicht gebaut:**
- Ein echter Creator-Center-Entwurf: Es gibt keine offiziell bestätigte Schnittstelle, und Login-Automation ist
  ausgeschlossen.
- Live-Statistiken: Es gibt keinen erlaubten Abruf, daher Handeingabe, CSV oder Beleg.
- Das Tag-Limit von 10 ist nur aus einem Forenbericht bekannt und als unbestätigt markiert.

## Die Vision umgesetzt

| Vision | Umsetzung | Beleg |
|---|---|---|
| §1 Aufgabe → Modell | Funktionssuche mit Zahlen und Einheit. Der Plan zeigt Annahmen mit Herkunft (Aufgabe, Erfahrung, Standard, Eingabe) und Rückfragen. Dazu Einsatzgrenzen mit Öffnungsraum, Montage und Zukaufteilen. Lösungen werden über ihre Grenzen und Nachweise verglichen. | `test_loesungen.py`, e2e `VISION` |
| §2 KI entwickelt Werkzeuge | Rezeptformat mit Eingaben/Grenzen, Testfällen (gültig/ungültig), Doku und Vorschau. Der Selbsttest läuft sofort, die Freigabe gibt nur der Mensch. Versionen sind unveränderlich, eingesetzte Teile bleiben gültig. | `test_loesungen.py`, `test_vision_api.py` |
| §3 Bibliothek mit Praxisnachweis | 6 Lösungen mit Nachweisleiter digital → Bewegung → gedruckt → Dauertest. Nachweise hängen an Version, Hash und Druckbedingungen. Fehlschläge bleiben sichtbar, veränderte Varianten müssen sich neu bewähren. | `test_loesungen.py` |
| §4 Qualität vor dem ersten Druck | Lückenloser Bewegungsweg (zertifizierte Bisektion, auch bei gekoppelten Zahnrädern). Versuche mit messbarem Ziel. | `test_bewegungsweg.py` |
| §5 Tempo | Alles lokal, Wiederverwendung von Lösungen, Rechenzeit je Version gemessen, keine GitHub Actions. | Kennzahlen |
| §6 Oberfläche | „Mehr Platz“ zeigt Teile, Nachbarn und Prüfungen vorher/nachher. Animation mit Pause und Einzelschritt. Annehmen/Verwerfen/Rückgängig. Alles ohne KI bedienbar. | e2e `VISION` |
| §7 Ergebnisse | Projektpaket: Montageanleitung und Prüfbericht mit offenen Punkten. Rückfluss über Nachweise; Erfahrungswerte aus Messreihen belegen Eingaben vor. | `test_vision_api.py` |
| §8 Kennzahlen | Praxiswerte (Erstdruck, Zeit, Abweichung, Eingriffe, Material) und Software je Version (Rechenzeit, Wiederverwendung, Benchmark, Regressionen). | `test_vision_api.py` |
| Zusatz MakerWorld | 3MF mit generischem Profil je Teil und Titelbild, MAKERWORLD.txt (Titel ≤ 50 Zeichen, Beschreibung EN/DE, 50 Tags) und Funktionsvideo 1920 × 1080 mit leichter Drehung. | e2e `MW` |

**Nicht automatisch erreichbar:**
- Praxisnachweise, Dauertests und Praxiskennzahlen entstehen erst durch echte Drucke.
- Die Schubkurbel aus §9 braucht geschlossene kinematische Ketten. Die kann das Modell noch nicht.
- Der Kugelschreiber ist gründlich nur an Stellungen belegt.
- Einen echten MakerWorld-Entwurf legt die App nicht an. Es gibt keine öffentliche Schnittstelle, und die App meldet
  sich nicht in Ihrem Namen an.

## Stand 0.4.0

**Kurz:** Alle Funktionsblöcke des Masterprompts (A Konstruktion, B Agenten, C Bibliothek/Import,
D Baugruppen/Bewegung, E Drucken, F Lernen/Export) sind gebaut und automatisch geprüft. Dazu gehören Design,
Installer und Dokumentation. 153 von 155 Prüfpunkten sind bestanden, darunter die Gestaltungsfreigabe durch den Nutzer (DES-18). **Teilweise belegt bleiben zwei Punkte:**
- ein sauberer Zweitrechner ohne Netz (TEST-07)
- eine bewusst dokumentierte Architekturabweichung (ARCH-03)

Zusätzlich gibt es neue **KI-Steuerung für Claude**: Bild, Schnitt und exakte Abstände für Agenten.

Die Abnahmematrix zählt 155 Prüfpunkte:

| Status | Anzahl |
|---|---|
| bestanden | 153 |
| teil | 2 (ARCH-03, TEST-07) |
| offen | 0 |
| real-offen | 0 |

Details: `KOMBA Factory Entwicklung/docs/ABNAHME.md`.

## Neu in 0.4.0: drei Stufen für schnelleres, mechanisch geprüftes und druckfertiges Konstruieren

| Stufe | Was es gibt | Beleg |
|---|---|---|
| 1 · Schneller bauen | **`bauen`**: ein Aufruf wendet Befehle an und liefert Aufbau, Prüfbericht, eigene Prüfungen, Druck-Schnellprüfung, Bild und auf Wunsch gleich den Vorschlag. **Bausteine**: Passung mit Spiel, Federsitz, Clip, Schnapphaken (mit Dehnungsnachweis), Rastnase, Gewinde (echte Schraubenfläche, ISO-Steigung). Fehler nennen den Schritt und einen Behebungshinweis. | `tests/test_bausteine.py`, `tests/test_features.py` |
| 2 · Mechanik prüfen | **Ausführbare Prüfungen**: Abstand, kollisionsfrei über den Weg, Überstand, Maß, Punkt, Hub, Druck. Sie laufen bei jeder Änderung; harte sperren bei Rot. Agenten bringen eigene Prüfungen als Beleg mit, dauerhaft legt sie nur der Mensch fest. Kaufteile als Referenzteile. | `tests/test_geotests.py` |
| 3 · Druckfertig | **Konstruktionsregeln** aus dem gewählten Drucker/Prozess/Filament. **Drucklage** aus den Flächen des Teils, bewertet nach Stütze, Festigkeit (Lastfall gegen Schichtrichtung), Stand, Höhe. **Druckplan**: beste drei Lagen je Teil echt geschnitten, Einstellungen mit Begründung, ganzer Auftrag als Bambu-3MF. Übernehmen und Ausgeben nur durch den Menschen; gedruckt wird nie aus der App. | `tests/test_druckplan.py` |

**Abnahme Kugelschreiber** (`Nachweise/stufen/kugelschreiber/`, wiederholbar mit `abnahme.py`): Sechskantschaft,
Spitze mit Gewinde und Federsitz, Drücker mit Mitnehmerstift, Mine und Feder als Kaufteile, Schiebegelenk mit Hub 8 mm.
19 Befehle in einem Aufruf, 12 Prüfungen (Hub, Mine fährt 2 mm aus, Spiele 0,2 mm, Gewinde, Anschlag, Presssitz, Kerbe).
Gegenprobe mit zu kurzer Mine wird abgelehnt; ein Agent, der den Hub ändert, scheitert an der gespeicherten Prüfung.
Druckplan in 17 s: Schaft liegend (Biegung in den Schichten, Auflage 635 mm² statt 61 mm²), 4 Wandlinien,
25 % Gyroid, Rand für schlanke Teile. Druckdatei: 30 min, 11,45 g, 135 Schichten.

**Nicht nur der Stift:** `tests/test_stufen_beispiele.py` baut mit denselben Werkzeugen eine Schraubdose mit Deckel
(Gewinde M30, sechs Prüfungen) und einen Kabelhalter mit Clip und Schnapphaken (Lastfälle aus den Bausteinen,
Drucklage wechselt von „schwach“ auf „fest“). In der Oberfläche belegt e2e `STUFEN-UI` den ganzen Weg bis zur 3MF.

**EXE und Installer 0.4.0** sind neu gebaut (Fenster-App mit Geisto-Constructor-Symbol, kein Browser nötig). Die paketierte Laufzeit rechnet die Kugelschreiber-Abnahme vollständig bis zur 3MF. Installiert habe ich 0.4.0 nicht; das Desktopfenster ist für diesen Stand nicht neu durchgeklickt.

**Grenzen:** Festigkeit ist eine Regel, keine Simulation. Einstellungen gelten je Platte. Die Verriegelung des Stifts
(Stift in Kerbe drehen) ist nur als freier Raum geprüft, nicht als Bewegung. Die Gestaltung der neuen Bereiche ist
bewusst schlicht und folgt später.

## Wo alles liegt

| Was | Ort |
|---|---|
| Entwicklung | `KOMBA Factory Entwicklung/` (Git, Zweig `komba-factory`, GitHub `andi775baumgartner775-ai/KOMBA-Factory`) |
| Installer | `KOMBA Factory Entwicklung/desktop/src-tauri/target/release/bundle/nsis/KOMBA Factory_0.4.0_x64-setup.exe` (194,7 MiB, SHA-256 `e90790fd821f386e291c840ad471ba97b6c2cf1c286570f130ccb732d8aa50c7`, nicht im Git, mit `npm run paket` reproduzierbar) |
| Nachweise | `KOMBA Factory Entwicklung/Nachweise/` (je Etappe, `gestaltung/`, `geisto/`, `abschluss/`) |
| Stufen-Nachweise | `KOMBA Factory Entwicklung/Nachweise/stufen/` (Kugelschreiber mit 3MF, Bildern, Protokoll; e2e-Volllauf; pytest) |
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
  - Start bis Dienst bereit 5,7 s im installierten Programm (M)
- **Installer:**
  - NSIS im Benutzerkonto, ohne Adminrechte
  - **Update 0.2.0 → 0.3.0** still darüber installiert, Projekt und eigene Druckprofile unverändert; danach
    deinstalliert, Projekt bleibt (M, `Nachweise/abschluss/update-test.txt`)
- **Automatischer Klicktest im echten Desktopfenster** (WebView2), nicht nur im Browser: Startseite nach 6,1 s, Projekt per Klick angelegt, Breite 80→90 (Volumen 11962,3→13462,3 mm³), Rückgängig, Reiter Drucken, beendet mit 0 Restprozessen (M).
- **Design:**
  - Klar-Tokens hell/dunkel, Kontraste ≥ 4,5:1
  - Geisto in allen Icon-Größen
  - echte Umlaute

### Tests

| Ebene | Ergebnis |
|---|---|
| Python | 227 bestanden, 2 übersprungen (Symlink-Recht; Echtmodell-Test bei beendetem LM Studio) · `Nachweise/stufen/pytest.txt` (Stand 0.4.0) |
| Browser-e2e 0.4.0 | `STUFEN-UI` bestanden (Prüfungen, Lastfall, Druckplan, 3MF in der Oberfläche). Der Volllauf wurde für 0.4.0 auf Wunsch des Nutzers zurückgestellt, die Oberfläche wird noch gestaltet. |
| Browser-e2e 0.3.0 | 41 bestanden, 0 fehlgeschlagen, mit echtem lokalem Modell · `Nachweise/abschluss/e2e-volllauf.txt` |
| Desktopfenster | Klicktest bestanden (installiertes 0.3.0) · `Nachweise/abschluss/desktop-test.txt` |
| Rust | 12 Tests bestanden, clippy ohne Warnungen, rustfmt sauber |

## Nur teilweise belegt (ehrlich)

| Punkt | Was fehlt |
|---|---|
| ARCH-03 | Sitzungen, Aufträge und Abbruch liegen im Python-Dienst, nicht in Rust. Die Abweichung ist bewusst und dokumentiert. |
| TEST-07 sauberer Rechner | Geprüft ist eine Installation aus der Paketlaufzeit ohne Entwicklungsumgebung. Der Dienst lauscht nur auf 127.0.0.1, externe Verbindungen: 0. Ein frischer Zweitrechner oder eine VM ohne Netz fehlt. |

## Kleinste nächste Handlung

1. SpaceMouse laden (Akku stand beim Test auf 1 %) und das Fahrgefühl prüfen.
2. Optional: den Installer auf einem zweiten Rechner ohne Netz testen (TEST-07).

## Heute zusätzlich belegt

- **E-11:** Vergleich in der Bambu-Studio-Oberfläche.
  - Oberfläche: 100 Schichten, 3,04 m, 9,21 g, 23 min 19 s.
  - CLI: 100 Schichten, 3067 mm, 9,30 g, 18 min 36 s.
  - Die Zeitdifferenz kommt von der anderen Druckplatte (Smooth PEI statt Cool Plate) und der Startsequenz.
  - Nachweis: `Nachweise/abschluss/bambu-gui-vergleich.md`.
- **TEST-08:** Update 0.2.0 → 0.3.0 still darüber installiert.
  - Projekt unverändert, ein Deinstallationseintrag.
  - Danach deinstalliert, Projekt bleibt erhalten.
- **TEST-05:** Klicktest im installierten Desktopfenster.
- **DES-18:** Gestaltung vom Nutzer freigegeben.
- **DES-06:** Geisto in der Taskleiste (`Nachweise/abschluss/taskleiste-geisto.png`).
- **A-23:** echte SpaceMouse-Bewegung auf allen 6 Achsen (522 Berichte in 90 s).
  - Der Akku stand auf 1 % und lieferte Ausreißer bis ±20 000.
  - Die App begrenzt deshalb jetzt auf den Deskriptorbereich ±350 und zeigt den Akkustand mit Warnung.

## Zustand von LM Studio

Für die Tests habe ich den lokalen LM-Studio-Server gestartet und die Modelle geladen. Am Ende habe ich
beides wieder entladen bzw. beendet. Das entspricht dem Zustand vor der Arbeit.

## Realtest: Bauteil mit und ohne App

Siehe `Nachweise/realtest/BERICHT.md`. Gleiche Geometrie in beiden Läufen. Ohne App zuerst schneller (40 s gegen 127 s), mit App nach zwei Verbesserungen 24 s, dazu Bild, Prüfbericht und ein bearbeitbares Projekt.

## Version 0.5.0 (2026-12-21): Datenbanken, Leitstand-Oberfläche, Chat mit lokalen Modellen

### Gebaut

**Bauteilbibliothek: 260 Einträge (vorher 37).**

- Schrauben: ISO 4762, 7380, 10642, 4017, 4026.
- Muttern, Scheiben, Stifte und Gewindestangen: ISO 4032, 4035, 7089, 7093, 8734; DIN 985, 562, 976.
- Lager:
  - Rillenkugellager der Reihen 68x/69x/62x/60xx/62xx/68xx/69xx/MR
  - Axiallager
  - LM-Linearlager
- Antriebsteile:
  - Wellen
  - Trapezspindeln
  - GT2-Räder
  - MGN-Schienen
  - Alu-Profile
- Antriebe: NEMA 8/11/14 und Servos.
- Elektronik:
  - Raspberry Pi 5, 3B+, Zero 2 W
  - Arduino Uno, Nano, Mega
  - Lüfter
  - LEDs
  - Taster
- Energie: Batterien nach IEC, Knopfzellen, Zellen 18650 und 21700.
- Weitere: Magnete, Minen, Gewindeeinsätze, O-Ringe.
- Werte, die vom Hersteller abhängen, bleiben „unbekannt“ und werden gemessen.

**Druckprofile aller Engine-Hersteller.**

- Hersteller: Bambu, Prusa, Creality, Elegoo, Anycubic, Qidi, Voron, Anker, Geeetech, Tronxy, Vivedino, Voxelab.
- Umfang: 206 Maschinen, 612 Prozesse, 2284 Filamentprofile.
- Echt geschnitten auf Creality K1, Prusa MK3S, Elegoo Neptune 4 Pro, Qidi X-Plus 4 und Anycubic Kobra 2.

**Filamentdatenbank: 202 Einträge von 29 Herstellern.** Dazu gehören Prusament, Extrudr, Polymaker, eSUN, SUNLU, Overture, Fillamentum, Fiberlogy, das Filament, colorFabb, Formfutura, Spectrum, BASF, NinjaTek und weitere.

- Eignungsprüfung je Drucker.
- „Profil anlegen“ leitet ein eigenes Engine-Profil vom passenden Generic-Profil ab. Das darf nur der Mensch.

**Druckerspezifikationen: 221 Drucker.** Über 50 stehen als Tabelle mit Bauraum, Temperaturen, Gehäuse und Kinematik, dazu kommen alle Engine-Maschinen.

**Materialrichtwerte: 38 Materialien** von PLA bis PEEK/PEI. Erfasst sind:

- Festigkeit, E-Modul, Dehnung und zulässige Schnapphaken-Dehnung
- Wärme, Tg und Schwindung
- Temperaturen, Kammer und Trocknen
- Abrasivität, Schichthaftung und UV

Diese Werte fließen in die Druckregeln und die Druckplan-Empfehlung ein.

**Leitstand-Oberfläche.**

- Dunkles, technisches HUD mit festen Lichtbedeutungen: Cyan für Messung, Bernstein für KI, Grün bestanden, Rot Fehler.
- Messraum-Ansicht mit Eckklammern und holografischem Ansichtswürfel.
- **Prüfstand:** spielt alle Prüfungen live in 3D ab. Dazu gehören Scan, leuchtende Teile, hochlaufende Messwerte, Gelenkfahrten über den ganzen Weg, Kollisionsblitz und ein Ergebnisring.

**Chat mit lokalen Modellen.**

- Die App erkennt 8 bekannte lokale Server. Dazu kommen ein Endpunkt-Feld (nur Loopback) und ein Modell-Eingabefeld.
- Chatverlauf mit Markdown: als React-Elemente gerendert, Regeln nach dem KOMBA-Chatmodul.
- Das Modell baut mit `bauen` und liest Druckregeln, Bibliothek und Datenbank.
- Ergebnis sind nur Vorschläge.

**CLI und MCP.** `cad-cli datenbank …` und das MCP-Werkzeug `datenbank`. Der Kontext für Agenten enthält jetzt die Prüfungen mit ihren Ergebnissen.

### Getestet

- **pytest:** 231 bestanden, 1 übersprungen (der Test mit echtem Modell ist nicht Teil des Laufs).
  - Neu: `test_datenbank.py` (4 Tests) und der Chat-Test.
  - Die Bibliothekstests sind an 260 Einträge angepasst.
- **Typen und Rust:** TypeScript-Typprüfung, gen-types, cargo fmt, clippy und test sind grün.
- **Bibliothek:** Alle 218 einfügbaren Teile wurden echt gebaut, ohne Fehler. 42 brauchen Messwerte.

### Real bestätigt

Ich habe die Oberfläche im Browser gegen den echten Dienst bedient. Die Bilder liegen in `Nachweise/v05/`:

- **Prüfstand am Kugelschreiber:** 12 von 12 Prüfungen bestanden. Der Drücker-Hub fuhr sichtbar.
- **Druckdatenbank:** Prusament PETG-CF auf Prusa MK3S als „geeignet“ mit dem Hinweis „abrasiv“.
- **Chat mit LM Studio** (gemma-4-12b):
  - Die Frage nach dem Spiel beantwortete das Modell richtig mit 0,2 mm aus der Prüfung.
  - Den Bauauftrag „Hub 9 mm“ hat das Modell selbst gebaut und geprüft. Die App hat den Vorschlag ehrlich blockiert, weil der Kopf des Drückers in zwei Körper zerfällt.
  - Danach habe ich das Modell entladen und den Server gestoppt.

### Offen

- ~~Gestaltung subjektiv abnehmen (DES)~~ – erledigt: Gestaltung 0.5 am 2026-12-21 vom Nutzer angenommen.
- Der volle UI-e2e-Lauf wurde auf deinen Wunsch nicht gefahren. Selektoren wie `geisto-model` sind jetzt ein Eingabefeld statt einer Auswahl.
- Die Testdrucke der neuen Profile fehlen noch.

### Build 0.5.0

- Installer: `desktop/src-tauri/target/release/bundle/nsis/KOMBA Factory_0.5.0_x64-setup.exe` (194,8 MiB).
- SHA-256: `a913276dd112e07efb1a245017fc39f7e3c15d11954d75f7a75cfad281bc7460`.
- Prüfung der gepackten Laufzeit: Version 0.5.0, 260 Bibliotheksteile, 38 Materialien, Chat-Werkzeuge vorhanden, Prüfstand im UI-Bundle.

## Version 0.5.1 (2026-12-21): Durchsicht, Installation, Test mit vier Projekten

### Was verbessert wurde

- **Unabhängige Durchsicht** des gesamten Stands 0.5: 22 Befunde, alle behoben. Kein Befund betraf die Agentenrechte.
- **Prüfstand** spielt auch die Grundprüfungen ab. Vorher stand bei Projekten ohne eigene Prüfungen „0/0“.
- **Vorschlag in der Kopfzeile** („1 Vorschlag offen“), der Klick führt zum Vergleich.
- **Druckdatenbank:** keine doppelten Drucker, richtige Herstellernamen, Engine-Filamente über die Freigabeliste zugeordnet, kein Aufblitzen fremder Zeilen beim Reiterwechsel, Profile werden beim Start vorgeladen.
- **Chat:** kein Verfolgen von Umleitungen, Abbruch auch zwischen Werkzeugaufrufen, sauberer Verlauf, kompakte Datenbankantworten.
- **Oberfläche:** Kopfzeile passt in eine Zeile, alle fünf Reiter der Seitenleiste bleiben sichtbar, Startseite im Leitstand-Stil, Exporthinweis in Klartext, Hub-Prüfung mit richtiger Einheit.

### Mechanisch belegt

- Python: 234 bestanden, 1 übersprungen (echter Modelltest läuft getrennt).
- Oberfläche (e2e, Chrome): 43 von 44 bestanden, der übersprungene Test B-UI danach mit LM Studio (gemma-4-12b) bestanden. Neu: Test `V051`.
- TypeScript, cargo fmt, clippy, cargo test: grün.

### Real bestätigt (installierte App, bedient über das Fenster)

Die App wurde echt installiert und mit vier Projekten aus `Nachweise/v051/projekte` geprüft:

- **Gehäuse:** Start, Prüfstand, Druckdatenbank (38 Materialien, 160 Drucker, 202 Filamente), Bambu Studio erkannt. Ein Vorschlag „Breite 90“ von der Kommandozeile erschien ohne Neuladen, wurde verglichen und per Klick übernommen. Export mit STL, STEP und Manifest (90 × 50 × 25 mm).
- **Kugelschreiber:** 27 Prüfungen bestanden, 0 Fehler. Prüfstand 12 von 12, der Drücker-Hub fuhr sichtbar.
- **Platte:** Prüfstand zeigt 1 bestanden, 2 offen, mit Grund (kein Druckraum, kein Wandmaß).
- **Druckprüfkörper:** Prüfstand zeigt 3 bestanden, 3 offen.
- Die App schloss jedes Mal sauber. KOMBA 4.36.5 ist unverändert.

### Gefundene und behobene Fehler aus dem Installationstest

- Erste Installation lag nur im abgeschotteten Ordner der Claude-App („CAD-Kern nicht gefunden“). Echte Installation über das Terminal.
- Prüfstand „0/0“ bei Projekten ohne eigene Prüfungen; erster Aufruf der Datenbank dauerte rund 30 s; Export zeigte interne Kennungen; Kopfzeile brach um; ein Hinweis stand doppelt; „mm3“ statt „mm³“.

### Offen

- Testdrucke der Profile fehlen weiterhin. Es wurde kein Druck gestartet.
- Bambu P2S und X2D haben in den Daten keinen Bauraum. Die App zeigt dort „–“.
- Eingaben per Tastatur in der installierten App wurden nicht von außen geprüft (Fernbedienung kann dort nur klicken). Das decken die e2e-Tests ab.

### Nachtrag: Befunde aus dem Codex-Prüfbericht

Auf dem GitHub-Zweig `claude/magical-ride-ezbc1c` liegt `KOMBA-Pruefbericht.txt` (Codex, Stand `ef31228`). Dieser Zweig ist eine eigene Entwicklungslinie ab `6135306` und enthält 0.5.1 nicht. Die drei dort beschriebenen Fehler habe ich gegen 0.5.1 nachgestellt. Alle drei waren auch hier vorhanden und sind jetzt behoben:

- **Verlauf und Modell konnten auseinanderlaufen.** Scheiterte das Schreiben von `index.json`, war das Modell schon neu, aber nach dem Öffnen fehlte „Rückgängig“. Jetzt wird der geplante Verlauf vorher in `.cad/history/pending.json` gesichert. Beim Öffnen wird ein unterbrochener Wechsel abgeschlossen oder verworfen, je nachdem, welches Modell wirklich gespeichert ist. Gelingt das nicht, öffnet die App schreibgeschützt und nennt den Grund.
- **Ein Teil namens „assembly“ überschrieb die Baugruppen-STEP.** Teilnamen dürfen jetzt weder Sammeldateien (`assembly`, `teile`, `manifest`, `stueckliste`) noch Windows-Gerätenamen (`con`, `nul`, `com1` …) treffen.
- **Ein Export ohne Druckteil meldete Erfolg.** Jetzt kommt „Kein Druckteil zum Exportieren“. Ein Export ohne Format wird abgewiesen. Eine reine Stückliste bleibt möglich.

Belegt durch `tests/test_verlauf_export_haertung.py` (7 Tests).

### Build 0.5.1

- Installer: `desktop/src-tauri/target/release/bundle/nsis/KOMBA Factory_0.5.1_x64-setup.exe` (194,8 MiB).
- SHA-256: `759d148e67f5bf61e392b019a6fc41ac66e17079bfd928b4068fe85860b2ba4d`.
