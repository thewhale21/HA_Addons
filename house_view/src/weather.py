"""The weather on the house: which of Home Assistant's weather entities it's from, and what the page needs of it.

The setting is "auto" (Home Assistant's own, found by pick), "off", or a weather entity. The dashboard card picks
its own the same way (weatherId in static/house-view-card.js)."""
from __future__ import annotations

import re
from typing import Optional

FIRST = ("weather.home", "weather.forecast_home")  # what Home Assistant's own forecast is called
AWAY = (None, "", "unknown", "unavailable")


def valid_weather(value) -> str:
    """"auto", "off" or a weather entity. Raises ValueError."""
    if value in ("auto", "off") or isinstance(value, str) and re.fullmatch(r"weather\.[a-z0-9_]{1,200}", value):
        return value
    raise ValueError("weather must be auto, off or a weather entity")


def pick(states: list[dict]) -> Optional[str]:
    """The weather entity to use when none's chosen: Home Assistant's own, or the first that's working."""
    found = sorted(s["entity_id"] for s in states if str(s.get("entity_id", "")).startswith("weather.") and s.get("state") not in AWAY)
    return next((e for e in FIRST if e in found), found[0] if found else None)


def trimmed(states: dict, entity: Optional[str]) -> dict:
    """{the entity: its state}, or {} while it isn't known."""
    st = states.get(entity) if entity else None
    if not st:
        return {}
    a = st.get("attributes") or {}
    return {entity: {"state": st.get("state"), "attributes": {k: a[k] for k in ("temperature", "temperature_unit", "friendly_name") if a.get(k) is not None}}}
