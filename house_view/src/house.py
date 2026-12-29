"""The house: the file that says what it looks like, checked, kept and read.

A house file is JSON, in metres: x across the front (left to right from the street), y back from it.

  name, brick, tiles (colours), facing (what the front looks at: degrees from north)
  floors: [{id, name, z (its floor's height), height, attic,
            rooms: [{id, name, poly: [[x, y], ...], floor, floorColor, wall, dado, lamps}],
            openings: [{k: window / door / french / front / garage..., at: [x, y], w, sill, head}],
            items: [{t: sofa / bed / table..., x, y, r (degrees)}], porch, blocks, plates}]
  roofs: [{t: gable / hip / flat / lean / frontgable / chimney / solar / rooflight, over: <floor id>, ...}]
  outbuildings: [{id, name, floors, roofs}]        site: {rect, areas, fences, hedges, trees, items}

Rooms' outlines run along the middle of the walls: an edge two rooms share is an inside wall, any
other an outside one. src/static/house-view-card.js draws it; what it doesn't know, it leaves out.

The add-on comes with a made-up house (sample_house.json). Yours is loaded on the Settings tab and
kept in the add-on's own data (house.json): it's never part of the add-on itself.
"""
from __future__ import annotations

import json
import logging
import math
import os
import re
from pathlib import Path
from typing import Optional

logger = logging.getLogger(__name__)

SAMPLE = Path(__file__).parent / "sample_house.json"
MAX_ROOMS, MAX_FLOORS, MAX_PARTS = 32, 8, 60_000
_ID = re.compile(r"^[a-z0-9_]{1,40}$")
_COLOUR = re.compile(r"^#[0-9a-fA-F]{6}$")


def _plain(value, where: str, left: list, depth: int = 0) -> None:
    """Only plain data of a sensible size: anything else would only break the drawing."""
    left[0] -= 1
    if left[0] < 0 or depth > 12:
        raise ValueError("The house file is too big")
    if isinstance(value, dict):
        for k, v in value.items():
            _plain(v, f"{where}.{k}" if where else str(k), left, depth + 1)
    elif isinstance(value, list):
        for v in value:
            _plain(v, where, left, depth + 1)
    elif isinstance(value, bool) or value is None:
        return
    elif isinstance(value, (int, float)):
        if not math.isfinite(value) or abs(value) > 1000:
            raise ValueError(f"{where}: {value} is out of range")
    elif isinstance(value, str):
        if len(value) > 80:
            raise ValueError(f"{where}: too long")
        if value.startswith("#") and not _COLOUR.match(value):
            raise ValueError(f"{where}: a colour is written #rrggbb")


def _list(d: dict, key: str, where: str) -> list:
    v = d.get(key) or []
    if not isinstance(v, list) or not all(isinstance(x, dict) for x in v):
        raise ValueError(f"{where}{key} must be a list of objects")
    return v


def _point(p, where: str) -> None:
    if not isinstance(p, list) or len(p) < 2 or not all(isinstance(v, (int, float)) and not isinstance(v, bool) for v in p):
        raise ValueError(f"{where}: a point is [x, y]")


def _need(d: dict, keys: tuple, where: str) -> None:
    for k in keys:
        if not isinstance(d.get(k), (int, float)) or isinstance(d.get(k), bool):
            raise ValueError(f"{where}: {k} must be a number")


def _rect(r, where: str) -> None:
    if not isinstance(r, list) or len(r) != 4 or not all(isinstance(v, (int, float)) and not isinstance(v, bool) for v in r) or r[0] >= r[2] or r[1] >= r[3]:
        raise ValueError(f"{where}: rect is [left, front, right, back]")


