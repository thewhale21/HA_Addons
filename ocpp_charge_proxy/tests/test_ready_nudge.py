"""Ready time nudge (src/ready_nudge.py), 2.135.0: after a mid-plan stop (Octopus, 14 Dec 2026: an
11:30 ready time, stopped at 11:02 with its plan still charging), the ready time goes to 12:00 and,
once its plan has changed, back to 11:30."""
import asyncio
import datetime
import logging

from src import ready_nudge
from src.ready_nudge import ReadyNudge, next_at

LOCAL = datetime.datetime(2026, 12, 14, 11, 2, 54).astimezone()
T0 = LOCAL.timestamp()


def _run(coro):
    return asyncio.new_event_loop().run_until_complete(coro)


class Clock:
    def __init__(self, t):
        self.t = t

    def __call__(self):
        return self.t


class Supplier:
    """The supplier's ready time setting (30-minute steps, as Octopus) and its plan."""

    def __init__(self, ready="11:30", allowed=None, fail=0, error=None):
        self.ready = ready
        self.allowed = allowed or [f"{h:02d}:{m:02d}" for h in range(24) for m in (0, 30)]
        self.plan = [("10:00", "11:30", "SMART")]
        self.plugged = True
        self.calls = []
        self.fail = fail
        self.error = error

    async def set_ready(self, unplug):
        self.calls.append(unplug)
        if self.error:
            return {"error": self.error, "permanent": True}
        if self.fail:
            self.fail -= 1
            return {"error": "Home Assistant refused the ready time: offline"}
        ok = [a for a in self.allowed if a <= unplug.strftime("%H:%M")]
        if not ok:
            return {"error": "none before the unplug"}
        self.ready = ok[-1]
        return {"ready": self.ready}

    def nudge(self, tmp_path, clock, notes=None, enabled=True):
        return ReadyNudge(str(tmp_path), clock, set_ready=self.set_ready, current=lambda: self.ready,
                          plan_sig=lambda: self.plan, plugged=lambda: self.plugged,
                          enabled=lambda: enabled, note=(notes.append if notes is not None else None))


def test_next_at_is_today_else_tomorrow():
    assert next_at("11:30", LOCAL).strftime("%d %H:%M") == "14 11:30"
    assert next_at("11:00", LOCAL).strftime("%d %H:%M") == "15 11:00"


def test_moved_30_min_later_then_put_back_once_its_plan_changes(tmp_path, caplog):
    caplog.set_level(logging.INFO)
    clock, sup, notes = Clock(T0), Supplier(), []
    n = sup.nudge(tmp_path, clock, notes)
    _run(n.stopped())
    assert sup.ready == "12:00" and n.active
    assert sup.calls[0].strftime("%H:%M") == "12:00"
    assert "moved from 11:30 to 12:00" in caplog.text
    assert notes[-1]["ready_time"] == "moved from 11:30 to 12:00"
    # the plan check sees the ready time it was
    assert n.shown_ready("12:00:00") == "11:30" and n.shown_ready("10:00") == "10:00"
    # no change yet: kept
    clock.t += 120
    _run(n.tick())
    assert sup.ready == "12:00"
    # its plan changes early on: still kept the first 5 minutes
    sup.plan = [("11:30", "12:00", "SMART")]
    _run(n.tick())
    assert sup.ready == "12:00"
    clock.t = T0 + ready_nudge.HOLD_MIN_S
    _run(n.tick())
    assert sup.ready == "11:30" and not n.active
    assert sup.calls[-1].strftime("%d %H:%M") == "14 11:30"
    assert "put back to 11:30 (its plan changed" in caplog.text
    assert notes[-1]["ready_time"] == "put back to 11:30 (its plan changed)"
    assert n.shown_ready("11:30:00") == "11:30:00"
    # once per stop: nothing more
    clock.t += 600
    _run(n.tick())
    assert len(sup.calls) == 2


def test_put_back_after_30_min_without_a_plan_change(tmp_path):
    clock, sup = Clock(T0), Supplier()
    n = sup.nudge(tmp_path, clock)
    _run(n.stopped())
    clock.t = T0 + ready_nudge.HOLD_MAX_S - 30
    _run(n.tick())
    assert sup.ready == "12:00"
    clock.t = T0 + ready_nudge.HOLD_MAX_S
    _run(n.tick())
    # (past 11:30 by then: put back as tomorrow's 11:30, the same setting)
    assert sup.ready == "11:30" and sup.calls[-1].strftime("%d %H:%M") == "15 11:30"


def test_put_back_at_once_when_unplugged(tmp_path):
    clock, sup = Clock(T0), Supplier()
    n = sup.nudge(tmp_path, clock)
    _run(n.stopped())
    clock.t += 30
    sup.plugged = False
    _run(n.tick())
    assert sup.ready == "11:30" and not n.active


