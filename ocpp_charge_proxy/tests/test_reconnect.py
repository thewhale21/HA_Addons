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


def test_home_assistant_restarting_is_not_a_warning(monkeypatch, caplog):
    import asyncio
    import logging
    import sys
    import types

    from src import ha_link as mod
    clock = [0.0]

    class Session:
        async def __aenter__(self):
            return self

        async def __aexit__(self, *a):
            return False

    async def connection(self, session):
        if clock[0] > 400:
            raise asyncio.CancelledError
        raise ConnectionError("gone")

    async def sleep(s):
        clock[0] += s
    monkeypatch.setitem(sys.modules, "aiohttp", types.SimpleNamespace(ClientSession=Session))
    monkeypatch.setattr(mod.HaLink, "_connection", connection)
    monkeypatch.setattr(mod, "time", types.SimpleNamespace(monotonic=lambda: clock[0], time=lambda: clock[0]))
    monkeypatch.setattr(mod.asyncio, "sleep", sleep)
    with caplog.at_level(logging.INFO):
        try:
            asyncio.new_event_loop().run_until_complete(make_link().run())
        except asyncio.CancelledError:
            pass
    lost = [r.levelno for r in caplog.records if "link lost" in r.getMessage()]
    assert lost[0] == logging.INFO and lost[-1] == logging.WARNING and lost.count(logging.WARNING) == 2  # (at 5 minutes and on)


def test_notifications_wait_for_home_assistant():
    import asyncio

    link, sent = make_link(), []
    link.settings["notify_service"] = "notify.phone"

    async def call(payload, timeout=30):
        sent.append(payload["service_data"]["message"])

    async def go():
        assert await link.notify("T", "one", force=True) is None and sent == []
        assert await link.notify("T", "test", force=True, hold=False)  # (the test button says it couldn't)
        link._held.insert(0, (0, "T", "years old"))
        link._call = call
        await link._send_held()
        await link.notify("T", "two", force=True)
    asyncio.new_event_loop().run_until_complete(go())

    async def lost(payload, timeout=30):
        raise ConnectionResetError("Cannot write to closing transport")
    link._call = lost
    assert asyncio.new_event_loop().run_until_complete(link.notify("T", "three", force=True)) is None
    assert [m for _, _, m in link._held] == ["three"]
    link._held = []
    assert len(sent) == 2 and sent[0].startswith("one\n(From ") and sent[1] == "two" and link._held == []


def test_what_cannot_be_read_while_it_restarts(monkeypatch, caplog):
    import logging
    import time
    import types

    from src import ha_link as mod
    clock = [1000.0]
    monkeypatch.setattr(mod, "time", types.SimpleNamespace(monotonic=lambda: clock[0], time=lambda: clock[0], strftime=time.strftime))
    link, info = make_link(), {}
    levels = lambda: [r.levelno for r in caplog.records]  # noqa: E731
    with caplog.at_level(logging.INFO):
        link.connected, link._up_at = True, 990.0
        link._couldnt_read(info, "Couldn't read it", RuntimeError("unavailable"))
        link._couldnt_read(info, "Couldn't read it", RuntimeError("unavailable"))
        assert levels() == [logging.INFO]
        clock[0] += 700  # it goes on: now it's a warning, once
        link._couldnt_read(info, "Couldn't read it", RuntimeError("unavailable"))
        link._couldnt_read(info, "Couldn't read it", RuntimeError("unavailable"))
        assert levels() == [logging.INFO, logging.WARNING]
        info["error"] = None  # read again, and later something else is wrong
        link._couldnt_read(info, "Couldn't read it", RuntimeError("no such calendar"))
        assert levels()[2:] == [logging.WARNING]
        info["error"] = None
        link._couldnt_read(info, "Couldn't read it", RuntimeError("502, message='Bad Gateway'"))
        assert levels()[3:] == [logging.INFO]


def test_the_suppliers_server_closing_now_and_then_is_not_a_warning():
    from src.__main__ import Drops
    d = Drops()
    d.lost(0)
    assert not d.serious(0)  # back in seconds
    d.back()
    d.lost(4000)
    d.lost(4030)
    assert not d.serious(4030)
    d.lost(4070)
    assert d.serious(4070)  # away over a minute
    d = Drops()
    for n in range(5):
        d.back()
        d.lost(n * 300)
    assert d.serious(1200)  # five times within the hour
    d.back()
    d.lost(9000)
    assert not d.serious(9000)



