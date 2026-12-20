# Vergleich mit Bambu Studio (E-14)

Erzeugt mit `tools/bambu_vergleich.py` am 2026-12-20 · Engine Bambu Studio 02.09.01.70 (lokal, CLI,
dieselbe Engine wie die Bambu-Studio-Oberfläche) · Profile: Bambu Lab X2D 0.4 nozzle / 0.20mm Standard @BBL X2D / Bambu PLA Basic @BBL X2D 0.4 nozzle · Prüfkörper aus der Vorlage `pruefkoerper`.
Rohdaten: `Nachweise/etappeE/vergleich_bambu.json`.

Dies ist **kein Gleichheitsnachweis**. KOMBA Factory prognostiziert aus dem Volumenmodell; die Engine erzeugt die
tatsächlichen Bahnen. Unten steht, wo beides übereinstimmt, wo es abweicht und warum.

| Größe | KOMBA Factory (Prognose) | Engine, Stütze aus | Engine, Stütze an | Bewertung |
|---|---|---|---|---|
| Überhang unter Schwelle 30° (Stütze nötig) | 18 mm², erste bei z = 12 mm (Unterseite der Nase) | erste Überhangwand-Bahn Schicht 61 (z = 12.2 mm) | Stütze wächst ab Schicht 1 (z = 0.2 mm) vom Bett auf | Engine-Schicht über der Nase enthält Überhang-/Brückenbahnen |
| Brücken (an zwei Seiten aufliegend) | 238 mm²: z = 17 mm, Spannweite 11 mm (zwei Auflager); z = 14 mm, Spannweite 12 mm (zwei Auflager); z = 10 mm, Spannweite 10 mm (4 Auflager) | „Bridge“ an jeder dieser Höhen (Tabelle unten) | dito | Höhen stimmen schichtweise überein; die Engine-Bahnen sind nicht örtlich zugeordnet |
| Dünne Wände (Linienbreite aus Profil) | 0.4 mm (unter einer Linie) | – | – | Steg 0,4 mm < Außenwand-Linienbreite 0,42 mm; Engine-Verhalten siehe Bahnarten „Gap infill“ |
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
- **Brücken:** Die Schnellprüfung erkennt Unterseiten, die an zwei nicht benachbarten Kanten auf Material liegen, als
  Brücke mit Spannweite und zählt sie nicht als Überhang. Die Engine weist an genau diesen Höhen „Bridge“ aus. Die
  Engine-Bahnen sind dabei nur schichtweise, nicht örtlich zugeordnet.
- **Ausleger:** Die Unterseite des Auslegers liegt zwischen Säule und Nase; beide Seiten tragen. Prognose und Engine
  behandeln sie deshalb übereinstimmend als Brücke (Spannweite 11 mm). Die Nase selbst beginnt frei (Insel) und ist der
  einzige echte Überhang.
- **Dünne Wände:** Gemessen wird gegen die Außenwand-Linienbreite des gewählten Profils. Ohne Profil bleibt die Prüfung
  ausdrücklich „ungeprüft“. Ob die Engine eine zu dünne Wand weglässt oder als Lückenfüllung druckt, entscheidet die
  Engine. Die Bahnart „Gap infill“ taucht in ihrer Ausgabe auf.
- **Inseln:** KOMBA Factory erkennt sie geometrisch exakt; die Engine meldet sie in der Kommandozeile nicht eigens.
- **Oberfläche:** Ein Sichtvergleich in der Bambu-Studio-Oberfläche wurde nicht automatisiert; verglichen wird die Ausgabe
  derselben Engine-Version über die Kommandozeile.
