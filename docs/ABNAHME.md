# KOMBA Factory · Abnahmematrix

Laufende Matrix zum Masterprompt (`../MASTERPROMPT KOMBA Factory.md`). Jede Zeile ist ein atomarer Prüfpunkt.
Kein Punkt wird durch Umbenennen, Abschwächen oder Weglassen geschlossen.

**Status:** `offen` · `teil` (Teilumfang gebaut/geprüft, Rest benannt) · `bestanden` (automatisch belegt) ·
`real-offen` (Software belegt, reale Hardware/Nutzerprüfung fehlt) · `blockiert` (Ursache benannt)

**Nachweisart:** R = rechnerisch bestätigt · S = simuliert/synthetisch · G = geschätzt · M = real gemessen · U = ungeprüft

Pfade in „Nachweis“ sind relativ zum Entwicklungsordner `KOMBA Factory Entwicklung/`.

## 0 · Altbestand und Etappe 0

| ID | Akzeptanzkriterium | Status | Test | Ergebnis / Nachweis | Risiko |
|---|---|---|---|---|---|
| ALT-01 | Ausgangsstand gesichert, getrennt von aktiver Arbeitskopie | bestanden | Kopie + Git-Commit `1204776` | `../Sicherung KOMBA Factory Ausgang/`, Git-Historie auf `6135306` (GitHub) aufgesetzt | – |
| ALT-02 | Aktuelle Windows-Testbilanz Python gemessen (statt historischer 49/5/1) | bestanden | `uv run pytest -q -rs` | 64 bestanden, 1 übersprungen (Symlink-Recht fehlt) · `Nachweise/etappe0/pytest.txt` · M | Symlink-Test nur mit Entwicklermodus |
| ALT-03 | STL/Spieltest in Pfad mit Leerzeichen, ä, ü, ß identisch zu ASCII | bestanden | `test_export_and_testfit_unicode_path_match_ascii`, `test_stl_writer_matches_occt_writer` | grün unter Windows · M | – |
| ALT-04 | Junction/umgeleitetes Ziel bei Export und Spieltest abgewiesen, Ziel unverändert | bestanden | `test_junction_exports_rejected_outside_untouched`, `test_worker_guard_rejects_redirected_target` | grün, Junction real angelegt · M | – |
| ALT-05 | Zu lange Pfade → `INVALID_PATH` mit Hinweis, andere Fehler unterscheidbar | bestanden | `test_path_length_uses_real_names_and_suffix`, `test_os_errors_are_classified`, `test_create_project_too_long_path_windows` | grün · M | Langpfade am Ziel-PC aus |
| ALT-06 | Neue externe Vorschläge ohne F5 ≤ 5 s, Eingabe/Kamera/Auswahl bleiben | bestanden | e2e `LIVE` | `Nachweise/etappe0/e2e-results.json` · M (Chrome headless) | – |
| ALT-07 | Keine alte Vorschau/Fehler nach Enter/Esc, verspätete Antworten verworfen | bestanden | e2e `PREVIEW` | ebd. · M | – |
| ALT-08 | Referenzplatte 80×50×3, Volumen 12000−12π mm³ | bestanden | `test_a01_plate` | 11962,30089 mm³ · R | – |
| ALT-09 | Referenzgehäuse 2 Körper, Montagehöhe 27 mm | bestanden | `test_enclosure_reference_dims` | grün · R | – |
| ALT-10 | Alle v1-Browsertests (NAV, A02–A05, A10, A14, M4, START) unter Windows | bestanden | `PW_CHANNEL=chrome node ui/e2e/run.cjs` | 15 Tests inkl. E-UI, B-UI, A-SK: 14/15, B-UI ohne Modell übersprungen; mit Modell zuvor grün (2026-12-20) · M | headless SwiftShader, keine echte GPU |
| ALT-11 | v1-CLI-Exitcodes, Fehlertypen, Grenzen bleiben | teil | Python-Tests | unverändert gegenüber 0.1; Vertragstest gegen neue Schichten folgt (ARCH-05) | – |

## ARCH · Architektur

| ID | Akzeptanzkriterium | Status | Test | Ergebnis / Nachweis | Risiko |
|---|---|---|---|---|---|
| ARCH-01 | Rust + Tauri 2 Desktop-Rahmen, startet und zeigt das Werkstück | bestanden | Release-Build + Installer, Start | Splash → Startseite → Werkstück im Desktopfenster · `Nachweise/etappe7/desktop-werkstueck-dunkel.jpg`, `installiert-*.jpg` · M | WebView2 vom System vorausgesetzt |
| ARCH-02 | Rust beaufsichtigt CAD-Dienst: Start, Absturz → kontrollierter Neustart, Prozessbaum endet mit App | bestanden | `real_service_start_crash_and_orderly_shutdown`, `closing_job_kills_process_tree`, `restart_policy_backs_off_and_gives_up`; Installer: Hülle 3× hart beendet | Neustart mit Begrenzung (4/120 s), Job-Objekt: 0 Restprozesse · M |  |
| ARCH-03 | Rust verwaltet Sitzungen, Aufträge, Abbruch, Dateizugriff | teil | Rust-Supervisor, Python-Aufträge (Slice/Geisto mit Abbruch) | Sitzung/Aufträge/Abbruch im Python-Dienst; Rust verwaltet Prozess, Fenster, Navigation, nicht Dateizugriff | Abweichung von Vorgabe dokumentiert |
| ARCH-04 | CAD-Worker warm, Laufzeit-/Speichergrenze, letzte gültige Ansicht mit Hinweis | teil | `test_a10_worker_kill_timeout_and_rapid_changes`, `memory_limit_is_half_clamped` | Zeitlimit 30 s + Neustart; Speichergrenze per Job-Objekt (halber RAM, begrenzt) |  |
| ARCH-05 | Eine Befehlslogik für UI, CLI, MCP, KI; gemeinsamer Vertragstest | bestanden | `test_same_commands_same_result_on_all_four_paths`, `test_cli_mcp_assistant_use_existing_routes` | Gemeinsamer Vertragstest: gleiche Befehle über App, CLI/Agent, MCP und Geisto ergeben dasselbe Modell, gleiche Fehlercodes, Agentenverbote auf allen Agentenwegen |  |
| ARCH-06 | Genau ein schreibender Dienst je Projekt (CLI + Desktop parallel) | teil | `test_lock_busy`, `test_launcher_and_cli_roundtrip` | OS-Dateisperre v1 vorhanden | |
| ARCH-07 | v1-Projekte öffnen; Migration über Kopie mit Vorprüfung und Rückweg | offen | | | |
| ARCH-08 | Unbekannte neuere Formate schreibgeschützt | teil | `test_higher_schema_version_read_only` | v1 vorhanden | |
| ARCH-09 | SQLite für Bibliotheksindex/Suche | bestanden | `test_start_data_searchable_with_source_license_and_status` | Bibliothek, Bestand und Messreihen in SQLite im Zustandsordner |  |
| ARCH-10 | Komponenten- und Profilstände projektbezogen gespeichert | bestanden | `test_component_state_is_stored_in_project_and_survives_library_update`, `test_real_slice_support_rotation_profile_and_staleness` | Komponente: Eintrag, Version, Variante, Messwerte und Werte als Parameter im Projekt; Bibliotheksupdate ändert Projekt nicht. Druckprofilwahl in fertigung.json, Fingerabdruck am Slice-Ergebnis |  |
| ARCH-11 | Analysen tragen Revision, Instanz, Drucktransformation, Profil-Fingerabdruck, Engineversion | teil | `test_real_slice_support_rotation_profile_and_staleness` | Slice-Ergebnis trägt Revision, Teile/Drucklage, Profil-Fingerabdruck, Engineversion; Schnellprüfung trägt Revision | Instanzen fehlen (keine Baugruppen) |
| ARCH-12 | Abhängige Ergebnisse sofort veraltet, späte Antworten verworfen, nur Betroffenes neu | teil | ebd., `test_cancel_and_supersede` | Slice veraltet sofort bei Revisions-/Profiländerung, späte Ergebnisse per Generationszähler verworfen; Neuberechnung nur auf Anforderung |  |
| ARCH-13 | Notiz löst kein Slicing aus; Düsenwechsel entwertet Slice, nicht Konstruktion | bestanden | `test_real_slice_support_rotation_profile_and_staleness` | Notiz hält Slice aktuell; Düse 0,6 mit unpassendem Prozess → PROFILE_INVALID, Konstruktion unverändert · M |  |
| ARCH-14 | Getrennte Revisionen Modell / Anmerkungen / Fertigung | bestanden | `fertigung.json` getrennt von model.json/Anmerkungen | Fertigungseinstellungen eigene Datei mit Fingerabdrücken; Änderung ändert Modellrevision nicht · M |  |
| ARCH-15 | Keine offenen Netzwerkschnittstellen, projektgebundene Rechte | teil | `test_host_and_origin_checks`, `test_cli_token_cannot_accept_or_commit` | 127.0.0.1 + Token | |
| ARCH-16 | Keine Skripte/Shell aus Modellen, Profilen, Bibliotheken, KI | teil | `test_profile_inheritance_and_script_guard`, `test_3mf_reader_rejects_entities` | Profile mit post_process abgewiesen; Geisto ohne Code-/Shell-Werkzeug; 3MF ohne DOCTYPE/ENTITY | Bibliotheken fehlen |
| ARCH-17 | Importprüfung Größe, Pfade, Archive, Links, Junctions, reservierte Namen, Unicode | bestanden | v1-Pfadtests, `test_service_import_library_and_bom`, `test_probe_known_geometry_scaling_hints_and_damaged_sources` | Importe: Größe (64 MB, Dreiecke, entpackt), nur imports/, keine Links, Zip-Pfade, Entities, reservierte Namen, kein Überschreiben |  |
| ARCH-18 | Wiederherstellung nach Stromausfall, voller Platte, Workerabsturz, unterbrochener Migration | teil | `test_corrupt_file_restore`, `test_a10_write_failure_keeps_last_state` | Migration fehlt | |

