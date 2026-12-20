"""Hilfswerkzeug: Zeilen der Abnahmematrix setzen und Status zählen.

python tools/abnahme.py rows.json   (Liste von {"id", "status", "test", "result", "risk"})
python tools/abnahme.py             (nur zählen)
"""
from __future__ import annotations

import collections
import json
import re
import sys
from pathlib import Path

DOC = Path(__file__).resolve().parents[1] / "docs" / "ABNAHME.md"
STATUS = ("offen", "teil", "bestanden", "real-offen", "blockiert")


def set_rows(rows: list[dict]) -> None:
    lines = DOC.read_text(encoding="utf-8").split("\n")
    for r in rows:
        assert r["status"] in STATUS, r
        idx = [i for i, l in enumerate(lines) if l.startswith(f"| {r['id']} |")]
        assert len(idx) == 1, r["id"]
        cells = lines[idx[0]].split(" | ")
        crit = cells[1]
        lines[idx[0]] = f"| {r['id']} | {crit} | {r['status']} | {r.get('test', '')} | {r.get('result', '')} | {r.get('risk', '')} |"
    DOC.write_text("\n".join(lines), encoding="utf-8")


def count() -> collections.Counter:
    c: collections.Counter = collections.Counter()
    for l in DOC.read_text(encoding="utf-8").split("\n"):
        m = re.match(r"^\| [A-Z]+-[A-Z0-9-]+ \| .*? \| (" + "|".join(STATUS) + r") \|", l)
        if m:
            c[m.group(1)] += 1
    return c


if __name__ == "__main__":
    if len(sys.argv) > 1:
        set_rows(json.loads(Path(sys.argv[1]).read_text(encoding="utf-8")))
    print(dict(count()), sum(count().values()))