def _strung(it: dict) -> None:
    """What hangs between points needs to know where they are; and a decoration, when it's up."""
    t = it.get("t")
    if t == "stringlights" or t == "garland" and it.get("to") is not None:
        _point(it.get("to"), f"{t} to")
    if t == "fairylights":
        runs = (it.get("paths") or []) + ([it["path"]] if it.get("path") else [])
        if not isinstance(it.get("along") or [], list) or not all(a in ("roof", "left", "right") for a in it.get("along") or []):
            raise ValueError("fairylights along: any of roof, left and right")
        for run in runs:
            if not isinstance(run, list) or not 2 <= len(run) <= 60:
                raise ValueError("fairylights path: 2 to 60 points")
            for p in run:
                _point(p, "fairylights path")
                if len(p) != 3:
                    raise ValueError("fairylights path: a point is [x, y, z]")
    if not isinstance(it.get("colors") or [], list) or not all(isinstance(c, str) and _COLOUR.match(c) for c in it.get("colors") or []):
        raise ValueError(f"{t} colors: a list of colours, #rrggbb")
    when = it.get("when")
    if when is not None and not (isinstance(when, list) and len(when) == 2 and all(isinstance(d, str) and re.fullmatch(r"\d\d-\d\d", d) for d in when)):
        raise ValueError(f'{t} when: two dates, ["12-01", "01-06"]')


def _building(b: dict, seen: set, rooms: set) -> None:
    floors = _list(b, "floors", "")
    if not floors:
        raise ValueError("It has no floors")
    for f in floors:
        fid = f.get("id")
        if not isinstance(fid, str) or not _ID.match(fid) or fid in seen or fid in ("house", "all"):
            raise ValueError(f"Floor id {fid!r}: each needs its own, in a-z, 0-9 and _")
        seen.add(fid)
        if not _list(f, "rooms", f"{fid}: "):
            raise ValueError(f"{fid} has no rooms")
        for r in f["rooms"]:
            rid = r.get("id")
            if not isinstance(rid, str) or not _ID.match(rid) or rid in rooms:
                raise ValueError(f"Room id {rid!r}: each needs its own, in a-z, 0-9 and _")
            rooms.add(rid)
            poly = r.get("poly")
            if not isinstance(poly, list) or not 3 <= len(poly) <= 40:
                raise ValueError(f"{rid}: poly needs 3 to 40 corners")
            for p in poly:
                _point(p, rid)
            if abs(_area(poly)) < 0.05:
                raise ValueError(f"{rid}: its outline has no area")
            for p in r.get("lamps") or []:
                _point(p, f"{rid} lamps")
        for o in _list(f, "openings", f"{fid}: "):
            _point(o.get("at"), f"{fid} opening")
            _need(o, ("w",), f"{fid} opening")
        for it in _list(f, "items", f"{fid}: "):
            _need(it, ("x", "y"), f"{fid} item {it.get('t')}")
            _strung(it)
        for bl in _list(f, "blocks", f"{fid}: "):
            _rect(bl.get("rect"), f"{fid} block")
    need = {"gable": ("eaves", "ridge"), "hip": ("eaves", "ridge"), "flat": ("z",), "lean": ("z0", "z1"), "chimney": ("x", "y", "z0", "z1"),
            "frontgable": ("x0", "x1", "y", "eaves", "ridge", "back", "backlow"),
            "solar": ("x", "y", "w", "l"), "rooflight": ("x", "y", "w", "l")}
    for r in _list(b, "roofs", ""):
        t = r.get("t")
        if t not in need:
            raise ValueError(f"Unknown roof {t!r}")
        _need(r, need[t], f"roof {t}")
        if t in ("gable", "hip", "flat", "lean"):
            _rect(r.get("rect"), f"roof {t}")


def _area(poly: list) -> float:
    return sum(p[0] * q[1] - q[0] * p[1] for p, q in zip(poly, poly[1:] + poly[:1])) / 2