## A · Konstruieren von Hand

| ID | Akzeptanzkriterium | Status | Test | Ergebnis / Nachweis | Risiko |
|---|---|---|---|---|---|
| A-01 | Alle v1-Funktionen und Beispiele erhalten | teil | ALT-02, ALT-10 | grün | |
| A-02 | Skizze auf Ebene: Linie, Bogen, Kreis, Rechteck, Konstruktionsgeometrie | bestanden | `tests/test_sketch.py`, e2e `A-SK` | XY/XZ/YZ mit Versatz; Linie (Kette), Rechteck, Kreis, Bogen, Punkt, Hilfsgeometrie (gestrichelt, nicht profilbildend); Langloch aus Bögen + Tangenten: Volumen exakt · R | |
| A-03 | Skizze auf Fläche, Projektion, Fangpunkte | teil | `test_sketch_on_face_is_associative_and_cut_works`, `test_service_sketch_endpoints`, e2e `A-SK` | Skizze auf ebener Fläche (Normale ±X/Y/Z, min/max/Wert) folgt Höhenänderung; Fangen an End-/Mittel-/Zentrumspunkten, Ursprung, Raster, Körperecken mit automatischer Deckungsgleich-/Mittelpunktbedingung · R | Körperkanten werden nur als Schnappschuss angezeigt und gefangen, nicht assoziativ in die Skizze projiziert; schräge Flächen nicht unterstützt |
| A-04 | Maße und geometrische Bedingungen, Löser | bestanden | `test_all_constraint_types_hold_after_solve`, `test_signed_dimensions_keep_side`, e2e `A-SK` | 12 geometrische + 8 Maßbedingungen; gedämpfter Gauß-Newton, Restfehler < 1e-8; Maße an Parameter bindbar (Breite 40 → 60 folgt, Volumen exakt) · R | Große Skizzen (> 500 Elemente) gesperrt |
| A-05 | Freiheitsgrade, Über-/Unterbestimmung, konkurrierende Bedingungen sichtbar | bestanden | `test_underdetermined_reports_dof_and_free_elements`, `test_conflicting_constraints_named_dimensions_first`, e2e `A-SK` | Freiheitsgrade per Rang; freie Elemente violett, Konflikte rot, redundante orange; Liste zum Entfernen; Übernehmen bei Widerspruch gesperrt, Build meldet `SKETCH_CONFLICT` mit IDs · R | Bei Widerspruch werden alle beteiligten Bedingungen genannt (Maße zuerst), nicht nur eine minimale Teilmenge |
| A-06 | Beispiele unter-, voll-, überbestimmt geprüft | bestanden | `tests/test_sketch.py` (4 Zustände), e2e `A-SK` | Rechteck: 4 FG frei → bestimmt (exakt 0/0–40/20) → überbestimmt (redundant `w2`) → widersprüchlich (`w`, `w2` zuerst) · R | |
| A-07 | Features Quader, Zylinder, Extrusion (Skizze), Rotation, Sweep, Loft | bestanden | `tests/test_features.py` (Sweep, Loft), `tests/test_sketch.py`, e2e `A-SK`, `A-FEAT` | Quader, Zylinder, Extrusion und Rotation aus Skizze, Sweep (Kreis entlang Linie–Bogen–Linie), Loft (regelflächig und glatt, auch als Abzug) mit exakten Volumina · R | Sweep-Profil muss vom Nutzer senkrecht zum Pfadanfang gelegt werden (klare Fehlermeldung sonst) |
| A-08 | Wandung (Shell), boolesche Operationen | bestanden | `test_shell_open_top_inside_and_outside`, `test_shell_errors_and_parameter`, e2e `A-FEAT` | Wandung nach innen/außen, offene Flächen per Richtung oder gewählter Fläche, geschlossener Hohlkörper, Wandstärke als Parameter; boolesche Vereinigung/Abzug für alle Körperarten · R |  |
| A-09 | Bohrung mit Senkung | bestanden | `test_counterbore_and_countersink_exact`, `test_sink_errors`, e2e `A-FEAT` | Senkbohrung und Kegelsenkung (Winkel 30–150°), durchgehend und als Sackloch in jeder Achsrichtung; unmögliche Maße mit Ursache abgewiesen · R |  |
| A-10 | Fase/Rundung inkl. geeigneter gekrümmter Kanten | bestanden | `test_fillet_and_chamfer_on_circular_edge`, `test_circle_edge_of_hole_selected_from_viewer_and_ambiguity` | Fase/Rundung an geraden und Kreiskanten (Vollkreis/Bogen, Achse parallel X/Y/Z), Auswahl im Viewer erzeugt dauerhaften Selektor mit Mittelpunkt und Radius; Mehrdeutigkeit blockiert · R (Guldin) | Freiformkanten (Splines) nicht auswählbar |
| A-11 | Spiegeln und Muster | bestanden | `test_linear_pattern_two_directions`, `test_circular_pattern_full_and_partial`, `test_pattern_of_sketch_cut_and_count_parameter`, `test_mirror_body_and_features`, e2e `A-FEAT` | Lineares Muster (1–2 Richtungen), Kreismuster (voll/Teilwinkel), Anzahl als Parameter; Spiegeln des ganzen Körpers oder einzelner Schritte; Abhängigkeiten beim Löschen geschützt · R |  |
| A-12 | Ziehgriffe + numerische Eingabe mit Live-Vorschau, Esc, Undo | teil | v1 Zahleneingabe mit Vorschau | Ziehgriffe fehlen | |
| A-13 | Fehlgeschlagenes Feature zeigt betroffene Geometrie, letzter gültiger Zustand bleibt | bestanden | `test_failed_step_returns_state_before_failure`, `test_a06_errors_leave_file_intact`, e2e `A-FEAT` | Fehlgeschlagener Schritt: Zustand unmittelbar davor wird rot im Viewer gezeigt, Banner nennt Teil, Schritt, Code und Ursache, Klick wählt den Schritt; neue Geometriefehler werden beim Speichern abgelehnt, letzter gültiger Stand bleibt · R |  |
| A-14 | Parameter mit Einheiten, Formeln, Favoriten, Sperren, Grenzen, Zyklen, Abhängigkeiten | bestanden | v1-Parametertests, e2e A-UI, `test_mcp_components_dependencies_variants` (Abhängigkeiten) | Parameterart mit Einheit (Länge/Wand/Spiel mm, Winkel °, Anzahl, Faktor); Eingabe mit Einheit (cm, m, in, µm, rad) wird umgerechnet, falsche Einheit abgewiesen; Formeln, Favoriten, Sperren, Grenzen, Zyklenprüfung, Abhängigkeiten | Intern immer mm/°; keine Zoll-Anzeige |
| A-15 | Stabile semantische Referenzen, Neuzuordnung bei Verlust/Teilung/Mehrdeutigkeit | bestanden | `test_m0_edge_selection_survives_width_change`, `test_reference_candidates_offer_unique_selectors_without_auto_replace`, e2e A-24 | Semantische Selektoren (min/max/Koordinate); bei Verlust/Mehrdeutigkeit klarer Fehler ohne Ersatz, Änderung nicht übernommen; „Bezug neu zuordnen“: Kandidaten (Kanten/Flächen) am geänderten Körper, Markierung, Änderung + Neuzuordnung als ein Undo-Schritt | Teilung einer Fläche wird wie Verlust behandelt (bewusste Neuwahl) |
| A-16 | Zeitachse: Rücksprung, Unterdrücken, Bearbeiten, Neuaufbau, Verzweigungen | teil | `test_suppress_and_rollback`, `test_suppressed_pattern_source_gives_clear_error`, e2e `A-FEAT` | Unterdrücken/Aktivieren je Schritt, Rücksprung mit Markierung in der Zeitachse, Bearbeiten über Eigenschaften und Skizzeneditor, Neuaufbau bei jeder Änderung, alles undo-fähig · R | Verzweigungen innerhalb der Zeitachse fehlen (nur Varianten als eigene Datei) |
| A-17 | Versionen vergleichen, einzelne Teile mit Abhängigkeitsprüfung übernehmen | bestanden | `tests/test_versions.py` (3), e2e `A-FEAT` | Vergleich mit jedem Stand im Verlauf oder Projekt daneben (Varianten): Teile, Volumen, Parameter, Schritte; Übernahme eines Teils legt fehlende Parameter in Abhängigkeitsreihenfolge an, abweichende/gesperrte bleiben (Warnung), ein Undo-Schritt; Agenten nur Verlauf lesen und vorschlagen · R |  |
| A-18 | ≥ 30 Undo-Schritte | bestanden | `test_a11_batch_undo_redo_restart` | 30 · R | |
| A-19 | Fusion-Maus: Mitte verschieben, Umschalt+Mitte Orbit am Treffer, Rad zum Zeiger, Doppelklick einpassen | bestanden | e2e `NAV` | S (aufgezeichnete Eingaben) | Gefühl mit echter Maus offen |
| A-20 | Kürzel S, E, F, C, M, I, P, V, Ansichten; anpassbar; nicht beim Tippen | bestanden | e2e A-UI | Kürzel S, E, K, F, C, M, I, P, V im Dialog änderbar (Konflikte und Ziffern abgewiesen, Standard wiederherstellbar), gespeichert; Ansichten 1–6/0; nicht beim Tippen in Feldern |  |
| A-21 | Zahleneingabe mit Komma und Punkt | bestanden | v1 Fields | | |
| A-22 | Kontextmenü, Suchpalette, Ansichtswürfel, Messen, Schnitt, Isolieren, Explosionsansicht | bestanden | e2e `A-FEAT` (Würfel, Explosion), v1-Tests Kontextmenü/Palette/Messen/Schnitt/Isolieren | Ansichtswürfel mit 26 Richtungen (Flächen, Kanten, Ecken), Explosionsansicht 0–200 % mit Hinweis, Kontextmenü, Suchpalette, Messen, Schnitt, Isolieren · R |  |
| A-23 | SpaceMouse 6 Achsen, Empfindlichkeit, Invertierung, Totzone, Fokus, Wiederverbinden | offen | | | Gerät nicht angeschlossen erkannt |
| A-24 | **Abnahme A:** leeres Projekt → Gehäuse mit Deckel ohne KI, 80→90, Undo/Redo, speichern, öffnen, exportieren, Referenzverlust sichtbar und reparierbar | bestanden | e2e A-24 | Leeres Projekt → Parameter, Gehäuse (gebunden), Wandung, Deckel, Innenfase nur per Oberfläche; 80→90 scheitert sichtbar am Bezug, Neuzuordnung per Dialog, Undo/Redo, Export STL, Dienst beendet und neu geöffnet: gleicher Stand · `Nachweise/abnahmeA/` |  |

