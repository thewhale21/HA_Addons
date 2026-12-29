"""2.148.0: restarts, edits and the clocks changing at awkward times."""
import datetime
import zoneinfo

from src.automation import CHARGE_NOW_SOURCE, Automation, ReplugOptions

LONDON = zoneinfo.ZoneInfo("Europe/London")
DAILY = list(range(7))


def _at(day, h, m=0, month=11):
    t = datetime.datetime(2026, month, day, h, m, tzinfo=LONDON)
    return t.replace(tzinfo=datetime.timezone(t.utcoffset()))


class _Clock:
    def __init__(self, t):
        self.t = t


def _automation(t, slots, path=None, **schedule):
    clock = _Clock(t)

    def localize(naive):
        x = naive.replace(tzinfo=LONDON)
        return x.replace(tzinfo=datetime.timezone(x.utcoffset()))

    def now():
        x = clock.t.astimezone(LONDON)
        return x.replace(tzinfo=datetime.timezone(x.utcoffset()))
    a = Automation(path, ReplugOptions(), now=now, clock=lambda: clock.t.timestamp(), localize=localize)
    if slots is not None:
        a.set_schedule(enabled=True, entries=[{"time": x, "action": act, "days": DAILY} for s in slots
                                              for x, act in zip(s, ("plug", "unplug"))], **schedule)
    return a, clock


def _windows(a, day):
    return [(x.strftime("%H:%M"), y.strftime("%H:%M")) for x, y in a.windows() if x.day == day]


def _session(day, h, m=0, mins=60):
    s = _at(day, h, m)
    return [{"start": s, "end": s + datetime.timedelta(minutes=mins), "summary": "S"}]


def test_a_restart_after_a_charge_that_ended_with_your_slot_doesnt_plug_in(tmp_path):
    """The charge before a saving session, joined to your slot, has no unplug of its own: hours later it
    still looked as if it was going, so a restart plugged the car in."""
    a, clock = _automation(_at(5, 8), [("11:00", "14:00")], str(tmp_path))
    a.sync_saving_sessions(_session(5, 11), False, None, None, "Octopus", 2.0)
    assert _windows(a, 5) == [("09:00", "14:00")]
    clock.t = _at(5, 10)
    assert a.in_charge_window() == _at(5, 9)
    clock.t = _at(5, 17)
    again, _ = _automation(clock.t, None, str(tmp_path))
    assert again.in_plug_window() is None and again.in_charge_window() is None


def test_a_slot_changed_after_a_saving_session_moved_it():
    """That day kept the old slot's times, and the new ones were skipped."""
    for change, after in ((lambda e: {**e, "time": {"10:00": "14:00", "12:00": "16:00"}[e["time"]]}, [("14:00", "16:00")]),
                          (lambda e: None, []),
                          (lambda e: {**e, "days": [5]}, []),
                          (lambda e: {**e, "time": {"12:00": "13:00"}.get(e["time"], e["time"])},
                           [("08:30", "10:00"), ("11:30", "13:00")])):
        a, clock = _automation(_at(5, 9), [("10:00", "12:00")])
        a.sync_saving_sessions(_session(6, 10, mins=90), True, None, None, "Octopus")
        assert _windows(a, 6) == [("08:30", "10:00"), ("11:30", "12:00")]
        edited = [change(dict(e)) if not e.get("date") else e for e in a.entries]
        a.set_schedule(entries=[e for e in edited if e])
        a.sync_saving_sessions(_session(6, 10, mins=90), True, None, None, "Octopus")
        assert _windows(a, 6) == after
        a.sync_saving_sessions(_session(6, 10, mins=90), True, None, None, "Octopus")
        assert _windows(a, 6) == after  # (settled)


