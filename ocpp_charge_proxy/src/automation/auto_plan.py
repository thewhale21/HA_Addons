"""The automatic schedule (planned by src/auto_schedule.py) and populating the schedule.
Part of the Automation class (src/automation/__init__.py)."""
from __future__ import annotations

from src.automation.common import *  # noqa: F401,F403  (the shared helpers, constants and imports)


class AutoPlanMixin:
    # --- the automatic schedule (src/auto_schedule.py) -------------------------

    def auto_offpeak(self) -> list:
        """The automatic schedule's off-peak times (from your import rates): [(a, b)]."""
        if not self.auto_plan:
            return []
        out = []
        for a, b in self.auto_plan.get("offpeak") or []:
            a, b = _parse_iso(a), _parse_iso(b)
            if a and b:
                out.append((a, b))
        return out

    def _skip_time(self, k: dict) -> Optional[datetime.datetime]:
        """When a skipped time would have run."""
        e = next((e for e in self.entries if e["id"] == k.get("entry_id")), None)
        try:
            h, m = _parse_hhmm(e["time"])
            d = datetime.date.fromisoformat(k["date"])
        except (TypeError, KeyError, ValueError):
            return None
        return self._localize(datetime.datetime(d.year, d.month, d.day, h, m))

    def _undo_auto_still_to_come(self) -> None:
        """Its changes still to come taken out (for a charge that comes first, planned around
        after): what it's done stays, and counts (its blocks that have been, the time it took
        off your slots), and so does a block that's going, to its end."""
        cur = self.auto_plan or {}
        now = self._now()
        wins = [(a, b) for a, b in ((_parse_iso(x), _parse_iso(y)) for x, y in cur.get("charge") or []) if a and b]
        until = max([now] + [b for a, b in wins if a <= now < b])
        ch = cur.get("changes") or {}
        # (to where the schedule has it end, if that's later: e.g. its unplug moved by you)
        mine_ids = set(ch.get("added") or [])
        ends = {t for t, e, skipped in self.timeline(now.date() - datetime.timedelta(days=1), 3)
                if not skipped and e["action"] == "unplug" and e["id"] in mine_ids}
        until = max([until] + [b for a, b in self.windows(None, now) if a <= now < b and b in ends])
        mine = set(ch.get("added") or [])
        kept = [dict(e) for e in self.entries if e["id"] in mine and e.get("date")
                and (self._skip_time({"entry_id": e["id"], "date": e["date"]}) or until + datetime.timedelta(1)) <= until]
        skips = [k for k in ch.get("skips") or [] if (self._skip_time(k) or until + datetime.timedelta(1)) <= until]
        gave = ch.get("gave") or {}
        if until > now:
            # (a block's going: it isn't planned again until it ends, so your slots that gave way
            # stay as they are till then, or they'd come back on top of the day's limit)
            ids = set(gave.get("added") or [])
            kept += [dict(e) for e in self.entries if e["id"] in ids and e["id"] not in {x["id"] for x in kept}]
            skips += [k for k in gave.get("skips") or [] if k not in skips]
        self._undo_auto(save=False)
        have = {e["id"] for e in self.entries}
        self.entries = self.entries + [e for e in kept if e["id"] not in have]
        self.skips = self.skips + [k for k in skips if k not in self.skips]
        self.auto_plan["changes"] = {"added": [e["id"] for e in kept], "skips": skips}
        if until > now and gave:
            self.auto_plan["changes"]["gave"] = gave
        self.auto_plan["charge"] = [[_iso_local(a), _iso_local(b)] for a, b in wins if a < now]

    def _owned_ids(self) -> set:
        """The ids of entries something keeps track of: the automatic schedule, saving sessions
        and their charge before, a charge's changes."""
        ids = set(((self.auto_plan or {}).get("changes") or {}).get("added") or [])
        for r in self.saving_sessions:
            ids |= set((r.get("changes") or {}).get("added") or [])
            ids |= set(((r.get("pre") or {}).get("changes") or {}).get("added") or [])
        for e in self.entries:
            ids |= set((e.get("trims") or {}).get("added") or [])
        return ids

    def _undo_auto(self, save: bool = True) -> None:
        """Take out what the automatic schedule added (its blocks, and the time taken off other slots)."""
        if not self.auto_plan:
            return
        ch = self.auto_plan.get("changes") or {}
        gone = set(ch.get("added") or [])
        # (and any time of its still to come that nothing keeps track of any more, e.g. put back
        # by a page that was behind: left alone, it'd stay as an unplug (or plug-in) on its own)
        now = self._now()
        owned = self._owned_ids()
        gone |= {e["id"] for e in self.entries if e.get("source") == AUTO_SCHED_SOURCE and e.get("date")
                 and e["id"] not in owned
                 and (next(self._occurrences(e, _parse_date(e["date"]), 1), None) or now) > now}
        self._remove_entries(gone)
        self._release_skips(ch.get("skips") or [], ch)
        # (its changes cleared now: a skip it shared with a session below isn't still its own)
        self.auto_plan["changes"] = {"added": [], "skips": []}
        # A saving session's changes (or its charge before) made on its blocks just taken out (e.g. one
        # starting later for the daily limit) are out of date: taken out, put in again on what's left
        for r in self.saving_sessions:
            pre = r.get("pre") or {}
            if any(k["entry_id"] in gone for k in (pre.get("changes") or {}).get("skips") or []):
                self._undo_pre(r)
                self._sessions_stale = True
            if any(k["entry_id"] in gone for k in (r.get("changes") or {}).get("skips") or []):
                self._undo_session(r)
                self._sessions_stale = True
        if gone:
            self._rejoin_charges()
        self.auto_plan["changes"] = {"added": [], "skips": []}
        self.auto_plan["charge"] = []
        self.auto_plan["key"] = None  # (planned again at the next look)
        if save:
            self._save()

    def _relayer_sessions(self, apply: bool = True) -> bool:
        """The saving sessions still to come (and their charge before) put in again on your own
        schedule, as they come first: what they changed may have been made on the automatic
        schedule's plan, just taken out. Not while a charge that comes first is in the schedule
        (it may have changed theirs). apply False: only taken out (the caller puts them in again,
        with _apply_sessions). Returns whether they were taken out."""
        now = self._now()
        later = [r for r in self.saving_sessions if _parse_iso(r["start"]) > now
                 and (self._pre_window(r) is None or _parse_iso(self._pre_window(r)[0]) > now)]
        # (one still to come or going: one that's over, kept for the Sessions tab, changes nothing)
        charging = any(e.get("source") in (AUTO_SOURCE, CHARGE_NOW_SOURCE, CAR_PLUGGED_SOURCE) and e.get("date")
                       and e["action"] == "unplug"
                       and (next(self._occurrences(e, _parse_date(e["date"]), 1), None) or now) > now
                       for e in self.entries)
        if later and self._saving_args and not charging:
            for r in later:
                self._undo_pre(r)
                self._undo_session(r)
            if apply:
                self._apply_sessions(*self._saving_args)
            return True
        return False

    def _charges_keep_their_ends(self) -> None:
        """Each charge still to come or going (auto plug-in, Charge now, the car plugged in sensor)
        runs to its own unplug: an unplug of something else inside it (e.g. your slot's, back
        once the automatic schedule it had joined is taken out) is skipped, recorded with the
        charge (put back if it's deleted)."""
        now = self._now()
        timeline = self.timeline(now.date() - datetime.timedelta(days=1), self._horizon_days() + 2)
        for i, (t, e, skipped) in enumerate(timeline):
            if e["action"] != "plug" or skipped or not e.get("date") or e.get("source") not in (
                    AUTO_SOURCE, CHARGE_NOW_SOURCE, CAR_PLUGGED_SOURCE):
                continue
            # (its own end: the next unplug of its kind, before the next charge of its kind starts,
            # and within a day; none: left as it is)
            end = None
            for u, x, _ in timeline[i + 1:]:
                if x.get("source") == e["source"] and x.get("date"):
                    if x["action"] == "plug":
                        break
                    end = u
                    break
            if end is None or end <= now or end - t > datetime.timedelta(days=1):
                continue
            keys = [{"entry_id": x["id"], "date": x.get("date") or u.date().isoformat()}
                    for u, x, sk in timeline[i + 1:] if t < u < end and x["action"] == "unplug" and not sk
                    and x.get("source") != e["source"]]
            if not keys:
                continue
            trims = e.setdefault("trims", {"skips": [], "added": []})
            trims["skips"] = (trims.get("skips") or []) + [k for k in self._claim_skips(keys, trims)
                                                            if k not in (trims.get("skips") or [])]

    def _done_before(self, what: str) -> list:
        """What had run when it was last turned off (auto_done): its own charging ("charge") or all the
        schedule had plugged in ("ran"): [(a, b)]."""
        wins = [(_parse_iso(x), _parse_iso(y)) for x, y in (self.auto_done or {}).get(what) or []]
        return [(a, b) for a, b in wins if a and b]

    def _as_it_ran(self, wins: list) -> list:
        """The plugged-in windows `wins`, up to when it was last turned off as they really were: turning it
        off takes its blocks out of the schedule, and puts back slots of yours that didn't run."""
        until = _parse_iso((self.auto_done or {}).get("until"))
        if until is None:
            return wins
        since = until - AUTO_DONE_KEEP
        return sorted(minus(wins, [(since, until)]) + self._done_before("ran"))

    def clear_auto_schedule(self) -> bool:
        """The automatic schedule turned off: put back what it changed."""
        if self.auto_plan is None:
            return False
        # What it's done stays, for the Sessions tab (its blocks there): kept as history, not in
        # the schedule (the times there all go, as before: nothing left to run without an end)
        now = self._now()
        runs = [r for r in self.one_off_runs() if r["source"] == AUTO_SCHED_SOURCE and _parse_iso(r["start"]) <= now]
        for r in runs:
            r["end"] = _iso_local(min(_parse_iso(r["end"]), now))
        self.auto_history = [r for r in self.auto_history if r not in runs] + runs
        # (and counted in its day, if it's turned on again: the hours a day and the daily limit)
        since = now - AUTO_DONE_KEEP
        past = lambda wins: [[_iso_local(max(a, since)), _iso_local(min(b, now))] for a, b in sorted(set(wins)) if a < now and b > since]
        mine = [(a, b) for a, b in ((_parse_iso(x), _parse_iso(y)) for x, y in self.auto_plan.get("charge") or []) if a and b]
        self.auto_done = {"until": _iso_local(now), "charge": past(mine + self._done_before("charge")), "ran": past(self._as_if_on()[0])}
        was_in = self._in_now()
        self._undo_auto(save=False)
        self.auto_plan = None
        # (and any of its times that have been, that nothing kept track of, e.g. where one was split at the daily
        # limit's reset: a plug-in left on its own looks as if it's still going)
        owned = self._owned_ids()
        self._remove_entries({e["id"] for e in self.entries if e.get("source") == AUTO_SCHED_SOURCE and e["id"] not in owned})
        if not self._relayer_sessions() and self._sessions_stale and self._saving_args:
            self._apply_sessions(*self._saving_args)  # (as they'd be without it: e.g. its off-peak times gone)
        self._sessions_stale = False
        self._charges_keep_their_ends()
        self._note_started(was_in)  # (its block going ended: unplugged now, unless something else has it plugged in)
        if was_in is None and any(b <= now < b + datetime.timedelta(minutes=2) for _, b in mine):
            self.ended_now = True  # (one that's just ended: its unplug, gone with it, may not have run yet)
        self._save()
        logger.info("Automatic schedule off: its blocks are taken out of the schedule")
        return True

    def _schedule_key(self) -> str:
        """What the automatic schedule was planned around: the other slots and skips."""
        ch = (self.auto_plan or {}).get("changes") or {}
        mine = set(ch.get("added") or [])
        # (and what saving sessions changed: they're put in again with it, so not what it's planned around)
        theirs = [r.get("changes") or {} for r in self.saving_sessions] + \
            [(r.get("pre") or {}).get("changes") or {} for r in self.saving_sessions]
        mine |= {i for c in theirs for i in c.get("added") or []}
        their_skips = [k for c in theirs for k in c.get("skips") or []]
        ents = sorted((e["id"], e["time"], e["action"], e.get("date") or "", tuple(e.get("days") or []), e["enabled"])
                      for e in self.entries if e["id"] not in mine)
        sk = sorted((k["entry_id"], k["date"]) for k in self.skips if k not in (ch.get("skips") or []) and k not in their_skips)
        return repr((ents, sk, self.schedule_enabled, [(_iso_local(a), _iso_local(b)) for a, b in self.session_windows()]))

    def sync_auto_schedule(self, imp: list, exp: list, blocks: int, cap_min: Optional[int] = None,
                           provider: str = "your supplier", info: Optional[dict] = None, mode: str = "cheapest",
                           charge_cap: Optional[int] = None, discharge_cap: Optional[int] = None) -> bool:
        """Plan (or plan again) the automatic schedule from the rates (src/auto_schedule.py
        parse_rates) and put its blocks in the schedule, as one-offs, as a charge before a
        saving session is: joined to a slot they meet, and with `cap_min` (a daily limit that
        resets at a time each day), time taken off your own slots in a day it takes over
        (not off auto plug-in, the car plugged in sensor, Charge now or a charge before a
        saving session: those come first). Planned again when the rates, the number of
        blocks or the rest of the schedule change, but not while one of its blocks is going.
        Returns whether anything changed."""
        from src import auto_schedule as planner
        now = self._now()
        # (in local time, as the rest of the schedule: rates may come in UTC)
        imp, exp = self._rates_local(imp), self._rates_local(exp)
        copies = self._copies(info)
        known_exp = planner.known_only(exp, copies)
        # (tomorrow's not out yet: planned on an estimate, from the wholesale prices or today's, and again
        # when they are)
        est, fit, from_wholesale = self._estimate(known_exp, now)
        # (Axle Energy's export events pay their bonus on top of the export rate: after the estimate,
        # so tomorrow's copy of today isn't given today's event)
        known_exp, est = self._with_axle(known_exp), self._with_axle(est)
        plan_exp = known_exp + est
        future = {("e", a.isoformat()): p for a, b, p, _ in exp if b > now}
        future.update({("i", a.isoformat()): p for a, b, p, adj in imp if b > now and not adj})
        cur = self.auto_plan or {}
        known = {tuple(x[0].split("|", 1)): x[1] for x in cur.get("rates") or []}
        same_rates = cur.get("blocks") == blocks and all(known.get(k) == v for k, v in future.items()) and \
            not any(k not in future and _parse_iso(k[1]) and _parse_iso(k[1]) + planner.HH > now for k in known)
        limit = [self.limit_reset, cap_min]
        # (charging before the high export times: the ones marked, set_export_rates; the ones gone
        # don't change the plan)
        highs = [x[0] for x in self.high_rates if _parse_iso(x[1]) > now] if mode == "before" else []
        how = {"mode": mode, "copies": copies, "ready": self.ready_time,  # (what else it's planned with)
               "charge_cap": charge_cap if mode in ("before", "value") else None,
               "discharge_cap": discharge_cap if mode in ("before", "value") else None,
               "look_back": self.look_back_h if mode == "value" else None,
               "house": self._house_key() if mode == "value" else None,
               "axle": [self.axle_bonus_p, [[_iso_local(a), _iso_local(b)] for a, b in self._axle_windows()]],
               # (the estimate: planned again when it changes, e.g. tomorrow's wholesale prices come)
               "est": hashlib.md5(repr([(a.isoformat(), p) for a, _, p, _ in est]).encode()).hexdigest()[:12]}
        if cur and cur.get("key") == self._schedule_key() and same_rates and cur.get("v") == AUTO_PLAN_VERSION \
                and cur.get("limit") == limit and all(cur.get(k) == v for k, v in how.items()) \
                and [h for h in cur.get("highs") or [] if _parse_iso(h) + planner.HH > now] == highs:
            return False
        # Why it plans again (for What it did and why): what's changed since it last did
        why = self._replan_reasons(cur, blocks, future, known, limit, how, highs, now)
        for a, b in (cur.get("charge") or []) + ((cur.get("changes") or {}).get("moved") or []):
            if _parse_iso(a) <= now < _parse_iso(b):
                self._replan_held = _parse_iso(b).strftime("%H:%M")  # (as text: kept over a preview)
                return False  # (one of its blocks, or time it moved, is going: not changed under it; planned again after)
        # (also one of its blocks going as the schedule has it: e.g. you moved its start earlier, to
        # before now; its unplug still to come would otherwise be taken out, leaving it plugged in)
        mine_now = set((cur.get("changes") or {}).get("added") or [])
        if mine_now:
            starts = {t for t, e, skipped in self.timeline(now.date() - datetime.timedelta(days=1), 2)
                      if not skipped and e["action"] == "plug" and e["id"] in mine_now and t <= now}
            if any(a in starts and a <= now < b for a, b in self.windows(None, now)):
                self._replan_held = ""
                return False
        held = getattr(self, "_replan_held", None)
        if held is not None:
            why.append("it waited for its block going to end" + (f" ({held})" if held else ""))
        self._replan_held = None
        self._replan_why = why
        loc, fixed = self._localize, _fixed(self.limit_reset)
        # What it's done already stays as it was: its blocks that are over (counted in their limit
        # day, or a day could go over) and the changes it made to the schedule before now
        # (the days counted in: the limit's, or any 24/48 hours of a rolling one, or midnight's)
        lo = now - limit_length(self.limit_reset) if (cap_min and not fixed) else period_start(now, fixed or "00:00", loc)
        # (with what it did before it was last turned off, if it was)
        done = sorted({(a, b) for a, b in [(_parse_iso(x), _parse_iso(y)) for x, y in cur.get("charge") or []]
                       + self._done_before("charge") if a and b and b <= now and b > lo})
        past_skips = [k for k in (cur.get("changes") or {}).get("skips") or [] if k in self.skips
                      and (self._skip_time(k) or now + datetime.timedelta(1)) <= now]
        # (times you un-skipped that it had skipped: not skipped by it again, for a day after)
        yours = [k for k in cur.get("yours") or [] if (self._skip_time(k) or now) > now - datetime.timedelta(days=1)]
        mine = set((cur.get("changes") or {}).get("added") or [])
        timed = sorted(((self._skip_time({"entry_id": e["id"], "date": e["date"]}), e) for e in self.entries
                        if e["id"] in mine and e.get("date")), key=lambda x: (x[0] is None, x[0] or now))
        past_added = [dict(e) for t, e in timed if t and t <= now]
        # (and its unplug ending what's going now, e.g. a block joined on to a charge that's going:
        # kept, or that charge, its own end skipped to join it, would have nothing to end it)
        going_ends = {b for a, b in self.windows(None, now) if a <= now < b}
        past_added += [dict(e) for t, e in timed if t and t > now and t in going_ends and e["action"] == "unplug"]

        # Its times still to come keep their ids when it plans them again at the same time, so a
        # page that saved just after (with the ids it had) doesn't see them as gone
        self._auto_ids = {(e.get("date"), e["time"], e["action"], e.get("source")): e["id"] for e in self.entries
                          if e["id"] in mine and e.get("date")}

        def undo():
            self._undo_auto(save=False)
            self.skips = self.skips + [k for k in past_skips if k not in self.skips]
            have = {e["id"] for e in self.entries}
            self.entries = self.entries + [dict(e) for e in past_added if e["id"] not in have]
            # (the saving sessions still to come taken out, and put in again once your slots have
            # given way below: they come first, and move only what of yours is left)
            return self._relayer_sessions(apply=False)
        relayer = undo()
        # (the days it plans: the daily limit's, e.g. 12:00 to 12:00, else midnight to midnight)
        per = (lambda t: period_start(t, fixed, loc)) if fixed else (lambda t: period_start(t, "00:00", loc))
        day_end = (lambda d: limit_end(d, fixed, loc)) if fixed else \
            (lambda d: period_start(d + datetime.timedelta(days=1, hours=1), "00:00", loc))
        changes = {"added": [e["id"] for e in past_added], "skips": list(past_skips)}
        notes = []
        self.auto_plan = {"blocks": blocks, "charge": [], "offpeak": [],
                          "changes": changes, "notes": notes, "planned_at": _iso_local(now), "info": info or {},
                          "rates_until": _iso_local(max((b for _, b, _, _ in known_exp), default=None)) if known_exp else None,
                          "rates": [[k[0] + "|" + k[1], v] for k, v in future.items()], "key": None,
                          "v": AUTO_PLAN_VERSION, "limit": limit, "yours": yours, "gave_way": [], "highs": highs, **how}
        # Your slots give way where the export rates are known (still to come): that time is its to plan
        hh = planner.HH
        known = []
        for x, _, _, _ in plan_exp:
            if x >= planner._ceil_hh(now):
                if known and known[-1][1] == x:
                    known[-1] = (known[-1][0], x + hh)
                else:
                    known.append((x, x + hh))
        self._auto_replace_yours(known, changes, notes, yours)
        if (relayer or self._sessions_stale) and self._saving_args:
            self._sessions_stale = False
            self._apply_sessions(*self._saving_args)
        cuts = self.block_windows(now.date() - datetime.timedelta(days=1), self._horizon_days() + 3)  # (your off-peak times)
        first = self._as_if_on_sources(FIRST_SOURCES)
        # The time before each saving session it charges for (Automations › Saving sessions), however
        # it's covered (its own charge, or a slot): kept as it is, as a charge that comes first
        keep = []
        for r in self.saving_sessions:
            pre = r.get("pre") or {}
            if pre.get("hours") and not pre.get("error") and _parse_iso(r["end"]) > now:
                sa = _parse_iso(r["start"])
                keep.append((sa - datetime.timedelta(minutes=int(round(pre["hours"] * 60))), sa))
        first = sorted(first + [(x, y) for x, y in minus(keep, first)])
        plugged = self._as_if_on()[0]  # (what's left: what's been, charges that come first, your slots kept)
        used = lambda d: window_minutes(plugged, d, day_end(d))
        fits = None
        if cap_min and not fixed:
            # A rolling limit (any 24 or 48 hours): a half hour only goes in where no such
            # stretch it's in goes over the limit
            length = limit_length(self.limit_reset)

            def fits(halves):
                wins = sorted(plugged + [(t, t + hh) for t in halves])
                merged = []
                for x, y in wins:
                    if merged and x <= merged[-1][1]:
                        merged[-1] = (merged[-1][0], max(merged[-1][1], y))
                    else:
                        merged.append((x, y))
                lo2, hi = min(halves) - length, max(halves) + hh
                # every stretch of `length` with some of them in it: from each start and end around
                starts = {x for x, _ in merged if lo2 <= x < hi} | {y - length for _, y in merged if lo2 < y <= hi + length}
                starts |= {t + hh - length for t in halves} | set(halves)
                for a0 in starts:
                    if not any(a0 < t + hh and t < a0 + length for t in halves):
                        continue
                    if window_minutes(merged, a0, a0 + length) > cap_min:
                        return False
                return True
        if est and from_wholesale:
            w0 = next(a for a, _, p, _ in est if a not in {x[0] for x in known_exp})
            peak = f", {fit['c']:+.1f}p 16:00–19:00" if fit["c"] else ""
            notes.append(f"From {w0.strftime('%a %H:%M')}, planned on an estimate: the export rates for then aren't out yet "
                         f"(Octopus: about 16:00), so they're worked out from the day-ahead wholesale prices "
                         f"({from_wholesale // 2}h of them), as today's compare with them (about {fit['a']:.2f} × "
                         f"wholesale {fit['b']:+.1f}p{peak}), and it plans again when the real ones are out"
                         + ("; the rest from the day before's" if from_wholesale < len(est) else ""))
        elif est:
            notes.append(f"From {est[0][0].strftime('%a %H:%M')}, planned on an estimate: the export rates for then "
                         "aren't out yet (Octopus: about 16:00), so the day before's are used, and it plans again when they are")
        # (where the battery charges anyway, for "where it earns the most": your off-peak times and
        # the free electricity sessions; the off-peak times from the import rates it finds itself)
        fills = self.block_windows(now.date() - datetime.timedelta(days=1), self._horizon_days() + 3, sessions=False) + \
            [(_parse_iso(r["start"]), _parse_iso(r["end"])) for r in self.saving_sessions if is_free(r)]
        res = planner.plan(imp, plan_exp, now, blocks, cuts, cap_min if fixed else None, per, used, busy=first, fits=fits, fills=fills,
                           plugged=plugged, own=lambda d: window_minutes(done, d, day_end(d)), copies=False,
                           mode=mode, highs=[_parse_iso(x) for x in highs], charge_cap=how["charge_cap"], discharge_cap=how["discharge_cap"],
                           look_back=datetime.timedelta(hours=self.look_back_h),
                           house_kw=self._house_kw() if mode == "value" else None, battery_kwh=self.battery_kwh,
                           drain=self.load_drain,
                           # (what's really been plugged in, for how full the battery is: with the schedule off,
                           # your slots didn't run, only the charges that run anyway)
                           ran=self._as_it_ran(self.windows(None, now)) if self.schedule_enabled else
                           self.windows([e for e in without_fallbacks(self.entries) if e.get("source") in AUTO_SOURCES], now))
        notes += res["notes"]
        charge = [(self._to_local(a), self._to_local(b)) for a, b in res["charge"] if b > now]
        self._apply_auto(charge, changes)
        if cap_min and fixed and self.ready_time:
            self._auto_reset_splits(cap_min, changes)
        self._auto_ids = {}
        self.auto_plan["offpeak"] = [[_iso_local(a), _iso_local(b)] for a, b in res["offpeak"]]
        self.auto_plan["top_ups"] = [_iso_local(t) for t in res.get("top_ups") or []]  # (charged in a high export: drawn as charging)
        self.auto_plan["known_until"] = _iso_local(max((b for _, b in res["known"]), default=None)) if res["known"] else None
        # (with what it charged earlier in the days counted, for the page)
        charge_all = sorted(done + charge)
        self.auto_plan["charge"] = [[_iso_local(a), _iso_local(b)] for a, b in charge_all]
        self.auto_plan["key"] = self._schedule_key()
        self.auto_plan["fit"] = fit  # (the wholesale prices' fit, for the plan's table)
        self.auto_plan["table"] = self._plan_table(now, imp, known_exp, est, fit, cuts, fills, first, plugged, charge_all, res, highs)
        if not self._previewing:
            self._log_auto_plan(blocks, cap_min, provider, charge, res, notes, per, day_end, fixed)
        self._save()
        return True

    _previewing = False
    look_back_h = 6.0  # Where it earns the most: hours back it looks for how full the battery is (set from the settings)

    def _to_local(self, t: datetime.datetime) -> datetime.datetime:
        """An aware time in local time, with the offset local time has then: e.g. rates in UTC for
        the day after the clocks change, which now's offset (fixed) would put an hour out."""
        utc = datetime.timezone.utc
        at = t.astimezone(utc).replace(tzinfo=None)
        hour = datetime.timedelta(hours=1)
        base = self._now().utcoffset() or datetime.timedelta(0)
        for off in (base, base - hour, base + hour):  # (local time is now's offset, or an hour either side)
            wall = at + off
            a, b = self._localize(wall), self._localize(wall.replace(fold=1))
            if a.utcoffset() < b.utcoffset():
                continue  # (a time the clocks skip, going forward: not one that happens)
            for x in (a, b):
                if x.utcoffset() == off and x.replace(tzinfo=None, fold=0) == wall:
                    return wall.replace(tzinfo=datetime.timezone(off))
        return t.astimezone(self._now().tzinfo)

    def _plan_table(self, now, imp, known_exp, est, fit, cuts, fills, first, plugged, charge, res, highs) -> list:
        """The plan, half hour by half hour, for the page (Automations › Automatic schedule › Plan):
        [start, export p, "known" / "copy" / "wholesale", import p, smart charging
        adjusted, [tags], plugged in ("auto" its own, "car", "yours", ""), battery % (Where it earns the
        most: as it plans it) or None, what the battery does ("charge", "export", "hold", "fills") or None,
        p the house spends on the grid at the dearer rate while the battery's empty (a house load sensor
        and the battery's size set) or None].
        From the look-back (or the half hour going) to the end of the rates."""
        from src import auto_schedule as planner
        HH = planner.HH
        exp = {a: (p, "known") for a, _, p, _ in known_exp}
        wholesale_at = lambda t: any(a <= t < b for a, b, _ in self.wholesale)  # noqa: E731
        exp.update({a: (p, "wholesale" if fit and wholesale_at(a) else "copy") for a, _, p, _ in est})
        imps = {a: (p, adj) for a, _, p, adj in imp}
        batt = {t: (lvl, act, gp) for t, lvl, act, gp in res.get("battery") or []}
        start = min([now.replace(minute=now.minute // 30 * 30, second=0, microsecond=0)] + list(batt))
        end = max(exp, default=start) + HH
        high = {_parse_iso(h[0]) for h in self.high_rates if _parse_iso(h[0])}
        user_off = self.block_windows(start.date() - datetime.timedelta(days=1), 4, sessions=False)
        auto_off = [(a, b) for a, b in res.get("offpeak") or []]
        sessions = [(_parse_iso(r["start"]), _parse_iso(r["end"]), session_name(r)) for r in self.saving_sessions]
        hits = lambda t, wins: any(a < t + HH and b > t for a, b in wins)  # noqa: E731
        # (your slots as you set them, none skipped: where they don't plug in, they were skipped, by the
        # automatic schedule, a session or you)
        set_by_you = self.windows([e for e in self.entries if not e.get("source")], now, skips=[])
        rows, t = [], start
        while t < end and len(rows) < 200:
            tags = (["high export"] if t in high else []) + (["off-peak (yours)"] if hits(t, user_off) else []) \
                + (["off-peak (import rates)"] if hits(t, auto_off) else []) \
                + [n.lower() for a, b, n in sessions if a < t + HH and b > t] + (["past"] if t + HH <= now else [])
            plug = "auto" if hits(t, charge) else "car" if hits(t, first) else "yours" if hits(t, plugged) else ""
            if hits(t, set_by_you) and not hits(t, plugged):
                tags.append("your slot, skipped" if self.schedule_enabled else "your slot (your slots paused)")
            e, src = exp.get(t, (None, ""))
            i, adj = imps.get(t, (None, False))
            b = batt.get(t)
            rows.append([_iso_local(t), e, src, i, bool(adj), tags, plug, b[0] if b else None, b[1] if b else None,
                         b[2] if b and b[2] else None])
            t += HH
        return rows

    def _axle_windows(self) -> list:
        """Axle Energy's export events found (saving sessions, not its import events): [(start, end)]."""
        return sorted((_parse_iso(r["start"]), _parse_iso(r["end"])) for r in self.saving_sessions
                      if str(r.get("supplier") or "").lower().startswith("axle") and not is_free(r))

    def _with_axle(self, rates: list) -> list:
        """The export rates [(start, end, p, adjusted)] with axle_bonus_p added in Axle Energy's export
        events (what Axle pays for exporting then: Automations › Automatic schedule › Axle export
        event bonus), so the planner sees what those half hours really earn."""
        wins = self._axle_windows()
        if not wins or not self.axle_bonus_p:
            return rates
        return [(a, b, round(p + self.axle_bonus_p, 2) if any(x < b and y > a for x, y in wins) else p, adj)
                for a, b, p, adj in rates]

    def _house_kw(self):
        """The house's average use (kW) in the half hour from t (local time), or None: no profile."""
        prof = self.house_profile
        if not prof or len(prof) != 48:
            return None
        return lambda t: prof[t.hour * 2 + t.minute // 30]

    def _replan_reasons(self, cur: dict, blocks: int, future: dict, known: dict, limit: list, how: dict,
                        highs: list, now: datetime.datetime) -> list:
        """What's changed since it last planned, in words, e.g. ["the export rates for Thu came out",
        "your house's load re-read (0.39 → 0.40 kW)"]. (2.139.2)"""
        if not cur:
            return ["it hadn't planned yet (just turned on, or the add-on started fresh)"]
        out = []
        if cur.get("v") != AUTO_PLAN_VERSION:
            out.append("the add-on was updated with new planning rules")
        if cur.get("key") is None:
            out.append(cur.get("replan_why") or "the schedule changed around it")
        elif cur.get("key") != self._schedule_key():
            out.append("the schedule changed (a slot, a skip or a charge)")
        if cur.get("blocks") != blocks:
            out.append(f"the half hours a day changed ({cur.get('blocks')} → {blocks})")
        kinds = {"e": "export", "i": "import"}
        new_days: dict = {}
        changed = {"e": 0, "i": 0}
        for (kind, at), price in future.items():
            if (kind, at) not in known:
                t = _parse_iso(at)
                if t is not None:
                    new_days.setdefault(kind, set()).add(t.astimezone(now.tzinfo).date())
            elif known[(kind, at)] != price:
                changed[kind] = changed.get(kind, 0) + 1
        for kind, days in sorted(new_days.items()):
            names = ", ".join(("today" if d == now.date() else "tomorrow" if d == now.date() + datetime.timedelta(days=1)
                               else d.strftime("%a")) for d in sorted(days))
            out.append(f"the {kinds.get(kind, kind)} rates for {names} came in")
        for kind, n in changed.items():
            if n:
                out.append(f"{n} of the {kinds.get(kind, kind)} rates changed")
        if cur.get("limit") != limit:
            out.append("the daily limit changed")
        for k, v in how.items():
            was = cur.get(k)
            if was == v:
                continue
            if k == "house" and was and v:
                avg = lambda prof: sum(prof) / len(prof) if prof else 0
                if was[0] != v[0]:
                    out.append(f"your house's load was re-read ({avg(was[0]):.2f} → {avg(v[0]):.2f} kW on average)")
                if was[1] != v[1]:
                    out.append(f"the battery size changed ({was[1]} → {v[1]} kWh)")
                if was[2] != v[2]:
                    out.append("how the house runs the battery down changed")
            elif k == "est":
                read = (self.future_status or {}).get("read_at")
                planned = _parse_iso(cur.get("planned_at"))
                fresh = isinstance(read, (int, float)) and planned is not None and read > planned.timestamp()
                out.append("the estimate for the rates not out yet changed"
                           + (" (new day-ahead wholesale prices read)" if fresh else " (a new day, or new wholesale prices)"))
            else:
                out.append({"mode": "the plan mode changed", "copies": "which days' rates are copied changed",
                            "ready": "Force schedule on supplier was turned " + ("on" if v else "off"),
                            "charge_cap": "the battery rates changed", "discharge_cap": "the battery rates changed",
                            "look_back": "how far it looks back changed", "house": "your house's load is used now" if v else
                            "your house's load isn't used now", "axle": "Axle Energy's events changed"}.get(k, f"{k} changed"))
        if [h for h in cur.get("highs") or [] if _parse_iso(h) and _parse_iso(h) + datetime.timedelta(minutes=30) > now] != highs:
            out.append("the high export times changed")
        return list(dict.fromkeys(out)) or ["it was asked to plan again"]

    def _house_key(self) -> Optional[list]:
        """What the house load adds to the plan, to plan again when it changes (to 0.05 kW: not on every
        small change in the average)."""
        if not self.house_profile:
            return None
        return [[round(x * 20) / 20 for x in self.house_profile], self.battery_kwh, bool(self.load_drain)]

    def _estimate(self, known_exp: list, now: datetime.datetime) -> tuple:
        """The export rates not out yet: from the day-ahead wholesale prices where there are some
        (fitted to the known ones), else a copy of the day before's. (estimate, fit or None, how many
        half hours came from the wholesale prices)."""
        from src import auto_schedule as planner
        until = self._estimate_until(now)
        est, fit, used = planner.estimate(known_exp, until, self._rates_seen), None, 0
        if self.wholesale:
            est, fit, used = planner.estimate_wholesale(known_exp, self.wholesale, until, self._rates_seen)
        # (in local time as it is then: tomorrow's an hour out, else, the day before the clocks change)
        return self._rates_local(est), fit, used

    def _estimate_until(self, now: datetime.datetime) -> datetime.datetime:
        """How far ahead the export rates are estimated while they aren't out: to the end of tomorrow
        (estimate_ahead False: not at all)."""
        if not self.estimate_ahead:
            return now
        return self._localize(datetime.datetime.combine(now.date() + datetime.timedelta(days=2), datetime.time()))

    def _rates_local(self, rates: list) -> list:
        return [(self._to_local(a), self._to_local(b), p, adj) for a, b, p, adj in rates]

    @staticmethod
    def _copies(info: Optional[dict]) -> bool:
        """Whether the export rates are Predbat's, which fills the days not published yet with a
        copy of the day before (such a day isn't used); a supplier's own next day rates are, even
        when they're the same as today's."""
        return any(str(e).startswith("predbat.") for e in (info or {}).get("export") or [])

    def set_export_rates(self, exp: list, info: Optional[dict] = None, high: int = 0) -> bool:
        """The export rates read (src/auto_schedule.py parse_rates), as the page shows them on the
        schedule (Automations › Automatic schedule › Show export rates): those known (not a
        Predbat copy of the day before, nor a day all at one price), from yesterday on. And the
        high export half hours (Automations › Automatic schedule › High export half hours a day):
        each day's `high` highest export rates (the limit's day, e.g. 12:00 to 12:00, else
        midnight to midnight; all of it, gone or to come), of those above the day's lowest (none on
        a day all at one price), marked on the schedule only: charging
        isn't kept out of them. Returns whether either changed."""
        from src import auto_schedule as planner
        now = self._now()
        lo = now - datetime.timedelta(days=1)
        known4 = planner.known_only(self._rates_local(exp), self._copies(info))
        est4 = self._estimate(known4, now)[0]
        est = {a for a, _, _, _ in est4}
        known = [(a, b, p) for a, b, p, _ in known4]
        both = known + [(a, b, p) for a, b, p, _ in est4]
        # ([start, end, p/kWh] and, for an estimate (tomorrow's not out yet: today's), True)
        rates = [[_iso_local(a), _iso_local(b), p] + ([True] if a in est else []) for a, b, p in both if b > lo]
        # (the rates seen are remembered for 2 days: by the morning, Home Assistant has only today's,
        # and the limit day from 12:00 yesterday has its afternoon in them)
        seen = {a: (a, b, p) for a, b, p in self._rates_seen if b > now - datetime.timedelta(days=2)}
        seen.update({a: (a, b, p) for a, b, p in known})
        self._rates_seen = sorted(seen.values())
        if self._rates_seen_saved() != self._rates_seen_was:
            self._save()  # (kept over a restart: the limit day from 12:00 yesterday needs its afternoon)
        fixed = _fixed(self.limit_reset) or "00:00"
        days: dict = {}
        for a, b, p in self._rates_seen + [x for x in both if x[0] in est]:  # (an estimate's highs too)
            days.setdefault(period_start(a, fixed, self._localize), []).append((a, b, p))
        high = max(0, min(int(high or 0), planner.MAX_BLOCKS))
        # (a day whose start isn't known, e.g. just after a restart in the morning, has gone partly
        # unseen: its highest can't be told, so none of it is marked)
        # Only half hours that pay more than the day's lowest (by more than planner.CHEAP_WITHIN_P) can
        # be high: a day all at one price has none, and fewer than `high` above the rest aren't made up
        # with ones at the day's usual price (e.g. a morning peak of 4 half hours with 6 asked for)
        picked = sorted(x for d, halves in days.items() if min(h[0] for h in halves) <= d
                        for x in sorted((h for h in halves if h[2] > min(y[2] for y in halves) + planner.CHEAP_WITHIN_P),
                                        key=lambda x: (-x[2], x[0]))[:high])
        highs = [[_iso_local(a), _iso_local(b), p] + ([True] if a in est else []) for a, b, p in picked if b > lo]
        if rates == self.export_rates and highs == self.high_rates:
            return False
        self.export_rates, self.high_rates = rates, highs
        return True

    def preview_auto_schedule(self, imp: list, exp: list, blocks: int, cap_min: Optional[int] = None,
                              provider: str = "your supplier", info: Optional[dict] = None, mode: str = "cheapest",
                              charge_cap: Optional[int] = None, discharge_cap: Optional[int] = None) -> bool:
        """While the automatic schedule is off: what it would do if it were turned on (its
        charging, the off-peak times, and which of your slots would give way), worked out on
        the schedule as it is and then put back, for the page (auto_preview). Worked out again
        when the rates, the schedule or the half hour change. Returns whether it changed."""
        if self.auto_plan is not None:
            changed = self.auto_preview is not None
            self.auto_preview, self._preview_key = None, None
            return changed
        now = self._now()
        key = repr((blocks, cap_min, self.limit_reset, self._schedule_key(), self.override_guards, mode, self.high_rates,
                    self.wholesale,
                    self._copies(info), self.ready_time, charge_cap, discharge_cap, self.look_back_h, self._house_key(),
                    self.axle_bonus_p, self._axle_windows(),
                    [(a.isoformat(), p) for a, b, p, _ in exp if b > now],
                    [(a.isoformat(), p, adj) for a, b, p, adj in imp if b > now],
                    now.replace(minute=now.minute // 30 * 30, second=0, microsecond=0).isoformat()))
        if key == self._preview_key:
            return False
        plain = (list, dict, set, tuple, str, int, float, bool, type(None))
        saved = {k: copy.deepcopy(v) for k, v in vars(self).items() if isinstance(v, plain)}
        self._previewing = True
        self._save = lambda *a, **k: None
        was = logger.disabled
        logger.disabled = True
        try:
            self.auto_plan = None
            self.sync_auto_schedule(imp, exp, blocks, cap_min, provider, info, mode, charge_cap, discharge_cap)
            p = self.auto_plan or {}
            preview = {k: p.get(k) for k in ("blocks", "charge", "offpeak", "notes", "rates_until", "info", "top_ups", "table", "mode",
                                              "fit", "limit", "charge_cap", "discharge_cap", "look_back", "house")}
            preview |= {"gave_way": p.get("gave_way") or [], "planned_at": _iso_local(now)}
        finally:
            logger.disabled = was
            for k in [k for k, v in vars(self).items() if isinstance(v, plain) and k not in saved]:
                delattr(self, k)
            for k, v in saved.items():
                setattr(self, k, v)
            self.__dict__.pop("_save", None)
            self.__dict__.pop("_previewing", None)
        self.auto_preview, self._preview_key = preview, key
        return True

    def _log_auto_plan(self, blocks: int, cap_min: Optional[int], provider: str, charge: list, res: dict,
                       notes: list, per, day_end, fixed) -> None:
        """The plan, as one block in the log: its charging, the off-peak
        times, its notes (your slots that gave way...) and each day's charging against the limit."""
        def runs(wins):
            out = []
            for a, b in sorted(wins):
                if out and out[-1][1] == a:
                    out[-1] = (out[-1][0], b)
                else:
                    out.append((a, b))
            return ", ".join(f"{a.strftime('%a %H:%M')}–{b.strftime('%H:%M')}" for a, b in out) or "none"

        def dur(m):
            return f"{m // 60}h{f' {m % 60:02d}m' if m % 60 else ''}"

        now = self._now()
        why = list(getattr(self, "_replan_why", None) or [])
        lines = [f"Automatic schedule planned ({blocks} half hours a day"
                 + {"before": ", before the high export times", "value": ", where it earns the most"}.get(
                     (self.auto_plan or {}).get("mode"), ", where exporting pays least")
                 + (f", {provider}'s limit {dur(cap_min)}" + (f" from {fixed}" if fixed else "") if cap_min else "") + "):",
                 f"  Charging: {runs(charge)}",
                 f"  High exports (marked): {runs((_parse_iso(h[0]), _parse_iso(h[1])) for h in self.high_rates if _parse_iso(h[1]) > now)}",
                 f"  Off-peak (import): {runs(res['offpeak'])}"]
        lines += [f"  Note: {n}" for n in notes]
        if why:
            lines.insert(1, "  Why now: " + "; ".join(why))
        days = sorted({per(a) for a, _ in res.get("known") or []} | {per(now)})
        plugged = self._as_if_on()[0]
        until = day_end(days[-1])
        clip = lambda wins: [(max(a, now), min(b, until)) for a, b in wins if b > now and a < until]
        lines.append(f"  Coming first (auto plug-in, Charge now, car plugged in, before a saving session): "
                     f"{runs(clip(self._as_if_on_sources(FIRST_SOURCES)))}")
        lines.append(f"  Plugged in from now: {runs(clip(plugged))}")
        totals = []
        for d in days:
            e = day_end(d)
            m = int(window_minutes(plugged, d, e))
            totals.append(f"{d.strftime('%a %H:%M')}–{e.strftime('%a %H:%M')}: {dur(m)}"
                          + (f" of {dur(cap_min)}" + (" (OVER)" if m > cap_min else "") if cap_min else ""))
        lines.append("  Plugged in per day: " + "; ".join(totals))
        logger.info("\n".join(lines))
        if self.on_activity is not None:
            try:
                today = [(a, b) for a, b in charge if a.date() == now.date()]
                later = [(a, b) for a, b in charge if a.date() != now.date()]
                plan_line = (f"{len(today)} block{'' if len(today) == 1 else 's'} still to come today"
                       + (f", {len(later)} after" if later else "") + ", where "
                       + {"before": "it's before the high export times", "value": "it earns the most"}.get(
                           (self.auto_plan or {}).get("mode"), "exporting pays least") + ".")
                because = (why[0][:1].upper() + why[0][1:] + "".join("; " + w for w in why[1:]) + ". ") if why else ""
                self.on_activity("Automatic schedule planned again" if why and not why[0].startswith("it hadn't") else
                                 "Automatic schedule planned", because + plan_line,
                                 [["Charging", runs(charge)]] + [["Note", n] for n in notes]
                                 + [["Plugged in per day", "; ".join(totals)]])
            except Exception:
                logger.debug("Activity: plan not noted", exc_info=True)

    def _auto_replace_yours(self, known: list, changes: dict, notes: list, yours: list = ()) -> None:
        """Your slots' time in `known` (the half hours still to come whose export rates are
        known) taken out: a slot all in it is skipped, one partly in it starts later or ends
        earlier (or unplugs for it and plugs back in after). Not the time of the charge before a
        saving session, nor a slot Charge now, auto plug-in or the car plugged in sensor joins
        (it ends with it), nor one going now before the next half hour. (One a saving session
        shortened to keep within the daily limit gives way like the rest. Nor one you un-skipped
        after it had skipped it: `yours`.)"""
        if not known:
            return
        now = self._now()
        start = now.date() - datetime.timedelta(days=1)
        # (the charge before each session, as it's covered: kept)
        known = minus(known, [(_parse_iso(w[0]), _parse_iso(w[1])) for w in
                              (self._pre_window(r) for r in self.saving_sessions) if w])
        stretches = self._stretches(start, self._horizon_days() + 3, self._active_entries(), self.skips)
        firsts = [t for t, e, skipped in self.timeline(start, self._horizon_days() + 3)
                  if not skipped and e.get("source") in (AUTO_SOURCE, CHARGE_NOW_SOURCE, CAR_PLUGGED_SOURCE)]

        def one_off(t, action, src):
            return validate_entry({"time": t.strftime("%H:%M"), "date": t.date().isoformat(), "action": action,
                                   **({"source": src} if src else {})})

        adds, trims, done = [], [], []
        for s in stretches:
            if s["end"] <= now or any(s["start"] <= t <= s["end"] for t in firsts):
                continue
            if {"entry_id": s["plug"]["id"], "date": s["start"].date().isoformat()} in yours or \
                    {"entry_id": s["unplug"]["id"], "date": s["end"].date().isoformat()} in yours:
                continue  # (you un-skipped it: yours to run)
            pieces = sorted(minus([(s["start"], s["end"])], known))
            if pieces == [(s["start"], s["end"])]:
                continue
            cut_start = not pieces or pieces[0][0] != s["start"]
            cut_end = not pieces or pieces[-1][1] != s["end"]
            if (cut_start and s["plug"].get("source") in AUTO_SOURCES) or (cut_end and s["unplug"].get("source") in AUTO_SOURCES):
                continue  # (not a charge's own end)
            label = f"{s['start'].strftime('%a %H:%M')}–{s['end'].strftime('%H:%M')}"
            if not pieces:
                trims += [{"entry_id": s["plug"]["id"], "date": s["start"].date().isoformat()},
                          {"entry_id": s["unplug"]["id"], "date": s["end"].date().isoformat()}]
                done.append(f"{label} skipped")
                continue
            if cut_start:
                trims.append({"entry_id": s["plug"]["id"], "date": s["start"].date().isoformat()})
                adds.append(self._same_id(one_off(pieces[0][0], "plug", s["plug"].get("source")), adds))
            if cut_end:
                trims.append({"entry_id": s["unplug"]["id"], "date": s["end"].date().isoformat()})
                adds.append(self._same_id(one_off(pieces[-1][1], "unplug", s["unplug"].get("source")), adds))
            # A plug-in inside the stretch (e.g. your 15:00 in a 13:00-17:00 run of slots) in the time
            # taken out is skipped too, or it'd plug back in with nothing to end it
            for t, e, skipped in self.timeline(start, self._horizon_days() + 3):
                if e["action"] == "plug" and not skipped and s["start"] < t < s["end"] \
                        and not any(x <= t < y for x, y in pieces):
                    trims.append({"entry_id": e["id"], "date": t.date().isoformat()})
            for (_, y), (x, _) in zip(pieces, pieces[1:]):  # (it unplugs for the time between, and back in after)
                adds += [one_off(y, "unplug", AUTO_SCHED_SOURCE), one_off(x, "plug", AUTO_SCHED_SOURCE)]
            done.append(f"{label} now " + ", ".join(f"{x.strftime('%H:%M')}–{y.strftime('%H:%M')}" for x, y in pieces))
        self.entries = self.entries + adds
        changes["added"] += [e["id"] for e in adds]
        claimed = self._claim_skips(trims, changes)
        changes["skips"] += [k for k in claimed if k not in changes["skips"]]
        # (what of yours gave way, apart from its blocks: kept while one of them is going)
        changes["gave"] = {"added": [e["id"] for e in adds], "skips": list(claimed)}
        if self.auto_plan is not None:
            self.auto_plan["gave_way"] = list(done)
        if done:
            notes.append("Your slots, where the export rates are known: " + "; ".join(done))

    def _as_if_on_sources(self, sources) -> list:
        """The plugged-in windows of the charges from `sources` alone: [(a, b)]."""
        now = self._now()
        ents = [e for e in without_fallbacks(self.entries) if e.get("source") in sources]
        return self.windows(ents, now, open_ended=True)

    _auto_ids: dict = {}

    def _same_id(self, e: dict, pending: list = ()) -> dict:
        """A time the automatic schedule puts in again (as it plans again) at the same date, time
        and action as one it took out: given that one's id (one nothing else has, or names in a skip)."""
        old = self._auto_ids.get((e.get("date"), e["time"], e["action"], e.get("source")))
        if old and not any(x["id"] == old for x in self.entries) and not any(x["id"] == old for x in pending) \
                and not any(k["entry_id"] == old for k in self.skips):
            e["id"] = old
        return e

    def _apply_auto(self, charge: list, changes: dict) -> None:
        """Put the automatic schedule's blocks in, as one-offs, for the time nothing has the
        car plugged in already, each joined to a slot it meets."""
        now = self._now()
        stretches = self._stretches(now.date() - datetime.timedelta(days=1), self._horizon_days() + 3,
                                    self._active_entries(), self.skips)

        def one_off(t, action, src=AUTO_SCHED_SOURCE):
            return validate_entry({"time": t.strftime("%H:%M"), "date": t.date().isoformat(), "action": action,
                                   **({"source": src} if src else {})})

        added, skips, ends = [], [], {}  # (ends: when each unplug's for)
        for x, y in minus(list(charge), [(s["start"], s["end"]) for s in stretches]):
            if (y - x).total_seconds() < 60:
                continue
            if (x.date(), x.time()) >= (y.date(), y.time()):
                continue  # (01:30 to 01:30 as the clocks go back: times can't say that, so it'd never be unplugged)
            before = next((s for s in stretches if s["end"] == x), None)
            after = next((s for s in stretches if s["start"] == y), None)
            if before is not None:
                skips.append({"entry_id": before["unplug"]["id"], "date": x.date().isoformat()})
            else:
                added.append(self._same_id(one_off(x, "plug"), added))
            if after is not None:
                # (its own end kept for if the schedule's turned off during it: your slot doesn't run then; a
                # charge does, so it carries on into that)
                skips.append({"entry_id": after["plug"]["id"], "date": y.date().isoformat()})
                if after["plug"].get("source") not in AUTO_SOURCES:
                    added.append(self._same_id(dict(one_off(y, "unplug"), only_off=True), added))
            elif not self._unplug_at(y):
                added.append(self._same_id(one_off(y, "unplug"), added))
            else:
                # It ends with an unplug of yours: its own is kept too, as a charge's is, used on
                # its own (the schedule off, the start-up check) where yours doesn't count, or the
                # block would run on to the next unplug of its own
                added.append(self._same_id(dict(one_off(y, "unplug"), only_off=True), added))
            if added and added[-1]["action"] == "unplug":
                ends[added[-1]["id"]] = y
        self.entries = self.entries + added
        changes["added"] += [e["id"] for e in added]
        changes["skips"] += [k for k in self._claim_skips(skips, changes) if k not in changes["skips"]]
        # An unplug that would run during a block (e.g. an "unplug at 09:30" time on its own), or
        # as it starts (e.g. a second slot ending where it joins on), is skipped while it runs
        inside = []
        for occ, e, skipped in self.timeline(now.date() - datetime.timedelta(days=1), self._horizon_days() + 3):
            # (not a block's own, an hour early as the clocks go back: 01:00 comes twice)
            if e["action"] == "unplug" and not skipped and any(a <= occ < b for a, b in charge) and ends.get(e["id"], occ) == occ:
                inside.append({"entry_id": e["id"], "date": occ.date().isoformat() if not e.get("date") else e["date"]})
        changes["skips"] += [k for k in self._claim_skips(inside, changes) if k not in changes["skips"]]

    def _auto_reset_splits(self, cap_min: int, changes: dict) -> None:
        """Its blocks (on their own, or joined to a slot) across the daily limit's reset time
        (e.g. Octopus's 12:00) are split there, as your slots are: it unplugs and plugs
        straight back in, so the supplier sees a charge either side, each with its own ready time."""
        now = self._now()
        ents = self._active_entries()
        mine = [(s["start"], s["end"]) for s in self._stretches(now.date() - datetime.timedelta(days=1),
                                                                 self._horizon_days() + 1, ents, self.skips)
                if AUTO_SCHED_SOURCE in (s["plug"].get("source"), s["unplug"].get("source"))]
        loc = self._localize
        splits = [e for e in self._reset_splits(ents, self.skips, cap_min, one_off=True)
                  if any(a < loc(datetime.datetime.combine(_parse_date(e["date"]),
                                                           datetime.time(*_parse_hhmm(e["time"])))) < b for a, b in mine)]
        splits = [dict(e, source=AUTO_SCHED_SOURCE) for e in splits]
        for i, e in enumerate(splits):
            splits[i] = self._same_id(e, splits[:i])
        if splits:
            self.entries = self.entries + splits
            changes["added"] += [e["id"] for e in splits]

    def auto_going(self, now: Optional[datetime.datetime] = None) -> Optional[datetime.datetime]:
        """The end of the automatic schedule's block (or time it moved) going now, if one is: it isn't
        planned again until then. None: none going."""
        now = now or self._now()
        cur = self.auto_plan or {}
        for a, b in (cur.get("charge") or []) + ((cur.get("changes") or {}).get("moved") or []):
            if _parse_iso(a) <= now < _parse_iso(b):
                return _parse_iso(b)
        return None

    def request_replan(self) -> Optional[datetime.datetime]:
        """Plan again now (Automations › Automatic schedule › Plan again), as if something had changed:
        the rates are read again too (src/__main__.py). Returns when it will, if one of its blocks is
        going (not changed under it: at its end), else None (straight away)."""
        if self.auto_plan is not None:
            self.auto_plan["key"] = None
            self.auto_plan["replan_why"] = "you asked it to plan again"
        self._preview_key = None
        self.replan_asked = True
        logger.info("Automatic schedule: plan again asked for on the page")
        return self.auto_going()

    def plan_table(self) -> dict:
        """For the page (Automatic schedule › Plan): the plan (or, while it's off, what it would do) half hour by half hour."""
        p = self.auto_plan if self.auto_plan is not None else (self.auto_preview or {})
        return {"on": self.auto_plan is not None, "rows": p.get("table") or [], "mode": p.get("mode"),
                "fit": p.get("fit"), "planned_at": p.get("planned_at"), "notes": p.get("notes") or [],
                "charge_cap": p.get("charge_cap"), "discharge_cap": p.get("discharge_cap"),
                "look_back": p.get("look_back"), "blocks": p.get("blocks"), "limit": p.get("limit"),
                "house": {"kw": self.load_status.get("kw"), "battery_kwh": self.battery_kwh, "drain": self.load_drain}
                if p.get("house") else None}

    def auto_snapshot(self) -> Optional[dict]:
        if not self.auto_plan:
            return None
        p = self.auto_plan
        return {k: p.get(k) for k in ("blocks", "charge", "offpeak", "notes", "planned_at", "rates_until", "info", "gave_way", "top_ups")} | {
            "added": list(p["changes"].get("added") or []), "until": self._auto_until()}

    def _auto_until(self) -> Optional[str]:
        """Up to when the automatic schedule has decided the schedule (for the page: drawn in
        its colour up to then): the end of the last limit day it's planned (its reset, e.g.
        12:00 tomorrow), or with a rolling limit or none, the end of the rates it planned on."""
        p = self.auto_plan or {}
        last = [_parse_iso(y) for _, y in p.get("charge") or []] + ([_parse_iso(p["known_until"])] if p.get("known_until") else [])
        last = [t for t in last if t]
        if not last:
            return None
        t = max(last) - datetime.timedelta(seconds=1)
        # (the reset it was planned with: just after a restart, your supplier's isn't known yet)
        reset = self.limit_reset if self.limit_reset is not None else (p.get("limit") or [None])[0]
        fixed = _fixed(reset)
        if fixed:
            return _iso_local(limit_end(period_start(t, fixed, self._localize), fixed, self._localize))
        return p.get("rates_until") or _iso_local(max(last))
