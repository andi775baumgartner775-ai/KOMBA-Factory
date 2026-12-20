"""Konstruktionsbausteine (Stufe 1): ein Befehl {"op": "baustein", "typ": …} wird vor der Prüfung in gewöhnliche
Befehle (Parameter, Features, Lastfall) aufgelöst. Gespeichert und vorgeschlagen werden nur die aufgelösten Befehle;
der Mensch sieht also echte, nachvollziehbare Schritte.

Spiel kommt aus den Konstruktionsregeln des Druckauftrags (Richtwert aus der Düse) oder ausdrücklich aus 'spiel'.
Ohne beides wird nichts angenommen: der Baustein meldet, was fehlt.
"""
from __future__ import annotations

import math
from typing import Any

from .errors import CadError
from .expr import Env

AXES = {"+X": (0, 1), "-X": (0, -1), "+Y": (1, 1), "-Y": (1, -1), "+Z": (2, 1), "-Z": (2, -1)}
ISO_PITCH = {2: 0.4, 2.5: 0.45, 3: 0.5, 4: 0.7, 5: 0.8, 6: 1.0, 8: 1.25, 10: 1.5, 12: 1.75, 14: 2.0, 16: 2.0, 18: 2.5, 20: 2.5,
             22: 2.5, 24: 3.0, 27: 3.0, 30: 3.5}
SITZ = {"press": "spiel_press", "gleit": "spiel_gleit", "lose": "spiel_lose"}

DOC: dict[str, dict[str, Any]] = {
    "passung": {"label": "Passung mit Spiel", "felder": {
        "art": "bohrung | zapfen", "d": "Nennmaß (Durchmesser)", "laenge": "Tiefe der Bohrung bzw. Länge des Zapfens", "at": "[x,y,z] Mitte der Startfläche",
        "axis": "X | Y | Z (Standard Z)", "sitz": "press | gleit | lose (Standard gleit)", "spiel": "optional: Spiel je Seite in mm statt Regelwert"},
        "ergebnis": "Parameter spiel_<sitz> (falls neu) und ein Zylinder-Schritt; Bohrung = d + 2·Spiel, Zapfen = d − 2·Spiel"},
    "federsitz": {"label": "Federsitz", "felder": {
        "feder_aussen": "Außendurchmesser der Druckfeder", "tiefe": "Tiefe der Tasche", "at": "[x,y,z] Mitte der Taschenöffnung", "axis": "X | Y | Z: Tasche wächst in +Achse",
        "feder_innen": "optional: Innendurchmesser → Führungsdorn", "dorn_hoehe": "optional: Höhe des Dorns (Standard halbe Tiefe)", "spiel": "optional"},
        "ergebnis": "Tasche mit losem Spiel um die Feder, optional Führungsdorn"},
    "clip": {"label": "Clip für Rundstab", "felder": {
        "d": "Stabdurchmesser", "wand": "Wandstärke des Clips", "breite": "Länge entlang der Stabachse", "at": "[x,y,z] Stabmitte am Anfang", "axis": "Stabachse X | Y | Z",
        "seite": "Öffnung zeigt nach +X … −Z (quer zur Achse)", "oeffnung": "optional: Öffnungsweite (Standard 0,8·d)", "spiel": "optional"},
        "ergebnis": "Ring mit Schlitz; Hinweis zur Aufweitung beim Einschnappen"},
    "schnapphaken": {"label": "Schnapphaken (Biegebalken)", "felder": {
        "at": "[x,y,z] Fußpunkt (Mitte der Breite, an der Nasenseite des Balkens)", "richtung": "Balken wächst nach +X … −Z", "nase": "Nase zeigt nach +X … −Z (quer zur Richtung)",
        "laenge": "Balkenlänge bis zur Spitze", "dicke": "Balkendicke am Fuß", "breite": "Balkenbreite", "hinterschnitt": "Höhe der Nase",
        "einfuehrwinkel": "optional: Grad (Standard 30)"},
        "ergebnis": "Extrusion des Hakenprofils, Lastfall 'Biegung' am Teil (für die Drucklage), Dehnungsnachweis gegen den Materialrichtwert"},
    "rastnase": {"label": "Rastnase", "felder": {
        "at": "[x,y,z] Mitte der Nase auf der Wand", "nase": "Nase steht nach +X … −Z vor", "gleit": "Richtung, in der das Gegenstück gleitet: X | Y | Z",
        "hoehe": "Überstand", "laenge": "Fußlänge in Gleitrichtung", "breite": "Breite quer dazu"},
        "ergebnis": "Trapeznocken mit Rampen auf beiden Seiten (lösbare Rastung)"},
    "gewinde": {"label": "Gewinde (ISO-Regelgewinde)", "felder": {
        "art": "aussen | innen", "d": "Nenndurchmesser, z. B. 8 für M8", "laenge": "Gewindelänge", "at": "[x,y,z] Mitte der Startfläche", "axis": "X | Y | Z",
        "steigung": "optional: Standard aus ISO-Tabelle", "spiel": "optional: radiales Spiel (Standard: Regelwert Presssitz, d. h. Viertel-Düse je Partner)"},
        "ergebnis": "Schritt add_thread bzw. cut_thread; Bolzen und Mutter mit gleichem 'at' entlang der Achse (oder um ganze Steigungen versetzt) greifen ineinander"},
}


