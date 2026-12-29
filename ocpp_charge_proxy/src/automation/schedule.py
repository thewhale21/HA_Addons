"""The schedule: its entries, skips and off-peak times, and when it plugs in and unplugs.
Part of the Automation class (src/automation/__init__.py)."""
from __future__ import annotations

from src.automation.common import *  # noqa: F401,F403  (the shared helpers, constants and imports)


class ScheduleMixin:
    # --- schedule ------------------------------------------------------------

    _local_fn = None
    _local_cache: dict = {}

    def _local(self, naive: datetime.datetime) -> datetime.datetime:
        """A local wall time as an aware time. One that doesn't exist (the hour the clocks
        go forward, e.g. 01:30 in the UK in spring) is the first time after it that does
        (02:00), rather than an hour on (02:30). Remembered (the same wall times come up on
        every tick), for as long as the time zone rules (`_localize`) stay the same."""
        if self._local_fn is not self._localize or len(self._local_cache) > 20000:
            self._local_fn, self._local_cache = self._localize, {}
        hit = self._local_cache.get(naive)
        if hit is None:
            hit = self._local_cache[naive] = self._local_uncached(naive)
        return hit

    def _local_uncached(self, naive: datetime.datetime) -> datetime.datetime:
        def real(n):  # (an aware time for a wall time that exists, else None)
            aware = self._localize(n)
            back = aware.astimezone(datetime.timezone.utc).astimezone(aware.tzinfo)  # (normalised)
            return aware if back.replace(tzinfo=None) == n else None

        found = real(naive)
        if found is not None:
            return found
        for minutes in range(1, 181):
            found = real(naive + datetime.timedelta(minutes=minutes))
            if found is not None:
                return found
        return self._localize(naive)

    def _occurrences(self, entry: dict, start: datetime.date, days: int):
        h, m = _parse_hhmm(entry["time"])
        once = entry.get("date")
        if once:  # (a one-off: its own day, if it's in range)
            try:
                day = datetime.date.fromisoformat(once)
            except (TypeError, ValueError):
                return
            if 0 <= (day - start).days < days:
                yield self._local(datetime.datetime(day.year, day.month, day.day, h, m))
            return
        on = entry["days"]
        for i in range(days):
            day = start + datetime.timedelta(days=i)
            if day.weekday() in on:
                yield self._local(datetime.datetime(day.year, day.month, day.day, h, m))

    def timeline(self, start: datetime.date, days: int, entries: Optional[list] = None,
                 skips: Optional[list] = None) -> list:
        """Every enabled time from `start` for `days` days: (when, entry, skipped), in order."""
        skips = self.skips if skips is None else skips
        skipped = {(k.get("entry_id"), k.get("date")) for k in skips if isinstance(k, dict) and len(k) == 2}  # (as {..} in skips)
        out = []
        for entry in self._active_entries() if entries is None else entries:
            if not entry["enabled"]:
                continue
            h, m = _parse_hhmm(entry["time"])
            for occ in self._occurrences(entry, start, days):
                day = occ.date() if entry.get("date") is None else _parse_date(entry["date"])
                wall = datetime.datetime(day.year, day.month, day.day, h, m)
                out.append((occ, entry, (entry["id"], day.isoformat()) in skipped, wall))
        # an unplug at the same minute as a plug comes before it: back-to-back
        # slots (06:00-12:00 and 12:00-18:00) unplug and plug straight back in,
        # so the supplier sees two charges, each with its own ready time. But where
        # the clocks going forward put a plug-in and its unplug at the same time
        # (01:00-02:00 in the UK), the slot is empty: neither runs.
        out.sort(key=lambda x: (x[0], x[1]["action"] == "plug"))
        drop = set()
        unplugs: dict = {}  # (each time's unplugs, in order)
        for j, (occ, e, _, _) in enumerate(out):
            if e["action"] == "unplug":
                unplugs.setdefault(occ, []).append(j)
        for i, (occ, e, _, wall) in enumerate(out):
            if e["action"] != "plug" or occ not in unplugs:
                continue
            for j in unplugs[occ]:
                if out[j][3] > wall and j not in drop:
                    drop.update((i, j))
                    break
        return [(occ, e, skipped) for i, (occ, e, skipped, _) in enumerate(out) if i not in drop]

    def _active_entries(self) -> list:
        """The entries that run: all of them with the schedule on (but a joined charge's
        own unplug, kept for when it's off), else only those an auto plug-in charge added."""
        if self.schedule_enabled:
            return without_fallbacks(self.entries)
        return [e for e in self.entries if e.get("source") in AUTO_SOURCES]

    def _horizon_days(self, entries: Optional[list] = None) -> int:
        """Days on from today the schedule is looked at: 8, or to the last one-off."""
        today = self._now().date()
        last = max((_parse_date(e["date"]) for e in (self._active_entries() if entries is None else entries)
                    if e.get("date")), default=today)
        return max(8, (last - today).days + 2)

    def windows(self, entries: Optional[list] = None, now: Optional[datetime.datetime] = None,
                skips: Optional[list] = None, open_ended: bool = False) -> list:
        """The stretches the schedule has the car plugged in, a week back to 8
        days on (or to the last one-off). open_ended: a plug-in with no unplug
        after it counts as plugged in to the end (for the daily limit)."""
        now = now or self._now()
        days = self._horizon_days(entries)
        tl = self.timeline(now.date() - datetime.timedelta(days=7), 8 + days, entries, skips)
        end = self._localize(datetime.datetime.combine(now.date() + datetime.timedelta(days=days), datetime.time()))
        return plugged_windows([(t, e["action"] == "plug") for t, e, skipped in tl if not skipped],
                               end if open_ended else None)

    def session_windows(self) -> list:
        """The sessions that are off-peak times: the saving sessions with saving_block on, and
        the free electricity sessions always: [(a, b)]."""
        return [(_parse_iso(r["start"]), _parse_iso(r["end"])) for r in self.saving_sessions if self._blocks(r)]

    def _free_mode(self, r: dict) -> Optional[str]:
        """How a slot in session `r` gives way: a free electricity session (Axle Energy's import events
        too) as free_move says: "before" it (keeping its end), "after" it (keeping its start) or "bank"
        (the session's time just taken out of it: it charges in the session anyway, and the time's left
        free in the daily limit; the automatic schedule plans as it always does). None: a saving session
        (Axle's export events too), which always moves before."""
        return self.free_move if is_free(r) else None

    def _blocks(self, r: dict) -> bool:
        """Whether session `r` is an off-peak time: a free electricity session, or a saving
        session with saving_block on."""
        return is_free(r) or self.saving_block

    def block_windows(self, start: datetime.date, days: int, blocks: Optional[list] = None,
                      sessions: bool = True) -> list:
        """The off-peak times from `start` for `days` days: [(a, b)], with
        the saving sessions (unless `sessions` is False)."""
        out = []
        if sessions:
            lo = self._localize(datetime.datetime.combine(start - datetime.timedelta(days=1), datetime.time()))
            hi = self._localize(datetime.datetime.combine(start + datetime.timedelta(days=days), datetime.time()))
            out += [(a, b) for a, b in self.session_windows() + self.auto_offpeak() if b > lo and a < hi]
        for b in self.blocks if blocks is None else blocks:
            h1, m1 = _parse_hhmm(b["start"])
            h2, m2 = _parse_hhmm(b["end"])
            for i in range(-1, days):
                d = start + datetime.timedelta(days=i)
                if d.weekday() not in b["days"]:
                    continue
                a = self._localize(datetime.datetime(d.year, d.month, d.day, h1, m1))
                e = d + datetime.timedelta(days=1) if (h2, m2) <= (h1, m1) else d
                out.append((a, self._localize(datetime.datetime(e.year, e.month, e.day, h2, m2))))
        return sorted(out)

    def check_blocks(self, entries: list, blocks: list, skips: Optional[list] = None) -> None:
        """Nothing scheduled may plug in during an off-peak time (over the
        coming week; auto plug-in and Charge now are planned around them)."""
        now = self._now()
        # (not the saving sessions: a slot that runs into one is moved, see sync_saving_sessions)
        cuts = self.block_windows(now.date(), self._horizon_days(entries) + 1, blocks, sessions=False)
        for a, b in self.windows(entries, now, skips):
            if b <= now:
                continue
            hit = next(((ca, cb) for ca, cb in cuts if ca < b and cb > a), None)
            if hit:
                raise ValueError(
                    f"The {a.strftime('%a %H:%M')}–{b.strftime('%H:%M')} slot overlaps the off-peak time "
                    f"{hit[0].strftime('%H:%M')}–{hit[1].strftime('%H:%M')}: change one of them")

    def _longest_day(self, entries: list, skips: Optional[list] = None):
        now = self._now()
        return longest_day(self.windows(entries, now, skips, open_ended=True), now - datetime.timedelta(days=1),
                           now + datetime.timedelta(days=self._horizon_days(entries) - 1), self.limit_reset,
                           self._localize)

    def _as_if_on(self, skips: Optional[list] = None) -> tuple[list, list]:
        """The plugged-in windows as the schedule runs with it on, also while it's off, when car
        slots stay separate from your slots: theirs and yours, overlapping ones as one (as they'd
        join), and the stretches the same way. For the daily limit of a car slot planned while off."""
        now, skips = self._now(), self.skips if skips is None else skips
        running = without_fallbacks(self.entries)
        start, days = now.date() - datetime.timedelta(days=1), self._horizon_days(running) + 2
        if self.schedule_enabled:
            return (self._as_it_ran(self.windows(running, now, skips, open_ended=True)),
                    self._stretches(start, days, running, skips))
        cars = [e for e in running if e.get("source") in AUTO_SOURCES]
        mine = [e for e in running if e.get("source") not in AUTO_SOURCES]
        # (yours with their own ends: one a charge or a block skipped to join it would look as if it ran on for days)
        ends = {e["id"] for e in mine if e["action"] == "unplug"}
        joins = self._join_skips() | {(k["entry_id"], k["date"]) for k in ((self.auto_plan or {}).get("changes") or {}).get("skips") or []}
        yours = [k for k in skips if k["entry_id"] not in ends or (k["entry_id"], k["date"]) not in joins]
        merged = []
        for a, b in sorted(self.windows(cars, now, skips, open_ended=True) + self.windows(mine, now, yours, open_ended=True)):
            if merged and a <= merged[-1][1]:
                merged[-1] = (merged[-1][0], max(merged[-1][1], b))
            else:
                merged.append((a, b))
        stretches = sorted(self._stretches(start, days, cars, skips) + self._stretches(start, days, mine, yours),
                           key=lambda x: x["start"])
        return self._as_it_ran(merged), stretches

    def _reset_splits(self, entries: list, skips: list, cap_min: int, one_off: bool = False,
                      until: Optional[datetime.datetime] = None) -> list:
        """Entries that split each coming slot across the daily limit's reset time
        where it resets (it unplugs and plugs straight back in there: see due()),
        so the supplier sees a charge either side, each with its own ready time:
        however long the slot (one within the limit too: as one, the supplier
        plans it all in the day it starts, e.g. only an hour of 11:00-12:30 when
        that day has an hour left). Weekly for weekly slots, one-offs otherwise
        (or with `one_off`). Only with a reset time (and a cap: the caller's)."""
        fixed, loc = _fixed(self.limit_reset), self._localize
        if not fixed or not cap_min:
            return []
        now = self._now()
        weekly: dict = {}
        out = []
        for s in self._stretches(now.date() - datetime.timedelta(days=1), self._horizon_days(entries) + 1,
                                 entries, skips):
            if s["end"] <= now or (until is not None and s["start"] > until):
                continue
            r = limit_end(period_start(s["start"], fixed, loc), fixed, loc)
            while r < s["end"]:
                if r > now:
                    src = s["plug"].get("source")
                    if not one_off and not s["plug"].get("date") and not s["unplug"].get("date"):
                        weekly.setdefault(r.strftime("%H:%M"), set()).add(r.weekday())
                    else:
                        for action in ("unplug", "plug"):
                            out.append(validate_entry({"time": r.strftime("%H:%M"), "date": r.date().isoformat(),
                                                       "action": action, **({"source": src} if src else {})}))
                r = limit_end(r, fixed, loc)
        for t, days in sorted(weekly.items()):
            for action in ("unplug", "plug"):
                out.append(validate_entry({"time": t, "days": sorted(days), "action": action}))
        return out

    def _makes_worse(self, cap_min: int, old: tuple, new: tuple) -> bool:
        """(entries, skips) before and after a change: does any 24 hours (or
        limit day) go over the cap, or further over it than it already was?"""
        now, reset = self._now(), self.limit_reset
        before = self.windows(old[0], now, old[1], open_ended=True)
        after = self.windows(new[0], now, new[1], open_ended=True)
        for a in limit_starts(after, now - datetime.timedelta(days=1),
                              now + datetime.timedelta(days=self._horizon_days(new[0]) - 1), reset, self._localize):
            end = limit_end(a, reset, self._localize)
            if window_minutes(after, a, end) > max(cap_min, window_minutes(before, a, end)):
                return True
        return False

    def check_daily_cap(self, entries: list, cap_min: int, provider: str, skips: Optional[list] = None) -> None:
        """Octopus schedules at most 6 hours of smart charging a day: refuse a
        schedule that plugs in for longer in any 24 hours (or limit day, with a
        reset time) over the coming week."""
        worst = self._longest_day(entries, skips)
        if worst and worst[0] > cap_min:
            total, start = worst
            raise ValueError(
                f"{provider[:1].upper() + provider[1:]} schedules at most {_hours(cap_min)} hours of smart charging "
                f"{limit_period_text(self.limit_reset)}, but the schedule "
                f"plugs in for {total // 60}h {total % 60:02d}m in {limit_day_text(start, self.limit_reset)}: shorten it"
            )

    def _prune(self) -> bool:
        """Forget one-off times that have run and skips more than a day old."""
        now = self._now()
        keep = []
        for e in self.entries:
            if e.get("date"):
                h, m = _parse_hhmm(e["time"])
                d = _parse_date(e["date"])
                when = self._localize(datetime.datetime(d.year, d.month, d.day, h, m))
                if when < now - ONE_OFF_KEEP:  # kept a day, so its stretch stays known
                    continue
            keep.append(e)
        # (a skip is kept for a day after, e.g. last night's plug-in until it's over)
        skips = [k for k in self.skips if k["date"] >= (now.date() - ONE_OFF_KEEP).isoformat()]
        changed = len(keep) != len(self.entries) or len(skips) != len(self.skips)
        self.entries, self.skips = keep, skips
        return changed

    def _past_one_off(self, entry: dict) -> bool:
        """A one-off time that has already run (kept for the Sessions tab)."""
        if not entry.get("date"):
            return False
        h, m = _parse_hhmm(entry["time"])
        d = _parse_date(entry["date"])
        return self._localize(datetime.datetime(d.year, d.month, d.day, h, m)) < self._now()

    def one_off_runs(self) -> list:
        """The plugged-in stretches of the last 14 days that a one-off time
        started or ended, newest first: [{"start", "end", "source"}] ("auto_plug"
        if an auto plug-in charge added it, "saving_move" if it's your slot moved
        for a saving session (while the session is kept), else "one_off")."""
        now = self._now()
        days = ONE_OFF_KEEP.days + 1
        moved = {i for r in self.saving_sessions for i in (r.get("changes") or {}).get("added") or []}
        out = []
        for s in self._stretches(now.date() - datetime.timedelta(days=days - 1), days, self._active_entries(), self.skips):
            ones = [e for e in (s["plug"], s["unplug"]) if e.get("date")]
            if ones and s["start"] <= now:
                source = next((e["source"] for e in ones if e.get("source") in AUTO_SOURCES),
                              "saving_move" if any(e["id"] in moved for e in ones) else "one_off")
                out.append({"start": _iso_local(s["start"]), "end": _iso_local(s["end"]), "source": source})
        # (and the automatic schedule's that ran before it was turned off: no longer in the schedule)
        since = now - ONE_OFF_KEEP
        self.auto_history = [r for r in self.auto_history if _parse_iso(r["end"]) >= since]
        have = [(_parse_iso(r["start"]), _parse_iso(r["end"])) for r in out]
        out += [r for r in self.auto_history
                if not any(a < _parse_iso(r["end"]) and _parse_iso(r["start"]) < b for a, b in have)]
        out.sort(key=lambda r: _parse_iso(r["start"]))
        return out[::-1]

    def _join_charges(self) -> int:
        """The schedule was just turned on: each charge still to come or going now (auto
        plug-in, Charge now, the car plugged in sensor), planned while it was off, becomes one
        with the scheduled slots it meets or overlaps, as if planned with it on: plugged in
        until whichever ends last. Unplugs in between are skipped this once (the charge's own
        becomes "only_off", for if the schedule's turned off again) and plug-ins in between
        too (or the ready time would be set to an earlier unplug). Where an unplug and a plug-in
        meet on purpose (a split at the daily limit's reset), they're left. Returns how many."""
        now = self._now()
        start_day = now.date() - datetime.timedelta(days=1)
        days = self._horizon_days() + 1
        running = without_fallbacks(self.entries)
        # (each charge as it runs on its own: with its own unplug, kept for the schedule off, even
        # if it was joined before, or it looks as if it runs on to the next charge's end)
        # (the charges that come first: the automatic schedule joins its own blocks as it plans them)
        auto = [e for e in self.entries if e.get("source") in FIRST_SOURCES]
        # (the slots they join: yours, and the automatic schedule's blocks with them, as its skips
        # of your slots go with its blocks, or your slots look as if they run on)
        own = [e for e in running if e.get("source") not in FIRST_SOURCES]
        # (your slots as they are without the charges: not with the skips a charge made to join one,
        # which would make it look as if it ran on to its next unplug, and join everything between)
        # (only the unplugs they skipped: a plug-in skipped to shorten a slot for the limit stays)
        unplugs = {e["id"] for e in running if e["action"] == "unplug"}
        theirs = {k for k in self._join_skips() if k[0] in unplugs}
        slots = [x for x in self._stretches(start_day, days, own, [k for k in self.skips
                                                                   if (k["entry_id"], k["date"]) not in theirs])
                 # (not a block's plug-in back after the limit's reset with nothing left to end it, being planned again)
                 if not (x["plug"].get("source") == AUTO_SCHED_SOURCE and x["end"] - x["start"] > MEND_OVER)]
        # (nor one of yours that only runs for days as something else, e.g. a saving session, skips its unplug)
        day = datetime.timedelta(days=1)
        if any(x["end"] - x["start"] > day for x in slots):
            asis = {(x["start"], x["end"]) for x in self._stretches(start_day, days, own, [])}
            slots = [x for x in slots if x["end"] - x["start"] <= day or (x["start"], x["end"]) in asis]
        # (and a charge ends at its own unplug here too where the automatic schedule's block had joined on to it,
        # skipping that: the block isn't among them, so one that's over looked as if it ran on for days)
        blocks = {(k["entry_id"], k["date"]) for k in ((self.auto_plan or {}).get("changes") or {}).get("skips") or []}
        # (slots that are over are looked at too: one ending after a charge going now began would seem to end it)
        joins = 0
        for c in [x for x in self._stretches(start_day, days, auto, [k for k in self.skips if (k["entry_id"], k["date"]) not in blocks])
                  if x["end"] > now]:
            lo, hi, joined, grew = c["start"], c["end"], [], True
            while grew:
                grew = False
                for x in slots:
                    if x in joined or x["start"] > hi or x["end"] < lo:
                        continue
                    joined.append(x)
                    lo, hi, grew = min(lo, x["start"]), max(hi, x["end"]), True
            if not joined:
                continue
            timeline = self.timeline(start_day, days, running, self.skips)
            # An unplug and a plug-in at the same time from the same kind (both the charge's, or
            # both the schedule's) are a split on purpose (e.g. at the daily limit's reset): kept.
            # A charge ending as a slot starts (or the other way round) just meets it: joined
            kind = lambda e: e.get("source") in AUTO_SOURCES
            meet = {(t, kind(e), e["action"]) for t, e, skipped in timeline if not skipped}
            new_skips = []
            for t, e, skipped in timeline:
                other = "plug" if e["action"] == "unplug" else "unplug"
                if skipped or not lo < t < hi or (t, kind(e), other) in meet:
                    continue
                if e["action"] == "unplug":
                    if e["id"] == c["unplug"]["id"] and e.get("source") in AUTO_SOURCES:
                        e["only_off"] = True  # the charge's own: only when the schedule's off
                    else:
                        new_skips.append({"entry_id": e["id"], "date": t.date().isoformat()})
                elif t > now:
                    new_skips.append({"entry_id": e["id"], "date": t.date().isoformat()})
            # Put back if the charge is deleted (as for one planned with the schedule on)
            trims = c["plug"].setdefault("trims", {"skips": [], "added": []})
            trims["skips"] = trims.get("skips", []) + [k for k in self._claim_skips(new_skips, trims) if k not in trims.get("skips", [])]
            joins += 1
            logger.info("Schedule on: the %s from %s joins the scheduled slot, plugged in until %s",
                        SOURCE_NAMES.get(c["plug"].get("source"), "charge"), c["start"].strftime("%a %H:%M"),
                        hi.strftime("%a %H:%M"))
        return joins

    def _yours_changed(self, changed: list) -> None:
        """Slots of yours were added, moved or deleted. A charge (auto plug-in, Charge now, the car plugged in
        sensor) going or still to come runs on through an unplug of theirs that comes during it, to its own end,
        as when it's planned over a slot; or to the slot's, if one runs past that. changed: the times added or
        changed. Recorded with the charge, so what it skips is put back if it's deleted."""
        now = self._now()
        first = (AUTO_SOURCE, CHARGE_NOW_SOURCE, CAR_PLUGGED_SOURCE)
        charges = [e for e in self.entries if e.get("source") in first and e.get("date")]
        if not charges or not self.schedule_enabled:
            return
        ids, ends = {e["id"] for e in changed}, [e for e in changed if e["action"] == "unplug"]
        for tr in [e["trims"] for e in charges if e.get("trims")]:
            keys = [k for k in tr.get("skips") or [] if k["entry_id"] in ids]
            if keys:  # (skipped where it was before: not where it is now)
                self._release_skips(keys, tr)
                tr["skips"] = [k for k in tr["skips"] if k not in keys]
        start_day = now.date() - datetime.timedelta(days=1)
        yours = [e for e in self.entries if not e.get("source")]
        # (as they are without the charges: not the unplugs one skipped; a slot it skipped whole stays so)
        unplugs = {e["id"] for e in yours if e["action"] == "unplug"}
        # (nor the automatic schedule's: a slot a block joined would look as if it ran on to the next day's end)
        blocks = {(k["entry_id"], k["date"]) for k in ((self.auto_plan or {}).get("changes") or {}).get("skips") or []}
        theirs = {k for k in self._join_skips() | blocks if k[0] in unplugs}
        # (one looking longer than a day has its unplug skipped by something else, e.g. a saving session)
        slots = [x for x in self._stretches(start_day, 4, yours, [k for k in self.skips if (k["entry_id"], k["date"]) not in theirs])
                 if x["end"] - x["start"] <= datetime.timedelta(days=1)]
        for c in self._stretches(start_day, 4, charges, self.skips):
            if c["end"] <= now or c["end"] - c["start"] > datetime.timedelta(days=1):
                continue
            past = any(x["start"] <= c["end"] < x["end"] for x in slots)  # (a slot of yours goes on after it: joined)
            if past:
                c["unplug"]["only_off"] = True
            elif not any(x["start"] <= c["end"] == x["end"] for x in slots):
                c["unplug"].pop("only_off", None)
            keys = [{"entry_id": e["id"], "date": e.get("date") or t.date().isoformat()} for e in ends if e["enabled"]
                    for t in self._occurrences(e, c["start"].date(), 3) if c["start"] < t < c["end"]]
            if keys:
                trims = c["plug"].setdefault("trims", {"skips": [], "added": []})
                trims["skips"] = (trims.get("skips") or []) + [k for k in self._claim_skips(keys, trims) if k not in (trims.get("skips") or [])]

    def same_as_yours(self, weekly: list) -> bool:
        """Your slots are already just these weekly times (the plan hasn't changed)."""
        yours = [e for e in self.entries if not e.get("source")]
        if any(e.get("date") or not e.get("enabled", True) for e in yours):
            return False
        key = lambda es: sorted((e["time"], e["action"], tuple(sorted(e["days"]))) for e in es)  # noqa: E731
        return key(yours) == key(weekly)

    def slot_running(self, now: Optional[datetime.datetime] = None) -> bool:
        """The schedule has the car plugged in now (a slot or a charge is going)."""
        now = now or self._now()
        return any(a <= now < b for a, b in self.windows(None, now))

    def populate_schedule(self, weekly: list, cap_min: Optional[int] = None, provider: str = "your supplier",
                          ready_times: Optional[list] = None) -> dict:
        """Automations › Populate schedule from load › Add to schedule: your slots (weekly and one-off) are
        replaced with `weekly` (src/populate_schedule.py plan_entries). The charges the add-on
        added (auto plug-in, Charge now, the car plugged in sensor) stay: each still to come or
        going now joins the new slots it meets and takes the time it needs from those after it,
        as when it was planned (from their start or end: trim_from). The automatic schedule plans
        again around them, and saving sessions are put in again. Returns {"added", "removed",
        "notes"}."""
        if not isinstance(weekly, list) or not weekly:
            raise ValueError("The plan has no times to add")
        today = self._now().date().isoformat()
        sessions_out = self._relayer_sessions(apply=False)  # (they're put in again on the new slots)
        self._undo_auto(save=False)  # (planned again at the next look)
        yours = [e for e in self.entries if not e.get("source") and not (e.get("date") and e["date"] < today)]
        gone = {e["id"] for e in yours}
        kept = [e for e in self.entries if e["id"] not in gone]
        for e in kept:  # what the charges changed was on the slots that go
            if e.get("trims"):
                e["trims"] = {"skips": [k for k in e["trims"].get("skips") or [] if k["entry_id"] not in gone],
                              "added": [i for i in e["trims"].get("added") or [] if i not in gone]}
        self.set_schedule(entries=kept + weekly, ready_times=ready_times, provider=provider,
                          daily_cap_min=cap_min, allow_over=True)  # (the charges fit in below)
        notes = []
        if self.schedule_enabled and self._join_charges():
            notes.append("a charge in the schedule joins the new slots it meets")
        notes += self._fit_charges_to_limit(cap_min) if cap_min and self.ready_time and not self.override_guards else []
        if sessions_out and self._saving_args:
            self._apply_sessions(*self._saving_args)
        self._save()
        added = len([e for e in weekly if e["action"] == "plug"])
        logger.info("Populate schedule from load: %d slot time%s added, %d of yours replaced%s", added, "" if added == 1 else "s",
                    len(gone) // 2, ("; " + "; ".join(notes)) if notes else "")
        return {"added": added, "removed": len(gone), "notes": notes}

    def _fit_charges_to_limit(self, cap_min: int) -> list:
        """Each charge still to come or going now (auto plug-in, Charge now, the car plugged in
        sensor) that takes a day over the daily limit takes the time from your slots after it, the
        next first: their first half hours (or last, with trim_from "end"), just enough (a slot all
        taken off is skipped). As _plan_auto_plug does for a new charge, and put back if the charge
        is deleted. Returns notes."""
        now = self._now().replace(second=0, microsecond=0)
        loc, reset = self._localize, self.limit_reset
        start_day, days = now.date() - datetime.timedelta(days=1), self._horizon_days() + 2
        charge_sources = (AUTO_SOURCE, CHARGE_NOW_SOURCE, CAR_PLUGGED_SOURCE)
        running = without_fallbacks(self.entries)
        charges = [c for c in self._stretches(start_day, days, [e for e in running if e.get("source") in charge_sources],
                                              self.skips) if c["end"] > now]
        notes = []
        for c in charges:
            trims = c["plug"].setdefault("trims", {"skips": [], "added": []})
            later_end = c["end"] + datetime.timedelta(days=3)
            for _ in range(20):  # (each pass fixes one limit day; a few at most)
                running = without_fallbacks(self.entries)
                wins = self.windows(running, now, self.skips, open_ended=True)
                over = None
                for a in limit_starts(wins, now - datetime.timedelta(days=1), later_end, reset, loc):
                    stop = limit_end(a, reset, loc)
                    if a < c["end"] and stop > c["start"] and window_minutes(wins, a, stop) > cap_min:
                        over = (a, stop)
                        break
                if over is None:
                    break
                a, stop = over
                slots = [s for s in self._stretches(start_day, days, [e for e in running if not e.get("source")], self.skips)
                         if s["start"] > now and s["start"] >= c["start"] and s["start"] < stop and s["end"] > a]
                if not slots:
                    break  # nothing of yours after it to take from (it's over by itself)
                s = slots[0]
                length = int((s["end"] - s["start"]).total_seconds() // 60)
                done = False
                for cut in range(30, int(math.ceil(length / 30)) * 30 + 1, 30):
                    added, skips, note = self._trim_slot(s, cut, now)
                    test = self.windows(running + added, now, self.skips + skips, open_ended=True)
                    if window_minutes(test, a, stop) <= cap_min or cut >= length:
                        self.entries = self.entries + added
                        self.skips = self.skips + [k for k in skips if k not in self.skips]
                        trims["added"] = trims.get("added", []) + [e["id"] for e in added]
                        trims["skips"] = trims.get("skips", []) + [k for k in skips if k not in trims.get("skips", [])]
                        notes.append(note)
                        done = True
                        break
                if not done:
                    break
        return notes

    def _trim_slot(self, s: dict, cut: int, now: datetime.datetime) -> tuple:
        """A slot of yours (a stretch) with `cut` minutes taken off its start (or end, with
        trim_from "end"), as a one-off: (entries to add, skips, a note)."""
        def one_off(t, action):
            return validate_entry({"time": t.strftime("%H:%M"), "date": t.date().isoformat(), "action": action})
        when = f" ({s['start'].strftime('%a')})" if s["start"].date() != now.date() else ""
        if self.trim_from == "end":
            new_end = s["end"] - datetime.timedelta(minutes=cut)
            skips = [{"entry_id": s["unplug"]["id"], "date": s["end"].date().isoformat()}]
            if new_end > s["start"]:
                return [one_off(new_end, "unplug")], skips, f"the {s['start'].strftime('%H:%M')} slot{when} now ends at {new_end.strftime('%H:%M')}"
        else:
            new_start = s["start"] + datetime.timedelta(minutes=cut)
            skips = [{"entry_id": s["plug"]["id"], "date": s["start"].date().isoformat()}]
            if new_start < s["end"]:
                return [one_off(new_start, "plug")], skips, f"the {s['end'].strftime('%H:%M')} slot{when} now starts at {new_start.strftime('%H:%M')}"
        skips = [{"entry_id": s["plug"]["id"], "date": s["start"].date().isoformat()},
                 {"entry_id": s["unplug"]["id"], "date": s["end"].date().isoformat()}]
        return [], skips, f"the {s['start'].strftime('%H:%M')}–{s['end'].strftime('%H:%M')} slot{when} is skipped"

    def _stretches(self, start: datetime.date, days: int, entries: list, skips: list) -> list:
        """Plugged-in stretches with the entries that make them:
        [{"start", "plug", "end", "unplug"}] (a stretch still open at the end is left out)."""
        out, state, cur = [], None, None
        for t, e, skipped in self.timeline(start, days, entries, skips):
            if skipped:
                continue
            if e["action"] == "plug" and state is not True:
                state, cur = True, {"start": t, "plug": e}
            elif e["action"] == "unplug":
                if state is True:
                    cur.update(end=t, unplug=e)
                    out.append(cur)
                state = False
        return out

    def first_ready_at(self, target: datetime.datetime, ready_times: Optional[list] = None):
        """The first ready time your supplier accepts at or after `target`."""
        best = None
        for d in range(3):
            day = target.date() + datetime.timedelta(days=d)
            for t in ready_times or ALL_DAY_TIMES:
                h, m = _parse_hhmm(t)
                dt = self._localize(datetime.datetime(day.year, day.month, day.day, h, m))
                if dt >= target and (best is None or dt < best):
                    best = dt
        return best

    def last_ready_by(self, limit: datetime.datetime, ready_times: Optional[list] = None):
        """The last ready time your supplier accepts at or before `limit` (that day or the one before)."""
        best = None
        for d in (0, -1):
            day = limit.date() + datetime.timedelta(days=d)
            for t in ready_times or ALL_DAY_TIMES:
                h, m = _parse_hhmm(t)
                dt = self._localize(datetime.datetime(day.year, day.month, day.day, h, m))
                if dt <= limit and (best is None or dt > best):
                    best = dt
        return best

    def plan_auto_plug(self, minutes: int, ready_times: Optional[list] = None,
                       cap_min: Optional[int] = None, provider: str = "your supplier",
                       source: str = AUTO_SOURCE, dry_run: bool = False) -> dict:
        """As _plan_auto_plug, but first the automatic schedule's blocks still to come
        are taken out: this charge comes first (they're planned again around it). A Charge now
        replaces one already in the schedule (stacked, deleting one left the other with no end;
        auto plug-in and the car plugged in sensor only plug in when it isn't plugged in)."""
        if source == CHARGE_NOW_SOURCE and dry_run and any(e.get("source") == source and e.get("date") for e in self.entries):
            # (what it asks about first is the same: worked out with that one gone, and put back)
            plain = (list, dict, set, tuple, str, int, float, bool, type(None))
            saved = {k: copy.deepcopy(v) for k, v in vars(self).items() if isinstance(v, plain)}
            self._save, was, logger.disabled = lambda *a, **k: None, logger.disabled, True
            try:
                if self.cancel_charge(source):
                    return self._plan_over_auto(minutes, ready_times, cap_min, provider, source, True)
            finally:
                logger.disabled = was
                for k, v in saved.items():
                    setattr(self, k, v)
                self.__dict__.pop("_save", None)
        if source == CHARGE_NOW_SOURCE and not dry_run and any(
                e.get("source") == source and e.get("date") for e in self.entries):
            if self.cancel_charge(source):
                logger.info("%s: replaces the one already in the schedule", SOURCE_NAMES.get(source, source))
        return self._plan_over_auto(minutes, ready_times, cap_min, provider, source, dry_run)

    def _plan_over_auto(self, minutes: int, ready_times: Optional[list], cap_min: Optional[int], provider: str,
                        source: str, dry_run: bool) -> dict:
        """The charge planned with the automatic schedule's blocks still to come taken out."""
        if not (self.auto_plan and (self.auto_plan["changes"].get("added") or self.auto_plan["changes"].get("skips"))):
            return self._plan_auto_plug(minutes, ready_times, cap_min, provider, source, dry_run)
        if dry_run:
            undo = (copy.deepcopy(self.entries), list(self.skips), copy.deepcopy(self.auto_plan))
            self._undo_auto_still_to_come()
            try:
                return self._plan_auto_plug(minutes, ready_times, cap_min, provider, source, dry_run)
            finally:
                self.entries, self.skips, self.auto_plan = undo
        self._undo_auto_still_to_come()
        logger.info("Automatic schedule: its blocks are taken out for this charge, and planned again around it")
        return self._plan_auto_plug(minutes, ready_times, cap_min, provider, source, dry_run)

    def _plan_auto_plug(self, minutes: int, ready_times: Optional[list] = None,
                        cap_min: Optional[int] = None, provider: str = "your supplier",
                        source: str = AUTO_SOURCE, dry_run: bool = False) -> dict:
        """An auto plug-in (or Charge now) just plugged in: add a charge of
        `minutes` to the schedule as a one-off (see the module docstring).

        With cap_min (Octopus: 360), the charge is at most that long, and if
        it takes any 24 hours (the previous 24 included) over the cap, the
        scheduled slots after it lose their first half hours (or, with
        trim_from "end", their last), as a one-off, the next first: just
        enough to get back under it (a slot that's all taken off is skipped,
        and the next one is trimmed too, as long as it's in a day the charge
        takes over). dry_run: work it out without changing
        anything (Charge now asks first). Returns what was (or would be) done,
        with "over": the most minutes in any 24 hours before and after the
        slots are trimmed."""
        loc = self._localize
        now = self._now().replace(second=0, microsecond=0)
        end = self.first_ready_at(now + datetime.timedelta(minutes=minutes), ready_times)
        if end is None:
            raise ValueError("No ready time your supplier accepts in the next 2 days")
        # Plugged in from now for that long, but not in a saving session or an
        # off-peak time: it unplugs at the start of one and plugs back in at its
        # end. After a saving session it carries on that much later (to a ready
        # time your supplier accepts), so it keeps its hours; an off-peak time is
        # just left out (the car may well charge then anyway), so it still ends
        # when it would have.
        cuts = self.block_windows(now.date() - datetime.timedelta(days=1), 4)
        saving = set(self.session_windows())
        segments = self._place(now, end - now, [c for c in cuts if c in saving])
        if segments and segments[-1][1] > end:
            later = self.first_ready_at(segments[-1][1], ready_times) or segments[-1][1]
            segments[-1] = (segments[-1][0], later)
            end = later
        segments = minus(segments, [c for c in cuts if c not in saving])
        blocked_notes = [f"not plugged in {ca.strftime('%H:%M')}–{cb.strftime('%H:%M')} "
                         + (f"(saving session), so it carries on until {end.strftime('%H:%M')}" if (ca, cb) in saving and ca > now
                            else "(saving session)" if (ca, cb) in saving else "(off-peak time)")
                         for ca, cb in cuts if ca < end and cb > now]
        shortened = None
        reset = self.limit_reset
        fixed, span_len = _fixed(reset), limit_length(reset)
        if cap_min:
            # e.g. Octopus schedules at most 6 hours a day: the earliest that many
            # are scheduled, then it stops. With a reset time (Octopus: 12:00),
            # that many in each limit day: a charge across it can be longer.
            pieces = []
            for x, y in segments:
                while fixed:
                    nxt = limit_end(period_start(x, fixed, loc), fixed, loc)
                    if nxt >= y:
                        break
                    pieces.append((x, nxt))
                    x = nxt
                pieces.append((x, y))
            keep, used, stopped = [], {}, False
            for x, y in pieces:
                key = period_start(x, fixed, loc) if fixed else None
                left = cap_min - used.get(key, 0)
                length = (y - x).total_seconds() / 60
                if length <= left:
                    keep.append((x, y))
                    used[key] = used.get(key, 0) + length
                    continue
                if left > 0:
                    cut = x + datetime.timedelta(minutes=left)
                    earlier = self.last_ready_by(cut, ready_times)  # a ready time, if one fits
                    keep.append((x, earlier if earlier is not None and earlier > x else cut))
                stopped = True
                break
            if stopped:
                merged = []
                for x, y in keep:
                    if merged and merged[-1][1] == x:
                        merged[-1] = (merged[-1][0], y)
                    else:
                        merged.append((x, y))
                segments = merged
                kept = int(round(sum((y - x).total_seconds() for x, y in segments) / 60))
                shortened = (f"shortened to {_hours(cap_min)} hours, {provider}'s daily limit" if not fixed
                             else f"shortened to {_hours(kept)} hours, {provider}'s daily limit of "
                                  f"{_hours(cap_min)} hours (resets at {fixed})")
        # (as the clock shows them, where the clocks change during the charge: its unplug would be an hour out)
        segments = [(self._to_local(x), self._to_local(y)) for x, y in segments]
        if not segments:
            plan = {"at": _iso_local(now), "minutes": 0, "ready_for": None, "end": None, "combined": False,
                    "moved": None, "notes": blocked_notes or ["nothing to schedule"], "source": source,
                    "cap_min": cap_min, "over": None, "plug_now": False, "segments": [], "nothing": True}
            if not dry_run:
                self.auto_plug_last = plan
                logger.info("%s: nothing scheduled (%s)", SOURCE_NAMES.get(source, "Charge"), "; ".join(plan["notes"]))
            return plan
        end = segments[-1][1]
        minutes = int(round(sum((y - x).total_seconds() for x, y in segments) / 60))
        plug_now = segments[0][0] <= now

        def one_off(t, action, src=source):
            return validate_entry({"time": t.strftime("%H:%M"), "date": t.date().isoformat(),
                                   "action": action, "source": src})

        # With the schedule on, the charge joins the slots it meets. With it off it stays separate
        # from your slots (it joins only other car slots), but it still counts them for the daily
        # limit, as if joined, and trims or skips later ones of yours to keep within it, so it all
        # fits when the schedule's turned back on (it joins them then: see _join_charges)
        active = without_fallbacks(self.entries)
        car_slots = [e for e in active if e.get("source") in AUTO_SOURCES]
        seg_entries = []  # plug / unplug for each part but the last's unplug
        for i, (x, y) in enumerate(segments):
            seg_entries.append(one_off(x, "plug"))
            if i < len(segments) - 1:
                seg_entries.append(one_off(y, "unplug"))
        unplug = one_off(end, "unplug")
        start_day = now.date() - datetime.timedelta(days=1)
        # The scheduled slots still to come (the first may meet the charge),
        # up to 3 days on: the ones that can be trimmed
        later = [s for s in self._stretches(start_day, 5, active, self.skips)
                 if s["end"] > now and s["start"] < end + datetime.timedelta(days=3)]
        if later and later[0]["start"] <= now:
            later = later[1:]  # one going now isn't trimmed

        from_end = self.trim_from == "end"

        def build(cuts: dict, joining: Optional[list] = None):
            """The entries and skips for the charge, with the first `cuts[i]`
            minutes of later slot i taken off (from_end: the last; all of it: skipped). joining:
            the entries whose slots it joins (and whose unplugs during it are skipped): all of
            them by default."""
            joining = active if joining is None else joining
            added, skips, notes = list(seg_entries), list(self.skips), []
            for i, s in enumerate(later):
                cut = cuts.get(i)
                if not cut:
                    continue
                if from_end:  # its last half hours come off: it unplugs earlier
                    new_end = self._to_local(s["end"] - datetime.timedelta(minutes=cut))
                    skips.append({"entry_id": s["unplug"]["id"], "date": s["end"].date().isoformat()})
                    if new_end > s["start"]:
                        added.append(one_off(new_end, "unplug", s["unplug"].get("source")))  # still that slot's own kind
                        notes.append(f"the {s['start'].strftime('%H:%M')} slot now ends at {new_end.strftime('%H:%M')}")
                    else:
                        skips.append({"entry_id": s["plug"]["id"], "date": s["start"].date().isoformat()})
                        notes.append(f"the {s['start'].strftime('%H:%M')}–{s['end'].strftime('%H:%M')} slot is skipped"
                                     + (f" ({s['start'].strftime('%a')})" if s["start"].date() != now.date() else ""))
                    continue
                new_start = self._to_local(s["start"] + datetime.timedelta(minutes=cut))
                skips.append({"entry_id": s["plug"]["id"], "date": s["start"].date().isoformat()})
                if new_start < s["end"]:
                    plug_later = one_off(new_start, "plug", s["plug"].get("source"))  # still that slot's own kind
                    added.append(plug_later)
                    notes.append(f"the {s['end'].strftime('%H:%M')} slot now starts at {new_start.strftime('%H:%M')}")
                else:
                    skips.append({"entry_id": s["unplug"]["id"], "date": s["end"].date().isoformat()})
                    notes.append(f"the {s['start'].strftime('%H:%M')}–{s['end'].strftime('%H:%M')} slot is skipped"
                                 + (f" ({s['start'].strftime('%a')})" if s["start"].date() != now.date() else ""))
            note = "; ".join(notes) or None
            # The schedule's own slots (as trimmed) that the charge meets or
            # overlaps join it: one slot, plugged in until whichever ends last
            # (not cut short at a slot's unplug when the charge goes on after it)
            own = self._stretches(start_day, 5, joining + [e for e in added if e not in seg_entries], skips)
            slot_end, joined, grew = end, [], True
            while grew:
                grew = False
                for s in own:
                    if s in joined or s["end"] <= now or s["start"] > slot_end:
                        continue
                    joined.append(s)
                    slot_end = max(slot_end, s["end"])
                    grew = True
            combined = bool(joined)
            for s in joined:
                # Its plug-in comes while the charge has it plugged in already: left
                # out, or it'd set the ready time again (to its own, earlier unplug)
                if s["start"] > now:
                    if s["plug"] in added:
                        added.remove(s["plug"])
                    else:
                        skips.append({"entry_id": s["plug"]["id"], "date": s["start"].date().isoformat()})
            if not any(s["end"] == slot_end for s in joined):
                added.append(unplug)  # the charge ends last: its own unplug
            else:
                # It ends with a scheduled slot's unplug. Its own is kept too, used while the
                # schedule is off (that slot's unplug doesn't run then)
                added.append(dict(unplug, only_off=True))
            # A scheduled unplug during the charge (e.g. an "unplug at 07:00
            # every day", or a joined slot's that ends before it) would end it
            # early: skipped this once
            parts = segments[:-1] + [(segments[-1][0], slot_end)]
            for t, e, skipped in self.timeline(now.date() - datetime.timedelta(days=1), 4, joining, skips):
                if not skipped and e["action"] == "unplug" and any(x < t < y for x, y in parts):
                    skips.append({"entry_id": e["id"], "date": t.date().isoformat()})
            return added, skips, combined, slot_end, note

        span = (now - datetime.timedelta(days=1), (later[-1]["end"] if later else end) + span_len)
        base = self.windows(active, now, self.skips)  # the schedule without this charge

        def totals_for(cuts: dict) -> tuple:
            """(most minutes in any 24 hours; most minutes the charge puts any
            24 hours over the cap, beyond what the schedule already had; the
            same for the 24 hours that meet each later slot, which trimming it
            can fix: {i: minutes})."""
            added, skips, *_ = build(cuts)
            wins = self.windows(active + without_fallbacks(added), now, skips)
            worst = excess = 0
            near = {}
            for a in limit_starts(wins + base, span[0], span[1], reset, loc):
                stop = limit_end(a, reset, loc)
                with_it = window_minutes(wins, a, stop)
                worst = max(worst, with_it)
                ex = with_it - max(cap_min, window_minutes(base, a, stop))
                excess = max(excess, ex)
                for i, s in enumerate(later):
                    if a < s["end"] and stop > s["start"]:
                        near[i] = max(near.get(i, 0), ex)
            return worst, excess, near

        cuts, before, after, added_over, left_over = {}, None, None, 0, 0
        if cap_min:
            before, added_over, near = totals_for(cuts)
            after, left_over = before, added_over
            # Each later slot in turn, the next first: its first (or last) half hours
            # come off, just enough (or all of it, then the one after)
            for i, s in enumerate(later):
                if near.get(i, 0) <= 0:
                    continue
                length = (s["end"] - s["start"]).total_seconds() / 60
                best = None
                for c in range(30, int(math.ceil(length / 30)) * 30 + 1, 30):
                    total, ex, n = totals_for({**cuts, i: c})
                    if n.get(i, 0) < near[i] and (best is None or n.get(i, 0) < best[3].get(i, 0)):
                        best = (c, total, ex, n)
                    if n.get(i, 0) <= 0:
                        break
                if best:
                    cuts[i] = best[0]
                    after, left_over, near = best[1], best[2], best[3]
        # (the daily limit above is counted as if joined; with the schedule off, only car slots join)
        added, skips, combined, slot_end, moved = build(cuts, None if self.schedule_enabled else car_slots)
        # Across the limit's reset time (e.g. 11:00-12:30 with Octopus's 12:00):
        # split there, a fresh charge with its own ready time
        splits = self._reset_splits(active + without_fallbacks(added), skips, cap_min, one_off=True, until=slot_end) if cap_min else []
        added += splits
        owned = self._skip_owners(None)  # (one something else made: this needs it too)
        # Only the skips this charge adds (build starts from the schedule's own, then adds): not every
        # one something else made (e.g. the automatic schedule's), which this would otherwise keep in
        # place when that's undone, leaving a plug-in with nothing to end it
        mine = []
        for k in skips[len(self.skips):]:
            if k not in mine:
                mine.append(k)
        changed = {"skips": [k for k in mine if k not in self.skips or (k["entry_id"], k["date"]) in owned],
                   "added": [e["id"] for e in added if e["id"] not in {x["id"] for x in seg_entries + [unplug]}
                             or e.get("only_off")]}  # (the fallback unplug goes if the charge is deleted)
        if changed["skips"] or changed["added"]:
            added[0] = dict(added[0], trims=changed)  # put back if this charge is deleted
        notes = ([shortened] if shortened else []) + blocked_notes
        if moved:
            notes.append(moved)
        if combined:
            notes.append(f"joined with the scheduled slot until {slot_end.strftime('%H:%M')}" if slot_end > end
                         else "joined with the scheduled slot (it ends within this charge)")
        if splits:
            notes.append("a fresh charge from " + ", ".join(sorted({e["time"] for e in splits}))
                         + f" ({provider}'s daily limit resets then)")
        plan = {
            "at": _iso_local(now), "minutes": minutes, "ready_for": _iso_local(end),
            "end": _iso_local(slot_end), "combined": combined, "moved": moved, "notes": notes,
            "source": source, "cap_min": cap_min,
            # before / after: the most minutes in any 24 hours; added / left: how
            # far this charge takes it over the cap (beyond the schedule's own),
            # before and after the next slot is trimmed
            "over": {"before": before, "after": after, "added": added_over, "left": left_over} if cap_min else None,
            # plugged in straight away (False: it starts after an off-peak time)
            "plug_now": plug_now,
            "segments": [{"start": _iso_local(x), "end": _iso_local(y)} for x, y in segments],
        }
        if dry_run:
            return plan
        self.entries = self.entries + added
        self.skips = [dict(k) for i, k in enumerate(skips) if k not in skips[:i]]
        self._save()
        self.auto_plug_last = plan
        logger.info("%s: plugged in until %s%s", SOURCE_NAMES.get(source, "Charge"),
                    slot_end.strftime("%a %H:%M"),
                    f" ({'; '.join(notes)})" if notes else "")
        if cap_min and left_over > 0:
            logger.warning("%s: the schedule plugs in for %dh %02dm in %s, over %s's %s hours",
                           SOURCE_NAMES.get(source, "Charge"), after // 60, after % 60,
                           f"a day (from {fixed})" if fixed else f"{int(span_len.total_seconds() // 3600)} hours",
                           provider, _hours(cap_min))
        return plan
