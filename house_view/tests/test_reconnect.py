"""0.29.0: reconnecting to Home Assistant (src/ha_link.py)."""


def make_link():
    from src.ha_link import HaLink
    from src.shared_state import SharedState
    return HaLink(None, SharedState(), token="x")


def test_reconnect_wait_starts_again_after_a_working_link(monkeypatch):
    """The wait before reconnecting to Home Assistant only grows while it keeps failing: it never went
    back down, so after a few lost links every reconnection took a minute."""
    import asyncio
    import sys
    import types

    from src import ha_link as mod

    waits, clock = [], [0.0]
    lasts = [0, 0, 0, 500, 0, 100, None]  # how long each connection worked (0: failed at once; None: enough)

    class Session:
        async def __aenter__(self):
            return self

        async def __aexit__(self, *a):
            return False

    async def connection(self, session):
        t = lasts.pop(0)
        if t is None:
            raise asyncio.CancelledError
        self.connected = t > 0
        clock[0] += t
        raise ConnectionError("gone")

    async def sleep(s):
        waits.append(s)

    monkeypatch.setitem(sys.modules, "aiohttp", types.SimpleNamespace(ClientSession=Session))
    monkeypatch.setattr(mod.HaLink, "_connection", connection)
    monkeypatch.setattr(mod, "time", types.SimpleNamespace(monotonic=lambda: clock[0], time=lambda: clock[0]))
    monkeypatch.setattr(mod.asyncio, "sleep", sleep)
    link = make_link()
    try:
        asyncio.new_event_loop().run_until_complete(link.run())
    except asyncio.CancelledError:
        pass
    assert waits == [2, 5, 10, 2, 5, 2]