def check(data) -> dict:
    """The house, or ValueError saying what's wrong with the file."""
    if not isinstance(data, dict) or not isinstance(data.get("floors"), list):
        raise ValueError("This isn't a house file")
    if data.get("format", 1) != 1:
        raise ValueError("This house file is for a newer version of the add-on: update it first")
    _plain(data, "", [MAX_PARTS])
    seen: set = set()
    rooms: set = set()
    _building(data, seen, rooms)
    for o in _list(data, "outbuildings", ""):
        _building(o, seen, rooms)
    site = data.get("site")
    if site is not None:
        if not isinstance(site, dict):
            raise ValueError("site must be an object")
        _list(site, "items", "site: ")
        _list(site, "fences", "site: ")
        for a in _list(site, "areas", "site: "):
            slab, start = a.get("slab"), a.get("from")
            if slab is not None:
                _point(slab, "slab")
                if len(slab) != 2 or not all(0.1 <= v <= 3 for v in slab):
                    raise ValueError("slab is [across, front to back], each 0.1 to 3 metres")
            if start is not None:
                _point(start, "slabs from")
    lights: set = set()  # (those on one switch share an id)
    for it in _outside(data):
        if not isinstance(it["id"], str) or not _ID.match(it["id"]) or it["id"] in rooms:
            raise ValueError(f"Light id {it['id']!r}: not a room's, in a-z, 0-9 and _")
        lights.add(it["id"])
    seen_by: set = set()
    for c in cameras(data):
        if not isinstance(c["id"], str) or not _ID.match(c["id"]) or c["id"] in seen_by:
            raise ValueError(f"Camera id {c['id']!r}: each needs its own, in a-z, 0-9 and _")
        seen_by.add(c["id"])
    rooms |= lights
    if len(rooms) > MAX_ROOMS or len(seen) > MAX_FLOORS:
        raise ValueError(f"Up to {MAX_ROOMS} rooms (with outside lights) and {MAX_FLOORS} floors")
    if site is not None:
        _rect(site.get("rect"), "site")
        ids: set = set()
        for it in _list(site, "items", "site: "):
            _need(it, ("x", "y"), f"site item {it.get('t')}")
            _strung(it)
            if "id" in it:
                if not isinstance(it["id"], str) or not _ID.match(it["id"]) or it["id"] in (ids if it.get("t") in LIGHTS + DECORATIONS else ids | lights):
                    raise ValueError(f"Car id {it['id']!r}: each needs its own, in a-z, 0-9 and _")
                if it.get("t") not in LIGHTS + DECORATIONS:
                    ids.add(it["id"])
    _usable(data)
    return data


def _usable(data: dict) -> None:
    """Everything the add-on works out from a house worked out once, so a file it couldn't use (e.g. a
    mistake made editing it by hand) is refused with a message, not saved and then in the way."""
    from src import links
    try:
        places(data), cameras(data), cars(data), decorated(data), links._find_parts(data), links.aircon(data)
    except Exception as err:
        raise ValueError(f"Something in the file isn't as it should be ({type(err).__name__}: {err})") from None


def too_new(data, version: Optional[str]) -> Optional[str]:
    """The version a house file says it needs ("needs": "0.8.0"), if this one is older."""
    def parts(v):
        m = re.fullmatch(r"(\d+)\.(\d+)\.(\d+)", v) if isinstance(v, str) else None
        return tuple(map(int, m.groups())) if m else None
    needs, have = parts(data.get("needs")) if isinstance(data, dict) else None, parts(version)
    return data["needs"] if needs and have and needs > have else None


def floors(house: dict) -> list[dict]:
    """[{"id", "name", "rooms": [{"id", "name"}]}], the house's floors and then its outbuildings'."""
    out = []
    for b in [house, *(house.get("outbuildings") or [])]:
        for f in b["floors"]:
            out.append({"id": f["id"], "name": f.get("name") or f["id"],
                        "rooms": [{"id": r["id"], "name": r.get("name") or r["id"]} for r in f["rooms"]]})
    return out


LIGHTS = ("lantern", "walllight", "pendant", "postlight", "spotlight", "stringlights")  # items that can be an outside light, with an id
DECORATIONS = ("xmastree", "garland", "fairylights", "pumpkin")  # and those with lights of their own, indoors or out


CAMERAS = ("camera", "doorbell")  # on a wall or in the garden, each with an id


def cameras(house: dict) -> list[dict]:
    """[{"id", "name", "t"}]: the cameras and doorbells drawn, for Settings to say which is which."""
    items = [it for b in [house, *(house.get("outbuildings") or [])] for f in b["floors"] for it in f.get("items") or []]
    return [{"id": it["id"], "name": str(it.get("name") or it["id"]), "t": it["t"]}
            for it in items + ((house.get("site") or {}).get("items") or []) if it.get("t") in CAMERAS and it.get("id")]


