"""Saving sessions, free electricity sessions and the charge before a saving session.
Part of the Automation class (src/automation/__init__.py)."""
from __future__ import annotations

from src.automation.common import *  # noqa: F401,F403  (the shared helpers, constants and imports)


class SessionsMixin:
    # --- saving sessions ----------------------------------------------------------

    def sync_saving_sessions(self, sessions: Optional[list], block: bool, ready_times: Optional[list] = None,
                             cap_min: Optional[int] = None, provider: str = "your supplier",
                             plug_hours: Optional[float] = None, unread: tuple = (),
                             free_move: Optional[str] = None) -> bool:
        """The sessions read from the calendar ([{"start", "end", "summary"}];
        None: it couldn't be read, so nothing is forgotten). New ones are
        remembered, a cancelled one (gone from the calendar before it starts)
        has what it changed put back, and with `block` each is an off-peak
        time: a scheduled slot that runs into it is moved (see _move_for_session).
        With `plug_hours`, a charge for that long before each session is added
        to the schedule as soon as it's known (see _plan_precharge).
        Sessions with "kind": "free" are free electricity sessions: always off-peak
        times, with nothing added before them. `unread`: the kinds ("saving", "free")
        and sources (a supplier's name, e.g. "Axle Energy": its sensors unavailable) that
        couldn't be read this time: theirs aren't taken as cancelled. `free_move`: where a slot
        in a free electricity session goes, "before" it or "after" it (None: as it was);
        Axle Energy's import events are free electricity sessions, so it's theirs too.
        Returns whether anything changed (it's saved then)."""
        now = self._now()
        changed = False
        was_end, was_in = self._running_end(), self._in_now()
        new = None if sessions is None else {_sid(x): x for x in sessions}
        keep = []
        for r in self.saving_sessions:
            start, end = _parse_iso(r["start"]), _parse_iso(r["end"])
            if end < now - SAVING_KEEP:
                changed = True
                continue
            if new is not None and r["id"] not in new and start > now and kind_of(r) not in unread \
                    and r.get("supplier") not in unread:
                self._undo_session(r)
                self._undo_pre(r)
                logger.info("%s %s–%s is no longer in the calendar%s", session_name(r), start.strftime("%a %H:%M"),
                            end.strftime("%H:%M"), ": putting back what it changed" if r.get("notes") else "")
                changed = True
                continue
            keep.append(r)
        known = {r["id"] for r in keep}
        iso = lambda t: _iso_local(self._to_local(t))
        parts_of = lambda x: [{"start": iso(p["start"]), "end": iso(p["end"]), "summary": p["summary"],
                               **({"supplier": p["supplier"]} if p.get("supplier") else {})}
                              for p in x.get("parts") or []]
        for r in keep:  # (what it's made of can change while it's the same, e.g. a second source adds one)
            if new is not None and r["id"] in new and parts_of(new[r["id"]]) != (r.get("parts") or []):
                r["parts"] = parts_of(new[r["id"]])
                if not r["parts"]:
                    r.pop("parts")
                changed = True
            # (whose it is, for its colour on the page: known once it's read again)
            if new is not None and r["id"] in new and new[r["id"]].get("supplier") and \
                    r.get("supplier") != new[r["id"]]["supplier"]:
                r["supplier"] = new[r["id"]]["supplier"]
                changed = True
        for sid, x in (new or {}).items():
            if sid in known:
                continue
            # in local time (the add-on's TZ), as the rest of the schedule
            keep.append({"id": sid, "start": iso(x["start"]), "end": iso(x["end"]),
                         "summary": x.get("summary") or session_name(x),
                         **({"kind": "free"} if is_free(x) else {}),
                         **({"supplier": x["supplier"]} if x.get("supplier") else {}),
                         "changes": {"skips": [], "added": []}, "precharged": False, "notes": [],
                         **({"parts": parts_of(x)} if x.get("parts") else {})})
            logger.info("%s found: %s–%s", session_name(x), x["start"].astimezone().strftime("%a %d %b %H:%M"),
                        x["end"].astimezone().strftime("%H:%M"))
            changed = True
        keep.sort(key=lambda r: _parse_iso(r["start"]))
        cancelled = {r["id"] for r in self.saving_sessions} - {r["id"] for r in keep}
        self.saving_sessions = keep
        if cancelled:
            self._rejoin_charges()  # (one that had joined what it changed)
        if bool(block) != self.saving_block:
            self.saving_block = bool(block)
            changed = True
        for attr, value, name in (("free_move", free_move, "Free electricity sessions"),):
            if value in FREE_MOVES and value != getattr(self, attr):
                # (the slots the sessions it's for still to come moved, moved again the other way)
                was = [r for r in keep if self._free_mode(r) is not None]
                before = {r["id"]: self._free_mode(r) for r in was}
                setattr(self, attr, value)
                for r in keep:
                    if before.get(r["id"]) is not None and self._free_mode(r) != before[r["id"]] \
                            and _parse_iso(r["end"]) > now and (r["changes"]["skips"] or r["changes"]["added"]):
                        self._undo_session(r)
                logger.info("%s: slots in them now move %s them", name, value)
                changed = True
        for r in keep:
            # A slot of yours it moved was changed or deleted since: moved again from what it is now, or
            # that day would keep the old slot's times
            if r.get("of") and r["of"] != self._moved_from(r, r["of"]) and self._all_to_come(r):
                logger.info("%s %s: a slot moved for it was changed, so it's worked out again", session_name(r),
                            _parse_iso(r["start"]).strftime("%a %H:%M"))
                self._undo_session(r)
                if not (r.get("pre") or {}).get("deleted"):
                    self._undo_pre(r)
                changed = True
        # (kept for the automatic schedule, which puts them in again under its own plan)
        self._saving_args = (ready_times, cap_min, provider, plug_hours)
        changed, noted = self._apply_sessions(ready_times, cap_min, provider, plug_hours) or changed, False
        for r in keep:
            of = self._moved_from(r)
            if r.get("of", {}) != of:
                r["of"], noted = of, True
        if changed:
            self._auto_mend(was_end)
            self._note_started(was_in, yours=False)
        if changed and self.auto_plan:
            self.auto_plan["key"] = None  # (planned again around them, they come first)
            self.auto_plan["replan_why"] = "a saving session (or the charge before one) changed"
        if changed or noted:
            self._save()
        return changed

    def _apply_sessions(self, ready_times: Optional[list], cap_min: Optional[int], provider: str,
                        plug_hours: Optional[float]) -> bool:
        """What each saving session changes in the schedule: the slots that run into it moved
        (with it an off-peak time) and the charge before it. Returns whether anything changed."""
        now = self._now()
        keep, block, changed = self.saving_sessions, self.saving_block, False
        moved = False
        movers = []  # the sessions that moved a slot this time
        for r in keep:
            if not (block or is_free(r)):
                if r["changes"]["skips"] or r["changes"]["added"]:
                    self._undo_session(r)
                    self._undo_pre(r)  # (it may have used the session's unplug: redone below)
                    logger.info("Saving sessions aren't off-peak times now: the slots moved for %s are put back",
                                _parse_iso(r["start"]).strftime("%a %H:%M"))
                    changed = True
                continue
            if _parse_iso(r["end"]) > now and self._move_for_session(r, ready_times):
                moved = changed = True
                movers.append(r)
        if moved and cap_min and self.ready_time and not self.override_guards:
            # a moved slot that's now across the daily limit's reset time is split there, as for Charge now
            splits = self._reset_splits(self._active_entries(), self.skips, cap_min, one_off=True)
            if splits:
                self.entries = self.entries + splits
                for e in splits:
                    # (the session nearest the split, of those that moved a slot: put back with it)
                    at = next(self._occurrences(e, _parse_date(e["date"]), 1))
                    owner = min(movers or keep, key=lambda r: abs((_parse_iso(r["start"]) - at).total_seconds()))
                    owner["changes"]["added"].append(e["id"])
            worst = self._longest_day(self._active_entries(), self.skips)
            if worst and worst[0] > cap_min:
                logger.warning("Saving session: with the slots moved, the schedule plugs in for %dh %02dm in %s, "
                               "over %s's %s hours", worst[0] // 60, worst[0] % 60,
                               limit_day_text(worst[1], self.limit_reset), provider, _hours(cap_min))
        # The charge before each session still to come (taken out again if it's
        # turned off, or redone if its hours change)
        for r in keep:
            if _parse_iso(r["start"]) <= now or is_free(r):  # (nothing before a free electricity session)
                continue
            pre = r.get("pre")
            if pre is not None and pre.get("hours") != plug_hours:
                self._undo_pre(r)
                changed = True
            if plug_hours and r.get("pre") is None and not r.get("precharged"):
                self._plan_precharge(r, float(plug_hours), cap_min if self.ready_time and not self.override_guards
                                     else None, provider)
                changed = True
        return changed

    def clear_saving_sessions(self) -> bool:
        """Saving sessions turned off: put back everything they changed and forget them."""
        if not self.saving_sessions and not self.saving_block:
            return False
        was_end, was_in, just_over = self._running_end(), self._in_now(), self._just_over()
        for r in self.saving_sessions:
            self._undo_session(r)
            self._undo_pre(r)
        self.saving_sessions, self.saving_block = [], False
        self._rejoin_charges()  # (one that had joined a slot moved for a session, or the charge before it)
        self._auto_mend(was_end)
        self._note_started(was_in, yours=False)  # (its charge before one going now ended: unplugged)
        if just_over and self._in_now() is None:
            self.ended_now = True  # (one that's just ended: its unplug, gone with it, may not have run yet)
        self._save()
        logger.info("Saving sessions off: anything they changed in the schedule is put back")
        return True

    # A skip can be needed by more than one thing (a saving session, the charge before it, the
    # automatic schedule, a charge that trimmed a slot): each lists it as its own, and taking
    # one out leaves a skip another still needs. A skip you made yourself isn't listed by them.
    def _skip_owners(self, mine) -> set:
        owners = [(self.auto_plan or {}).get("changes") or {}]
        for r in self.saving_sessions:
            owners += [r.get("changes") or {}, (r.get("pre") or {}).get("changes") or {}]
        owners += [e["trims"] for e in self.entries if e.get("trims")]
        return {(k["entry_id"], k["date"]) for ch in owners if ch is not mine for k in ch.get("skips") or []}

    def _claim_skips(self, keys: list, mine) -> list:
        """Skips something (its changes: `mine`) needs: in if they're not, and the ones it then
        owns returned (not one you'd made yourself, which stays when it's undone)."""
        others, out = self._skip_owners(mine), []
        for k in keys:
            if k not in self.skips:
                self.skips = self.skips + [k]
                out.append(k)
            elif (k["entry_id"], k["date"]) in others and k not in out:
                out.append(k)
        return out

    def _rejoin_charges(self) -> None:
        """Something a charge may have been joined to was taken out (another charge, the automatic
        schedule's block): each charge's own unplug, kept for the schedule off while joined, ends
        it again, and it joins what's still there to join (e.g. your slot), or it'd run on."""
        now = self._now()
        for e in self.entries:
            # (one that's been: see _settle_past_ends)
            if e.get("only_off") and e.get("source") in FIRST_SOURCES and \
                    (self._skip_time({"entry_id": e["id"], "date": e.get("date")}) or now) >= now:
                e.pop("only_off")
        self._settle_past_ends()
        self._release_joins()
        if self.schedule_enabled:
            self._join_charges()
        self._drop_stray_splits()

    def _charges_on_their_own(self) -> None:
        """The schedule was just turned off: a charge's own unplug that a saving session had skipped (it moved one of
        your slots to meet the charge, so that slot's unplug ended it) ends the charge again, as your slots don't
        run now. (Kept as the charge's own: left out if the schedule's turned on again.)"""
        now = self._now()
        for r in self.saving_sessions:
            ch = r.get("changes") or {}
            added = set(ch.get("added") or [])
            for k in list(ch.get("skips") or []):
                e = next((x for x in self.entries if x["id"] == k["entry_id"]), None)
                t = self._skip_time(k)
                if e is None or e["action"] != "unplug" or e.get("source") not in FIRST_SOURCES or t is None or t <= now:
                    continue
                on = next((x for x in self._stretches(t.date() - datetime.timedelta(days=1), 4, self._active_entries(), self.skips)
                           if x["start"] < t < x["end"]), None)
                last = next((x for x in reversed(self.timeline(t.date() - datetime.timedelta(days=1), 3)) if x[0] < t and not x[2]), None)
                if (on and on["unplug"]["id"] not in added) or (on is None and last and last[1]["action"] == "plug"):
                    self._release_skips([k], ch)
                    ch["skips"] = [x for x in ch["skips"] if x != k]
                    e["only_off"] = True

    def _drop_stray_splits(self) -> bool:
        """A one-off unplug and plug-in put in where a charge ran across the daily limit's reset, left over once
        it no longer does (what it had joined was taken out): nothing's plugged in as it comes, and the plug-in
        would have nothing to end it. Taken out. Returns whether there were any."""
        now, at = self._now(), {}
        for e in self.entries:
            if e.get("date"):
                at.setdefault((e["date"], e["time"], e.get("source")), []).append(e)
        pairs = [es for es in at.values() if {e["action"] for e in es} == {"plug", "unplug"}
                 and es[0]["time"] == _fixed(self.limit_reset)]
        pairs = [(self._skip_time({"entry_id": es[0]["id"], "date": es[0]["date"]}), es) for es in pairs]
        pairs = [(t, es) for t, es in pairs if t is not None and t > now]
        if not pairs:
            return False
        ends = {b for _, b in self.windows(None, now)}
        ids = {e["id"] for t, es in pairs if t not in ends for e in es}
        if ids:
            self._remove_entries(ids)
        return bool(ids)

    def _release_joins(self) -> None:
        """Unplugs of your slots still to come that a charge skipped to join them, and that the car would now be
        plugged in straight through: put back (_join_charges, next, skips them again if it still joins them)."""
        now = self._now()
        yours = {e["id"] for e in self.entries if e["action"] == "unplug" and not e.get("source")}
        wins = None
        for e in self.entries:
            tr = e.get("trims")
            if not tr or e.get("source") not in FIRST_SOURCES:
                continue
            keys = [(k, self._skip_time(k)) for k in tr.get("skips") or [] if k["entry_id"] in yours]
            keys = [(k, t) for k, t in keys if t is not None and t > now]
            if keys:
                # (not one that comes during the charge itself, to its own unplug: it'd be cut short)
                began = self._skip_time({"entry_id": e["id"], "date": e.get("date")})
                own = min((t for t in (self._skip_time({"entry_id": x["id"], "date": x["date"]}) for x in self.entries
                                       if x["action"] == "unplug" and x.get("source") == e["source"] and x.get("date")
                                       and {"entry_id": x["id"], "date": x["date"]} not in self.skips)
                           if t is not None and began is not None and t > began), default=None)
                keys = [(k, t) for k, t in keys if own is None or t >= own]
            if not keys:
                continue
            wins = wins or self.windows(None, now)
            back = [k for k, t in keys if any(a < t < b for a, b in wins)]
            if back:
                self._release_skips(back, tr)
                tr["skips"] = [k for k in tr["skips"] if k not in back]

    def _join_skips(self) -> set:
        """The skips made by charges (and the charge before a saving session) to join or trim something."""
        owners = [e["trims"] for e in self.entries if e.get("trims")]
        owners += [(r.get("pre") or {}).get("changes") or {} for r in self.saving_sessions]
        return {(k["entry_id"], k["date"]) for ch in owners for k in ch.get("skips") or []}

    def _settle_past_ends(self) -> None:
        """A charge's own unplug that's been, left out as the charge had joined something that ran on: what
        ended it instead may since have gone (your slot edited, the automatic schedule turned off), and
        the charge would look as if it's still going. Then it ended at its own unplug."""
        now = self._now()
        gone = [(t, e) for t, e in ((self._skip_time({"entry_id": e["id"], "date": e.get("date")}), e) for e in self.entries
                                    if e.get("only_off") and e.get("source") in AUTO_SOURCES and e.get("date"))
                if t is not None and t <= now]
        if not gone:
            return
        joins = self._join_skips()
        skips = [k for k in self.skips if (k["entry_id"], k["date"]) not in joins]
        kept = without_fallbacks(self.entries)
        for t, e in gone:
            # (what had the car plugged in then besides it: your slots, and each other kind of charge or block)
            others = [x for source in {x.get("source") for x in kept} - {e["source"]}
                      for x in self._stretches(t.date() - datetime.timedelta(days=1), 4, [y for y in kept if y.get("source") == source], skips)]
            if not any(x["start"] <= t < x["end"] and x["end"] - x["start"] <= MEND_OVER for x in others):
                e.pop("only_off")

    def _remove_entries(self, ids: set) -> None:
        """Take the add-on's own entries out (e.g. the automatic schedule's blocks when it plans
        again), and with each what it changed (its trims: e.g. the unplug of a slot it was joined
        to), as when you delete a charge: or that slot would be left with nothing to end it."""
        gone = [e for e in self.entries if e["id"] in ids]
        self.entries = [e for e in self.entries if e["id"] not in ids]
        for e in gone:
            tr = e.get("trims")
            if tr:
                added = set(tr.get("added") or [])
                self.entries = [x for x in self.entries if x["id"] not in added]
                self._release_skips(tr.get("skips") or [], tr)

    def _running_end(self) -> Optional[datetime.datetime]:
        """The end of the plugged-in stretch going now, as the schedule has it (None: none)."""
        now = self._now()
        return next((b for a, b in self.windows(None, now) if a <= now < b), None)

    def _auto_mend(self, was: Optional[datetime.datetime]) -> None:
        """Taking something out never makes the charge going now run longer. The automatic
        schedule's block that's going, joined on to what came straight after it (e.g. the charge
        before a saving session), had no unplug of its own: that ended it. With that taken out
        (saving sessions turned off, a session cancelled, its charge before deleted) nothing would
        end the block, and it'd run on to the next unplug, hours later, through the session; and
        it isn't planned again while it's going. `was`: where the stretch going now ended before;
        if it now runs past that, it gets an unplug of its own at the block's planned end (or at
        `was`, if that's sooner), as its own change."""
        cur = self.auto_plan or {}
        if not cur or was is None:  # (with the schedule off too: its blocks run all the same)
            return
        now = self._now()
        end = self._running_end()
        if end is None or end <= was:
            return
        wins = [(a, b) for a, b in ((_parse_iso(x), _parse_iso(y)) for x, y in cur.get("charge") or []) if a and b]
        going = next(((a, b) for a, b in wins if a <= now < b), None)
        if going is None:
            return
        at = min(going[1], was)
        e = self._same_id(validate_entry({"time": at.strftime("%H:%M"), "date": at.date().isoformat(),
                                          "action": "unplug", "source": AUTO_SCHED_SOURCE}), [])
        self.entries = self.entries + [e]
        cur.setdefault("changes", {"added": [], "skips": []}).setdefault("added", []).append(e["id"])
        logger.info("Automatic schedule: its charge going now ends at %s, as planned (what it was joined "
                    "on to was taken out, which left it running to %s)", at.strftime("%H:%M"), end.strftime("%a %H:%M"))

    def _release_skips(self, keys: list, mine) -> None:
        """Its skips taken out, but not one something else still needs."""
        others = self._skip_owners(mine)
        self.skips = [k for k in self.skips if k not in keys or (k["entry_id"], k["date"]) in others]

    def _moved_from(self, r: dict, was: Optional[dict] = None) -> dict:
        """Your weekly slots' times session `r` (and the charge before it) skipped, as they are now:
        {"id date": "HH:MM", "" if it isn't on that day now}. `was`: those it had, as they are now."""
        by = {e["id"]: e for e in self.entries}
        keys = list(was) if was is not None else sorted(
            k["entry_id"] + " " + k["date"] for ch in (r.get("changes"), (r.get("pre") or {}).get("changes"))
            for k in (ch or {}).get("skips") or [] if not (by.get(k["entry_id"]) or {}).get("date"))
        out = {}
        for key in keys:
            eid, _, day = key.rpartition(" ")
            e = by.get(eid)
            on = e and (e.get("date") or next(self._occurrences(e, _parse_date(day), 1), None))
            out[key] = e["time"] if on else ""
        return out

    def _all_to_come(self, r: dict) -> bool:
        """Has nothing of session `r`'s (its moved slots, the charge before it) started yet?"""
        now = self._now()
        ids = {i for ch in (r.get("changes"), (r.get("pre") or {}).get("changes")) for i in (ch or {}).get("added") or []}
        times = [self._skip_time({"entry_id": e["id"], "date": e["date"]}) for e in self.entries if e["id"] in ids and e.get("date")]
        return _parse_iso(r["start"]) > now and all(t is None or t > now for t in times)

    def _undo_session(self, r: dict) -> None:
        added = set(r["changes"].get("added") or [])
        skips = r["changes"].get("skips") or []
        if added or skips:
            self._remove_entries(added)
            self._release_skips(skips, r["changes"])
        r["changes"] = {"skips": [], "added": []}
        r["notes"] = [n for n in r.get("notes") or [] if n.startswith("charge")]

    @staticmethod
    def _place(start: datetime.datetime, length: datetime.timedelta, cuts: list) -> list:
        """`length` of plugged-in time from `start`, around the `cuts`: [(a, b)]."""
        out, t, left = [], start, length
        cuts = sorted(cuts)
        for _ in range(50):
            if left <= datetime.timedelta(0):
                break
            inside = next((cb for ca, cb in cuts if ca <= t < cb), None)
            if inside is not None:
                t = inside
                continue
            nxt = min((ca for ca, _ in cuts if ca > t), default=None)
            y = t + left if nxt is None or t + left <= nxt else nxt
            out.append((t, y))
            left -= y - t
            t = y
        return out

    @staticmethod
    def _place_back(end: datetime.datetime, length: datetime.timedelta, cuts: list,
                    not_before: datetime.datetime) -> list:
        """`length` of plugged-in time ending at `end`, filled backwards around
        the `cuts` and not before `not_before`: [(a, b)] in time order (shorter
        if it runs into `not_before`)."""
        out, t, left = [], end, length
        cuts = sorted(cuts)
        for _ in range(50):
            if left <= datetime.timedelta(0) or t <= not_before:
                break
            inside = next((ca for ca, cb in cuts if ca < t <= cb), None)
            if inside is not None:
                t = inside
                continue
            prev = max((cb for _, cb in cuts if cb < t), default=None)
            x = max(t - left, not_before, prev if prev is not None else t - left)
            out.append((x, t))
            left -= t - x
            t = x
        return out[::-1]

    def _move_for_session(self, r: dict, ready_times: Optional[list]) -> bool:
        """Move the scheduled slots that run into saving session `r`: a slot
        keeps its end (its ready time) and its length, and is not plugged in
        during the session, so it starts that much earlier (e.g. 15:30–21:30
        with an 18:00–19:00 session: 14:30–18:00 and 19:00–21:30), around any
        other off-peak time. If that start would be in the past, it starts at
        the next half hour instead (if that's before its own start) and ends
        that much later (found at 14:40: 15:00–18:00, 19:00–22:00; found at
        15:10, its start kept: 15:30–18:00, 19:00–22:30),
        unplugging at a ready time your supplier accepts (with Force schedule
        on). A slot already running unplugs at the session (or now) and carries
        on after it the same way. Recorded in r["changes"], so it can be put back."""
        sa, sb = _parse_iso(r["start"]), _parse_iso(r["end"])
        moved = False
        for _ in range(10):
            now = self._now().replace(second=0, microsecond=0)
            soon = now + datetime.timedelta(minutes=1)
            cut_from = max(sa, soon)
            if cut_from >= sb:
                break
            active = self._active_entries()
            start_day = now.date() - datetime.timedelta(days=1)
            stretches = self._stretches(start_day, self._horizon_days() + 2, active, self.skips)
            hit = next((s for s in stretches if s["end"] > cut_from and s["start"] < sb), None)
            if hit is None:
                break
            src = hit["plug"].get("source")
            if src is None and hit["unplug"].get("source") in (AUTO_SOURCE, CHARGE_NOW_SOURCE, CAR_PLUGGED_SOURCE):
                # (a slot of yours a charge joined and ends: what's moved is the charge's, so it runs, and
                # ends, with the schedule turned off too)
                src = hit["unplug"]["source"]

            def one_off(t, action):
                return validate_entry({"time": t.strftime("%H:%M"), "date": t.date().isoformat(),
                                       "action": action, **({"source": src} if src else {})})

            def key(entry, t):
                return {"entry_id": entry["id"], "date": t.date().isoformat()}

            cuts = self.block_windows(hit["start"].date() - datetime.timedelta(days=1), 4)
            added, skips = [], []
            running = hit["start"] <= now
            stopped_at = None  # (ending later: cut short at an off-peak time)
            c = max(cut_from, hit["start"])
            needed = hit["end"] - (c if running else hit["start"])
            if running:
                # plugged in already: until the session (or now), then what's left of it after
                added.append(one_off(c, "unplug"))
            else:
                skips.append(key(hit["plug"], hit["start"]))
            skips.append(key(hit["unplug"], hit["end"]))
            # Keep its end, starting earlier; if that would start in the past (or
            # it's running), keep its start and carry on after its end instead
            # (a free electricity session with "after": it keeps its start and carries on after instead)
            mode = self._free_mode(r)
            move_after = mode == "after"
            banked = mode == "bank"
            # The automatic schedule's own charging isn't moved: the session's time is just taken
            # out of it, and it plans again around the session, choosing where the time goes by
            # the rates (moved, it would go to the hour before, often one it marked high export)
            replanned = src == AUTO_SCHED_SOURCE and not banked
            if banked or replanned:
                # (the session's time taken out of it, nothing moved: it charges in the session anyway)
                segs = [(x, y) for x, y in minus([(c if running else hit["start"], hit["end"])], [(sa, sb)]) if y > x]
                later_end = False
            else:
                segs = [] if running or move_after else self._place_back(hit["end"], needed, cuts, soon)
                later_end = sum((y - x for x, y in segs), datetime.timedelta(0)) < needed
            if later_end:
                # as soon as it can: the next half hour (or its own start, if sooner); "after": its start
                first = c if running else max(hit["start"], soon) if move_after else \
                    max(min(hit["start"], _next_half_hour(soon)), soon)
                segs = self._place(first, needed, cuts)
                # ... but not past an off-peak time: the car can charge then anyway, so
                # what's left isn't carried on after it (e.g. to 05:30 the next morning)
                peak = [a for a, b in self.block_windows(hit["start"].date() - datetime.timedelta(days=1), 4,
                                                         sessions=False) if a >= first]
                stop = min(peak) if peak else None
                if stop is not None and any(y > stop for x, y in segs):
                    segs = [(x, min(y, stop)) for x, y in segs if x < stop]
                    stopped_at = stop
                if segs and self.ready_time and ready_times:
                    ready = self.first_ready_at(segs[-1][1], ready_times)
                    if ready is not None and ready > segs[-1][1] and (stop is None or ready <= stop):
                        segs[-1] = (segs[-1][0], ready)
            # A slot it now meets or runs into joins it: the one before (plugged in
            # from its start) or, ending later, the one after (until its end)
            earlier = None if later_end else next(
                (s for s in stretches if s is not hit and segs and s["end"] >= segs[0][0]
                 and s["start"] < segs[0][0] and s["end"] <= hit["start"]), None)
            after = None if not later_end or not segs else next(
                (s for s in stretches if s is not hit and s["start"] >= hit["end"]
                 and s["start"] <= segs[-1][1]), None)
            for n, (x, y) in enumerate(segs):
                if not (n == 0 and earlier is not None):
                    added.append(one_off(x, "plug"))
                if not (n == len(segs) - 1 and after is not None and after["end"] > y):
                    added.append(one_off(y, "unplug"))
            if earlier is not None:
                skips.append(key(earlier["unplug"], earlier["end"]))
            if after is not None:
                skips.append(key(after["plug"], after["start"]))
                if after["end"] <= segs[-1][1]:
                    skips.append(key(after["unplug"], after["end"]))
            self.entries = self.entries + added
            r["changes"]["added"] += [e["id"] for e in added]
            r["changes"]["skips"] += [k for k in self._claim_skips(skips, r["changes"]) if k not in r["changes"]["skips"]]
            # The time it's moved to, outside the slot's own (for the page: shown in purple)
            r["changes"]["parts"] = (r["changes"].get("parts") or []) + [
                [_iso_local(x), _iso_local(y)] for x, y in minus(segs, [(hit["start"], hit["end"])]) if y > x]
            parts = ([(hit["start"], c)] if running else []) + segs
            if parts and parts[0][1] == (parts[1][0] if len(parts) > 1 else None):
                parts = [(parts[0][0], parts[1][1])] + parts[2:]
            if earlier is not None and parts:
                parts[0] = (earlier["start"], parts[0][1])
            if after is not None and parts and after["end"] > parts[-1][1]:
                parts[-1] = (parts[-1][0], after["end"])
            span = ", ".join(f"{x.strftime('%H:%M')}–{y.strftime('%H:%M')}" for x, y in parts)
            note = (f"the {hit['start'].strftime('%H:%M')}–{hit['end'].strftime('%H:%M')} slot is now {span}"
                    + (" (the session's time banked: it charges in the session anyway)" if banked else "")
                    + (" (the automatic schedule plans the rest again around it)" if replanned else "")
                    + (" (joined with the slot before)" if earlier is not None else "")
                    + (" (joined with the next slot)" if after is not None else "")
                    + ((" (ends later: it had begun)" if running else
                        " (keeps its start and ends later, after the session)" if move_after else
                        " (starts at the next half hour and ends later: starting earlier would be in the past)"
                        if segs and segs[0][0] < hit["start"] else
                        " (ends later: starting earlier would be in the past)")
                       if later_end else "")
                    + (f" (the rest isn't carried on past the off-peak time at {stopped_at.strftime('%H:%M')})"
                       if stopped_at is not None else ""))
            r["notes"] = (r.get("notes") or []) + [note]
            logger.info("%s %s–%s: %s", session_name(r), sa.strftime("%a %H:%M"), sb.strftime("%H:%M"), note)
            moved = True
        return moved

    def _unplug_at(self, t: datetime.datetime) -> bool:
        """Whether the schedule (as it runs) unplugs at `t`."""
        return any(occ == t and e["action"] == "unplug" and not skipped
                   for occ, e, skipped in self.timeline(t.date(), 1))

    def _undo_pre(self, r: dict) -> None:
        pre = r.pop("pre", None)
        if pre:
            self._remove_entries(set(pre["changes"].get("added") or []))
            self._release_skips(pre["changes"].get("skips") or [], pre["changes"])
        r["notes"] = [n for n in r.get("notes") or [] if not n.startswith("charge before")]

    def _plan_precharge(self, r: dict, hours: float, cap_min: Optional[int], provider: str) -> None:
        """Plug in for `hours` before session `r`, as one-offs: only for the
        time the schedule doesn't already have the car plugged in (joining a
        slot it meets), not in an off-peak time, not in the past. If that
        takes a day over the daily limit (`cap_min`), the next slot after the
        session starts later by that much, as for a car plugged in. Recorded in
        r["pre"], so it can be taken out again."""
        sa = _parse_iso(r["start"])
        now = self._now().replace(second=0, microsecond=0)
        soon = now + datetime.timedelta(minutes=1)
        r["pre"] = pre = {"hours": hours, "changes": {"skips": [], "added": []}}
        start = max(self._to_local(sa - datetime.timedelta(minutes=int(round(hours * 60)))), soon)

        def note(text):
            r["notes"] = [n for n in r.get("notes") or [] if not n.startswith("charge before")] + [
                "charge before it: " + text]
            logger.info("Saving session %s: charge before it: %s", sa.strftime("%a %H:%M"), text)

        if (sa - start).total_seconds() < MIN_PRECHARGE_MIN * 60:
            note("too close to the session")
            return
        active = self._active_entries()
        stretches = self._stretches(now.date() - datetime.timedelta(days=1), self._horizon_days() + 2, active, self.skips)
        plugged = [(s["start"], s["end"]) for s in stretches]
        cuts = self.block_windows(start.date() - datetime.timedelta(days=1), 4)
        gaps = minus([(start, sa)], plugged + cuts)
        gaps = [(x, y) for x, y in gaps if (y - x).total_seconds() >= 60]
        if not gaps:
            note(f"the schedule already has the car plugged in from {start.strftime('%H:%M')}")
            return

        def one_off(t, action, src=SAVING_SOURCE):
            return validate_entry({"time": t.strftime("%H:%M"), "date": t.date().isoformat(), "action": action,
                                   **({"source": src} if src else {})})

        def key(entry, t):
            return {"entry_id": entry["id"], "date": t.date().isoformat()}

        added, skips, joined = [], [], []
        for x, y in gaps:
            before = next((s for s in stretches if s["end"] == x), None)
            after = next((s for s in stretches if s["start"] == y), None)
            if before is not None:
                skips.append(key(before["unplug"], x))
                joined.append(before)
            else:
                added.append(one_off(x, "plug"))
            if after is not None:
                skips.append(key(after["plug"], y))
                joined.append(after)
            # (its own end kept too where one of yours ends it: used if the schedule's turned off during it)
            # (not where it carries on into another charge, which runs with the schedule off too)
            if after is None or after["plug"].get("source") not in AUTO_SOURCES:
                added.append(one_off(y, "unplug") if after is None and not self._unplug_at(y) else
                             dict(one_off(y, "unplug"), only_off=True))
        # An unplug that would run during it (e.g. a slot's whose plug-in is skipped) is skipped too,
        # or it'd stop the charge part way: claimed even if something else (the automatic schedule)
        # skips it already, so it stays skipped when that's planned again
        for occ, e, skipped in self.timeline(start.date() - datetime.timedelta(days=1), 3):
            if e["action"] == "unplug" and any(x < occ < y for x, y in gaps):
                skips.append(key(e, occ) if not e.get("date") else {"entry_id": e["id"], "date": e["date"]})
        self.entries = self.entries + added
        pre["changes"]["added"] += [e["id"] for e in added]
        pre["changes"]["skips"] += [k for k in self._claim_skips(skips, pre["changes"]) if k not in pre["changes"]["skips"]]
        span = ", ".join(f"{x.strftime('%H:%M')}–{y.strftime('%H:%M')}" for x, y in gaps)
        text = span + (" (joined with the slot it meets)" if joined else "")
        if cap_min and _fixed(self.limit_reset):
            fixed_day = self._precharge_fixed_day(r, pre, gaps, cap_min, provider, soon, one_off, key)
            if fixed_day is None:
                return  # (not added: noted)
            text += fixed_day
        elif cap_min:
            # Over the daily limit: the next slot after the session starts later. Counted as the
            # schedule runs with it on, also while it's off (your slots too), and the next slot
            # can be yours, so it fits when the schedule's turned back on (as for a car plugged in)
            wins, now_st = self._as_if_on()
            worst = longest_day(wins, now - datetime.timedelta(days=1),
                                now + datetime.timedelta(days=self._horizon_days() - 1), self.limit_reset, self._localize)
            if worst and worst[0] > cap_min:
                over = int(math.ceil((worst[0] - cap_min) / 30)) * 30
                nxt = next((s for s in now_st if s["start"] >= _parse_iso(r["end"])), None)
                if nxt is not None:
                    k_plug = key(nxt["plug"], nxt["start"])
                    new_start = nxt["start"] + datetime.timedelta(minutes=over)
                    trims = [k_plug]
                    extra = []
                    if new_start < nxt["end"]:
                        extra.append(one_off(new_start, "plug", nxt["plug"].get("source")))
                        text += (f"; the {nxt['start'].strftime('%H:%M')}–{nxt['end'].strftime('%H:%M')} slot now "
                                 f"starts at {new_start.strftime('%H:%M')} ({provider}'s daily limit)")
                    else:
                        trims.append(key(nxt["unplug"], nxt["end"]))
                        text += (f"; the {nxt['start'].strftime('%H:%M')}–{nxt['end'].strftime('%H:%M')} slot is "
                                 f"skipped ({provider}'s daily limit)")
                    self.entries = self.entries + extra
                    pre["changes"]["added"] += [e["id"] for e in extra]
                    pre["changes"]["skips"] += [k for k in self._claim_skips(trims, pre["changes"]) if k not in pre["changes"]["skips"]]
        note(text)

    def _precharge_fixed_day(self, r, pre, gaps, cap_min, provider, soon, one_off, key) -> Optional[str]:
        """A limit that resets at a time each day (Octopus: 12:00): the charge before
        a session counts in the limit day it's in, so if that day goes over, the
        time comes off a slot in that same day (a slot in the next day doesn't
        help): first the end of the one before the session (if that's still to
        come), then the start of the one after it, if that's still in the day.
        If there isn't enough, the charge before it isn't added, and that's
        noted (and logged). Returns the text to add to the note, or None if not added."""
        loc, reset = self._localize, self.limit_reset
        wins, stretches = self._as_if_on()
        days = sorted({period_start(x, reset, loc) for x, _ in gaps} | {period_start(y - datetime.timedelta(seconds=1), reset, loc) for _, y in gaps})

        def over_by():
            w, _ = self._as_if_on()
            return max(window_minutes(w, d, limit_end(d, reset, loc)) - cap_min for d in days)

        over = over_by()
        if over <= 0:
            return ""
        over = int(math.ceil(over / 30)) * 30
        sa = _parse_iso(r["start"])
        day0, day1 = days[0], limit_end(days[-1], reset, loc)
        # (a slot the charge joined is one stretch with it now, ending at the session: not a "before")
        mine = [s for s in stretches if s["start"] < day1 and s["end"] > day0]
        before = sorted((s for s in mine if s["end"] <= gaps[0][0] and s["end"] > soon), key=lambda s: s["end"], reverse=True)
        after = sorted((s for s in mine if s["start"] >= sa and s["start"] >= soon), key=lambda s: s["start"])
        extra, trims, done = [], [], []
        left = over
        for s in before:  # its end comes earlier (not before now)
            if left <= 0:
                break
            room = int((s["end"] - max(s["start"], soon)).total_seconds() // 60)
            if room <= 0:
                continue
            take = min(left, room)
            new_end = s["end"] - datetime.timedelta(minutes=take)
            trims.append(key(s["unplug"], s["end"]))
            if new_end > s["start"]:
                extra.append(one_off(new_end, "unplug", s["unplug"].get("source")))
                done.append(f"the {s['start'].strftime('%a %H:%M')}–{s['end'].strftime('%H:%M')} slot now ends at "
                            f"{new_end.strftime('%H:%M')}")
            else:
                trims.append(key(s["plug"], s["start"]))
                done.append(f"the {s['start'].strftime('%a %H:%M')}–{s['end'].strftime('%H:%M')} slot is skipped")
            left -= take
        for s in after:  # it starts later, as long as that's still in the day
            if left <= 0:
                break
            room = int((min(s["end"], day1) - s["start"]).total_seconds() // 60)
            if room <= 0:
                continue
            take = min(left, room)
            new_start = s["start"] + datetime.timedelta(minutes=take)
            trims.append(key(s["plug"], s["start"]))
            if new_start < s["end"]:
                extra.append(one_off(new_start, "plug", s["plug"].get("source")))
                done.append(f"the {s['start'].strftime('%a %H:%M')}–{s['end'].strftime('%H:%M')} slot now starts at "
                            f"{new_start.strftime('%H:%M')}")
            else:
                trims.append(key(s["unplug"], s["end"]))
                done.append(f"the {s['start'].strftime('%a %H:%M')}–{s['end'].strftime('%H:%M')} slot is skipped")
            left -= take
        self.entries = self.entries + extra
        pre["changes"]["added"] += [e["id"] for e in extra]
        pre["changes"]["skips"] += [k for k in self._claim_skips(trims, pre["changes"]) if k not in pre["changes"]["skips"]]
        if left > 0 or over_by() > 0:
            # Not enough to take off in that day: the charge before the session isn't added
            ch = pre["changes"]
            added = set(ch["added"])
            self.entries = [e for e in self.entries if e["id"] not in added]
            self._release_skips(ch["skips"], ch)
            pre["changes"] = {"skips": [], "added": []}
            pre["error"] = True
            text = (f"not added: it would take {limit_day_text(days[0], reset)} over {provider}'s "
                    f"{_hours(cap_min)} hour daily limit, and there isn't a slot still to come in that day "
                    f"to take {over} minutes off")
            r["notes"] = [n for n in r.get("notes") or [] if not n.startswith("charge before")] + ["charge before it: " + text]
            logger.warning("Saving session %s: charge before it %s", _parse_iso(r["start"]).strftime("%a %H:%M"), text)
            return None
        return "; " + ", ".join(done) + f" ({provider}'s daily limit)"

    def saving_snapshot(self) -> list:
        """For the page: each session, what it changed (skips, and the one-offs it
        added: moved slots and the charge before it)."""
        out = []
        for r in self.saving_sessions:
            pre = (r.get("pre") or {}).get("changes") or {}
            out.append({"id": r["id"], "start": r["start"], "end": r["end"], "summary": r.get("summary"),
                        "kind": kind_of(r),  # "saving" or "free" (free electricity: always an off-peak time)
                        "blocks": self._blocks(r),  # (nothing plugs in during it)
                        "supplier": r.get("supplier"),  # (whose: its colour on the page)
                        "parts": r.get("parts") or [],  # the overlapping ones it's made of, each as it runs
                        "notes": r.get("notes") or [],
                        "skips": (r["changes"].get("skips") or []) + (pre.get("skips") or []),
                        "moved": r["changes"].get("added") or [], "before": pre.get("added") or [],
                        "moved_parts": r["changes"].get("parts") or [],
                        # the time it charges for before it (however it's covered), for the page
                        "pre_window": self._pre_window(r)})
        return out

    @staticmethod
    def _pre_window(r: dict) -> Optional[list]:
        pre = r.get("pre") or {}
        if not pre.get("hours") or pre.get("error") or pre.get("deleted"):
            return None
        sa = _parse_iso(r["start"])
        return [_iso_local(sa - datetime.timedelta(minutes=int(round(pre["hours"] * 60)))), r["start"]]
