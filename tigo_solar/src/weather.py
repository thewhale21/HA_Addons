"""How sunny it was: hour by hour, from Open-Meteo (open-meteo.com: free for private use, no account),
kept in the add-on's own history (src/store.py, table weather). Only asked for when it's switched on
(Settings), with your home's position rounded to about a kilometre.

- the past: satellite measurements where there are any (Europe, Africa, the Americas, Asia: from 2025, and
  parts of Europe from 1983), over the weather models' hours (from 2022; before that, the ERA5 reanalysis);
- the last days and the next ones: the forecast (with the satellite's over the hours gone by).

Every hour is the average over the hour up to it, as Open-Meteo gives it, by its end (seconds, UTC)."""
from __future__ import annotations

import asyncio
import datetime
import logging
import math
from typing import Callable, Optional

logger = logging.getLogger(__name__)

SATELLITE = "https://satellite-api.open-meteo.com/v1/archive"
MODELS = "https://historical-forecast-api.open-meteo.com/v1/forecast"
OLDER = "https://archive-api.open-meteo.com/v1/archive"
FORECAST = "https://api.open-meteo.com/v1/forecast"
LIGHT = ("shortwave_radiation", "direct_normal_irradiance", "diffuse_radiation")
MODEL, MEASURED = 1, 2  # kind: how good an hour's figures are
RECENT_DAYS, AHEAD_DAYS = 7, 7
RECENT_EVERY_S = 3 * 3600
RETRY_S = 1800
GAP_S = 2.0


class WeatherError(Exception):
    pass


def parse(data, kind: int) -> list[tuple]:
    """[(end of the hour, ghi, dni, dhi, temp or None, kind)] from an answer; hours without light figures left out."""
    if not isinstance(data, dict) or data.get("error"):
        raise WeatherError(str((data or {}).get("reason") or "an answer that isn't weather") if isinstance(data, dict) else "an answer that isn't weather")
    hourly = data.get("hourly") or {}
    times = hourly.get("time") or []
    cols = [hourly.get(k) or [] for k in (*LIGHT, "temperature_2m")]

    def at(col, i):
        v = col[i] if i < len(col) else None
        return float(v) if isinstance(v, (int, float)) and not isinstance(v, bool) and math.isfinite(v) else None

    out = []
    for i, t in enumerate(times):
        if not isinstance(t, (int, float)):
            continue
        ghi, dni, dhi, temp = (at(c, i) for c in cols)
        if ghi is None or dni is None or dhi is None:
            continue
        out.append((int(t), max(0.0, ghi), max(0.0, dni), max(0.0, dhi), temp, kind))
    return out


async def fetch(url: str, params: dict) -> dict:
    import aiohttp

    async with aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=60)) as session:
        async with session.get(url, params=params) as resp:
            try:
                data = await resp.json(content_type=None)
            except Exception:
                data = None
            if resp.status != 200 or not isinstance(data, dict):
                reason = data.get("reason") if isinstance(data, dict) else None
                raise WeatherError(f"Open-Meteo answered {resp.status}{f': {reason}' if reason else ''}")
            return data


class Weather:
    def __init__(self, store, get: Callable = fetch, now: Optional[Callable[[], datetime.datetime]] = None, sleep=asyncio.sleep) -> None:
        self.store, self._get, self._sleep = store, get, sleep
        self._now = now or (lambda: datetime.datetime.now(datetime.timezone.utc))
        self._recent_at: Optional[float] = None
        self._wait_till = 0.0
        self.error: Optional[str] = None

    async def _ask(self, url: str, place: tuple, start: Optional[str], end: Optional[str], kind: int, **more) -> list[tuple]:
        names = LIGHT if kind == MEASURED else (*LIGHT, "temperature_2m")
        params = {"latitude": place[0], "longitude": place[1], "hourly": ",".join(names), "timezone": "GMT", "timeformat": "unixtime", **more}
        if start:
            params.update(start_date=start, end_date=end)
        if kind == MEASURED:
            params["models"] = "satellite_radiation_seamless"
        return parse(await self._get(url, params), kind)

    async def _measured(self, place: tuple, start: str, end: str) -> None:
        """The satellite's hours over the models'. (Not everywhere has them: that's no reason to stop.)"""
        try:
            self.store.put_weather(await self._ask(SATELLITE, place, start, end, MEASURED))
        except Exception as err:
            logger.debug("No satellite measurements for %s to %s: %s", start, end, err)

    async def update(self, place: tuple, first_day: Optional[str]) -> bool:
        """Read what's missing: the last days and the next, then a month of the past. True if there's more to read."""
        now = self._now()
        if now.timestamp() < self._wait_till:
            return False
        try:
            more = await self._update(place, first_day, now)
            self.error = None
            return more
        except asyncio.CancelledError:
            raise
        except Exception as err:
            self.error = str(err) or type(err).__name__
            self._wait_till = now.timestamp() + RETRY_S
            logger.info("The weather couldn't be read (%s): trying again in %d min", self.error, RETRY_S // 60)
            return False

    async def _update(self, place: tuple, first_day: Optional[str], now: datetime.datetime) -> bool:
        place = (round(place[0], 2), round(place[1], 2))
        if self.store.note("place") != f"{place[0]},{place[1]}":
            self.store.clear_weather()  # (a different place, or the first time)
            self.store.set_note("place", f"{place[0]},{place[1]}")
            self._recent_at = None
        today = now.date()
        since = today - datetime.timedelta(days=RECENT_DAYS)
        if self._recent_at is None or now.timestamp() - self._recent_at >= RECENT_EVERY_S:
            self.store.put_weather(await self._ask(FORECAST, place, None, None, MODEL, past_days=RECENT_DAYS, forecast_days=AHEAD_DAYS))
            await self._sleep(GAP_S)
            await self._measured(place, since.isoformat(), today.isoformat())
            self._recent_at = now.timestamp()
            return True
        if not first_day:
            return False
        month = today.replace(day=1)
        while month.isoformat() >= first_day[:8] + "01":
            key = month.isoformat()[:7]
            end = min((month + datetime.timedelta(days=32)).replace(day=1) - datetime.timedelta(days=1), since)
            if month <= end and (self.store.note("weather:" + key) or "") < end.isoformat():
                url = MODELS if month.year >= 2022 else OLDER
                self.store.put_weather(await self._ask(url, place, month.isoformat(), end.isoformat(), MODEL))
                await self._sleep(GAP_S)
                await self._measured(place, month.isoformat(), end.isoformat())
                self.store.set_note("weather:" + key, end.isoformat())  # (this month's: a day more each day)
                return True
            month = (month - datetime.timedelta(days=1)).replace(day=1)
        return False
