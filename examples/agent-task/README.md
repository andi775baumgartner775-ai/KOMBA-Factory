# Beispiel-Agentenauftrag (ohne KI-Aufruf nachspielbar)

Ausgangslage: Projekt aus `examples/enclosure` (Revision `rabf0f871b0359af7`).
Andreas setzt in der App einen Pin auf den Deckel: „Spiel auf 0,25 mm pro Seite erhoehen“.

Ein Agent (Claude Code oder Codex) arbeitet nur mit der CLI im Projektordner:

```
cad-cli --json context                       # Revision, Parameter, offene Pins
cad-cli --json schema                        # erlaubte Befehle
cad-cli --json propose --file change.json    # legt proposals/<id>.json an, Modell bleibt unveraendert
cad-cli --json diff --proposal <id>          # Rand aussen 75,6 -> 75,5 mm, Aussenmasse unveraendert
cad-cli --json check --proposal <id>         # Pruefbericht des Vorschlags
```

`change.json` in diesem Ordner ist genau die Datei, die ein Agent schreiben wuerde.
Annehmen oder Verwerfen geht nur in der App (Bereich „Vorschlaege“).
Der Ablauf ist als Test hinterlegt: `tests/test_examples.py`.
