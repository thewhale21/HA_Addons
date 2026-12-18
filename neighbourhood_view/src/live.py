"""What's happening now, drawn over the map: the weather, who's home, and whether it's night
(Home Assistant's sun). Pure: built from the entities' states (src/ha_link.py) for the add-on's
page; the dashboard card builds the same from Home Assistant's states itself
(liveFrom() in static/neighbourhood-view-card.js), from the entities in entities()."""
from __future__ import annotations

import datetime
import math
import re
from typing import Optional

from src.ha_link import ENTITY_KEYS


ENERGY_KEYS = {"solar": "solar_entity", "car": "car_entity", "heat": "heat_pump_entity"}
HOUSE_KEYS = {"bins": "bins_entity", "door": "door_entity", "garage": "garage_entity", "lights": "garden_lights_entity",
              "delivery": "delivery_entity", "doorbell": "doorbell_entity", "car_tracker": "car_tracker_entity"}
POWER_KEYS = {"solar": "solar_power", "battery": "battery_power", "grid": "grid_power", "car": "car_power", "soc": "battery_soc"}
ROOM_LIGHTS = [f"light_{i}" for i in range(1, 9)]
RING_S = 90  # the doorbell shows as ringing this long after it rang
RAIN_WORDS = ("rainy", "pouring", "lightning-rainy", "snowy-rainy", "hail")
OPEN_WORDS = {"on", "open", "opening", "unlocked", "unlocking", "true"}
EVENING = 18  # bins go out the evening before
ON_WORDS = {"on", "charging", "heating", "heat", "cooling", "cool", "running", "true", "active", "producing", "heat_pump", "eco", "performance"}



def _half_up(v: float) -> int:
    return math.floor(v + 0.5)  # (as JavaScript's Math.round: the card does the same)


def sun_steps(az: float, el: float) -> dict:
    """The sun's place, in the steps the map's drawn again at (the same as the card's sunSteps()):
    by the degree while it's low (the golden light near sunrise and sunset), then once while the
    shadows are at their longest (up to 17°: they're capped), every 5° up to 30° and every 10°
    above; its direction every 5° while it's low, then every 10°. Every change draws the whole map
    again, so about a third as often as by the degree."""
    if el < 9.5:
        e = _half_up(el)
    elif el < 17:
        e = 12
    elif el < 30:
        e = max(20, _half_up(el / 5) * 5)
    else:
        e = _half_up(el / 10) * 10
    step = 5 if e < 17 else 10
    return {"az": _half_up(az / step) * step, "el": e}

def entities(settings: dict) -> dict:
    """The entities the map follows: {"weather": entity or "", "people": [entity, ...], "sun": "sun.sun",
    "energy": {"solar", "car", "heat"}: entity or ""}."""
    people = [settings.get(k) for k in sorted(ENTITY_KEYS) if k.startswith("person_") and settings.get(k)]
    return {"weather": settings.get("weather_entity") or "", "people": people, "sun": "sun.sun",
            "energy": {k: settings.get(v) or "" for k, v in ENERGY_KEYS.items()},
            "house": {k: settings.get(v) or "" for k, v in HOUSE_KEYS.items()},
            "power": {k: settings.get(v) or "" for k, v in POWER_KEYS.items()},
            "rooms": [settings.get(k) for k in ROOM_LIGHTS if settings.get(k)]}


def _kw(st: Optional[dict]) -> Optional[float]:
    """A power sensor's reading in kW, to 0.1 (W converted)."""
    try:
        v = float((st or {}).get("state"))
    except (TypeError, ValueError):
        return None
    if v != v:
        return None
    unit = str(((st or {}).get("attributes") or {}).get("unit_of_measurement") or "kW").strip().lower()
    return round(v / 1000 if unit == "w" else v * 1000 if unit == "mw" else v, 1) + 0.0


def _ts(text) -> Optional[float]:
    try:
        return datetime.datetime.fromisoformat(str(text).replace("Z", "+00:00")).timestamp()
    except (TypeError, ValueError):
        return None


def ringing(st: Optional[dict], now: float) -> bool:
    """Whether the doorbell rang in the last RING_S: on (a binary sensor) or an event entity whose
    state (the time of its last event) is that recent."""
    if not st:
        return False
    state = str(st.get("state") or "")
    if state in ("on", "true"):
        return True
    t = _ts(state)
    return t is not None and 0 <= now - t < RING_S


