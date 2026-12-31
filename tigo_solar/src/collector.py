"""Reads Tigo: the latest readings every few minutes (poll), and the history from the day
the system started (backfill), into the store (src/store.py) and the shared state.

Each poll, for today (in the system's time zone):
- each panel's energy so far (aggenergy), and the day's total and reclaimed energy;
- the system's power by the minute, total, base and reclaimed (aggregate, minute);
- the days of this month and the months of this year (aggregate, day and month);
- each panel's power and reclaimed power at the latest reading (lastvalue), when there's a
  new one (Tigo only keeps the latest, so the add-on builds that history itself);
- now and then: the lifetime total, the plan (free or premium) and the system's layout.

The history, a day at a time, newest first, between polls: each panel's energy that day
and the system's power by the minute, and each month's days; a day is read once, and
yesterday once more after midnight (Tigo can still be catching up then).

Then each panel's power and reclaimed power through each day, newest first: Tigo keeps
them every 15 minutes (lastvalue, for a time), so each 15 minutes the system was making
power, that the add-on didn't read as it happened, is asked for once. Checked against the
system's power then before it's trusted: if Tigo's answers don't add up (e.g. it sends the
latest reading whatever the time), it stops and the charts estimate each panel instead.
"""
from __future__ import annotations

import asyncio
import contextlib
import datetime
import logging
import time
from typing import Callable, Optional

from src import tigo_data

logger = logging.getLogger(__name__)

POLL_S = 300  # free plan: Tigo's data changes about every 15 minutes
POLL_PREMIUM_S = 60
CONFIG_EVERY_S = 6 * 3600
LIFETIME_EVERY_S = 1800
BACKFILL_GAP_S = 3.0  # between history requests: gentle on Tigo
HISTORY_TRIES = 3  # a past day (or month) that keeps failing is left out after this many
BACKFILL_YEARS = 5  # looked back this far for the first month with production
ERROR_BACKOFF_S = (60, 120, 300, 600)
PANEL_SLOT_MIN = 15  # Tigo keeps each panel's readings this often
PANEL_NEAR_MIN = 7  # a reading this near a slot already covers it
PANEL_CHECKS = 3  # slots that must add up to the system's power before the rest are read
PANEL_MISSES = 6  # slots without an answer, or not adding up, before giving up (the brightest of a day each)
PANEL_NEW_DAYS, PANEL_BLOCK_DAYS = 14, 8  # see _panel_order
PANEL_PROBE_DAYS = 40  # the days they're looked for in


def _zone(name: Optional[str]):
    if not name:
        return None
    try:
        from zoneinfo import ZoneInfo
        return ZoneInfo(name)
    except Exception:
        return None


def _minute(hhmm: str) -> int:
    return int(hhmm[:2]) * 60 + int(hhmm[3:5])


def _days(start: str, end: str) -> list[str]:
    """Every day from start to end, both included, "YYYY-MM-DD"."""
    a, b = datetime.date.fromisoformat(start), datetime.date.fromisoformat(end)
    return [(a + datetime.timedelta(days=n)).isoformat() for n in range((b - a).days + 1)]


def _month_end(month: str) -> str:
    """The last day of a month ("YYYY-MM")."""
    first = datetime.date.fromisoformat(month + "-01")
    return ((first + datetime.timedelta(days=32)).replace(day=1) - datetime.timedelta(days=1)).isoformat()