def test_a_moved_slot_you_change_yourself_is_left_alone():
    a, clock = _automation(_at(5, 9), [("10:00", "12:00")])
    a.sync_saving_sessions(_session(6, 10, mins=90), True, None, None, "Octopus")
    a.set_schedule(entries=[{**e, "time": "08:00"} if e.get("date") and e["time"] == "08:30" else e for e in a.entries])
    a.sync_saving_sessions(_session(6, 10, mins=90), True, None, None, "Octopus")
    assert _windows(a, 6) == [("08:00", "10:00"), ("11:30", "12:00")]


def test_charge_now_on_the_night_the_clocks_go_forward():
    """Its unplug was an hour early (before its plug-in back, with an off-peak time in between)."""
    a, clock = _automation(_at(28, 22, 10, month=3), [])
    a.plan_auto_plug(240, None, None, "Octopus", CHARGE_NOW_SOURCE)
    hours = [(y - x).total_seconds() / 3600 for x, y in a.windows()]
    assert len(hours) == 1 and 4 <= hours[0] <= 4.5
    a, clock = _automation(_at(28, 22, 10, month=3), [], blocks=[{"start": "00:00", "end": "05:00", "days": DAILY}])
    a.plan_auto_plug(360, None, None, "Octopus", CHARGE_NOW_SOURCE)
    assert [(x.strftime("%H:%M"), y.strftime("%H:%M")) for x, y in a.windows()] == [("22:10", "00:00"), ("05:00", "05:30")]


def test_saving_sessions_turned_off_just_as_the_charge_before_one_ends():
    a, clock = _automation(_at(5, 9), [])
    a.sync_saving_sessions(_session(5, 17), False, None, None, "Octopus", 2.0)
    clock.t = _at(5, 17) + datetime.timedelta(seconds=5)
    a.clear_saving_sessions()
    assert a.ended_now  # (its unplug went with it, before it had run)


def test_an_end_that_keeps_being_taken_out_again_isnt_fought_over():
    """The plan made again takes the unplug out: it's given one twice, not planned again and again."""
    a, clock = _automation(_at(5, 9), [("17:00", "19:00")])
    skips = [{"entry_id": e["id"], "date": "2026-11-05"} for e in a.entries if e["action"] == "unplug"]
    mended = 0
    for _ in range(10):
        a.skips, a.entries = list(skips), [e for e in a.entries if not e.get("date")]
        mended += a.mend_runaway()
    assert mended == 2


def test_a_slot_deleted_after_a_charge_that_ended_with_it_doesnt_plug_in():
    """The charge had joined the slot, its own unplug left out: with the slot gone it looked as if it was still going."""
    a, clock = _automation(_at(5, 9), [("14:00", "15:00")])
    a.plan_auto_plug(5 * 60 + 30, None, None, "Octopus", CHARGE_NOW_SOURCE)  # 09:00-14:30
    assert _windows(a, 5) == [("09:00", "15:00")]
    clock.t = _at(5, 14, 45)
    assert a.in_plug_window()
    clock.t = _at(5, 18, 40)
    a.set_schedule(entries=[e for e in a.entries if e.get("date")])
    assert a.in_plug_window() is None and not a.started_now


def test_a_charge_now_while_one_before_a_session_is_to_come():
    """The charge before a session, in your slot, kept its own end when another charge was added."""
    a, clock = _automation(_at(5, 23, 15), [("12:00", "12:30")])
    a.sync_saving_sessions(_session(6, 13), False, None, None, "Octopus", 1.0)
    assert _windows(a, 6) == [("12:00", "13:00")]
    a.plan_auto_plug(60, None, None, "Octopus", CHARGE_NOW_SOURCE)
    a._rejoin_charges()
    assert _windows(a, 6) == [("12:00", "13:00")]


def test_a_charge_before_a_session_on_the_day_the_clocks_go_forward():
    """It skipped the wrong day's unplug of the slot it joined."""
    a, clock = _automation(_at(28, 20, month=3), [("22:00", "23:00")])
    a.sync_saving_sessions([{"start": _at(29, 2, month=3), "end": _at(29, 3, month=3), "summary": "S"}], False, None, None, "Octopus", 2.0)
    assert [(x.strftime("%a %H:%M"), y.strftime("%a %H:%M")) for x, y in a.windows() if y > _at(28, 20, month=3)][:2] == [
        ("Sat 22:00", "Sun 02:00"), ("Sun 22:00", "Sun 23:00")]