def _num(env: Env, v: Any, what: str) -> float:
    try:
        return float(env.evaluate(v, what))
    except CadError:
        raise
    except Exception:  # noqa: BLE001
        raise CadError("SCHEMA_INVALID", f"Baustein: '{what}' ist keine Zahl oder Formel", path=what) from None


def _need(c: dict[str, Any], *keys: str) -> None:
    miss = [k for k in keys if c.get(k) in (None, "")]
    if miss:
        raise CadError("SCHEMA_INVALID", f"Baustein '{c.get('typ')}': es fehlt {', '.join(miss)}", path="baustein",
                       hint="Felder: " + "; ".join(f"{k} = {v}" for k, v in DOC[c["typ"]]["felder"].items()))


def _expr(v: Any) -> Any:
    """Formeltext in Befehlen ist erlaubt: als Baum ablegen."""
    if isinstance(v, str):
        from .model import parse_formula
        return parse_formula(v)
    return v


def _vec(c: dict[str, Any]) -> list[Any]:
    at = c.get("at", [0, 0, 0])
    if not (isinstance(at, list) and len(at) == 3):
        raise CadError("SCHEMA_INVALID", "Baustein: at braucht [x, y, z]", path="baustein/at")
    return [_expr(x) for x in at]


def _dir(c: dict[str, Any], key: str) -> tuple[int, int]:
    v = str(c.get(key, ""))
    v = v if v[:1] in "+-" else "+" + v
    if v not in AXES:
        raise CadError("SCHEMA_INVALID", f"Baustein: {key} muss +X, −X, +Y, −Y, +Z oder −Z sein", path=f"baustein/{key}")
    return AXES[v]


