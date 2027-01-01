"""Running it: the loop that plugs in and unplugs on time, and the ready time.
Part of src/automation (src/automation/__init__.py)."""
from __future__ import annotations

from typing import TYPE_CHECKING

from src.automation.common import *  # noqa: F401,F403  (the shared helpers, constants and imports)

if TYPE_CHECKING:
    from src.automation import Automation


async def apply_ready_time(automation: "Automation",
                           set_ready_time: Callable[[datetime.datetime], Awaitable[dict]],
                           log_errors: bool = True, retry: bool = False) -> dict:
    """At a scheduled plug-in: ready time = the schedule's next unplug. If your
    supplier (or its integration) fails to take it, it's tried again a few times
    while it's still plugged in for that unplug (READY_RETRY_MIN; `retry`: one of those),
    unless that can't help ("permanent": no supplier found, one with no ready time
    such as E.ON Next, or no ready time it accepts before the unplug)."""
    now = automation._now()
    unplug = automation.next_unplug(now)
    tries = (automation.ready_retry or {}).get("tries", 0) if retry else 0
    automation.ready_retry = None
    if unplug is None:
        result = {"error": "There's no unplug in the schedule after this plug-in"}
    else:
        try:
            result = await set_ready_time(unplug)
        except Exception as err:
            result = {"unplug": unplug.isoformat(timespec="minutes"), "error": str(err)}
    if result.get("error") and not result.get("permanent") and unplug is not None and tries < len(READY_RETRY_MIN):
        # (while Home Assistant's restarting: every minute, and it doesn't count as a try)
        away = bool(result.get("away"))
        wait = 1 if away else READY_RETRY_MIN[tries]
        automation.ready_retry = {"tries": tries + (not away), "at": automation._clock() + wait * 60, "unplug": unplug.isoformat()}
        result = {**result, "retry_at": _iso_from_epoch(automation.ready_retry["at"])}
        if log_errors:
            # (often a blip at the supplier's end, over by the next try or two, 3 minutes later: only a warning,
            # which can be sent to your phone, if they fail too)
            logger.log(logging.WARNING if tries > 1 and not away else logging.INFO,
                       "Ready time not set: %s (trying again in %d min)", result["error"], wait)
    elif result.get("error") and log_errors:
        logger.warning("Ready time not set: %s", result["error"])
    elif retry:
        logger.info("Ready time set on try %d: %s", tries + 1, result.get("ready") or unplug)
    automation.ready_status = {**result, "at": _iso_from_epoch(automation._clock())}
    return result


async def auto_plug_charge(automation: "Automation", hours: float,
                           set_ready_time: Optional[Callable[[datetime.datetime], Awaitable[dict]]] = None,
                           ready_times: Optional[list] = None, cap_min: Optional[int] = None,
                           provider: str = "your supplier", source: str = AUTO_SOURCE,
                           dry_run: bool = False) -> dict:
    """Auto plug-in (or Charge now) just plugged in: plan the charge and set
    the ready time. dry_run: only work out what would be done."""
    plan = automation.plan_auto_plug(int(round(hours * 60)), ready_times, cap_min, provider, source, dry_run)
    if dry_run:
        return plan
    if set_ready_time is not None:
        await apply_ready_time(automation, set_ready_time)
    return plan


