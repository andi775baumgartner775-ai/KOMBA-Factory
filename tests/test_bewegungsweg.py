"""Vision §4: Bewegungsweg lückenlos statt nur an Stellungen (gründlicher Bericht)."""
from cadwb.service.worker import InProcessEngine


def _modell(spalt: float, gegen: float = 30.0):
    # Fester Block, daneben ein Klappenbalken, der sich um Z dreht und am Block vorbeistreicht.
    return {"schema_version": 1, "units": "mm", "parameters": {},
            "parts": [{"id": "block", "label": "Block", "features": [{"id": "b", "op": "box", "size": [10, 10, 10], "at": [20, -5, 0]}]},
                      {"id": "arm", "label": "Arm", "features": [{"id": "a", "op": "box", "size": [20 - spalt, 4, 10], "at": [0, -2, 0]}]}],
            "tests": [{"id": "weg", "type": "kollisionsfrei", "gelenk": "dreh", "von": 0, "bis": gegen}],
            "assembly": {"joints": [{"id": "dreh", "type": "revolute", "child": "arm", "axis": "Z", "origin": [0, 0, 0], "min": -90, "max": 90}]}}


def _weg(rep):
    return next(c for c in rep["checks"] if c.get("test") == "weg")


def test_normaler_bericht_nennt_stellungen_ohne_beweis():
    rep = InProcessEngine().call("report", model_data=_modell(0.5))
    c = _weg(rep)
    assert c["status"] == "pass" and "Stellungen" in c["message"] and "weg" not in c


def test_gruendlich_belegt_den_weg_lueckenlos():
    c = _weg(InProcessEngine().call("report", model_data=_modell(0.5), gruendlich=True))
    assert c["status"] == "pass", c
    assert c["weg"]["lueckenlos"] is True, c["weg"]
    assert 0.35 <= c["weg"]["min_abstand"] <= 0.5  # die äußere Ecke des Arms streicht näher vorbei als die Stirnfläche
    assert "lückenlos" in c["message"]


def test_beruehrung_wird_als_gleitkontakt_ausgewiesen():
    c = _weg(InProcessEngine().call("report", model_data=_modell(0.0, 0.0001), gruendlich=True))
    assert c["status"] == "pass"
    assert c["weg"]["gleitkontakt"] == [["arm", "block"]] and c["weg"]["lueckenlos"] is False
    assert "Gleitkontakt" in c["message"]


def test_kollision_zwischen_stichproben_wird_gefunden():
    # Schmaler Zahn, der nur zwischen zwei Stichproben in den Weg ragt: Stichproben verfehlen ihn, der Nachweis nicht.
    m = _modell(0.5, 90)
    m["parts"][0]["features"] = [{"id": "b", "op": "box", "size": [0.4, 0.4, 10], "at": [13.6, 6.3, 0]}]
    m["tests"][0]["schritte"] = 2
    stich = _weg(InProcessEngine().call("report", model_data=m))
    assert stich["status"] == "pass"   # Stichproben bei 0°, 45°, 90° treffen den Zahn nicht
    c = _weg(InProcessEngine().call("report", model_data=m, gruendlich=True))
    assert c["status"] == "fail" and c["collision"]["b"] == "block" and 0 < c["collision"]["q"] < 45, c


def test_duenner_zahn_zwischen_rasterstellungen():
    # Zahn bei etwa 25° (zwischen den 10°-Rasterstellungen 20° und 30°), schmaler als ein Grad
    import math
    m = _modell(0.5, 90)
    r = 15.0
    x, y = r * math.cos(math.radians(25)), r * math.sin(math.radians(25))
    m["parts"][0]["features"] = [{"id": "b", "op": "box", "size": [0.15, 0.15, 10], "at": [round(x, 4), round(y, 4), 0]}]
    m["tests"][0]["schritte"] = 2
    c = _weg(InProcessEngine().call("report", model_data=m, gruendlich=True))
    assert c["status"] == "fail" and 15 <= c["collision"]["q"] <= 30, c  # Arm ist 4 mm breit: Berührung ab etwa 17°
