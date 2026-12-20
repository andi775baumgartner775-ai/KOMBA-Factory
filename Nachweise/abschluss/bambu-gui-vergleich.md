# E-11 · Prüfkörper: KOMBA-Factory-Slicing (Bambu-CLI) gegen Bambu-Studio-Oberfläche

Datum 2026-12-20. Bambu Studio 02.09.01.70. Gleiche STL (`teil_00.stl` aus dem Slice-Auftrag `8a54c239caaaec9d`,
Teil „koerper“; Teil „zu_gross“ ist in KOMBA Factory begründet ausgeschlossen: 300 × 10 mm > Bauraum 256 × 256 mm).

In der Oberfläche wurden von Hand gewählt:
- Drucker „Bambu Lab X2D“, 0,4-mm-Düse
- Prozess „0.20mm Standard @BBL X2D“
- Filament 1 „Bambu PLA Basic“

Danach wurde „Druckplatte slicen“ geklickt. Es wurde nicht gedruckt und nichts an den Drucker gesendet.
Bildschirmfoto: `bambu-gui-pruefkoerper.jpg`.

| Größe | KOMBA Factory (Bambu-CLI) | Bambu-Studio-Oberfläche | Abweichung |
|---|---|---|---|
| Schichten | 100 | 100 (Regler 1 … 100) | 0 |
| Höhe | 20,0 mm | 20,00 mm | 0 |
| Filament | 3067 mm | 3,04 m | −0,9 % |
| Gewicht | 9,30 g | 9,21 g | −1,0 % |
| Zeit | 18 min 36 s (Modell 18 min 16 s) | 23 min 19 s „Gesamtzeit“ | +4 min 43 s |
| Hinweis Inseln/schwebende Bereiche | Schnellprüfung meldet Insel (Teil der Vorlage) | „Objekt hat schwebende Regionen …“ | gleiche Aussage |

**Bewertung**

- Schichtzahl, Höhe und Material stimmen überein. Die Materialabweichung liegt unter 1 %.
- Ursache der Zeitdifferenz: Die Oberfläche hatte die Druckplatte „Bambu Smooth PEI Plate“ gesetzt, der
  CLI-Lauf „Cool Plate“ (`curr_bed_type` im G-Code-Kopf). Damit unterscheiden sich Bett- bzw. Erstschicht-
  Temperaturen und die Startsequenz. Die Gesamtzeit der Oberfläche enthält außerdem ihre eigene
  Vorbereitungsschätzung.
- Nicht weiter isoliert ist, wie viel jeder dieser Gründe beiträgt.
- KOMBA Factory zeigt die Zeit deshalb mit Herkunft „Engine (Bambu Studio Schätzung)“ und Profil-Fingerabdruck.
  Die Zeit ist eine Schätzung, kein Messwert.
