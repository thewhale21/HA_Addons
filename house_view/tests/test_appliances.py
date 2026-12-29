"""Appliances and robot vacuums (src/appliances.py): what's drawn, what's chosen, what's running and finished."""
import copy
import json

import pytest

from src.app_settings import AppSettings
from src.appliances import Watch, chosen, entities, machines, reading, robots, valid_appliances
from src.card_data import payload
from src.controls import request
from src.house import SAMPLE, check

HOUSE = json.loads(SAMPLE.read_text(encoding="utf-8"))


def house():
    h = copy.deepcopy(HOUSE)
    r = h["floors"][0]["rooms"][0]
    x, y = (sum(p[i] for p in r["poly"]) / len(r["poly"]) for i in (0, 1))
    h["floors"][0]["items"] = [
        {"t": "units", "x": x, "y": y, "w": 2, "has": [["sink", 0], ["washer", -0.3], ["washer", 0.3], ["dishwasher", 0.8]]},
        {"t": "tall", "x": x, "y": y, "oven": 1}, {"t": "tall", "x": x + 0.1, "y": y}, {"t": "cooker", "x": x, "y": y, "name": "Range"},
        {"t": "vacuum", "x": x, "y": y, "r": 90}]
    return check(h)


def test_what_is_drawn():
    got = {m["name"]: m for m in machines(house())}
    assert list(got) == ["Washing machine 1", "Washing machine 2", "Dishwasher", "Oven", "Range", "Robot vacuum"]
    assert len({m["key"] for m in got.values()}) == 6 and got["Dishwasher"]["key"].endswith("/dishwasher-3")
    assert all(m["room"] == house()["floors"][0]["rooms"][0]["id"] and m["floor"] == "ground" for m in got.values())
    assert valid_appliances({m["key"]: {"name": "x"} for m in got.values()})


def test_settings(tmp_path):
    keys = {m["name"]: m["key"] for m in machines(house())}
    s = AppSettings(str(tmp_path))
    s.update({"appliances": {keys["Washing machine 1"]: {"name": " Dryer ", "run": "sensor.w", "left": ""}, keys["Oven"]: {"name": "Only a name"},
                             keys["Robot vacuum"]: {"robot": "vacuum.d", "room": "sensor.r", "run": "sensor.no"}, "ground/washer/9/9": {"run": "sensor.gone"}}})
    data = AppSettings(str(tmp_path)).data
    got = chosen(house(), data)
    assert [(m["name"], m["e"]) for m in got] == [("Dryer", {"run": "sensor.w"}), ("Robot vacuum", {"robot": "vacuum.d", "room": "sensor.r"})]
    assert payload(house(), data)["appliances"] == got and entities(house(), data) == {"sensor.w", "vacuum.d", "sensor.r"}
    assert robots(house(), data) == {"vacuum.d"}
    for bad in ([], {"K!": {}}, {"a/washer/1/1": []}, {"a/washer/1/1": {"run": "light.a"}}, {"a/washer/1/1": {"robot": "switch.a"}},
                {"a/washer/1/1": {"other": "sensor.a"}}, {"a/washer/1/1": {"name": "x" * 61}}, {"a/washer/1/1": {"run": ["sensor.a"]}}):
        with pytest.raises(ValueError):
            s.update({"appliances": bad})


def test_only_a_chosen_vacuum_is_worked():
    ask = {"domain": "vacuum", "service": "start", "data": {"entity_id": "vacuum.d"}}
    assert request(ask, {"vacuum.d"})[:2] == ("vacuum", "start")
    for bad, ok in ((ask, set()), ({**ask, "service": "send_command"}, {"vacuum.d"})):
        with pytest.raises(ValueError):
            request(bad, ok)


@pytest.mark.parametrize("state, unit, says", [
    ("run", None, True), ("Rinsing", None, True), ("in_use", None, True), ("pause", None, True), ("heating", None, True), ("running", None, True),
    ("inactive", None, False), ("not_running", None, False), ("delayed_start", None, False), ("ready", None, False), ("power_off", None, False), ("stand_by", None, False),
    ("finished", None, "done"), ("program_ended", None, "done"), ("End", None, "done"), ("not_finished", None, False),
    ("1200", "W", 1200.0), ("1.2", "kW", 1200.0), ("35", "min", True), ("0", "min", False), ("nan", "W", None), ("unknown", None, None), ("unavailable", None, None)])
def test_what_a_state_says(state, unit, says):
    assert reading("sensor.a", {"state": state, "attributes": {"unit_of_measurement": unit}}) == says


def test_nothing_known():
    assert reading("sensor.a", None) is None and reading("binary_sensor.a", {"state": "on"}) is True and reading("switch.a", {"state": "off"}) is False


def play(steps, tmp=None, unit=None, e="sensor.w", watch=None):
    """[(time, state)] through a Watch: what it says after each."""
    w, out = watch or Watch(tmp), []
    for t, s in steps:
        out.append(w.update([{"key": "k", "e": {"run": e}}], {e: {"state": s, "attributes": {"unit_of_measurement": unit}}}, t)["k"])
    return out


def test_a_wash():
    a = play([(0, "ready"), (100, "running"), (900, "rinsing"), (3000, "finished"), (4000, "off"), (3000 + 13 * 3600, "off"), (60000, "running")])
    assert [x["run"] for x in a] == [False, True, True, False, False, False, True]
    assert [x["done"] for x in a] == [None, None, None, 3000, 3000, None, None] and a[2]["since"] == 100


def test_finished_before_it_was_chosen_isnt_news():
    assert play([(0, "finished"), (50, "finished")])[1]["done"] is None


def test_switched_on_and_off_again_isnt_a_wash():
    assert play([(0, "off"), (10, "on"), (40, "off")], e="switch.w")[2] == {"run": False, "since": None, "done": None}


def test_a_plug_that_measures_power():
    """It goes quiet part way through (a soak), and is finished once that lasts: from when it went quiet."""
    a = play([(0, "1.5"), (10, "2000"), (600, "3"), (700, "150"), (1000, "2"), (1200, "2"), (1301, "2"), (2000, "1")], unit="W")
    assert [x["run"] for x in a] == [False, True, True, True, True, True, False, False] and a[7]["done"] == 1000


def test_it_lasts_through_a_restart_and_a_sensor_thats_gone(tmp_path):
    a = play([(0, "off"), (100, "running"), (500, "unavailable")], str(tmp_path))
    assert a[2]["run"] is None
    b = play([(900, "unknown"), (1000, "done"), (1100, "unavailable")], str(tmp_path))
    assert [x["done"] for x in b] == [None, 1000, 1000]
    assert play([(1200, "running")], str(tmp_path), e="sensor.other")[0]["run"] is True
    (tmp_path / "appliances.json").write_text("[1, 2")
    assert play([(0, "off")], str(tmp_path))[0]["run"] is False
    (tmp_path / "appliances.json").write_text("[1, 2]")
    assert play([(0, "off")], str(tmp_path))[0]["run"] is False
