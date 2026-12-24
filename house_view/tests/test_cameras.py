"""Cameras and doorbells: drawn in the house, connected in Settings, and their pictures for the page."""
import asyncio
from types import SimpleNamespace

import pytest

from src.api import handle_camera
from src.app_settings import AppSettings
from src.card_data import payload
from src.ha_link import entity_list
from src.house import cameras, cars, check, places
from src.links import camera_entities, trimmed, valid_cameras


def small():
    return {"floors": [{"id": "ground", "rooms": [{"id": "hall", "poly": [[0, 0], [4, 0], [4, 4], [0, 4]]}],
                        "items": [{"t": "doorbell", "x": 1, "y": -.1, "out": 1, "id": "bell", "name": "Front door"}, {"t": "camera", "x": 2, "y": 2}]}],
            "site": {"rect": [-5, -5, 9, 9], "items": [{"t": "camera", "x": 5, "y": 5, "post": 1, "id": "garden"}, {"t": "car", "x": 0, "y": -3, "id": "blue"}]}}


CHOSEN = {"bell": {"feed": "camera.front", "motion": ["binary_sensor.person", "event.motion"], "ring": "event.bell"}, "gone": {"motion": ["binary_sensor.x"]}}


def test_the_cameras_drawn_are_neither_lights_nor_cars():
    house = check(small())
    assert cameras(house) == [{"id": "bell", "name": "Front door", "t": "doorbell"}, {"id": "garden", "name": "garden", "t": "camera"}]
    assert [c["id"] for c in cars(house)] == ["blue"] and [f["id"] for f in places(house)] == ["ground"]


@pytest.mark.parametrize("bad", ["bell", "Not this", 4])
def test_each_needs_an_id_of_its_own(bad):
    house = small()
    house["site"]["items"][0]["id"] = bad
    with pytest.raises(ValueError):
        check(house)


def test_what_is_chosen_is_kept_and_followed(tmp_path):
    AppSettings(str(tmp_path)).update({"cameras": {**CHOSEN, "empty": {"feed": "", "motion": []}}})
    data = AppSettings(str(tmp_path)).data
    assert data["cameras"] == CHOSEN and payload(small(), data)["cameras"] == CHOSEN
    assert camera_entities(data, {"bell", "garden"}) == {"binary_sensor.person", "event.motion", "event.bell"}


@pytest.mark.parametrize("bad", [[], {"bell": []}, {"Bell!": {}}, {"bell": {"feed": "switch.a"}}, {"bell": {"motion": "binary_sensor.a"}},
                                 {"bell": {"motion": ["sensor.a"]}}, {"bell": {"ring": "camera.a"}}, {"bell": {"token": "x"}}])
def test_what_is_refused(bad):
    with pytest.raises(ValueError):
        valid_cameras(bad)


def test_the_page_is_told_when_but_never_a_cameras_token():
    states = {"binary_sensor.person": {"state": "off", "attributes": {}, "last_changed": 1700000000.5}, "light.a": {"state": "on", "attributes": {}, "last_changed": 1.0}}
    out = trimmed(states, ["binary_sensor.person", "light.a"], {"binary_sensor.person"})
    assert out["binary_sensor.person"]["last_changed"] == 1700000000.5 and "last_changed" not in out["light.a"]
    assert "access_token" not in str(entity_list([{"entity_id": "camera.a", "state": "idle", "attributes": {"access_token": "secret"}}]))


def test_only_a_chosen_cameras_picture_is_given():
    asked = []

    async def picture(entity):
        asked.append(entity)
        if entity == "camera.broken":
            raise ValueError("no")
        return b"jpeg", "image/jpeg"
    link = SimpleNamespace(available=True, camera_picture=picture)
    settings = SimpleNamespace(data={"cameras": {"bell": {"feed": "camera.front"}, "old": {"feed": "camera.broken"}, "quiet": {"motion": ["binary_sensor.a"]}}})

    def get(cam):
        return asyncio.run(handle_camera(SimpleNamespace(app={"ha_link": link, "app_settings": settings}, query={"id": cam})))
    assert get("bell").body == b"jpeg" and [get(c).status for c in ("camera.front", "quiet", "", "old")] == [404, 404, 404, 502]
    assert asked == ["camera.front", "camera.broken"]
