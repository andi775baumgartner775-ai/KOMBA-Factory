"""Baut die mitgelieferte Laufzeit für das Windows-Paket: desktop/package/{runtime,app}.

- runtime/: relokierbares CPython 3.12 (python-build-standalone, wie von uv verwaltet) plus genau die
  Laufzeitabhängigkeiten aus uv.lock (ohne Entwicklungswerkzeuge). Keine Downloads zur Laufzeit.
- app/: Paket `cadwb` (inkl. gebauter Oberfläche) ohne Tests und Caches.
- LIZENZEN.txt: Lizenzübersicht aus den Paketmetadaten.

Aufruf: uv run python tools/build_package.py
"""
from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "desktop" / "package"
DROP_LIB = {"test", "idlelib", "turtledemo", "ensurepip", "lib2to3", "pydoc_data"}


def base_python() -> Path:
    cfg = (ROOT / ".venv" / "pyvenv.cfg").read_text("utf-8")
    home = next(line.split("=", 1)[1].strip() for line in cfg.splitlines() if line.startswith("home"))
    base = Path(home)
    if not (base / "python.exe").is_file():
        raise SystemExit(f"Basis-Python nicht gefunden: {base}")
    return base


def run(*args: str, **kw: object) -> str:
    print("›", " ".join(args), flush=True)
    return subprocess.run(args, check=True, capture_output=True, text=True, encoding="utf-8", **kw).stdout  # type: ignore[arg-type]


def write_licenses() -> None:
    env = {k: v for k, v in os.environ.items() if not k.startswith(("PYTHON", "VIRTUAL_ENV", "UV_"))}
    env.update({"PYTHONNOUSERSITE": "1"})
    text = licenses(OUT / "runtime" / "python.exe", env)
    for f in (OUT / "LIZENZEN.txt", OUT / "app" / "LIZENZEN.txt"):
        f.write_text(text, "utf-8")


def main() -> None:
    if OUT.exists():
        shutil.rmtree(OUT)
    rt = OUT / "runtime"
    app = OUT / "app"
    base = base_python()
    shutil.copytree(base, rt, ignore=shutil.ignore_patterns("__pycache__", "*.pdb"))
    for d in ("include", "libs", "Scripts"):
        shutil.rmtree(rt / d, ignore_errors=True)
    for d in DROP_LIB:
        shutil.rmtree(rt / "Lib" / d, ignore_errors=True)
    marker = rt / "Lib" / "EXTERNALLY-MANAGED"
    marker.unlink(missing_ok=True)
    req = OUT / "requirements.txt"
    req.write_text(run("uv", "export", "--frozen", "--no-dev", "--no-emit-project", "--no-hashes", "--format",
                       "requirements-txt", cwd=str(ROOT)), "utf-8")
    site = rt / "Lib" / "site-packages"
    run("uv", "pip", "install", "--python", str(rt / "python.exe"), "--target", str(site), "--no-deps", "-r", str(req),
        cwd=str(ROOT))
    shutil.copytree(ROOT / "cadwb", app / "cadwb", ignore=shutil.ignore_patterns("__pycache__", "*.pyc"))
    for f in ("LICENSE", "README.md"):
        if (ROOT / f).exists():
            shutil.copy2(ROOT / f, app / f)
    # Startprüfung mit der Paketlaufzeit, isoliert (keine Benutzer-site, kein venv)
    env = {k: v for k, v in os.environ.items() if not k.startswith(("PYTHON", "VIRTUAL_ENV", "UV_"))}
    env.update({"PYTHONPATH": str(app), "PYTHONNOUSERSITE": "1"})
    probe = run(str(rt / "python.exe"), "-c",
                "import sys, build123d, fastapi, cadwb.service.launcher, cadwb.mcp.server, cadwb.fab.bambu;"
                "from cadwb.geometry.build import kernel_versions; import json;"
                "print(json.dumps({'python': sys.version.split()[0], 'kernel': kernel_versions(), 'prefix': sys.prefix}))",
                env=env, cwd=str(OUT))
    info = json.loads(probe.strip().splitlines()[-1])
    if Path(info["prefix"]).resolve() != rt.resolve():
        raise SystemExit(f"Paketlaufzeit nutzt fremdes Präfix: {info['prefix']}")
    run(str(rt / "python.exe"), "-m", "compileall", "-q", "-j", "0", str(site), str(app), env=env)
    lic = licenses(rt / "python.exe", env)
    (OUT / "LIZENZEN.txt").write_text(lic, "utf-8")
    shutil.copy2(OUT / "LIZENZEN.txt", app / "LIZENZEN.txt")
    size = sum(f.stat().st_size for f in OUT.rglob("*") if f.is_file())
    count = sum(1 for f in OUT.rglob("*") if f.is_file())
    (OUT / "paket.json").write_text(json.dumps({**info, "bytes": size, "files": count}, indent=1), "utf-8")
    print(json.dumps({**info, "MB": round(size / 1e6), "files": count}))


def licenses(py: Path, env: dict[str, str]) -> str:
    code = ("import importlib.metadata as m, json;"
            "out=[];"
            "[out.append((d.metadata['Name'], d.version, d.metadata.get('License-Expression') or "
            "(d.metadata.get('License') or '').split('\\n')[0][:80] or "
            "'; '.join(c.split('::')[-1].strip() for c in (d.metadata.get_all('Classifier') or []) if c.startswith('License')) or "
            "next((' '.join((f.read_text() or '').split()[:3]) + ' (aus Lizenzdatei)' for f in (d.files or []) "
            "if 'licen' in str(f).lower() and f.read_text()), 'unbekannt')))"
            " for d in m.distributions()];"
            "print(json.dumps(sorted(set(out), key=lambda x: x[0].lower())))")
    rows = json.loads(run(str(py), "-c", code, env=env).strip())
    lines = ["KOMBA Factory – Lizenzübersicht der mitgelieferten Komponenten", "",
             f"Python-Laufzeit: CPython {sys.version.split()[0][:4]} (python-build-standalone), PSF-2.0",
             "Desktop-Rahmen: Tauri 2 (MIT/Apache-2.0), WebView2 vom System (nicht mitgeliefert)",
             "CAD-Kern: Open CASCADE Technology über nanocct (LGPL-2.1 mit Ausnahme), build123d (Apache-2.0)",
             "Oberfläche: React (MIT), three.js (MIT)",
             "",
             "Nicht mitgeliefert, nur genutzt wenn lokal installiert:",
             "- Bambu Studio (AGPL-3.0) als Slicing-Engine über die Kommandozeile",
             "- LM Studio und lokale Sprachmodelle (eigene Lizenzen der Modelle) für Geisto",
             "", "Python-Pakete (Name, Version, Lizenzangabe aus den Paketmetadaten):"]
    lines += [f"- {n} {v}: {lic}" for n, v, lic in rows]
    return "\n".join(lines) + "\n"


if __name__ == "__main__":
    write_licenses() if "--nur-lizenzen" in sys.argv else main()
