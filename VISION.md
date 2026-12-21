# KOMBA Factory – Die Vision

**Du beschreibst, was ein Gegenstand leisten soll. Die KI konstruiert ihn, prüft ihn und verbessert bei Bedarf die CAD-Anwendung selbst. Du kannst jeden Entwurf verstehen, verändern und entscheiden, was gedruckt wird.**

KOMBA Factory soll die Zeit von der Idee bis zum ersten funktionierenden 3D-Druck verkürzen. Der wichtigste Maßstab ist, wie oft das gedruckte Teil auf Anhieb passt, sich montieren lässt und seine Aufgabe erfüllt.

## 1. Von der Aufgabe zum Modell

Ein Auftrag könnte so lauten.

> Konstruiere ein Gehäuse für meine Sensorplatine. Der Deckel soll ohne Werkzeug aufgehen, offen stehen bleiben und auch nach vielen Öffnungen sicher schließen. Ich drucke mit PETG und einer 0,4-mm-Düse.

Die KI übernimmt Platinenmaße und Bohrungen aus den Projektdaten, berücksichtigt Stecker und Kabelwege und erkennt fehlende Angaben. Sie fragt gezielt nach, wenn eine Antwort die Konstruktion entscheidend verändert. Andere Annahmen macht sie sichtbar und als Parameter einstellbar.

Sie vergleicht geeignete Scharniere, Deckelstützen und Verschlüsse. Vor dem Druck zeigt sie, ob der Deckel genug Platz zum Öffnen hat, wie die Platine montiert wird und welche Teile zugekauft werden müssen. Bei unsicherer Passung erstellt sie zuerst ein kleines Probestück.

## 2. Die KI entwickelt ihre eigene Arbeitsumgebung

Die KI hat zwei Aufgaben. Sie konstruiert Produkte und verbessert die Software, mit der sie konstruiert. Dafür erhält sie direkten Zugriff auf Modellstruktur, Maße, Abhängigkeiten, Werkzeuge, Prüfungen und Fehlerberichte. Sie kann Änderungen als Code formulieren, ausführen und anhand der Ergebnisse korrigieren.

Die meisten Werkzeuge sollen bereits vorhanden sein. Fehlt eine Funktion, sucht die KI zuerst nach einer passenden Vorlage oder einer Kombination bestehender Befehle. Reicht das nicht, entwickelt sie ein wiederverwendbares Werkzeug.

Ein Beispiel wäre ein Generator für Deckelstützen. Die KI definiert Öffnungswinkel, Befestigungspunkte und Bauraum, implementiert die Geometrie und prüft normale sowie ungültige Eingaben. Sie ergänzt Dokumentation, Vorschau und Tests. Erst nach bestandener Prüfung und Freigabe wird die Erweiterung dauerhaft verfügbar. Bestehende Projekte müssen weiterhin funktionieren.

## 3. Eine Bibliothek mit praktischen Nachweisen

Die Bibliothek soll für typische Aufgaben komplette Lösungen anbieten. Dazu gehören Gelenke, Führungen, Getriebe, Rastungen, Verschlüsse, Gehäuse, Halterungen, Befestigungen und passende Kaufteile. Die Suche soll auch über die gewünschte Funktion möglich sein, etwa „Deckel bei 110 Grad offen halten“.

Jeder Mechanismus soll seine Einsatzgrenzen mitbringen. Dazu gehören zulässige Maße, Spiel, Bewegungsraum, Druckrichtung, Material, Montagefolge, benötigte Fremdteile und bekannte Fehlerbilder.

Die App soll klar anzeigen, ob eine Variante digital aufgebaut, auf Bewegung geprüft, tatsächlich gedruckt oder im Dauertest erprobt wurde. Ein Praxisbericht gehört zur konkreten Modellversion und zu den verwendeten Druckbedingungen. Fehldrucke bleiben sichtbar. Eine geänderte Variante muss ihre Eignung erneut zeigen.

## 4. Modellqualität vor dem ersten Druck

Die KI soll Varianten an den Anforderungen messen. Sie prüft Geometrie, Wandstärken, Passungen, Kollisionen, Schraubenzugang, Montagefolge und Druckbarkeit. Bei beweglichen Teilen soll sie den gesamten relevanten Bewegungsweg untersuchen.

Erst wenn die Pflichtanforderungen erfüllt sind, optimiert sie Materialverbrauch, Druckzeit, Stützstrukturen und Teilezahl. Bei Zielkonflikten erklärt sie die Folgen. Eine zusätzliche Schraube kann zum Beispiel die Montage verlängern und zugleich den Austausch eines Verschleißteils ermöglichen.

