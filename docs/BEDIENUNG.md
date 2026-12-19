# Bedienung · CAD Workbench 0.1

## Arbeitsfläche

| Bereich | Inhalt |
|---|---|
| oben | Neu, Öffnen, Rückgängig, Wiederholen, Werkzeuge (Quader, Zylinder, Extrusion, Bohrung, Fase, Rundung, Messen, Pin, Schnitt), Prüfen, Export, Spiel testen, Ansicht Montage-/Drucklage, Befehle |
| links | Bauteilbaum (Sichtbarkeit ●, Isolieren ◉), Parameter (Favoriten ★ / Alle, ＋ anlegen), Vorschläge von Agenten |
| Mitte | 3D-Modell mit Achsenanzeige und Ansichtsknöpfen |
| rechts | nur Eigenschaften der aktuellen Auswahl (Teil, Feature, Fläche/Kante/Ecke, Parameter, Pin) |
| unten | Feature-Leiste (Timeline) des gewählten Teils, aufklappbarer Prüfbericht, Statuszeile mit Revision |

Es gibt kein Chatfenster. Agenten arbeiten außerhalb der App über `cad-cli`.

## Maus und Tastatur

| Eingabe | Aktion |
|---|---|
| Mittlere Maustaste ziehen | Verschieben |
| Umschalt + mittlere Maustaste | Orbit um den Trefferpunkt (sonst um den zuletzt sinnvollen Mittelpunkt) |
| Mausrad | Zoom zum Cursor |
| Doppelklick mittlere Maustaste | Alles einpassen |
| Linksklick | Ecke (8 px) vor Kante (6 px) vor Fläche auswählen; verdeckte Elemente werden nicht gewählt |
| Rechtsklick | Kontextmenü |
| S | durchsuchbare Befehlsliste |
| E, F, C, M | Extrusion, Rundung, Fase, Verschieben |
| I, P, V | Messen, Pin setzen, Sichtbarkeit des gewählten Teils |
| 1 – 6, 0 | Vorne, hinten, links, rechts, oben, unten, Isometrie |
| Strg+Z, Strg+Y, Esc | Rückgängig, wiederholen, Vorgang abbrechen |

In Eingabefeldern sind Buchstabenkürzel abgeschaltet. Zahlen dürfen mit Komma oder Punkt eingegeben
werden (`1,6` = `1.6`); gespeichert werden Zahlen.

## Konstruieren ohne KI

- **Quader / Zylinder:** als neues Teil oder als Hinzufügen/Abziehen an einem bestehenden Teil. Maße
  können Zahlen oder Parameter sein (Feldsymbol „verknüpfen“).
- **Extrusion (E):** Rechteck- oder Kreisprofil auf XY/XZ/YZ mit Versatz und Tiefe; erzeugt einen
  Quader- bzw. Zylinderschritt. Nach Auswahl einer ebenen Fläche ist die Ebene vorbelegt.
- **Bohrung:** Fläche anklicken → „Bohrung“. Durchmesser, Position, Richtung, durchgehend oder Tiefe.
- **Fase (C) / Rundung (F):** Kante anklicken. Der Dialog zeigt den daraus erzeugten Selektor
  (z. B. „parallel X, Y = Minimum, Z = Maximum“). Gespeichert wird der Selektor, nicht eine
  Kantennummer. Passt der Selektor nach einer Maßänderung nicht mehr eindeutig, hält der Rebuild mit
  `REFERENCE_UNRESOLVED` an und nennt die Kandidaten – es wird nichts still ersetzt.
- **Verschieben (M):** Position eines Features oder Montagelage eines Teils. Drucklage bleibt getrennt.
- **Timeline:** Schritt anklicken → Eigenschaften rechts bearbeiten oder löschen.
- **Parameter:** Wert eingeben; während des Tippens erscheint nach ca. 150 ms eine Vorschau, Enter
  übernimmt. Bei verknüpften Maßen nennt die Eigenschaftenleiste alle betroffenen Teile.
  Abgeleitete Werte (z. B. `inner_w`) sind nur lesbar.

Jede Übernahme erzeugt eine neue Revision. Rückgängig/Wiederholen arbeitet in ganzen Stapeln
(ein Agentenvorschlag mit mehreren Befehlen = ein Schritt).

## Prüfen, Messen, Schnitt

- **Messen (I):** zwei Elemente anklicken. Punktabstand gefangener Ecken, Abstand paralleler Ebenen,
  Durchmesser kreisförmiger Kanten und kleinster Abstand werden im CAD-Kern bestimmt und mit „(Kernel)“
  gekennzeichnet. Freie Treffer auf dem Netz sind mit „ca.“ markiert.
