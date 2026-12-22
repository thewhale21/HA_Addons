"""0.72.0: a brief loss of the charger's sensor, the power limits put back as they were, the schedule's
backup, and a new install starting in Watch only."""
import asyncio
import json
import os

import pytest

from src.__main__ import Runner, is_new_install
from src.app_settings import AppSettings
from src.manager import NO_READING_HOLD_S, Manager
from src.schedule import Schedule
from src.shared_state import SharedState
from tests.test_controller import Presses, _entities, _settings, _states


def _run(coro):
    return asyncio.new_event_loop().run_until_complete(coro)


class Rig:
    def __init__(self, tmp_path, **settings):
        self.sets, self.p = [], Presses()
        self.m = Manager(str(tmp_path), press=self.p.press, set_value=self.set)
        self.ent = _entities(charge_limit="number.cl", discharge_limit="number.dl", charger_power="sensor.car")
        self.limits = {"number.cl": 6.0, "number.dl": 5.0}
        self.st = _settings(observe_only=False, **settings)

    async def set(self, entity, value):
        self.sets.append((entity, value))
        self.limits[entity] = value

    def look(self, now, running, car=3.0, **k):
        states = {**_states(running=running, **k), "sensor.car": {"state": str(car), "attributes": {"unit_of_measurement": "kW"}},
                  **{e: {"state": str(v), "attributes": {}} for e, v in self.limits.items()}}
        return _run(self.m.step(states, self.ent, self.st, now=now))


@pytest.mark.parametrize("state", ["unavailable", "unknown"])
def test_the_sensor_gone_for_a_moment_isnt_the_car_unplugged(tmp_path, state):
    r = Rig(tmp_path)
    r.look(1000, "Discharging")
    d = r.look(1010, state)
    snap = r.m.snapshot(1010)
    assert d.rule == "no_reading" and snap["energy"]["window_kwh"] == 25.6 and snap["rates"]["car_kw"] is not None
    assert snap["inputs"]["plugged_in"]
    d = r.look(1015, "Discharging")
    assert d.rule == "running" and not r.m.log and not r.m.soc_before_plug_in and not r.p.pressed


def test_a_dropout_during_it_is_still_noted(tmp_path):
    r = Rig(tmp_path)
    r.look(1000, "Discharging")
    r.look(1010, "unavailable")
    r.look(1015, "Occupied")
    assert [x["action"] for x in r.m.log] == ["dropout"]


def test_gone_for_long_the_battery_isnt_offered_but_nothing_is_made_up(tmp_path):
    r = Rig(tmp_path)
    r.look(1000, "Discharging")
    r.look(1010, "unavailable")
    r.look(1011 + NO_READING_HOLD_S, "unavailable")
    assert r.m.energy()["window_kwh"] == 0.01 and not r.m.log
    r.look(5000, "Discharging")
    assert r.m.energy()["window_kwh"] == 25.6 and not r.m.log


def test_from_the_start_without_a_reading(tmp_path):
    r = Rig(tmp_path)
    assert r.look(1000, "unavailable").rule == "no_reading"
    assert r.m.snapshot(1000)["inputs"] is None
    assert r.look(1010, "Discharging").rule == "running"


def test_a_pause_outlasts_it_and_the_limits_go_back_as_they_were(tmp_path):
    r = Rig(tmp_path, pause_with_limits=True)
    r.look(1000, "Discharging", soc="40")
    assert r.sets == [("number.cl", 0.0), ("number.dl", 0.0)] and r.m.paused_at
    r.look(1005, "unavailable", soc="40")
    r.look(1010 + NO_READING_HOLD_S, "unavailable", soc="40")
    assert len(r.sets) == 2 and r.m.paused_at
    again = Manager(str(tmp_path), press=r.p.press, set_value=r.set)  # (known after a restart too)
    assert again.limits_before == [6.0, 5.0]
    r.look(2000, "Discharging", car=0, soc="60", battery="-2")
    assert r.sets[2:] == [("number.cl", 6.0), ("number.dl", 5.0)] and r.m.paused_at is None


def test_the_limits_go_back_to_the_top_rate_if_they_werent_known(tmp_path):
    r = Rig(tmp_path, pause_with_limits=True)
    r.limits["number.cl"] = 0.0
    r.look(1000, "Discharging", soc="40")
    r.look(1010, "Available", soc="40")  # unplugged
    assert r.sets[2:] == [("number.cl", 8.0), ("number.dl", 5.0)]


def test_the_schedule_is_read_from_its_backup(tmp_path):
    s = Schedule(str(tmp_path))
    first = {"kind": "weekly", "days": ["mon"], "start": "01:00", "end": "02:00", "high": 90}
    s.add(first)
    s.add({**first, "start": "03:00", "end": "04:00"})
    (tmp_path / "schedule.json").write_text("[{")
    s = Schedule(str(tmp_path))
    assert len(s.entries) == 1  # (the one before the last change)
    s.add({**first, "start": "05:00", "end": "06:00"})
    assert len(json.loads((tmp_path / "schedule.json.bak").read_text())) == 1  # (not the broken one)
    assert len(Schedule(str(tmp_path)).entries) == 2


def test_a_new_install_starts_in_watch_only_and_yours_doesnt_change(tmp_path):
    (tmp_path / "options.json").write_text("{}")
    assert is_new_install(str(tmp_path)) and not is_new_install(None)
    new = AppSettings(str(tmp_path), new_install=True).data
    assert new["observe_only"] and new["setup_done"] is False
    assert not is_new_install(str(tmp_path))
    s = AppSettings(str(tmp_path))
    assert s.data["observe_only"]  # kept
    old = tmp_path / "old"
    old.mkdir()
    (old / "state.json").write_text("{}")
    assert not is_new_install(str(old))
    data = AppSettings(str(old), new_install=is_new_install(str(old))).data
    assert data["observe_only"] is False and data["setup_done"] is True and not os.path.exists(old / "settings.json")


def test_a_button_that_isnt_there_is_an_error():
    class Link:
        states = {"button.a": {"state": "unavailable"}, "button.b": {"state": "unknown"}}
        calls = []

        async def call_service(self, *a, **k):
            self.calls.append(a)
    link = Link()
    r = Runner(link, Manager(None), AppSettings(), SharedState(), None)
    for entity in ("button.gone", "button.a"):
        with pytest.raises(RuntimeError):
            _run(r.press(entity))
    _run(r.press("button.b"))
    assert len(link.calls) == 1


def test_watch_only_says_what_it_would_do(tmp_path):
    r = Rig(tmp_path)
    r.st["observe_only"] = True
    r.look(1000, "Occupied", car=0)
    r.look(1300, "Occupied", car=0)
    d = r.look(1310, "Occupied", car=0)
    assert d.status == "Would start the charger" and "Watch only" in d.reason and not r.p.pressed
