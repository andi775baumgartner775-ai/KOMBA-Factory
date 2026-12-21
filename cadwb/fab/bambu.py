"""Anschluss an die lokal installierte Bambu-Studio-Kommandozeile (echte Schichtberechnung).

Grundsätze:
- Bambu Studio wird nicht mitgeliefert (AGPL-3.0); genutzt wird nur eine vorhandene Installation.
- Die Engineversion ist fixiert (PINNED_VERSIONS). Eine andere Version rechnet nur nach bewusster Bestätigung.
- Profile kommen ausschließlich aus den Systemprofilen der Installation. Ihre Vererbungskette wird hier aufgelöst,
  geprüft und als flache Kopie in den Arbeitsordner geschrieben. Profile mit Nachbearbeitungsskripten
  (post_process) werden abgewiesen: kein Profil, Modell oder Agent startet Programme.
- Kein Netzwerk, kein Konto, kein Druckstart. Ausgabe ist eine lokale G-Code-Datei, die nur gelesen wird.
- Werte, die das Profil nicht liefert, werden als fehlend gekennzeichnet und nie erfunden.
"""
from __future__ import annotations

import base64
import ctypes
import hashlib
import json
import math
import os
import re
import subprocess
import sys
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from ..core.errors import CadError

PINNED_VERSIONS = ("02.09.01.70",)
VENDOR = "BBL"
DEFAULT_TIMEOUT = 600.0
# Nur diese Schlüssel dürfen über eine Druckvariante gesetzt werden (bewusst begrenzte, geprüfte Liste).
# Maschine, Bauraum und Düse sind nie überschreibbar: sie kommen nur aus dem gewählten Maschinenprofil.
_OV: list[tuple[str, str, str, str, str, str, Any]] = [
    # key, Profil, Gruppe, Bezeichnung, Einheit, Art, Bereich/Werte
    ("layer_height", "process", "Schicht", "Schichthöhe", "mm", "float", (0.04, 0.6)),
    ("initial_layer_print_height", "process", "Schicht", "Erste Schicht", "mm", "float", (0.05, 0.6)),
    ("wall_loops", "process", "Wände", "Wandlinien", "", "int", (1, 20)),
    ("top_shell_layers", "process", "Wände", "Deckschichten oben", "", "int", (0, 50)),
    ("bottom_shell_layers", "process", "Wände", "Bodenschichten", "", "int", (0, 50)),
    ("sparse_infill_density", "process", "Füllung", "Fülldichte", "%", "percent", (0, 100)),
    ("sparse_infill_pattern", "process", "Füllung", "Füllmuster", "", "enum",
     ("grid", "gyroid", "honeycomb", "line", "rectilinear", "cubic", "triangles", "zig-zag")),
    ("nozzle_temperature", "filament", "Material", "Düsentemperatur", "°C", "int", (150, 350)),
    ("nozzle_temperature_initial_layer", "filament", "Material", "Düsentemperatur erste Schicht", "°C", "int", (150, 350)),
    ("hot_plate_temp", "filament", "Material", "Betttemperatur (Hot Plate)", "°C", "int", (0, 120)),
    ("fan_min_speed", "filament", "Kühlung", "Lüfter min.", "%", "int", (0, 100)),
    ("fan_max_speed", "filament", "Kühlung", "Lüfter max.", "%", "int", (0, 100)),
    ("overhang_fan_speed", "filament", "Kühlung", "Lüfter bei Überhang", "%", "int", (0, 100)),
    ("bridge_speed", "process", "Brücken", "Brückengeschwindigkeit", "mm/s", "float", (1, 500)),
    ("bridge_flow", "process", "Brücken", "Brückenfluss", "", "float", (0.5, 2.0)),
    ("enable_support", "process", "Support", "Stützen erzeugen", "", "enum", ("0", "1")),
    ("support_type", "process", "Support", "Stützenart", "", "enum", ("normal(auto)", "tree(auto)", "normal(manual)", "tree(manual)")),
    ("support_threshold_angle", "process", "Support", "Überhangwinkel für Stützen", "°", "int", (0, 90)),
    ("brim_type", "process", "Haftung", "Rand (Brim)", "", "enum", ("auto_brim", "outer_only", "inner_only", "outer_and_inner", "no_brim")),
    ("brim_width", "process", "Haftung", "Randbreite", "mm", "float", (0, 20)),
]
OVERRIDE_SPEC = {k: {"kind": kind, "group": g, "label": lab, "unit": u, "type": t, "range": r}
                 for k, kind, g, lab, u, t, r in _OV}
