"""What else in Home Assistant the house shows: other things in a room (sensors, blinds, a TV...), what
moves the parts drawn (a door's sensor, a window's blind, a bin's day), and the energy readings.

The settings here are only entity ids; what they look like is worked out where it's drawn
(static/house-view-card.js), for the page and the card. Kept free of I/O so it can be tested on its own.
"""
from __future__ import annotations

import math
import re

THING_DOMAINS = ("sensor", "binary_sensor", "cover", "media_player", "fan", "scene", "lock")
MAX_THINGS = 40  # in a room
CAR_DOMAINS = ("sensor", "binary_sensor", "device_tracker", "lock", "calendar")  # only shown: nothing on a car is worked from here
CAR_STATS = {"level": ("sensor",), "charging": ("binary_sensor", "sensor", "switch", "input_boolean"), "power": ("sensor",)}
CAMERA_SENSES = ("binary_sensor", "input_boolean", "event")  # motion and a doorbell's press: on, or something that's just happened
_ENTITY = re.compile(r"([a-z_]+)\.[a-z0-9_]+")
_ROOM = re.compile(r"[a-z0-9_]{1,40}")
_PART = re.compile(r"[a-z0-9_*]{1,40}(/[a-z0-9_.\-]{1,20}){1,4}")
# What can say a part's open (or shut, on, due), by the kind of part
_OPEN = ("binary_sensor", "cover", "input_boolean")
PART_DOMAINS = {"open": _OPEN, "gate": _OPEN, "blind": ("cover",),
                "tv": ("media_player", "switch", "light", "binary_sensor", "input_boolean"),
                "bin": ("binary_sensor", "input_boolean", "sensor", "calendar")}
SUN = "sun"  # in place of an entity, for a blind or curtains: shut from sunset to sunrise
ENERGY = ("solar", "battery", "battery_level", "grid", "home", "car")  # power sensors, and the battery's %
FLIPS = ("flip_battery", "flip_grid", "flip_car")  # positive is charging / exporting / discharging, not discharging / importing / charging
MORE = ("solar", "battery", "car")  # what there can be more than one of, each with a name
MAX_MORE = 20
KEEP = ("friendly_name", "device_class", "unit_of_measurement", "current_position", "supported_features",
        "volume_level", "media_title", "is_volume_muted", "battery_level")
# Suggested for a room: what most people want to see there (not a device's own readings)
_SUGGEST = {"sensor": ("temperature", "humidity"),
            "binary_sensor": ("motion", "occupancy", "presence", "smoke", "moisture", "gas", "carbon_monoxide", "door", "window"),
            "cover": None, "media_player": None}
_DEVICE = re.compile(r"\b(cpu|chip|device|processor|internal|board|battery|coil|flow|return|inverter|target|setpoint)\b", re.I)


def domain(entity) -> str:
    m = _ENTITY.fullmatch(entity) if isinstance(entity, str) else None
    return m.group(1) if m else ""


def valid_things(value) -> dict:
    """{room id: [entity ids]}, each once, empty rooms left out. Raises ValueError."""
    if not isinstance(value, dict) or len(value) > 200:
        raise ValueError("things must be an object: {room: [entities]}")
    out = {}
    for room, ids in value.items():
        if not _ROOM.fullmatch(str(room)):
            raise ValueError(f"Unknown room: {room}")
        if not isinstance(ids, list) or len(ids) > MAX_THINGS:
            raise ValueError(f"{room}: up to {MAX_THINGS} things in a list")
        for e in ids:
            if domain(e) not in THING_DOMAINS:
                raise ValueError(f"{e} can't be shown in a room")
        if ids:
            out[room] = list(dict.fromkeys(ids))
    return out


def valid_parts(value) -> dict:
    """{a part's key (parts() below): entity, or SUN for a blind or curtains}. Raises ValueError."""
    if not isinstance(value, dict) or len(value) > 200:
        raise ValueError("parts must be an object: {part: entity}")
    known = {d for ds in PART_DOMAINS.values() for d in ds}
    for key, e in value.items():
        if not _PART.fullmatch(str(key)):
            raise ValueError(f"Unknown part: {key}")
        if domain(e) not in known and not (e == SUN and _drawn(key)):
            raise ValueError(f"{e} can't move a part of the house")
    return dict(value)


def _drawn(key: str) -> bool:
    """Whether a part's key is a blind's or a pair of curtains'."""
    return key.endswith("/blind") or "/curtains/" in key


def _named(name) -> str:
    if name is not None and (not isinstance(name, str) or len(name) > 40):
        raise ValueError("A name is up to 40 letters")
    return (name or "").strip()


