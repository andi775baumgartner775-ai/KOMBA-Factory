# KOMBA Factory 0.4 · Handbuch

KOMBA Factory ist eine lokale CAD-Werkstatt für parametrische Einzelteile und FDM-Fertigung unter Windows.
Sie braucht kein Konto, keine Cloud, keine Telemetrie und keinen API-Schlüssel. Nach der Installation läuft
alles offline. KI ist optional: Jede Funktion ist ohne KI per Maus und Tastatur bedienbar.

Die Grundbedienung (Arbeitsfläche, Maus, Kürzel, Konstruieren, Prüfen, Vorschläge) steht in
[BEDIENUNG.md](BEDIENUNG.md). Dieses Handbuch ergänzt Installation, Drucken, Geisto, Export und Datenorte.

## Installation

1. `KOMBA Factory_0.3.0_x64-setup.exe` ausführen. Die Installation läuft im Benutzerkonto, ohne
   Administratorrechte. Standardziel ist `%LOCALAPPDATA%\KOMBA Factory`.
2. Das Paket enthält eine eigene Python-Laufzeit und den CAD-Kern (build123d/OCCT). Es wird nichts
   nachgeladen.
3. Voraussetzung ist WebView2. Es ist unter Windows 11 Teil des Systems.
4. Die Deinstallation erfolgt über Windows-Einstellungen → Apps oder über `uninstall.exe`. Projekte werden
   dabei nicht gelöscht.
5. **Update:** die neue Version einfach über die alte installieren (gleicher Ordner). Projekte, eigene
   Druckprofile und Einstellungen bleiben erhalten (geprüft 0.2.0 → 0.3.0).

Die Installation ist nicht signiert, daher kann Windows SmartScreen beim ersten Start warnen.

## Start

- Beim Start erscheint Geisto mit „CAD-Kern startet …“. Nach etwa 4–5 s folgt die Startseite.
- Auf der Startseite gibt es: Leeres Projekt, Gehäusevorlage, Grundplatte und Öffnen. Darunter stehen die
  zuletzt geöffneten Projekte.
- Ein Projekt ist ein normaler Ordner mit `model.json`. Ein zweiter Start mit demselben Projekt holt das
  laufende Fenster nach vorn.
- Das Erscheinungsbild folgt der Windows-Einstellung hell/dunkel.

## Skizze (oben „Skizze“, Taste K, oder Rechtsklick auf eine Fläche)

Eine Skizze ist ein 2D-Profil auf einer Ebene. Aus ihr entsteht ein Körper durch Extrusion oder Rotation.

- **Ebene:** XY (oben), XZ (vorne), YZ (seitlich) mit Versatz in mm. Bei Rechtsklick auf eine ebene Fläche
  → „Skizze auf dieser Fläche“ liegt die Skizze auf dieser Fläche und **folgt ihr**, wenn sich der Körper
  ändert (z. B. Höhe per Parameter). Das gilt auch für **schräge** ebene Flächen (z. B. eine Fase): die
  Skizzenebene folgt Lage und Neigung der Fläche, der Körper steht senkrecht auf ihr. Ein neues Teil braucht
  eine Grundebene.
- **Zeichnen:** Linie (L, als Kette; Rechtsklick oder Esc beendet), Rechteck (R), Kreis (K), Bogen (B:
  Mittelpunkt, Start, Ende gegen den Uhrzeigersinn), Punkt. „Hilfsgeometrie“ zeichnet gestrichelt; sie
  bildet kein Profil (z. B. Drehachse).
- **Fangen:** End-, Mittel- und Zentrumspunkte, Ursprung, Körperecken in der Ebene und das Raster. Beim
  Fangen an einem Skizzenpunkt entsteht automatisch „Deckungsgleich“, an einer Linienmitte „Mittelpunkt“.
  Fast waagerechte/senkrechte Linien werden gerade gestellt. Körperkanten sind Anzeige und Fanghilfe.
- **Kante projizieren:** Werkzeug oben wählen, eine violett markierte Körperkante anklicken (Geraden; Kreise
  parallel zur Ebene). Sie wird **assoziativ** übernommen: unbeweglich und bei jedem Aufbau neu aus dem
  Körper bestimmt. Wandert z. B. eine Bohrung per Parameter, folgt der projizierte Kreis. Verschwindet die
  Kante, meldet der Aufbau das klar.
- **Bedingungen:** Auswahl (A) anklicken (mehrere nacheinander), dann rechts die passende Bedingung. Nur
  passende Schaltflächen sind aktiv. Maße übernehmen den aktuellen Wert. Rechts unter „Maße“ ändern
  (Komma oder Punkt) oder mit ⛓ an einen Parameter binden.