OVERRIDABLE = {"process": {k: v["range"] for k, v in OVERRIDE_SPEC.items() if v["kind"] == "process"},
               "filament": {k: v["range"] for k, v in OVERRIDE_SPEC.items() if v["kind"] == "filament"}}
# Schlüssel, die Programme starten oder Dateien außerhalb des Arbeitsordners schreiben könnten.
FORBIDDEN_NONEMPTY = ("post_process",)


def default_exe() -> Path | None:
    env = os.environ.get("KOMBA_FACTORY_BAMBU")
    cands = [Path(env)] if env else []
    for base in (os.environ.get("ProgramFiles"), os.environ.get("ProgramW6432"), r"C:\Program Files"):
        if base:
            cands.append(Path(base) / "Bambu Studio" / "bambu-studio.exe")
    for c in cands:
        if c.is_file():
            return c
    return None


def file_version(exe: Path) -> str:
    """FileVersion aus der Versionsressource der EXE (ohne das Programm zu starten)."""
    if sys.platform != "win32":
        return ""
    ver = ctypes.windll.version  # type: ignore[attr-defined]
    size = ver.GetFileVersionInfoSizeW(str(exe), None)
    if not size:
        return ""
    buf = ctypes.create_string_buffer(size)
    if not ver.GetFileVersionInfoW(str(exe), 0, size, buf):
        return ""
    p = ctypes.c_void_p()
    n = ctypes.c_uint()
    if not ver.VerQueryValueW(buf, "\\", ctypes.byref(p), ctypes.byref(n)):
        return ""
    ffi = ctypes.cast(p, ctypes.POINTER(ctypes.c_uint32 * 13)).contents
    ms, ls = ffi[2], ffi[3]
    return f"{ms >> 16:02d}.{ms & 0xFFFF:02d}.{ls >> 16:02d}.{ls & 0xFFFF:02d}"


@dataclass
class Engine:
    exe: Path
    version: str
    profiles: Path

    @property
    def pinned(self) -> bool:
        return self.version in PINNED_VERSIONS

    def info(self) -> dict[str, Any]:
        return {"name": "Bambu Studio", "version": self.version, "pinned": self.pinned,
                "pinned_versions": list(PINNED_VERSIONS), "exe": str(self.exe), "license": "AGPL-3.0 (nicht mitgeliefert)"}


def find_engine() -> Engine | None:
    exe = default_exe()
    if exe is None:
        return None
    prof = exe.parent / "resources" / "profiles" / VENDOR
    if not prof.is_dir():
        return None
    return Engine(exe, file_version(exe), prof)


def require_engine() -> Engine:
    e = find_engine()
    if e is None:
        raise CadError("ENGINE_MISSING", "Keine lokale Slicing-Engine gefunden (Bambu Studio)",
                       hint="Bambu Studio installieren oder KOMBA_FACTORY_BAMBU auf bambu-studio.exe setzen. "
                            "Schnellprüfung und Export funktionieren ohne Engine.")
    return e


# ---------------------------------------------------------------- Profile

def _read_json(p: Path) -> dict[str, Any]:
    return json.loads(p.read_text("utf-8"))


@dataclass
class Profile:
    kind: str
    name: str
    data: dict[str, Any]
    chain: list[str] = field(default_factory=list)
    fingerprint: str = ""


USER_NAME = r"^[^\\/:*?\"<>|.][^\\/:*?\"<>|]{0,119}$"
MAX_USER_PROFILE = 1024 * 1024


