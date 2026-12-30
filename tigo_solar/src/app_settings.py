"""Settings made on the web page rather than in the add-on's options: the weather, which way the
strings face, the warnings, the price of a kWh and the log level. Saved in /data/settings.json.
Add your own: a default in DEFAULTS, a check in _valid, a property."""
from __future__ import annotations

import copy
import json
import logging
import os
import re
from typing import Callable, Optional

logger = logging.getLogger(__name__)

LEVELS = ("debug", "info", "warning", "error")
SENSITIVITIES = ("low", "normal", "high")
DEFAULTS = {
    "log_level": "info",
    "weather": None,  # read the weather from Open-Meteo: True, False, or None (not asked yet)
    "location": None,  # [latitude, longitude], or None: Home Assistant's
    "planes": {},  # string -> {"facing": degrees, "tilt": degrees} where it's set (else it's learned)
    "alerts": True,  # warn when a panel stops performing (a notification in Home Assistant)
    "notify": [],  # ... and to these too (notify services, e.g. "mobile_app_phone")
    "sensitivity": "normal",
    "muted": [],  # panels (IDs) not warned about
    "report": False,  # a message with each month's figures
    "price": None,  # what a kWh is worth
}


def _number(value, low: float, high: float, what: str) -> float:
    try:
        v = float(value)
    except (TypeError, ValueError):
        v = float("nan")
    if isinstance(value, bool) or not low <= v <= high:
        raise ValueError(f"{what} must be a number from {low:g} to {high:g}")
    return v


class AppSettings:
    def __init__(self, data_dir: Optional[str] = None, on_change: Optional[Callable[[dict], None]] = None) -> None:
        self._path = os.path.join(data_dir, "settings.json") if data_dir else None
        self.on_change = on_change  # called with what changed
        self.data = copy.deepcopy(DEFAULTS)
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
        for key in ("alerts", "report", "weather"):
            if key in body:
                if not isinstance(body[key], bool) and not (key == "weather" and body[key] is None):
                    raise ValueError(f"{key} must be true or false")
                out[key] = body[key]
        if "location" in body:
            v = body["location"]
            if v is not None and (not isinstance(v, (list, tuple)) or len(v) != 2):
                raise ValueError("The location must be a latitude and a longitude")
            out["location"] = None if v is None else [_number(v[0], -90, 90, "The latitude"), _number(v[1], -180, 180, "The longitude")]
        if "planes" in body:
            v = body["planes"]
            if not isinstance(v, dict) or len(v) > 100 or any(not isinstance(x, dict) for x in v.values()):
                raise ValueError("The strings' directions must be an object")
            out["planes"] = {str(k)[:100]: {"facing": _number(x.get("facing"), 0, 360, "The direction") % 360, "tilt": _number(x.get("tilt"), 0, 90, "The tilt")} for k, x in v.items()}
        if "notify" in body:
            v = body["notify"]
            if not isinstance(v, list) or len(v) > 20 or any(not isinstance(x, str) or not re.fullmatch(r"[a-z0-9_]{1,200}", x) for x in v):
                raise ValueError("notify must be a list of Home Assistant's notify services")
            out["notify"] = list(dict.fromkeys(v))
        if "sensitivity" in body:
            if body["sensitivity"] not in SENSITIVITIES:
                raise ValueError("Sensitivity must be one of: " + ", ".join(SENSITIVITIES))
            out["sensitivity"] = body["sensitivity"]
        if "muted" in body:
            v = body["muted"]
            if not isinstance(v, list) or len(v) > 1000 or any(isinstance(x, bool) or not isinstance(x, int) for x in v):
                raise ValueError("muted must be a list of panel IDs")
            out["muted"] = sorted(set(v))
        if "price" in body:
            v = body["price"]
            out["price"] = None if v in (None, "") else _number(v, 0, 1000, "The price")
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
