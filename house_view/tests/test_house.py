"""The house file, the rooms' lights and the dashboard card's file."""

import copy
import json
import re
from pathlib import Path

import pytest

from src import card_data, card_install, lights
from src.app_settings import AppSettings
from src.house import SAMPLE, HouseStore, cars, check, floors, places, too_new
from src.shared_state import SharedState

SRC = Path(__file__).parent.parent / "src"


@pytest.fixture
def sample():
    return json.loads(SAMPLE.read_text(encoding="utf-8"))


def tiny():
    return {"name": "Tiny", "floors": [{"id": "ground", "rooms": [{"id": "den", "name": "Den", "poly": [[0, 0], [4, 0], [4, 3], [0, 3]]}]}]}


def test_the_sample_house_is_a_good_one(sample):
    check(sample)
    assert [f["id"] for f in floors(sample)] == ["ground", "first"]
    assert len({r["id"] for f in floors(sample) for r in f["rooms"]}) == 10


def test_every_piece_in_the_sample_can_be_drawn(sample):
    js = (SRC / "static" / "house-view-card.js").read_text(encoding="utf-8")
    items = [i["t"] for f in sample["floors"] for i in f["items"]] + [i["t"] for i in sample["site"]["items"]]
    for t in set(items):
        assert re.search(rf"^    {t}\(M", js, re.M), t


@pytest.mark.parametrize("spoil, says", [
    (lambda h: h.pop("floors"), "isn't a house file"),
    (lambda h: h.update(format=2), "newer version"),
    (lambda h: h.update(floors=[]), "no floors"),
    (lambda h: h["floors"][0].update(id="all"), "Floor id"),
    (lambda h: h["floors"][0].update(id="<b>"), "Floor id"),
    (lambda h: h["floors"][0].update(rooms=[]), "no rooms"),
    (lambda h: h["floors"][0]["rooms"].append(h["floors"][0]["rooms"][0]), "Room id"),
    (lambda h: h["floors"][0]["rooms"][0].update(poly=[[0, 0], [1, 1]]), "corners"),
    (lambda h: h["floors"][0]["rooms"][0].update(poly=[[0, 0], [1, 1], [2, 2]]), "no area"),
    (lambda h: h["floors"][0]["rooms"][0].update(poly=[[0, 0], ["1", 0], [1, 1]]), "point"),
    (lambda h: h["floors"][0]["rooms"][0].update(wall="#12345"), "colour"),
    (lambda h: h["floors"][0].update(z=1e9), "out of range"),
    (lambda h: h["floors"][0].update(openings=[{"k": "door", "at": [0, 1]}]), "w must be a number"),
    (lambda h: h["floors"][0].update(items=[{"t": "bed", "x": 1}]), "y must be a number"),
    (lambda h: h.update(roofs=[{"t": "dome"}]), "Unknown roof"),
    (lambda h: h.update(roofs=[{"t": "gable", "eaves": 3, "ridge": 5, "rect": [4, 0, 0, 3]}]), "rect"),
    (lambda h: h.update(site={"rect": "big"}), "rect"),
    (lambda h: h.update(name="x" * 200), "too long"),
])
def test_a_bad_house_file_says_what_is_wrong(spoil, says):
    h = tiny()
    spoil(h)
    with pytest.raises(ValueError, match=re.escape(says)):
        check(h)


def test_your_house_is_kept_and_the_sample_can_come_back(tmp_path):
    s = HouseStore(str(tmp_path))
    assert s.sample and s.house["name"] == "Sample house"
    s.save(tiny())
    assert not s.sample
    again = HouseStore(str(tmp_path))
    assert not again.sample and again.house["name"] == "Tiny"
    with pytest.raises(ValueError):
        again.save({"floors": 3})
    assert HouseStore(str(tmp_path)).house["name"] == "Tiny"  # a bad one changes nothing
    # (its file spoiled, e.g. by a power cut: the one before)
    again.save({**tiny(), "name": "Second"})
    (tmp_path / "house.json").write_text("{")
    assert HouseStore(str(tmp_path)).house["name"] == "Tiny"
    again.use_sample()
    assert HouseStore(str(tmp_path)).sample