## B · KI als Werkzeug

| ID | Akzeptanzkriterium | Status | Test | Ergebnis / Nachweis | Risiko |
|---|---|---|---|---|---|
| B-01 | Modus Manuell ohne Modellprozess | bestanden | e2e B-UI (Weg ohne Modell), `test_assistant_step_limit_and_unreachable` | Ohne erreichbares Modell: „Modus Manuell“, alle Funktionen bedienbar, kein Modellprozess nötig · M |  |
| B-02 | Modus Assistiert: Pin, Mehrfachauswahl, Leertaste am Cursor | bestanden | e2e B-18, `test_assistant` | Pin am Deckel, Auswahl + Strg-Klick (Mehrfachauswahl `extra`), Leertaste über dem Modell öffnet Bitte an genau dieser Stelle (Teil, Fläche, lokaler Punkt, Normale); Modell erhält Bitte, Cursor, Auswahl und Pin im Kontext · `Nachweise/abnahmeB/` |  |
| B-03 | Modus Autonom in Arbeitskopie mit Zeit-/Ressourcen-/Iterationsgrenzen, Pause, Abbruch | bestanden | `test_autonomous_mode_workcopy_variants_limits_scope`, `test_autonomous_conflict_before_optimization_and_limits`, e2e B-18 | Arbeitskopie über `/api/workcopy/check` (speichert nichts), Grenzen Iterationen/Minuten/Kernelaufbauten/Varianten hart im Dienst (LIMIT_REACHED), Pause/Fortsetzen (Pausenzeit zählt nicht), Abbruch; Projekt unverändert | Zeitgrenze greift zwischen Modellaufrufen, nicht mitten in einer laufenden Antwort |
| B-04 | Geisto-Assistent und externe Agenten parallel, gleicher Projektstand | teil | e2e B-18, B-UI, test_mcp | Geisto und externer CLI/MCP-Agent arbeiten am selben Dienst und Projektstand und sehen dieselben Pins; gleichzeitige Läufe (zeitlich überlappend) nicht als Test belegt |  |
| B-05 | Echte lokale Inferenz ohne Schlüssel (LM Studio lokal vorhanden) | bestanden | `test_real_local_model_creates_valid_proposal` (3× grün), e2e B-UI | LM Studio 127.0.0.1:1234, gemma-4-12b-it-qat, 8–14 s, kein Schlüssel · `Nachweise/etappe3/` · M | Modell muss vom Nutzer geladen sein |
| B-06 | Modelle und Werkzeugfähigkeit geprüft, Inbetriebnahme dokumentiert | teil | Probe `/api/assistant?probe=1` | Modellliste (Einbettungen ausgefiltert), Erreichbarkeit; Inbetriebnahme in `docs/HANDBUCH.md`; Werkzeugfähigkeit nur am einen Modell geprüft |  |
| B-07 | Optionale lokale Spracheingabe mit sichtbarer Aufnahme und Korrektur | offen | | | |
| B-08 | cad-cli erhalten | bestanden | v1-Tests | | |
| B-09 | MCP über stdio mit Werkzeugen (Fähigkeiten, Schema, Auswahl, Pins, Anforderungen, Komponentensuche, Abhängigkeiten, Maße, Vorschau, Prüfen, Slice, Variantenvergleich, Vorschlag) | bestanden | `test_mcp_stdio_end_to_end`, `test_mcp_components_dependencies_variants` | cad-mcp stdio: Fähigkeiten, Kontext, Schema, Auswahl, Pins, Anforderungen, Teil (Maße), Komponentensuche/-eintrag, Einfüge-/Tauschplan, Abhängigkeiten, Versionen/Variantenvergleich, Prüfen/Vorschau, Schnellprüfung, Slice, Bewegung, Messreihen, Vorschlag/Vergleich |  |
| B-10 | Kurze maschinenlesbare Antworten mit Einheiten und IDs, Details auf Anfrage | bestanden | ebd. | Kurze Textantwort + structuredContent mit IDs und Einheiten |  |
| B-11 | Isolierte Sitzung, Wiederholung ohne doppelte Features, atomisches Rollback | bestanden | `test_proposal_retry_reuses_and_batch_is_atomic`, Sitzungs-ID im Lauf | Jeder Lauf hat eine Sitzungs-ID (im Vorschlagstitel); gleicher Vorschlag auf gleichem Stand wird wiederverwendet (`reused`), keine doppelten Features; Stapel mit ungültigem Befehl legt nichts an und ändert nichts |  |
| B-12 | Auftrag mit Ziel, Sperren, harten/weichen Anforderungen, Teilen, Prüfprofil | bestanden | `test_autonomous_mode_workcopy_variants_limits_scope`, e2e B-18 | Auftragsformular: Ziel, änderbare Teile, zusätzliche Sperren, harte/weiche Anforderungen, Prüfprofil schnell/voll, Grenzen; Verstöße (gesperrter Wert, Teil außerhalb, Parameter wirkt auf fremdes Teil) werden gemeldet |  |
| B-13 | Harte Grenzen vor Optimierung, Konflikt mit Alternativen, keine Erfolgsbehauptung bei Unbekanntem | bestanden | `test_autonomous_conflict_before_optimization_and_limits`, e2e B-18 | Vorprüfung vor jedem Modellaufruf: verletzte harte Anforderung nur aus gesperrten Werten, unvereinbare Grenzen, fehlende Teile/Parameter → Konflikt mit Alternativen, kein Modellaufruf; Ergebnis bewertet die App: Unbekanntes ergibt „nicht belegt“, nie „erfüllt“ |  |
| B-14 | Varianten mit unterschiedlichen Lösungsprinzipien und Vergleich | bestanden | `test_autonomous_mode_workcopy_variants_limits_scope`, e2e B-18 (`/api/variants/compare`) | Bis zu 4 Varianten mit Name und Lösungsprinzip, nebeneinander: Parameter alt→neu, Teilmaße, Auftragsbewertung, Prüfstatus; Annahme je Variante durch den Menschen | Ob die Prinzipien wirklich verschieden sind, entscheidet das Modell; die App erzwingt es nicht |
| B-15 | Vorher/Nachher synchron mit Maßdifferenzen, Teile ±, Prüfstatus, Anforderungen | teil | v1 A03/A04 | Teile ± und Anforderungen teilweise | |
| B-16 | Annahme prüft Basisrevision + content_hash, ein Undo-Schritt | bestanden | `test_proposal_tamper_detected`, A03 | | |
| B-17 | REVISION_CONFLICT: Änderungen erhalten, Neuaufbau anbieten | bestanden | `test_stale_proposal_rebuild_keeps_user_change_and_agent_rights`, e2e B-18 | REVISION_CONFLICT lässt die Änderung des Menschen stehen; Knopf „Auf aktuellem Stand neu aufbauen“ legt einen neuen Vorschlag mit gleichen Befehlen und Agentenrechten an, Annahme weiter nur durch den Menschen |  |
| B-18 | **Abnahme B:** lokaler Assistent + externer Agent am selben Pin, Mensch ändert Maß, beide Vorschläge scheitern, neuer Vorschlag annehmen + Undo | bestanden | e2e B-18 (lokales Ersatzmodell über Loopback + CLI-Agent) | Pin → Geisto (Leertaste) und externer CLI-Agent schlagen am selben Stand vor; Mensch ändert Tiefe → beide veraltet, Annahme REVISION_CONFLICT; Neuaufbau angeboten; neuer Geisto-Vorschlag angenommen, Undo zurück · Autonom: Konflikt vorab, zwei Varianten verglichen · `Nachweise/abnahmeB/` | Mit echtem Modell (gemma) nur B-UI belegt; B-18 nutzt ein geskriptetes lokales Modell |
| B-19 | Verbotene Befehle und manipulierte Vorschläge UI-unabhängig abgewiesen | bestanden | `test_agent_cannot_touch_locks_requirements_settings`, `test_settings_are_ui_only`, Geisto-Test (verbotener Befehl abgewiesen) | Agentenrolle über CLI, MCP und Geisto serverseitig begrenzt; Annahme/Einstellungen nur UI · M |  |
| B-20 | Echter Modellaufruf und echter CLI/MCP-Ablauf separat belegt | bestanden | `test_real_local_model_*`, `test_mcp_stdio_end_to_end` | Echter Modellaufruf und echter MCP-Prozess getrennt belegt · M |  |

