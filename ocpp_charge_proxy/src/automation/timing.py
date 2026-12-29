"""When things happen: what's due, the last and next times, the slots coming up, and skipping or
cancelling a time. Part of the Automation class (src/automation/__init__.py)."""
from __future__ import annotations

from src.automation.common import *  # noqa: F401,F403  (the shared helpers, constants and imports)


class TimingMixin:
    def set_skips(self, times: list, skip: bool = True, daily_cap_min: Optional[int] = None,
                  provider: str = "your supplier", allow_over: bool = False) -> None:
        """Skip (or un-skip) several times at once, e.g. a slot's plug-in and
        unplug: [{"entry_id", "date"}, ...]. All or nothing. With daily_cap_min
        (Octopus, while the schedule sets its ready time), a change that takes a
        day over it is refused, as when saving the schedule (unless allow_over)."""
        if not isinstance(times, list) or not times:
            raise ValueError("Say which times to skip")
        was_in = self._in_now()  # (a slot going before the change: see _note_started)
        keys = []
        for t in times:
            if not isinstance(t, dict):
                raise ValueError("Each time to skip must be {entry_id, date}")
            entry_id, date = str(t.get("entry_id") or ""), t.get("date")
            entry = next((e for e in self.entries if e["id"] == entry_id), None)
            if entry is None and t.get("time") and t.get("action"):
                # One of the add-on's one-offs planned again since the page had it (another id):
                # the one at the same date and time; moved, have a look again
                entry = next((e for e in self.entries if e.get("date") == str(date) and e["time"] == t["time"]
                              and e["action"] == t["action"] and e.get("source") in AUTO_SOURCES), None)
                if entry is None:
                    raise ValueError(_MOVED)
                entry_id = entry["id"]
            if entry is None:
                raise ValueError("No such schedule time (save the schedule first)")
            day = _parse_date(date)
            if not any(True for _ in self._occurrences(entry, day, 1)):
                raise ValueError(f"That time doesn't run on {date}")
            keys.append(({"entry_id": entry_id, "date": day.isoformat()}, entry))
        if daily_cap_min and self.ready_time and not self.override_guards and not allow_over:
            new = list(self.skips)
            for key, _ in keys:
                new = [k for k in new if k != key] + ([key] if skip else [])
            running = without_fallbacks(self.entries)
            if self._makes_worse(daily_cap_min, (running, self.skips), (running, new)):
                self.check_daily_cap(running, daily_cap_min, provider, new)  # raises, with the details
        if not skip:
            new = list(self.skips)
            for key, _ in keys:
                new = [k for k in new if k != key]
            self.check_blocks(self._active_entries() if self.schedule_enabled else self.entries, self.blocks, new)  # e.g. an off-peak time added while it was skipped
        if not skip:
            self._yours_unskipped([k for k, _ in keys])
        for key, entry in keys:
            self.skips = [k for k in self.skips if k != key] + ([key] if skip else [])
            logger.info("Schedule: %s the %s at %s on %s", "skipping" if skip else "no longer skipping",
                        "plug-in" if entry["action"] == "plug" else "unplug", entry["time"], key["date"])
        # A charge joined to a slot you've skipped (e.g. auto plug-in while your slot ran) ends at
        # its own unplug again, or it'd run on with the slot's end skipped
        self._rejoin_charges()
        self._note_started(was_in)
        self._prune()
        self._save()

    def _in_now(self) -> Optional[datetime.datetime]:
        """When what has the car plugged in now started: a slot, or with the schedule off a car slot (a
        charge, the automatic schedule's block), which runs all the same; None: nothing has."""
        return self.in_plug_window() if self.schedule_enabled else self.in_charge_window()

    def _just_over(self) -> bool:
        """Has what had the car plugged in ended within the last couple of minutes? Its unplug may not have run
        yet, and goes with it if it's taken out now."""
        now = self._now()
        lately = now - datetime.timedelta(minutes=2)
        return self._in_now() is None and any(b <= now for a, b in self.windows(None, lately) if a <= lately < b)

    def _note_started(self, was_in: Optional[datetime.datetime], yours: bool = True) -> None:
        """After you change the schedule: the slot going ended by it (ended_now: the loop unplugs). Or
        a slot that now has the car plugged in, which it didn't
        before (its plug-in moved to before now, a slot added that's already started, or one going
        now un-skipped), is plugged in for straight away (automation_loop, as when the schedule's
        turned on inside a slot), and the automatic schedule leaves it to run (as one you
        un-skipped). Not for a change to a slot already going (e.g. its end moved), so one you
        unplugged by hand stays unplugged. (yours False: not a slot you changed, but one put back by
        something turned off, e.g. saving sessions.)"""
        now = self._now()
        self._settle_past_ends()
        self._drop_stray_splits()
        since = self._in_now()
        if since is None and was_in is not None:
            # The slot going has ended with the change (its end moved to before now, it was skipped
            # or deleted): unplugged now, not left plugged in to the next unplug (automation_loop;
            # a charge going carries on to its own end)
            self.ended_now = True
            logger.info("Schedule: the change ends the slot from %s, going now", was_in.strftime("%a %H:%M"))
            return
        if since is None or since == was_in or not self.schedule_enabled:
            return
        self.started_now = True
        logger.info("Schedule: the change has the car plugged in from %s, already started", since.strftime("%a %H:%M"))
        last = self.last_event(now)
        if yours and last and last[1]["action"] == "plug" and self.auto_plan is not None:
            key = {"entry_id": last[1]["id"], "date": last[0].date().isoformat()}
            yours = self.auto_plan.setdefault("yours", [])
            if key not in yours:
                yours.append(key)
            self.auto_plan["key"] = None  # (planned again around it)
            self.auto_plan["replan_why"] = "you changed one of your slots so it's going now"

    def _yours_unskipped(self, keys: list) -> None:
        """Times you un-skipped yourself: no longer anything else's skip (or one taken out would
        come back, e.g. the automatic schedule keeping the skips it made before now), and one the
        automatic schedule had skipped is yours to run: it's not skipped by it again (planned
        again around it)."""
        owners = [(self.auto_plan or {}).get("changes") or {}]
        for r in self.saving_sessions:
            owners += [r.get("changes") or {}, (r.get("pre") or {}).get("changes") or {}]
        owners += [e["trims"] for e in self.entries if e.get("trims")]
        for ch in owners + [((self.auto_plan or {}).get("changes") or {}).get("gave") or {}]:
            if ch.get("skips"):
                ch["skips"] = [k for k in ch["skips"] if k not in keys]
        if self.auto_plan is not None:
            yours = self.auto_plan.setdefault("yours", [])
            yours += [dict(k) for k in keys if k not in yours]
            self.auto_plan["key"] = None  # (planned again)
            self.auto_plan["replan_why"] = "you put back a slot it had skipped"

    def cancel_charge(self, source: str = CHARGE_NOW_SOURCE) -> int:
        """Take a charge (Charge now, by default) that's going or still to come out of the
        schedule: its plug-in and unplug go, and what it trimmed or skipped is put back.
        Returns how many times were taken out (0: none to cancel)."""
        now = self._now()
        times = sorted(((next(self._occurrences(e, _parse_date(e["date"]), 1)), e) for e in self.entries
                        if e.get("source") == source and e.get("date")), key=lambda x: (x[0], x[1]["action"] == "plug"))
        cancel = set()
        for i, (occ, e) in enumerate(times):
            if occ > now:
                cancel.add(e["id"])
            elif e["action"] == "plug":
                # going now: until its unplug
                end = next(((o, x) for o, x in times[i + 1:] if x["action"] == "unplug"), None)
                if end is None or end[0] > now:
                    cancel.add(e["id"])
        # (what a saving session moved, though it carries this charge's name, is the session's: it
        # moves what's left again, below)
        theirs = {i for r in self.saving_sessions for c in (r.get("changes") or {}, (r.get("pre") or {}).get("changes") or {})
                  for i in c.get("added") or []}
        cancel -= theirs
        if not cancel:
            return 0
        # Its plug-in that's been (kept, for the Sessions tab): what it changed is put back all the
        # same (e.g. the unplug of a charge it joined, skipped so it ran on to this one's end)
        # (only what's still to come: a charge that's over keeps what it did, its own end too)
        def later(x):
            t = next(self._occurrences(x, _parse_date(x["date"]), 1), None) if x.get("date") else None
            return t is not None and t > now
        for occ, e in times:
            tr = e.get("trims")
            if e["id"] not in cancel and e["action"] == "plug" and tr:
                added = {x["id"] for x in self.entries if x["id"] in set(tr.get("added") or []) and later(x)}
                keys = [k for k in tr.get("skips") or [] if (self._skip_time(k) or now) > now]
                if not added and not keys:
                    continue
                cancel |= added
                self._release_skips(keys, tr)
                tr["added"] = [i for i in tr.get("added") or [] if i not in added]
                tr["skips"] = [k for k in tr.get("skips") or [] if k not in keys]
        self.set_schedule(entries=[e for e in self.entries if e["id"] not in cancel])
        self._rejoin_charges()  # (another charge joined to this one)
        if self.saving_sessions:
            self._relayer_sessions()  # (what they moved, moved again for what's left)
            self._save()
        logger.info("Schedule: %s cancelled", SOURCE_NAMES.get(source, source))
        return len(cancel)

    def next_slots(self, plugged_in: bool = False, count: int = NEXT_SLOTS, lead_min: Optional[int] = None) -> list:
        """The next `count` slots the schedule plugs in for, for Predbat's rate
        overrides: [{"date", "start", "end"}] (YYYY-MM-DD, HH:MM:SS local; an end at
        or before the start is the next day). Slots that meet are one (as they're one
        charge), but not where the daily limit resets (two charges). Not one that
        starts within `lead_min` (default: slot_lead()) minutes, so whatever uses them
        can replan in case it doesn't go ahead, nor while plugged in one before the next
        unplug: this plug-in runs into it. One over a day long is split at midnight (an override is a day at most)."""
        now = self._now()
        timeline = self.timeline(now.date() - datetime.timedelta(days=1), self._horizon_days() + 2)
        through = self.carry_ons(timeline)
        stretches = plugged_windows([(t, e["action"] == "plug") for t, e, skipped in timeline
                                     if not skipped and t not in through])
        upto = (self.next_unplug(now) if plugged_in else None) or now
        lead = datetime.timedelta(minutes=self.slot_lead() if lead_min is None else lead_min)
        out = []
        for a, b in stretches:
            if a <= now + lead or a < upto:
                continue
            while b - a > datetime.timedelta(days=1):
                midnight = self._localize(datetime.datetime.combine(a.date() + datetime.timedelta(days=1),
                                                                    datetime.time()))
                out.append((a, midnight))
                a = midnight
            out.append((a, b))
        return [{"date": a.date().isoformat(), "start": a.strftime("%H:%M:%S"), "end": b.strftime("%H:%M:%S")}
                for a, b in out[:count]]

    def upcoming(self, days: int = 7) -> list:
        """The next times over `days` days, for the page."""
        now = self._now()
        out = []
        for occ, entry, skipped in self.timeline(now.date(), days + 1):
            if now < occ <= now + datetime.timedelta(days=days):
                out.append({"time": _iso_local(occ), "date": occ.date().isoformat(), "entry_id": entry["id"],
                            "action": entry["action"], "skipped": skipped, "one_off": bool(entry.get("date"))})
        return out[:30]

    def due(self) -> list[dict]:
        """Entries whose time has come since the last check. A time is run if
        it's noticed within CATCH_UP_S; an unplug also later, if nothing's come
        after it (e.g. the loop was busy re-plugging), so it's never left plugged in. The first check after a restart
        runs only an unplug missed while the add-on was stopped, if it's still
        the schedule's latest time (a plug-in is done at start-up: see
        automation_loop); with no record of the last check, nothing."""
        now = self._now()
        prev, self._last_check = self._last_check, now
        first, self._first_check = self._first_check, False
        if first and self._missed_since is not None:
            prev = datetime.datetime.fromtimestamp(self._missed_since, tz=now.tzinfo)
        if prev is None or now <= prev:
            return []  # (with the schedule off, only auto plug-in times run: see timeline)
        start = prev.date() - datetime.timedelta(days=1)
        span = (now.date() - start).days + 1
        due = []
        timeline = self.timeline(start, span)
        plugs_at = {occ for occ, e, skipped in timeline if e["action"] == "plug" and not skipped}
        through = self.carry_ons(timeline)
        latest = max(((occ, n) for n, (occ, e, skipped) in enumerate(timeline) if occ <= now and not skipped),
                     default=None)
        for n, (occ, entry, skipped) in enumerate(timeline):
            late = (now - occ).total_seconds() > CATCH_UP_S
            if late and (entry["action"] != "unplug" or skipped or latest is None or latest[1] != n):
                continue  # a late plug-in, or a late unplug something's come after: leave it
            if first and entry["action"] == "plug":
                continue  # after a restart, plugging in is the start-up check's job
            if first and entry["action"] == "unplug" and any(
                    occ <= o <= now and e["action"] == "plug" and not s for o, e, s in timeline):
                continue  # ... and a missed unplug a plug-in came after (or at) is too: it'd leave it unplugged
            if prev < occ <= now:
                if skipped:
                    logger.info("Schedule: %s at %s skipped",
                                "plug-in" if entry["action"] == "plug" else "unplug", entry["time"])
                elif occ in through:
                    # One slot ends as the next starts: it carries on plugged in, one charge
                    due.append(dict(entry, carry_on=True))
                elif entry["action"] == "unplug" and occ in plugs_at:
                    # One slot ends as the next starts where the daily limit resets:
                    # unplug straight away (no waiting for the supplier) and plug back
                    # in for the next, so it's two charges, each with its own ready
                    # time (e.g. Octopus: 6 hours before a 12:00 reset and 6 after)
                    due.append(dict(entry, back_to_back=True))
                else:
                    due.append(entry)
        if prev.date() != now.date() and self._prune():  # tidy up once a day
            self._save()
        return due

    def block_starts_due(self) -> list:
        """The weekly off-peak times and free electricity sessions (off-peak times too) that have
        started since the last look (within CATCH_UP_S): [start]. The first look after a restart
        finds none."""
        now = self._now()
        prev, self._block_check = self._block_check, now
        if prev is None or now <= prev:
            return []
        prev = max(prev, now - datetime.timedelta(seconds=CATCH_UP_S))
        free = [_parse_iso(r["start"]) for r in self.saving_sessions if is_free(r)]
        return sorted(a for a in [w for w, _ in self.block_windows(prev.date(), 2, sessions=False)] + free if prev < a <= now)

    def last_event(self, at: datetime.datetime) -> Optional[tuple[datetime.datetime, dict]]:
        """The schedule's most recent enabled time at or before `at` (within a week)."""
        best = None
        for occ, entry, skipped in self.timeline(at.date() - datetime.timedelta(days=7), 9):
            if occ <= at and not skipped:
                best = (occ, entry)  # in order, so the last one wins
        return best

    def in_plug_window(self, at: Optional[datetime.datetime] = None) -> Optional[datetime.datetime]:
        """When the plugged-in stretch we're in started, if the schedule (on)
        has the car plugged in at `at` (default now); else None."""
        if not self.schedule_enabled:
            return None
        last = self.last_event(at or self._now())
        return last[0] if last and last[1]["action"] == "plug" else None

    def startup_plug_ok(self, since: datetime.datetime) -> Optional[str]:
        """Started (e.g. after an update) inside what the schedule says is a plugged-in stretch
        that began at `since`: why it shouldn't plug in for it, or None if it should. Not if the
        schedule already unplugged after `since` (that stretch has ended: what's left of it is out
        of date, e.g. a slot's end it had moved), nor if it would run on into a saving session
        (the car isn't charged in one)."""
        lr = self.last_run or {}
        done = _parse_iso(lr.get("timestamp")) if lr.get("action") == "unplug" and not lr.get("startup") else None
        now = self._now()
        if done is not None and since.timestamp() <= done.timestamp() <= now.timestamp():
            return f"it already unplugged at {done.astimezone(since.tzinfo).strftime('%H:%M')}, after that slot began"
        end = self.next_unplug(now)
        for r in self.saving_sessions:
            if is_free(r):
                continue
            a, b = _parse_iso(r["start"]), _parse_iso(r["end"])
            if a and b and b > now and (end is None or a < end):
                return (f"its unplug ({end.strftime('%a %H:%M') if end else 'none'}) isn't before the saving session at "
                        f"{a.astimezone(now.tzinfo).strftime('%a %H:%M')}")
        return None

    def in_charge_window(self, at: Optional[datetime.datetime] = None) -> Optional[datetime.datetime]:
        """When the car slot (a charge: auto plug-in, Charge now, the car plugged in sensor) we're
        in started, if one has the car plugged in at `at` (default now), on its own (as with the
        schedule off: its own end, not a slot it joined); else None."""
        at = at or self._now()
        charges = [e for e in self.entries if e.get("source") in AUTO_SOURCES]
        best = after = None
        for occ, entry, skipped in self.timeline(at.date() - datetime.timedelta(days=7), 9, charges):
            if occ <= at and not skipped:
                best = (occ, entry)
            elif not skipped and after is None:
                after = entry
        if not best or best[1]["action"] != "plug":
            return None
        if after is None or after["action"] == "plug" or after.get("source") != best[1].get("source"):
            # It has no unplug of its own: it was joined to a slot of yours, whose unplug ends it (or it'd
            # look as if it's still going days later, and a restart would plug in for it)
            # (yours too with the schedule off, and never over a day: what's left of one that's over)
            if at - best[0] > datetime.timedelta(days=1) and (after is None or after["action"] == "plug"):
                return None
            for occ, entry, skipped in self.timeline(best[0].date(), (at.date() - best[0].date()).days + 1, without_fallbacks(self.entries)):
                if best[0] < occ <= at and entry["action"] == "unplug" and not skipped:
                    return None
        return best[0]

    def mend_runaway(self, wait_s: float = 0) -> bool:
        """The last word on a car never left plugged in: things that skip each other's unplugs (a charge joined to
        a slot, a saving session, the automatic schedule) can, changed in an odd enough order, leave a stretch
        with nothing to end it, on to some other slot's unplug hours later. One longer than MEND_OVER, still
        going or to come, with MEND_GAP or more in it that none of its slots, charges or blocks were for gets an
        unplug where that begins. Looked at each cycle, and only once it's been so for `wait_s`: something just
        changed may be about to be planned again. Returns whether one did."""
        now = self._now()
        entries = self._active_entries()
        timeline = self.timeline(now.date() - datetime.timedelta(days=2), 7, entries)
        far = now + datetime.timedelta(days=1)  # (what starts within a day: the rest is looked at nearer the time)
        long = [(a, b) for a, b in plugged_windows([(t, e["action"] == "plug") for t, e, skipped in timeline if not skipped],
                                                   now + datetime.timedelta(days=5))
                if b > now and a < far and b - a > MEND_OVER]
        if not long:
            self._runaway = None
            return False
        # What each is for: every slot, charge and block from its plug-in to its own unplug, whatever skips them
        # (but one skipped whole), and an unplug on its own the time from the one it's there instead of
        spans = []
        every = timeline if not self.schedule_enabled else self.timeline(now.date() - datetime.timedelta(days=2), 7, self.entries)
        # (not where one's split at the daily limit's reset: straight off and on again)
        at = lambda action: {(t, e.get("source")) for t, e, _ in every if e["action"] == action}  # noqa: E731
        reset = _fixed(self.limit_reset)
        splits = {x for x in at("plug") & at("unplug") if x[0].strftime("%H:%M") == reset}
        every = [x for x in every if (x[0], x[1].get("source")) not in splits]
        for group in {e.get("source") for _, e, _ in every}:
            on = None
            for t, e, skipped in [*every, (None, None, None)]:
                if t is None or e.get("source") != group:
                    if t is None and on and not on[1]:  # (no unplug of its own: to the next there is, if that's soon)
                        after = min((x for x, y, _ in every if x > on[0] and y["action"] == "unplug"), default=on[0] + MEND_ALONE)
                        spans.append((on[0], min(after, on[0] + MEND_ALONE)))
                    continue
                if e["action"] == "plug":
                    on = (t, skipped) if not on or on[1] and not skipped else on
                elif on:
                    if group or not (on[1] and skipped):  # (a session's charge skipped whole is one joined at both ends)
                        spans.append((on[0], t))
                    on = None
                elif not skipped:
                    spans.append((max([x for x, y, _ in every if x < t and y["action"] == "unplug"], default=t), t))
        # (the automatic schedule's blocks and the charge before a session, whatever they joined at either end)
        mine = ((self.auto_plan or {}).get("charge") or []) + [self._pre_window(r) for r in self.saving_sessions if self._pre_window(r)]
        spans += [(a, b) for a, b in ((_parse_iso(x), _parse_iso(y)) for x, y in mine) if a and b]
        for a, b in long:
            gap = max(minus([(a, b)], spans), key=lambda x: x[1] - x[0], default=None)
            if gap is None or gap[1] - gap[0] < MEND_GAP:
                continue
            if self._runaway is None or self._runaway[0] != (a, b):
                self._runaway = ((a, b), self._clock())
            if self._clock() - self._runaway[1] < wait_s or self._mended.count((a, b)) >= MEND_TRIES:
                return False  # (planning again keeps taking the unplug out: it isn't fought over)
            self._mended = [*self._mended[-9:], (a, b)]
            later = datetime.timedelta(minutes=1 if any(t == gap[0] and e["action"] == "plug" for t, e, _ in timeline) else 0)
            stop = max(gap[0] + later, now + datetime.timedelta(minutes=1)).replace(second=0, microsecond=0)
            src = next((e.get("source") for t, e, skipped in timeline if t == a and e["action"] == "plug" and not skipped), None)
            self.entries = self.entries + [validate_entry({"time": stop.strftime("%H:%M"), "date": stop.date().isoformat(), "action": "unplug",
                                                           **({"source": src} if src else {})})]
            logger.warning("Schedule: plugged in from %s had nothing to end it until %s: it unplugs at %s, where what it was for ends",
                           a.strftime("%a %H:%M"), b.strftime("%a %H:%M"), stop.strftime("%a %H:%M"))
            self._save()
            return True
        return False

    def carry_ons(self, timeline: list) -> set:
        """The times in `timeline` where one slot ends as the next starts and it
        just carries on plugged in, as one charge (the ready time is the last
        one's end): all of them, but where your supplier's daily limit resets
        (e.g. Octopus's 12:00), where it unplugs and plugs back in so the
        supplier sees a charge either side (see _reset_splits)."""
        plugs = {occ for occ, e, skipped in timeline if e["action"] == "plug" and not skipped}
        unplugs = {occ for occ, e, skipped in timeline if e["action"] == "unplug" and not skipped}
        split_at = _fixed(self.limit_reset)
        return {t for t in plugs & unplugs if t.strftime("%H:%M") != split_at}

    def next_unplug(self, after: datetime.datetime) -> Optional[datetime.datetime]:
        """The schedule's next unplug after `after` (within a week). Slots that
        meet are one charge, ending at the last one's end (see carry_ons)."""
        timeline = self.timeline(after.date(), 8)
        through = self.carry_ons(timeline)
        for occ, entry, skipped in timeline:
            if occ > after and entry["action"] == "unplug" and not skipped and occ not in through:
                return occ
        return None

    def next_action(self) -> Optional[dict]:
        """The next time that runs: the schedule's (on), or with it off a car slot's (auto
        plug-in, Charge now, the car plugged in sensor), which run either way. "car_slot": true
        for one of those."""
        now = self._now()
        if self.plug_at is not None and self.in_plug_window() is not None:
            # A plug-in waiting out its random start delay comes first
            at = datetime.datetime.fromtimestamp(self.plug_at, tz=now.tzinfo)
            return {"time": _iso_local(at), "action": "plug", "entry_id": None, "car_slot": False, "delayed": True}
        timeline = self.timeline(now.date(), self._horizon_days())
        through = self.carry_ons(timeline)
        for occ, entry, skipped in timeline:
            if occ > now and not skipped and occ not in through:
                return {"time": _iso_local(occ), "action": entry["action"], "entry_id": entry["id"],
                        "car_slot": entry.get("source") in AUTO_SOURCES}
        return None