Wo Berechnungen keine belastbare Aussage liefern, schlägt die KI einen konkreten Versuch mit messbaren Erfolgskriterien vor. Für das Sensorgehäuse wären das etwa Öffnungswinkel, Haltekraft und die vereinbarte Zahl an Öffnungszyklen.

## 5. Geschwindigkeit durch Wiederverwendung

Die KI soll nur die benötigten Projektdaten abrufen, unveränderte Geometrie wiederverwenden und nach Änderungen möglichst nur betroffene Teile neu berechnen. Schnelle Vorprüfungen sortieren ungeeignete Varianten aus. Aufwendige Prüfungen folgen für aussichtsreiche Entwürfe.

Konstruktion und Tests laufen möglichst lokal. Häufige Versuche sollen keine GitHub-Aktionen verbrauchen. Geprüfte Änderungen werden gebündelt übertragen.

## 6. Eine Oberfläche für gemeinsame Arbeit

Der Mensch arbeitet direkt am 3D-Modell. Er kann eine Stelle markieren und sagen „Hier brauche ich zwei Millimeter mehr Platz“. Die KI zeigt die betroffenen Maße, die Änderung am Modell und ihre Folgen für benachbarte Teile.

Animationen machen Bewegungen, Montagefolgen und Konflikte verständlich. Sie lassen sich anhalten und schrittweise untersuchen. Vorher und Nachher bleiben vergleichbar. Änderungen können angenommen, verworfen oder rückgängig gemacht werden. Die lokale Bearbeitung soll auch ohne laufende KI möglich bleiben.

## 7. Vom Druck zurück in die Konstruktion

Zum fertigen Projekt gehören das bearbeitbare Modell, Druckdateien, eine Stückliste, Montagehinweise und ein Prüfbericht mit offenen Punkten.

Nach dem Druck fließen Messwerte, Passungsprobleme, Material, Druckprofil und Verschleiß zurück in die lokale Bibliothek. Klemmt ein Gelenk, kann die KI gezielt mehrere Spielmaße als kleine Testreihe erzeugen. Das beste Ergebnis steht später für vergleichbare Bedingungen zur Verfügung. Projektdaten und Erfahrungsberichte bleiben unter Kontrolle des Nutzers.

## 8. Woran wir Erfolg messen

Für wiederkehrende Aufgaben vergleichen wir frühere und neue Versionen unter gleichen Bedingungen. Entscheidend sind die Zeit bis zum funktionierenden Bauteil, der Anteil erfolgreicher Erstdrucke, Maßabweichungen, notwendige Eingriffe, Materialverluste und bestandene Funktionstests. Bei der Software zählen zusätzlich Rechenzeit, Wiederverwendung vorhandener Werkzeuge und Fehler in bestehenden Projekten.

## 9. Heutiger Stand und nächste Schritte

Der dokumentierte Softwarestand ef31228 bietet parametrisches CAD, KI-Vorschläge per Kommandozeile, Variantenvergleich, Druckanalyse, 3D-Vorschau und 861 Katalogeinträge einschließlich Maßvarianten. Davon sind 40 bewegliche Mechanismen, 125 Druckteile oder statische Baugruppen und 696 Kaufteilvarianten.

Die Bewegungsprüfung erfasst neun Stellungen. Die Animation zeigt auch Zwischenstellungen. Für die mitgelieferten Vorlagen liegen keine eigenen physischen Druckberichte vor. Die automatische Entwicklung und dauerhafte Integration neuer CAD-Werkzeuge bleibt ein Entwicklungsziel.

Als Nächstes sollen Scharnier, Schubkurbel, Zahnradpaar und Lageraufnahme als erste praktisch geprüfte Beispiele dienen. Parallel dazu braucht es eine verlässlich wiederholbare Softwareprüfung, eine genauere Bewegungsprüfung und einen getesteten Ablauf für KI-generierte Werkzeuge.

**Die Vision ist erfüllt, wenn die nächste vergleichbare Konstruktion schneller gelingt und nachweislich besser funktioniert, weil KOMBA Factory die Werkzeuge, Prüfungen und Erfahrungen aus früheren Projekten wiederverwenden kann.**

[Prüfbericht](KOMBA-Pruefbericht.txt) · [Bibliothek und Prüfgrenzen](docs/BIBLIOTHEK.md)