- **Status:** grün = vollständig bestimmt, violett = unterbestimmt (Anzahl Freiheitsgrade, freie Elemente
  violett), orange = überbestimmt (redundante Bedingung, entfernbar), rot = widersprüchlich (beteiligte
  Bedingungen, Maße zuerst; Übernehmen ist gesperrt). Die blassorange Fläche zeigt die geschlossenen Profile.
- **Profile:** geschlossene, einfache Schleifen. Innere Schleifen werden Löcher. Offene Enden,
  Verzweigungen und sich schneidende Konturen werden mit Ort benannt.
- **Körper:** Extrusion (Länge; Richtung entlang der Normalen bzw. aus der Fläche heraus, umgekehrt oder
  symmetrisch = Gesamtlänge) oder Rotation um eine Linie der Skizze (Winkel 0–360°; das Profil muss ganz auf
  einer Seite der Achse liegen). Ergebnis: neues Teil, vereinigen oder abziehen.
- **Bearbeiten:** Schritt in der Zeitachse wählen → „Skizze bearbeiten“. Jede Übernahme ist ein Undo-Schritt.

## Zeitachse, Rücksprung und Zweige

- Schritt in der Zeitachse (unten) wählen → rechts Unterdrücken/Aktivieren, „Rücksprung hierher“ (spätere
  Schritte werden nicht aufgebaut) oder „Zweig ab hier“.
- **Zweig ab hier** legt eine Alternative ab diesem Schritt an (Kopie der folgenden Schritte). Links in der
  Zeitachse wählt die Zweigliste (⑂) den aktiven Zweig; die bisherige Fortsetzung bleibt als Zweig erhalten.
  ✎ benennt den aktiven Zweig um. Inaktive Zweige werden nicht aufgebaut. Ein Umschalten, das einen anderen
  Zweig von seinem Abzweigpunkt trennen würde, wird mit Meldung abgelehnt.

## Baugruppe (Reiter „Bewegung“)

- **Instanzen** können eine **eigene Drucklage** haben (Häkchen „eigene Drucklage“); Export und
  Druckprüfung behandeln sie dann als eigenes Druckobjekt.
- **Federn** gibt es an Linear- (N/mm) und Drehgelenken (N·mm/°) mit Herkunftsangabe. Die Bewegungsprüfung
  zeigt je Stellung die **Kraft bzw. das Moment am Antrieb** (virtuelle Arbeit über Übersetzungen) mit
  Eingaben und Modellgrenzen (Reibung, Dynamik, Festigkeit offen).
- **Zugang prüfen (Hüllkörper):** Schraubendreher (Schaft + Griff), Stecker (Körper + Kabelabgang),
  Kabelweg (Wegpunkte, Ø, Knicke) oder Wartungsgriff. Startpunkt und Richtung per Hand oder „Aus
  angeklickter Fläche übernehmen“. Ergebnis je Teil frei / knapp / blockiert mit Abstand bzw. Überdeckung;
  der Hüllkörper erscheint halbtransparent im Modell, die engste Stelle ist markiert. Prüfungen lassen sich
  im Projekt speichern und jederzeit neu rechnen.

## Prüfungen (Reiter „Prüfungen“)

Eine Prüfung hält fest, was das Teil können muss: „Schieber läuft über den ganzen Weg frei“, „Spiel mindestens 0,2 mm“,
„Mine ragt ausgefahren 2 mm heraus“. Prüfungen laufen nach jeder Änderung, bei jedem Vorschlag und vor dem Export.
Harte Prüfungen sperren bei Rot, weiche warnen. Anlegen: „Neue Prüfung“ → Art, Kennung, Teile, Grenzwerte.
Hat ein Agent einen Vorschlag mit eigenen Prüfungen gerechnet, stehen sie am Vorschlag und lassen sich mit einem Klick
dauerhaft übernehmen. Agenten können gespeicherte Prüfungen nicht ändern.

## Import und Rekonstruktion (oben „Import“)

- STEP, STL, 3MF werden vor dem Import geprüft (lesbar, geschlossen, Größe, Einheitenhinweis); DXF wird
  Kontur → Extrusion.
- Bei STL/3MF rekonstruiert **„Parametrisch rekonstruieren“** 2,5D-Körper als Skizzen-Extrusionen
  (Stufen, Durchbrüche, Bohrbilder). Angezeigt werden Urteil (exakt / angenähert / teilweise), Abweichung
  (max./mittel), Restnetz (fehlend / zu viel) und Modellgrenzen. „Rekonstruktion übernehmen“ legt das Teil
  an; wahlweise bleibt das Netz als Referenz daneben.

## Drucken (rechter Bereich → Reiter „Drucken“ oder oben „Drucken“)

### Engine