## C · Teilewissen, Bestand, Rekonstruktion

| ID | Akzeptanzkriterium | Status | Test | Ergebnis / Nachweis | Risiko |
|---|---|---|---|---|---|
| C-01 | Lokale durchsuchbare Bibliothek (Normteile, Elektronik, Antriebe, Lager, Verbinder, Mechanismen, eigene) | bestanden | `test_start_data_searchable_with_source_license_and_status`, e2e C-LIB | SQLite-Bibliothek im Zustandsordner, Volltextsuche und Kategorien (Normteile, Elektronik, Antriebe, Lager, Verbinder, Mechanismen, eigene); Dialog Bibliothek |  |
| C-02 | Startdaten je Kategorie mit Quelle, Version, Lizenz, bestätigten/unbekannten Werten | bestanden | `test_start_data_searchable_with_source_license_and_status` | 37 Starteinträge, jeder Wert mit Status bestätigt/unbekannt und Quelle, Eintrag mit Quelle/Lizenz/Version | Startdaten bewusst klein; Werte aus Normen/Datenblättern, herstellerabhängige Werte unbekannt |
| C-03 | Befestigungsbild, Anschlüsse, Freiräume, vereinfachte Kollisionsgeometrie | bestanden | `test_inserted_parts_build_with_exact_simplified_geometry` | Benannte Schnittstellen (Lochbild, Welle, Anschluss), Freiräume, vereinfachte Geometrie aus Parametern (Volumen exakt geprüft); dient der Kollisionsprüfung | Vereinfachte Körper, keine Herstellermodelle |
| C-04 | Bestand mit Stückzahl, Varianten, Lagerort | bestanden | `test_inventory_and_bom_buy_existing_missing`, e2e C-LIB | Bestand je Eintrag/Variante/Lagerort mit Stückzahl, nur durch Oberfläche änderbar (Agent 403) |  |
| C-05 | Stückliste: Druck-, Kauf-, vorhandene, fehlende Teile; keine Bestellung | bestanden | `test_inventory_and_bom_buy_existing_missing` | Stückliste: Druckteile, Kaufteile mit vorhanden/fehlt aus Bestand, Anzahl inkl. Instanzen; keine Bestellung, keine Preise |  |
| C-06 | Importwege für Bauteil-, Drucker-, Filamentdaten; Versionswechsel nur bewusst | teil | `test_pack_import_requires_deliberate_version_change` | Bauteil-Pakete (komba-bibliothek) importierbar, neuere Version nur mit bewusster Zustimmung, Startdaten überschreiben nichts; eigene Einträge | Drucker-/Filamentdaten-Import fehlt (Profile in Etappe F) |
| C-07 | Keine erfundenen Herstellerangaben | bestanden | `test_unknown_manufacturer_values_are_never_invented`, e2e C-LIB | Unbekannte Werte bleiben leer; Einfügen verlangt Messwert (Status gemessen), sonst VALUE_UNKNOWN |  |
| C-08 | Import STEP, STL, 3MF, DXF als Referenz | bestanden | `test_probe_known_geometry_scaling_hints_and_damaged_sources`, `test_step_import_roundtrip_with_scale`, `test_service_import_library_and_bom`, e2e C-LIB | STEP/STL/3MF als Startkörper (Datei unter imports/, SHA-256 festgehalten, Änderung → IMPORT_CHANGED), DXF als Skizze; Rolle Referenz oder Druck; Skalierung | Netzimporte facettiert |
| C-09 | Zeichnung/Foto/Skizze/Scan: Maßstab und Perspektive kalibrieren | bestanden | e2e C-LIB (Maßstab 2 Punkte, Perspektive 4 Punkte) | Bild im Skizzeneditor hinterlegen, Deckkraft, Maßstab über bekannten Abstand, Perspektive über bekanntes Rechteck (Homographie); nur lokal, nicht gespeichert | Kalibrierung wird nicht im Projekt gespeichert |
| C-10 | Parametrische Rekonstruktion Konturen/Bohrmuster/Grundkörper, Restnetz, Abweichung | teil | `test_dxf_reconstruction_contour_and_hole_pattern` | DXF: Konturen (Linie, Kreis, Bogen, Polylinie mit Wölbung) als parametrische Skizze und Extrusion, Bohrbilder erkannt, Volumen exakt | Keine Rekonstruktion aus Netzen (Restnetz/Abweichung fehlt) |
| C-11 | Tests: bekannte Geometrie, fehlende Skalierung, beschädigte Quellen | bestanden | `test_probe_known_geometry_scaling_hints_and_damaged_sources` | Bekannte Geometrie (Würfel 1000 mm³, ASCII/Binär-STL, 3MF), Hinweis bei fehlender Skalierung, offene Netze, kaputte Dateien, Zip-Pfadangriff, XML-Entity, kaputtes STEP abgewiesen |  |
| C-12 | Leitfall 2: Motortausch über benannte Schnittstellen, betroffene Teile, Sperren, Konflikte | bestanden | `test_motor_swap_via_named_interfaces`, e2e C-LIB | NEMA17→NEMA23: Wertänderungen, betroffene Teile über Parameter, gesperrte Parameter als Konflikt ohne Befehle, andere Bauform abgewiesen, Neuaufbau geprüft |  |