def user_profile_dir(kind: str) -> Path:
    """Eigene (bewusst importierte) Profile im benutzerprivaten Zustandsordner, nie in der Engine-Installation."""
    from ..service.paths import state_dir
    d = state_dir() / "druckprofile" / kind
    d.mkdir(parents=True, exist_ok=True)
    return d


def vendor_dirs(engine: Engine) -> list[Path]:
    """Herstellerordner der Engine: BBL zuerst, dann alle weiteren mitgelieferten (Prusa, Creality, Elegoo, …)."""
    root = engine.profiles.parent
    others = sorted((d for d in root.iterdir() if d.is_dir() and d != engine.profiles and (d / "machine").is_dir()),
                    key=lambda d: d.name.lower()) if root.is_dir() else []
    return [engine.profiles, *others]


def system_file(engine: Engine, kind: str, name: str, vendor: Path | None = None) -> Path | None:
    """Systemprofil suchen. Mit vendor nur in diesem Herstellerordner (Vererbung bleibt im Hersteller)."""
    for d in ([vendor] if vendor is not None else vendor_dirs(engine)):
        f = d / kind / f"{name}.json"
        if f.is_file():
            return f
    return None


def _profile_file(engine: Engine, kind: str, name: str, vendor: Path | None = None) -> tuple[Path | None, str]:
    sysf = system_file(engine, kind, name, vendor)
    if sysf is not None:
        return sysf, "system"
    uf = user_profile_dir(kind) / f"{name}.json"
    return (uf, "eigene") if uf.is_file() else (None, "")


def compat_names(engine: Engine, prof: Profile) -> set[str]:
    """Namen, unter denen eine Maschine kompatibel ist: sie selbst und – bei eigenem Drucker – das erste Systemprofil
    der Kette (nicht weitere Systemvorfahren: eine 0,6-mm-Maschine erbt von 0,4 mm, ist aber nicht dafür freigegeben)."""
    out: set[str] = set()
    for n in prof.chain:
        out.add(n)
        if system_file(engine, prof.kind, n) is not None:
            break
    return out


def resolve_profile(engine: Engine, kind: str, name: str) -> Profile:
    """Löst die Vererbungskette auf (Kind überschreibt Eltern); eigene Profile erben von Systemprofilen."""
    if kind not in ("machine", "process", "filament"):
        raise CadError("SCHEMA_INVALID", f"Unbekannte Profilart {kind}")
    chain: list[tuple[str, dict[str, Any]]] = []
    cur: str | None = name
    h = hashlib.sha256()
    vendor: Path | None = None
    while cur:
        if "/" in cur or "\\" in cur or cur.startswith("."):
            raise CadError("PROFILE_INVALID", f"Ungültiger Profilname {cur!r}")
        p, _origin = _profile_file(engine, kind, cur, vendor)
        if p is None and vendor is not None:  # eigenes Profil erbt evtl. aus anderem Hersteller: einmal global suchen
            p, _origin = _profile_file(engine, kind, cur)
        if p is not None and _origin == "system":
            vendor = p.parent.parent
        if p is None:
            raise CadError("NOT_FOUND", f"Profil {kind} „{cur}“ fehlt (weder installiert noch importiert)", ids=[cur])
        raw = p.read_bytes()
        h.update(raw)
        chain.append((cur, json.loads(raw.decode("utf-8"))))
        cur = (chain[-1][1].get("inherits") or "").replace("/", " ") or None  # Dateinamen der Engine ersetzen "/" durch " "
        if len(chain) > 16:
            raise CadError("PROFILE_INVALID", f"Vererbung von „{name}“ zu tief oder zyklisch")
    merged: dict[str, Any] = {}
    for _, d in reversed(chain):
        merged.update(d)
    if chain[0][1].get("instantiation") != "true":
        raise CadError("PROFILE_INVALID", f"„{name}“ ist eine Basisvorlage und kein auswählbares Profil")
    for k in FORBIDDEN_NONEMPTY:
        v = merged.get(k)
        if v and (v if isinstance(v, str) else any(str(x).strip() for x in v)):
            raise CadError("PROFILE_INVALID", f"Profil „{name}“ enthält ein Nachbearbeitungsskript ({k}) und wird nicht verwendet",
                           hint="KOMBA Factory führt keine Skripte aus Profilen aus")
    merged.pop("inherits", None)
    merged["name"] = name
    return Profile(kind, name, merged, [c for c, _ in chain], h.hexdigest()[:16])