Die Schichtberechnung nutzt das lokal installierte **Bambu Studio 02.09.01.70** über dessen
Kommandozeile. KOMBA Factory liefert es nicht mit, wegen der AGPL-Lizenz. Fehlt Bambu Studio, bleiben die
Schnellprüfung und der Export nutzbar. Liegt es an einem anderen Ort, gibt die Umgebungsvariable
`KOMBA_FACTORY_BAMBU` den Pfad zur `bambu-studio.exe` an. Andere Versionen zeigen einen Hinweis und
werden erst nach bewusster Bestätigung verwendet.

### Profil

1. Maschine, Prozess und Filament wählen. Zur Auswahl stehen die Systemprofile von Bambu Studio;
   Vererbungen werden aufgelöst.
2. Die Einstellung „Stützen“ ist der einzige veränderbare Wert. Er wird als Überschreibung gespeichert, das
   Profil selbst bleibt unverändert.
3. Der Profilstand wird mit Fingerabdruck in `fertigung.json` im Projekt gespeichert. Ändert sich ein
   Profil in Bambu Studio, zeigt der Status „abweichend“.
4. Profile mit Nachbearbeitungsskripten werden abgewiesen.

### Schnellprüfung

Die Schnellprüfung zeigt sofort, ohne Slicer, folgende Kategorien:
- Auflage
- Überhang (flacher als der Profilwinkel)
- grenzwertig (bis 15° steiler)
- passt in den Bauraum

Dünne Wände, Inseln und Brücken stehen ausdrücklich als „ungeprüft“ da. Brücken liefert erst die echte
Schichtberechnung.

Das Overlay im 3D-Bild hat eine Legende und lässt sich je Kategorie ein- und ausschalten.

### Druckplan (beste Lage, Einstellungen, Druckdatei)

1. Oben im Reiter Maschine, Prozess und Filament wählen. Das ist der Druckauftrag; aus ihm folgen die
   **Konstruktionsregeln** (aufklappbar): Mindestwand, Spiel, Überhangwinkel, Bauraum.
2. Bei belasteten Teilen unter „Eigenschaften“ → Teil → **Lastfälle** eintragen (zum Beispiel Biegung entlang Z).
3. **Druckplan berechnen.** Für jedes Druckteil werden Lagen aus seinen ebenen Flächen bewertet und die besten drei
   wirklich geschnitten. Gewählt wird zuerst nach Festigkeit (Last in den Schichten), dann nach gemessener Zeit,
   Stützanteil und Standsicherheit. Darunter stehen die empfohlenen Einstellungen mit Grund und auslösendem Teil.
4. **Lagen und Einstellungen übernehmen** setzt die Drucklagen (ein Undo-Schritt) und die Überschreibungen.
5. **Druckdatei (3MF) ausgeben** legt die geschnittene Datei mit `manifest.json` unter `exports/druck-<Revision>/` ab.
   Sie gilt nur für genau diesen Stand; nach jeder Änderung neu rechnen. Gedruckt wird nie aus der App.

Die Einstellungen gelten für die ganze Platte. Festigkeit ist eine Regel (Schichtrichtung gegen Lastfall), keine Simulation.

### Schichten berechnen

Startet Bambu Studio im Hintergrund und lässt sich abbrechen. Teile, die nicht passen, werden mit Grund
ausgeschlossen.

Das Ergebnis zeigt:
- Schichten, Zeit und Material, jeweils mit Herkunft der Zahl
- Stützen: Prognose und tatsächlich erzeugt
- Brücken und Zeit je Bahntyp

Mit dem Schichtregler lassen sich einzelne Schichten nach Bahntyp gefärbt ansehen.

### Veraltung

Jede Änderung, die das Druckergebnis beeinflusst, setzt das Ergebnis auf „veraltet“; alte Zahlen
erscheinen nicht wieder. Solche Änderungen sind:
- Maß
- Drucklage
- Profil oder Düse

Eine Notiz hält das Ergebnis aktuell. Ein Druck wird **nie** gestartet.

### Profilwerte und eigene Profile

- Unter dem Profil stehen die wichtigsten Werte (Schichthöhe, Wände, Füllung, Temperaturen, Lüfter, Brücken,
  Stütze) mit Profilwert und eigener Änderung; ↺ setzt einen Wert zurück. Werte werden geprüft (Bereich,
  Schichthöhe ≤ 80 % der Düse) und gehen 1:1 an die Engine.
- „Eigenes Profil importieren“ übernimmt Drucker-, Prozess- oder Filamentprofile (Bambu-JSON) bewusst in
  `%LOCALAPPDATA%\cad-workbench\druckprofile`; Ersetzen nur mit Bestätigung. Eigene Profile sind mit
  „(eigen)“ gekennzeichnet.