def _another(m) -> dict:
    """One more solar, battery or car charger. (With nothing chosen for it yet it's kept, but not drawn.)"""
    if not isinstance(m, dict) or m.get("t") not in MORE or set(m) - {"t", "name", "power", "level", "flip"}:
        raise ValueError("Another is {t: solar, battery or car, name, power, level, flip}")
    out = {"t": m["t"]}
    if _named(m.get("name")):
        out["name"] = _named(m["name"])
    for k in ("power", "level"):
        if m.get(k) not in (None, ""):
            if domain(m[k]) != "sensor":
                raise ValueError(f"{m[k]} isn't a sensor")
            out[k] = m[k]
    if not isinstance(m.get("flip", False), bool):
        raise ValueError("flip must be true or false")
    if m.get("flip"):
        out["flip"] = True
    return out


def valid_energy(value) -> dict:
    """{"solar": sensor, ..., "flip_grid": bool, "names": {"solar": the first one's name}, "more": [{"t": "battery",
    "name", "power", "level", "flip"}, ...]}, only what's chosen. Raises ValueError."""
    if not isinstance(value, dict):
        raise ValueError("energy must be an object")
    out = {}
    for key, v in value.items():
        if key in FLIPS:
            if not isinstance(v, bool):
                raise ValueError(f"{key} must be true or false")
            if v:
                out[key] = True
        elif key in ENERGY:
            if v in (None, ""):
                continue
            if domain(v) != "sensor":
                raise ValueError(f"{v} isn't a sensor")
            out[key] = v
        elif key == "names":
            if not isinstance(v, dict) or set(v) - set(MORE):
                raise ValueError("names must be an object: {solar, battery, car}")
            names = {k: _named(n) for k, n in v.items() if _named(n)}
            if names:
                out[key] = names
        elif key == "more":
            if not isinstance(v, list) or len(v) > MAX_MORE:
                raise ValueError(f"more is a list of up to {MAX_MORE}")
            more = [_another(m) for m in v]
            if more:
                out[key] = more
        else:
            raise ValueError(f"Unknown energy reading: {key}")
    return out


# --- the parts a house has ----------------------------------------------------------


def _beside(floor: dict, at: list) -> list[tuple]:
    """The rooms with a wall at this point: [(room, which side of it: front, back, left or right)]."""
    found = []
    for r in floor["rooms"]:
        poly = r["poly"]
        cx, cy = (sum(p[i] for p in poly) / len(poly) for i in (0, 1))
        best = None
        for a, b in zip(poly, poly[1:] + poly[:1]):
            dx, dy = b[0] - a[0], b[1] - a[1]
            length = (dx * dx + dy * dy) ** 0.5
            if length < 1e-6:
                continue
            along = ((at[0] - a[0]) * dx + (at[1] - a[1]) * dy) / length
            off = abs((at[0] - a[0]) * dy - (at[1] - a[1]) * dx) / length
            if -0.05 < along < length + 0.05 and off < 0.35 and (best is None or off < best[0]):
                mx, my = (a[0] + b[0]) / 2 - cx, (a[1] + b[1]) / 2 - cy
                side = ("right" if mx > 0 else "left") if abs(dy) > abs(dx) else ("back" if my > 0 else "front")
                best = (off, side)
        if best:
            found.append((r, best[1]))
    return found[:2]


def _curtained(floor: dict, o: dict) -> bool:
    """Whether curtains drawn on this floor hang across this window or door."""
    for it in floor.get("items") or []:
        if it.get("t") != "curtains":
            continue
        a = math.radians(it.get("r") or 0)
        dx, dy = o["at"][0] - it["x"], o["at"][1] - it["y"]
        if abs(dx * math.cos(a) + dy * math.sin(a)) <= (it.get("w") or 1.8) / 2 and abs(dy * math.cos(a) - dx * math.sin(a)) < 0.45:
            return True
    return False


def _num(v) -> str:
    return f"{round(float(v), 2):g}"


_last: dict = {"house": None, "parts": []}  # the parts of the house last asked about: asked for at each change of a sensor


def parts(house: dict) -> list[dict]:
    """_find_parts, worked out once for each house (a changed house is another object: src/house.py)."""
    if _last["house"] is not house:
        _last["parts"], _last["house"] = _find_parts(house), house
    return _last["parts"]


