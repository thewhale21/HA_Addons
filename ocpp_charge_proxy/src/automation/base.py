"""Setting up, saving and loading, and the settings.
Part of the Automation class (src/automation/__init__.py)."""
from __future__ import annotations

from src.automation.common import *  # noqa: F401,F403  (the shared helpers, constants and imports)


class AutomationBase:
    def __init__(
        self,
        data_dir: Optional[str],
        options: ReplugOptions = ReplugOptions(),
        now: Callable[[], datetime.datetime] = _local_now,
        clock: Callable[[], float] = time.time,
        localize: Callable[[datetime.datetime], datetime.datetime] = lambda naive: naive.astimezone(),
    ) -> None:
        self._localize = localize  # naive local time -> aware (local DST rules)
        self.slot_lead: Callable[[], int] = lambda: SLOT_LEAD_MIN  # (set from the Settings tab by __main__)
        self._path = os.path.join(data_dir, "automation.json") if data_dir else None
        # When the schedule was last checked and any unplug waiting for the supplier: kept across
        # a restart, so an unplug due while the add-on was stopped (or waiting) still happens
        self._runtime_path = os.path.join(data_dir, "automation_runtime.json") if data_dir else None
        self._runtime_saved: Optional[tuple] = None
        self._now = now
        self._clock = clock
        self.schedule_enabled = False
        # What it did and why (src/activity.py, set by __main__): (title, why, details) when it plans
        self.on_activity: Optional[Callable[[str, str, list], None]] = None
        self.turned_on = False  # the schedule was just turned on (automation_loop takes it)
        self.turned_off = False  # ... or off, while it had the car plugged in
        self.started_now = False  # a slot you changed has started already (automation_loop plugs in for it)
        self.ended_now = False  # ... or the slot going has ended (automation_loop unplugs)
        self.entries: list[dict] = []
        self.skips: list[dict] = []  # [{"entry_id", "date"}]: times skipped once
        self.ready_time = False  # set the supplier's ready time at scheduled plug-ins
        self.ready_status: Optional[dict] = None  # the last time it was set (or why not)
        self.ready_retry: Optional[dict] = None  # setting it failed: {"tries", "at" (clock), "unplug"}
        self.auto_plug_last: Optional[dict] = None  # the last auto plug-in charge planned
        # Populate schedule from load › Update automatically: the last time (src/__main__.py populate_loop)
        # {"date", "at", "ok", "text", "key" (the settings it was for)}
        self.populate_last: Optional[dict] = None
        self.unplug_wait_s = GRACEFUL_UNPLUG_S
        self.start_delay = dict(DEFAULT_START_DELAY)  # a random wait before your slots' plug-ins
        self._random = random.uniform
        self.blocks: list[dict] = []  # off-peak times: nothing is scheduled in them
        # Saving sessions from the calendar: [{"id", "start", "end" (ISO), "summary",
        # "changes": {"skips", "added"}, "precharged", "notes"}]; with saving_block
        # on they're off-peak times too (see sync_saving_sessions)
        self.saving_sessions: list[dict] = []
        # The automatic schedule (src/auto_schedule.py; Automations tab): what it planned and changed
        self.auto_plan: Optional[dict] = None
        self.auto_preview: Optional[dict] = None  # (while it's off: what it would do, for the page)
        self.estimate_ahead = True  # (the export rates not out yet estimated from the day before's: see estimate())
        # (... or from the day-ahead wholesale prices, where there are some: src/future_rates.py, set by
        # src/__main__.py; [(start, end, p/kWh)])
        self.wholesale: list = []
        self.replan_asked = False  # (Plan again pressed: src/__main__.py reads the rates and plans straight away)
        self.future_status: dict = {}  # (how reading them went, for the page)
        # Where it earns the most: the house's average use, kW, for each half hour of the day (48, from
        # midnight; src/house_load.py, set by src/__main__.py), the battery's size (kWh) and whether the
        # house's use comes out of the battery in the plan (else it's only a cost while it's empty)
        self.house_profile: Optional[list] = None
        self.battery_kwh: Optional[float] = None
        self.load_drain = False
        self.load_status: dict = {}  # (how reading the house load went, for the page)
        self.axle_bonus_p = 100.0  # (an Axle Energy export event's extra on the export rate, p/kWh, for the planner)
        self.battery_status: dict = {}  # (the battery's size: {"kwh", "from": "sensor" / "typed", "error"}, for the page)
        self.export_rates: list = []  # the export rates known, [[start, end, p/kWh]] (for the page, on or off)
        self._rates_seen: list = []  # (the export rates seen, 2 days, for the high ones; saved)
        self._rates_seen_was: list = []  # (as last saved)
        self.high_rates: list = []  # each day's highest export half hours asked for, [[start, end, p/kWh]] (marked only)
        self._preview_key = None
        self.saving_past: list[dict] = []  # set from the calendar (src/__main__.py), for the page
        self.saving_block = False
        self.free_move = "before"  # a slot in a free electricity session: "before" it (keeps its end) or "after" (keeps its start)
        self._saving_args = None  # (what the saving sessions were last put in with)
        self._sessions_stale = False  # (taken out with the automatic schedule's blocks: put in again)
        # Its blocks that had run when it was turned off, for the Sessions tab: [{"start", "end", "source"}]
        self.auto_history: list = []
        # When it was last turned off, and what had run by then (counted if it's turned on again the same
        # day): {"until", "charge": its own [[start, end]], "ran": all of the schedule's [[start, end]]}
        self.auto_done: Optional[dict] = None
        self._runaway: Optional[tuple] = None  # (a stretch with nothing to end it, and since when: mend_runaway)
        self._mended: list = []  # (those given an unplug)
        self.override_guards = False  # Diagnostics › Debug: no daily limit (Octopus: 6 hours)
        # A charge (auto plug-in, Charge now...) that takes a day over the daily limit takes the time
        # from the later slots: "start" (their first half hours) or "end" (their last)
        self.trim_from = "start"
        # When the daily limit resets: None = any 24 hours (rolling), "Nh" =
        # any N hours, "HH:MM" = every day then (Octopus: 12:00). From the
        # Settings tab, not saved here.
        self.limit_reset: Optional[str] = None
        self.plan_check: Optional[dict] = None  # the supplier's plan vs the schedule, while plugged in
        self._plan_problems: tuple = ()
        self.replug = options.as_dict()
        # Runtime (not saved)
        self.attempts_used = 0
        self.waiting_since: Optional[float] = None  # plugged in, no session, since
        self.replugging = False
        self.gave_up = False
        self.scheduled = False  # waiting, but your supplier has a slot planned
        self.slot_now = False  # waiting, though your supplier's slot is running
        self.last_replug: Optional[float] = None
        self.last_run: Optional[dict] = None  # last schedule entry run
        self.unplug_at: Optional[float] = None  # a scheduled unplug waiting for the supplier, until
        self.plug_at: Optional[float] = None  # a scheduled plug-in waiting out its random delay, until
        self._last_check: Optional[datetime.datetime] = None
        self._block_check: Optional[datetime.datetime] = None  # off-peak time starts looked at up to
        self._first_check = True
        self._load()
        self._load_runtime()

    # --- persistence ---------------------------------------------------------

    def _load(self) -> None:
        data: dict = {}
        if not jsonfile.load(self._path, "Automation settings", data.update):
            return
        schedule = data.get("schedule") or {}
        self.schedule_enabled = bool(schedule.get("enabled", False))
        self.ready_time = bool(schedule.get("ready_time", False))
        self.override_guards = bool(schedule.get("override_guards", False))
        blocks = []
        for raw in schedule.get("blocks") or []:
            try:
                blocks.append(validate_block(raw))
            except ValueError:
                logger.warning("Ignoring invalid off-peak time %r", raw)
        self.blocks = blocks
        try:
            self.unplug_wait_s = self._valid_wait(schedule.get("unplug_wait_s", GRACEFUL_UNPLUG_S))
        except ValueError:
            pass
        try:
            self.start_delay = self._valid_delay({**DEFAULT_START_DELAY, **(schedule.get("start_delay") or {})})
        except (ValueError, TypeError):
            pass
        entries = []
        for raw in schedule.get("entries") or []:
            try:
                entries.append(validate_entry(raw))
            except ValueError:
                logger.warning("Ignoring invalid schedule entry %r", raw)
        self.entries = entries
        self.skips = [k for k in schedule.get("skips") or []
                      if isinstance(k, dict) and k.get("entry_id") and k.get("date")]
        saving = data.get("saving") or {}
        self.saving_block = bool(saving.get("block", False))
        self.free_move = saving.get("free_move") if saving.get("free_move") in FREE_MOVES else "before"
        self.saving_sessions = [r for r in saving.get("sessions") or []
                                if isinstance(r, dict) and _parse_iso(r.get("start")) and _parse_iso(r.get("end"))]
        for r in self.saving_sessions:
            r.setdefault("changes", {"skips": [], "added": []})
            r.setdefault("notes", [])
        hist = data.get("auto_history")
        self.auto_history = [r for r in hist if isinstance(r, dict) and _parse_iso(r.get("start"))
                             and _parse_iso(r.get("end"))] if isinstance(hist, list) else []
        done = data.get("auto_done")
        self.auto_done = done if isinstance(done, dict) and _parse_iso(done.get("until")) else None
        last = data.get("populate_last")
        self.populate_last = last if isinstance(last, dict) else None
        lr = data.get("last_run")
        self.last_run = lr if isinstance(lr, dict) and lr.get("action") in ("plug", "unplug") else None
        auto = data.get("auto")
        if isinstance(auto, dict) and isinstance(auto.get("changes"), dict):
            self.auto_plan = auto
        self._rates_seen = [(a, b, p) for a, b, p in ((_parse_iso(x[0]), _parse_iso(x[1]), x[2]) for x in data.get("rates_seen") or []
                                                       if isinstance(x, list) and len(x) == 3) if a and b and isinstance(p, (int, float))]
        self._rates_seen_was = self._rates_seen_saved()
        # Saved re-plug settings (set on the web page) win over the defaults
        replug = data.get("replug")
        if isinstance(replug, dict):
            try:
                self.replug = self._valid_replug({**self.replug, **replug})
            except ValueError:
                pass

    def _load_runtime(self) -> None:
        self._missed_since: Optional[float] = None  # the last check before a restart

        def use(data: dict) -> None:
            last = data.get("last_check")
            if isinstance(last, (int, float)) and 0 <= self._clock() - last <= MISSED_MAX_S:
                self._missed_since = float(last)
            if isinstance(data.get("unplug_at"), (int, float)):
                self.unplug_at = float(data["unplug_at"])
            if isinstance(data.get("plug_at"), (int, float)):
                self.plug_at = float(data["plug_at"])
        jsonfile.load(self._runtime_path, "The schedule's last check", use, backup=False)

    def save_runtime(self) -> None:
        """Save the last check (to the minute) and any waiting unplug, when they change."""
        if not self._runtime_path or self._last_check is None:
            return
        state = (int(self._last_check.timestamp() // 60), self.unplug_at, self.plug_at)
        if state == self._runtime_saved:
            return
        if jsonfile.save(self._runtime_path, {"last_check": self._last_check.timestamp(), "unplug_at": self.unplug_at,
                                              "plug_at": self.plug_at}, "the schedule's last check", backup=False, quiet=True):
            self._runtime_saved = state

    def _save(self) -> None:
        jsonfile.save(self._path, {
            "schedule": {"enabled": self.schedule_enabled, "entries": self.entries,
                         "ready_time": self.ready_time, "skips": self.skips,
                         "unplug_wait_s": self.unplug_wait_s, "start_delay": self.start_delay,
                         "override_guards": self.override_guards, "blocks": self.blocks},
            "replug": self.replug,
            "saving": {"block": self.saving_block, "free_move": self.free_move, "sessions": self.saving_sessions},
            # (with its table, for the page: a restart doesn't plan again when nothing's changed)
            "auto": self.auto_plan,
            "rates_seen": self._rates_seen_saved(),
            "populate_last": self.populate_last,
            "auto_history": self.auto_history,
            "auto_done": self.auto_done,
            # (what the schedule last did: after a restart, a slot it already unplugged for isn't
            # plugged in for again: see startup_plug_ok)
            "last_run": self.last_run,
        }, "automation settings", indent=1)
        self._rates_seen_was = self._rates_seen_saved()

    def _rates_seen_saved(self) -> list:
        return [[_iso_local(a), _iso_local(b), p] for a, b, p in self._rates_seen]

    # --- settings ------------------------------------------------------------

    def set_schedule(self, enabled: Optional[bool] = None, entries: Optional[list] = None,
                     ready_time: Optional[bool] = None, ready_times: Optional[list] = None,
                     provider: str = "your supplier", daily_cap_min: Optional[int] = None,
                     unplug_wait_s=None, override_guards: Optional[bool] = None,
                     blocks: Optional[list] = None, allow_over: bool = False,
                     start_delay: Optional[dict] = None, add_skips: Optional[list] = None,
                     seen_ids: Optional[list] = None) -> None:
        """override_guards: with it on, daily_cap_min isn't applied (turning it
        back off checks the schedule, as turning on the ready time does).
        ready_times: the times your supplier accepts as a ready time (None:
        unknown). While the schedule sets it, unplug times must be among them,
        and with daily_cap_min (Octopus: 360) it can't plug in for longer than
        that in any 24 hours. Checked when times are saved or the ready time
        is turned on, so the schedule can always be switched off.
        allow_over: save it anyway, over the daily limit (the page asks first,
        and shows the hours over in red); the unplug times are still checked.
        add_skips: times to skip along with the change ([{entry_id, date}], as set_skips),
        e.g. a new weekly slot where it would overlap a one-off: checked with them.
        seen_ids: the ids of the times the page had when it saved (with entries): a time
        the add-on has now that the page never had (e.g. a block the automatic schedule put in
        while the page was behind) is kept, not taken out as if deleted."""
        enabled = None if enabled is None else _flag(enabled, "enabled", False)
        ready_time = None if ready_time is None else _flag(ready_time, "ready_time", False)
        override_guards = None if override_guards is None else _flag(override_guards, "override_guards", False)
        # (put back as it was if turning the schedule on is refused, below)
        undo = (copy.deepcopy(self.entries), list(self.skips), copy.deepcopy(self.blocks))
        was_in, just_over = self._in_now(), self._just_over()  # (a slot going before the change: see _note_started)
        wait = None if unplug_wait_s is None else self._valid_wait(unplug_wait_s)
        if start_delay is not None:
            if not isinstance(start_delay, dict):
                raise ValueError("start_delay must be {enabled, max_min}")
            delay = self._valid_delay({**self.start_delay, **start_delay})
        new_entries = self.entries
        if entries is not None:
            if not isinstance(entries, list):
                raise ValueError("Entries must be a list")
            today = self._now().date()
            new_entries = [validate_entry(e, today=today) for e in entries]
            # An add-on entry (the automatic schedule's block, a charge's) it's already taken out,
            # sent back by a page that hadn't caught up yet (e.g. saved just after the automatic
            # schedule was turned off): not put back, or it'd be left there with nothing owning it.
            # (The page's own new times have ids starting "n".)
            known = {e["id"] for e in self.entries}
            sent_ids = {str(e.get("id")) for e in entries if isinstance(e, dict) and e.get("id")}
            stale = [e for e in new_entries if e.get("source") in AUTO_SOURCES and e["id"] in sent_ids
                     and e["id"] not in known and not e["id"].startswith("n")]
            if stale:
                gone_ids = {e["id"] for e in stale}
                new_entries = [e for e in new_entries if e["id"] not in gone_ids]
                logger.info("Schedule: %d time%s already taken out by the add-on not put back (the page was behind)",
                            len(stale), "" if len(stale) == 1 else "s")
            # And a time the add-on has now that the page never had (e.g. the automatic schedule
            # planned again just before you saved, its blocks with new ids): kept, as it is
            if isinstance(seen_ids, list):
                # (each an id, or {id, date, time, action, source}: what the page had)
                had = [x if isinstance(x, dict) else {"id": x} for x in seen_ids if isinstance(x, (str, dict))]
                seen = {str(x.get("id")) for x in had} | sent_ids
                unseen = [copy.deepcopy(e) for e in self.entries if e["id"] not in seen]
                # One of the add-on's you deleted that it's since planned again with another id (at the
                # same time): that's the one deleted. At another time (it moved): have a look again
                for x in had:
                    if str(x.get("id")) in sent_ids or str(x.get("id")) in known or not x.get("date") \
                            or x.get("source") not in AUTO_SOURCES:
                        continue
                    same = next((e for e in unseen if e.get("date") == x["date"] and e["time"] == x.get("time")
                                 and e["action"] == x.get("action") and e.get("source") in AUTO_SOURCES), None)
                    if same is not None:
                        unseen.remove(same)
                    elif x["source"] == AUTO_SCHED_SOURCE and self.auto_plan:
                        raise ValueError(_MOVED)
                if unseen:
                    new_entries = new_entries + unseen
                    logger.info("Schedule: %d time%s the page hadn't caught up with kept",
                                len(unseen), "" if len(unseen) == 1 else "s")
            # Only your own count towards the limit: not the charges the add-on adds (auto
            # plug-in, Charge now...) nor one-offs that have run (kept 14 days, for the
            # Sessions tab), which would otherwise stop any slot being changed
            yours = [e for e in new_entries if not e.get("source") and not (e.get("date") and e["date"] < today.isoformat())]
            if len(yours) > MAX_YOUR_ENTRIES:
                raise ValueError(f"At most {MAX_YOUR_ENTRIES} schedule times of your own "
                                 f"({MAX_YOUR_ENTRIES // 2} slots): delete some first")
            if len(new_entries) > MAX_ENTRIES:
                raise ValueError(f"At most {MAX_ENTRIES} schedule times")
        new_skips = list(self.skips)
        pre_gone = []  # saving sessions whose charge before it was deleted
        was_end = self._running_end()
        if entries is not None:
            # A charge (auto plug-in, Charge now...) that's deleted puts back the
            # slot it trimmed or joined: its replacement plug-in goes, the skips go
            kept = {e["id"] for e in new_entries}
            # A charge's unplug taken out with another charge's plug-in (the page pairs a plug-in
            # with the next unplug: two charges ending together share one), its own plug-in kept:
            # it stays, or that charge would have nothing to end it
            charge_src = (AUTO_SOURCE, CHARGE_NOW_SOURCE, CAR_PLUGGED_SOURCE)
            gone_plugs = {e.get("source") for e in self.entries if e["id"] not in kept and e["action"] == "plug"}
            for e in self.entries:
                if e["id"] in kept or e["action"] != "unplug" or not e.get("date") or e.get("only_off") \
                        or e.get("source") not in charge_src or e["source"] in gone_plugs:
                    continue
                if any(x["action"] == "plug" and x.get("source") == e["source"] and x.get("date")
                       and (x["date"], x["time"]) <= (e["date"], e["time"]) for x in new_entries):
                    new_entries = new_entries + [e]
                    kept.add(e["id"])
            # A slot of yours a charge made start later (for the daily limit), moved by you: that
            # later start is out of date (e.g. after the slot's new end, with nothing to end it): it
            # goes, and the slot's own times come back (an unplug that comes during the charge now is skipped
            # again: _yours_changed)
            old_times = {e["id"]: (e["time"], tuple(e.get("days") or []), e.get("date")) for e in self.entries}
            moved_times = {e["id"] for e in new_entries if e["id"] in old_times and not e.get("source")
                           and old_times[e["id"]] != (e["time"], tuple(e.get("days") or []), e.get("date"))}
            for c in new_entries if moved_times else []:
                tr = c.get("trims")
                keys = [k for k in (tr or {}).get("skips") or [] if k["entry_id"] in moved_times]
                if not keys:
                    continue
                later = {x["id"] for x in new_entries if x["id"] in set(tr.get("added") or []) and x["action"] == "plug"
                         and not x.get("source") and x.get("date") in {k["date"] for k in keys}}
                new_entries = [x for x in new_entries if x["id"] not in later]
                # (the charge as it was here, not the page's copy of it: it's this one letting them go)
                was = next((e.get("trims") for e in self.entries if e["id"] == c["id"]), None)
                others = self._skip_owners(was or tr)
                new_skips = [k for k in new_skips if k not in keys or (k["entry_id"], k["date"]) in others]
                c["trims"] = {"skips": [k for k in tr["skips"] if k not in keys],
                              "added": [i for i in tr.get("added") or [] if i not in later]}
            # Any one-off unplug still to come taken out while something that's still there runs
            # through it, once what the rest put back is in (the page pairs a plug-in with the next
            # unplug, which can end another slot
            # too, e.g. a skipped piece of a slot moved for a saving session): kept, or that runs on
            now_t = self._now()
            gone_unplugs = [e for e in self.entries if e["id"] not in kept and e["action"] == "unplug"
                            and e.get("date") and (next(self._occurrences(e, _parse_date(e["date"]), 1), None) or now_t) > now_t]
            if gone_unplugs:
                wins = self.windows(without_fallbacks(new_entries), now_t, new_skips)
                for e in gone_unplugs:
                    t = next(self._occurrences(e, _parse_date(e["date"]), 1))
                    if any(x < t < y for x, y in wins):
                        new_entries = new_entries + [e]
                        kept.add(e["id"])
            for gone in (e for e in self.entries if e.get("trims") and e["id"] not in kept):
                added = set(gone["trims"].get("added") or [])
                new_entries = [e for e in new_entries if e["id"] not in added]
                others = self._skip_owners(gone["trims"])
                new_skips = [k for k in new_skips if k not in (gone["trims"].get("skips") or [])
                             or (k["entry_id"], k["date"]) in others]
                logger.info("Schedule: a charge was deleted, putting back what it changed")
            # The charge before a saving session deleted on the page: what it changed is put back
            # (the slot it joined or trimmed, its unplug at the session) and it isn't added again
            removed = {e["id"] for e in self.entries} - kept
            for r in self.saving_sessions:
                pre = r.get("pre") or {}
                ch = pre.get("changes") or {}
                if pre.get("deleted") or not removed & set(ch.get("added") or []):
                    continue
                added = set(ch.get("added") or [])
                new_entries = [e for e in new_entries if e["id"] not in added]
                others = self._skip_owners(ch)
                freed = [k for k in ch.get("skips") or [] if (k["entry_id"], k["date"]) not in others]
                new_skips = [k for k in new_skips if k not in freed]
                # (an unplug it skipped to join the slot before it: if that slot went with it, the
                # unplug would be left on its own, so it goes too, or stays skipped if it's weekly)
                ends = {b for _, b in self.windows(without_fallbacks(new_entries), self._now(), new_skips)}
                for k in freed:
                    e = next((x for x in new_entries if x["id"] == k["entry_id"]), None)
                    if e is None or e["action"] != "unplug":
                        continue
                    at = next(self._occurrences(e, _parse_date(k["date"]), 1), None)
                    if at is not None and at not in ends:
                        if e.get("date"):
                            new_entries = [x for x in new_entries if x["id"] != e["id"]]
                        else:
                            new_skips.append(k)
                pre_gone.append(r)
            # A slot moved for a saving session, deleted (or part of it): an unplug it added that
            # no longer ends anything goes too (it'd be left on its own), and an unplug of yours it
            # skipped (the slot's own end) comes back if something now runs through it (its moved
            # end was what you deleted)
            for r in self.saving_sessions:
                ch = r.get("changes") or {}
                added = set(ch.get("added") or [])
                if not removed & added:
                    continue
                # (its own plug-in gone with it: the session's pieces in order, each unplug
                # ending the plug-in before it; not by what runs now, which a skip elsewhere,
                # e.g. the automatic schedule's, can change later)
                pieces = sorted(((next(self._occurrences(e, _parse_date(e["date"]), 1)), e["action"] == "plug", e)
                                 for e in self.entries if e["id"] in added and e.get("date")), key=lambda x: (x[0], x[1]))
                last_plug = None
                for t, is_plug, e in pieces:
                    if is_plug:
                        last_plug = e
                    elif last_plug is not None and last_plug["id"] not in kept and e["id"] in kept:
                        new_entries = [x for x in new_entries if x["id"] != e["id"]]
                        kept.discard(e["id"])
                wins = self.windows(without_fallbacks(new_entries), self._now(), new_skips)
                unplugs = {e["id"]: e for e in new_entries if e["action"] == "unplug"}
                back = []
                for k in ch.get("skips") or []:
                    e = unplugs.get(k["entry_id"])
                    t = e and next(self._occurrences(e, _parse_date(k["date"]), 1), None)
                    if t and t > self._now() and any(x < t < y for x, y in wins):
                        back.append(k)
                if back:
                    others = self._skip_owners(ch)
                    new_skips = [k for k in new_skips if k not in back or (k["entry_id"], k["date"]) in others]
                    ch["skips"] = [k for k in ch["skips"] if k not in back]
        for t in add_skips or []:
            if not isinstance(t, dict):
                raise ValueError("Each time to skip must be {entry_id, date}")
            entry = next((e for e in new_entries if e["id"] == str(t.get("entry_id") or "")), None)
            if entry is None:
                raise ValueError("No such schedule time to skip")
            day = _parse_date(t.get("date"))
            if not any(True for _ in self._occurrences(entry, day, 1)):
                raise ValueError(f"That time doesn't run on {t.get('date')}")
            key = {"entry_id": entry["id"], "date": day.isoformat()}
            if key not in new_skips:
                new_skips.append(key)
        # (the checks below count the entries as they run with the schedule on, also while it's
        # off, as car slots are planned: not a joined charge's own unplug, kept for when it's off)
        run_new = without_fallbacks
        guards_off = self.override_guards if override_guards is None else bool(override_guards)
        if guards_off:
            daily_cap_min = None
        if daily_cap_min and (self.ready_time if ready_time is None else bool(ready_time)):
            # A slot across the limit's reset time (Octopus: 12:00) is split there: two
            # charges, each with its own ready time
            splits = self._reset_splits(run_new(new_entries), new_skips, daily_cap_min)
            if splits:
                new_entries = new_entries + splits
                logger.info("Schedule: split %s at %s, where %s's daily limit resets",
                            "a slot" if len(splits) == 2 else "slots", ", ".join(sorted({e["time"] for e in splits})),
                            provider)
        checking = (entries is not None or bool(ready_time)
                    or (override_guards is not None and not override_guards and self.override_guards))
        if checking and (self.ready_time if ready_time is None else bool(ready_time)):
            if ready_times:
                check_unplug_times([e for e in new_entries if not self._past_one_off(e)], ready_times, provider)
            if daily_cap_min and not allow_over:
                # Any 24 hours from the previous day on. Only saving times: one
                # that's already over (e.g. after a Charge now) can still be
                # changed, as long as it doesn't get worse.
                only_times = entries is not None and not ready_time and override_guards is None
                if not only_times or self._makes_worse(daily_cap_min, (run_new(self.entries), self.skips), (run_new(new_entries), new_skips)):
                    self.check_daily_cap(run_new(new_entries), daily_cap_min, provider, new_skips)
        new_blocks = self.blocks
        if blocks is not None:
            if not isinstance(blocks, list) or len(blocks) > 20:
                raise ValueError("Off-peak times must be a list (at most 20)")
            new_blocks = [validate_block(b) for b in blocks]
        if entries is not None or blocks is not None:
            self.check_blocks(run_new(new_entries), new_blocks, new_skips)
        self.blocks = new_blocks
        # (one of your slots added or changed can end a charge it's in: see _yours_changed)
        yours_were = {(e["id"], e["time"], str(e.get("days")), e.get("date"), e["enabled"]) for e in self.entries if not e.get("source")}
        had = {e["id"]: (e["time"], e.get("days"), e.get("date"), e["enabled"]) for e in self.entries}
        changed = [e for e in new_entries if entries is not None and not e.get("source")
                   and had.get(e["id"]) != (e["time"], e.get("days"), e.get("date"), e["enabled"])]
        self.entries = new_entries
        for r in pre_gone:
            r["pre"] = {"hours": (r.get("pre") or {}).get("hours"), "changes": {"skips": [], "added": []}, "deleted": True}
            r["notes"] = [n for n in r.get("notes") or [] if not n.startswith("charge before")] + ["charge before it: deleted"]
            logger.info("Saving session %s: the charge before it was deleted, putting back what it changed",
                        _parse_iso(r["start"]).strftime("%a %H:%M"))
        ids = {e["id"] for e in self.entries}
        self.skips = [k for k in new_skips if k["entry_id"] in ids]
        if pre_gone:
            self._auto_mend(was_end)
        yours = lambda es: {(e["id"], e["time"], str(e.get("days")), e.get("date"), e["enabled"]) for e in es if not e.get("source")}  # noqa: E731
        if entries is not None and yours(new_entries) != yours_were:
            self._yours_changed(changed)
        self._prune()
        turned_on = False
        if enabled is not None:
            turned_on = bool(enabled) and not self.schedule_enabled
            # Turned off while the schedule has it plugged in: the loop unplugs, unless a car slot
            # (a charge) is going now; that carries on to its own end (see automation_loop)
            if not bool(enabled) and self.schedule_enabled and self.in_plug_window() is not None:
                self.turned_off = True
            was_on, self.schedule_enabled = self.schedule_enabled, bool(enabled)
            if was_on and not enabled:
                self._charges_on_their_own()
            if turned_on:
                before = (copy.deepcopy(self.entries), list(self.skips))
                joins = self._join_charges()
                # A charge planned while the schedule was off only counted the other charges:
                # joined with the schedule's slots, a day can go over the supplier's limit. Refused
                # (as saving the schedule is) if the charges make it worse than the slots alone,
                # unless asked to go ahead anyway (the hours over then show in red)
                cap = daily_cap_min if (self.ready_time if ready_time is None else bool(ready_time)) else None  # (None with the guards overridden)
                if joins and cap and not allow_over:
                    slots_alone = [e for e in without_fallbacks(before[0]) if e.get("source") not in AUTO_SOURCES]
                    running = without_fallbacks(self.entries)
                    if self._makes_worse(cap, (slots_alone, before[1]), (running, self.skips)):
                        try:
                            self.check_daily_cap(running, cap, provider, self.skips)
                        except ValueError:
                            self.entries, self.skips, self.blocks = undo
                            self.schedule_enabled = False
                            raise
                self.turned_on = True  # the loop plugs in if it's inside a slot now (see automation_loop)
        if not turned_on and enabled is not False:  # (turned on or off: the loop sees to it, turned_on and turned_off)
            self._note_started(was_in)
            if just_over and entries is not None and self._in_now() is None:
                self.ended_now = True
        if ready_time is not None:
            self.ready_time = bool(ready_time)
        if wait is not None:
            self.unplug_wait_s = wait
        if start_delay is not None and delay != self.start_delay:
            self.start_delay = delay
            # (turned off, a plug-in waiting now goes ahead at the next look: see automation_loop)
            logger.info("Random start delay %s", f"on, up to {delay['max_min']} min" if delay["enabled"] else "off")
        if allow_over and checking and daily_cap_min:
            worst = self._longest_day(new_entries, new_skips)
            if worst and worst[0] > daily_cap_min:
                logger.info("Schedule: saved over %s's daily limit (%dh %02dm in %s), as asked",
                            provider, worst[0] // 60, worst[0] % 60, limit_day_text(worst[1], self.limit_reset))
        if override_guards is not None and bool(override_guards) != self.override_guards:
            self.override_guards = bool(override_guards)
            logger.info("Scheduling guards %s", "overridden: no daily limit"
                        if self.override_guards else "back on")
        self._save()
        logger.info(
            "Schedule %s, %d entr%s", "on" if self.schedule_enabled else "off",
            len(self.entries), "y" if len(self.entries) == 1 else "ies",
        )

    @staticmethod
    def _valid_wait(value) -> int:
        try:
            wait = int(value)
        except (TypeError, ValueError):
            raise ValueError("The unplug wait must be a whole number of seconds") from None
        if not 0 <= wait <= MAX_UNPLUG_WAIT_S:
            raise ValueError(f"The unplug wait must be 0 to {MAX_UNPLUG_WAIT_S} seconds")
        return wait

    @staticmethod
    def _valid_delay(values: dict) -> dict:
        try:
            max_min = int(values["max_min"])
        except (KeyError, TypeError, ValueError):
            raise ValueError("The start delay must be a whole number of minutes") from None
        if not 1 <= max_min <= MAX_START_DELAY_MIN:
            raise ValueError(f"The start delay must be 1 to {MAX_START_DELAY_MIN} minutes")
        return {"enabled": _flag(values.get("enabled"), "The start delay's enabled", False), "max_min": max_min}

    def start_delay_s(self, entry: dict, at: datetime.datetime) -> float:
        """The random wait before a plug-in at `at` (seconds; 0: none): up to the
        minutes set, and at most half the slot. Only your own slots' plug-ins."""
        if not self.start_delay["enabled"] or entry.get("source") in AUTO_SOURCES:
            return 0.0
        most = self.start_delay["max_min"] * 60
        unplug = self.next_unplug(at)
        if unplug is not None:
            most = min(most, (unplug - at).total_seconds() / 2)
        return max(0.0, self._random(0, most)) if most > 0 else 0.0

    @staticmethod
    def _valid_replug(values: dict) -> dict:
        try:
            after = int(values["after_min"])
            attempts = int(values["attempts"])
            off = int(values.get("off_s", REPLUG_WAIT_S))
        except (KeyError, TypeError, ValueError):
            raise ValueError("after_min, attempts and off_s must be whole numbers") from None
        if not 1 <= after <= 240:
            raise ValueError("after_min must be 1 to 240 minutes")
        if not 0 <= attempts <= 20:
            raise ValueError("attempts must be 0 to 20")
        if not 5 <= off <= 300:
            raise ValueError("off_s must be 5 to 300 seconds")
        return {"enabled": _flag(values.get("enabled"), "Re-plug's enabled", True), "after_min": after, "attempts": attempts, "off_s": off}

    def set_replug(self, **changes) -> None:
        allowed = {k: v for k, v in changes.items() if k in ("enabled", "after_min", "attempts", "off_s") and v is not None}
        self.replug = self._valid_replug({**self.replug, **allowed})
        if not self.replug["enabled"]:
            self.waiting_since = None
        self.gave_up = self.gave_up and self.attempts_used >= self.replug["attempts"]
        self._save()
        logger.info(
            "Auto re-plug %s (after %d min, up to %d tries)",
            "on" if self.replug["enabled"] else "off",
            self.replug["after_min"], self.replug["attempts"],
        )