### Druckprüfkörper

Die Vorlage „Druckprüfkörper“ (Neu → Vorlage) enthält:
- Wand, Ausleger, Brücke, Insel, Steg, Hohlraum
- ein absichtlich zu großes Teil

Damit lassen sich Schnellprüfung und Slicer nachvollziehen.

## Geisto (rechter Bereich → Reiter „Geisto“)

Geisto ist ein optionaler lokaler Assistent.

**Voraussetzung:** LM Studio mit geladenem Modell, das Werkzeugaufrufe beherrscht. Geprüft ist
`gemma-4-12b-it-qat`.

```powershell
lms server start
```

```powershell
lms load gemma-4-12b-it-qat
```

Danach im Geisto-Reiter „neu prüfen“ wählen.

- Erlaubt ist nur ein Endpunkt auf diesem Rechner (127.0.0.1/localhost). Der Standard ist
  `http://127.0.0.1:1234/v1`. Ein anderer lokaler Port wird mit `KOMBA_FACTORY_LLM_ENDPOINT` eingestellt.
- Ist kein Modell erreichbar, zeigt Geisto „Modus Manuell“. Es fehlt dann nichts außer Geisto.
- **Rechte:** Geisto hat dieselben Rechte wie ein externer Agent: Projekt lesen, prüfen und Vorschläge
  anlegen. Annehmen, Sperren, Anforderungen, Einstellungen, Druckprofile und Druckstart sind
  ausgeschlossen.
- **Ablauf:** Bitte eingeben → „Vorschlag erarbeiten“ → Geisto meldet die Vorschlags-ID → „vergleichen“
  → selbst mit „Übernehmen“ annehmen. Rückgängig ist ein einziger Schritt.
- Ein Lauf ist auf 10 Schritte und 5 Minuten begrenzt und jederzeit abbrechbar.
- **Werkzeugfähigkeit prüfen:** prüft das gewählte Modell mit einem festen Werkzeugaufruf (Name, Felder,
  Werte). Urteil „werkzeugfähig“ / „fehlerhaft“ / „ruft keine Werkzeuge“ steht danach in der Modellliste.
  Geprüft: `inkling-2-mini` und `gemma-4-12b-it-qat` sind werkzeugfähig.
- **Spracheingabe (optional):** „🎤 Sprechen“ erscheint nur, wenn ein Windows-Offline-Erkenner installiert
  ist (Deutsch: Windows Desktop Speech). Die Aufnahme läuft sichtbar (roter Punkt, Sekunden, Pegel) bis
  „Stopp“; erkannt wird offline auf diesem Rechner. Der Text erscheint zur **Korrektur** und wird erst mit
  „Übernehmen“ in die Bitte eingefügt. Die Audiodatei wird danach gelöscht.

## 3D-Maus

Eine angeschlossene 3Dconnexion-SpaceMouse wird automatisch erkannt (unten rechts „3D-Maus“) und nach dem
Abziehen wieder verbunden. Sie verschiebt, zoomt, kippt und dreht die Ansicht – nur solange das Fenster den
Fokus hat. Klick auf „3D-Maus“: Empfindlichkeit, Totzone, Umkehrung je Achse, Verschieben/Drehen an/aus und
eine Live-Anzeige der sechs Achsen. Gelesen wird nur lesend über die Windows-HID-Schnittstelle; der
3Dconnexion-Treiber bleibt unverändert.

## Export (oben „Export“)

Der Export schreibt nach `exports/<revision>/` und überschreibt nie. Jede Datei wird nach dem Schreiben
unabhängig zurückgelesen und geprüft.

| Ausgabe | Inhalt |
|---|---|
| STL je Teil | binär, Millimeter, Drucklage, geschlossen geprüft |
| STEP-Baugruppe / STEP je Teil | Montagelage bzw. je Teil |
| 3MF | alle gewählten Druckteile in einer Datei, Drucklage, Millimeter, mit Teilenamen; von Bambu Studio real gelesen |
| Stückliste | `stueckliste.csv` (Semikolon, UTF-8); Druckteile und Referenzkörper, keine Bestellung, keine Preise |
| Manifest | `manifest.json` mit Prüfergebnissen |

## Datenorte

| Ort | Inhalt |
|---|---|
| Projektordner | `model.json`, `fertigung.json`, Historie, Anmerkungen, `exports/`, `.cad/slices/` (zwei letzte Slice-Ergebnisse, löschbar) |
| `%LOCALAPPDATA%\cad-workbench` | Laufzeitdatei mit Port, Startlink und CLI-Schlüssel der laufenden Instanz. Nicht weitergeben |
| `%LOCALAPPDATA%\de.komba.factory\logs\dienst.log` | Protokoll des CAD-Dienstes |
| `%LOCALAPPDATA%\cad-workbench\druckprofile` | eigene importierte Druckprofile |
| Projekt `annotations.json` | Pins, Befunde, gespeicherte Zugangsprüfungen |

