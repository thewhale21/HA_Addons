"""The add-on's history, in /data/tigo.db (SQLite, kept across updates).

Times are the system's own local time as Tigo gives them ("YYYY-MM-DD HH:MM", days
"YYYY-MM-DD"), so a day is the day the panels saw.

- system_power: the whole system's power by the minute (W): total, base (what the panels
  would make without the optimisers) and reclaimed (what the optimisers won back).
- system_energy: its energy by the day (Wh), the same three.
- panel_energy: each panel's energy by the day (Wh).
- panel_power: each panel's power and reclaimed power (W), every 15 minutes (as Tigo
  keeps them): read as they came, and the past ones read back (src/collector.py).
- weather: how sunny each hour was (src/weather.py): ts the end of the hour (seconds, UTC), W/m2 and degrees C.
- notes: small things to remember (which place the weather's for, how far it's been read).
- done: the days whose history has been read in full (not read again): "day" (energy and
  the system's power), "month" (its days), "panels" (each panel through the day).
"""
from __future__ import annotations

import logging
import os
import sqlite3
import threading
from typing import Iterable, Optional

logger = logging.getLogger(__name__)

SCHEMA = """
CREATE TABLE IF NOT EXISTS system_power (ts TEXT PRIMARY KEY, total REAL, base REAL, reclaimed REAL);
CREATE TABLE IF NOT EXISTS system_energy (day TEXT PRIMARY KEY, total REAL, base REAL, reclaimed REAL);
CREATE TABLE IF NOT EXISTS panel_energy (day TEXT, panel INTEGER, wh REAL, PRIMARY KEY (day, panel));
CREATE TABLE IF NOT EXISTS panel_power (ts TEXT, panel INTEGER, power REAL, reclaimed REAL, PRIMARY KEY (ts, panel));
CREATE TABLE IF NOT EXISTS weather (ts INTEGER PRIMARY KEY, ghi REAL, dni REAL, dhi REAL, temp REAL, kind INTEGER);
CREATE TABLE IF NOT EXISTS notes (name TEXT PRIMARY KEY, value TEXT);
CREATE TABLE IF NOT EXISTS done (day TEXT, kind TEXT, PRIMARY KEY (day, kind));
"""


