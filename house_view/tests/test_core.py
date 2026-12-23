"""The add-on's building blocks, without Home Assistant or a web server."""

import asyncio
import logging

import pytest

from src.app_settings import AppSettings
from src.config import Config
from src.debug_tools import DebugTools, LogBuffer, redacted_config
from src.ha_entities import SENSORS, SensorPublisher, entity_info
from src.ha_link import HaLink, entity_list
from src.log_filters import DemoteWebPageRequests
from src.shared_state import SharedState


def _run(coro):
    loop = asyncio.new_event_loop()
    try:
        return loop.run_until_complete(coro)
    finally:
        loop.close()


def test_app_settings_are_checked_and_saved(tmp_path):
    seen = []
    s = AppSettings(str(tmp_path), on_change=seen.append)
    assert s.log_level == "info"
    s.update({"log_level": "debug"})
    assert seen == [{"log_level": "debug"}]
    assert logging.getLogger().getEffectiveLevel() == logging.DEBUG  # applied straight away
    s.update({"log_level": "info"})
    assert AppSettings(str(tmp_path)).log_level == "info"  # kept after a restart
    for bad in ({"log_level": "loud"}, {}, "x"):
        with pytest.raises(ValueError):
            s.update(bad)


def test_seasons_are_checked_and_saved(tmp_path):
    """Settings › Seasonal look: on, each theme in its own month by default; a month 0-12 (0 off)
    for a known theme; any not given keep their default; kept after a restart."""
    from src.app_settings import SEASON_DEFAULTS
    s = AppSettings(str(tmp_path))
    assert s.data["seasons"] == {"on": True, "months": SEASON_DEFAULTS, "cards": True, "now": True, "scene": True}
    out = s.update({"seasons": {"on": False, "months": {"christmas": 11, "halloween": 0}}})
    assert out["seasons"]["on"] is False and out["seasons"]["months"]["christmas"] == 11
    assert out["seasons"]["months"]["halloween"] == 0 and out["seasons"]["months"]["easter"] == 4
    assert AppSettings(str(tmp_path)).data["seasons"] == out["seasons"]
    for bad in ({"seasons": []}, {"seasons": {"on": "yes"}}, {"seasons": {"months": {"diwali": 11}}},
                {"seasons": {"months": {"christmas": 13}}}):
        with pytest.raises(ValueError):
            s.update(bad)


def test_link_follows_the_lights_given(tmp_path):
    seen = []

    async def changed(entity_id, st):
        seen.append((entity_id, (st or {}).get("state")))

    link = HaLink(str(tmp_path), SharedState(), token="", on_entity_changed=changed)
    assert not link.available and link.watched == []
    link.watch(["light.b", "light.a"])
    assert link.watched == ["light.a", "light.b"] and link._changed.is_set()
    link._changed.clear()
    link.watch({"light.a", "light.b"})
    assert not link._changed.is_set()  # the same ones: nothing to subscribe to again
    _run(link.handle_entities_event({"a": {"light.a": {"s": "off", "a": {"friendly_name": "A"}}}}))
    _run(link.handle_entities_event({"c": {"light.a": {"+": {"s": "on", "a": {"brightness": 128}}}}}))
    assert seen == [("light.a", "off"), ("light.a", "on")]
    assert link.states["light.a"]["attributes"] == {"friendly_name": "A", "brightness": 128}
    assert HaLink(None, SharedState(), token="x").watched == ["sun.sun"]  # the daylight, always


def test_only_what_the_house_can_use_is_listed():
    out = entity_list([
        {"entity_id": "switch.b", "state": "on", "attributes": {"friendly_name": "B"}},
        {"entity_id": "sensor.x", "state": "1", "attributes": {"friendly_name": "X", "device_class": "power", "unit_of_measurement": "W"}},
        {"entity_id": "automation.y", "state": "on", "attributes": {}},
        {"entity_id": "light.a", "state": "off", "attributes": {"friendly_name": "A"}},
    ])
    assert [e["entity_id"] for e in out] == ["light.a", "switch.b", "sensor.x"] and out[2]["device_class"] == "power"


def test_own_sensors_are_posted_when_they_change():
    pub, state = SensorPublisher(), SharedState(status="Running")
    first = pub.due(state, 0)
    assert {e for e, _, _ in first} == {e for e, _ in SENSORS.values()}
    assert pub.due(state, 10) == []  # nothing changed
    state.lit = ["Hall", "Loft"]
    assert [(e, v, a["rooms"]) for e, v, a in pub.due(state, 20)] == [(SENSORS["rooms_lit"][0], "2", ["Hall", "Loft"])]
    state.lit = ["Hall", "Kitchen"]  # (as many, but others)
    assert len(pub.due(state, 25)) == 1
    state.house_url = "/local/x.json"
    assert [a["house_url"] for _, _, a in pub.due(state, 30)] == ["/local/x.json"]
    assert len(pub.due(state, 10_000)) == len(SENSORS)  # posted again now and then
    assert all(v == "unavailable" for _, v, _ in SensorPublisher.unavailable())
    assert entity_info({}, "") is None


def test_debug_tools_hide_secrets_and_set_the_log_level(tmp_path):
    class Opts:
        def __init__(self):
            self.name, self.password, self.api_token = "x", "hunter2", "abc"

    assert redacted_config(Opts()) == {"name": "x", "password": "***", "api_token": "***"}
    settings = AppSettings(str(tmp_path), on_change=lambda c: settings.apply_log_level())
    buf = LogBuffer(5)
    buf.setFormatter(logging.Formatter("%(message)s"))
    logging.getLogger("t").addHandler(buf)
    logging.getLogger("t").warning("hello")
    debug = DebugTools(config=Config(), log_buffer=buf, settings=settings)
    assert debug.info()["logs"] == ["hello"] and debug.info()["config"] == {}
    debug.set_log_level("debug")
    assert settings.log_level == "debug" and logging.getLogger().getEffectiveLevel() == logging.DEBUG
    with pytest.raises(ValueError):
        debug.set_log_level("loud")
    settings.update({"log_level": "info"})
    logging.getLogger("t").removeHandler(buf)


def test_page_polling_is_kept_out_of_the_log():
    f = DemoteWebPageRequests()

    def rec(msg):
        return logging.LogRecord("aiohttp.access", logging.INFO, "", 0, msg, None, None)

    logging.getLogger().setLevel(logging.INFO)
    assert not f.filter(rec('1.2.3.4 "GET /api/state HTTP/1.1" 200 12'))
    assert f.filter(rec('1.2.3.4 "POST /api/sensors HTTP/1.1" 200 12'))
    assert f.filter(rec('1.2.3.4 "GET /api/state HTTP/1.1" 500 12'))


def test_seasonal_extras_each_switch_off(tmp_path):
    """The seasonal extras (card pictures, the scene) each have their own switch, on unless false."""
    from src.app_settings import valid_seasons
    out = valid_seasons({"on": True, "months": {}, "scene": False})
    assert (out["cards"], out["now"], out["scene"]) == (True, True, False)
    try:
        valid_seasons({"cards": "no"})
        raise AssertionError("should have refused")
    except ValueError:
        pass