_PRESETS: dict[Any, dict[str, Any]] = {}


def list_presets(engine: Engine) -> dict[str, Any]:
    """Auswählbare Systemprofile (zwischengespeichert, solange Engine und eigene Profile unverändert sind)."""
    import copy
    key = (str(engine.exe), engine.version,
           tuple((k, tuple(sorted((p.name, p.stat().st_mtime_ns) for p in user_profile_dir(k).glob("*.json"))))
                 for k in ("machine", "process", "filament")))
    hit = _PRESETS.get(key)
    if hit is None:
        hit = _list_presets(engine)
        _PRESETS.clear()
        _PRESETS[key] = hit
    return copy.deepcopy(hit)


def _list_presets(engine: Engine) -> dict[str, Any]:
    """Auswählbare Systemprofile mit Kompatibilität (nur Namen, ohne Werte)."""
    out: dict[str, list[dict[str, Any]]] = {"machine": [], "process": [], "filament": []}
    seen: dict[str, set[str]] = {k: set() for k in out}
    for kind, vd in [(k, v) for k in out for v in vendor_dirs(engine)]:
        for p in sorted((vd / kind).glob("*.json")):
            try:
                d = _read_json(p)
            except (OSError, ValueError):
                continue
            if d.get("instantiation") != "true" or p.stem in seen[kind]:
                continue
            seen[kind].add(p.stem)
            # Name = Dateiname (so wird das Profil auch gefunden); der Anzeigename kann Zeichen wie "/" enthalten
            e: dict[str, Any] = {"name": p.stem, "vendor": vd.name}
            if d.get("name") and d["name"] != p.stem:
                e["label"] = d["name"]
            if kind != "machine":
                e["compatible_printers"] = d.get("compatible_printers", [])
            else:
                e["nozzle"] = (d.get("nozzle_diameter") or [None])[0]
            out[kind].append(e)
    for kind in out:  # eigene, bewusst importierte Profile
        for p in sorted(user_profile_dir(kind).glob("*.json")):
            try:
                d = _read_json(p)
                prof = resolve_profile(engine, kind, p.stem)
            except (OSError, ValueError, CadError):
                continue
            e = {"name": p.stem, "origin": "eigene", "inherits": d.get("inherits")}
            if kind != "machine":
                e["compatible_printers"] = prof.data.get("compatible_printers", [])
            else:
                e["nozzle"] = (prof.data.get("nozzle_diameter") or [None])[0]
            out[kind].append(e)
    return out