class Collector:
    def __init__(self, client, store, state, layout=None,
                 now: Callable[[], datetime.datetime] = lambda: datetime.datetime.now(datetime.timezone.utc),
                 sleep=asyncio.sleep, clock: Callable[[], float] = time.monotonic) -> None:
        self.client = client
        self.store = store
        self.state = state
        self.layout = layout
        self._now = now
        self._sleep = sleep
        self._clock = clock
        self.system: dict = {"panels": [], "strings": [], "inverters": []}
        self._config_at: Optional[float] = None
        self._lifetime_at: Optional[float] = None
        self._info_day: Optional[str] = None
        self._last_reading: Optional[str] = None
        self._day: Optional[str] = None  # the day the last poll was for
        self._live: dict = {}  # panel ID -> {"power", "reclaimed", "energy_today"}
        self._start: Optional[str] = None  # the first day with production
        self.wake = asyncio.Event()  # (set to poll now, e.g. the page asked)
        self._panel_ok = 0  # each panel's history: slots that added up (PANEL_CHECKS: trusted)
        self._panel_bad = 0  # ... and that didn't, before it was trusted
        self._panel_off = ""  # the day Tigo turned out not to keep it: not asked again that day
        self._tried: set = set()  # slots Tigo answered for, or left out after HISTORY_TRIES failures
        self._order: tuple = (None, [])  # (what it's for, the days)
        self._empty: dict = {}  # day -> how many of its times Tigo had nothing for, before any it had
        self._slot_failed: dict = {}  # (day, slot) -> how often asking for it failed
        self._failed: dict = {}  # a past month or day -> how often reading it failed (see HISTORY_TRIES)

    # --- time ------------------------------------------------------------------------

    def local_now(self) -> datetime.datetime:
        now = self._now()
        zone = _zone(self.state.timezone)
        return now.astimezone(zone) if zone else now.astimezone()

    def today(self) -> str:
        return self.local_now().date().isoformat()

    # --- the system ------------------------------------------------------------------

    async def refresh_config(self) -> None:
        self.system = tigo_data.parse_config(await self.client.config())
        self._config_at = self._clock()
        self.state.strings = self.system["strings"]
        self.state.inverters = self.system["inverters"]
        self.publish_panels()
        logger.info("Tigo system: %d panels in %d strings", len(self.system["panels"]), len(self.system["strings"]))

    def publish_panels(self) -> None:
        """The panels with their place on the roof and their latest readings, for the page and sensors."""
        panels = self.layout.apply(self.system["panels"]) if self.layout else [dict(p) for p in self.system["panels"]]
        for p in panels:
            p.update(self._live.get(p["id"]) or {"power": None, "reclaimed": None, "energy_today": None})
        self.state.panels = panels
        self.state.layout_moved = bool(self.layout and self.layout.moved)

    async def refresh_info(self, day: str) -> None:
        info = tigo_data.parse_systeminfo(await self.client.systeminfo(day), day)
        if info["premium"] is not None:
            self.state.premium = info["premium"]
        self.state.timezone = info["timezone"] or self.state.timezone
        self.state.sunrise, self.state.sunset = info["sunrise"], info["sunset"]
        self._info_day = day

    # --- now -------------------------------------------------------------------------

    async def poll(self) -> None:
        """Read today's data (and finish yesterday's when the day has changed)."""
        if self._config_at is None or self._clock() - self._config_at >= CONFIG_EVERY_S:
            await self.refresh_config()
        day = self.today()
        if self._info_day != day:
            await self.refresh_info(day)
            day = self.today()  # (the time zone may have just become known)
        if self._day is not None and self._day != day:
            # A new day: yesterday's last readings, and it's done
            await self.read_day(self._day)
            self._live = {p: {**v, "energy_today": None} for p, v in self._live.items()}
        self._day = day

        energy = tigo_data.parse_aggenergy(await self.client.aggenergy(day))
        self.store.put_panel_energy(day, energy["panels"])
        for pid, wh in energy["panels"].items():
            self._live.setdefault(pid, {})["energy_today"] = wh

        rows = tigo_data.echart_rows(await self.client.aggregate("minute", day, day, line=True))
        self.store.put_system_power(rows)
        if rows:
            t, total, base, reclaimed = rows[-1]
            self.state.power, self.state.reclaimed, self.state.as_of = total, reclaimed, t
        else:
            self.state.power, self.state.reclaimed = 0.0, 0.0

        month_start = day[:8] + "01"
        days = tigo_data.echart_rows(await self.client.aggregate("day", month_start, day))
        self.store.put_system_energy((t[:10], tot, base, rec) for t, tot, base, rec in days)
        today_row = next((r for r in days if r[0][:10] == day), None)
        self.state.today_wh = energy["total"] if energy["total"] is not None else (today_row[1] if today_row else None)
        self.state.today_reclaimed_wh = energy["reclaimed"] if energy["reclaimed"] is not None else (
            today_row[3] if today_row else None)
        self.state.month_wh = sum(r[1] or 0 for r in days)
        months = tigo_data.echart_rows(await self.client.aggregate("month", day[:5] + "01-01", day))
        self.state.year_wh = sum(r[1] or 0 for r in months) if months else self.state.month_wh

        last = energy["last"]
        if last and last != self._last_reading and last[:10] == day:
            await self._read_panels(day, last)
        if self._lifetime_at is None or self._clock() - self._lifetime_at >= LIFETIME_EVERY_S:
            try:
                self.state.lifetime_wh = tigo_data._num((await self.client.lifetime() or {}).get("energy"))
                self._lifetime_at = self._clock()
            except Exception as err:
                logger.debug("The lifetime total didn't come: %s", err)
        self.publish_panels()
        self.state.last_poll = self._now().strftime("%Y-%m-%dT%H:%M:%SZ")

    async def _read_panels(self, day: str, last: str) -> None:
        """Each panel's power and reclaimed power at the latest reading."""
        hhmm = last[11:16]
        values = {}
        for kind in ("pin", "reclaimedPower"):
            try:
                values[kind] = tigo_data.parse_lastvalue(await self.client.lastvalue(day, kind, hhmm))
            except Exception as err:
                logger.debug("Tigo didn't send each panel's %s: %s", kind, err)
                values[kind] = {}
        power, reclaimed = values["pin"], values["reclaimedPower"]
        if power or reclaimed:
            self.store.put_panel_power(last, power, reclaimed)
            for pid in set(power) | set(reclaimed):
                live = self._live.setdefault(pid, {})
                live["power"], live["reclaimed"] = power.get(pid), reclaimed.get(pid)
        self._last_reading = last

    # --- history ---------------------------------------------------------------------

    async def read_day(self, day: str) -> None:
        """A whole day: each panel's energy and the system's power by the minute; done."""
        energy = tigo_data.parse_aggenergy(await self.client.aggenergy(day))
        self.store.put_panel_energy(day, energy["panels"])
        await self._sleep(BACKFILL_GAP_S)
        rows = tigo_data.echart_rows(await self.client.aggregate("minute", day, day, line=True))
        self.store.put_system_power(rows)
        if energy["total"] is not None:
            self.store.put_system_energy([(day, energy["total"],
                                           None if energy["reclaimed"] is None else energy["total"] - energy["reclaimed"],
                                           energy["reclaimed"])])
        self.store.mark_done(day, "day")

    async def find_start(self) -> Optional[str]:
        if self._start:
            return self._start
        day = self.today()
        start = (datetime.date.fromisoformat(day) - datetime.timedelta(days=365 * BACKFILL_YEARS)).replace(day=1)
        first = tigo_data.first_month(await self.client.aggregate("month", start.isoformat(), day))
        if first:
            # (its days: the first one with production)
            rows = tigo_data.echart_rows(await self.client.aggregate("day", first, min(_month_end(first[:7]), day)))
            self.store.put_system_energy((t[:10], tot, b, r) for t, tot, b, r in rows)
            self._start = next((t[:10] for t, tot, _, _ in rows if tot), first)
        return self._start

    async def backfill_step(self) -> bool:
        """Read one more piece of history. False when there's nothing left."""
        if not self.store.note("days:rechecked"):
            # (once: days read without each panel's energy are asked for again, in case Tigo has it after all)
            again = [d for d in self.store.days_without_panels() if d < self.today()]
            if again:
                logger.info("Asking Tigo again for each panel's energy on %d days, from %s", len(again), again[0])
                self.store.undo_done(again, "day")
            self.store.set_note("days:rechecked", "1")
        start = await self.find_start()
        today = self.today()
        if not start:
            self.state.history = {"from": None, "done": 0, "days": 0, "running": False}
            return False
        yesterday = (datetime.date.fromisoformat(today) - datetime.timedelta(days=1)).isoformat()
        days = _days(start, yesterday) if start <= yesterday else []
        # Each earlier month's days (one request a month; this month's come with each poll)
        months = sorted({d[:7] for d in days if d[:7] < today[:7]})
        for month in reversed(months):
            if not self.store.is_done(month, "month") and self._failed.get(month, 0) < HISTORY_TRIES:
                with self._counting(month):
                    rows = tigo_data.echart_rows(await self.client.aggregate("day", month + "-01", _month_end(month)))
                self.store.put_system_energy((t[:10], tot, b, r) for t, tot, b, r in rows)
                self.store.mark_done(month, "month")
                self._history(start, days)
                return True
        for day in reversed(days):
            if not self.store.is_done(day, "day") and self._failed.get(day, 0) < HISTORY_TRIES:
                with self._counting(day):
                    await self.read_day(day)
                self._history(start, days)
                return True
        self._history(start, days, running=False)
        return False

    @contextlib.contextmanager
    def _counting(self, what: str):
        """One Tigo keeps failing to send is left out (until the add-on's next start), so it doesn't
        hold up the rest."""
        try:
            yield
        except Exception:
            self._failed[what] = self._failed.get(what, 0) + 1
            if self._failed[what] == HISTORY_TRIES:
                logger.info("Tigo couldn't send %s after %d tries: carrying on without it", what, HISTORY_TRIES)
            raise

    # --- each panel through each day -------------------------------------------------

    def _slots(self, day: str) -> list[str]:
        """The 15 minutes of a day the system was making power ("HH:MM"), and not read
        yet as they happened."""
        rows = [r for r in self.store.system_power(day) if r[1]]
        if not rows:
            return []
        mins = lambda ts: int(ts[11:13]) * 60 + int(ts[14:16])  # noqa: E731
        first = -(-mins(rows[0][0]) // PANEL_SLOT_MIN) * PANEL_SLOT_MIN
        last = mins(rows[-1][0])
        if day == self._day and self._last_reading and self._last_reading[:10] == day:
            last = min(last, mins(self._last_reading))
        have = sorted({mins(t) for t, *_ in self.store.panel_power(day)})
        out = []
        for m in range(first, last + 1, PANEL_SLOT_MIN):
            if any(abs(h - m) <= PANEL_NEAR_MIN for h in have):
                continue
            out.append(f"{m // 60:02d}:{m % 60:02d}")
        return out

    def _panel_order(self, today: str) -> list[str]:
        """The days to read each panel through, first to last: the last few weeks, then the sunniest day of each
        block of days all the way back, then the next sunniest of each, and so on. It takes a day or more to read a
        year, and this has the whole year's shade (and which way the strings face) roughly known in a few hours."""
        key = (self._start, today, self.store.done_count("day"))
        if self._order[0] != key:
            days = _days(self._start, today)
            made = {d: tot or 0.0 for d, tot, *_ in self.store.system_energy(self._start, today)}
            new, old = days[-PANEL_NEW_DAYS:], days[:-PANEL_NEW_DAYS]
            rows = []
            for n in range(0, len(old), PANEL_BLOCK_DAYS):
                block = sorted(old[n:n + PANEL_BLOCK_DAYS], key=lambda d: made.get(d, 0.0), reverse=True)
                rows += [(rank, -n, d) for rank, d in enumerate(block)]
            self._order = (key, [*reversed(new), *(d for _r, _n, d in sorted(rows))])
        return self._order[1]

    async def panel_history_step(self) -> bool:
        """Read each panel at one more 15 minutes of the past. False when there's nothing
        left (or Tigo doesn't keep it)."""
        if self._panel_off and self._panel_off != self.today():
            self._panel_off, self._panel_ok, self._panel_bad = "", 0, 0
            self._tried.clear()
        if self._panel_off or not self._start:
            return False
        self._recheck()
        today = self.today()
        if not self._trusted():
            return await self._probe(today)
        for day in self._panel_order(today):
            if day != today and self.store.is_done(day, "panels"):
                continue
            todo = [s for s in self._slots(day) if (day, s) not in self._tried]
            if not todo:
                # (one with a slot that kept failing isn't done: it's asked for again after a restart)
                if day != today and self.store.is_done(day, "day") and not any(d == day for d, _ in self._slot_failed):
                    self.store.mark_done(day, "panels")
                continue
            hhmm = todo[0]
            first = day != today and not self.store.panel_power(day)
            if first:  # (the brightest time first: if Tigo has nothing for that, it hasn't the day)
                system = {t[11:16]: tot for t, tot, _, _ in self.store.system_power(day) if tot}
                hhmm = max(todo, key=lambda s: system.get(s, 0.0))
            power, reclaimed = await self._ask_slot(day, hhmm)
            if first and not power:
                self._empty[day] = self._empty.get(day, 0) + 1
                if self._empty[day] >= 2 and not any(d == day for d, _ in self._slot_failed):
                    logger.debug("Tigo has no readings of each panel for %s", day)
                    self.store.mark_done(day, "panels")
            if power:
                self.store.put_panel_power(f"{day} {hhmm}", power, reclaimed)
            self._panel_history(running=True)
            return True
        self._panel_history(running=False)
        return False

    def _recheck(self) -> None:
        """Once: the days finished before 0.8.1 are looked through again, as a slot Tigo failed to send was
        lost then. (Only what's missing is asked for.)"""
        if self.store.note("panels:rechecked"):
            return
        if self.store.done_count("panels") >= PANEL_CHECKS:
            self.store.set_note("panels:trusted", "1")  # (they were read, so Tigo does keep them)
        self.store.clear_done("panels")
        self.store.set_note("panels:rechecked", "1")

    async def _ask_slot(self, day: str, hhmm: str) -> tuple[dict, dict]:
        """Each panel's power and reclaimed power at a past time; one that fails is asked for again, up to HISTORY_TRIES times."""
        try:
            power = tigo_data.parse_lastvalue(await self.client.lastvalue(day, "pin", hhmm))
            await self._sleep(BACKFILL_GAP_S)
            reclaimed = tigo_data.parse_lastvalue(await self.client.lastvalue(day, "reclaimedPower", hhmm)) if power else {}
        except Exception:
            self._slot_failed[day, hhmm] = self._slot_failed.get((day, hhmm), 0) + 1
            if self._slot_failed[day, hhmm] >= HISTORY_TRIES:
                self._tried.add((day, hhmm))
            raise  # (tried again after the next reading)
        self._slot_failed.pop((day, hhmm), None)
        self._tried.add((day, hhmm))
        return power, reclaimed

    def _trusted(self) -> bool:
        return self._panel_ok >= PANEL_CHECKS or bool(self.store.note("panels:trusted"))

    async def _probe(self, today: str) -> bool:
        """Does Tigo keep each panel's past readings, and do they add up to the system's power then? Tried at the
        brightest time of each of the last days: at dawn and dusk Tigo often has nothing, which says nothing about
        the rest."""
        asked = {d for d, _ in self._tried}
        best = None  # (a day asked about before?, its power, day, slot)
        for day in reversed(_days(self._start, today)[-PANEL_PROBE_DAYS:]):
            todo = [s for s in self._slots(day) if (day, s) not in self._tried]
            if not todo:
                continue
            system = {t[11:16]: tot for t, tot, _, _ in self.store.system_power(day) if tot}
            slot = max(todo, key=lambda s: system.get(s, 0.0))
            row = (day not in asked, system.get(slot, 0.0), day, slot)
            best = max(best, row) if best else row
        if best is None:
            if self._panel_bad > self._panel_ok:
                self._give_up()
            return False  # (nothing to try it on yet)
        _new, _power, day, hhmm = best
        power, _reclaimed = await self._ask_slot(day, hhmm)
        near = [tot for t, tot, _, _ in self.store.system_power(day) if tot is not None and abs(_minute(t[11:16]) - _minute(hhmm)) <= PANEL_NEAR_MIN]
        got = sum(power.values())
        # (between the lowest and the highest the system's power was around then: clouds change it by the minute)
        if power and near and min(near) - max(30.0, 0.35 * min(near)) <= got <= max(near) + max(30.0, 0.35 * max(near)):
            self._panel_ok += 1  # (kept once it's trusted: it's asked for again then)
            if self._panel_ok >= PANEL_CHECKS:
                self.store.set_note("panels:trusted", "1")
                self._tried.clear()  # (the ones that didn't add up before: once more)
            self._panel_history(running=True)
            return True
        self._panel_bad += 1
        logger.debug("Each panel at %s %s: %d panels, %.0f W, where the system made %s W", day, hhmm, len(power), got, near[:1])
        if self._panel_bad >= PANEL_MISSES:
            self._give_up()
            return False
        return True

    def _give_up(self) -> None:
        self._panel_off = self.today()  # (tried again tomorrow)
        logger.info("Tigo didn't send each panel's readings for past times (or they didn't add up to "
                    "the system's power), so each panel is estimated for days before the add-on read them")
        self._panel_history(running=False, off=True)

    def _panel_history(self, running: bool, off: bool = False) -> None:
        h = dict(self.state.history or {})
        h["panels_running"] = running and not off
        h["panels_off"] = off
        h["panel_power_from"] = self.store.panel_power_since()
        h["panels_done"] = self.store.done_count("panels")
        h["panel_energy_from"] = self.store.panel_energy_since()
        # (about: 40 slots a day, two requests each)
        h["panels_hours"] = round(max(0, (h.get("days") or 0) - h["panels_done"]) * 40 * (2 * BACKFILL_GAP_S + 1.5) / 3600, 1)
        self.state.history = h

    def _history(self, start: str, days: list, running: bool = True) -> None:
        done = sum(1 for d in days if self.store.is_done(d, "day"))
        old = self.state.history or {}
        self.state.history = {"from": start, "done": done, "days": len(days), "running": running and done < len(days),
                              "panel_power_from": self.store.panel_power_since(),
                              **{k: old[k] for k in ("panels_running", "panels_off", "panels_done", "panels_hours", "panel_energy_from") if k in old}}

    # --- the loop --------------------------------------------------------------------

    async def run(self) -> None:
        failures = 0
        next_poll = 0.0
        history_left = True
        panels_left = True
        while True:
            try:
                if self._clock() >= next_poll:
                    await self.poll()
                    self.state.status = "Running"
                    self.state.error = None
                    failures = 0
                    next_poll = self._clock() + (POLL_PREMIUM_S if self.state.premium else POLL_S)
                    history_left = True  # (a new day may have one more)
                    panels_left = True
                if history_left or panels_left:
                    try:
                        if history_left:
                            history_left = await self.backfill_step()
                        else:
                            panels_left = await self.panel_history_step()
                        await self._sleep(BACKFILL_GAP_S)
                        continue
                    except Exception as err:
                        # (only the past: today's readings carry on, and it's tried again after the next)
                        logger.info("Reading the history from Tigo failed (%s): trying again after the next reading",
                                    str(err) or type(err).__name__)
                        history_left = panels_left = False
            except asyncio.CancelledError:
                raise
            except Exception as err:
                failures += 1
                self.state.error = str(err) or type(err).__name__
                self.state.status = "Can't reach Tigo" if failures > 1 else self.state.status
                wait = ERROR_BACKOFF_S[min(failures - 1, len(ERROR_BACKOFF_S) - 1)]
                logger.warning("Reading Tigo failed (%s): trying again in %d s", self.state.error, wait)
                if type(err).__name__ == "TigoAuthError":
                    self.state.status = "Tigo refused the login"
                next_poll = self._clock() + wait
                history_left = panels_left = False
            self.wake.clear()
            try:
                await asyncio.wait_for(self.wake.wait(), max(1.0, next_poll - self._clock()))
                next_poll = 0.0
            except asyncio.TimeoutError:
                pass
