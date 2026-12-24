"""Settings made on the web page (Settings and Diagnostics › Debug): the
tuning, notifications, "watch only", the seasonal look and the log level. Saved in
/data/settings.json. Add your own: a default in DEFAULTS and a check in
_valid (NUMBERS, BOOLS or LISTS cover most)."""
from __future__ import annotations

import json
import logging
import os
from typing import Callable, Optional

logger = logging.getLogger(__name__)

from src.controller import TUNING_DEFAULTS
from src.manager import LIST_DEFAULTS, MODE_NAMES_DEFAULT
from src.rates import RATE_DEFAULTS
from src.stats import STATS_DEFAULTS

LEVELS = ("debug", "info", "warning", "error")
# key -> (lowest, highest)
NUMBERS = {
    "restart_wait_s": (0, 3600),
    "house_battery_kw": (0, 20),
    "house_grid_kw": (0, 20),
    "export_kw": (0, 50),
    "margin_pct": (0, 20),
    "press_gap_s": (10, 600),
    "charge_stop_s": (0, 900),
    "house_retry_s": (0, 14400),
    "pause_check_s": (10, 900),
    "raise_full_pct": (50, 100),
    "raise_empty_pct": (0, 50),
    "rate_kw": (0, 100),
    "rate_full_kw": (0, 100),
    "rate_full_soc_pct": (0, 100),
    "house_rate_kw": (0, 100),
    "car_rate_kw": (0, 100),
    "capacity_min_span_pct": (2, 100),
    "clean_share_pct": (0, 100),
    "inverter_efficiency_pct": (50, 100),
    "dropout_alert": (0, 50),
}
BOOLS = ("setup_done", "observe_only", "flip_inverter_power", "pause_with_limits", "raise_limits")
LISTS = tuple(LIST_DEFAULTS)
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

DEFAULTS = {
    "log_level": "info",
    "seasons": valid_seasons({}),  # Settings › Seasonal look
    **TUNING_DEFAULTS,
    **RATE_DEFAULTS,
    **STATS_DEFAULTS,
    "observe_only": False,  # decide and log, but don't press the buttons
    "setup_done": True,  # the Overview's Getting started card is finished with (a new install starts it: False)
    "notify_service": "",  # e.g. notify.mobile_app_phone: where notifications go
    # what's sent there (src/log_notify.py): "info" (starts and stops too), "warning", "error" or "none"
    "notify_level": "info",
    "dropout_alert": 0,  # ...and when the car stops discharging by itself this many times in a day (0: never)
    **{k: list(v) for k, v in LIST_DEFAULTS.items()},
    "mode_names": [list(p) for p in MODE_NAMES_DEFAULT],  # Settings › Advanced › Charging mode names
}


def valid_mode_names(value) -> list:
    """Settings › Advanced › Charging mode names: [[the charging mode entity's state, the add-on's name for
    it], ...] (or [{"state", "name"}, ...]); empty rows dropped, the first of a state kept. Raises ValueError."""
    if not isinstance(value, list):
        raise ValueError("mode_names must be a list of [state, name] pairs")
    out, seen = [], set()
    for row in value:
        if isinstance(row, dict):
            row = [row.get("state"), row.get("name")]
        if not isinstance(row, (list, tuple)) or len(row) != 2 or not all(isinstance(v, str) for v in row):
            raise ValueError("mode_names must be a list of [state, name] pairs")
        state, name = row[0].strip(), row[1].strip()
        if not state and not name:
            continue
        if not state or not name:
            raise ValueError("Each charging mode name needs both the state and the name it's read as")
        if len(state) > 120 or len(name) > 40:
            raise ValueError("A charging mode state can be up to 120 characters, its name up to 40")
        if state.lower() in seen:
            continue
        seen.add(state.lower())
        out.append([state, name])
    if len(out) > 30:
        raise ValueError("Up to 30 charging mode names")
    return out


class AppSettings:
    def __init__(self, data_dir: Optional[str] = None, on_change: Optional[Callable[[dict], None]] = None,
                 new_install: bool = False) -> None:
        self._path = os.path.join(data_dir, "settings.json") if data_dir else None
        self.on_change = on_change  # called with what changed
        self.data = dict(DEFAULTS)
        for key, value in self._load().items():
            try:
                self.data.update(self._valid({key: value}))
            except ValueError:
                pass  # an old or bad value: the default stays
        if new_install:  # watch only until you've seen what it would do, with the Getting started card
            self.data.update(observe_only=True, setup_done=False)
            self._save()

    @property
    def log_level(self) -> str:
        return self.data["log_level"]

    def apply_log_level(self) -> None:
        logging.getLogger().setLevel(getattr(logging, self.log_level.upper()))

    @staticmethod
    def _valid(body: dict) -> dict:
        out = {}
        unknown = [k for k in body if k not in DEFAULTS]
        if unknown:
            raise ValueError("Unknown setting: " + ", ".join(unknown))
        if "log_level" in body:
            level = str(body["log_level"] or "").lower()
            if level not in LEVELS:
                raise ValueError("Log level must be one of: " + ", ".join(LEVELS))
            out["log_level"] = level
        for key, (low, high) in NUMBERS.items():
            if key in body:
                try:
                    value = float(body[key])
                except (TypeError, ValueError):
                    raise ValueError(f"{key} must be a number") from None
                if not low <= value <= high:
                    raise ValueError(f"{key} must be between {low:g} and {high:g}")
                out[key] = int(value) if value.is_integer() and key.endswith("_s") else value
        for key in BOOLS:
            if key in body:
                if not isinstance(body[key], bool):
                    raise ValueError(f"{key} must be true or false")
                out[key] = body[key]
        if "notify_service" in body:
            name = str(body["notify_service"] or "").strip()
            if name and not name.startswith("notify."):
                name = "notify." + name
            if name and not name[7:].replace("_", "a").isalnum():
                raise ValueError("The notify service looks like notify.mobile_app_your_phone")
            out["notify_service"] = name
        if "notify_level" in body:
            from src.log_notify import LEVELS as NOTIFY_LEVELS
            level = str(body["notify_level"] or "").lower()
            if level not in NOTIFY_LEVELS:
                raise ValueError("notify_level must be none, error, warning or info")
            out["notify_level"] = level
        for key in LISTS:
            if key in body:
                value = body[key]
                if isinstance(value, str):
                    value = value.split(",")
                if not isinstance(value, list) or not all(isinstance(v, str) for v in value):
                    raise ValueError(f"{key} must be a list of states")
                value = [v.strip() for v in value if v.strip()]
                if not value:
                    raise ValueError(f"{key} needs at least one state")
                out[key] = value
        if "mode_names" in body:
            out["mode_names"] = valid_mode_names(body["mode_names"])
        if "seasons" in body:
            out["seasons"] = valid_seasons(body["seasons"])
        return out

    def update(self, body) -> dict:
        if not isinstance(body, dict):
            raise ValueError("Send a JSON object")
        changes = self._valid(body)
        if not changes:
            raise ValueError("Nothing to change")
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