def test_just_after_a_restart_what_is_not_there_yet_is_tried_again(monkeypatch, caplog):
    """2.148.3: Home Assistant answers before its integrations have started."""
    import asyncio
    import datetime
    import logging
    import time
    import types

    from src import ha_link as mod
    clock = [1000.0]
    monkeypatch.setattr(mod, "time", types.SimpleNamespace(monotonic=lambda: clock[0], time=time.time, strftime=time.strftime))
    link, sent, ready = make_link(), [], [False]
    link.settings["notify_service"] = "notify.phone"
    link.connected, link._up_at = True, 990.0

    async def call(payload, timeout=30):
        if payload["type"] == "get_states":
            return []
        if not ready[0]:
            raise RuntimeError("Service notify.phone not found.")
        sent.append(payload["service_data"]["message"])

    async def go():
        link._call = call
        assert await link.notify("T", "one", force=True) is None  # kept
        await link._send_held()
        assert len(link._held) == 1 and sent == []
        await link._find_dispatch_sensor(call)
        out = await link.set_ready_time(datetime.datetime.now(datetime.timezone.utc) + datetime.timedelta(hours=1))
        assert out["error"] and not out["permanent"]  # (tried again: it was given up on)
        ready[0] = True
        await link._send_held()
        assert len(sent) == 1 and sent[0].startswith("one") and link._held == []
        assert not [r for r in caplog.records if r.levelno >= logging.WARNING]
        clock[0] += mod.SETTLE_S  # it's had long enough: now it's a warning
        ready[0] = False
        assert await link.notify("T", "two", force=True)
        await link._find_dispatch_sensor(call)
        assert (await link.set_ready_time(datetime.datetime.now(datetime.timezone.utc) + datetime.timedelta(hours=1)))["permanent"]
        assert [r for r in caplog.records if r.levelno >= logging.WARNING] and link._held == []
    with caplog.at_level(logging.INFO):
        asyncio.new_event_loop().run_until_complete(go())


def test_a_round_that_fails_while_home_assistant_restarts_is_not_a_warning(caplog):
    import asyncio
    import logging
    import types

    import aiohttp

    from src.__main__ import cycle_failed
    gateway = aiohttp.ClientError("502 Bad Gateway")
    with caplog.at_level(logging.INFO):
        for err, settling in ((gateway, True), (asyncio.TimeoutError(), True), (gateway, False), (KeyError("x"), True)):
            cycle_failed("Saving sessions cycle", err, types.SimpleNamespace(settling=settling))
    assert [r.levelno for r in caplog.records] == [logging.INFO, logging.INFO, logging.WARNING, logging.WARNING]


def test_the_ready_time_waits_for_home_assistant_without_using_its_tries(caplog):
    """2.148.4: every minute while it's away, then the usual tries."""
    import asyncio
    import datetime
    import logging
    import types

    from src.automation.loop import apply_ready_time
    now, out = datetime.datetime(2027, 1, 1, 12, 0, tzinfo=datetime.timezone.utc), {"error": "Not connected to Home Assistant", "away": True}
    a = types.SimpleNamespace(_now=lambda: now, _clock=lambda: 1000.0, ready_retry=None, ready_status=None,
                              next_unplug=lambda _n: now + datetime.timedelta(hours=1))

    async def go():
        async def setter(_unplug):
            return dict(out)
        for n in range(6):
            await apply_ready_time(a, setter, retry=n > 0)
            assert a.ready_retry["tries"] == 0 and a.ready_retry["at"] == 1060.0
        out.pop("away")
        for n in range(3):
            await apply_ready_time(a, setter, retry=True)
            assert a.ready_retry["tries"] == n + 1
    with caplog.at_level(logging.INFO):
        asyncio.new_event_loop().run_until_complete(go())
    assert [r.levelno for r in caplog.records] == [logging.INFO] * 8 + [logging.WARNING]
