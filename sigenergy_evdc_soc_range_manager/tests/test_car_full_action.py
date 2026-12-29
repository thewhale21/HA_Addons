"""0.75.0: with the car at 100% in V2X mode, something of yours is run to bring it down."""
import asyncio

import pytest

from tests.test_controller import Presses, _entities, _run, _settings, _states
from src.app_settings import AppSettings
from src.ha_link import validate_settings
from src.manager import Manager

ENT = {"full_action": "button.car_precondition", "full_done": "switch.car_climate"}


def _manager(path, fail=False):
    m = Manager(str(path), press=Presses().press)
    m.ran = []

    async def run(entity, on):
        m.ran.append((entity, on))
        if fail:
            raise RuntimeError("not there")
    m.run_action = run
    return m


def _go(m, start, minutes, settings=None, ent=ENT, **states):
    for t in range(start, start + minutes * 60, 30):
        _run(m.step(_states(**{"soc": "100", "battery": "-2", **states}), _entities(**ent), settings or _settings(), now=t))


def test_run_when_the_house_needs_power_again_while_full_and_ended_once_below(tmp_path):
    m = _manager(tmp_path)
    _go(m, 10000, 1)
    assert m.ran == []  # (not for a moment's need)
    _go(m, 10060, 59)
    assert m.ran == [("button.car_precondition", True)] * 2  # (every 30 min)
    _go(m, 20000, 5, soc="99")
    assert m.ran[2:] == [("switch.car_climate", False)]
    assert [x["action"] for x in m.log if x["action"].startswith("full")] == ["full_action", "full_action", "full_done"]


def test_only_in_v2x_mode(tmp_path):
    for mode in ("Fast Charging", "Solar Surplus", "unknown"):
        m = _manager(tmp_path / mode)
        _go(m, 10000, 30, _settings(full_needed=False), mode=mode)
        assert m.ran == []


def test_not_when_its_not_needed_unless_asked(tmp_path):
    m = _manager(tmp_path / "a")
    _go(m, 10000, 30, battery="0")
    assert m.ran == []
    m = _manager(tmp_path / "b")
    _go(m, 10000, 20, _settings(full_needed=False), battery="0")
    assert len(m.ran) == 1


def test_once_or_up_to_six_times(tmp_path):
    m = _manager(tmp_path / "a")
    _go(m, 10000, 300, _settings(full_repeat_min=0))
    assert len(m.ran) == 1
    m = _manager(tmp_path / "b")
    _go(m, 10000, 300, _settings(full_repeat_min=10))
    assert len(m.ran) == 6


def test_unplugged_it_isnt_ended_and_starts_afresh(tmp_path):
    m = _manager(tmp_path)
    _go(m, 10000, 5)
    _go(m, 11000, 2, running="Idle", soc="80")
    assert len(m.ran) == 1 and m.full_runs == []


def test_kept_over_a_restart(tmp_path):
    m = _manager(tmp_path)
    _go(m, 10000, 5)
    m = _manager(tmp_path)
    _go(m, 10400, 5)
    assert m.ran == []  # (not run again straight away)
    _go(m, 11000, 1, soc="98")
    assert m.ran == [("switch.car_climate", False)]


def test_nothing_picked_watch_only_and_a_failure(tmp_path, caplog):
    m = _manager(tmp_path / "a")
    _go(m, 10000, 40, ent={})
    assert m.ran == [] and m.full_runs == []
    m = _manager(tmp_path / "b")
    _go(m, 10000, 10, _settings(observe_only=True))
    assert m.ran == [] and [x["observe_only"] for x in m.log if x["action"] == "full_action"] == [True]
    m = _manager(tmp_path / "c", fail=True)
    _go(m, 10000, 10)
    assert m.ran == [("button.car_precondition", True)] and "not there" in caplog.text


def test_a_soc_not_reported_is_tried_ten_minutes_after(tmp_path):
    m = _manager(tmp_path)
    p = Presses()
    m.press = p.press
    _go(m, 10000, 1)
    _go(m, 10060, 9, soc="unavailable")
    assert len(m.ran) == 1 and p.pressed == []
    _go(m, 10600, 4, soc="unavailable")
    assert p.pressed == ["button.sigen_inverter_dc_charger_start_charging"]


def test_what_each_kind_is_asked(monkeypatch):
    from src.__main__ import Runner

    class Link:
        states = {}
        calls = []

        async def call_service(self, domain, service, data=None, target=None):
            self.calls.append((service, target["entity_id"]))
    r = Runner.__new__(Runner)
    r.link = Link()
    for e in ("button.a", "input_button.a", "switch.a", "climate.a", "script.a", "scene.a", "automation.a"):
        for on in (True, False):
            asyncio.new_event_loop().run_until_complete(r.run_action(e, on))
    got = [s for s, _ in r.link.calls]
    assert got == ["press"] * 4 + ["turn_on", "turn_off"] * 2 + ["turn_on"] * 4 + ["trigger"] * 2


def test_the_settings_are_checked():
    assert validate_settings({"full_action": "script.precondition"})["full_action"] == "script.precondition"
    with pytest.raises(ValueError):
        validate_settings({"full_action": "sensor.x"})
    s = AppSettings()
    assert s.data["full_needed"] is True and s.data["full_repeat_min"] == 30
    with pytest.raises(ValueError):
        s.update({"full_repeat_min": -1})


def test_every_settings_card_is_a_row():
    """0.75.1: "When the car's full" was left out of the list, a loose card under the others."""
    import re
    from pathlib import Path

    page = (Path(__file__).parent.parent / "src" / "static" / "index.html").read_text(encoding="utf-8")
    assert re.search(r"rowList\('tab-settings', 'Everyday', \[(?:(?!\n  \]\);)[\s\S])*When the car\\'s full", page)
