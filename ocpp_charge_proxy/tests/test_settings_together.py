"""2.147.0: found by running thousands of random days (settings changed at random times, each step checked:
the car's plugged in when the schedule says so, no limit day goes over, turning everything off puts it all
back)."""
import datetime
import zoneinfo

from src.automation import AUTO_SOURCE, CHARGE_NOW_SOURCE, Automation, ReplugOptions
from tests.test_auto_schedule import D, WEEK, _auto, at, user_exp

LONDON = zoneinfo.ZoneInfo("Europe/London")


def _session(h, day=0, hours=1):
    return [{"start": at(h, 0, day), "end": at(h + hours, 0, day), "summary": "Saving session"}]


def test_saving_sessions_turned_off_during_the_charge_before_one():
    """The charge before a session is taken out: the car's unplugged, not left until the next unplug."""
    a, clock = _auto(at(9))
    a.set_schedule(enabled=True, entries=[], blocks=[])
    a.sync_saving_sessions(_session(17), True, None, None, "Octopus", 2.0)
    clock.dt = at(16)
    assert a.in_plug_window()
    a.clear_saving_sessions()
    assert a.ended_now and a.in_plug_window() is None
    # ...and so it is when just that session's cancelled
    a, clock = _auto(at(9))
    a.set_schedule(enabled=True, entries=[], blocks=[])
    a.sync_saving_sessions(_session(17), True, None, None, "Octopus", 2.0)
    clock.dt = at(16)
    a.sync_saving_sessions([], True, None, None, "Octopus", 2.0)
    assert a.ended_now


def test_the_automatic_schedule_turned_off_with_the_schedule_off():
    """Its blocks run with the schedule off too, so turning it off during one unplugs then as well."""
    a, clock = _auto(at(12, 25))
    a.set_schedule(enabled=False, entries=[], blocks=[])
    a.sync_auto_schedule([], user_exp(), 12)
    clock.dt = at(13)
    assert a.in_charge_window()
    a.clear_auto_schedule()
    assert a.ended_now and a.in_charge_window() is None
    # Turned off just as one ends: its unplug went with it, before it ran
    a, clock = _auto(at(12, 25))
    a.set_schedule(enabled=True, entries=[], blocks=[])
    a.sync_auto_schedule([], user_exp(), 12)
    clock.dt = at(15) + datetime.timedelta(seconds=5)
    a.clear_auto_schedule()
    assert a.ended_now


def test_charge_now_asks_about_what_it_will_do():
    """A Charge now replaces the one there: what it said first joined the two."""
    a, clock = _auto(at(9))
    a.set_schedule(enabled=True, entries=[], blocks=[])
    a.plan_auto_plug(6 * 60, source=CHARGE_NOW_SOURCE)
    clock.dt = at(10)
    before = ([dict(e) for e in a.entries], list(a.skips))
    asked = a.plan_auto_plug(60, source=CHARGE_NOW_SOURCE, dry_run=True)
    assert (a.entries, a.skips) == before and not a.ended_now  # (only asked)
    assert asked["end"] == a.plan_auto_plug(60, source=CHARGE_NOW_SOURCE)["end"] == at(11).isoformat()


def test_a_charge_thats_over_isnt_joined_when_the_schedule_is_turned_on():
    """A charge the automatic schedule's block had joined on to looked as if it was still going a day later:
    turning the schedule on joined every slot since to it, and the car stayed plugged in through them all."""
    a, clock = _auto(at(9))
    a.set_schedule(enabled=True, blocks=[], entries=[{"time": "17:00", "action": "plug", "days": WEEK},
                                                     {"time": "19:00", "action": "unplug", "days": WEEK}])
    clock.dt = at(11, 30)
    a.plan_auto_plug(60, source=CHARGE_NOW_SOURCE)  # 11:30-12:30, then its block from 12:30
    clock.dt = at(11, 31)
    a.sync_auto_schedule([], user_exp(), 12)
    own = next(e for e in a.entries if e.get("source") == CHARGE_NOW_SOURCE and e["action"] == "unplug")
    assert any(k["entry_id"] == own["id"] for k in a.skips)  # (joined: its own unplug skipped)
    clock.dt = at(13)
    a.set_schedule(enabled=False)
    clock.dt = at(4, 0, 1)
    a.sync_saving_sessions(_session(12, 2), False, None, None, "Octopus", 2.0)  # (a charge days on, to end with)
    a.set_schedule(enabled=True)
    assert a.in_plug_window() is None
    assert [(x, y) for x, y in a.windows() if x < at(9, 0, 2) and y > at(4, 0, 1)] == [(at(17, 0, 1), at(19, 0, 1))]


