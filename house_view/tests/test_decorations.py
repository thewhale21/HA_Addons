"""Decorations: in the house file, their lights, and when they're up."""
import json

import pytest

from src.app_settings import AppSettings
from src.card_data import payload
from src.house import SAMPLE, cars, check, decorated, floors, places


def _house(*garden, inside=()):
    house = json.loads(SAMPLE.read_text(encoding="utf-8"))
    house["site"]["items"] += garden
    house["floors"][0]["items"] += inside
    return house


LIGHTS = {"t": "fairylights", "id": "house_lights", "name": "House lights", "x": 0, "y": -1, "along": ["roof", "left"]}
TREE = {"t": "xmastree", "id": "tree", "name": "Tree", "x": 2, "y": 2}


def test_their_lights_are_a_group_of_their_own():
    house = check(_house(LIGHTS, {"t": "snowman", "x": 1, "y": -3}, inside=[TREE, {"t": "garland", "x": 1, "y": 1}]))
    assert places(house)[-1] == {"id": "*decor", "name": "Decorations", "rooms": [{"id": "tree", "name": "Tree"}, {"id": "house_lights", "name": "House lights"}]}
    assert places(house)[-2]["id"] == "*outside" and not {"tree", "house_lights"} & {r["id"] for r in places(house)[-2]["rooms"]}
    assert places(house)[:-2] == floors(house) and "house_lights" not in [c["id"] for c in cars(house)]


@pytest.mark.parametrize("more", [{"path": [[0, 0, 2], [3, 0, 2]]}, {"paths": [[[0, 0, 2], [3, 0, 2]]]}, {"colors": ["#ff0000", "#ffffff"]}, {"when": ["11-28", "01-02"]}, {"season": "always"}])
def test_what_they_can_say(more):
    assert check(_house({**LIGHTS, **more}))


@pytest.mark.parametrize("more, says", [({"along": ["chimney"]}, "along"), ({"along": "roof"}, "along"), ({"path": [[0, 0, 2]]}, "2 to 60"), ({"path": [[0, 0], [1, 1]]}, "x, y, z"),
                                        ({"path": [["a", 0, 0], [1, 1, 1]]}, "a point"), ({"colors": "#ffffff"}, "colors"), ({"colors": ["red"]}, "colors"),
                                        ({"when": ["1 Dec", "6 Jan"]}, "when"), ({"when": ["12-01"]}, "when"), ({"t": "garland", "to": "there"}, "garland to")])
def test_what_is_refused(more, says):
    with pytest.raises(ValueError, match=says):
        check(_house({**LIGHTS, **more}))


def test_put_away_or_up_all_year(tmp_path):
    s = AppSettings(str(tmp_path))
    assert payload(_house(), s.data)["decor"] == "season"
    s.update({"decor": "on"})
    assert payload(_house(), AppSettings(str(tmp_path)).data)["decor"] == "on"
    with pytest.raises(ValueError):
        s.update({"decor": "sometimes"})


def test_see_through_windows(tmp_path):
    s = AppSettings(str(tmp_path))
    assert payload(_house(), s.data)["see_in"] is True
    s.update({"see_in": False})
    assert payload(_house(), AppSettings(str(tmp_path)).data)["see_in"] is False
    with pytest.raises(ValueError):
        s.update({"see_in": "yes"})


def test_one_indoors_is_in_its_room():
    house = _house(LIGHTS, inside=[TREE, {"t": "garland", "id": "tree", "x": 2.1, "y": 2.1}, {**TREE, "id": "outside", "x": -30}])
    rooms = {r["id"]: r["poly"] for r in house["floors"][0]["rooms"]}
    found = decorated(house)
    assert set(found) == {"tree"} and len(found["tree"]) == 1 and found["tree"][0] in rooms
