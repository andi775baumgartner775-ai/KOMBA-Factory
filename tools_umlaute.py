"""Ersetzt ASCII-Umschreibungen (ae/oe/ue/ss) durch echte Umlaute – nur für geprüfte Wörter (Wortgrenzen)."""
import re, sys
WORDS = """Abhaengige Abhaengigkeiten Aendert Aenderung Aenderungen Benutzeraenderung Bestaetigen Duenne Duese Flaeche Flaechen
Flaechenauswahl Gehaeuse Gehaeusebreite Gehaeusevorlage Geometrieaenderung Geprueft Groesse Grundkoerpern Hoehe Huelle Identitaet
Kantenlaenge Koerper Kontextmenue Kreisflaeche Laenge Loeschen Massaenderungen Mindestwandstaerke Oberflaeche Oeffnen
Parameteraenderung Parameterbezuege Planflaeche Pruefbericht Pruefen Pruefringe Pruefsatz Pruefung Referenzkoerper Rueckgaengig
Schichthoehe Schreibgeschuetzt Softwarepruefung Startkoerper Steckstueck Tastenkuerzel Uebernahme Uebernehmen Ungeprueft Ungueltige
Vorschlaege Waehrend abhaengige abhaengigen aehnlich aendern aendert ausgewaehlt ausloesen auswaehlen behaelt bestaetigten bewaehrtes
binaer buendeln duerfen erhoehen fuenf fuer geaenderte geoeffnet geoeffnete geprueft gewaehlt gewaehlter gueltig gueltige haengen
hoechstens loesbar loeschen loesen loest muessen naechste naechster noetig oeffnen pruefbar pruefen spaete spaetere ueber ueberholt
uebernehmen uebernimmt uebernommen uebernommenen ueberschrieben ueberspringen unabhaengig unberuehrt ungeprueft ungueltig ungueltige
unveraendert veraendert verspaetete verzoegerte waechst waehlen waehlt waehrend zaehlen zaehlt zuruecksetzen zusaetzlich
Vorschlag Pruefungen Massaenderung Schluessel Wandstaerke verfuegbar kuerzeren ungueltiger moeglich gueltiger ausfuehren Koerpers Druckflaeche unveraenderlich temporaeren
tatsaechlichen laeuft gehoert enthaelt endgueltigen binaerer Ungueltiger Gueltigkeit Fuer Agentenvorschlaege verfuegbaren veraenderte
unterstuetzt temporaere rechtshaendig pruefst naechsten laengere koennen haengender gueltiges gueltigen geloescht geaendert ausgefuehrt
aufgeloest Temporaere Randhoehe Pruefe Pfadlaenge Koerperpruefung Innenhoehe Eintraege Bodenstaerke Aenderungssatz zuverlaessig
zurueckspielen zufaellig wuerde woertlich waere vorwaermen vollstaendiges vollstaendig unverstaendlichen ungueltigen ueberschreiten
ueberschreibend ueberlappenden tatsaechliche stuerzt spaeteren schreibgeschuetzt schlaegt rueckgaengig oeffnet laedt kuerzerer koennte
hierueber haengendes haelt gewaehlten geoeffneten genuegen geloeschte gegenueber gegenlaeufig fuehrt fluechtig faehige ergaenzen
endgueltige durchgefuehrt dafuer braeuchte binaere beschaedigten aelterer aeltere Zusaetzlich Wandstaerken Waende Vorschlaegen
Vorpruefung Volumenueberschneidung Ungueltiges Startverknuepfung Staende Seitenuebergreifende Rechtshaendiges Pruefrings Pruefring
Pruefhinweise Pruefeintrag Pfadpruefung Naeherung Modellstaende Modellaenderung Loest Loeschfreigabe Laeuft Laengenpruefung
Innenoeffnung Hoechstens Haengt Gewaehlte Geometrieauftraege Elektronikgehaeuse Bezuege Beruehrung Ausdruecke Ausdrucksbaeumen
Aufloesen Aufgeloeste Agentenvorschlaegen Aenderungsstempel Oeffnung 
 Aussenkoerper Aussenmasse Ueberschneidung Ueberhang uebernimmt""".split()
SS = {"Aussenmass": "Außenmaß", "Innenmass": "Innenmaß", "Masse": "Maße", "Schliessen": "Schließen", "schliessen": "schließen",
      "ausschliesslich": "ausschließlich", "Aussenmasse": "Außenmaße", "Aussenkoerper": "Außenkörper", "aussen": "außen", "Aussen": "Außen", "ausserhalb": "außerhalb", "Ausserhalb": "Außerhalb",
      "draussen": "draußen", "schliesst": "schließt", "gross": "groß", "grosse": "große", "grosser": "großer", "groesser": "größer",
      "Steckmass": "Steckmaß", "Rundungsmass": "Rundungsmaß", "massgebliche": "maßgebliche", "Masseinheiten": "Maßeinheiten",
      "Anstoss": "Anstoß", "verschweissen": "verschweißen", "abschliessende": "abschließende", "Mass": "Maß", "Groesse": "Größe"}
def conv(w):
    for a, b in (("Ae", "Ä"), ("Oe", "Ö"), ("Ue", "Ü"), ("ae", "ä"), ("oe", "ö"), ("ue", "ü")):
        w = w.replace(a, b)
    return w.replace("Groesse", "Größe").replace("Masse", "Maße").replace("Mass", "Maß")
MAP = {w: conv(w) for w in WORDS}
MAP.update(SS)
MAP["Groesse"] = "Größe"
MAP["Massaenderungen"] = "Maßänderungen"
MAP["Massaenderung"] = "Maßänderung"
pat = re.compile(r"\b(" + "|".join(sorted(map(re.escape, MAP), key=len, reverse=True)) + r")\b")
for path in sys.argv[1:]:
    try:
        s = open(path, encoding="utf-8", newline="").read()
    except UnicodeDecodeError:
        continue
    n = pat.sub(lambda m: MAP[m.group(1)], s)
    if n != s:
        open(path, "w", encoding="utf-8", newline="").write(n)
        print(path, len(pat.findall(s)))
