"""What it did and why: one line for each thing the add-on did or saw happen (plugged in or
unplugged and for what, your supplier starting or stopping a session, the ready time set or
moved, the automatic schedule planning again, a restart, warnings), with the reason in words
and the details behind it. Shown on the Overview and the Sessions tab, and in the diagnostics
bundle (/api/activity).

Each event: {"at": ISO UTC, "cat": ["charging" | "schedule" | "supplier" | "problems", ...],
"who": who did it, "level": "info" | "warn" | "ok", "title", "why", "details": [[label, value],
...], "go": "<tab>:<row>" (the setting it's about, optional)}. Kept KEEP_DAYS days (at most
MAX_EVENTS) in activity.json.

`LogEvents` turns the add-on's own warnings and errors in the log into events (once an hour
each), so a problem shows here without every place that logs one having to add it too."""
from __future__ import annotations

import logging
import os
import re
import time
from typing import Callable, Optional

from src import jsonfile
from src.log_filters import redact_secrets
from src.timeutil import iso_utc

logger = logging.getLogger(__name__)

KEEP_DAYS = 14
_URL_AUTH = re.compile(r"(://[^:/@\s]+:)[^@\s]+@")
_KEY_VAL = re.compile(r"(?i)\b(password|passwd|token|api[_-]?key|secret|authorization)(\s*[=:]\s*)[^\s,;&]+")


def hide_secrets(text: str) -> str:
    """The connection key (as the log hides it), a password in a URL and anything like password=... hidden."""
    text = redact_secrets(text)
    text = _URL_AUTH.sub(lambda m: m.group(1) + "***@", text)
    return _KEY_VAL.sub(lambda m: m.group(1) + m.group(2) + "***", text)
MAX_EVENTS = 3000
CATS = ("charging", "schedule", "supplier", "problems", "other")  # (other: under All only)


class ActivityLog:
    def __init__(self, data_dir: Optional[str] = None, clock: Callable[[], float] = time.time) -> None:
        self._path = os.path.join(data_dir, "activity.json") if data_dir else None
        self._clock = clock
        self.events: list = []

        def use(data: dict) -> None:
            self.events = [e for e in data.get("events") or [] if isinstance(e, dict) and e.get("at")]
        jsonfile.load(self._path, "activity", use, backup=False)
        self.on_event: Optional[Callable[[dict], None]] = None  # (the page's live updates)

    def add(self, title: str, why: str = "", cat=("charging",), who: str = "", level: str = "info",
            details: Optional[list] = None, go: Optional[str] = None) -> dict:
        ev = {"at": iso_utc(self._clock()), "cat": [c for c in cat if c in CATS] or ["charging"],
              "who": who, "level": level if level in ("info", "warn", "ok") else "info",
              "title": str(title)[:200], "why": str(why or "")[:600],
              "details": [[str(k)[:60], str(v)[:300]] for k, v in (details or []) if v not in (None, "")]}
        if go:
            ev["go"] = go
        cutoff = iso_utc(self._clock() - KEEP_DAYS * 86400)
        self.events = [e for e in self.events if e["at"] >= cutoff][-(MAX_EVENTS - 1):] + [ev]
        if self._path:
            jsonfile.save(self._path, {"events": self.events}, "activity", backup=False, quiet=True)
        if self.on_event is not None:
            try:
                self.on_event(ev)
            except Exception:
                logger.debug("Activity: not pushed", exc_info=True)
        return ev

    def recent(self, since: Optional[str] = None, limit: int = 500) -> list:
        """Newest first."""
        out = [e for e in self.events if not since or e["at"] > since]
        return list(reversed(out[-limit:]))


def log_title(text: str, levelno: int = logging.WARNING) -> tuple:
    """A log line as (title, why): "Ready time not set: refused..." -> its part before ": "; else
    its start up to a bracket, ";" or ".", e.g. "Home Assistant link lost (502, ...); reconnecting"
    -> "Home Assistant link lost" (with the whole line as the why); else "Warning" or "Error"."""
    head, _, rest = text.partition(": ")
    if rest and len(head) <= 80:
        return head, rest
    m = re.match(r"(.{6,80}?)(?: \(|; | - |\. |, )", text)
    if m:
        return m.group(1), text
    if len(text) <= 80:
        return text, ""
    return ("Error" if levelno >= logging.ERROR else "Warning"), text


class LogEvents(logging.Handler):
    """The add-on's warnings and errors (from src.*) as events. Loggers in `skip` add their own."""

    def __init__(self, activity: ActivityLog, skip=("src.stop_watch", "src.ready_nudge", "src.activity"),
                 every_s: float = 3600) -> None:
        super().__init__(logging.WARNING)
        self.activity = activity
        self.skip = tuple(skip)
        self.every_s = every_s
        self._last: dict = {}

    def emit(self, record: logging.LogRecord) -> None:
        try:
            if not record.name.startswith("src") or record.name.startswith(self.skip):
                return
            text = hide_secrets(record.getMessage().split("\n")[0].strip())
            now = self.activity._clock()
            if now - self._last.get(text, -1e18) < self.every_s:
                return
            self._last[text] = now
            if len(self._last) > 500:
                self._last = dict(list(self._last.items())[-250:])
            title, why = log_title(text, record.levelno)
            self.activity.add(title, why, cat=("problems",), who="The add-on's log", level="warn")
        except Exception:  # (never let the log fail)
            pass
