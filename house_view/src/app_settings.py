"""Settings made on the web page rather than in the add-on's options: the
log level (Diagnostics › Debug), the seasonal look, and which lights are in which room (Settings). Saved in /data/settings.json.
Add your own: a default in DEFAULTS, a check in _valid, a property."""
from __future__ import annotations

import json
import logging
import os
import re
from typing import Callable, Optional

from src.appliances import valid_appliances
from src.controls import valid_climate
from src.lights import valid_rooms
from src.links import valid_cameras, valid_car_stats, valid_energy, valid_parts, valid_things
from src.pages import valid_pages
from src.weather import valid_weather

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

CAR_DOMAINS = ("device_tracker", "person", "binary_sensor", "input_boolean")  # home, or on: it's here


def valid_cars(value) -> dict:
    """{a car's id in the house file: the entity that says it's home}. Raises ValueError."""
    if not isinstance(value, dict) or len(value) > 40:
        raise ValueError("cars must be an object: {car: entity}")
    for car, entity in value.items():
        if not re.fullmatch(r"[a-z0-9_]{1,40}", str(car)):
            raise ValueError(f"Unknown car: {car}")
        if not isinstance(entity, str) or not re.fullmatch(r"[a-z_]+\.[a-z0-9_]+", entity) or entity.split(".", 1)[0] not in CAR_DOMAINS:
            raise ValueError(f"{entity} isn't a device tracker, person, binary sensor or input boolean")
    return dict(value)


TABLET = {"turn": True, "after": 60, "dim": True, "from": "22:00", "to": "07:00", "bell": True}


def valid_tablet(value) -> dict:
    """What a card with `tablet: true` does while it's left alone, with anything not given as usual. Raises ValueError."""
    if not isinstance(value, dict) or set(value) - set(TABLET):
        raise ValueError("tablet must be an object: {turn, after, dim, from, to, bell}")
    out = {**TABLET, **value}
    if not all(isinstance(out[k], bool) for k in ("turn", "dim", "bell")):
        raise ValueError("tablet: turn, dim and bell are true or false")
    if isinstance(out["after"], bool) or not isinstance(out["after"], int) or not 10 <= out["after"] <= 3600:
        raise ValueError("tablet: after is 10 to 3600 seconds")
    if not all(isinstance(out[k], str) and re.fullmatch(r"([01][0-9]|2[0-3]):[0-5][0-9]", out[k]) for k in ("from", "to")):
        raise ValueError("tablet: from and to are times, e.g. 22:00")
    return out


DECOR = ("season", "on", "off")  # decorations: up at their time of year, always, or never
DAYLIGHT = ("sun", "day", "evening")  # as it is outside, always day, always evening

# rooms: which lights are in which room, by the room's id (so it's kept when the house file changes);
# facing: what the front of the house looks at, in degrees from north (None: as the house file says);
# climate: where each thermostat is: a room's id, or "*" for the whole house (src/controls.py);
# cars: what says each car is home, by the car's id in the house file; car_stats: its battery, charging
# and other readings (src/links.py);
# cameras: which camera, motion sensors and doorbell each camera drawn is, by its id there;
# pages: the dashboard a room opens, by the room's id (src/pages.py); tap: what tapping a room does,
# its panel first ("panel") or straight to that dashboard ("page");
# things: what else is in each room; parts: what moves each door, window, blind...; energy: the readings
# (src/links.py); appliances: what says each one's running, and each robot vacuum (src/appliances.py);
# control: whether the page and the card can turn things on and off, or only show them;
# see_in: whether the windows can be seen in through;
# clock: the time and date over the picture; weather: "auto", "off" or the weather entity it's from (src/weather.py);
# tablet: how a card on a wall tablet behaves while nobody's using it;
# start: what it opens on ("house", "all" or a floor's id)
DEFAULTS = {"log_level": "info", "seasons": valid_seasons({}), "rooms": {}, "climate": {}, "cars": {}, "car_stats": {}, "cameras": {}, "pages": {}, "tap": "panel",
            "things": {}, "parts": {}, "energy": {}, "appliances": {}, "control": True,
            "daylight": "sun", "facing": None, "start": "house", "decor": "season", "see_in": True, "clock": False, "weather": "auto", "tablet": dict(TABLET)}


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
        if "rooms" in body:
            out["rooms"] = valid_rooms(body["rooms"])
        if "climate" in body:
            out["climate"] = valid_climate(body["climate"])
        if "cars" in body:
            out["cars"] = valid_cars(body["cars"])
        if "car_stats" in body:
            out["car_stats"] = valid_car_stats(body["car_stats"])
        if "cameras" in body:
            out["cameras"] = valid_cameras(body["cameras"])
        if "pages" in body:
            out["pages"] = valid_pages(body["pages"])
        if "tap" in body:
            if body["tap"] not in ("panel", "page"):
                raise ValueError("tap must be panel or page")
            out["tap"] = body["tap"]
        for key, check in (("things", valid_things), ("parts", valid_parts), ("energy", valid_energy), ("appliances", valid_appliances)):
            if key in body:
                out[key] = check(body[key])
        if "see_in" in body:
            if not isinstance(body["see_in"], bool):
                raise ValueError("see_in must be true or false")
            out["see_in"] = body["see_in"]
        if "clock" in body:
            if not isinstance(body["clock"], bool):
                raise ValueError("clock must be true or false")
            out["clock"] = body["clock"]
        if "weather" in body:
            out["weather"] = valid_weather(body["weather"])
        if "tablet" in body:
            out["tablet"] = valid_tablet(body["tablet"])
        if "control" in body:
            if not isinstance(body["control"], bool):
                raise ValueError("control must be true or false")
            out["control"] = body["control"]
        if "decor" in body:
            if body["decor"] not in DECOR:
                raise ValueError("decor must be one of: " + ", ".join(DECOR))
            out["decor"] = body["decor"]
        if "daylight" in body:
            if body["daylight"] not in DAYLIGHT:
                raise ValueError("daylight must be one of: " + ", ".join(DAYLIGHT))
            out["daylight"] = body["daylight"]
        if "facing" in body:
            f = body["facing"]
            if f is not None and (isinstance(f, bool) or not isinstance(f, (int, float)) or not 0 <= f <= 359):
                raise ValueError("facing is 0 to 359 degrees from north, or null")
            out["facing"] = f
        if "start" in body:
            if not isinstance(body["start"], str) or not 0 < len(body["start"]) <= 40:
                raise ValueError("start must be house, all or a floor")
            out["start"] = body["start"]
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