class _Ctx:
    def __init__(self, model: Any, rules: dict[str, Any] | None):
        self.model, self.rules = model, rules or {}
        self.env = Env(model)
        self.params = set(model.parameters)
        self.loads = {p.id: [ld.model_dump(mode="json") for ld in p.loads] for p in model.parts}
        self.cvals: dict[str, float] = {}
        self.out: list[dict[str, Any]] = []
        self.notes: list[str] = []

    def clearance(self, c: dict[str, Any], sitz: str) -> Any:
        """Parameter spiel_<sitz> sicherstellen und als Bezug liefern."""
        pid = SITZ[sitz]
        if pid in self.params and c.get("spiel") is None:
            return {"ref": pid}
        if c.get("spiel") is not None:
            val = _num(self.env, _expr(c["spiel"]), "spiel")
            if pid in self.params:
                return val            # vorhandenen Parameter nicht überschreiben: ausdrücklicher Wert gilt nur hier
        elif self.rules.get(pid) is not None:
            val = float(self.rules[pid])
            self.notes.append(f"{pid} = {val:g} mm aus den Konstruktionsregeln des Druckauftrags (Richtwert, mit Passungstest bestätigen)")
        else:
            raise CadError("PROFILE_MISSING", f"Baustein: Spiel für Sitz '{sitz}' unbekannt",
                           hint="'spiel' angeben oder unter Drucken einen Druckauftrag wählen (dann gilt der Regelwert)")
        self.out.append({"op": "add_parameter", "id": pid, "parameter": {
            "value": val, "kind": "clearance", "min": 0, "max": 2, "label": f"Spiel {sitz} (je Seite)"}})
        self.params.add(pid)
        self.cvals[pid] = float(val)
        return {"ref": pid}

    def has_body(self, pid: str) -> bool:
        """Hat das Teil schon einen Startkörper (im Modell oder durch frühere Befehle dieses Stapels)?"""
        if any(p.id == pid and p.features for p in self.model.parts):
            return True
        for o in self.out:
            if not isinstance(o, dict):
                continue
            if o.get("op") == "add_feature" and o.get("part") == pid:
                return True
            if o.get("op") == "add_part" and isinstance(o.get("part"), dict) and o["part"].get("id") == pid and o["part"].get("features"):
                return True
        return False

    def feature(self, part: str, f: dict[str, Any]) -> None:
        self.out.append({"op": "add_feature", "part": part, "feature": f})

    def load(self, part: str, axis: str, note: str) -> None:
        cur = self.loads.setdefault(part, [])
        if any(x.get("kind", "biegung") == "biegung" and x.get("axis") == axis for x in cur) or len(cur) >= 6:
            return
        cur.append({"kind": "biegung", "axis": axis, "note": note[:120]})
        self.out.append({"op": "update_part", "id": part, "loads": list(cur)})


def _passung(c: dict[str, Any], x: _Ctx) -> None:
    _need(c, "part", "id", "art", "d", "laenge")
    if c["art"] not in ("bohrung", "zapfen"):
        raise CadError("SCHEMA_INVALID", "passung: art ist bohrung oder zapfen", path="baustein/art")
    sitz = c.get("sitz", "gleit")
    if sitz not in SITZ:
        raise CadError("SCHEMA_INVALID", "passung: sitz ist press, gleit oder lose", path="baustein/sitz")
    s = x.clearance(c, sitz)
    two = {"mul": [2, s]} if isinstance(s, dict) else 2 * s
    d = _expr(c["d"])
    bore = c["art"] == "bohrung"
    x.feature(c["part"], {"id": c["id"], "op": "cut_cylinder" if bore else "add_cylinder", "label": f"Passung {sitz} ({c['art']})",
                          "diameter": {"add" if bore else "sub": [d, two]}, "height": _expr(c["laenge"]), "at": _vec(c), "axis": c.get("axis", "Z")})


def _federsitz(c: dict[str, Any], x: _Ctx) -> None:
    _need(c, "part", "id", "feder_aussen", "tiefe")
    s = x.clearance(c, "lose")
    two = {"mul": [2, s]} if isinstance(s, dict) else 2 * s
    ax = c.get("axis", "Z")
    x.feature(c["part"], {"id": c["id"], "op": "cut_cylinder", "label": "Federsitz", "diameter": {"add": [_expr(c["feder_aussen"]), two]},
                          "height": _expr(c["tiefe"]), "at": _vec(c), "axis": ax})
    if c.get("feder_innen") is not None:
        t = _num(x.env, _expr(c["tiefe"]), "tiefe")
        h = _expr(c["dorn_hoehe"]) if c.get("dorn_hoehe") is not None else round(t / 2, 4)
        at = _vec(c)
        i = "XYZ".index(ax)
        at[i] = {"add": [at[i], {"sub": [_expr(c["tiefe"]), h]}]}        # Dorn steht auf dem Taschenboden
        x.feature(c["part"], {"id": c["id"] + "_dorn", "op": "add_cylinder", "label": "Federdorn",
                              "diameter": {"sub": [_expr(c["feder_innen"]), two]}, "height": h, "at": at, "axis": ax})
        x.notes.append("Federdorn steht auf dem Taschenboden (Tasche wächst in +Achse); bei umgekehrter Tasche 'at' und Achse prüfen")


