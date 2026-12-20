"""Konstruktionsregeln aus dem gewählten Druckauftrag (Drucker, Düse, Prozess, Filament) – Stufe 3.

Werte mit Quelle "Profil" stammen unverändert aus den gewählten Profilen. Werte mit Quelle "Richtwert" sind
dokumentierte Faustregeln für FDM, abgeleitet aus Düse und Linienbreite; sie ersetzen keinen Passungstest.
Nur lesen: Agenten bekommen diese Regeln, ändern aber weder Profile noch Grenzwerte.
"""
from __future__ import annotations

from typing import Any

# Materialkennwerte als Richtwerte für Schnapphaken und Wärme (konservativ, Herstellerangaben streuen)
MATERIAL = {
    "PLA": {"dehnung_pct": 2.0, "waerme_c": 55, "hinweis": "steif, spröde: Schnapphaken lang und flach auslegen, nicht dauerhaft vorspannen"},
    "PETG": {"dehnung_pct": 4.0, "waerme_c": 70, "hinweis": "zäh, gut für Schnapphaken und Clips; neigt zu Fäden, Spiel etwas größer"},
    "ABS": {"dehnung_pct": 3.0, "waerme_c": 90, "hinweis": "verzieht sich: große flache Teile mit Rand (Brim), geschlossener Bauraum"},
    "ASA": {"dehnung_pct": 3.0, "waerme_c": 90, "hinweis": "wie ABS, UV-fest; Rand (Brim) bei großen Flächen"},
    "TPU": {"dehnung_pct": 50.0, "waerme_c": 60, "hinweis": "flexibel: keine Passungen über Spiel auslegen, dicke Wände, wenig Rückzug"},
    "PA": {"dehnung_pct": 5.0, "waerme_c": 100, "hinweis": "zäh, nimmt Feuchte auf; Maße nach Trocknung prüfen"},
    "PC": {"dehnung_pct": 4.0, "waerme_c": 110, "hinweis": "fest, verzieht sich stark; Rand (Brim) und geschlossener Bauraum"},
}


def _f(v: Any) -> float | None:
    try:
        return float(v[0] if isinstance(v, list) else v)
    except (TypeError, ValueError, IndexError):
        return None


def material_key(filament_type: str | None) -> str | None:
    t = (filament_type or "").upper()
    for k in ("PETG", "PLA", "ABS", "ASA", "TPU", "PC"):
        if k in t:
            return k
    return "PA" if t.startswith("PA") else None


def design_rules(st: dict[str, Any], filament_type: str | None = None) -> dict[str, Any]:
    """Regeln aus Fertigung.status(). Ohne aktuelles Profil: ehrlich 'unbekannt' statt eigener Annahmen."""
    if st.get("profile_state") != "aktuell":
        return {"ready": False, "profile_state": st.get("profile_state"),
                "hint": "Kein aktueller Druckauftrag: unter Drucken Maschine, Prozess und Filament wählen. Bis dahin gelten keine Regeln."}
    noz = _f(st.get("nozzle"))
    lw = (st.get("walls") or {}).get("line_width") or (round(noz * 1.05, 2) if noz else None)
    pv = st.get("process_values") or {}
    lh, lh0 = _f(pv.get("layer_height")), _f(pv.get("initial_layer_print_height"))
    thr = st.get("threshold_deg")
    lim = st.get("limits") or {}
    bed = None
    if lim.get("area"):
        xs, ys = [p[0] for p in lim["area"]], [p[1] for p in lim["area"]]
        bed = [max(xs) - min(xs), max(ys) - min(ys), lim.get("height")]
    mk = material_key(filament_type)
    mat = MATERIAL.get(mk or "", None)
    r: list[dict[str, Any]] = []

    def add(key: str, label: str, value: Any, unit: str, source: str, note: str = "") -> None:
        r.append({"key": key, "label": label, "value": value, "unit": unit, "source": source, **({"note": note} if note else {})})
    add("duese", "Düsendurchmesser", noz, "mm", "Profil")
    add("linienbreite", "Linienbreite Außenwand", lw, "mm", "Profil" if st.get("walls") else "Richtwert")
    add("schichthoehe", "Schichthöhe", lh, "mm", "Profil", "Maße in Z als Vielfache der Schichthöhe auslegen")
    add("erste_schicht", "Erste Schicht", lh0, "mm", "Profil")
    if lw:
        add("wand_min", "Kleinste druckbare Wand", round(lw, 2), "mm", "Profil", "eine Linie; nur für nicht tragende Rippen")
        add("wand_empfohlen", "Empfohlene Mindestwand", round(2 * lw, 2), "mm", "Profil", "zwei Linien; tragende Wände ab drei Linien")
        add("wand_tragend", "Tragende Wand", round(3 * lw, 2), "mm", "Richtwert")
    if noz:
        add("spiel_press", "Spiel Presssitz", round(0.25 * noz, 2), "mm", "Richtwert", "je Seite; mit Passungstest (Testteile) bestätigen")
        add("spiel_gleit", "Spiel Gleitsitz / bewegte Teile", round(0.5 * noz, 2), "mm", "Richtwert", "je Seite")
        add("spiel_lose", "Spiel lose / Montage", round(0.75 * noz, 2), "mm", "Richtwert", "je Seite")
        add("bohrung_zugabe", "Zugabe Bohrungsdurchmesser", round(0.5 * noz, 2), "mm", "Richtwert",
            "Bohrungen fallen kleiner aus; liegende Bohrungen zusätzlich als Tropfen oder mit Fase oben")
        add("detail_min", "Kleinstes Detail in der Ebene", round(noz, 2), "mm", "Richtwert")
        add("schrift_min", "Kleinste Schrifthöhe (erhaben)", round(12 * noz, 1), "mm", "Richtwert")
    if thr is not None:
        add("ueberhang", "Überhang ohne Stütze bis", thr, "° zur Waagrechten", "Profil",
            "flachere Unterseiten brauchen Stütze: Fase 45° statt Rundung an Unterkanten")
    add("bruecke_max", "Brücke ohne Stütze", 20 if mk in ("PLA", "PETG", None) else 12, "mm", "Richtwert", "länger nur mit Test")
    if bed:
        add("bauraum", "Bauraum", [round(x, 1) if x is not None else None for x in bed], "mm", "Profil")
    if mat:
        add("material", "Material", mk, "", "Profil", mat["hinweis"])
        add("dehnung_zul", "Zulässige Randdehnung Schnapphaken", mat["dehnung_pct"], "%", "Richtwert",
            "Haken so drucken, dass die Biegung in den Schichten liegt")
        add("waerme", "Formbeständig bis etwa", mat["waerme_c"], "°C", "Richtwert")
    return {"ready": True, "profiles": {k: (st.get("settings") or {}).get(k) for k in ("machine", "process", "filament")},
            "fingerprint": st.get("fingerprint"), "material": mk, "rules": r, "values": {x["key"]: x["value"] for x in r},
            "note": "Quelle Profil = gewählter Druckauftrag. Richtwert = Faustregel aus Düse/Linienbreite, kein Ersatz für einen Passungstest."}