def test_rooms_lights_are_checked(tmp_path):
    ok = lights.valid_rooms({"den": ["light.a", "switch.b", "light.a"], "hall": []})
    assert ok == {"den": ["light.a", "switch.b"]}
    for bad in ([], {"den": "light.a"}, {"den": ["sensor.a"]}, {"den": [3]}, {"<x>": ["light.a"]}, {"den": ["light.a b"]}):
        with pytest.raises(ValueError):
            lights.valid_rooms(bad)
    s = AppSettings(str(tmp_path))
    s.update({"rooms": ok, "daylight": "evening", "facing": 90, "start": "all"})
    d = AppSettings(str(tmp_path)).data
    assert (d["rooms"], d["daylight"], d["facing"], d["start"]) == (ok, "evening", 90, "all")
    for bad in ({"daylight": "noon"}, {"facing": 400}, {"facing": True}, {"start": 3}):
        with pytest.raises(ValueError):
            s.update(bad)
    s.update({"facing": None})
    assert AppSettings(str(tmp_path)).data["facing"] is None


def test_lights_are_suggested_by_area_then_name():
    fl = [{"id": "g", "name": "Ground", "rooms": [{"id": "living", "name": "Living room"}, {"id": "hall", "name": "Hall"}]},
          {"id": "f", "name": "First", "rooms": [{"id": "main", "name": "Main bedroom"}, {"id": "bed3", "name": "Bedroom 3"}, {"id": "bath", "name": "Bathroom"}]}]
    ents = [{"entity_id": f"light.{i}", "name": n, "area": a} for i, (n, a) in enumerate([
        ("Living room lamp", None), ("Hue 42", "Lounge"), ("Bedroom 3 nightlight", None), ("Hallway", None),
        ("Bathroom mirror", None), ("Shed", None), ("Hall lamp", "Living Room"), ("Living room ceiling", None)])]
    ents.append({"entity_id": "switch.hall", "name": "Hall", "area": "Hall"})  # (only lights are guessed)
    out = lights.suggest(fl, ents, {"living": ["light.7"]})
    assert out == {"living": ["light.0", "light.1", "light.6"], "bed3": ["light.2"], "hall": ["light.3"], "bath": ["light.4"]}


def test_which_rooms_are_lit_and_what_the_page_is_sent():
    states = {"light.a": {"state": "on", "attributes": {"friendly_name": "A", "brightness": 9, "effect_list": ["x"] * 50}},
              "light.b": {"state": "off", "attributes": {}}, "light.c": {"state": "unavailable", "attributes": {}}}
    rooms = {"den": ["light.a", "light.b"], "hall": ["light.b", "light.c"], "loft": ["light.gone"]}
    assert lights.lit(rooms, states) == ["den"]
    assert lights.trimmed(states, ["light.a", "light.gone"]) == {"light.a": {"state": "on", "attributes": {"friendly_name": "A", "brightness": 9}}}


def test_the_cards_file_is_private_and_kept_up_to_date(tmp_path):
    data, cfg = tmp_path / "data", tmp_path / "config"
    data.mkdir()
    cfg.mkdir()
    cd = card_data.CardData(str(data), str(cfg))
    s = AppSettings(None)
    s.data["rooms"] = {"den": ["light.a"]}
    p = card_data.payload({**tiny(), "facing": 45}, s.data)
    assert p["view"] == {"daylight": "sun", "start": "house", "facing": 45} and p["rooms"] == {"den": ["light.a"]}
    assert card_data.payload(tiny(), {**s.data, "facing": 0})["view"]["facing"] == 0
    assert cd.write(p) is None
    assert re.fullmatch(r"/local/house-view/house-[0-9a-f]{48}\.json", cd.url)
    old = cfg / "www" / "house-view" / cd.name
    assert json.loads(old.read_text()) == p
    assert card_data.CardData(str(data), str(cfg)).url == cd.url  # the same after a restart
    assert card_install.write_card("1.2.3", str(cfg)) is None
    cd.new_token()
    assert cd.write(p) is None and not old.exists()  # the old name stops working
    assert (cfg / "www" / "house-view" / card_install.FILE).exists()  # (and the card's own file stays)
    assert card_data.CardData(None, str(tmp_path / "none")).write(p)  # says why, when there's nowhere


def test_the_private_name_stays_out_of_the_page_and_the_diagnostics():
    state = SharedState(house_url="/local/house-view/house-abc.json")
    assert "abc" not in json.dumps(state.to_dict()) and state.to_dict()["card_file"] is True


