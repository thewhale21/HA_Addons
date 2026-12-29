"""Appliances and robot vacuums: which ones the house has, what's chosen for each in Settings, and which
are running or have finished.

The add-on works out what's running itself (Watch), so the page and every card say the same, and a wash
that ends while nobody's looking is still shown as finished. A vacuum's own state is read where it's drawn.
Kept free of Home Assistant, so it can be tested on its own.
"""
from __future__ import annotations

import json
import logging
import math
import os
import re
from typing import Optional

from src.links import _inside, _num, domain

logger = logging.getLogger(__name__)

NAMES = {"washer": "Washing machine", "dishwasher": "Dishwasher", "oven": "Oven", "cooker": "Cooker", "vacuum": "Robot vacuum"}
# What may be chosen: is it running and how long's left; and for a vacuum itself, the room it's in and its battery
CHOICES = {"run": ("sensor", "binary_sensor", "switch", "input_boolean"), "left": ("sensor",),
           "robot": ("vacuum",), "room": ("sensor",), "battery": ("sensor",)}
_KEY = re.compile(r"[a-z0-9_]{1,40}(/[a-z0-9_.\-]{1,20}){1,4}")
W_ON = 10.0  # a power reading: running from this many watts...
QUIET_S = 300  # ...until it's been below for this long (a wash soaks, a dishwasher rests)
MIN_RUN_S = 60  # anything shorter was only switched on and off
SHOW_S = 12 * 3600  # finished is shown for this long at most
_DONE = re.compile(r"\b(finish\w*|complete\w*|done|end|ended)\b")
_IDLE = re.compile(r"\b(not|idle|off|ready|inactive|stand ?by|stop\w*|delay\w*|wait\w*|schedul\w*|initial|abort\w*|none|no)\b")
_RUN = re.compile(r"run|wash|rins|spin|dry|bak|heat|cook|steam|paus|progress|activ|in use|\bon\b|weigh|detect|sens|cool|soak|steril|main|hold|roast|grill|clean|yes|true")


def machines(house: dict) -> list[dict]:
    """[{"key", "name", "t", "floor", "i", "at": [x, y, z], "room"}]: every appliance and robot vacuum drawn
    indoors. z: from its floor. The key says where it is, as a part's does (src/links.py)."""
    out: list = []
    for b in [house, *(house.get("outbuildings") or [])]:
        for f in b["floors"]:
            for i, it in enumerate(f.get("items") or []):
                t, base = it.get("t"), None
                if t not in ("washer", "dishwasher", "cooker", "vacuum", "units") and not (t == "tall" and it.get("oven")):
                    continue
                base = f"{f['id']}/{t}/{_num(it['x'])}/{_num(it['y'])}"
                a = math.radians(it.get("r") or 0)

                def put(kind: str, key: str, name, dx: float, dy: float, z: float) -> None:
                    x, y = it["x"] + dx * math.cos(a) - dy * math.sin(a), it["y"] + dx * math.sin(a) + dy * math.cos(a)
                    room = next((r["id"] for r in f["rooms"] if _inside(x, y, r["poly"])), None) or \
                        next((r["id"] for r in f["rooms"] if _inside(it["x"], it["y"], r["poly"])), None)
                    out.append({"key": key, "name": str(name or NAMES[kind])[:60], "t": kind, "floor": f["id"], "i": i,
                                "at": [round(x, 3), round(y, 3), z], "room": room})

                if t == "units":
                    n = 0
                    for h in it.get("has") or []:
                        if isinstance(h, list) and len(h) > 1 and h[0] in ("washer", "dishwasher") and isinstance(h[1], (int, float)):
                            n += 1
                            put(h[0], f"{base}/{h[0]}-{n}", None, h[1], -(it.get("d") or .6) / 2, .6)
                elif t == "vacuum":
                    put("vacuum", base, it.get("name"), 0, -.15, .15)
                else:
                    put("oven" if t == "tall" else t, base, it.get("name"), 0, -(it.get("d") or .6) / 2, 1.1 if t == "tall" else .6)
    count: dict = {}
    for m in out:
        count.setdefault(m["name"], []).append(m)
    for same in count.values():
        if len(same) > 1:
            for n, m in enumerate(same, 1):
                m["name"] = f"{m['name']} {n}"
    return out


def valid_appliances(value) -> dict:
    """{an appliance's key: {"name", "run", "left"}, or for a vacuum {"name", "robot", "room", "battery"}}, only
    what's chosen. Raises ValueError."""
    if not isinstance(value, dict) or len(value) > 60:
        raise ValueError("appliances must be an object: {appliance: {run, left}}")
    out = {}
    for key, c in value.items():
        if not _KEY.fullmatch(str(key)):
            raise ValueError(f"Unknown appliance: {key}")
        if not isinstance(c, dict) or set(c) - {*CHOICES, "name"}:
            raise ValueError(f"{key}: name, run, left, robot, room and battery")
        kept = {}
        for k, v in c.items():
            if v in (None, ""):
                continue
            if k == "name":
                if not isinstance(v, str) or len(v) > 60:
                    raise ValueError("A name is up to 60 letters")
                if v.strip():
                    kept[k] = v.strip()
            elif domain(v) not in CHOICES[k]:
                raise ValueError(f"{v} can't be used for this")
            else:
                kept[k] = v
        if kept:
            out[key] = kept
    return out