## D · Baugruppen und Prüfstand

| ID | Akzeptanzkriterium | Status | Test | Ergebnis / Nachweis | Risiko |
|---|---|---|---|---|---|
| D-01 | Instanzen, Unterbaugruppen, lokale Bezugssysteme | bestanden | `test_groups_and_instances_place_parts`, `test_static_collision_includes_instances`, e2e `D-MOT` | Instanzen (gleiche Geometrie, eigene Lage, in Kollision), verschachtelte Unterbaugruppen mit eigenem Bezugssystem, Prüfung auf Zyklen/Doppelmitgliedschaft · R | Instanzen werden beim Export noch nicht einzeln ausgegeben |
| D-02 | Gelenke starr, Dreh, Linear, gekoppelt, Anschläge | bestanden | `test_revolute_chain_and_coupled_joint`, `test_prismatic_limits_reported_and_value_out_of_range_rejected`, `test_assembly_validation_errors` | Starr, Dreh, Linear, gekoppelt (Übersetzung + Versatz), Anschläge (Wert außerhalb wird abgelehnt, Bewegung meldet Anschlag), Gelenkketten mit mitwandernder Achse · R | Geschlossene Gelenkkreise (Viergelenk) nicht unterstützt, klar abgewiesen |
| D-03 | Antrieb Hub/Drehzahl/Richtung, Wiedergabe, Zeitlupe, Einzelschritt, Rücklauf | bestanden | e2e `D-MOT` | Antrieb über Bewegung (Hub/Winkel start→end, Richtung über Vorzeichen, Dauer je Hub), Regler je Gelenk live, Wiedergabe, Zeitlupe ¼, Einzelschritt vor/zurück, Rücklauf, Stellung speichern (Undo) · R |  |
| D-04 | Kurve kleinster Abstand, verknüpft mit 3D-Markierung | bestanden | e2e `D-MOT`, `test_motion_distance_curve_narrow_point_and_return_stroke` | Kurve kleinster Abstand je Stellung; Klick auf die Kurve setzt die Stellung, 3D-Marker zeigt die nächstgelegenen Punkte (rot bei Kollision); Dauerberührung (Gleitkontakt) getrennt ausgewiesen · R |  |
| D-05 | Kollision/Spiel über Bewegungsweg inkl. Grenzlagen und Rückhub, sichtbare Auflösung | bestanden | `test_collision_found_on_path_and_resolution_visible`, e2e `D-MOT` | Kollision über den ganzen Weg inkl. exakter Endlagen und Rückhub (OCCT-Abstand + gemeinsames Volumen je Stellung), Auflösung = Stellungszahl sichtbar, erste Kollision mit Stellung und Paar · R | Zwischen zwei Stellungen kann eine sehr kurze Berührung unentdeckt bleiben; Stellungszahl bis 400 wählbar |
| D-06 | Engstelle zwischen zwei freien Endlagen gefunden | bestanden | `test_narrow_point_between_two_free_end_positions` | Engstelle (innerer Tiefpunkt kleiner als beide Endlagen) mit Stellung, Paar, Abstand und Marker · R |  |
| D-07 | Montagepfad, Werkzeugzugang, Kabelraum über Hüllkörper | teil | `test_motion_distance_curve_narrow_point_and_return_stroke` (Paare frei wählbar) | Hüllkörper als Referenzteil mit Lineargelenk = Montagepfad/Werkzeugweg; dieselbe Weg-Prüfung findet Kollision und Engstelle | Kein eigener Assistent für Werkzeugzugang/Kabelraum |
| D-08 | Feder/Übersetzung/Kraft nur mit anwendbarem Modell, Referenzfälle | teil | `test_motion_distance_curve_narrow_point_and_return_stroke` (Federkraft), `test_revolute_chain_and_coupled_joint` (Übersetzung) | Lineare Feder F = k·(x−x0) an Lineargelenken und Übersetzung über Kopplung mit Referenzfällen; andere Kräfte werden nicht berechnet | Kontaktkräfte, Reibung, Dynamik bewusst nicht modelliert |
| D-09 | Automatische Teilung mit Verbindungen, erneute Prüfung | bestanden | `test_print_variants_teardrop_fit_faces_and_split`, e2e E-VAR | Teilung an Ebene (Mitte oder Wert) mit automatisch platzierten Passstiftbohrungen nur dort, wo in beiden Hälften Material ist (Punktprüfung am echten Körper); beide Hälften vorab gebaut, Größe/Volumen/Bauraum; nach Übernahme erneute Schnellprüfung · `Nachweise/etappeE/druck-teilung.png` | Nur ebene, achsparallele Schnitte; Verbindung = Passstifte (keine Schwalbenschwänze/Schrauben) |
| D-10 | Leitfall 3: klemmende Führung, Befund an Revision/Stellung/Profil, Probekörper | teil | `test_collision_found_on_path_and_resolution_visible`, e2e `D-MOT` | Klemmende Führung: Kollision mit Stellung, Paar und Revision gefunden; Spieltest-Probekörper vorhanden (v1) | Befund noch nicht mit Druckprofil verknüpft |

