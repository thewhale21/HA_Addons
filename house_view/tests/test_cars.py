"""Cars that come and go: in the house file, and what says they're home."""
import copy
import json

import pytest

from src.app_settings import AppSettings
from src.card_data import payload
from src.house import SAMPLE, cars, check

HOUSE = json.loads(SAMPLE.read_text(encoding="utf-8"))


def test_the_cars_in_a_house():
    assert cars(check(HOUSE)) == [{"id": "car", "name": "Car", "t": "car"}]
    assert cars({"floors": []}) == []


@pytest.mark.parametrize("ident", ["", "My car", 3, None, "car"])
def test_each_needs_its_own_id(ident):
    house = copy.deepcopy(HOUSE)
    house["site"]["items"].append({"t": "car", "x": 0, "y": -3, "id": ident})
    with pytest.raises(ValueError):
        check(house)


def test_what_says_they_are_home(tmp_path):
    s = AppSettings(str(tmp_path))
    assert s.data["cars"] == {}
    good = {"car": "device_tracker.car", "b": "person.b", "c": "binary_sensor.c", "d": "input_boolean.d"}
    s.update({"cars": good})
    for bad in ([], {"car": "light.a"}, {"car": ""}, {"car": None}, {"A car": "person.b"}):
        with pytest.raises(ValueError):
            s.update({"cars": bad})
    again = AppSettings(str(tmp_path)).data
    assert again["cars"] == good and payload({}, again)["cars"] == good