def chosen(house: dict, settings: dict) -> list[dict]:
    """The machines with something chosen, for the drawing: machines(), by the name given, and "e", the entities."""
    have = settings.get("appliances") or {}
    out = []
    for m in machines(house) if have else []:
        c = have.get(m["key"]) or {}
        e = {k: v for k, v in c.items() if k in (("robot", "room", "battery") if m["t"] == "vacuum" else ("run", "left"))}
        if e:
            out.append({**m, "name": c.get("name") or m["name"], "e": e})
    return out


def entities(house: dict, settings: dict) -> set:
    return {v for m in chosen(house, settings) for v in m["e"].values()}


def robots(house: dict, settings: dict) -> set:
    """The vacuums that may be started and sent back from the house."""
    return {m["e"]["robot"] for m in chosen(house, settings) if "robot" in m["e"]}


def reading(entity: str, st: Optional[dict]):
    """What a state says: True (running), False (not), "done" (it says it's finished), a number (watts), or None (not known)."""
    s = str((st or {}).get("state") or "").lower().replace("_", " ").strip()
    if s in ("", "unavailable", "unknown"):
        return None
    if domain(entity) != "sensor":
        return s == "on"
    unit = ((st or {}).get("attributes") or {}).get("unit_of_measurement")
    try:
        v = float(s)
    except ValueError:
        pass
    else:
        if not math.isfinite(v):
            return None
        return v * {"kW": 1000.0, "MW": 1e6}.get(unit, 1.0) if unit in ("W", "kW", "MW") else v > 0
    if _DONE.search(s) and not re.search(r"\bnot\b", s):
        return "done"
    return not _IDLE.search(s) and bool(_RUN.search(s))


class Watch:
    """Follows each appliance: running since when, and when it finished. Kept in /data, so a restart in the
    middle of a wash doesn't lose it."""

    def __init__(self, data_dir: Optional[str] = None) -> None:
        self._path = os.path.join(data_dir, "appliances.json") if data_dir else None
        self._now: dict = {}  # key -> {"e", "run", "since", "done", "low"}
        try:
            if self._path:
                with open(self._path, encoding="utf-8") as f:
                    kept = json.load(f)
                self._now = {k: v for k, v in kept.items() if isinstance(v, dict) and isinstance(v.get("e"), str)}
        except FileNotFoundError:
            pass
        except Exception:
            logger.warning("What was running before couldn't be read", exc_info=True)

    def update(self, wanted: list[dict], states: dict, now: float) -> dict:
        """{key: {"run": True, False or None (not known), "since", "done"}} for each appliance in chosen()."""
        out, before = {}, json.dumps(self._now, sort_keys=True)
        mine = {m["key"]: m["e"]["run"] for m in wanted if "run" in m["e"]}
        self._now = {k: v for k, v in self._now.items() if mine.get(k) == v["e"]}
        for key, e in mine.items():
            says, m = reading(e, states.get(e)), self._now.get(key)
            if says is None:
                out[key] = {"run": None, "since": None, "done": self._recent(m, now)}
                continue
            if m is None:  # (the first time: if it's finished already, that isn't news)
                m = self._now[key] = {"e": e, "run": False, "since": None, "done": None, "low": None}
            on = says is True
            if type(says) is float:
                m["low"] = None if says >= W_ON else m.get("low") or now
                on = says >= W_ON or bool(m["run"]) and now - m["low"] < QUIET_S
            if on and not m["run"]:
                m.update(run=True, since=now, done=None)
            elif not on and m["run"]:
                end = m["low"] if type(says) is float and m["low"] else now
                m.update(run=False, done=end if says == "done" or end - (m["since"] or 0) >= MIN_RUN_S else None, since=None)
            out[key] = {"run": m["run"], "since": m["since"], "done": self._recent(m, now)}
        if json.dumps(self._now, sort_keys=True) != before:
            self._save()
        return out

    @staticmethod
    def _recent(m: Optional[dict], now: float) -> Optional[float]:
        done = (m or {}).get("done")
        return done if isinstance(done, (int, float)) and now - done < SHOW_S and not (m or {}).get("run") else None

    def _save(self) -> None:
        if not self._path:
            return
        try:
            with open(self._path + ".tmp", "w", encoding="utf-8") as f:
                json.dump(self._now, f)
            os.replace(self._path + ".tmp", self._path)
        except OSError:
            logger.warning("What's running couldn't be kept", exc_info=True)