Fehler und Abhilfen stehen in [TROUBLESHOOTING.md](TROUBLESHOOTING.md), die Wiederherstellung in
[WIEDERHERSTELLUNG.md](WIEDERHERSTELLUNG.md).

## Version 0.5: Leitstand, Prüfstand, Chat, Druckdatenbank

**Oberfläche „Leitstand“.** Die Oberfläche ist dunkel und technisch gehalten. Die Farben haben feste Bedeutungen:

| Farbe | Bedeutung |
|---|---|
| Cyan | Messung und Maschine |
| Bernstein | Geisto, also die KI |
| Grün | bestanden |
| Rot | Fehler |

Messwerte stehen in Bahnschrift, einer Normschrift nach DIN 1451. Wer im System „Bewegung reduzieren“ eingestellt hat, sieht keine Animationen.

**Prüfstand** (Knopf oben links in der 3D-Ansicht oder Befehlspalette S → „Prüfstand“). Er spielt alle ausführbaren Prüfungen sichtbar ab:

1. Eine Scan-Ebene fährt durch das Modell, während der Dienst prüft.
2. Danach kommt jede Prüfung einzeln dran. Die beteiligten Teile leuchten, und der Messwert läuft auf seinen Wert.
3. Bei Hub- und Wegprüfungen fährt das Gelenk den ganzen Weg in der Ansicht ab.
4. Eine Kollision wird rot markiert. Der Fortschrittsbalken zeigt die Stelle.
5. Der Ring zeigt am Ende, wie viele Prüfungen bestanden sind.

Alle Zahlen kommen aus dem Prüfbericht und der Kinematik des Dienstes. Die Animation rechnet selbst nichts. Mit ↻ spielst du die Prüfungen erneut ab, mit × schließt du den Prüfstand.

**Druckdatenbank** (oben „Datenbank“ oder S → „Druckdatenbank“). Sie hat drei Reiter:

- **Filamente:** 29 Hersteller, z. B. Prusament, Extrudr, Polymaker, eSUN, SUNLU, Overture, Fillamentum, Fiberlogy, colorFabb, Formfutura, Spectrum, BASF, NinjaTek und Bambu.
- **Drucker:** über 200 Drucker, davon 206 mit Slicer-Profil der lokalen Engine.
- **Materialien:** 38 Materialien mit Richtwerten (Festigkeit, Wärme, Schwindung, Temperaturen, Kammer, Trocknen, Abrasivität).

Wählst du einen Drucker, zeigt jede Filamentzeile, ob es geeignet ist (z. B. „ABS ohne Gehäuse: Warnung“) und welcher Profilweg gilt. Mit „Profil für … anlegen“ entsteht ein eigenes Engine-Profil. Es erbt das passende Generic-Profil und übernimmt die Herstellerwerte. Das ist immer eine bewusste Handlung, Agenten dürfen das nicht. Unbelegte Werte stehen als „–“ da und werden gemessen.

**Chat mit lokalen Modellen** (Reiter Geisto, Modus „Assistiert“):

- **Server suchen** prüft LM Studio (1234), Ollama (11434), llama.cpp (8080), Jan (1337), KoboldCpp (5001), vLLM (8000), text-generation-webui (5000) und LocalAI (8081). Gefundene Server sind ein Klick.
- **Endpunkt:** Hier kannst du jede Adresse eintragen, solange sie auf `127.0.0.1` oder `localhost` zeigt. Andere Adressen lehnt die App ab.
- **Modell:** freies Eingabefeld mit Vorschlägen. „Werkzeugtest“ prüft, ob das Modell Werkzeuge richtig aufruft.
- **Chat:** Enter sendet, Umschalt+Enter macht eine neue Zeile. Der Verlauf bleibt bis „Verlauf leeren“ oder bis zum Projektwechsel.

Geisto kann pro Runde Folgendes tun:

- das Projekt lesen
- bauen und prüfen (`bauen`)
- Druckregeln, Bibliothek und Datenbank lesen
- Vorschläge anlegen

Übernehmen kannst nur du, über „Vorschlag … ansehen“.

## Version 0.5.1: Feinschliff nach Durchsicht und Installationstest