def test_nothing_about_a_real_house_ships_with_the_add_on():
    names = [p.name for p in SRC.rglob("*.json")]
    assert names == ["sample_house.json"]
    assert json.loads(SAMPLE.read_text(encoding="utf-8"))["name"] == "Sample house"


def test_the_card_carries_the_version():
    js = card_install.card_js("9.9.9")
    assert "'9.9.9'" in js and "__VERSION__" not in js and "customElements.define('house-view-card'" in js


def test_checking_leaves_the_file_as_it_was(sample):
    before = copy.deepcopy(sample)
    assert check(sample) == before


def _with(roof=None, item=None):
    house = json.loads(SAMPLE.read_text(encoding="utf-8"))
    if roof:
        house["roofs"].append({"over": "first", "rect": [0, 0, 10, 8], **roof})
    if item:
        house["site"]["items"].append({"x": 1, "y": 9, **item})
    return house


def test_hipped_and_flat_roofs():
    for roof in ({"t": "hip", "eaves": 5, "ridge": 7}, {"t": "hip", "eaves": 5, "ridge": 7, "ends": ["hip", "brick"]}, {"t": "flat", "z": 5.4, "parapet": 0.3}):
        assert check(_with(roof))
    for roof in ({"t": "hip", "eaves": 5}, {"t": "flat"}, {"t": "flat", "z": 5, "rect": [1, 1, 0, 2]}, {"t": "dome"}):
        with pytest.raises(ValueError):
            check(_with(roof))


def test_garden_lights_are_outside_lights():
    lights = [("postlight", {}), ("spotlight", {}), ("stringlights", {"to": [4, 9, 2.4]})]
    for t, more in lights:
        house = check(_with(item={"t": t, "id": "new_light", "name": "New", **more}))
        assert {"id": "new_light", "name": "New"} in places(house)[-1]["rooms"]
        assert not [c for c in cars(house) if c["id"] == "new_light"]
    with pytest.raises(ValueError, match="stringlights"):
        check(_with(item={"t": "stringlights"}))


def test_back_to_the_house_before(tmp_path):
    s = HouseStore(str(tmp_path))
    assert not s.has_previous
    with pytest.raises(ValueError):
        s.previous()
    s.save(tiny())
    s.save({**tiny(), "name": "Second"})
    assert s.has_previous and s.previous()["name"] == "Tiny" and HouseStore(str(tmp_path)).house["name"] == "Tiny"
    assert s.previous()["name"] == "Second"
    s.use_sample()
    assert s.previous()["name"] == "Second" and not s.sample


def test_a_file_can_say_which_version_it_needs():
    assert too_new({"needs": "0.10.0"}, "0.9.1") == "0.10.0"
    for needs, have in (("0.8.0", "0.8.0"), ("0.8.0", "0.10.0"), ("0.8.0", "dev"), ("0.8.0", None), ("soon", "0.1.0"), (None, "0.1.0")):
        assert too_new({"needs": needs}, have) is None
    assert too_new([], "0.1.0") is None

@pytest.mark.parametrize("spoil", [
    lambda h: h["site"].__setitem__("fences", [None]),
    lambda h: h["site"].__setitem__("items", ["tree"]),
    lambda h: h["floors"][0]["items"].append({"t": ["tv"], "x": 1, "y": 1}),
])
def test_a_house_it_couldnt_use_isnt_saved(sample, spoil, tmp_path):
    """0.22.1: a mistake deep in a hand-edited file was saved, and then the page and the card couldn't open."""
    store, bad = HouseStore(str(tmp_path)), copy.deepcopy(sample)
    spoil(bad)
    with pytest.raises(ValueError):
        store.save(bad)
    assert store.sample


def test_paving_has_a_slab_size(sample):
    """0.23.0: slabs of any size, laid from a point; and pebbles beside them."""
    areas = sample["site"]["areas"]
    areas.append({"t": "patio", "rect": [0, 0, 2, 2], "slab": [0.9, 0.6], "from": [0.45, 0]})
    areas.append({"t": "pebbles", "rect": [2, 0, 2.1, 2]})
    check(sample)
    for bad in ([0.9], [0, 0.6], [0.9, 9], "big", [0.9, 0.6, 1]):
        areas[-2]["slab"] = bad
        with pytest.raises(ValueError):
            check(sample)
