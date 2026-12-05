"""Settings made on the web page rather than in the add-on's options: the
log level (Diagnostics › Debug) and the seasonal look (Settings). Saved in /data/settings.json.
Add your own: a default in DEFAULTS, a check in _valid, a property."""
from __future__ import annotations

import json
import logging
import os
from typing import Callable, Optional

logger = logging.getLogger(__name__)

LEVELS = ("debug", "info", "warning", "error")
# Settings › Seasonal look: a theme for each month (src/static/index.html, SEASONS), and the
# month each shows in (0: off). Two in a month: the first here shows.
SEASON_DEFAULTS = {"newyear": 1, "valentine": 2, "spring": 3, "easter": 4, "bluebells": 5, "midsummer": 6,
                   "seaside": 7, "meteors": 8, "harvest": 9, "halloween": 10, "bonfire": 11, "christmas": 12}


SEASON_PARTS = ("cards", "now", "scene")


def valid_seasons(value) -> dict:
    """{"on": bool, "months": {theme: 0-12}, "cards": bool, "now": bool, "scene": bool}, with any theme
    not given at its default month. cards / now / scene: the seasonal extras (a picture on each card,
    one by Now on a timeline, a scene at the bottom of the page), each on unless false."""
    if not isinstance(value, dict):
        raise ValueError("seasons must be an object: {on, months}")
    on = value.get("on", True)
    if not isinstance(on, bool):
        raise ValueError("seasons.on must be true or false")
    months = value.get("months") or {}
    if not isinstance(months, dict):
        raise ValueError("seasons.months must be an object: {theme: month}")
    out = dict(SEASON_DEFAULTS)
    for theme, month in months.items():
        if theme not in SEASON_DEFAULTS:
            raise ValueError(f"Unknown seasonal theme: {theme}")
        if isinstance(month, bool) or not isinstance(month, int) or not 0 <= month <= 12:
            raise ValueError("A seasonal theme's month is 1 to 12, or 0 for off")
        out[theme] = month
    parts = {}
    for k in SEASON_PARTS:
        v = value.get(k, True)
        if not isinstance(v, bool):
            raise ValueError(f"seasons.{k} must be true or false")
        parts[k] = v
    return {"on": on, "months": out, **parts}

DEFAULTS = {"log_level": "info", "seasons": valid_seasons({})}


class AppSettings:
    def __init__(self, data_dir: Optional[str] = None, on_change: Optional[Callable[[dict], None]] = None) -> None:
        self._path = os.path.join(data_dir, "settings.json") if data_dir else None
        self.on_change = on_change  # called with what changed
        self.data = dict(DEFAULTS)
        for key, value in self._load().items():
            try:
                self.data.update(self._valid({key: value}))
            except ValueError:
                pass  # an old or bad value: the default stays

    @property
    def log_level(self) -> str:
        return self.data["log_level"]

    def apply_log_level(self) -> None:
        logging.getLogger().setLevel(getattr(logging, self.log_level.upper()))

    @staticmethod
    def _valid(body: dict) -> dict:
        out = {}
        if "log_level" in body:
            level = str(body["log_level"] or "").lower()
            if level not in LEVELS:
                raise ValueError("Log level must be one of: " + ", ".join(LEVELS))
            out["log_level"] = level
        if "seasons" in body:
            out["seasons"] = valid_seasons(body["seasons"])
        return out

    def update(self, body) -> dict:
        if not isinstance(body, dict):
            raise ValueError("Send a JSON object")
        changes = self._valid(body)
        if not changes:
            raise ValueError("Nothing to change: " + ", ".join(DEFAULTS))
        self.data.update(changes)
        self._save()
        if "log_level" in changes:
            self.apply_log_level()  # straight away, from the web page or the API
        if self.on_change is not None:
            self.on_change(changes)
        return dict(self.data)

    def _load(self) -> dict:
        if not self._path:
            return {}
        try:
            with open(self._path, encoding="utf-8") as f:
                data = json.load(f)
            return data if isinstance(data, dict) else {}
        except FileNotFoundError:
            return {}
        except Exception:
            logger.warning("Settings %s are unreadable: using the defaults", self._path)
            return {}

    def _save(self) -> None:
        if not self._path:
            return
        try:
            tmp = self._path + ".tmp"
            with open(tmp, "w", encoding="utf-8") as f:
                json.dump(self.data, f, indent=1)
            os.replace(tmp, self._path)
        except Exception:
            logger.warning("Could not save the settings", exc_info=True)
