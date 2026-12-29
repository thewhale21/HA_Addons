"""Turning lights on and off, setting the heating, blinds and so on, from the house: which thermostats are where,
and what may be asked of Home Assistant.

The page asks for the same service calls the dashboard card makes itself (static/house-view-card.js).
Only a few services are let through, and only for what's chosen in Settings. Locks aren't among them: they're only shown.
Kept free of I/O so it can be tested on its own.
"""
from __future__ import annotations

import math
import re

WHOLE_HOUSE = "*"  # where a thermostat for the whole house (or not in a room) is
MAX_CLIMATES = 40
KEEP = ("friendly_name", "current_temperature", "temperature", "target_temp_low", "target_temp_high", "hvac_modes",
        "hvac_action", "fan_mode", "fan_modes", "swing_mode", "swing_modes", "preset_mode", "preset_modes", "min_temp", "max_temp", "target_temp_step")
_CLIMATE = re.compile(r"climate\.[a-z0-9_]+")
_ONOFF = ("light", "switch", "input_boolean", "fan", "media_player", "scene")
_COVER = ("open_cover", "close_cover", "stop_cover")
_MODES = {"set_fan_mode": "fan_mode", "set_swing_mode": "swing_mode", "set_preset_mode": "preset_mode"}


def valid_climate(value) -> dict:
    """{climate entity: room id, or "*" for the whole house}. Raises ValueError."""
    if not isinstance(value, dict) or len(value) > MAX_CLIMATES:
        raise ValueError("climate must be an object: {thermostat: room}")
    for entity, place in value.items():
        if not _CLIMATE.fullmatch(str(entity)):
            raise ValueError(f"{entity} isn't a thermostat or air conditioner")
        if not isinstance(place, str) or not (place == WHOLE_HOUSE or re.fullmatch(r"[a-z0-9_]{1,40}", place)):
            raise ValueError(f"{entity}: unknown room {place}")
    return dict(value)


def trimmed(states: dict, ids) -> dict:
    """Just what the page needs of each thermostat's state."""
    out = {}
    for e in ids:
        st = states.get(e)
        if st:
            a = st.get("attributes") or {}
            out[e] = {"state": st.get("state"), "attributes": {k: a[k] for k in KEEP if a.get(k) is not None}}
    return out


def _number(data: dict, key: str, low: float, high: float) -> float:
    v = data.get(key)
    if isinstance(v, bool) or not isinstance(v, (int, float)) or not math.isfinite(v) or not low <= v <= high:
        raise ValueError(f"{key} must be a number from {low:g} to {high:g}")
    return v


def request(body, allowed: set) -> tuple[str, str, dict, list]:
    """(domain, service, data, entities) of what's asked, if it's one of the things that may be, for
    entities in `allowed` only. Raises ValueError."""
    if not isinstance(body, dict):
        raise ValueError("Send a JSON object")
    domain, service, data = body.get("domain"), body.get("service"), body.get("data")
    if not isinstance(data, dict):
        raise ValueError("data must be an object")
    ids = data.get("entity_id")
    ids = [ids] if isinstance(ids, str) else ids
    if not isinstance(ids, list) or not ids or not all(isinstance(e, str) for e in ids):
        raise ValueError("entity_id is missing")
    for e in ids:
        if e not in allowed or e.split(".", 1)[0] != domain:
            raise ValueError(f"{e} isn't one of the things chosen for the house (Settings)")
    extra = {k: v for k, v in data.items() if k != "entity_id"}
    out: dict = {}
    if domain in _ONOFF and service in ("turn_on", "turn_off") and (domain, service) != ("scene", "turn_off"):
        if domain == "light" and service == "turn_on" and "brightness_pct" in extra:
            out["brightness_pct"] = _number(extra, "brightness_pct", 1, 100)
        if domain == "light" and service == "turn_on" and "color_temp_kelvin" in extra:
            out["color_temp_kelvin"] = _number(extra, "color_temp_kelvin", 1000, 12000)
        elif domain == "light" and service == "turn_on" and "rgb_color" in extra:
            c = extra["rgb_color"]
            if not isinstance(c, list) or len(c) != 3 or not all(type(v) is int and 0 <= v <= 255 for v in c):
                raise ValueError("rgb_color is three numbers from 0 to 255")
            out["rgb_color"] = c
    elif domain == "cover" and service in _COVER:
        pass
    elif domain == "cover" and service == "set_cover_position":
        out["position"] = _number(extra, "position", 0, 100)
    elif domain == "media_player" and service == "media_play_pause":
        pass
    elif domain == "media_player" and service == "volume_set":
        out["volume_level"] = _number(extra, "volume_level", 0, 1)
    elif domain == "vacuum" and service in ("start", "pause", "return_to_base"):
        pass
    elif domain == "climate" and service in _MODES:
        key = _MODES[service]
        if not isinstance(extra.get(key), str) or not 0 < len(extra[key]) <= 60:
            raise ValueError(f"{key} is missing")
        out[key] = extra[key]
    elif domain == "climate" and service == "set_hvac_mode":
        mode = extra.get("hvac_mode")
        if not isinstance(mode, str) or not re.fullmatch(r"[a-z_]{2,20}", mode):
            raise ValueError("hvac_mode is missing")
        out["hvac_mode"] = mode
    elif domain == "climate" and service == "set_temperature":
        # (its own limits are Home Assistant's to check)
        keys = ("target_temp_low", "target_temp_high") if "target_temp_low" in extra else ("temperature",)
        out = {k: _number(extra, k, 0, 120) for k in keys}
    else:
        raise ValueError(f"{domain}.{service} can't be used from here")
    if set(extra) - set(out):
        raise ValueError("Unknown: " + ", ".join(sorted(set(extra) - set(out))))
    return domain, service, out, ids