## E · Mini-Slicer

| ID | Akzeptanzkriterium | Status | Test | Ergebnis / Nachweis | Risiko |
|---|---|---|---|---|---|
| E-01 | Profile Maschine/Bauraum/Düse/Schicht/Material/Kühlung/Brücken/Wände/Support, aktive Version sichtbar | teil | Druckpanel, `test_profile_inheritance_and_script_guard` | Maschine/Prozess/Filament aus Bambu-Systemprofilen, Vererbung aufgelöst, Kette + Fingerabdruck sichtbar | nur Support-Schalter editierbar |
| E-02 | Drucklage je Instanz unabhängig von Montagelage | teil | v1 print_pose | | |
| E-03 | Bambu-Profile nutzen, keine erfundenen Grenzen | bestanden | ebd. | Bauraum, Höhe, Sperrzonen, Überhangwinkel aus Profilen; keine erfundenen Werte · M |  |
| E-04 | Schnellprüfung: Überhang, Auflage, dünne Wände, Bauraum, Inseln, Brücken | bestanden | `test_printcheck_known_locations`, `test_islands_layer_assignment_and_ambiguity`, e2e E-UI | Überhang, grenzwertig, Auflage, Bauraum, Inseln (Befunde), **Brücken**: Unterseiten mit zwei nicht benachbarten Auflagekanten, Spannweite (Prüfkörper 11/12/10 mm, deckungsgleich mit „Bridge“ der Engine) und nicht mehr als Überhang gezählt; **dünne Wände**: Strahl-Dicke gegen Außenwand-Linienbreite des Profils (Steg 0,4 < 0,42 mm „entfällt“, < 2 Linien „nur eine Wandlinie“); ohne Profil ausdrücklich ungeprüft · `Nachweise/etappeE/schnellpruefung-bruecken-waende.png` | Brücke als Prognose aus Geometrie; welche Bahnen die Engine tatsächlich legt, zeigt erst die Schichtberechnung |
| E-05 | Overlay mit Legende, Filter, Kategorien inkl. „ungeprüft“ | bestanden | e2e E-UI | Overlay mit Legende, Kategorien ein/aus, „ungeprüft“ sichtbar · `Nachweise/etappe2/druck-schnellpruefung.png` · M |  |
| E-06 | Echte Schichtberechnung als lokaler Hintergrundprozess, Version fixiert, keine Profilskripte | bestanden | `test_real_slice_*`, `test_cancel_and_supersede` | Bambu Studio 02.09.01.70 (fixiert) im Hintergrund, Abbruch, post_process abgewiesen · M | AGPL, nicht mitgeliefert |
| E-07 | Schichtregler, Bahnen nach Typ, Support, Material, Zeit mit Herkunft | bestanden | e2e E-UI | Schichtregler, Bahnen nach Typ, Material mit Herkunft, Zeit je Merkmal · `druck-schichten.png` · M |  |
| E-08 | Prognose vs. tatsächlich erzeugte Stützen getrennt | bestanden | `test_real_slice_*` | Prognose (Schnellprüfung) und tatsächliche Stützen aus G-Code getrennt ausgewiesen · M |  |
| E-09 | Drucklagenvergleich mit Zielen und Zielkonflikten | bestanden | `test_orientation_comparison_goals_conflicts_and_load`, e2e E-ORIENT | Sechs Grundlagen + aktuelle Lage nach Stütze (Überhangfläche), Höhe, Auflage, optional Lastrichtung (längs/quer zu Schichten), Bauraum; Zielkonflikte offen benannt, keine Lage als „beste“ wenn sie nicht passt; Übernahme nur per Klick (set_pose) · `Nachweise/etappeE/druck-drucklagen.png` | Prognose aus Vernetzung; Zeit/Material erst aus Schichtberechnung |
| E-10 | Editierbare Druckvarianten (Fase, Tropfenbohrung, Teilung) mit Erhalt von Passflächen | bestanden | `test_print_variants_teardrop_fit_faces_and_split`, e2e E-VAR | Druckvarianten als markierte, unterdrückbare Schritte (Fase/Rundung „nur Druckanpassung“, Tropfenbohrung mit 45°-Dach, Volumen exakt); Passflächen je Teil schützbar, Änderung durch Druckvariante → FIT_FACE_CHANGED, Übernahme abgewiesen; Teilung als Befehlsfolge (editierbar, rückgängig) | Druckvarianten wirken auch im Montage-/STEP-Export (ein Geometriestand) |
| E-11 | **Abnahme E:** Testkörper (Wand, Ausleger, Brücke, Insel, Steg, eingeschlossene Stütze, zu groß) | teil | Vorlage `pruefkoerper`, e2e E-UI | Wand, Ausleger, Brücke, Insel, Steg, Kammer, zu großes Teil (ausgeschlossen); 100 Schichten, 18 min 36 s, 9,3 g · M | Vergleich mit Bambu-GUI nicht dokumentiert |
| E-12 | Drehen/Düse/Profil wechseln → alte Ergebnisse erscheinen nicht wieder | bestanden | `test_real_slice_*`, e2e E-UI | Drehen/Düse/Profil → „veraltet“, alte Daten nicht angezeigt · M |  |
| E-13 | Leitfall 1 vollständig bis zum Maß | bestanden | `test_islands_layer_assignment_and_ambiguity`, e2e E-13 | Insel (frei beginnende Schicht) exakt am Volumenmodell in Drucklage: Schicht 61, z = 12 mm, 18 mm², Profil, Ursache, Sicherheit, Zuordnung eindeutig/mehrdeutig/keine; ein Klick: Schnitt, Teil isoliert, Stelle markiert; Pin mit Befund an KI; Agentenvariante vor Annahme mit gleichem Profil verglichen (Überhang, Inseln 1→0, Druckzeit 18,3→19 min, Material 9,3→9,51 g, Stütze, Maße); Annahme, Undo = Ausgang · `Nachweise/etappeE/leitfall1-*.png` | Engine-Bahnen werden nicht örtlich den Modellstellen zugeordnet (Höhe ja) |
| E-14 | Vergleich mit Bambu Studio dokumentiert | bestanden | `tools/bambu_vergleich.py` | `docs/VERGLEICH_BAMBU.md` + Rohdaten `Nachweise/etappeE/vergleich_bambu.json`: Prognose vs. Engine (Stütze an/aus) je Stelle, Zeit/Material nur Engine, Abweichungen mit Ursache, keine Gleichheitsbehauptung | Kein Sichtvergleich in der Bambu-Oberfläche (gleiche Engine über CLI) |

