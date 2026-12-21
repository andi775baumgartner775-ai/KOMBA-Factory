"""Lokaler Speicher des MakerWorld-Bereichs (sqlite im Zustandsordner, nie im Repo)."""
from __future__ import annotations

import datetime as _dt
import json
import secrets
import sqlite3
import threading
from pathlib import Path
from typing import Any

from ..core.errors import CadError

ARTEN = ("quelle", "beobachtung", "wettbewerb", "idee", "auftrag", "modell", "messung", "ertrag")

EINSTELLUNGEN = {
    "tag_limit": 10,
    "tag_limit_stand": "unbestätigt: Forenberichte nennen 10 Tags je Modell (2026); vor dem Upload im Creator Center prüfen",
    "drucker": "Bambu Lab X2D",
    "duese": "0.4",
    "material": "PETG",
    "reserve_h": 24,
    "fotos_h": 2,
    "test_h": 1,
    "benachrichtigen": True,
    "auftrag_ordner": "",
}


def jetzt() -> str:
    return _dt.datetime.now().astimezone().isoformat(timespec="seconds")


class Store:
    _default: "Store | None" = None
    _lock = threading.Lock()

    def __init__(self, path: Path):
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self._m = threading.RLock()
        with self._db() as db:
            db.execute("CREATE TABLE IF NOT EXISTS dinge (art TEXT, id TEXT, data TEXT, created TEXT, updated TEXT, PRIMARY KEY (art, id))")
            db.execute("CREATE TABLE IF NOT EXISTS einstellungen (k TEXT PRIMARY KEY, v TEXT)")

    @classmethod
    def default(cls) -> "Store":
        from ..service.paths import state_dir
        with cls._lock:
            p = state_dir() / "makerworld.sqlite"
            if cls._default is None or cls._default.path != p:
                cls._default = Store(p)
            return cls._default

    def _db(self) -> sqlite3.Connection:
        return sqlite3.connect(str(self.path), timeout=10)

    def liste(self, art: str) -> list[dict[str, Any]]:
        self._art(art)
        with self._db() as db:
            rows = db.execute("SELECT id, data, created, updated FROM dinge WHERE art=? ORDER BY created, rowid", (art,)).fetchall()
        return [{**json.loads(d), "id": i, "erstellt": c, "geaendert": u} for i, d, c, u in rows]

    def hole(self, art: str, did: str) -> dict[str, Any]:
        self._art(art)
        with self._db() as db:
            r = db.execute("SELECT data, created, updated FROM dinge WHERE art=? AND id=?", (art, did)).fetchone()
        if r is None:
            raise CadError("NOT_FOUND", f"{art} '{did}' nicht gefunden", ids=[did])
        return {**json.loads(r[0]), "id": did, "erstellt": r[1], "geaendert": r[2]}

    def speichern(self, art: str, data: dict[str, Any], did: str | None = None) -> dict[str, Any]:
        self._art(art)
        d = {k: v for k, v in data.items() if k not in ("id", "erstellt", "geaendert")}
        raw = json.dumps(d, ensure_ascii=False)
        if len(raw) > 2_000_000:
            raise CadError("INPUT_TOO_LARGE", "Eintrag zu groß")
        with self._m, self._db() as db:
            if did is None:
                did = f"{art[:2]}_{secrets.token_hex(5)}"
                db.execute("INSERT INTO dinge VALUES (?,?,?,?,?)", (art, did, raw, jetzt(), jetzt()))
            else:
                cur = db.execute("UPDATE dinge SET data=?, updated=? WHERE art=? AND id=?", (raw, jetzt(), art, did))
                if cur.rowcount == 0:
                    db.execute("INSERT INTO dinge VALUES (?,?,?,?,?)", (art, did, raw, jetzt(), jetzt()))
        return self.hole(art, did)

    def aendern(self, art: str, did: str, **kw: Any) -> dict[str, Any]:
        with self._m:
            d = self.hole(art, did)
            d.update(kw)
            return self.speichern(art, d, did)

    def loeschen(self, art: str, did: str) -> None:
        self._art(art)
        with self._db() as db:
            db.execute("DELETE FROM dinge WHERE art=? AND id=?", (art, did))

    def einstellungen(self) -> dict[str, Any]:
        with self._db() as db:
            rows = dict(db.execute("SELECT k, v FROM einstellungen").fetchall())
        return {**EINSTELLUNGEN, **{k: json.loads(v) for k, v in rows.items() if k in EINSTELLUNGEN}}

    def einstellen(self, werte: dict[str, Any]) -> dict[str, Any]:
        bad = [k for k in werte if k not in EINSTELLUNGEN]
        if bad:
            raise CadError("SCHEMA_INVALID", f"Unbekannte Einstellung: {', '.join(bad)}")
        if "tag_limit" in werte and not (1 <= int(werte["tag_limit"]) <= 50):
            raise CadError("OUT_OF_RANGE", "Tag-Limit 1–50")
        with self._db() as db:
            for k, v in werte.items():
                db.execute("INSERT OR REPLACE INTO einstellungen VALUES (?,?)", (k, json.dumps(v)))
        return self.einstellungen()

    @staticmethod
    def _art(art: str) -> None:
        if art not in ARTEN:
            raise CadError("SCHEMA_INVALID", f"Unbekannte Art '{art}'")