def _find_parts(house: dict) -> list[dict]:
    """What can move or light up: [{"key", "name", "t", "floor", "i", "rooms"}]. t: open (a door or
    window), blind, gate, tv, bin; floor and i: where it is in the house file (floor None: the garden).
    The key says where it is, so it lasts while the house file is changed elsewhere."""
    kinds = {"window": "window", "door": "door", "french": "French doors", "folding": "folding doors",
             "front": "Front door", "garage": "Garage door"}
    out: list = []

    def add(name, side, **part) -> None:
        out.append({"name": name, "side": side, **part})

    for b in [house, *(house.get("outbuildings") or [])]:
        for f in b["floors"]:
            for i, o in enumerate(f.get("openings") or []):
                kind = o.get("k")
                if kind not in kinds:
                    continue
                near = _beside(f, o["at"])
                rooms = [r["id"] for r, _ in near]
                names = [str(r.get("name") or r["id"]) for r, _ in near] or [str(f.get("name") or f["id"])]
                side = near[0][1] if len(near) == 1 else ""
                what = kinds[kind]
                if o.get("name"):
                    name, blind = str(o["name"]), f"{o['name']} blind"
                else:
                    name = (what if kind in ("front", "garage") else f"{names[0]} to {names[1]} {what}" if len(names) == 2
                            else f"{names[0]} {what}")
                    blind = f"{names[0]} blind"
                key = f"{f['id']}/{kind}/{_num(o['at'][0])}/{_num(o['at'][1])}"
                add(name, side, key=key, t="open", floor=f["id"], i=i, rooms=rooms)
                if kind in ("window", "french", "folding") and len(near) < 2 and o.get("cover") not in ("curtains", "none"):
                    # (curtains there and nothing said about a blind: only listed if it's connected already)
                    spare = {"spare": True} if not o.get("cover") and _curtained(f, o) else {}
                    add(blind, side, key=key + "/blind", t="blind", floor=f["id"], i=i, rooms=rooms, **spare)
            for i, it in enumerate(f.get("items") or []):
                t = {"tv": "tv", "curtains": "blind"}.get(it.get("t"))
                if not t:
                    continue
                room = next((r for r in f["rooms"] if _inside(it["x"], it["y"], r["poly"])), None)
                where = str((room or f).get("name") or (room or f)["id"])
                add(str(it.get("name") or f"{where} {'TV' if t == 'tv' else 'curtains'}"), "",
                    key=f"{f['id']}/{it['t']}/{_num(it['x'])}/{_num(it['y'])}", t=t, floor=f["id"], i=i,
                    rooms=[room["id"]] if room else [], item=True)
    site = house.get("site") or {}
    for i, w in enumerate(site.get("fences") or []):
        line = w.get("line")
        if w.get("t") == "gate" and isinstance(line, list) and len(line) == 4 and all(isinstance(v, (int, float)) for v in line):
            add(str(w.get("name") or "Gate"), "", key=f"*site/gate/{_num(w['line'][0])}/{_num(w['line'][1])}",
                t="gate", floor=None, i=i, rooms=[])
    for i, it in enumerate(site.get("items") or []):
        if it.get("t") == "bin":
            add(str(it.get("name") or ("Food waste bin" if it.get("food") else "Bin")), "",
                key=f"*site/bin/{_num(it['x'])}/{_num(it['y'])}", t="bin", floor=None, i=i, rooms=[])
    # (the same name twice: which side of the room it's on, and then numbered)
    for tell in (lambda p, _: f"{p['name']} ({p['side']})" if p["side"] else p["name"], lambda p, n: f"{p['name']} {n}"):
        count: dict = {}
        for p in out:
            count.setdefault(p["name"], []).append(p)
        for same in count.values():
            if len(same) > 1:
                for n, p in enumerate(same, 1):
                    p["name"] = tell(p, n)
    for p in out:
        del p["side"]
    return out


def _inside(x: float, y: float, poly: list) -> bool:
    hit = False
    for (ax, ay, *_), (bx, by, *_) in zip(poly, poly[-1:] + poly[:-1]):
        if (ay > y) != (by > y) and x < (bx - ax) * (y - ay) / (by - ay) + ax:
            hit = not hit
    return hit


def valid_car_stats(value) -> dict:
    """{a car's id in the house file: {"level": its battery's %, "charging", "power", "more": [...]}}. Raises ValueError."""
    if not isinstance(value, dict) or len(value) > 40:
        raise ValueError("car_stats must be an object: {car: {level, charging, power, more}}")
    out = {}
    for car, stats in value.items():
        if not _ROOM.fullmatch(str(car)) or not isinstance(stats, dict) or set(stats) - {*CAR_STATS, "more"}:
            raise ValueError(f"{car}: level, charging, power and more")
        kept = {}
        for key, domains in CAR_STATS.items():
            if stats.get(key):
                if domain(stats[key]) not in domains:
                    raise ValueError(f"{stats[key]} can't be a car's {key}")
                kept[key] = stats[key]
        more = stats.get("more") or []
        if not isinstance(more, list) or len(more) > MAX_THINGS or not all(domain(e) in CAR_DOMAINS for e in more):
            raise ValueError(f"{car}: up to {MAX_THINGS} sensors, trackers or locks")
        if more:
            kept["more"] = list(dict.fromkeys(more))
        if kept:
            out[car] = kept
    return out