def _clip(c: dict[str, Any], x: _Ctx) -> None:
    _need(c, "part", "id", "d", "wand", "breite", "seite")
    ax = c.get("axis", "Z")
    si, ss = _dir(c, "seite")
    ai = "XYZ".index(ax)
    if si == ai:
        raise CadError("SCHEMA_INVALID", "clip: 'seite' muss quer zur Stabachse liegen", path="baustein/seite")
    s = x.clearance(c, "gleit")
    sv = x.cvals[s["ref"]] if isinstance(s, dict) and s.get("ref") in x.cvals else _num(x.env, s, "spiel")
    d, wall, b = (_num(x.env, _expr(c[k]), k) for k in ("d", "wand", "breite"))
    at = [_num(x.env, v, "at") for v in _vec(c)]
    di, do = d + 2 * sv, d + 2 * sv + 2 * wall
    gap = _num(x.env, _expr(c["oeffnung"]), "oeffnung") if c.get("oeffnung") is not None else round(0.8 * d, 3)
    if not 0 < gap < d:
        raise CadError("OUT_OF_RANGE", "clip: Öffnung muss kleiner als der Stabdurchmesser sein, sonst hält nichts", path="baustein/oeffnung")
    two = {"mul": [2, s]} if isinstance(s, dict) else 2 * s
    dd = _expr(c["d"])
    pid = c["part"]
    part_exists = x.has_body(pid)
    x.feature(pid, {"id": c["id"], "op": "add_cylinder" if part_exists else "cylinder", "label": "Clip",
                    "diameter": {"add": [{"add": [dd, two]}, {"mul": [2, _expr(c["wand"])]}]}, "height": _expr(c["breite"]), "at": _vec(c), "axis": ax})
    x.feature(pid, {"id": c["id"] + "_bohr", "op": "cut_cylinder", "label": "Clip Aufnahme", "diameter": {"add": [dd, two]},
                    "height": _expr(c["breite"]), "at": _vec(c), "axis": ax})
    # Schlitz: Quader von der Stabmitte bis über den Außenrand, Breite = Öffnung
    oi = 3 - ai - si
    size, pos = [0.0, 0.0, 0.0], [0.0, 0.0, 0.0]
    size[ai], pos[ai] = b, at[ai]
    size[oi], pos[oi] = gap, at[oi] - gap / 2
    size[si] = do / 2 + 0.5
    pos[si] = at[si] if ss > 0 else at[si] - size[si]
    x.feature(pid, {"id": c["id"] + "_schlitz", "op": "cut_box", "label": "Clip Öffnung", "size": [round(v, 4) for v in size], "at": [round(v, 4) for v in pos]})
    spread = (d - gap) / 2
    x.notes.append(f"Clip: jede Flanke federt beim Einschnappen etwa {spread:.2f} mm auf (Stab {d:g}, Öffnung {gap:g}); "
                   f"Innen {di:g}, Außen {do:g}. Liegend drucken (Stabachse senkrecht zum Bett), damit die Flanken in den Schichten biegen.")
    x.load(pid, "XYZ"[si], f"Clip {c['id']}: Flanken biegen")


def _plane(i: int, j: int) -> tuple[str, int, int, int]:
    """Ebene, die die Achsen i und j enthält: (Name, u-Achse, v-Achse, Normalenachse)."""
    k = 3 - i - j
    return {2: ("XY", 0, 1, 2), 1: ("XZ", 0, 2, 1), 0: ("YZ", 1, 2, 0)}[k]


