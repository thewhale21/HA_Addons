"""Every few minutes: reads the weather (src/weather.py, if it's switched on), works out how the panels are
doing (src/insights.py), warns when one stops performing (src/alerts.py), and puts the short of it in the
shared state for the page and the sensors."""
from __future__ import annotations

import asyncio
import datetime
import logging
import os
import time
from typing import Optional

from src.alerts import Alerts
from src.insights import Insights, Site, day_middles, sides
from src.weather import GAP_S, Weather

logger = logging.getLogger(__name__)

EVERY_S = 600
FIRST_S = 5  # sooner than that while Home Assistant or Tigo hasn't answered yet
KEEP_EVERY_S = 3 * 3600  # what's been worked out is written down this often, for a quick start
SILENT_H = 4  # hours of daylight without a reading from Tigo
BAD = ("stopped", "weak", "silent")


class Analyst:
    def __init__(self, store, state, settings, collector, link=None, data_dir: Optional[str] = None, weather: Optional[Weather] = None) -> None:
        self.store, self.state, self.settings, self.collector, self.link = store, state, settings, collector, link
        self.weather = weather or Weather(store)
        self.insights = Insights(store, collector.today)
        self.alerts = Alerts(data_dir, link, settings)
        self.wake = asyncio.Event()
        self.home: Optional[tuple] = None  # Home Assistant's own place
        self.currency: Optional[str] = None
        self.health: list = []
        self.whole: list = []
        self._stopping = False
        self._asked = False  # Home Assistant's told where home is
        self._kept = os.path.join(data_dir, "insights.bin") if data_dir else None
        self._kept_at: Optional[float] = None
        self._loaded = False
        self._waited = 0
        self._more_weather = False
        self._one: set = set()  # strings that looked like two sides of a roof, but face the same way (shade)
        self._middles: tuple = (None, {})  # when they were last worked out, and each panel's middle of the day

    # --- where and what ---------------------------------------------------------------------

    async def _ask_home(self) -> None:
        if self._asked or self.link is None:
            return
        if self.home is None and self.store.note("home"):
            lat, lon, currency = self.store.note("home").split(",")
            self.home, self.currency = (float(lat), float(lon)), currency or None
        try:
            c = await self.link.query({"type": "get_config"})
            lat, lon = float(c["latitude"]), float(c["longitude"])
            self.currency = c.get("currency") or None
            self.home = (round(lat, 2), round(lon, 2)) if (lat, lon) != (0.0, 0.0) else None
            if self.home:
                self.store.set_note("home", f"{self.home[0]},{self.home[1]},{self.currency or ''}")  # (known at once after a restart)
            self._asked = True
        except (ConnectionError, asyncio.TimeoutError, KeyError, TypeError, ValueError):
            pass  # (not connected yet: the next time)

    @property
    def place(self) -> Optional[tuple]:
        """Where the panels are, if the weather's to be read."""
        if not self.settings.data["weather"]:
            return None
        own = self.settings.data["location"]
        return (round(own[0], 2), round(own[1], 2)) if own else self.home

    def site(self) -> Site:
        from src.collector import _zone

        return Site(sides(self.collector.system["panels"], self._middles[1], self._one), self.place, _zone(self.state.timezone), self.settings.data["planes"])

    # --- the loop -----------------------------------------------------------------------------

    async def run(self) -> None:
        try:
            while True:
                wait = EVERY_S
                self.wake.clear()
                try:
                    if not await self.step():
                        wait = FIRST_S
                    elif self._more_weather:
                        wait = 1
                except Exception:
                    logger.warning("Working out how the panels are doing failed", exc_info=True)
                try:
                    await asyncio.wait_for(self.wake.wait(), wait)
                except asyncio.TimeoutError:
                    pass
        finally:
            self._stopping = True

    async def step(self) -> bool:
        """One round. False while there's nothing to go by yet."""
        await self._ask_home()
        if not self.collector.system["panels"] or not self.store.first_day():
            self._publish()
            return False
        if self.settings.data["weather"] and self.place is None and self._waited < 6:
            self._waited += 1  # (Home Assistant's link is a moment away: not all of it twice)
            return False
        place = self.place
        self._more_weather = False
        if place:
            t0 = time.monotonic()
            while await self.weather.update(place, self.store.first_day()):
                self._more_weather = True
                if time.monotonic() - t0 > 30:
                    break  # (what there is, meanwhile)
                await asyncio.sleep(GAP_S)
            else:
                self._more_weather = False
        key = (self.collector.today()[:7], self.store.done_count("panels") // 15)
        if self._middles[0] != key:  # (each month, and as the history comes in)
            self._middles = (key, await asyncio.to_thread(day_middles, self.store))
        site = self.site()
        self._publish(working=True)
        if not self._loaded and self._kept:
            await asyncio.to_thread(self.insights.load, self._kept)
        self._loaded = True
        job = asyncio.ensure_future(asyncio.to_thread(self.insights.update, site, lambda: self._stopping))
        while not (await asyncio.wait({job}, timeout=1))[0]:
            self._publish(working=True)
        changed = await job
        if self._kept and changed and (self._kept_at is None or time.monotonic() - self._kept_at > KEEP_EVERY_S):
            self._kept_at = time.monotonic()
            try:
                await asyncio.to_thread(self.insights.save, self._kept)
            except Exception:
                logger.warning("Couldn't keep what was worked out: it's worked out again after a restart", exc_info=True)
        if self._same_way():
            return await self.step()
        self.health = await asyncio.to_thread(self.insights.health, self.settings.data["sensitivity"])
        self.whole = await asyncio.to_thread(self.insights.whole)
        if not self._more_weather:
            # (while the past is still coming in, half a picture would warn about things that aren't so)
            early = self._reading_history()
            await self.alerts.update([p for p in self.problems() if not early or p["id"] == "silent" or p["id"] in self.alerts.open], self.collector.today())
            await self._report()
        await asyncio.to_thread(self._sum_up)
        return self.home is not None or not self.settings.data["weather"] or bool(self.settings.data["location"])

    def _same_way(self) -> bool:
        """Has a string been taken as two sides that turn out to face the same way? (Shade kept some of its
        panels' mornings or evenings down.) Then it's one."""
        by: dict = {}
        for g, fit in self.insights.fits.items():
            name, side, _ = g.rpartition(", ")
            if side and name not in self._one:
                by.setdefault(name, []).append(fit[0])
        site = self.insights.site
        found = {n for n, f in by.items() if len(f) > 1 and f"{n}, morning side" in site.of and all(abs((a - f[0] + 180) % 360 - 180) < 50 for a in f)}
        self._one |= found
        return bool(found)

    def _reading_history(self) -> bool:
        h = self.state.history or {}
        return bool(h.get("running")) and (h.get("done") or 0) < min(h.get("days") or 0, 21)

    def problems(self) -> list[dict]:
        """What's wrong now: [{"id", "title", "text", "since"}]."""
        names = {p["id"]: p.get("label") or p["id"] for p in self.collector.system["panels"]}
        muted = set(self.settings.data["muted"])
        out = [{"id": f"panel:{h['id']}", "status": h["status"], "title": f"Panel {names.get(h['id'])}", "text": h["text"], "since": h["since"]}
               for h in self.health if h["status"] in BAD and h["id"] not in muted]
        # (a whole string or the system down: its panels have nothing beside them to be compared with)
        out += [{"id": w["id"], "status": "low", "title": "Solar output", "text": w["text"], "since": w["since"]} for w in self.whole]
        quiet = self._silent()
        if quiet:
            out.append(quiet)
        return out

    def _silent(self) -> Optional[dict]:
        """No readings from Tigo for hours of daylight."""
        now = self.collector.local_now()
        day = now.date().isoformat()
        try:
            up = datetime.datetime.fromisoformat(f"{day} {self.state.sunrise}")
            down = datetime.datetime.fromisoformat(f"{day} {self.state.sunset}")
            last = datetime.datetime.fromisoformat(self.state.as_of) if self.state.as_of else up
        except (TypeError, ValueError):
            return None
        here = now.replace(tzinfo=None)
        since = max(up, last)
        # (from an hour after sunrise: in the gloom the panels may not have woken up)
        if here >= down - datetime.timedelta(hours=1) or here - max(since, up + datetime.timedelta(hours=1)) < datetime.timedelta(hours=SILENT_H):
            return None
        why = f" ({self.state.error})" if self.state.error else ": is the Tigo gateway (CCA) online?"
        return {"id": "silent", "status": "silent", "title": "Tigo", "since": day,
                "text": f"No readings from Tigo for over {SILENT_H} hours of daylight{why}"}

    # --- the short of it --------------------------------------------------------------------------

    def _publish(self, working: bool = False) -> None:
        done = self.insights.progress
        self.state.insights = {**(self.state.insights or {}), "working": working and done is not None,
                               "progress": round(done[0] / done[1], 2) if done else None, "weather": self._weather_line()}

    def _weather_line(self) -> dict:
        span = self.store.weather_span()
        first = self.store.first_day()
        return {"on": self.settings.data["weather"], "place": self.place is not None, "error": self.weather.error, "reading": self._more_weather,
                "from": datetime.datetime.fromtimestamp(span[0], datetime.timezone.utc).date().isoformat() if span else None,
                "needed": first, "measured": round((span[3] or 0) / span[2], 2) if span else None}

    def _sum_up(self) -> None:
        ins, today = self.insights, self.collector.today()
        d = datetime.date.fromisoformat(today)
        ago = lambda n: (d - datetime.timedelta(days=n)).isoformat()  # noqa: E731
        month = ins.performance(ago(30), ago(1))
        shade = ins.shading(ago(30), ago(1))
        self.state.insights = {
            "version": ins.version, "working": False, "progress": None, "weather": self._weather_line(),
            "learning": bool(self.place) and ins.site is not None and any(g not in ins.site.planes for g in ins.site.groups),
            "today": ins.today_so_far(),
            "performance": month["total"]["performance"], "shade": shade["share"], "shade_wh": shade["lost"],
            "forecast": ins.forecast(),
            "problems": [{**p, "told": self.alerts.told(p["id"])} for p in self.problems()],
            "panels": {str(h["id"]): {"status": h["status"], "text": h["text"], "since": h["since"]} for h in self.health},
            "price": self.settings.data["price"], "currency": self.currency,
        }

    def strings(self) -> list[dict]:
        """Which way each string faces: set, learned, or a guess (for the Settings)."""
        from src.insights import usual_plane

        site, out = self.site(), []
        for g in site.groups:
            fit = self.insights.fits.get(g)
            own = site.set_planes.get(g)
            plane = own or (fit[:2] if fit else usual_plane(site))
            out.append({"string": g, "kwp": round(site.kw[g], 2), "panels": len(site.of[g]), "facing": plane[0], "tilt": plane[1],
                        "how": "set" if own else "learned" if fit else "guess",
                        "learned": {"facing": fit[0], "tilt": fit[1], "fit": round(fit[2], 2)} if fit else None})
        return out

    # --- the month's report --------------------------------------------------------------------------

    def report_text(self, month: str) -> Optional[str]:
        """A month ("YYYY-MM") in a few lines."""
        first = datetime.date.fromisoformat(month + "-01")
        last = (first + datetime.timedelta(days=32)).replace(day=1) - datetime.timedelta(days=1)
        t = self.insights.performance(first.isoformat(), last.isoformat())["total"]
        if not t["days"]:
            return None
        lines = [f"{t['made'] / 1000:.0f} kWh made" + (f", worth {self._money(t['made'])}" if self.settings.data["price"] else "")]
        old = self.insights.performance(first.replace(year=first.year - 1).isoformat(), (last.replace(day=min(last.day, 28), year=last.year - 1) if last.month == 2 else last.replace(year=last.year - 1)).isoformat())["total"]
        if old["days"] >= 0.9 * t["days"] and old["made"]:
            lines[0] += f" ({(t['made'] / old['made'] - 1) * 100:+.0f}% on the year before)"
        if t["performance"] is not None:
            lines.append(f"{t['performance'] * 100:.0f}% of what the weather allowed")
        if t["shade"]:
            lines.append(f"Lost to shade: {t['shade'] / 1000:.1f} kWh")
        n = len([h for h in self.health if h["status"] in BAD])
        lines.append("All panels are working as they should" if not n else f"{n} panel{'s need' if n > 1 else ' needs'} looking at")
        return "\n".join(lines)

    def _money(self, wh: float) -> str:
        sign = {"GBP": "£", "EUR": "€", "USD": "$", "AUD": "$", "CAD": "$"}.get(self.currency or "")
        v = f"{wh / 1000 * self.settings.data['price']:.2f}"
        return f"{sign}{v}" if sign else f"{v} {self.currency or ''}".strip()

    async def _report(self) -> None:
        if not self.settings.data["report"]:
            return
        d = datetime.date.fromisoformat(self.collector.today())
        month = (d.replace(day=1) - datetime.timedelta(days=1)).isoformat()[:7]
        if d.day > 5 or self.alerts.reported == month or not self.store.is_done((d.replace(day=1) - datetime.timedelta(days=1)).isoformat(), "day"):
            return
        text = await asyncio.to_thread(self.report_text, month)
        if text and await self.alerts.send(f"Solar in {datetime.date.fromisoformat(month + '-01'):%B}", text, "report"):
            self.alerts.set_reported(month)