def import_user_profile(engine: Engine, kind: str, raw: Any, allow_update: bool = False) -> dict[str, Any]:
    """C-06: Drucker-, Prozess- oder Filamentprofil (z. B. aus Bambu Studio exportiert) bewusst übernehmen.

    Muss von einem installierten Profil erben, enthält nur Text-/Listenwerte, kein Nachbearbeitungsskript, verdeckt kein
    Systemprofil. Ein anderer Inhalt unter vorhandenem Namen wird nur mit allow_update ersetzt (bewusster Versionswechsel)."""
    if kind not in ("machine", "process", "filament"):
        raise CadError("SCHEMA_INVALID", f"Unbekannte Profilart {kind}")
    if isinstance(raw, (bytes, str)):
        if len(raw) > MAX_USER_PROFILE:
            raise CadError("INPUT_TOO_LARGE", "Profildatei größer als 1 MiB")
        from ..core.jsonio import loads_strict
        raw = loads_strict(raw if isinstance(raw, str) else raw.decode("utf-8"))
    if not isinstance(raw, dict):
        raise CadError("SCHEMA_INVALID", "Profildatei: JSON-Objekt erwartet")
    name, parent = raw.get("name"), raw.get("inherits")
    if not isinstance(name, str) or not re.fullmatch(USER_NAME, name):
        raise CadError("SCHEMA_INVALID", "Profil braucht einen gültigen Namen (ohne Pfadzeichen)")
    if not isinstance(parent, str) or not parent:
        raise CadError("SCHEMA_INVALID", f"„{name}“ erbt von keinem Profil",
                       hint="Nur Profile übernehmen, die auf einem installierten Systemprofil aufbauen ('inherits')")
    if system_file(engine, kind, name) is not None:
        raise CadError("TARGET_EXISTS", f"„{name}“ ist ein Systemprofil und wird nicht überschrieben", hint="Profil umbenennen")
    for k, v in raw.items():
        if not isinstance(k, str) or not (isinstance(v, str) or (isinstance(v, list) and all(isinstance(x, str) for x in v))):
            raise CadError("SCHEMA_INVALID", f"Profilwert '{k}': nur Text oder Textlisten erlaubt")
    clean = {**raw, "instantiation": "true", "from": "User"}
    f = user_profile_dir(kind) / f"{name}.json"
    old = f.read_bytes() if f.is_file() else None
    new = json.dumps(clean, ensure_ascii=False, indent=1, sort_keys=True).encode("utf-8")
    if old == new:
        return {"name": name, "kind": kind, "state": "unverändert"}
    if old is not None and not allow_update:
        return {"name": name, "kind": kind, "state": "übersprungen",
                "hint": "Ein anderer Stand dieses Profils ist bereits übernommen. Ersetzen nur bewusst (allow_update)."}
    tmp = f.with_suffix(".tmp")
    tmp.write_bytes(new)
    try:
        os.replace(tmp, f)
        try:
            prof = resolve_profile(engine, kind, name)  # Kette, Skriptverbot, Instanziierbarkeit
        except CadError:
            if old is None:
                f.unlink(missing_ok=True)
            else:
                f.write_bytes(old)
            raise
    finally:
        tmp.unlink(missing_ok=True)
    return {"name": name, "kind": kind, "state": "ersetzt" if old is not None else "neu", "chain": prof.chain,
            "fingerprint": prof.fingerprint}


def machine_limits(machine: Profile) -> dict[str, Any]:
    """Bauraum und Sperrflächen aus dem Maschinenprofil. Fehlt ein Wert, bleibt er None (keine Annahme)."""
    d = machine.data

    def pts(v: Any) -> list[list[float]]:
        out = []
        for s in v or []:
            s = str(s).strip()
            if "x" in s:
                a, b = s.split("x", 1)
                try:
                    out.append([float(a), float(b)])
                except ValueError:
                    pass
        return out
    area = pts(d.get("printable_area"))
    try:
        height = float(d.get("printable_height")) if d.get("printable_height") not in (None, "") else None
    except (TypeError, ValueError):
        height = None
    excl = [p for p in pts(d.get("bed_exclude_area")) if p != [0.0, 0.0]]
    return {"area": area, "height": height, "exclude": excl, "source": machine.name}


def process_value(proc: Profile, key: str) -> Any:
    v = proc.data.get(key)
    return v[0] if isinstance(v, list) and len(v) == 1 else v


# ---------------------------------------------------------------- Lauf

def fingerprint(engine: Engine, profiles: list[Profile], overrides: dict[str, Any]) -> str:
    h = hashlib.sha256()
    h.update(engine.version.encode())
    for p in profiles:
        h.update(f"{p.kind}:{p.name}:{p.fingerprint}".encode())
    h.update(json.dumps(overrides, sort_keys=True).encode())
    return h.hexdigest()[:16]


