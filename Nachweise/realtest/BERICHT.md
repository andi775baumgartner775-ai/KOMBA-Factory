# Realtest: einfaches Bauteil mit und ohne KOMBA Factory (2026-12-20)

**Frage:** Baut Claude ein einfaches Bauteil über die App (cad-cli/cad-mcp) effizienter und besser als mit
einem reinen build123d-Skript?

## Bauteil und Sollwerte (vorher festgelegt)

L-Wandwinkel: Grundplatte B × 30 × 4 mm, Steg 4 mm bei 30 mm Höhe, Innenrundung r = 3 mm. Je zwei
Durchgangsbohrungen Ø 4,5 mm in Grundplatte (x = B/4 und 3B/4, y = 17) und Steg (x = B/4 und 3B/4, z = 19).
Parametrisch mit B = 40 und B = 60.

- Volumen B = 40: **8782,79 mm³** (analytisch: 4800 + 4160 + 77,26 − 254,47)
- Volumen B = 60: **13 301,41 mm³**
- Hüllquader 40 × 30 × 30 mm. Bohrungen an Sollposition, geprüft mit Punkttests (Loch frei, Rand massiv).

## Ergebnis

| | A: reines build123d | B: App, erster Lauf | B2: App mit Formeltext (nach Verbesserung) |
|---|---|---|---|
| Wanduhrzeit bis zum geprüften Ergebnis | ≈ 40 s | ≈ 127 s | ≈ 24 s bis zum geprüften Vorschlag |
| Fehlversuche | 0 | 1 Schemafehler (Formeltext nicht erlaubt), 1 eigener Shellfehler | 0 |
| Volumen B = 40 / 60 | 8782,788 / 13 301,416 ✓ | 8782,788 / 13 301,416 ✓ | 8782,788 ✓ |
| Bohrungen an Sollposition | ✓ (Punkttest) | ✓ (Punkttest, unabhängig) | – (gleiche Befehle) |
| Sichtprüfung | keine | 4 Ansichten als Bild | möglich |
| Prüfbericht / Druck-Schnellprüfung | keiner | Prüfbericht; Schnellprüfung zunächst **nicht** für Vorschläge | Auflage 1168,2 mm² ✓ |
| Ergebnis | Skript + STL | parametrisches Projekt mit benannten Parametern, Zeitachse, Undo, als Vorschlag zur Annahme | wie B |

Geometrisch sind die Ergebnisse identisch und erfüllen alle Sollwerte.

## Bewertung (ehrlich)

- **Schneller war zunächst das reine Skript.** Für ein Teil dieser Größe ist build123d-Code für mich der
  kürzeste Weg. Lauf B verlor Zeit an der Ausdrucksschreibweise: Formeln mussten als JSON-Bäume
  (`{"div":[{"ref":"breite"},4]}`) geschrieben werden.
- **Besser im Ergebnis ist die App.** Das Teil ist ein bearbeitbares Projekt. Der Mensch sieht die benannten
  Parameter (Breite, Stärke, Bohrung …), kann sie in der Oberfläche ändern und entscheidet per Annahme. Die
  Prüfung ist breiter: Aufbau je Schritt, Bild, Prüfbericht, Arbeitskopie mit B = 60, Auflage. Beim Skript
  hätte ich jede dieser Prüfungen selbst schreiben müssen. Für die Bohrlage habe ich das getan, und dabei war
  die naheliegende Prüfung über Flächenmitten sogar irreführend.
- **Nach zwei Verbesserungen aus diesem Test ist die App auch schneller:** Lauf B2 brauchte 24 s, ohne
  Fehlversuch, mit geprüftem Vorschlag.

## Aus dem Test entstandene Verbesserungen

1. **Formeltext in Befehlen:** `"3*breite/4"` wird sicher in den Ausdrucksbaum übersetzt. Erlaubt sind nur
   Zahlen, Parameter-IDs, `+ - * /` und Klammern; Python-`ast` wird nur gelesen, nie ausgeführt. Gespeichert
   wird weiter der Baum, das Dateiformat bleibt unverändert.
2. **`schnellpruefung` mit `proposal`:** Agenten können die Druckbarkeit eines Vorschlags vor der Annahme
   prüfen (`GET /api/printcheck?proposal=…`).

Tests: `tests/test_mcp.py::test_formula_text_in_commands_and_printcheck_on_proposal`.

## Grenzen des Tests

- Ein einzelnes, einfaches Teil. Bei Baugruppen, Bewegung, Druckprofilen und Änderungen durch Menschen
  dürfte der Vorteil der App größer sein, das ist hier aber nicht gemessen.
- Lauf B profitierte von der Bauteilkenntnis aus Lauf A (Lerneffekt). B2 wiederholt B mit denselben
  Befehlen und misst daher nur die Schnittstellenreibung.
- Überhang und Bauraum blieben ungeprüft, weil kein Druckprofil gewählt war. Die Profilwahl ist bewusst
  Sache des Menschen.

Dateien: `lauf-a-winkel.py`, `lauf-b-vorschlag.json`, `lauf-b-ansicht.png`.
