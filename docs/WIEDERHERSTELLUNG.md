# Wiederherstellung

## Grundsätze

- `model.json` wird nur atomar ersetzt: erst eine temporäre Datei schreiben, prüfen, dann umbenennen. Ein
  Absturz oder Stromausfall hinterlässt den alten oder den neuen Stand, nie eine halbe Datei.
- Jede angenommene Änderung steht in der Historie des Projekts. Rückgängig/Wiederholen umfasst mindestens
  30 Schritte und gilt auch nach einem Neustart.
- Exporte überschreiben nie. Zwischenstände von Slices (`.cad/slices/`) sind wegwerfbar.

## Fälle

| Fall | Verhalten | Was tun |
|---|---|---|
| CAD-Worker hängt oder stürzt ab | Neustart nach 30 s bzw. sofort; letzter gültiger Stand bleibt sichtbar | nichts; sonst `S` → „CAD-Worker neu starten“ |
| CAD-Dienst stürzt ab | Die Desktop-Hülle startet ihn neu, höchstens 4× in 120 s; danach Hinweis mit Protokollpfad | `%LOCALAPPDATA%\de.komba.factory\logs\dienst.log` ansehen, App neu starten |
| App hart beendet | Das Job-Objekt beendet Dienst und Worker mit; die Projektsperre fällt mit dem Prozess | App neu starten |
| Platte voll / Datei gesperrt | `WRITE_FAILED`, Datei unverändert | Platz schaffen bzw. Sperre lösen, Aktion wiederholen |
| `model.json` beschädigt | Projekt öffnet nur lesend | „Letzten bestätigten Stand wiederherstellen“: defekte Datei bleibt als `model.json.defekt-<zeit>` erhalten |
| `fertigung.json` beschädigt oder Profil weg | Status „ungültig“, Konstruktion unberührt | Profil neu wählen |
| Bambu Studio fehlt oder hat eine andere Version | Status „keine Engine“ bzw. Versionshinweis; Schnellprüfung und Export bleiben | Bambu Studio 02.09.01.70 installieren oder Version bewusst bestätigen |
| Lokales Modell weg | Geisto zeigt „Modus Manuell“ | alles weiter von Hand; LM Studio starten |
| Installation defekt | – | Installer erneut ausführen; Projekte liegen außerhalb des Programmordners |

## Sicherung

Ein Projekt ist ein Ordner. Ihn zu kopieren, auch per Git, ist eine vollständige Sicherung. Der Ordner
`.cad/slices/` muss nicht mitgesichert werden.
