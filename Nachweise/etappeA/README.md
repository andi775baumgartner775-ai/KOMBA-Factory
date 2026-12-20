# Nachweise Etappe A · Skizzen (2026-12-20)

| Datei | Inhalt |
|---|---|
| `pytest.txt` | Gesamtsuite: 97 bestanden, 2 übersprungen (Symlink-Recht; echter Geisto-Lauf ohne LM Studio) |
| `e2e-volllauf.txt` | Browser-Volllauf (Chrome, SwiftShader): 14/15, B-UI ohne lokales Modell übersprungen |
| `skizze-widerspruch.png` | Widersprüchliche Skizze: Status rot, beteiligte Bedingungen (Maße zuerst), Übernehmen gesperrt |
| `skizze-bestimmt.png` | Vollständig bestimmtes Rechteck mit Loch, Breite an Parameter `breite` gebunden, Profil eingefärbt |
| `skizze-ring.png` | Ring aus Rotation einer Rechteckskizze um eine Hilfslinie, daneben die Platte aus der Extrusion |

Rechnerische Belege (R) in `tests/test_sketch.py`: exakte Volumina für Extrusion mit Loch (Breite 40 und 60),
Langloch aus Bögen und Tangenten, Skizze auf Fläche mit Tasche (Höhe 10 und 16), Rotation 360° und 90°.

Nebenbefund beim Volllauf: Die Druckprofil-Auswahl verlor bei schneller Folgeauswahl den eben gewählten
Prozess (Wettlauf zwischen Speichern und Neuladen). Behoben in `ui/src/components/Print.tsx`
(Speichern nacheinander, Folgeauswahl baut auf der letzten Wahl auf); E-UI danach 3× einzeln und im
Volllauf grün.