## F · Druckerlernen und Export

| ID | Akzeptanzkriterium | Status | Test | Ergebnis / Nachweis | Risiko |
|---|---|---|---|---|---|
| F-01 | Kalibrierkörper Achse, Passung, Presssitz, Überhang, Brücke | bestanden | `test_calibration_bodies_have_measured_targets`, `test_a12_testfit`, e2e F-LERN | Kalibrierkörper: Achsmaß-Treppe (X/Y/Z), Bohrungslehre, Presssitz Stift+Platte (Übermaß 0,05–0,20), Überhangrampen 30–70°, Brückenreihe 10–50 mm, plus Spieltest; Manifest mit Soll je Messstelle | Abmessungen geprüft, physischer Druck nicht |
| F-02 | Spieltest 4 Ringe 0,15–0,30 erhalten | bestanden | `test_a12_testfit` | | |
| F-03 | Messreihen mit Soll/Ist, Richtung, Material, Charge, Maschine, Düse, Profil, Datum, Anzahl | bestanden | `test_series_validation_and_context`, e2e F-LERN | Messreihen mit Soll/Ist, Richtung, Material, Charge, Maschine, Düse, Profil, Datum, Anzahl; Projekt/Revision automatisch; Vorlage aus Kalibrierkörper |  |
| F-04 | Notizen/Fotos an Revision und Stelle, Fehlschläge bleiben | bestanden | `test_service_learning_rights_and_note_photo`, e2e F-LERN | Drucknotiz an Revision und Stelle (Rechtsklick am Teil), Fehlschlag markiert und bleibt, Fotos (PNG/JPEG/WebP, Inhalt geprüft) unter notizen/ |  |
| F-05 | Korrekturvorschlag mit Datenbasis, keine automatische Profiländerung | bestanden | `test_correction_proposal_with_basis_and_uncertainty`, e2e F-LERN | Vorschläge mit Datenbasis (Reihen, Anzahl, Chargen, Zeitraum), Streuung; zu wenig Daten oder Abweichung in der Streuung → kein Vorschlag; Passung/Presssitz/Überhang/Brücke; nie automatische Profiländerung |  |
| F-06 | Zwei widersprüchliche Profile, getrennte Messreihen | bestanden | `test_contradicting_profiles_are_never_averaged` | Gruppen je Maschine/Düse/Profil/Material, entgegengesetzte Abweichungen als Widerspruch gemeldet, nie gemittelt |  |
| F-07 | Export STL je Teil, STEP-Baugruppe, STEP je Teil, 3MF, Stückliste, Prüfmanifest | bestanden | `test_export_3mf_and_bom_roundtrip` | STL je Teil, STEP-Baugruppe, STEP je Teil, 3MF, Stückliste, Manifest · M |  |
| F-08 | Unabhängiges Zurücklesen und Vergleich | bestanden | ebd. | 3MF unabhängig per Zip/XML zurückgelesen: Einheit, geschlossen, Maße ±0,05 mm; CSV zurückgelesen · M |  |
| F-09 | Bambu Studio als geprüfter Übergabeweg | bestanden | `test_bambu_studio_reads_exported_3mf` | Bambu Studio liest teile.3mf: Namen, 80×50×25 und 80×50×5 mm exakt · M | GUI-Import nicht separat geprüft |

## DES · Gestaltung

| ID | Akzeptanzkriterium | Status | Test | Ergebnis / Nachweis | Risiko |
|---|---|---|---|---|---|
| DES-01 | Gestaltungsquelle KOMBA gelesen, Commit dokumentiert | bestanden | | KOMBA `027a0259bd0a847f0b3842c6619819e3c36d41b4` | |
| DES-02 | Farbtokens hell/dunkel laut Vorgabe, Orange separat geprüft | bestanden | `ui/src/styles.css` | Klar-Tokens hell/dunkel, Orange #c2410c / #f28a4a / Geist #ef8c4c getrennt |  |
| DES-03 | Kontrast ≥ 4,5:1 normaler Text | bestanden | `Nachweise/etappe7/kontrast.txt` | alle 22 Textpaare ≥ 4,5:1 (min. 5,18:1) · R |  |
| DES-04 | Geisto: Raster erhalten, Helm mit Krempe, Hammer, Gesicht frei | bestanden | `design/geisto/build_geisto.py` | Raster, Helm mit Krempe, Hammer, freies Gesicht · `design/geisto/out/kontaktbogen.png` |  |
| DES-05 | Größenoptimierte Fassungen 16–256 px, Pixelquelle, PNG, ICO, Kontaktbogen hell/dunkel | bestanden | ebd. | 16/20/24/32/48/64/128/256 px, SVG, ICO, Kontaktbogen hell/dunkel |  |
| DES-06 | Icon in EXE, Installer, Taskleiste, Fenstertitel, Verknüpfung | teil | Installer, Screenshots | Icon in EXE, Fenstertitel, Installer, Startmenü-Verknüpfung | Taskleiste nicht per Screenshot belegt |
| DES-07 | Geisto-Zustände mit reduzierter Bewegung | offen | | | |
| DES-08 | Arbeitsfläche: Raster, Kantenglättung, Kanten, Kontaktschatten, Prüfmodus | offen | | | |
| DES-09 | Projektzeile, Kontextbereiche Skizze/Modell/Baugruppe/Prüfen/Drucken | offen | | | |
| DES-10 | Baum links, Ansicht Mitte mit Würfel, rechts Eigenschaften/Prüfung/Geisto, unten Zeitleiste + Druckstatus | teil | v1 | Würfel, Geisto, Druckstatus fehlen | |
| DES-11 | Layout merken/zurücksetzen, Seitenbereiche einklappen | bestanden | e2e A-UI | Seitenbereiche ein-/ausklappen, Breite ziehen (Doppelklick = Standard), Layout gemerkt, „Layout zurücksetzen“ in der Befehlssuche |  |
| DES-12 | Einstiegsansicht: neu, öffnen, zuletzt, Beispiele | teil | e2e START | Beispiele fehlen | |
| DES-13 | Deutsche Texte mit korrekten Umlauten | bestanden | `tools_umlaute.py` über cadwb/ui/tests/examples | Umlaute/ß in UI, CLI, Fehlermeldungen; Kompatibilitätsnamen bleiben | alte Projekte behalten ihre gespeicherten Bezeichnungen |
| DES-14 | Tastaturbedienung, sichtbarer Fokus, zugängliche Namen | offen | | | |
| DES-15 | Zustände leer/ladend/ungültig/veraltet/schreibgeschützt/wiederhergestellt | offen | | | |
| DES-16 | Keine rohen Exceptions, keine erfundenen Prozente, keine funktionslosen Knöpfe | offen | | | |
| DES-17 | Screenshots hell/dunkel aller geforderten Szenen, Auflösungen, Skalierungen | teil | e2e-Screenshots (hell), Desktop (dunkel) | Druck, Geisto hell; Startseite, Werkstück dunkel | nicht alle Szenen/Auflösungen/Skalierungen |
| DES-18 | Subjektive Nutzerfreigabe | real-offen | | nur durch Nutzer | |

