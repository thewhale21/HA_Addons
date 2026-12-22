"""Settings made on the web page that used to be add-on options: the log
level (Diagnostics › Debug) and continuing a session after a restart
(Settings › Controls). Saved in settings.json in the data folder. The max
current is saved separately (src/persistence.py, current_setting.json)."""
from __future__ import annotations

import logging
from typing import Callable, Optional

LEVELS = ("debug", "info", "warning", "error")
# Settings › Seasonal look: a theme for each month (src/static/index.html, SEASONS), and the
# month each shows in (0: off). Two in a month: the first here shows.
SEASON_DEFAULTS = {"newyear": 1, "valentine": 2, "spring": 3, "easter": 4, "bluebells": 5, "midsummer": 6,
                   "seaside": 7, "meteors": 8, "harvest": 9, "halloween": 10, "bonfire": 11, "christmas": 12}


SEASON_PARTS = ("cards", "now", "scene")


def valid_seasons(value) -> dict:
    """{"on": bool, "months": {theme: 0-12}, "cards": bool, "now": bool, "scene": bool}, with any theme
    not given at its default month. cards / now / scene: the seasonal extras (a picture on each card,
    one by Now on the Overview timeline, a scene at the bottom of the page), each on unless false."""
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

DEFAULTS = {"log_level": "info", "continue_session": True, "seasons": valid_seasons({}),
            "setup_done": False}  # the Overview's Getting started card is finished with (or hidden)


class AppSettings:
    def __init__(self, persistence=None, on_change: Optional[Callable[[dict], None]] = None) -> None:
        self._persistence = persistence
        self.on_change = on_change  # called with what changed
        self.data = dict(DEFAULTS)
        saved = persistence.load_app_settings() if persistence is not None else {}
        for key, value in (saved or {}).items():
            try:
                self.data.update(self._valid({key: value}))
            except ValueError:
                pass

    @property
    def log_level(self) -> str:
        return self.data["log_level"]

    @property
    def continue_session(self) -> bool:
        return self.data["continue_session"]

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
        if "continue_session" in body:
            if not isinstance(body["continue_session"], bool):
                raise ValueError("continue_session must be true or false")
            out["continue_session"] = body["continue_session"]
        if "setup_done" in body:
            if not isinstance(body["setup_done"], bool):
                raise ValueError("setup_done must be true or false")
            out["setup_done"] = body["setup_done"]
        if "seasons" in body:
            out["seasons"] = valid_seasons(body["seasons"])
        return out

    def update(self, body) -> dict:
        if not isinstance(body, dict):
            raise ValueError("Send a JSON object")
        changes = self._valid(body)
        if not changes:
            raise ValueError("Nothing to change: log_level, continue_session, seasons or setup_done")
        self.data.update(changes)
        if self._persistence is not None:
            self._persistence.save_app_settings(self.data)
        if self.on_change is not None:
            self.on_change(changes)
        return dict(self.data)