def test_your_slot_a_block_joined_counts_as_itself_with_the_schedule_off():
    """With the schedule off your slot, its unplug left out to join a block, counted as days on end in the daily limit."""
    a, clock = _automation(_at(5, 8), [("08:30", "09:00")])
    slot = next(e for e in a.entries if e["action"] == "unplug")
    a.auto_plan = {"changes": {"added": [], "skips": [{"entry_id": slot["id"], "date": "2026-11-05"}]}, "charge": []}
    a.skips = [{"entry_id": slot["id"], "date": "2026-11-05"}]
    a.schedule_enabled = False
    assert (_at(5, 8, 30), _at(5, 9)) in a._as_if_on()[0]


def test_the_schedule_turned_off_during_a_charge_joined_to_your_slot_still_ends():
    """With the schedule off your slot's unplug doesn't run: the charge before the session has its own kept."""
    a, clock = _automation(_at(5, 8), [("11:00", "14:00")])
    a.sync_saving_sessions(_session(5, 11), False, None, None, "Octopus", 2.0)
    clock.t = _at(5, 10)
    a.set_schedule(enabled=False)
    assert a.in_charge_window() == _at(5, 9) and a.next_unplug(clock.t) == _at(5, 11)
    clock.t = _at(5, 11, 1)
    assert a.in_charge_window() is None


def test_a_long_plan_joined_to_a_charge_isnt_taken_for_a_runaway():
    a, clock = _automation(_at(5, 5, 30), [("14:00", "14:30")])
    a.plan_auto_plug(6 * 60, None, None, "Octopus", CHARGE_NOW_SOURCE)
    clock.t = _at(5, 10, 20)
    t = _at(5, 0)
    rates = [(t + k * datetime.timedelta(minutes=30), t + (k + 1) * datetime.timedelta(minutes=30), 5.0 if 23 <= k < 46 else 20.0, False)
             for k in range(48)]
    a.sync_auto_schedule([], rates, 23)
    assert _windows(a, 5) == [("05:30", "23:00")] and not a.mend_runaway()


def test_saving_sessions_turned_off_with_a_charge_joined_to_what_one_moved():
    """2.148.1: the charge keeps its own end: what it had joined went with the sessions."""
    a, clock = _automation(_at(5, 9), [("16:00", "22:00")])
    a.set_skips([{"entry_id": e["id"], "date": "2026-11-05"} for e in a.entries], True)
    clock.t = _at(5, 14, 55)
    a.sync_saving_sessions(_session(5, 18), True, None, None, "Octopus", 2.0)
    a.plan_auto_plug(120, None, None, "Octopus", CHARGE_NOW_SOURCE)
    a.clear_saving_sessions()
    assert _windows(a, 5) == [("14:55", "17:00")]


def test_a_slot_moved_while_a_block_is_joined_to_it_and_a_charge_goes():
    """2.148.1: the block's skip of the slot's unplug made it look as if it ran on to the next day, with the charge in it."""
    a, clock = _automation(_at(5, 12, 55), [("12:00", "12:30")])
    slot = {e["action"]: e["id"] for e in a.entries}
    skip = [{"entry_id": slot["unplug"], "date": "2026-11-05"}]
    a.plan_auto_plug(180, None, None, "Octopus", CHARGE_NOW_SOURCE)
    a.auto_plan = {"changes": {"added": [], "skips": list(skip)}, "charge": []}
    a.skips = a.skips + skip
    a.set_schedule(entries=[{**e, "time": "11:30"} if e["id"] == slot["plug"] else e for e in a.entries])
    assert a.next_unplug(clock.t) == _at(5, 16)