def normalize_override(k: str, v: Any) -> str:
    """Prüft einen überschriebenen Profilwert gegen die erlaubte Liste und gibt ihn in Profilschreibweise zurück."""
    spec = OVERRIDE_SPEC.get(k)
    if spec is None:
        raise CadError("SCHEMA_INVALID", f"Profilwert '{k}' ist nicht überschreibbar",
                       hint="Überschreibbar: " + ", ".join(OVERRIDE_SPEC))
    t, r = spec["type"], spec["range"]
    if t == "enum":
        if str(v) not in r:
            raise CadError("OUT_OF_RANGE", f"{spec['label']}: '{v}' nicht erlaubt", hint="Erlaubt: " + ", ".join(r))
        return str(v)
    try:
        x = float(str(v).rstrip("%").replace(",", "."))
    except ValueError:
        raise CadError("SCHEMA_INVALID", f"{spec['label']}: Zahl erwartet, '{v}' erhalten") from None
    if not math.isfinite(x) or not (r[0] <= x <= r[1]):
        raise CadError("OUT_OF_RANGE", f"{spec['label']}: {x:g} {spec['unit']} außerhalb {r[0]:g} … {r[1]:g}".strip())
    if t == "int":
        if x != int(x):
            raise CadError("SCHEMA_INVALID", f"{spec['label']}: ganze Zahl erwartet")
        return str(int(x))
    if t == "percent":
        return f"{x:g}%"
    return f"{x:g}"


def apply_overrides(proc: Profile, overrides: dict[str, Any], kind: str = "process") -> Profile:
    """Setzt die erlaubten Werte dieses Profils; Listenwerte (je Extruder/Variante) werden einheitlich gesetzt."""
    data = dict(proc.data)
    for k, v in (overrides or {}).items():
        val = normalize_override(k, v)
        if OVERRIDE_SPEC[k]["kind"] != kind:
            continue
        old = data.get(k)
        data[k] = [val] * len(old) if isinstance(old, list) and old else ([val] if kind == "filament" else val)
    return Profile(proc.kind, proc.name, data, proc.chain, proc.fingerprint)


def _kill_tree(pid: int) -> None:
    if sys.platform == "win32":
        subprocess.run(["taskkill", "/F", "/T", "/PID", str(pid)], capture_output=True,
                       creationflags=0x08000000)  # CREATE_NO_WINDOW
    else:
        try:
            os.kill(pid, 9)
        except OSError:
            pass


def run_slice(engine: Engine, work: Path, stls: list[Path], machine: Profile | None, process: Profile | None, filament: Profile | None,
              timeout: float = DEFAULT_TIMEOUT, cancel: Any = None, arrange: bool = False) -> dict[str, Any]:
    """Startet die Engine im Hintergrund (kein Fenster), wartet mit Zeitlimit, liest nur lokale Ausgaben."""
    work.mkdir(parents=True, exist_ok=True)
    out = work / "out"
    out.mkdir(exist_ok=True)
    files = {}
    for p in (machine, process, filament):
        if p is None:   # Projekt-3MF mit eingebetteten Einstellungen erneut schneiden (Gegenprobe)
            continue
        # Dateiname = Profilname: die Engine prüft die Kompatibilität über Namen.
        f = work / f"{p.name}.json"
        d = dict(p.data)
        d["from"] = "system"
        f.write_text(json.dumps(d, ensure_ascii=False, indent=1), "utf-8")
        files[p.kind] = f
    args = [str(engine.exe), "--slice", "0", "--outputdir", str(out), "--export-3mf", "plate.gcode.3mf",
            *(["--load-settings", f"{files['machine']};{files['process']}", "--load-filaments", str(files["filament"])] if files else []),
            *(["--arrange", "1"] if arrange else []), *[str(s) for s in stls]]
    t0 = time.monotonic()
    log = (work / "engine.log").open("wb")
    flags = 0x08000000 | 0x00000200 if sys.platform == "win32" else 0  # CREATE_NO_WINDOW | NEW_PROCESS_GROUP
    proc = subprocess.Popen(args, cwd=str(work), stdin=subprocess.DEVNULL, stdout=log, stderr=subprocess.STDOUT,
                            creationflags=flags)
    try:
        while True:
            try:
                rc = proc.wait(timeout=0.25)
                break
            except subprocess.TimeoutExpired:
                if cancel is not None and cancel():
                    _kill_tree(proc.pid)
                    proc.wait(10)
                    raise CadError("CANCELLED", "Schichtberechnung abgebrochen") from None
                if time.monotonic() - t0 > timeout:
                    _kill_tree(proc.pid)
                    proc.wait(10)
                    raise CadError("TIMEOUT", f"Schichtberechnung nach {timeout:.0f} s abgebrochen",
                                   hint="Kleinere Teile, gröbere Schichthöhe oder höheres Zeitlimit") from None
    finally:
        log.close()
    secs = time.monotonic() - t0
    res_file = out / "result.json"
    result = _read_json(res_file) if res_file.is_file() else {}
    gcodes = sorted(out.glob("plate_*.gcode"))
    if rc != 0 or not gcodes:
        msg = result.get("error_string") or f"Engine beendet mit Code {rc}"
        tail = (work / "engine.log").read_bytes()[-1500:].decode("utf-8", "replace")
        raise CadError("SLICE_FAILED", f"Schichtberechnung fehlgeschlagen: {msg}", hint=tail.strip()[-600:])
    return {"result": result, "gcode": gcodes[0], "seconds": round(secs, 2), "return_code": rc}


