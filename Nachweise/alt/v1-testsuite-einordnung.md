# v1-Testsuite (Ausgangsstand 1204776) unverändert gegen den heutigen Code

Lauf: Tests und Beispiele aus Commit `1204776` in einen eigenen Ordner gezogen, mit dem heutigen Paket `cadwb` ausgeführt
(Ausgabe: `v1-testsuite-gegen-heute.txt`). Ergebnis: **57 bestanden, 1 übersprungen (Symlink-Recht), 7 abweichend**.

Alle 7 Abweichungen sind gewollte Textänderungen oder Ergänzungen – kein Fehlercode, Exitcode, Befehl, Grenzwert oder
Geometrieergebnis hat sich geändert (siehe auch `tests/test_v1_vertrag.py`):

| v1-Test | Ursache | Art |
|---|---|---|
| `test_examples_are_valid_and_match_templates` | Beispielbeschriftungen „Gehaeuse“ → „Gehäuse“; Beschriftungen gehen in die Revision ein, Geometrie identisch | Text (Umlaute) |
| `test_windows_path_length_guard` | Hinweis „kuerzeren Ort“ → „kürzeren Ort“, Code `INVALID_PATH` gleich | Text (Umlaute) |
| `test_path_length_uses_real_names_and_suffix` | wie oben | Text (Umlaute) |
| `test_os_errors_are_classified` | wie oben | Text (Umlaute) |
| `test_create_project_too_long_path_windows` | wie oben | Text (Umlaute) |
| `test_changes_token_for_live_ui` | Änderungstoken hat zusätzlich `tasks` und `print` (Aufgaben-/Druckstatus der Kopfzeile), alle v1-Felder gleich | Ergänzung |
| `test_launcher_and_cli_roundtrip` | Meldung „bereits geoeffnet“ → „bereits geöffnet“, Exitcode 0 gleich | Text (Umlaute) |

v1-Modelldateien mit den alten Beschriftungen öffnen und bauen unverändert (Beschriftungen sind freier Text).