def test_changed_meanwhile_is_left_as_it_is(tmp_path, caplog):
    caplog.set_level(logging.INFO)
    clock, sup = Clock(T0), Supplier()
    n = sup.nudge(tmp_path, clock)
    _run(n.stopped())
    sup.ready = "08:00"  # changed in the Octopus app
    clock.t += ready_nudge.HOLD_MAX_S
    _run(n.tick())
    assert sup.ready == "08:00" and len(sup.calls) == 1 and not n.active
    assert "left as it is" in caplog.text


def test_not_moved_when_off_unknown_far_off_or_read_only(tmp_path):
    clock = Clock(T0)
    sup = Supplier()
    _run(sup.nudge(tmp_path / "a", clock, enabled=False).stopped())
    assert sup.calls == []
    sup = Supplier(ready=None)
    _run(sup.nudge(tmp_path / "b", clock).stopped())
    assert sup.calls == []
    sup = Supplier(ready="23:30")  # not this stretch's
    _run(sup.nudge(tmp_path / "c", clock).stopped())
    assert sup.calls == []
    sup, notes = Supplier(error="Read only: not set"), []
    n = sup.nudge(tmp_path / "d", clock, notes)
    _run(n.stopped())
    assert not n.active and notes[-1]["ready_time"] == "not moved: Read only: not set"


def test_not_moved_when_nothing_later_is_accepted(tmp_path):
    """EDF: 04:00 to 11:00 only; with 11:00 set there's nothing later."""
    sup = Supplier(ready="11:00", allowed=[f"{h:02d}:{m:02d}" for h in range(4, 11) for m in (0, 30)] + ["11:00"])
    n = sup.nudge(tmp_path, Clock(LOCAL.replace(hour=10, minute=40).timestamp()))
    _run(n.stopped())
    assert sup.ready == "11:00" and not n.active


def test_kept_across_a_restart(tmp_path):
    clock, sup = Clock(T0), Supplier()
    _run(sup.nudge(tmp_path, clock).stopped())
    n = sup.nudge(tmp_path, clock)  # restarted
    assert n.active and n.info()["original"] == "11:30" and n.info()["set"] == "12:00"
    sup.plan = [("11:30", "12:00", "SMART")]
    clock.t += ready_nudge.HOLD_MIN_S
    _run(n.tick())
    assert sup.ready == "11:30"
    assert not sup.nudge(tmp_path, clock).active


def test_put_back_retried_then_a_warning(tmp_path, caplog):
    clock, sup = Clock(T0), Supplier()
    n = sup.nudge(tmp_path, clock)
    _run(n.stopped())
    sup.fail = 99
    sup.plugged = False
    for _ in range(ready_nudge.TRIES):
        _run(n.tick())
        clock.t += ready_nudge.RETRY_S
    assert not n.active
    assert "Couldn't put your supplier's ready time back to 11:30" in caplog.text
    assert len(sup.calls) == 1 + ready_nudge.TRIES


def test_stop_watch_notes_go_on_the_latest_stop(tmp_path):
    from src.stop_watch import StopWatch
    sw = StopWatch(str(tmp_path), clock=lambda: T0)
    sw.note({"ready_time": "x"})  # (no stop yet: nothing)
    sw.supplier_stopped({})
    sw.note({"ready_time": "moved from 11:30 to 12:00"})
    assert sw.stops[-1]["followups"] == [{"ready_time": "moved from 11:30 to 12:00"}]
    assert StopWatch(str(tmp_path)).stops[-1]["followups"][-1]["ready_time"] == "moved from 11:30 to 12:00"
    assert sw.info()["ready_moved"] is None


def test_the_plan_check_takes_slots_to_the_moved_time_as_to_the_original(tmp_path):
    """2.139.1 (16 Dec): moved to 11:30, Octopus planned 09:01–11:30 and the plan check said it was past
    the schedule's 11:00 unplug. While moved, a slot ending after the original time, up to the moved
    one, is shown to it as ending at the original; one past the moved time isn't."""
    local = datetime.datetime(2026, 12, 16, 10, 2, 43).astimezone()
    clock, sup = Clock(local.timestamp()), Supplier(ready="11:00")
    n = sup.nudge(tmp_path, clock)
    _run(n.stopped())
    assert sup.ready == "11:30"
    at = lambda h, m: local.replace(hour=h, minute=m, second=0).isoformat()
    slots = [{"start": at(9, 1), "end": at(10, 0)}, {"start": at(10, 5), "end": at(11, 30)}, {"start": at(11, 30), "end": at(12, 0)}]
    shown = n.shown_slots(slots)
    assert shown[0] == slots[0] and shown[2] == slots[2]
    assert datetime.datetime.fromisoformat(shown[1]["end"]) == local.replace(hour=11, minute=0, second=0)
    clock.t += ready_nudge.HOLD_MAX_S
    _run(n.tick())
    assert not n.active and n.shown_slots(slots) == shown  # (put back: till it plans again)
    sup.plan = [("10:05", "11:00", "SMART")]
    assert n.shown_slots(slots) == slots