# ---------------------------------------------------------------- Auswertung

_HDR = {
    "model_time": re.compile(r"model printing time:\s*([^;]+)"),
    "total_time": re.compile(r"total estimated time:\s*([^;\n]+)"),
    "est_time": re.compile(r"estimated printing time \(normal mode\)\s*=\s*([^;\n]+)"),
    "layers": re.compile(r"total layer number:\s*(\d+)"),
    "length_mm": re.compile(r"total filament length \[mm\]\s*:\s*([\d.]+)"),
    "weight_g": re.compile(r"total filament weight \[g\]\s*:\s*([\d.]+)"),
    "max_z": re.compile(r"max_z_height:\s*([\d.]+)"),
    "engine": re.compile(r"^; (BambuStudio [\d.]+)", re.M),
}
_MOVE = re.compile(r"^G[123]\b")
_AX = re.compile(r"([XYZEIJ])(-?[\d.]+)")

# Engine-Bahnbezeichnung → deutsche Kategorie (Anzeige). Unbekannte bleiben sichtbar unter ihrem Namen.
FEATURE_DE = {
    "Outer wall": "Außenwand", "Inner wall": "Innenwand", "Overhang wall": "Überhangwand",
    "Sparse infill": "Füllung", "Internal solid infill": "Massive Füllung", "Top surface": "Oberseite",
    "Bottom surface": "Unterseite", "Bridge": "Brücke", "Internal Bridge": "Innere Brücke", "Support": "Stütze",
    "Support interface": "Stützkontakt", "Support transition": "Stützübergang", "Skirt": "Schürze", "Brim": "Rand",
    "Floating vertical shell": "Freie Außenhaut", "Gap infill": "Spaltfüllung", "Prime tower": "Reinigungsturm",
    "Custom": "Maschinencode", "Undefined": "Undefiniert", "Travel": "Leerfahrt", "Ironing": "Glätten",
}


def _secs(s: str) -> float | None:
    tot, ok = 0.0, False
    for v, u in re.findall(r"(\d+)\s*([dhms])", s):
        tot += int(v) * {"d": 86400, "h": 3600, "m": 60, "s": 1}[u]
        ok = True
    return tot if ok else None


