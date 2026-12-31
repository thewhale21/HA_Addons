"""0.8.1: 15 minutes of a day that Tigo failed to send are asked for again, and the days finished before are looked through."""
import asyncio

from tests.test_tigo import _collector


def _read(c, fails):
    async def go():
        await c.poll()
        while await c.backfill_step():
            pass
        real, asked = c.client.lastvalue, []

        async def lastvalue(day, kind, hhmm):
            asked.append((day, hhmm, kind))
            if fails(day, hhmm, kind, asked.count((day, hhmm, kind))):
                raise RuntimeError("HTTP 500")
            return await real(day, kind, hhmm)

        c.client.lastvalue = lastvalue
        for _ in range(20000):
            try:
                if not await c.panel_history_step():
                    break
            except RuntimeError:
                pass
        c.client.lastvalue = real
        return asked
    return asyncio.run(go())


def _slots(store, day):
    return {t[11:16] for t, *_ in store.panel_power(day)}


def test_a_failed_slot_is_asked_for_again():
    whole = _collector()
    _read(whole[0], lambda *a: False)
    for kind in ("pin", "reclaimedPower"):
        c, _state, store = _collector()
        _read(c, lambda d, h, k, n: k == kind and (d, h) == ("2026-11-17", "07:45") and n < 3)
        assert _slots(store, "2026-11-17") == _slots(whole[2], "2026-11-17") and store.is_done("2026-11-17", "panels")


def test_one_that_keeps_failing_waits_for_a_restart():
    c, _state, store = _collector()
    asked = _read(c, lambda d, h, k, n: (d, h) == ("2026-11-17", "07:45"))
    assert asked.count(("2026-11-17", "07:45", "pin")) == 3
    assert not store.is_done("2026-11-17", "panels") and store.is_done("2026-11-16", "panels")
    again = _collector()[0]
    again.store = store
    asked = _read(again, lambda *a: False)
    assert ("2026-11-17", "07:45", "pin") in asked and "07:45" in _slots(store, "2026-11-17") and store.is_done("2026-11-17", "panels")


def test_days_finished_before_are_looked_through_once():
    c, _state, store = _collector()
    _read(c, lambda *a: False)
    store._db.execute("DELETE FROM panel_power WHERE ts = '2026-11-16 07:45'")
    store._db.execute("DELETE FROM notes")
    c2 = _collector()[0]
    c2.store = store
    asked = _read(c2, lambda *a: False)
    assert {a[:2] for a in asked if a[0] < "2026-11-18"} == {("2026-11-16", "07:45")} and "07:45" in _slots(store, "2026-11-16")
    c3 = _collector()[0]
    c3.store = store
    assert not [a for a in _read(c3, lambda *a: False) if a[0] < "2026-11-18"]


def test_dim_times_tigo_has_nothing_for_dont_stop_it():
    """The newest gaps are often at dawn: Tigo having nothing for those says nothing about the rest."""
    from tests.test_tigo import _collector as make
    c, state, store = make()

    async def go():
        await c.poll()
        while await c.backfill_step():
            pass
        real = c.client.lastvalue

        async def lastvalue(day, kind, hhmm):
            return {"dataset": {}} if hhmm < "07:45" else await real(day, kind, hhmm)

        c.client.lastvalue = lastvalue
        for _ in range(20000):
            if not await c.panel_history_step():
                break

    asyncio.run(go())
    assert not c._panel_off and store.note("panels:trusted") and store.is_done("2026-11-10", "panels") and "07:45" in _slots(store, "2026-11-10")


def test_the_sunniest_days_all_the_way_back_come_first():
    c, _state, store = _collector()
    c._start = "2026-04-01"
    from src.collector import _days
    days = _days("2026-04-01", "2026-11-18")
    store.put_system_energy((d, 1000.0 + (9000 if n % 8 == 3 else 0), 0, 0) for n, d in enumerate(days))
    order = c._panel_order("2026-11-18")
    assert sorted(order) == days and order[:14] == days[-14:][::-1]
    first = order[14:14 + 28]
    assert min(first) < "2026-04-08" and all(days.index(d) % 8 == 3 for d in first[1:])


def test_a_day_tigo_has_no_panels_for_isnt_asked_for_all_through():
    c, _state, store = _collector()

    async def go():
        await c.poll()
        while await c.backfill_step():
            pass
        store._db.execute("DELETE FROM panel_energy WHERE day = '2026-11-12'")
        store._db.execute("DELETE FROM notes")
        assert await c.backfill_step() and store.panel_energy("2026-11-12", "2026-11-12")  # (asked for again, once)
        while await c.backfill_step():
            pass
        real, asked = c.client.lastvalue, []

        async def lastvalue(day, kind, hhmm):
            asked.append(day)
            return {"dataset": {}} if day == "2026-11-12" else await real(day, kind, hhmm)

        c.client.lastvalue = lastvalue
        while await c.panel_history_step():
            pass
        assert asked.count("2026-11-12") <= 3 and store.is_done("2026-11-12", "panels") and store.is_done("2026-11-11", "panels")

    asyncio.run(go())