- **Prüfstand zeigt alles.** Er spielt jetzt auch die Grundprüfungen ab (Körper, Anforderungen, Kollision, Wandstärken, Druckraum), nicht nur eigene Prüfungen. „Offen“ heißt: nicht automatisch prüfbar oder eine Angabe fehlt.
- **Vorschlag in der Kopfzeile.** Reicht ein Agent etwas ein, erscheint oben „1 Vorschlag offen“. Ein Klick wählt ihn und holt Vergleich und „Übernehmen“ ins Bild. Übernehmen kannst weiterhin nur du.
- **Druckdatenbank.** Jeder Drucker steht einmal in der Liste, mit allen Düsenprofilen. Engine-Filamente werden über die Freigabeliste des Profils dem Drucker zugeordnet. Gibt es ein Profil schon mit anderen Werten, sagt die App das und bietet „Vorhandenes Profil ersetzen“ an.
- **Chat.** Nummerierte Listen und Überschriften des Modells werden sauber dargestellt. Abbrechen stoppt auch laufende Werkzeugaufrufe. Erledigte Vorschläge im Verlauf sind als erledigt markiert.
- **Start.** Die Startseite hat das Aussehen des Leitstands. Die Profilliste der Engine wird im Hintergrund vorgeladen, damit „Drucken“ und „Datenbank“ sofort öffnen.
- **Seitenleiste.** Alle fünf Reiter bleiben auch im kleinen Fenster sichtbar.

## Version 0.6: Lösungen mit Praxisnachweis, Mehr Platz, Projektpaket, MakerWorld

**Lösungen** (oben im Bereich Baugruppe „Lösungen“, oder Befehlspalette): geprüfte Mechanismen nach Funktion suchen,
z. B. „Deckel bei 110 Grad offen halten“. Zahlen mit Einheit in der Suche werden mit den Einsatzgrenzen verglichen
(grün: passt, rot: nur innerhalb des genannten Bereichs).
- Mitgeliefert: Scharnier mit Offenhalter, Stirnradpaar (Evolvente), Schiebeführung, Lageraufnahme, Platinenhalter
  und Schnappverschluss.
- Im Detail stehen Eingaben mit Herkunft (Aufgabe, Erfahrung aus Ihren Messreihen, Standard, Eingabe). Dazu kommen
  Rückfragen, Einsatzgrenzen (Maße, Spiel, Bewegungsraum, Druckrichtung, Material, Montage, Zukaufteile, bekannte
  Fehlerbilder), Versuche mit messbarem Ziel und die Nachweisleiter (digital gebaut → Bewegung geprüft → gedruckt →
  Dauertest).
- **Plan prüfen** zeigt, was eingesetzt wird. **Einsetzen** setzt alles in einem Schritt ein: Teile, gesperrte
  Parameter, Prüfungen und harte Bedingungen. Ein Schritt zurück nimmt alles wieder heraus.
- **Selbsttest** baut alle Testfälle (gültige und ungültige) und belegt den Bewegungsweg lückenlos.
- Reiter **Im Projekt**: Zustand der eingesetzten Teile (unverändert/verändert) und Nachweis eintragen.
  - Ein Fehlschlag braucht ein Fehlerbild und bleibt immer sichtbar.
  - Die Druckbedingungen kommen aus dem Druckauftrag.
  - Ein veränderter Einsatz gilt als Variante und muss sich neu bewähren.
- Reiter **Werkzeuge**: von der KI vorgeschlagene neue Lösungen mit Selbsttest, Vorschau, Eingaben und Doku.
  Dauerhaft werden sie nur mit **Freigeben**. Versionen sind unveränderlich, und eingesetzte Teile bleiben gültig.
- Reiter **Kennzahlen**:
  - Praxiswerte: Erstdruck-Erfolg, Zeit bis zur Funktion, Abweichung, Eingriffe, Materialverlust.
  - Software je Version: Rechenzeit, Wiederverwendung und Benchmark.
  - Regressionen: ein Benchmark, der vorher bestand, scheitert jetzt.

**Mehr Platz** (Bereich Prüfen): Teil wählen (oder vorher anklicken), dann das Maß und „ändern um“ (z. B. 2 mm).
Angezeigt werden abhängige Maße, Teile vorher/nachher, Abstände zu Nachbarteilen mit Folge
(„berührt“, „Spalt kleiner“) und Prüfungen/Anforderungen vorher → nachher. Erst **Übernehmen** ändert das Modell
(ein Schritt, rückgängig machbar). Gesperrte Maße werden genannt, nicht geändert.

**Export → Projektpaket:** MONTAGE.md (Teile, Zukaufteile mit Maßen des Einsatzes, Schritte, bewegliche
Verbindungen, Versuche nach dem Druck) und PRUEFBERICHT.md (offene Punkte als Checkliste, alle Prüfungen,
eingesetzte Lösungen mit Nachweisstand und Fehlschlägen).

