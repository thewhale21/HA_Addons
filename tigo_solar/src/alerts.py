"""Warnings: each problem is told once when it's found, and once more when it's over. Remembered in
/data/alerts.json, so a restart doesn't tell it again."""
from __future__ import annotations

import datetime
import json
import logging
import os
import time
from typing import Callable, Optional

logger = logging.getLogger(__name__)

CLEAR_S = 24 * 3600  # over for this long before it's called over
KEPT = 60  # past problems kept for the page


def _date(day: str) -> str:
    try:
        d = datetime.date.fromisoformat(day)
    except (TypeError, ValueError):
        return str(day)
    return f"{d.day} {d:%B}"


class Alerts:
    def __init__(self, data_dir: Optional[str], link, settings, clock: Callable[[], float] = time.time) -> None:
        self._path = os.path.join(data_dir, "alerts.json") if data_dir else None
        self.link, self.settings, self._clock = link, settings, clock
        self.open: dict = {}  # id -> {"title", "text", "since", "status", "found", "told", "clear"}
        self.past: list = []  # the ones that are over, newest first, with "over"
        self.reported: Optional[str] = None
        try:
            if self._path:
                with open(self._path, encoding="utf-8") as f:
                    data = json.load(f)
                self.open = {str(k): v for k, v in (data.get("open") or {}).items() if isinstance(v, dict) and "title" in v and "text" in v}
                self.past = [p for p in (data.get("past") or []) if isinstance(p, dict)][:KEPT]
                self.reported = data.get("reported")
        except FileNotFoundError:
            pass
        except Exception:
            logger.warning("The warnings given before (%s) are unreadable: starting again", self._path)

    def _save(self) -> None:
        if not self._path:
            return
        try:
            with open(self._path + ".tmp", "w", encoding="utf-8") as f:
                json.dump({"open": self.open, "past": self.past, "reported": self.reported}, f, indent=1)
            os.replace(self._path + ".tmp", self._path)
        except Exception:
            logger.warning("Couldn't save the warnings", exc_info=True)

    def told(self, key: str) -> bool:
        return bool((self.open.get(key) or {}).get("told"))

    def set_reported(self, month: str) -> None:
        self.reported = month
        self._save()

    async def update(self, problems: list, today: str) -> None:
        now = self._clock()
        before = json.dumps(self.open, sort_keys=True)
        seen = {p["id"]: p for p in problems}
        for key, p in seen.items():
            row = self.open.setdefault(key, {"found": today, "told": False})
            if row.get("status") == "weak" and p["status"] in ("stopped", "silent"):
                row["told"] = False  # (worse than it was)
            row.update(title=p["title"], text=p["text"], status=p["status"], since=min(row.get("since") or p["since"] or today, p["since"] or today), clear=None)
            if not row["told"] and self.settings.data["alerts"]:
                row["told"] = await self.send(f"{p['title']} needs looking at", f"{p['text']} (since {_date(row['since'])}).", key)
        for key in [k for k in self.open if k not in seen]:
            row = self.open[key]
            muted = key.startswith("panel:") and int(key[6:]) in self.settings.data["muted"]
            if not row.get("clear"):
                row["clear"] = now
            if not muted and now - row["clear"] < CLEAR_S:
                continue  # (it can come and go: over once it's stayed away)
            if row["told"] and not muted and self.settings.data["alerts"]:
                if not await self.send(f"{row['title']} is back to normal", f"It was: {row['text']}", key):
                    continue
            elif row["told"]:
                await self._dismiss(key)
            del self.open[key]
            self.past = [{**row, "id": key, "over": today}, *self.past][:KEPT]
        if json.dumps(self.open, sort_keys=True) != before:
            self._save()

    async def _dismiss(self, key: str) -> None:
        try:
            await self.link.call_service("persistent_notification", "dismiss", {"notification_id": self._id(key)})
        except Exception:
            logger.debug("Couldn't dismiss the notification", exc_info=True)

    @staticmethod
    def _id(key: str) -> str:
        return "tigo_solar_" + "".join(c if c.isalnum() else "_" for c in key)

    async def send(self, title: str, text: str, key: str) -> bool:
        """To Home Assistant's notifications and the services chosen. True if any of them took it."""
        if self.link is None:
            return False
        ok = False
        try:
            await self.link.call_service("persistent_notification", "create", {"title": title, "message": text, "notification_id": self._id(key)})
            ok = True
        except Exception as err:
            logger.info("Home Assistant didn't take a notification (%s)", str(err) or type(err).__name__)
        for service in self.settings.data["notify"]:
            try:
                await self.link.call_service("notify", service, {"title": title, "message": text})
                ok = True
            except Exception as err:
                logger.warning("notify.%s didn't take a message (%s)", service, str(err) or type(err).__name__)
        if ok:
            logger.info("Told: %s: %s", title, text.replace("\n", ", "))
        return ok
