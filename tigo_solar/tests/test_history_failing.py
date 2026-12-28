"""0.7.3: a past day Tigo can't send doesn't hold up the rest, or today's readings."""
import asyncio

from tests.test_tigo import _collector


def test_a_day_that_keeps_failing_is_left_out(tmp_path):
    c, state, store = _collector(tmp_path=tmp_path)
    real, t, polls = c.client.aggenergy, {"now": 0.0}, []

    async def aggenergy(day):
        if day == "2026-11-16":
            raise RuntimeError("HTTP 500")
        polls.append(day)
        return await real(day)

    async def wait_for(awaitable, timeout):
        awaitable.close()
        t["now"] += timeout
        if len(polls) > 400 or t["now"] > 100000:
            raise asyncio.CancelledError
        raise asyncio.TimeoutError
    c.client.aggenergy, c._clock = aggenergy, lambda: t["now"]
    old, asyncio.wait_for = asyncio.wait_for, wait_for
    try:
        asyncio.new_event_loop().run_until_complete(c.run())
    except asyncio.CancelledError:
        pass
    finally:
        asyncio.wait_for = old
    assert state.status == "Running" and state.error is None
    assert store.is_done("2026-11-17", "day") and store.is_done("2026-11-15", "day")
    assert not store.is_done("2026-11-16", "day") and c._failed == {"2026-11-16": 3}
