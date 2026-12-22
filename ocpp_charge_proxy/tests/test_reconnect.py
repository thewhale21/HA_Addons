"""2.144.0: reconnecting to Home Assistant, and the connection to your supplier's server (src/__main__.py)."""


def make_link():
    from src.ha_link import HaLink
    from src.shared_state import SharedState

    async def nothing(*a, **k):
        return None
    return HaLink(None, SharedState(), set_power=nothing, set_soc=nothing, plug=nothing, token="x")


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


def test_a_connection_closed_while_a_refused_boot_waits_ends_it(monkeypatch):
    """A refused BootNotification waits to try again on the same connection; if that closes meanwhile it's
    noticed at once, not at the next try."""
    import asyncio
    from types import SimpleNamespace

    import pytest
    from src import __main__ as main

    class Cp:
        async def start(self):
            await asyncio.sleep(0.01)
            raise ConnectionError("closed")

        async def send_boot_notification(self, **k):
            await asyncio.sleep(3600)

    config = SimpleNamespace(charger_serial="1", charger_model="M", charger_vendor="V", firmware_version="1")

    async def go():
        stop = asyncio.create_task(asyncio.sleep(3600))
        with pytest.raises(ConnectionError):
            await asyncio.wait_for(main._run_connection(Cp(), config, None, stop), 2)
        stop.cancel()
    asyncio.new_event_loop().run_until_complete(go())


def test_the_details_still_to_enter(monkeypatch):
    from src.config import load_config
    for k, v in (("IO_SERVER_HOSTNAME", ""), ("IO_CHARGEPOINT_ID", "null"), ("IO_PASSWORD", "x")):
        monkeypatch.setenv(k, v)
    assert load_config().missing == ["server hostname", "chargepoint ID"]
    monkeypatch.setenv("IO_SERVER_HOSTNAME", "ocpp.example.com")
    monkeypatch.setenv("IO_CHARGEPOINT_ID", "C1")
    assert load_config().missing == []