class Store:
    def __init__(self, path: Optional[str]) -> None:
        """`path` None: in memory (tests, or no /data)."""
        self.path = path
        if path:
            os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
        self._lock = threading.Lock()
        try:
            self._db = self._open()
        except sqlite3.DatabaseError as err:
            if not path or isinstance(err, sqlite3.OperationalError):
                raise  # (not damage: e.g. the disk's full or it can't be written)
            # Damaged (e.g. a failing SD card): kept to one side, and a new one started, or the add-on
            # could never start again. The history's read from Tigo again.
            aside = path + ".damaged"
            logger.warning("The history (%s) is damaged (%s): kept as %s and started again; it's read from Tigo again",
                           path, err, os.path.basename(aside))
            os.replace(path, aside)
            for extra in ("-journal", "-wal", "-shm"):
                if os.path.exists(path + extra):
                    os.remove(path + extra)
            self._db = self._open()

    def _open(self) -> sqlite3.Connection:
        db = sqlite3.connect(self.path or ":memory:", check_same_thread=False)
        try:
            db.executescript(SCHEMA)
            found = db.execute("PRAGMA quick_check(1)").fetchone()
            if found and found[0] != "ok":
                raise sqlite3.DatabaseError(str(found[0]).splitlines()[0])
            db.commit()
        except Exception:
            db.close()
            raise
        return db

    def close(self) -> None:
        with self._lock:
            self._db.close()

    def _write(self, sql: str, rows: Iterable[tuple]) -> int:
        rows = list(rows)
        if not rows:
            return 0
        with self._lock:
            self._db.executemany(sql, rows)
            self._db.commit()
        return len(rows)

    def _read(self, sql: str, args: tuple = ()) -> list[tuple]:
        with self._lock:
            return self._db.execute(sql, args).fetchall()

    # --- writing ---------------------------------------------------------------------

    def put_system_power(self, rows: Iterable[tuple]) -> int:
        """(ts, total, base, reclaimed)"""
        return self._write("INSERT OR REPLACE INTO system_power VALUES (?, ?, ?, ?)", rows)

    def put_system_energy(self, rows: Iterable[tuple]) -> int:
        """(day, total, base, reclaimed)"""
        return self._write("INSERT OR REPLACE INTO system_energy VALUES (?, ?, ?, ?)", rows)

    def put_panel_energy(self, day: str, panels: dict) -> int:
        return self._write("INSERT OR REPLACE INTO panel_energy VALUES (?, ?, ?)",
                           ((day, int(p), float(wh)) for p, wh in panels.items()))

    def put_panel_power(self, ts: str, power: dict, reclaimed: dict) -> int:
        ids = set(power) | set(reclaimed)
        return self._write("INSERT OR REPLACE INTO panel_power VALUES (?, ?, ?, ?)",
                           ((ts, int(p), power.get(p), reclaimed.get(p)) for p in ids))

    def put_weather(self, rows: Iterable[tuple]) -> int:
        """(end of the hour, ghi, dni, dhi, temp, kind): a measured hour isn't written over by a model's."""
        return self._write(
            "INSERT INTO weather VALUES (?, ?, ?, ?, ?, ?) ON CONFLICT (ts) DO UPDATE SET "
            + ", ".join(f"{c} = CASE WHEN excluded.kind >= weather.kind THEN excluded.{c} ELSE weather.{c} END" for c in ("ghi", "dni", "dhi", "kind"))
            + ", temp = COALESCE(excluded.temp, weather.temp)", rows)

    def clear_weather(self) -> None:
        with self._lock:
            self._db.execute("DELETE FROM weather")
            self._db.execute("DELETE FROM notes WHERE name LIKE 'weather:%'")
            self._db.commit()

    def weather(self, start: float, end: float) -> dict:
        """{end of the hour: (ghi, dni, dhi, temp, kind)}"""
        return {r[0]: r[1:] for r in self._read("SELECT * FROM weather WHERE ts >= ? AND ts <= ?", (int(start), int(end)))}

    def weather_span(self) -> Optional[tuple]:
        rows = self._read("SELECT MIN(ts), MAX(ts), COUNT(*), SUM(kind = 2) FROM weather")
        return rows[0] if rows and rows[0][0] else None

    def note(self, name: str) -> Optional[str]:
        rows = self._read("SELECT value FROM notes WHERE name = ?", (name,))
        return rows[0][0] if rows else None

    def set_note(self, name: str, value: str) -> None:
        self._write("INSERT OR REPLACE INTO notes VALUES (?, ?)", [(name, value)])

    def mark_done(self, day: str, kind: str) -> None:
        self._write("INSERT OR REPLACE INTO done VALUES (?, ?)", [(day, kind)])

    def clear_done(self, kind: str) -> None:
        with self._lock:
            self._db.execute("DELETE FROM done WHERE kind = ?", (kind,))
            self._db.commit()

    def is_done(self, day: str, kind: str) -> bool:
        return bool(self._read("SELECT 1 FROM done WHERE day = ? AND kind = ?", (day, kind)))

    # --- reading ---------------------------------------------------------------------

    def system_power(self, day: str) -> list[tuple]:
        """[(ts, total, base, reclaimed)] for the day, by time."""
        return self._read("SELECT ts, total, base, reclaimed FROM system_power WHERE ts >= ? AND ts < ? ORDER BY ts",
                          (day, day + "~"))

    def panel_power(self, day: str, panels: Optional[list] = None) -> list[tuple]:
        """[(ts, panel, power, reclaimed)] for the day, by time."""
        rows = self._read("SELECT ts, panel, power, reclaimed FROM panel_power WHERE ts >= ? AND ts < ? ORDER BY ts",
                          (day, day + "~"))
        if panels is not None:
            keep = {int(p) for p in panels}
            rows = [r for r in rows if r[1] in keep]
        return rows

    def system_energy(self, start: str, end: str) -> list[tuple]:
        """[(day, total, base, reclaimed)] from start to end (days, both included)."""
        return self._read("SELECT day, total, base, reclaimed FROM system_energy WHERE day >= ? AND day <= ? ORDER BY day",
                          (start, end))

    def panel_energy(self, start: str, end: str) -> list[tuple]:
        """[(day, panel, wh)] from start to end."""
        return self._read("SELECT day, panel, wh FROM panel_energy WHERE day >= ? AND day <= ? ORDER BY day",
                          (start, end))

    def done_count(self, kind: str) -> int:
        return self._read("SELECT COUNT(*) FROM done WHERE kind = ?", (kind,))[0][0]

    def day_marks(self) -> dict:
        """{day: something that changes when that day's panel readings or energy do}"""
        out: dict = {}
        for day, n, total in self._read("SELECT day, COUNT(*), ROUND(SUM(wh), 1) FROM panel_energy GROUP BY day"):
            out[day] = f"{n}/{total}"
        for day, total in self._read("SELECT day, ROUND(total) FROM system_energy WHERE total IS NOT NULL"):
            out.setdefault(day, f"s{total}")  # (only the system's: Tigo hasn't each panel's)
        for day, n in self._read("SELECT SUBSTR(ts, 1, 10), COUNT(*) FROM panel_power GROUP BY 1"):
            out[day] = f"{out.get(day, '')}/{n}"
        return out

    def system_quarters(self, day: str) -> list[tuple]:
        """[(minute, W)]: the system's power over each 15 minutes, by its middle."""
        rows = self._read("SELECT (CAST(SUBSTR(ts, 12, 2) AS INTEGER) * 60 + CAST(SUBSTR(ts, 15, 2) AS INTEGER)) / 15, AVG(total) "
                          "FROM system_power WHERE ts >= ? AND ts < ? AND total IS NOT NULL GROUP BY 1", (day, day + "~"))
        return [(q * 15 + 7, w) for q, w in rows]

    def days_without_panels(self) -> list[str]:
        """The days read that have the system's energy, but none of each panel's."""
        return [r[0] for r in self._read("SELECT day FROM system_energy WHERE total > 0 AND day IN (SELECT day FROM done WHERE kind = 'day') "
                                         "AND day NOT IN (SELECT day FROM panel_energy) ORDER BY day")]

    def undo_done(self, days: list, kind: str) -> None:
        self._write("DELETE FROM done WHERE day = ? AND kind = ?", [(d, kind) for d in days])

    def panel_energy_since(self) -> Optional[str]:
        rows = self._read("SELECT MIN(day) FROM panel_energy WHERE wh > 0")
        return rows[0][0] if rows else None

    def best_power(self) -> Optional[tuple]:
        rows = self._read("SELECT ts, total FROM system_power ORDER BY total DESC LIMIT 1")
        return rows[0] if rows else None

    def first_day(self) -> Optional[str]:
        rows = self._read("SELECT MIN(day) FROM (SELECT MIN(day) AS day FROM system_energy WHERE total > 0 "
                          "UNION SELECT MIN(day) FROM panel_energy WHERE wh > 0)")
        return rows[0][0] if rows and rows[0][0] else None

    def panel_power_since(self) -> Optional[str]:
        rows = self._read("SELECT MIN(ts) FROM panel_power")
        return rows[0][0] if rows and rows[0][0] else None

    def counts(self) -> dict:
        out = {}
        for table in ("system_power", "system_energy", "panel_energy", "panel_power", "done"):
            out[table] = self._read(f"SELECT COUNT(*) FROM {table}")[0][0]
        return out
