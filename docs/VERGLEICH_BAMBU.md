# Vergleich mit Bambu Studio (E-14)

Erzeugt mit `tools/bambu_vergleich.py` am 2026-12-20 · Engine Bambu Studio 02.09.01.70 (lokal, CLI,
dieselbe Engine wie die Bambu-Studio-Oberfläche) · Profile: Bambu Lab X2D 0.4 nozzle / 0.20mm Standard @BBL X2D / Bambu PLA Basic @BBL X2D 0.4 nozzle · Prüfkörper aus der Vorlage `pruefkoerper`.
Rohdaten: `Nachweise/etappeE/vergleich_bambu.json`.

Dies ist **kein Gleichheitsnachweis**. KOMBA Factory prognostiziert aus dem Volumenmodell; die Engine erzeugt die
tatsächlichen Bahnen. Unten steht, wo beides übereinstimmt, wo es abweicht und warum.

| Größe | KOMBA Factory (Prognose) | Engine, Stütze aus | Engine, Stütze an | Bewertung |
|---|---|---|---|---|
| Überhangfläche unter Schwelle 30° | 256 mm² an vier Stellen, erste bei z = 10 mm | erste Überhangwand-Bahn Schicht 61 (z = 12.2 mm) | Stütze wächst ab Schicht 1 (z = 0.2 mm) vom Bett auf | an jeder vorhergesagten Höhe enthält die Engine-Schicht Brücken-/Überhangbahnen (Tabelle unten, schichtweise, nicht örtlich zugeordnet) |
| erste „Brücke“ der Engine | – | Schicht 6 (z = 1.2 mm) | Schicht 6 (z = 1.2 mm) | interne Brücke über der Füllung der Grundplatte – keine Modellstelle, von der Schnellprüfung zu Recht nicht gemeldet |
| Frei beginnende Schicht (Insel) | z = 12 mm, Schicht 61, 18 mm², Schritt insel | Engine druckt ohne Stütze in die Luft (keine Warnung in der CLI) | Stütze darunter (tatsächlich: ja) | Schichtnummer aus Profilhöhen; nach Schichtberechnung aus den Engine-Schichten |
| Schichten | – | 100 (max. z 20 mm) | 100 | identisch, da gleiche Schichthöhe |
| Druckzeit | – | 18.3 min | 21.0 min | nur Engine-Wert, nie eigene Schätzung |
| Material | – | 9.3 g | 9.77 g | Engine-Wert |
| Zu großes Teil | ausgeschlossen (Bauraum) | zu_gross nicht an die Engine übergeben | ebenso | KOMBA prüft den Bauraum vorab |

## Je vorhergesagter Stelle: Bahnarten der Engine in der ersten Schicht darüber

Die Bahnarten gelten für die **ganze Schicht** (alle Stellen dieser Höhe); eine örtliche Zuordnung der Bahnen zu den Modellstellen
wird nicht behauptet, weil die Engine die Teile auf der Platte selbst anordnet.

| Stelle (Prognose) | z Prognose | Engine-Schicht (z) | Bahnarten, Stütze aus | Bahnarten, Stütze an |
|---|---|---|---|---|
| Decke Hohlraum | 10 mm | 51 (10.2 mm) | Bridge | Bridge, Support |
| Insel | 12 mm | 61 (12.2 mm) | Bridge, Overhang wall | Bridge, Overhang wall, Support |
| Brücke | 14 mm | 71 (14.2 mm) | Bridge, Overhang wall | Bridge, Overhang wall, Support |
| Ausleger | 17 mm | 86 (17.2 mm) | Bridge, Overhang wall | Bridge, Overhang wall |

## Bekannte Abweichungen

- **Flächenmaß:** Die Prognose misst Dreiecksflächen des Volumenmodells; die Engine arbeitet mit Bahnen und Linienbreiten.
  Flächen werden deshalb nicht gegeneinander aufgerechnet, nur Lage und erste Schicht.
- **Brücken:** Die Engine erkennt abgestützte Brücken und druckt sie ohne Stütze; die Schnellprüfung meldet sie als Überhang
  und kennzeichnet Brücken ausdrücklich als „ungeprüft“.
- **Dünne Wände und Inseln:** Wanddicken prüft die Schnellprüfung nicht; Inseln erkennt KOMBA Factory geometrisch exakt,
  die Engine meldet sie in der CLI nicht eigens.
- **Ausleger mit Stütze an:** In Schicht 86 erzeugt die Engine keine Stützbahn; der Ausleger wird mit Brücken-/Überhangbahnen
  gedruckt (Engine-Entscheidung, Schwelle und Brückenlogik der Engine). Die Prognose meldet ihn als Überhang – sie ist strenger.
- **Oberfläche:** Ein Sichtvergleich in der Bambu-Studio-Oberfläche wurde nicht automatisiert; verglichen wird die Ausgabe
  derselben Engine-Version über die Kommandozeile.
