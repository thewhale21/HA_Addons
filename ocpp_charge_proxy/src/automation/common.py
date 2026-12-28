"""The automation's shared helpers and constants (src/automation/__init__.py has the overview):
every part of the Automation class imports them all."""
from __future__ import annotations

import asyncio
import copy
import datetime
import functools
import hashlib
import logging
import math
import os
import random
import time
import uuid
from dataclasses import dataclass
from typing import Awaitable, Callable, Optional

from src import jsonfile
from src.plan_check import SETTLE_S, check_plan
from src.ready_time import ALL_DAY_TIMES, check_unplug_times
from src.saving_sessions import session_id

logger = logging.getLogger("src.automation")  # (one name in the log for the whole package)

REPLUG_WAIT_S = 30
STARTUP_READY_S = 180  # keep trying to set the ready time this long after start-up
READY_RETRY_MIN = (1, 2, 5, 10, 10, 15, 15, 30)  # setting the ready time failed: tried again after these
GRACEFUL_UNPLUG_S = 60  # with Force schedule on supplier: wait this long for it to stop a session (default)
MAX_UNPLUG_WAIT_S = 600
PENDING_TICK_S = 2  # check this often while waiting
TICK_S = 15
NEXT_SLOTS = 12  # the next slots published for Predbat's rate overrides (src/ha_entities.py)
SLOT_LEAD_MIN = 5  # ...each dropped this long before it starts (Settings tab), so a planner can replan
CATCH_UP_S = 600  # a scheduled time is still run if noticed within this (or if nothing's come after it): more
# than the longest re-plug wait (off_s, 300 s), during which the loop doesn't look
MAX_ONE_OFF_DAYS = 62  # a one-off slot can be at most this far ahead
# How many schedule times can be saved: your own (weekly, and one-offs still to come) and
# everything (with the charges the add-on adds, and one-offs kept for 14 days after they ran)
MAX_YOUR_ENTRIES = 100
MAX_ENTRIES = 1000
MISSED_MAX_S = 86400  # after a restart, times missed while stopped are looked for this far back
REPLUG_UNPLUG_MARGIN_S = 60  # no re-plug if a scheduled unplug comes before it'd be plugged back in + this
ACTIONS = ("plug", "unplug")
AUTO_SOURCE = "auto_plug"  # entries added by an auto plug-in charge
CHARGE_NOW_SOURCE = "charge_now"  # ... or by the Charge now button
CAR_PLUGGED_SOURCE = "car_plugged"  # ... or by the car plugged in sensor
SAVING_SOURCE = "saving_session"  # ... or before a saving session
AUTO_SCHED_SOURCE = "auto_schedule"  # ... or by the automatic schedule (src/auto_schedule.py)
AUTO_SOURCES = (AUTO_SOURCE, CHARGE_NOW_SOURCE, CAR_PLUGGED_SOURCE, SAVING_SOURCE, AUTO_SCHED_SOURCE)
# Charges that come before the automatic schedule: it plans around them, never takes time from them
FIRST_SOURCES = (AUTO_SOURCE, CHARGE_NOW_SOURCE, CAR_PLUGGED_SOURCE, SAVING_SOURCE)
# The automatic schedule's rules: a plan made by older ones is made again (e.g. after an update)
AUTO_PLAN_VERSION = 17
# (a change from a page that was behind, on a time the add-on has since moved)
_MOVED = "The schedule changed just before that (the automatic schedule planned again): have a look and try again"
SOURCE_NAMES = {AUTO_SOURCE: "Auto plug-in charge", CHARGE_NOW_SOURCE: "Charge now",
                CAR_PLUGGED_SOURCE: "Car plugged in charge", SAVING_SOURCE: "Saving session charge"}
SAVING_KEEP = datetime.timedelta(days=8)  # a saving session is remembered this long after it ends (the
# Sessions tab shows the last week's)
MIN_PRECHARGE_MIN = 15  # less than this left before a session: no charge before it
ONE_OFF_KEEP = datetime.timedelta(days=14)  # one-off times (and skips) are kept this long after they ran
MAX_START_DELAY_MIN = 60  # the random start delay is at most this
DEFAULT_START_DELAY = {"enabled": False, "max_min": 10}


@dataclass(frozen=True)
class ReplugOptions:
    """Re-plug defaults (the web page's settings are saved over them)."""

    enabled: bool = True
    after_min: int = 10
    attempts: int = 3
    off_s: int = REPLUG_WAIT_S  # left unplugged this long before plugging back in

    def as_dict(self) -> dict:
        return {"enabled": self.enabled, "after_min": self.after_min, "attempts": self.attempts, "off_s": self.off_s}