def test_the_day_before_the_clocks_change():
    """Tomorrow's estimated rates were an hour out from when the clocks change."""
    day = datetime.datetime(2026, 3, 28, tzinfo=LONDON)
    now = [day.replace(hour=9)]

    def fixed(t):
        t = t.astimezone(LONDON)
        return t.replace(tzinfo=datetime.timezone(t.utcoffset()))
    a = Automation(None, ReplugOptions(), now=lambda: fixed(now[0]), clock=lambda: now[0].timestamp(),
                   localize=lambda n: fixed(n.replace(tzinfo=LONDON)))
    a.limit_reset = "12:00"
    a.set_schedule(enabled=True, entries=[], blocks=[])
    utc = datetime.timezone.utc
    rates = [(day.astimezone(utc) + datetime.timedelta(minutes=30 * k), day.astimezone(utc) + datetime.timedelta(minutes=30 * k + 30),
              5.0 + (k * 7) % 11, False) for k in range(48)]
    a.sync_auto_schedule([], rates, 12, cap_min=360)
    after = datetime.datetime(2026, 3, 29, 12, tzinfo=LONDON)
    plan = [(datetime.datetime.fromisoformat(x), datetime.datetime.fromisoformat(y)) for x, y in a.auto_plan["charge"]]
    assert all(x.utcoffset() == x.astimezone(LONDON).utcoffset() for x, _ in plan)
    # (what's in the schedule is what's planned, and within the limit)
    ran = sum((min(y, after + datetime.timedelta(days=1)) - x).total_seconds() for x, y in a.windows() if x >= after)
    assert 0 < ran <= 6 * 3600


def test_a_charge_joined_to_your_slot_moved_for_a_session_ends_with_the_schedule_off():
    a, clock = _auto(at(9))
    a.set_schedule(enabled=True, blocks=[], entries=[{"time": "09:00", "action": "plug", "days": WEEK},
                                                     {"time": "10:00", "action": "unplug", "days": WEEK}])
    clock.dt = at(9, 30)
    a.plan_auto_plug(4 * 60, source=AUTO_SOURCE)  # joined: 09:00-13:30
    a.sync_saving_sessions([{**_session(11)[0], "kind": "free"}], False, None, None, "Octopus", None)
    clock.dt = at(18)
    a.set_schedule(enabled=False)
    assert a.in_charge_window() is None and D  # (it looked as if the charge was still going)


def test_a_block_split_at_the_reset_leaves_nothing_when_its_turned_off():
    """Force schedule on supplier turned on while a block runs across 12:00: the split it adds stayed when the
    automatic schedule was turned off, and looked like a charge still going."""
    a, clock = _auto(at(9))
    a.limit_reset = "12:00"
    a.set_schedule(enabled=False, ready_time=False, entries=[], blocks=[], daily_cap_min=360)
    a.sync_auto_schedule([], [(at(0, 30 * k), at(0, 30 * k + 30), 5.0 if 20 <= k < 28 else 20.0 + k / 10, False) for k in range(48)], 8, cap_min=360)
    clock.dt = at(11, 30)
    a.set_schedule(ready_time=True, daily_cap_min=360)
    assert [e["action"] for e in a.entries if e["time"] == "12:00"]
    clock.dt = at(20)
    a.clear_auto_schedule()
    assert a.entries == [] and a.in_charge_window() is None


def test_a_slot_added_inside_a_charge_doesnt_end_it():
    """Charge now going, and a slot of yours added in the middle of it: its unplug ended the charge early."""
    for start, end in (("16:00", "17:00"), ("12:00", "14:30")):  # (still to come; and one that's been, today)
        a, clock = _auto(at(14))
        a.set_schedule(enabled=True, entries=[], blocks=[])
        a.plan_auto_plug(8 * 60, source=CHARGE_NOW_SOURCE)  # to 22:00
        clock.dt = at(15)
        a.set_schedule(entries=a.entries + [{"time": start, "action": "plug", "days": WEEK}, {"time": end, "action": "unplug", "days": WEEK}])
        assert a.in_plug_window() == at(14) and a.next_unplug(at(15)) == at(22), (start, a.next_unplug(at(15)))
        assert [(x, y) for x, y in a.windows() if x >= at(0, 0, 1) and y < at(0, 0, 2)][0][0].strftime("%H:%M") == start