**Export → MakerWorld:**
- `makerworld.3mf`: alle Druckteile in Drucklage. Titel und Beschreibung stehen in den 3MF-Metadaten.
  - Das Titelbild liegt als Vorschaubild bei.
  - Je Teil gilt ein generisches Druckprofil (0,4-mm-Düse) mit Schichthöhe, Wänden, Füllung und Stützen.
  - Funktionsteile bekommen 0,16 mm Schicht, 3 Wände und 25 % Füllung.
  - Bambu Studio und Orca legen diese Werte auf das gewählte Profil.
- `MAKERWORLD.txt` enthält:
  - Titel auf Englisch und Deutsch, je höchstens 50 Zeichen.
  - Beschreibung auf Englisch und Deutsch. Behauptet wird nur, was Prüfungen und Nachweise belegen.
  - 50 Tags, die wichtigsten zuerst.
  - Die passenden Drucker (nach Bauraum).
  - Eine Checkliste „Vor dem Veröffentlichen“.
- `titelbild.png`.
- **Funktionsvideo:** Reiter Bewegung → Bewegungsweg prüfen → **● Video aufnehmen** (6–20 s). Die Ansicht zeigt
  den Mechanismus über den ganzen Weg und dreht sich dabei leicht. Aufgenommen wird in 1920 × 1080, ohne Achsen
  und Würfel, als MP4 (sonst WebM). Das Video liegt neben dem MakerWorld-Paket.
- **MakerWorld im Browser öffnen** öffnet nur die Seite. Anmelden, Hochladen und Bilder einfügen machen Sie selbst.
  MakerWorld bietet keine öffentliche Upload-Schnittstelle, und die App meldet sich nie in Ihrem Namen an.
- Für ein **Druckprofil auf MakerWorld**: makerworld.3mf in Bambu Studio öffnen, Drucker und Generic-Filament
  wählen, einmal slicen, als Projekt speichern und hochladen.

## MakerWorld-Bereich (oben „MakerWorld“, auch auf der Startseite)

Ein Bereich mit sechs Reitern. Alles bleibt lokal: Factory meldet sich nirgends an, ruft keine Seiten ab und lädt nichts hoch.

- **Radar.** Quellen mit optionalem Zeitplan (Stunden). Solange die App läuft, meldet sie fällige Quellen. „Öffnen“ zeigt
  die Quelle im Browser; was du siehst, trägst du als **Beobachtung** ein: Quelle, Zeitpunkt mit Zeitzone, Erfassungsart
  (manuell, Link mit übernommenem Text, Screenshot, CSV), Zahlen und Lücken/Wünsche.
  - Ein **Trend** entsteht erst aus zwei datierten Beobachtungen derselben Seite. Eine einzelne Gesamtzahl ist kein
    Wachstum. Leere Felder bleiben „unbekannt“, nie 0.
  - **Lücken** werden über alle Beobachtungen gezählt.
  - **Wettbewerbe** mit Thema, Quelle, Frist samt Zeitzone, Bedingungen und Preisen. Der Status ist „machbar“,
    „knapp“, „unklar“ oder „abgelaufen“. Er rechnet Zeit für Druck, Test, Fotos und Reserve ein
    (Einstellungen). Regeln älter als 3 Tage erinnern an eine erneute Prüfung vor dem Upload.
  - „Testdaten laden“ legt gekennzeichnete Beispieldaten an.
- **Ideenliste.** „10 Ideen vorschlagen“ arbeitet ohne KI. Es verbindet Lücken und Wettbewerbe aus dem Radar mit den geprüften
  Mechanismen der Lösungsbibliothek.
  - Jede Idee nennt Problem, Zielgruppe, Nutzen, Abgrenzung, FDM-Aufwand, Kaufteile, Quellen und Mechanismus.
  - Bewertet wird nach Nutzen, Eigenständigkeit, Nachfrage und Druckbarkeit (1–5, je mit Begründung, änderbar).
    Sortieren geht nach jedem Kriterium und nach Frist.
  - Nahezu gleiche Ideen werden nicht doppelt vorgeschlagen; ähnliche sind markiert.
  - Auswählen und **„Zur Konstruktion freigeben“** legt genau einen Auftrag je Idee an.