def delivering(st: Optional[dict]) -> bool:
    """Whether a delivery's on its way today: on, a number above 0, or words saying so."""
    if not st:
        return False
    s = str(st.get("state") or "").strip().lower()
    try:
        return float(s) > 0
    except ValueError:
        pass
    return s in ("on", "true", "yes") or any(w in s for w in ("out for delivery", "arriving", "on its way", "today"))


def rain_soon(forecast: Optional[list], now: float, within_h: float = 3) -> Optional[dict]:
    """From an hourly forecast (weather.get_forecasts): the first hour in the next few that's rainy,
    or likely (60%+) to be wet: {"in_min": minutes from now (0: now), "prob": %}, or None."""
    for f in forecast or []:
        t = _ts(f.get("datetime"))
        if t is None or t + 3600 < now or t > now + within_h * 3600:
            continue
        prob = f.get("precipitation_probability")
        wet = str(f.get("condition") or "") in RAIN_WORDS or (prob is not None and prob >= 60) \
            or (f.get("precipitation") or 0) >= 0.3
        if wet:
            return {"in_min": max(0, int(round((t - now) / 60 / 10)) * 10), "prob": prob}
    return None


BACK_IN = 19  # ...and come back in at 7pm on the day
BIN_WORDS = {"recycling": ("recycl", "blue", "paper", "card", "plastic", "tins", "cans", "mixed dry"),
             "garden": ("garden", "green waste", "green bin", "brown bin", "compost"),
             "food": ("food", "caddy"),
             "glass": ("glass", "bottle"),
             "general": ("general", "rubbish", "refuse", "residual", "landfill", "black", "grey", "household")}


def _when(text: str, now: datetime.datetime) -> Optional[int]:
    """Days until a collection, from a state or a date: 0 today, 1 tomorrow, None not known."""
    s = text.strip().lower()
    if not s:
        return None
    if s in ("on", "true") or "today" in s:
        return 0
    if "tomorrow" in s:
        return 1
    m = re.search(r"\bin (\d+) days?\b|^(\d+)(?:\.0+)?$", s)
    if m:
        return int(m.group(1) or m.group(2))
    m = re.match(r"(\d{4}-\d{2}-\d{2})", s)
    if m:
        try:
            return (datetime.date.fromisoformat(m.group(1)) - now.date()).days
        except ValueError:
            return None
    return None


def bins(st: Optional[dict], now: Optional[datetime.datetime] = None) -> dict:
    """A bin-collection sensor's or calendar's say: {"out": whether the bins are out at the kerb
    (from EVENING the day before until BACK_IN on the day), "today": it's collection day and they're
    out (the lorry's about), "kinds": which bins, from its words (e.g. a calendar event "Recycling
    and food": ["recycling", "food"]; [] all of them)}. The same as bins() in the card."""
    now = now or datetime.datetime.now()
    out = {"out": False, "today": False, "kinds": []}
    if not st:
        return out
    a = st.get("attributes") or {}
    days = None
    for v in (str(st.get("state") or ""), str(a.get("start_time") or ""), str(a.get("daysTo") if a.get("daysTo") is not None else "")):
        days = _when(v, now)
        if days is not None:
            break
    if days == 0 and now.hour < BACK_IN:
        out["out"] = out["today"] = True
    elif days == 1 and now.hour >= EVENING:
        out["out"] = True
    words = " ".join(str(x) for x in (a.get("message"), a.get("description"), st.get("state"), a.get("types"), a.get("friendly_name")) if x).lower()
    out["kinds"] = [k for k, ws in BIN_WORDS.items() if any(w in words for w in ws)]
    return out


def bin_day(st: Optional[dict], now: Optional[datetime.datetime] = None) -> bool:
    """Whether the bins are out (see bins())."""
    return bins(st, now)["out"]


def is_open(st: Optional[dict]) -> bool:
    return bool(st) and str(st.get("state") or "").lower() in OPEN_WORDS


def active(st: Optional[dict]) -> bool:
    """Whether an energy entity says it's going: on / charging / heating..., a climate entity heating
    or cooling, or a power over a little (20 W, or 0.02 kW)."""
    if not st:
        return False
    a = st.get("attributes") or {}
    if a.get("hvac_action") is not None:  # (a thermostat: what it's doing, not its mode)
        return str(a.get("hvac_action")).lower() in ("heating", "cooling", "defrosting", "preheating")
    s = str(st.get("state") or "").lower()
    if s in ON_WORDS:
        return True
    try:
        v = float(s)
    except ValueError:
        return False
    unit = str(a.get("unit_of_measurement") or "").lower()
    return v > (0.02 if unit in ("kw", "kwh") else 20)