def test_a_session_cancelled_with_the_schedule_off_leaves_a_block_its_end():
    """The automatic schedule's block, joined on to the charge before a saving session, had no end of its own once
    the session was cancelled: with the schedule off too it's given one."""
    a, clock = _auto(at(12, 25))
    a.set_schedule(enabled=False, entries=[], blocks=[])
    a.sync_saving_sessions(_session(17), True, None, None, "Octopus", 2.0)  # (its charge before: 15:00-17:00)
    a.sync_auto_schedule([], user_exp(), 12)
    clock.dt = at(14)
    a.sync_saving_sessions([], True, None, None, "Octopus", 2.0)
    assert a._running_end() == at(15)


def test_moving_a_slot_a_charge_joined():
    """Each time a slot of yours is moved during a charge it's looked at afresh: an unplug the charge had skipped
    where it was before stayed skipped at its new time, and the car plugged in until the next day's."""
    a, clock = _auto(at(14))
    a.set_schedule(enabled=True, blocks=[], entries=[{"time": "13:00", "action": "plug", "days": WEEK}, {"time": "14:00", "action": "unplug", "days": WEEK}])
    a.plan_auto_plug(60, source=AUTO_SOURCE)  # 14:00-15:00
    ids = {e["action"]: e["id"] for e in a.entries if not e.get("source")}

    def move(plug, unplug):
        a.set_schedule(entries=[{**e, "time": plug} if e["id"] == ids["plug"] else {**e, "time": unplug} if e["id"] == ids["unplug"] else e
                                for e in a.entries])
    move("13:30", "14:30")
    assert a.next_unplug(at(14)) == at(15)
    move("14:30", "15:30")
    assert a.next_unplug(at(14)) == at(15, 30)
    move("18:00", "19:00")
    assert [(x, y) for x, y in a.windows() if at(14) <= x < at(0, 0, 1)] == [(at(14), at(15)), (at(18), at(19))]


def test_a_stretch_with_nothing_to_end_it_is_given_an_end():
    """The last word (looked at each cycle): whatever skipped its unplug, it isn't plugged in to the next day's."""
    a, clock = _auto(at(9))
    a.set_schedule(enabled=True, blocks=[], entries=[{"time": "17:00", "action": "plug", "days": WEEK}, {"time": "19:00", "action": "unplug", "days": WEEK}])
    assert not a.mend_runaway()
    a.skips = [{"entry_id": e["id"], "date": "2026-11-03"} for e in a.entries if e["action"] == "unplug"]
    assert a.next_unplug(at(9)) == at(19, 0, 1)
    assert not a.mend_runaway(120)  # (it may be about to be planned again)
    clock.dt = at(9, 3)
    assert a.mend_runaway(120) and a.next_unplug(at(9)) == at(19) and not a.mend_runaway()
    # A long slot, or slots and charges one after another, are what they were for
    b, clock = _auto(at(9))
    b.set_schedule(enabled=True, blocks=[], entries=[{"time": "18:00", "action": "plug", "days": WEEK}, {"time": "10:00", "action": "unplug", "days": WEEK}])
    b.plan_auto_plug(12 * 60, source=CHARGE_NOW_SOURCE)
    assert not b.mend_runaway()


def test_the_schedule_turned_on_during_a_charge_that_began_in_a_slot():
    """Charge now going since 05:10 with the schedule off, and a slot of yours 05:00-05:30: turned on at 07:45, the
    schedule took the charge as ended at 05:30."""
    a, clock = _auto(at(5, 10))
    a.set_schedule(enabled=False, blocks=[], entries=[{"time": "05:00", "action": "plug", "days": WEEK}, {"time": "05:30", "action": "unplug", "days": WEEK}])
    a.plan_auto_plug(8 * 60, source=CHARGE_NOW_SOURCE)
    clock.dt = at(7, 45)
    a.set_schedule(enabled=True)
    assert a.in_plug_window() and a.next_unplug(at(7, 45)) == at(13, 30)
