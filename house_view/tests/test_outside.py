"""Outside lights: a lantern with an id is somewhere lights can be, as a room is."""
import copy
import json

import pytest

from src.house import SAMPLE, cars, check, floors, places
from src.lights import suggest

HOUSE = json.loads(SAMPLE.read_text(encoding="utf-8"))


def test_the_samples_porch_light():
    check(HOUSE)
    assert places(HOUSE)[:-1] == floors(HOUSE)
    assert places(HOUSE)[-1] == {"id": "*outside", "name": "Outside", "rooms": [
        {"id": "porch_light", "name": "Porch light"}, {"id": "patio_lights", "name": "Patio lights"}, {"id": "path_light", "name": "Path light"}]}
    assert "porch_light" not in [c["id"] for c in cars(HOUSE)]


def test_on_a_wall_or_in_the_garden():
    house = copy.deepcopy(HOUSE)
    wall = {"t": "pendant", "x": 5, "y": 0.4, "out": 1, "id": "hanging"}
    house["floors"][0]["items"] += [wall, {"t": "lantern", "x": 1, "y": 0, "out": 1}, {"t": "lamp", "x": 2, "y": 2, "id": "indoors"}]
    assert [r["id"] for r in places(check(house))[-1]["rooms"]] == ["hanging", "porch_light", "patio_lights", "path_light"]
    for bad in ("", "Porch", None, 4, house["floors"][0]["rooms"][0]["id"]):
        wall["id"] = bad
        with pytest.raises(ValueError):
            check(house)
    none = copy.deepcopy(HOUSE)
    none["site"]["items"] = []
    assert places(none) == floors(none)


def test_suggested_by_name():
    found = suggest(places(HOUSE), [{"entity_id": "light.front_porch", "name": "Front porch light", "area": None}], {})
    assert found == {"porch_light": ["light.front_porch"]}


def test_a_wall_light_outside():
    house = copy.deepcopy(HOUSE)
    house["floors"][0]["items"] += [{"t": "walllight", "x": 3, "y": -0.1, "out": 1, "id": "wall_1", "name": "Wall light"}, {"t": "walllight", "x": 3, "y": 1, "id": "indoors"}]
    ids = [r["id"] for r in places(check(house))[-1]["rooms"]]
    assert "wall_1" in ids and "indoors" not in ids


def test_lights_on_one_switch_share_an_id():
    house = copy.deepcopy(HOUSE)
    same = {"id": "back", "name": "Back lights"}
    house["floors"][0]["items"] += [{"t": "lantern", "x": 1, "y": 8, "out": 1, "id": "back"}, {"t": "lantern", "x": 4, "y": 8, "out": 1, **same}]
    house["site"]["items"] += [{"t": "postlight", "x": 4, "y": 12, **same}, {"t": "xmastree", "x": 6, "y": 12, **same}]
    found = [r for f in places(check(house)) for r in f["rooms"] if r["id"] == "back"]
    assert found == [same]
    for wrong in ({"t": "car", "x": 0, "y": -3, "id": "back"}, {"t": "lantern", "x": 0, "y": -3, "id": "living"}):
        bad = copy.deepcopy(house)
        bad["site"]["items"].append(wrong)
        with pytest.raises(ValueError):
            check(bad)