- **Aufträge.** Eine Warteschlange arbeitet Auftrag für Auftrag ab, mit Fortschritt und Schrittprotokoll.
  - Jeder Auftrag bekommt einen **neuen Projektordner** (Standard: `Dokumente\KOMBA Factory\MakerWorld`); nichts wird
    überschrieben.
  - Mit Mechanismus aus der Bibliothek: Lösung einsetzen (Annahmen werden dokumentiert), prüfen, Paket bauen.
  - Ohne Mechanismus: Briefing `AUFTRAG.md` für Claude/Codex. Der Agent meldet Fortschritt, Blocker oder „fertig“.
  - „Stoppen“ wirkt nach dem laufenden Schritt, „Fortsetzen“ macht weiter. Ein blockierter Auftrag hält die anderen
    nicht auf. Ein beim Beenden unterbrochener Auftrag wird beim nächsten Start wieder eingereiht.
  - Status: freigegeben, in Konstruktion, wartet auf Agent, blockiert, gestoppt, Paket bereit, **gedruckt und geprüft**,
    **veröffentlicht**. Die letzten beiden setzt nur du, mit Beleg.
- **Entwürfe.** Der lokale Entwurf je Auftrag:
  - Felder mit Kopierknopf: Titel, Beschreibung DE/EN, Tag-Auswahl im Limit, 50 Tag-Kandidaten, Kategorie- und
    Lizenzvorschlag zur Prüfung
  - Dateizuordnung und Revisionsprüfung (Text, Druckdatei, Demo und CAD aus derselben Revision)
  - Wettbewerbsstatus, Upload-Schritte und Knopf „Creator Center im Browser öffnen“
- **Meine Modelle.** Modell-URL oder -ID mit Projekt und Revision verknüpfen. Messungen gehen von Hand oder per CSV
  (`zeitpunkt;modell;ansichten;downloads;drucke;…`, leere Zellen = unbekannt).
  - **Fenster 7 und 30 Tage ab Veröffentlichung**: gemessen, interpoliert (markiert) oder unvollständig.
  - Hinweise bei wenig Daten und verzerrenden Ereignissen (z. B. Wettbewerb).
  - Empfehlungen nennen ihren Datengrund und sagen „Verdacht“, wo keine Ursache belegt ist. Wünsche und wiederkehrende
    Probleme aus Rückmeldungen werden zu Vorschlägen (Variante, neue Revision).
  - Erträge getrennt nach Punkten, Exclusive Points, Wettbewerbspreis, Gutschein, Auszahlung. Keine Prognose.
- **Einstellungen.** Drucker, Düse und Material für das Druckprofil (generische Bambu-Systemprofile), Tag-Limit
  (Standard 10, als unbestätigt markiert), Zeiten für Test/Fotos/Reserve, Auftragsordner, Hinweise an/aus.

### Das MakerWorld-Paket (Export „MakerWorld-Paket“ oder automatisch je Auftrag)

Ein Ordner `exports/<Revision>` und dasselbe als `<Produkt>_<Revision>_makerworld.zip`:

| Datei | Inhalt |
|---|---|
| `<Produkt>_<Drucker>_<Düse>_<Material>.3mf` | Von deiner installierten **Bambu-Studio-Engine geschnittene Projekt-3MF** mit generischem Systemprofil (z. B. X2D, 0.4, Generic PETG). Platte passend zum Material, Stützen nur wo die Überhangprüfung sie verlangt, Teile nach Namen. Gegenprobe: dieselbe Engine öffnet die Datei erneut und schneidet sie. Zeit und Material stammen nur aus diesem Slice. |
| `geometrie_makerworld.3mf` | Geometrie mit Einstellungen je Teil, Titel und Vorschaubild. Ohne Engine ist sie der Ersatz, und die Texte sagen „Druckprofil/Slice offen“. |
| `MakerWorld.txt` | Revision, Druckprofil mit Slicer-Schätzung und Warnungen, Kategorie und Lizenz (Vorschlag), Tag-Auswahl im Limit, Titel EN/DE (≤ 50 Zeichen), Beschreibung EN/DE, 50 Tag-Kandidaten, Dateien, offene Punkte |
| `demo.gif` | **CAD-Demo** derselben Revision: kurze Drehung, dann langsames Betätigen hin und zurück. Liegen bewegte Teile innen, zeigt sie automatisch einen Schnitt. Lange, schlanke Produkte werden hingelegt. |
| `funktion.mp4` | Optional, in der App unter Bewegung → „Video aufnehmen“ (1920 × 1080). Es wird ins Paket, Manifest und ZIP derselben Revision aufgenommen. |
| `CHECKLISTE.md` | Erster vollständiger Druck, Funktionsprüfung, Fotomotive, Zuordnung der Upload-Felder |
| `MONTAGE.md`, `PRUEFBERICHT.md` | Montage mit Kaufteil-Maßen, ehrlicher Prüfstand |
| `factory-projekt.zip`, STL, STEP | Editierbares Projekt und Modelldateien |
| `manifest_makerworld.json` | Revision, SHA-256 je Datei, Konsistenzprüfung |

Es gilt immer: CAD geprüft ≠ geslict ≠ gedruckt ≠ funktional geprüft. Die App behauptet nur, was belegt ist.