def _profile(c: dict[str, Any], x: _Ctx, a_axis: tuple[int, int], b_axis: tuple[int, int], pts: list[tuple[float, float]], width: float,
             label: str, suffix: str = "") -> None:
    """Geschlossenes Profil (Koordinaten a entlang a_axis, b entlang b_axis ab 'at') symmetrisch um 'at' extrudieren."""
    at = [_num(x.env, v, "at") for v in _vec(c)]
    name, u, v, n = _plane(a_axis[0], b_axis[0])
    world = []
    for a, b in pts:
        p = list(at)
        p[a_axis[0]] += a_axis[1] * a
        p[b_axis[0]] += b_axis[1] * b
        world.append((round(p[u], 5), round(p[v], 5)))
    ents = [{"id": f"l{i + 1}", "type": "line", "p1": list(world[i]), "p2": list(world[(i + 1) % len(world)])} for i in range(len(world))]
    pid = c["part"]
    start = not x.has_body(pid)
    x.feature(pid, {"id": c["id"] + suffix, "op": "extrude" if start else "add_extrude", "label": label, "distance": round(width, 5), "direction": "symmetric",
                    "sketch": {"plane": {"base": name, "offset": round(at[n], 5)}, "entities": ents}})


def _schnapphaken(c: dict[str, Any], x: _Ctx) -> None:
    _need(c, "part", "id", "richtung", "nase", "laenge", "dicke", "breite", "hinterschnitt")
    bd, nd = _dir(c, "richtung"), _dir(c, "nase")
    if bd[0] == nd[0]:
        raise CadError("SCHEMA_INVALID", "schnapphaken: 'nase' muss quer zur 'richtung' zeigen", path="baustein/nase")
    L, t, b, h = (_num(x.env, _expr(c[k]), k) for k in ("laenge", "dicke", "breite", "hinterschnitt"))
    ang = _num(x.env, _expr(c.get("einfuehrwinkel", 30)), "einfuehrwinkel")
    if not (min(L, t, b, h) > 0 and 10 <= ang <= 60):
        raise CadError("OUT_OF_RANGE", "schnapphaken: Maße müssen positiv sein, Einführwinkel 10 bis 60°", path="baustein")
    land = max(0.3, 0.25 * h)
    ln = h / math.tan(math.radians(ang)) + land
    if ln >= 0.6 * L:
        raise CadError("OUT_OF_RANGE", f"schnapphaken: Nase ({ln:.1f} mm) ist für die Balkenlänge {L:g} mm zu lang",
                       hint="Balken länger, Hinterschnitt kleiner oder Einführwinkel größer", path="baustein/laenge")
    emb = 0.2   # in die Wand eingelassen, damit der Fuß sicher verschmilzt
    pts = [(-t, -emb), (0, -emb), (0, L - ln), (h, L - ln), (h, L - ln + land), (0, L), (-t, L)]
    _profile(c, x, nd, bd, pts, b, "Schnapphaken")
    eps = 1.5 * h * t / (L - ln) ** 2 * 100     # Randdehnung am Fuß, Rechteckbalken konstanter Dicke
    lim = x.rules.get("dehnung_zul")
    txt = f"Schnapphaken {c['id']}: Randdehnung beim Fügen {eps:.1f} % (1,5·h·t/L², wirksame Länge {L - ln:.1f} mm)"
    if lim is None:
        x.notes.append(txt + "; kein Materialrichtwert (Druckauftrag wählen)")
    elif eps > float(lim):
        need = math.sqrt(1.5 * h * t / (float(lim) / 100)) + ln
        x.notes.append(txt + f" > zulässig {float(lim):g} % ({x.rules.get('material')}): ZU STEIF. Balken auf mindestens {need:.1f} mm verlängern "
                             "oder dünner machen, Hinterschnitt verkleinern")
    else:
        x.notes.append(txt + f" ≤ zulässig {float(lim):g} % ({x.rules.get('material')}): in Ordnung")
    x.load(c["part"], "XYZ"[bd[0]], f"Schnapphaken {c['id']}: Balken biegt")