## PERF · Leistung (Ziel-PC dokumentieren)

| ID | Akzeptanzkriterium | Status | Test | Ergebnis / Nachweis | Risiko |
|---|---|---|---|---|---|
| PERF-01 | Eingabereaktion ≤ 100 ms P95, auch bei laufendem Slice | bestanden | e2e PERF-GPU (Event Timing API, Chrome sichtbar, echte GPU) | Feinstes X2D-Profil (0.08 mm), Slice je Eingabe bei Bedarf neu gestartet; 45 von 55 Eingaben (Klicks, Tasten, Auswahl) während laufendem Slice: P95 ≤ 24 ms, Maximum 24 ms (Ziel ≤ 100 ms) · `Nachweise/leistung/perf_gpu.json` | Browser meldet Interaktionen erst ab 16 ms; kürzere zählen mit 16 ms |
| PERF-02 | Referenzgehäuse 60 fps bei 1080p | bestanden | e2e PERF-GPU | Referenzgehäuse (Montagelage) bei 1920×1080-Fenster, Dauerdrehung 4 s: 175 fps, Bildzeit P95 8,3 ms auf RTX 4070 SUPER (D3D11/ANGLE) | Ansichtsfläche 1327×935 innerhalb des 1080p-Fensters (Seitenleisten); schwächere GPUs nicht gemessen |
| PERF-03 | Testbaugruppe ≥ 30 Komponenten ≥ 30 fps | bestanden | e2e PERF-GPU | Baugruppe mit 30 Komponenten (je Quader, Zapfen, 3 Bohrungen; 41 040 Dreiecke): 172 fps, Bildzeit P95 7,8 ms | wie PERF-02 |
| PERF-04 | Warme Maßvorschau ≤ 500 ms P95 | bestanden | e2e PERF-GPU (im Browser gemessen), e2e PERF | 20 warme Maßänderungen, Enter-Taste bis neue Geometrie gezeichnet: Median 128 ms, P95 210 ms (Ziel ≤ 500 ms); Dienstanteil ≈ 100–180 ms (Übernahme ≈ 40, Aufbau+Netz ≈ 40, Bericht ≈ 30). Der ältere Playwright-Wert (P95 518 ms) enthält Klick-/Füll-Overhead und Software-Rendering |  |
| PERF-05 | Keine Prozessreste/Speicherwachstum bei Wiederholung | bestanden | `tools/speicher_dauerlauf.py`, 3× Start/Beenden (Etappe 0) | 300 Maßänderungen mit Aufbau und Bericht in 47 s: Worker 306,5 → 307,7 MB (+1,2 MB ab Schritt 50), Dienst 78,5 MB konstant; nach Stopp 0 Restprozesse · `Nachweise/leistung/speicher.json` |  |

## TEST · Testebenen und Auslieferung

| ID | Akzeptanzkriterium | Status | Test | Ergebnis / Nachweis | Risiko |
|---|---|---|---|---|---|
| TEST-01 | Rust-Tests, fmt, Clippy | bestanden | `cargo fmt --check`, `cargo clippy --all-targets -- -D warnings`, `cargo test` | 12 Tests grün, keine Warnungen · M |  |
| TEST-02 | Python-Tests | bestanden | `uv run pytest -q` | 80 bestanden, 1 übersprungen (Symlink-Recht) · M |  |
| TEST-03 | Schema-/Paritätstests | bestanden | `test_committed_schema_matches_python_source`, `test_cli_mcp_assistant_use_existing_routes`, `test_same_commands_same_result_on_all_four_paths` | Schema der Oberfläche = Kern (Drift-Test), alle Befehle in den TS-Typen, CLI/MCP/Geisto-Routen existieren, Parität der vier Wege |  |
| TEST-04 | TypeScript-Typprüfung + Produktionsbuild | bestanden | `npm run build` | reproduzierbar, keine Git-Änderung | |
| TEST-05 | Echte Desktop-Tests | teil | Rust-Integrationstest mit echtem Dienst, Computer-Use am Fenster | Start, Werkstück, Schließen geprüft | keine automatisierten Klicktests im Desktopfenster |
| TEST-06 | Windows-Paket (Installer) baut | bestanden | `tools/build_package.py` + `npm run paket` | NSIS 194,3 MiB, eigene Python-Laufzeit · `Nachweise/etappe7/installer.md` · M | nicht signiert |
| TEST-07 | Paket in sauberer Windows-Umgebung ohne Internet | teil | Testinstallation in eigenen Ordner | Läuft ohne .venv/Entwicklungsordner aus Paketlaufzeit | kein sauberer Zweitrechner/VM, Internet nicht getrennt |
| TEST-08 | Update und Deinstallation ohne Datenverlust | teil | stille Deinstallation | Programm entfernt, Projekte/fremde Apps unberührt | Update-Installation nicht geprüft |
| TEST-09 | Drei Leitfälle vom leeren Projekt bis zum Export | offen | | | |

## DOC · Lieferung

| ID | Akzeptanzkriterium | Status | Test | Ergebnis / Nachweis | Risiko |
|---|---|---|---|---|---|
| DOC-01 | Handbuch Deutsch | bestanden |  | `docs/HANDBUCH.md` |  |
| DOC-02 | Lokale Agentenanleitung (CLI + MCP) | bestanden |  | `docs/AGENTEN.md` |  |
| DOC-03 | Lizenzübersicht inkl. Slicer/Profile/Modelle | bestanden |  | `docs/LIZENZEN.md`, `desktop/package/LIZENZEN.txt` (generiert) |  |
| DOC-04 | Wiederherstellungsverfahren | bestanden |  | `docs/WIEDERHERSTELLUNG.md` |  |
| DOC-05 | `ERGEBNIS KOMBA Factory.md` | bestanden |  | `../ERGEBNIS KOMBA Factory.md` |  |