def _outside(house: dict) -> list[dict]:
    """The outside lights' items: fixed to a building's walls (out: 1), or in the garden; and decorations'."""
    fixed = [it for b in [house, *(house.get("outbuildings") or [])] for f in b["floors"]
             for it in f.get("items") or [] if it.get("out") or it.get("t") in DECORATIONS]
    return [it for it in fixed + ((house.get("site") or {}).get("items") or []) if it.get("t") in LIGHTS + DECORATIONS and "id" in it]


def places(house: dict) -> list[dict]:
    """Where lights can be: floors(), and outside lights and decorations as floors of their own ("*outside", "*decor").
    Those on one switch (the same id) are there once, where the first is."""
    kind, names = {}, {}
    for it in _outside(house):
        kind.setdefault(it["id"], it["t"])
        names[it["id"]] = names.get(it["id"]) or it.get("name")

    def group(gid: str, name: str, kinds: tuple) -> list[dict]:
        found = [{"id": i, "name": str(names[i] or i)} for i, t in kind.items() if t in kinds]
        return [{"id": gid, "name": name, "rooms": found}] if found else []
    return floors(house) + group("*outside", "Outside", LIGHTS) + group("*decor", "Decorations", DECORATIONS)


def cars(house: dict) -> list[dict]:
    """[{"id", "name", "t"}]: what's outside that comes and goes (cars, a charging cable)."""
    return [{"id": it["id"], "name": str(it.get("name") or it["id"]), "t": it.get("t")}
            for it in (house.get("site") or {}).get("items") or [] if it.get("id") and it.get("t") not in LIGHTS + DECORATIONS + CAMERAS]


def decorated(house: dict) -> dict:
    """{a decoration's id: [the rooms it's in]}, for those indoors: their lights are with the room's."""
    from src.links import _inside
    out: dict = {}
    for b in [house, *(house.get("outbuildings") or [])]:
        for f in b["floors"]:
            for it in f.get("items") or []:
                if it.get("t") in DECORATIONS and "id" in it and not it.get("out"):
                    for r in f["rooms"]:
                        if _inside(it["x"], it["y"], r["poly"]) and r["id"] not in out.setdefault(it["id"], []):
                            out[it["id"]].append(r["id"])
    return {k: v for k, v in out.items() if v}


class HouseStore:
    """The house in use: yours (house.json in the add-on's data) or, until there is one, the sample."""

    def __init__(self, data_dir: Optional[str]) -> None:
        self._path = os.path.join(data_dir, "house.json") if data_dir else None
        with open(SAMPLE, encoding="utf-8") as f:
            self._sample = json.load(f)
        self.house, self.sample = self._sample, True
        for path in (self._path, self._path + ".bak") if self._path else ():
            try:
                with open(path, encoding="utf-8") as f:
                    self.house, self.sample = check(json.load(f)), False
                break
            except FileNotFoundError:
                if path == self._path:
                    break  # (none kept, or put back to the sample: its .bak isn't used)
            except Exception:
                logger.warning("The house file %s couldn't be read", os.path.basename(path), exc_info=True)

    def save(self, data) -> dict:
        house = check(data)
        if self._path:
            tmp = self._path + ".tmp"
            with open(tmp, "w", encoding="utf-8") as f:
                json.dump(house, f, separators=(",", ":"))
                f.flush()
                os.fsync(f.fileno())
            if os.path.exists(self._path):
                os.replace(self._path, self._path + ".bak")
            os.replace(tmp, self._path)
        self.house, self.sample = house, False
        logger.info("House loaded: %d floors, %d rooms", len(floors(house)), sum(len(f["rooms"]) for f in floors(house)))
        return house

    @property
    def has_previous(self) -> bool:
        return bool(self._path) and os.path.exists(self._path + ".bak")

    def previous(self) -> dict:
        """Back to the house before this one (which is then the one before)."""
        if not self.has_previous:
            raise ValueError("There's no house file from before")
        with open(self._path + ".bak", encoding="utf-8") as f:
            return self.save(json.load(f))

    def use_sample(self) -> dict:
        if self._path and os.path.exists(self._path):
            os.replace(self._path, self._path + ".bak")
        self.house, self.sample = self._sample, True
        return self.house
