"""Which lights are in which room: checking what's chosen, suggesting, and who's lit.

Kept free of I/O so it can be tested on its own. The rooms' glow itself (colour, brightness) is
worked out where it's drawn (roomLights in static/house-view-card.js), for the page and the card.
"""
from __future__ import annotations

import re

DOMAINS = ("light", "switch", "input_boolean")
MAX_PER_ROOM = 30
KEEP = ("friendly_name", "brightness", "rgb_color", "supported_color_modes",
        "color_mode", "color_temp_kelvin", "min_color_temp_kelvin", "max_color_temp_kelvin")
# Words that say nothing about which room it is
_COMMON = {"room", "light", "lights", "lamp", "lamps", "the", "a", "ceiling", "floor", "switch", "main", "and", "my"}
_SAME = {"lounge": "living", "sitting": "living", "toilet": "cloakroom", "wc": "cloakroom", "loo": "cloakroom", "hallway": "hall",
         "bath": "bathroom", "bed": "bedroom", "attic": "loft", "study": "office", "stairs": "landing", "diner": "dining"}


def valid_rooms(value) -> dict:
    """{room id: [entity ids]}, each once, empty rooms left out. Raises ValueError."""
    if not isinstance(value, dict) or len(value) > 200:
        raise ValueError("rooms must be an object: {room: [entities]}")
    out = {}
    for room, ids in value.items():
        if not re.fullmatch(r"[a-z0-9_]{1,40}", str(room)):
            raise ValueError(f"Unknown room: {room}")
        if not isinstance(ids, list) or len(ids) > MAX_PER_ROOM:
            raise ValueError(f"{room}: up to {MAX_PER_ROOM} lights in a list")
        for e in ids:
            if not isinstance(e, str) or not re.fullmatch(r"[a-z_]+\.[a-z0-9_]+", e) or e.split(".", 1)[0] not in DOMAINS:
                raise ValueError(f"{e} isn't a light, switch or input boolean")
        if ids:
            out[room] = list(dict.fromkeys(ids))
    return out


def _words(text: str) -> list[str]:
    return [_SAME.get(w, w) for w in re.findall(r"[a-z]+|\d+", (text or "").lower())]


def _is_light(entity: dict) -> bool:
    return entity["entity_id"].startswith("light.")


def suggest(floors: list, entities: list, chosen: dict, wanted=_is_light) -> dict:
    """Lights that look like they're in a room, by the name of their area in Home Assistant or their
    own: {room id: [entity ids]}. Only lights not in a room yet, each in the room that fits best.
    entities: [{"entity_id", "name", "area"}]. wanted: which of them to suggest (the lights)."""
    used = {e for ids in chosen.values() for e in ids}
    rooms = [(r["id"], _words(r["name"])) for f in floors for r in f["rooms"]]
    out: dict = {}
    for e in entities:
        if e["entity_id"] in used or not wanted(e):
            continue
        best = (0.0, None)
        for source, weight in ((e.get("area"), 2.0), (e.get("name"), 1.0)):
            have = _words(source or "")
            for rid, want in rooms:
                key = [w for w in want if w not in _COMMON] or want
                if not have or not all(w in have for w in key):
                    continue
                # (all the room's telling words are there: the more of them, the surer; the whole name best)
                score = weight * (len(key) + (0.5 if all(w in have for w in want) else 0) + (0.5 if have == want else 0))
                if score > best[0]:
                    best = (score, rid)
        if best[1]:
            out.setdefault(best[1], []).append(e["entity_id"])
    return out


def trimmed(states: dict, ids) -> dict:
    """Just what the drawing needs of each entity's state, for the page."""
    out = {}
    for e in ids:
        st = states.get(e)
        if st:
            a = st.get("attributes") or {}
            out[e] = {"state": st.get("state"), "attributes": {k: a[k] for k in KEEP if a.get(k) is not None}}
    return out


def lit(rooms: dict, states: dict) -> list[str]:
    """The rooms with a light on."""
    return [r for r, ids in rooms.items() if any((states.get(e) or {}).get("state") == "on" for e in ids)]