def valid_cameras(value) -> dict:
    """{a camera's id in the house file: {"feed": camera, "motion": [sensors], "ring": the doorbell's press}}. Raises ValueError."""
    if not isinstance(value, dict) or len(value) > 40:
        raise ValueError("cameras must be an object: {camera: {feed, motion, ring}}")
    out = {}
    for cam, c in value.items():
        if not _ROOM.fullmatch(str(cam)) or not isinstance(c, dict) or set(c) - {"feed", "motion", "ring"}:
            raise ValueError(f"{cam}: feed, motion and ring")
        kept: dict = {}
        if c.get("feed"):
            if domain(c["feed"]) != "camera":
                raise ValueError(f"{c['feed']} isn't a camera")
            kept["feed"] = c["feed"]
        motion = c.get("motion") or []
        if not isinstance(motion, list) or len(motion) > MAX_THINGS or not all(domain(e) in CAMERA_SENSES for e in motion):
            raise ValueError(f"{cam}: up to {MAX_THINGS} motion sensors")
        if motion:
            kept["motion"] = list(dict.fromkeys(motion))
        if c.get("ring"):
            if domain(c["ring"]) not in CAMERA_SENSES:
                raise ValueError(f"{c['ring']} can't be a doorbell's press")
            kept["ring"] = c["ring"]
        if kept:
            out[cam] = kept
    return out


def camera_entities(settings: dict, ids: set) -> set:
    """The motion sensors and doorbells of the cameras this house has: read, never controlled."""
    return {e for cam, c in settings["cameras"].items() if cam in ids for e in [*c.get("motion", []), *([c["ring"]] if "ring" in c else [])]}


def aircon(house: dict) -> list[str]:
    """The rooms with an air con unit drawn in them, for Settings to say which has no thermostat yet."""
    out = []
    for b in [house, *(house.get("outbuildings") or [])]:
        for f in b["floors"]:
            for it in f.get("items") or []:
                room = next((r["id"] for r in f["rooms"] if _inside(it["x"], it["y"], r["poly"])), None) if it.get("t") == "aircon" else None
                if room and room not in out:
                    out.append(room)
    return out


def linked(house: dict, chosen: dict) -> list[dict]:
    """The parts with something chosen, for the drawing: parts() and "e", the entity."""
    return [{**p, "e": chosen[p["key"]]} for p in parts(house)
            if p["key"] in chosen and (domain(chosen[p["key"]]) in PART_DOMAINS[p["t"]] or chosen[p["key"]] == SUN and p["t"] == "blind")]


def entities(settings: dict, house: dict, rooms: set) -> set:
    """Every entity these settings use, for the rooms and parts this house has."""
    return ({e for r, ids in settings["things"].items() if r in rooms for e in ids}
            | {p["e"] for p in linked(house, settings["parts"]) if p["e"] != SUN}
            | {settings["energy"][k] for k in ENERGY if k in settings["energy"]}
            | {m[k] for m in settings["energy"].get("more", []) for k in ("power", "level") if k in m})


def car_entities(settings: dict, ids: set) -> set:
    """What's shown for the cars this house has: read, never controlled."""
    return {e for car, c in settings["car_stats"].items() if car in ids
            for e in [*(c[k] for k in CAR_STATS if k in c), *c.get("more", [])]}


def trimmed(states: dict, ids, when=frozenset()) -> dict:
    """Just what the page needs of each state; for those in `when`, when it last changed too."""
    out = {}
    for e in ids:
        st = states.get(e)
        if st:
            a = st.get("attributes") or {}
            out[e] = {"state": st.get("state"), "attributes": {k: a[k] for k in KEEP if a.get(k) is not None},
                      **({"last_changed": st["last_changed"]} if e in when and st.get("last_changed") else {})}
    return out


def worth_suggesting(entity: dict) -> bool:
    """Whether to suggest an entity ({"entity_id", "name", "device_class"}) for a room."""
    d = domain(entity["entity_id"])
    if d not in _SUGGEST:
        return False
    classes = _SUGGEST[d]
    return classes is None or (entity.get("device_class") in classes and not _DEVICE.search(entity.get("name") or ""))