- **Schnitt:** X/Y/Z, Versatz per Schieber, Blickseite umkehrbar. Auswahl ignoriert weggeschnittene Teile.
- **Isolieren:** ◉ im Baum zeigt nur dieses Teil; zweiter Klick stellt die vorherige Sichtbarkeit her.
- **Prüfbericht:** Status `pass`, `warn`, `fail`, `unknown` (= ungeprüft) oder `error` mit Verfahren,
  Messwert, Grenzwert und Abhilfe. Auch bestandene Prüfungen nennen ihren Messwert (z. B. „1 gültiges
  Solid, 80,00 x 50,00 x 3,00 mm, Volumen 11962,30 mm3“). Nach einer Änderung als veraltet markiert, bis der neue Bericht da ist.
  - Körper: gültig, ein Solid, endlich, Volumen > 0.
  - Kollision in Montagelage: Bounding-Box-Vorauswahl, dann gemeinsames Volumen (OCCT); ab 0,001 mm³
    `fail`, darunter `warn`. Reine Berührung ist keine Kollision. Keine Aussage über Montagebewegung.
  - FDM: nur Parameter der Art `wall` gegen die eingestellte Mindestwand. Keine lokale Wanddickenanalyse.
  - Druckbett: gedrehte Bounding-Box jeder Drucklage gegen den eingetragenen Druckraum
    (`S` → „Druckraum und Mindestwand“). Ohne Eintrag `unknown`.

## Agentenvorschläge prüfen

1. Agent legt mit `cad-cli propose` einen Vorschlag an; er erscheint links unter „Vorschläge“.
2. Anklicken zeigt Zusammenfassung, geänderte Parameter (inkl. abgeleiteter), Außenmaße, Volumendifferenz,
   neue Warnungen, unveränderte Sperren. Geänderte Teile sind hervorgehoben.
3. **Vorher/Nachher** schaltet mit identischer Kamera um.
4. **Übernehmen** oder **Verwerfen**. Hat sich das Modell seit dem Vorschlag geändert, scheitert die
   Übernahme mit `REVISION_CONFLICT`; Ihre Änderung bleibt erhalten.

**Pins:** `P`, Stelle anklicken, Text eingeben (z. B. „Spiel auf 0,25 mm pro Seite erhöhen“).
Pins stehen in `annotations.json` (eigene Revision, kein Rebuild) und erscheinen in `cad-cli context`.
Liegt der Pin nach einer Änderung nicht mehr auf dem Teil, wird er als „veraltet“ markiert.
„Auftrag kopieren“ am Pin legt einen Text für Claude/Codex in die Zwischenablage.

## Druckvorbereitung

- **Export:** Teile wählen, STL (je Druckteil, binär, in Drucklage auf Z = 0) und STEP-Baugruppe in
  Montagelage, optional STEP je Teil. Ziel `exports/<revision>/`; existiert der Ordner, wird
  `-2`, `-3` … angehängt – nie überschrieben. `manifest.json` enthält Revision, exportierte und
  ausgeschlossene Teile (Referenzkörper), Transformationen, Ausdehnungen, Tessellierung (0,05 mm / 0,15 rad)
  und Prüfergebnisse. Montagekonflikte und ungeprüfte Kriterien werden vorher angezeigt und müssen
  bestätigt werden; ungültige Geometrie wird nie exportiert. „Exportordner öffnen“ zeigt den Ordner im Explorer.
- **Referenzkörper:** Rolle eines Teils auf „Referenzkörper“ setzen. Bleibt in Prüfungen, fehlt im Export.
  Ausblenden eines Druckteils ändert nur die Ansicht; es wird trotzdem exportiert.
- **Spiel testen:** erzeugt in `exports/testfit/` (bzw. `testfit-2`, … bei Wiederholung) fünf STL: Steckstück 10 × 6 × 5 mm und vier
  offene Ringe (2 mm Wand, 4 mm hoch) mit 0,15 / 0,20 / 0,25 / 0,30 mm Spiel pro Seite. Die Tabelle
  zeigt die im Kern nachgemessenen Innenmaße. Das Modell bleibt unverändert.
- **Drucknotizen:** Testwert, Drucker, Düse, Material, Schichthöhe und Ergebnis zur aktuellen Revision
  notieren. Ein bewährtes Spiel wird nur übernommen, wenn Sie den Parameter selbst ändern.
- **Als Variante speichern:** kopiert das gültige Modell in einen neuen Nachbarordner. Quelle bleibt
  unberührt, ein bestehender Zielordner wird nie überschrieben.

Profil, Plattenanordnung, Support und Druckstart bleiben im Slicer (Bambu Studio, OrcaSlicer).
Eine erfolgreiche Softwareprüfung ist kein Nachweis einer physischen Passung.

## Agenten (Claude Code, Codex)

Im Projektordner:

```
cad-cli --json context                     # Revision, Teile, Parameter, offene Pins, letzte Fehler
cad-cli --json schema                      # strikte Schemas und Beispiele
cad-cli --json inspect --part lid          # Details eines Teils
cad-cli --json check [--proposal <id>]     # Prüfbericht (Exitcode 5 bei blockierenden Verletzungen)
cad-cli --json propose --file change.json  # Vorschlag anlegen, nichts wird angenommen
cad-cli --json diff --proposal <id>        # Vergleich
cad-cli --json proposals                   # Liste
cad-cli --json export --format stl --part case
cad-cli --json testfit
cad-cli --json init --template enclosure "<neuer Ordner>"
```

Antwort immer `{ok, revision, data, warnings, errors}`; mit `--json` steht genau ein JSON-Dokument auf
stdout, Meldungen auf stderr. Exitcodes: 0 ok, 2 Eingabe, 3 Konflikt, 4 Geometrie, 5 Prüfung, 6 Laufzeit.
Agenten können keine Vorschläge annehmen und keine Grenzen, Sperren, Anforderungen, Prüfungen,
Einstellungen oder Pfade ändern (`FORBIDDEN_FOR_AGENT`). Beispiel: `examples/agent-task/`.
