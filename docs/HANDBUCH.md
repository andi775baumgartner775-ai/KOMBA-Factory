# KOMBA Factory 0.2 · Handbuch

KOMBA Factory ist eine lokale CAD-Werkstatt für parametrische Einzelteile und FDM-Fertigung unter Windows.
Sie braucht kein Konto, keine Cloud, keine Telemetrie und keinen API-Schlüssel. Nach der Installation läuft
alles offline. KI ist optional: Jede Funktion ist ohne KI per Maus und Tastatur bedienbar.

Die Grundbedienung (Arbeitsfläche, Maus, Kürzel, Konstruieren, Prüfen, Vorschläge) steht in
[BEDIENUNG.md](BEDIENUNG.md). Dieses Handbuch ergänzt Installation, Drucken, Geisto, Export und Datenorte.

## Installation

1. `KOMBA Factory_0.2.0_x64-setup.exe` ausführen. Die Installation läuft im Benutzerkonto, ohne
   Administratorrechte. Standardziel ist `%LOCALAPPDATA%\KOMBA Factory`.
2. Das Paket enthält eine eigene Python-Laufzeit und den CAD-Kern (build123d/OCCT). Es wird nichts
   nachgeladen.
3. Voraussetzung ist WebView2. Es ist unter Windows 11 Teil des Systems.
4. Die Deinstallation erfolgt über Windows-Einstellungen → Apps oder über `uninstall.exe`. Projekte werden
   dabei nicht gelöscht.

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
  ändert (z. B. Höhe per Parameter). Ein neues Teil braucht eine Grundebene.
- **Zeichnen:** Linie (L, als Kette; Rechtsklick oder Esc beendet), Rechteck (R), Kreis (K), Bogen (B:
  Mittelpunkt, Start, Ende gegen den Uhrzeigersinn), Punkt. „Hilfsgeometrie“ zeichnet gestrichelt; sie
  bildet kein Profil (z. B. Drehachse).
- **Fangen:** End-, Mittel- und Zentrumspunkte, Ursprung, Körperecken in der Ebene und das Raster. Beim
  Fangen an einem Skizzenpunkt entsteht automatisch „Deckungsgleich“, an einer Linienmitte „Mittelpunkt“.
  Fast waagerechte/senkrechte Linien werden gerade gestellt. Körperkanten sind nur Anzeige und Fanghilfe,
  sie werden nicht in die Skizze übernommen.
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

Fehler und Abhilfen stehen in [TROUBLESHOOTING.md](TROUBLESHOOTING.md), die Wiederherstellung in
[WIEDERHERSTELLUNG.md](WIEDERHERSTELLUNG.md).