def test_a_split_left_at_the_limits_reset_is_taken_out():
    """2.148.1: with nothing plugged in as it comes, its plug-in had nothing to end it."""
    a, clock = _automation(_at(5, 9), [("17:00", "19:00")])
    a.limit_reset = "12:00"
    pair = [{"time": "12:00", "action": x, "date": "2026-11-06", "source": CHARGE_NOW_SOURCE} for x in ("unplug", "plug")]
    a.set_schedule(entries=a.entries + pair)
    assert _windows(a, 6) == [("17:00", "19:00")]
    # ...but not one splitting a slot that does run across it
    a, clock = _automation(_at(5, 9), [("11:00", "13:00")])
    a.limit_reset = "12:00"
    a.set_schedule(entries=a.entries + pair)
    assert _windows(a, 6) == [("11:00", "12:00"), ("12:00", "13:00")]


def test_the_schedule_turned_off_with_a_slot_a_session_moved_to_meet_a_charge():
    """2.148.1: that slot's unplug ended the charge, and doesn't run with the schedule off: it ran on for good."""
    a, clock = _automation(_at(3, 12, 25), [("17:00", "18:00"), ("18:00", "19:30")])
    a.plan_auto_plug(180, None, None, "Octopus", CHARGE_NOW_SOURCE)
    a.sync_saving_sessions(_session(3, 16, mins=90), True, None, None, "Octopus")
    a.set_schedule(enabled=False)
    clock.t = _at(3, 15, 45)
    assert a.in_charge_window() is None and [y for x, y in a.windows() if x.day == 3] == [_at(3, 15, 30)]


def test_a_block_that_runs_into_the_charge_before_a_session_with_the_schedule_off():
    """2.148.1: it was unplugged where they meet (2.148.0), and the charge before the session didn't happen."""
    a, clock = _automation(_at(5, 8), [])
    a.set_schedule(enabled=False)
    a.sync_saving_sessions(_session(5, 12), False, None, None, "Octopus", 2.0)
    changes = {"added": [], "skips": []}
    a.auto_plan = {"changes": changes, "charge": []}
    a._apply_auto([(_at(5, 9), _at(5, 10))], changes)
    assert _windows(a, 5) == [("09:00", "12:00")]


def test_a_longer_charge_now_over_your_slots_isnt_cut_short_by_them():
    """2.148.2: replacing Charge now with one over your slots, their unplugs were put back (2.148.1)."""
    a, clock = _automation(_at(4, 20, 54), [("21:30", "01:00"), ("02:30", "03:00")])
    a.plan_auto_plug(4 * 60, None, None, "Octopus", CHARGE_NOW_SOURCE)
    clock.t = _at(4, 23, 30)
    a.plan_auto_plug(5 * 60, None, None, "Octopus", CHARGE_NOW_SOURCE)
    a._release_joins()
    assert a.next_unplug(clock.t) == _at(5, 4, 30)


def test_charge_now_while_a_slots_unplug_is_waiting_for_the_supplier():
    """2.148.2: it was unplugged all the same when the wait was over."""
    import asyncio
    import types

    from src.automation import loop
    a, clock = _automation(_at(5, 9), [("09:30", "10:00")])
    clock.t = _at(5, 10, 0) + datetime.timedelta(seconds=30)
    a.unplug_at = clock.t.timestamp() + 60
    a.plan_auto_plug(120, None, None, "Octopus", CHARGE_NOW_SOURCE)
    calls = []

    async def unplug(source=None):
        calls.append(source)

    async def sleep(s):
        clock.t += datetime.timedelta(seconds=max(s, 5))
        if clock.t > _at(5, 10, 10):
            raise asyncio.CancelledError
    state = types.SimpleNamespace(plugged_in=True, transaction_id=5, state="Charging", connected_to_server=True)
    real = loop.asyncio
    loop.asyncio = types.SimpleNamespace(sleep=sleep, CancelledError=asyncio.CancelledError)
    try:
        asyncio.new_event_loop().run_until_complete(loop.automation_loop(a, state, unplug, unplug))
    except asyncio.CancelledError:
        pass
    finally:
        loop.asyncio = real
    assert calls == [] and a.unplug_at is None
