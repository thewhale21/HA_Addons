"""What else the house shows: things in rooms, the parts they move, energy (src/links.py)."""
import json

import pytest

from src.app_settings import AppSettings
from src.card_data import payload
from src.controls import request
from src.house import SAMPLE, floors
from src.lights import suggest
from src.links import aircon, entities, linked, parts, trimmed, valid_energy, valid_parts, valid_things, worth_suggesting

HOUSE = json.loads(SAMPLE.read_text(encoding="utf-8"))


def small():
    return {"floors": [{"id": "ground", "name": "Ground", "rooms": [
        {"id": "hall", "name": "Hall", "poly": [[0, 0], [2, 0], [2, 4], [0, 4]]},
        {"id": "den", "name": "Den", "poly": [[2, 0], [6, 0], [6, 4], [2, 4]]}],
        "openings": [{"k": "front", "at": [1, 0], "w": 1}, {"k": "door", "at": [2, 2], "w": 0.8}, {"k": "window", "at": [4, 0], "w": 1},
                     {"k": "window", "at": [6, 1], "w": 1}, {"k": "window", "at": [6.0, 3], "w": 1}, {"k": "gap", "at": [1, 4], "w": 1},
                     {"k": "french", "at": [4, 4], "w": 1.5, "name": "Garden doors"}],
        "items": [{"t": "sofa", "x": 4, "y": 1}, {"t": "tv", "x": 5, "y": 2}, {"t": "curtains", "x": 4, "y": 0.2, "ext": 1}]}],
        "site": {"rect": [-5, -5, 9, 9], "items": [{"t": "bin", "x": -1, "y": 0}, {"t": "bin", "x": -2, "y": 0, "name": "Blue bin"}],
                 "fences": [{"line": [0, 5, 6, 5]}, {"t": "gate", "line": [-2, 1, 0, 1]}, {"t": "gate", "line": ["a", 1, 0, 1]}]}}


def test_the_parts_of_a_house():
    got = {p["name"]: p for p in parts(small())}
    assert list(got) == ["Front door", "Hall to Den door", "Den window (front)", "Den blind (front)", "Den window (right) 1",
                         "Den blind (right) 1", "Den window (right) 2", "Den blind (right) 2", "Garden doors", "Garden doors blind",
                         "Den TV", "Den curtains", "Gate", "Bin", "Blue bin"]
    door = got["Hall to Den door"]
    assert door == {"name": "Hall to Den door", "key": "ground/door/2/2", "t": "open", "floor": "ground", "i": 1, "rooms": ["hall", "den"]}
    assert got["Den TV"]["i"] == 1 and got["Den TV"]["rooms"] == ["den"] and got["Den TV"]["item"] is True
    assert got["Gate"]["i"] == 1 and got["Gate"]["floor"] is None
    keys = [p["key"] for p in parts(small()) + parts(HOUSE)]
    assert len(set(keys)) == len(keys) and valid_parts({k: "cover.x" for k in keys})


def test_a_key_lasts_while_other_things_change():
    house, before = small(), {p["name"]: p["key"] for p in parts(small())}
    house["floors"][0]["openings"].pop(0)
    house["floors"][0]["rooms"][1]["name"] = "Snug"
    assert {p["key"] for p in parts(house)} == set(before.values()) - {before["Front door"]}


def test_only_what_can_move_a_part_does():
    keys = {p["name"]: p["key"] for p in parts(small())}
    chosen = {keys["Front door"]: "binary_sensor.front", keys["Den TV"]: "media_player.tv", keys["Den curtains"]: "binary_sensor.no",
              keys["Blue bin"]: "sensor.blue", "ground/door/9/9": "binary_sensor.gone"}
    assert {(p["name"], p["e"]) for p in linked(small(), chosen)} == {
        ("Front door", "binary_sensor.front"), ("Den TV", "media_player.tv"), ("Blue bin", "sensor.blue")}