def _next_half_hour(t: datetime.datetime) -> datetime.datetime:
    """`t` if it's on the hour or half hour, else the next one (14:01 -> 14:30)."""
    t = t.replace(second=0, microsecond=0)
    return t if t.minute in (0, 30) else t + datetime.timedelta(minutes=30 - t.minute % 30)


def _iso_local(dt: Optional[datetime.datetime]) -> Optional[str]:
    return dt.isoformat(timespec="seconds") if dt else None


def _iso_from_epoch(t: Optional[float]) -> Optional[str]:
    if t is None:
        return None
    return datetime.datetime.fromtimestamp(t, datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _parse_hhmm(value) -> tuple[int, int]:
    if isinstance(value, str):
        return _parse_hhmm_str(value)
    return _parse_hhmm_any(value)


@functools.lru_cache(maxsize=4096)
def _parse_hhmm_str(value: str) -> tuple[int, int]:
    """(The same few times come up on every tick: remembered.)"""
    return _parse_hhmm_any(value)


def _parse_hhmm_any(value) -> tuple[int, int]:
    try:
        hh, mm = str(value).strip().split(":")
        h, m = int(hh), int(mm)
    except (ValueError, AttributeError):
        raise ValueError(f"Time must be HH:MM, got {value!r}") from None
    if not (0 <= h <= 23 and 0 <= m <= 59):
        raise ValueError(f"Time must be HH:MM, got {value!r}")
    return h, m


def _parse_iso(value) -> Optional[datetime.datetime]:
    if not value:
        return None
    try:
        dt = datetime.datetime.fromisoformat(str(value).replace("Z", "+00:00"))
    except ValueError:
        return None
    return dt if dt.tzinfo else dt.astimezone()


def _flag(value, name: str, default: bool) -> bool:
    """A true/false setting: None is the default; anything but a real boolean is refused
    (so the text "false" isn't taken as on)."""
    if value is None:
        return default
    if not isinstance(value, bool):
        raise ValueError(f"{name} must be true or false")
    return value


def _parse_date(value) -> datetime.date:
    try:
        return datetime.date.fromisoformat(str(value))
    except ValueError:
        raise ValueError(f"Date must be YYYY-MM-DD, got {value!r}") from None


def validate_block(raw: dict) -> dict:
    """An off-peak time: {id, start "HH:MM", end "HH:MM", days [0=Mon..6=Sun]};
    overnight when end <= start (it starts on the days given)."""
    if not isinstance(raw, dict):
        raise ValueError("Each off-peak time must be an object")
    h1, m1 = _parse_hhmm(raw.get("start"))
    h2, m2 = _parse_hhmm(raw.get("end"))
    if (h1, m1) == (h2, m2):
        raise ValueError("An off-peak time must start and end at different times")
    days = raw.get("days", list(range(7)))
    if not isinstance(days, list) or not days or any(
        not isinstance(d, int) or isinstance(d, bool) or not 0 <= d <= 6 for d in days
    ):
        raise ValueError("Days must be a non-empty list of 0 (Mon) to 6 (Sun)")
    return {"id": str(raw.get("id") or uuid.uuid4().hex[:8]), "start": f"{h1:02d}:{m1:02d}",
            "end": f"{h2:02d}:{m2:02d}", "days": sorted(set(days))}


# (see mend_runaway)
MEND_OVER, MEND_GAP, MEND_ALONE = (datetime.timedelta(minutes=m) for m in (750, 90, 360))
MEND_WAIT_S = 120
MEND_TRIES = 2
AUTO_DONE_KEEP = datetime.timedelta(days=3)  # what ran before the automatic schedule was turned off: kept this long back


def minus(windows: list, cuts: list) -> list:
    """`windows` [(a, b)] with the `cuts` [(a, b)] taken out."""
    out = list(windows)
    for ca, cb in cuts:
        nxt = []
        for a, b in out:
            if cb <= a or ca >= b:
                nxt.append((a, b))
                continue
            if a < ca:
                nxt.append((a, ca))
            if cb < b:
                nxt.append((cb, b))
        out = nxt
    return out


def without_fallbacks(entries: list) -> list:
    """The entries but the unplugs kept only for when the schedule is off ("only_off")."""
    return [e for e in entries if not e.get("only_off")]


def validate_entry(raw: dict, today: Optional[datetime.date] = None) -> dict:
    """A schedule entry: {id, time "HH:MM", days [0=Mon..6=Sun], action, enabled},
    or a one-off: the same with "date": "YYYY-MM-DD" (days is then that day). With
    `today` (a change being saved), a one-off can't be more than MAX_ONE_OFF_DAYS ahead."""
    if not isinstance(raw, dict):
        raise ValueError("Each entry must be an object")
    h, m = _parse_hhmm(raw.get("time"))
    action = raw.get("action")
    if action not in ACTIONS:
        raise ValueError(f"Action must be one of {ACTIONS}, got {action!r}")
    if raw.get("date"):
        date = _parse_date(raw["date"])
        if today is not None and date > today + datetime.timedelta(days=MAX_ONE_OFF_DAYS):
            raise ValueError(f"A one-off slot can be at most {MAX_ONE_OFF_DAYS} days ahead")
        out = {
            "id": str(raw.get("id") or uuid.uuid4().hex[:8]),
            "time": f"{h:02d}:{m:02d}",
            "days": [date.weekday()],
            "date": date.isoformat(),
            "action": action,
            "enabled": _flag(raw.get("enabled"), "enabled", True),
        }
        if raw.get("source") in AUTO_SOURCES:
            out["source"] = raw["source"]
            if raw.get("only_off"):
                # A charge's own unplug where it joined a scheduled slot (the slot's unplug ends
                # it): it only runs while the schedule is off, so turning the schedule off
                # doesn't leave the car plugged in after the charge
                out["only_off"] = True
        trims = raw.get("trims")
        if isinstance(trims, dict):  # what this charge changed in the schedule (put back if it's deleted)
            out["trims"] = {
                "skips": [{"entry_id": str(k["entry_id"]), "date": str(k["date"])} for k in trims.get("skips") or []
                          if isinstance(k, dict) and k.get("entry_id") and k.get("date")],
                "added": [str(i) for i in trims.get("added") or [] if isinstance(i, (str, int))],
            }
        return out
    days = raw.get("days", list(range(7)))
    if not isinstance(days, list) or not days or any(
        not isinstance(d, int) or isinstance(d, bool) or not 0 <= d <= 6 for d in days
    ):
        raise ValueError("Days must be a non-empty list of 0 (Mon) to 6 (Sun)")
    return {
        "id": str(raw.get("id") or uuid.uuid4().hex[:8]),
        "time": f"{h:02d}:{m:02d}",
        "days": sorted(set(days)),
        "action": action,
        "enabled": _flag(raw.get("enabled"), "enabled", True),
    }


def charge_shown(p: dict) -> tuple:
    """What Charge now's "over the daily limit" question showed ({over, moved}), to the
    nearest 5 minutes (a few seconds passing between asking and going ahead isn't a change)."""
    o = p.get("over") or {}
    near = lambda v: round(float(v or 0) / 5)
    return (p.get("moved") or None, tuple(near(o.get(k)) for k in ("before", "after", "added", "left")))


def plugged_windows(events, open_until=None):
    """(time, is_plug) events in time order -> the stretches plugged in, as
    (start, end). A stretch still open at the last event is left out, or
    with `open_until`, ends then (a plug-in that's never unplugged)."""
    windows = []
    state, since = None, None
    for t, plug in events:
        if plug and state is not True:
            state, since = True, t
        elif not plug:
            if state is True:
                windows.append((since, t))
            state = False
    if open_until is not None and state is True and since < open_until:
        windows.append((since, open_until))
    return windows


def _hours(minutes: int) -> str:
    """360 -> "6", 330 -> "5.5"."""
    return f"{minutes / 60:g}"


def _rolling_hours(reset: Optional[str]) -> Optional[int]:
    """limit_reset "48h": no more than the limit in any 48 hours (rolling)."""
    if reset and reset.endswith("h") and reset[:-1].isdigit():
        return int(reset[:-1])
    return None


def limit_length(reset: Optional[str]) -> datetime.timedelta:
    """How long the daily limit is counted over: N hours for "Nh", else 24."""
    return datetime.timedelta(hours=_rolling_hours(reset) or 24)


def _fixed(reset: Optional[str]) -> Optional[str]:
    """The reset time ("HH:MM") if the limit resets at a set time every day."""
    return reset if reset and _rolling_hours(reset) is None else None


def limit_period_text(reset: Optional[str]) -> str:
    """"a day" / "in any 48 hours", for messages."""
    hours = _rolling_hours(reset)
    return f"in any {hours} hours" if hours and hours != 24 else "a day"


def window_minutes(windows, start, end=datetime.timedelta(days=1)) -> int:
    """Plugged-in minutes (real ones: the night the clocks go back has an
    extra hour) from `start` to `end` (or for `end`, a timedelta: 24 hours)."""
    if isinstance(end, datetime.timedelta):
        end = start + end
    return int(round(sum(max(0.0, (min(y, end) - max(x, start)).total_seconds()) for x, y in windows) / 60))


def _system_localize(naive: datetime.datetime) -> datetime.datetime:
    return naive.astimezone()


def period_start(t: datetime.datetime, reset: str, localize=_system_localize) -> datetime.datetime:
    """The start of the limit day `t` is in, for a limit that resets every day
    at `reset` ("HH:MM", e.g. Octopus: 12:00), by the clock."""
    h, m = _parse_hhmm(reset)
    wall = t.replace(tzinfo=None)  # local clock time
    start = wall.replace(hour=h, minute=m, second=0, microsecond=0)
    if start > wall:
        start -= datetime.timedelta(days=1)
    start = localize(start)
    if start > t:  # the clocks changed in between
        start = localize(start.replace(tzinfo=None) - datetime.timedelta(days=1))
    return start


def limit_end(start: datetime.datetime, reset: Optional[str], localize=_system_localize) -> datetime.datetime:
    """When the limit day (or rolling period) from `start` ends: the reset
    time the next day by the clock (23 or 25 hours when the clocks change),
    or 24 (N) hours on."""
    if _fixed(reset):
        return localize(start.replace(tzinfo=None) + datetime.timedelta(days=1))
    return start + limit_length(reset)


def limit_starts(windows, after, until, reset: Optional[str] = None, localize=_system_localize) -> list:
    """Where the 24 hours a daily limit is checked over start. reset None
    (rolling): any 24 hours, i.e. from each stretch's start between `after`
    and `until`; "Nh": the same over N hours (looking back N hours from a
    day after `after`, i.e. from now).
    reset "HH:MM": the limit resets then every day, so each limit day a
    stretch is in, from after `after` (i.e. not over yet when `after` is a
    day ago) to `until`."""
    if not _fixed(reset):
        if reset:
            after += datetime.timedelta(days=1) - limit_length(reset)
        # a stretch already going at `after` (e.g. one that's never unplugged) counts from then
        return sorted({max(a, after) for a, b in windows if b > after and a <= until})
    out = set()
    for a, b in windows:
        for t in (a, b - datetime.timedelta(microseconds=1)):
            s = period_start(t, reset, localize)
            if after < s <= until:
                out.add(s)
    return sorted(out)


def longest_day(windows, after, until, reset: Optional[str] = None, localize=_system_localize):
    """The most plugged-in minutes in any 24 hours a daily limit is checked
    over (see limit_starts): (minutes, start), or None."""
    worst = None
    for a in limit_starts(windows, after, until, reset, localize):
        total = window_minutes(windows, a, limit_end(a, reset, localize))
        if worst is None or total > worst[0]:
            worst = (total, a)
    return worst


def limit_day_text(start: datetime.datetime, reset: Optional[str]) -> str:
    """"the 24 hours from Sat 18:00" / "the day from Sat 12:00 (the limit resets at 12:00)"."""
    if not _fixed(reset):
        return f"the {_rolling_hours(reset) or 24} hours from {start.strftime('%a %H:%M')}"
    return f"the day from {start.strftime('%a %H:%M')} (the limit resets at {reset})"


def _local_now() -> datetime.datetime:
    return datetime.datetime.now().astimezone()


def timezone_name() -> str:
    return os.environ.get("TZ") or _local_now().tzname() or "UTC"



FREE_MOVES = ("before", "after", "bank")
  # where a slot in a free electricity session goes

def kind_of(r: dict) -> str:
    """A session's kind: "free" (a free electricity session) or "saving"."""
    return "free" if r.get("kind") == "free" else "saving"


def is_free(r: dict) -> bool:
    return kind_of(r) == "free"


def session_name(r: dict) -> str:
    return "Free electricity session" if is_free(r) else "Saving session"


def _sid(x: dict) -> str:
    """A session's id: from its times (a free electricity session's marked as one)."""
    return ("free-" if is_free(x) else "") + session_id(x["start"], x["end"])


# (all of it, private names too, for the class's parts: `from src.automation.common import *`)
__all__ = [k for k in list(globals()) if not k.startswith("__")]