def parse_gcode(path: Path, filament: Profile | None = None) -> dict[str, Any]:
    """Liest Kopf, Schichten und extrudierende Bahnen je Typ. Koordinaten bleiben Plattenkoordinaten der Engine."""
    head = path.open("r", encoding="utf-8", errors="replace").read(8192)
    info: dict[str, Any] = {}
    for k, rx in _HDR.items():
        m = rx.search(head)
        if m:
            info[k] = m.group(1).strip()
    layers: list[dict[str, Any]] = []
    cur: dict[str, Any] | None = None
    feat = "Undefined"
    x = y = 0.0
    z = 0.0
    seg_buf: dict[str, list[float]] = {}
    ext_by_feat: dict[str, float] = {}
    mode_abs_e = False
    pending_z: float | None = None

    def close_layer() -> None:
        if cur is not None:
            cur["segments"] = {k: v for k, v in seg_buf.items() if v}
            layers.append(cur)

    with path.open("r", encoding="utf-8", errors="replace") as fh:
        for line in fh:
            if line.startswith(";"):
                if line.startswith("; CHANGE_LAYER"):
                    close_layer()
                    seg_buf = {}
                    cur = {"index": len(layers), "z": None, "height": None}
                elif line.startswith("; Z_HEIGHT:") and cur is not None:
                    cur["z"] = float(line.split(":", 1)[1])
                elif line.startswith("; LAYER_HEIGHT:") and cur is not None:
                    cur["height"] = float(line.split(":", 1)[1])
                elif line.startswith("; FEATURE:"):
                    feat = line.split(":", 1)[1].strip()
                continue
            if line.startswith("M82"):
                mode_abs_e = True
                continue
            if line.startswith("M83"):
                mode_abs_e = False
                continue
            if not _MOVE.match(line):
                continue
            code = line.split(";", 1)[0]
            ax = dict(_AX.findall(code))
            nx = float(ax["X"]) if "X" in ax else x
            ny = float(ax["Y"]) if "Y" in ax else y
            if "Z" in ax:
                pending_z = float(ax["Z"])
                z = pending_z
            e = float(ax["E"]) if "E" in ax else 0.0
            if not mode_abs_e and e > 0 and cur is not None and (nx != x or ny != y):
                seg_buf.setdefault(feat, []).extend((x, y, nx, ny))
                ext_by_feat[feat] = ext_by_feat.get(feat, 0.0) + e
            x, y = nx, ny
    close_layer()
    feats = sorted({f for L in layers for f in L["segments"]})
    length = float(info["length_mm"]) if "length_mm" in info else None
    weight_engine = float(info["weight_g"]) if "weight_g" in info else None
    weight = None
    weight_src = "fehlt"
    if weight_engine and weight_engine > 0:
        weight, weight_src = weight_engine, "Engine"
    elif length is not None and filament is not None:
        try:
            dens = float(process_value(filament, "filament_density"))
            dia = float(process_value(filament, "filament_diameter"))
            if dens > 0 and dia > 0:
                weight = round(length * math.pi * (dia / 2) ** 2 / 1000.0 * dens, 2)
                weight_src = f"berechnet: Länge × Querschnitt ({dia} mm) × Dichte {dens} g/cm³ aus Profil „{filament.name}“"
        except (TypeError, ValueError):
            pass
    return {
        "engine_header": info.get("engine"),
        "layers": layers,
        "layer_count": len(layers),
        "header_layer_count": int(info["layers"]) if "layers" in info else None,
        "max_z": float(info["max_z"]) if "max_z" in info else None,
        "model_time_s": _secs(info.get("model_time", "")),
        "total_time_s": _secs(info.get("total_time", "") or info.get("est_time", "")),
        "filament_length_mm": length,
        "weight_g": weight,
        "weight_source": weight_src,
        "features": feats,
        "extrusion_mm_by_feature": {k: round(v, 2) for k, v in sorted(ext_by_feat.items())},
    }


def first_layer_with(layers: list[dict[str, Any]], feature: str) -> dict[str, Any] | None:
    for L in layers:
        if feature in L["segments"]:
            return {"index": L["index"], "z": L["z"]}
    return None


def encode_layer(layer: dict[str, Any]) -> dict[str, Any]:
    import array
    segs = {}
    for k, v in layer["segments"].items():
        a = array.array("f", v)
        segs[k] = base64.b64encode(a.tobytes()).decode()
    return {"index": layer["index"], "z": layer["z"], "height": layer["height"], "segments": segs}