def test_settings(tmp_path):
    s = AppSettings(str(tmp_path))
    s.update({"things": {"den": ["sensor.t", "sensor.t", "cover.b"], "hall": []}, "parts": {"ground/front/1/0": "binary_sensor.f"},
              "energy": {"solar": "sensor.sun", "grid": "", "flip_grid": True, "flip_battery": False}})
    data = AppSettings(str(tmp_path)).data
    assert data["things"] == {"den": ["sensor.t", "cover.b"]} and data["energy"] == {"solar": "sensor.sun", "flip_grid": True}
    out = payload(small(), data)
    assert out["links"][0]["e"] == "binary_sensor.f" and out["things"] == data["things"] and out["energy"] == data["energy"]
    assert entities(data, small(), {"den", "hall"}) == {"sensor.t", "cover.b", "binary_sensor.f", "sensor.sun"}
    assert entities(data, small(), {"hall"}) == {"binary_sensor.f", "sensor.sun"}  # (no such room now)


@pytest.mark.parametrize("check, bad", [
    (valid_things, []), (valid_things, {"den": "sensor.t"}), (valid_things, {"den": ["light.a"]}), (valid_things, {"The den": []}),
    (valid_things, {"den": ["sensor.t"] * 41}), (valid_parts, []), (valid_parts, {"../x": "cover.a"}), (valid_parts, {"ground/door/1/1": "lock.a"}),
    (valid_energy, []), (valid_energy, {"solar": "switch.a"}), (valid_energy, {"wind": "sensor.a"}), (valid_energy, {"flip_grid": 1})])
def test_what_is_refused(check, bad):
    with pytest.raises(ValueError):
        check(bad)


def test_suggested_for_a_room():
    e = [{"entity_id": "sensor.a", "name": "Living room temperature", "device_class": "temperature"},
         {"entity_id": "sensor.b", "name": "Living room plug device temperature", "device_class": "temperature"},
         {"entity_id": "sensor.c", "name": "Living room power", "device_class": "power"},
         {"entity_id": "cover.d", "name": "Blind", "area": "Living room"}, {"entity_id": "light.e", "name": "Living room lamp"}]
    assert suggest(floors(HOUSE), e, {}, worth_suggesting) == {"living": ["sensor.a", "cover.d"]}


def test_only_what_is_needed_is_sent():
    st = {"state": "20", "attributes": {"device_class": "temperature", "entity_picture": "/x", "media_title": None}}
    assert trimmed({"sensor.a": st}, ["sensor.a", "sensor.b"]) == {"sensor.a": {"state": "20", "attributes": {"device_class": "temperature"}}}


OK = {"cover.a", "media_player.b", "fan.c", "scene.d", "lock.e", "light.f", "climate.g", "sensor.h"}


@pytest.mark.parametrize("domain, service, data", [
    ("cover", "open_cover", {}), ("cover", "set_cover_position", {"position": 40}), ("media_player", "media_play_pause", {}),
    ("media_player", "volume_set", {"volume_level": 0.4}), ("media_player", "turn_off", {}), ("fan", "turn_on", {}), ("scene", "turn_on", {}),
    ("light", "turn_on", {"rgb_color": [1, 2, 255]}), ("light", "turn_on", {"color_temp_kelvin": 2700}),
    ("climate", "set_fan_mode", {"fan_mode": "Very high"}), ("climate", "set_preset_mode", {"preset_mode": "eco"})])
def test_what_can_be_asked(domain, service, data):
    e = next(x for x in OK if x.startswith(domain + "."))
    assert request({"domain": domain, "service": service, "data": {"entity_id": e, **data}}, OK) == (domain, service, data, [e])


@pytest.mark.parametrize("domain, service, data", [
    ("lock", "unlock", {}), ("lock", "turn_on", {}), ("scene", "turn_off", {}), ("sensor", "turn_on", {}), ("cover", "toggle", {}),
    ("cover", "set_cover_position", {"position": 101}), ("cover", "open_cover", {"position": 5}), ("media_player", "play_media", {"media_content_id": "x"}),
    ("media_player", "volume_set", {}), ("light", "turn_on", {"rgb_color": [1, 2]}), ("light", "turn_on", {"rgb_color": [1, 2, 300]}),
    ("light", "turn_on", {"color_temp_kelvin": 1}), ("climate", "set_fan_mode", {}), ("climate", "set_fan_mode", {"fan_mode": ""})])
def test_what_cannot(domain, service, data):
    e = next(x for x in OK if x.startswith(domain + "."))
    with pytest.raises(ValueError):
        request({"domain": domain, "service": service, "data": {"entity_id": e, **data}}, OK)


