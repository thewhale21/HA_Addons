"""2.143.0: one loop works out the state for every open page (src/event_hub.py)."""
import asyncio
import json

from src.event_hub import EventHub


def _hub(state, refreshed, check_s=0.01, live_s=10.0):
    def snapshot():
        refreshed.append(1)
        return dict(state)
    return EventHub(snapshot, lambda d: {k: v for k, v in d.items() if k != "power_kw"}, check_s, live_s)


def _data(payload):
    assert payload.startswith(b"data: ") and payload.endswith(b"\n\n")
    return json.loads(payload[6:])


def test_pages_share_one_snapshot_and_get_each_change():
    async def go():
        state, refreshed = {"state": "Available", "power_kw": 0}, []
        hub = _hub(state, refreshed)
        first = [hub.join() for _ in range(3)]  # three pages open at once
        assert len(refreshed) == 1 and first[0] is first[1] is first[2]
        assert _data(first[0])["state"] == "Available"
        seen = hub.version
        waits = [asyncio.ensure_future(hub.next(seen)) for _ in range(3)]
        await asyncio.sleep(0.05)
        assert not any(w.done() for w in waits)  # nothing changed: nothing sent
        ticks = hub.snapshots
        assert ticks < 15  # one loop, not one per page
        state["state"] = "Charging"
        got = await asyncio.gather(*waits)
        assert all(_data(p)["state"] == "Charging" for p in got) and got[0] is got[1] is got[2]
        # live power alone waits for the live interval
        seen = hub.version
        state["power_kw"] = 7.2
        w = asyncio.ensure_future(hub.next(seen))
        await asyncio.sleep(0.05)
        assert not w.done()
        hub.live_s = 0.0
        assert _data(await asyncio.wait_for(w, 1))["power_kw"] == 7.2
        for _ in range(3):
            hub.leave()
        await asyncio.sleep(0.05)
        assert hub._task.done()  # no pages: no loop
        n = hub.snapshots
        await asyncio.sleep(0.05)
        assert hub.snapshots == n
        hub.stop()
    asyncio.run(go())


def test_stop_ends_the_streams():
    async def go():
        hub = _hub({"state": "Available"}, [])
        hub.join()
        w = asyncio.ensure_future(hub.next(hub.version))
        await asyncio.sleep(0.02)
        hub.stop()
        assert await asyncio.wait_for(w, 1) is None
        await asyncio.sleep(0.02)
        assert hub._task.done()
    asyncio.run(go())


def test_a_page_opening_after_a_quiet_spell_gets_a_fresh_state():
    async def go():
        state, refreshed = {"state": "Available"}, []
        hub = _hub(state, refreshed, check_s=0.02)
        hub.join()
        hub.leave()
        await asyncio.sleep(0.05)
        state["state"] = "Preparing"
        assert _data(hub.join())["state"] == "Preparing"
        hub.stop()
    asyncio.run(go())