def _initials(name: str) -> str:
    parts = [p for p in str(name or "").replace("_", " ").split() if p]
    return ("".join(p[0] for p in parts[:2]) or "?").upper()


def compute(settings: dict, states: dict, now: Optional[float] = None) -> dict:
    """{"night": bool or None (no sun), "weather": {"entity", "state", "temperature", "unit"} or None,
    "people": [{"entity_id", "name", "initials", "picture", "state", "home", "lat", "lon"}]}
    (lat, lon: where they are, if their tracker says: drawn there when it's on one of the maps)"""
    ents = entities(settings)
    sun = states.get(ents["sun"]) or {}
    night = None if not sun.get("state") else sun.get("state") == "below_horizon"
    weather: Optional[dict] = None
    if ents["weather"]:
        st = states.get(ents["weather"]) or {}
        a = st.get("attributes") or {}
        weather = {"entity": ents["weather"], "state": st.get("state"), "temperature": a.get("temperature"),
                   "unit": a.get("temperature_unit") or "°C"}
    people = []
    for e in ents["people"]:
        st = states.get(e) or {}
        a = st.get("attributes") or {}
        name = a.get("friendly_name") or e.split(".", 1)[-1].replace("_", " ").title()
        state = st.get("state")
        people.append({"entity_id": e, "name": name, "initials": _initials(name), "picture": a.get("entity_picture"),
                       "state": state, "home": state == "home", "lat": a.get("latitude"), "lon": a.get("longitude")})
    # the sun: where it is (for the shadows, and a golden light near sunrise and sunset)
    sa = sun.get("attributes") or {}
    sun_at = None
    if sa.get("azimuth") is not None and sa.get("elevation") is not None:
        sun_at = sun_steps(float(sa["azimuth"]), float(sa["elevation"]))
    en = ents.get("energy") or {}
    energy = {"solar": active(states.get(en.get("solar"))) if en.get("solar") else None,
              "car": bool(en.get("car")), "charging": active(states.get(en.get("car"))) if en.get("car") else False,
              "heat": active(states.get(en.get("heat"))) if en.get("heat") else None}
    ho = ents.get("house") or {}
    if ho.get("car_tracker") and en.get("car"):  # (your car drawn on the drive only while it's at home)
        energy["car"] = str((states.get(ho["car_tracker"]) or {}).get("state") or "").lower() in ("home", "on", "true")
    bi = bins(states.get(ho["bins"])) if ho.get("bins") else None
    house = {"bins": bi["out"] if bi else None, "bin_today": bool(bi and bi["today"]), "bin_kinds": bi["kinds"] if bi else [],
             "door": is_open(states.get(ho.get("door"))) if ho.get("door") else False,
             "garage": is_open(states.get(ho.get("garage"))) if ho.get("garage") else None,
             "lights": is_open(states.get(ho.get("lights"))) if ho.get("lights") else False,
             "delivery": delivering(states.get(ho.get("delivery"))) if ho.get("delivery") else False}
    rooms = ents.get("rooms") or []
    if rooms:  # (your windows lit as your lights are: in quarters, so the map isn't drawn again for each one)
        on = sum(1 for e in rooms if is_open(states.get(e)))
        house["lit"] = round(on / len(rooms) * 4) / 4
    # what's happening now, shown beside the map (src/static card: nowPanel) without drawing it again
    pw = ents.get("power") or {}
    power = {k: _kw(states.get(e)) for k, e in pw.items() if e and k != "soc"}
    if pw.get("soc"):
        try:
            power["soc"] = round(float((states.get(pw["soc"]) or {}).get("state")))
        except (TypeError, ValueError):
            power["soc"] = None
    now_ts = now if now is not None else datetime.datetime.now(datetime.timezone.utc).timestamp()
    live_now = {"power": power or None, "doorbell": ringing(states.get(ho.get("doorbell")), now_ts) if ho.get("doorbell") else False}
    return {"night": night, "weather": weather, "people": people, "sun": sun_at, "energy": energy, "house": house, "now": live_now}