async def automation_loop(
    automation: Automation,
    shared_state,
    plug: Callable[[], Awaitable[None]],
    unplug: Callable[[], Awaitable[None]],
    tick_s: float = TICK_S,
    scheduled: Optional[Callable[[], Optional[bool]]] = None,
    slot_now: Optional[Callable[[], Optional[bool]]] = None,
    set_ready_time: Optional[Callable[[datetime.datetime], Awaitable[dict]]] = None,
    supplier_plan: Optional[Callable[[], Optional[dict]]] = None,
) -> None:
    """Run the schedule and re-plug for the life of the add-on.

    scheduled: whether your supplier has a charge slot planned for later,
    slot_now: whether one is running now (None if its integration isn't
    there); both also shown as the add-on's status.
    supplier_plan: the supplier's slots and ready time, for the plan check."""
    started = automation._clock()
    ready_pending = False  # a start-up plug-in's ready time, until HA is there to take it
    first = True
    while True:
        try:
            shared_state.scheduled = scheduled() if scheduled is not None else None
            shared_state.slot_now = slot_now() if slot_now is not None else None
            if first:
                first = False
                automation.turned_on = automation.turned_off = False  # (start-up does the same check, just below)
                # Inside a slot of the schedule (on), or a car slot (which runs with it off too)
                since = automation.in_plug_window() or automation.in_charge_window()
                waiting = automation.plug_at is not None and automation._clock() < automation.plug_at
                if since is None:
                    automation.plug_at = None
                elif not shared_state.plugged_in and not waiting and (why := automation.startup_plug_ok(since)):
                    automation.plug_at = None
                    logger.warning("Started inside what the schedule says is a plug-in (since %s), but %s: "
                                   "staying unplugged until its next time", since.strftime("%a %H:%M"), why)
                elif not shared_state.plugged_in and not waiting:
                    automation.plug_at = None
                    logger.info("Started inside a scheduled plug-in (since %s): plugging in", since.strftime("%a %H:%M"))
                    automation.last_run = {"entry_id": None, "action": "plug",
                                           "timestamp": _iso_from_epoch(automation._clock()), "startup": True}
                    await plug(source="schedule")
                    ready_pending = automation.ready_time and set_ready_time is not None
                elif shared_state.plugged_in:
                    automation.plug_at = None
                    # Still plugged in for it: the ready time is set again, as it may not have been
                    # (it failed before the restart, e.g. at its plug-in; the retries aren't kept), or
                    # it was restarted across the start of this slot (where two slots meet)
                    ready_pending = automation.ready_time and set_ready_time is not None
            if ready_pending:
                # HA (or the supplier's sensor) may not be there yet just after start-up
                last_try = automation._clock() - started >= STARTUP_READY_S
                result = await apply_ready_time(automation, set_ready_time, log_errors=last_try)
                ready_pending = bool(result.get("error")) and not last_try
            # The ready time failed to set: again, while it's plugged in for the same unplug
            rr = automation.ready_retry
            if rr and automation._clock() >= rr["at"]:
                nxt = automation.next_unplug(automation._now())
                if (automation.ready_time and set_ready_time is not None and shared_state.plugged_in
                        and nxt is not None and nxt.isoformat() == rr["unplug"]):
                    await apply_ready_time(automation, set_ready_time, retry=True)
                else:
                    automation.ready_retry = None
            # The schedule changed while plugged in for it (its unplug moved: a slot edited or
            # dragged, a saving session, the hours over removed...): the ready time follows
            rs = automation.ready_status
            if (automation.ready_time and set_ready_time is not None and shared_state.plugged_in
                    and not ready_pending and automation.ready_retry is None and rs and rs.get("unplug")
                    and (automation.in_plug_window() or automation.in_charge_window()) is not None):
                now_t = automation._now()
                nxt = automation.next_unplug(now_t)
                was = _parse_iso(rs["unplug"])
                # (not once the unplug it was set for has come: that unplug is due, and runs just
                # below; the next one after now is the next slot's, which it isn't plugged in for)
                if nxt is not None and was is not None and was > now_t \
                        and nxt.replace(second=0, microsecond=0) != was.replace(second=0, microsecond=0):
                    logger.info("Schedule: the unplug is now %s (was %s): setting the ready time again",
                                nxt.strftime("%a %H:%M"), was.strftime("%a %H:%M"))
                    await apply_ready_time(automation, set_ready_time)
            if automation.turned_on:
                # The schedule was just turned on: inside a slot (or a charge joined with one),
                # plugged in to its end, as at start-up; the ready time set to that end
                automation.turned_on = False
                since = automation.in_plug_window()
                if since is not None:
                    if not shared_state.plugged_in:
                        logger.info("Schedule turned on inside a plug-in (since %s): plugging in", since.strftime("%a %H:%M"))
                        await plug(source="schedule")
                    if automation.ready_time and set_ready_time is not None:
                        await apply_ready_time(automation, set_ready_time)
            if automation.started_now:
                # You changed the schedule so a slot has already started (its plug-in moved to before
                # now, or it was un-skipped while going): plugged in now, not at its next plug-in
                automation.started_now = False
                since = automation.in_plug_window()
                if since is not None and not shared_state.plugged_in:
                    logger.info("Schedule: a slot you changed started at %s: plugging in now", since.strftime("%a %H:%M"))
                    await plug(source="schedule")
                    if automation.ready_time and set_ready_time is not None:
                        await apply_ready_time(automation, set_ready_time)
            if automation.ended_now:
                # You changed the schedule so the slot going has ended (its end moved to before now,
                # skipped, deleted): unplugged now, unless a charge is going (on to its own end)
                automation.ended_now = False
                if shared_state.plugged_in and automation.in_plug_window() is None and automation.in_charge_window() is None:
                    logger.info("Schedule: the slot going was ended by a change: unplugging now")
                    automation.unplug_at = None
                    await unplug(source="schedule")
            if automation.turned_off:
                # The schedule was turned off while it had the car plugged in: unplugged, unless
                # a car slot is going now (separated from the slot it joined: on to its own end)
                automation.turned_off = False
                if shared_state.plugged_in:
                    since = automation.in_charge_window()
                    if since is None:
                        logger.info("Schedule turned off: unplugging (the schedule had it plugged in)")
                        automation.unplug_at = None
                        await unplug(source="schedule off")
                    else:
                        logger.info("Schedule turned off during a car slot (since %s): it carries on to its own end",
                                    since.strftime("%a %H:%M"))
                        if automation.ready_time and set_ready_time is not None:
                            await apply_ready_time(automation, set_ready_time)  # the charge's own end
            automation.mend_runaway(MEND_WAIT_S)
            due = automation.due()
            # Where two slots meet it carries on: no random delay for the plug-in there
            meets = {e["time"] for e in due if e.get("back_to_back") or e.get("carry_on")}
            for entry in due:
                if entry.get("carry_on"):
                    # Where two slots meet: it carries on plugged in (the plug-in only
                    # if it isn't, e.g. unplugged by hand), the ready time the last one's end
                    automation.plug_at = None
                    if entry["action"] == "unplug":
                        logger.info("Schedule: one slot ends and the next starts at %s: carrying on plugged in",
                                    entry["time"])
                        continue
                    automation.unplug_at = None
                    automation.last_run = {"entry_id": entry["id"], "action": "plug",
                                           "timestamp": _iso_from_epoch(automation._clock())}
                    if not shared_state.plugged_in:
                        logger.info("Schedule: plugging in at %s", entry["time"])
                        await plug(source="schedule")
                    if automation.ready_time and set_ready_time is not None:
                        await apply_ready_time(automation, set_ready_time)
                    continue
                if entry["action"] == "unplug" or entry.get("back_to_back"):
                    automation.plug_at = None  # a plug-in still waiting out its delay is overtaken
                elif entry["time"] not in meets and not shared_state.plugged_in:
                    # (already plugged in, e.g. by hand: nothing to wait for, just the ready time)
                    delay = automation.start_delay_s(entry, automation._now())
                    if delay >= 1:
                        automation.plug_at = automation._clock() + delay
                        logger.info("Schedule: plug-in at %s, after a random delay of %d min %02d s (at %s)",
                                    entry["time"], delay // 60, delay % 60,
                                    datetime.datetime.fromtimestamp(automation.plug_at).strftime("%H:%M:%S"))
                        continue
                automation.last_run = {
                    "entry_id": entry["id"], "action": entry["action"],
                    "timestamp": _iso_from_epoch(automation._clock()),
                }
                if entry["action"] == "unplug" and not entry.get("back_to_back"):
                    automation._save()  # (kept: see startup_plug_ok)
                if entry.get("back_to_back"):
                    # Where two slots meet: a fresh charge for the next one
                    automation.unplug_at = None
                    off = automation.replug.get("off_s", REPLUG_WAIT_S)
                    logger.info("Schedule: one slot ends and the next starts at %s: unplugging, "
                                "plugging back in after %d s", entry["time"], off)
                    await unplug(source="schedule")
                    await asyncio.sleep(off)
                elif entry["action"] == "plug":
                    automation.unplug_at = None  # a waiting unplug is overtaken
                    logger.info("Schedule: plugging in at %s", entry["time"])
                    await plug(source="schedule")
                    if automation.ready_time and set_ready_time is not None:
                        await apply_ready_time(automation, set_ready_time)
                elif ((automation.ready_time or entry.get("source") in AUTO_SOURCES)
                      and automation.unplug_wait_s and shared_state.transaction_id is not None):
                    # Give the supplier a chance to end the session itself
                    automation.unplug_at = automation._clock() + automation.unplug_wait_s
                    logger.info("Schedule: unplug at %s, waiting up to %d s for the supplier to stop the session",
                                entry["time"], automation.unplug_wait_s)
                else:
                    logger.info("Schedule: unplugging at %s", entry["time"])
                    await unplug(source="schedule")
            if automation.plug_at is not None:
                # A plug-in waiting out its random delay: not if the slot's over (or skipped, or
                # the schedule's off) or it's plugged in already; with the delay turned off, now
                if automation.in_plug_window() is None:
                    logger.info("Schedule: the slot ended during the random delay: not plugging in")
                    automation.plug_at = None
                elif shared_state.plugged_in:
                    # Plugged in meanwhile (by hand, Home Assistant...): the ready time is still this slot's
                    automation.plug_at = None
                    if automation.ready_time and set_ready_time is not None:
                        await apply_ready_time(automation, set_ready_time)
                elif automation._clock() >= automation.plug_at or not automation.start_delay["enabled"]:
                    automation.plug_at = None
                    automation.unplug_at = None
                    automation.last_run = {"entry_id": None, "action": "plug",
                                           "timestamp": _iso_from_epoch(automation._clock()), "delayed": True}
                    logger.info("Schedule: plugging in (after the random delay)")
                    await plug(source="schedule")
                    if automation.ready_time and set_ready_time is not None:
                        await apply_ready_time(automation, set_ready_time)
            for start in automation.block_starts_due():
                # In case it's plugged in by hand (or from Home Assistant): nothing
                # charges in an off-peak time. Not while the schedule's own unplug is waiting
                # for the supplier to stop the session (e.g. a slot ending as it starts):
                # that unplugs it, within unplug_wait_s
                if shared_state.plugged_in and automation.unplug_at is None:
                    logger.info("Off-peak time from %s: unplugging", start.strftime("%H:%M"))
                    await unplug(source="off-peak time")
                elif shared_state.plugged_in:
                    logger.info("Off-peak time from %s: the schedule's unplug is already waiting for the "
                                "supplier to stop the session", start.strftime("%H:%M"))
            if automation.unplug_at is not None:
                going = automation.in_plug_window() if automation.schedule_enabled else automation.in_charge_window()
                if going is not None and shared_state.plugged_in:
                    # e.g. Charge now pressed while it was waiting: that has the car plugged in now
                    logger.info("Schedule: plugged in again since (from %s): not unplugging", going.strftime("%H:%M"))
                    automation.unplug_at = None
                elif not shared_state.plugged_in:
                    automation.unplug_at = None  # unplugged meanwhile
                elif shared_state.transaction_id is None:
                    logger.info("Schedule: the supplier stopped the session, unplugging")
                    automation.unplug_at = None
                    await unplug(source="schedule")
                elif automation._clock() >= automation.unplug_at:
                    logger.info("Schedule: the supplier didn't stop the session within %d s, unplugging",
                                automation.unplug_wait_s)
                    automation.unplug_at = None
                    await unplug(source="schedule")
            automation.update_plan_check(supplier_plan() if supplier_plan is not None else None,
                                         plugged_in=bool(shared_state.plugged_in))
            if automation.replug_due(
                # Plugged In and waiting (Preparing, or Finishing after your supplier stopped a
                # session); not e.g. Unavailable
                plugged_in=bool(shared_state.plugged_in) and str(getattr(shared_state.state, "value", shared_state.state))
                in ("Preparing", "Finishing"),
                in_session=shared_state.transaction_id is not None,
                connected=bool(shared_state.connected_to_server),
                # Your supplier has slots, planned or running: leave it to them (no re-plug)
                scheduled=bool(shared_state.scheduled) or bool(shared_state.slot_now),
                slot_now=shared_state.slot_now,
            ):
                automation.publish(shared_state)
                await automation.run_replug(unplug, plug)
            automation.publish(shared_state)
            automation.save_runtime()
        except asyncio.CancelledError:
            raise
        except Exception:
            logger.warning("Automation cycle failed", exc_info=True)
        wait = tick_s
        if automation.unplug_at is not None:
            wait = min(tick_s, PENDING_TICK_S)
        if automation.plug_at is not None:
            wait = min(wait, max(PENDING_TICK_S, automation.plug_at - automation._clock()))
        await asyncio.sleep(wait)
