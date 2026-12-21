# Herkunft der Maßtabellen

Die sieben CSV-Dateien stammen aus [bd_warehouse, Commit 27da3e2a](https://github.com/gumyr/bd_warehouse/tree/27da3e2a1c9377f7731a4931f0e45a2f0751b9ed/src/bd_warehouse/data) von Gumyr und Mitwirkenden. Es gilt die mitgelieferte [Apache License 2.0](LICENSE). Die Dateien wurden aus dem Verzeichnis data übernommen. Im Dateinamen entfällt jeweils die Endung `_parameters` vor `.csv`. Die Maßdaten sind unverändert.

KOMBA erzeugt daraus eigene, vereinfachte Geometrien für die Einbauprüfung. Die Spaltenüberschriften in den Originaltabellen bezeichnen Maßreihen. Verbindliche Fertigungsmaße, Passungen und Materialeigenschaften müssen mit den Daten des tatsächlich verwendeten Bauteils abgeglichen werden.

| Tabelle | Verwendung |
|---|---|
| single_row_deep_groove_ball_bearing | Innenmaß, Außenmaß und Breite von 31 Kugellagern |
| single_row_cylindrical_roller_bearing | Entsprechende Einbaumaße von 9 Rollenlagern |
| plain_washer | 75 Scheiben in vier Reihen |
| hex_nut | 67 Muttern in drei Reihen |
| socket_head_cap | 20 metrische Schraubengrößen mit einstellbarer Länge |
| heatset_nut | 145 Ausführungen von Gewindeeinsätzen |
| o-ring | 349 Ringgrößen nach Innendurchmesser und Schnurstärke |

Die Gewindemodelle verwenden Nenndurchmesser. Beim Gewindeeinsatz wird der äußere Hülldurchmesser nicht als Bohrmaß verwendet. Die Lager sind ringförmige Hüllkörper ohne Wälzkörper. Die O-Ringe sind im unbelasteten Zustand mit polygonalem Schnurquerschnitt dargestellt.
