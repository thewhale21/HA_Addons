"""The house for the dashboard card, for any Home Assistant user (kiosk and other non-admin users too).

The add-on's page and API are behind ingress, which only administrators can open. So the add-on
also writes what the card needs (the house, which lights are in which room, the daylight setting) to
a file in Home Assistant's www folder, under a long random name: www/house-view/house-<token>.json,
served at /local/house-view/house-<token>.json. The name is only told to signed-in users: it's the
house_url attribute of sensor.house_view_status, which the card reads. (Files in www are served
without signing in, so the name is what keeps it private: a new one can be made in Settings ›
Dashboard card.)
"""
from __future__ import annotations

import json
import logging
import os
import secrets
from typing import Optional

from src.appliances import chosen
from src.links import linked

logger = logging.getLogger(__name__)

FOLDER = "house-view"
TOKEN_FILE = "card_token"


def payload(house: dict, settings: dict) -> dict:
    """What the page and the card draw: {"house", "rooms", "climate", "cars", "car_stats", "pages", "tap", "things", "links", "appliances", "energy", "control", "decor", "see_in", "clock", "weather", "view"}."""
    facing = settings.get("facing")
    return {"house": house, "rooms": settings.get("rooms") or {}, "climate": settings.get("climate") or {},
            "pages": settings.get("pages") or {}, "tap": settings.get("tap", "panel"),
            "things": settings.get("things") or {}, "energy": settings.get("energy") or {},
            "links": linked(house, settings.get("parts") or {}) if settings.get("parts") else [],
            "appliances": chosen(house, settings),
            "cars": settings.get("cars") or {}, "car_stats": settings.get("car_stats") or {}, "cameras": settings.get("cameras") or {}, "control": settings.get("control", True), "decor": settings.get("decor", "season"), "see_in": settings.get("see_in", True), "clock": settings.get("clock", False), "weather": settings.get("weather", "auto"), "tablet": settings.get("tablet"),
            "view": {"daylight": settings.get("daylight"), "start": settings.get("start"),
                     "facing": facing if facing is not None else house.get("facing") or 0}}


class CardData:
    """Keeps the card's file up to date, under the add-on's token (kept in /data)."""

    def __init__(self, data_dir: Optional[str], config_dir: str) -> None:
        self._token_path = os.path.join(data_dir, TOKEN_FILE) if data_dir else None
        self._folder = os.path.join(config_dir, "www", FOLDER)
        self._config_dir = config_dir
        self._last: Optional[str] = None
        self.token = self._read_token() or self.new_token()

    def _read_token(self) -> Optional[str]:
        if not self._token_path:
            return None
        try:
            with open(self._token_path, encoding="utf-8") as f:
                t = f.read().strip()
            return t if len(t) >= 32 and t.isalnum() else None
        except FileNotFoundError:
            return None

    def new_token(self) -> str:
        """A new private name for the file (the old one stops working)."""
        self.token = secrets.token_hex(24)
        self._last = None
        if self._token_path:
            try:
                with open(self._token_path, "w", encoding="utf-8") as f:
                    f.write(self.token)
            except OSError:
                logger.warning("Couldn't keep the card's token", exc_info=True)
        return self.token

    @property
    def name(self) -> str:
        return f"house-{self.token}.json"

    @property
    def url(self) -> str:
        return f"/local/{FOLDER}/{self.name}"

    def write(self, data: dict) -> Optional[str]:
        """Writes the file if it changed (and removes old ones). Returns the error, or None."""
        if not os.path.isdir(self._config_dir):
            return "Home Assistant's config folder isn't mapped into the add-on"
        text = json.dumps(data, separators=(",", ":"))
        path = os.path.join(self._folder, self.name)
        if text == self._last and os.path.exists(path):
            return None
        try:
            os.makedirs(self._folder, exist_ok=True)
            tmp = path + ".tmp"
            with open(tmp, "w", encoding="utf-8") as f:
                f.write(text)
            os.replace(tmp, path)
            self._last = text
            for other in os.listdir(self._folder):
                if other.startswith("house-") and other.endswith((".json", ".json.tmp")) and other != self.name:
                    try:
                        os.remove(os.path.join(self._folder, other))
                    except OSError:
                        pass
            return None
        except OSError as err:
            return f"Couldn't write the house for the card: {err}"