def _rastnase(c: dict[str, Any], x: _Ctx) -> None:
    _need(c, "part", "id", "nase", "gleit", "hoehe", "laenge", "breite")
    nd = _dir(c, "nase")
    gd = _dir(c, "gleit")
    if nd[0] == gd[0]:
        raise CadError("SCHEMA_INVALID", "rastnase: 'gleit' muss quer zur 'nase' liegen", path="baustein/gleit")
    h, ln, b = (_num(x.env, _expr(c[k]), k) for k in ("hoehe", "laenge", "breite"))
    if not min(h, ln, b) > 0 or ln < 2 * h:
        raise CadError("OUT_OF_RANGE", "rastnase: Fußlänge mindestens doppelte Höhe (Rampen höchstens 45° – druckbar ohne Stütze)", path="baustein/laenge")
    emb = 0.2
    top = max(ln / 2 - h, ln / 6)
    pts = [(-emb, -ln / 2), (0, -ln / 2), (h, -top / 2), (h, top / 2), (0, ln / 2), (-emb, ln / 2)]
    _profile(c, x, nd, (gd[0], 1), pts, b, "Rastnase")


def _gewinde(c: dict[str, Any], x: _Ctx) -> None:
    _need(c, "part", "id", "art", "d", "laenge")
    if c["art"] not in ("aussen", "innen"):
        raise CadError("SCHEMA_INVALID", "gewinde: art ist aussen oder innen", path="baustein/art")
    d = _num(x.env, _expr(c["d"]), "d")
    if c.get("steigung") is not None:
        pitch: Any = _expr(c["steigung"])
    elif d in ISO_PITCH:
        pitch = ISO_PITCH[d]
    else:
        raise CadError("SCHEMA_INVALID", f"gewinde: für Durchmesser {d:g} gibt es kein Regelgewinde – 'steigung' angeben",
                       hint="Regelgewinde: " + ", ".join(f"M{k:g}" for k in ISO_PITCH), path="baustein/steigung")
    if c.get("spiel") is not None:
        cl: Any = _expr(c["spiel"])
    elif x.rules.get("spiel_press") is not None:
        cl = float(x.rules["spiel_press"])
        x.notes.append(f"Gewinde {c['id']}: radiales Spiel {cl:g} mm je Partner aus den Konstruktionsregeln (Richtwert)")
    else:
        raise CadError("PROFILE_MISSING", "gewinde: Spiel unbekannt", hint="'spiel' angeben (0 = Nennmaß) oder Druckauftrag wählen")
    pid = c["part"]
    start = not x.has_body(pid)
    op = "cut_thread" if c["art"] == "innen" else ("thread" if start else "add_thread")
    x.feature(pid, {"id": c["id"], "op": op, "label": f"Gewinde M{d:g} ({c['art']})", "diameter": _expr(c["d"]), "pitch": pitch,
                    "length": _expr(c["laenge"]), "at": _vec(c), "axis": c.get("axis", "Z"), "clearance": cl})
    if d < 6:
        x.notes.append(f"Gewinde M{d:g} ist für FDM sehr fein: besser Gewindeeinsatz, Mutterntasche oder selbstschneidende Schraube")


FNS = {"passung": _passung, "federsitz": _federsitz, "clip": _clip, "schnapphaken": _schnapphaken, "rastnase": _rastnase, "gewinde": _gewinde}


def has_macros(raw: Any) -> bool:
    return isinstance(raw, list) and any(isinstance(c, dict) and c.get("op") == "baustein" for c in raw)


def expand(raw: Any, model: Any, rules: dict[str, Any] | None = None) -> tuple[list[Any], list[str]]:
    """Bausteine in gewöhnliche Befehle auflösen. Andere Befehle bleiben unverändert in ihrer Reihenfolge."""
    if not has_macros(raw):
        return raw, []
    x = _Ctx(model, rules)
    for i, c in enumerate(raw):
        if not (isinstance(c, dict) and c.get("op") == "baustein"):
            if isinstance(c, dict) and c.get("op") == "add_parameter":
                x.params.add(str(c.get("id")))
            x.out.append(c)
            continue
        typ = c.get("typ")
        if typ not in FNS:
            raise CadError("SCHEMA_INVALID", f"Unbekannter Baustein '{typ}'", path=f"commands/{i}/typ", hint="Bausteine: " + ", ".join(FNS))
        try:
            FNS[typ](c, x)
        except CadError as e:
            for it in e.issues:
                it.path = f"commands/{i}/" + (it.path or "baustein")
            raise
    return x.out, x.notes
