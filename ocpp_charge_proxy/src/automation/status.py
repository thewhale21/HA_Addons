"""The supplier's plan checked against the schedule, auto re-plug and the status for the page.
Part of the Automation class (src/automation/__init__.py)."""
from __future__ import annotations

from src.automation.common import *  # noqa: F401,F403  (the shared helpers, constants and imports)


class StatusMixin:
    # --- the supplier's plan vs the schedule ------------------------------------

    def update_plan_check(self, plan: Optional[dict], plugged_in: bool) -> Optional[dict]:
        """plan: {"found", "provider", "slots", "supplier_ready"} from HaLink.supplier_plan.
        Checked only with Force schedule on supplier, while the schedule has the
        car plugged in, up to the ready time set for this stretch."""
        result = None
        since = self.in_plug_window() if self.ready_time and plugged_in else None
        end = self.next_unplug(self._now()) if since is not None else None
        if end is not None and plan and plan.get("found"):
            r = self.ready_status or {}
            ready_at = _parse_iso(r.get("ready_at"))
            set_at = _parse_iso(r.get("at"))
            # The ready time set for this stretch (at its plug-in)
            this_stretch = (not r.get("error") and set_at is not None and set_at >= since - datetime.timedelta(minutes=1))
            until = ready_at if this_stretch and ready_at is not None and since < ready_at <= end else end
            settle_from = max(since, set_at) if this_stretch else since
            check_at = settle_from + datetime.timedelta(seconds=SETTLE_S)
            if self._now() < check_at:
                result = {"status": "waiting", "start": _iso_local(since), "end": _iso_local(end),
                          "until": _iso_local(until), "check_at": _iso_local(check_at), "problems": []}
            else:
                result = check_plan(plan.get("slots") or [], since, end, until,
                                    ready_set=r.get("ready") if this_stretch else None,
                                    supplier_ready=plan.get("supplier_ready"),
                                    provider=plan.get("provider") or "Your supplier")
            result["provider"] = plan.get("provider")
        problems = tuple(result["problems"]) if result else ()
        if problems != self._plan_problems:
            for text in problems:
                if text not in self._plan_problems:
                    logger.warning("Supplier plan doesn't match the schedule: %s", text)
            if not problems and result and result["status"] != "waiting":
                logger.info("Supplier plan matches the schedule again")
            self._plan_problems = problems
        self.plan_check = result
        return result

    # --- re-plug -------------------------------------------------------------

    def replug_due(self, plugged_in: bool, in_session: bool, connected: bool,
                   scheduled: Optional[bool] = None, slot_now: Optional[bool] = None) -> bool:
        """Call regularly; True when it's time to re-plug.

        scheduled: your supplier has a charge slot planned or running (None:
        unknown, so only a session counts): no re-plug while it has. Otherwise
        the wait is the set minutes from plugging in. slot_now: one is running
        now (shown on the page only)."""
        now = self._clock()
        self.scheduled = bool(scheduled) and plugged_in and not in_session
        self.slot_now = bool(slot_now) and plugged_in and not in_session
        if self.replugging:
            return False
        if in_session or not plugged_in or scheduled:
            # A session started or was scheduled, or the car was unplugged:
            # start afresh (if a planned slot is dropped, the wait starts then)
            self.attempts_used = 0
            self.gave_up = False
            self.waiting_since = None
            return False
        if not connected or not self.replug["enabled"]:
            self.waiting_since = None  # the wait restarts once back online / on
            return False
        if self.waiting_since is None:
            self.waiting_since = now
            return False
        if now < self._replug_at():
            return False
        unplug = self.next_unplug(self._now())
        off = self.replug.get("off_s", REPLUG_WAIT_S)
        if unplug is not None and (unplug - self._now()).total_seconds() <= off + REPLUG_UNPLUG_MARGIN_S:
            return False  # the schedule unplugs before it'd be plugged back in: leave it to that
        if self.attempts_used >= self.replug["attempts"]:
            if not self.gave_up:
                self.gave_up = True
                logger.warning(
                    "Still no session %d min after plugging in, after %d re-plug(s): giving up "
                    "until the car is next unplugged or a session starts",
                    self.replug["after_min"], self.attempts_used,
                )
            return False
        return True

    def _replug_at(self) -> float:
        """When the wait for a session runs out (waiting_since must be set)."""
        return self.waiting_since + self.replug["after_min"] * 60

    async def run_replug(self, unplug: Callable[..., Awaitable[None]], plug: Callable[..., Awaitable[None]],
                         wait_s: Optional[float] = None) -> None:
        self.attempts_used += 1
        logger.warning(
            "No session from the supplier %d min after plugging in: re-plugging (try %d of %d)",
            self.replug["after_min"], self.attempts_used, self.replug["attempts"],
        )
        self.replugging = True
        began = self._now()
        try:
            await unplug(source="auto re-plug")
            await asyncio.sleep(self.replug.get("off_s", REPLUG_WAIT_S) if wait_s is None else wait_s)
            unplug_at = self.next_unplug(began)
            if unplug_at is not None and unplug_at <= self._now():
                # The schedule unplugged meanwhile (e.g. the off time ran past it): stay unplugged
                logger.info("Re-plug: the schedule's unplug at %s came while unplugged, so not plugging back in",
                            unplug_at.strftime("%H:%M"))
                return
            await plug(source="auto re-plug")
        finally:
            self.replugging = False
            self.last_replug = self._clock()
            self.waiting_since = self._clock()

    # --- status --------------------------------------------------------------

    def replug_status(self) -> dict:
        r = self.replug
        if not r["enabled"]:
            status = "off"
        elif self.replugging:
            status = "replugging"
        elif self.gave_up:
            status = "gave_up"
        elif self.scheduled:
            status = "scheduled"
        elif self.waiting_since is not None:
            status = "waiting"
        else:
            status = "idle"
        next_at = None
        if status == "waiting" and self.attempts_used < r["attempts"]:
            next_at = self._replug_at()
        return {
            **r,
            "status": status,
            "attempts_used": self.attempts_used,
            "waiting_since": _iso_from_epoch(self.waiting_since),
            "next_replug_at": _iso_from_epoch(next_at),
            "last_replug": _iso_from_epoch(self.last_replug),
        }

    def snapshot(self) -> dict:
        return {
            "timezone": timezone_name(),
            "now": _iso_local(self._now()),
            "schedule": {
                "enabled": self.schedule_enabled,
                "entries": self.entries,
                "next": self.next_action(),
                "last_run": self.last_run,
                "ready_time": self.ready_time,
                "ready_status": self.ready_status,
                "auto_plug_last": self.auto_plug_last,
                "populate_last": self.populate_last,
                "one_off_runs": self.one_off_runs(),
                "unplug_wait_s": self.unplug_wait_s,
                "start_delay": self.start_delay,
                "plug_pending": _iso_from_epoch(self.plug_at),
                "override_guards": self.override_guards,
                "blocks": self.blocks,
                "saving_sessions": self.saving_snapshot(),
                "saving_past": self.saving_past,  # (from the calendar: the Sessions tab's week)
                "saving_block": self.saving_block,
                "auto_plan": self.auto_snapshot(),
                "future_rates": self.future_status,
                "house_load": self.load_status,  # (the house's average use, for Where it earns the most)
                "battery_size": self.battery_status,  # (the wholesale prices for tomorrow's estimate: how reading them went)
                "auto_preview": self.auto_preview if self.auto_plan is None else None,
                "export_rates": self.export_rates,
                "high_rates": self.high_rates,
                "plan_check": self.plan_check,
                "skips": self.skips,
                "upcoming": self.upcoming(),
            },
            "replug": self.replug_status(),
        }

    def publish(self, shared_state) -> None:
        shared_state.schedule_enabled = self.schedule_enabled
        shared_state.schedule_next = self.next_action()
        shared_state.replug = self.replug_status()
        shared_state.unplug_pending = _iso_from_epoch(self.unplug_at)
        shared_state.plug_pending = _iso_from_epoch(self.plug_at)
        shared_state.plan_check = self.plan_check
        shared_state.next_slots = self.next_slots(plugged_in=bool(getattr(shared_state, "plugged_in", False)))