def test_after_putting_it_back_its_plan_to_the_moved_time_isnt_a_problem(tmp_path):
    """2.143.1 (19 Dec): moved from 20:30 to 21:00, Octopus planned 19:01–21:00 (its plan changed),
    so it was put back to 20:30, and the plan check at once warned the slot ran past the schedule's
    20:30 unplug: its plan was still the one for 21:00. Taken as ending at 20:30 till it plans again
    (its plan changes) or AFTER_MAX_S; not after unplugging."""
    local = datetime.datetime(2026, 12, 19, 20, 0, 35).astimezone()
    clock, sup = Clock(local.timestamp()), Supplier(ready="20:30")
    sup.plan = [("19:01", "20:30", "SMART")]
    n = sup.nudge(tmp_path, clock)
    _run(n.stopped())
    assert sup.ready == "21:00"
    at = lambda h, m: local.replace(hour=h, minute=m, second=0).isoformat()
    slots = [{"start": at(19, 1), "end": at(21, 0)}]
    want = [{"start": at(19, 1), "end": local.replace(hour=20, minute=30, second=0).isoformat()}]
    sup.plan = [("19:01", "21:00", "SMART")]
    clock.t += ready_nudge.HOLD_MIN_S + 23
    _run(n.tick())
    assert sup.ready == "20:30" and not n.active
    assert n.shown_slots(slots) == want  # (its plan for 21:00, still)
    clock.t += 60
    assert n.shown_slots(slots) == want
    sup.plan = [("19:01", "20:30", "SMART")]  # planned again
    assert n.shown_slots(slots) == slots and n.after is None
    # ...or AFTER_MAX_S at most
    _run(n.stopped()); sup.plan = [("19:01", "21:00", "SMART")]
    clock.t += ready_nudge.HOLD_MIN_S
    _run(n.tick())
    assert n.shown_slots(slots) == want
    clock.t += ready_nudge.AFTER_MAX_S
    assert n.shown_slots(slots) == slots
    # ...and not after unplugging
    _run(n.stopped()); sup.plugged = False
    _run(n.tick())
    assert n.after is None and n.shown_slots(slots) == slots


def test_the_plan_checks_view_after_putting_it_back(tmp_path):
    """2.145.2 (23 Dec): moved from 14:30 to 15:00, Octopus planned 14:03–15:00, put back at 14:06:50, and
    a second later the plan check warned the slot ran past the 14:30 unplug. Through what the add-on
    itself uses (shown_plan) and the check as it is, until Octopus planned again at 14:10."""
    local = datetime.datetime(2026, 12, 23, 14, 1, 40).astimezone()
    clock, sup = Clock(local.timestamp()), Supplier(ready="14:30")
    sup.plan = [("14:00", "14:30", "SMART")]
    n = sup.nudge(tmp_path, clock)
    at = lambda h, m: local.replace(hour=h, minute=m, second=0).isoformat()
    plan = lambda end: {"found": True, "supplier_ready": sup.ready, "slots": [{"start": at(14, 3), "end": end}]}
    same = lambda got, h, m: datetime.datetime.fromisoformat(got["slots"][0]["end"]) == local.replace(hour=h, minute=m, second=0)
    assert n.shown_plan(plan(at(15, 0))) == plan(at(15, 0))  # (nothing moved: as it is)
    _run(n.stopped())
    assert n.shown_plan(plan(at(15, 0)))["supplier_ready"] == "14:30" and same(n.shown_plan(plan(at(15, 0))), 14, 30)
    sup.plan = [("14:03", "15:00", "SMART")]
    clock.t += 310
    _run(n.tick())
    assert sup.ready == "14:30" and not n.active
    assert same(n.shown_plan(plan(at(15, 0))), 14, 30)  # (just put back: it warned here)
    assert same(n.shown_plan(plan(at(15, 30))), 15, 30)  # (past the moved time too: a real one)
    assert n.shown_plan({"found": False}) == {"found": False}
    sup.plan = [("14:09", "14:30", "SMART")]
    assert same(n.shown_plan(plan(at(15, 0))), 15, 0)


def test_the_add_on_uses_it():
    import inspect
    from src import __main__ as main
    assert "nudge.shown_plan(ha_link.supplier_plan())" in inspect.getsource(main)