def test_rooms_with_an_air_con():
    house = small()
    house["floors"][0]["items"] += [{"t": "aircon", "x": 5, "y": 1}, {"t": "aircon", "x": 5, "y": 3}, {"t": "aircon", "x": 20, "y": 3}]
    assert aircon(house) == ["den"] and aircon(small()) == []


def test_a_blind_or_curtains_can_follow_the_sun():
    """0.14.0: "sun" in place of a cover, and a blind on folding doors to the garden."""
    house = small()
    house["floors"][0]["openings"].append({"k": "folding", "at": [4, 0], "w": 2, "name": "Patio doors"})
    keys = {p["name"]: p["key"] for p in parts(house)}
    chosen = {keys["Den curtains"]: "sun", keys["Patio doors blind"]: "sun", keys["Front door"]: "binary_sensor.front"}
    assert valid_parts(chosen) == chosen
    assert {(p["name"], p["e"]) for p in linked(house, chosen)} == {
        ("Den curtains", "sun"), ("Patio doors blind", "sun"), ("Front door", "binary_sensor.front")}
    assert entities({"things": {}, "parts": chosen, "energy": {}}, house, set()) == {"binary_sensor.front"}
    with pytest.raises(ValueError):
        valid_parts({keys["Front door"]: "sun"})


def test_only_what_hangs_at_a_window_is_listed():
    """0.17.0: "cover" on a window, and curtains drawn across one."""
    house = small()
    floor = house["floors"][0]
    floor["openings"] = [{"k": "window", "at": [3, 0], "w": 1}, {"k": "window", "at": [5.5, 0], "w": .8}]
    floor["items"] = [{"t": "curtains", "x": 3, "y": .2, "r": 180, "w": 1.4}]

    def blinds():
        return [(p["name"], p.get("spare", False)) for p in parts({**house}) if p["key"].endswith("/blind")]
    assert [s for _, s in blinds()] == [True, False]  # (the first has curtains: only if it's connected already)
    floor["openings"][0]["cover"] = "both"
    assert [s for _, s in blinds()] == [False, False]
    floor["openings"][0]["cover"], floor["openings"][1]["cover"] = "curtains", "none"
    assert blinds() == [] and any("curtains" in p["key"] for p in parts(house))


def test_a_changed_house_has_its_own_parts():
    """They're kept for the house last asked about, so not for the one before it."""
    from src.links import parts
    room = {"id": "a", "name": "A", "poly": [[0, 0], [4, 0], [4, 4], [0, 4]]}
    house = {"floors": [{"id": "g", "rooms": [room], "openings": [{"k": "door", "at": [2, 0], "w": 0.9}]}]}
    more = {"floors": [{**house["floors"][0], "openings": [*house["floors"][0]["openings"], {"k": "window", "at": [0, 2], "w": 1}]}]}
    n = len(parts(house))
    assert parts(house) is parts(house) and len(parts(more)) > n and len(parts(house)) == n


def test_more_than_one_battery(tmp_path):
    """0.27.0: any number of solar, batteries and car chargers, each with a name."""
    s = AppSettings(str(tmp_path))
    s.update({"energy": {"solar": "sensor.a", "flip_car": True, "names": {"solar": " Roof ", "car": ""},
                         "more": [{"t": "battery", "name": "Garage", "power": "sensor.b", "level": "sensor.c", "flip": True}, {"t": "car", "power": "", "flip": False}]}})
    data = AppSettings(str(tmp_path)).data
    assert data["energy"] == {"solar": "sensor.a", "flip_car": True, "names": {"solar": "Roof"},
                              "more": [{"t": "battery", "name": "Garage", "power": "sensor.b", "level": "sensor.c", "flip": True}, {"t": "car"}]}
    assert entities(data, small(), set()) == {"sensor.a", "sensor.b", "sensor.c"}
    for bad in ({"more": {}}, {"more": [{"t": "grid"}]}, {"more": [{"t": "solar", "power": "light.a"}]}, {"more": [{"t": "solar", "flip": 1}]}, {"more": [{"t": "solar", "x": 1}]},
                {"more": [None]}, {"more": [{"t": "solar"}] * 21}, {"names": {"grid": "x"}}, {"names": {"solar": "x" * 41}}, {"names": []}):
        with pytest.raises(ValueError):
            valid_energy(bad)
